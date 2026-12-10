"""Create a data-selection brief with verified facts and clearly marked gaps."""
import html
import json
from pathlib import Path
import re

OUT = Path(__file__).resolve().parent
B = json.loads((OUT / "BHSD_audit.json").read_text(encoding="utf-8"))
I = json.loads((OUT / "ISLES2022_audit.json").read_text(encoding="utf-8"))
C = json.loads((OUT / "BHSD_single_class_candidate/candidate_summary.json").read_text(encoding="utf-8"))
STEM = "Supervisor_Dataset_Selection_AR"
CLASSES = {
    "1": ("نزف فوق الجافية", "Epidural · EDH", "#f59e0b"),
    "2": ("نزف داخل نسيج الدماغ", "Intraparenchymal · IPH", "#ef5b5b"),
    "3": ("نزف داخل البطينات", "Intraventricular · IVH", "#9b72eb"),
    "4": ("نزف تحت العنكبوتية", "Subarachnoid · SAH", "#1cbc9f"),
    "5": ("نزف تحت الجافية", "Subdural · SDH", "#409de6"),
}
SOURCES = {
    1: ("ISLES 2022 — المستودع الأصلي ووصف البيانات", "https://zenodo.org/records/7960856"),
    2: ("BHSD — الورقة العلمية الأصلية", "https://arxiv.org/abs/2308.11298"),
    3: ("BHSD — تعريف الفئات والتقسيم المنشور لدى المؤلفين", "https://github.com/White65534/BHSD/blob/main/dataset.json"),
    4: ("BHSD — ملفات الجزء المحمّل من مستودع البيانات", "https://huggingface.co/datasets/Wendy-Fly/BHSD/tree/main"),
    5: ("ISLES 2022 — وصف التصوير ومراجعة الأقنعة", "https://www.nature.com/articles/s41597-022-01875-5"),
    6: ("DeepISLES — توقيت تصوير التدريب والاختبار، جدول 3", "https://www.nature.com/articles/s41467-025-62373-x"),
    7: ("RSNA — وصف المصدر الأصلي لصور النزف الحاد", "https://atlas.rsna.org/cards/bd41bbe2-f161-4c19-841c-85d8b645e306"),
}


def num(value):
    return f'<bdi class="num" dir="ltr">{value:,}</bdi>'


def latin(value):
    return f'<bdi class="latin" dir="ltr" style="white-space:nowrap">{html.escape(str(value))}</bdi>'


def cite(number):
    return f'<a class="cite" href="{SOURCES[number][1]}">[{number}]</a>'


def table(headers, rows):
    return '<table><thead><tr>' + ''.join(f'<th>{value}</th>' for value in headers) + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{value}</td>' for value in row) + '</tr>' for row in rows) + '</tbody></table>'


def card(title, body):
    return f'<article class="card"><h3>{title}</h3><p>{body}</p></article>'


def note(text, kind=""):
    return f'<div class="note {kind}">{text}</div>'


def stats(items):
    return '<div class="stats">' + ''.join(f'<div class="stat"><strong>{num(value)}</strong><span>{label}</span></div>' for value, label in items) + '</div>'


def triptych(stem):
    parts = [("original", "الصورة الأصلية"), ("mask", "القناع المرجعي"), ("overlay", "الصورة مع القناع")]
    return '<div class="triptych">' + ''.join(f'<figure><img src="assets/{stem}-{suffix}.png" alt="{title}"><figcaption>{title}</figcaption></figure>' for suffix, title in parts) + '</div>'


PAGES = []


def add(title, body, klass="", eyebrow="مرحلة اختيار البيانات"):
    PAGES.append({"title": title, "body": body, "class": klass, "eyebrow": eyebrow})


