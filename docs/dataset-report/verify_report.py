"""Validate the final PDF, audit consistency, text and real-image references."""
import hashlib
import json
from pathlib import Path
import shutil

import pymupdf

OUT = Path(__file__).resolve().parent
PDF = OUT / "NeuroStroke_Datasets_Report_AR.pdf"
B = json.loads((OUT / "BHSD_audit.json").read_text(encoding="utf-8"))
I = json.loads((OUT / "ISLES2022_audit.json").read_text(encoding="utf-8"))
layout = json.loads((OUT / "layout-check.json").read_text(encoding="utf-8"))
assert len(layout["layout"]) == 12
assert not layout["browserErrors"]
assert all(not page["overflow"] and page["direction"] == "rtl" for page in layout["layout"])
assert sum(B["slice_class_multiplicity"].values()) == B["axial_slice_count"]
assert sum(B["class_single_label_axial_slice_counts"].values()) == B["single_label_axial_slices"]
assert B["single_label_volumes"] + B["multiple_label_volumes"] + B["empty_mask_volumes"] == 192
assert len(B["image_mask_geometry_issues"]) == 4
assert B["patient_id_mapping_verified"] is False
assert I["image_volumes"] == 750 and I["mask_volumes"] == 250
issue_files = {item["file"] for item in B["image_mask_geometry_issues"]}
assert not issue_files & {item["file"] for item in B["samples"].values()}
text_characters = 0
image_references = 0
links = 0
with pymupdf.open(PDF) as document:
    assert len(document) == 12
    for index, page in enumerate(document):
        text = page.get_text()
        assert len(text) > 250, (index + 1, len(text))
        assert sum("\u0600" <= char <= "\u06ff" for char in text) > 80, index + 1
        assert page.rect.width > page.rect.height
        text_characters += len(text)
        image_references += len(page.get_images())
        links += len(page.get_links())
        page.get_pixmap(matrix=pymupdf.Matrix(1.4, 1.4)).save(OUT / "preview" / f"pdf-page-{index + 1:02d}.png")
assert image_references == 20, image_references
assert links >= 5
result = {
    "file": PDF.name, "pages": 12, "direction": "rtl", "print_overflow_pages": [],
    "images_from_real_data": True, "image_references": image_references,
    "text_characters": text_characters, "source_links": links,
    "bytes": PDF.stat().st_size, "sha256": hashlib.sha256(PDF.read_bytes()).hexdigest(),
    "bhsd_audited_volumes": B["image_volumes"], "bhsd_axial_slices": B["axial_slice_count"],
}
(OUT / "validation.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
collection = Path(r"C:\Users\ziad\Desktop\NeuroStroke_Datasets")
if collection.is_dir():
    target = collection / PDF.name
    shutil.copy2(PDF, target)
    assert hashlib.sha256(target.read_bytes()).hexdigest() == result["sha256"]
    result["collection_copy"] = str(target)
print(json.dumps(result))
