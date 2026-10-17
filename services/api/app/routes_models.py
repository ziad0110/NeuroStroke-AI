from typing import Literal
import hashlib
import json
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, UploadFile
from pydantic import Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .contracts import ModelProfile, StrictModel
from .db import get_db
from .jobs import dispatch
from .models import Audit, Job, ModelVersion, Prediction, Study, now
from .research_core import event, owned, readiness, model_definition_for
from .security import authorize, current_user
from .storage import storage

router = APIRouter(prefix="/api/v1", tags=["Model integration"])


def serialize_model(model):
    return {
        "id": model.id,
        "project_id": model.project_id,
        "name": model.name,
        "version": model.version,
        "adapter": model.adapter,
        "required_sequences": model.required_sequences,
        "status": model.status,
        "weights_available": bool(model.weights_key),
        "weights_sha256": model.weights_sha256,
        "weights_bytes": model.weights_bytes,
        "profile": model.profile,
        "source_revision": model.source_revision,
        "environment": model.environment,
        "is_demo": model.adapter in {"mock", "fixture"},
        "research_use_only": True,
    }


class ModelRegistration(StrictModel):
    project_id: str
    name: str = Field(min_length=2, max_length=120)
    version: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")
    adapter: Literal["http"] = "http"
    profile: ModelProfile
    weights_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    source_revision: str = Field(min_length=7, max_length=128)
    environment: dict[str, str] = Field(min_length=1, max_length=50)


@router.post("/models", status_code=201)
def register_model(payload: ModelRegistration, db: Session = Depends(get_db), user=Depends(current_user)):
    authorize(db, user, payload.project_id, "model.write")
    model = ModelVersion(
        project_id=payload.project_id,
        name=payload.name,
        version=payload.version,
        model_id=model_definition_for(db, payload.project_id, payload.name).id,
        adapter=payload.adapter,
        required_sequences=payload.profile.required_sequences,
        profile=payload.profile.model_dump(),
        weights_sha256=payload.weights_sha256,
        source_revision=payload.source_revision,
        environment=payload.environment,
        created_by=user.id,
        status="draft",
    )
    db.add(model)
    db.flush()
    db.add(
        Audit(
            project_id=model.project_id,
            actor_id=user.id,
            action="model.registered",
            entity_id=model.id,
            detail={"version": model.version, "sha256": model.weights_sha256},
        )
    )
    db.commit()
    return serialize_model(model)


