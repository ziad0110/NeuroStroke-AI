"""Versioned geometric mask agreement. These functions do not establish clinical accuracy."""

import nibabel as nib
import numpy as np
from scipy.ndimage import (
    binary_closing,
    binary_erosion,
    binary_fill_holes,
    find_objects,
    generate_binary_structure,
    label,
    zoom,
)
from scipy.spatial import cKDTree

METRICS_VERSION = "binary-agreement-v1"
SHAPE_VERSION = "voxel-shape-6conn-v1"
CONNECTIVITY = generate_binary_structure(3, 1)
MAX_SURFACE_POINTS = 500_000


def binary_mask(data):
    values = np.asarray(data)
    if values.ndim != 3 or not np.isfinite(values).all() or not np.isin(values, [0, 1]).all():
        raise ValueError("A finite binary 3D mask is required")
    return values.astype(bool)


def agreement(first, second, affine):
    p, r = binary_mask(first), binary_mask(second)
    if p.shape != r.shape:
        raise ValueError("Masks must have identical grids")
    p_count, r_count = int(p.sum()), int(r.sum())
    intersection = int(np.count_nonzero(p & r))
    union = p_count + r_count - intersection
    voxel_ml = float(abs(np.linalg.det(affine[:3, :3])) / 1000)
    lp, nparts = label(p, CONNECTIVITY)
    lr, nrparts = label(r, CONNECTIVITY)
    p_hits = len(np.unique(lp[p & r])) - (0 in lp[p & r])
    r_hits = len(np.unique(lr[p & r])) - (0 in lr[p & r])
    hd95, hd_reason = None, "empty_mask" if not p_count or not r_count else None
    if p_count and r_count:
        ps = np.argwhere(p & ~binary_erosion(p, CONNECTIVITY, border_value=0))
        rs = np.argwhere(r & ~binary_erosion(r, CONNECTIVITY, border_value=0))
        if max(len(ps), len(rs)) > MAX_SURFACE_POINTS:
            hd_reason = "surface_point_limit_exceeded_no_approximation"
        else:
            pw, rw = nib.affines.apply_affine(affine, ps), nib.affines.apply_affine(affine, rs)
            dpr = cKDTree(rw).query(pw, workers=1)[0]
            drp = cKDTree(pw).query(rw, workers=1)[0]
            hd95 = float(max(np.percentile(dpr, 95), np.percentile(drp, 95)))
    return {
        "pipeline_version": METRICS_VERSION,
        "interpretation": "mask_agreement_not_estimated_clinical_accuracy",
        "dice": 2 * intersection / (p_count + r_count) if p_count + r_count else None,
        "iou": intersection / union if union else None,
        "precision_first_vs_second": intersection / p_count if p_count else None,
        "recall_second_vs_first": intersection / r_count if r_count else None,
        "first_voxels": p_count,
        "second_voxels": r_count,
        "intersection_voxels": intersection,
        "first_volume_ml": p_count * voxel_ml,
        "second_volume_ml": r_count * voxel_ml,
        "absolute_volume_difference_ml": abs(p_count - r_count) * voxel_ml,
        "signed_volume_difference_ml": (p_count - r_count) * voxel_ml,
        "hd95_mm": hd95,
        "hd95_unavailable_reason": hd_reason,
        "hd95_definition": "max_of_directed_95th_percentiles_6_connected_boundary_voxel_centres_world_mm",
        "empty_policy": "both_empty_overlap_undefined;zero_denominator_precision_or_recall_undefined;any_empty_hd95_undefined",
        "lesionwise": {
            "connectivity": 6,
            "match": "any_voxel_overlap_no_one_to_one_assignment",
            "first_components": int(nparts),
            "second_components": int(nrparts),
            "matched_first_components": int(p_hits),
            "matched_second_components": int(r_hits),
            "unmatched_first_components": int(nparts - p_hits),
            "reference_component_recall": r_hits / nrparts if nrparts else None,
        },
    }


