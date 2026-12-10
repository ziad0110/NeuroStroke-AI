"""Create a product-only visual guide. Brain images come exclusively from /anatomy."""
from pathlib import Path
import html
import json
import shutil

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
ASSETS = OUT / "assets"
for filename in ["NotoSansArabic.ttf", "NotoSans.ttf", "notosansarabic-OFL.txt", "notosans-OFL.txt"]:
    shutil.copy2(ROOT / "services/api/resources/fonts" / filename, ASSETS / filename)

PAGES = [
    {
        "image": "guide", "group": "التعريف والاستخدام", "title": "ابدأ هنا — دليل استخدام المنصة",
        "description": "تعرّف الصفحة المستخدم بأقسام المنصة ومصطلحاتها، وتربط كل أداة بوظيفتها وطريقة الوصول إليها.",
        "benefit": "البحث عن الميزات، وقراءة شرح مبسط، والتنقل بين العرض المبسط والمتقدم من مكان واحد.",
        "caption": "صفحة البداية الموجّهة، ودليل الميزات والمصطلحات.",
    },
    {
        "image": "studies", "group": "إدارة الصور", "title": "الفحوص — مكتبة صور البحث",
        "description": "تنظم الصفحة سجلات الفحوص وتسلسلات التصوير المرتبطة بها، مع البحث والوصول إلى تفاصيل كل فحص.",
        "benefit": "العثور على الفحص المطلوب ومراجعة تسلسلاته وحالته قبل الانتقال إلى أدوات العرض.",
        "caption": "واجهة مكتبة الفحوص مع أمثلة توضيحية في قائمة السجلات.",
    },
    {
        "image": "new-study", "group": "إدارة الصور", "title": "تحليل جديد — إضافة فحص وتسلسلاته",
        "description": "تجمع الصفحة بيانات الفحص ورمز المشارك وملفات DWI وADC وFLAIR ضمن نموذج إدخال واحد.",
        "benefit": "رفع ملفات NIfTI وربطها بالفحص، مع عرض شروط الملفات والتحقق منها وإيضاح أخطاء الإدخال.",
        "caption": "نموذج تسجيل الفحص واختيار ملفات التسلسلات المدعومة.",
    },
    {
        "image": "anatomy-whole", "group": "مستكشف الدماغ · MRI", "title": "الدماغ كاملًا — العرض ثلاثي الأبعاد",
        "description": "يعرض المستكشف حجم MRI المرجعي ICBM152 ثلاثي الأبعاد، مع إمكانية تدويره واستعراضه من زوايا مختلفة.",
        "benefit": "فهم الشكل العام والبنية السطحية من خلال السحب للتدوير والتحكم بالتقريب وإعادة ضبط المشهد.",
        "caption": "مرجع تشريحي مشتق من MRI بشرية — ICBM152، McGill / MNI.",
    },
    {
        "image": "anatomy-multiplanar", "group": "مستكشف الدماغ · MRI", "title": "متعدد المحاور — ثلاثة مقاطع مترابطة",
        "description": "تجمع الصفحة المشاهد المحورية والإكليلية والسهمية للمرجع نفسه، مع مؤشر يربط موضع الاستكشاف بينها.",
        "benefit": "رؤية الموضع المختار من ثلاث زوايا في الوقت نفسه، وفهم العلاقة المكانية بين المقاطع.",
        "caption": "المقاطع الثلاثة مستخرجة من حجم MRI البشري المرجعي نفسه.",
    },
    {
        "image": "anatomy-cutaway", "group": "مستكشف الدماغ · MRI", "title": "اكشف داخل الدماغ — القطع الحجمي",
        "description": "يكشف هذا الوضع البنية الداخلية بإخفاء جزء من الحجم ثلاثي الأبعاد، مع تغيير اتجاه القطع وعمقه.",
        "benefit": "الانتقال بصريًا من السطح إلى الداخل، ومشاهدة تأثير موضع القطع مباشرة على العرض.",
        "caption": "قطع داخلي لحجم ICBM152 المرجعي مع أدوات التحكم بالاتجاه والعمق.",
    },
    {
        "image": "anatomy-axial", "group": "مستكشف الدماغ · MRI", "title": "العرض المحوري — التنقل عبر الشرائح",
        "description": "يفتح هذا الوضع مقطعًا محوريًا داخل حجم MRI، ويتيح تغيير موضع الشريحة وتحريك مؤشر الاستكشاف.",
        "benefit": "استعراض الشرائح بالتتابع وملاحظة تغير البنية والمحيط عند الانتقال بين مواضع الحجم.",
        "caption": "مقطع محوري من المرجع البشري مع شريط موضع الشريحة وأدوات التقريب.",
    },
    {
        "image": "anatomy-sagittal", "group": "مستكشف الدماغ · MRI", "title": "العرض السهمي — استكشاف البنية الجانبية",
        "description": "يقدم هذا الوضع مقاطع سهمية من حجم MRI المرجعي، ويتيح التحرك بينها باستخدام شريط موضع الشريحة.",
        "benefit": "فحص الامتداد الجانبي والعلاقات المكانية للبنى داخل الحجم، مع قراءة موضع المؤشر.",
        "caption": "مقطع سهمي من ICBM152 مع معلومات المرجع والإحداثيات.",
    },
    {
        "image": "anatomy-coronal", "group": "مستكشف الدماغ · MRI", "title": "العرض الإكليلي — استعراض المقاطع الأمامية",
        "description": "يعرض هذا الوضع المقاطع الإكليلية للمرجع، مع التحكم في موضع القطع والتقريب داخل الصورة.",
        "benefit": "مقارنة شكل البنى على جانبي المقطع وفهم موقعها ضمن الحجم ثلاثي الأبعاد.",
        "caption": "مقطع إكليلي مستخرج من حجم MRI البشري المرجعي.",
    },
    {
        "image": "anatomy-detail", "group": "مستكشف الدماغ · MRI", "title": "التقريب والتحكم في تفاصيل العرض",
        "description": "تجمع أدوات المستكشف بين تكبير العرض وتغيير عمق القطع واتجاهه، مع زر للعودة إلى المشهد الأساسي.",
        "benefit": "التركيز على التفاصيل بصريًا وضبط المشهد بسرعة، مع الحفاظ على مصدر الصورة ودقتها الأصلية.",
        "caption": "تقريب للقطع الداخلي من مرجع MRI؛ التقريب يغيّر العرض ولا يضيف دقة للمصدر.",
    },
    {
        "image": "datasets", "group": "تنظيم البحث", "title": "مجموعات البيانات — تنظيم الحالات وتثبيت النسخ",
        "description": "تربط الصفحة الفحوص بمصدر بيانات وتسلسلات مطلوبة، وتعرض الحالات وتقسيماتها والنسخ الثابتة للمجموعة.",
        "benefit": "حفظ قائمة حالات وتقسيمات محددة يمكن الرجوع إليها عند مقارنة التجارب وإعادة تنفيذها.",
        "caption": "تفاصيل مجموعة بيانات توضيحية وقائمة الحالات واللقطات الثابتة.",
    },
    {
        "image": "models", "group": "تنظيم البحث", "title": "النماذج — سجل الإصدارات ومتطلبات التشغيل",
        "description": "تجمع الصفحة تعريفات النماذج وإصداراتها والتسلسلات المطلوبة، وتتيح الوصول إلى بيانات كل إصدار.",
        "benefit": "تمييز إصدارات النماذج وربط النتائج بمصدر واضح، ومراجعة متطلبات المدخلات والأوزان.",
        "caption": "سجل النماذج والإصدارات كما يظهر في واجهة المنصة.",
    },
    {
        "image": "annotations", "group": "المراجعة البشرية", "title": "المراجعات — تنظيم مهام تحديد الأقنعة",
        "description": "تنظم الصفحة مهام مراجعة الأقنعة، وتعرض حالاتها وإصداراتها وتتيح فتح المهمة المرتبطة بالفحص.",
        "benefit": "متابعة أعمال الرسم والمراجعة وحفظ النسخ بدل الاعتماد على ملف واحد يتغير دون سجل.",
        "caption": "قائمة مهام المراجعة وخيارات إنشاء مهمة مرتبطة بفحص.",
    },
    {
        "image": "comparisons", "group": "المقارنة والتقييم", "title": "المقارنات — الاتفاق بين قناعين",
        "description": "تتيح الصفحة اختيار فحص وقناعين على الشبكة المكانية نفسها لحساب مقاييس الاتفاق وحفظ المقارنة.",
        "benefit": "تحديد الاختلافات الكمية بين الأقنعة عبر Dice وIoU ومسافات الحدود وفروق الحجم.",
        "caption": "واجهة إعداد مقارنة الأقنعة واختيار المدخلات المرتبطة بالفحص.",
    },
    {
        "image": "evaluations", "group": "المقارنة والتقييم", "title": "التقييم — مقارنة التنبؤ بمرجع معتمد",
        "description": "تربط الصفحة التنبؤ بمرجع تمت مراجعته ونسخة بيانات محددة، مع تحديد غرض التقييم.",
        "benefit": "تنظيم حساب المقاييس وتوثيق مصدر المدخلات والمرجع والتقسيم المستخدم في التقييم.",
        "caption": "نموذج إعداد التقييم واختيار التنبؤ والمرجع ونسخة البيانات.",
    },
    {
        "image": "experiments", "group": "المقارنة والتقييم", "title": "التجارب — جمع نتائج الحالات ومقارنة الإصدارات",
        "description": "تنظم الصفحة التجربة وهدفها ونسخة بياناتها، وتعرض تشغيلاتها وملخصات المقاييس المرتبطة بها.",
        "benefit": "جمع نتائج عدة حالات في سجل واحد، ومقارنة إعدادات أو إصدارات النموذج بطريقة منظمة.",
        "caption": "واجهة تجربة ببيانات توضيحية؛ الأرقام في اللقطة أمثلة لعرض السجلات.",
    },
    {
        "image": "challenge", "group": "أدوات البحث", "title": "مختبر التحدي — إعداد تغيرات مضبوطة للصورة",
        "description": "تتيح الصفحة اختيار صورة ومعلمات لتجارب مثل التشويش والحركة وتغير الشدة أو الدقة.",
        "benefit": "حفظ إعدادات التغيير ومقارنة خصائص الصورة، بما يساعد على تنظيم تجارب معالجة قابلة للتكرار.",
        "caption": "واجهة اختيار الفحص وإعداد معلمات تجربة تغيير الصورة.",
    },
    {
        "image": "reports", "group": "التوثيق", "title": "التقارير — عرض السجلات وتصدير النتائج",
        "description": "تجمع الصفحة التقارير المرتبطة بالفحوص، وتعرض لغة التقرير وتاريخه وتتيح الوصول إلى نسخه المحفوظة.",
        "benefit": "تصدير تقرير PDF موثق يجمع المعلومات والقياسات المتاحة ومصادرها في ملف قابل للمشاركة.",
        "caption": "واجهة التقارير المحفوظة وخيارات فتح التقرير وتنزيله.",
    },
    {
        "image": "settings", "group": "تخصيص التجربة", "title": "الإعدادات — اللغة والمظهر والحساب",
        "description": "تتيح الصفحة ضبط لغة الواجهة ومظهرها، وتعرض معلومات الحساب والمشاريع المتاحة له.",
        "benefit": "اختيار العربية أو الإنجليزية، والتبديل بين المظهر الفاتح والداكن، وإدارة تفضيلات الحساب.",
        "caption": "إعدادات اللغة والمظهر والحساب داخل المنصة.",
    },
]

