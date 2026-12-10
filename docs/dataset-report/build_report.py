"""Build an Arabic RTL data profile from measured local audit results."""
import csv
import html
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent
B = json.loads((OUT / "BHSD_audit.json").read_text(encoding="utf-8"))
I = json.loads((OUT / "ISLES2022_audit.json").read_text(encoding="utf-8"))
STEM = "NeuroStroke_Datasets_Report_AR"
CLASSES = {
    "1": ("نزف فوق الجافية", "Epidural · EDH", "#f59e0b"),
    "2": ("نزف داخل نسيج الدماغ", "Intraparenchymal · IPH", "#ef5b5b"),
    "3": ("نزف داخل البطينات", "Intraventricular · IVH", "#9b72eb"),
    "4": ("نزف تحت العنكبوتية", "Subarachnoid · SAH", "#1cbc9f"),
    "5": ("نزف تحت الجافية", "Subdural · SDH", "#409de6"),
}
SOURCES = {
    1: ("ISLES 2022 — الوصف الأصلي للبيانات", "https://zenodo.org/records/7960856"),
    2: ("BHSD — الورقة الأصلية وتعريف مجموعة النزف", "https://arxiv.org/abs/2308.11298"),
    3: ("BHSD — مستودع المؤلفين وملف الفئات والتقسيم", "https://github.com/White65534/BHSD"),
    4: ("DeepISLES — مرحلة التصوير في مجموعة التدريب، جدول 3", "https://www.nature.com/articles/s41467-025-62373-x"),
    5: ("Grad-CAM — تفسير المناطق المؤثرة في قرار النموذج", "https://arxiv.org/abs/1610.02391"),
}


def num(value):
    return f'<bdi class="num" dir="ltr">{value:,}</bdi>'


def latin(value, klass=""):
    return f'<bdi dir="ltr" class="latin {klass}">{html.escape(str(value))}</bdi>'


def cite(value):
    return f'<a class="cite" href="{SOURCES[value][1]}">[{value}]</a>'


def table(headers, rows):
    return '<table><thead><tr>' + ''.join(f'<th>{item}</th>' for item in headers) + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{item}</td>' for item in row) + '</tr>' for row in rows) + '</tbody></table>'


def card(title, text, klass=""):
    return f'<article class="card {klass}"><h3>{title}</h3><p>{text}</p></article>'


def stats(items):
    return '<div class="stats">' + ''.join(f'<div class="stat"><strong>{num(value)}</strong><span>{label}</span></div>' for value, label in items) + '</div>'


def note(text, klass=""):
    return f'<div class="note {klass}">{text}</div>'


def triptych(stem):
    items = [("original", "الصورة الأصلية"), ("mask", "القناع المرجعي"), ("overlay", "الصورة مع القناع")]
    return '<div class="triptych">' + ''.join(f'<figure><img src="assets/{stem}-{suffix}.png" alt="{label}"><figcaption>{label}</figcaption></figure>' for suffix, label in items) + '</div>'


PAGES = []


def add(title, eyebrow, body, klass="", subtitle=""):
    PAGES.append({"title": title, "eyebrow": eyebrow, "body": body, "class": klass, "subtitle": subtitle})


add("بيانات المشروع وملاءمتها لمتطلبات البحث", "جامعة الرازي · تخصص الذكاء الاصطناعي", f'''
<p class="cover-deck">وصف مبسّط للمجموعات، وأعداد موثّقة للفئات، وأمثلة حقيقية من الصور والأقنعة المرجعية.</p>
<div class="cover-images"><figure><img src="assets/bhsd-2-overlay.png" alt="مثال حقيقي من CT مع القناع المرجعي"><figcaption>{latin('BHSD · CT')} — أنواع النزف داخل الجمجمة</figcaption></figure><figure><img src="assets/isles-overlay.png" alt="مثال حقيقي من DWI مع قناع آفة الإقفار"><figcaption>{latin('ISLES 2022 · MRI')} — آفات السكتة الإقفارية</figcaption></figure></div>
<div class="identity"><p><strong>إعداد:</strong> زياد الزهيري · رياض الحوصلي · طارق ثامر · عبدالرحمن الأنسي · صقر البرش</p><p><strong>إشراف:</strong> الدكتور ابراهيم سنان <span class="date">٢٩ أكتوبر ٢٠٢٦</span></p></div>
{note('الصور مستخرجة من الملفات المحمّلة، والتلوين يوضح الأقنعة المرجعية المرفقة بالبيانات. يعرض التقرير حالة استيفاء الشروط وما يحتاج إلى تثبيت قبل التدريب.')}
''', "cover")

