import hashlib
import logging
import json
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import UTC
from threading import Lock, Event, Thread
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .db import engine, get_db
from .ingestion import isolated_validation
from .jobs import local_dispatch_loop
from .research_core import asset_link, readiness, measurement_for, subject_for
from .security import authorize
from .contracts import same_grid
from .limits import RequestSizeLimit
from .models import (
    Asset,
    Audit,
    Job,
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
from .rate_control import consume
from .uploads import status as upload_status

logger = logging.getLogger("neurostroke")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
logger.setLevel(logging.INFO)
logger.propagate = False
cfg = settings()


@asynccontextmanager
async def lifespan(app):
    storage.prepare()
    if cfg.demo_mode:
        from .seed import seed_demo

        seed_demo()
    stop = Event()
    dispatcher = None
    if cfg.job_backend == "thread":
        dispatcher = Thread(target=local_dispatch_loop, args=(stop,), daemon=True)
        dispatcher.start()
    yield
    stop.set()
    if dispatcher:
        dispatcher.join(timeout=5)


app = FastAPI(title="NeuroStroke AI — Evidence API", version="0.1.0", lifespan=lifespan)
app.add_middleware(RequestSizeLimit, max_bytes=(cfg.max_upload_mb + 1) * 1024**2)
attempts = defaultdict(deque)
rate_lock = Lock()


@app.middleware("http")
async def request_controls(request: Request, call_next):
    trace = str(uuid4())
    started = time.monotonic()
    rejected = None
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        allowed_origins = {o.strip() for o in cfg.allowed_origins.split(",") if o.strip()}
        if origin and origin not in allowed_origins:
            rejected = (403, "Origin not permitted")
        else:
            rejected = await run_in_threadpool(consume, request, attempts, rate_lock)
    response = JSONResponse({"detail": rejected[1]}, rejected[0]) if rejected else await call_next(request)
    if response.status_code == 429:
        response.headers["Retry-After"] = "60"
    response.headers["X-Request-ID"] = trace
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    logger.info(
        json.dumps(
            {
                "event": "http_request",
                "request_id": trace,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "elapsed_ms": round((time.monotonic() - started) * 1000, 2),
            }
        )
    )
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
        "subject_id": study.subject_id,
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
        token(user.id, sv=user.session_version),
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
    if not user or not user.is_active:
        raise HTTPException(503, "Demo account is unavailable; seed the database or check configuration")
    return session_response(response, user)


@app.post("/api/v1/auth/logout")
def logout(response: Response, user=Depends(current_user), db: Session = Depends(get_db)):
    user.session_version += 1
    db.commit()
    response.delete_cookie("ns_session", path="/api")
    return {"signed_out": True}


@app.get("/api/v1/me")
def me(user=Depends(current_user), db: Session = Depends(get_db)):
    memberships = db.scalars(select(Membership).where(Membership.user_id == user.id)).all()
    return {
        "id": user.id,
        "display_name": user.display_name,
        "has_password": bool(user.password_hash),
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
    authorize(db, user, payload.project_id, "study.write")
    if not payload.deidentified_confirmed:
        raise HTTPException(422, "De-identification attestation is required; use research codes only")
    study = Study(
        project_id=payload.project_id,
        study_code=payload.study_code,
        subject_code=payload.subject_code,
        subject_id=subject_for(db, payload.project_id, payload.subject_code).id,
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
    authorize(db, user, study.project_id, "study.write")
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
        "expires_at": upload_status(db, asset)["expires_at"],
        "max_bytes": cfg.max_upload_mb * 1024**2,
        "complete_url": "/api/v1/uploads/complete",
    }


@app.get("/api/v1/uploads/{ident}")
def get_upload(ident: str, user=Depends(current_user), db: Session = Depends(get_db)):
    asset = owned(db, user, Asset, ident)
    if asset.purpose != "raw_image":
        raise HTTPException(404, "Upload not found")
    return upload_status(db, asset)


@app.post("/api/v1/uploads/complete")
def complete_upload(
    upload_id: str, file: UploadFile, user=Depends(current_user), db: Session = Depends(get_db)
):
    asset = owned(db, user, Asset, upload_id, write=True)
    authorize(db, user, asset.project_id, "study.write")
    upload_status(db, asset)
    if asset.status != "pending":
        raise HTTPException(409, "Upload is already finalized")
    # Enforce a byte bound before parsing or decompressing untrusted input.
    content = file.file.read(cfg.max_upload_mb * 1024**2 + 1)
    if len(content) > cfg.max_upload_mb * 1024**2:
        raise HTTPException(413, "Upload exceeds the configured limit")
    claimed = db.execute(
        update(Asset).where(Asset.id == asset.id, Asset.status == "pending").values(status="validating")
    )
    db.commit()
    if not claimed.rowcount:
        raise HTTPException(409, "Upload is already being finalized")
    wrote = False
    try:
        sanitized, geometry = isolated_validation(content)
        digest = hashlib.sha256(sanitized).hexdigest()
        # Serialize final assignment for this study, including duplicate-content checks.
        db.execute(update(Study).where(Study.id == asset.study_id).values(qc_status=Study.qc_status))
        duplicate = db.scalar(
            select(Asset.id).where(
                Asset.study_id == asset.study_id,
                Asset.purpose == "raw_image",
                Asset.status == "validated",
                Asset.sha256 == digest,
            )
        )
        if duplicate:
            raise HTTPException(
                422, "Identical image content is already assigned to this study; verify sequence labels"
            )
        storage.put(asset.storage_key, sanitized)
        wrote = True
        published = db.execute(
            update(Asset)
            .where(Asset.id == asset.id, Asset.status == "validating")
            .values(size_bytes=len(sanitized), sha256=digest, geometry=geometry, status="validated")
        )
        if not published.rowcount:
            raise HTTPException(409, "Upload expired before publication; initialize a new upload")
        db.add(
            Series(
                project_id=asset.project_id,
                study_id=asset.study_id,
                asset_id=asset.id,
                sequence_type=asset.sequence,
            )
        )
        study = db.get(Study, asset.study_id)
        study.qc_status = "file_valid"
        record(
            db,
            user,
            study,
            "file.validated",
            {
                "sequence": asset.sequence,
                "asset_id": asset.id,
                "sha256": asset.sha256,
                "header_sanitized": True,
                "validator": "isolated-nifti-v1",
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        db.execute(
            update(Asset).where(Asset.id == asset.id, Asset.status == "validating").values(status="pending")
        )
        db.commit()
        if wrote:
            storage.delete(asset.storage_key)
        raise
    return {
        "asset_id": asset.id,
        "geometry": geometry,
        "status": "validated",
        "warnings": [
            "Header free text removed. This does not verify complete de-identification or acquisition quality."
        ],
    }


def file_link(asset, user):
    return asset_link(asset, user)


@app.get("/api/v1/assets/{ident}/content")
def asset_content(ident: str, access: str, db: Session = Depends(get_db)):
    claims = decode(access, "asset")
    user = db.get(User, claims["sub"])
    if (
        not user
        or not user.is_active
        or claims.get("asset") != ident
        or claims.get("sv", 0) != user.session_version
    ):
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
def manifest(
    ident: str,
    prediction_id: str | None = None,
    mask_asset_id: str | None = None,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    study = owned(db, user, Study, ident)
    assets = db.scalars(select(Asset).where(Asset.study_id == ident, Asset.status == "validated")).all()
    images = [a for a in assets if a.purpose == "raw_image"]
    mask = next((a for a in assets if a.purpose == "mask"), None)
    prediction, probability = None, None
    source = "Synthetic reference — not AI output"
    if prediction_id:
        prediction = owned(db, user, Prediction, prediction_id)
        if prediction.study_id != ident:
            raise HTTPException(422, "Prediction must belong to this study")
        mask = db.get(Asset, prediction.mask_asset_id) if prediction.mask_asset_id else None
        probability = (
            db.get(Asset, prediction.probability_asset_id) if prediction.probability_asset_id else None
        )
        source = (
            "Synthetic integration fixture — no AI"
            if prediction.source == "synthetic_fixture"
            else "Model output — research use only"
        )
    if mask_asset_id:
        if prediction_id:
            raise HTTPException(422, "Select a prediction or a mask, not both")
        mask = owned(db, user, Asset, mask_asset_id)
        if mask.study_id != ident or mask.purpose not in {"mask", "annotation_mask", "prediction_mask"}:
            raise HTTPException(422, "Mask must belong to this study")
        source = "Versioned research mask"
    aligned = bool(images) and all(same_grid(images[0].geometry, a.geometry) for a in images)
    overlay_valid = bool(mask and images and all(same_grid(mask.geometry, a.geometry) for a in images))
    if mask and not overlay_valid:
        aligned = False
    from .research_models import AnnotationVersion, ResearchReport, TrustMapRun

    latest_trustmap = db.scalars(
        select(TrustMapRun)
        .where(TrustMapRun.study_id == ident, TrustMapRun.status == "completed")
        .order_by(TrustMapRun.created_at.desc())
    ).first()

    trust_prob_asset = db.get(Asset, latest_trustmap.probability_asset_id) if latest_trustmap else None
    trust_unc_asset = db.get(Asset, latest_trustmap.uncertainty_asset_id) if latest_trustmap else None

    semantics = prediction.provenance.get("profile", {}) if prediction else {}
    has_prediction_prob = bool(prediction and probability and semantics.get("probability_semantics"))
    use_trustmap_prob = bool(latest_trustmap and trust_prob_asset and not has_prediction_prob)
    if use_trustmap_prob:
        probability = trust_prob_asset
        documented_probability = True
        is_surrogate = bool(latest_trustmap.provenance.get("surrogate_binary_input"))
        semantics = {
            "probability_semantics": (
                f"Surrogate boundary field [{latest_trustmap.method}] — derived from binary mask, not model logits"
                if is_surrogate
                else f"Calibrated voxel probability [{latest_trustmap.method}]"
            ),
            "uncertainty_method": latest_trustmap.method,
            "calibration_limitations": "Research Use Only: Empirical validation probabilities, not clinical certainty.",
        }
        uncertainty = True
    else:
        documented_probability = bool(probability and semantics.get("probability_semantics"))
        uncertainty = documented_probability and bool(semantics.get("uncertainty_method"))

    annotation = (
        db.scalar(select(AnnotationVersion).where(AnnotationVersion.mask_asset_id == mask.id))
        if mask
        else None
    )
    return {
        "study": serialize_study(db, study),
        "aligned": aligned,
        "volumes": [
            {"sequence": a.sequence, "url": file_link(a, user), "geometry": a.geometry} for a in images
        ],
        "mask": {"id": mask.id, "url": file_link(mask, user), "source": source}
        if mask and overlay_valid
        else None,
        "measurement": measurement_for(db, mask),
        "annotation_version": {
            "id": annotation.id,
            "annotation_id": annotation.annotation_id,
            "number": annotation.number,
            "status": annotation.status,
            "method": annotation.method,
            "author_id": annotation.author_id,
        }
        if annotation
        else None,
        "workflow": {
            "saved_report_count": db.scalar(
                select(func.count()).select_from(ResearchReport).where(ResearchReport.study_id == ident)
            )
        },
        "prediction": {
            "id": prediction.id,
            "source": prediction.source,
            "provenance": prediction.provenance,
            "mask_asset_id": prediction.mask_asset_id,
        }
        if prediction
        else None,
        "probability": {"url": file_link(probability, user), "semantics": semantics["probability_semantics"]}
        if documented_probability and aligned
        else None,
        "trustmap": {
            "available": bool(aligned and (uncertainty or latest_trustmap)),
            "reason": "Documented probability is not clinical confidence"
            if (uncertainty or latest_trustmap)
            else "No probability map or validated uncertainty method has been supplied. A binary mask cannot establish confidence.",
            "method": latest_trustmap.method if latest_trustmap else semantics.get("uncertainty_method"),
            "limitations": semantics.get("calibration_limitations"),
            "run_id": latest_trustmap.id if latest_trustmap else None,
            "temperature": latest_trustmap.temperature if latest_trustmap else None,
            "ece": latest_trustmap.calibration_metrics.get("ece") if latest_trustmap else None,
            "mce": latest_trustmap.calibration_metrics.get("mce") if latest_trustmap else None,
            "brier_score": latest_trustmap.calibration_metrics.get("brier_score")
            if latest_trustmap
            else None,
            "reliability_diagram": latest_trustmap.calibration_metrics.get("reliability_diagram", [])
            if latest_trustmap
            else [],
            "compartments": latest_trustmap.compartment_breakdown if latest_trustmap else None,
            "surrogate_binary_input": bool(latest_trustmap.provenance.get("surrogate_binary_input"))
            if latest_trustmap
            else False,
            "uncertainty_url": file_link(trust_unc_asset, user)
            if (latest_trustmap and trust_unc_asset and aligned)
            else None,
        },
        "readiness": readiness(db, study),
        "warnings": []
        if aligned or not images
        else ["Sequences do not share a voxel grid. Synchronization and overlay are disabled."],
        "research_use_only": True,
    }


@app.get("/api/v1/models")
def models(user=Depends(current_user), db: Session = Depends(get_db)):
    projects = select(Membership.project_id).where(Membership.user_id == user.id)
    from .routes_models import serialize_model

    return [
        serialize_model(m)
        for m in db.scalars(
            select(ModelVersion)
            .where(ModelVersion.project_id.in_(projects))
            .order_by(ModelVersion.created_at)
        ).all()
    ]


class JobInput(BaseModel):
    study_id: str = Field(max_length=36)
    model_version_id: str = Field(max_length=36)


@app.post("/api/v1/inference-jobs", status_code=202)
def create_job(
    payload: JobInput,
    user=Depends(current_user),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, max_length=96),
):
    from .routes_models import submit_job

    return submit_job(payload, db, user, idempotency_key)


@app.get("/api/v1/inference-jobs/{ident}")
def job_detail(ident: str, user=Depends(current_user), db: Session = Depends(get_db)):
    job = owned(db, user, Job, ident)
    from .routes_models import serialize_job

    return serialize_job(db, job)


@app.get("/api/v1/predictions/{ident}")
def prediction_detail(ident: str, user=Depends(current_user), db: Session = Depends(get_db)):
    pred = owned(db, user, Prediction, ident)
    mask = db.get(Asset, pred.mask_asset_id) if pred.mask_asset_id else None
    measured = measurement_for(db, mask)
    return {
        "id": pred.id,
        "study_id": pred.study_id,
        "mask_asset_id": pred.mask_asset_id,
        "probability_asset_id": pred.probability_asset_id,
        "lesion_volume_ml": measured["volume_ml"] if measured else None,
        "lesion_count": measured["components"] if measured else None,
        "source": pred.source,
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
            "actor_id": a.actor_id,
            "detail": a.detail,
            "created_at": a.created_at.replace(tzinfo=UTC) if a.created_at.tzinfo is None else a.created_at,
        }
        for a in db.scalars(
            select(Audit).where(Audit.project_id == project_id).order_by(Audit.created_at.desc()).limit(100)
        ).all()
    ]


from .routes_models import router as models_router  # noqa: E402

app.include_router(models_router)
from .routes_operations import router as operations_router  # noqa: E402

app.include_router(operations_router)
from .routes_datasets import router as datasets_router  # noqa: E402
from .routes_annotations import router as annotations_router  # noqa: E402

app.include_router(datasets_router)
app.include_router(annotations_router)
from .routes_library import router as library_router  # noqa: E402

app.include_router(library_router)
from .routes_admin import router as admin_router  # noqa: E402

app.include_router(admin_router)
from .routes_science import router as science_router  # noqa: E402

app.include_router(science_router)
from .routes_reports import router as reports_router  # noqa: E402

app.include_router(reports_router)
from .routes_patient import router as patient_router  # noqa: E402

app.include_router(patient_router)
from .routes_multi_agent import router as multi_agent_router  # noqa: E402

app.include_router(multi_agent_router)
