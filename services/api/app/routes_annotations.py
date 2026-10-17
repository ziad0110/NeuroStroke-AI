from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from pydantic import Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .config import settings
from .contracts import StrictModel, same_grid, validate_output
from .db import get_db
from .ingestion import isolated_validation
from .models import Asset, Membership, Prediction, Study, User, now
from .research_core import asset_link, event, input_assets, measurement_for, owned, store_image
from .research_models import Annotation, AnnotationReview, AnnotationVersion
from .security import PERMISSIONS, current_user, membership
from .storage import storage

router = APIRouter(prefix="/api/v1", tags=["Human review"])


class AnnotationInput(StrictModel):
    study_id: str
    title: str = Field(min_length=2, max_length=160)
    reference_sequence: Literal["DWI", "ADC", "FLAIR"] = "DWI"
    initial_mask_asset_id: str | None = None
    assigned_to: str | None = None


def serialize_version(db, version):
    return {
        "id": version.id,
        "number": version.number,
        "status": version.status,
        "mask_asset_id": version.mask_asset_id,
        "author_id": version.author_id,
        "method": version.method,
        "client_edit_seconds": version.client_edit_seconds,
        "timing_source": "client_reported_elapsed_not_validated_active_work",
        "source_prediction_id": version.source_prediction_id,
        "origin": db.get(Asset, version.mask_asset_id).geometry.get("annotation_origin", "editor"),
    }


def serialize_annotation(db, annotation):
    head = db.scalar(
        select(AnnotationVersion).where(
            AnnotationVersion.annotation_id == annotation.id, AnnotationVersion.number == annotation.revision
        )
    )
    study = db.get(Study, annotation.study_id)
    return {
        "id": annotation.id,
        "project_id": annotation.project_id,
        "study_id": annotation.study_id,
        "study_code": study.study_code,
        "title": annotation.title,
        "assigned_to": annotation.assigned_to,
        "revision": annotation.revision,
        "locked_for_review": annotation.locked_for_review,
        "head": serialize_version(db, head) if head else None,
    }


@router.post("/annotations", status_code=201)
def create_annotation(payload: AnnotationInput, db: Session = Depends(get_db), user=Depends(current_user)):
    study = owned(db, user, Study, payload.study_id, "annotation.write")
    actor = membership(db, user, study.project_id)
    assignee = payload.assigned_to or user.id
    assignee_member = db.get(Membership, (study.project_id, assignee))
    assignee_user = db.get(User, assignee)
    if (
        not assignee_user
        or not assignee_user.is_active
        or not assignee_member
        or assignee_member.role not in PERMISSIONS["annotation.write"]
    ):
        raise HTTPException(422, "Assignee must be an active project annotator")
    if actor.role == "annotator" and assignee != user.id:
        raise HTTPException(403, "Annotators can only assign their own work")
    assets = input_assets(db, study)
    reference = assets.get(payload.reference_sequence)
    if not reference:
        raise HTTPException(422, "The chosen reference MRI sequence must be uploaded first")
    if payload.initial_mask_asset_id:
        mask = owned(db, user, Asset, payload.initial_mask_asset_id)
        if mask.study_id != study.id or mask.purpose not in {"mask", "prediction_mask", "annotation_mask"}:
            raise HTTPException(422, "Initial mask must belong to this study")
        if not same_grid(mask.geometry, reference.geometry):
            raise HTTPException(422, "Initial mask and reference image must share a voxel grid")
    annotation = Annotation(
        project_id=study.project_id,
        study_id=study.id,
        title=payload.title,
        assigned_to=assignee,
        created_by=user.id,
        reference_asset_id=reference.id,
        initial_mask_asset_id=payload.initial_mask_asset_id,
    )
    db.add(annotation)
    db.flush()
    event(
        db,
        user,
        study,
        "annotation.created",
        {"annotation_id": annotation.id, "reference_asset_id": reference.id},
    )
    db.commit()
    return serialize_annotation(db, annotation)


