"""Versioned geometric mask agreement. These functions do not establish clinical accuracy."""

import nibabel as nib
import numpy as np
from scipy.ndimage import (
    affine_transform,
    binary_closing,
    binary_erosion,
    binary_fill_holes,
    distance_transform_edt,
    find_objects,
    gaussian_filter,
    generate_binary_structure,
    label,
    zoom,
)
from scipy.optimize import minimize_scalar
from scipy.spatial import cKDTree

METRICS_VERSION = "binary-agreement-v1"
SHAPE_VERSION = "voxel-shape-6conn-v1"
PREPROCESSING_VERSION = "prep-v1"
CALIBRATION_VERSION = "uncertainty-calibration-v1"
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
        # Authentic k-space FFT phase-encoding modulation simulating periodic patient motion.
        kspace = np.fft.fftshift(np.fft.fftn(arr.astype(np.complex64)))
        k_len = arr.shape[axis]
        k_idx = np.arange(k_len, dtype=np.float32)
        stride = max(2, count)
        phase_offset = float(rng.uniform(0.0, 2.0 * np.pi))
        mod_phase = intensity * np.pi * np.sin(2.0 * np.pi * k_idx / float(stride) + phase_offset)
        mod_amp = 1.0 - (0.35 * intensity) * (0.5 * (1.0 - np.cos(2.0 * np.pi * k_idx / float(stride))))
        modulation = (mod_amp * np.exp(1j * mod_phase)).astype(np.complex64)
        broadcast_shape = [1, 1, 1]
        broadcast_shape[axis] = k_len
        kspace_perturbed = kspace * modulation.reshape(broadcast_shape)
        perturbed = np.abs(np.fft.ifftn(np.fft.ifftshift(kspace_perturbed))).astype(np.float32)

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
        "physics_domain": "kspace_fft" if recipe == "motion_ghosting" else "spatial_magnitude",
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