CSS = r'''
@font-face{font-family:Arabic;src:url('assets/NotoSansArabic.ttf')}@font-face{font-family:Latin;src:url('assets/NotoSans.ttf')}
*{box-sizing:border-box}html,body{margin:0;padding:0}body{background:#dfe6e2;font-family:Arabic,Latin,sans-serif;color:#1b3543;-webkit-print-color-adjust:exact;print-color-adjust:exact}.page{width:1280px;height:905px;background:#fafbf8;margin:20px auto;padding:27px 47px 48px;position:relative;overflow:hidden;break-after:page}.page::before{content:'';position:absolute;top:0;left:0;right:0;height:5px;background:#07817a}.top{display:flex;justify-content:space-between;align-items:center;font-size:12px;color:#087d77;line-height:1.7;margin-bottom:6px}.brand{font-family:Latin;font-weight:600;direction:ltr;font-size:12px;letter-spacing:.7px}h1{font-size:31px;line-height:1.65;margin:0 0 10px;font-weight:700;color:#173442}.photo-frame{height:605px;position:relative;border:1px solid #d7e4de;background:#eff4f2;border-radius:11px;overflow:hidden;display:flex;justify-content:center;align-items:center}.photo-frame img{display:block;width:100%;height:100%;object-fit:contain}.caption{font-size:11px;color:#5d757e;line-height:1.8;margin:6px 1px 9px}.details{display:grid;grid-template-columns:1fr 1fr;gap:14px}.info{border-radius:9px;border:1px solid #d7e4de;background:white;padding:10px 15px}.info.feature{background:#e4f2ed;border-color:#cfe5db}.info h2{font-size:15px;line-height:1.5;color:#087d77;margin:0 0 3px}.info p{font-size:15px;line-height:1.8;margin:0;color:#365363}.footer{position:absolute;left:47px;right:47px;bottom:14px;border-top:1px solid #d9e3dd;padding-top:7px;display:flex;justify-content:space-between;font-size:10px;color:#6a7f86;line-height:1.7}.num{font-family:Latin;direction:ltr;unicode-bidi:isolate}.cover{padding-top:32px;background:#f3f7f4}.cover .top{padding-bottom:14px;border-bottom:1px solid #ccded5}.cover-title{font:600 50px/1.35 Latin;direction:ltr;text-align:right;color:#173442;margin:25px 0 5px}.cover-subtitle{font-size:31px;line-height:1.65;margin:0 0 23px;color:#087d77}.cover-grid{display:grid;grid-template-columns:1.9fr 1fr;gap:24px;align-items:start}.cover-shot{background:#fff;border:1px solid #d1e0d7;border-radius:14px;padding:12px;box-shadow:0 8px 22px #17344209}.cover-shot img{width:100%;height:auto;display:block;border-radius:7px}.cover-shot p{font-size:12px;line-height:1.9;margin:9px 3px 0;color:#5b757c}.identity{background:#fff;border:1px solid #d1e0d7;border-radius:14px;padding:22px 24px;min-height:414px}.identity h2{font-size:18px;color:#087d77;margin:0 0 12px}.identity p{font-size:17px;line-height:2.1;margin:0}.identity .supervisor{border-top:1px solid #dce6df;padding-top:14px;margin-top:14px}.cover-intro{border-right:4px solid #07817a;background:#e0eee7;padding:17px 22px;border-radius:9px;margin-top:26px;font-size:18px;line-height:1.9;color:#294d59}.cover-source{font-size:12px;color:#5c757d;line-height:1.9;margin-top:15px}.page:last-child{break-after:auto}@page{size:A4 landscape;margin:0}@media print{html,body{background:white}.page{width:297mm;height:210mm;margin:0}}
'''
sections = []
sections.append('''<section class="page cover"><header class="top"><span>جامعة الرازي · تخصص الذكاء الاصطناعي</span><span class="brand">NEUROSTROKE AI / VISUAL GUIDE</span></header>
<div class="cover-title">NeuroStroke AI</div><h1 class="cover-subtitle">دليل مصوّر لواجهات المشروع وميزاتها</h1>
<div class="cover-grid"><div class="cover-shot"><img src="assets/anatomy-multiplanar.jpg" alt="مستكشف الدماغ في وضع المقاطع الثلاثة"><p>مستكشف الدماغ: عرض متعدد المحاور لمرجع MRI بشري.</p></div>
<div class="identity"><h2>إعداد فريق المشروع</h2><p>زياد الزهيري<br>رياض الحوصلي<br>طارق ثامر<br>عبدالرحمن الأنسي<br>صقر البرش</p><div class="supervisor"><h2>إشراف</h2><p>الدكتور ابراهيم سنان</p></div></div></div>
<div class="cover-intro">جولة بصرية في صفحات المنصة، توضّح وظيفة كل صفحة والميزة التي تقدمها للمستخدم، مع لقطات مباشرة من واجهات المشروع.</div>
<p class="cover-source">صور الدماغ من مستكشف الدماغ ومرجع ICBM152: ‏Fonov et al. (2009, 2011)، McGill / MNI؛ متوسط تشريحي مشتق من MRI بشرية، وليس فحصًا فرديًا لمريض.</p>
<footer class="footer"><span>NeuroStroke AI · استوديو الأدلة البحثية</span><span class="num">01 / 20</span></footer></section>''')

