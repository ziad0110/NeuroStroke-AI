"""Validate PDF/PPTX outputs and bundle portable, non-sensitive deliverables."""
import json
from pathlib import Path
import unicodedata
import xml.etree.ElementTree as ET
import zipfile

import fitz

ROOT = Path(__file__).resolve().parent
results = {}
for filename, expected_pages in [("Basira_Progress_AR.pdf", 16), ("Basira_Public_Use_Plan_AR.pdf", 5)]:
    with fitz.open(ROOT / filename) as document:
        assert len(document) == expected_pages, (filename, len(document))
        text = unicodedata.normalize("NFKC", ''.join(page.get_text() for page in document))
        assert len(text) > 5000
        assert all(len(page.get_text()) > 100 for page in document)
        results[filename] = {"pages": len(document), "searchable_text_characters": len(text),
                             "bytes": (ROOT / filename).stat().st_size}

with zipfile.ZipFile(ROOT / "Basira_Progress_AR.pptx") as deck:
    slide_paths = [name for name in deck.namelist() if name.startswith("ppt/slides/slide") and name.endswith(".xml")]
    note_paths = [name for name in deck.namelist() if name.startswith("ppt/notesSlides/notesSlide") and name.endswith(".xml")]
    assert len(slide_paths) == 16
    assert len(note_paths) == 16
    assert deck.testzip() is None
    ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    all_notes = ''.join(''.join(element.text or '' for element in ET.fromstring(deck.read(name)).findall('.//a:t', ns)) for name in note_paths)
    for name in ["زياد الزهيري", "رياض الحوصلي", "طارق ثامر", "عبدالرحمن الأنسي", "صقر البرش", "الدكتور ابراهيم سنان"]:
        assert name in all_notes, name
    results["Basira_Progress_AR.pptx"] = {"slides": len(slide_paths), "speaker_notes": len(note_paths),
                                          "bytes": (ROOT / "Basira_Progress_AR.pptx").stat().st_size}

layout = json.loads((ROOT / "layout-check.json").read_text(encoding="utf-8"))
assert not layout["browserErrors"]
assert all(not item["overflow"] for item in layout["layout"])
brief = json.loads((ROOT / "brief-layout-check.json").read_text(encoding="utf-8"))
assert len(brief) == 5 and all(not item["overflow"] for item in brief)
results["layout"] = {"slides_without_overflow": 16, "brief_pages_without_overflow": 5, "browser_errors": 0}

files = [ROOT / name for name in ["Basira_Progress_AR.pptx", "Basira_Progress_AR.pdf", "Basira_Public_Use_Plan_AR.pdf",
    "Basira_Progress_AR.html", "Basira_Public_Use_Plan_AR.html", "Speaker_Notes_AR.md", "README_AR.md", "evidence.json"]]
files.extend(sorted((ROOT / "assets").glob('*')))
bundle = ROOT / "Basira_Presentation_Package.zip"
with zipfile.ZipFile(bundle, "w", compression=zipfile.ZIP_DEFLATED) as archive:
    for path in files:
        archive.write(path, path.relative_to(ROOT).as_posix())
with zipfile.ZipFile(bundle) as archive:
    assert archive.testzip() is None
results["bundle"] = {"file": bundle.name, "files": len(files), "bytes": bundle.stat().st_size}
(ROOT / "artifact-validation.json").write_text(json.dumps(results, indent=2) + '\n', encoding="utf-8")
print(json.dumps(results, ensure_ascii=True, indent=2))