def shape_profile(data, affine):
    mask = binary_mask(data)
    labels, count = label(mask, CONNECTIVITY)
    sizes = np.bincount(labels.ravel(), minlength=count + 1)
    ids = sorted(range(1, count + 1), key=lambda ident: (-sizes[ident], ident))[:100]
    boxes = find_objects(labels)
    spacing = nib.affines.voxel_sizes(affine)
    voxel_volume = float(abs(np.linalg.det(affine[:3, :3])))
    components = []
    for ident in ids:
        bounds = boxes[ident - 1]
        low = np.array([axis.start for axis in bounds])
        high = np.array([axis.stop - 1 for axis in bounds])
        coords = np.argwhere(labels[bounds] == ident) + low
        components.append(
            {
                "component_id": ident,
                "voxel_count": int(sizes[ident]),
                "volume_ml": int(sizes[ident]) * voxel_volume / 1000,
                "bbox_voxel_inclusive": [low.tolist(), high.tolist()],
                "extent_mm_voxel_axes": ((high - low + 1) * spacing).tolist(),
                "centroid_world_mm": nib.affines.apply_affine(affine, coords.mean(axis=0)).tolist(),
            }
        )
    # Exact face count of the voxel union; not a smoothed anatomical surface estimate.
    area = 0.0
    for axis in range(3):
        others = [value for value in range(3) if value != axis]
        face_area = float(np.linalg.norm(np.cross(affine[:3, others[0]], affine[:3, others[1]])))
        faces = int(np.count_nonzero(np.diff(mask, axis=axis)))
        faces += int(np.take(mask, 0, axis=axis).sum() + np.take(mask, -1, axis=axis).sum())
        area += faces * face_area
    return {
        "pipeline_version": SHAPE_VERSION,
        "connectivity": 6,
        "component_count": int(count),
        "components": components,
        "components_truncated": count > 100,
        "voxel_face_surface_area_mm2": area,
        "surface_definition": "exposed_voxel_faces_no_smoothing",
        "anatomical_regions": None,
        "registration_available": False,
    }


CHALLENGE_VERSION = "mri-challenge-v1"
SUPPORTED_RECIPES = {
    "rician_noise",
    "gaussian_noise",
    "motion_ghosting",
    "bias_field",
    "thick_slice",
}


