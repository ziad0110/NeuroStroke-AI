"""Invertible MRI preprocessing, sliding-window 3D inference, and native-grid postprocessing."""

from __future__ import annotations

import gzip
import io
import math
from typing import Any

import nibabel as nib
import numpy as np
import torch
from scipy.ndimage import affine_transform, zoom

from .arch import ResUNet3D

PREPROCESSING_VERSION = "isles2022-zscore-2mm-v1"
POSTPROCESSING_VERSION = "sliding-window-sigmoid-inverse-v1"


def load_nifti_bytes(raw_gz: bytes) -> nib.Nifti1Image:
    raw = gzip.decompress(raw_gz) if raw_gz[:2] == b"\x1f\x8b" else raw_gz
    holder = nib.FileHolder(fileobj=io.BytesIO(raw))
    img = nib.Nifti1Image.from_file_map({"header": holder, "image": holder})
    return img


def dump_nifti_gz(data: np.ndarray, affine: np.ndarray, dtype: Any) -> bytes:
    clean = nib.Nifti1Image(np.asarray(data, dtype=dtype), np.asarray(affine, dtype=np.float64))
    clean.set_sform(affine, 1)
    clean.set_qform(affine, 1, strip_shears=True)
    clean.header.set_xyzt_units("mm")
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", fileobj=buf, mode="wb", mtime=0) as gz:
        clean.to_file_map({"header": nib.FileHolder(fileobj=gz), "image": nib.FileHolder(fileobj=gz)})
    return buf.getvalue()


def normalize_channel(volume: np.ndarray, foreground_mask: np.ndarray) -> np.ndarray:
    """Robust foreground-masked percentile-clipped Z-score normalization."""
    arr = np.asarray(volume, dtype=np.float32)
    mask = foreground_mask if np.any(foreground_mask) else (arr > 0)
    vals = arr[mask]
    if vals.size == 0:
        return np.zeros_like(arr, dtype=np.float32)
    low, high = np.percentile(vals, [0.5, 99.5])
    clipped = np.clip(arr, float(low), float(high))
    c_vals = clipped[mask]
    mean = float(np.mean(c_vals))
    std = float(np.std(c_vals))
    denom = std if std > 1e-6 else 1.0
    out = np.where(mask, (clipped - mean) / denom, 0.0)
    return out.astype(np.float32)


def resample_to_target_spacing(
    channels: list[np.ndarray],
    native_affine: np.ndarray,
    target_spacing: tuple[float, float, float] = (2.0, 2.0, 2.0),
) -> tuple[np.ndarray, np.ndarray, list[dict[str, Any]]]:
    """Resample multi-channel [C, X, Y, Z] volume to target isotropic spacing with exact cell-centered affine."""
    native_affine_f64 = np.asarray(native_affine, dtype=np.float64)
    native_shape = channels[0].shape
    native_spacing = [float(v) for v in nib.affines.voxel_sizes(native_affine_f64)]

    # Skip resampling if already within 0.05 mm of target spacing on all axes
    if all(abs(native_spacing[i] - target_spacing[i]) <= 0.05 for i in range(3)):
        stacked = np.stack(channels, axis=0).astype(np.float32)
        return (
            stacked,
            native_affine_f64.copy(),
            [
                {
                    "op": "resample_skipped_already_target_spacing",
                    "native_spacing_mm": [round(x, 4) for x in native_spacing],
                    "target_spacing_mm": list(target_spacing),
                }
            ],
        )

    zoom_factors = [native_spacing[i] / target_spacing[i] for i in range(3)]
    prep_shape = [max(8, round(native_shape[i] * zoom_factors[i])) for i in range(3)]
    actual_zoom = [prep_shape[i] / native_shape[i] for i in range(3)]

    inv_scales = np.array([1.0 / actual_zoom[i] for i in range(3)], dtype=np.float64)
    prep_to_native = np.eye(4, dtype=np.float64)
    prep_to_native[:3, :3] = np.diag(inv_scales)
    prep_to_native[:3, 3] = 0.5 * (inv_scales - 1.0)
    prep_affine = native_affine_f64 @ prep_to_native

    resampled = [
        zoom(ch, actual_zoom, order=1, grid_mode=True, mode="grid-constant").astype(np.float32)
        for ch in channels
    ]
    stacked = np.stack(resampled, axis=0).astype(np.float32)
    return (
        stacked,
        prep_affine,
        [
            {
                "op": "cell_centered_resample",
                "native_shape": list(native_shape),
                "preprocessed_shape": prep_shape,
                "native_spacing_mm": [round(x, 4) for x in native_spacing],
                "target_spacing_mm": list(target_spacing),
                "zoom_factors": [round(x, 6) for x in actual_zoom],
            }
        ],
    )


