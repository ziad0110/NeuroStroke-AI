"""Package exact slide renders in PowerPoint with Arabic speaker notes."""
import json
from pathlib import Path
from pptx import Presentation
from pptx.util import Inches

root = Path(__file__).resolve().parent
slides = json.loads((root / "slides.json").read_text(encoding="utf-8"))
deck = Presentation()
deck.slide_width = Inches(13.333333)
deck.slide_height = Inches(7.5)
deck.core_properties.title = "بصيرة | Basira Stroke — عرض تقدم مشروع التخرج"
deck.core_properties.subject = "جامعة الرازي — تخصص الذكاء الاصطناعي — التقدم وخطة الاستكمال والاستخدام العام"
deck.core_properties.author = "زياد الزهيري، رياض الحوصلي، طارق ثامر، عبدالرحمن الأنسي، صقر البرش"
deck.core_properties.keywords = "بصيرة, Basira Stroke, جامعة الرازي, MRI, graduation project"
deck.core_properties.comments = "الاسم مقترح؛ التنفيذ الحالي NeuroStroke AI. شرائح مصورة للحفاظ على تصميم العربية؛ النص الأصلي متاح في HTML."
for item in slides:
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    picture = slide.shapes.add_picture(str(root / "rendered" / f"slide-{item['number']:02d}.jpg"),
                                     0, 0, width=deck.slide_width, height=deck.slide_height)
    picture.name = item["title"]
    picture._element.nvPicPr.cNvPr.set("descr", item["title"])
    slide.notes_slide.notes_text_frame.text = item["title"] + "\n\n" + item["notes"]
deck.save(root / "Basira_Progress_AR.pptx")
print(json.dumps({"slides": len(slides), "powerpoint": "Basira_Progress_AR.pptx"}))