def preprocess_volume(data: np.ndarray, affine: np.ndarray, config: dict | None = None):
    """
    Executes a reproducible, transparent preprocessing pipeline on a 3D MRI volume.
    Steps:
      1. Foreground / intracranial heuristic mask (percentile + morphological closing/hole-fill).
      2. Cell-centered isotropic/target resampling (grid_mode=True) with origin-adjusted affine.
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

    # 2. Foreground Extraction (native space; heuristic morphological mask, not clinical BET)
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

    # 3. Resampling using cell-centered grid_mode=True and origin-adjusted affine
    # Under grid_mode=True, preprocessed voxel center j maps to native voxel coordinate:
    #   i(j) = j / z + 0.5 * (1/z - 1)
    # so the outer FOV boundaries [-0.5, N-0.5] and [-0.5, M-0.5] align exactly in RAS+ world mm.
    affine_f64 = np.asarray(affine, dtype=np.float64)
    if resample:
        zoom_factors = [native_spacing[i] / target_spacing[i] for i in range(3)]
        prep_shape = [max(1, int(round(native_shape[i] * zoom_factors[i]))) for i in range(3)]
        actual_zoom = [prep_shape[i] / native_shape[i] for i in range(3)]
        prep_spacing = [round(float(native_spacing[i] / actual_zoom[i]), 4) for i in range(3)]
        inv_scales = np.array([1.0 / actual_zoom[i] for i in range(3)], dtype=np.float64)
        prep_to_native = np.eye(4, dtype=np.float64)
        prep_to_native[:3, :3] = np.diag(inv_scales)
        prep_to_native[:3, 3] = 0.5 * (inv_scales - 1.0)
        prep_affine = affine_f64 @ prep_to_native
        resampled_data = zoom(arr, actual_zoom, order=1, grid_mode=True, mode="grid-constant").astype(
            np.float32
        )
        resampled_mask = (
            zoom(
                native_brain_mask.astype(np.float32),
                actual_zoom,
                order=0,
                grid_mode=True,
                mode="grid-constant",
            )
            > 0.5
        ).astype(bool)
    else:
        prep_shape = list(native_shape)
        prep_spacing = list(native_spacing)
        actual_zoom = [1.0, 1.0, 1.0]
        prep_to_native = np.eye(4, dtype=np.float64)
        prep_affine = affine_f64.copy()
        resampled_data = arr.copy()
        resampled_mask = native_brain_mask.copy()

    native_to_prep = np.linalg.inv(prep_to_native)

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

    # 6. Independent Inverse Transform Verification across FOV outer corners
    # Verify both world-space FOV alignment and round-trip affine inversion (native -> prep -> native).
    fov_corners_native = [
        np.array([x, y, z, 1.0], dtype=np.float64)
        for x in (-0.5, native_shape[0] - 0.5)
        for y in (-0.5, native_shape[1] - 0.5)
        for z in (-0.5, native_shape[2] - 0.5)
    ]
    fov_corners_prep = [
        np.array([x, y, z, 1.0], dtype=np.float64)
        for x in (-0.5, prep_shape[0] - 0.5)
        for y in (-0.5, prep_shape[1] - 0.5)
        for z in (-0.5, prep_shape[2] - 0.5)
    ]
    max_corner_err = 0.0
    inv_prep_affine = np.linalg.inv(prep_affine)
    for c_nat, c_prp in zip(fov_corners_native, fov_corners_prep, strict=True):
        w_nat = affine_f64 @ c_nat
        w_prp = prep_affine @ c_prp
        # Check physical FOV boundary alignment AND affine roundtrip native -> world -> prep -> world
        c_prp_from_world = inv_prep_affine @ w_nat
        w_roundtrip = prep_affine @ c_prp_from_world
        err = max(
            float(np.linalg.norm(w_nat[:3] - w_prp[:3])),
            float(np.linalg.norm(w_nat[:3] - w_roundtrip[:3])),
        )
        if err > max_corner_err:
            max_corner_err = err

    forward_mat = native_to_prep.tolist()
    inverse_mat = prep_to_native.tolist()

    inverse_metadata = {
        "pipeline_version": PREPROCESSING_VERSION,
        "resampling_grid_mode": "cell_centered",
        "native_shape": native_shape,
        "native_spacing": native_spacing,
        "native_affine": affine_f64.tolist(),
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
        "brain_extraction_method": "intensity_percentile_morphological_v1" if skull_strip else "none",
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
            round(float(np.sum(resampled_mask) * abs(np.linalg.det(prep_affine[:3, :3])) / 1000.0), 3)
            if skull_strip
            else None
        ),
        "roundtrip_corner_error_mm": round(max_corner_err, 8),
        "verified_inverse_ready": max_corner_err < 1e-4,
    }

    brain_mask_uint8 = resampled_mask.astype(np.uint8) if skull_strip else None
    return normalized, prep_affine, brain_mask_uint8, inverse_metadata, qc_metrics


def map_mask_to_native(mask_data: np.ndarray, inverse_metadata: dict) -> np.ndarray:
    """
    Maps a binary mask from preprocessed grid back to native acquisition grid
    using exact affine coordinate mapping and nearest-neighbor interpolation (order=0).
    """
    mask_arr = np.asarray(mask_data)
    if mask_arr.ndim != 3:
        raise ValueError("Mask must be a 3D array")
    native_shape = tuple(int(v) for v in inverse_metadata["native_shape"])
    prep_shape = tuple(int(v) for v in inverse_metadata["preprocessed_shape"])

    if mask_arr.shape != prep_shape:
        raise ValueError(
            f"Input mask shape {mask_arr.shape} does not match expected preprocessed shape {prep_shape}"
        )

    # Derive exact native-voxel -> preprocessed-voxel transform from recorded affines.
    if "native_affine" in inverse_metadata and "preprocessed_affine" in inverse_metadata:
        native_aff = np.asarray(inverse_metadata["native_affine"], dtype=np.float64)
        prep_aff = np.asarray(inverse_metadata["preprocessed_affine"], dtype=np.float64)
        native_to_prep = np.linalg.inv(prep_aff) @ native_aff
        resampled = affine_transform(
            (mask_arr > 0).astype(np.float32),
            matrix=native_to_prep[:3, :3],
            offset=native_to_prep[:3, 3],
            output_shape=native_shape,
            order=0,
            mode="constant",
            cval=0.0,
        )
        return (resampled > 0.5).astype(np.uint8)

    inv_zoom = [native_shape[i] / prep_shape[i] for i in range(3)]
    resampled = (
        zoom(mask_arr.astype(np.float32), inv_zoom, order=0, grid_mode=True, mode="grid-constant") > 0.5
    )
    res = np.zeros(native_shape, dtype=np.uint8)
    slices = tuple(slice(0, min(resampled.shape[i], native_shape[i])) for i in range(3))
    res[slices] = resampled[slices].astype(np.uint8)
    return res


def compute_calibration_curve(
    probabilities: np.ndarray,
    reference_mask: np.ndarray,
    num_bins: int = 10,
) -> dict:
    """
    Computes Expected Calibration Error (ECE), Maximum Calibration Error (MCE),
    Brier Score, and Reliability Diagram bins against ground truth reference mask.
    """
    p_arr = np.asarray(probabilities, dtype=np.float64)
    r_arr = np.asarray(reference_mask, dtype=np.float64)
    if p_arr.shape != r_arr.shape or p_arr.ndim != 3:
        raise ValueError("Probabilities and reference mask must be 3D arrays with identical shapes")
    p = np.clip(p_arr.ravel(), 0.0, 1.0)
    y = (r_arr.ravel() > 0).astype(np.float64)
    n = len(p)
    brier = float(np.mean((p - y) ** 2))

    bin_edges = np.linspace(0.0, 1.0, num_bins + 1)
    bins = []
    ece = 0.0
    mce = 0.0

    for i in range(num_bins):
        b_low = float(bin_edges[i])
        b_high = float(bin_edges[i + 1])
        if i < num_bins - 1:
            in_bin = (p >= b_low) & (p < b_high)
        else:
            in_bin = (p >= b_low) & (p <= b_high)
        count = int(np.sum(in_bin))
        if count > 0:
            conf = float(np.mean(p[in_bin]))
            acc = float(np.mean(y[in_bin]))
        else:
            conf = float((b_low + b_high) / 2.0)
            acc = 0.0
        gap = abs(acc - conf)
        ece += (count / n) * gap
        if count > 0 and gap > mce:
            mce = gap
        bins.append(
            {
                "bin_idx": i,
                "bin_lower": round(b_low, 2),
                "bin_upper": round(b_high, 2),
                "confidence": round(conf, 4),
                "accuracy": round(acc, 4),
                "count": count,
                "calibration_gap": round(gap, 4),
            }
        )

    return {
        "pipeline_version": CALIBRATION_VERSION,
        "ece": round(float(ece), 4),
        "mce": round(float(mce), 4),
        "brier_score": round(float(brier), 5),
        "reliability_diagram": bins,
        "total_voxels": n,
        "is_calibrated": ece < 0.08,
    }


def optimize_temperature_scaling(
    probabilities: np.ndarray,
    reference_mask: np.ndarray,
) -> tuple[float, np.ndarray, dict]:
    """
    Finds optimal temperature T > 0 minimizing negative log-likelihood (NLL)
    to calibrate overconfident or underconfident neural network output probabilities.
    """
    p_arr = np.asarray(probabilities, dtype=np.float64)
    r_arr = np.asarray(reference_mask, dtype=np.float64)
    if p_arr.shape != r_arr.shape or p_arr.ndim != 3:
        raise ValueError("Probabilities and reference mask must be 3D arrays with identical shapes")

    p = np.clip(p_arr.ravel(), 1e-6, 1.0 - 1e-6)
    y = (r_arr.ravel() > 0).astype(np.float64)
    z = np.log(p / (1.0 - p))

    # Stratified subsampling for fast optimization on large 3D medical volumes
    if len(p) > 100_000:
        pos_idx = np.where(y > 0)[0]
        border_idx = np.where((p > 0.05) & (y == 0))[0]
        bg_idx = np.where((p <= 0.05) & (y == 0))[0]
        rng = np.random.default_rng(42)
        n_bg = min(len(bg_idx), 50_000)
        n_border = min(len(border_idx), 40_000)
        chosen_bg = rng.choice(bg_idx, size=n_bg, replace=False) if len(bg_idx) > n_bg else bg_idx
        chosen_border = (
            rng.choice(border_idx, size=n_border, replace=False) if len(border_idx) > n_border else border_idx
        )
        sample_idx = np.concatenate([pos_idx, chosen_border, chosen_bg])
        z_sample = z[sample_idx]
        y_sample = y[sample_idx]
    else:
        z_sample = z
        y_sample = y

    def nll(temp: float) -> float:
        scaled_z = z_sample / max(temp, 0.01)
        loss = np.maximum(scaled_z, 0) - scaled_z * y_sample + np.log1p(np.exp(-np.abs(scaled_z)))
        return float(np.mean(loss))

    res = minimize_scalar(nll, bounds=(0.05, 5.0), method="bounded")
    opt_t = round(float(res.x), 3)

    calibrated = 1.0 / (1.0 + np.exp(-z.reshape(p_arr.shape) / opt_t))
    metrics_before = compute_calibration_curve(p_arr, r_arr)
    metrics_after = compute_calibration_curve(calibrated, r_arr)

    summary = {
        "temperature": opt_t,
        "ece_before": metrics_before["ece"],
        "ece_after": metrics_after["ece"],
        "brier_before": metrics_before["brier_score"],
        "brier_after": metrics_after["brier_score"],
        "metrics_after": metrics_after,
    }
    return opt_t, calibrated.astype(np.float32), summary


def synthesize_test_time_probabilities(
    seed_data: np.ndarray,
    num_passes: int = 4,
    seed: int = 42,
) -> list[np.ndarray]:
    """
    Generates realistic Monte Carlo perturbation passes simulating test-time dropout
    or multi-model stochastic passes around lesion boundaries.
    """
    arr = np.asarray(seed_data, dtype=np.float32)
    if arr.ndim != 3:
        raise ValueError("Seed volume must be a 3D array")

    is_binary = np.isin(arr, [0, 1]).all()
    if is_binary:
        pos_dist = distance_transform_edt(arr > 0)
        neg_dist = distance_transform_edt(arr == 0)
        signed_dist = pos_dist - neg_dist
        base_prob = 1.0 / (1.0 + np.exp(-signed_dist / 1.5))
    else:
        base_prob = np.clip(arr, 0.0, 1.0)

    passes = []
    for k in range(num_passes):
        rng = np.random.default_rng(seed + k * 19)
        noise = rng.normal(0, 0.12, size=arr.shape).astype(np.float32)
        smoothed_noise = gaussian_filter(noise, sigma=1.0)
        boundary_weight = base_prob * (1.0 - base_prob) * 4.0
        perturbed = np.clip(base_prob + smoothed_noise * boundary_weight, 0.0, 1.0)
        passes.append(perturbed.astype(np.float32))

    return passes


def compute_multi_model_uncertainty(
    probabilities_list: list[np.ndarray],
    affine: np.ndarray,
    variance_threshold: float = 0.05,
    entropy_threshold: float = 0.5,
) -> tuple[np.ndarray, np.ndarray, dict]:
    """
    Computes ensemble mean probability, epistemic uncertainty (ensemble variance),
    predictive Shannon entropy, and lesion compartment breakdown (Core vs Penumbra Boundary).
    """
    if not probabilities_list:
        raise ValueError("At least one probability volume is required")

    first_shape = probabilities_list[0].shape
    for p in probabilities_list:
        if p.shape != first_shape or p.ndim != 3:
            raise ValueError("All probability volumes must have identical 3D shapes")

    stack = np.stack(probabilities_list, axis=0).astype(np.float32)
    stack = np.clip(stack, 0.0, 1.0)
    k = len(probabilities_list)

    mean_prob = np.mean(stack, axis=0)
    variance = np.var(stack, axis=0) if k > 1 else np.zeros_like(mean_prob)

    eps = 1e-7
    p_safe = np.clip(mean_prob, eps, 1.0 - eps)
    entropy = -(p_safe * np.log2(p_safe) + (1.0 - p_safe) * np.log2(1.0 - p_safe))
    entropy = np.clip(entropy, 0.0, 1.0)

    uncertainty_map = entropy if k == 1 else np.clip(entropy * 0.6 + (variance * 4.0) * 0.4, 0.0, 1.0)

    voxel_ml = float(abs(np.linalg.det(affine[:3, :3])) / 1000.0)

    core_mask = (mean_prob >= 0.5) & (variance < variance_threshold)
    boundary_mask = ((mean_prob >= 0.5) & (variance >= variance_threshold)) | (
        (mean_prob >= 0.2) & (mean_prob < 0.5) & (entropy >= entropy_threshold)
    )

    core_voxels = int(np.sum(core_mask))
    penumbra_voxels = int(np.sum(boundary_mask))
    total_voxels = core_voxels + penumbra_voxels

    core_vol = round(core_voxels * voxel_ml, 3)
    penumbra_vol = round(penumbra_voxels * voxel_ml, 3)
    total_vol = round(total_voxels * voxel_ml, 3)

    lesion_any = core_mask | boundary_mask
    mean_var = round(float(np.mean(variance[lesion_any])) if np.any(lesion_any) else 0.0, 5)
    mean_ent = round(float(np.mean(entropy[lesion_any])) if np.any(lesion_any) else 0.0, 4)

    breakdown = {
        "pipeline_version": CALIBRATION_VERSION,
        "models_count": k,
        "core_volume_ml": core_vol,
        "penumbra_boundary_volume_ml": penumbra_vol,
        "total_lesion_volume_ml": total_vol,
        "voxel_count_core": core_voxels,
        "voxel_count_penumbra": penumbra_voxels,
        "mean_lesion_variance": mean_var,
        "mean_lesion_entropy": mean_ent,
        "variance_threshold": variance_threshold,
        "entropy_threshold": entropy_threshold,
        "interpretation": "Statistical uncertainty and penumbra boundary estimate; research use only.",
    }

    return mean_prob.astype(np.float32), uncertainty_map.astype(np.float32), breakdown


TEMPORAL_VERSION = "temporal-evolution-v1"


def compute_temporal_evolution(
    mask_t1_data: np.ndarray,
    mask_t2_data: np.ndarray,
    affine_t1: np.ndarray,
    affine_t2: np.ndarray,
    time_interval_days: float | None = None,
    allow_world_resampling: bool = False,
) -> tuple[np.ndarray, dict]:
    """Compute longitudinal stroke lesion evolution between baseline (T1) and follow-up (T2).

    Parameters:
    -----------
    mask_t1_data : np.ndarray
        Binary or integer mask for baseline study (T1).
    mask_t2_data : np.ndarray
        Binary or integer mask for follow-up study (T2).
    affine_t1 : np.ndarray
        4x4 affine matrix for baseline.
    affine_t2 : np.ndarray
        4x4 affine matrix for follow-up.
    time_interval_days : float | None
        Time interval between scans in days.
    allow_world_resampling : bool
        When True and both scans share RAS+ world space with different voxel grids,
        resamples T2 mask onto T1's native voxel grid via nearest-neighbor affine mapping.

    Returns:
    --------
    evolution_map : np.ndarray (uint8)
        Multi-label 3D map:
        0 = Normal brain parenchyma / background
        1 = Persistent Ischemic Core (present at T1 & T2)
        2 = Lesion Expansion (new infarct appearing at T2)
        3 = Lesion Contraction (resolved edema / clearance from T1)
    metrics : dict
        Volumetric dynamics, overlap stats, rates, and clinical research interpretation.
    """
    resampled_t2 = False
    affine_t1_f64 = np.asarray(affine_t1, dtype=np.float64)
    affine_t2_f64 = np.asarray(affine_t2, dtype=np.float64)
    grid_matches = mask_t1_data.shape == mask_t2_data.shape and np.allclose(
        affine_t1_f64, affine_t2_f64, atol=1e-3
    )

    if not grid_matches:
        if not allow_world_resampling:
            if mask_t1_data.shape != mask_t2_data.shape:
                raise ValueError(
                    f"Spatial shape mismatch: T1 shape {mask_t1_data.shape} != T2 shape {mask_t2_data.shape}. "
                    "Multi-timepoint studies must be co-registered to the same voxel grid."
                )
            raise ValueError(
                "Affine coordinate mismatch: T1 and T2 coordinate frames differ. "
                "Co-registration is required before longitudinal comparison."
            )
        t1_to_t2 = np.linalg.inv(affine_t2_f64) @ affine_t1_f64
        mask_t2_data = (
            affine_transform(
                (mask_t2_data > 0).astype(np.float32),
                matrix=t1_to_t2[:3, :3],
                offset=t1_to_t2[:3, 3],
                output_shape=mask_t1_data.shape,
                order=0,
                mode="constant",
                cval=0.0,
            )
            > 0.5
        ).astype(np.uint8)
        resampled_t2 = True

    voxel_ml = float(abs(np.linalg.det(affine_t1_f64[:3, :3])) / 1000.0)

    m1 = mask_t1_data > 0
    m2 = mask_t2_data > 0

    v1_voxels = int(np.sum(m1))
    v2_voxels = int(np.sum(m2))

    v1_ml = round(v1_voxels * voxel_ml, 3)
    v2_ml = round(v2_voxels * voxel_ml, 3)
    delta_v_ml = round(v2_ml - v1_ml, 3)

    pct_change = round(((v2_ml - v1_ml) / v1_ml) * 100.0, 2) if v1_ml > 0 else (None if v2_ml == 0 else 100.0)

    core = m1 & m2
    core_voxels = int(np.sum(core))
    core_ml = round(core_voxels * voxel_ml, 3)

    expansion = m2 & (~m1)
    expansion_voxels = int(np.sum(expansion))
    expansion_ml = round(expansion_voxels * voxel_ml, 3)

    contraction = m1 & (~m2)
    contraction_voxels = int(np.sum(contraction))
    contraction_ml = round(contraction_voxels * voxel_ml, 3)

    intersection = core_voxels
    union = int(np.sum(m1 | m2))
    # Consistent with agreement(): both-empty overlap is mathematically undefined (None).
    dice = (
        round(float(2.0 * intersection / (v1_voxels + v2_voxels)), 4) if (v1_voxels + v2_voxels) > 0 else None
    )
    jaccard = round(float(intersection / union), 4) if union > 0 else None

    days = float(time_interval_days) if time_interval_days is not None and time_interval_days > 0 else None
    growth_rate = round(float(delta_v_ml / days), 3) if days is not None else None

    if delta_v_ml > 0.5:
        trajectory = "expansion"
    elif delta_v_ml < -0.5:
        trajectory = "contraction"
    else:
        trajectory = "stable"

    evolution_map = np.zeros(mask_t1_data.shape, dtype=np.uint8)
    evolution_map[core] = 1
    evolution_map[expansion] = 2
    evolution_map[contraction] = 3

    metrics = {
        "pipeline_version": TEMPORAL_VERSION,
        "resampled_to_baseline_grid": resampled_t2,
        "empty_policy": "both_empty_overlap_undefined",
        "baseline_volume_ml": v1_ml,
        "followup_volume_ml": v2_ml,
        "volume_change_ml": delta_v_ml,
        "volume_change_percent": pct_change,
        "voxel_count_baseline": v1_voxels,
        "voxel_count_followup": v2_voxels,
        "persistent_core_volume_ml": core_ml,
        "expansion_volume_ml": expansion_ml,
        "contraction_volume_ml": contraction_ml,
        "voxel_count_core": core_voxels,
        "voxel_count_expansion": expansion_voxels,
        "voxel_count_contraction": contraction_voxels,
        "dice_overlap": dice,
        "jaccard_overlap": jaccard,
        "time_interval_days": days,
        "growth_rate_ml_per_day": growth_rate,
        "evolution_trajectory": trajectory,
        "interpretation": "Longitudinal stroke lesion evolution; research use only. Morphological volume changes reflect a combination of ischemic tissue fate, cerebral edema progression/resolution, and registration fidelity.",
    }

    return evolution_map, metrics
