"""Plan A + Research Track C Training Suite for Hybrid CNN + ViT on BHSD CT Scans.

Implements:
- Leak-free patient-prefix splits from `bhsd_split_v1.json` (zero overlap; ID_2db7ee14 kept together).
- Two clinical tasks:
  * `single_class`    : Audited 1,442 single-subtype axial slices (5 hemorrhage subtypes).
  * `multilabel_full` : Full 6,268 axial slices across all 188 clean volumes (single + multi-label + normal).
- Two radiological encodings:
  * `3window`  : [Brain (40/80), Subdural (75/215), Bone (600/2800)]
  * `25d_5ch`  : [z-1 Brain, z Brain, z Subdural, z Bone, z+1 Brain]
- Medically sound CT augmentations (H-flip, +/-12 deg rotation, +/-8% scale/shift, subtle contrast jitter;
  explicitly removes anatomically invalid 90-degree brain rotations).
- Four ablation architectures matching the supervisor's diagram + Research Track C:
  * `cnn_only`, `vit_only`, `hybrid_concat` (CNN+ViT -> (+) -> FC), `hybrid_moe_guided` (Confidence-Gated MoE
    + Mask-Guided Auxiliary Attention Loss + Branch Disagreement JS-Divergence + Multi-Branch Grad-CAM).
- Post-hoc Temperature Scaling (T*), TTA, ECE/MCE/Brier, Macro AUROC, Grad-CAM Pointing Game & Energy-in-Mask,
  5-Fold CV, Exact McNemar & Paired Wilcoxon significance tests, and publication-ready PNG figures.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
from pathlib import Path
import random
import sys
import time
from typing import Any
import zipfile

import nibabel as nib
import numpy as np
from sklearn.metrics import roc_auc_score
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, Dataset
import torchvision.transforms.functional as TF

REPO_ROOT = Path(__file__).resolve().parents[2]
MODEL_SERVICE_ROOT = REPO_ROOT / "services" / "model-service"
if str(MODEL_SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(MODEL_SERVICE_ROOT))

from model_service.hybrid_ct import (  # noqa: E402
    BHSD_CLASS_NAMES,
    CT_WINDOWS,
    ArchMode,
    HybridStrokeNet,
    InputMode,
    TaskMode,
    compute_hybrid_gradcam,
    ct_25d_five_channel,
    ct_three_window_rgb,
    normalize_ct_tensor,
    predict_with_tta,
)

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from research_stats import (  # noqa: E402
    bootstrap_ci,
    compare_ablation_models,
    compute_calibration_metrics,
    fit_temperature_scaling,
    save_publication_figures,
    write_markdown_ablation_table,
)


def _load_ras_volume_from_zip(zf: zipfile.ZipFile, member: str) -> np.ndarray:
    raw = zf.read(member)
    decompressed = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
    holder = nib.FileHolder(fileobj=io.BytesIO(decompressed))
    img = nib.Nifti1Image.from_file_map({"header": holder, "image": holder})
    canonical = nib.as_closest_canonical(img)
    return canonical.get_fdata(dtype=np.float32)


def _build_slice_manifest_and_cache(
    zip_path: Path,
    split_doc: dict[str, Any],
    single_class_csv: Path,
    cache_dir: Path,
    volumes_needed: list[str],
    task_mode: TaskMode,
    input_mode: InputMode,
    img_size: int = 224,
) -> dict[str, list[dict[str, Any]]]:
    """Extract and cache slices per volume once on disk; returns volume -> list of slice records."""
    tag = f"{task_mode}_{input_mode}_{img_size}"
    out_dir = cache_dir / tag
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_file = out_dir / "manifest.json"
    vol_records: dict[str, list[dict[str, Any]]] = (
        json.loads(manifest_file.read_text(encoding="utf-8")) if manifest_file.is_file() else {}
    )

    sc_by_vol: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if task_mode == "single_class":
        with single_class_csv.open("r", encoding="utf-8-sig") as fh:
            for row in csv.DictReader(fh):
                sc_by_vol[row["volume_file"]].append(row)

    missing_vols = [v for v in volumes_needed if v not in vol_records]
    if missing_vols:
        print(f"Preparing BHSD cache ({tag}) for {len(missing_vols)} CT volumes...")
        vol_meta = split_doc["volume_metadata"]
        with zipfile.ZipFile(zip_path, "r") as zf:
            for idx, vol_file in enumerate(missing_vols, start=1):
                meta = vol_meta[vol_file]
                img_vol = _load_ras_volume_from_zip(zf, meta["image_member"])
                msk_vol = _load_ras_volume_from_zip(zf, meta["mask_member"])
                records: list[dict[str, Any]] = []

                if task_mode == "single_class":
                    slice_specs = [
                        (int(r["canonical_slice_index_zero_based"]), int(r["label"])) for r in sc_by_vol.get(vol_file, [])
                    ]
                    for s_idx, lbl in slice_specs:
                        arr = (
                            ct_three_window_rgb(img_vol[:, :, s_idx])
                            if input_mode == "3window"
                            else ct_25d_five_channel(img_vol, s_idx)
                        )
                        gt_bin = (np.round(msk_vol[:, :, s_idx]) == lbl).astype(np.float32)
                        t_img = F.interpolate(
                            torch.from_numpy(arr)[None, ...],
                            size=(img_size, img_size),
                            mode="bilinear",
                            align_corners=False,
                        )[0].numpy()
                        t_msk = F.interpolate(
                            torch.from_numpy(gt_bin)[None, None, ...],
                            size=(img_size, img_size),
                            mode="nearest",
                        )[0, 0].numpy()
                        key = f"{Path(vol_file).stem}_s{s_idx:03d}.npz"
                        np.savez_compressed(
                            out_dir / key,
                            image=t_img.astype(np.float16),
                            mask=t_msk.astype(np.uint8),
                            label=np.int64(lbl - 1),
                        )
                        records.append(
                            {
                                "key": key,
                                "volume_file": vol_file,
                                "slice_idx": s_idx,
                                "label": lbl - 1,
                                "has_lesion": True,
                            }
                        )
                else:  # multilabel_full across all axial slices
                    depth = img_vol.shape[2]
                    for s_idx in range(depth):
                        m_slice = np.round(msk_vol[:, :, s_idx]).astype(np.int32)
                        vec = np.zeros(len(BHSD_CLASS_NAMES), dtype=np.float32)
                        for cid in range(1, len(BHSD_CLASS_NAMES) + 1):
                            if np.any(m_slice == cid):
                                vec[cid - 1] = 1.0
                        gt_bin = (m_slice > 0).astype(np.float32)
                        arr = (
                            ct_three_window_rgb(img_vol[:, :, s_idx])
                            if input_mode == "3window"
                            else ct_25d_five_channel(img_vol, s_idx)
                        )
                        t_img = F.interpolate(
                            torch.from_numpy(arr)[None, ...],
                            size=(img_size, img_size),
                            mode="bilinear",
                            align_corners=False,
                        )[0].numpy()
                        t_msk = F.interpolate(
                            torch.from_numpy(gt_bin)[None, None, ...],
                            size=(img_size, img_size),
                            mode="nearest",
                        )[0, 0].numpy()
                        key = f"{Path(vol_file).stem}_s{s_idx:03d}.npz"
                        np.savez_compressed(
                            out_dir / key,
                            image=t_img.astype(np.float16),
                            mask=t_msk.astype(np.uint8),
                            multilabel=vec.astype(np.float32),
                        )
                        records.append(
                            {
                                "key": key,
                                "volume_file": vol_file,
                                "slice_idx": s_idx,
                                "multilabel": [int(x) for x in vec.tolist()],
                                "has_lesion": bool(vec.sum() > 0),
                            }
                        )

                vol_records[vol_file] = records
                if idx % 20 == 0 or idx == len(missing_vols):
                    print(f"  cached {idx}/{len(missing_vols)} CT volumes")
        manifest_file.write_text(json.dumps(vol_records), encoding="utf-8")

    return {v: vol_records.get(v, []) for v in volumes_needed}


class BhsdHybridDataset(Dataset):
    """Medically sound CT slice dataset (NO 90-deg brain rotations; preserves anatomical axes)."""

    def __init__(
        self,
        records: list[dict[str, Any]],
        cache_dir: Path,
        task_mode: TaskMode,
        augment: bool = False,
        neg_sample_ratio: float | None = None,
        seed: int = 20261028,
    ) -> None:
        self.all_records = records
        self.cache_dir = cache_dir
        self.task_mode = task_mode
        self.augment = augment
        self.neg_sample_ratio = neg_sample_ratio
        self.rng = random.Random(seed)
        self.active_records = list(records)
        if task_mode == "multilabel_full" and neg_sample_ratio is not None:
            self.resample_negatives()

    def resample_negatives(self) -> None:
        pos = [r for r in self.all_records if r["has_lesion"]]
        neg = [r for r in self.all_records if not r["has_lesion"]]
        if not pos or not neg or self.neg_sample_ratio is None:
            self.active_records = list(self.all_records)
            return
        max_neg = min(len(neg), max(1, int(round(len(pos) * self.neg_sample_ratio))))
        sampled_neg = self.rng.sample(neg, max_neg)
        self.active_records = pos + sampled_neg
        self.rng.shuffle(self.active_records)

    def __len__(self) -> int:
        return len(self.active_records)

    def _medical_ct_augment(self, img_t: torch.Tensor, msk_t: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        # 1. Bilateral brain symmetry flip (anatomically valid on axial CT!)
        if random.random() < 0.5:
            img_t = torch.flip(img_t, dims=[2])
            msk_t = torch.flip(msk_t, dims=[2])
        # 2. Gentle head-tilt rotation (+/-12 deg) + light translation/scale (NO 90/270 deg!)
        if random.random() < 0.7:
            angle = random.uniform(-12.0, 12.0)
            max_tx = int(round(0.06 * img_t.shape[2]))
            max_ty = int(round(0.06 * img_t.shape[1]))
            tx = random.randint(-max_tx, max_tx)
            ty = random.randint(-max_ty, max_ty)
            scale = random.uniform(0.92, 1.08)
            img_t = TF.affine(
                img_t,
                angle=angle,
                translate=[tx, ty],
                scale=scale,
                shear=[0.0, 0.0],
                interpolation=TF.InterpolationMode.BILINEAR,
                fill=0.0,
            )
            msk_t = TF.affine(
                msk_t,
                angle=angle,
                translate=[tx, ty],
                scale=scale,
                shear=[0.0, 0.0],
                interpolation=TF.InterpolationMode.NEAREST,
                fill=0.0,
            )
        # 3. Subtle HU calibration / scanner gain jitter
        if random.random() < 0.4:
            gain = random.uniform(0.92, 1.08)
            bias = random.uniform(-0.04, 0.04)
            img_t = (img_t * gain + bias).clamp(0.0, 1.0)
        if random.random() < 0.25:
            img_t = (img_t + torch.randn_like(img_t) * 0.015).clamp(0.0, 1.0)
        return img_t, msk_t

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor, torch.Tensor]:
        rec = self.active_records[idx]
        with np.load(self.cache_dir / rec["key"]) as data:
            img = data["image"].astype(np.float32)  # [C, H, W] in [0, 1]
            msk = data["mask"].astype(np.float32)   # [H, W] in {0, 1}
            if self.task_mode == "single_class":
                target = torch.tensor(int(data["label"]), dtype=torch.long)
            else:
                target = torch.from_numpy(data["multilabel"].astype(np.float32))

        img_t = torch.from_numpy(img)
        msk_t = torch.from_numpy(msk[None, ...])
        if self.augment:
            img_t, msk_t = self._medical_ct_augment(img_t, msk_t)

        # Keep brain window [0, 1] for visual Grad-CAM figures (channel 0 for 3window, channel 1 for 25d_5ch)
        brain_ch = 0 if img_t.shape[0] == 3 else 1
        brain_vis = img_t[brain_ch].clone()
        img_norm = torch.from_numpy(normalize_ct_tensor(img_t.numpy()))
        return img_norm, target, msk_t[0], brain_vis


def _aux_mask_dice_bce_loss(mask_logits: torch.Tensor, gt_mask: torch.Tensor) -> torch.Tensor:
    target = gt_mask.unsqueeze(1)
    bce = F.binary_cross_entropy_with_logits(mask_logits, target)
    probs = torch.sigmoid(mask_logits)
    inter = (probs * target).sum(dim=(1, 2, 3))
    denom = probs.sum(dim=(1, 2, 3)) + target.sum(dim=(1, 2, 3))
    dice_loss = (1.0 - (2.0 * inter + 1.0) / (denom + 1.0)).mean()
    return 0.5 * bce + 0.5 * dice_loss


def _compute_cls_loss(
    logits: torch.Tensor,
    targets: torch.Tensor,
    task_mode: TaskMode,
    class_weights: torch.Tensor,
    label_smoothing: float = 0.05,
) -> torch.Tensor:
    if task_mode == "single_class":
        return F.cross_entropy(logits, targets, weight=class_weights, label_smoothing=label_smoothing)
    return F.binary_cross_entropy_with_logits(logits, targets, pos_weight=class_weights)


def evaluate_model_comprehensive(
    model: HybridStrokeNet,
    loader: DataLoader,
    device: torch.device,
    task_mode: TaskMode,
    temperature: float = 1.0,
    enable_tta: bool = True,
    compute_gradcam: bool = True,
    max_gradcam_samples: int = 0,
    collect_visual_samples: int = 0,
) -> tuple[dict[str, Any], np.ndarray, np.ndarray, list[dict[str, Any]]]:
    """Run comprehensive classification, calibration, MoE disagreement, and Grad-CAM evaluation."""
    model.eval()
    all_raw_logits: list[np.ndarray] = []
    all_cal_logits: list[np.ndarray] = []
    all_targets: list[np.ndarray] = []
    all_gate_w: list[np.ndarray] = []
    all_js: list[np.ndarray] = []
    aux_dices: list[float] = []

    pointing_hits = 0
    pointing_total = 0
    energy_ratios: list[float] = []
    visual_samples: list[dict[str, Any]] = []

    for x, y, msk, brain_vis in loader:
        x_dev = x.to(device, non_blocking=True)
        out = predict_with_tta(model, x_dev, temperature=temperature, enable_tta=enable_tta)
        all_raw_logits.append(out["logits"].detach().float().cpu().numpy())
        all_cal_logits.append(out["calibrated_logits"].detach().float().cpu().numpy())
        all_targets.append(y.numpy())
        all_gate_w.append(out["gate_weights"].detach().float().cpu().numpy())
        all_js.append(out["disagreement_js"].detach().float().cpu().numpy())

        if "aux_mask_logits" in out:
            pred_m = (torch.sigmoid(out["aux_mask_logits"][:, 0]) >= 0.5).cpu().numpy()
            gt_m = msk.numpy() > 0.5
            for i in range(pred_m.shape[0]):
                if gt_m[i].any():
                    inter = float((pred_m[i] & gt_m[i]).sum())
                    denom = float(pred_m[i].sum() + gt_m[i].sum())
                    aux_dices.append(2.0 * inter / max(1.0, denom))

        if compute_gradcam:
            for i in range(x_dev.shape[0]):
                if max_gradcam_samples > 0 and pointing_total >= max_gradcam_samples:
                    break
                gt_mask = msk[i].numpy() > 0.5
                if not np.any(gt_mask):
                    continue
                cam_info = compute_hybrid_gradcam(model, x_dev[i : i + 1], temperature=temperature)
                model._last_cnn_map = None
                model._last_vit_map = None
                cam = cam_info["fused_cam"]
                peak = np.unravel_index(int(np.argmax(cam)), cam.shape)
                pointing_total += 1
                if gt_mask[peak]:
                    pointing_hits += 1
                total_e = float(cam.sum())
                energy_ratios.append(float(cam[gt_mask].sum() / total_e) if total_e > 1e-8 else 0.0)

                if len(visual_samples) < collect_visual_samples:
                    gt_lbl = (
                        BHSD_CLASS_NAMES[int(y[i].item())]
                        if task_mode == "single_class"
                        else "+".join(
                            BHSD_CLASS_NAMES[c][:3].upper() for c in range(len(BHSD_CLASS_NAMES)) if y[i, c] > 0.5
                        )
                        or "NORM"
                    )
                    visual_samples.append(
                        {
                            "brain": brain_vis[i].numpy(),
                            "gt_mask": gt_mask.astype(np.float32),
                            "fused_cam": cam,
                            "aux_mask": cam_info["aux_mask_prob"],
                            "gt_label": gt_lbl,
                            "pred_label": cam_info["target_class_name"],
                            "w_cnn": cam_info["gate_weights"]["cnn"],
                            "w_vit": cam_info["gate_weights"]["vit"],
                        }
                    )

    raw_logits_np = np.concatenate(all_raw_logits, axis=0)
    cal_logits_np = np.concatenate(all_cal_logits, axis=0)
    targets_np = np.concatenate(all_targets, axis=0)
    gate_w_np = np.concatenate(all_gate_w, axis=0)
    js_np = np.concatenate(all_js, axis=0)

    def _to_probs(z: np.ndarray) -> np.ndarray:
        if task_mode == "single_class":
            zs = z - np.max(z, axis=1, keepdims=True)
            ez = np.exp(zs)
            return ez / np.sum(ez, axis=1, keepdims=True)
        return 1.0 / (1.0 + np.exp(-np.clip(z, -40.0, 40.0)))

    raw_probs = _to_probs(raw_logits_np)
    cal_probs = _to_probs(cal_logits_np)

    per_class: dict[str, dict[str, Any]] = {}
    f1s: list[float] = []
    aurocs: list[float] = []

    if task_mode == "single_class":
        preds = np.argmax(cal_probs, axis=1)
        sample_correct = (preds == targets_np).astype(np.float64)
        acc = float(np.mean(sample_correct))
        acc_ci = bootstrap_ci(sample_correct)
        for c_idx, c_name in enumerate(BHSD_CLASS_NAMES):
            y_bin = (targets_np == c_idx).astype(np.int32)
            p_bin = (preds == c_idx).astype(np.int32)
            tp = int(np.sum((p_bin == 1) & (y_bin == 1)))
            fp = int(np.sum((p_bin == 1) & (y_bin == 0)))
            fn = int(np.sum((p_bin == 0) & (y_bin == 1)))
            prec = tp / max(1, tp + fp)
            rec = tp / max(1, tp + fn)
            f1 = (2.0 * prec * rec) / max(1e-8, prec + rec) if (tp + fp + fn) > 0 else 0.0
            f1s.append(f1)
            auc = None
            if len(np.unique(y_bin)) == 2:
                auc = float(roc_auc_score(y_bin, cal_probs[:, c_idx]))
                aurocs.append(auc)
            per_class[c_name] = {
                "precision": round(prec, 4),
                "recall": round(rec, 4),
                "f1": round(f1, 4),
                "auroc": round(auc, 4) if auc is not None else None,
                "support": int(y_bin.sum()),
            }
    else:
        preds_bin = (cal_probs >= 0.5).astype(np.int32)
        y_int = (targets_np >= 0.5).astype(np.int32)
        # Exact-match accuracy across all 5 subtype flags + normal detection accuracy
        sample_correct = np.all(preds_bin == y_int, axis=1).astype(np.float64)
        acc = float(np.mean(sample_correct))
        acc_ci = bootstrap_ci(sample_correct)
        for c_idx, c_name in enumerate(BHSD_CLASS_NAMES):
            y_bin = y_int[:, c_idx]
            p_bin = preds_bin[:, c_idx]
            tp = int(np.sum((p_bin == 1) & (y_bin == 1)))
            fp = int(np.sum((p_bin == 1) & (y_bin == 0)))
            fn = int(np.sum((p_bin == 0) & (y_bin == 1)))
            prec = tp / max(1, tp + fp)
            rec = tp / max(1, tp + fn)
            f1 = (2.0 * prec * rec) / max(1e-8, prec + rec) if (tp + fp + fn) > 0 else 0.0
            f1s.append(f1)
            auc = None
            if len(np.unique(y_bin)) == 2:
                auc = float(roc_auc_score(y_bin, cal_probs[:, c_idx]))
                aurocs.append(auc)
            per_class[c_name] = {
                "precision": round(prec, 4),
                "recall": round(rec, 4),
                "f1": round(f1, 4),
                "auroc": round(auc, 4) if auc is not None else None,
                "support": int(y_bin.sum()),
            }
        # Any-hemorrhage vs normal detection metric (crucial clinical triage metric!)
        any_y = (y_int.sum(axis=1) > 0).astype(np.int32)
        any_p = np.max(cal_probs, axis=1)
        any_auc = float(roc_auc_score(any_y, any_p)) if len(np.unique(any_y)) == 2 else None
        per_class["any_hemorrhage_vs_normal"] = {
            "auroc": round(any_auc, 4) if any_auc is not None else None,
            "accuracy": round(float(np.mean((any_p >= 0.5) == any_y)), 4),
            "positive_slices": int(any_y.sum()),
            "normal_slices": int((1 - any_y).sum()),
        }

    cal_before = compute_calibration_metrics(raw_probs, targets_np, task_mode=task_mode)
    cal_after = compute_calibration_metrics(cal_probs, targets_np, task_mode=task_mode)

    metrics = {
        "n_samples": int(len(targets_np)),
        "accuracy": round(acc, 4),
        "accuracy_bootstrap_95ci": acc_ci,
        "macro_f1": round(float(np.mean(f1s)), 4),
        "macro_auroc": round(float(np.mean(aurocs)), 4) if aurocs else None,
        "per_class": per_class,
        "temperature_T": round(float(temperature), 4),
        "calibration_before_T": cal_before,
        "calibration_after_T": cal_after,
        "mean_gate_weights": {
            "cnn": round(float(np.mean(gate_w_np[:, 0])), 4),
            "vit": round(float(np.mean(gate_w_np[:, 1])), 4),
        },
        "mean_disagreement_js": round(float(np.mean(js_np)), 4),
        "aux_mask_dice_mean": round(float(np.mean(aux_dices)), 4) if aux_dices else None,
        "gradcam_pointing_game_hit_rate": round(pointing_hits / max(1, pointing_total), 4),
        "gradcam_mean_energy_inside_mask": round(float(np.mean(energy_ratios)), 4) if energy_ratios else None,
        "gradcam_evaluated_slices": pointing_total,
        "sample_correct": [int(v) for v in sample_correct.tolist()],
        "sample_cam_energy": [round(float(v), 5) for v in energy_ratios],
    }
    return metrics, raw_logits_np, targets_np, visual_samples


def train_single_run(
    arch_mode: ArchMode,
    train_records: list[dict[str, Any]],
    val_records: list[dict[str, Any]],
    test_records: list[dict[str, Any]],
    cache_subdir: Path,
    args: argparse.Namespace,
    output_pt: Path | None = None,
    run_label: str = "holdout",
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Train one architecture mode with AMP, Mask-Guided Loss, Temperature Scaling, and Test Evaluation."""
    t0 = time.monotonic()
    device = torch.device("cuda" if torch.cuda.is_available() and not args.cpu else "cpu")
    in_chans = 3 if args.input_mode == "3window" else 5

    train_ds = BhsdHybridDataset(
        train_records,
        cache_subdir,
        task_mode=args.task,
        augment=True,
        neg_sample_ratio=1.2 if args.task == "multilabel_full" else None,
        seed=args.seed,
    )
    val_ds = BhsdHybridDataset(val_records, cache_subdir, task_mode=args.task, augment=False)
    test_ds = BhsdHybridDataset(test_records, cache_subdir, task_mode=args.task, augment=False)

    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, num_workers=0, pin_memory=(device.type == "cuda"))
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False, num_workers=0)
    test_loader = DataLoader(test_ds, batch_size=args.batch_size, shuffle=False, num_workers=0)

    # Inverse-frequency class weights computed strictly from training split
    if args.task == "single_class":
        counts = np.zeros(len(BHSD_CLASS_NAMES), dtype=np.float32)
        for r in train_records:
            counts[int(r["label"])] += 1.0
        cw = counts.sum() / (len(BHSD_CLASS_NAMES) * np.maximum(counts, 1.0))
        cw = np.clip(cw, 0.4, 4.0)
    else:
        pos = np.zeros(len(BHSD_CLASS_NAMES), dtype=np.float32)
        for r in train_ds.active_records:
            pos += np.asarray(r["multilabel"], dtype=np.float32)
        neg = np.maximum(1.0, len(train_ds.active_records) - pos)
        cw = np.clip(neg / np.maximum(pos, 1.0), 1.0, 10.0)
    class_weights = torch.from_numpy(cw).to(device)

    use_mask = (arch_mode == "hybrid_moe_guided") or args.mask_supervision_all
    model = HybridStrokeNet(
        arch_mode=arch_mode,
        task_mode=args.task,
        num_classes=len(BHSD_CLASS_NAMES),
        in_chans=in_chans,
        cnn_backbone=args.cnn_backbone,
        vit_backbone=args.vit_backbone,
        embed_dim=args.embed_dim,
        dropout=args.dropout,
        pretrained=not args.no_pretrained,
        img_size=args.img_size,
        use_mask_decoder=use_mask,
    ).to(device)

    param_count = sum(p.numel() for p in model.parameters())
    if args.freeze_early:
        for name, p in model.named_parameters():
            if name.startswith(("cnn.conv1", "cnn.bn1", "cnn.layer1", "cnn.layer2", "cnn.stem", "cnn.stages.0", "cnn.stages.1")):
                p.requires_grad = False
            if name.startswith(("vit.patch_embed", "vit.blocks.0.", "vit.blocks.1.", "vit.blocks.2.", "vit.blocks.3.", "vit.blocks.4.", "vit.blocks.5.", "vit.layers.0.", "vit.layers.1.")):
                p.requires_grad = False
    trainable_count = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"\n[{run_label} | {arch_mode}] device={device} | params={param_count:,} (trainable={trainable_count:,}) | train={len(train_ds)} val={len(val_ds)} test={len(test_ds)}")

    # Differential learning rate: gentler on pretrained backbones, stronger on fusion/FC/mask heads
    backbone_params, head_params = [], []
    for name, p in model.named_parameters():
        if not p.requires_grad:
            continue
        if name.startswith(("cnn.", "vit.")):
            backbone_params.append(p)
        else:
            head_params.append(p)

    optimizer = torch.optim.AdamW(
        [
            {"params": backbone_params, "lr": args.lr * 0.25},
            {"params": head_params, "lr": args.lr},
        ],
        weight_decay=1e-2,
    )
    epochs = args.epochs
    warmup_epochs = min(3, max(1, epochs // 8))

    def lr_lambda(ep: int) -> float:
        if ep < warmup_epochs:
            return float(ep + 1) / float(warmup_epochs)
        prog = (ep - warmup_epochs) / max(1, epochs - warmup_epochs)
        return 0.05 + 0.95 * 0.5 * (1.0 + float(np.cos(np.pi * prog)))

    scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, lr_lambda)
    scaler = torch.amp.GradScaler("cuda", enabled=(device.type == "cuda"))

    best_score = -1.0
    best_state: dict[str, torch.Tensor] | None = None
    history: list[dict[str, Any]] = []

    for epoch in range(1, epochs + 1):
        if args.task == "multilabel_full":
            train_ds.resample_negatives()
        model.train()
        running_loss = 0.0
        optimizer.zero_grad(set_to_none=True)

        for step, (x, y, msk, _) in enumerate(train_loader, start=1):
            x = x.to(device, non_blocking=True)
            y = y.to(device, non_blocking=True)
            msk = msk.to(device, non_blocking=True)

            with torch.amp.autocast(device_type=device.type, enabled=(device.type == "cuda")):
                out = model(x)
                loss = _compute_cls_loss(out["logits"], y, args.task, class_weights)
                # Auxiliary supervision on CNN and ViT branches prevents branch collapse
                if arch_mode in ("hybrid_concat", "hybrid_moe_guided"):
                    loss_cnn = _compute_cls_loss(out["cnn_logits"], y, args.task, class_weights)
                    loss_vit = _compute_cls_loss(out["vit_logits"], y, args.task, class_weights)
                    loss = loss + 0.25 * (loss_cnn + loss_vit)
                # Load-balancing regularizer keeps MoE gate responsive across both CNN and ViT
                if arch_mode == "hybrid_moe_guided":
                    mean_gate = out["gate_weights"].mean(dim=0)
                    loss = loss + 0.08 * ((mean_gate - 0.5) ** 2).sum()
                # Mask-Guided spatial attention supervision using BHSD ground-truth pixel masks!
                if "aux_mask_logits" in out and args.mask_loss_weight > 0:
                    loss_msk = _aux_mask_dice_bce_loss(out["aux_mask_logits"], msk)
                    loss = loss + args.mask_loss_weight * loss_msk
                loss_scaled = loss / max(1, args.grad_accum)

            scaler.scale(loss_scaled).backward()
            if step % args.grad_accum == 0 or step == len(train_loader):
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
                scaler.step(optimizer)
                scaler.update()
                optimizer.zero_grad(set_to_none=True)

            running_loss += float(loss.item())

        scheduler.step()
        avg_loss = running_loss / max(1, len(train_loader))
        eval_every = 1 if epochs <= 6 else max(1, args.eval_every)

        if epoch % eval_every == 0 or epoch == epochs:
            val_m, _, _, _ = evaluate_model_comprehensive(
                model,
                val_loader,
                device,
                task_mode=args.task,
                temperature=1.0,
                enable_tta=False,
                compute_gradcam=False,
            )
            score = 0.5 * val_m["macro_f1"] + 0.5 * (val_m["macro_auroc"] or val_m["accuracy"])
            print(
                f"  Epoch {epoch:02d}/{epochs} | loss={avg_loss:.4f} | "
                f"val_acc={val_m['accuracy']:.4f} | val_f1={val_m['macro_f1']:.4f} | "
                f"val_auroc={val_m['macro_auroc']} | gate={val_m['mean_gate_weights']}"
            )
            history.append(
                {
                    "epoch": epoch,
                    "train_loss": round(avg_loss, 4),
                    "val_accuracy": val_m["accuracy"],
                    "val_macro_f1": val_m["macro_f1"],
                    "val_macro_auroc": val_m["macro_auroc"],
                }
            )
            if score > best_score:
                best_score = score
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
                if output_pt is not None:
                    output_pt.parent.mkdir(parents=True, exist_ok=True)
                    torch.save(
                        {
                            "state_dict": best_state,
                            "config": {
                                **model.get_config(),
                                "input_mode": args.input_mode,
                                "temperature": 1.0,
                                "ct_windows": CT_WINDOWS,
                                "classes": BHSD_CLASS_NAMES,
                            },
                            "metadata": {"training_stage": "in_progress_best", "epoch": epoch, "val_score": round(score, 4)},
                        },
                        output_pt,
                    )

    if best_state is not None:
        model.load_state_dict(best_state)
        model.to(device)

    # Fit post-hoc Temperature Scaling T* strictly on validation split
    _, val_raw_logits, val_targets, _ = evaluate_model_comprehensive(
        model, val_loader, device, task_mode=args.task, temperature=1.0, enable_tta=not args.no_tta, compute_gradcam=False
    )
    opt_temp = fit_temperature_scaling(val_raw_logits, val_targets, task_mode=args.task)

    # Final held-out TEST evaluation with T*, TTA, and authentic Multi-Branch Grad-CAM
    test_metrics, _, _, visual_samples = evaluate_model_comprehensive(
        model,
        test_loader,
        device,
        task_mode=args.task,
        temperature=opt_temp,
        enable_tta=not args.no_tta,
        compute_gradcam=True,
        max_gradcam_samples=args.max_gradcam_eval,
        collect_visual_samples=5 if arch_mode == "hybrid_moe_guided" else 0,
    )
    elapsed = round(time.monotonic() - t0, 2)
    test_metrics["arch_mode"] = arch_mode
    test_metrics["elapsed_seconds"] = elapsed
    test_metrics["param_count"] = param_count
    test_metrics["history"] = history

    print(
        f"  => [{arch_mode} TEST] acc={test_metrics['accuracy']:.4f} | macro_f1={test_metrics['macro_f1']:.4f} | "
        f"macro_auroc={test_metrics['macro_auroc']} | ECE={test_metrics['calibration_after_T']['ece']:.4f} (T*={opt_temp:.2f}) | "
        f"GradCAM_hit={test_metrics['gradcam_pointing_game_hit_rate']:.4f} | JS={test_metrics['mean_disagreement_js']:.4f}"
    )

    if output_pt is not None:
        output_pt.parent.mkdir(parents=True, exist_ok=True)
        raw_sd = {k: v.detach().cpu() for k, v in model.state_dict().items()}
        if getattr(args, "save_fp16", False):
            raw_sd = {k: (v.half() if torch.is_floating_point(v) else v) for k, v in raw_sd.items()}
        ckpt = {
            "state_dict": raw_sd,
            "config": {
                **model.get_config(),
                "input_mode": args.input_mode,
                "temperature": float(opt_temp),
                "ct_windows": CT_WINDOWS,
                "classes": BHSD_CLASS_NAMES,
            },
            "metadata": {
                "trained_at_utc": datetime.now(timezone.utc).isoformat(),
                "training_stage": "smoke_validation" if args.smoke else "full_training",
                "storage_dtype": "float16" if getattr(args, "save_fp16", False) else "float32",
                "dataset": "BHSD (label_192)",
                "task_mode": args.task,
                "run_label": run_label,
                "device": str(device),
                "epochs": epochs,
                "seed": args.seed,
                "param_count": param_count,
                "elapsed_seconds": elapsed,
                "test_metrics": {k: v for k, v in test_metrics.items() if k not in ("sample_correct", "sample_cam_energy", "history")},
            },
        }
        torch.save(ckpt, output_pt)
        sha = hashlib.sha256(output_pt.read_bytes()).hexdigest()
        card_path = output_pt.with_suffix(".model_card.json")
        card_path.write_text(
            json.dumps({"weights_file": str(output_pt), "weights_sha256": sha, "config": ckpt["config"], "metadata": ckpt["metadata"]}, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"  Saved checkpoint: {output_pt} (SHA-256: {sha[:16]}...)")

    return test_metrics, visual_samples


def main() -> None:
    parser = argparse.ArgumentParser(description="Hybrid CNN+ViT MoE + Mask-Guided Grad-CAM Trainer (BHSD CT)")
    parser.add_argument("--zip-path", type=Path, default=REPO_ROOT / "data" / "datasets" / "bhsd" / "label_192.zip")
    parser.add_argument(
        "--csv-path",
        type=Path,
        default=REPO_ROOT / "docs" / "dataset-report" / "BHSD_single_class_candidate" / "single_class_slices.csv",
    )
    parser.add_argument("--split-path", type=Path, default=SCRIPT_DIR / "bhsd_split_v1.json")
    parser.add_argument("--cache-dir", type=Path, default=REPO_ROOT / "data" / "bhsd_hybrid_cache")
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "data" / "models" / "bhsd_hybrid")
    parser.add_argument("--mode", choices=["holdout", "ablation", "cv5"], default="ablation")
    parser.add_argument("--arch", choices=["cnn_only", "vit_only", "hybrid_concat", "hybrid_moe_guided"], default="hybrid_moe_guided")
    parser.add_argument("--task", choices=["single_class", "multilabel_full"], default="single_class")
    parser.add_argument("--input-mode", choices=["3window", "25d_5ch"], default="3window")
    parser.add_argument("--cnn-backbone", type=str, default="convnext_tiny")
    parser.add_argument("--vit-backbone", type=str, default="swin_tiny_patch4_window7_224")
    parser.add_argument("--embed-dim", type=int, default=384)
    parser.add_argument("--dropout", type=float, default=0.25)
    parser.add_argument("--img-size", type=int, default=224)
    parser.add_argument("--epochs", type=int, default=25)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--grad-accum", type=int, default=1)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--mask-loss-weight", type=float, default=0.35)
    parser.add_argument("--mask-supervision-all", action="store_true")
    parser.add_argument("--eval-every", type=int, default=3)
    parser.add_argument("--max-gradcam-eval", type=int, default=0, help="0 = evaluate all positive test slices")
    parser.add_argument("--no-tta", action="store_true")
    parser.add_argument("--no-pretrained", action="store_true")
    parser.add_argument("--freeze-early", action="store_true", help="Freeze early ImageNet stages (prevents overfitting & 2x faster on CPU/4GB GPU)")
    parser.add_argument("--save-fp16", action="store_true", help="Store checkpoint float tensors in float16 (halves disk size with identical inference)")
    parser.add_argument("--cpu", action="store_true")
    parser.add_argument("--seed", type=int, default=20261028)
    parser.add_argument("--smoke", action="store_true", help="Fast GPU smoke test on 18 volumes for 2 epochs")
    args = parser.parse_args()

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)

    split_doc = json.loads(args.split_path.read_text(encoding="utf-8"))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    cache_subdir = args.cache_dir / f"{args.task}_{args.input_mode}_{args.img_size}"

    if args.smoke:
        args.epochs = min(args.epochs, 2)
        args.batch_size = min(args.batch_size, 8)
        args.max_gradcam_eval = 12
        tr_vols = split_doc["holdout"]["splits"]["train"][:10]
        va_vols = split_doc["holdout"]["splits"]["val"][:4]
        te_vols = split_doc["holdout"]["splits"]["test"][:4]
        all_vols = sorted(set(tr_vols + va_vols + te_vols))
    elif args.mode == "cv5":
        all_vols = sorted({v for fold_v in split_doc["cv_5fold"]["folds"].values() for v in fold_v})
    else:
        tr_vols = split_doc["holdout"]["splits"]["train"]
        va_vols = split_doc["holdout"]["splits"]["val"]
        te_vols = split_doc["holdout"]["splits"]["test"]
        all_vols = sorted(set(tr_vols + va_vols + te_vols))

    vol_records = _build_slice_manifest_and_cache(
        zip_path=args.zip_path,
        split_doc=split_doc,
        single_class_csv=args.csv_path,
        cache_dir=args.cache_dir,
        volumes_needed=all_vols,
        task_mode=args.task,
        input_mode=args.input_mode,
        img_size=args.img_size,
    )

    def _collect(vols: list[str]) -> list[dict[str, Any]]:
        return [r for v in vols for r in vol_records.get(v, [])]

    if args.mode == "holdout":
        tr_rec, va_rec, te_rec = _collect(tr_vols), _collect(va_vols), _collect(te_vols)
        out_pt = args.output_dir / f"bhsd_{args.arch}_{args.task}.pt"
        res, vis = train_single_run(args.arch, tr_rec, va_rec, te_rec, cache_subdir, args, output_pt=out_pt, run_label="holdout")
        fig_dir = args.output_dir / ("figures_multilabel" if args.task == "multilabel_full" else "figures")
        save_publication_figures({args.arch: res}, fig_dir, BHSD_CLASS_NAMES, vis)

    elif args.mode == "ablation":
        tr_rec, va_rec, te_rec = _collect(tr_vols), _collect(va_vols), _collect(te_vols)
        arch_list: list[ArchMode] = ["cnn_only", "vit_only", "hybrid_concat", "hybrid_moe_guided"]
        results: dict[str, dict[str, Any]] = {}
        flagship_vis: list[dict[str, Any]] = []
        for a_mode in arch_list:
            out_pt = args.output_dir / f"bhsd_{a_mode}_{args.task}.pt"
            res, vis = train_single_run(a_mode, tr_rec, va_rec, te_rec, cache_subdir, args, output_pt=out_pt, run_label="ablation")
            results[a_mode] = res
            if vis:
                flagship_vis = vis
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

        significance = compare_ablation_models(results, proposed_key="hybrid_moe_guided")
        report_doc = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "split_sha256": split_doc["sha256"],
            "task_mode": args.task,
            "input_mode": args.input_mode,
            "models": {
                k: {mk: mv for mk, mv in v.items() if mk not in ("sample_correct", "sample_cam_energy")}
                for k, v in results.items()
            },
            "statistical_significance": significance,
        }
        (args.output_dir / f"ablation_report_{args.task}.json").write_text(json.dumps(report_doc, indent=2) + "\n", encoding="utf-8")
        write_markdown_ablation_table(results, significance, args.output_dir / f"ablation_report_{args.task}.md")
        figs = save_publication_figures(results, args.output_dir / "figures", BHSD_CLASS_NAMES, flagship_vis)
        print(f"\nSaved Ablation Report + {len(figs)} publication figures in {args.output_dir}")

    else:  # cv5 Research Track C
        folds = split_doc["cv_5fold"]["folds"]
        fold_names = [f"fold_{i}" for i in range(5)]
        fold_results: list[dict[str, Any]] = []
        for fi, test_f in enumerate(fold_names):
            val_f = fold_names[(fi + 1) % 5]
            train_fs = [f for f in fold_names if f not in (test_f, val_f)]
            te_v = folds[test_f]
            va_v = folds[val_f]
            tr_v = [v for f in train_fs for v in folds[f]]
            if args.smoke:
                tr_v, va_v, te_v = tr_v[:8], va_v[:3], te_v[:3]
            out_pt = args.output_dir / f"cv5_{args.arch}_{args.task}_{test_f}.pt"
            res, _ = train_single_run(
                args.arch,
                _collect(tr_v),
                _collect(va_v),
                _collect(te_v),
                cache_subdir,
                args,
                output_pt=out_pt,
                run_label=f"cv5_{test_f}",
            )
            fold_results.append({"fold": test_f, **{k: v for k, v in res.items() if k not in ("sample_correct", "sample_cam_energy", "history")}})

        def _agg(key: str) -> dict[str, float | None]:
            vals = [float(r[key]) for r in fold_results if r.get(key) is not None]
            if not vals:
                return {"mean": None, "std": None}
            return {"mean": round(float(np.mean(vals)), 4), "std": round(float(np.std(vals)), 4)}

        cv_summary = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "split_sha256": split_doc["sha256"],
            "arch_mode": args.arch,
            "task_mode": args.task,
            "input_mode": args.input_mode,
            "aggregate_5fold": {
                "accuracy": _agg("accuracy"),
                "macro_f1": _agg("macro_f1"),
                "macro_auroc": _agg("macro_auroc"),
                "gradcam_pointing_game_hit_rate": _agg("gradcam_pointing_game_hit_rate"),
                "gradcam_mean_energy_inside_mask": _agg("gradcam_mean_energy_inside_mask"),
                "mean_disagreement_js": _agg("mean_disagreement_js"),
            },
            "folds": fold_results,
        }
        cv_path = args.output_dir / f"cv5_summary_{args.arch}_{args.task}.json"
        cv_path.write_text(json.dumps(cv_summary, indent=2) + "\n", encoding="utf-8")
        print(f"\nSaved 5-Fold CV summary to {cv_path}")
        print(json.dumps(cv_summary["aggregate_5fold"], indent=2))


if __name__ == "__main__":
    main()