for index, page in enumerate(PAGES, 2):
    assert (ASSETS / (page["image"] + ".jpg")).is_file(), page["image"]
    sections.append(f'''<section class="page"><header class="top"><span>{page['group']}</span><span class="brand">NEUROSTROKE AI / INTERFACE GUIDE</span></header>
    <h1>{page['title']}</h1><div class="photo-frame"><img src="assets/{page['image']}.jpg" alt="{html.escape(page['title'], quote=True)}"></div>
    <p class="caption">{page['caption']}</p><div class="details"><article class="info"><h2>وصف الصفحة</h2><p>{page['description']}</p></article><article class="info feature"><h2>الميزة</h2><p>{page['benefit']}</p></article></div>
    <footer class="footer"><span>جامعة الرازي · الذكاء الاصطناعي · دليل واجهات المشروع</span><span class="num">{index:02d} / {len(PAGES)+1:02d}</span></footer></section>''')

(OUT / "NeuroStroke_Visual_Guide_AR.html").write_text('<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>NeuroStroke AI — دليل مصور لواجهات المشروع</title><style>' + CSS + '</style></head><body>' + ''.join(sections) + '</body></html>', encoding="utf-8")
(OUT / "guide-pages.json").write_text(json.dumps(PAGES, ensure_ascii=False, indent=2) + '\n', encoding="utf-8")
print(json.dumps({"pages":len(PAGES)+1,"brain_images_from":"/anatomy MRI only","document":"NeuroStroke_Visual_Guide_AR.html"}))
