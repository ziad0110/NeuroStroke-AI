import hashlib
import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import UTC
from threading import Lock
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .db import engine, get_db
from .imaging import gzip_image, validate_nifti
from .jobs import dispatch
from .limits import RequestSizeLimit
from .models import (
    Asset,
    Audit,
    Job,
    Measurement,
    Membership,
    ModelVersion,
    Prediction,
    Project,
    Series,
    Study,
    TimelineEvent,
    User,
)
from .security import current_user, decode, membership, passwords, token
from .storage import storage

logger = logging.getLogger("neurostroke")
cfg = settings()


@asynccontextmanager
async def lifespan(app):
    storage.prepare()
    if cfg.demo_mode:
        from .seed import seed_demo

        seed_demo()
    yield


app = FastAPI(title="NeuroStroke AI — Evidence API", version="0.1.0", lifespan=lifespan)
app.add_middleware(RequestSizeLimit, max_bytes=(cfg.max_upload_mb + 1) * 1024**2)
attempts = defaultdict(deque)
rate_lock = Lock()


@app.middleware("http")
async def request_controls(request: Request, call_next):
    trace = str(uuid4())
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and origin not in cfg.allowed_origins.split(","):
            return JSONResponse({"detail": "Origin not permitted"}, 403)
        # Local, single-process limiter. Use Redis/gateway limits before multi-instance deployment.
        key = (request.client.host if request.client else "unknown", request.url.path)
        with rate_lock:
            bucket = attempts[key]
            while bucket and bucket[0] < time.monotonic() - 60:
                bucket.popleft()
            if len(bucket) >= 30:
                return JSONResponse({"detail": "Too many requests; retry in a minute"}, 429)
            bucket.append(time.monotonic())
    response = await call_next(request)
    response.headers["X-Request-ID"] = trace
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    logger.info("request trace=%s method=%s status=%s", trace, request.method, response.status_code)
    return response


@app.exception_handler(IntegrityError)
async def constraint_error(request, exc):
    return JSONResponse({"detail": "This record already exists or conflicts with project constraints"}, 409)


def record(db, user, study, action, detail=None):
    db.add(Audit(project_id=study.project_id, actor_id=user.id, action=action, entity_id=study.id))
    db.add(TimelineEvent(project_id=study.project_id, study_id=study.id, kind=action, detail=detail or {}))


def owned(db, user, cls, ident, write=False):
    item = db.get(cls, ident)
    if not item:
        raise HTTPException(404, "Resource not found")
    membership(db, user, item.project_id, write=write)
    return item


def serialize_study(db, study):
    series = db.scalars(select(Series).where(Series.study_id == study.id)).all()
    return {
        "id": study.id,
        "project_id": study.project_id,
        "study_code": study.study_code,
        "subject_code": study.subject_code,
        "is_demo": study.is_demo,
        "qc_status": study.qc_status,
        "created_at": study.created_at.replace(tzinfo=UTC)
        if study.created_at.tzinfo is None
        else study.created_at,
        "sequences": [s.sequence_type for s in series],
        "research_use_only": True,
    }


@app.get("/api/v1/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "database": engine.dialect.name,
        "storage": cfg.storage_backend,
        "jobs": cfg.job_backend,
        "demo_mode": cfg.demo_mode,
        "research_use_only": True,
    }


def session_response(response, user):
    response.set_cookie(
        "ns_session",
        token(user.id),
        httponly=True,
        secure=cfg.cookie_secure,
        samesite="lax",
        max_age=3600,
        path="/api",
    )
    return {"id": user.id, "display_name": user.display_name}


