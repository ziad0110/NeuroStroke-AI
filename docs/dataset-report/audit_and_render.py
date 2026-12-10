"""Audit the downloaded NIfTI labels and render real scan/mask examples."""
from collections import Counter
import gzip
import io
import json
from pathlib import Path
import shutil
import zipfile

import nibabel as nib
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
ASSETS = OUT / "assets"
ASSETS.mkdir(exist_ok=True)
BHSD = ROOT / "data/datasets/bhsd"
ISLES = ROOT / "data/datasets/isles-2022"
COLORS = {1: (245, 158, 11), 2: (239, 91, 91), 3: (155, 114, 235),
          4: (28, 188, 159), 5: (64, 157, 230)}
for name in ["NotoSansArabic.ttf", "NotoSans.ttf", "notosansarabic-OFL.txt", "notosans-OFL.txt"]:
    shutil.copy2(ROOT / "services/api/resources/fonts" / name, ASSETS / name)


def load_nifti(archive, name):
    raw = archive.read(name)
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return nib.Nifti1Image.from_bytes(raw)


def load_header(archive, name):
    with archive.open(name) as source:
        magic = source.read(2)
    with archive.open(name) as source:
        stream = gzip.GzipFile(fileobj=source) if magic == b"\x1f\x8b" else source
        return nib.Nifti1Header.from_fileobj(io.BytesIO(stream.read(348)))


