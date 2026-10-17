"""Versioned geometric mask agreement. These functions do not establish clinical accuracy."""

import nibabel as nib
import numpy as np
from scipy.ndimage import binary_erosion, find_objects, generate_binary_structure, label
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
        perturbed = np.sqrt((arr + n1) ** 2 + n2 ** 2).astype(np.float32)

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