add("مجموعات البيانات المرشحة للدراسة", f'''
<p class="cover-deck">عرض خصائص مجموعتي {latin('ISLES 2022')} و{latin('BHSD')} ومميزاتهما، وتوزيع الوسوم، وأمثلة حقيقية، وصلتهما بالتشخيص المبكر؛ لمراجعة اختيار البيانات مع المشرف.</p>
<div class="cover-images"><figure><img src="assets/bhsd-2-overlay.png" alt="صورة CT حقيقية وقناع النزف المرجعي"><figcaption>{latin('BHSD · CT')} — أنواع النزف داخل الجمجمة</figcaption></figure><figure><img src="assets/isles-overlay.png" alt="صورة MRI حقيقية وقناع الآفة المرجعي"><figcaption>{latin('ISLES 2022 · MRI')} — آفات السكتة الإقفارية</figcaption></figure></div>
<div class="identity"><p><strong>جامعة الرازي · تخصص الذكاء الاصطناعي</strong></p><p><strong>إعداد:</strong> زياد الزهيري · رياض الحوصلي · طارق ثامر · عبدالرحمن الأنسي · صقر البرش</p><p><strong>إشراف:</strong> الدكتور ابراهيم سنان <span class="date">٢٩ أكتوبر ٢٠٢٦</span></p></div>
{note('المعلومات العددية مأخوذة من ملفات البيانات المحمّلة، وأسماء الفئات من تعريف المصدر. الصور حقيقية، والتلوين يوضح مواضع الأقنعة المرجعية المرفقة.')}
''', "cover", "جامعة الرازي · تخصص الذكاء الاصطناعي")

overview = [
    ("نوع التصوير", latin('MRI'), latin('CT')),
    ("موضوع الوسم", "آفات السكتة الدماغية الإقفارية", "خمسة أنواع من النزف داخل الجمجمة"),
    ("صور حجمية في الجزء المحمّل", num(750), num(192)),
    ("الأقنعة المرجعية", num(250), num(192)),
    ("الحالات / المرضى", "250 حالة بحسب وصف المصدر", "192 فحصًا؛ عدد المرضى لم يُوثق من الملفات المتاحة"),
    ("الفئات المرضية الموسومة", "نوع آفة واحد؛ الخلفية ليست مرضًا ثانيًا", "خمسة أنواع؛ قد يجتمع أكثر من نوع في الفحص"),
    ("صيغة الملفات", latin('NIfTI'), latin('NIfTI')),
]
add("مقارنة موجزة بين المجموعتين", f'''
<p class="lead">حجم الصورة ثلاثية الأبعاد يضم عدة شرائح. عدد الصور أو الشرائح لا يساوي بالضرورة عدد المرضى.</p>
{table(['البند', latin('ISLES 2022'), latin('BHSD')], overview)}
{note('القناع المرجعي ملف يحدد مواضع الآفة على مستوى الفوكسل داخل الصورة الحجمية. وعند عرض مقطع ثنائي الأبعاد تظهر هذه المواضع كوسم على مستوى البكسل.')}
<p class="source-line">وصف المجموعتين من المصدرين الأصليين، وأعداد الملفات من فحص النسختين المحمّلتين. {cite(1)} {cite(2)}</p>
''')

