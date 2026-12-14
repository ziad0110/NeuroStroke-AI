"""FastAPI routes for the 5-Agent Collaborative Neuro-Symbolic Orchestrator (MRI + CT)."""

from __future__ import annotations

import base64
import json
from pathlib import Path
import socket
from typing import Any, Literal
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener
import zipfile

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .adapters import NoRedirect
from .config import settings
from .db import get_db
from .models import Asset, Prediction, Study
from .multi_agent import run_multi_agent_ct_review, run_multi_agent_mri_review
from .research_core import measurement_for, owned
from .routes_science import MASK_PURPOSES, mask_for
from .security import current_user

router = APIRouter(prefix="/api/v1", tags=["multi-agent"])

REPO_ROOT = Path(__file__).resolve().parents[3]
MODELS_DIR = REPO_ROOT / "data" / "models"
BHSD_ZIP_PATH = REPO_ROOT / "data" / "datasets" / "bhsd" / "label_192.zip"

# Curated real held-out TEST split cases from bhsd_split_v1.json (never seen in training)
HELD_OUT_BHSD_SAMPLES: dict[str, dict[str, Any]] = {
    "epidural": {
        "id": "epidural",
        "volume_file": "ID_2db7ee14_ID_2591d00dfc.nii.gz",
        "image_member": "label_192/images/ID_2db7ee14_ID_2591d00dfc.nii.gz",
        "slice_index": 13,
        "gt_label": "epidural",
        "title_en": "BHSD Held-Out Test — Epidural (EDH)",
        "title_ar": "عينة اختبار حقيقية (BHSD) — نزف فوق الجافية (EDH)",
    },
    "intraparenchymal": {
        "id": "intraparenchymal",
        "volume_file": "ID_02f779fb_ID_c4d7f33559.nii.gz",
        "image_member": "label_192/images/ID_02f779fb_ID_c4d7f33559.nii.gz",
        "slice_index": 11,
        "gt_label": "intraparenchymal",
        "title_en": "BHSD Held-Out Test — Intraparenchymal (IPH)",
        "title_ar": "عينة اختبار حقيقية (BHSD) — نزف داخل نسيج الدماغ (IPH)",
    },
    "intraventricular": {
        "id": "intraventricular",
        "volume_file": "ID_253e809f_ID_095d8c391f.nii.gz",
        "image_member": "label_192/images/ID_253e809f_ID_095d8c391f.nii.gz",
        "slice_index": 20,
        "gt_label": "intraventricular",
        "title_en": "BHSD Held-Out Test — Intraventricular (IVH)",
        "title_ar": "عينة اختبار حقيقية (BHSD) — نزف داخل البطينات (IVH)",
    },
    "subarachnoid": {
        "id": "subarachnoid",
        "volume_file": "ID_09b33fc4_ID_bcd322d4ed.nii.gz",
        "image_member": "label_192/images/ID_09b33fc4_ID_bcd322d4ed.nii.gz",
        "slice_index": 6,
        "gt_label": "subarachnoid",
        "title_en": "BHSD Held-Out Test — Subarachnoid (SAH)",
        "title_ar": "عينة اختبار حقيقية (BHSD) — نزف تحت العنكبوتية (SAH)",
    },
    "subdural": {
        "id": "subdural",
        "volume_file": "ID_09b33fc4_ID_bcd322d4ed.nii.gz",
        "image_member": "label_192/images/ID_09b33fc4_ID_bcd322d4ed.nii.gz",
        "slice_index": 20,
        "gt_label": "subdural",
        "title_en": "BHSD Held-Out Test — Subdural (SDH)",
        "title_ar": "عينة اختبار حقيقية (BHSD) — نزف تحت الجافية (SDH)",
    },
}


class ClinicalIndicatorsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Shared full clinical indicators ("المؤشرات الطبية كاملة")
    age_years: int | None = Field(default=None, ge=0, le=120)
    systolic_bp: int | None = Field(default=None, ge=40, le=320)
    diastolic_bp: int | None = Field(default=None, ge=20, le=220)
    anticoagulant_use: bool = False
    dysphagia_risk: bool = False
    symptom_onset_hours: float | None = Field(default=None, ge=0.0, le=720.0)
    # RRE-90 ischemic indicators
    recent_tia_or_stroke_1m: bool = False
    stroke_etiology: Literal[
        "undetermined", "small_vessel", "cardioembolic", "uncommon_high_risk", "large_artery_atherosclerosis"
    ] = "undetermined"
    multiple_vascular_circulations: bool = False
    infarcts_different_ages: bool = False
    isolated_cortical_infarct: bool = False
    multiple_acute_infarcts: bool | None = None


class MriMultiAgentRequest(ClinicalIndicatorsInput):
    mask_asset_id: str | None = None
    prediction_id: str | None = None
    mean_mc_variance: float | None = None
    ece: float | None = None


