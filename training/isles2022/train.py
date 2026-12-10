"""Reproducible 3D ResUNet training pipeline for ISLES-2022 ischemic stroke segmentation.

Uses the exact preprocessing and architecture from `services/model-service` so training
and Contract v1.0 HTTP inference share identical voxel normalization, spacing, and transforms.

Examples:
  # Fast local smoke training on Quadro T1000 (verifies full train -> export -> HTTP serve pipeline)
  uv run --project services/model-service python training/isles2022/train.py --smoke

  # Full reproducible training (2-channel DWI+ADC, 100 epochs, optimal on 8-16GB GPU / Kaggle / Colab)
  uv run --project services/model-service python training/isles2022/train.py --epochs 100 --base-channels 32

  # 3-channel ablation (DWI+ADC+resampled FLAIR)
  uv run --project services/model-service python training/isles2022/train.py --sequences DWI ADC FLAIR --epochs 100
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import random
import sys
import time
import zipfile

import nibabel as nib
import numpy as np
from scipy.ndimage import affine_transform, zoom
from scipy.optimize import minimize_scalar
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset

REPO_ROOT = Path(__file__).resolve().parents[2]
MODEL_SERVICE_ROOT = REPO_ROOT / "services" / "model-service"
if str(MODEL_SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(MODEL_SERVICE_ROOT))

from model_service.arch import HybridResUNet3DViT, ResUNet3D, build_segmentation_model  # noqa: E402
from model_service.preprocess import (  # noqa: E402
    POSTPROCESSING_VERSION,
    PREPROCESSING_VERSION,
    normalize_channel,
    resample_to_target_spacing,
    sliding_window_inference,
)


def _read_nifti_from_zip(zf: zipfile.ZipFile, member: str) -> nib.Nifti1Image:
    raw = zf.read(member)
    holder = nib.FileHolder(fileobj=io.BytesIO(raw))
    return nib.Nifti1Image.from_file_map({"header": holder, "image": holder})


def _resample_flair_to_dwi(flair_img: nib.Nifti1Image, dwi_img: nib.Nifti1Image) -> np.ndarray:
    """Resample FLAIR volume onto the DWI voxel grid using their RAS+ world affines."""
    dwi_to_flair = np.linalg.inv(np.asarray(flair_img.affine, dtype=np.float64)) @ np.asarray(
        dwi_img.affine, dtype=np.float64
    )
    return affine_transform(
        flair_img.get_fdata(dtype=np.float32),
        matrix=dwi_to_flair[:3, :3],
        offset=dwi_to_flair[:3, 3],
        output_shape=dwi_img.shape[:3],
        order=1,
        mode="constant",
        cval=0.0,
    ).astype(np.float32)


def prepare_subject_cache(
    subject_ids: list[str],
    zip_path: Path,
    inventory: dict,
    cache_dir: Path,
    sequences: list[str],
    target_spacing: tuple[float, float, float],
) -> list[Path]:
    """Extract and preprocess requested subjects into compact .npz files (exact model-service recipe)."""
    seq_tag = "_".join(s.lower() for s in sequences)
    out_dir = cache_dir / f"{seq_tag}_sp{target_spacing[0]:.1f}"
    out_dir.mkdir(parents=True, exist_ok=True)

    paths: list[Path] = []
    missing = [sid for sid in subject_ids if not (out_dir / f"{sid}.npz").is_file()]
    if missing:
        print(f"Preparing {len(missing)} subjects into {out_dir} (sequences={sequences})...")
        with zipfile.ZipFile(zip_path, "r") as zf:
            for idx, sid in enumerate(missing, start=1):
                entry = inventory[sid]
                dwi_img = _read_nifti_from_zip(zf, entry["dwi"]["path"])
                adc_img = _read_nifti_from_zip(zf, entry["adc"]["path"])
                msk_img = _read_nifti_from_zip(zf, entry["msk"]["path"])

                dwi_data = dwi_img.get_fdata(dtype=np.float32)
                adc_data = adc_img.get_fdata(dtype=np.float32)
                # Handle floating-point scaling noise (0.9999999997671694) documented in ISLES audit
                msk_data = (msk_img.get_fdata(dtype=np.float32) >= 0.5).astype(np.uint8)

                seq_map: dict[str, np.ndarray] = {"DWI": dwi_data, "ADC": adc_data}
                if "FLAIR" in sequences:
                    flair_img = _read_nifti_from_zip(zf, entry["flair"]["path"])
                    seq_map["FLAIR"] = _resample_flair_to_dwi(flair_img, dwi_img)

                fg_mask = dwi_data > 0
                norm_channels = [normalize_channel(seq_map[s], fg_mask) for s in sequences]
                stacked, prep_affine, _ = resample_to_target_spacing(
                    norm_channels, dwi_img.affine, target_spacing
                )

                if stacked.shape[1:] != msk_data.shape:
                    actual_zoom = [stacked.shape[i + 1] / msk_data.shape[i] for i in range(3)]
                    msk_prep = (
                        zoom(
                            msk_data.astype(np.float32),
                            actual_zoom,
                            order=0,
                            grid_mode=True,
                            mode="grid-constant",
                        )
                        > 0.5
                    ).astype(np.uint8)
                else:
                    msk_prep = msk_data

                np.savez_compressed(
                    out_dir / f"{sid}.npz",
                    image=stacked.astype(np.float16),
                    mask=msk_prep.astype(np.uint8),
                    native_affine=np.asarray(dwi_img.affine, dtype=np.float64),
                    prep_affine=np.asarray(prep_affine, dtype=np.float64),
                )
                if idx % 25 == 0 or idx == len(missing):
                    print(f"  cached {idx}/{len(missing)}")

    for sid in subject_ids:
        paths.append(out_dir / f"{sid}.npz")
    return paths


class IslesPatchDataset(Dataset):
    """Balanced 3D patch sampler (70% lesion-centered / 30% random foreground) with MRI augmentations."""

    def __init__(
        self,
        npz_paths: list[Path],
        patch_size: tuple[int, int, int] = (64, 64, 48),
        patches_per_subject: int = 4,
        lesion_ratio: float = 0.7,
        augment: bool = True,
    ) -> None:
        self.patch_size = patch_size
        self.patches_per_subject = patches_per_subject
        self.lesion_ratio = lesion_ratio
        self.augment = augment
        self.samples: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
        for path in npz_paths:
            with np.load(path) as data:
                img = data["image"].astype(np.float32)
                msk = data["mask"].astype(np.uint8)
            pos_coords = np.argwhere(msk > 0)
            self.samples.append((img, msk, pos_coords))

    def __len__(self) -> int:
        return len(self.samples) * self.patches_per_subject

    def _extract_patch(self, img: np.ndarray, msk: np.ndarray, pos_coords: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        c, sx, sy, sz = img.shape
        px, py, pz = self.patch_size

        pad_x, pad_y, pad_z = max(0, px - sx), max(0, py - sy), max(0, pz - sz)
        if pad_x or pad_y or pad_z:
            img = np.pad(img, ((0, 0), (0, pad_x), (0, pad_y), (0, pad_z)), mode="constant")
            msk = np.pad(msk, ((0, pad_x), (0, pad_y), (0, pad_z)), mode="constant")
            _, sx, sy, sz = img.shape

        if pos_coords.shape[0] > 0 and random.random() < self.lesion_ratio:
            center = pos_coords[random.randrange(pos_coords.shape[0])]
            jx = random.randint(-px // 4, px // 4)
            jy = random.randint(-py // 4, py // 4)
            jz = random.randint(-pz // 4, pz // 4)
            x0 = max(0, min(int(center[0]) - px // 2 + jx, sx - px))
            y0 = max(0, min(int(center[1]) - py // 2 + jy, sy - py))
            z0 = max(0, min(int(center[2]) - pz // 2 + jz, sz - pz))
        else:
            x0 = random.randint(0, max(0, sx - px))
            y0 = random.randint(0, max(0, sy - py))
            z0 = random.randint(0, max(0, sz - pz))

        patch_img = img[:, x0 : x0 + px, y0 : y0 + py, z0 : z0 + pz].copy()
        patch_msk = msk[x0 : x0 + px, y0 : y0 + py, z0 : z0 + pz].copy()
        return patch_img, patch_msk

    def _augment(self, img: np.ndarray, msk: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        for axis in (1, 2, 3):
            if random.random() < 0.5:
                img = np.flip(img, axis=axis).copy()
                msk = np.flip(msk, axis=axis - 1).copy()
        if random.random() < 0.5:
            scale = np.random.uniform(0.88, 1.12, size=(img.shape[0], 1, 1, 1)).astype(np.float32)
            shift = np.random.uniform(-0.1, 0.1, size=(img.shape[0], 1, 1, 1)).astype(np.float32)
            fg = np.abs(img[0]) > 1e-5
            img = np.where(fg[None, ...], img * scale + shift, 0.0).astype(np.float32)
        if random.random() < 0.3:
            noise = np.random.normal(0.0, 0.05, size=img.shape).astype(np.float32)
            fg = np.abs(img[0]) > 1e-5
            img = np.where(fg[None, ...], img + noise, 0.0).astype(np.float32)
        return img, msk

    def __getitem__(self, idx: int) -> tuple[torch.Tensor, torch.Tensor]:
        img, msk, pos_coords = self.samples[idx % len(self.samples)]
        p_img, p_msk = self._extract_patch(img, msk, pos_coords)
        if self.augment:
            p_img, p_msk = self._augment(p_img, p_msk)
        return torch.from_numpy(p_img), torch.from_numpy(p_msk[None, ...].astype(np.float32))


class DiceBCELoss(nn.Module):
    def __init__(self, pos_weight: float = 2.0, smooth: float = 1.0) -> None:
        super().__init__()
        self.register_buffer("pos_weight", torch.tensor([pos_weight], dtype=torch.float32))
        self.smooth = smooth

    def forward(self, logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
        bce = nn.functional.binary_cross_entropy_with_logits(
            logits, targets, pos_weight=self.pos_weight.to(logits.device)
        )
        probs = torch.sigmoid(logits)
        dims = (1, 2, 3, 4)
        intersection = torch.sum(probs * targets, dim=dims)
        denom = torch.sum(probs, dim=dims) + torch.sum(targets, dim=dims)
        dice_loss = 1.0 - ((2.0 * intersection + self.smooth) / (denom + self.smooth)).mean()
        return 0.5 * bce + 0.5 * dice_loss


class FocalTverskyDiceBCELoss(nn.Module):
    """Combined Focal Tversky + Soft Dice + Weighted BCE for tiny/punctate ischemic stroke lesions."""

    def __init__(
        self,
        pos_weight: float = 2.5,
        alpha: float = 0.3,
        beta: float = 0.7,
        gamma: float = 1.33,
        smooth: float = 1.0,
    ) -> None:
        super().__init__()
        self.register_buffer("pos_weight", torch.tensor([pos_weight], dtype=torch.float32))
        self.alpha = alpha
        self.beta = beta
        self.gamma = gamma
        self.smooth = smooth

    def forward(self, logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
        bce = nn.functional.binary_cross_entropy_with_logits(
            logits, targets, pos_weight=self.pos_weight.to(logits.device)
        )
        probs = torch.sigmoid(logits)
        dims = (1, 2, 3, 4)
        tp = torch.sum(probs * targets, dim=dims)
        fp = torch.sum(probs * (1.0 - targets), dim=dims)
        fn = torch.sum((1.0 - probs) * targets, dim=dims)
        dice_loss = 1.0 - ((2.0 * tp + self.smooth) / (2.0 * tp + fp + fn + self.smooth)).mean()
        tversky = (tp + self.smooth) / (tp + self.alpha * fp + self.beta * fn + self.smooth)
        focal_tversky = torch.pow(1.0 - tversky, self.gamma).mean()
        return 0.35 * bce + 0.35 * dice_loss + 0.30 * focal_tversky


def compute_binary_dice(pred_bin: np.ndarray, gt_bin: np.ndarray) -> float | None:
    p = pred_bin.astype(bool)
    g = gt_bin.astype(bool)
    denom = int(p.sum()) + int(g.sum())
    if denom == 0:
        return None
    inter = int(np.count_nonzero(p & g))
    return float(2.0 * inter / denom)


def evaluate_validation_split(
    model: ResUNet3D,
    val_paths: list[Path],
    device: torch.device,
    patch_size: tuple[int, int, int],
    threshold: float = 0.5,
    collect_logits_for_calibration: bool = False,
) -> tuple[dict, float]:
    dices: list[float] = []
    cal_probs: list[np.ndarray] = []
    cal_targets: list[np.ndarray] = []

    for path in val_paths:
        with np.load(path) as data:
            img = data["image"].astype(np.float32)
            msk = data["mask"].astype(np.uint8)
        prob, _ = sliding_window_inference(
            model, img, device=device, patch_size=patch_size, overlap=0.5, mc_passes=1, temperature=1.0
        )
        pred_bin = (prob >= threshold).astype(np.uint8)
        d = compute_binary_dice(pred_bin, msk)
        if d is not None:
            dices.append(d)
        if collect_logits_for_calibration:
            fg = np.abs(img[0]) > 1e-5
            if np.any(fg):
                p_fg = prob[fg]
                y_fg = msk[fg]
                # Stratified subsample for bounded memory calibration fitting
                if p_fg.size > 20_000:
                    pos = np.where(y_fg > 0)[0]
                    neg = np.where(y_fg == 0)[0]
                    rng = np.random.default_rng(42)
                    chosen_neg = rng.choice(neg, size=min(len(neg), 15_000), replace=False)
                    idx = np.concatenate([pos, chosen_neg])
                    cal_probs.append(p_fg[idx])
                    cal_targets.append(y_fg[idx])
                else:
                    cal_probs.append(p_fg)
                    cal_targets.append(y_fg)

    opt_temp = 1.0
    if collect_logits_for_calibration and cal_probs:
        all_p = np.clip(np.concatenate(cal_probs).astype(np.float64), 1e-6, 1.0 - 1e-6)
        all_y = (np.concatenate(cal_targets) > 0).astype(np.float64)
        z = np.log(all_p / (1.0 - all_p))

        def nll(t: float) -> float:
            sz = z / max(t, 0.05)
            return float(np.mean(np.maximum(sz, 0) - sz * all_y + np.log1p(np.exp(-np.abs(sz)))))

        res = minimize_scalar(nll, bounds=(0.2, 4.0), method="bounded")
        opt_temp = round(float(res.x), 3)

    metrics = {
        "val_evaluated_cases": len(dices),
        "val_dice_mean": round(float(np.mean(dices)), 4) if dices else 0.0,
        "val_dice_median": round(float(np.median(dices)), 4) if dices else 0.0,
        "val_dice_std": round(float(np.std(dices)), 4) if dices else 0.0,
    }
    return metrics, opt_temp


def main() -> None:
    parser = argparse.ArgumentParser(description="Train 3D ResUNet / HybridResUNet3DViT on ISLES-2022")
    parser.add_argument("--arch", choices=["ResUNet3D", "HybridResUNet3DViT"], default="HybridResUNet3DViT")
    parser.add_argument("--transformer-layers", type=int, default=2)
    parser.add_argument("--transformer-heads", type=int, default=4)
    parser.add_argument("--no-deep-supervision", action="store_true")
    parser.add_argument("--loss", choices=["dice_bce", "focal_tversky"], default="focal_tversky")
    parser.add_argument("--sequences", nargs="+", default=["DWI", "ADC"], choices=["DWI", "ADC", "FLAIR"])
    parser.add_argument("--epochs", type=int, default=60)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--base-channels", type=int, default=24)
    parser.add_argument("--patches-per-subject", type=int, default=4)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--seed", type=int, default=20261028)
    parser.add_argument("--val-interval", type=int, default=5)
    parser.add_argument("--max-train-subjects", type=int, default=0, help="0 = all 175 train subjects")
    parser.add_argument("--max-val-subjects", type=int, default=0, help="0 = all 25 val subjects")
    parser.add_argument("--smoke", action="store_true", help="Fast pipeline validation training (~1-2 min)")
    parser.add_argument(
        "--output",
        type=Path,
        default=REPO_ROOT / "data" / "models" / "isles2022_hybrid_resunet3d_vit.pt",
    )
    args = parser.parse_args()

    if args.smoke:
        args.epochs = min(args.epochs, 4)
        args.base_channels = 16
        args.patches_per_subject = 3
        args.val_interval = 2
        args.max_train_subjects = 12 if args.max_train_subjects == 0 else args.max_train_subjects
        args.max_val_subjects = 4 if args.max_val_subjects == 0 else args.max_val_subjects

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)

    split_path = Path(__file__).resolve().parent / "split_v1.json"
    inv_path = REPO_ROOT / "docs" / "dataset-assessment" / "ISLES2022_subject_inventory.json"
    zip_path = REPO_ROOT / "data" / "datasets" / "isles-2022" / "isles-2022-brain-stoke-dataset.zip"
    cache_dir = REPO_ROOT / "data" / "isles2022_cache"

    split_doc = json.loads(split_path.read_text(encoding="utf-8"))
    inventory = json.loads(inv_path.read_text(encoding="utf-8"))

    train_sids = list(split_doc["splits"]["train"])
    val_sids = list(split_doc["splits"]["val"])
    if args.max_train_subjects > 0:
        train_sids = train_sids[: args.max_train_subjects]
    if args.max_val_subjects > 0:
        val_sids = val_sids[: args.max_val_subjects]

    # NEVER touch split_doc["splits"]["test"] during training or hyperparameter selection!
    target_spacing = (2.0, 2.0, 2.0)
    patch_size = (64, 64, 48)
    train_paths = prepare_subject_cache(train_sids, zip_path, inventory, cache_dir, args.sequences, target_spacing)
    val_paths = prepare_subject_cache(val_sids, zip_path, inventory, cache_dir, args.sequences, target_spacing)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Device: {device} | Train subjects: {len(train_paths)} | Val subjects: {len(val_paths)} | Sequences: {args.sequences}")

    train_ds = IslesPatchDataset(
        train_paths, patch_size=patch_size, patches_per_subject=args.patches_per_subject, augment=True
    )
    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, num_workers=0, pin_memory=(device.type == "cuda"))

    model_cfg = {
        "arch": args.arch,
        "in_channels": len(args.sequences),
        "base_channels": args.base_channels,
        "dropout": 0.15,
        "transformer_layers": args.transformer_layers,
        "transformer_heads": args.transformer_heads,
        "deep_supervision": not args.no_deep_supervision,
    }
    model = build_segmentation_model(model_cfg).to(device)
    param_count = sum(p.numel() for p in model.parameters())
    print(f"{args.arch} parameters: {param_count:,}")

    criterion: nn.Module = (
        FocalTverskyDiceBCELoss(pos_weight=2.5).to(device)
        if args.loss == "focal_tversky"
        else DiceBCELoss(pos_weight=2.5).to(device)
    )
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, args.epochs))
    scaler = torch.amp.GradScaler("cuda", enabled=(device.type == "cuda"))

    best_val_dice = -1.0
    best_state: dict | None = None
    best_metrics: dict = {}
    history: list[dict] = []
    t0 = time.monotonic()

    for epoch in range(1, args.epochs + 1):
        model.train()
        running_loss = 0.0
        steps = 0
        for batch_x, batch_y in train_loader:
            batch_x = batch_x.to(device, non_blocking=True)
            batch_y = batch_y.to(device, non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            with torch.amp.autocast(device_type=device.type, enabled=(device.type == "cuda")):
                if isinstance(model, HybridResUNet3DViT) and model.deep_supervision:
                    logits, aux_list = model.forward_with_deep_supervision(batch_x)
                    loss = criterion(logits, batch_y)
                    if len(aux_list) >= 2:
                        loss = loss + 0.25 * criterion(aux_list[0], batch_y) + 0.15 * criterion(aux_list[1], batch_y)
                else:
                    logits = model(batch_x)
                    loss = criterion(logits, batch_y)
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            scaler.step(optimizer)
            scaler.update()
            running_loss += float(loss.item())
            steps += 1
        scheduler.step()
        avg_loss = round(running_loss / max(1, steps), 4)
        row = {"epoch": epoch, "train_loss": avg_loss, "lr": round(scheduler.get_last_lr()[0], 6)}

        if epoch % args.val_interval == 0 or epoch == args.epochs:
            val_m, _ = evaluate_validation_split(model, val_paths, device, patch_size)
            row.update(val_m)
            print(
                f"Epoch {epoch:03d}/{args.epochs:03d} | loss={avg_loss:.4f} | "
                f"val_dice_mean={val_m['val_dice_mean']:.4f} | val_dice_median={val_m['val_dice_median']:.4f}"
            )
            if val_m["val_dice_mean"] > best_val_dice:
                best_val_dice = val_m["val_dice_mean"]
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
                best_metrics = dict(val_m)
        else:
            print(f"Epoch {epoch:03d}/{args.epochs:03d} | loss={avg_loss:.4f}")
        history.append(row)

    if best_state is not None:
        model.load_state_dict(best_state)
        model.to(device)

    # Fit post-hoc temperature scaling strictly on validation split
    final_val_metrics, opt_temp = evaluate_validation_split(
        model, val_paths, device, patch_size, collect_logits_for_calibration=True
    )
    elapsed_sec = round(time.monotonic() - t0, 2)
    print(f"Final validation: {final_val_metrics} | Optimal temperature T*={opt_temp} | Elapsed={elapsed_sec}s")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    is_smoke = bool(args.smoke or args.max_train_subjects > 0 or args.epochs < 20)
    training_stage = "smoke_validation" if is_smoke else "full_training"
    ckpt = {
        "state_dict": {k: v.detach().cpu() for k, v in model.state_dict().items()},
        "config": {
            "arch": args.arch,
            "in_channels": len(args.sequences),
            "base_channels": args.base_channels,
            "dropout": 0.15,
            "transformer_layers": args.transformer_layers,
            "transformer_heads": args.transformer_heads,
            "deep_supervision": not args.no_deep_supervision,
            "loss": args.loss,
            "required_sequences": list(args.sequences),
            "target_spacing": list(target_spacing),
            "patch_size": list(patch_size),
            "threshold": 0.5,
            "temperature": opt_temp,
        },
        "metadata": {
            "trained_at_utc": datetime.now(timezone.utc).isoformat(),
            "training_stage": training_stage,
            "dataset": "ISLES-2022",
            "split_file": "training/isles2022/split_v1.json",
            "split_sha256": split_doc["sha256"],
            "train_subject_count": len(train_paths),
            "val_subject_count": len(val_paths),
            "heldout_test_excluded": True,
            "epochs": args.epochs,
            "seed": args.seed,
            "param_count": param_count,
            "elapsed_seconds": elapsed_sec,
            "device": str(device),
            "best_val_metrics": best_metrics,
            "final_val_metrics": final_val_metrics,
            "preprocessing_version": PREPROCESSING_VERSION,
            "postprocessing_version": POSTPROCESSING_VERSION,
        },
    }
    torch.save(ckpt, args.output)
    weights_sha = hashlib.sha256(args.output.read_bytes()).hexdigest()

    # Export exact Contract v1.0 registration manifest + model card next to weights
    model_profile = {
        "contract_version": "1.0",
        "required_sequences": list(args.sequences),
        "input_array_order": "ijk",
        "spatial_units": "mm",
        "output_grid": "source",
        "labels": {"background": 0, "lesion": 1},
        "preprocessing_owner": "service",
        "preprocessing_recipe": (
            f"Foreground-masked (DWI>0) 0.5%-99.5% clipped Z-score per channel + cell-centered "
            f"isotropic resampling to {list(target_spacing)} mm ({PREPROCESSING_VERSION})."
        ),
        "postprocessing_recipe": (
            f"Gaussian-weighted 3D sliding-window ({list(patch_size)}, 50% overlap) with 3D MC Dropout "
            f"mean temperature-scaled sigmoid (T*={opt_temp}), affine inverse map to native grid, "
            f"foreground masking, and binary threshold 0.5 ({POSTPROCESSING_VERSION})."
        ),
        "probability_semantics": "Mean voxelwise foreground sigmoid probability across MC Dropout forward passes.",
        "uncertainty_method": "Monte Carlo Dropout 3D (Gal & Ghahramani 2016) across ResUNet3D decoder/encoder blocks.",
        "calibration_limitations": (
            "Research Use Only. Temperature scaled on ISLES-2022 internal validation split only; "
            "not validated for external clinical scanners or clinical prognosis."
        ),
    }

    card_path = args.output.with_suffix(".model_card.json")
    card_path.write_text(
        json.dumps(
            {
                "name": f"NeuroStroke {args.arch} ({'+'.join(args.sequences)})",
                "version": "1.0.0-smoke" if is_smoke else "1.0.0",
                "adapter": "http",
                "weights_file": str(args.output),
                "weights_sha256": weights_sha,
                "weights_bytes": args.output.stat().st_size,
                "profile": model_profile,
                "environment": {
                    "python": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
                    "torch": torch.__version__,
                    "numpy": np.__version__,
                    "nibabel": nib.__version__,
                },
                "metadata": ckpt["metadata"],
                "history": history,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Saved weights: {args.output} ({args.output.stat().st_size / 1024**2:.2f} MiB)")
    print(f"Weights SHA-256: {weights_sha}")
    print(f"Saved model card: {card_path}")


if __name__ == "__main__":
    main()