add("مميزات البيانات المتاحة وقيمتها للدراسة", f'''
<p class="lead">تتوفر صور طبية حجمية وأقنعة مرجعية قابلة للتتبّع. وتختلف فائدة كل مجموعة بحسب نوع التصوير والمهمة البحثية.</p>
<div class="cols strengths-grid"><section class="strength-panel"><h2>{latin('BHSD')} — تصنيف أنواع النزف</h2><ul class="plain-list">
<li><strong>خمسة أنواع مرضية:</strong> وسوم واضحة تتجاوز التصنيف الثنائي، مع تمثيل حالات تتداخل فيها الأنواع. {cite(2)}</li>
<li><strong>مراجعة طبية للأقنعة:</strong> أعدّ الوسوم خبيران في التصوير وراجعها اختصاصي أشعة معتمد، بحسب الورقة الأصلية. {cite(2)}</li>
<li><strong>سياق حجمي:</strong> ملفات {latin('NIfTI')} تحفظ تتابع المقاطع، وتسمح بدراسة الآفة عبر الشرائح بدل صورة منفردة.</li>
<li><strong>مرجع للتفسير المكاني:</strong> الأقنعة تتيح مقارنة المناطق المؤثرة في القرار بموضع النزف المرجعي؛ صحة التفسير تحتاج قياسًا مستقلًا.</li>
<li><strong>عينة تصنيف محددة:</strong> {num(C['single_label_candidate_slices'])} شريحة مرشحة بخمس فئات، مع اسم الملف والمقطع والوسم لكل مثال.</li>
</ul></section><section class="strength-panel"><h2>{latin('ISLES 2022')} — تحديد آفة الإقفار</h2><ul class="plain-list">
<li><strong>ثلاثة تسلسلات للحالة:</strong> {latin('DWI')} و{latin('ADC')} و{latin('FLAIR')} تتيح دراسة معلومات تصويرية متكاملة. {cite(1)}</li>
<li><strong>أقنعة راجعها مختصون:</strong> مرجع لحدود آفات الإقفار، بعد تصحيح ومراجعة طبية متعددة المراحل. {cite(5)}</li>
<li><strong>تنوع واقعي:</strong> مجموعة التدريب من مركزين وبأجهزة وإعدادات مختلفة؛ يفيد ذلك في دراسة تأثر النتائج باختلاف التصوير. {cite(5)} {cite(6)}</li>
<li><strong>تباين الآفات:</strong> اختلاف الأحجام والعدد والمواضع يتيح تقييم الآفات الصغيرة والمتعددة، مع مراعاة صعوبة هذه الحالات. {cite(5)}</li>
<li><strong>ربط على مستوى الحالة:</strong> لكل حالة مُعرّف يجمع تسلسلاتها وقناعها، مما يساعد على إبقاء مشتقات الحالة في القسم نفسه.</li>
</ul></section></div>
{note('الأقنعة وأسماء الأنواع أساس مناسب لدراسة التفسير البصري وربط النوع بالمفهوم التشريحي. وسوم مناطق الدماغ التفصيلية والأنطولوجيا والقواعد الدلالية ليست مرفقة جاهزة، وتحتاج مرجعًا إضافيًا وتحققًا.')}
''', "strengths")

add("ISLES 2022 — الوصف ومثال من البيانات", f'''
{stats([(250, 'حالة بحسب المصدر'), (750, 'صورة MRI حجمية'), (250, 'قناع مرجعي')])}
<div class="cols isles-summary"><section><h2>تسلسلات التصوير</h2><p>لكل حالة تسلسلات {latin('DWI')} و{latin('ADC')} و{latin('FLAIR')}؛ عدد الحجوم لكل تسلسل {num(250)}. هذه أنواع تصوير للحالة نفسها وليست فئات مرضية.</p></section><section>{table(['حالة القناع', 'الحالات', 'صور MRI الحجمية'], [('آفة موسومة', num(247), num(741)), ('قناع فارغ', num(3), num(9))])}</section></div>
{triptych('isles')}
<p class="small">المثال من الحالة {latin(I['example']['subject_id'])}، المقطع {num(I['example']['slice_index_zero_based'] + 1)} من صورة DWI؛ الصورة والقناع لنفس المقطع.</p>
{note('فئات القناع هي آفة وخلفية. القناع الفارغ لا يكفي وحده لاعتبار الحالة «سليمة». لا تتضمن هذه الوسوم تصنيفًا إلى ثلاثة أمراض أو أكثر.')}
<p class="source-line">المصدر: وصف ISLES، مع حصر الأقنعة في النسخة المحلية. {cite(1)}</p>
''', "isles-profile")

class_rows = []
for key, (name, english, color) in CLASSES.items():
    class_rows.append((f'<span class="swatch" style="background:{color}"></span>{name}', num(B['class_volume_counts'][key]), num(B['class_axial_slice_counts'][key]), num(B['class_single_label_axial_slice_counts'][key])))
