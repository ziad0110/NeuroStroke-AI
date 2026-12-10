"""Generate the printable companion memo; proposals are explicitly labelled."""
from pathlib import Path

OUT = Path(__file__).resolve().parent


def para(text, cls=""):
    return f'<p class="{cls}">{text}</p>'


def box(title, text, cls=""):
    return f'<div class="box {cls}"><h3>{title}</h3>{para(text)}</div>'


def heading(text):
    return f'<h2>{text}</h2>'


def bullets(items, ordered=False):
    tag = "ol" if ordered else "ul"
    return f'<{tag}>' + ''.join(f'<li>{item}</li>' for item in items) + f'</{tag}>'


def table(headers, rows):
    def cell(value):
        if value[:2].isdigit() and '–' in value and len(value) == 5:
            return f'<bdi dir="ltr">{value}</bdi>'
        return value
    return '<table><thead><tr>' + ''.join(f'<th>{c}</th>' for c in headers) + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{cell(c)}</td>' for c in row) + '</tr>' for row in rows) + '</tbody></table>'


pages = [
    ("ملخص التقدم", "بصيرة | Basira Stroke", "منصة بحثية لتجزئة آفات السكتة الدماغية من صور الرنين المغناطيسي ومراجعتها وتقييمها",
     para("جامعة الرازي · تخصص الذكاء الاصطناعي<br><b>إعداد:</b> زياد الزهيري · رياض الحوصلي · طارق ثامر · عبدالرحمن الأنسي · صقر البرش<br><b>إشراف:</b> الدكتور ابراهيم سنان<br>المراجعة: 26 أكتوبر 2026 · الاجتماع: 27 أكتوبر 2026، 09:00 بتوقيت عدن", "identity")
     + box("القرار المقترح", "استكمال نموذج تجزئة فعلي وتقييم مستقل داخل منصة مراجعة موثقة، مع تجربة تعليمية مبسطة للجمهور كامتداد محدود. بصيرة اسم مقترح؛ التنفيذ الحالي يحمل اسم NeuroStroke AI.", "mint")
     + heading("ما أُنجز وما تبقّى")
     + table(["المجال", "المتاح في النسخة المفحوصة", "العمل التالي"], [
         ("المنصة", "واجهة وخلفية وصلاحيات وعرض MRI، ومراجعة أقنعة وقياسات وتقارير.", "تثبيت مسار متكامل على حالات فعلية."),
         ("البيانات", "أرشيف ISLES محمّل ومفحوص: 250 حالة و1,000 ملف NIfTI.", "الاستيراد والجودة والمحاذاة وتقسيم المشاركين."),
         ("النموذج", "عقد HTTP وسجل إصدارات؛ المسجل محليًا Mock وFixture فقط.", "نموذج مدرّب وخدمة استدلال وتجهيز موثق."),
         ("التقييم", "مقاييس ومسارات تقييم؛ التجارب الـ12 المحفوظة اصطناعية.", "نتائج فعلية وضوابط مقارنة موحدة."),
         ("الاختبارات", "34 اختبار Pytest، ونجاح TypeScript وESLint وRuff.", "تجربة التشغيل الحي والنشر الكامل لاحقًا."),
     ])
     + para("الاختبارات محلية ومعزولة على SQLite. لم يُعَد ضمن المراجعة بناء الإنتاج أو تشغيل اختبارات المتصفح الكاملة أو مكدس Docker. اللقطات المرفقة محفوظة من التطبيق على عينة اصطناعية.", "small")
     + box("حدود يجب شرحها", "التطابق الكامل على المثال الاصطناعي لا يقيس دقة نموذج. تحتاج محاكاة عدم اليقين وتسميات TrustMap مراجعة علمية قبل اعتمادها دليلًا على موثوقية النموذج.", "warm")),

    ("خطة الأشهر الثلاثة", "نتيجة علمية قابلة للدفاع عنها", "نقترح سؤالًا بحثيًا محددًا ومقارنة عادلة، مع مخرجات دورية قابلة للاستعراض.",
     box("سؤال مقترح لاعتماد المشرف", "هل تحسن إضافة FLAIR إلى DWI/ADC جودة التجزئة على التقسيم نفسه؟ يعتمد تنفيذه على الموارد وجودة المحاذاة؛ ليس تجربة منفذة بعد.", "mint")
     + table(["الأسابيع", "المهمة الأساسية", "المخرج"], [
         ("01–02", "حصر الموارد واعتماد النطاق؛ فهرسة البيانات وتجهيزها وتقسيمها حسب المشارك.", "فهرس جودة وتقسيم ثابت وحالة فعلية قابلة للعرض."),
         ("03–05", "تشغيل نموذج مرجعي وربطه بالمنصة وتوثيق نسخته وخطوات التجهيز.", "تنبؤات فعلية محفوظة مع مصدر المدخلات."),
         ("06–08", "تنفيذ مقارنة أو تحسين محدد بنفس التقسيم والمقاييس.", "تجربة مقارنة قابلة للإعادة وتحليل أولي للفشل."),
         ("09–10", "تقييم مستقل وزمن تنفيذ وتحليل اختلاف الحالات.", "Dice وHD95 وفروق الحجم وأمثلة وحدود."),
         ("11–12", "إغلاق العيوب والتقرير وتجربة تعليمية محدودة والتدرب على المناقشة.", "نسخة ثابتة وتقرير وفيديو احتياطي."),
     ])
     + heading("ضوابط التجربة")
     + bullets([
         "تثبيت تقسيم المشاركين قبل التدريب وتوثيق الاستبعادات ومصدر البيانات.",
         "حفظ إعدادات التدريب والتجهيز ونسخة الشيفرة والأوزان؛ مقارنة الإعدادات على البيانات نفسها.",
         "تطبيق ضوابط تطابق المدخلات واستقلال المرجع في التقييم الفردي والجماعي معًا.",
         "عرض تشتت النتائج وحالات الفشل؛ لا يُستعاض عنها بمؤشر دقة واحد.",
     ])
     + box("تقليل النطاق عند التأخر", "تؤجل المتابعة الزمنية والادعاءات المتقدمة للثقة والتخصيصات. تُحمى مدة التقييم والتوثيق، ويمكن تقليل عدد المقارنات بعد اعتماد المشرف.")
     + para("150 ملفًا تتجاوز حدود التطبيق الافتراضية للحجم والفوكسلات، فتحتاج معالجة مناسبة. مجموعة ISLES العامة ذات 250 حالة تدريب منفصلة عن الاختبار الرسمي المخفي. الجدول مقترح ويعتمد على الموارد.", "small")),

    ("تصور الاستخدام العام", "ماذا يستفيد غير المتخصص؟", "نبدأ بالتعلم والتجربة، ونحافظ على مساحة بحثية مقيدة للبيانات الحقيقية.",
     '<div class="grid">' + box("مسار الجمهور", "مثال اصطناعي وشرح مبسط للصورة والقناع والقياسات بالعربية، دون حساب أو بيانات شخصية.", "mint")
     + box("مسار البحث", "حسابات مقيدة لبيانات مصرح بها وتشغيل النموذج ومراجعة النتائج. التوسع السريري يحتاج تحققًا منفصلًا.", "warm") + '</div>'
     + heading("رحلة من أربع خطوات")
     + bullets([
         "<b>افهم الفكرة:</b> تعريف موجز لما تفعله المنصة ولمن صممت ومعنى المثال التعليمي.",
         "<b>جرّب مثالًا:</b> زر رئيسي واحد يفتح عينة اصطناعية، في جلسة ضيف مستقلة للقراءة.",
         "<b>افهم ما تشاهده:</b> شرح الألوان والقناع والشرائح والقياسات بمصطلحات مألوفة.",
         "<b>احفظ شرحًا:</b> ملخص تعليمي يوضح مصدر المثال وحدوده ولا يصدر تشخيصًا شخصيًا.",
     ], ordered=True)
     + heading("البناء على ما هو موجود")
     + para("توجد صفحة «ابدأ هنا»، ووضع مبسط، وقاموس مصطلحات وجولة تعليمية. نبني عليها مسارًا عامًا أقصر، ونضيف جلسة ضيف معزولة ومحتوى مجرّبًا مع غير المتخصصين.")
     + box("قائمة تنقل مقترحة", "ابدأ · جرّب مثالًا · افهم العرض · حدود الاستخدام", "mint")
     + para("تظهر أدوات النماذج والتجارب والمعايرة داخل مساحة البحث. تكون لغة الجمهور واضحة والأخطاء مفهومة مع خطوة عملية للتعافي. تُفحص الواجهة على الهاتف ولوحة المفاتيح والتكبير وقارئ الشاشة.")
     + box("حد الإطلاق الأول", "لا يُفتح رفع الصور الطبية للعامة في الإصدار التعليمي الأول. لا تنشر صور ISLES تلقائيًا؛ راجع شروط الاستخدام وأذونات إعادة النشر. العينة الاصطناعية هي الخيار الأول.", "warm")
     + para("هذا تصور منتج؛ لا توجد نسخة عامة نُشرت أو فُتحت صلاحياتها ضمن إعداد هذه الملفات.", "small")),

    ("الاستعداد للإطلاق", "سهولة استخدام يمكن قياسها", "إطلاق تعليمي محدود أولًا، ثم التوسع بناءً على الفهم والموثوقية.",
     table(["المحور", "العمل المقترح قبل الإطلاق"], [
         ("لغة وإتاحة", "عربية واضحة وRTL سليم، تباين وتسميات وصول وتنقل بلوحة المفاتيح. هدف تصميم داخلي للأزرار المهمة: 44 × 44 بكسل أو أكثر."),
         ("جلسات وخصوصية", "عرض عام للقراءة بعينات مسموحة؛ لا وصول ضيف لملفات البحث. سياسة احتفاظ وحذف وصلاحيات وروابط مؤقتة للحسابات المقيدة."),
         ("رفع وتخزين", "حدود حجم وذاكرة، تحقق من نوع الملفات ومحتواها، تخزين خاص، وعزل معالجة الملفات غير الموثوقة."),
         ("تشغيل", "HTTPS، مراقبة الأعطال، اختبار النسخ والاستعادة والمهام عند الانقطاع، وحدود موارد قبل الحمل العام."),
         ("وضوح المصدر", "إظهار مصدر القناع ونسخة النموذج وحدود النتيجة. فصل المثال الاصطناعي عن مخرجات النموذج، دون نسبة إصابة شخصية."),
     ])
     + heading("جولة اختبار أولى مقترحة")
     + para('<bdi dir="ltr">5–8</bdi> مستخدمين غير متخصصين، دون شرح مسبق للواجهة. ينفذ كل منهم ثلاث مهام:')
     + bullets(["فتح المثال والتنقل بين المقاطع.", "إظهار القناع وشرح الفرق بينه وبين الصورة.", "العثور على حدود الاستخدام وتحديد هل المثال تشخيص شخصي."], ordered=True)
     + '<div class="grid">' + box("أهداف داخلية مقترحة", "80% يكملون المهام دون مساعدة، وجميع المشاركين يميزون التعليم عن التشخيص. تُسجل العقبات وتُعاد الجولة بعد الإصلاح.", "mint")
     + box("حدود الجولة", "هذه تجربة استخدام صغيرة، وليست إثباتًا للدقة الطبية أو صلاحية النموذج. تقييم التجزئة تجربة مستقلة.", "warm") + '</div>'
     + para("WCAG 2.2 يحدد في SC 2.5.8 حدًا أدنى 24 × 24 بكسل مع استثناءات؛ هدف 44 × 44 هنا أوسع ومقترح للفريق. حماية الرفع مستندة إلى OWASP، ومبدأ المساءلة وحماية المستخدم إلى توجيه WHO.", "small")),

    ("الاجتماع والأدلة", "عرض قصير، وإجابات دقيقة", "المطلوب اعتماد النطاق والسؤال البحثي والمقاييس، ثم الاتفاق على مخرج الاجتماع التالي.",
     box("عبارة افتتاح مقترحة", "«أنجزنا أساس المنصة وعرض الصور والأقنعة والمراجعة والتقارير. نستخدم حاليًا عينة اصطناعية للتحقق من سير العمل، ونركز في الفترة المتبقية على النموذج الفعلي والتقييم المستقل.»", "mint")
     + heading("قبل الاجتماع")
     + bullets(["التحقق من الواجهة وAPI، ثم تجربة العرض كاملًا على جهاز اللقاء.", "اختيار عينة واضحة وتقرير محفوظ، وتجهيز فيديو ولقطات بديلة.", "تمييز المنجز عن المقترح، وطلب اعتماد المنهج والموارد ومواعيد المتابعة."])
     + para("في فحص 26 أكتوبر استجابت الواجهة على 3000 ولم يستجب API على 8000. هذه ملاحظة وقتية؛ يجب التحقق من التشغيل قبل اللقاء.", "small")
     + table(["سؤال متوقع", "إجابة دقيقة"], [
         ("هل النموذج جاهز؟", "عقد التكامل منفذ؛ النسخة المحلية لا تتضمن نتائج نموذج مدرّب. تضاف أي نتائج أنجزها الفريق خارجيًا بعد توثيقها."),
         ("هل يمكن للعامة استخدامه؟", "نقترح تجربة تعليمية أولًا، ومساحة بحثية مقيدة للصور الحقيقية."),
         ("هل الدقة 100%؟", "نتائج العينة الاصطناعية تفحص المسار البرمجي. دقة النموذج تحتاج اختبارًا مستقلًا."),
     ])
     + heading("مصادر المراجعة")
     + '<div class="sources">' + bullets([
         "محليًا: docs/MODEL_INTEGRATION.md وdocs/PROGRESS.md وdocs/FEATURE_GUIDE_AR.md والكود والاختبارات وevidence.json.",
         '<a href="https://arxiv.org/abs/2206.06694">ISLES 2022 — Hernandez Petzsche et al.</a> · <a href="https://proceedings.mlr.press/v48/gal16.html">Dropout as a Bayesian Approximation — Gal &amp; Ghahramani</a>',
         '<a href="https://www.who.int/publications/i/item/9789240029200">WHO — Ethics and governance of AI for health</a> · <a href="https://www.w3.org/TR/WCAG22/">W3C — WCAG 2.2</a> · <a href="https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html">OWASP — File Upload</a>',
     ]) + '</div>'
     + para("إذا استهدف المشروع استخدامًا سريريًا لاحقًا، تحدد متطلبات التحقق والإشراف والنشر بالتعاون مع جهة صحية والجهات المختصة في بلد الاستخدام.", "small")),
]

