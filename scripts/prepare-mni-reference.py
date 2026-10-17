"""Reproduce the display reference from the pinned official McGill NIfTI archive.

Download the URL in SOURCE.json to data/reference-downloads/, then:
uv run --directory services/api python ../../scripts/prepare-mni-reference.py
Only the two explicitly named volume members and COPYING are read; no archive
paths are extracted. Neither a patient lesion nor a study registration is created.
"""

import gzip
import hashlib
import io
import json
import tempfile
import zipfile
from pathlib import Path

import nibabel as nib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "data/reference-downloads/mni_icbm152_nlin_sym_09c_nifti.zip"
ARCHIVE_SHA = "ed981b4611ddd797a22f539035979723ecb1badebd06dcd85df149b5ef00890d"
URL = "https://www.bic.mni.mcgill.ca/~vfonov/icbm/2009/mni_icbm152_nlin_sym_09c_nifti.zip"
SOURCE_PAGE = (
    "https://www.mcgill.ca/bic/software/tools-data-analysis/anatomical-mri/atlases/icbm152-non-linear-2009"
)
PREFIX = "mni_icbm152_nlin_sym_09c/mni_icbm152_t1_tal_nlin_sym_09c"


def sha(body):
    return hashlib.sha256(body).hexdigest()


def main():
    archive = ARCHIVE.read_bytes()
    if sha(archive) != ARCHIVE_SHA:
        raise ValueError("Official archive checksum mismatch; do not silently repin")
    folder = ROOT / "assets/anatomy/mni-icbm152-2009c"
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(archive)) as z, tempfile.TemporaryDirectory() as tmp:
        volumes, records = [], []
        for kind, member in (("t1", PREFIX + ".nii"), ("mask", PREFIX + "_mask.nii")):
            if z.getinfo(member).file_size > 32 * 1024**2:
                raise ValueError("Unexpected reference size")
            content = z.read(member)
            path = Path(tmp) / f"{kind}.nii"
            path.write_bytes(content)
            image = nib.load(path)
            volumes.append(image)
            records.append({"member": member, "sha256": sha(content), "bytes": len(content)})
        t1, mask = volumes
        data, brain = t1.get_fdata(), mask.get_fdata()
        if (
            t1.shape != (193, 229, 193)
            or mask.shape != t1.shape
            or not np.allclose(t1.affine, mask.affine)
            or not np.isfinite(data).all()
            or not np.isfinite(brain).all()
            or not np.all(np.isclose(brain, 0, atol=1e-6) | np.isclose(brain, 1, atol=1e-6))
        ):
            raise ValueError("Unexpected template geometry/data")
        # Linear display quantization, retaining the exact original voxel grid.
        maximum = float(data.max())
        display = np.where(brain > 0, np.rint(np.clip(data / maximum, 0, 1) * 255), 0).astype(np.uint8)
        derived = nib.Nifti1Image(display, t1.affine)
        derived.header.set_xyzt_units("mm")
        derived.set_sform(t1.affine, code=int(t1.header["sform_code"]) or 4)
        derived.set_qform(t1.affine, code=int(t1.header["qform_code"]) or 4)
        body = gzip.compress(derived.to_bytes(), mtime=0)
        output = folder / "t1-brain.nii.gz"
        output.write_bytes(body)
        license_body = z.read("COPYING")
        (folder / "COPYING.txt").write_bytes(license_body)
        record = {
            "id": "mni-icbm152-2009c-sym",
            "name": "MNI ICBM152 nonlinear symmetric 2009c T1w",
            "content": "Human MRI-derived population-average healthy anatomical template. Not a single patient, stroke case, AI prediction or synthetic analytic phantom.",
            "source_url": SOURCE_PAGE,
            "download_url": URL,
            "archive_sha256": ARCHIVE_SHA,
            "archive_bytes": len(archive),
            "members": records,
            "licence_path": "COPYING.txt",
            "licence_sha256": sha(license_body),
            "attribution": "Louis Collins / McConnell Brain Imaging Centre / Montreal Neurological Institute / McGill University; Fonov et al. (2009, 2011)",
            "citations": [
                "https://doi.org/10.1016/j.neuroimage.2010.07.033",
                "https://doi.org/10.1016/S1053-8119(09)70884-5",
            ],
            "derivative": {
                "path": output.name,
                "sha256": sha(body),
                "bytes": len(body),
                "shape": list(t1.shape),
                "spacing_mm": [float(v) for v in t1.header.get_zooms()],
                "affine": t1.affine.tolist(),
                "orientation": "".join(nib.aff2axcodes(t1.affine)),
                "input_intensity_max": maximum,
                "window": [0, 255],
                "processing": "Apply published binary brain mask; round T1/max(T1)*255 to uint8. Preserve shape, affine and 1 mm sampling. No interpolation, AI, invented anatomy or lesion.",
                "registered_to_study": False,
                "registered_to_z_anatomy": False,
                "used_for_measurements": False,
            },
        }
        (folder / "SOURCE.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(record["derivative"], indent=2))


if __name__ == "__main__":
    main()
