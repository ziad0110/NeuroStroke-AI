from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .contracts import StrictModel, same_grid
from .db import get_db
from .models import Asset, Membership, Prediction, Series, Study
from .research_core import asset_link, event, owned, utc_time
from .research_models import AnnotationVersion, Challenge, Comparison, DatasetSnapshot, Evaluation
from .science_runner import compute, compute_challenge
from .security import current_user
from .storage import storage

router = APIRouter(prefix="/api/v1", tags=["Geometric research analysis"])
MASK_PURPOSES = {"mask", "annotation_mask", "prediction_mask"}


def mask_for(db, user, ident, study_id):
    asset = owned(db, user, Asset, ident)
    if asset.study_id != study_id or asset.purpose not in MASK_PURPOSES or asset.status != "validated":
        raise HTTPException(422, "Choose a validated mask from this study")
    return asset


@router.get("/studies/{ident}/masks")
def mask_catalog(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    owned(db, user, Study, ident)
    rows = db.scalars(
        select(Asset)
        .where(Asset.study_id == ident, Asset.status == "validated", Asset.purpose.in_(MASK_PURPOSES))
        .order_by(Asset.created_at.desc())
        .limit(200)
    ).all()
    result = []
    for asset in rows:
        version = db.scalar(select(AnnotationVersion).where(AnnotationVersion.mask_asset_id == asset.id))
        prediction = db.scalar(select(Prediction).where(Prediction.mask_asset_id == asset.id))
        result.append(
            {
                "id": asset.id,
                "purpose": asset.purpose,
                "sha256": asset.sha256,
                "created_at": utc_time(asset.created_at),
                "annotation_version_id": version.id if version else None,
                "review_status": version.status if version else None,
                "prediction_id": prediction.id if prediction else None,
                "source": prediction.source
                if prediction
                else "human_annotation"
                if version
                else "synthetic_reference",
            }
        )
    return result


@router.get("/assets/{ident}/shape-profile")
def profile(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    asset = owned(db, user, Asset, ident)
    if asset.purpose not in MASK_PURPOSES or asset.status != "validated":
        raise HTTPException(422, "Shape analysis requires a validated binary mask")
    return {"mask_asset_id": ident, "mask_sha256": asset.sha256, **compute("shape", asset)}


class ComparisonInput(StrictModel):
    study_id: str
    first_asset_id: str
    second_asset_id: str


@router.post("/comparisons", status_code=201)
def create_comparison(payload: ComparisonInput, db: Session = Depends(get_db), user=Depends(current_user)):
    study = owned(db, user, Study, payload.study_id, "evaluation.run")
    first = mask_for(db, user, payload.first_asset_id, study.id)
    second = mask_for(db, user, payload.second_asset_id, study.id)
    if not same_grid(first.geometry, second.geometry):
        raise HTTPException(422, "Comparison requires matching voxel grids; register explicitly first")
    result = compute("agreement", first, second)
    result["checksums"] = {"first": first.sha256, "second": second.sha256}
    row = Comparison(project_id=study.project_id, **payload.model_dump(), result=result, created_by=user.id)
    db.add(row)
    db.flush()
    event(
        db,
        user,
        study,
        "comparison.created",
        {"comparison_id": row.id, "pipeline": result["pipeline_version"]},
    )
    db.commit()
    return serialize_comparison(row)


def serialize_comparison(row):
    return {
        "id": row.id,
        "study_id": row.study_id,
        "first_asset_id": row.first_asset_id,
        "second_asset_id": row.second_asset_id,
        "result": row.result,
        "created_at": utc_time(row.created_at),
    }


@router.get("/comparisons")
def comparisons(
    project_id: str,
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    from .security import membership

    membership(db, user, project_id)
    return [
        serialize_comparison(row)
        for row in db.scalars(
            select(Comparison)
            .where(Comparison.project_id == project_id)
            .order_by(Comparison.created_at.desc())
            .offset(offset)
            .limit(50)
        ).all()
    ]


@router.get("/comparisons/{ident}")
def comparison_detail(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    return serialize_comparison(owned(db, user, Comparison, ident))


class EvaluationInput(StrictModel):
    prediction_id: str
    reference_version_id: str
    snapshot_id: str
    purpose: Literal["validation", "held_out"]
    training_exclusion_confirmed: bool = False


def serialize_evaluation(row):
    return {
        "id": row.id,
        "study_id": row.study_id,
        "prediction_id": row.prediction_id,
        "reference_version_id": row.reference_version_id,
        "snapshot_id": row.snapshot_id,
        "purpose": row.purpose,
        "metrics": row.metrics,
        "provenance": row.provenance,
        "created_at": utc_time(row.created_at),
    }


@router.post("/evaluations", status_code=201)
def evaluate(payload: EvaluationInput, db: Session = Depends(get_db), user=Depends(current_user)):
    prediction = owned(db, user, Prediction, payload.prediction_id, "evaluation.run")
    study = db.get(Study, prediction.study_id)
    reference = owned(db, user, AnnotationVersion, payload.reference_version_id)
    snapshot = owned(db, user, DatasetSnapshot, payload.snapshot_id)
    if (
        reference.study_id != study.id
        or snapshot.project_id != study.project_id
        or reference.status != "approved"
    ):
        raise HTTPException(
            422, "Evaluation needs an approved reference from this study and a project snapshot"
        )
    case = next((case for case in snapshot.manifest["cases"] if case["study_id"] == study.id), None)
    expected_split = "test" if payload.purpose == "held_out" else "val"
    if not case or case["split"] != expected_split:
        raise HTTPException(422, "Snapshot must contain the study in the appropriate validation/test split")
    declared_inputs = prediction.provenance.get("input_sha256", {})
    if not declared_inputs or any(
        case["assets"].get(name, {}).get("sha256") != digest for name, digest in declared_inputs.items()
    ):
        raise HTTPException(422, "Prediction inputs must match the frozen snapshot checksums")
    if payload.purpose == "held_out" and (
        not payload.training_exclusion_confirmed or reference.method != "manual"
    ):
        raise HTTPException(
            422,
            "Held-out evaluation requires a manual independent reference and a training-exclusion attestation",
        )
    if reference.source_prediction_id == prediction.id:
        raise HTTPException(422, "A prediction cannot be evaluated against a reference derived from itself")
    if not prediction.mask_asset_id:
        raise HTTPException(422, "Dry runs without a mask cannot be evaluated")
    first = mask_for(db, user, prediction.mask_asset_id, study.id)
    second = mask_for(db, user, reference.mask_asset_id, study.id)
    if not same_grid(first.geometry, second.geometry):
        raise HTTPException(422, "Evaluation grids must match exactly")
    metrics = compute("agreement", first, second)
    provenance = {
        "prediction_source": prediction.source,
        "synthetic_pipeline_check": prediction.source != "model_output" or study.is_demo,
        "prediction": prediction.provenance,
        "snapshot_sha256": snapshot.sha256,
        "reference_sha256": second.sha256,
        "prediction_sha256": first.sha256,
        "reference_method": reference.method,
        "reference_author_id": reference.author_id,
        "training_exclusion": "user_attested_not_independently_verified"
        if payload.training_exclusion_confirmed
        else "not_attested",
    }
    row = Evaluation(
        project_id=study.project_id,
        study_id=study.id,
        prediction_id=prediction.id,
        reference_version_id=reference.id,
        snapshot_id=snapshot.id,
        purpose=payload.purpose,
        metrics=metrics,
        provenance=provenance,
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    event(
        db, user, study, "evaluation.created", {"evaluation_id": row.id, "snapshot_sha256": snapshot.sha256}
    )
    db.commit()
    return serialize_evaluation(row)


@router.get("/evaluations")
def evaluations(
    project_id: str,
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    projects = select(Membership.project_id).where(Membership.user_id == user.id)
    from .security import membership

    membership(db, user, project_id)
    return [
        serialize_evaluation(row)
        for row in db.scalars(
            select(Evaluation)
            .where(Evaluation.project_id.in_(projects), Evaluation.project_id == project_id)
            .order_by(Evaluation.created_at.desc())
            .offset(offset)
            .limit(50)
        ).all()
    ]


@router.get("/evaluations/{ident}")
def evaluation_detail(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    return serialize_evaluation(owned(db, user, Evaluation, ident))


class ChallengeInput(StrictModel):
    study_id: str
    sequence: Literal["DWI", "ADC", "FLAIR"]
    recipe: Literal["rician_noise", "gaussian_noise", "motion_ghosting", "bias_field", "thick_slice"]
    parameters: dict = {}
    seed: int = 42


def serialize_challenge(row, db, user):
    input_asset = db.get(Asset, row.input_asset_id)
    variant_asset = db.get(Asset, row.variant_asset_id)
    return {
        "id": row.id,
        "project_id": row.project_id,
        "study_id": row.study_id,
        "sequence": row.sequence,
        "input_asset_id": row.input_asset_id,
        "variant_asset_id": row.variant_asset_id,
        "parameters": row.parameters,
        "created_by": row.created_by,
        "created_at": utc_time(row.created_at),
        "input_url": asset_link(input_asset, user) if input_asset else None,
        "variant_url": asset_link(variant_asset, user) if variant_asset else None,
        "input_sha256": input_asset.sha256 if input_asset else None,
        "variant_sha256": variant_asset.sha256 if variant_asset else None,
    }


@router.post("/challenges", status_code=201)
def create_challenge(payload: ChallengeInput, db: Session = Depends(get_db), user=Depends(current_user)):
    study = owned(db, user, Study, payload.study_id, "evaluation.run")
    series = db.scalar(
        select(Series).where(Series.study_id == study.id, Series.sequence_type == payload.sequence)
    )
    if not series:
        raise HTTPException(422, f"Sequence {payload.sequence} is not available in this study")
    input_asset = owned(db, user, Asset, series.asset_id)
    if input_asset.status != "validated":
        raise HTTPException(422, "Input sequence asset must be validated")

    result, variant_bytes = compute_challenge(
        input_asset, payload.recipe, payload.parameters, payload.seed
    )
    variant_key = (
        f"projects/{study.project_id}/studies/{study.id}/challenges/{payload.sequence.lower()}-"
        f"{result['variant_sha256'][:16]}.nii.gz"
    )
    variant_asset = db.scalar(select(Asset).where(Asset.storage_key == variant_key))
    if not variant_asset:
        storage.put(variant_key, variant_bytes)
        variant_asset = Asset(
            project_id=study.project_id,
            study_id=study.id,
            storage_key=variant_key,
            purpose="challenge_variant",
            sequence=payload.sequence,
            size_bytes=len(variant_bytes),
            sha256=result["variant_sha256"],
            status="validated",
            geometry=result["geometry"],
        )
        db.add(variant_asset)
        db.flush()

    row = Challenge(
        project_id=study.project_id,
        study_id=study.id,
        sequence=payload.sequence,
        input_asset_id=input_asset.id,
        variant_asset_id=variant_asset.id,
        parameters=result,
        created_by=user.id,
    )
    db.add(row)
    db.flush()
    event(
        db,
        user,
        study,
        "challenge.created",
        {
            "challenge_id": row.id,
            "recipe": payload.recipe,
            "sequence": payload.sequence,
            "psnr_db": result.get("psnr_db"),
            "seed": payload.seed,
        },
    )
    db.commit()
    return serialize_challenge(row, db, user)


@router.get("/challenges")
def challenges(
    project_id: str,
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    from .security import membership

    membership(db, user, project_id)
    return [
        serialize_challenge(row, db, user)
        for row in db.scalars(
            select(Challenge)
            .where(Challenge.project_id == project_id)
            .order_by(Challenge.created_at.desc())
            .offset(offset)
            .limit(50)
        ).all()
    ]


@router.get("/studies/{ident}/challenges")
def study_challenges(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    study = owned(db, user, Study, ident)
    return [
        serialize_challenge(row, db, user)
        for row in db.scalars(
            select(Challenge)
            .where(Challenge.study_id == study.id)
            .order_by(Challenge.created_at.desc())
            .limit(50)
        ).all()
    ]


@router.get("/challenges/{ident}")
def challenge_detail(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    row = owned(db, user, Challenge, ident)
    return serialize_challenge(row, db, user)

