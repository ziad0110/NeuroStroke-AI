import hashlib
import json
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field, field_validator
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from .contracts import SequenceName, StrictModel
from .db import get_db
from .models import Audit, Membership, Study
from .research_core import input_assets, owned, subject_for
from .research_models import DataSource, Dataset, DatasetCase, DatasetMember, DatasetSnapshot, Subject
from .security import authorize, current_user, membership

router = APIRouter(prefix="/api/v1", tags=["Research datasets"])


class SourceInput(StrictModel):
    project_id: str
    name: str = Field(min_length=2, max_length=160)
    public_url: str = Field(default="", max_length=1024)
    license_text: str = Field(min_length=5, max_length=4000)
    permission_confirmed: Literal[True]

    @field_validator("public_url")
    @classmethod
    def public_source_url(cls, value):
        if value:
            parsed = urlsplit(value)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.query
            ):
                raise ValueError("Use a public source URL without credentials or access tokens")
        return value


@router.post("/data-sources", status_code=201)
def create_source(payload: SourceInput, db: Session = Depends(get_db), user=Depends(current_user)):
    authorize(db, user, payload.project_id, "dataset.write")
    source = DataSource(**payload.model_dump(), created_by=user.id)
    db.add(source)
    db.flush()
    db.add(
        Audit(project_id=source.project_id, actor_id=user.id, action="source.registered", entity_id=source.id)
    )
    db.commit()
    return {"id": source.id, **payload.model_dump()}


@router.get("/data-sources")
def sources(project_id: str, db: Session = Depends(get_db), user=Depends(current_user)):
    membership(db, user, project_id)
    return [
        {
            "id": source.id,
            "name": source.name,
            "public_url": source.public_url,
            "license_text": source.license_text,
            "permission_confirmed": source.permission_confirmed,
        }
        for source in db.scalars(
            select(DataSource)
            .where(DataSource.project_id == project_id)
            .order_by(DataSource.created_at.desc())
            .limit(200)
        ).all()
    ]


