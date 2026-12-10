"""5-Class Intracranial Hemorrhage Classifier + Pure-PyTorch Grad-CAM on BHSD CT slices.

Key scientific safeguards:
- Uses the audited 1,442 single-class axial CT slices from `BHSD_single_class_candidate/single_class_slices.csv`
  (excludes the 4 geometry-mismatched volumes and mixed/empty slices; scope clearly documented).
- Splits strictly by `volume_file` (grouped split) so slices from the same CT scan never leak across splits.
- Applies radiological 3-window CT encoding (Brain [40,80], Subdural [75,215], Soft/Bone [600,2800]) as 3 channels.
- Fine-tunes ImageNet-pretrained DenseNet121 (zero medical data leakage) with inverse-frequency class weights.
- Generates authentic Grad-CAM heatmaps using native PyTorch hooks and evaluates localization against BHSD pixel masks
  (Pointing Game hit rate + Energy-inside-mask ratio).
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
from pathlib import Path
import random
import zipfile

import nibabel as nib
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.utils.data import DataLoader, Dataset
import torchvision.models as tv_models

CLASS_NAMES = [
    "epidural",          # label 1 -> idx 0
    "intraparenchymal",  # label 2 -> idx 1
    "intraventricular",  # label 3 -> idx 2
    "subarachnoid",      # label 4 -> idx 3
    "subdural",          # label 5 -> idx 4
]


def ct_three_window_rgb(slice_hu: np.ndarray) -> np.ndarray:
    """Encode raw CT Hounsfield Units into 3 radiological windows normalized to [0, 1]."""
    windows = [
        (40.0, 80.0),     # Brain parenchyma window
        (75.0, 215.0),    # Subdural / blood window
        (600.0, 2800.0),  # Bone / skull interface window
    ]
    channels = []
    for level, width in windows:
        low = level - width / 2.0
        high = level + width / 2.0
        clipped = np.clip(slice_hu.astype(np.float32), low, high)
        channels.append((clipped - low) / max(width, 1e-6))
    return np.stack(channels, axis=0).astype(np.float32)


def load_ras_volume_from_zip(zf: zipfile.ZipFile, member: str) -> np.ndarray:
    raw = zf.read(member)
    decompressed = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
    holder = nib.FileHolder(fileobj=io.BytesIO(decompressed))
    img = nib.Nifti1Image.from_file_map({"header": holder, "image": holder})
    canonical = nib.as_closest_canonical(img)
    return canonical.get_fdata(dtype=np.float32)


def build_volume_grouped_split(csv_path: Path, seed: int = 20261028) -> dict[str, list[dict]]:
    rows = list(csv.DictReader(csv_path.open("r", encoding="utf-8")))
    by_vol: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_vol[row["volume_file"]].append(row)

    # Sort volumes by their rarest contained class so all 5 classes appear in train/val/test
    class_freq = defaultdict(int)
    for row in rows:
        class_freq[int(row["label"])] += 1

    vols = sorted(by_vol.keys())
    rng = random.Random(seed)
    rng.shuffle(vols)
    vols.sort(key=lambda v: min(class_freq[int(r["label"])] for r in by_vol[v]))

    splits: dict[str, list[dict]] = {"train": [], "val": [], "test": []}
    vol_splits: dict[str, str] = {}
    for idx, vol in enumerate(vols):
        mod = idx % 10
        sp = "test" if mod in (0, 1) else "val" if mod == 2 else "train"
        vol_splits[vol] = sp
        splits[sp].extend(by_vol[vol])

    # Verify zero volume overlap across splits
    tr_v = {r["volume_file"] for r in splits["train"]}
    va_v = {r["volume_file"] for r in splits["val"]}
    te_v = {r["volume_file"] for r in splits["test"]}
    assert tr_v.isdisjoint(va_v) and tr_v.isdisjoint(te_v) and va_v.isdisjoint(te_v)
    return splits


def prepare_bhsd_cache(zip_path: Path, splits: dict[str, list[dict]], cache_dir: Path, img_size: int = 224) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    needed_by_vol: dict[str, list[dict]] = defaultdict(list)
    for rows in splits.values():
        for row in rows:
            key = f"{Path(row['volume_file']).stem}_s{int(row['canonical_slice_index_zero_based']):03d}.npz"
            if not (cache_dir / key).is_file():
                needed_by_vol[row["volume_file"]].append(row)

    if not needed_by_vol:
        return
    print(f"Extracting {sum(len(v) for v in needed_by_vol.values())} slices from {len(needed_by_vol)} CT volumes...")
    with zipfile.ZipFile(zip_path, "r") as zf:
        for idx, (vol_file, vol_rows) in enumerate(needed_by_vol.items(), start=1):
            img_vol = load_ras_volume_from_zip(zf, vol_rows[0]["image_member"])
            msk_vol = load_ras_volume_from_zip(zf, vol_rows[0]["mask_member"])
            for row in vol_rows:
                s_idx = int(row["canonical_slice_index_zero_based"])
                label_idx = int(row["label"]) - 1
                rgb = ct_three_window_rgb(img_vol[:, :, s_idx])
                gt_mask = (np.round(msk_vol[:, :, s_idx]) == int(row["label"])).astype(np.float32)

                # Resize cleanly to (img_size, img_size)
                t_rgb = F.interpolate(
                    torch.from_numpy(rgb)[None, ...], size=(img_size, img_size), mode="bilinear", align_corners=False
                )[0].numpy()
                t_msk = F.interpolate(
                    torch.from_numpy(gt_mask)[None, None, ...], size=(img_size, img_size), mode="nearest"
                )[0, 0].numpy()

                key = f"{Path(vol_file).stem}_s{s_idx:03d}.npz"
                np.savez_compressed(
                    cache_dir / key,
                    image=t_rgb.astype(np.float16),
                    mask=t_msk.astype(np.uint8),
                    label=np.int64(label_idx),
                )
            if idx % 25 == 0 or idx == len(needed_by_vol):
                print(f"  processed {idx}/{len(needed_by_vol)} volumes")


class BhsdSliceDataset(Dataset):
    IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)[:, None, None]
    IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)[:, None, None]

    def __init__(self, rows: list[dict], cache_dir: Path, augment: bool = False) -> None:
        self.rows = rows
        self.cache_dir = cache_dir
        self.augment = augment

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, idx: int):
        row = self.rows[idx]
        key = f"{Path(row['volume_file']).stem}_s{int(row['canonical_slice_index_zero_based']):03d}.npz"
        with np.load(self.cache_dir / key) as data:
            img = data["image"].astype(np.float32)
            msk = data["mask"].astype(np.uint8)
            lbl = int(data["label"])
        if self.augment:
            if random.random() < 0.5:
                img = np.flip(img, axis=2).copy()
                msk = np.flip(msk, axis=1).copy()
            if random.random() < 0.5:
                k = random.choice([0, 1, 3])
                if k:
                    img = np.rot90(img, k, axes=(1, 2)).copy()
                    msk = np.rot90(msk, k, axes=(0, 1)).copy()
        img_norm = (img - self.IMAGENET_MEAN) / self.IMAGENET_STD
        return torch.from_numpy(img_norm), torch.tensor(lbl, dtype=torch.long), torch.from_numpy(msk)


class DenseNetGradCAM:
    """Native PyTorch Grad-CAM extractor (Selvaraju et al., ICCV 2017) with zero extra dependencies."""

    def __init__(self, model: nn.Module, target_layer: nn.Module) -> None:
        self.model = model
        self.activations: torch.Tensor | None = None
        self.gradients: torch.Tensor | None = None
        self._handles = [
            target_layer.register_forward_hook(self._save_act),
            target_layer.register_full_backward_hook(self._save_grad),
        ]

    def _save_act(self, _module, _inp, output) -> None:
        self.activations = output.detach()

    def _save_grad(self, _module, _grad_in, grad_out) -> None:
        self.gradients = grad_out[0].detach()

    def generate(self, x: torch.Tensor, class_idx: int | None = None) -> tuple[np.ndarray, int, float]:
        self.model.eval()
        x = x.requires_grad_(True)
        logits = self.model(x)
        probs = torch.softmax(logits, dim=1)
        pred_cls = int(torch.argmax(probs, dim=1).item()) if class_idx is None else int(class_idx)
        conf = float(probs[0, pred_cls].item())
        self.model.zero_grad()
        logits[0, pred_cls].backward()
        assert self.activations is not None and self.gradients is not None
        weights = self.gradients.mean(dim=(2, 3), keepdim=True)
        cam = F.relu((weights * self.activations).sum(dim=1, keepdim=True))
        cam = F.interpolate(cam, size=x.shape[2:], mode="bilinear", align_corners=False)[0, 0]
        cam_np = cam.cpu().numpy()
        max_val = float(cam_np.max())
        if max_val > 1e-8:
            cam_np = cam_np / max_val
        return cam_np.astype(np.float32), pred_cls, conf

    def close(self) -> None:
        for h in self._handles:
            h.remove()


def evaluate_classifier_and_gradcam(model: nn.Module, loader: DataLoader, device: torch.device) -> dict:
    model.eval()
    preds: list[int] = []
    targets: list[int] = []
    pointing_hits = 0
    pointing_total = 0
    energy_ratios: list[float] = []

    cam_tool = DenseNetGradCAM(model, model.features.denseblock4)  # type: ignore[attr-defined]
    try:
        for x, y, msk in loader:
            x = x.to(device)
            with torch.no_grad():
                logits = model(x)
                batch_preds = torch.argmax(logits, dim=1).cpu().tolist()
            preds.extend(batch_preds)
            targets.extend(y.tolist())

            # Evaluate Grad-CAM pointing game & mask energy on every sample in this split
            for i in range(x.shape[0]):
                gt_mask = msk[i].numpy() > 0
                if not np.any(gt_mask):
                    continue
                cam, _, _ = cam_tool.generate(x[i : i + 1], class_idx=batch_preds[i])
                peak = np.unravel_index(int(np.argmax(cam)), cam.shape)
                pointing_total += 1
                if gt_mask[peak]:
                    pointing_hits += 1
                total_energy = float(cam.sum())
                if total_energy > 1e-8:
                    energy_ratios.append(float(cam[gt_mask].sum() / total_energy))
    finally:
        cam_tool.close()

    correct = sum(int(p == t) for p, t in zip(preds, targets, strict=True))
    acc = correct / max(1, len(targets))

    per_class = {}
    f1s = []
    for cls_idx, cls_name in enumerate(CLASS_NAMES):
        tp = sum(1 for p, t in zip(preds, targets, strict=True) if p == cls_idx and t == cls_idx)
        fp = sum(1 for p, t in zip(preds, targets, strict=True) if p == cls_idx and t != cls_idx)
        fn = sum(1 for p, t in zip(preds, targets, strict=True) if p != cls_idx and t == cls_idx)
        prec = tp / max(1, tp + fp)
        rec = tp / max(1, tp + fn)
        f1 = (2 * prec * rec) / max(1e-8, prec + rec) if (tp + fp + fn) > 0 else 0.0
        f1s.append(f1)
        per_class[cls_name] = {"precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4), "support": tp + fn}

    return {
        "accuracy": round(acc, 4),
        "macro_f1": round(float(np.mean(f1s)), 4),
        "per_class": per_class,
        "gradcam_pointing_game_hit_rate": round(pointing_hits / max(1, pointing_total), 4),
        "gradcam_mean_energy_inside_mask": round(float(np.mean(energy_ratios)), 4) if energy_ratios else None,
        "gradcam_evaluated_slices": pointing_total,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Fine-tune DenseNet121 + Grad-CAM on BHSD 5-class CT slices")
    parser.add_argument("--zip-path", type=Path, required=True)
    parser.add_argument("--csv-path", type=Path, required=True)
    parser.add_argument("--cache-dir", type=Path, default=Path("bhsd_cache"))
    parser.add_argument("--output", type=Path, default=Path("bhsd_densenet121_5class.pt"))
    parser.add_argument("--epochs", type=int, default=25)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--seed", type=int, default=20261028)
    args = parser.parse_args()

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)

    splits = build_volume_grouped_split(args.csv_path, seed=args.seed)
    prepare_bhsd_cache(args.zip_path, splits, args.cache_dir)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    train_ds = BhsdSliceDataset(splits["train"], args.cache_dir, augment=True)
    val_ds = BhsdSliceDataset(splits["val"], args.cache_dir, augment=False)
    test_ds = BhsdSliceDataset(splits["test"], args.cache_dir, augment=False)

    train_loader = DataLoader(train_ds, batch_size=args.batch_size, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_ds, batch_size=args.batch_size, shuffle=False, num_workers=0)
    test_loader = DataLoader(test_ds, batch_size=args.batch_size, shuffle=False, num_workers=0)

    # Inverse-frequency class weights for imbalanced 5-class hemorrhage subtypes
    counts = np.zeros(len(CLASS_NAMES), dtype=np.float32)
    for r in splits["train"]:
        counts[int(r["label"]) - 1] += 1
    weights = counts.sum() / (len(CLASS_NAMES) * np.maximum(counts, 1.0))
    criterion = nn.CrossEntropyLoss(weight=torch.from_numpy(weights).to(device))

    model = tv_models.densenet121(weights=tv_models.DenseNet121_Weights.IMAGENET1K_V1)
    model.classifier = nn.Sequential(nn.Dropout(0.25), nn.Linear(model.classifier.in_features, len(CLASS_NAMES)))
    model.to(device)

    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, args.epochs))

    best_f1 = -1.0
    best_state = None
    for epoch in range(1, args.epochs + 1):
        model.train()
        total_loss = 0.0
        for x, y, _ in train_loader:
            x, y = x.to(device), y.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(x), y)
            loss.backward()
            optimizer.step()
            total_loss += float(loss.item())
        scheduler.step()
        if epoch % 5 == 0 or epoch == args.epochs:
            val_metrics = evaluate_classifier_and_gradcam(model, val_loader, device)
            print(
                f"Epoch {epoch:02d}/{args.epochs} | loss={total_loss/max(1,len(train_loader)):.4f} | "
                f"val_acc={val_metrics['accuracy']:.4f} | val_macro_f1={val_metrics['macro_f1']:.4f} | "
                f"gradcam_hit={val_metrics['gradcam_pointing_game_hit_rate']:.4f}"
            )
            if val_metrics["macro_f1"] > best_f1:
                best_f1 = val_metrics["macro_f1"]
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    if best_state is not None:
        model.load_state_dict(best_state)
        model.to(device)

    test_metrics = evaluate_classifier_and_gradcam(model, test_loader, device)
    print("Held-out TEST evaluation (with Grad-CAM localization fidelity):")
    print(json.dumps(test_metrics, indent=2))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    torch.save(
        {
            "state_dict": {k: v.detach().cpu() for k, v in model.state_dict().items()},
            "classes": CLASS_NAMES,
            "ct_windows": [(40.0, 80.0), (75.0, 215.0), (600.0, 2800.0)],
            "metadata": {
                "trained_at_utc": datetime.now(timezone.utc).isoformat(),
                "dataset": "BHSD (single-class slice candidate, 5 hemorrhage subtypes)",
                "grouped_by_volume_zero_leakage": True,
                "test_metrics": test_metrics,
                "caveat": "Scope limited to 5 hemorrhage subtypes on single-class slices; not a general healthy-vs-hemorrhage classifier.",
            },
        },
        args.output,
    )
    sha = hashlib.sha256(args.output.read_bytes()).hexdigest()
    report_path = args.output.with_suffix(".report.json")
    report_path.write_text(json.dumps({"weights_sha256": sha, "test_metrics": test_metrics}, indent=2) + "\n", encoding="utf-8")
    print(f"Saved BHSD checkpoint: {args.output} (SHA-256: {sha})")


if __name__ == "__main__":
    main()
