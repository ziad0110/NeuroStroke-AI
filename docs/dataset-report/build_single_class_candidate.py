"""Inventory a single-label BHSD slice candidate without changing source images."""
from collections import Counter
import csv
import gzip
import json
from pathlib import Path
import zipfile

import nibabel as nib
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "BHSD_single_class_candidate"
OUT.mkdir(exist_ok=True)
audit = json.loads((OUT.parent / "BHSD_audit.json").read_text(encoding="utf-8"))
inventory = json.loads((OUT.parent / "BHSD_volume_inventory.json").read_text(encoding="utf-8"))
excluded = {item["file"] for item in audit["image_mask_geometry_issues"]}
rows = []
counts = Counter()
volume_sets = {key: set() for key in range(1, 6)}
all_slices = 0
empty_slices = 0
mixed_slices = 0
with zipfile.ZipFile(ROOT / "data/datasets/bhsd/label_192.zip") as archive:
    for number, record in enumerate(inventory):
        if record["file"] in excluded:
            continue
        assert record["image_mask_geometry_matches"]
        raw = archive.read(record["mask_path"])
        image = nib.as_closest_canonical(nib.Nifti1Image.from_bytes(gzip.decompress(raw)))
        values = np.rint(np.asanyarray(image.dataobj)).astype(np.uint8)
        assert set(map(int, np.unique(values))) <= {0, 1, 2, 3, 4, 5}
        present = np.stack([np.any(values == key, axis=(0, 1)) for key in range(1, 6)])
        multiplicity = present.sum(axis=0)
        all_slices += values.shape[2]
        empty_slices += int(np.count_nonzero(multiplicity == 0))
        mixed_slices += int(np.count_nonzero(multiplicity > 1))
        for z in np.flatnonzero(multiplicity == 1):
            label = int(np.flatnonzero(present[:, z])[0]) + 1
            counts[label] += 1
            volume_sets[label].add(record["file"])
            rows.append({"volume_file": record["file"], "image_member": record["image_path"],
                         "mask_member": record["mask_path"], "canonical_slice_index_zero_based": int(z),
                         "label": label, "class_name": audit["class_names"][str(label)]})
        if number % 50 == 0:
            print(json.dumps({"volumes_considered": number + 1}), flush=True)
assert len(rows) + empty_slices + mixed_slices == all_slices
with (OUT / "single_class_slices.csv").open("w", encoding="utf-8-sig", newline="") as stream:
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
report = {
    "status": "candidate_definition_only_not_approved_training_split",
    "source_volumes": audit["image_volumes"], "geometry_excluded_volumes": len(excluded),
    "geometry_excluded_files": sorted(excluded), "considered_volumes": len(inventory) - len(excluded),
    "axial_slices_considered": all_slices, "single_label_candidate_slices": len(rows),
    "candidate_volumes_with_selected_slices": len({row["volume_file"] for row in rows}),
    "excluded_no_lesion_mask_slices": empty_slices, "excluded_multiple_label_slices": mixed_slices,
    "class_slice_counts": {str(key): counts[key] for key in range(1, 6)},
    "class_volume_counts": {str(key): len(volume_sets[key]) for key in range(1, 6)},
    "patient_mapping_verified": False, "patient_split_created": False,
    "healthy_class_created": False, "suspected_class_created": False,
    "early_diagnosis_validated": False,
    "scope": "Five-way subtype classification limited to slices with one reference-mask subtype. Excludes mixed-subtype and zero-lesion-mask slices. Requires a separate policy/evaluation for mixed or unlabelled scans; not a general normal-versus-hemorrhage classifier.",
    "source_arrays_modified": False,
}
(OUT / "candidate_summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
print(json.dumps(report), flush=True)