class DatasetInput(StrictModel):
    project_id: str
    name: str = Field(min_length=2, max_length=160)
    source_id: str
    required_sequences: list[SequenceName] = Field(min_length=1, max_length=3)

    @field_validator("required_sequences")
    @classmethod
    def unique_sequences(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("Required sequences must be unique")
        return value


def serialize_dataset(db, dataset):
    return {
        "id": dataset.id,
        "project_id": dataset.project_id,
        "name": dataset.name,
        "source_id": dataset.source_id,
        "required_sequences": dataset.required_sequences,
        "locked": dataset.locked,
        "subject_count": db.scalar(
            select(func.count()).select_from(DatasetMember).where(DatasetMember.dataset_id == dataset.id)
        ),
        "study_count": db.scalar(
            select(func.count()).select_from(DatasetCase).where(DatasetCase.dataset_id == dataset.id)
        ),
    }


@router.post("/datasets", status_code=201)
def create_dataset(payload: DatasetInput, db: Session = Depends(get_db), user=Depends(current_user)):
    authorize(db, user, payload.project_id, "dataset.write")
    source = owned(db, user, DataSource, payload.source_id)
    if source.project_id != payload.project_id or not source.permission_confirmed:
        raise HTTPException(422, "A permitted data source from the same project is required")
    dataset = Dataset(**payload.model_dump(), created_by=user.id)
    db.add(dataset)
    db.flush()
    db.add(
        Audit(project_id=dataset.project_id, actor_id=user.id, action="dataset.created", entity_id=dataset.id)
    )
    db.commit()
    return serialize_dataset(db, dataset)


@router.get("/datasets")
def datasets(project_id: str | None = None, db: Session = Depends(get_db), user=Depends(current_user)):
    allowed = select(Membership.project_id).where(Membership.user_id == user.id)
    query = select(Dataset).where(Dataset.project_id.in_(allowed))
    if project_id:
        membership(db, user, project_id)
        query = query.where(Dataset.project_id == project_id)
    return [
        serialize_dataset(db, dataset)
        for dataset in db.scalars(query.order_by(Dataset.created_at.desc()).limit(200)).all()
    ]


def lock_dataset(db, user, ident):
    dataset = owned(db, user, Dataset, ident, "dataset.write")
    # SQLite has no row locks: acquire its writer lock before inspecting frozen state.
    if db.bind.dialect.name == "sqlite":
        db.execute(update(Dataset).where(Dataset.id == ident).values(locked=Dataset.locked))
    return db.scalar(
        select(Dataset)
        .where(Dataset.id == dataset.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


class CaseInput(StrictModel):
    study_id: str
    split: Literal["train", "val", "test"]


@router.post("/datasets/{ident}/cases", status_code=201)
def add_case(ident: str, payload: CaseInput, db: Session = Depends(get_db), user=Depends(current_user)):
    dataset = lock_dataset(db, user, ident)
    if dataset.locked:
        raise HTTPException(409, "Dataset is frozen; create a new dataset for different membership")
    study = owned(db, user, Study, payload.study_id)
    if study.project_id != dataset.project_id or study.archived:
        raise HTTPException(422, "Study must be active and belong to the dataset project")
    if not study.subject_id:
        study.subject_id = subject_for(db, study.project_id, study.subject_code).id
        db.flush()
    member = db.scalar(
        select(DatasetMember).where(
            DatasetMember.dataset_id == ident, DatasetMember.subject_id == study.subject_id
        )
    )
    if member and member.split != payload.split:
        raise HTTPException(409, "Subject already belongs to another split in this dataset")
    if not member:
        db.add(
            DatasetMember(
                project_id=dataset.project_id,
                dataset_id=ident,
                subject_id=study.subject_id,
                split=payload.split,
            )
        )
        db.flush()
    existing = db.scalar(
        select(DatasetCase).where(DatasetCase.dataset_id == ident, DatasetCase.study_id == study.id)
    )
    if existing:
        return {
            "id": existing.id,
            "subject_id": study.subject_id,
            "split": member.split if member else payload.split,
        }
    case = DatasetCase(
        project_id=dataset.project_id, dataset_id=ident, study_id=study.id, subject_id=study.subject_id
    )
    db.add(case)
    db.flush()
    db.add(
        Audit(
            project_id=dataset.project_id,
            actor_id=user.id,
            action="dataset.case_added",
            entity_id=ident,
            detail={"study_id": study.id, "subject_id": study.subject_id, "split": payload.split},
        )
    )
    db.commit()
    return {"id": case.id, "subject_id": study.subject_id, "split": payload.split}


@router.delete("/datasets/{ident}/subjects/{subject_id}")
def remove_subject(ident: str, subject_id: str, db: Session = Depends(get_db), user=Depends(current_user)):
    dataset = lock_dataset(db, user, ident)
    if dataset.locked:
        raise HTTPException(409, "Frozen dataset membership is immutable")
    db.execute(
        delete(DatasetCase).where(DatasetCase.dataset_id == ident, DatasetCase.subject_id == subject_id)
    )
    db.execute(
        delete(DatasetMember).where(DatasetMember.dataset_id == ident, DatasetMember.subject_id == subject_id)
    )
    db.add(
        Audit(
            project_id=dataset.project_id,
            actor_id=user.id,
            action="dataset.subject_removed",
            entity_id=ident,
            detail={"subject_id": subject_id},
        )
    )
    db.commit()
    return {"removed": True}


@router.get("/datasets/{ident}")
def dataset_detail(
    ident: str,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    dataset = owned(db, user, Dataset, ident)
    cases = db.execute(
        select(DatasetCase, DatasetMember.split, Subject.code, Study.study_code)
        .join(
            DatasetMember,
            (DatasetMember.dataset_id == DatasetCase.dataset_id)
            & (DatasetMember.subject_id == DatasetCase.subject_id),
        )
        .join(Subject, Subject.id == DatasetCase.subject_id)
        .join(Study, Study.id == DatasetCase.study_id)
        .where(DatasetCase.dataset_id == ident)
        .order_by(Subject.code, Study.study_code)
        .offset(offset)
        .limit(limit)
    ).all()
    snapshots = db.scalars(
        select(DatasetSnapshot)
        .where(DatasetSnapshot.dataset_id == ident)
        .order_by(DatasetSnapshot.created_at.desc())
    ).all()
    return {
        **serialize_dataset(db, dataset),
        "cases": [
            {
                "id": case.id,
                "study_id": case.study_id,
                "study_code": study_code,
                "subject_id": case.subject_id,
                "subject_code": subject,
                "split": split,
            }
            for case, split, subject, study_code in cases
        ],
        "snapshots": [
            {"id": snapshot.id, "sha256": snapshot.sha256, "case_count": len(snapshot.manifest["cases"])}
            for snapshot in snapshots
        ],
        "offset": offset,
        "limit": limit,
    }


@router.post("/datasets/{ident}/snapshots", status_code=201)
def freeze_snapshot(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    dataset = lock_dataset(db, user, ident)
    existing = db.scalar(select(DatasetSnapshot).where(DatasetSnapshot.dataset_id == ident))
    if dataset.locked and existing:
        return {"id": existing.id, "sha256": existing.sha256, "locked": True}
    cases = db.scalars(
        select(DatasetCase).where(DatasetCase.dataset_id == ident).order_by(DatasetCase.study_id).limit(5001)
    ).all()
    if not cases or len(cases) > 5000:
        raise HTTPException(422, "A snapshot requires 1–5000 curated studies")
    source = db.get(DataSource, dataset.source_id)
    manifest = {
        "schema_version": "dataset-snapshot-v1",
        "dataset_id": ident,
        "source": {
            "id": source.id,
            "license_text": source.license_text,
            "permission_confirmed": source.permission_confirmed,
        },
        "required_sequences": dataset.required_sequences,
        "cases": [],
    }
    for case in cases:
        study = db.get(Study, case.study_id)
        assets = input_assets(db, study)
        if study.archived or set(dataset.required_sequences) - assets.keys():
            raise HTTPException(422, "Every case must be active and contain the dataset's required sequences")
        split = db.scalar(
            select(DatasetMember.split).where(
                DatasetMember.dataset_id == ident, DatasetMember.subject_id == case.subject_id
            )
        )
        manifest["cases"].append(
            {
                "study_id": study.id,
                "subject_id": case.subject_id,
                "split": split,
                "is_demo": study.is_demo,
                "assets": {
                    name: {"id": asset.id, "sha256": asset.sha256, "geometry": asset.geometry}
                    for name, asset in sorted(assets.items())
                },
            }
        )
    digest = hashlib.sha256(
        json.dumps(manifest, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()
    snapshot = DatasetSnapshot(
        project_id=dataset.project_id, dataset_id=ident, manifest=manifest, sha256=digest, created_by=user.id
    )
    db.add(snapshot)
    dataset.locked = True
    db.flush()
    db.add(
        Audit(
            project_id=dataset.project_id,
            actor_id=user.id,
            action="dataset.frozen",
            entity_id=ident,
            detail={"snapshot_id": snapshot.id, "sha256": digest},
        )
    )
    db.commit()
    return {"id": snapshot.id, "sha256": digest, "locked": True}


@router.get("/dataset-snapshots/{ident}")
def snapshot_detail(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    snapshot = owned(db, user, DatasetSnapshot, ident)
    return {"id": snapshot.id, "sha256": snapshot.sha256, "manifest": snapshot.manifest, "locked": True}


@router.get("/dataset-snapshots")
def list_snapshots(
    project_id: str,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    membership(db, user, project_id)
    snapshots = db.scalars(
        select(DatasetSnapshot)
        .where(DatasetSnapshot.project_id == project_id)
        .order_by(DatasetSnapshot.created_at.desc())
        .limit(100)
    ).all()
    result = []
    for s in snapshots:
        dataset = db.get(Dataset, s.dataset_id)
        result.append(
            {
                "id": s.id,
                "dataset_id": s.dataset_id,
                "dataset_name": dataset.name if dataset else None,
                "sha256": s.sha256,
                "case_count": len(s.manifest.get("cases", [])),
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
        )
    return result