add("BHSD — أعداد الفئات في الجزء المحمّل", f'''
{stats([(192, 'فحص CT حجمي'), (192, 'قناع مرجعي'), (6404, 'شرائح في الحجوم المحمّلة')])}
{table(['نوع النزف', 'حجوم تحتوي النوع', 'شرائح تحتوي النوع', 'شرائح بهذا النوع وحده'], class_rows)}
{note(f"التعداد مستخرج من الأقنعة. يوجد {num(49)} فحصًا بنوع واحد و{num(143)} بأكثر من نوع؛ لذلك لا تُجمع أعداد الأنواع باعتبارها فئات مستقلة أو أعداد مرضى.")}
<div class="cols compact">{card('معنى العمود الأخير', 'عدد الشرائح التي تحتوي هذا النوع من النزف دون نوع نزف آخر في القناع. هذا حصر للوسوم المتاحة، وليس تقسيمًا نهائيًا للدراسة.')}{card('ملاحظة من فحص الملفات', 'رُصد اختلاف في معلومات الإحداثيات بين الصورة والقناع لأربعة أزواج، رغم تطابق الأبعاد. تحتاج مراجعة قبل اعتمادها ضمن العينة النهائية؛ لم تُستخدم في أمثلة التقرير.')}</div>
<p class="source-line">الأنواع حسب ملف الفئات الرسمي. الشرائح محسوبة على المحور الثالث للأقنعة دون إعادة تشكيل. الحصر يشمل الجزء المحمّل كاملًا. {cite(2)} {cite(3)} {cite(4)}</p>
''', "dense")


def example_row(key):
    name, english, color = CLASSES[key]
    example = B['samples'][key]
    return f'''<section class="example-row"><div class="row-heading"><h2><span class="swatch" style="background:{color}"></span>{name}</h2>{latin(english)}</div>{triptych('bhsd-' + key)}<p class="file-line">المصدر: {latin(example['file'])} · المقطع {num(example['slice_index_zero_based'] + 1)} · رمز الوسم {num(int(key))}</p></section>'''


for keys, title in [(('1', '2'), "أمثلة BHSD — فوق الجافية وداخل النسيج"), (('3', '4'), "أمثلة BHSD — البطينات وتحت العنكبوتية")]:
    add(title, ''.join(example_row(key) for key in keys), "double-examples")

example = B['samples']['5']
add("مثال BHSD — نزف تحت الجافية", f'''
<div class="class-meta"><span class="class-chip" style="color:#409de6;border-color:#409de6">{latin('Subdural · SDH')}</span><span>رمز الفئة في القناع: {num(5)}</span></div>
{triptych('bhsd-5')}
<div class="cols">{card('قراءة المثال', 'الصورة الأصلية والقناع والتراكب تمثل المقطع نفسه. اللون الأزرق يعرض مواضع النوع الخامس كما وُسمت في المصدر.')}{card('عدد الصور التي تحمل هذا الوسم', f"يظهر في {num(B['class_volume_counts']['5'])} حجمًا و{num(B['class_axial_slice_counts']['5'])} شريحة، منها {num(B['class_single_label_axial_slice_counts']['5'])} شريحة بهذا النوع وحده.")}</div>
<p class="file-line">المصدر: {latin(example['file'])} · المقطع {num(example['slice_index_zero_based'] + 1)}<br>في جميع الأمثلة ضُبط التباين للعرض؛ مواضع الوسوم مأخوذة من الأقنعة المرفقة.</p>
''', "example")

