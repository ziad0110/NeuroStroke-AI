"""Project authorization, immutable assets and input readiness shared by workflows."""

import hashlib
from datetime import UTC
from fastapi import HTTPException
from sqlalchemy import select

from .config import settings
from .contracts import same_grid
from .imaging import PIPELINE, gzip_image, measure_mask
from .models import Asset, Audit, Measurement, Series, TimelineEvent
from .security import authorize, membership, token
from .storage import storage


def utc_time(value):
    return value.replace(tzinfo=UTC) if value and value.tzinfo is None else value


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
        "created_at": utc_time(study.created_at),
        "sequences": [item.sequence_type for item in series],
        "research_use_only": True,
    }


def subject_for(db, project_id, code):
    from .research_models import Subject

    subject = db.scalar(select(Subject).where(Subject.project_id == project_id, Subject.code == code))
    if not subject:
        subject = Subject(project_id=project_id, code=code)
        db.add(subject)
        db.flush()
    return subject


def model_definition_for(db, project_id, name):
    from .research_models import ModelDefinition

    model = db.scalar(
        select(ModelDefinition).where(ModelDefinition.project_id == project_id, ModelDefinition.name == name)
    )
    if not model:
        model = ModelDefinition(project_id=project_id, name=name)
        db.add(model)
        db.flush()
    return model


def owned(db, user, cls, ident, action=None):
    item = db.get(cls, ident)
    if item is None:
        raise HTTPException(404, "Resource not found")
    if action:
        authorize(db, user, item.project_id, action)
    else:
        membership(db, user, item.project_id)
    return item


def event(db, user, study, action, detail=None):
    db.add(
        Audit(
            project_id=study.project_id,
            actor_id=user.id,
            action=action,
            entity_id=study.id,
            detail=detail or {},
        )
    )
    db.add(TimelineEvent(project_id=study.project_id, study_id=study.id, kind=action, detail=detail or {}))


def asset_link(asset, user):
    access = token(
        user.id, kind="asset", minutes=5, asset=asset.id, project=asset.project_id, sv=user.session_version
    )
    return f"/api/v1/assets/{asset.id}/content?access={access}"


def generated_phantom(db, study):
    return (
        study.is_demo
        and db.scalar(
            select(TimelineEvent.id)
            .where(TimelineEvent.study_id == study.id, TimelineEvent.kind == "fixture.generated")
            .limit(1)
        )
        is not None
    )


def input_assets(db, study):
    series = db.scalars(select(Series).where(Series.study_id == study.id)).all()
    return {s.sequence_type: db.get(Asset, s.asset_id) for s in series}


def readiness(db, study, model=None):
    assets = input_assets(db, study)
    reasons = []
    required = model.required_sequences if model else []
    missing = sorted(set(required) - assets.keys())
    if not assets:
        reasons.append("No validated MRI sequence is available")
    if missing:
        reasons.append("Missing required sequences: " + ", ".join(missing))
    relevant = [assets[name] for name in (required or assets) if name in assets]
    aligned = bool(relevant) and all(same_grid(relevant[0].geometry, a.geometry) for a in relevant)
    if relevant and not aligned:
        reasons.append("Required sequences do not share a voxel grid; registration is required")
    if any(a.status != "validated" or a.study_id != study.id for a in relevant):
        reasons.append("Some inputs have not been validated for this study")
    if study.archived:
        reasons.append("Study is archived")
    if model:
        if model.project_id != study.project_id:
            reasons.append("Model and study must belong to the same project")
        if model.status != "ready":
            reasons.append("Model version has not been activated")
        if model.adapter == "fixture" and not generated_phantom(db, study):
            reasons.append("Fixture adapter only accepts the generated phantom")
        if model.adapter == "http" and not settings().model_service_url:
            reasons.append("Model service is not configured")
    return {
        "file_validation": "validated" if assets else "pending",
        "available_sequences": list(assets),
        "required_sequences": required,
        "missing_sequences": missing,
        "aligned": aligned,
        "model_ready": bool(model) and not reasons,
        "reasons": reasons,
        "acquisition_quality_verified": False,
    }


def store_image(db, study, image, geometry, key, purpose, source=None):
    content = gzip_image(image)
    storage.put(key, content)
    asset = Asset(
        project_id=study.project_id,
        study_id=study.id,
        storage_key=key,
        purpose=purpose,
        sequence="MASK" if purpose != "probability" else "PROB",
        size_bytes=len(content),
        sha256=hashlib.sha256(content).hexdigest(),
        status="validated",
        geometry=geometry,
    )
    db.add(asset)
    db.flush()
    if purpose in {"prediction_mask", "annotation_mask", "mask"}:
        db.add(
            Measurement(
                project_id=study.project_id,
                mask_asset_id=asset.id,
                pipeline_version=PIPELINE,
                source=source or purpose,
                values=measure_mask(image.get_fdata(), image.affine),
            )
        )
    return asset


def measurement_for(db, asset):
    measured = db.scalar(select(Measurement).where(Measurement.mask_asset_id == asset.id)) if asset else None
    return (
        {
            "pipeline_version": measured.pipeline_version,
            "source": measured.source,
            "mask_asset_id": asset.id,
            "mask_sha256": asset.sha256,
            **measured.values,
        }
        if measured
        else None
    )
