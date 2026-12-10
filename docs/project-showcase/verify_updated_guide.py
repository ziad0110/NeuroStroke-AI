"""Check the PDF page count, text, images and rendered previews."""
from pathlib import Path
import hashlib
import json
import unicodedata

import pymupdf as fitz

OUT = Path(__file__).resolve().parent
pdf_path = OUT / "NeuroStroke_Visual_Guide_AR_Updated.pdf"
preview = OUT / "preview-updated"
with fitz.open(pdf_path) as document:
    assert len(document) == 27, len(document)
    text_lengths = []
    for index, page in enumerate(document):
        text = unicodedata.normalize("NFKC", page.get_text())
        assert len(text) > 100, index + 1
        assert len(page.get_images()) >= 1, index + 1
        assert page.rect.width > page.rect.height, index + 1
        if index:
            assert sum("\u0600" <= character <= "\u06ff" for character in text) > 80, index + 1
        if index >= 20:
            assert "الشكلالنهائيالمقترح" in "".join(text.split()), index + 1
        text_lengths.append(len(text))
    for index in [0, 20, 23, 26]:
        document[index].get_pixmap(matrix=fitz.Matrix(1.4, 1.4)).save(preview / f"pdf-page-{index + 1:02d}.png")
result = {
    "file": pdf_path.name,
    "pages": 27,
    "added_interfaces": 7,
    "searchable_text_characters": sum(text_lengths),
    "bytes": pdf_path.stat().st_size,
    "sha256": hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
    "print_layout_without_overflow": all(not item["overflow"] for item in json.loads((OUT / "layout-check-updated.json").read_text(encoding="utf-8"))),
}
assert result["print_layout_without_overflow"]
(OUT / "validation-updated.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
print(json.dumps(result))
