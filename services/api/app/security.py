from datetime import UTC, datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, Request
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import Membership, User

passwords = PasswordHash.recommended()
WRITE_ROLES = {"admin", "ml_engineer", "researcher", "annotator"}
PERMISSIONS = {
    "study.write": {"admin", "ml_engineer", "researcher"},
    "inference.run": {"admin", "ml_engineer", "researcher"},
    "model.write": {"admin", "ml_engineer"},
    "dataset.write": {"admin", "ml_engineer", "researcher"},
    "annotation.write": {"admin", "annotator", "researcher"},
    "annotation.review": {"admin", "reviewer"},
    "evaluation.run": {"admin", "ml_engineer", "researcher"},
    "report.write": {"admin", "ml_engineer", "researcher", "reviewer"},
    "project.manage": {"admin"},
}


def token(subject, kind="session", minutes=60, **claims):
    return jwt.encode(
        {"sub": subject, "kind": kind, "exp": datetime.now(UTC) + timedelta(minutes=minutes), **claims},
        settings().secret_key,
        algorithm="HS256",
    )


def decode(value, kind):
    try:
        data = jwt.decode(value, settings().secret_key, algorithms=["HS256"])
        if data.get("kind") != kind:
            raise ValueError()
        return data
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(401, "Invalid or expired access")


def current_user(request: Request, db: Session = Depends(get_db)):
    raw = request.cookies.get("ns_session") or request.headers.get("Authorization", "").removeprefix(
        "Bearer "
    )
    if not raw:
        raise HTTPException(401, "Sign in to access research data")
    claims = decode(raw, "session")
    user = db.get(User, claims["sub"])
    if not user or not user.is_active:
        raise HTTPException(401, "Account unavailable")
    if claims.get("sv", 0) != user.session_version:
        raise HTTPException(401, "Session revoked; sign in again")
    return user


def membership(db, user, project_id, write=False):
    record = db.get(Membership, (project_id, user.id))
    if not record:
        raise HTTPException(404, "Resource not found")
    if write and record.role not in WRITE_ROLES:
        raise HTTPException(403, "Your project role does not permit this operation")
    return record


def authorize(db, user, project_id, action):
    member = membership(db, user, project_id)
    if member.role not in PERMISSIONS.get(action, set()):
        raise HTTPException(403, "Your project role does not permit this operation")
    return member