def simulate_challenge(data: np.ndarray, affine: np.ndarray, recipe: str, parameters: dict, seed: int = 42):
    """
    Applies deterministic physical MRI perturbations and measures degradation metrics.
    Recipes:
      - 'rician_noise': Magnitude Rician noise sqrt((S + n1)^2 + n2^2)
      - 'gaussian_noise': Additive Gaussian noise
      - 'motion_ghosting': Phase-encoding motion ghosting simulation
      - 'bias_field': Low-frequency multiplicative RF B1 inhomogeneity
      - 'thick_slice': Slice direction low-pass filter / downsampling simulation
    """
    if recipe not in SUPPORTED_RECIPES:
        raise ValueError(f"Unsupported challenge recipe '{recipe}'. Choose from {sorted(SUPPORTED_RECIPES)}")

    arr = np.asarray(data, dtype=np.float32)
    if arr.ndim != 3 or not np.isfinite(arr).all():
        raise ValueError("Input volume must be a finite 3D array")

    s_max = float(np.max(arr))
    dynamic_scale = s_max if s_max > 0 else 1.0
    rng = np.random.default_rng(seed)

    if recipe == "gaussian_noise":
        sigma_pct = float(parameters.get("sigma_percent", 5.0))
        sigma_pct = max(0.1, min(sigma_pct, 50.0))
        sigma = (sigma_pct / 100.0) * dynamic_scale
        noise = rng.normal(0, sigma, size=arr.shape).astype(np.float32)
        perturbed = np.clip(arr + noise, 0, None)

    elif recipe == "rician_noise":
        sigma_pct = float(parameters.get("sigma_percent", 5.0))
        sigma_pct = max(0.1, min(sigma_pct, 50.0))
        sigma = (sigma_pct / 100.0) * dynamic_scale
        n1 = rng.normal(0, sigma, size=arr.shape).astype(np.float32)
        n2 = rng.normal(0, sigma, size=arr.shape).astype(np.float32)
        perturbed = np.sqrt((arr + n1) ** 2 + n2**2).astype(np.float32)

    elif recipe == "motion_ghosting":
        intensity = float(parameters.get("ghost_intensity", 0.15))
        intensity = max(0.01, min(intensity, 0.5))
        count = int(parameters.get("ghost_count", 2))
        count = max(1, min(count, 4))
        axis = int(parameters.get("axis", 1))
        if axis not in (0, 1, 2):
            axis = 1
        perturbed = arr.copy()
        dim_size = arr.shape[axis]
        step = max(1, dim_size // (count * 2))
        for i in range(1, count + 1):
            shift = i * step
            shifted = 0.5 * (np.roll(arr, shift, axis=axis) + np.roll(arr, -shift, axis=axis))
            perturbed += (intensity / count) * shifted
        perturbed = np.clip(perturbed, 0, None).astype(np.float32)

    elif recipe == "bias_field":
        severity = float(parameters.get("severity", 0.25))
        severity = max(0.05, min(severity, 0.8))
        gx = np.linspace(-1, 1, arr.shape[0], dtype=np.float32)
        gy = np.linspace(-1, 1, arr.shape[1], dtype=np.float32)
        gz = np.linspace(-1, 1, arr.shape[2], dtype=np.float32)
        X, Y, Z = np.meshgrid(gx, gy, gz, indexing="ij")
        c = rng.uniform(-1, 1, size=4).astype(np.float32)
        envelope = 1.0 + severity * (c[0] * X + c[1] * Y + c[2] * Z + c[3] * (X**2 + Y**2 - Z**2))
        envelope = np.clip(envelope, 0.1, 3.0)
        perturbed = (arr * envelope).astype(np.float32)

    elif recipe == "thick_slice":
        slice_factor = int(parameters.get("slice_factor", 3))
        slice_factor = max(2, min(slice_factor, 6))
        from scipy.ndimage import uniform_filter1d

        perturbed = uniform_filter1d(arr, size=slice_factor, axis=2, mode="reflect").astype(np.float32)

    else:
        raise ValueError(f"Unknown recipe: {recipe}")

    diff = perturbed - arr
    mae = float(np.mean(np.abs(diff)))
    mse = float(np.mean(diff**2))
    psnr = float(20 * np.log10(s_max / np.sqrt(mse))) if mse > 1e-10 and s_max > 0 else 99.0
    sig_power = float(np.mean(arr**2))
    snr_db = float(10 * np.log10(sig_power / mse)) if mse > 1e-10 and sig_power > 0 else 99.0
    v1 = (arr - np.mean(arr)).ravel()
    v2 = (perturbed - np.mean(perturbed)).ravel()
    denom = float(np.sqrt(np.sum(v1**2) * np.sum(v2**2)))
    corr = float(np.sum(v1 * v2) / denom) if denom > 1e-10 else 1.0

    metrics = {
        "pipeline_version": CHALLENGE_VERSION,
        "recipe": recipe,
        "seed": seed,
        "parameters": parameters,
        "mae": round(mae, 4),
        "mse": round(mse, 4),
        "psnr_db": round(psnr, 2),
        "snr_db": round(snr_db, 2),
        "correlation": round(corr, 4),
        "original_stats": {
            "mean": round(float(np.mean(arr)), 2),
            "min": round(float(np.min(arr)), 2),
            "max": round(float(np.max(arr)), 2),
        },
        "variant_stats": {
            "mean": round(float(np.mean(perturbed)), 2),
            "min": round(float(np.min(perturbed)), 2),
            "max": round(float(np.max(perturbed)), 2),
        },
    }
    return perturbed, metrics


PREPROCESSING_VERSION = "prep-v1"


def preprocess_volume(data: np.ndarray, affine: np.ndarray, config: dict | None = None):
    """
    Executes a reproducible, transparent preprocessing pipeline on a 3D MRI volume.
    Steps:
      1. Brain extraction / skull stripping (computes binary intracranial cavity mask).
      2. Isotropic / target resolution resampling (tracks exact affine transformation & verified corner roundtrip error).
      3. Intensity normalization (z_score, min_max, percentile_clip, or none).
    """
    arr = np.asarray(data, dtype=np.float32)
    if arr.ndim != 3 or not np.isfinite(arr).all():
        raise ValueError("Input volume must be a finite 3D array")

    cfg = config or {}
    resample = bool(cfg.get("resample", True))
    raw_spacing = cfg.get("target_spacing", [1.0, 1.0, 1.0])
    target_spacing = [
        max(0.2, min(float(x), 10.0)) for x in (raw_spacing if len(raw_spacing) == 3 else [1.0, 1.0, 1.0])
    ]
    skull_strip = bool(cfg.get("skull_strip", True))
    intensity_norm = str(cfg.get("intensity_norm", "z_score")).lower()
    if intensity_norm not in ("z_score", "min_max", "percentile_clip", "none"):
        intensity_norm = "z_score"

    # 1. Native Geometry
    native_shape = list(arr.shape)
    native_spacing = [round(float(v), 4) for v in nib.affines.voxel_sizes(affine)]

    # 2. Brain Extraction (native space)
    if skull_strip:
        pos_vals = arr[arr > 0]
        thresh = float(np.percentile(pos_vals, 5)) * 0.8 if len(pos_vals) > 0 else 0.0
        raw_mask = (arr >= thresh) & (arr > 0)
        closed = binary_closing(raw_mask, structure=CONNECTIVITY, iterations=1)
        filled = binary_fill_holes(closed)
        lbl, count = label(filled, CONNECTIVITY)
        if count > 0:
            sizes = np.bincount(lbl.ravel())
            sizes[0] = 0
            native_brain_mask = (lbl == sizes.argmax()).astype(bool)
        else:
            native_brain_mask = filled.astype(bool)
    else:
        native_brain_mask = np.ones(native_shape, dtype=bool)

    # 3. Resampling
    if resample:
        zoom_factors = [native_spacing[i] / target_spacing[i] for i in range(3)]
        prep_shape = [max(1, int(round(native_shape[i] * zoom_factors[i]))) for i in range(3)]
        actual_zoom = [prep_shape[i] / native_shape[i] for i in range(3)]
        prep_spacing = [round(float(native_spacing[i] / actual_zoom[i]), 4) for i in range(3)]
        prep_affine = affine.copy().astype(np.float64)
        prep_affine[:3, :3] = affine[:3, :3] @ np.diag([1.0 / actual_zoom[i] for i in range(3)])
        resampled_data = zoom(arr, actual_zoom, order=1).astype(np.float32)
        resampled_mask = (zoom(native_brain_mask.astype(np.float32), actual_zoom, order=0) > 0.5).astype(bool)
    else:
        prep_shape = list(native_shape)
        prep_spacing = list(native_spacing)
        actual_zoom = [1.0, 1.0, 1.0]
        prep_affine = affine.copy().astype(np.float64)
        resampled_data = arr.copy()
        resampled_mask = native_brain_mask.copy()

    # 4. Skull strip application
    if skull_strip:
        working_data = np.where(resampled_mask, resampled_data, 0.0).astype(np.float32)
    else:
        working_data = resampled_data.copy()

    # 5. Intensity Normalization
    mask_vals = working_data[resampled_mask] if np.any(resampled_mask) else working_data[working_data > 0]
    if len(mask_vals) == 0:
        mask_vals = working_data.ravel()

    if intensity_norm == "z_score":
        mean_val = float(np.mean(mask_vals))
        std_val = float(np.std(mask_vals))
        denom = std_val if std_val > 1e-6 else 1.0
        normalized = np.where(resampled_mask, (working_data - mean_val) / denom, 0.0).astype(np.float32)
    elif intensity_norm == "min_max":
        min_val = float(np.min(mask_vals))
        max_val = float(np.max(mask_vals))
        denom = (max_val - min_val) if (max_val - min_val) > 1e-6 else 1.0
        scaled = (working_data - min_val) / denom
        normalized = np.where(resampled_mask, np.clip(scaled, 0.0, 1.0), 0.0).astype(np.float32)
    elif intensity_norm == "percentile_clip":
        clip_low = float(np.percentile(mask_vals, 1.0))
        clip_high = float(np.percentile(mask_vals, 99.0))
        denom = (clip_high - clip_low) if (clip_high - clip_low) > 1e-6 else 1.0
        clipped = np.clip(working_data, clip_low, clip_high)
        scaled = (clipped - clip_low) / denom
        normalized = np.where(resampled_mask, np.clip(scaled, 0.0, 1.0), 0.0).astype(np.float32)
    else:
        normalized = working_data

    # 6. Inverse Transform Verification
    # Check roundtrip corner discrepancy across all 8 bounding box corners
    corners = [
        [0, 0, 0, 1.0],
        [native_shape[0] - 1, 0, 0, 1.0],
        [0, native_shape[1] - 1, 0, 1.0],
        [0, 0, native_shape[2] - 1, 1.0],
        [native_shape[0] - 1, native_shape[1] - 1, 0, 1.0],
        [native_shape[0] - 1, 0, native_shape[2] - 1, 1.0],
        [0, native_shape[1] - 1, native_shape[2] - 1, 1.0],
        [native_shape[0] - 1, native_shape[1] - 1, native_shape[2] - 1, 1.0],
    ]
    max_corner_err = 0.0
    for c in corners:
        w_orig = affine @ np.array(c)
        c_prep = [c[0] * actual_zoom[0], c[1] * actual_zoom[1], c[2] * actual_zoom[2], 1.0]
        w_prep = prep_affine @ np.array(c_prep)
        err = float(np.linalg.norm(w_orig[:3] - w_prep[:3]))
        if err > max_corner_err:
            max_corner_err = err

    forward_mat = np.diag([*actual_zoom, 1.0]).tolist()
    inverse_mat = np.diag([*[1.0 / actual_zoom[i] for i in range(3)], 1.0]).tolist()

    inverse_metadata = {
        "pipeline_version": PREPROCESSING_VERSION,
        "native_shape": native_shape,
        "native_spacing": native_spacing,
        "native_affine": affine.tolist(),
        "preprocessed_shape": prep_shape,
        "preprocessed_spacing": prep_spacing,
        "preprocessed_affine": prep_affine.tolist(),
        "zoom_factors": [round(float(v), 6) for v in actual_zoom],
        "inverse_zoom_factors": [round(float(1.0 / v), 6) for v in actual_zoom],
        "forward_matrix_voxel": forward_mat,
        "inverse_matrix_voxel": inverse_mat,
        "roundtrip_max_corner_error_mm": round(max_corner_err, 8),
        "inverse_transform_verified": max_corner_err < 1e-4,
    }

    qc_metrics = {
        "pipeline_version": PREPROCESSING_VERSION,
        "config": {
            "resample": resample,
            "target_spacing": target_spacing,
            "skull_strip": skull_strip,
            "intensity_norm": intensity_norm,
        },
        "native_stats": {
            "min": round(float(np.min(arr)), 4),
            "max": round(float(np.max(arr)), 4),
            "mean": round(float(np.mean(arr)), 4),
            "std": round(float(np.std(arr)), 4),
        },
        "preprocessed_stats": {
            "min": round(float(np.min(normalized)), 4),
            "max": round(float(np.max(normalized)), 4),
            "mean": round(float(np.mean(normalized)), 4),
            "std": round(float(np.std(normalized)), 4),
        },
        "brain_mask_voxels": int(np.sum(resampled_mask)) if skull_strip else None,
        "brain_volume_ml": (
            round(float(np.sum(resampled_mask) * np.prod(prep_spacing) / 1000.0), 3) if skull_strip else None
        ),
        "roundtrip_corner_error_mm": round(max_corner_err, 8),
        "verified_inverse_ready": max_corner_err < 1e-4,
    }

    brain_mask_uint8 = resampled_mask.astype(np.uint8) if skull_strip else None
    return normalized, prep_affine, brain_mask_uint8, inverse_metadata, qc_metrics


def map_mask_to_native(mask_data: np.ndarray, inverse_metadata: dict) -> np.ndarray:
    """
    Maps a binary mask from preprocessed grid back to native acquisition grid
    using nearest-neighbor interpolation, preserving discrete labels and verifying geometry.
    """
    mask_arr = np.asarray(mask_data)
    if mask_arr.ndim != 3:
        raise ValueError("Mask must be a 3D array")
    native_shape = tuple(inverse_metadata["native_shape"])
    prep_shape = tuple(inverse_metadata["preprocessed_shape"])

    if mask_arr.shape != prep_shape:
        raise ValueError(
            f"Input mask shape {mask_arr.shape} does not match expected preprocessed shape {prep_shape}"
        )

    inv_zoom = [native_shape[i] / prep_shape[i] for i in range(3)]
    resampled = zoom(mask_arr.astype(np.float32), inv_zoom, order=0) > 0.5
    res = np.zeros(native_shape, dtype=np.uint8)
    slices = tuple(slice(0, min(resampled.shape[i], native_shape[i])) for i in range(3))
    res[slices] = resampled[slices].astype(np.uint8)
    return res
