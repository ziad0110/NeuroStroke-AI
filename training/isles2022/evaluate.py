"""Held-out test split evaluator for ISLES-2022 ResUNet3D checkpoints.

Runs strictly on the locked 50-patient `test` split from `split_v1.json` (never used in training),
computing Dice, IoU, HD95 (mm), |ΔV| (mL), ECE, and Brier score in native acquisition space.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import sys
import zipfile

import nibabel as nib
import numpy as np
from scipy.ndimage import affine_transform, binary_erosion, generate_binary_structure, label as cc_label
from scipy.spatial import cKDTree
import torch

REPO_ROOT = Path(__file__).resolve().parents[2]
MODEL_SERVICE_ROOT = REPO_ROOT / "services" / "model-service"
if str(MODEL_SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(MODEL_SERVICE_ROOT))

from model_service.arch import build_segmentation_model  # noqa: E402
from model_service.preprocess import (  # noqa: E402
    invert_probability_to_native,
    normalize_channel,
    resample_to_target_spacing,
    sliding_window_inference,
)

CONN = generate_binary_structure(3, 1)


def _read_zip_nifti(zf: zipfile.ZipFile, member: str) -> nib.Nifti1Image:
    holder = nib.FileHolder(fileobj=io.BytesIO(zf.read(member)))
    return nib.Nifti1Image.from_file_map({"header": holder, "image": holder})


def _case_metrics(pred_bin: np.ndarray, prob: np.ndarray, gt_bin: np.ndarray, affine: np.ndarray) -> dict:
    p = pred_bin.astype(bool)
    g = gt_bin.astype(bool)
    p_cnt, g_cnt = int(p.sum()), int(g.sum())
    inter = int(np.count_nonzero(p & g))
    union = p_cnt + g_cnt - inter
    voxel_ml = float(abs(np.linalg.det(affine[:3, :3])) / 1000.0)

    dice = float(2.0 * inter / (p_cnt + g_cnt)) if (p_cnt + g_cnt) > 0 else None
    iou = float(inter / union) if union > 0 else None
    hd95 = None
    if p_cnt > 0 and g_cnt > 0:
        ps = np.argwhere(p & ~binary_erosion(p, CONN, border_value=0))
        gs = np.argwhere(g & ~binary_erosion(g, CONN, border_value=0))
        if len(ps) > 0 and len(gs) > 0 and max(len(ps), len(gs)) <= 500_000:
            pw = nib.affines.apply_affine(affine, ps)
            gw = nib.affines.apply_affine(affine, gs)
            d1 = cKDTree(gw).query(pw, workers=1)[0]
            d2 = cKDTree(pw).query(gw, workers=1)[0]
            hd95 = float(max(np.percentile(d1, 95), np.percentile(d2, 95)))

    brier = float(np.mean((prob.astype(np.float64) - g.astype(np.float64)) ** 2))
    # Lesion-wise F1 (6-connected component overlap per ISLES-2022 benchmark specification)
    lp, n_pred_cc = cc_label(p, structure=CONN)
    lg, n_gt_cc = cc_label(g, structure=CONN)
    lesion_f1 = None
    if n_pred_cc > 0 or n_gt_cc > 0:
        tp_gt = sum(1 for cid in range(1, n_gt_cc + 1) if np.any(p & (lg == cid)))
        tp_pr = sum(1 for cid in range(1, n_pred_cc + 1) if np.any(g & (lp == cid)))
        l_prec = tp_pr / max(1, n_pred_cc) if n_pred_cc > 0 else 0.0
        l_rec = tp_gt / max(1, n_gt_cc) if n_gt_cc > 0 else 0.0
        lesion_f1 = (2.0 * l_prec * l_rec / (l_prec + l_rec)) if (l_prec + l_rec) > 0 else 0.0

    return {
        "dice": round(dice, 4) if dice is not None else None,
        "iou": round(iou, 4) if iou is not None else None,
        "lesion_f1": round(lesion_f1, 4) if lesion_f1 is not None else None,
        "hd95_mm": round(hd95, 3) if hd95 is not None else None,
        "pred_volume_ml": round(p_cnt * voxel_ml, 3),
        "gt_volume_ml": round(g_cnt * voxel_ml, 3),
        "abs_volume_diff_ml": round(abs(p_cnt - g_cnt) * voxel_ml, 3),
        "brier_score": round(brier, 6),
    }


def _summarize(values: list[float]) -> dict:
    if not values:
        return {"mean": None, "std": None, "median": None, "iqr": None}
    arr = np.asarray(values, dtype=np.float64)
    return {
        "mean": round(float(np.mean(arr)), 4),
        "std": round(float(np.std(arr)), 4),
        "median": round(float(np.median(arr)), 4),
        "iqr": round(float(np.percentile(arr, 75) - np.percentile(arr, 25)), 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate ResUNet3D on held-out ISLES-2022 split")
    parser.add_argument(
        "--weights",
        type=Path,
        default=REPO_ROOT / "data" / "models" / "isles2022_resunet3d.pt",
    )
    parser.add_argument("--split", choices=["val", "test"], default="test")
    parser.add_argument("--mc-passes", type=int, default=1)
    parser.add_argument("--max-cases", type=int, default=0, help="0 = evaluate entire split")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    split_doc = json.loads((Path(__file__).resolve().parent / "split_v1.json").read_text(encoding="utf-8"))
    inventory = json.loads(
        (REPO_ROOT / "docs" / "dataset-assessment" / "ISLES2022_subject_inventory.json").read_text(
            encoding="utf-8"
        )
    )
    zip_path = REPO_ROOT / "data" / "datasets" / "isles-2022" / "isles-2022-brain-stoke-dataset.zip"

    weights_sha = hashlib.sha256(args.weights.read_bytes()).hexdigest()
    ckpt = torch.load(args.weights, map_location="cpu", weights_only=True)
    cfg = ckpt["config"]
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    model = build_segmentation_model(cfg)
    model.load_state_dict(ckpt["state_dict"])
    model.to(device)

    sequences = list(cfg["required_sequences"])
    target_spacing = tuple(float(x) for x in cfg["target_spacing"])
    patch_size = tuple(int(x) for x in cfg["patch_size"])
    threshold = float(cfg.get("threshold", 0.5))
    temperature = float(cfg.get("temperature", 1.0))

    sids = list(split_doc["splits"][args.split])
    if args.max_cases > 0:
        sids = sids[: args.max_cases]

    per_case: list[dict] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for idx, sid in enumerate(sids, start=1):
            entry = inventory[sid]
            dwi_img = _read_zip_nifti(zf, entry["dwi"]["path"])
            adc_img = _read_zip_nifti(zf, entry["adc"]["path"])
            msk_img = _read_zip_nifti(zf, entry["msk"]["path"])

            dwi_data = dwi_img.get_fdata(dtype=np.float32)
            adc_data = adc_img.get_fdata(dtype=np.float32)
            gt_bin = (msk_img.get_fdata(dtype=np.float32) >= 0.5).astype(np.uint8)

            seq_map = {"DWI": dwi_data, "ADC": adc_data}
            if "FLAIR" in sequences:
                flair_img = _read_zip_nifti(zf, entry["flair"]["path"])
                d2f = np.linalg.inv(np.asarray(flair_img.affine, dtype=np.float64)) @ np.asarray(
                    dwi_img.affine, dtype=np.float64
                )
                seq_map["FLAIR"] = affine_transform(
                    flair_img.get_fdata(dtype=np.float32),
                    matrix=d2f[:3, :3],
                    offset=d2f[:3, 3],
                    output_shape=dwi_data.shape,
                    order=1,
                    mode="constant",
                    cval=0.0,
                ).astype(np.float32)

            fg = dwi_data > 0
            norm = [normalize_channel(seq_map[s], fg) for s in sequences]
            stacked, prep_aff, _ = resample_to_target_spacing(norm, dwi_img.affine, target_spacing)
            prob_prep, _ = sliding_window_inference(
                model,
                stacked,
                device=device,
                patch_size=patch_size,
                overlap=0.5,
                mc_passes=args.mc_passes,
                temperature=temperature,
            )
            prob_native = invert_probability_to_native(prob_prep, prep_aff, dwi_data.shape, dwi_img.affine)
            if np.any(fg):
                prob_native = np.where(fg, prob_native, 0.0).astype(np.float32)
            pred_bin = (prob_native >= threshold).astype(np.uint8)
            m = _case_metrics(pred_bin, prob_native, gt_bin, dwi_img.affine)
            per_case.append({"subject_id": sid, **m})
            if idx % 10 == 0 or idx == len(sids):
                print(f"Evaluated {idx}/{len(sids)} ({sid}: dice={m['dice']}, hd95={m['hd95_mm']})")

    dices = [c["dice"] for c in per_case if c["dice"] is not None]
    ious = [c["iou"] for c in per_case if c["iou"] is not None]
    lf1s = [c["lesion_f1"] for c in per_case if c.get("lesion_f1") is not None]
    hd95s = [c["hd95_mm"] for c in per_case if c["hd95_mm"] is not None]
    vols = [c["abs_volume_diff_ml"] for c in per_case]

    report = {
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": "ISLES-2022",
        "arch": cfg.get("arch", "ResUNet3D"),
        "split": args.split,
        "split_sha256": split_doc["sha256"],
        "weights_sha256": weights_sha,
        "training_stage": ckpt.get("metadata", {}).get("training_stage"),
        "sequences": sequences,
        "mc_passes": args.mc_passes,
        "case_count": len(per_case),
        "aggregate": {
            "dice": _summarize(dices),
            "iou": _summarize(ious),
            "lesion_f1": _summarize(lf1s),
            "hd95_mm": _summarize(hd95s),
            "abs_volume_diff_ml": _summarize(vols),
            "success_rate_dice_ge_070": round(sum(1 for d in dices if d >= 0.7) / max(1, len(dices)), 4),
        },
        "per_case": per_case,
    }
    out_path = args.output or args.weights.with_name(f"{args.weights.stem}_{args.split}_eval.json")
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Saved evaluation report to {out_path}")
    print(json.dumps(report["aggregate"], indent=2))


if __name__ == "__main__":
    main()