@router.get("/annotations")
def annotations(
    project_id: str | None = None,
    study_id: str | None = None,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    projects = select(Membership.project_id).where(Membership.user_id == user.id)
    query = select(Annotation).where(Annotation.project_id.in_(projects))
    if project_id:
        membership(db, user, project_id)
        query = query.where(Annotation.project_id == project_id)
    if study_id:
        owned(db, user, Study, study_id)
        query = query.where(Annotation.study_id == study_id)
    return [
        serialize_annotation(db, item)
        for item in db.scalars(query.order_by(Annotation.created_at.desc()).limit(200)).all()
    ]


@router.get("/annotations/{ident}")
def annotation_detail(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    annotation = owned(db, user, Annotation, ident)
    member = membership(db, user, annotation.project_id)
    versions = db.scalars(
        select(AnnotationVersion)
        .where(AnnotationVersion.annotation_id == ident)
        .order_by(AnnotationVersion.number.desc())
        .limit(100)
    ).all()
    head = versions[0] if versions else None
    reference = db.get(Asset, annotation.reference_asset_id)
    drawing = (
        db.get(Asset, head.mask_asset_id if head else annotation.initial_mask_asset_id)
        if head or annotation.initial_mask_asset_id
        else None
    )
    reviews = db.scalars(
        select(AnnotationReview).where(AnnotationReview.version_id.in_([v.id for v in versions]))
    ).all()
    initial_prediction = (
        db.scalar(
            select(Prediction).where(
                Prediction.mask_asset_id == annotation.initial_mask_asset_id,
                Prediction.source == "model_output",
            )
        )
        if annotation.initial_mask_asset_id
        else None
    )
    return {
        **serialize_annotation(db, annotation),
        "versions": [serialize_version(db, v) for v in versions],
        "initial_prediction_id": initial_prediction.id if initial_prediction else None,
        "reference": {"url": asset_link(reference, user), "geometry": reference.geometry},
        "drawing": {"url": asset_link(drawing, user), "asset_id": drawing.id} if drawing else None,
        "measurement": measurement_for(db, drawing),
        "can_edit": member.role in PERMISSIONS["annotation.write"]
        and (annotation.assigned_to == user.id or member.role == "admin")
        and not annotation.locked_for_review,
        "can_review": bool(
            head
            and head.status == "submitted"
            and head.author_id != user.id
            and member.role in PERMISSIONS["annotation.review"]
        ),
        "reviews": [
            {
                "version_id": review.version_id,
                "reviewer_id": review.reviewer_id,
                "decision": review.decision,
                "reason": review.reason,
            }
            for review in reviews
        ],
        "research_use_only": True,
    }


@router.post("/annotations/{ident}/versions", status_code=201)
def save_version(
    ident: str,
    file: UploadFile,
    expected_revision: int = Form(ge=0),
    method: Literal["manual", "ai_assisted"] = Form(default="manual"),
    client_edit_seconds: int = Form(default=0, ge=0, le=86400),
    source_prediction_id: str | None = Form(default=None),
    origin: Literal["editor", "manual_import"] = Form(default="editor"),
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    annotation = owned(db, user, Annotation, ident, "annotation.write")
    member = membership(db, user, annotation.project_id)
    if annotation.assigned_to != user.id and member.role != "admin":
        raise HTTPException(403, "Only the assigned author or a project admin can edit this task")
    if annotation.revision != expected_revision or annotation.locked_for_review:
        raise HTTPException(409, "Revision conflict or review pending; reload the annotation")
    if origin == "manual_import" and (method != "manual" or source_prediction_id):
        raise HTTPException(
            422,
            "Imported ground truth must be declared manual; use prediction-assisted editing for model masks",
        )
    if source_prediction_id:
        pred = owned(db, user, Prediction, source_prediction_id)
        if pred.study_id != annotation.study_id or not pred.mask_asset_id:
            raise HTTPException(422, "Assistance source must be a mask prediction for this study")
        if method != "ai_assisted":
            raise HTTPException(422, "Prediction-assisted editing must be labelled ai_assisted")
    elif method == "ai_assisted":
        raise HTTPException(422, "Declare the source prediction for assisted editing")
    if annotation.initial_mask_asset_id:
        initial_prediction = db.scalar(
            select(Prediction).where(
                Prediction.mask_asset_id == annotation.initial_mask_asset_id,
                Prediction.source == "model_output",
            )
        )
        if initial_prediction and (method != "ai_assisted" or source_prediction_id != initial_prediction.id):
            raise HTTPException(422, "Model-derived initial masks require the matching assistance source")
    content = file.file.read(settings().max_upload_mb * 1024**2 + 1)
    if len(content) > settings().max_upload_mb * 1024**2:
        raise HTTPException(413, "Mask exceeds the configured upload limit")
    sanitized, _ = isolated_validation(content)
    reference = db.get(Asset, annotation.reference_asset_id)
    try:
        image, geometry = validate_output(sanitized, reference.geometry)
        geometry["annotation_origin"] = origin
    except Exception as exc:
        from .contracts import AdapterError

        if isinstance(exc, AdapterError):
            raise HTTPException(422, {"code": exc.code, "message": exc.message}) from exc
        raise
    key = f"{annotation.project_id}/{annotation.study_id}/annotations/{ident}/{uuid4()}.nii.gz"
    try:
        claimed = db.execute(
            update(Annotation)
            .where(
                Annotation.id == ident,
                Annotation.revision == expected_revision,
                Annotation.locked_for_review.is_(False),
            )
            .values(revision=expected_revision + 1)
        )
        if not claimed.rowcount:
            raise HTTPException(409, "Another author saved or submitted this task; reload before saving")
        study = db.get(Study, annotation.study_id)
        asset = store_image(db, study, image, geometry, key, "annotation_mask", "human_annotation")
        version = AnnotationVersion(
            project_id=annotation.project_id,
            study_id=annotation.study_id,
            annotation_id=ident,
            number=expected_revision + 1,
            mask_asset_id=asset.id,
            author_id=user.id,
            method=method,
            client_edit_seconds=client_edit_seconds,
            source_prediction_id=source_prediction_id,
        )
        db.add(version)
        db.flush()
        event(
            db,
            user,
            study,
            "annotation.version_saved",
            {
                "annotation_id": ident,
                "version_id": version.id,
                "mask_sha256": asset.sha256,
                "method": method,
                "origin": origin,
            },
        )
        db.commit()
        return serialize_version(db, version)
    except Exception:
        db.rollback()
        storage.delete(key)
        raise


@router.post("/annotation-versions/{ident}/submit")
def submit_version(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    version = owned(db, user, AnnotationVersion, ident, "annotation.write")
    annotation = db.get(Annotation, version.annotation_id)
    if version.author_id != user.id:
        raise HTTPException(403, "Only the version author may submit it")
    claimed = db.execute(
        update(Annotation)
        .where(
            Annotation.id == annotation.id,
            Annotation.revision == version.number,
            Annotation.locked_for_review.is_(False),
        )
        .values(locked_for_review=True)
    )
    submitted = db.execute(
        update(AnnotationVersion)
        .where(AnnotationVersion.id == ident, AnnotationVersion.status == "draft")
        .values(status="submitted", submitted_at=now())
    )
    if not claimed.rowcount or not submitted.rowcount:
        db.rollback()
        raise HTTPException(409, "Only the current draft revision may be submitted")
    event(db, user, db.get(Study, version.study_id), "annotation.submitted", {"version_id": ident})
    db.commit()
    return {"id": ident, "status": "submitted"}


class ReviewInput(StrictModel):
    decision: Literal["approved", "rejected"]
    reason: str = Field(min_length=5, max_length=2000)


@router.post("/annotation-versions/{ident}/reviews", status_code=201)
def review_version(
    ident: str, payload: ReviewInput, db: Session = Depends(get_db), user=Depends(current_user)
):
    version = owned(db, user, AnnotationVersion, ident, "annotation.review")
    if version.author_id == user.id:
        raise HTTPException(403, "Self-review is not permitted, including for project admins")
    annotation = db.get(Annotation, version.annotation_id)
    claimed = db.execute(
        update(Annotation)
        .where(
            Annotation.id == annotation.id,
            Annotation.revision == version.number,
            Annotation.locked_for_review.is_(True),
        )
        .values(locked_for_review=False)
    )
    reviewed = db.execute(
        update(AnnotationVersion)
        .where(AnnotationVersion.id == ident, AnnotationVersion.status == "submitted")
        .values(status=payload.decision)
    )
    if not claimed.rowcount or not reviewed.rowcount:
        db.rollback()
        raise HTTPException(409, "Only the current submitted version may receive one final review")
    review = AnnotationReview(
        project_id=version.project_id,
        version_id=ident,
        reviewer_id=user.id,
        decision=payload.decision,
        reason=payload.reason,
    )
    db.add(review)
    event(
        db,
        user,
        db.get(Study, version.study_id),
        "annotation." + payload.decision,
        {"version_id": ident, "reviewer_id": user.id},
    )
    db.commit()
    return {"id": ident, "status": payload.decision}