status_rows = [
    ("صور مع أقنعة مرجعية", '<span class="badge good">متوفر</span>', "متاحة في المجموعتين؛ أمثلة الصور في الصفحات التالية."),
    ("أكثر من فئتين مرضيتين", '<span class="badge good">متوفر في BHSD</span>', "خمسة أنواع نزف، وقد يظهر أكثر من نوع في الصورة نفسها."),
    ("فئة واحدة لكل صورة", '<span class="badge pending">يحتاج تحديد المهمة</span>', "البيانات الكاملة تناسب تعدد التسميات؛ اختيار صور أحادية النوع يحتاج بروتوكولًا واضحًا."),
    ("تقسيم على مستوى المريض", '<span class="badge pending">لم يُعتمد بعد</span>', "يلزم تأكيد ربط فحوص BHSD بالمريض ثم تثبيت تقسيم لا يتداخل فيه المرضى."),
    ("تفسير بصري ودلالي", '<span class="badge pending">قابل للتطوير</span>', "الأقنعة متاحة لتقييم التفسير، أما الأنطولوجيا والقواعد فتحتاج تنفيذًا وتحققًا."),
    ("التشخيص المبكر", '<span class="badge pending">غير مثبت حاليًا</span>', "يتطلب تعريفًا زمنيًا وبيانات عن وقت الأعراض والتصوير والعلاج وتقييمًا مناسبًا."),
]
add("مطابقة شروط البحث", "قراءة سريعة", f'''
<p class="lead">البيانات تغطي الصور والأقنعة وتعدد أنواع النزف. لا يصح اعتبار جميع الشروط مكتملة بمجرد التنزيل.</p>
{table(['الشرط', 'الحالة', 'ما يعنيه ذلك'], status_rows)}
{note('النطاق المقترح لـBHSD: تصنيف أنواع النزف وتجزئتها من CT مع تفسير النتائج. تُحفظ ISLES لمهمة مستقلة لتجزئة الإقفار من MRI؛ اختلاف وسيلة التصوير يمنع افتراض دمجهما مباشرة في مصنف واحد.')}
<p class="source-line">خصائص المجموعتين من المصدرين الأصليين، وحالة الاستيفاء مبنية على الفحص المحلي. {cite(1)} {cite(2)}</p>
''')

isles_rows = [(latin(mod), num(250), num(I['native_third_axis_slice_counts_by_modality'][mod])) for mod in ['DWI', 'ADC', 'FLAIR']]
add("ISLES 2022 — صور MRI للسكتة الإقفارية", "المجموعة الأولى", f'''
{stats([(250, 'حالة بمُعرّف مستقل'), (750, 'صورة MRI حجمية'), (250, 'قناع مرجعي')])}
<div class="cols"><section><h2>محتوى الصور</h2>{table(['التسلسل', 'الحجوم', 'شرائح المحور الثالث'], isles_rows)}<p class="small">أعداد الشرائح محسوبة من الأبعاد الأصلية قبل المعالجة، ولا تمثل مرضى إضافيين أو صورًا متوافقة مكانيًا بين جميع التسلسلات.</p></section>
<section><h2>توزيع وسم الآفة</h2>{table(['حالة القناع', 'الحالات', 'حجوم MRI'], [("يحتوي آفة", num(247), num(741)), ("قناع فارغ", num(3), num(9)), ("المجموع", num(250), num(750))])}<p class="small">عدد الأقنعة مساوي لعدد الحالات. الصور المشتقة PNG وعددها 250 ليست حالات جديدة.</p></section></div>
{note('المهمة الأصلية تجزئة آفة الإقفار: القناع يميز الآفة والخلفية. DWI وADC وFLAIR تسلسلات تصوير وليست ثلاث فئات مرضية. القناع الفارغ لا يثبت أن المريض سليم.')}
<p class="source-line">فحص محلي لملفات المجموعة، مع وصفها الأصلي. {cite(1)} مجموعة التدريب موصوفة بصور بعد العلاج؛ لا تثبت وحدها الكشف المبكر قبل التدخل. {cite(4)}</p>
''')

