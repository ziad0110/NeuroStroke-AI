"""Build an offline Arabic presentation and public-use brief from reviewed evidence."""

from __future__ import annotations

import html
import json
import shutil
import sqlite3
from pathlib import Path

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
ASSETS = OUT / "assets"
ASSETS.mkdir(exist_ok=True)

for source, target in [
    (ROOT / "services/api/resources/fonts/NotoSansArabic.ttf", "NotoSansArabic.ttf"),
    (ROOT / "services/api/resources/fonts/NotoSans.ttf", "NotoSans.ttf"),
    (ROOT / "services/api/resources/fonts/notosans-OFL.txt", "notosans-OFL.txt"),
    (ROOT / "services/api/resources/fonts/notosansarabic-OFL.txt", "notosansarabic-OFL.txt"),
    (ROOT / "docs/screenshots/mask-comparison.png", "mask-comparison.png"),
    (ROOT / "docs/screenshots/report-ar.png", "report-ar.png"),
    (ROOT / "docs/screenshots/guide-ar-desktop-fold.png", "guide-ar-desktop.png"),
    (ROOT / "docs/screenshots/workspace-learning-ar-mobile.png", "workspace-mobile.png"),
]:
    shutil.copy2(source, ASSETS / target)

evidence = {
    "review_date": "2026-10-26",
    "meeting_date": "2026-10-27",
    "timezone": "Asia/Aden",
    "api_tests": {"passed": 34, "seconds": 61.45, "backend": "isolated SQLite", "warnings": 1},
    "checks_passed": ["TypeScript", "ESLint", "Ruff"],
    "checks_not_rerun": ["production build", "full browser E2E", "Docker full stack"],
    "screenshot_origin": "Existing repository screenshots; synthetic phantom; not model accuracy evidence",
    "public_features": "Proposal only; no website was published or changed for this presentation",
    "proposed_name": "بصيرة | Basira Stroke",
    "current_implementation_name": "NeuroStroke AI",
    "university": "جامعة الرازي",
    "specialization": "ذكاء اصطناعي",
    "supervisor": "الدكتور ابراهيم سنان",
    "team": ["زياد الزهيري", "رياض الحوصلي", "طارق ثامر", "عبدالرحمن الأنسي", "صقر البرش"],
}
with sqlite3.connect((ROOT / "data/local.db").as_uri() + "?mode=ro", uri=True) as database:
    evidence["models_by_adapter"] = dict(database.execute("SELECT adapter,COUNT(*) FROM model_versions GROUP BY adapter"))
    evidence["predictions_by_source"] = dict(database.execute("SELECT source,COUNT(*) FROM predictions GROUP BY source"))
    evidence["evaluation_records"] = database.execute("SELECT COUNT(*) FROM evaluations").fetchone()[0]
    runs = database.execute("SELECT provenance FROM experiment_runs").fetchall()
    adapters = {}
    for (value,) in runs:
        adapter = json.loads(value).get("model_adapter", "unknown")
        adapters[adapter] = adapters.get(adapter, 0) + 1
    evidence["experiment_runs_by_adapter"] = adapters
