"""Server-generated, bilingual research PDF records with embedded OFL fonts."""

from functools import lru_cache
import hashlib
import json
from pathlib import Path

from fpdf import FPDF

TEMPLATE_VERSION = "research-evidence-v1"
FONT_ROOT = Path(__file__).resolve().parent.parent / "resources" / "fonts"


@lru_cache
def verify_fonts():
    records = json.loads((FONT_ROOT / "SOURCES.json").read_text(encoding="utf-8-sig"))
    for record in records:
        if hashlib.sha256((FONT_ROOT / record["name"]).read_bytes()).hexdigest() != record["sha256"]:
            raise RuntimeError("Report font checksum mismatch")


def make_pdf(record, language):
    verify_fonts()
    rtl = language == "ar"
    pdf = FPDF()
    pdf.set_title("NeuroStroke AI - Research evidence record")
    pdf.set_author("NeuroStroke AI Evidence Studio")
    pdf.add_font("Latin", fname=FONT_ROOT / "NotoSans.ttf")
    pdf.add_font("Arabic", fname=FONT_ROOT / "NotoSansArabic.ttf")
    pdf.set_font("Arabic" if rtl else "Latin", size=10)
    pdf.set_fallback_fonts(["Latin"] if rtl else ["Arabic"])
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    def line(english, arabic=None, size=10, code=False):
        text = arabic if rtl and arabic else english
        direction = "ltr" if code else "rtl" if rtl else "ltr"
        pdf.set_font("Latin" if code else "Arabic" if rtl else "Latin", size=size)
        pdf.set_text_shaping(True, direction=direction)
        pdf.multi_cell(
            0,
            7 if size < 14 else 11,
            text=text,
            align="R" if rtl and not code else "L",
            new_x="LMARGIN",
            new_y="NEXT",
        )

    line("NeuroStroke AI - Evidence Studio", size=17, code=True)
    pdf.set_text_color(110, 65, 5)
    line(
        "Research Use Only - Not for Clinical Diagnosis or Treatment Decisions",
        "للاستخدام البحثي فقط - لا يستخدم للتشخيص السريري أو اتخاذ قرارات العلاج",
        size=11,
    )
    pdf.set_text_color(25, 38, 55)
    study = record["study"]
    line("Research evidence record", "سجل الأدلة البحثية", size=15)
    line(f"Study: {study['study_code']}", f"الفحص: {study['study_code']}")
    line(f"Subject research code: {study['subject_code']}", f"الرمز البحثي للمشارك: {study['subject_code']}")
    line(f"Report ID: {record['report_id']}", code=True, size=8)
    line(f"Issued (UTC): {record['issued_at']}", code=True, size=8)
    if study["is_demo"]:
        line(
            "Synthetic phantom - not acquired patient MRI",
            "عينة اصطناعية - ليست صور MRI مكتسبة لمريض",
            size=11,
        )
    selected = record["selected_prediction"]
    source = selected["source"] if selected else record.get("mask_source") or "no_mask"
    line(f"Result source: {source}", code=True)
    if not selected or selected["source"] != "model_output":
        line(
            "No AI model accuracy or clinical confidence is asserted.",
            "لا يتضمن هذا السجل ادعاء دقة نموذج AI أو ثقة طبية.",
        )
    annotation = record.get("annotation_version")
    if annotation:
        line(
            f"Annotation version: {annotation['number']} - {annotation['status']} - {annotation['method']}",
            code=True,
            size=9,
        )
        line(f"Annotation version ID: {annotation['id']}", code=True, size=8)
    line("MRI source geometry", "هندسة صور MRI الأصلية", size=13)
    for volume in record["geometry"]:
        geometry = volume["geometry"]
        line(
            f"{volume['sequence']}: {geometry['shape']} - spacing {geometry['spacing']} mm - {geometry['orientation']}",
            code=True,
            size=9,
        )
    measured = record["measurement"]
    line("Geometric mask measurements", "القياسات الهندسية للقناع", size=13)
    if measured:
        line(f"Mask volume: {measured['volume_ml']:.4f} mL", f"حجم القناع: {measured['volume_ml']:.4f} mL")
        line(
            f"Voxel count: {measured['voxel_count']}; 6-neighbour components: {measured['components']}",
            f"عدد الفوكسلات: {measured['voxel_count']}؛ المكونات باتصال سداسي: {measured['components']}",
        )
        line(f"Centroid RAS+ world mm: {measured['centroid_world_mm']}", code=True, size=9)
        line(f"Inclusive voxel bounds: {measured['bbox_voxel_inclusive']}", code=True, size=9)
        line(f"Measurement pipeline: {measured['pipeline_version']}", code=True, size=9)
        line("Mask SHA-256:", code=True, size=9)
        line(measured["mask_sha256"], code=True, size=8)
    else:
        line("No measured mask is selected.", "لم يُختر قناع مقاس.")
    if selected:
        provenance = selected["provenance"]
        line("Model and input provenance", "مصدر النموذج والمدخلات", size=13)
        for key in (
            "model_name",
            "model_version",
            "source_revision",
            "weights_sha256",
            "preprocessing_version",
            "postprocessing_version",
        ):
            if provenance.get(key):
                line(f"{key}: {provenance[key]}", code=True, size=8)
        for name, digest in provenance.get("input_sha256", {}).items():
            line(f"{name} SHA-256: {digest}", code=True, size=8)
    for evaluation in record["evaluations"]:
        line("Stored evaluation - geometric agreement", "تقييم محفوظ - اتفاق هندسي", size=13)
        if evaluation["provenance"]["synthetic_pipeline_check"]:
            line("Synthetic pipeline check only", "اختبار للمسار الاصطناعي فقط")
        for name in ("dice", "iou", "hd95_mm", "absolute_volume_difference_ml"):
            value = evaluation["metrics"].get(name)
            line(f"{name}: {value if value is not None else 'undefined'}", code=True, size=9)
        line(f"Snapshot: {evaluation['snapshot_id']}", code=True, size=8)
        line(f"Metric pipeline: {evaluation['metrics']['pipeline_version']}", code=True, size=8)
    line("Limitations", "حدود الاستخدام", size=13)
    line(
        "Geometric validation does not verify acquisition quality, complete de-identification, anatomical localisation, clinical validity or model calibration.",
        "التحقق الهندسي لا يثبت جودة الاكتساب أو إزالة كل بيانات التعريف أو الموضع التشريحي أو الصلاحية السريرية أو معايرة النموذج.",
    )
    line(
        "Probability values, when supplied, are not a clinical confidence score.",
        "قيم الاحتمالات، إن توفرت، ليست درجة ثقة سريرية.",
    )
    line(f"Template: {TEMPLATE_VERSION} - {record['issued_at']}", code=True, size=8)
    return bytes(pdf.output())