ie = I['example']
add("مثال حقيقي — صورة DWI وقناع الآفة", "ISLES 2022 · قراءة القناع", f'''
<p class="lead">نفس الحالة ونفس المقطع في المشاهد الثلاثة، لتوضيح علاقة الصورة الطبية بوسم الآفة.</p>
{triptych('isles')}
<div class="cols">{card('كيف تُقرأ الصورة؟', 'الصورة الأصلية تعرض شدة الإشارة، والقناع يحدد مواضع الآفة الموسومة. التراكب الملون يساعد على مراجعة الحدود فوق الصورة نفسها.')}{card('ما الذي تثبته؟', 'وجود مرجع مكاني يمكن استخدامه لتدريب التجزئة وتقييمها. هذه أقنعة مرجعية من البيانات وليست تنبؤات نموذج أو خرائط Grad-CAM.')}</div>
<p class="file-line">الحالة: {latin(ie['subject_id'])} · المقطع: {num(ie['slice_index_zero_based'] + 1)} · تباين مضبوط للعرض.</p>
''', "example")

class_rows = []
for key, (name, english, color) in CLASSES.items():
    class_rows.append((f'<span class="swatch" style="background:{color}"></span>{name}', num(B['class_volume_counts'][key]), num(B['class_axial_slice_counts'][key]), num(B['class_single_label_axial_slice_counts'][key])))
add("BHSD — خمسة أنواع نزف موثّقة بالأقنعة", "المجموعة الثانية", f'''
{stats([(B['image_volumes'], 'فحص CT حجمي'), (B['mask_volumes'], 'قناع متعدد الفئات'), (B['axial_slice_count'], 'شريحة في الحجوم المحمّلة')])}
{table(['نوع النزف', 'حجوم تحتوي النوع', 'شرائح تحتوي النوع', 'شرائح بهذا النوع وحده'], class_rows)}
{note(f"الأعداد مأخوذة من الأقنعة الأصلية. تتداخل أعمدة «تحتوي النوع» لأن {num(B['multiple_label_volumes'])} فحصًا يحمل أكثر من نوع؛ فلا تجمع أعداد الفئات باعتبارها مرضى مستقلين. الخلفية ليست فئة مرضية سادسة.")}
<div class="cols compact">{card('ما عدد الصور؟', f"لدينا {num(192)} صورة حجمية و{num(192)} قناعًا. عدد المرضى الفعلي لا يُستنتج من عدد الحجوم دون ربط موثق للمُعرّفات.")}{card('نتيجة فحص التوافق المكاني', f"تطابقت ترويسات الصورة والقناع في {num(B['image_mask_geometry_matches'])} زوجًا. توجد {num(len(B['image_mask_geometry_issues']))} أزواج تحتاج مراجعة الإحداثيات قبل التدريب؛ لم تُستخدم في الصور التوضيحية.")}</div>
<p class="source-line">الفئات وأصل الوسوم من BHSD؛ الأعداد أعلاه حُسبت من النسخة المحلية. {cite(2)} {cite(3)}</p>
''', "dense")

for key, (name, english, color) in CLASSES.items():
    example = B['samples'][key]
    add(name, f"BHSD · مثال الفئة {key}", f'''
<div class="class-meta"><span class="class-chip" style="border-color:{color};color:{color}">{latin(english)}</span><span>رمز الفئة في القناع: {num(int(key))}</span></div>
{triptych('bhsd-' + key)}
<div class="cols">{card('القناع المعروض', f'اللون يحدد وسم «{name}» في هذا المقطع، وفق تعريف الفئة في البيانات. يُعرض هذا النوع وحده لسهولة القراءة؛ القناع المرجعي قد يتضمن أنواعًا أخرى في مقاطع مختلفة.')}{card('مدى وجود هذه الفئة في المجموعة', f"تظهر في {num(B['class_volume_counts'][key])} حجمًا و{num(B['class_axial_slice_counts'][key])} شريحة. منها {num(B['class_single_label_axial_slice_counts'][key])} شريحة موسومة بهذا النوع دون أنواع نزف أخرى.")}</div>
<p class="file-line">ملف المصدر: {latin(example['file'])}<br>المقطع: {num(example['slice_index_zero_based'] + 1)} · صورة وقناع متطابقان في الأبعاد والإحداثيات · تباين مضبوط للعرض.</p>
''', "example")