class LoginInput(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(max_length=256)


@app.post("/api/v1/auth/login")
def login(payload: LoginInput, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if (
        not user
        or not user.password_hash
        or not passwords.verify(payload.password, user.password_hash)
        or not user.is_active
    ):
        raise HTTPException(401, "Invalid email or password")
    return session_response(response, user)


@app.post("/api/v1/auth/demo")
def demo_login(response: Response, db: Session = Depends(get_db)):
    if not cfg.demo_mode:
        raise HTTPException(403, "Demo access is disabled")
    user = db.scalar(select(User).where(User.email == "demo@neurostroke.invalid"))
    return session_response(response, user)


@app.post("/api/v1/auth/logout")
def logout(response: Response):
    response.delete_cookie("ns_session", path="/api")
    return {"signed_out": True}


@app.get("/api/v1/me")
def me(user=Depends(current_user), db: Session = Depends(get_db)):
    memberships = db.scalars(select(Membership).where(Membership.user_id == user.id)).all()
    return {
        "id": user.id,
        "display_name": user.display_name,
        "projects": [
            {"id": m.project_id, "name": db.get(Project, m.project_id).name, "role": m.role}
            for m in memberships
        ],
    }


@app.get("/api/v1/studies")
def studies(user=Depends(current_user), db: Session = Depends(get_db)):
    project_ids = select(Membership.project_id).where(Membership.user_id == user.id)
    items = db.scalars(
        select(Study)
        .where(Study.project_id.in_(project_ids), Study.archived.is_(False))
        .order_by(Study.created_at.desc())
        .limit(200)
    ).all()
    return [serialize_study(db, s) for s in items]


class StudyInput(BaseModel):
    project_id: str = Field(max_length=36)
    study_code: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    subject_code: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    deidentified_confirmed: bool


@app.post("/api/v1/studies", status_code=201)
def create_study(payload: StudyInput, user=Depends(current_user), db: Session = Depends(get_db)):
    membership(db, user, payload.project_id, write=True)
    if not payload.deidentified_confirmed:
        raise HTTPException(422, "De-identification attestation is required; use research codes only")
    study = Study(
        project_id=payload.project_id, study_code=payload.study_code, subject_code=payload.subject_code
    )
    db.add(study)
    db.flush()
    record(db, user, study, "study.created")
    db.commit()
    return serialize_study(db, study)


@app.get("/api/v1/studies/{ident}")
def study_detail(ident: str, user=Depends(current_user), db: Session = Depends(get_db)):
    return serialize_study(db, owned(db, user, Study, ident))


class UploadInput(BaseModel):
    study_id: str = Field(max_length=36)
    sequence: str = Field(pattern="^(DWI|ADC|FLAIR)$")
    filename: str = Field(max_length=120)


@app.post("/api/v1/uploads/init", status_code=201)
def init_upload(payload: UploadInput, user=Depends(current_user), db: Session = Depends(get_db)):
    study = owned(db, user, Study, payload.study_id, write=True)
    if (
        "/" in payload.filename
        or "\\" in payload.filename
        or not payload.filename.lower().endswith((".nii", ".nii.gz"))
    ):
        raise HTTPException(422, "Use a .nii or .nii.gz filename without path components")
    if db.scalar(select(Series).where(Series.study_id == study.id, Series.sequence_type == payload.sequence)):
        raise HTTPException(409, "This sequence already exists; original inputs are immutable")
    asset = Asset(
        project_id=study.project_id,
        study_id=study.id,
        sequence=payload.sequence,
        storage_key=f"{study.project_id}/{study.id}/{uuid4()}.nii.gz",
    )
    db.add(asset)
    db.commit()
    return {
        "upload_id": asset.id,
        "max_bytes": cfg.max_upload_mb * 1024**2,
        "complete_url": "/api/v1/uploads/complete",
    }


@app.post("/api/v1/uploads/complete")
def complete_upload(
    upload_id: str, file: UploadFile, user=Depends(current_user), db: Session = Depends(get_db)
):
    asset = owned(db, user, Asset, upload_id, write=True)
    if asset.status != "pending":
        raise HTTPException(409, "Upload is already finalized")
    # Enforce a byte bound before parsing or decompressing untrusted input.
    content = file.file.read(cfg.max_upload_mb * 1024**2 + 1)
    if len(content) > cfg.max_upload_mb * 1024**2:
        raise HTTPException(413, "Upload exceeds the configured limit")
    try:
        image, geometry = validate_nifti(content)
    except Exception as exc:
        if isinstance(exc, ValueError):
            raise HTTPException(422, str(exc))
        raise HTTPException(422, "Invalid, truncated or unsupported NIfTI volume")
    sanitized = gzip_image(image)
    storage.put(asset.storage_key, sanitized)
    asset.size_bytes, asset.sha256 = len(sanitized), hashlib.sha256(sanitized).hexdigest()
    asset.geometry, asset.status = geometry, "validated"
    db.add(
        Series(
            project_id=asset.project_id,
            study_id=asset.study_id,
            asset_id=asset.id,
            sequence_type=asset.sequence,
        )
    )
    study = db.get(Study, asset.study_id)
    study.qc_status = "passed"
    record(
        db,
        user,
        study,
        "file.validated",
        {"sequence": asset.sequence, "asset_id": asset.id, "sha256": asset.sha256, "header_sanitized": True},
    )
    db.commit()
    return {
        "asset_id": asset.id,
        "geometry": geometry,
        "status": "validated",
        "warnings": [
            "Header free text removed. This does not verify complete de-identification or acquisition quality."
        ],
    }


def file_link(asset, user):
    signed = token(user.id, kind="asset", minutes=5, asset=asset.id, project=asset.project_id)
    return f"/api/v1/assets/{asset.id}/content?access={signed}"


@app.get("/api/v1/assets/{ident}/content")
def asset_content(ident: str, access: str, db: Session = Depends(get_db)):
    claims = decode(access, "asset")
    user = db.get(User, claims["sub"])
    if not user or not user.is_active or claims.get("asset") != ident:
        raise HTTPException(401, "Invalid asset access")
    asset = owned(db, user, Asset, ident)
    if claims.get("project") != asset.project_id or asset.status != "validated":
        raise HTTPException(404, "Asset unavailable")
    return Response(
        storage.get(asset.storage_key),
        media_type="application/octet-stream",
        headers={"Content-Disposition": 'inline; filename="volume.nii.gz"'},
    )


@app.get("/api/v1/studies/{ident}/viewer-manifest")
def manifest(ident: str, user=Depends(current_user), db: Session = Depends(get_db)):
    study = owned(db, user, Study, ident)
    assets = db.scalars(select(Asset).where(Asset.study_id == ident, Asset.status == "validated")).all()
    images = [a for a in assets if a.purpose == "raw_image"]
    mask = next((a for a in assets if a.purpose == "mask"), None)
    aligned = True
    import numpy as np

    if images:
        aligned = all(
            a.geometry["shape"] == images[0].geometry["shape"]
            and np.allclose(a.geometry["affine"], images[0].geometry["affine"], atol=1e-4)
            for a in assets
        )
    measured = db.scalar(select(Measurement).where(Measurement.mask_asset_id == mask.id)) if mask else None
    return {
        "study": serialize_study(db, study),
        "aligned": aligned,
        "volumes": [
            {"sequence": a.sequence, "url": file_link(a, user), "geometry": a.geometry} for a in images
        ],
        "mask": {"url": file_link(mask, user), "source": "Synthetic reference — not AI output"}
        if mask and aligned
        else None,
        "measurement": {
            "pipeline_version": measured.pipeline_version,
            "source": measured.source,
            "mask_sha256": mask.sha256,
            **measured.values,
        }
        if measured
        else None,
        "trustmap": {
            "available": False,
            "reason": "No documented probability or uncertainty map is available",
        },
        "warnings": []
        if aligned
        else ["Sequences do not share a voxel grid. Synchronization and overlay are disabled."],
        "research_use_only": True,
    }


@app.get("/api/v1/models")
def models(user=Depends(current_user), db: Session = Depends(get_db)):
    projects = select(Membership.project_id).where(Membership.user_id == user.id)
    return [
        {
            "id": m.id,
            "project_id": m.project_id,
            "name": m.name,
            "version": m.version,
            "adapter": m.adapter,
            "required_sequences": m.required_sequences,
            "weights_available": m.weights_asset_id is not None,
        }
        for m in db.scalars(select(ModelVersion).where(ModelVersion.project_id.in_(projects))).all()
    ]


class JobInput(BaseModel):
    study_id: str = Field(max_length=36)
    model_version_id: str = Field(max_length=36)


@app.post("/api/v1/inference-jobs", status_code=202)
def create_job(payload: JobInput, user=Depends(current_user), db: Session = Depends(get_db)):
    study = owned(db, user, Study, payload.study_id, write=True)
    model = owned(db, user, ModelVersion, payload.model_version_id)
    if model.project_id != study.project_id:
        raise HTTPException(422, "Model and study must belong to the same project")
    if model.adapter != "mock":
        raise HTTPException(503, "Real model adapter is not connected")
    series = db.scalars(select(Series).where(Series.study_id == study.id)).all()
    if set(model.required_sequences) - {s.sequence_type for s in series}:
        raise HTTPException(422, "Required MRI sequences are missing")
    active = db.scalar(
        select(Job).where(Job.study_id == study.id, Job.status.in_(["queued", "validating", "running"]))
    )
    if active:
        raise HTTPException(409, "A job is already active for this study")
    job = Job(project_id=study.project_id, study_id=study.id, model_version_id=model.id, requested_by=user.id)
    db.add(job)
    db.flush()
    record(db, user, study, "job.queued", {"job_id": job.id, "adapter": "mock-v1"})
    db.commit()
    try:
        dispatch(job.id)
    except Exception:
        job.status, job.error_code, job.status_message = (
            "failed",
            "QUEUE_UNAVAILABLE",
            "Queue unavailable. Retry later.",
        )
        db.commit()
        raise HTTPException(503, "Queue unavailable; job recorded as failed")
    return {"job_id": job.id, "status": "queued", "is_demo": True, "research_use_only": True}


@app.get("/api/v1/inference-jobs/{ident}")
def job_detail(ident: str, user=Depends(current_user), db: Session = Depends(get_db)):
    job = owned(db, user, Job, ident)
    prediction = db.scalar(select(Prediction).where(Prediction.inference_job_id == job.id))
    return {
        "job_id": job.id,
        "study_id": job.study_id,
        "status": job.status,
        "is_demo": job.is_demo,
        "status_message": job.status_message,
        "error_code": job.error_code,
        "prediction_id": prediction.id if prediction else None,
        "research_use_only": True,
    }


@app.get("/api/v1/predictions/{ident}")
def prediction_detail(ident: str, user=Depends(current_user), db: Session = Depends(get_db)):
    pred = owned(db, user, Prediction, ident)
    return {
        "id": pred.id,
        "mask_asset_id": pred.mask_asset_id,
        "probability_asset_id": None,
        "lesion_volume_ml": None,
        "lesion_count": None,
        "provenance": pred.provenance,
        "research_use_only": True,
    }


@app.get("/api/v1/studies/{ident}/timeline")
def timeline(ident: str, user=Depends(current_user), db: Session = Depends(get_db)):
    owned(db, user, Study, ident)
    events = db.scalars(
        select(TimelineEvent).where(TimelineEvent.study_id == ident).order_by(TimelineEvent.created_at)
    ).all()
    return [
        {
            "id": e.id,
            "kind": e.kind,
            "detail": e.detail,
            "created_at": e.created_at.replace(tzinfo=UTC) if e.created_at.tzinfo is None else e.created_at,
        }
        for e in events
    ]


@app.get("/api/v1/admin/audit")
def audit(project_id: str, user=Depends(current_user), db: Session = Depends(get_db)):
    member = membership(db, user, project_id)
    if member.role != "admin":
        raise HTTPException(403, "Admin role required")
    return [
        {
            "action": a.action,
            "entity_id": a.entity_id,
            "created_at": a.created_at.replace(tzinfo=UTC) if a.created_at.tzinfo is None else a.created_at,
        }
        for a in db.scalars(
            select(Audit).where(Audit.project_id == project_id).order_by(Audit.created_at.desc()).limit(100)
        ).all()
    ]