CSS = '''
@font-face{font-family:Arabic;src:url('assets/NotoSansArabic.ttf')}@font-face{font-family:Latin;src:url('assets/NotoSans.ttf')}
*{box-sizing:border-box}html,body{margin:0;padding:0}body{font-family:Arabic,Latin,sans-serif;color:#233846;background:#d9dfdc;-webkit-print-color-adjust:exact;print-color-adjust:exact}.page{width:794px;height:1123px;position:relative;overflow:hidden;background:#faf9f5;margin:20px auto;padding:40px 52px 62px;break-after:page}.page::before{content:'';position:absolute;top:0;left:0;right:0;height:7px;background:#087d77}.top{display:flex;justify-content:space-between;align-items:center;color:#087d77;font-size:11px;border-bottom:1px solid #dce2df;padding-bottom:10px;margin-bottom:17px}.brand{font-family:Latin;direction:ltr;font-weight:600}h1{font-size:29px;line-height:1.65;margin:0 0 6px;color:#142b39}h2{font-size:20px;line-height:1.8;margin:17px 0 6px;color:#142b39}h3{font-size:15px;margin:0 0 4px;color:#087d77}p{font-size:13px;line-height:1.95;margin:6px 0}.lead{font-size:16px;color:#64747d;line-height:1.9;margin-bottom:12px}.box{background:#fff;border:1px solid #dce2df;border-radius:10px;padding:12px 17px;margin:12px 0}.mint{background:#dceee8}.warm{background:#f5ebd9;border-color:#d2ac6d}.grid{display:grid;grid-template-columns:1fr 1fr;gap:13px}.grid .box{margin:8px 0}.grid p{font-size:12px}ul,ol{padding-right:22px;font-size:13px;line-height:1.95;margin:7px 0}li{padding-right:2px;margin-bottom:4px}table{border-collapse:collapse;width:100%;font-size:11.5px;line-height:1.9;margin:12px 0}th{background:#142b39;color:#fff;text-align:right;font-weight:500}th,td{padding:9px 10px;border:1px solid #dce2df;vertical-align:top}th:first-child,td:first-child{width:21%}tr:nth-child(even) td{background:#edf1ec}.footer{position:absolute;bottom:23px;left:52px;right:52px;border-top:1px solid #dce2df;padding-top:7px;display:flex;justify-content:space-between;color:#64747d;font-size:9px}.footer span:last-child{direction:ltr;unicode-bidi:isolate}.identity{font-size:12px;line-height:2;color:#64747d}.identity b{color:#142b39}.small{font-size:10.5px;line-height:1.9;color:#64747d}.sources li{font-size:10.5px;line-height:1.9;overflow-wrap:anywhere}.sources a{color:#087d77;text-decoration:none}.page:last-child{break-after:auto}@page{size:A4;margin:0}@media print{html,body{background:white}.page{margin:0;width:210mm;height:297mm}}
'''
rendered = []
for index, (section, title, intro, body) in enumerate(pages, 1):
    rendered.append(f'<section class="page"><div class="top"><span>{section}</span><span class="brand">BASIRA STROKE / RAZI UNIVERSITY</span></div><h1>{title}</h1><p class="lead">{intro}</p>{body}<footer class="footer"><span>جامعة الرازي · إشراف الدكتور ابراهيم سنان · مراجعة 26 أكتوبر 2026</span><span>{index:02d} / {len(pages):02d}</span></footer></section>')
(OUT / "Basira_Public_Use_Plan_AR.html").write_text('<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>بصيرة — مذكرة التقدم وخطة الاستخدام العام</title><style>' + CSS + '</style></head><body>' + ''.join(rendered) + '</body></html>', encoding="utf-8")
print(f"Companion memo: {len(pages)} A4 pages")