dataset_dir = ROOT / "data/datasets/isles-2022"
evidence["dataset"] = json.loads((dataset_dir / "dataset-summary.json").read_text(encoding="utf-8"))
manifest = json.loads((dataset_dir / "archive-manifest.json").read_text(encoding="utf-8"))
evidence["dataset"]["files_over_default_96_mib_limit"] = sum(
    entry["path"].endswith(".nii") and entry["bytes"] > 96 * 1024**2 for entry in manifest
)
evidence["dataset"]["archive_extracted"] = False
(OUT / "evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def esc(value):
    return html.escape(str(value), quote=True)


def card(title, text, number="", cls=""):
    return f'<article class="card {cls}">{f"<div class=number>{number}</div>" if number else ""}<h3>{title}</h3><p>{text}</p></article>'


def tag(text, kind="teal"):
    return f'<span class="tag {kind}">{text}</span>'


def metric(value, label, detail=""):
    return f'<div class="metric"><strong dir="ltr">{value}</strong><h3>{label}</h3><p>{detail}</p></div>'


def shot():
    return '<div class="mri-window"><img src="assets/mask-comparison.png" alt="لقطة مسجلة من عارض المشروع على عينة اصطناعية"></div>'


SLIDES = []


def slide(title, subtitle, body, *, section="تقدم المشروع", kind="منجز ومراجع", theme="", notes=""):
    SLIDES.append({"title": title, "subtitle": subtitle, "body": body, "section": section,
                   "kind": kind, "theme": theme, "notes": notes})


slide(
    "Basira Stroke | بصيرة",
    "منصة بحثية لعرض آفات السكتة الدماغية ومراجعتها وتقييمها",
    f'''<div class="cover-grid"><div><div class="cover-label">جامعة الرازي · تخصص الذكاء الاصطناعي</div>
    <h1>بصيرة<br><em>الصورة، التحديد، والدليل</em></h1>
    <p class="cover-copy">منصة بحثية لتجزئة آفات السكتة الدماغية<br>من صور الرنين المغناطيسي ومراجعتها وتقييمها</p>
    <div class="cover-team">إعداد: زياد الزهيري · رياض الحوصلي · طارق ثامر<br>عبدالرحمن الأنسي · صقر البرش<br><b>إشراف: الدكتور ابراهيم سنان</b></div>
    <div class="cover-date">27 أكتوبر 2026 <span>اجتماع المتابعة · 09:00 صباحًا · توقيت عدن</span></div></div>
    <div class="cover-proof">{shot()}<div class="image-caption">لقطة فعلية من المشروع — عينة اصطناعية لاختبار العرض</div>
    <div class="proof-row"><span>المنصة</span><b>أساس برمجي منفّذ</b></div><div class="proof-row"><span>المرحلة التالية</span><b>النموذج والتقييم العلمي</b></div></div></div>''',
    theme="cover", kind="بصيرة — اسم مقترح", notes="جامعة الرازي؛ تخصص الذكاء الاصطناعي. الفريق: زياد الزهيري، رياض الحوصلي، طارق ثامر، عبدالرحمن الأنسي، صقر البرش. المشرف: الدكتور ابراهيم سنان. بصيرة | Basira Stroke اسم مقترح؛ التنفيذ الحالي يحمل اسم NeuroStroke AI. ابدأوا بتعريف موجز: نبني منصة بحثية لتجزئة الآفات ومراجعتها وتقييمها. لدينا وظائف برمجية منفذة، والمرحلة المقبلة ربط النموذج وإثبات أدائه. لا نقدّم أرقام دقة غير مقاسة."
)

slide(
    "تقدم واضح، وخطوة علمية محددة",
    "المراجعة المحلية بتاريخ 26 أكتوبر 2026 تفصل الإنجاز البرمجي عن أداء النموذج.",
    '<div class="metrics four">' + metric("34", "اختبار خلفية ناجح", "اختبارات معزولة على SQLite")
    + metric("250", "حالة في بيانات ISLES", "المجموعة محمّلة بصيغة ZIP")
    + metric("1,000", "ملف تصوير NIfTI", "تشمل الصور والأقنعة المرجعية")
    + metric("12", "أسبوعًا في الخطة", "جدول مقترح حتى العرض النهائي") + '</div>'
    + '<div class="status-band"><b>ما تحقق:</b> وظائف المنصة ومسار الاختبار. <b>ما سنثبته:</b> أداء نموذج فعلي على بيانات مستقلة.</div>'
    + '<div class="two compact">' + card("إنجاز قابل للاستعراض", "عارض صور، مراجعة أقنعة، قياسات، إدارة بيانات وتجارب، وتقارير.")
    + card("حدود التقرير الحالي", "النماذج المحلية المسجلة Mock وFixture؛ لا توجد نتائج من نموذج مدرّب في النسخة المفحوصة.", cls="warm") + '</div>',
    notes="أشيروا إلى أن 34 هو عدد اختبارات برمجية ناجحة، وليس نسبة دقة. و12 أسبوعًا خطة مقترحة وليس عملًا منجزًا. بيانات ISLES محمّلة ولم يثبت بعد تشغيل نموذج فعلي عليها. الوقت المقترح لهذه الشريحة 40 ثانية."
)

slide(
    "سؤال المشروع: كيف نراجع النتيجة ونثق بمصدرها؟",
    "نربط الصورة والقناع والقياس والتقييم ضمن سير عمل بحثي موثّق.",
    '<div class="workflow">' + ''.join(
        f'<div class="flow-step"><span>{i:02d}</span><h3>{title}</h3><p>{text}</p></div>'
        for i, (title, text) in enumerate([
            ("بيانات", "صور MRI ومصدر معلوم"), ("نموذج", "تجزئة بإصدار محدد"),
            ("مراجعة", "عرض القناع وتصحيحه"), ("تقييم", "مرجع مستقل ومقاييس"),
            ("تقرير", "نتيجة ومصدر وحدود"),
        ], 1)
    ) + '</div><div class="two">'
    + card("المستخدم البحثي", "يراجع الصور والنتائج ويقارن التجارب. يجب أن يستطيع تتبع نسخة النموذج ومصدر كل قناع.")
    + card("المستخدم العام", "يتعرف إلى الفكرة ويجرّب مثالًا تعليميًا مبسطًا. هذا مسار استخدام مقترح للمرحلة القادمة.", cls="warm")
    + '</div><p class="bottom-note">النطاق المقترح للتخرج: تجزئة الآفات ومراجعتها وتقييمها؛ الاستخدام السريري يحتاج تحققًا منفصلًا.</p>',
    section="هدف المشروع", kind="النطاق المستهدف",
    notes="اشرحوا المشكلة العملية بدل تعداد أسماء الأدوات. يفيد المشروع في جمع العرض والمراجعة والتقييم وتوثيق المصدر. خطوة النموذج في الرسم هدف مطلوب استكماله؛ وجود عقد التكامل لا يعني وجود نموذج مدرّب يعمل حاليًا."
)

slide(
    "ما يمكن استعراضه الآن",
    "وظائف مطبقة، ولقطات مسجلة من المشروع نفسه.",
    f'<div class="demo-grid"><div class="demo-shot">{shot()}<p class="image-caption">مقارنة أقنعة على عينة هندسية اصطناعية — ليست نتيجة نموذج مدرّب</p></div>'
    '<div class="feature-list">'
    + card("01 · استكشاف الصورة", "مقاطع ومحاور متعددة، تكبير، وإظهار القناع والتحكم بشفافيته.")
    + card("02 · مراجعة وتوثيق", "تحرير القناع وحفظ نسخه، وسير مراجعة وصلاحيات مستخدمين.")
    + card("03 · قياسات وتقارير", "حجم القناع وخصائصه الهندسية، وتصدير تقرير بحثي بالعربية أو الإنجليزية.")
    + '</div></div>',
    notes="العرض المباشر المقترح ثلاث دقائق: فتح العينة، التنقل بين المقاطع، تبديل القناع، إظهار قياس، ثم نسخة قناع أو تقرير محفوظ. تدربوا على المسار مسبقًا. الصورة من سجل المشروع وليست إثباتًا لتشغيل حالي أو دقة سريرية. توجد لقطات قديمة تُظهر وصف بعض الوحدات بأنها مخططة، لذلك اخترنا لقطة تركز على العارض نفسه."
)

slide(
    "الأساس الهندسي والتحقق البرمجي",
    "المكدس المحلي واضح، وإعداد الإنتاج يحتاج اختبار تشغيل مستقل.",
    '<div class="architecture">' + ''.join(
        f'<div class="arch-node"><small>{a}</small><h3>{b}</h3><p>{c}</p></div>' for a, b, c in [
            ("WEB", "واجهة تفاعلية", "Next.js · TypeScript · NiiVue"),
            ("API", "خدمات وصلاحيات", "FastAPI · رفع وتحقيق الملفات"),
            ("DATA", "بيانات خاصة", "SQLite + تخزين محلي"),
            ("JOBS", "مهام معالجة", "Thread محلي · عقد HTTP للنموذج"),
        ]) + '</div><div class="checks">'
    + metric("34 / 34", "Pytest", "تحذير تقادم واحد، دون فشل")
    + metric("PASS", "TypeScript", "فحص الأنواع") + metric("PASS", "ESLint", "فحص الواجهة")
    + metric("PASS", "Ruff", "فحص Python") + '</div>'
    + '<div class="status-band pale">إعداد PostgreSQL / MinIO / Redis / Celery موجود؛ لم يُشغَّل المكدس الكامل ضمن هذا الفحص.</div>',
    notes="هذه نتائج فحص 26 أكتوبر: 34 اختبارًا في 61.45 ثانية. اختبارات Python تستخدم قاعدة وملفات مؤقتة معزولة. نجحت TypeScript وESLint وRuff. لا ندعي إعادة بناء الإنتاج أو إعادة اختبارات المتصفح الكاملة أو تشغيل Docker في هذه المراجعة."
)

slide(
    "البيانات متاحة؛ تجربة النموذج ما زالت أمامنا",
    "ISLES 2022 محمّلة ومتحقق من سلامة أرشيفها، وتجهيز الاستيراد هو الخطوة التالية.",
    '<div class="metrics four small-metrics">' + metric("250", "حالة", "مجموعة التدريب العامة")
    + metric("1,000", "ملف NIfTI", "تتضمن 250 قناعًا مرجعيًا")
    + metric("1.7 GB", "حجم ZIP", "27.7 GB بعد فك الضغط")
    + metric("150", "ملفًا كبيرًا", "تتجاوز الحدود الافتراضية الحالية") + '</div><div class="two compact">'
    + card("تجهيز مطلوب", "إعداد استيراد يراعي الحجم والمحاذاة، وتوثيق خطوات المعالجة، ثم تقسيم البيانات حسب المشارك.")
    + card("حالة النموذج محليًا", "المسجل حاليًا Mock وFixture. التجارب الـ12 المحفوظة اصطناعية؛ لا تمثل تقييمًا لنموذج مدرّب.", cls="warm")
    + '</div><p class="bottom-note">الصور والأقنعة ثلاثية الأبعاد. الأرشيف غير مفكوك. حدود التطبيق الافتراضية: 96 MiB بعد الفك و16 مليون فوكسل.</p>',
    notes="أوضحوا أن التنزيل إنجاز تمهيدي وليس تجربة علمية. الفحص قرأ رؤوس ملفات NIfTI الألف: جميعها 3D، و150 منها تتجاوز حدود الحجم والفوكسلات الافتراضية. يلزم تصميم معالجة مناسب بدل رفع الحدود عشوائيًا. المجموعة العامة ذات 250 حالة هي جزء التدريب من مصدر ISLES؛ أي مجموعة اختبار داخلية يجب تسميتها تقسيمًا محليًا، لا الاختبار الرسمي المخفي."
)

slide(
    "أربع حزم عمل لاستكمال الجزء العلمي",
    "الأولوية لنتيجة فعلية قابلة لإعادة التنفيذ، مع مراجعة منهجية أدوات التقييم.",
    '<div class="two tasks">'
    + card("تجهيز البيانات", "استيراد حالات فعلية، تحقق الجودة والهندسة، وتقسيم تدريب وتحقق واختبار حسب المشارك.", "01")
    + card("النموذج وخدمة الاستدلال", "اختيار نموذج مرجعي، تشغيله، وتوثيق الأوزان وخطوات التجهيز وربطه بعقد المنصة.", "02")
    + card("تقييم مستقل", "توحيد ضوابط التقييم الفردي والجماعي؛ تثبيت المدخلات والمرجع ومنع المرجع المشتق من التنبؤ نفسه.", "03")
    + card("صدق الأدوات العلمية", "تمييز محاكاة عدم اليقين عن أخذ عينات فعلية من النموذج. مراجعة تسميات TrustMap وPenumbra قبل اعتمادها.", "04", "warm")
    + '</div>', kind="عمل متبقٍ",
    notes="الكود الحالي لمسار MC Dropout يولد اضطرابات احتمالية حول القناع بدل إعادة استدلال النموذج مع Dropout. يجب تسميته محاكاة أو استبداله بالتنفيذ الفعلي قبل أي استنتاج علمي. مسار التجارب الجماعية يحتاج شروط بصمات المدخلات واستقلال المرجع الموجودة في /evaluations. هذه بنود استكمال علمي، ونجاح اختبارات البرمجيات وحده لا يحسمها."
)

slide(
    "نطاق أصغر، ومساهمة أوضح",
    "مقترح لاعتماده مع المشرف خلال الفترة المتبقية.",
    '<div class="scope-grid"><div class="scope keep"><div class="scope-label">الأساس الذي نكمله</div><h3>مسار واحد متكامل</h3>'
    '<ul><li>عرض MRI والقناع والقياسات.</li><li>نموذج تجزئة فعلي محدد الإصدار.</li><li>مراجعة القناع وتوثيق تعديلاته.</li><li>تقييم مستقل وتقرير نتائج.</li></ul></div>'
    '<div class="scope defer"><div class="scope-label">امتدادات تؤجل عند الحاجة</div><h3>تُحفظ في خارطة التطوير</h3>'
    '<ul><li>المتابعة الزمنية دون بيانات متابعة مناسبة.</li><li>اعتماد الثقة والأنسجة القابلة للإنقاذ دون تحقق.</li><li>المزايا التجميلية والتخصيصات الإضافية.</li><li>فتح رفع الصور الطبية للعامة.</li></ul></div></div>'
    '<div class="status-band">تُحفظ الأعمال في المستودع؛ قرار تقليل النطاق لا يستلزم حذف الكود المنفّذ.</div>',
    section="خطة الاستكمال", kind="نطاق مقترح",
    notes="اطلبوا من المشرف اعتماد مساهمة واضحة: تنفيذ المنصة، وتشغيل نموذج مرجعي، ومقارنة تحسين محدد إذا كان مطلوبًا في تخصصكم. حافظوا على وظائف المراجعة والتقييم. المجسم التشريحي العام يظل مرجعًا تعليميًا ثانويًا، وليس إعادة بناء لدماغ المريض."
)

slide(
    "خطة مقترحة للأشهر الثلاثة",
    "كل مرحلة تنتهي بمخرج يمكن عرضه وقياس اكتماله.",
    '<div class="roadmap">' + ''.join(
        f'<article class="milestone"><div class="week">{w}</div><h3>{title}</h3><p>{text}</p><div class="deliverable">{output}</div></article>'
        for w, title, text, output in [
            ("01–02", "البيانات والنطاق", "تجهيز الاستيراد، حصر الموارد، وتثبيت التقسيم والمنهج.", "مخرج: بيانات وفهرس وتقسيم ثابت"),
            ("03–05", "النموذج المرجعي", "تشغيل النموذج وربطه بالمنصة مع توثيق نسخته وتجهيزه.", "مخرج: تنبؤات فعلية محفوظة"),
            ("06–08", "تحسين محدد", "مقارنة إعداد أو تحسين واحد بالنموذج المرجعي.", "مخرج: تجربة مقارنة قابلة للإعادة"),
            ("09–10", "التقييم والتحليل", "اختبار مستقل، تحليل الفشل وزمن التنفيذ وحدود النتائج.", "مخرج: جداول ونتائج موثقة"),
            ("11–12", "التقرير والعرض", "إغلاق العيوب وتجربة عامة تعليمية وتدريب المناقشة.", "مخرج: نسخة مستقرة وتقرير نهائي"),
        ]) + '</div><div class="status-band pale">الجدول يعتمد على موارد التدريب واعتماد النطاق. تُراجع المخاطر أسبوعيًا وتُحمى مدة التقييم والتوثيق.</div>',
    section="خطة الاستكمال", kind="جدول مقترح",
    notes="هذه خطة 12 أسبوعًا ضمن مهلة تقارب ثلاثة أشهر. ليست التزامًا بنتيجة دقة معينة. يعتمد التدريب على توفر العتاد والبيانات وخبرة الفريق. إذا تأخر التدريب، قللوا عدد المقارنات والمزايا الإضافية مع الحفاظ على تقييم مستقل وتوثيق جيد."
)

slide(
    "كيف نثبت أن المشروع اكتمل؟",
    "مخرجات قبول مقترحة، دون اختيار نسبة دقة قبل قياس النموذج.",
    '<div class="two tasks">'
    + card("مسار يعمل من البداية للنهاية", "حالة فعلية → تجهيز موثق → تنبؤ → عرض ومراجعة → تقييم → تقرير.", "01")
    + card("مقارنة علمية عادلة", "نموذج مرجعي مقابل إعداد محسّن، بنفس البيانات والمقاييس والتقسيم.", "02")
    + card("نتائج تشرح الحدود", "Dice وHD95 وفروق الحجم وزمن التنفيذ، مع تشتت النتائج وأمثلة النجاح والفشل.", "03")
    + card("إعادة تنفيذ ووضوح المصدر", "نسخة الشيفرة والأوزان وخطوات التجهيز والتقسيم؛ فصل النتائج الاصطناعية عن الحقيقية.", "04")
    + '</div>', section="خطة الاستكمال", kind="معايير قبول مقترحة",
    notes="لا تعرضوا نتيجة عينة اصطناعية متطابقة باعتبارها دقة AI. تذكر ورقة ISLES أن البيانات العامة 250 حالة تدريب، والاختبار الرسمي منفصل؛ التقسيم المحلي تجربة داخلية فقط. نوثق المتوسط أو الوسيط والتشتت وحالات الفشل ولا نختار عتبة نجاح رقمية بأثر رجعي. يعتمد المشرف المقاييس المطلوبة ومساهمة التحسين."
)

slide(
    "كيف نجعل المشروع مفيدًا لعامة الناس؟",
    "نقترح مسارين واضحين، مع إبقاء الاستخدام السريري خارج الإطلاق الأول.",
    '<div class="audiences"><article class="audience public"><span class="eyebrow">إطلاق عام أولي مقترح</span><h3>تعلم وتجربة مبسطة</h3><p>فهم الصورة والقناع على أمثلة تعليمية، بلغة عربية واضحة ومن الهاتف.</p>'
    '<div class="mini-tags">' + tag("دون بيانات شخصية") + tag("عينة اصطناعية") + tag("وضع قراءة") + '</div></article>'
    '<article class="audience research"><span class="eyebrow">نسخة بحثية مقيدة</span><h3>تحليل ومراجعة متخصصة</h3><p>رفع بيانات مصرح بها، وتشغيل نموذج معتمد داخل البحث، ومراجعة النتائج بصلاحيات محددة.</p>'
    '<div class="mini-tags">' + tag("حسابات وصلاحيات") + tag("نتائج موثقة") + tag("مراجعة بشرية") + '</div></article></div>'
    '<div class="status-band warm-band">تقديم تشخيص أو قرار علاج للجمهور يحتاج تحققًا سريريًا ومسارًا مهنيًا وتنظيميًا يتجاوزان إنجاز المنصة.</div>',
    section="الاستخدام العام", kind="تصور مستقبلي",
    notes="إتاحة المشروع للعامة لا تعني إتاحة التشخيص الآلي. نبدأ بواجهة تعليمية لتجربة مثال وفهم مكونات الصورة. يبقى رفع الصور الحقيقية والاستدلال في مساحة بحثية مقيدة. هذا اقتراح منتج، وليس ميزة عامة منشورة حاليًا. لا توجد موافقة أو استضافة عامة نعلنها."
)

slide(
    "رحلة بسيطة للمستخدم العام",
    "تصور واجهة مقترح: تجربة تعليمية قصيرة بدل قائمة الأدوات البحثية الكاملة.",
    '<div class="journey-grid"><div class="browser-mock"><div class="mock-bar"><span></span><span></span><span></span><b>Basira Stroke</b></div>'
    '<div class="mock-content"><div class="mock-badge">تجربة تعليمية</div><h3>تعرّف إلى صور الدماغ<br>خطوة بخطوة</h3><p>جرّب مثالًا توضيحيًا وافهم معنى الصورة والقناع.</p><div class="mock-button">جرّب المثال التعليمي</div><div class="mock-link">كيف أقرأ العرض؟</div><small>الأمثلة للتعلم ولا تقدم تشخيصًا شخصيًا.</small></div></div>'
    '<div class="journey-steps">' + ''.join(
        f'<div><span>{i}</span><h3>{title}</h3><p>{text}</p></div>' for i, (title, text) in enumerate([
            ("ابدأ بلا تعقيد", "تعريف موجز وزر واحد للتجربة."),
            ("افتح مثالًا", "عينة اصطناعية دون حساب أو رفع ملفات."),
            ("افهم ما تشاهده", "شرح الألوان والقناع والقياسات بلغة مألوفة."),
            ("احفظ شرحًا مبسطًا", "ملخص تعليمي يوضح مصدر المثال وحدوده."),
        ], 1)) + '</div></div>',
    section="الاستخدام العام", kind="تصور واجهة — غير منفّذ",
    notes="هذه رسمة تصور للواجهة المقترحة، وليست لقطة من تطبيق منفذ. توجد حاليًا صفحة دليل ووضع مبسط وجولة تعليمية، ويمكن البناء عليها. نحتاج جلسة ضيف معزولة للقراءة، ومسارًا تعليميًا بلا رفع ملفات أو تعديلات مشتركة. لا نستخدم مصطلحات تقنية في الأزرار ما دام المستخدم لا يحتاجها لاتخاذ قرار."
)

slide(
    "بوابات إطلاق النسخة العامة",
    "نقترح تجربة تعليمية محدودة أولًا، مع قياس الفهم وسهولة الاستخدام.",
    '<div class="two tasks launch">'
    + card("سهولة الاستخدام", "عربية واضحة، واجهة هاتف، أزرار كبيرة، تنقل بلوحة المفاتيح، وشرح مصدر كل مثال.", "01")
    + card("الخصوصية والأذونات", "عينات اصطناعية أو مصرح بنشرها. لا تفتح ملفات البحث للعامة؛ وتوضع سياسة احتفاظ وحذف للحسابات المقيدة.", "02")
    + card("التشغيل الموثوق", "HTTPS، عزل جلسات العرض، حدود موارد ورفع، مراقبة الأعطال ونسخ احتياطي واختبار الاستعادة.", "03")
    + card("اختبار مع مستخدمين", "جولة أولى مع 5–8 غير متخصصين: فتح المثال، تفسير القناع، وتمييز المثال التعليمي عن النتيجة الطبية.", "04")
    + '</div><p class="bottom-note">حجم تجربة المستخدم هدف داخلي مقترح، وليس تحققًا سريريًا. مراجع التصميم: W3C WCAG 2.2، وWHO، وOWASP.</p>',
    section="الاستخدام العام", kind="متطلبات مقترحة",
    notes="ابدؤوا باختبار قابل للملاحظة: هل يفتح المستخدم المثال دون مساعدة؟ هل يفهم القناع ومصدره؟ هل يعرف أن العرض لا يقدم تشخيصًا شخصيًا؟ أهداف مقترحة: 80% يكملون المهام بلا مساعدة، وجميع المشاركين يميزون التعليم عن التشخيص؛ نراجع التصميم عند الفشل. لا تُنشر عينات ISLES تلقائيًا: راجعوا شروط الاستخدام وأذونات إعادة النشر أولًا."
)

slide(
    "ما نطلب اعتماده في اجتماع المتابعة",
    "قرار واضح الآن يحافظ على تركيز الفريق خلال الأشهر الثلاثة.",
    '<div class="decision-grid">'
    + card("النطاق", "تجزئة الآفات وعرضها ومراجعتها وتقييمها، مع نسخة تعليمية مبسطة كامتداد محدود.", "01")
    + card("المساهمة العلمية", "نموذج مرجعي ومقارنة أثر إضافة FLAIR إلى DWI/ADC، إن سمحت الموارد وجودة المحاذاة.", "02")
    + card("المتابعة", "مخرج قابل للعرض كل أسبوعين: بيانات، تنبؤات، مقارنة، ثم تقرير نتائج.", "03")
    + '</div><div class="closing-quote">«أنجزنا أساس المنصة، ونركز الآن على نموذج فعلي وتقييم مستقل يمكن الدفاع عن نتائجه.»</div>'
    + '<div class="next-output">المخرج التالي المقترح: حالة فعلية مستوردة + تقسيم موثق + خطة تشغيل النموذج المرجعي.</div>',
    section="اجتماع المشرف", kind="قرارات مطلوبة", theme="closing",
    notes="اختتموا بطلب اعتماد النطاق وطريقة التقييم وتوقعات المساهمة العلمية لتخصص الذكاء الاصطناعي. سؤال مقترح: هل تحسن إضافة FLAIR إلى DWI/ADC جودة التجزئة على التقسيم نفسه؟ هذا مقترح يحتاج قرار المشرف وتوفر الموارد والتحقق من المحاذاة، وليس تجربة منفذة. اتفقوا على موعد ومخرج الاجتماع القادم."
)

slide(
    "ملحق: سيناريو العرض المباشر وخطة الاحتياط",
    "عرض من 10–12 دقيقة؛ يمكن تجاوز هذا الملحق أثناء الإلقاء.",
    '<div class="two"><div class="card"><h3>ترتيب العرض</h3><ol><li>دقيقة: المشكلة والنطاق.</li><li>3 دقائق: الصورة والقناع والقياس.</li><li>دقيقة: نسخة قناع أو تقرير محفوظ.</li><li>دقيقتان: الاختبارات والبيانات وحدود النموذج.</li><li>3 دقائق: الخطة وقرارات المشرف.</li></ol></div>'
    '<div class="card warm"><h3>قبل الساعة التاسعة</h3><ul><li>التحقق من الواجهة وAPI معًا.</li><li>تجريب المسار كاملًا على نفس الجهاز.</li><li>تجهيز فيديو قصير ولقطات احتياطية.</li><li>تمييز العينة الاصطناعية بوضوح.</li><li>عدم تقديم Dice التجريبي كدقة للنموذج.</li></ul></div></div>'
    '<p class="bottom-note">خلال مراجعة 26 أكتوبر: الواجهة استجابت على 3000، ولم يستجب API على 8000. حالة تشغيل مؤقتة تحتاج فحصًا قبل اللقاء.</p>',
    section="ملحق العرض", kind="قائمة تحضير",
    notes="وجود لقطات وصور احتياطية يساعد إذا تعثر التشغيل. لا تدّعوا أن اللقطة المسجلة تنفيذ حي. حالة API المذكورة ملاحظة وقت الفحص وليست حكمًا على التشغيل في يوم الاجتماع. لا تستعرضوا كل قائمة الأدوات؛ اختاروا قصة واحدة مكتملة."
)

slide(
    "ملحق: الأدلة والمراجع",
    "المراجعة تتناول النسخة المحلية المتاحة؛ الميزات العامة والجدول الزمني مقترحات.",
    '<div class="reference-list">'
    '<div><b>أدلة المشروع</b><p>docs/PROGRESS.md · docs/MODEL_INTEGRATION.md · docs/FEATURE_GUIDE_AR.md<br>services/api/app/ · services/api/tests/ · قاعدة محلية للقراءة فقط · سجل تنزيل ISLES</p></div>'
    '<div><b>بيانات ISLES 2022</b><p><a href="https://arxiv.org/abs/2206.06694">Hernandez Petzsche et al. — ISLES 2022 dataset</a><br>المجموعة العامة 250 حالة تدريب؛ الاختبار الرسمي منفصل عن أي تقسيم محلي.</p></div>'
    '<div><b>منهجية عدم اليقين</b><p><a href="https://proceedings.mlr.press/v48/gal16.html">Gal &amp; Ghahramani, 2016 — Dropout as a Bayesian Approximation</a></p></div>'
    '<div><b>الاستخدام العام والتصميم</b><p><a href="https://www.who.int/publications/i/item/9789240029200">WHO — Ethics and governance of AI for health</a> · <a href="https://www.w3.org/TR/WCAG22/">W3C — WCAG 2.2</a><br><a href="https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html">OWASP — File Upload Cheat Sheet</a></p></div>'
    '</div><p class="bottom-note">اللقطات من ملفات المشروع المحفوظة. نجاح اختبارات المنصة لا يثبت الدقة الطبية أو صلاحية الإطلاق السريري.</p>',
    section="ملحق العرض", kind="مصادر وحدود",
    notes="تتوفر تفاصيل الأدلة في evidence.json وملاحظات المتحدث. تجنبوا نقل بيانات سرية أو ملفات بحثية إلى عرض عام. تعكس هذه النسخة المراجعة المحلية بتاريخ 26 أكتوبر 2026؛ إذا كان فريق النموذج قد أنجز تدريبًا خارج الحزمة، تضاف نتائجه بعد فحصها وتوثيقها."
)

STYLE = r'''
@font-face{font-family:Arabic;src:url('assets/NotoSansArabic.ttf')}@font-face{font-family:Latin;src:url('assets/NotoSans.ttf')}
:root{--navy:#142b39;--ink:#233846;--muted:#64747d;--teal:#087d77;--mint:#dceee8;--paper:#f7f6f1;--line:#dce2df;--gold:#d2ac6d;--warm:#f5ebd9}
*{box-sizing:border-box}html,body{margin:0;padding:0}body{font-family:Arabic,Latin,sans-serif;color:var(--ink);background:#d6ddda;-webkit-print-color-adjust:exact;print-color-adjust:exact}b,strong{font-weight:700}em{font-style:normal;color:#63d1bb}p,h1,h2,h3{margin:0}a{color:var(--teal);text-decoration:none}button{font:inherit}
.slide{width:1280px;height:720px;position:relative;overflow:hidden;padding:35px 55px 52px;background:var(--paper);direction:rtl;margin:22px auto;break-after:page}.slide::before{content:'';position:absolute;top:0;right:0;left:0;height:6px;background:var(--teal)}
.slide-header{display:flex;align-items:center;justify-content:space-between;margin-bottom:13px;min-height:28px}.eyebrow,.slide-section{font-size:13px;color:var(--teal);font-weight:600}.brand{font:600 13px Latin;color:var(--muted);direction:ltr}.header-title{font-size:35px;line-height:1.7;font-weight:700;color:var(--navy);letter-spacing:-.4px}.subtitle{font-size:18px;color:var(--muted);line-height:1.8;margin-top:3px}.body{margin-top:23px}.slide-footer{position:absolute;right:55px;left:55px;bottom:17px;padding-top:8px;border-top:1px solid var(--line);display:flex;justify-content:space-between;font-size:11px;color:var(--muted)}.slide-footer .page{direction:ltr;font:600 12px Latin}
.tag{display:inline-block;background:var(--mint);color:var(--teal);padding:3px 12px;border-radius:20px;font-size:12px;white-space:nowrap}.tag.gold{background:var(--warm);color:#8b6125}.metrics{display:grid;gap:15px}.four{grid-template-columns:repeat(4,1fr)}.metric{background:white;border:1px solid var(--line);border-radius:14px;padding:19px 19px 16px;min-height:159px}.metric strong{font:600 50px/1.3 Latin;display:block;text-align:right;color:var(--teal);letter-spacing:-2px}.metric h3{font-size:19px;line-height:1.8}.metric p{font-size:13px;color:var(--muted);line-height:1.8;margin-top:4px}.small-metrics .metric{min-height:155px}.small-metrics .metric strong{font-size:43px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:19px}.compact{margin-top:18px}.card{background:#fff;border:1px solid var(--line);border-radius:14px;padding:22px 25px;position:relative}.card h3{font-size:22px;color:var(--navy);line-height:1.7;margin-bottom:7px}.card p{font-size:18px;color:var(--muted);line-height:1.9}.warm{background:var(--warm);border-color:#eadcc1}.status-band{background:var(--mint);padding:13px 22px;border-radius:10px;margin-top:19px;font-size:18px;line-height:1.8;color:var(--navy)}.status-band b{color:var(--teal);margin-left:4px}.pale{background:#ebeeea}.warm-band{background:var(--warm)}.bottom-note{font-size:13px;line-height:1.9;color:var(--muted);margin-top:17px}.number{position:absolute;left:20px;top:15px;font:500 19px Latin;color:#9cafaa}
.workflow{display:grid;grid-template-columns:repeat(5,1fr);gap:13px;margin:7px 0 22px}.flow-step{background:#fff;border:1px solid var(--line);border-top:4px solid var(--teal);border-radius:11px;padding:17px 17px 20px;position:relative}.flow-step:not(:last-child)::after{content:'←';position:absolute;left:-15px;top:66px;font-size:20px;background:var(--paper);z-index:2;color:var(--teal)}.flow-step span{font:500 14px Latin;color:var(--teal)}.flow-step h3{font-size:23px;margin:7px 0}.flow-step p{font-size:16px;line-height:1.9;color:var(--muted)}
.demo-grid{display:grid;grid-template-columns:1.5fr 1fr;gap:24px;align-items:start}.demo-shot{border:1px solid var(--line);border-radius:15px;overflow:hidden;background:#fff;padding:12px}.mri-window{position:relative;width:100%;aspect-ratio:1106/626;overflow:hidden;border-radius:9px;background:#040607;direction:ltr}.mri-window img{position:absolute;width:130.199%;max-width:none;left:-25.136%;top:-57.508%;height:auto}.image-caption{font-size:12px;color:var(--muted);padding:10px 6px 0;line-height:1.9}.feature-list{display:grid;gap:11px}.feature-list .card{padding:14px 20px}.feature-list .card h3{font-size:19px;margin-bottom:3px}.feature-list .card p{font-size:16px;line-height:1.8}
.architecture{display:grid;grid-template-columns:repeat(4,1fr);gap:16px}.arch-node{background:var(--navy);color:#fff;border-radius:13px;padding:17px 18px;min-height:143px}.arch-node small{font:500 12px Latin;color:#79d1c0}.arch-node h3{font-size:21px;margin:7px 0 5px}.arch-node p{font-size:13px;direction:ltr;text-align:right;color:#bed1d6;line-height:1.8}.checks{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-top:17px}.checks .metric{min-height:145px;padding:15px 20px}.checks .metric strong{font-size:35px;letter-spacing:-1px}.checks .metric h3{font-family:Latin;font-size:17px}.checks .metric p{font-size:12px}
.tasks{row-gap:17px}.tasks .card{min-height:178px}.tasks .card h3{padding-left:30px;font-size:23px}.tasks .card p{font-size:18px;line-height:1.85}.scope-grid{display:grid;grid-template-columns:1fr 1fr;gap:23px}.scope{border-radius:14px;padding:22px 28px}.keep{background:var(--mint)}.defer{background:var(--warm)}.scope-label{font-size:13px;color:var(--teal)}.scope h3{font-size:26px;margin:7px 0 10px}.scope ul,.card ul,.card ol{padding-right:24px;margin:0;font-size:18px;line-height:2.2}.scope li,.card li{padding-right:3px}.scope li::marker{color:var(--teal)}
.roadmap{display:grid;grid-template-columns:repeat(5,1fr);gap:13px}.milestone{padding:19px 17px;background:#fff;border:1px solid var(--line);border-radius:13px;min-height:333px}.week{font:600 31px Latin;color:var(--teal);padding-bottom:12px;border-bottom:2px solid var(--mint);direction:ltr;text-align:right}.milestone h3{font-size:21px;margin:13px 0 8px}.milestone p{font-size:16px;color:var(--muted);line-height:1.95;min-height:104px}.deliverable{font-size:13px;line-height:1.9;background:var(--mint);padding:9px;border-radius:8px;margin-top:13px;color:var(--teal)}
.audiences{display:grid;grid-template-columns:1fr 1fr;gap:24px}.audience{background:#fff;border:1px solid var(--line);border-radius:16px;padding:29px;min-height:292px}.audience.public{border-top:5px solid var(--teal)}.audience.research{border-top:5px solid var(--gold)}.audience h3{font-size:28px;margin:10px 0}.audience p{font-size:20px;color:var(--muted);line-height:1.9}.mini-tags{display:flex;flex-wrap:wrap;gap:7px;margin-top:19px}
.journey-grid{display:grid;grid-template-columns:1fr 1.2fr;gap:40px}.browser-mock{border-radius:17px;border:1px solid #ccd8d2;background:#fff;overflow:hidden;box-shadow:0 12px 28px #142b3910}.mock-bar{background:#e9eeeb;display:flex;align-items:center;gap:5px;padding:12px 17px;direction:ltr}.mock-bar span{width:7px;height:7px;border-radius:50%;background:#b5c6bd}.mock-bar b{margin-left:auto;font:600 12px Latin;color:var(--teal)}.mock-content{text-align:center;padding:24px 24px 22px}.mock-badge{color:var(--teal);font-size:12px}.mock-content h3{font-size:28px;line-height:1.75;margin:7px 0}.mock-content p{font-size:15px;line-height:1.9;color:var(--muted)}.mock-button{background:var(--teal);color:white;border-radius:9px;padding:10px;font-size:17px;margin:17px 12px 9px}.mock-link{font-size:14px;color:var(--teal)}.mock-content small{display:block;margin-top:17px;font-size:10px;color:var(--muted)}.journey-steps{display:grid;gap:15px}.journey-steps>div{position:relative;padding-right:61px;border-bottom:1px solid var(--line);padding-bottom:13px}.journey-steps span{position:absolute;right:0;top:0;background:var(--mint);border-radius:50%;height:40px;width:40px;text-align:center;font:600 19px/40px Latin;color:var(--teal)}.journey-steps h3{font-size:21px;margin-bottom:4px}.journey-steps p{font-size:16px;line-height:1.9;color:var(--muted)}.launch .card{min-height:174px}.launch .card p{font-size:17px}
.decision-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:20px}.decision-grid .card{min-height:210px}.closing-quote{font-size:26px;line-height:1.9;text-align:center;margin:24px 25px 15px;color:#c7eee2}.next-output{font-size:15px;text-align:center;color:#9db7bd}.closing{background:var(--navy);color:#fff}.closing .header-title,.closing .card h3{color:#fff}.closing .subtitle,.closing .brand{color:#b4c8cc}.closing .slide-section{color:#7dd5bf}.closing .card{background:#1c3a47;border-color:#35525a}.closing .card p{color:#c0d4d7}.closing .slide-footer{border-color:#38525a;color:#9db7bd}
.reference-list{display:grid;grid-template-columns:1fr 1fr;gap:19px}.reference-list>div{padding:20px 24px;border:1px solid var(--line);border-radius:12px;background:#fff;min-height:167px}.reference-list b{font-size:20px;color:var(--navy)}.reference-list p{font-size:15px;line-height:2;margin-top:8px;overflow-wrap:anywhere}.reference-list a{font-family:Latin,Arabic;font-size:14px}
.cover{background:var(--navy);color:#fff}.cover::before{background:#5dc8b2}.cover .header-title{font-family:Latin;font-size:30px;color:#fff;direction:ltr;text-align:right}.cover .subtitle{display:none}.cover .slide-section,.cover .brand{color:#95cbbb}.cover .slide-footer{color:#9db7bd;border-color:#35505a}.cover .body{margin-top:38px}.cover-grid{display:grid;grid-template-columns:1.2fr 1fr;gap:42px;align-items:center}.cover-label{font-size:16px;color:#78d1ba;margin-bottom:18px}.cover h1{font-size:37px;line-height:1.9;letter-spacing:-.3px}.cover-copy{font-size:19px;line-height:2;color:#c2d4d7;margin-top:18px}.cover-date{font-size:15px;margin-top:28px;color:#fff}.cover-date span{display:block;font-size:13px;color:#91aeb5;margin-top:6px}.cover-proof{background:#203c49;border:1px solid #385662;border-radius:18px;padding:17px}.cover-proof .image-caption{color:#bed3d6;font-size:10px;padding-bottom:13px}.proof-row{display:flex;justify-content:space-between;gap:10px;font-size:12px;border-top:1px solid #3b5661;padding:13px 2px;color:#99b7bf}.proof-row b{color:#d7eee8;font-weight:500}
.cover .body{margin-top:18px}.cover-label{margin-bottom:7px}.cover h1{font-size:35px;line-height:1.75}.cover-copy{font-size:17px;line-height:1.9;margin-top:12px}.cover-team{font-size:13px;line-height:2;color:#d5e7e7;margin-top:16px}.cover-team b{font-weight:500;color:#80d1bd}.cover-date{margin-top:17px;font-size:13px}.cover-date span{font-size:11px}
#controls{position:fixed;bottom:10px;left:16px;z-index:100;display:flex;gap:8px;direction:rtl}#controls button{background:#142b39;color:white;border:1px solid #60747a;border-radius:6px;font-size:12px;padding:7px 13px;cursor:pointer}body.presenting{background:#142b39;overflow:hidden}body.presenting .slide{margin:0;position:fixed;top:50%;left:50%;transform-origin:center;display:none}body.presenting .slide.active{display:block}
@page{size:1280px 720px;margin:0}@media print{html,body{background:white;width:1280px}body .slide{margin:0;break-after:page;box-shadow:none}body .slide:last-child{break-after:auto}#controls{display:none}}
'''

pages = []
for index, item in enumerate(SLIDES, 1):
    title_html = f'<h2 class="header-title">{item["title"]}</h2>'
    if item["theme"] == "cover":
        title_html = f'<h2 class="header-title" dir="ltr">{item["title"]}</h2>'
    pages.append(
        f'<section class="slide {item["theme"]}" data-slide="{index}" aria-label="{esc(item["title"])}">'
        f'<header class="slide-header"><span class="slide-section">{item["section"]}</span><div>{tag(item["kind"], "gold" if "مقترح" in item["kind"] or "متبق" in item["kind"] else "teal")}</div><span class="brand">BASIRA STROKE / PROJECT REVIEW</span></header>'
        f'{title_html}<p class="subtitle">{item["subtitle"]}</p><div class="body">{item["body"]}</div>'
        f'<footer class="slide-footer"><span>جامعة الرازي · الذكاء الاصطناعي · بصيرة: اسم مقترح لتنفيذ NeuroStroke AI · مراجعة 26 أكتوبر 2026</span><span class="page">{index:02d} / {len(SLIDES):02d}</span></footer></section>'
    )

SCRIPT = r'''
const slides=[...document.querySelectorAll('.slide')];let current=0;
function fit(){const s=Math.min(innerWidth/1280,innerHeight/720);for(const slide of slides)slide.style.transform=document.body.classList.contains('presenting')?`translate(-50%,-50%) scale(${s})`:'';}
function show(n){current=Math.min(slides.length-1,Math.max(0,n));slides.forEach((s,i)=>s.classList.toggle('active',i===current));}
function present(){document.body.classList.toggle('presenting');show(current);fit();}
document.getElementById('present').onclick=present;document.getElementById('print').onclick=()=>window.print();
addEventListener('resize',fit);addEventListener('keydown',e=>{if(e.key==='Escape'&&document.body.classList.contains('presenting'))present();if(['ArrowRight','ArrowDown','PageDown',' '].includes(e.key)){if(document.body.classList.contains('presenting')){e.preventDefault();show(current+1)}}if(['ArrowLeft','ArrowUp','PageUp'].includes(e.key)){if(document.body.classList.contains('presenting')){e.preventDefault();show(current-1)}}if(e.key.toLowerCase()==='f')present();});show(0);
'''

(OUT / "Basira_Progress_AR.html").write_text(
    '<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>بصيرة — جامعة الرازي — عرض التقدم والخطة</title><style>'
    + STYLE + '</style></head><body>' + ''.join(pages)
    + '<nav id="controls"><button id="present">وضع العرض · F</button><button id="print">حفظ PDF / طباعة</button></nav><script>'
    + SCRIPT + '</script></body></html>', encoding="utf-8"
)

notes = ["# ملاحظات المتحدث — بصيرة | Basira Stroke", "", "جامعة الرازي — تخصص الذكاء الاصطناعي.", "الفريق: زياد الزهيري، رياض الحوصلي، طارق ثامر، عبدالرحمن الأنسي، صقر البرش.", "إشراف: الدكتور ابراهيم سنان.", "بصيرة اسم مقترح؛ التنفيذ الحالي: NeuroStroke AI.", "", "اجتماع المتابعة: 27 أكتوبر 2026، الساعة 09:00 بتوقيت عدن.",
         "المراجعة المحلية: 26 أكتوبر 2026. المدة المقترحة: 10–12 دقيقة؛ الشريحتان 15 و16 ملحقان.",
         "", "الأسماء واردة كما قدمها المستخدم. لا يتضمن العرض نتيجة نموذج مدرّب غير متحققة.", ""]
for index, item in enumerate(SLIDES, 1):
    notes.extend([f"## {index:02d}. {item['title']}", "", item["notes"], ""])
notes.extend(["## أسئلة متوقعة وإجابات صادقة", "",
    "- **هل الذكاء الاصطناعي يعمل؟** عقد التكامل منفذ، لكن النسخة المحلية المفحوصة تحتوي Mock وFixture فقط. نعرض نتائج النموذج الحقيقي بعد تشغيله وتوثيقها.",
    "- **هل دقة النموذج 100%؟** لا؛ نتائج التطابق الكامل في العينة الاصطناعية تختبر المسار البرمجي ولا تقيس التعميم على المرضى.",
    "- **هل بيانات ISLES جاهزة بالكامل داخل النظام؟** الأرشيف محمّل ومفحوص. تجهيز الاستيراد ومعالجة الأحجام والمحاذاة ضمن العمل التالي.",
    "- **ما الإضافة العلمية؟** نقترح نموذجًا مرجعيًا وتحسينًا محددًا ومقارنة مستقلة، مع منصة مراجعة وتوثيق؛ يعتمد المشرف النطاق النهائي.",
    "- **هل يمكن للجمهور استخدامه؟** نقترح تجربة تعليمية بعينات اصطناعية أولًا. رفع الصور الحقيقية والنتائج الطبية ليسا من الإطلاق العام الأول.",
    "", "## آخر فحص تشغيل", "",
    "في مراجعة 26 أكتوبر استجابت الواجهة على المنفذ 3000 ولم يستجب API على 8000. تُفحص الخدمتان قبل العرض؛ هذه ملاحظة وقتية وليست نتيجة فحص متجدد يوم الاجتماع.",
])
(OUT / "Speaker_Notes_AR.md").write_text('\n'.join(notes) + '\n', encoding="utf-8")
(OUT / "slides.json").write_text(json.dumps([
    {"number": i, "title": s["title"], "notes": s["notes"]} for i, s in enumerate(SLIDES, 1)
], ensure_ascii=False, indent=2) + '\n', encoding="utf-8")

print(json.dumps({"slides": len(SLIDES), "output": str(OUT), "html": "Basira_Progress_AR.html"}))