candidate_rows = [(name, num(C['class_slice_counts'][key])) for key, (name, english, color) in CLASSES.items()]
candidate_rows.append(("المجموع", num(C['single_label_candidate_slices'])))
add("عينة مرشحة لتصنيف كل شريحة إلى نوع واحد", f'''
<p class="lead">يوجد خيار محدد من البيانات الحالية: تصنيف نوع النزف في الشرائح الموسومة بنوع واحد فقط. هذا تعريف مرشح للعينة، ولم يُعتمد تقسيمها أو نطاقها النهائي بعد.</p>
<div class="cols"><section>{table(['الفئة المرجعية', 'الشرائح المرشحة'], candidate_rows)}</section><section><h2>كيف حُددت العينة؟</h2><ol class="steps"><li>استبعاد أربعة أزواج تحتاج مراجعة الإحداثيات.</li><li>حصر الشرائح في الحجوم الـ{num(C['considered_volumes'])} المتبقية.</li><li>اختيار الشريحة إذا احتوى قناعها رمز نوع نزف واحدًا.</li><li>استبعاد الأقنعة الفارغة وتداخل الأنواع من هذه المهمة.</li></ol><p class="small">حُفظ اسم كل ملف ورقم كل مقطع وفئته في قائمة قابلة للمراجعة. لم تُعدّل الصور أو الأقنعة.</p></section></div>
{note('نطاق هذه العينة هو التفريق بين أنواع النزف الخمسة داخل الشرائح المختارة. لا تتضمن فئة «سليم» أو «مشتبه»، ولا تمثل تقييمًا لفحص عام قد يكون طبيعيًا أو متعدد الأنواع.')}
<p class="source-line">الأعداد من فحص الوسوم المحلية بعد الاستبعاد، وليست تقسيمًا للتدريب والاختبار. جميع الشرائح التابعة للمريض يجب أن تبقى في قسم واحد عند تأكيد مُعرّفات المرضى.</p>
''', "candidate")

add("صلة البيانات بالتشخيص المبكر", f'''
<p class="lead">المتاح يدعم دراسة التعرف على الآفة ونوعها من الصورة. وإثبات الكشف في وقت مبكر من بدء الأعراض يتطلب توثيق توقيت التصوير وتقييمًا على تلك المرحلة.</p>
<section class="early-panel"><h2>{latin('BHSD · CT')} — التعرف على النزف الموجود ونوعه</h2><p>تستند المجموعة إلى صور {latin('RSNA')} الخاصة بكشف النزف داخل الجمجمة، التي يصف مصدرها النزف الحاد. وتوفر النسخة المحمّلة خمسة أنواع وأقنعة مكانية؛ وهذا يدعم دراسة تصنيف نوع النزف وتحديد موضعه. {cite(2)} {cite(7)}</p><p class="small"><strong>حدود التوثيق:</strong> لم يُثبت من الملفات المحمّلة وقت بدء الأعراض بالنسبة للتصوير لكل فحص؛ لذلك لا تُنسب إليها نافذة زمنية مبكرة محددة أو قدرة على التنبؤ قبل الأعراض.</p></section>
<section class="early-panel"><h2>{latin('ISLES 2022 · MRI')} — تسلسلات مرتبطة بتقييم السكتة الحادة</h2><p>قد تظهر تغيرات الانتشار في {latin('DWI')} و{latin('ADC')} مبكرًا، بينما تتأخر تغيرات {latin('FLAIR')}؛ وتشرح ورقة البيانات صلة اختلاف الإشارات بتقدير المرحلة الزمنية. وجود هذه التسلسلات يتيح دراستها، ولا يحدد وحده وقت بداية السكتة. {cite(5)}</p><p class="small"><strong>توقيت الجزء المتاح:</strong> يصنف جدول 3 في دراسة {latin('DeepISLES')} حالات التدريب الـ{num(250)} بأنها تحت حادة وبعد علاج إعادة التروية. أما الـ{num(50)} حالة قبل التدخل فتقع ضمن الاختبار المحجوب، وليست في النسخة المحمّلة. {cite(6)}</p></section>
{note('<strong>هدف مناسب للبيانات الحالية:</strong> «دعم التعرف الآلي على أنواع النزف داخل الجمجمة وتحديد مواضعها من صور CT، مع تفسير بصري ودلالي». اعتماد وصف «التشخيص المبكر» يتوقف على تعريف المقصود وتوافر الدليل الزمني المطلوب؛ لا توجد نتائج نموذج تثبته في هذا الملف.')}
''', "early-evidence")