@router.get("/models/{ident}")
def model_detail(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    return serialize_model(owned(db, user, ModelVersion, ident))


@router.post("/models/{ident}/weights")
def upload_weights(ident: str, file: UploadFile, db: Session = Depends(get_db), user=Depends(current_user)):
    model = owned(db, user, ModelVersion, ident, "model.write")
    if model.status != "draft" or model.weights_key:
        raise HTTPException(409, "Model artifacts are immutable; register a new version")
    content = file.file.read(settings().max_upload_mb * 1024**2 + 1)
    if not content or len(content) > settings().max_upload_mb * 1024**2:
        raise HTTPException(
            413, "Artifact exceeds the current upload limit; use a managed model service for larger weights"
        )
    digest = hashlib.sha256(content).hexdigest()
    if digest != model.weights_sha256:
        raise HTTPException(422, "Artifact checksum does not match the registered model version")
    key = f"{model.project_id}/models/{model.id}/{uuid4()}.weights"
    try:
        storage.put(key, content)
        stored = db.execute(
            update(ModelVersion)
            .where(
                ModelVersion.id == ident, ModelVersion.status == "draft", ModelVersion.weights_key.is_(None)
            )
            .values(weights_key=key, weights_bytes=len(content))
        )
        if not stored.rowcount:
            raise HTTPException(
                409, "Another request activated this version or stored its immutable artifact"
            )
        db.add(
            Audit(
                project_id=model.project_id,
                actor_id=user.id,
                action="model.artifact_stored",
                entity_id=model.id,
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        storage.delete(key)
        raise
    return serialize_model(model)


class Activation(StrictModel):
    status: Literal["ready", "disabled"]


@router.post("/models/{ident}/status")
def model_status(ident: str, payload: Activation, db: Session = Depends(get_db), user=Depends(current_user)):
    model = owned(db, user, ModelVersion, ident, "model.write")
    if payload.status == "ready" and model.adapter == "http":
        ModelProfile.model_validate(model.profile)
        if not model.weights_sha256 or not model.source_revision or not settings().model_service_url:
            raise HTTPException(
                422, "A configured model service, weights checksum and source revision are required"
            )
        if (
            model.weights_key
            and hashlib.sha256(storage.get(model.weights_key)).hexdigest() != model.weights_sha256
        ):
            raise HTTPException(422, "Stored model artifact checksum mismatch")
    model.status = payload.status
    db.add(
        Audit(
            project_id=model.project_id,
            actor_id=user.id,
            action="model." + payload.status,
            entity_id=model.id,
        )
    )
    db.commit()
    return serialize_model(model)


@router.get("/studies/{ident}/readiness")
def study_readiness(
    ident: str, model_version_id: str | None = None, db: Session = Depends(get_db), user=Depends(current_user)
):
    study = owned(db, user, Study, ident)
    model = owned(db, user, ModelVersion, model_version_id) if model_version_id else None
    return readiness(db, study, model)


def serialize_job(db, job):
    prediction = db.scalar(select(Prediction).where(Prediction.inference_job_id == job.id))
    model = db.get(ModelVersion, job.model_version_id)
    return {
        "job_id": job.id,
        "study_id": job.study_id,
        "model_version_id": job.model_version_id,
        "model_name": model.name,
        "model_version": model.version,
        "status": job.status,
        "is_demo": job.is_demo,
        "status_message": job.status_message,
        "error_code": job.error_code,
        "attempts": job.attempts,
        "prediction_id": prediction.id if prediction else None,
        "created_at": job.created_at,
        "completed_at": job.completed_at,
        "research_use_only": True,
    }


class JobRequest(StrictModel):
    study_id: str
    model_version_id: str


def submit_job(payload, db, user, idempotency_key=None):
    study = owned(db, user, Study, payload.study_id, "inference.run")
    model = owned(db, user, ModelVersion, payload.model_version_id)
    if study.project_id != model.project_id:
        raise HTTPException(422, "Model and study must belong to the same project")
    digest = hashlib.sha256(
        json.dumps({"study_id": study.id, "model_version_id": model.id}, sort_keys=True).encode()
    ).hexdigest()
    if idempotency_key:
        existing = db.scalar(
            select(Job).where(
                Job.project_id == study.project_id,
                Job.requested_by == user.id,
                Job.idempotency_key == idempotency_key,
            )
        )
        if existing:
            if existing.request_hash != digest:
                raise HTTPException(409, "Idempotency key is already bound to a different request")
            return serialize_job(db, existing)
    ready = readiness(db, study, model)
    if not ready["model_ready"]:
        raise HTTPException(422, {"code": "INPUT_NOT_READY", "reasons": ready["reasons"]})
    job = Job(
        project_id=study.project_id,
        study_id=study.id,
        model_version_id=model.id,
        requested_by=user.id,
        is_demo=model.adapter != "http",
        idempotency_key=idempotency_key,
        request_hash=digest,
        next_dispatch_at=now(),
    )
    try:
        db.add(job)
        db.flush()
        event(db, user, study, "job.queued", {"job_id": job.id, "adapter": model.adapter})
        db.commit()
    except IntegrityError:
        db.rollback()
        if idempotency_key:
            existing = db.scalar(
                select(Job).where(
                    Job.project_id == study.project_id,
                    Job.requested_by == user.id,
                    Job.idempotency_key == idempotency_key,
                )
            )
            if existing and existing.request_hash == digest:
                return serialize_job(db, existing)
        raise HTTPException(409, "A job is already active for this study")
    try:
        dispatch(job.id)
    except Exception:
        # Keep durable queue intent. Dispatcher/beat retries; never lose this request.
        job.status_message = "Queue delivery pending; the request is recorded and will be retried"
        db.commit()
    return serialize_job(db, job)


@router.get("/studies/{ident}/jobs")
def study_jobs(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    owned(db, user, Study, ident)
    return [
        serialize_job(db, job)
        for job in db.scalars(
            select(Job).where(Job.study_id == ident).order_by(Job.created_at.desc()).limit(100)
        ).all()
    ]


@router.post("/inference-jobs/{ident}/retry", status_code=202)
def retry_job(
    ident: str,
    db: Session = Depends(get_db),
    user=Depends(current_user),
    idempotency_key: str | None = Header(default=None, max_length=96),
):
    job = owned(db, user, Job, ident, "inference.run")
    if job.status != "failed":
        raise HTTPException(409, "Only failed jobs can be retried")
    return submit_job(
        JobRequest(study_id=job.study_id, model_version_id=job.model_version_id), db, user, idempotency_key
    )


@router.get("/studies/{ident}/predictions")
def study_predictions(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    owned(db, user, Study, ident)
    return [
        {
            "id": pred.id,
            "source": pred.source,
            "mask_asset_id": pred.mask_asset_id,
            "probability_asset_id": pred.probability_asset_id,
            "created_at": pred.created_at,
            "provenance": pred.provenance,
            "inference_job_id": pred.inference_job_id,
        }
        for pred in db.scalars(
            select(Prediction)
            .where(Prediction.study_id == ident)
            .order_by(Prediction.created_at.desc())
            .limit(100)
        ).all()
    ]
