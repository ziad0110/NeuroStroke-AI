"""Visual Brain MRI Verification for NeuroStroke AI (`HybridResUNet3DViT` vs Smoke Baseline).

Loads real unseen held-out TEST patients from ISLES-2022 (`split_v1.json`), runs authentic
Contract v1.0 3D sliding-window inference with MC Dropout, and renders a 5-column diagnostic
comparison PNG:
  [1] DWI | [2] ADC | [3] Old Smoke Model vs GT | [4] New GPU HybridResUNet3DViT vs GT | [5] 3D Uncertainty
"""

from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import zipfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import nibabel as nib
import numpy as np
import torch

REPO_ROOT = Path(__file__).resolve().parents[2]
MODEL_SERVICE_ROOT = REPO_ROOT / "services" / "model-service"
if str(MODEL_SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(MODEL_SERVICE_ROOT))

from model_service.arch import build_segmentation_model
from model_service.preprocess import (
    invert_probability_to_native,
    normalize_channel,
    resample_to_target_spacing,
    sliding_window_inference,
)


def _read_nifti(zf: zipfile.ZipFile, member: str) -> nib.Nifti1Image:
    raw = zf.read(member)
    holder = nib.FileHolder(fileobj=io.BytesIO(raw))
    return nib.Nifti1Image.from_file_map({"header": holder, "image": holder})


def _load_model(pt_path: Path, device: torch.device) -> tuple[torch.nn.Module, dict]:
    ckpt = torch.load(pt_path, map_location="cpu", weights_only=True)
    cfg = dict(ckpt["config"])
    model = build_segmentation_model(cfg)
    model.load_state_dict(ckpt["state_dict"])
    model.to(device)
    model.eval()
    return model, cfg


def _predict_subject(
    model: torch.nn.Module,
    cfg: dict,
    dwi_img: nib.Nifti1Image,
    adc_img: nib.Nifti1Image,
    device: torch.device,
    mc_passes: int = 2,
) -> tuple[np.ndarray, np.ndarray, dict]:
    dwi = dwi_img.get_fdata(dtype=np.float32)
    adc = adc_img.get_fdata(dtype=np.float32)
    fg = dwi > 0
    norms = [normalize_channel(dwi, fg), normalize_channel(adc, fg)]
    ts = tuple(float(x) for x in cfg.get("target_spacing", [2.0, 2.0, 2.0]))
    ps = tuple(int(x) for x in cfg.get("patch_size", [64, 64, 48]))
    temp = float(cfg.get("temperature", 1.0))
    stacked, prep_aff, _ = resample_to_target_spacing(norms, dwi_img.affine, ts)
    prob_p, stats = sliding_window_inference(
        model, stacked, device=device, patch_size=ps, overlap=0.5, mc_passes=mc_passes, temperature=temp
    )
    prob_n = invert_probability_to_native(prob_p, prep_aff, dwi.shape, dwi_img.affine)
    if np.any(fg):
        prob_n = np.where(fg, prob_n, 0.0).astype(np.float32)
    # Voxelwise normalized binary predictive entropy H(p) in [0, 1] (highlights boundary uncertainty)
    p_clip = np.clip(prob_n, 1e-6, 1.0 - 1e-6)
    ent_n = (-(p_clip * np.log2(p_clip) + (1.0 - p_clip) * np.log2(1.0 - p_clip))).astype(np.float32)
    if np.any(fg):
        ent_n = np.where(fg, ent_n, 0.0).astype(np.float32)
    return prob_n, ent_n, stats


def _norm_img_for_display(arr2d: np.ndarray) -> np.ndarray:
    nz = arr2d[arr2d > 0]
    if nz.size == 0:
        return np.zeros_like(arr2d, dtype=np.float32)
    lo, hi = np.percentile(nz, [2.0, 99.2])
    return np.clip((arr2d - lo) / max(1e-6, hi - lo), 0.0, 1.0).astype(np.float32)


def _overlay_gt_vs_pred(base_01: np.ndarray, gt_2d: np.ndarray, pr_2d: np.ndarray) -> np.ndarray:
    """Green = True Positive (exact match), Red = Missed GT (FN), Cyan = False Positive (FP)."""
    rgb = np.stack([base_01, base_01, base_01], axis=-1).copy()
    tp = gt_2d & pr_2d
    fn = gt_2d & (~pr_2d)
    fp = (~gt_2d) & pr_2d
    # Blend strong diagnostic colors so brain anatomy remains clearly visible underneath
    rgb[tp] = 0.35 * rgb[tp] + 0.65 * np.array([0.10, 0.95, 0.35], dtype=np.float32)  # Bright Green = Exact Match
    rgb[fn] = 0.35 * rgb[fn] + 0.65 * np.array([1.00, 0.20, 0.20], dtype=np.float32)  # Red = Missed GT
    rgb[fp] = 0.35 * rgb[fp] + 0.65 * np.array([0.15, 0.85, 1.00], dtype=np.float32)  # Cyan = Extra Pred
    return np.clip(rgb, 0.0, 1.0)


