"""Check the data-only brief and publish a verified local copy."""
import hashlib
import json
from pathlib import Path
import shutil

import pymupdf

OUT = Path(__file__).resolve().parent
STEM = "Supervisor_Dataset_Selection_AR"
PDF = OUT / f"{STEM}.pdf"
source = (OUT / f"{STEM}.html").read_text(encoding="utf-8")
for term in ["NeuroStroke", "واجهة", "منصة", "استوديو", "دقة النموذج", "تم التدريب", "برمجة"]:
    assert term not in source, term
for name in ["زياد الزهيري", "رياض الحوصلي", "طارق ثامر", "عبدالرحمن الأنسي", "صقر البرش", "الدكتور ابراهيم سنان"]:
    assert name in source, name
assert "صلة البيانات بالتشخيص المبكر" in source
assert "مميزات البيانات المتاحة وقيمتها للدراسة" in source
assert "تحت حادة وبعد علاج إعادة التروية" in source
assert "ليست في النسخة المحمّلة" in source
assert "سياق موثق؛ الهدف يحتاج تعريفًا" in source
assert "عينة مرشحة محددة" in source
assert "1,442" in source
assert "غير متوفرتين بهذا الوسم" not in source
assert "لم يُنشأ تقسيم للدراسة بعد" in source
assert "عدد المرضى لم يُوثق" in source
B = json.loads((OUT / "BHSD_audit.json").read_text(encoding="utf-8"))
for key in [str(value) for value in range(1, 6)]:
    assert str(B["class_volume_counts"][key]) in source
    assert str(B["class_axial_slice_counts"][key]) in source
layout = json.loads((OUT / "supervisor-layout-check.json").read_text(encoding="utf-8"))
assert len(layout["layout"]) == 12
assert not layout["browserErrors"]
assert all(not row["overflow"] and row["direction"] == "rtl" for row in layout["layout"])
image_references = 0
text_characters = 0
source_links = 0
with pymupdf.open(PDF) as document:
    assert len(document) == 12
    for index, page in enumerate(document):
        text = page.get_text()
        assert len(text) > 200, (index + 1, len(text))
        assert "NeuroStroke" not in text
        assert sum("\u0600" <= char <= "\u06ff" for char in text) > 80
        assert page.rect.width > page.rect.height
        image_references += len(page.get_images())
        text_characters += len(text)
        source_links += len(page.get_links())
        page.get_pixmap(matrix=pymupdf.Matrix(1.4, 1.4)).save(OUT / "supervisor-preview" / f"pdf-page-{index + 1:02d}.png")
assert image_references == 20, image_references
assert source_links >= 4
result = {"file": PDF.name, "pages": 12, "scope": "dataset_selection_only", "direction": "rtl",
          "overflow_pages": [], "real_data_image_references": image_references,
          "text_characters": text_characters, "source_links": source_links,
          "bytes": PDF.stat().st_size, "sha256": hashlib.sha256(PDF.read_bytes()).hexdigest()}
destination = Path(r"C:\Users\ziad\Desktop\NeuroStroke_Datasets") / "Supervisor_Dataset_Selection_AR_Updated.pdf"
assert destination.parent.is_dir()
shutil.copy2(PDF, destination)
assert hashlib.sha256(destination.read_bytes()).hexdigest() == result["sha256"]
result["collection_copy"] = str(destination)
(OUT / "supervisor-validation.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result))
