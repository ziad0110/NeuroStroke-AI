"""Original UI concepts built around unchanged human-MRI explorer captures.

The colored SVG masks are presentation illustrations, never model predictions.
No application code, MRI volume, or original screenshot is modified.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

OUT = Path(__file__).resolve().parent
ASSETS = OUT.parent / "assets"
SOURCES = {}


def image_crop(name):
    path = ASSETS / (name + ".jpg")
    with Image.open(path) as im:
        rgb = np.asarray(im.convert("RGB"))
        width, height = im.size
    dark = np.max(rgb, axis=2) < 40
    labels, count = ndimage.label(dark)
    sizes = np.bincount(labels.ravel()); sizes[0] = 0
    canvas_ids = np.where(sizes > 20000)[0]
    canvas_y, canvas_x = np.where(np.isin(labels, canvas_ids))
    y0, y1 = int(canvas_y.min()), int(canvas_y.max()) + 1
    x0, x1 = int(canvas_x.min()), int(canvas_x.max()) + 1
    region = rgb[y0:y1, x0:x1].astype(np.int16)
    gray = (np.min(region, axis=2) > 55) & ((np.max(region, axis=2) - np.min(region, axis=2)) < 42)
    parts, count = ndimage.label(gray)
    part_sizes = np.bincount(parts.ravel()); part_sizes[0] = 0
    if name.endswith(("whole", "cutaway")):
        keep = [int(np.argmax(part_sizes))]
    else:
        keep = list(np.where(part_sizes > 9000)[0])
    ys, xs = np.where(np.isin(parts, keep))
    bx0 = max(x0, x0 + int(xs.min()) - 38)
    bx1 = min(x1, x0 + int(xs.max()) + 39)
    by0 = max(y0, y0 + int(ys.min()) - 38)
    by1 = min(y1, y0 + int(ys.max()) + 39)
    box = [bx0, by0, bx1 - bx0, by1 - by0]
    SOURCES[name] = {"file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                     "image_size": [width, height], "css_crop": box}
    return width, height, box


for source in ["anatomy-axial", "anatomy-coronal", "anatomy-sagittal", "anatomy-cutaway", "anatomy-whole"]:
    image_crop(source)


def mask_svg(kind="model", three_d=False):
    if three_d:
        d = "M606 346 C650 308 712 314 751 351 C786 389 780 428 750 455 C715 488 677 490 638 464 C600 440 583 381 606 346Z"
    else:
        d = "M662 287 C700 268 744 290 762 326 C787 339 783 385 760 408 C749 446 715 467 677 452 C651 465 618 438 623 407 C598 376 617 333 638 321 C641 302 648 296 662 287Z"
    if kind == "edited":
        return f'<svg class="overlay edited" viewBox="0 0 1000 1000" preserveAspectRatio="none"><path d="{d}" transform="translate(-9,8) scale(1.025)" fill="none" stroke="#35e4c8" stroke-width="7" stroke-dasharray="14 9"/></svg>'
    return f'<svg class="overlay model" viewBox="0 0 1000 1000" preserveAspectRatio="none"><path d="{d}" fill="#ffa62f" fill-opacity=".45" stroke="#ffbe55" stroke-width="5"/></svg>'


def crop(source="anatomy-axial", mask=False, edited=False, three_d=False, cls=""):
    data = SOURCES[source]
    sw, sh = data["image_size"]
    x, y, w, h = data["css_crop"]
    style = f"width:{sw/w*100:.6f}%;left:{-x/w*100:.6f}%;top:{-y/h*100:.6f}%;"
    return f'<div class="scan-crop {cls}" data-ratio="{w/h}" style="aspect-ratio:{w}/{h}"><img src="../assets/{source}.jpg" style="{style}" alt="مرجع MRI بشري من مستكشف الدماغ">' + (mask_svg(three_d=three_d) if mask else '') + (mask_svg("edited") if edited else '') + '</div>'


def plane(label, source, masked=False, edited=False):
    return f'<article class="plane"><div class="plane-heading"><b>{label}</b><span>مرجع MRI</span></div><div class="scan-area">{crop(source, mask=masked, edited=edited)}</div><div class="plane-bottom"><span>−</span><div class="slice-track"><i></i></div><span>+</span></div></article>'


def button(text, primary=False, cls=""):
    return f'<span class="button {"primary" if primary else ""} {cls}">{text}</span>'


def legend(edit=False):
    return '<div class="legend"><span><i class="orange-dot"></i>قناع توضيحي</span>' + ('<span><i class="teal-dot"></i>حدود مراجعة توضيحية</span>' if edit else '<span><i class="gray-dot"></i>الصورة الأصلية</span>') + '</div>'


def measurements():
    return '''<div class="measure-list"><div><span>حجم المنطقة</span><b dir="ltr">— <small>mL</small></b></div><div><span>عدد الفوكسلات</span><b>—</b></div><div><span>المكونات المتصلة</span><b>—</b></div></div><p class="micro">القيم ستُملأ من قناع النموذج الفعلي.</p>'''


def side_panel():
    return '<aside class="info-stack"><article class="card"><span class="overline">التحديد والقياسات</span><h3>ملخص المنطقة المحددة</h3>' + measurements() + '</article><article class="card"><span class="overline">المراجعة البشرية</span><h3>فحص النتيجة واعتمادها</h3><p>تُراجع حدود القناع مع الصورة الأصلية، وتحفظ الملاحظات ونسخة التعديل.</p><div class="status pending">بانتظار المراجعة</div>' + button('فتح أدوات المراجعة') + '</article><article class="card muted-card"><p>الصورة من مرجع ICBM152 البشري.<br>اللون يشرح موضع عرض القناع فقط.</p></article></aside>'


def sidebar(active):
    items = [("analysis", "عرض الفحص", "01"), ("comparison", "الأصل والتحديد", "02"),
             ("volume", "العرض ثلاثي الأبعاد", "03"), ("review", "مراجعة القناع", "04"),
             ("report", "التقرير والملخص", "05")]
    return '<aside class="sidebar"><div class="logo"><span>N</span><div><b>NeuroStroke <em>AI</em></b><small>استوديو الأدلة البحثية</small></div></div><div class="nav-caption">مساحة الفحص</div><nav>' + ''.join(f'<div class="nav-item {"selected" if key==active else ""}"><span>{number}</span>{title}</div>' for key, title, number in items) + '</nav><div class="sidebar-end"><div class="project-badge"><i></i>نسخة تصميم مقترحة</div><p>واجهة عربية مبسطة<br>تعرض النتيجة ومصدرها ومراجعتها.</p></div></aside>'


def shell(key, title, subtitle, content, actions=""):
    return f'''<section class="screen" id="{key}" dir="rtl">{sidebar(key)}<div class="app-main"><header class="topbar"><span>الفحوص <i>‹</i> فحص توضيحي</span><div class="topbar-end"><span class="design-badge">تصور مقترح</span><span class="avatar">م</span></div></header><div class="app-body"><div class="page-heading"><div><span class="eyebrow">NEUROSTROKE / FINAL EXPERIENCE</span><h1>{title}</h1><p>{subtitle}</p></div><div class="heading-actions">{actions}</div></div>{content}</div><footer class="concept-ribbon"><b>تصور واجهة مستقبلية</b><span>صورة MRI مرجعية · التحديد اللوني توضيحي وليس نتيجة نموذج أو حالة مرضية مثبتة</span></footer></div></section>'''


screens = []
screens.append({
    "key": "analysis", "filename": "concept-01-analysis.png", "title": "تصور نهائي — عرض الصورة وتحديد الآفة",
    "description": "واجهة مقترحة تجمع المقاطع الثلاثة مع قناع ملون وأدوات التحكم والقياسات ومصدر النتيجة.",
    "benefit": "فهم موضع التحديد بصريًا، وإظهار القناع أو إخفاؤه، ثم الانتقال إلى مراجعته وتقريره.",
    "html": shell("analysis", "الصورة والتحديد في مشهد واحد", "استكشف الصور، أظهر القناع، ثم راجع القياسات ومصدر النتيجة.",
        '<div class="case-strip"><div><small>الفحص</small><b>مثال بصري للواجهة</b></div><div><small>مصدر الصورة</small><b>مرجع بشري · ICBM152</b></div><div><small>القناع</small><b>تراكب لوني توضيحي</b></div><div><small>سير العمل</small><b>عرض ← مراجعة ← تقرير</b></div></div>'
        + '<div class="analysis-layout"><div class="viewer-card"><div class="viewer-toolbar"><div class="tool-tabs"><span class="current">متعدد المحاور</span><span>محوري</span><span>إكليلي</span><span>سهمي</span></div><span class="viewer-label">مستعرض الصور</span></div><div class="three-planes">'
        + plane("محوري", "anatomy-axial", True) + plane("إكليلي", "anatomy-coronal") + plane("سهمي", "anatomy-sagittal")
        + '</div><div class="viewer-bottom">' + legend() + '<div class="opacity"><span>شفافية القناع</span><div class="slider"><i></i></div></div>' + button('إعادة الضبط') + '</div><div class="viewer-note">توضيح بصري لمكان ظهور قناع الآفة؛ الصورة المرجعية الأصلية محفوظة كما هي.</div></div>' + side_panel() + '</div>',
        button("مراجعة القناع") + button("فتح التقرير", True)),
})

screens.append({
    "key": "comparison", "filename": "concept-02-comparison.png", "title": "تصور نهائي — مقارنة الأصل بالتحديد",
    "description": "صورتان متجاورتان للمقطع نفسه، إحداهما أصلية والأخرى مع تراكب يوضح طريقة عرض القناع.",
    "benefit": "تمييز الصورة عن طبقة التحديد بوضوح، والتحكم في شفافية القناع ومقارنة الحدود بصريًا.",
    "html": shell("comparison", "الصورة الأصلية بجانب التحديد", "الموضع نفسه، مع عرضين متزامنين يوضحان أثر طبقة القناع.",
        '<div class="compare-toolbar"><div class="segmented"><span class="active">جنبًا إلى جنب</span><span>منزلق مقارنة</span></div><div class="check"><span>✓</span>تزامن موضع الشريحة والتقريب</div>' + legend() + '</div><div class="comparison-layout"><article class="comparison-card"><div class="comparison-title"><div><small>01 / ORIGINAL</small><h3>الصورة الأصلية</h3></div><span class="status">دون تراكب</span></div><div class="comparison-scan">' + crop(mask=False) + '</div></article><article class="comparison-card"><div class="comparison-title"><div><small>02 / OVERLAY</small><h3>الصورة مع القناع</h3></div><span class="status amber">تحديد توضيحي</span></div><div class="comparison-scan">' + crop(mask=True) + '</div></article></div><div class="bottom-comparison"><div><h3>نفس الصورة، مع طبقة إضافية قابلة للتحكم</h3><p>يساعد التراكب على تتبع حدود المنطقة دون إخفاء البنية الأصلية.</p></div><div class="opacity"><span>شفافية القناع</span><div class="slider"><i></i></div></div>' + button('إظهار الحدود فقط') + '</div>',
        button("العودة إلى الفحص")),
})

screens.append({
    "key": "volume", "filename": "concept-03-volume.png", "title": "تصور نهائي — القناع في العرض ثلاثي الأبعاد",
    "description": "تصور لدمج القناع في عرض حجم الفحص مع مشاهد مقطعية مساندة وأدوات دوران وقطع وتقريب.",
    "benefit": "ربط التحديد بشكله المكاني، والانتقال بين البنية الداخلية والمقاطع لتوضيح مكانه.",
    "html": shell("volume", "التحديد داخل حجم الدماغ", "تصور لطريقة عرض القناع مع الدوران والقطع والمقاطع المرتبطة.",
        '<div class="volume-layout"><div class="volume-card"><div class="viewer-toolbar"><div class="tool-tabs"><span>الحجم كاملًا</span><span class="current">كشف الداخل</span><span>قناع الآفة</span></div><span class="viewer-label">عرض حجمي</span></div><div class="volume-scene">' + crop("anatomy-cutaway", mask=True, three_d=True) + '<div class="volume-callout"><span></span><b>موضع عرض القناع</b><small>لون توضيحي للتصميم</small></div><div class="orientation">R · A · S</div></div><div class="volume-controls"><div><small>اتجاه القطع</small><b>سهمي</b></div><div class="opacity"><span>عمق القطع</span><div class="slider"><i></i></div></div>' + button('إعادة المشهد') + '</div></div><aside class="volume-side"><article class="card"><span class="overline">طبقات العرض</span><h3>استكشف دون فقد السياق</h3><div class="layer"><i></i>الصورة الحجمية<span>مفعلة</span></div><div class="layer"><i class="orange-dot"></i>قناع المنطقة<span>توضيحي</span></div></article><div class="mini-scans">' + plane("المقطع المحوري", "anatomy-axial", True) + plane("المقطع السهمي", "anatomy-sagittal") + '</div><article class="card muted-card"><p>في المنتج النهائي يُعرض القناع على حجم الفحص نفسه وإحداثياته.</p></article></aside></div>',
        button("إظهار المقاطع", True)),
})

screens.append({
    "key": "review", "filename": "concept-04-review.png", "title": "تصور نهائي — مراجعة القناع وتعديل حدوده",
    "description": "واجهة مقترحة تضع أدوات الرسم والمحو والمقارنة بجانب الصورة، مع سجل نسخ وملاحظات مراجعة.",
    "benefit": "تصحيح حدود القناع وحفظ نسخة قابلة للتتبع، ثم إرسالها للمراجعة قبل اعتماد النتيجة.",
    "html": shell("review", "مراجعة القناع قبل اعتماده", "التمييز بين حدود النموذج وحدود التعديل، مع حفظ النسخ والملاحظات.",
        '<div class="review-layout"><div class="review-viewer"><div class="drawing-tools"><span class="draw-active">قلم التحديد</span><span>ممحاة</span><span>تحريك</span><span>تراجع</span><span>إعادة</span><span class="brush">حجم الفرشاة <b>—</b></span></div><div class="review-scan">' + crop(mask=True, edited=True) + '</div><div class="viewer-bottom">' + legend(True) + '<span class="micro">حدود مرسومة لشرح أدوات المراجعة</span></div></div><aside class="review-side"><article class="card"><span class="overline">نسخ القناع</span><h3>سجل واضح لكل تعديل</h3><div class="version selected-version"><i></i><div><b>نسخة قيد المراجعة</b><small>تعديل مرئي مقترح</small></div></div><div class="version"><i class="orange-dot"></i><div><b>قناع النموذج</b><small>موضع عرض النتيجة الأصلية</small></div></div></article><article class="card"><h3>ملاحظات المراجع</h3><div class="note-input">تُسجل هنا ملاحظات الحدود والتعديلات وسبب اعتماد النسخة.</div><div class="status pending">بانتظار الاعتماد</div></article><div class="review-actions">' + button('حفظ نسخة') + button('إرسال للمراجعة', True) + '</div></aside></div>',
        button("إظهار الأصل")),
})

screens.append({
    "key": "report", "filename": "concept-05-report.png", "title": "تصور نهائي — التقرير والملخص المبسّط",
    "description": "تقرير مقترح يجمع الصورة مع القناع والقياسات ومصدر النتيجة وحالة مراجعتها بلغة واضحة.",
    "benefit": "قراءة ملخص قابل للمشاركة، مع إمكانية فتح التفاصيل أو تنزيل تقرير يوضح مصدر النتيجة.",
    "html": shell("report", "تقرير واضح من الصورة إلى الملخص", "تجربة مبسطة لقراءة النتيجة، مع الاحتفاظ بالمصدر والمراجعة.",
        '<div class="report-layout"><article class="report-sheet"><div class="report-heading"><div><small>NEUROSTROKE AI / REPORT</small><h2>ملخص الفحص</h2><p>مثال لتصميم التقرير النهائي</p></div><span class="status amber">مسودة توضيحية</span></div><div class="report-overview"><div class="report-image">' + crop(mask=True) + '</div><div class="report-copy"><span class="overline">ماذا تعرض الصورة؟</span><h3>المنطقة الملونة هي طبقة التحديد</h3><p>تُعرض حدود القناع فوق الصورة الأصلية لتوضيح موضعه. يراجع المختص التحديد مع صور الفحص قبل اعتماد التقرير.</p><div class="report-key"><span><i class="orange-dot"></i>القناع المعروض</span><span><i class="gray-dot"></i>الصورة الأصلية</span></div></div></div><div class="report-metrics"><div><small>حجم المنطقة</small><b dir="ltr">— mL</b></div><div><small>نسخة النموذج</small><b>تظهر عند التشغيل</b></div><div><small>حالة المراجعة</small><b>بانتظار الاعتماد</b></div></div><div class="report-summary"><h3>ملخص المراجعة</h3><p>يتضمن التقرير القياسات من القناع المعتمد، وملاحظات المراجع، ونسخة النموذج ومصدر الصور.</p></div><div class="report-footnote">صورة مرجعية لشرح التصميم؛ لا توجد نتيجة تشخيصية أو قياسات مريض في هذا المثال.</div></article><aside class="report-side"><article class="card"><h3>خيارات القراءة والمشاركة</h3>' + button('الملخص المبسّط', True) + button('التفاصيل البحثية') + button('تنزيل التقرير PDF') + '</article><article class="card"><h3>مصدر النتيجة</h3><div class="report-source"><span>الفحص</span><b>مرجع بصري</b><span>القناع</span><b>تحديد توضيحي</b><span>المراجعة</span><b>تظهر بعد الاعتماد</b></div></article><article class="card muted-card"><p>تُوضح المصطلحات عند الحاجة، وتبقى تفاصيل البحث في عرض مستقل.</p></article></aside></div>',
        button("العودة إلى الصور") + button("تنزيل التقرير", True)),
})

CSS = r'''
@font-face{font-family:Arabic;src:url('../assets/NotoSansArabic.ttf')}@font-face{font-family:Latin;src:url('../assets/NotoSans.ttf')}
*{box-sizing:border-box}html,body{margin:0;padding:0}body{background:#cdd9d7;font-family:Arabic,Latin,sans-serif;color:#203a49}.screen{width:1600px;height:900px;display:flex;background:#f1f5f4;overflow:hidden;margin:24px auto;position:relative}.sidebar{width:224px;flex-shrink:0;padding:24px 18px;background:#fff;border-left:1px solid #e0e8e4;position:relative}.logo{display:flex;gap:10px;align-items:center;margin:2px 0 45px}.logo>span{background:#113c46;color:#5ad1bb;border-radius:12px;width:43px;height:43px;text-align:center;font:700 27px/43px Latin}.logo b{font:700 16px Latin;white-space:nowrap}.logo em{color:#07817a;font-style:normal}.logo small{display:block;font-size:9px;color:#819499;margin-top:6px}.nav-caption{font-size:11px;color:#829499;margin:0 12px 12px}.nav-item{display:flex;align-items:center;gap:12px;padding:15px 12px;margin-bottom:8px;border-radius:9px;font-size:13px;color:#647c85}.nav-item>span{font:500 10px Latin;color:#9bacb2}.nav-item.selected{background:#dff1eb;color:#087f76;font-weight:600;box-shadow:inset -3px 0 #0c9d8c}.nav-item.selected>span{color:#07817a}.sidebar-end{position:absolute;bottom:24px;right:18px;left:18px}.project-badge{border:1px solid #dce7e2;border-radius:8px;padding:12px 10px;font-size:11px;display:flex;gap:8px;align-items:center}.project-badge i{width:6px;height:6px;background:#d6993a;border-radius:50%}.sidebar-end p{font-size:10px;line-height:2;color:#829499;margin:14px 8px 0}.app-main{width:1376px;position:relative}.topbar{height:64px;background:#fff;border-bottom:1px solid #dfe7e3;padding:0 27px;display:flex;align-items:center;justify-content:space-between;font-size:12px;color:#647e87}.topbar i{font-style:normal;color:#a2b0b4;margin:0 15px}.topbar-end{display:flex;align-items:center;gap:15px}.design-badge{background:#fff2d9;border:1px solid #efdab2;color:#9b6b26;padding:5px 13px;border-radius:20px;font-size:11px}.avatar{border-radius:50%;height:28px;width:28px;background:#e3efeb;color:#087d77;text-align:center;line-height:28px;font-size:13px}.app-body{padding:24px 28px 50px}.page-heading{display:flex;align-items:center;justify-content:space-between;margin-bottom:20px}.eyebrow{font:500 10px Latin;letter-spacing:1.6px;color:#78918f}h1,h2,h3,p{margin:0}h1{font-size:27px;line-height:1.8;margin-top:3px;color:#153b47}.page-heading p{font-size:13px;line-height:1.9;color:#7b9198;margin-top:2px}.heading-actions{display:flex;gap:9px}.button{display:inline-block;border:1px solid #ceded7;background:white;padding:9px 15px;font-size:11px;border-radius:7px;color:#3c6974;white-space:nowrap;text-align:center}.button.primary{background:#078579;color:white;border-color:#078579}.case-strip{display:grid;grid-template-columns:repeat(4,1fr);background:white;border:1px solid #dce7e1;border-radius:10px;padding:15px 20px;margin-bottom:18px}.case-strip>div{border-left:1px solid #e9efeb;padding-right:13px}.case-strip>div:last-child{border:0}.case-strip small{display:block;font-size:10px;color:#93a4a8;margin-bottom:5px}.case-strip b{font-size:12px;color:#345361;font-weight:500}.analysis-layout{display:grid;grid-template-columns:1fr 271px;gap:18px}.viewer-card,.volume-card,.review-viewer{background:#fff;border:1px solid #dce6e0;border-radius:11px;overflow:hidden}.viewer-toolbar{height:49px;padding:0 15px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #e4eae7}.tool-tabs{display:flex;gap:6px;align-items:center}.tool-tabs span{padding:7px 12px;font-size:11px;color:#8a9da4;border-radius:6px}.tool-tabs .current{background:#e1f0ea;color:#07817a}.viewer-label{font-size:11px;color:#91a3aa}.three-planes{display:grid;grid-template-columns:repeat(3,1fr);gap:1px;background:#1b2b34;padding:8px;direction:ltr}.plane{background:#080e14;border:1px solid #1c2a34;border-radius:5px;overflow:hidden;color:#d5e0e4;direction:rtl}.plane-heading{display:flex;justify-content:space-between;align-items:center;padding:11px 12px;font-size:11px;border-bottom:1px solid #1c2830}.plane-heading b{font-weight:500}.plane-heading span{font-size:8px;color:#69818a}.scan-area{height:338px;display:flex;align-items:center;justify-content:center;padding:10px 6px;overflow:hidden;background:#060b10}.scan-crop{position:relative;overflow:hidden;width:100%;flex-shrink:0;max-height:100%;isolation:isolate;direction:ltr}.scan-crop img{position:absolute;height:auto;max-width:none;user-select:none}.overlay{position:absolute;inset:0;width:100%;height:100%;z-index:1;pointer-events:none;overflow:visible}.plane-bottom{height:35px;display:flex;align-items:center;gap:12px;color:#89a4ae;padding:0 13px;direction:ltr;font:14px Latin;border-top:1px solid #17252d}.slice-track{height:2px;background:#31454d;flex:1;position:relative}.slice-track i{display:block;position:absolute;left:48%;top:-3px;width:8px;height:8px;border-radius:50%;background:#5db9b1}.viewer-bottom{min-height:63px;display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px 16px}.legend{display:flex;gap:17px;align-items:center;font-size:10px;color:#607b85}.legend span,.report-key span{display:flex;gap:7px;align-items:center}.orange-dot,.teal-dot,.gray-dot,.layer>i{display:inline-block;width:9px;height:9px;border-radius:50%;background:#f5aa39;flex-shrink:0}.teal-dot{background:#35cbb3}.gray-dot{background:#8d9ca7}.opacity{display:flex;align-items:center;gap:10px;font-size:10px;color:#78909a}.slider{width:92px;height:4px;border-radius:3px;background:#d8e5df;position:relative}.slider::before{content:'';position:absolute;right:0;top:0;height:4px;background:#188d80;width:62%;border-radius:3px}.slider i{position:absolute;right:58%;top:-4px;width:12px;height:12px;background:#0b8d7d;border:2px solid white;border-radius:50%}.viewer-note{font-size:10px;line-height:1.9;border-top:1px solid #eaf0ec;padding:10px 15px;color:#8a9da1}.info-stack{display:grid;gap:13px;align-content:start}.card{border:1px solid #dce6df;border-radius:10px;background:#fff;padding:17px 18px}.overline{font-size:10px;color:#6c918c}.card h3{font-size:15px;color:#294f5b;margin:6px 0 12px}.card p{font-size:11px;line-height:2;color:#7a9299}.measure-list>div{display:flex;align-items:center;justify-content:space-between;gap:9px;border-bottom:1px solid #e9eeeb;padding:10px 0;font-size:11px;color:#7a9199}.measure-list b{font:600 19px Latin;color:#2b525d}.measure-list b small{font-size:10px;font-weight:400}.micro{font-size:9px;color:#91a1a7;line-height:1.9;margin-top:10px}.status{display:inline-block;padding:5px 10px;background:#e7f0ec;color:#64847b;font-size:10px;border-radius:5px}.pending{background:#fcf3e0;color:#aa7b34;margin:13px 0}.muted-card{background:#eaf2ed}.concept-ribbon{position:absolute;bottom:0;left:0;right:0;height:37px;display:flex;align-items:center;justify-content:space-between;padding:0 27px;background:#fff8e9;border-top:1px solid #ecdab5;font-size:10px;color:#a18553}.concept-ribbon b{color:#9f6d26;font-weight:600}.compare-toolbar{display:flex;align-items:center;justify-content:space-between;margin-bottom:15px}.segmented{display:flex;gap:3px;border:1px solid #d8e5dd;border-radius:7px;background:white;padding:3px}.segmented span{font-size:11px;padding:7px 15px;color:#849ba1}.segmented .active{background:#deeee7;color:#0a857b;border-radius:5px}.check{font-size:11px;color:#7a9299}.check span{color:#138c7a;font-size:15px;margin-left:7px}.comparison-layout{display:grid;grid-template-columns:1fr 1fr;gap:20px}.comparison-card{border:1px solid #d9e4dd;background:white;border-radius:12px;overflow:hidden}.comparison-title{display:flex;justify-content:space-between;align-items:center;padding:13px 19px}.comparison-title small{font:9px Latin;color:#8fa2a7;letter-spacing:1px}.comparison-title h3{font-size:17px;margin-top:4px;color:#31525e}.amber{background:#fff0d3;color:#ad7830}.comparison-scan{height:440px;background:#060b10;display:flex;align-items:center;justify-content:center;padding:9px 125px}.bottom-comparison{display:flex;justify-content:space-between;align-items:center;margin-top:16px;background:white;border:1px solid #dce7e0;border-radius:10px;padding:15px 22px}.bottom-comparison h3{font-size:14px;color:#31525e}.bottom-comparison p{font-size:11px;color:#8b9ba1;margin-top:5px}.volume-layout{display:grid;grid-template-columns:1fr 315px;gap:19px}.volume-scene{height:485px;position:relative;overflow:hidden;background:#060c12;display:flex;align-items:center;justify-content:center;padding:20px 195px 10px 150px}.volume-callout{position:absolute;left:30px;top:190px;color:#d6e2e6;background:#102631;border:1px solid #40515a;border-radius:7px;padding:13px 16px}.volume-callout>span{display:block;position:absolute;width:100px;height:1px;background:#d89c3f;right:-100px;top:24px}.volume-callout>span::after{content:'';position:absolute;width:6px;height:6px;background:#f4b34d;border-radius:50%;right:-1px;top:-3px}.volume-callout b{font-size:12px;display:block;font-weight:500}.volume-callout small{display:block;font-size:9px;color:#718f9b;margin-top:5px}.orientation{position:absolute;bottom:23px;left:27px;font:11px Latin;color:#6696a2;border:1px solid #294752;padding:9px;border-radius:5px}.volume-controls{height:67px;display:flex;align-items:center;justify-content:space-between;gap:10px;padding:0 18px}.volume-controls small{font-size:9px;display:block;color:#8da1a8}.volume-controls b{font-size:12px;font-weight:500;color:#5a7985}.volume-side{display:grid;gap:13px;align-content:start}.layer{display:flex;gap:8px;font-size:11px;color:#66848e;padding:10px 0;border-bottom:1px solid #e7efea;align-items:center}.layer span{margin-right:auto;font-size:9px;color:#92a7ad}.layer>i:not(.orange-dot){background:#a9bdc1}.mini-scans{display:grid;grid-template-columns:1fr 1fr;gap:8px}.mini-scans .scan-area{height:171px;padding:5px}.mini-scans .plane-heading{padding:10px 8px}.mini-scans .plane-heading span,.mini-scans .plane-bottom{display:none}.review-layout{display:grid;grid-template-columns:1fr 320px;gap:20px}.drawing-tools{display:flex;align-items:center;gap:5px;height:56px;padding:0 13px}.drawing-tools>span{font-size:11px;color:#80979e;padding:8px 12px;border-radius:6px}.drawing-tools .draw-active{background:#dcefe7;color:#087d72}.drawing-tools .brush{margin-right:auto;font-size:10px}.drawing-tools .brush b{font:12px Latin;color:#77969e;margin-right:7px}.review-scan{height:479px;background:#060b10;display:flex;align-items:center;justify-content:center;padding:15px 245px}.review-side{display:grid;gap:14px;align-content:start}.version{display:flex;align-items:center;gap:11px;padding:13px 8px;border-bottom:1px solid #e7eeea}.version>i{width:8px;height:8px;border-radius:50%;background:#21bc9b}.version b{display:block;font-size:11px;font-weight:500;color:#4e747f}.version small{display:block;font-size:9px;color:#8fa3aa;margin-top:5px}.selected-version{background:#edf7f2;border-radius:6px;border-bottom:none}.note-input{background:#f7faf8;min-height:90px;border:1px solid #e4ece7;border-radius:6px;padding:12px;font-size:11px;line-height:2;color:#8ca1a8}.review-actions{display:flex;gap:12px}.review-actions .button{flex:1}.report-layout{display:grid;grid-template-columns:1fr 280px;gap:22px}.report-sheet{background:white;border:1px solid #dce6df;box-shadow:0 8px 24px #1f39440a;border-radius:11px;padding:25px 30px}.report-heading{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #e1eae4;padding-bottom:17px}.report-heading small{font:9px Latin;color:#8ca6aa;letter-spacing:1.3px}.report-heading h2{font-size:25px;line-height:1.6;margin-top:8px}.report-heading p{font-size:11px;color:#96a8ad;margin-top:2px}.report-overview{display:grid;grid-template-columns:230px 1fr;gap:26px;align-items:center;margin-top:20px}.report-image{background:#060b10;height:260px;display:flex;align-items:center;justify-content:center;border-radius:7px;padding:12px 24px}.report-copy h3{font-size:18px;line-height:1.9;margin:7px 0 13px}.report-copy p{font-size:12px;line-height:2.2;color:#7b9198}.report-key{display:flex;gap:18px;font-size:10px;color:#7b9198;margin-top:17px}.report-metrics{display:grid;grid-template-columns:repeat(3,1fr);border:1px solid #e0e9e2;border-radius:7px;margin-top:20px;padding:14px 12px;gap:8px}.report-metrics>div{border-left:1px solid #e4ece7;padding-right:10px}.report-metrics>div:last-child{border:0}.report-metrics small{display:block;font-size:9px;color:#9aaab0}.report-metrics b{font-size:12px;color:#4f737d;display:block;margin-top:7px;font-weight:500}.report-summary{background:#f0f7f3;border-radius:7px;padding:13px 17px;margin-top:17px}.report-summary h3{font-size:13px;color:#648779}.report-summary p{font-size:11px;color:#7b9499;line-height:1.9;margin-top:5px}.report-footnote{font-size:8px;color:#a1afb4;margin-top:13px}.report-side{display:grid;gap:14px;align-content:start}.report-side .button{display:block;margin:10px 0 0}.report-source{display:grid;grid-template-columns:1fr 1fr;gap:13px 8px;font-size:10px;color:#98a9af}.report-source b{color:#6c8790;font-weight:500;text-align:left}.screen:last-child{margin-bottom:0}
'''
CSS += '''
body{line-height:1.6}.scan-area{height:298px}.scan-crop{max-height:none;min-width:0;min-height:0}.card{padding:15px 17px}.info-stack .card h3{margin-bottom:9px}.comparison-scan{height:400px;padding:10px 85px}.report-image{height:210px}.report-sheet{padding:20px 24px}.report-heading{padding-bottom:12px}.report-overview{grid-template-columns:200px 1fr;margin-top:16px}.report-metrics{margin-top:16px;padding:11px 12px}.report-summary{margin-top:13px;padding:11px 15px}.report-footnote{margin-top:9px}.viewer-note{padding:8px 15px}.case-strip{padding:12px 20px}
'''
FIT_SCRIPT = r'''
async function fitScans(){await document.fonts.ready;for(const crop of document.querySelectorAll('.scan-crop')){const parent=crop.parentElement;const css=getComputedStyle(parent);const aw=parent.clientWidth-parseFloat(css.paddingLeft)-parseFloat(css.paddingRight);const ah=parent.clientHeight-parseFloat(css.paddingTop)-parseFloat(css.paddingBottom);const ratio=Number(crop.dataset.ratio);const width=Math.min(aw,ah*ratio);crop.style.width=width+'px';crop.style.height=width/ratio+'px';}}addEventListener('load',fitScans);addEventListener('resize',fitScans);
'''
(OUT / "Future_Interface_Concepts_AR.html").write_text('<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>NeuroStroke AI — تصورات الواجهة النهائية</title><style>' + CSS + '</style></head><body>' + ''.join(item["html"] for item in screens) + '<script>'+FIT_SCRIPT+'</script></body></html>', encoding="utf-8")
(OUT / "concepts.json").write_text(json.dumps([{key:value for key,value in item.items() if key!="html"} for item in screens], ensure_ascii=False, indent=2) + '\n', encoding="utf-8")
(OUT / "source-images.json").write_text(json.dumps({"method":"Original HTML/CSS/SVG interface design; unmodified human MRI screenshots displayed through CSS crops; invented illustration masks are SVG overlays, not data or predictions", "sources": SOURCES}, ensure_ascii=False, indent=2)+'\n', encoding="utf-8")
print(json.dumps({"concepts":len(screens),"source_images":SOURCES}, ensure_ascii=True))
