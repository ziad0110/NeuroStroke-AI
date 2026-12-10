from datetime import datetime, timezone
import hashlib
from typing import Literal
from uuid import uuid4
import numpy as np

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from .adapters import InferenceInput, adapter_for
from .contracts import AdapterError, StrictModel, same_grid, validate_output
from .db import SessionLocal, get_db
from .job_engine import dispatch_experiment_run
from .models import Asset, Audit, Job, Membership, ModelVersion, Prediction, Series, Study
from .neuro_symbolic import interpret_lesion_evidence
from .research_core import (
    asset_link,
    event,
    generated_phantom,
    input_assets,
    measurement_for,
    owned,
    store_image,
    utc_time,
)
from .research_models import (
    Annotation,
    AnnotationVersion,
    Challenge,
    Comparison,
    DatasetSnapshot,
    Evaluation,
    Experiment,
    ExperimentRun,
    PreprocessingRun,
    TemporalAnalysis,
    TrustMapRun,
)
from .science_runner import (
    compute,
    compute_challenge,
    compute_mask_inverse_mapping,
    compute_preprocessing,
    compute_temporal_evolution,
    compute_trustmap,
)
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


class NeuroSymbolicInput(StrictModel):
    mask_asset_id: str | None = None
    prediction_id: str | None = None
    recent_tia_or_stroke_1m: bool = False
    stroke_etiology: Literal[
        "undetermined", "small_vessel", "cardioembolic", "uncommon_high_risk", "large_artery_atherosclerosis"
    ] = "undetermined"
    multiple_vascular_circulations: bool = False
    infarcts_different_ages: bool = False
    isolated_cortical_infarct: bool = False
    multiple_acute_infarcts: bool | None = None


