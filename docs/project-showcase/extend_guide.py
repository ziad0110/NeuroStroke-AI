"""Append the seven proposed final interfaces to the existing visual guide."""
from pathlib import Path
import html
import json
import re

OUT = Path(__file__).resolve().parent
STEM = "NeuroStroke_Visual_Guide_AR_Updated"
IMAGE_DIR = "concepts/final-look-v2"
PAGES = [
    {
        "image": "01-dashboard.png",
        "title": "لوحة المشروع — مدخل موحّد لأدوات البحث",
        "description": "تجمع الواجهة المقترحة مداخل استكشاف الدماغ ومراجعة الآفات والتجارب والتقارير في لوحة واحدة واضحة.",
        "benefit": "الوصول السريع إلى أدوات المشروع من بطاقات مرتبة، مع هوية بصرية متناسقة تسهّل التنقل.",
        "caption": "لوحة رئيسية مقترحة للشكل النهائي للمنصة.",
    },
    {
        "image": "02-lesion-review.png",
        "title": "مراجعة الآفة — ثلاثة مقاطع في مساحة واحدة",
        "description": "يوضح التصميم عرض المقاطع المحورية والإكليلية والسهمية مع حدود منطقة الآفة ومؤشر موضع مشترك وأدوات المراجعة.",
        "benefit": "استعراض المنطقة من عدة اتجاهات، والتحكم في الشريحة والتكبير أثناء المراجعة البشرية.",
        "caption": "واجهة مقترحة لعرض حدود الآفة ومراجعتها عبر المقاطع الثلاثة.",
    },
    {
        "image": "03-upload.png",
        "title": "رفع الفحوص — رحلة إدخال منظّمة",
        "description": "يرتب التصميم خطوات إضافة الفحص والتحقق من الملفات والتحليل والمراجعة، مع بطاقات مستقلة لتسلسلات DWI وADC وFLAIR.",
        "benefit": "توضيح الملفات المرفوعة وحالتها ومتطلبات الإدخال قبل بدء التحليل في مسار مفهوم للمستخدم.",
        "caption": "واجهة رفع مقترحة تجمع الملفات وخطوات العمل في شاشة واحدة.",
    },
    {
        "image": "04-brain-explorer.png",
        "title": "الاستكشاف ثلاثي الأبعاد — الطبقات والمقاطع",
        "description": "يجمع التصميم عرضًا حجميًا للدماغ مع قطع داخلي ومقاطع مساندة، ولوحة مستقلة للتحكم في طبقات العرض وشفافيتها.",
        "benefit": "فهم العلاقة المكانية بين السطح والمقاطع والمنطقة المحددة، مع أدوات للتدوير والتقريب وإعادة ضبط المشهد.",
        "caption": "تصميم مقترح لتجربة استكشاف تفاعلية تجمع العرض الحجمي والمقاطع.",
    },
    {
        "image": "05-analysis-results.png",
        "title": "نتائج التحليل — الصورة وقناع الآفة جنبًا إلى جنب",
        "description": "تعرض الواجهة المقترحة الصورة الأصلية إلى جانب الصورة مع قناع الآفة، وتجمع ملخص القياسات وحالة المراجعة في لوحة جانبية.",
        "benefit": "تسهيل المقارنة البصرية ومتابعة حالة المراجعة، ثم الانتقال إلى فحص النتيجة أو إعداد التقرير.",
        "caption": "عرض مقترح للنتيجة؛ تُستكمل حقول القياس من مخرجات التحليل المرتبطة بالفحص.",
    },
    {
        "image": "06-model-comparison.png",
        "title": "مقارنة النماذج — عرض بصري ومقاييس موحّدة",
        "description": "يوضح التصميم مقارنة مخرجات نموذجين على المقطع نفسه، بألوان مختلفة للأقنعة وجدول يجمع Dice وIoU وHD95.",
        "benefit": "تحديد اختلاف الحدود بصريًا وربطها بمقاييس موحّدة عند توفر نتائج التقييم الفعلية.",
        "caption": "واجهة مقارنة مقترحة؛ خلايا المقاييس متروكة دون قيم رقمية.",
    },
    {
        "image": "07-reports.png",
        "title": "التقارير — معاينة واضحة وتصدير منظّم",
        "description": "يقدم التصميم معاينة للتقرير مع صور الفحص وملخص الدراسة وملاحظات المراجع، ولوحة لاختيار المحتويات قبل التصدير.",
        "benefit": "إعداد مستند مرتب قابل للمشاركة، مع التحكم في الأقسام المضمّنة وحفظ نسخة بصيغة PDF.",
        "caption": "واجهة مقترحة لإعداد التقرير ومعاينته قبل حفظه.",
    },
]

source = (OUT / "NeuroStroke_Visual_Guide_AR.html").read_text(encoding="utf-8")
original_count = len(re.findall(r'<section class="page(?: cover)?">', source))
assert original_count == 20, original_count
total = original_count + len(PAGES)
source = re.sub(r'(<span class="num">\d{2} / )20(</span>)',
                lambda match: f"{match[1]}{total:02d}{match[2]}", source)
source = source.replace(
    "جولة بصرية في صفحات المنصة، توضّح وظيفة كل صفحة والميزة التي تقدمها للمستخدم، مع لقطات مباشرة من واجهات المشروع.",
    "جولة بصرية في صفحات المنصة وواجهاتها المقترحة للشكل النهائي، توضّح وظيفة كل قسم والميزة التي يقدمها للمستخدم.",
)
source = source.replace(
    "صور الدماغ من مستكشف الدماغ ومرجع ICBM152:",
    "لقطات مستكشف الدماغ تستخدم مرجع ICBM152:",
)
# Keep the proven 1280 × 905 layout at A4 landscape print size.
source = source.replace("</head>", "<style>@media print{.page{width:1280px;height:905px;zoom:0.8769}}</style></head>")
sections = []
for index, item in enumerate(PAGES, original_count + 1):
    image_path = f"{IMAGE_DIR}/{item['image']}"
    assert (OUT / image_path).is_file(), image_path
    page = {key: html.escape(value, quote=True) for key, value in item.items()}
    sections.append(f'''<section class="page"><header class="top"><span>الشكل النهائي المقترح</span><span class="brand">NEUROSTROKE AI / INTERFACE DESIGN</span></header>
    <h1>{page['title']}</h1><div class="photo-frame"><img src="{image_path}" alt="{page['title']}"></div>
    <p class="caption">{page['caption']}</p><div class="details"><article class="info"><h2>وصف الصفحة</h2><p>{page['description']}</p></article><article class="info feature"><h2>الميزة</h2><p>{page['benefit']}</p></article></div>
    <footer class="footer"><span>جامعة الرازي · الذكاء الاصطناعي · دليل واجهات المشروع</span><span class="num">{index:02d} / {total:02d}</span></footer></section>''')
source = source.replace("</body>", "".join(sections) + "</body>")
(OUT / f"{STEM}.html").write_text(source, encoding="utf-8")
(OUT / "updated-guide-pages.json").write_text(json.dumps(PAGES, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"pages": total, "added_interfaces": len(PAGES), "document": f"{STEM}.html"}))
