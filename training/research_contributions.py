"""NeuroStroke AI — Novel Research Contributions Engine (Contributions C2 & C3).

Implements two mathematically rigorous, zero-retraining trustworthy-AI modules across BOTH
acute stroke modalities (2D/2.5D Hemorrhagic CT on BHSD & 3D Ischemic MRI on ISLES-2022):

1. Contribution C2 — Cross-Architecture Epistemic Disagreement Selective Deferral (BHSD CT):
   Evaluates Jensen-Shannon Divergence D_JS(P_CNN || P_ViT) between local CNN (ConvNeXt) and
   global ViT (Swin) experts as a clinical abstention / deferral score via Risk-Coverage curves
   (AURC, E-AURC, Accuracy@80% coverage) compared against MSP and Predictive Entropy baselines.

2. Contribution C3 — Distribution-Free Split Conformal Prediction (Dual-Modality):
   - BHSD CT Subtype Classification: Split Conformal Adaptive Prediction Sets (LAC & APS) fitted
     strictly on the patient-grouped validation split, delivering finite-sample (1 - alpha)
     coverage guarantees (e.g., 90% & 95%) on held-out test scans.
   - ISLES-2022 3D MRI Infarct Volume: Locally-Adaptive Normalized Split Conformal Regression
     (|V_pred - V_gt| / sqrt(V_pred + 1)) fitted strictly on the 25-patient validation split,
     delivering guaranteed [V_low, V_high] mL infarct volume bounds on all 50 held-out test patients.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import io
import json
import math
from pathlib import Path
import sys
import zipfile
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import nibabel as nib
import numpy as np
import torch
from torch.utils.data import DataLoader

REPO_ROOT = Path(__file__).resolve().parents[1]
MODEL_SERVICE_ROOT = REPO_ROOT / "services" / "model-service"
BHSD_DIR = REPO_ROOT / "training" / "bhsd"
for p in (MODEL_SERVICE_ROOT, BHSD_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from model_service.arch import build_segmentation_model
from model_service.hybrid_ct import BHSD_CLASS_NAMES, HybridStrokeNet, predict_with_tta
from model_service.preprocess import (
    invert_probability_to_native,
    normalize_channel,
    resample_to_target_spacing,
    sliding_window_inference,
)
from train_bhsd_hybrid import BhsdHybridDataset, _build_slice_manifest_and_cache


# ---------------------------------------------------------------------------
# 1. Generic Conformal & Selective-Prediction Primitives
# ---------------------------------------------------------------------------
def _conformal_quantile(scores: np.ndarray, alpha: float) -> float:
    """Finite-sample exact Split Conformal quantile: ceil((n+1)*(1-alpha))/n."""
    s = np.sort(np.asarray(scores, dtype=np.float64))
    n = len(s)
    if n == 0:
        return 1.0
    rank = min(n, max(1, int(math.ceil((n + 1) * (1.0 - alpha)))))
    return float(s[rank - 1])


def _softmax_np(logits: np.ndarray) -> np.ndarray:
    z = logits - np.max(logits, axis=1, keepdims=True)
    ez = np.exp(z)
    return ez / np.sum(ez, axis=1, keepdims=True)


def compute_risk_coverage_curve(
    correct: np.ndarray,
    uncertainty: np.ndarray,
    coverages: np.ndarray | None = None,
) -> dict[str, Any]:
    """Compute Selective Risk-Coverage curve & AURC (lower AURC = better clinical deferral)."""
    c = np.asarray(correct, dtype=np.float64)
    u = np.asarray(uncertainty, dtype=np.float64)
    n = len(c)
    order = np.argsort(u, kind="mergesort")  # ascending uncertainty = most confident first
    c_sorted = c[order]

    # Exact discrete AURC over k=1..n
    cum_correct = np.cumsum(c_sorted)
    ks = np.arange(1, n + 1, dtype=np.float64)
    risks_all = 1.0 - (cum_correct / ks)
    aurc = float(np.mean(risks_all))
    base_risk = float(1.0 - np.mean(c))
    # Optimal oracle AURC for the same base error rate
    n_err = int(round(n * base_risk))
    oracle_correct = np.concatenate([np.ones(n - n_err), np.zeros(n_err)])
    oracle_aurc = float(np.mean(1.0 - np.cumsum(oracle_correct) / ks))
    e_aurc = max(0.0, aurc - oracle_aurc)

    if coverages is None:
        coverages = np.linspace(0.40, 1.0, 13)
    curve_points = []
    acc_at_80 = None
    acc_at_70 = None
    for cov in coverages:
        k = max(1, min(n, int(round(float(cov) * n))))
        sel_acc = float(np.mean(c_sorted[:k]))
        curve_points.append(
            {
                "coverage": round(float(k / n), 4),
                "accuracy": round(sel_acc, 4),
                "risk": round(1.0 - sel_acc, 4),
                "n_kept": k,
                "threshold": round(float(u[order[k - 1]]), 5),
            }
        )
        if abs(cov - 0.80) < 0.03:
            acc_at_80 = round(sel_acc, 4)
        if abs(cov - 0.70) < 0.03:
            acc_at_70 = round(sel_acc, 4)

    return {
        "base_accuracy": round(float(np.mean(c)), 4),
        "aurc": round(aurc, 5),
        "oracle_aurc": round(oracle_aurc, 5),
        "e_aurc": round(e_aurc, 5),
        "accuracy_at_80_coverage": acc_at_80,
        "accuracy_at_70_coverage": acc_at_70,
        "curve": curve_points,
    }


def _aps_scores_and_sets(probs: np.ndarray, targets: np.ndarray | None = None, q_hat: float | None = None):
    """Adaptive Prediction Sets (Romano, Sesia & Candes 2020) for multi-class CT subtyping."""
    n, k = probs.shape
    order = np.argsort(-probs, axis=1)
    sorted_p = np.take_along_axis(probs, order, axis=1)
    cum_p = np.cumsum(sorted_p, axis=1)

    if targets is not None:
        scores = np.zeros(n, dtype=np.float64)
        for i in range(n):
            rank_pos = int(np.where(order[i] == int(targets[i]))[0][0])
            scores[i] = float(cum_p[i, rank_pos])
        return scores

    assert q_hat is not None
    sets: list[list[int]] = []
    for i in range(n):
        pred_set = []
        for pos in range(k):
            pred_set.append(int(order[i, pos]))
            if cum_p[i, pos] >= q_hat:
                break
        sets.append(pred_set)
    return sets


# ---------------------------------------------------------------------------
# 2. BHSD CT Evaluation (C2: JS Disagreement Deferral + C3: Conformal Sets)
# ---------------------------------------------------------------------------
def _extract_bhsd_logits(
    ckpt_path: Path,
    split_records_val: list[dict[str, Any]],
    split_records_test: list[dict[str, Any]],
    cache_subdir: Path,
) -> dict[str, Any]:
    ckpt = torch.load(ckpt_path, map_location="cpu", weights_only=True)
    cfg = dict(ckpt["config"])
    temp = float(cfg.get("temperature", 1.0))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    model = HybridStrokeNet(
        arch_mode=cfg["arch_mode"],
        task_mode=cfg["task_mode"],
        num_classes=int(cfg.get("num_classes", 5)),
        in_chans=int(cfg.get("in_chans", 3)),
        cnn_backbone=cfg["cnn_backbone"],
        vit_backbone=cfg["vit_backbone"],
        embed_dim=int(cfg.get("embed_dim", 384)),
        dropout=float(cfg.get("dropout", 0.25)),
        pretrained=False,
        img_size=int(cfg.get("img_size", 224)),
        use_mask_decoder=bool(cfg.get("use_mask_decoder", True)),
    )
    model.load_state_dict(ckpt["state_dict"])
    model.to(device)
    model.eval()

    def _run(records: list[dict[str, Any]]) -> dict[str, np.ndarray]:
        ds = BhsdHybridDataset(records, cache_subdir, task_mode="single_class", augment=False)
        loader = DataLoader(ds, batch_size=16, shuffle=False, num_workers=0)
        cal_logits, targets, js_vals, gate_w = [], [], [], []
        for x, y, _, _ in loader:
            out = predict_with_tta(model, x.to(device), temperature=temp, enable_tta=True)
            cal_logits.append(out["calibrated_logits"].detach().float().cpu().numpy())
            targets.append(y.numpy())
            js_vals.append(out["disagreement_js"].detach().float().cpu().numpy())
            gate_w.append(out["gate_weights"].detach().float().cpu().numpy())
        logits_np = np.concatenate(cal_logits, axis=0)
        probs_np = _softmax_np(logits_np)
        y_np = np.concatenate(targets, axis=0).astype(np.int64)
        js_np = np.concatenate(js_vals, axis=0)
        ent_np = -np.sum(probs_np * np.log(np.clip(probs_np, 1e-8, 1.0)), axis=1) / math.log(probs_np.shape[1])
        msp_unc = 1.0 - np.max(probs_np, axis=1)
        return {
            "probs": probs_np,
            "targets": y_np,
            "js": js_np,
            "entropy": ent_np,
            "msp_unc": msp_unc,
            "gate_weights": np.concatenate(gate_w, axis=0),
        }

    return {
        "config": cfg,
        "weights_file": ckpt_path.name,
        "temperature": temp,
        "val": _run(split_records_val),
        "test": _run(split_records_test),
    }


def run_bhsd_contributions(bhsd_dir: Path) -> dict[str, Any] | None:
    ckpt_path = bhsd_dir / "bhsd_hybrid_moe_guided_single_class.pt"
    if not ckpt_path.is_file():
        print("Skipping BHSD contributions: checkpoint not found at", ckpt_path)
        return None

    split_path = REPO_ROOT / "training" / "bhsd" / "bhsd_split_v1.json"
    csv_path = REPO_ROOT / "docs" / "dataset-report" / "BHSD_single_class_candidate" / "single_class_slices.csv"
    zip_path = REPO_ROOT / "data" / "datasets" / "bhsd" / "label_192.zip"
    cache_dir = REPO_ROOT / "data" / "bhsd_hybrid_cache"

    split_doc = json.loads(split_path.read_text(encoding="utf-8"))
    va_vols = split_doc["holdout"]["splits"]["val"]
    te_vols = split_doc["holdout"]["splits"]["test"]
    vol_records = _build_slice_manifest_and_cache(
        zip_path=zip_path,
        split_doc=split_doc,
        single_class_csv=csv_path,
        cache_dir=cache_dir,
        volumes_needed=sorted(set(va_vols + te_vols)),
        task_mode="single_class",
        input_mode="3window",
        img_size=224,
    )
    val_rec = [r for v in va_vols for r in vol_records.get(v, [])]
    test_rec = [r for v in te_vols for r in vol_records.get(v, [])]
    cache_subdir = cache_dir / "single_class_3window_224"

    print(f"Evaluating BHSD C2 (JS Deferral) & C3 (Split Conformal) on val={len(val_rec)}, test={len(test_rec)}...")
    bundle = _extract_bhsd_logits(ckpt_path, val_rec, test_rec, cache_subdir)
    val, test = bundle["val"], bundle["test"]

    # --- Contribution C2: Selective Prediction Risk-Coverage Curves ---
    test_preds = np.argmax(test["probs"], axis=1)
    test_correct = (test_preds == test["targets"]).astype(np.float64)

    # Fuse cross-expert JS disagreement + predictive entropy (tuned strictly on val!)
    val_preds = np.argmax(val["probs"], axis=1)
    val_correct = (val_preds == val["targets"]).astype(np.float64)
    best_lam, best_val_aurc = 0.5, 999.0
    for lam in (0.0, 0.2, 0.35, 0.5, 0.65, 0.8, 1.0):
        u_v = lam * val["js"] + (1.0 - lam) * val["entropy"]
        rc_v = compute_risk_coverage_curve(val_correct, u_v)
        if rc_v["aurc"] < best_val_aurc:
            best_val_aurc = rc_v["aurc"]
            best_lam = lam

    js_entropy_fused = best_lam * test["js"] + (1.0 - best_lam) * test["entropy"]
    rc_results = {
        "msp_baseline": compute_risk_coverage_curve(test_correct, test["msp_unc"]),
        "entropy_baseline": compute_risk_coverage_curve(test_correct, test["entropy"]),
        "js_disagreement_only": compute_risk_coverage_curve(test_correct, test["js"]),
        "proposed_js_entropy_fusion": compute_risk_coverage_curve(test_correct, js_entropy_fused),
        "val_selected_lambda_js": best_lam,
        "js_deferral_threshold_80pct": round(float(np.quantile(val["js"], 0.80)), 4),
    }

    # --- Contribution C3: Distribution-Free Split Conformal Prediction (LAC & APS) ---
    val_lac_scores = 1.0 - val["probs"][np.arange(len(val["targets"])), val["targets"]]
    val_aps_scores = _aps_scores_and_sets(val["probs"], targets=val["targets"])

    conformal_eval: dict[str, Any] = {}
    for alpha in (0.10, 0.05):
        target_cov = round(1.0 - alpha, 2)
        q_lac = _conformal_quantile(val_lac_scores, alpha)
        q_aps = _conformal_quantile(val_aps_scores, alpha)

        # Evaluate LAC on untouched test split
        lac_sets = [
            [c for c in range(len(BHSD_CLASS_NAMES)) if (1.0 - test["probs"][i, c]) <= q_lac]
            or [int(np.argmax(test["probs"][i]))]
            for i in range(len(test["targets"]))
        ]
        lac_cov = float(np.mean([int(test["targets"][i]) in lac_sets[i] for i in range(len(test["targets"]))]))
        lac_size = float(np.mean([len(s) for s in lac_sets]))
        lac_singleton = float(np.mean([len(s) == 1 for s in lac_sets]))

        # Evaluate APS on untouched test split
        aps_sets = _aps_scores_and_sets(test["probs"], q_hat=q_aps)
        aps_cov = float(np.mean([int(test["targets"][i]) in aps_sets[i] for i in range(len(test["targets"]))]))
        aps_size = float(np.mean([len(s) for s in aps_sets]))
        aps_singleton = float(np.mean([len(s) == 1 for s in aps_sets]))

        conformal_eval[f"coverage_{int(target_cov * 100)}"] = {
            "alpha": alpha,
            "target_coverage": target_cov,
            "lac": {
                "q_hat": round(q_lac, 5),
                "empirical_test_coverage": round(lac_cov, 4),
                "avg_set_size": round(lac_size, 3),
                "singleton_rate": round(lac_singleton, 4),
            },
            "aps": {
                "q_hat": round(q_aps, 5),
                "empirical_test_coverage": round(aps_cov, 4),
                "avg_set_size": round(aps_size, 3),
                "singleton_rate": round(aps_singleton, 4),
            },
        }

    # Save live runtime calibration artifact for Agent 4 (UncertaintyArbiterAgent)
    out_doc = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "weights_file": ckpt_path.name,
        "cnn_backbone": bundle["config"]["cnn_backbone"],
        "vit_backbone": bundle["config"]["vit_backbone"],
        "temperature_T": round(bundle["temperature"], 4),
        "val_calibration_samples": int(len(val["targets"])),
        "test_evaluation_samples": int(len(test["targets"])),
        "classes": BHSD_CLASS_NAMES,
        "risk_coverage_deferral": rc_results,
        "conformal_prediction": conformal_eval,
    }
    cal_path = bhsd_dir / "conformal_and_deferral_calibration.json"
    cal_path.write_text(json.dumps(out_doc, indent=2) + "\n", encoding="utf-8")
    print(f"Saved BHSD C2+C3 calibration: {cal_path}")

    # Plot Publication Figure: Risk-Coverage Curve (C2) + Conformal Guarantee Bar Chart (C3)
    fig_dir = bhsd_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.8), dpi=180)

    # Left panel: Risk-Coverage Curve
    for key, label, color, ls in [
        ("msp_baseline", f"Max Softmax Prob (AURC={rc_results['msp_baseline']['aurc']:.3f})", "#64748b", "--"),
        ("entropy_baseline", f"Entropy H(p) (AURC={rc_results['entropy_baseline']['aurc']:.3f})", "#3b82f6", "-."),
        ("js_disagreement_only", f"CNN vs ViT D_JS Only (AURC={rc_results['js_disagreement_only']['aurc']:.3f})", "#f59e0b", ":"),
        ("proposed_js_entropy_fusion", f"Proposed D_JS + H(p) (AURC={rc_results['proposed_js_entropy_fusion']['aurc']:.3f})", "#0d9488", "-"),
    ]:
        pts = rc_results[key]["curve"]
        axes[0].plot([p["coverage"] * 100 for p in pts], [p["accuracy"] * 100 for p in pts], marker="o", ms=4, lw=2.1, color=color, linestyle=ls, label=label)
    axes[0].axvline(80, color="#ef4444", linestyle=":", alpha=0.65, label="80% Coverage (20% Deferral)")
    axes[0].set_xlabel("Coverage (% Scans Decided Automatically)")
    axes[0].set_ylabel("Selective Accuracy (%)")
    axes[0].set_title("C2: Cross-Expert (CNN vs ViT) Risk-Coverage Curve (BHSD CT)", fontsize=10.5, fontweight="bold")
    axes[0].grid(True, linestyle="--", alpha=0.3)
    axes[0].legend(fontsize=7.8, loc="lower left")

    # Right panel: Split Conformal Coverage vs Target
    labels = ["90% Target\n(LAC)", "90% Target\n(APS)", "95% Target\n(LAC)", "95% Target\n(APS)"]
    covs = [
        conformal_eval["coverage_90"]["lac"]["empirical_test_coverage"] * 100,
        conformal_eval["coverage_90"]["aps"]["empirical_test_coverage"] * 100,
        conformal_eval["coverage_95"]["lac"]["empirical_test_coverage"] * 100,
        conformal_eval["coverage_95"]["aps"]["empirical_test_coverage"] * 100,
    ]
    sizes = [
        conformal_eval["coverage_90"]["lac"]["avg_set_size"],
        conformal_eval["coverage_90"]["aps"]["avg_set_size"],
        conformal_eval["coverage_95"]["lac"]["avg_set_size"],
        conformal_eval["coverage_95"]["aps"]["avg_set_size"],
    ]
    bars = axes[1].bar(labels, covs, color=["#0d9488", "#14b8a6", "#6366f1", "#818cf8"], width=0.55)
    axes[1].axhline(90, color="#0f766e", linestyle="--", lw=1.3, label="90% Formal Target")
    axes[1].axhline(95, color="#4338ca", linestyle="--", lw=1.3, label="95% Formal Target")
    for bar, cv, sz in zip(bars, covs, sizes):
        axes[1].text(bar.get_x() + bar.get_width() / 2, cv + 1.2, f"{cv:.1f}%\n(|S|={sz:.2f})", ha="center", va="bottom", fontsize=8.2, fontweight="bold")
    axes[1].set_ylim(0, 114)
    axes[1].set_ylabel("Empirical Held-Out Test Coverage (%)")
    axes[1].set_title("C3: Distribution-Free Split Conformal Coverage (BHSD CT)", fontsize=10.5, fontweight="bold")
    axes[1].grid(axis="y", linestyle="--", alpha=0.3)
    axes[1].legend(fontsize=8.0, loc="lower right")

    fig.tight_layout()
    fig_path = fig_dir / "fig_c2_c3_conformal_and_deferral_bhsd.png"
    fig.savefig(fig_path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved BHSD C2+C3 figure: {fig_path}")
    return out_doc


# ---------------------------------------------------------------------------
# 3. ISLES-2022 3D MRI Evaluation (C3: Locally-Adaptive Conformal Volume Bounds)
# ---------------------------------------------------------------------------
def _find_isles_members(zf: zipfile.ZipFile, sid: str) -> dict[str, str]:
    dwi = adc = msk = None
    for name in zf.namelist():
        if name.endswith("/") or sid not in name:
            continue
        low = name.lower()
        if not (low.endswith(".nii") or low.endswith(".nii.gz")):
            continue
        if "_msk." in low and "derivatives" in low:
            msk = name
        elif "_dwi." in low and "/dwi/" in low:
            dwi = name
        elif "_adc." in low and "/dwi/" in low:
            adc = name
    if not (dwi and adc and msk):
        raise FileNotFoundError(f"Missing DWI/ADC/MSK for {sid}")
    return {"dwi": dwi, "adc": adc, "msk": msk}


def _read_nifti_zip(zf: zipfile.ZipFile, member: str) -> nib.Nifti1Image:
    raw = zf.read(member)
    holder = nib.FileHolder(fileobj=io.BytesIO(raw))
    return nib.Nifti1Image.from_file_map({"header": holder, "image": holder})


def _collect_isles_volumes(
    pt_path: Path,
    subject_ids: list[str],
    cache_json: Path,
    mc_passes: int = 1,
) -> list[dict[str, Any]]:
    if cache_json.is_file():
        cached = json.loads(cache_json.read_text(encoding="utf-8"))
        if cached.get("weights_file") == pt_path.name and len(cached.get("cases", [])) == len(subject_ids):
            return cached["cases"]

    zip_path = REPO_ROOT / "data" / "datasets" / "isles-2022" / "isles-2022-brain-stoke-dataset.zip"
    ckpt = torch.load(pt_path, map_location="cpu", weights_only=True)
    cfg = dict(ckpt["config"])
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = build_segmentation_model(cfg)
    model.load_state_dict(ckpt["state_dict"])
    model.to(device)
    model.eval()

    ts = tuple(float(x) for x in cfg.get("target_spacing", [2.0, 2.0, 2.0]))
    ps = tuple(int(x) for x in cfg.get("patch_size", [64, 64, 48]))
    temp = float(cfg.get("temperature", 1.0))

    cases: list[dict[str, Any]] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for idx, sid in enumerate(subject_ids, 1):
            mem = _find_isles_members(zf, sid)
            dwi_img = _read_nifti_zip(zf, mem["dwi"])
            adc_img = _read_nifti_zip(zf, mem["adc"])
            msk_img = _read_nifti_zip(zf, mem["msk"])
            dwi = dwi_img.get_fdata(dtype=np.float32)
            adc = adc_img.get_fdata(dtype=np.float32)
            gt = (msk_img.get_fdata(dtype=np.float32) >= 0.5).astype(bool)
            fg = dwi > 0
            norms = [normalize_channel(dwi, fg), normalize_channel(adc, fg)]
            stacked, prep_aff, _ = resample_to_target_spacing(norms, dwi_img.affine, ts)
            prob_p, _ = sliding_window_inference(model, stacked, device=device, patch_size=ps, overlap=0.5, mc_passes=mc_passes, temperature=temp)
            prob_n = invert_probability_to_native(prob_p, prep_aff, dwi.shape, dwi_img.affine)
            if np.any(fg):
                prob_n = np.where(fg, prob_n, 0.0).astype(np.float32)
            pr = prob_n >= 0.5
            vox_ml = float(abs(np.linalg.det(dwi_img.affine[:3, :3]))) / 1000.0
            gt_ml = float(gt.sum()) * vox_ml
            pred_ml = float(pr.sum()) * vox_ml
            inter = int(np.count_nonzero(pr & gt))
            denom = int(pr.sum()) + int(gt.sum())
            dice = 2.0 * inter / denom if denom > 0 else None
            cases.append(
                {
                    "subject_id": sid,
                    "gt_volume_ml": round(gt_ml, 4),
                    "pred_volume_ml": round(pred_ml, 4),
                    "abs_error_ml": round(abs(pred_ml - gt_ml), 4),
                    "dice": round(dice, 4) if dice is not None else None,
                }
            )
            if idx % 5 == 0 or idx == len(subject_ids):
                print(f"  ISLES volume inference {idx}/{len(subject_ids)} ({sid}: GT={gt_ml:.2f} vs Pred={pred_ml:.2f} mL)", flush=True)

    cache_json.write_text(
        json.dumps({"weights_file": pt_path.name, "cases": cases}, indent=2) + "\n", encoding="utf-8"
    )
    return cases


def run_isles_conformal_volume(models_dir: Path) -> dict[str, Any] | None:
    pt_path = models_dir / "isles2022_hybrid_resunet3d_vit.pt"
    if not pt_path.is_file():
        print("Skipping ISLES conformal volume: checkpoint not found at", pt_path)
        return None

    split_doc = json.loads((REPO_ROOT / "training" / "isles2022" / "split_v1.json").read_text(encoding="utf-8"))
    val_sids = split_doc["splits"]["val"]
    test_sids = split_doc["splits"]["test"]

    print(f"Running leak-free ISLES-2022 Conformal Volume Calibration (val={len(val_sids)}, test={len(test_sids)})...")
    val_cases = _collect_isles_volumes(pt_path, val_sids, models_dir / "isles2022_hybrid_val_volumes.json", mc_passes=1)
    test_cases = _collect_isles_volumes(pt_path, test_sids, models_dir / "isles2022_hybrid_test_volumes.json", mc_passes=1)

    # Locally-Adaptive Normalized Nonconformity Score: s_i = |V_pred - V_gt| / sqrt(V_pred + 1.0)
    # Tightens intervals for tiny 1-5 mL lesions while expanding naturally for large 50-100 mL infarcts!
    def _scale(v_pred: np.ndarray) -> np.ndarray:
        return np.sqrt(np.maximum(0.0, v_pred) + 1.0)

    v_gt_val = np.array([c["gt_volume_ml"] for c in val_cases], dtype=np.float64)
    v_pr_val = np.array([c["pred_volume_ml"] for c in val_cases], dtype=np.float64)
    val_scores = np.abs(v_pr_val - v_gt_val) / _scale(v_pr_val)

    v_gt_test = np.array([c["gt_volume_ml"] for c in test_cases], dtype=np.float64)
    v_pr_test = np.array([c["pred_volume_ml"] for c in test_cases], dtype=np.float64)
    sc_test = _scale(v_pr_test)

    # Pearson r & MAE
    mae = float(np.mean(np.abs(v_pr_test - v_gt_test)))
    pearson_r = float(np.corrcoef(v_gt_test, v_pr_test)[0, 1])

    conformal_levels: dict[str, Any] = {}
    for alpha in (0.10, 0.05):
        target_cov = round(1.0 - alpha, 2)
        q_norm = _conformal_quantile(val_scores, alpha)
        half_w = q_norm * sc_test
        lo = np.maximum(0.0, v_pr_test - half_w)
        hi = v_pr_test + half_w
        covered = (v_gt_test >= lo) & (v_gt_test <= hi)
        conformal_levels[f"coverage_{int(target_cov * 100)}"] = {
            "alpha": alpha,
            "target_coverage": target_cov,
            "q_hat_normalized": round(q_norm, 5),
            "empirical_test_coverage": round(float(np.mean(covered)), 4),
            "covered_cases": int(np.sum(covered)),
            "total_test_cases": int(len(v_gt_test)),
            "mean_half_width_ml": round(float(np.mean(half_w)), 2),
            "median_half_width_ml": round(float(np.median(half_w)), 2),
        }

    out_doc = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "weights_file": pt_path.name,
        "nonconformity_formula": "|V_pred - V_gt| / sqrt(V_pred + 1.0)",
        "val_calibration_patients": len(val_cases),
        "test_evaluation_patients": len(test_cases),
        "test_volume_mae_ml": round(mae, 3),
        "test_volume_pearson_r": round(pearson_r, 4),
        "conformal_volume_bounds": conformal_levels,
    }
    cal_path = models_dir / "isles2022_conformal_volume_calibration.json"
    cal_path.write_text(json.dumps(out_doc, indent=2) + "\n", encoding="utf-8")
    print(f"Saved ISLES-2022 Conformal Volume calibration: {cal_path}")

    # Plot Publication Figure: True vs Predicted 3D Stroke Volume with 90% Conformal Bands
    fig_dir = models_dir / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    q90 = conformal_levels["coverage_90"]["q_hat_normalized"]
    cov90 = conformal_levels["coverage_90"]["empirical_test_coverage"] * 100
    lo90 = np.maximum(0.0, v_pr_test - q90 * sc_test)
    hi90 = v_pr_test + q90 * sc_test
    is_cov = (v_gt_test >= lo90) & (v_gt_test <= hi90)

    fig, ax = plt.subplots(figsize=(7.6, 5.6), dpi=180)
    max_v = float(max(v_gt_test.max(), v_pr_test.max())) * 1.08
    grid_x = np.linspace(0, max_v, 200)
    band = q90 * np.sqrt(grid_x + 1.0)
    ax.fill_between(grid_x, np.maximum(0, grid_x - band), grid_x + band, color="#0d9488", alpha=0.16, label=f"90% Conformal Band (Empirical Test = {cov90:.1f}%)")
    ax.plot([0, max_v], [0, max_v], "k--", lw=1.2, label="Identity (Perfect Volume)")
    ax.scatter(v_pr_test[is_cov], v_gt_test[is_cov], color="#0d9488", s=46, edgecolors="white", lw=0.6, label=f"Covered ({int(is_cov.sum())}/50)")
    if np.any(~is_cov):
        ax.scatter(v_pr_test[~is_cov], v_gt_test[~is_cov], color="#ef4444", marker="X", s=62, label=f"Outside 90% Band ({int((~is_cov).sum())}/50)")
    ax.set_xlabel("Predicted 3D Infarct Volume — HybridResUNet3DViT (mL)")
    ax.set_ylabel("Radiologist Ground-Truth 3D Volume (mL)")
    ax.set_title(
        f"C3: Distribution-Free 90% Conformal Infarct Volume Bounds (ISLES-2022, r={pearson_r:.3f}, MAE={mae:.2f} mL)",
        fontsize=10.2,
        fontweight="bold",
    )
    ax.set_xlim(-2, max_v)
    ax.set_ylim(-2, max_v)
    ax.grid(True, linestyle="--", alpha=0.3)
    ax.legend(loc="upper left", fontsize=8.5)
    fig.tight_layout()
    fig_path = fig_dir / "fig_c3_conformal_volume_isles2022.png"
    fig.savefig(fig_path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(f"Saved ISLES-2022 Conformal Volume figure: {fig_path}")
    return out_doc


def main() -> None:
    parser = argparse.ArgumentParser(description="Run NeuroStroke AI Research Contributions C2 & C3")
    parser.add_argument("--only", choices=["all", "bhsd", "isles"], default="all")
    args = parser.parse_args()

    models_dir = REPO_ROOT / "data" / "models"
    if args.only in ("all", "bhsd"):
        res_bhsd = run_bhsd_contributions(models_dir / "bhsd_hybrid")
        if res_bhsd:
            print("\n=== BHSD C2 & C3 SUMMARY ===")
            print(json.dumps({"risk_coverage": {k: {mk: mv for mk, mv in v.items() if mk != "curve"} if isinstance(v, dict) else v for k, v in res_bhsd["risk_coverage_deferral"].items()}, "conformal": res_bhsd["conformal_prediction"]}, indent=2))
    if args.only in ("all", "isles"):
        res_isles = run_isles_conformal_volume(models_dir)
        if res_isles:
            print("\n=== ISLES-2022 C3 CONFORMAL VOLUME SUMMARY ===")
            print(json.dumps(res_isles, indent=2))


if __name__ == "__main__":
    main()