@router.get("/studies/{ident}/neuro-symbolic")
def study_neuro_symbolic_get(
    ident: str,
    mask_asset_id: str | None = None,
    prediction_id: str | None = None,
    recent_tia_or_stroke_1m: bool = False,
    stroke_etiology: Literal[
        "undetermined", "small_vessel", "cardioembolic", "uncommon_high_risk", "large_artery_atherosclerosis"
    ] = "undetermined",
    multiple_vascular_circulations: bool = False,
    infarcts_different_ages: bool = False,
    isolated_cortical_infarct: bool = False,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    payload = NeuroSymbolicInput(
        mask_asset_id=mask_asset_id,
        prediction_id=prediction_id,
        recent_tia_or_stroke_1m=recent_tia_or_stroke_1m,
        stroke_etiology=stroke_etiology,
        multiple_vascular_circulations=multiple_vascular_circulations,
        infarcts_different_ages=infarcts_different_ages,
        isolated_cortical_infarct=isolated_cortical_infarct,
    )
    return study_neuro_symbolic(ident, payload=payload, db=db, user=user)


@router.post("/studies/{ident}/neuro-symbolic")
def study_neuro_symbolic(
    ident: str,
    payload: NeuroSymbolicInput | None = None,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    study = owned(db, user, Study, ident)
    req = payload or NeuroSymbolicInput()
    mask = None
    if req.prediction_id:
        pred = owned(db, user, Prediction, req.prediction_id)
        if pred.study_id != study.id:
            raise HTTPException(422, "Prediction must belong to this study")
        mask = db.get(Asset, pred.mask_asset_id) if pred.mask_asset_id else None
    elif req.mask_asset_id:
        mask = mask_for(db, user, req.mask_asset_id, study.id)
    else:
        mask = db.scalar(
            select(Asset)
            .where(Asset.study_id == study.id, Asset.purpose.in_(MASK_PURPOSES), Asset.status == "validated")
            .order_by(Asset.created_at.desc())
        )
    measured = measurement_for(db, mask) if mask else None
    clinical = req.model_dump(exclude={"mask_asset_id", "prediction_id"}, exclude_none=True)
    return {
        "study_id": study.id,
        "study_code": study.study_code,
        **interpret_lesion_evidence(measured, clinical=clinical, is_demo=study.is_demo),
    }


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

    result, variant_bytes = compute_challenge(input_asset, payload.recipe, payload.parameters, payload.seed)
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


class ChallengeRobustnessInput(StrictModel):
    model_version_id: str
    reference_mask_asset_id: str | None = None


@router.post("/challenges/{ident}/evaluate", status_code=201)
def evaluate_challenge_robustness(
    ident: str,
    payload: ChallengeRobustnessInput,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    challenge = owned(db, user, Challenge, ident, "evaluation.run")
    study = db.get(Study, challenge.study_id)
    model = owned(db, user, ModelVersion, payload.model_version_id)
    if model.project_id != challenge.project_id:
        raise HTTPException(422, "Model version must belong to the same project")
    if model.adapter == "mock":
        raise HTTPException(
            422,
            "Mock dry-run adapter produces no segmentation mask; choose an active HTTP model or fixture adapter",
        )
    if model.status != "ready":
        raise HTTPException(422, "Model version must be in 'ready' status to run robustness evaluation")

    required = list(model.required_sequences or [])
    if challenge.sequence not in required:
        raise HTTPException(
            422,
            f"Challenge perturbs {challenge.sequence}, which is not in this model's required sequences ({required})",
        )

    orig_assets = input_assets(db, study)
    missing = [seq for seq in required if seq not in orig_assets]
    if missing:
        raise HTTPException(422, f"Study is missing required MRI sequences: {', '.join(missing)}")

    variant_asset = db.get(Asset, challenge.variant_asset_id)
    if not variant_asset or variant_asset.status != "validated":
        raise HTTPException(422, "Challenge variant asset is unavailable")

    # Build perturbed input sequence dictionary substituting only the perturbed sequence
    seq_bytes: dict[str, bytes] = {}
    seq_geom: dict[str, dict] = {}
    seq_sha: dict[str, str] = {}
    for seq in required:
        src = variant_asset if seq == challenge.sequence else orig_assets[seq]
        raw = storage.get(src.storage_key)
        if hashlib.sha256(raw).hexdigest() != src.sha256:
            raise HTTPException(409, f"Stored checksum mismatch for {seq}")
        seq_bytes[seq] = raw
        seq_geom[seq] = src.geometry
        seq_sha[seq] = src.sha256

    reference_geom = next(iter(seq_geom.values()))
    if not all(same_grid(reference_geom, g) for g in seq_geom.values()):
        raise HTTPException(422, "Input and challenge variant grids must match exactly")

    req = InferenceInput(
        sequences=seq_bytes,
        geometry=seq_geom,
        model_version=model.id,
        is_synthetic=generated_phantom(db, study),
        study_id=study.id,
        job_id=f"challenge-{challenge.id}-{uuid4().hex[:8]}",
        profile=model.profile,
        input_sha256=seq_sha,
        weights_sha256=model.weights_sha256,
    )

    try:
        pred_result = adapter_for(model.adapter).predict(req)
    except AdapterError as exc:
        raise HTTPException(422, f"Model robustness inference failed ({exc.code}): {exc.message}") from exc

    mask_bytes = pred_result.get("mask")
    if not mask_bytes:
        raise HTTPException(422, "Model adapter did not return a binary segmentation mask")

    try:
        mask_image, mask_geom = validate_output(mask_bytes, reference_geom, probability=False)
    except AdapterError as exc:
        raise HTTPException(422, f"Returned mask failed validation ({exc.code}): {exc.message}") from exc

    perturbed_mask_key = (
        f"projects/{study.project_id}/studies/{study.id}/challenges/masks/"
        f"{challenge.id[:8]}-{model.id[:8]}-{uuid4().hex[:8]}.nii.gz"
    )
    wrote_mask = False
    try:
        perturbed_mask_asset = store_image(
            db,
            study,
            mask_image,
            mask_geom,
            perturbed_mask_key,
            "challenge_mask",
            "synthetic_fixture" if model.adapter == "fixture" else "model_output",
        )
        wrote_mask = True

        # Find baseline prediction mask for this model on this study (if any)
        baseline_pred = db.scalar(
            select(Prediction)
            .join(Job, Job.id == Prediction.inference_job_id)
            .where(
                Prediction.study_id == study.id,
                Job.model_version_id == model.id,
                Prediction.mask_asset_id.is_not(None),
            )
            .order_by(Prediction.created_at.desc())
        )
        baseline_mask_asset = (
            db.get(Asset, baseline_pred.mask_asset_id)
            if baseline_pred and baseline_pred.mask_asset_id
            else None
        )

        # Resolve ground-truth / reference mask if requested or available
        ref_asset = None
        if payload.reference_mask_asset_id:
            ref_asset = mask_for(db, user, payload.reference_mask_asset_id, study.id)
        else:
            approved_ref = db.scalar(
                select(AnnotationVersion)
                .where(AnnotationVersion.study_id == study.id, AnnotationVersion.status == "approved")
                .order_by(AnnotationVersion.created_at.desc())
            )
            if approved_ref:
                ref_asset = db.get(Asset, approved_ref.mask_asset_id)
            elif study.is_demo:
                ref_asset = db.scalar(
                    select(Asset).where(
                        Asset.study_id == study.id,
                        Asset.purpose == "mask",
                        Asset.status == "validated",
                    )
                )

        stability_metrics = (
            compute("agreement", perturbed_mask_asset, baseline_mask_asset)
            if baseline_mask_asset and same_grid(perturbed_mask_asset.geometry, baseline_mask_asset.geometry)
            else None
        )
        perturbed_vs_ref = (
            compute("agreement", perturbed_mask_asset, ref_asset)
            if ref_asset and same_grid(perturbed_mask_asset.geometry, ref_asset.geometry)
            else None
        )
        baseline_vs_ref = (
            compute("agreement", baseline_mask_asset, ref_asset)
            if (
                baseline_mask_asset
                and ref_asset
                and same_grid(baseline_mask_asset.geometry, ref_asset.geometry)
            )
            else None
        )

        dice_drop = None
        if (
            baseline_vs_ref
            and perturbed_vs_ref
            and baseline_vs_ref.get("dice") is not None
            and perturbed_vs_ref.get("dice") is not None
        ):
            dice_drop = round(float(baseline_vs_ref["dice"] - perturbed_vs_ref["dice"]), 4)

        hd95_delta = None
        if (
            baseline_vs_ref
            and perturbed_vs_ref
            and baseline_vs_ref.get("hd95_mm") is not None
            and perturbed_vs_ref.get("hd95_mm") is not None
        ):
            hd95_delta = round(float(perturbed_vs_ref["hd95_mm"] - baseline_vs_ref["hd95_mm"]), 4)

        robustness_entry = {
            "id": str(uuid4()),
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "model_version_id": model.id,
            "model_name": model.name,
            "model_version": model.version,
            "adapter": model.adapter,
            "is_synthetic_adapter": model.adapter != "http",
            "perturbed_mask_asset_id": perturbed_mask_asset.id,
            "perturbed_mask_sha256": perturbed_mask_asset.sha256,
            "baseline_mask_asset_id": baseline_mask_asset.id if baseline_mask_asset else None,
            "reference_mask_asset_id": ref_asset.id if ref_asset else None,
            "baseline_vs_perturbed": {
                "dice": stability_metrics["dice"],
                "iou": stability_metrics["iou"],
                "hd95_mm": stability_metrics["hd95_mm"],
                "volume_drift_ml": stability_metrics["signed_volume_difference_ml"],
            }
            if stability_metrics
            else None,
            "perturbed_vs_reference": {
                "dice": perturbed_vs_ref["dice"],
                "iou": perturbed_vs_ref["iou"],
                "hd95_mm": perturbed_vs_ref["hd95_mm"],
                "volume_difference_ml": perturbed_vs_ref["absolute_volume_difference_ml"],
            }
            if perturbed_vs_ref
            else None,
            "baseline_vs_reference": {
                "dice": baseline_vs_ref["dice"],
                "iou": baseline_vs_ref["iou"],
                "hd95_mm": baseline_vs_ref["hd95_mm"],
            }
            if baseline_vs_ref
            else None,
            "dice_drop": dice_drop,
            "hd95_delta_mm": hd95_delta,
            "note": (
                "Synthetic fixture adapter returns a constant phantom mask invariant to image perturbations; "
                "connect an active HTTP model service to measure real AI robustness."
                if model.adapter == "fixture"
                else "Measured by executing the registered model service directly on the perturbed MRI volume."
            ),
        }

        updated_params = dict(challenge.parameters or {})
        runs = list(updated_params.get("robustness_runs", []))
        runs.insert(0, robustness_entry)
        updated_params["robustness_runs"] = runs[:20]
        challenge.parameters = updated_params
        flag_modified(challenge, "parameters")

        event(
            db,
            user,
            study,
            "challenge.robustness_evaluated",
            {
                "challenge_id": challenge.id,
                "model_version_id": model.id,
                "adapter": model.adapter,
                "dice_drop": dice_drop,
                "perturbed_dice": perturbed_vs_ref["dice"] if perturbed_vs_ref else None,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        if wrote_mask:
            storage.delete(perturbed_mask_key)
        raise

    return {
        "challenge": serialize_challenge(challenge, db, user),
        "robustness": robustness_entry,
    }


def aggregate_case_metrics(case_results):
    evaluated = [c for c in case_results if c.get("status") == "evaluated"]
    dice_vals = [c["dice"] for c in evaluated if c.get("dice") is not None]
    iou_vals = [c["iou"] for c in evaluated if c.get("iou") is not None]
    hd95_vals = [c["hd95_mm"] for c in evaluated if c.get("hd95_mm") is not None]
    vol_vals = [c["volume_difference_ml"] for c in evaluated if c.get("volume_difference_ml") is not None]

    def stats(arr):
        if not arr:
            return {"mean": None, "std": None, "median": None, "iqr": None, "min": None, "max": None}
        a = np.array(arr, dtype=float)
        return {
            "mean": round(float(np.mean(a)), 4),
            "std": round(float(np.std(a)), 4),
            "median": round(float(np.median(a)), 4),
            "iqr": round(float(np.percentile(a, 75) - np.percentile(a, 25)), 4),
            "min": round(float(np.min(a)), 4),
            "max": round(float(np.max(a)), 4),
        }

    return {
        "case_count": len(case_results),
        "evaluated_count": len(evaluated),
        "dice": stats(dice_vals),
        "iou": stats(iou_vals),
        "hd95_mm": stats(hd95_vals),
        "volume_error_ml": stats(vol_vals),
        "success_rate_above_70": round(float(sum(1 for d in dice_vals if d >= 0.70) / len(dice_vals)), 4)
        if dice_vals
        else 0.0,
    }


def serialize_experiment(row, db):
    snapshot = db.get(DatasetSnapshot, row.snapshot_id)
    runs_count = (
        db.scalar(
            select(func.count()).select_from(ExperimentRun).where(ExperimentRun.experiment_id == row.id)
        )
        or 0
    )
    return {
        "id": row.id,
        "project_id": row.project_id,
        "name": row.name,
        "objective": row.objective,
        "snapshot_id": row.snapshot_id,
        "snapshot_sha256": snapshot.sha256 if snapshot else None,
        "runs_count": runs_count,
        "created_by": row.created_by,
        "created_at": utc_time(row.created_at),
    }


def serialize_experiment_run(row, db):
    model = db.get(ModelVersion, row.model_version_id)
    experiment = db.get(Experiment, row.experiment_id)
    return {
        "id": row.id,
        "project_id": row.project_id,
        "experiment_id": row.experiment_id,
        "experiment_name": experiment.name if experiment else None,
        "snapshot_id": experiment.snapshot_id if experiment else None,
        "model_version_id": row.model_version_id,
        "model_name": model.name if model else None,
        "model_version": model.version if model else None,
        "adapter": model.adapter if model else None,
        "split": row.split,
        "status": row.status,
        "parameters": row.parameters,
        "aggregated_metrics": row.aggregated_metrics,
        "case_results": row.case_results,
        "provenance": row.provenance,
        "created_by": row.created_by,
        "created_at": utc_time(row.created_at),
    }


class ExperimentInput(StrictModel):
    name: str = Field(min_length=2, max_length=160)
    objective: str | None = Field(default=None, max_length=1024)
    snapshot_id: str


class ExperimentRunInput(StrictModel):
    model_version_id: str
    split: Literal["val", "test"] = "val"
    parameters: dict = {}
    training_exclusion_confirmed: bool = False
    async_mode: bool = False


@router.post("/experiments", status_code=201)
def create_experiment(payload: ExperimentInput, db: Session = Depends(get_db), user=Depends(current_user)):
    snapshot = owned(db, user, DatasetSnapshot, payload.snapshot_id, "dataset.write")
    experiment = Experiment(
        project_id=snapshot.project_id,
        name=payload.name,
        objective=payload.objective,
        snapshot_id=snapshot.id,
        created_by=user.id,
    )
    db.add(experiment)
    db.flush()
    db.add(
        Audit(
            project_id=snapshot.project_id,
            actor_id=user.id,
            action="experiment.created",
            entity_id=experiment.id,
            detail={"name": experiment.name, "snapshot_id": snapshot.id},
        )
    )
    db.commit()
    return serialize_experiment(experiment, db)


@router.get("/experiments")
def list_experiments(
    project_id: str,
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    from .security import membership

    membership(db, user, project_id)
    return [
        serialize_experiment(row, db)
        for row in db.scalars(
            select(Experiment)
            .where(Experiment.project_id == project_id)
            .order_by(Experiment.created_at.desc())
            .offset(offset)
            .limit(50)
        ).all()
    ]


@router.get("/experiments/leaderboard")
def experiment_leaderboard(
    snapshot_id: str,
    split: Literal["val", "test"] = "val",
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    snapshot = owned(db, user, DatasetSnapshot, snapshot_id)
    runs = db.scalars(
        select(ExperimentRun)
        .join(Experiment, Experiment.id == ExperimentRun.experiment_id)
        .where(
            Experiment.snapshot_id == snapshot.id,
            ExperimentRun.split == split,
            ExperimentRun.status == "completed",
        )
        .order_by(ExperimentRun.created_at.desc())
        .limit(100)
    ).all()
    serialized = [serialize_experiment_run(r, db) for r in runs]
    serialized.sort(
        key=lambda item: (
            item.get("aggregated_metrics", {}).get("dice", {}).get("mean")
            if item.get("aggregated_metrics", {}).get("dice", {}).get("mean") is not None
            else -1.0
        ),
        reverse=True,
    )
    return {
        "snapshot_id": snapshot.id,
        "snapshot_sha256": snapshot.sha256,
        "split": split,
        "leaderboard": serialized,
    }


@router.get("/experiments/{ident}")
def experiment_detail(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    row = owned(db, user, Experiment, ident)
    return serialize_experiment(row, db)


@router.get("/experiments/{ident}/runs")
def experiment_runs(
    ident: str,
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    experiment = owned(db, user, Experiment, ident)
    return [
        serialize_experiment_run(r, db)
        for r in db.scalars(
            select(ExperimentRun)
            .where(ExperimentRun.experiment_id == experiment.id)
            .order_by(ExperimentRun.created_at.desc())
            .offset(offset)
            .limit(50)
        ).all()
    ]


def _evaluate_snapshot_cases(db, experiment, model_version, snapshot, split, training_exclusion_confirmed):
    split_cases = [c for c in snapshot.manifest.get("cases", []) if c.get("split") == split]
    case_results = []
    synthetic_self_checks = 0

    for c in split_cases:
        study = db.get(Study, c["study_id"])
        if not study or study.project_id != experiment.project_id:
            continue

        pred_mask_id = None
        pred = db.scalar(
            select(Prediction)
            .join(Job, Job.id == Prediction.inference_job_id)
            .where(
                Prediction.study_id == study.id,
                Job.model_version_id == model_version.id,
                Prediction.mask_asset_id.is_not(None),
            )
            .order_by(Prediction.created_at.desc())
        )
        if pred:
            pred_mask_id = pred.mask_asset_id
        elif model_version.adapter == "fixture" and study.is_demo:
            demo_pred_mask = db.scalar(
                select(Asset).where(
                    Asset.study_id == study.id,
                    Asset.purpose == "mask",
                    Asset.sequence == "MASK",
                    Asset.status == "validated",
                )
            )
            if demo_pred_mask:
                pred_mask_id = demo_pred_mask.id

        ref_mask_id = None
        ref_ver = db.scalar(
            select(AnnotationVersion)
            .join(Annotation, Annotation.id == AnnotationVersion.annotation_id)
            .where(
                Annotation.study_id == study.id,
                AnnotationVersion.status == "approved",
            )
            .order_by(AnnotationVersion.created_at.desc())
        )
        if ref_ver:
            ref_mask_id = ref_ver.mask_asset_id
        elif study.is_demo:
            demo_ref = db.scalar(
                select(Asset).where(
                    Asset.study_id == study.id,
                    Asset.purpose.in_(["mask", "annotation_mask"]),
                    Asset.status == "validated",
                )
            )
            if demo_ref:
                ref_mask_id = demo_ref.id

        if pred_mask_id and ref_mask_id:
            first = db.get(Asset, pred_mask_id)
            second = db.get(Asset, ref_mask_id)
            valid_pair = (
                first
                and second
                and first.project_id == experiment.project_id
                and second.project_id == experiment.project_id
                and first.study_id == study.id
                and second.study_id == study.id
                and first.purpose in MASK_PURPOSES
                and second.purpose in MASK_PURPOSES
                and first.status == "validated"
                and second.status == "validated"
            )
            if valid_pair and same_grid(first.geometry, second.geometry):
                metrics = compute("agreement", first, second)
                is_self_check = first.id == second.id or (model_version.adapter != "http" and study.is_demo)
                if is_self_check:
                    synthetic_self_checks += 1
                case_results.append(
                    {
                        "study_id": study.id,
                        "study_code": study.study_code,
                        "subject_code": study.subject_code,
                        "split": split,
                        "status": "evaluated",
                        "is_synthetic_self_check": is_self_check,
                        "prediction_asset_id": first.id,
                        "reference_asset_id": second.id,
                        "dice": metrics.get("dice"),
                        "iou": metrics.get("iou"),
                        "hd95_mm": metrics.get("hd95_mm"),
                        "volume_difference_ml": metrics.get("absolute_volume_difference_ml"),
                        "first_volume_ml": metrics.get("first_volume_ml"),
                        "second_volume_ml": metrics.get("second_volume_ml"),
                    }
                )
            else:
                case_results.append(
                    {
                        "study_id": study.id,
                        "study_code": study.study_code,
                        "subject_code": study.subject_code,
                        "split": split,
                        "status": "grid_mismatch",
                        "metrics": None,
                    }
                )
        else:
            case_results.append(
                {
                    "study_id": study.id,
                    "study_code": study.study_code,
                    "subject_code": study.subject_code,
                    "split": split,
                    "status": "pending_reference" if not ref_mask_id else "pending_prediction",
                    "metrics": None,
                }
            )

    aggregated = aggregate_case_metrics(case_results)
    provenance = {
        "snapshot_sha256": snapshot.sha256,
        "model_version": model_version.version,
        "model_name": model_version.name,
        "model_adapter": model_version.adapter,
        "weights_sha256": model_version.weights_sha256,
        "split": split,
        "training_exclusion_confirmed": training_exclusion_confirmed,
        "synthetic_self_reference_check": synthetic_self_checks > 0,
        "synthetic_self_reference_cases": synthetic_self_checks,
        "executed_at": datetime.now(timezone.utc).isoformat(),
    }
    return aggregated, case_results, provenance


def execute_experiment_run_by_id(run_id: str):
    """Background worker entrypoint for asynchronous batch benchmark runs."""
    with SessionLocal() as db:
        run = db.get(ExperimentRun, run_id)
        if not run or run.status not in {"queued", "running"}:
            return
        run.status = "running"
        db.commit()
        try:
            experiment = db.get(Experiment, run.experiment_id)
            model_version = db.get(ModelVersion, run.model_version_id)
            snapshot = db.get(DatasetSnapshot, experiment.snapshot_id) if experiment else None
            if not experiment or not model_version or not snapshot:
                raise RuntimeError("Experiment benchmark references are missing")
            training_exclusion = bool((run.provenance or {}).get("training_exclusion_confirmed", False))
            aggregated, case_results, provenance = _evaluate_snapshot_cases(
                db, experiment, model_version, snapshot, run.split, training_exclusion
            )
            provenance["execution_mode"] = "async"
            run.aggregated_metrics = aggregated
            run.case_results = case_results
            run.provenance = provenance
            run.status = "completed"
            db.add(
                Audit(
                    project_id=experiment.project_id,
                    actor_id=run.created_by,
                    action="experiment_run.completed",
                    entity_id=run.id,
                    detail={
                        "run_id": run.id,
                        "experiment_id": experiment.id,
                        "model_version_id": model_version.id,
                        "split": run.split,
                        "dice_mean": aggregated["dice"]["mean"],
                        "case_count": aggregated["case_count"],
                        "execution_mode": "async",
                    },
                )
            )
            db.commit()
        except Exception as exc:
            db.rollback()
            failed = db.get(ExperimentRun, run_id)
            if failed:
                failed.status = "failed"
                failed.provenance = {
                    **(failed.provenance or {}),
                    "error": str(exc)[:240],
                    "failed_at": datetime.now(timezone.utc).isoformat(),
                }
                flag_modified(failed, "provenance")
                db.commit()


@router.post("/experiments/{ident}/runs", status_code=201)
def run_experiment(
    ident: str,
    payload: ExperimentRunInput,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    experiment = owned(db, user, Experiment, ident, "evaluation.run")
    model_version = owned(db, user, ModelVersion, payload.model_version_id)
    if model_version.project_id != experiment.project_id:
        raise HTTPException(422, "Model version must belong to the same project")

    snapshot = db.get(DatasetSnapshot, experiment.snapshot_id)
    if not snapshot:
        raise HTTPException(404, "Dataset snapshot not found")

    split_cases = [c for c in snapshot.manifest.get("cases", []) if c.get("split") == payload.split]
    if not split_cases:
        raise HTTPException(422, f"No cases found in split '{payload.split}' in this snapshot")

    if payload.split == "test" and not payload.training_exclusion_confirmed:
        raise HTTPException(422, "Held-out test evaluation requires training_exclusion_confirmed attestation")

    # Automatically dispatch asynchronously for large cohorts (>10 cases) or when requested explicitly.
    use_async = payload.async_mode or len(split_cases) > 10
    if use_async:
        run = ExperimentRun(
            project_id=experiment.project_id,
            experiment_id=experiment.id,
            model_version_id=model_version.id,
            split=payload.split,
            parameters=payload.parameters,
            code_commit=model_version.source_revision,
            status="queued",
            aggregated_metrics=aggregate_case_metrics([]),
            case_results=[],
            provenance={
                "snapshot_sha256": snapshot.sha256,
                "model_version": model_version.version,
                "model_name": model_version.name,
                "model_adapter": model_version.adapter,
                "weights_sha256": model_version.weights_sha256,
                "split": payload.split,
                "training_exclusion_confirmed": payload.training_exclusion_confirmed,
                "execution_mode": "async",
                "queued_at": datetime.now(timezone.utc).isoformat(),
            },
            created_by=user.id,
        )
        db.add(run)
        db.flush()
        db.add(
            Audit(
                project_id=experiment.project_id,
                actor_id=user.id,
                action="experiment_run.queued",
                entity_id=run.id,
                detail={
                    "run_id": run.id,
                    "experiment_id": experiment.id,
                    "model_version_id": model_version.id,
                    "split": payload.split,
                    "case_count": len(split_cases),
                },
            )
        )
        db.commit()
        dispatch_experiment_run(run.id)
        return serialize_experiment_run(run, db)

    aggregated, case_results, provenance = _evaluate_snapshot_cases(
        db,
        experiment,
        model_version,
        snapshot,
        payload.split,
        payload.training_exclusion_confirmed,
    )
    provenance["execution_mode"] = "sync"

    run = ExperimentRun(
        project_id=experiment.project_id,
        experiment_id=experiment.id,
        model_version_id=model_version.id,
        split=payload.split,
        parameters=payload.parameters,
        code_commit=model_version.source_revision,
        status="completed",
        aggregated_metrics=aggregated,
        case_results=case_results,
        provenance=provenance,
        created_by=user.id,
    )
    db.add(run)
    db.flush()
    db.add(
        Audit(
            project_id=experiment.project_id,
            actor_id=user.id,
            action="experiment_run.completed",
            entity_id=run.id,
            detail={
                "run_id": run.id,
                "experiment_id": experiment.id,
                "model_version_id": model_version.id,
                "split": payload.split,
                "dice_mean": aggregated["dice"]["mean"],
                "case_count": aggregated["case_count"],
                "execution_mode": "sync",
            },
        )
    )
    db.commit()
    return serialize_experiment_run(run, db)


@router.get("/experiment-runs/{ident}")
def experiment_run_detail(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    row = owned(db, user, ExperimentRun, ident)
    return serialize_experiment_run(row, db)


def serialize_preprocessing_run(row: PreprocessingRun, db: Session, user):
    input_asset = db.get(Asset, row.input_asset_id)
    output_asset = db.get(Asset, row.output_asset_id)
    mask_asset = db.get(Asset, row.mask_asset_id) if row.mask_asset_id else None
    return {
        "id": row.id,
        "project_id": row.project_id,
        "study_id": row.study_id,
        "sequence": row.sequence,
        "pipeline_name": row.pipeline_name,
        "pipeline_version": row.pipeline_version,
        "config": row.config,
        "inverse_transform_metadata": row.inverse_transform_metadata,
        "qc_metrics": row.qc_metrics,
        "status": row.status,
        "created_by": row.created_by,
        "created_at": utc_time(row.created_at),
        "input_asset_id": row.input_asset_id,
        "output_asset_id": row.output_asset_id,
        "mask_asset_id": row.mask_asset_id,
        "input_url": asset_link(input_asset, user) if input_asset else None,
        "output_url": asset_link(output_asset, user) if output_asset else None,
        "mask_url": asset_link(mask_asset, user) if mask_asset else None,
        "output_sha256": output_asset.sha256 if output_asset else None,
        "mask_sha256": mask_asset.sha256 if mask_asset else None,
    }


class PreprocessingInput(StrictModel):
    sequence: Literal["DWI", "ADC", "FLAIR"]
    pipeline_name: str = "Isotropic Resampling & Skull Strip"
    resample: bool = True
    target_spacing: list[float] = [1.0, 1.0, 1.0]
    skull_strip: bool = True
    intensity_norm: Literal["z_score", "min_max", "percentile_clip", "none"] = "z_score"


@router.post("/studies/{ident}/preprocessing", status_code=201)
def run_study_preprocessing(
    ident: str,
    payload: PreprocessingInput,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    study = owned(db, user, Study, ident, "evaluation.run")
    series = db.scalar(
        select(Series).where(Series.study_id == study.id, Series.sequence_type == payload.sequence)
    )
    if not series:
        raise HTTPException(422, f"Sequence {payload.sequence} is not available in this study")
    input_asset = owned(db, user, Asset, series.asset_id)
    if input_asset.status != "validated":
        raise HTTPException(422, "Input sequence asset must be validated")

    config = {
        "resample": payload.resample,
        "target_spacing": payload.target_spacing,
        "skull_strip": payload.skull_strip,
        "intensity_norm": payload.intensity_norm,
    }

    result, output_bytes, mask_bytes = compute_preprocessing(input_asset, config)

    output_key = (
        f"projects/{study.project_id}/studies/{study.id}/preprocessing/{payload.sequence.lower()}-"
        f"{result['output_sha256'][:16]}.nii.gz"
    )
    output_asset = db.scalar(select(Asset).where(Asset.storage_key == output_key))
    if not output_asset:
        storage.put(output_key, output_bytes)
        output_asset = Asset(
            project_id=study.project_id,
            study_id=study.id,
            storage_key=output_key,
            purpose="preprocessed",
            sequence=payload.sequence,
            size_bytes=len(output_bytes),
            sha256=result["output_sha256"],
            status="validated",
            geometry=result["output_geometry"],
        )
        db.add(output_asset)
        db.flush()

    mask_asset = None
    if result["has_mask"] and mask_bytes:
        mask_key = (
            f"projects/{study.project_id}/studies/{study.id}/preprocessing/{payload.sequence.lower()}-brainmask-"
            f"{result['mask_sha256'][:16]}.nii.gz"
        )
        mask_asset = db.scalar(select(Asset).where(Asset.storage_key == mask_key))
        if not mask_asset:
            storage.put(mask_key, mask_bytes)
            mask_asset = Asset(
                project_id=study.project_id,
                study_id=study.id,
                storage_key=mask_key,
                purpose="brain_mask",
                sequence=payload.sequence,
                size_bytes=len(mask_bytes),
                sha256=result["mask_sha256"],
                status="validated",
                geometry=result["mask_geometry"],
            )
            db.add(mask_asset)
            db.flush()

    run = PreprocessingRun(
        project_id=study.project_id,
        study_id=study.id,
        sequence=payload.sequence,
        input_asset_id=input_asset.id,
        output_asset_id=output_asset.id,
        mask_asset_id=mask_asset.id if mask_asset else None,
        pipeline_name=payload.pipeline_name,
        pipeline_version="prep-v1",
        config=config,
        inverse_transform_metadata=result["inverse_metadata"],
        qc_metrics=result["qc_metrics"],
        status="completed",
        created_by=user.id,
    )
    db.add(run)
    db.flush()
    event(
        db,
        user,
        study,
        "preprocessing.executed",
        {
            "run_id": run.id,
            "sequence": payload.sequence,
            "pipeline_name": payload.pipeline_name,
            "inverse_verified": result["inverse_metadata"].get("inverse_transform_verified", False),
        },
    )
    db.commit()
    return serialize_preprocessing_run(run, db, user)


@router.get("/studies/{ident}/preprocessing")
def list_study_preprocessing(
    ident: str,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    study = owned(db, user, Study, ident)
    runs = db.scalars(
        select(PreprocessingRun)
        .where(PreprocessingRun.study_id == study.id)
        .order_by(PreprocessingRun.created_at.desc())
        .limit(50)
    ).all()
    return [serialize_preprocessing_run(r, db, user) for r in runs]


@router.get("/preprocessing/{ident}")
def get_preprocessing_run(
    ident: str,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    run = owned(db, user, PreprocessingRun, ident)
    return serialize_preprocessing_run(run, db, user)


class MapMaskInput(StrictModel):
    mask_asset_id: str


@router.post("/preprocessing/{ident}/map-mask", status_code=201)
def map_mask_back_to_native(
    ident: str,
    payload: MapMaskInput,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    run = owned(db, user, PreprocessingRun, ident, "evaluation.run")
    study = db.get(Study, run.study_id)
    mask_asset = owned(db, user, Asset, payload.mask_asset_id)
    if mask_asset.study_id != study.id or mask_asset.status != "validated":
        raise HTTPException(422, "Mask asset must belong to the same study and be validated")

    result, native_bytes = compute_mask_inverse_mapping(mask_asset, run.inverse_transform_metadata)

    native_key = (
        f"projects/{study.project_id}/studies/{study.id}/preprocessing/native-mapped-"
        f"{result['native_mask_sha256'][:16]}.nii.gz"
    )
    native_asset = db.scalar(select(Asset).where(Asset.storage_key == native_key))
    if not native_asset:
        storage.put(native_key, native_bytes)
        native_asset = Asset(
            project_id=study.project_id,
            study_id=study.id,
            storage_key=native_key,
            purpose="mask",
            sequence=run.sequence,
            size_bytes=len(native_bytes),
            sha256=result["native_mask_sha256"],
            status="validated",
            geometry=result["native_mask_geometry"],
        )
        db.add(native_asset)
        db.flush()

    event(
        db,
        user,
        study,
        "preprocessing.mask_mapped",
        {
            "run_id": run.id,
            "source_mask_id": mask_asset.id,
            "native_mask_id": native_asset.id,
            "native_voxel_count": result["native_voxel_count"],
        },
    )
    db.commit()
    return {
        "preprocessing_run_id": run.id,
        "native_mask_asset_id": native_asset.id,
        "native_mask_url": asset_link(native_asset, user),
        "native_mask_sha256": native_asset.sha256,
        "native_voxel_count": result["native_voxel_count"],
        "geometry": result["native_mask_geometry"],
        "inverse_verified": run.inverse_transform_metadata.get("inverse_transform_verified", True),
    }


def serialize_trustmap_run(run: TrustMapRun, user, db: Session):
    prob_asset = db.get(Asset, run.probability_asset_id)
    unc_asset = db.get(Asset, run.uncertainty_asset_id)
    ref_asset = db.get(Asset, run.reference_mask_asset_id) if run.reference_mask_asset_id else None
    return {
        "id": run.id,
        "study_id": run.study_id,
        "name": run.name,
        "method": run.method,
        "model_version_ids": run.model_version_ids,
        "reference_mask_asset_id": run.reference_mask_asset_id,
        "reference_mask_url": asset_link(ref_asset, user) if ref_asset else None,
        "probability_asset_id": run.probability_asset_id,
        "probability_url": asset_link(prob_asset, user) if prob_asset else None,
        "uncertainty_asset_id": run.uncertainty_asset_id,
        "uncertainty_url": asset_link(unc_asset, user) if unc_asset else None,
        "temperature": run.temperature,
        "calibration_metrics": run.calibration_metrics,
        "compartment_breakdown": run.compartment_breakdown,
        "provenance": run.provenance,
        "status": run.status,
        "created_at": utc_time(run.created_at),
        "created_by": run.created_by,
    }


class TrustMapInput(StrictModel):
    name: str = Field(default="TrustMap & Uncertainty Run", max_length=160)
    method: Literal["ensemble_variance", "temperature_scaling", "entropy", "mc_dropout"] = "ensemble_variance"
    prediction_ids: list[str] | None = None
    reference_mask_asset_id: str | None = None
    variance_threshold: float = Field(default=0.05, ge=0.001, le=0.5)
    entropy_threshold: float = Field(default=0.5, ge=0.1, le=1.0)
    num_bins: int = Field(default=10, ge=5, le=50)
    optimize_temperature: bool = True


@router.post("/studies/{ident}/trustmap", status_code=201)
def create_trustmap_run(
    ident: str,
    payload: TrustMapInput,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    study = owned(db, user, Study, ident, "evaluation.run")

    # Collect probability / mask input assets
    input_assets = []
    used_model_ids = []

    if payload.prediction_ids:
        for pid in payload.prediction_ids:
            pred = owned(db, user, Prediction, pid)
            if pred.study_id != study.id:
                raise HTTPException(422, "Prediction does not belong to this study")
            asset_id = pred.probability_asset_id or pred.mask_asset_id
            if asset_id:
                asset = db.get(Asset, asset_id)
                if asset and asset.status == "validated":
                    input_assets.append(asset)
                    job = db.scalar(select(Job).where(Job.id == pred.inference_job_id))
                    if job and job.model_version_id:
                        used_model_ids.append(job.model_version_id)
    else:
        # Auto-discover predictions for this study
        preds = db.scalars(
            select(Prediction).where(Prediction.study_id == study.id).order_by(Prediction.created_at.desc())
        ).all()
        for pred in preds:
            asset_id = pred.probability_asset_id or pred.mask_asset_id
            if asset_id:
                asset = db.get(Asset, asset_id)
                if asset and asset.status == "validated":
                    input_assets.append(asset)
                    job = db.scalar(select(Job).where(Job.id == pred.inference_job_id))
                    if job and job.model_version_id:
                        used_model_ids.append(job.model_version_id)

    if not input_assets:
        # Fallback to study validated masks if any exist
        masks = db.scalars(
            select(Asset)
            .where(Asset.study_id == study.id, Asset.purpose.in_(MASK_PURPOSES), Asset.status == "validated")
            .order_by(Asset.created_at.desc())
        ).all()
        if masks:
            input_assets.append(masks[0])

    if not input_assets:
        raise HTTPException(
            422,
            "Study requires at least one model prediction or mask to compute uncertainty and trust calibration",
        )

    ref_asset = None
    input_ids = {a.id for a in input_assets}
    if payload.reference_mask_asset_id:
        ref_asset = mask_for(db, user, payload.reference_mask_asset_id, study.id)
    elif payload.method == "temperature_scaling":
        # Prefer an approved independent annotation mask before falling back to any other validated mask.
        approved_ref = db.scalar(
            select(AnnotationVersion)
            .where(
                AnnotationVersion.study_id == study.id,
                AnnotationVersion.status == "approved",
                AnnotationVersion.mask_asset_id.notin_(input_ids),
            )
            .order_by(AnnotationVersion.created_at.desc())
        )
        if approved_ref:
            ref_asset = db.get(Asset, approved_ref.mask_asset_id)
        if not ref_asset:
            ref_asset = db.scalars(
                select(Asset)
                .where(
                    Asset.study_id == study.id,
                    Asset.purpose.in_(MASK_PURPOSES),
                    Asset.status == "validated",
                    Asset.id.notin_(input_ids),
                )
                .order_by(Asset.created_at.asc())
            ).first()
        if not ref_asset:
            ref_asset = db.scalars(
                select(Asset)
                .where(
                    Asset.study_id == study.id,
                    Asset.purpose.in_(MASK_PURPOSES),
                    Asset.status == "validated",
                )
                .order_by(Asset.created_at.asc())
            ).first()

    has_real_probability = any(a.purpose == "probability" for a in input_assets)
    surrogate_binary_input = not has_real_probability
    self_calibrated = bool(ref_asset and ref_asset.id in input_ids)

    params = {
        "method": payload.method,
        "variance_threshold": payload.variance_threshold,
        "entropy_threshold": payload.entropy_threshold,
        "num_bins": payload.num_bins,
        "optimize_temperature": payload.optimize_temperature,
    }

    result, p_bytes, u_bytes = compute_trustmap(input_assets, ref_asset, params)
    calibration_metrics = {
        **result["calibration_metrics"],
        "surrogate_binary_input": surrogate_binary_input,
        "self_calibrated_warning": self_calibrated,
    }
    if surrogate_binary_input or self_calibrated:
        calibration_metrics["is_calibrated"] = False

    written_keys: list[str] = []
    try:
        p_key = (
            f"projects/{study.project_id}/studies/{study.id}/trustmap/prob-"
            f"{result['probability_sha256'][:16]}.nii.gz"
        )
        prob_asset = db.scalar(select(Asset).where(Asset.storage_key == p_key))
        if not prob_asset:
            storage.put(p_key, p_bytes)
            written_keys.append(p_key)
            prob_asset = Asset(
                project_id=study.project_id,
                study_id=study.id,
                storage_key=p_key,
                purpose="probability",
                sequence="DWI",
                size_bytes=len(p_bytes),
                sha256=result["probability_sha256"],
                status="validated",
                geometry=result["probability_geometry"],
            )
            db.add(prob_asset)
            db.flush()

        u_key = (
            f"projects/{study.project_id}/studies/{study.id}/trustmap/unc-"
            f"{result['uncertainty_sha256'][:16]}.nii.gz"
        )
        unc_asset = db.scalar(select(Asset).where(Asset.storage_key == u_key))
        if not unc_asset:
            storage.put(u_key, u_bytes)
            written_keys.append(u_key)
            unc_asset = Asset(
                project_id=study.project_id,
                study_id=study.id,
                storage_key=u_key,
                purpose="uncertainty",
                sequence="DWI",
                size_bytes=len(u_bytes),
                sha256=result["uncertainty_sha256"],
                status="validated",
                geometry=result["uncertainty_geometry"],
            )
            db.add(unc_asset)
            db.flush()

        run = TrustMapRun(
            project_id=study.project_id,
            study_id=study.id,
            name=payload.name,
            method=payload.method,
            model_version_ids=list(dict.fromkeys(used_model_ids)),
            reference_mask_asset_id=ref_asset.id if ref_asset else None,
            probability_asset_id=prob_asset.id,
            uncertainty_asset_id=unc_asset.id,
            temperature=result["temperature"],
            calibration_metrics=calibration_metrics,
            compartment_breakdown=result["compartment_breakdown"],
            provenance={
                "pipeline_version": "uncertainty-calibration-v1",
                "inputs_count": len(input_assets),
                "input_asset_purposes": sorted({a.purpose for a in input_assets}),
                "surrogate_binary_input": surrogate_binary_input,
                "self_calibrated_warning": self_calibrated,
                "calibrated_against_reference": bool(ref_asset),
                "disclaimer": (
                    "Research Use Only. Surrogate boundary field synthesized from binary mask — not calibrated model probabilities."
                    if surrogate_binary_input
                    else "Research Use Only. Statistical uncertainty and penumbra estimation; not clinical diagnosis certainty."
                ),
            },
            status="completed",
            created_by=user.id,
        )
        db.add(run)
        db.flush()

        event(
            db,
            user,
            study,
            "trustmap.generated",
            {
                "run_id": run.id,
                "method": payload.method,
                "temperature": result["temperature"],
                "ece": calibration_metrics.get("ece"),
                "surrogate_binary_input": surrogate_binary_input,
                "self_calibrated_warning": self_calibrated,
                "core_volume_ml": result["compartment_breakdown"].get("core_volume_ml"),
                "penumbra_volume_ml": result["compartment_breakdown"].get("penumbra_boundary_volume_ml"),
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        for key in written_keys:
            storage.delete(key)
        raise
    return serialize_trustmap_run(run, user, db)


@router.get("/studies/{ident}/trustmap")
def list_study_trustmap_runs(
    ident: str,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    study = owned(db, user, Study, ident)
    runs = db.scalars(
        select(TrustMapRun)
        .where(TrustMapRun.study_id == study.id)
        .order_by(TrustMapRun.created_at.desc())
        .limit(100)
    ).all()
    return [serialize_trustmap_run(r, user, db) for r in runs]


@router.get("/trustmap/{ident}")
def get_trustmap_run(
    ident: str,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    run = owned(db, user, TrustMapRun, ident)
    return serialize_trustmap_run(run, user, db)


class TemporalAnalysisInput(StrictModel):
    baseline_study_id: str
    followup_study_id: str
    baseline_mask_asset_id: str
    followup_mask_asset_id: str
    time_interval_days: float | None = Field(default=None, ge=0.0, le=3650.0)
    allow_world_resampling: bool = False
    name: str = Field(default="Longitudinal Lesion Evolution", min_length=1, max_length=160)


def serialize_temporal_analysis(run: TemporalAnalysis, user, db: Session):
    evo_asset = db.get(Asset, run.evolution_map_asset_id) if run.evolution_map_asset_id else None
    t1_mask = db.get(Asset, run.baseline_mask_asset_id) if run.baseline_mask_asset_id else None
    t2_mask = db.get(Asset, run.followup_mask_asset_id) if run.followup_mask_asset_id else None
    baseline_study = db.get(Study, run.baseline_study_id)
    followup_study = db.get(Study, run.followup_study_id)
    return {
        "id": run.id,
        "project_id": run.project_id,
        "subject_id": run.subject_id,
        "baseline_study_id": run.baseline_study_id,
        "baseline_study_code": baseline_study.study_code if baseline_study else None,
        "followup_study_id": run.followup_study_id,
        "followup_study_code": followup_study.study_code if followup_study else None,
        "baseline_mask_asset_id": run.baseline_mask_asset_id,
        "followup_mask_asset_id": run.followup_mask_asset_id,
        "baseline_mask_url": asset_link(t1_mask, user) if t1_mask else None,
        "followup_mask_url": asset_link(t2_mask, user) if t2_mask else None,
        "evolution_map_asset_id": run.evolution_map_asset_id,
        "evolution_map_url": asset_link(evo_asset, user) if evo_asset else None,
        "name": run.name,
        "time_interval_days": run.time_interval_days,
        "metrics": run.metrics,
        "provenance": run.provenance,
        "status": run.status,
        "created_by": run.created_by,
        "created_at": utc_time(run.created_at),
    }


@router.post("/temporal-analyses", status_code=201)
def create_temporal_analysis(
    payload: TemporalAnalysisInput,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    if payload.baseline_study_id == payload.followup_study_id:
        raise HTTPException(422, "Baseline and follow-up must be distinct studies")

    t1_study = owned(db, user, Study, payload.baseline_study_id, "evaluation.run")
    t2_study = owned(db, user, Study, payload.followup_study_id, "evaluation.run")

    if t1_study.project_id != t2_study.project_id:
        raise HTTPException(422, "Both studies must belong to the same project")

    if not t1_study.subject_id or not t2_study.subject_id or t1_study.subject_id != t2_study.subject_id:
        raise HTTPException(
            422,
            "Longitudinal temporal analysis requires both studies to belong to the same patient subject",
        )

    t1_asset = owned(db, user, Asset, payload.baseline_mask_asset_id)
    if (
        t1_asset.study_id != t1_study.id
        or t1_asset.purpose not in MASK_PURPOSES
        or t1_asset.status != "validated"
    ):
        raise HTTPException(422, "Baseline mask must be a validated mask belonging to baseline study")

    t2_asset = owned(db, user, Asset, payload.followup_mask_asset_id)
    if (
        t2_asset.study_id != t2_study.id
        or t2_asset.purpose not in MASK_PURPOSES
        or t2_asset.status != "validated"
    ):
        raise HTTPException(422, "Follow-up mask must be a validated mask belonging to follow-up study")

    result, evo_map_bytes = compute_temporal_evolution(
        t1_asset,
        t2_asset,
        time_interval_days=payload.time_interval_days,
        allow_world_resampling=payload.allow_world_resampling,
    )

    # Content-addressed storage key avoids path injection and filename collisions on repeated runs.
    evo_storage_key = (
        f"projects/{t2_study.project_id}/studies/{t2_study.id}/evolution/"
        f"evo-{result['evolution_map_sha256'][:16]}.nii.gz"
    )
    wrote_evo = False
    try:
        evo_asset = db.scalar(select(Asset).where(Asset.storage_key == evo_storage_key))
        if not evo_asset:
            storage.put(evo_storage_key, evo_map_bytes)
            wrote_evo = True
            evo_asset = Asset(
                project_id=t2_study.project_id,
                study_id=t2_study.id,
                storage_key=evo_storage_key,
                purpose="evolution_map",
                sequence="MULTI",
                size_bytes=result["evolution_map_size_bytes"],
                sha256=result["evolution_map_sha256"],
                status="validated",
                geometry=result["evolution_map_geometry"],
            )
            db.add(evo_asset)
            db.flush()

        analysis = TemporalAnalysis(
            project_id=t1_study.project_id,
            subject_id=t1_study.subject_id,
            baseline_study_id=t1_study.id,
            followup_study_id=t2_study.id,
            baseline_mask_asset_id=t1_asset.id,
            followup_mask_asset_id=t2_asset.id,
            evolution_map_asset_id=evo_asset.id,
            name=payload.name,
            time_interval_days=payload.time_interval_days,
            metrics=result["metrics"],
            provenance={
                "pipeline_version": "temporal-evolution-v1",
                "baseline_study_code": t1_study.study_code,
                "followup_study_code": t2_study.study_code,
                "subject_code": t1_study.subject_code,
                "disclaimer": "Research Use Only. Volumetric dynamics reflect morphological differences (infarct fate and cerebral edema dynamics); not clinical prognosis.",
            },
            status="completed",
            created_by=user.id,
        )
        db.add(analysis)
        db.flush()

        event(
            db,
            user,
            t1_study,
            "temporal.evolution_analyzed",
            {
                "analysis_id": analysis.id,
                "role": "baseline",
                "paired_study_code": t2_study.study_code,
                "volume_change_ml": result["metrics"]["volume_change_ml"],
                "trajectory": result["metrics"]["evolution_trajectory"],
            },
        )
        event(
            db,
            user,
            t2_study,
            "temporal.evolution_analyzed",
            {
                "analysis_id": analysis.id,
                "role": "followup",
                "paired_study_code": t1_study.study_code,
                "volume_change_ml": result["metrics"]["volume_change_ml"],
                "trajectory": result["metrics"]["evolution_trajectory"],
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        if wrote_evo:
            storage.delete(evo_storage_key)
        raise
    return serialize_temporal_analysis(analysis, user, db)


@router.get("/temporal-analyses")
def list_temporal_analyses(
    subject_id: str | None = None,
    study_id: str | None = None,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    query = select(TemporalAnalysis).join(
        Membership,
        (Membership.project_id == TemporalAnalysis.project_id) & (Membership.user_id == user.id),
    )
    if subject_id:
        query = query.where(TemporalAnalysis.subject_id == subject_id)
    if study_id:
        query = query.where(
            (TemporalAnalysis.baseline_study_id == study_id)
            | (TemporalAnalysis.followup_study_id == study_id)
        )
    rows = db.scalars(query.order_by(TemporalAnalysis.created_at.desc()).limit(100)).all()
    return [serialize_temporal_analysis(r, user, db) for r in rows]


@router.get("/temporal-analyses/{ident}")
def get_temporal_analysis(
    ident: str,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    analysis = owned(db, user, TemporalAnalysis, ident)
    return serialize_temporal_analysis(analysis, user, db)


@router.get("/subjects/{ident}/studies")
def list_subject_studies(
    ident: str,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    studies = db.scalars(
        select(Study)
        .join(
            Membership,
            (Membership.project_id == Study.project_id) & (Membership.user_id == user.id),
        )
        .where(Study.subject_id == ident)
        .order_by(Study.created_at.asc())
    ).all()
    out = []
    for s in studies:
        masks = db.scalars(
            select(Asset).where(
                Asset.study_id == s.id,
                Asset.purpose.in_(MASK_PURPOSES),
                Asset.status == "validated",
            )
        ).all()
        out.append(
            {
                "id": s.id,
                "study_code": s.study_code,
                "subject_code": s.subject_code,
                "created_at": utc_time(s.created_at),
                "is_demo": s.is_demo,
                "masks": [
                    {
                        "id": m.id,
                        "purpose": m.purpose,
                        "sequence": m.sequence,
                        "created_at": utc_time(m.created_at),
                    }
                    for m in masks
                ],
            }
        )
    return out