def invert_probability_to_native(
    prob_prep: np.ndarray,
    prep_affine: np.ndarray,
    native_shape: tuple[int, int, int],
    native_affine: np.ndarray,
) -> np.ndarray:
    """Map predicted probability volume from preprocessed grid back onto exact native acquisition grid."""
    if prob_prep.shape == native_shape and np.allclose(prep_affine, native_affine, atol=1e-4):
        return np.clip(prob_prep, 0.0, 1.0).astype(np.float32)
    native_to_prep = np.linalg.inv(np.asarray(prep_affine, dtype=np.float64)) @ np.asarray(
        native_affine, dtype=np.float64
    )
    mapped = affine_transform(
        np.asarray(prob_prep, dtype=np.float32),
        matrix=native_to_prep[:3, :3],
        offset=native_to_prep[:3, 3],
        output_shape=native_shape,
        order=1,
        mode="constant",
        cval=0.0,
    )
    return np.clip(mapped, 0.0, 1.0).astype(np.float32)


def _gaussian_window_3d(patch_size: tuple[int, int, int]) -> np.ndarray:
    axes = []
    for size in patch_size:
        coords = np.linspace(-1.0, 1.0, size, dtype=np.float32)
        axes.append(np.exp(-2.0 * (coords**2)))
    w = axes[0][:, None, None] * axes[1][None, :, None] * axes[2][None, None, :]
    return np.maximum(w, 1e-3).astype(np.float32)


def _tile_starts(dim: int, patch: int, overlap: float = 0.5) -> list[int]:
    if dim <= patch:
        return [0]
    step = max(1, round(patch * (1.0 - overlap)))
    starts = list(range(0, dim - patch + 1, step))
    if starts[-1] != dim - patch:
        starts.append(dim - patch)
    return starts


def sliding_window_inference(
    model: ResUNet3D,
    volume_cxyz: np.ndarray,
    device: torch.device,
    patch_size: tuple[int, int, int] = (64, 64, 48),
    overlap: float = 0.5,
    mc_passes: int = 1,
    temperature: float = 1.0,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Run Gaussian-weighted 3D sliding-window inference with optional MC Dropout passes."""
    _, sx, sy, sz = volume_cxyz.shape
    px, py, pz = patch_size

    # Pad volume if smaller than patch_size on any axis
    pad_x = max(0, px - sx)
    pad_y = max(0, py - sy)
    pad_z = max(0, pz - sz)
    if pad_x or pad_y or pad_z:
        padded = np.pad(
            volume_cxyz,
            ((0, 0), (0, pad_x), (0, pad_y), (0, pad_z)),
            mode="constant",
            constant_values=0.0,
        )
    else:
        padded = volume_cxyz

    _, psx, psy, psz = padded.shape
    xs = _tile_starts(psx, px, overlap)
    ys = _tile_starts(psy, py, overlap)
    zs = _tile_starts(psz, pz, overlap)
    weight = _gaussian_window_3d(patch_size)

    passes = max(1, int(mc_passes))
    if passes > 1:
        model.enable_mc_dropout()
    else:
        model.eval()

    temp = max(0.05, float(temperature))
    pass_probs: list[np.ndarray] = []

    with torch.inference_mode():
        for _ in range(passes):
            accum = np.zeros((psx, psy, psz), dtype=np.float32)
            norm = np.zeros((psx, psy, psz), dtype=np.float32)
            for x0 in xs:
                for y0 in ys:
                    for z0 in zs:
                        patch = padded[:, x0 : x0 + px, y0 : y0 + py, z0 : z0 + pz]
                        tensor = torch.from_numpy(patch[None, ...]).to(device, non_blocking=True)
                        with torch.amp.autocast(
                            device_type=device.type, enabled=(device.type == "cuda")
                        ):
                            logits = model(tensor)
                            probs = torch.sigmoid(logits / temp)
                        prob_np = probs[0, 0].detach().float().cpu().numpy()
                        accum[x0 : x0 + px, y0 : y0 + py, z0 : z0 + pz] += prob_np * weight
                        norm[x0 : x0 + px, y0 : y0 + py, z0 : z0 + pz] += weight
            full_prob = (accum / np.maximum(norm, 1e-6))[:sx, :sy, :sz]
            pass_probs.append(np.clip(full_prob, 0.0, 1.0).astype(np.float32))

    mean_prob = np.mean(np.stack(pass_probs, axis=0), axis=0).astype(np.float32)
    mean_var = float(np.mean(np.var(np.stack(pass_probs, axis=0), axis=0))) if passes > 1 else 0.0
    stats = {
        "patch_size": list(patch_size),
        "overlap": overlap,
        "tiles_per_pass": len(xs) * len(ys) * len(zs),
        "mc_passes": passes,
        "temperature": temp,
        "mean_mc_variance": round(mean_var, 6),
        "max_probability": round(float(np.max(mean_prob)), 4) if mean_prob.size else 0.0,
    }
    if not math.isfinite(stats["max_probability"]):
        raise ValueError("Non-finite probability generated during inference")
    return mean_prob, stats
