from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .db import get_db
from .models import Membership, ModelVersion, Series, Study
from .research_core import serialize_study
from .security import current_user, membership

router = APIRouter(prefix="/api/v1", tags=["Study library"])


def scope(user, project_id):
    projects = select(Membership.project_id).where(Membership.user_id == user.id)
    conditions = [Study.project_id.in_(projects), Study.archived.is_(False)]
    if project_id:
        conditions.append(Study.project_id == project_id)
    return conditions


@router.get("/study-library")
def study_library(
    project_id: str | None = None,
    has_images: bool = False,
    q: str = Query(default="", max_length=80),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=30, ge=1, le=200),
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    if project_id:
        membership(db, user, project_id)
    conditions = scope(user, project_id)
    if has_images:
        conditions.append(select(Series.id).where(Series.study_id == Study.id).exists())
    if q:
        pattern = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        conditions.append(
            or_(Study.study_code.ilike(pattern, escape="\\"), Study.subject_code.ilike(pattern, escape="\\"))
        )
    total = db.scalar(select(func.count()).select_from(Study).where(*conditions))
    rows = db.scalars(
        select(Study)
        .where(*conditions)
        .order_by(Study.created_at.desc(), Study.id)
        .offset(offset)
        .limit(limit)
    ).all()
    return {
        "items": [serialize_study(db, item) for item in rows],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


@router.get("/overview")
def overview(project_id: str | None = None, db: Session = Depends(get_db), user=Depends(current_user)):
    if project_id:
        membership(db, user, project_id)
    conditions = scope(user, project_id)
    studies = select(Study.id).where(*conditions)
    projects = (
        [project_id]
        if project_id
        else db.scalars(select(Membership.project_id).where(Membership.user_id == user.id)).all()
    )
    return {
        "demo_study_id": db.scalar(
            select(Study.id).where(*conditions, Study.is_demo.is_(True)).order_by(Study.created_at).limit(1)
        ),
        "study_count": db.scalar(select(func.count()).select_from(Study).where(*conditions)),
        "series_count": db.scalar(
            select(func.count()).select_from(Series).where(Series.study_id.in_(studies))
        ),
        "ready_model_versions": db.scalar(
            select(func.count())
            .select_from(ModelVersion)
            .where(
                ModelVersion.project_id.in_(projects),
                ModelVersion.adapter == "http",
                ModelVersion.status == "ready",
            )
        ),
        "project_count": len(projects),
        "source": "database",
        "research_use_only": True,
    }