requirements = [
    ("صور مع أقنعة أو وسم مكاني", "توجد صور وأقنعة مرجعية في المجموعتين.", '<span class="badge good">موثق</span>'),
    ("أكثر من فئتين مرضيتين", "BHSD توفر خمسة أنواع نزف، مع تداخل بعض الأنواع.", '<span class="badge good">موثق في BHSD</span>'),
    ("فئة واحدة لكل صورة", "حُددت عينة مرشحة من 1,442 شريحة بخمس فئات بعد استبعاد تداخل الأنواع والأزواج الأربعة؛ أعدادها في صفحة العينة المرشحة.", '<span class="badge good">عينة مرشحة محددة</span>'),
    ("تقسيم على مستوى المريض", "في ISLES مُعرّفات للحالات. ربط فحوص BHSD بالمريض لم يُوثق من الملفات المتاحة؛ لم يُنشأ تقسيم للدراسة بعد.", '<span class="badge pending">غير مثبت بعد</span>'),
    ("الصلة بالتشخيص المبكر", "صور النزف وتسلسلات MRI تدعم دراسة التعرف من الصورة. الصفحة السابقة توضح توقيت ISLES وحدود التوثيق؛ معيار الكشف المبكر زمنيًا لم يُحدد بعد.", '<span class="badge pending">سياق موثق؛ الهدف يحتاج تعريفًا</span>'),
]
add("ما الذي تثبته البيانات بالنسبة للشروط؟", f'''
<p class="lead">هذا التقييم يخص خصائص البيانات المتاحة في مرحلة الاختيار، ولا يفترض اعتماد المجموعة أو تعريف الفئات النهائية مسبقًا.</p>
{table(['المتطلب', 'المعلومة المتحققة أو حدودها', 'حالة التوثيق'], requirements)}
{note(f'«سليم» و«مشتبه» وردا مثالًا في رسالة الشروط؛ لا يُفترض اشتراطهما لكل دراسة. الفئات هنا خمسة أنواع مرضية موثقة. الأقنعة مرجع مكاني للتفسير، ويظل تقييم {latin("Grad-CAM")} والتفسير الدلالي جزءًا من الدراسة.')}
''', "requirements")

refs = ''.join(f'<li><a href="{url}">[{index}] {title}</a></li>' for index, (title, url) in SOURCES.items())
add("مصادر البيانات وطريقة احتساب الأعداد", f'''
<h2>المصادر الأصلية</h2><ul class="references">{refs}</ul>
<div class="cols"><section><h2>طريقة الحصر</h2><ul class="plain-list"><li>عُدّت الصور الحجمية والأقنعة داخل الأرشيفين.</li><li>حُسب وجود كل رمز لتحديد الحجوم والشرائح التي تحتويه.</li><li>الشريحة أحادية النوع تحتوي رمزًا مرضيًا واحدًا.</li><li>حُفظ مصدر كل مثال وموضع المقطع لتتبّعه.</li></ul></section><section><h2>حدود الأعداد المعروضة</h2><ul class="plain-list"><li>يميز الملف الحصر الكامل عن العينة المرشحة.</li><li>تتداخل الفئات؛ مجموع ظهورها لا يساوي عدد المرضى.</li><li>لم تُفترض نسب تدريب واختبار لكل فئة.</li><li>عدد مرضى BHSD والكشف المبكر زمنيًا غير مثبتين.</li></ul></section></div>
{note('تاريخ مراجعة الملفات: ٢٩ أكتوبر ٢٠٢٦. هذا الملف مخصص لمراجعة اختيار البيانات ومواصفاتها، وتظهر المعلومات غير المثبتة بصفتها غير موثقة.')}
''', "sources")

