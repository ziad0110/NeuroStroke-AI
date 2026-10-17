from datetime import UTC, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import JSONResponse
from pydantic import Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import settings
from .contracts import StrictModel
from .db import get_db
from .models import WorkerHeartbeat, now
from .security import current_user, passwords
from .storage import storage

router = APIRouter(prefix="/api/v1", tags=["Operations"])


@router.get("/capabilities")
def capabilities():
    cfg = settings()
    return {
        "max_upload_mb": cfg.max_upload_mb,
        "max_uncompressed_mb": cfg.max_uncompressed_mb,
        "max_voxels": cfg.max_voxels,
        "formats": ["NIfTI-1 3D"],
        "sequences": ["DWI", "ADC", "FLAIR"],
        "contract_version": "1.0",
    }


@router.get("/ready")
def ready(db: Session = Depends(get_db)):
    checks = {}
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = True
    except Exception:
        checks["database"] = False
    try:
        storage.check()
        checks["storage"] = True
    except Exception:
        checks["storage"] = False
    cfg = settings()
    if cfg.job_backend == "celery":
        try:
            from redis import Redis

            checks["queue"] = bool(
                Redis.from_url(cfg.redis_url, socket_timeout=2, socket_connect_timeout=2).ping()
            )
        except Exception:
            checks["queue"] = False
    else:
        checks["queue"] = True
    worker = db.get(WorkerHeartbeat, cfg.job_backend)
    timestamp = (
        worker.updated_at.replace(tzinfo=UTC)
        if worker and worker.updated_at.tzinfo is None
        else worker.updated_at
        if worker
        else None
    )
    checks["worker"] = bool(
        timestamp and timestamp > now() - timedelta(seconds=max(60, cfg.model_timeout_seconds + 30))
    )
    return JSONResponse(
        {"status": "ready" if all(checks.values()) else "degraded", "checks": checks},
        status_code=200 if all(checks.values()) else 503,
    )


class PasswordChange(StrictModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


@router.put("/auth/password")
def change_password(
    payload: PasswordChange, response: Response, db: Session = Depends(get_db), user=Depends(current_user)
):
    if not user.password_hash or not passwords.verify(payload.current_password, user.password_hash):
        raise HTTPException(403, "Current password is incorrect or this is a demo account")
    user.password_hash = passwords.hash(payload.new_password)
    user.session_version += 1
    db.commit()
    response.delete_cookie("ns_session", path="/api")
    return {"changed": True, "sign_in_required": True}


@router.post("/auth/revoke-sessions")
def revoke_sessions(response: Response, db: Session = Depends(get_db), user=Depends(current_user)):
    user.session_version += 1
    db.commit()
    response.delete_cookie("ns_session", path="/api")
    return {"revoked": True, "sign_in_required": True}