def render_panel(volume, mask, z, output_stem, color, window, zooms, target_label=None):
    pixels = np.rot90(volume[:, :, z]).astype(np.float32)
    labels = np.rot90(mask[:, :, z])
    binary = labels > 0 if target_label is None else labels == target_label
    low, high = window
    gray = np.clip((pixels - low) / max(high - low, 1e-8), 0, 1)
    rgb = np.repeat((gray * 255).astype(np.uint8)[..., None], 3, axis=2)
    overlay = rgb.astype(np.float32)
    overlay[binary] = overlay[binary] * 0.48 + np.array(color) * 0.52
    # A one-pixel boundary improves the readability of the reference mask.
    inside = binary.copy()
    inside[1:, :] &= binary[:-1, :]
    inside[:-1, :] &= binary[1:, :]
    inside[:, 1:] &= binary[:, :-1]
    inside[:, :-1] &= binary[:, 1:]
    overlay[binary & ~inside] = color
    mask_rgb = np.zeros_like(rgb)
    mask_rgb[binary] = color
    physical_width = pixels.shape[1] * float(zooms[0])
    physical_height = pixels.shape[0] * float(zooms[1])
    scale = min(680 / physical_width, 680 / physical_height)
    dimensions = (max(1, round(physical_width * scale)), max(1, round(physical_height * scale)))
    result = []
    for name, data, interpolation in [("original", rgb, Image.Resampling.BILINEAR),
                                      ("mask", mask_rgb, Image.Resampling.NEAREST),
                                      ("overlay", overlay.astype(np.uint8), Image.Resampling.BILINEAR)]:
        content = Image.fromarray(data).resize(dimensions, interpolation)
        canvas = Image.new("RGB", (720, 720), (5, 10, 17))
        canvas.paste(content, ((720 - dimensions[0]) // 2, (720 - dimensions[1]) // 2))
        destination = ASSETS / f"{output_stem}-{name}.png"
        canvas.save(destination)
        result.append(destination.name)
    return result


definition = json.loads((BHSD / "dataset.json").read_text(encoding="utf-8"))
volume_counts = Counter()
slice_counts = Counter()
single_slice_counts = Counter()
single_volume_counts = Counter()
volume_multiplicity = Counter()
slice_multiplicity = Counter()
combinations = Counter()
records = []
samples = {}
geometry_issues = []
orientation_counts = Counter()
total_slices = 0
with zipfile.ZipFile(BHSD / "label_192.zip") as archive:
    members = archive.namelist()
    images = {Path(name).name: name for name in members if "/images/" in name and not name.endswith("/")}
    masks = {Path(name).name: name for name in members if "/ground truths/" in name and not name.endswith("/")}
    assert len(images) == len(masks) == 192
    assert images.keys() == masks.keys()
    for index, filename in enumerate(sorted(masks)):
        mask_native = load_nifti(archive, masks[filename])
        image_header = load_header(archive, images[filename])
        geometry_matches = image_header.get_data_shape() == mask_native.shape and np.allclose(image_header.get_best_affine(), mask_native.affine, atol=1e-4)
        if not geometry_matches:
            geometry_issues.append({"file": filename, "image_shape": list(image_header.get_data_shape()),
                                   "mask_shape": list(mask_native.shape),
                                   "image_affine": image_header.get_best_affine().tolist(),
                                   "mask_affine": mask_native.affine.tolist()})
        canonical = nib.as_closest_canonical(mask_native)
        labels_float = np.asanyarray(canonical.dataobj)
        assert np.all(np.isfinite(labels_float)), filename
        assert np.allclose(labels_float, np.rint(labels_float), atol=1e-5), filename
        labels = np.rint(labels_float).astype(np.uint8)
        values = sorted(int(value) for value in np.unique(labels) if value)
        assert set(values) <= {1, 2, 3, 4, 5}, (filename, values)
        orientation_counts["".join(nib.aff2axcodes(mask_native.affine))] += 1
        active = np.zeros(labels.shape[2], dtype=np.uint8)
        areas = {}
        for value in values:
            counts = np.count_nonzero(labels == value, axis=(0, 1))
            areas[value] = counts
            volume_counts[value] += 1
            slice_counts[value] += int(np.count_nonzero(counts))
            active += counts > 0
        volume_multiplicity[len(values)] += 1
        combinations["+".join(map(str, values)) or "none"] += 1
        for value, count in Counter(map(int, active)).items():
            slice_multiplicity[value] += count
        total_slices += labels.shape[2]
        records.append({"file": filename, "image_path": images[filename], "mask_path": masks[filename],
                        "candidate_group_prefix": filename.split("_ID_")[0],
                        "image_mask_geometry_matches": bool(geometry_matches),
                        "shape_native": list(mask_native.shape), "axial_slices": labels.shape[2],
                        "labels_present": values,
                        "class_slices": {str(value): int(np.count_nonzero(areas[value])) for value in values}})
        for value in values:
            single_slice_counts[value] += int(np.count_nonzero((areas[value] > 0) & (active == 1)))
            if len(values) == 1:
                single_volume_counts[value] += 1
            if not geometry_matches:
                continue
            single = np.where(active == 1, areas[value], 0)
            z = int(single.argmax()) if single.max() else int(areas[value].argmax())
            score = (int(single.max() > 0), int(areas[value][z]))
            if value not in samples or score > tuple(samples[value]["score"]):
                samples[value] = {"file": filename, "image_path": images[filename], "mask_path": masks[filename],
                                  "slice_index_zero_based": z, "score": list(score),
                                  "volume_labels": values, "slice_labels": sorted(int(x) for x in np.unique(labels[:, :, z]) if x)}
        if index % 40 == 0:
            print(json.dumps({"stage": "auditing_bhsd", "volumes": index + 1}), flush=True)
    for value, example in samples.items():
        image = nib.as_closest_canonical(load_nifti(archive, example["image_path"]))
        mask = nib.as_closest_canonical(load_nifti(archive, example["mask_path"]))
        voxels = np.asarray(image.dataobj, dtype=np.float32)
        labels = np.rint(np.asanyarray(mask.dataobj)).astype(np.uint8)
        assert image.shape == mask.shape and np.allclose(image.affine, mask.affine, atol=1e-4)
        finite = voxels[np.isfinite(voxels)]
        stats = {"minimum": float(finite.min()), "maximum": float(finite.max()),
                 "percentiles": [float(x) for x in np.percentile(finite, [1, 50, 99])]}
        # Preserve the stored scale; a brain window is used only for HU-like values.
        if finite.min() < -100 and finite.max() > 200:
            window = (0.0, 80.0)
            window_kind = "display_range_0_to_80_in_stored_scaled_values"
        else:
            window = tuple(float(x) for x in np.percentile(finite, [1, 99.5]))
            window_kind = "display_percentiles_1_to_99_5"
        example["display_files"] = render_panel(voxels, labels, example["slice_index_zero_based"],
                                                f"bhsd-{value}", COLORS[value], window,
                                                image.header.get_zooms(), target_label=value)
        example["display_window"] = list(window)
        example["display_method"] = window_kind
        example["intensity_summary"] = stats

train = [Path(item["image"]).name for item in definition["training"]]
test = [Path(item).name for item in definition["test"]]
assert set(train) | set(test) == set(images)
assert not set(train) & set(test)
prefix = lambda filename: filename.split("_ID_")[0]
group_counts = Counter(prefix(record["file"]) for record in records)
bhsd_report = {
    "image_volumes": 192, "mask_volumes": 192, "axial_slice_count": total_slices,
    "class_names": definition["labels"],
    "class_volume_counts": {str(k): volume_counts[k] for k in range(1, 6)},
    "class_axial_slice_counts": {str(k): slice_counts[k] for k in range(1, 6)},
    "class_single_label_axial_slice_counts": {str(k): single_slice_counts[k] for k in range(1, 6)},
    "class_single_label_volume_counts": {str(k): single_volume_counts[k] for k in range(1, 6)},
    "volume_class_multiplicity": dict(sorted(volume_multiplicity.items())),
    "slice_class_multiplicity": dict(sorted(slice_multiplicity.items())),
    "volume_combinations": dict(combinations),
    "unlabeled_axial_slices": slice_multiplicity[0],
    "single_label_axial_slices": slice_multiplicity[1],
    "multiple_label_axial_slices": sum(v for k, v in slice_multiplicity.items() if k > 1),
    "single_label_volumes": volume_multiplicity[1],
    "multiple_label_volumes": sum(v for k, v in volume_multiplicity.items() if k > 1),
    "empty_mask_volumes": volume_multiplicity[0],
    "candidate_filename_groups": len(group_counts),
    "repeated_candidate_groups": {k: v for k, v in group_counts.items() if v > 1},
    "patient_id_mapping_verified": False,
    "patient_count": None,
    "official_split_volumes": {"training": len(train), "test": len(test)},
    "official_split_candidate_prefix_overlap": sorted(set(map(prefix, train)) & set(map(prefix, test))),
    "official_split_volume_overlap": [],
    "image_mask_geometry_issues": geometry_issues,
    "image_mask_geometry_matches": 192 - len(geometry_issues),
    "native_orientation_counts": dict(orientation_counts),
    "counting_method": "Unique nonzero reference-mask labels per volume and per canonical axial slice. Subtype counts overlap; they are not independent patient classes.",
    "samples": {str(k): v for k, v in samples.items()},
}
(OUT / "BHSD_audit.json").write_text(json.dumps(bhsd_report, indent=2) + "\n", encoding="utf-8")
(OUT / "BHSD_volume_inventory.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")

inventory = json.loads((ROOT / "docs/dataset-assessment/ISLES2022_subject_inventory.json").read_text())
isles_report = json.loads((ROOT / "docs/dataset-assessment/ISLES2022_local_audit.json").read_text())
example_id = "sub-strokecase0001"
with zipfile.ZipFile(ISLES / "isles-2022-brain-stoke-dataset.zip") as archive:
    paths = inventory[example_id]
    image = nib.as_closest_canonical(load_nifti(archive, paths["dwi"]["path"]))
    mask = nib.as_closest_canonical(load_nifti(archive, paths["msk"]["path"]))
    assert image.shape == mask.shape and np.allclose(image.affine, mask.affine, atol=1e-4)
    voxels = np.asarray(image.dataobj, dtype=np.float32)
    labels = np.asanyarray(mask.dataobj) > 0.5
    areas = np.count_nonzero(labels, axis=(0, 1))
    z = int(areas.argmax())
    positive = voxels[np.isfinite(voxels) & (voxels > 0)]
    window = (0.0, float(np.percentile(positive, 99.5)))
    files = render_panel(voxels, labels, z, "isles", (239, 91, 91), window, image.header.get_zooms())
    isles_report["example"] = {"subject_id": example_id, "image_path": paths["dwi"]["path"],
                               "mask_path": paths["msk"]["path"], "slice_index_zero_based": z,
                               "display_files": files, "display_window": list(window)}
isles_report["native_third_axis_slice_counts_by_modality"] = {
    modality.upper(): sum(value[modality]["shape"][2] for value in inventory.values())
    for modality in ["dwi", "adc", "flair"]
}
(OUT / "ISLES2022_audit.json").write_text(json.dumps(isles_report, indent=2) + "\n", encoding="utf-8")
(OUT / "image-provenance.json").write_text(json.dumps({
    "source": "Direct rendering of actual downloaded NIfTI images and reference masks; no image generation or model predictions.",
    "bhsd": bhsd_report["samples"], "isles": isles_report["example"],
    "display": "Canonical NIfTI axis orientation; same image and mask geometry. Gray intensities scaled only for display. Masks shown as reference overlays. No added lesion voxels. In-plane proportions preserve voxel spacing.",
}, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"stage": "complete", "bhsd": {k: v for k, v in bhsd_report.items() if k != "samples"},
                  "isles_slice_counts": isles_report["native_third_axis_slice_counts_by_modality"]}), flush=True)
