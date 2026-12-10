"""Read the local ZIP without extracting it; inventory images and mask labels."""
from collections import Counter
import gzip
import json
from pathlib import Path
import re
import struct
import zipfile

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT / "data/datasets/isles-2022/isles-2022-brain-stoke-dataset.zip"
OUT = Path(__file__).resolve().parent
DTYPES = {2: "u1", 4: "i2", 8: "i4", 16: "f4", 64: "f8", 256: "i1", 512: "u2", 768: "u4", 1024: "i8", 1280: "u8"}


def read_header(data):
    endian = "<" if struct.unpack_from("<i", data, 0)[0] == 348 else ">"
    assert struct.unpack_from(endian + "i", data, 0)[0] == 348
    dims = struct.unpack_from(endian + "8h", data, 40)
    assert dims[0] == 3, dims
    return {
        "shape": tuple(dims[1:4]),
        "dtype": np.dtype(endian + DTYPES[struct.unpack_from(endian + "h", data, 70)[0]]),
        "offset": int(struct.unpack_from(endian + "f", data, 108)[0]),
        "slope": struct.unpack_from(endian + "f", data, 112)[0],
        "intercept": struct.unpack_from(endian + "f", data, 116)[0],
    }


subjects = set()
modalities = Counter()
per_subject = {}
positive_masks = []
empty_masks = []
label_values = set()
png_count = 0
with zipfile.ZipFile(ARCHIVE) as archive:
    for member in archive.infolist():
        name = member.filename
        if name.lower().endswith(".png"):
            png_count += 1
        if not name.lower().endswith((".nii", ".nii.gz")):
            continue
        # Some Kaggle entries store the volume inside a directory ending .nii.
        match = re.search(r"(sub-strokecase\d+).*?_(dwi|adc|flair|msk)\.nii(?:\.gz)?(?=/|$)", name, re.IGNORECASE)
        if not match:
            continue
        subject, modality = match.group(1), match.group(2).lower()
        subjects.add(subject)
        modalities[modality] += 1
        entry = per_subject.setdefault(subject, {})
        assert modality not in entry, (subject, modality)
        with archive.open(member) as compressed:
            stream = gzip.GzipFile(fileobj=compressed) if name.endswith(".gz") else compressed
            header_bytes = stream.read(348)
            header = read_header(header_bytes)
            entry[modality] = {"path": name, "shape": list(header["shape"])}
            if modality != "msk":
                continue
            assert header["offset"] >= 348
            stream.read(header["offset"] - 348)
            count = int(np.prod(header["shape"]))
            payload = stream.read(count * header["dtype"].itemsize)
            voxels = np.frombuffer(payload, dtype=header["dtype"], count=count)
            assert voxels.size == count
            if np.isfinite(header["slope"]) and header["slope"] != 0:
                voxels = voxels * header["slope"] + header["intercept"]
            values = np.unique(voxels)
            assert np.all(np.isfinite(values)), subject
            assert np.all(np.isclose(values, 0, atol=1e-6) | np.isclose(values, 1, atol=1e-6)), (subject, values)
            label_values.update(float(value) for value in values)
            positive = int(np.count_nonzero(voxels))
            entry[modality]["nonzero_voxels"] = positive
            (positive_masks if positive else empty_masks).append(subject)

assert len(subjects) == 250
assert all(set(value) == {"dwi", "adc", "flair", "msk"} for value in per_subject.values())
report = {
    "archive": str(ARCHIVE.relative_to(ROOT)).replace("\\", "/"),
    "subjects": len(subjects),
    "image_volumes": sum(modalities[key] for key in ["dwi", "adc", "flair"]),
    "volumes_by_modality": {key.upper(): modalities[key] for key in ["dwi", "adc", "flair"]},
    "mask_volumes": modalities["msk"],
    "nifti_files": sum(modalities.values()),
    "derived_png_files": png_count,
    "mask_label_values_after_header_scaling": sorted(label_values),
    "effective_segmentation_labels": [0, 1],
    "label_tolerance": 1e-6,
    "subjects_with_nonzero_lesion_mask": len(positive_masks),
    "subjects_with_empty_mask": len(empty_masks),
    "empty_mask_subject_ids": sorted(empty_masks),
    "image_volumes_for_nonzero_mask_subjects": len(positive_masks) * 3,
    "image_volumes_for_empty_mask_subjects": len(empty_masks) * 3,
    "interpretation": "Nonzero/empty mask counts describe lesion annotation presence, not independently verified diagnostic classes. An empty mask does not establish a healthy subject.",
    "patient_split_created": False,
}
(OUT / "ISLES2022_local_audit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
(OUT / "ISLES2022_subject_inventory.json").write_text(json.dumps(per_subject, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report))