add("تعريف التصنيف ومنع تسرب بيانات المرضى", "ما يجب تثبيته قبل التدريب", f'''
<div class="cols"><section><h2>هل كل صورة لها فئة واحدة؟</h2>
{table(['الحالة في BHSD', 'عدد الشرائح'], [('لا توجد آفة نزف موسومة في الشريحة', num(B['unlabeled_axial_slices'])), ('نوع نزف واحد', num(B['single_label_axial_slices'])), ('أكثر من نوع نزف', num(B['multiple_label_axial_slices']))])}
<p class="small">الفحوص الكاملة: {num(B['single_label_volumes'])} فحصًا أحادي النوع و{num(B['multiple_label_volumes'])} متعدد الأنواع. جميع الأقنعة الحجمية في الجزء المحمّل غير فارغة. الشريحة الخالية من الوسم لا تساوي مريضًا سليمًا.</p>
{note('المسار المناسب للبيانات الكاملة هو التصنيف متعدد التسميات. إذا كان المطلوب فئة واحدة لكل صورة، يجب توثيق اختيار الصور أحادية النوع واستبعاد التداخل دون تغيير قسم المريض.', 'soft')}
</section><section><h2>التقسيم بالمريض فقط</h2>
<ol class="steps"><li>تأكيد العلاقة بين مُعرّف المريض والفحوص التابعة له.</li><li>إنشاء قوائم المرضى أولًا ثم توزيع جميع فحوص المريض في قسم واحد.</li><li>استخراج الشرائح والتعزيز بعد التقسيم؛ جميع المشتقات تبقى مع المريض.</li><li>فحص تداخل المُعرّفات والتكرار، وحجز الاختبار عن اختيار الإعدادات.</li></ol>
<p class="small">التقسيم المنشور في JSON: {num(96)} حجمًا للتدريب و{num(96)} للاختبار. لم يُنشأ تقسيم تدريب جديد في هذا التقرير.</p>
{note(f"رُصدت {num(B['candidate_filename_groups'])} بادئة اسم مختلفة لـ{num(192)} حجمًا، وبادئة واحدة مكررة مرتين. لم تتداخل البوادئ بين قائمتي المصدر، لكن هذا لا يثبت وحده أنها مُعرّفات مرضى؛ يلزم تأكيد الربط.", 'soft')}
</section></div>
<p class="source-line">أعداد الشرائح والتداخل وفحص الأسماء من التدقيق المحلي؛ التقسيم المنشور من ملف المجموعة. {cite(3)}</p>
''')

reference_rows = ''.join(f'<li><a href="{url}">[{index}] {title}</a></li>' for index, (title, url) in SOURCES.items())
add("التفسير البصري والدلالي وحدود الاستنتاج", "من الصورة إلى شرح مفهوم", f'''
<div class="cols">{card('Grad-CAM: لماذا اختار النموذج هذه الفئة؟', f'تُطبق على هدف محدد في النموذج لإظهار المناطق المؤثرة في قراره. الأقنعة المرجعية تساعد على تقييم موضع التفسير، ولا تعني أن خريطة الانتباه قناع دقيق أو تشخيص معتمد. {cite(5)}')}{card('Neuro-Symbolic وOntology-Guided Mapping', 'مسار مقترح: استخراج خصائص من قناع التنبؤ، وربطها بمفاهيم تشريحية موثقة، ثم تطبيق قواعد قابلة للمراجعة لإنتاج شرح. يتطلب أطلسًا ومحاذاة صحيحة وقاعدة معرفة وتقييمًا؛ هذه ليست مكونات جاهزة داخل الأرشيفين.')}</div>
{note('شرط التشخيص المبكر ما زال غير مثبت: يلزم تحديد المقصود بـ«مبكر» وربطه بوقت الأعراض والتصوير والعلاج، ثم تقييم النموذج على حالات مناسبة لذلك. صغر الآفة وحده لا يثبت أنها مبكرة.', 'pending-note')}
<h2>المصادر وطريقة إعداد التقرير</h2>
<ul class="references">{reference_rows}</ul>
<p class="method">الجداول العددية ناتجة عن قراءة النسخ المحلية من NIfTI والأقنعة بتاريخ ٢٩ أكتوبر ٢٠٢٦. أعداد الأنواع مأخوذة من وجود الرمز في القناع، وليست تشخيصات مستقلة جديدة. حُفظت أسماء ملفات الأمثلة ومواضع المقاطع في سجل مصدر الصور. الصور هنا حقيقية، والتلوين يعرض الوسوم المرجعية المرفقة.</p>
''')

