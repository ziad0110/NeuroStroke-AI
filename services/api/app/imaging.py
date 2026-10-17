"""NIfTI validation and geometry-only measurements; no diagnostic interpretation."""

import gzip
import hashlib

import nibabel as nib
import numpy as np
from scipy.ndimage import label

from .config import settings

PIPELINE = "geometry-6conn-v1"


def validate_nifti(content: bytes):
    cfg = settings()
    if content[:2] == b"\x1f\x8b":
        import io

        with gzip.GzipFile(fileobj=io.BytesIO(content)) as stream:
            content = stream.read(cfg.max_uncompressed_mb * 1024**2 + 1)
    if len(content) > cfg.max_uncompressed_mb * 1024**2:
        raise ValueError("Uncompressed file exceeds the safety limit")
    if len(content) < 352 or content[344:348] != b"n+1\x00":
        raise ValueError("Only single-file NIfTI-1 (n+1 magic) is supported")
    img = nib.Nifti1Image.from_bytes(content)
    if len(img.shape) != 3 or min(img.shape) < 2 or np.prod(img.shape) > cfg.max_voxels:
        raise ValueError("Expected a bounded 3D volume; 4D/time-series are not supported")
    affine = img.affine
    if not np.isfinite(affine).all() or abs(np.linalg.det(affine[:3, :3])) < 1e-6:
        raise ValueError("Invalid or singular affine transform")
    if int(img.header["sform_code"]) == 0 and int(img.header["qform_code"]) == 0:
        raise ValueError("Explicit qform or sform required; orientation cannot be assumed")
    spacing = nib.affines.voxel_sizes(affine)
    if not np.isfinite(spacing).all() or np.any(spacing <= 0):
        raise ValueError("Invalid voxel spacing")
    data = img.get_fdata(dtype=np.float32)
    if not np.isfinite(data).all():
        raise ValueError("Volume contains non-finite intensities")
    # Rebuild a clean header: discard free text, extensions and identifying metadata.
    clean = nib.Nifti1Image(data, affine)
    clean.set_sform(affine, code=1)
    clean.set_qform(affine, code=1, strip_shears=True)
    clean.header.set_xyzt_units("mm")
    geometry = {
        "shape": list(img.shape),
        "spacing": spacing.tolist(),
        "affine": affine.tolist(),
        "orientation": "".join(nib.aff2axcodes(affine)),
        "units": "mm",
        "sha256_input": hashlib.sha256(content).hexdigest(),
        "sha256_decompressed": hashlib.sha256(content).hexdigest(),
        "input_dtype": str(img.get_data_dtype()),
    }
    if img.header.get_xyzt_units()[0] != "mm":
        raise ValueError("Spatial units must explicitly be millimetres")
    return clean, geometry


def gzip_image(image):
    return gzip.compress(image.to_bytes(), mtime=0)


def measure_mask(mask, affine):
    binary = np.asarray(mask) > 0
    coords = np.argwhere(binary)
    _, components = label(binary)  # explicit six-neighbour connectivity
    counts = binary.sum(axis=(0, 1)).astype(int).tolist()
    return {
        "voxel_count": int(binary.sum()),
        "volume_ml": round(float(binary.sum() * abs(np.linalg.det(affine[:3, :3])) / 1000), 4),
        "components": int(components),
        "connectivity": 6,
        "bbox_voxel_inclusive": [coords.min(0).tolist(), coords.max(0).tolist()] if len(coords) else None,
        "centroid_world_mm": nib.affines.apply_affine(affine, coords.mean(0)).round(3).tolist()
        if len(coords)
        else None,
        "slice_distribution_axial_voxel_axis_2": counts,
        "surface_area_mm2": None,
    }


def load_stored(content):
    if content[:2] == b"\x1f\x8b":
        content = gzip.decompress(content)
    return nib.Nifti1Image.from_bytes(content)


def synthetic_fixture():
    """Analytic brain-like phantom, not an acquired MRI or AI prediction."""
    shape = (96, 112, 64)
    x, y, z = np.meshgrid(*[np.linspace(-1, 1, n) for n in shape], indexing="ij")
    radius = (x / 0.82) ** 2 + (y / 0.91) ** 2 + (z / 0.86) ** 2
    folds = np.sin(x * 38 + 2 * np.sin(y * 11)) * np.cos(y * 32 + z * 10)
    brain = np.where(radius < 0.9, 100 + 25 * folds + 16 * np.cos(radius * 17), 0)
    brain += np.where((radius >= 0.9) & (radius < 1.02), 160, 0)
    brain[(abs(x) < 0.018) & (radius < 0.9)] = 25
    vents = (((abs(x) - 0.12) / 0.09) ** 2 + (y / 0.18) ** 2 + ((z - 0.05) / 0.25) ** 2) < 1
    brain[vents] = 18
    mask = (((x - 0.36) / 0.16) ** 2 + ((y - 0.02) / 0.21) ** 2 + ((z - 0.1) / 0.23) ** 2) < 1
    affine = np.array([[2, 0, 0, -96], [0, 2, 0, -112], [0, 0, 2.5, -80], [0, 0, 0, 1.0]])
    images = {}
    for seq, data in {
        "DWI": brain + mask * 95,
        "ADC": np.where(brain > 0, 190 - brain * 0.6, 0) - mask * 45,
        "FLAIR": brain * 0.85 + mask * 50,
        "MASK": mask.astype(np.float32),
    }.items():
        img = nib.Nifti1Image(data.astype(np.float32), affine)
        img.header.set_xyzt_units("mm")
        img.set_sform(affine, 1)
        images[seq] = img
    return images