class CtMultiAgentRequest(ClinicalIndicatorsInput):
    study_id: str = "ct-ad-hoc"
    ct_nii_gz_base64: str | None = None
    slice_index: int | None = None
    enable_tta: bool = True
    render_gradcam_png: bool = True
    precomputed_ct_prediction: dict[str, Any] | None = None


class SampleBhsdRequest(ClinicalIndicatorsInput):
    sample_id: Literal["epidural", "intraparenchymal", "intraventricular", "subarachnoid", "subdural"]
    slice_index: int | None = None
    enable_tta: bool = True


def _call_model_service_ct(body: dict[str, Any]) -> dict[str, Any]:
    cfg = settings()
    if not cfg.model_service_url:
        raise HTTPException(503, "MODEL_SERVICE_URL is not configured for CT Hybrid inference")
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if cfg.model_service_token:
        headers["Authorization"] = "Bearer " + cfg.model_service_token
    req = Request(
        cfg.model_service_url.rstrip("/") + "/v1/classify-ct",
        data=json.dumps(body, allow_nan=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with build_opener(NoRedirect()).open(req, timeout=cfg.model_timeout_seconds) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (socket.timeout, TimeoutError) as exc:
        raise HTTPException(504, "CT Hybrid model service timed out") from exc
    except (HTTPError, URLError) as exc:
        raise HTTPException(502, "CT Hybrid model service failed to classify scan") from exc


def _probe_model_service_health() -> dict[str, Any]:
    cfg = settings()
    if not cfg.model_service_url:
        return {"reachable": False, "reason": "MODEL_SERVICE_URL not configured"}
    try:
        req = Request(cfg.model_service_url.rstrip("/") + "/health", method="GET")
        with build_opener(NoRedirect()).open(req, timeout=2.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return {"reachable": True, **data}
    except Exception as exc:
        return {"reachable": False, "reason": str(exc)}


@router.get("/multi-agent/research-benchmarks")
def multi_agent_research_benchmarks(_user=Depends(current_user)):
    """Expose saved Plan A + Research Track C ablation tables, 5-Fold CV summaries, and publication figures."""
    bhsd_dir = MODELS_DIR / "bhsd_hybrid"
    ablation_reports: dict[str, Any] = {}
    cv5_reports: dict[str, Any] = {}
    figures: list[dict[str, str]] = []
    model_cards: list[dict[str, Any]] = []

    if MODELS_DIR.is_dir():
        for p in sorted(MODELS_DIR.rglob("*.model_card.json")):
            try:
                model_cards.append({"file": p.name, **json.loads(p.read_text(encoding="utf-8"))})
            except Exception:
                continue

    if bhsd_dir.is_dir():
        for p in sorted(bhsd_dir.glob("ablation_report_*.json")):
            try:
                ablation_reports[p.stem] = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
        for p in sorted(bhsd_dir.glob("cv5_summary_*.json")):
            try:
                cv5_reports[p.stem] = json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                continue
        fig_dir = bhsd_dir / "figures"
        if fig_dir.is_dir():
            for img_p in sorted(fig_dir.glob("*.png")):
                try:
                    figures.append(
                        {
                            "name": img_p.name,
                            "png_base64": base64.b64encode(img_p.read_bytes()).decode("ascii"),
                        }
                    )
                except Exception:
                    continue

    isles_evals: list[dict[str, Any]] = []
    if MODELS_DIR.is_dir():
        for p in sorted(MODELS_DIR.glob("*eval*.json")):
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
                doc_slim = {k: v for k, v in doc.items() if k != "per_case"}
                isles_evals.append({"file": p.name, **doc_slim})
            except Exception:
                continue

    conformal_calibrations: dict[str, Any] = {}
    for key, path in [
        ("bhsd_ct", bhsd_dir / "conformal_and_deferral_calibration.json"),
        ("isles_mri_3d", MODELS_DIR / "isles2022_conformal_volume_calibration.json"),
    ]:
        if path.is_file():
            try:
                conformal_calibrations[key] = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue

    mri_fig_dir = MODELS_DIR / "figures"
    if mri_fig_dir.is_dir():
        for img_p in sorted(mri_fig_dir.glob("*.png")):
            try:
                figures.append(
                    {
                        "name": img_p.name,
                        "png_base64": base64.b64encode(img_p.read_bytes()).decode("ascii"),
                    }
                )
            except Exception:
                continue

    return {
        "research_use_only": True,
        "model_service_health": _probe_model_service_health(),
        "bhsd_dataset_available": BHSD_ZIP_PATH.is_file(),
        "bhsd_samples": list(HELD_OUT_BHSD_SAMPLES.values()),
        "ablation_reports": ablation_reports,
        "cv5_reports": cv5_reports,
        "isles_evaluations": isles_evals,
        "conformal_calibrations": conformal_calibrations,
        "model_cards": model_cards,
        "figures": figures,
    }


@router.post("/studies/{ident}/multi-agent-review")
def multi_agent_mri_study_review(
    ident: str,
    payload: MriMultiAgentRequest | None = None,
    db: Session = Depends(get_db),
    user=Depends(current_user),
):
    """Run the 5-Agent Collaborative Review over an existing 3D MRI study + full clinical indicators."""
    study = owned(db, user, Study, ident)
    req = payload or MriMultiAgentRequest()
    mask = None
    model_meta: dict[str, Any] = {}

    if req.prediction_id:
        pred = owned(db, user, Prediction, req.prediction_id)
        if pred.study_id != study.id:
            raise HTTPException(422, "Prediction must belong to this study")
        mask = db.get(Asset, pred.mask_asset_id) if pred.mask_asset_id else None
        if isinstance(pred.provenance, dict):
            model_meta = dict(pred.provenance)
    elif req.mask_asset_id:
        mask = mask_for(db, user, req.mask_asset_id, study.id)
    else:
        mask = db.scalar(
            select(Asset)
            .where(Asset.study_id == study.id, Asset.purpose.in_(MASK_PURPOSES), Asset.status == "validated")
            .order_by(Asset.created_at.desc())
        )

    measured = measurement_for(db, mask) if mask else None
    clinical = req.model_dump(
        exclude={"mask_asset_id", "prediction_id", "mean_mc_variance", "ece"},
        exclude_none=True,
    )
    uncertainty = {"mean_mc_variance": req.mean_mc_variance, "ece": req.ece}
    geometry = mask.geometry if mask and isinstance(mask.geometry, dict) else None

    result = run_multi_agent_mri_review(
        measurement=measured,
        clinical=clinical,
        uncertainty_summary=uncertainty,
        model_meta=model_meta,
        geometry=geometry,
        is_demo=study.is_demo,
    )
    return {"study_id": study.id, "study_code": study.study_code, **result}


@router.post("/multi-agent/analyze-ct")
def multi_agent_ct_analysis(
    payload: CtMultiAgentRequest,
    _user=Depends(current_user),
):
    """Run Hybrid CNN+ViT + Grad-CAM via Model Service and fuse through the 5-Agent Neuro-Symbolic Engine."""
    if payload.precomputed_ct_prediction is not None:
        ct_pred = payload.precomputed_ct_prediction
    else:
        if not payload.ct_nii_gz_base64:
            raise HTTPException(422, "Provide either ct_nii_gz_base64 or precomputed_ct_prediction")
        ct_pred = _call_model_service_ct(
            {
                "contract_version": "1.0",
                "study_id": payload.study_id,
                "ct_nii_gz_base64": payload.ct_nii_gz_base64,
                "slice_index": payload.slice_index,
                "enable_tta": payload.enable_tta,
                "render_gradcam_png": payload.render_gradcam_png,
            }
        )

    clinical = payload.model_dump(
        exclude={
            "study_id",
            "ct_nii_gz_base64",
            "slice_index",
            "enable_tta",
            "render_gradcam_png",
            "precomputed_ct_prediction",
        },
        exclude_none=True,
    )
    return run_multi_agent_ct_review(ct_prediction=ct_pred, clinical=clinical)


@router.post("/multi-agent/sample-bhsd-ct")
def multi_agent_sample_bhsd_ct(
    payload: SampleBhsdRequest,
    _user=Depends(current_user),
):
    """Load a curated held-out BHSD CT test case, classify via Hybrid CNN+ViT, and run the 5 Agents."""
    if not BHSD_ZIP_PATH.is_file():
        raise HTTPException(503, "Local BHSD dataset archive (label_192.zip) is not available")
    sample = HELD_OUT_BHSD_SAMPLES[payload.sample_id]
    with zipfile.ZipFile(BHSD_ZIP_PATH, "r") as zf:
        raw_nii_gz = zf.read(sample["image_member"])

    s_idx = sample["slice_index"] if payload.slice_index is None else payload.slice_index
    ct_pred = _call_model_service_ct(
        {
            "contract_version": "1.0",
            "study_id": f"bhsd-test-{sample['id']}",
            "ct_nii_gz_base64": base64.b64encode(raw_nii_gz).decode("ascii"),
            "slice_index": s_idx,
            "enable_tta": payload.enable_tta,
            "render_gradcam_png": True,
        }
    )
    clinical = payload.model_dump(
        exclude={"sample_id", "slice_index", "enable_tta"},
        exclude_none=True,
    )
    review = run_multi_agent_ct_review(ct_prediction=ct_pred, clinical=clinical)
    return {
        "sample_reference": {
            "sample_id": sample["id"],
            "volume_file": sample["volume_file"],
            "slice_index": s_idx,
            "ground_truth_subtype": sample["gt_label"],
            "held_out_test_split": True,
        },
        **review,
    }