assert len(PAGES) == 12
assert sum(B['class_single_label_axial_slice_counts'].values()) == B['single_label_axial_slices']

CSS = r'''
@font-face{font-family:Arabic;src:url('assets/NotoSansArabic.ttf')}@font-face{font-family:Latin;src:url('assets/NotoSans.ttf')}
*{box-sizing:border-box}html,body{padding:0;margin:0}body{font-family:Arabic,Latin,sans-serif;background:#e3ebee;color:#183548;-webkit-print-color-adjust:exact;print-color-adjust:exact}a{color:#087e7a;text-decoration:none}bdi{unicode-bidi:isolate}.latin,.num{font-family:Latin,Arabic,sans-serif}.page{width:1280px;height:905px;margin:20px auto;background:#f8fafb;position:relative;padding:32px 50px 62px;overflow:hidden;break-after:page}.page:before{content:'';position:absolute;top:0;left:0;right:0;height:5px;background:#07877f}.page:last-child{break-after:auto}.top{display:flex;justify-content:space-between;align-items:center;color:#0b827b;font-size:13px;line-height:1.8;margin-bottom:10px}.brand{font-family:Latin;font-size:12px;letter-spacing:1px;direction:ltr}.eyebrow{font-size:14px;color:#66818d;margin:0 0 5px}h1{font-size:34px;line-height:1.6;margin:0 0 17px;color:#173747}h2{font-size:23px;line-height:1.7;margin:12px 0 10px}h3{font-size:20px;line-height:1.7;margin:0 0 8px;color:#087d77}p{font-size:19px;line-height:1.9;margin:0 0 12px}.lead{font-size:21px;line-height:1.8;margin:0 0 18px}.cols{display:grid;grid-template-columns:1fr 1fr;gap:20px;margin:15px 0}.card{background:white;border:1px solid #d8e4e9;border-radius:12px;padding:16px 19px}.card p{margin:0;font-size:18px;line-height:1.85}.note{padding:15px 20px;border-radius:10px;border-right:4px solid #05867e;background:#e6f2ee;color:#24525a;font-size:18px;line-height:1.85;margin:16px 0}.note.soft{border-right-width:3px;background:#edf3f5;font-size:17px;padding:12px 15px}.note.pending-note{background:#faf1df;border-color:#c19746;color:#65502c}.small{font-size:16px;line-height:1.85;color:#52707e;margin:10px 0}.source-line{font-size:13px;line-height:1.9;color:#68828d;margin:12px 0 0}.cite{font-family:Latin;font-size:13px;white-space:nowrap}.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:17px;margin:8px 0 20px}.stat{background:white;border:1px solid #d8e5e9;border-radius:12px;padding:12px 19px;display:flex;flex-direction:column}.stat strong{font-size:35px;line-height:1.45;color:#09817a}.stat span{font-size:17px;color:#53717e}table{width:100%;border-collapse:separate;border-spacing:0;border:1px solid #d5e1e7;border-radius:11px;overflow:hidden;background:white;font-size:18px;line-height:1.8}th{background:#173747;color:white;font-size:17px;font-weight:600;padding:11px 14px;text-align:right}td{padding:12px 14px;border-bottom:1px solid #e3ebee;vertical-align:middle}tr:last-child td{border-bottom:0}tbody tr:nth-child(even) td{background:#f1f6f7}.badge{display:inline-block;padding:4px 10px;border-radius:7px;font-size:15px;white-space:nowrap}.good{background:#e0f1e9;color:#107763}.pending{background:#f7edd7;color:#8d682b}.swatch{display:inline-block;width:13px;height:13px;border-radius:4px;margin-left:9px}.footer{position:absolute;bottom:19px;right:50px;left:50px;display:flex;justify-content:space-between;align-items:center;border-top:1px solid #d5e1e7;padding-top:8px;color:#6c8791;font-size:11px;line-height:1.8}.cover h1{font-size:42px;margin-top:12px;margin-bottom:8px}.cover-deck{font-size:21px;margin-bottom:18px}.cover-images{display:grid;grid-template-columns:1fr 1fr;gap:22px}.cover-images figure{margin:0;padding:13px 13px 8px;border-radius:13px;border:1px solid #d3e1e5;background:white}.cover-images img{display:block;width:100%;height:292px;object-fit:contain;background:#050a11;border-radius:8px}.cover-images figcaption{font-size:16px;text-align:center;line-height:1.8;padding-top:7px}.identity{background:#fff;border:1px solid #d6e3e7;border-radius:12px;margin:20px 0 0;padding:17px 21px}.identity p{font-size:18px;margin:0 0 6px}.identity p:last-child{margin:0}.date{float:left;color:#61818b;font-size:15px}.cover .note{margin-top:18px}.triptych{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin:17px 0}.triptych figure{margin:0;background:#fff;border:1px solid #d6e2e8;border-radius:11px;overflow:hidden}.triptych img{display:block;width:100%;height:350px;object-fit:contain;background:#050a11}.triptych figcaption{text-align:center;font-size:19px;padding:9px 5px;color:#28505c}.example .cols{margin:17px 0 9px}.example .card{padding:15px 18px}.example .card p{font-size:18px}.example .card h3{font-size:20px}.file-line{font-size:13px;line-height:1.9;color:#597681;margin-top:9px;overflow-wrap:anywhere}.class-meta{display:flex;justify-content:space-between;align-items:center;font-size:16px;margin-bottom:10px;color:#5a7683}.class-chip{display:inline-block;border:1px solid;padding:5px 12px;border-radius:20px;font-size:17px;font-weight:600}.compact{gap:17px;margin:11px 0}.compact .card{padding:12px 16px}.compact .card h3{font-size:18px;margin-bottom:4px}.compact .card p{font-size:16px;line-height:1.75}.steps{font-size:19px;line-height:1.95;margin:0;padding-right:27px}.steps li{padding-right:5px;margin-bottom:8px}.references{list-style:none;padding:0;margin:8px 0}.references li{font-size:16px;line-height:1.9;margin-bottom:7px;padding-bottom:6px;border-bottom:1px solid #e0e8ec}.references li:last-child{border-bottom:0}.method{font-size:15px;line-height:1.9;color:#57717c;margin-top:15px}@page{size:A4 landscape;margin:0}@media print{html,body{background:white}.page{margin:0;width:1280px;height:905px;zoom:.8769}}
'''