assert len(PAGES) == 12
original_html = (OUT / "NeuroStroke_Datasets_Report_AR.html").read_text(encoding="utf-8")
css = re.search(r'<style>(.*?)</style>', original_html, re.S).group(1)
css += r'''
.cover h1{font-size:41px}.cover .identity p{font-size:17px}.cover-images img{height:270px}.cover .note{font-size:17px}.isles-profile .stats{margin-bottom:8px}.isles-summary{margin:8px 0;align-items:start}.isles-summary h2{font-size:20px;margin:0 0 5px}.isles-summary p{font-size:17px;line-height:1.8}.isles-summary th,.isles-summary td{padding:7px 12px;font-size:16px}.isles-profile .triptych{margin:9px 0}.isles-profile .triptych img{height:232px}.isles-profile .triptych figcaption{font-size:17px;padding:6px}.isles-profile .small{margin:8px 0;font-size:14px}.isles-profile .note{margin:9px 0;padding:11px 16px;font-size:17px}.double-examples h1{margin-bottom:7px}.row-heading{display:flex;justify-content:space-between;align-items:center}.row-heading h2{font-size:20px;line-height:1.5;margin:6px 0}.row-heading bdi{font-size:15px;color:#55727e}.double-examples .triptych{margin:5px 0 3px}.double-examples .triptych img{height:225px}.double-examples .triptych figcaption{padding:5px;font-size:16px}.double-examples .file-line{margin:4px 0 7px;font-size:11px;line-height:1.6}.double-examples .note{margin:8px 0;padding:10px 15px;font-size:16px}.plain-list{font-size:18px;line-height:1.9;padding-right:25px;margin:0}.plain-list li{margin-bottom:9px}.requirements td{font-size:17px;padding:10px 12px}.requirements th{font-size:16px;padding:10px 12px}.requirements .lead{font-size:19px;margin-bottom:12px}.requirements .badge{font-size:14px}.requirements .note{font-size:17px}.dense .source-line{font-size:12px}
.strengths .lead{font-size:19px;margin:0 0 14px}.strengths-grid{gap:22px;align-items:stretch}.strength-panel{background:#fff;border:1px solid #d3e0e6;border-top:4px solid #008b84;border-radius:12px;padding:18px 21px}.strength-panel h2{font-size:22px;margin:0 0 12px}.strength-panel .plain-list{font-size:17px;line-height:1.8}.strength-panel li{margin-bottom:12px}.strengths .note{font-size:17px;line-height:1.8;padding:13px 18px}.early-evidence .lead{font-size:19px;line-height:1.85;margin-bottom:15px}.early-panel{background:#fff;border:1px solid #d3e0e6;border-right:4px solid #008b84;border-radius:10px;padding:15px 21px;margin-bottom:14px}.early-panel h2{font-size:22px;margin:0 0 6px}.early-panel p{font-size:18px;line-height:1.9;margin:6px 0}.early-panel p.small{font-size:16px;line-height:1.9;color:#4c6572}.early-evidence .note{font-size:17px;line-height:1.85;padding:13px 18px}.sources h1{font-size:36px;margin-bottom:10px}.sources h2{font-size:21px;margin:10px 0 6px}.sources .references{font-size:16px;line-height:1.8;margin:0 0 10px}.sources .references li{margin-bottom:4px}.sources .plain-list{font-size:16px;line-height:1.8}.sources .plain-list li{margin-bottom:6px}.sources .note{font-size:16px;margin-top:13px;padding:12px 16px}.requirements td:last-child{width:170px}
'''
sections = []
for index, page in enumerate(PAGES, 1):
    sections.append(f'''<section class="page {page['class']}"><header class="top"><span>{page['eyebrow']}</span><span class="brand">DATASET SELECTION / UNIVERSITY RESEARCH</span></header><h1>{page['title']}</h1><main>{page['body']}</main><footer class="footer"><span>جامعة الرازي · الذكاء الاصطناعي · عرض مجموعات البيانات المرشحة</span><bdi dir="ltr" class="num">{index:02d} / {len(PAGES):02d}</bdi></footer></section>''')
document = '<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>مجموعات البيانات المرشحة للدراسة — جامعة الرازي</title><style>' + css + '</style></head><body>' + ''.join(sections) + '</body></html>'
for term in ['NeuroStroke', 'واجهة', 'منصة', 'استوديو', 'دقة النموذج', 'تم التدريب', 'برمجة']:
    assert term not in document, term
(OUT / f"{STEM}.html").write_text(document, encoding="utf-8")
(OUT / "supervisor-brief-pages.json").write_text(json.dumps([{k: v for k, v in p.items() if k != 'body'} for p in PAGES], ensure_ascii=False, indent=2) + '\n', encoding="utf-8")
print(json.dumps({"pages": len(PAGES), "html": f"{STEM}.html", "scope": "dataset_selection_only"}))
