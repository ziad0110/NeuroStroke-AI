from datetime import datetime, timezone
from typing import Literal
import numpy as np

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .contracts import StrictModel, same_grid
from .db import get_db
from .models import Asset, Audit, Job, Membership, ModelVersion, Prediction, Series, Study
from .research_core import asset_link, event, owned, utc_time
from .research_models import (
    Annotation,
    AnnotationVersion,
    Challenge,
    Comparison,
    DatasetSnapshot,
    Evaluation,
    Experiment,
    ExperimentRun,
)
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

    case_results = []
    for c in split_cases:
        study = db.get(Study, c["study_id"])
        if not study:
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
            first = mask_for(db, user, pred_mask_id, study.id)
            second = mask_for(db, user, ref_mask_id, study.id)
            if same_grid(first.geometry, second.geometry):
                metrics = compute("agreement", first, second)
                case_results.append(
                    {
                        "study_id": study.id,
                        "study_code": study.study_code,
                        "subject_code": study.subject_code,
                        "split": payload.split,
                        "status": "evaluated",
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
                        "split": payload.split,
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
                    "split": payload.split,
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
        "split": payload.split,
        "training_exclusion_confirmed": payload.training_exclusion_confirmed,
        "executed_at": datetime.now(timezone.utc).isoformat(),
    }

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
            },
        )
    )
    db.commit()
    return serialize_experiment_run(run, db)


@router.get("/experiment-runs/{ident}")
def experiment_run_detail(ident: str, db: Session = Depends(get_db), user=Depends(current_user)):
    row = owned(db, user, ExperimentRun, ident)
    return serialize_experiment_run(row, db)