CSS += r'''
.triptych img{height:320px}.example .file-line{font-size:12px;line-height:1.8}.dense td{padding:8px 14px}.dense .stats{margin-bottom:12px}.dense .stat{padding:8px 19px}.dense .note{padding:10px 18px;margin:10px 0}.dense .source-line{margin-top:7px}
'''
sections = []
for index, page in enumerate(PAGES, 1):
    sections.append(f'''<section class="page {page['class']}" data-page="{index}"><header class="top"><span>{page['eyebrow']}</span><span class="brand">NEUROSTROKE AI / DATASET REPORT</span></header><h1>{page['title']}</h1><main>{page['body']}</main><footer class="footer"><span>جامعة الرازي · الذكاء الاصطناعي · ملف توصيف البيانات</span><bdi dir="ltr" class="num">{index:02d} / {len(PAGES):02d}</bdi></footer></section>''')
document = '<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>NeuroStroke AI — توصيف بيانات المشروع</title><style>' + CSS + '</style></head><body>' + ''.join(sections) + '</body></html>'
(OUT / f"{STEM}.html").write_text(document, encoding="utf-8")
(OUT / "report-pages.json").write_text(json.dumps([{key: value for key, value in page.items() if key != 'body'} for page in PAGES], ensure_ascii=False, indent=2) + '\n', encoding="utf-8")
with (OUT / "BHSD_class_counts.csv").open("w", encoding="utf-8-sig", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(["label", "name", "volumes_containing_type", "slices_containing_type", "single_type_slices", "single_type_volumes"])
    for key in CLASSES:
        writer.writerow([key, B['class_names'][key], B['class_volume_counts'][key], B['class_axial_slice_counts'][key], B['class_single_label_axial_slice_counts'][key], B['class_single_label_volume_counts'][key]])
print(json.dumps({"pages": len(PAGES), "html": f"{STEM}.html", "image_source": "actual_local_NIfTI_and_reference_masks"}))