def _find_subject_members(zf: zipfile.ZipFile, sid: str) -> dict[str, str]:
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
        raise FileNotFoundError(f"Could not locate DWI/ADC/MSK for {sid} inside ISLES zip")
    return {"dwi": dwi, "adc": adc, "msk": msk}


def main() -> None:
    zip_path = REPO_ROOT / "data" / "datasets" / "isles-2022" / "isles-2022-brain-stoke-dataset.zip"
    hybrid_pt = REPO_ROOT / "data" / "models" / "isles2022_hybrid_resunet3d_vit.pt"
    smoke_pt = REPO_ROOT / "data" / "models" / "isles2022_resunet3d.pt"
    eval_path = REPO_ROOT / "data" / "models" / "isles2022_hybrid_resunet3d_vit_test_eval.json"

    eval_doc = json.loads(eval_path.read_text(encoding="utf-8"))
    eval_by_id = {c["subject_id"]: c for c in eval_doc["per_case"]}

    # 4 diverse unseen held-out test patients:
    # 1) High-precision medium/focal stroke (Dice 0.894, |dV|=0.08 mL)
    # 2) Large territorial stroke (Dice 0.890)
    # 3) Small lesion with perfect Lesion-F1 = 1.00 (Dice 0.796)
    # 4) Honest challenging edge case: ultra-tiny 0.37 mL punctate lesion (Dice 0.00)
    selected = [
        ("sub-strokecase0038", "Focal Acute Infarct (High Precision)"),
        ("sub-strokecase0031", "Large Territorial Infarct"),
        ("sub-strokecase0018", "Small Infarct (Lesion-F1 = 1.00)"),
        ("sub-strokecase0046", "Tiny 0.37 mL Punctate (Hard Edge Case)"),
    ]

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Running real 3D visual verification on device={device}...")
    hybrid_model, hybrid_cfg = _load_model(hybrid_pt, device)
    smoke_model, smoke_cfg = _load_model(smoke_pt, device)

    fig, axes = plt.subplots(len(selected), 5, figsize=(17.5, 3.6 * len(selected)), dpi=170)
    col_titles = [
        "DWI (Acute Bright Signal)",
        "ADC (Dark Restriction)",
        "Old Smoke Model (0.0189)\nvs Radiologist GT",
        "NEW GPU HybridResUNet3DViT\n(Green=Match | Red=Miss | Cyan=FP)",
        "Predictive Uncertainty Map\n(MC Dropout Entropy H(p))",
    ]

    report_rows = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for row_idx, (sid, subtitle) in enumerate(selected):
            entry = _find_subject_members(zf, sid)
            dwi_img = _read_nifti(zf, entry["dwi"])
            adc_img = _read_nifti(zf, entry["adc"])
            msk_img = _read_nifti(zf, entry["msk"])

            dwi = dwi_img.get_fdata(dtype=np.float32)
            adc = adc_img.get_fdata(dtype=np.float32)
            gt = (msk_img.get_fdata(dtype=np.float32) >= 0.5).astype(bool)
            vox_ml = float(abs(np.linalg.det(dwi_img.affine[:3, :3]))) / 1000.0

            prob_h, var_h, stats_h = _predict_subject(hybrid_model, hybrid_cfg, dwi_img, adc_img, device, mc_passes=2)
            prob_s, _, _ = _predict_subject(smoke_model, smoke_cfg, dwi_img, adc_img, device, mc_passes=1)

            pr_h = prob_h >= 0.5
            pr_s = prob_s >= 0.5

            # Pick axial slice with maximum ground-truth lesion area
            z_counts = gt.sum(axis=(0, 1))
            z_idx = int(np.argmax(z_counts))

            def _case_dice(pr: np.ndarray) -> float:
                inter = int(np.count_nonzero(pr & gt))
                denom = int(pr.sum()) + int(gt.sum())
                return 2.0 * inter / denom if denom > 0 else 0.0

            dice_h = _case_dice(pr_h)
            dice_s = _case_dice(pr_s)
            gt_ml = float(gt.sum()) * vox_ml
            pred_ml = float(pr_h.sum()) * vox_ml
            hd95 = eval_by_id[sid].get("hd95_mm")
            lf1 = eval_by_id[sid].get("lesion_f1")

            print(
                f"  {sid} (z={z_idx}): GT={gt_ml:.2f} mL | Pred={pred_ml:.2f} mL | "
                f"Smoke Dice={dice_s:.4f} -> Hybrid3DViT Dice={dice_h:.4f} | LesionF1={lf1} | HD95={hd95}"
            )
            report_rows.append(
                {
                    "subject_id": sid,
                    "category": subtitle,
                    "axial_slice": z_idx,
                    "gt_volume_ml": round(gt_ml, 2),
                    "pred_volume_ml": round(pred_ml, 2),
                    "smoke_dice": round(dice_s, 4),
                    "hybrid_dice": round(dice_h, 4),
                    "lesion_f1": round(float(lf1), 4) if lf1 is not None else None,
                    "hd95_mm": round(float(hd95), 2) if hd95 is not None else None,
                    "max_slice_uncertainty": round(float(var_h[:, :, z_idx].max()), 5),
                }
            )

            # Rotate 90 deg for standard radiological axial viewing orientation
            dwi_sl = np.rot90(_norm_img_for_display(dwi[:, :, z_idx]))
            adc_sl = np.rot90(_norm_img_for_display(adc[:, :, z_idx]))
            gt_sl = np.rot90(gt[:, :, z_idx])
            pr_s_sl = np.rot90(pr_s[:, :, z_idx])
            pr_h_sl = np.rot90(pr_h[:, :, z_idx])
            var_sl = np.rot90(var_h[:, :, z_idx])

            axes[row_idx, 0].imshow(dwi_sl, cmap="gray")
            axes[row_idx, 0].set_ylabel(
                f"{sid}\n{subtitle}\nSlice z={z_idx}\nGT={gt_ml:.2f} mL\nPred={pred_ml:.2f} mL",
                fontsize=8.5,
                fontweight="bold",
                rotation=0,
                labelpad=78,
                va="center",
                ha="right",
            )
            axes[row_idx, 1].imshow(adc_sl, cmap="gray")
            axes[row_idx, 2].imshow(_overlay_gt_vs_pred(dwi_sl, gt_sl, pr_s_sl))
            axes[row_idx, 2].set_xlabel(f"Smoke Dice = {dice_s:.3f}", fontsize=8.5, color="#dc2626", fontweight="bold")
            axes[row_idx, 3].imshow(_overlay_gt_vs_pred(dwi_sl, gt_sl, pr_h_sl))
            hd_txt = f" | HD95={hd95:.1f}mm" if hd95 is not None else ""
            axes[row_idx, 3].set_xlabel(
                f"Hybrid3DViT Dice = {dice_h:.3f}{hd_txt}",
                fontsize=8.5,
                color="#0f766e" if dice_h >= 0.7 else "#b45309",
                fontweight="bold",
            )
            axes[row_idx, 4].imshow(dwi_sl, cmap="gray")
            axes[row_idx, 4].imshow(np.ma.masked_where(var_sl < 0.08, var_sl), cmap="inferno", alpha=0.75, vmin=0, vmax=1.0)
            axes[row_idx, 4].set_xlabel(
                f"MC σ²={stats_h['mean_mc_variance']:.5f} | Max H={var_sl.max():.2f}",
                fontsize=8.2,
            )

            for c in range(5):
                axes[row_idx, c].set_xticks([])
                axes[row_idx, c].set_yticks([])
                if row_idx == 0:
                    axes[row_idx, c].set_title(col_titles[c], fontsize=9.5, fontweight="bold")

    fig.suptitle(
        "NeuroStroke AI — Real Held-Out Brain MRI Visual Verification (ISLES-2022: 50-Patient Mean Dice = 0.7579, Median = 0.8116)",
        fontsize=12.5,
        fontweight="bold",
        y=0.995,
    )
    fig.tight_layout(rect=[0.10, 0.0, 1.0, 0.975])

    out_png = REPO_ROOT / "data" / "models" / "figures" / "isles2022_hybrid3d_visual_verification.png"
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=180, bbox_inches="tight")
    plt.close(fig)

    out_json = REPO_ROOT / "data" / "models" / "figures" / "isles2022_hybrid3d_visual_verification.json"
    out_json.write_text(json.dumps(report_rows, indent=2) + "\n", encoding="utf-8")
    print(f"\nSaved visual verification figure: {out_png}")


if __name__ == "__main__":
    main()
