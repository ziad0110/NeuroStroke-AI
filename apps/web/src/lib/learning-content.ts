export type Locale = 'ar' | 'en';
export type Localized = readonly [en: string, ar: string];
export const localize = (value: Localized, locale: Locale) => value[locale === 'ar' ? 1 : 0];

type Feature = {
  id: string;
  name: string;
  title: Localized;
  audience: Localized;
  purpose: Localized;
  needs: Localized;
  result: Localized;
  next: Localized;
  href: string;
};

// Shared by the guide, contextual explanations and workspace labels.
// These describe capabilities, not the availability of a particular study's inputs.
export const features = [
  {
    id: 'workspace',
    name: 'StrokeLens',
    title: ['Explore scan images', 'استعراض صور الفحص'],
    audience: ['Everyone exploring a scan', 'كل من يريد استكشاف الفحص'],
    purpose: [
      'View a scan slice by slice and show a coloured selection over the original image.',
      'شاهد الفحص مقطعًا بمقطع، وأظهر طبقة ملوّنة تحدد أجزاء من الصورة.',
    ],
    needs: [
      'A registered scan with supported MRI files. Try the synthetic sample first.',
      'فحص مسجل يحتوي ملفات رنين مدعومة. ابدأ بالعينة الاصطناعية للتعلم.',
    ],
    result: [
      'An image viewer. The source label tells you whether a selection is synthetic, manually drawn, or produced by a model.',
      'عارض صور. يوضح وسم المصدر إن كان التحديد اصطناعيًا أو مرسومًا يدويًا أو ناتجًا من نموذج.',
    ],
    next: [
      'Toggle the mask, compare it with the original, then inspect its measurements.',
      'أظهر التحديد وأخفه، وقارنه بالأصل، ثم استعرض قياساته.',
    ],
    href: '/workspace',
  },
  {
    id: 'anatomy',
    name: 'Brain Explorer',
    title: ['Explore brain anatomy', 'استكشاف تشريح الدماغ'],
    audience: ['Everyone learning about the brain', 'كل من يريد التعرف على الدماغ'],
    purpose: [
      'Explore an educational MRI reference and a separate anatomical surface model.',
      'استكشف مرجع رنين تعليميًا ومجسمًا تشريحيًا مستقلًا.',
    ],
    needs: ['No personal scan is needed.', 'لا تحتاج إلى رفع فحص شخصي.'],
    result: [
      'A general reference, not a reconstruction of your scan. Its coordinates are not aligned to your study.',
      'مرجع عام، وليس إعادة بناء لفحصك. إحداثياته غير محاذاة لفحص المستخدم.',
    ],
    next: [
      'Rotate, zoom and move the slices to understand the different views.',
      'دوّر العرض وكبّره وحرّك المقاطع لفهم زوايا المشاهدة المختلفة.',
    ],
    href: '/anatomy',
  },
  {
    id: 'studies',
    name: 'Study Library',
    title: ['Find and organise scans', 'البحث عن الفحوص وتنظيمها'],
    audience: ['Anyone working with project scans', 'كل من يعمل على فحوص المشروع'],
    purpose: [
      'Find scans by research code and open their images or file details.',
      'ابحث عن الفحوص بالرمز البحثي وافتح صورها أو تفاصيل ملفاتها.',
    ],
    needs: [
      'A project account. Adding files also requires a role allowed to upload.',
      'حساب في المشروع. إضافة الملفات تتطلب أيضًا صلاحية الرفع.',
    ],
    result: [
      'A list of registered files and scan records. File validation does not establish medical image quality.',
      'قائمة بالفحوص والملفات المسجلة. صلاحية الملف تقنيًا لا تثبت جودة الصورة طبيًا.',
    ],
    next: [
      'Open a scan in StrokeLens. Supported uploads are 3D NIfTI-1, not screenshots, PDFs or DICOM.',
      'افتح الفحص في StrokeLens. الرفع يدعم NIfTI-1 ثلاثي الأبعاد، ولا يدعم لقطات الشاشة أو PDF أو DICOM.',
    ],
    href: '/studies',
  },
  {
    id: 'datasets',
    name: 'Datasets & Snapshots',
    title: ['Prepare evaluation data', 'تجهيز بيانات التقييم'],
    audience: ['The AI development team', 'فريق تطوير الذكاء الاصطناعي'],
    purpose: [
      'Group scans and freeze a version of the data with training, validation and test assignments.',
      'اجمع الفحوص واحفظ نسخة ثابتة منها مع تحديد مجموعات التدريب والتحقق والاختبار.',
    ],
    needs: [
      'Registered studies and subject codes that keep one person from appearing in different splits.',
      'فحوص مسجلة ورموز أشخاص تمنع توزيع الشخص نفسه بين مجموعات مختلفة.',
    ],
    result: [
      'A fixed snapshot that makes experiments comparable. Training exclusions still need an honest team attestation.',
      'نسخة ثابتة تسمح بمقارنة التجارب. استبعاد بيانات التدريب يحتاج إقرارًا صحيحًا من الفريق.',
    ],
    next: [
      'Use the same snapshot and split when comparing model versions.',
      'استخدم النسخة نفسها ومجموعة التقييم نفسها عند مقارنة إصدارات النماذج.',
    ],
    href: '/datasets',
  },
  {
    id: 'models',
    name: 'Model Registry',
    title: ['Manage model versions', 'إدارة إصدارات النماذج'],
    audience: ['The AI development team', 'فريق تطوير الذكاء الاصطناعي'],
    purpose: [
      'Register a model version, its required inputs, weights fingerprint and processing recipe.',
      'سجّل إصدار النموذج ومدخلاته المطلوبة وبصمة أوزانه وخطوات معالجة صوره.',
    ],
    needs: [
      'Your trained model and prediction service for real inference. Training happens outside this application.',
      'نموذجكم المدرّب وخدمة التنبؤ لتشغيل استدلال فعلي. التدريب يتم خارج هذه المنصة.',
    ],
    result: [
      'Version records. Mock tests the workflow without an AI result; fixture returns a known synthetic reference.',
      'سجل إصدارات. Mock يختبر المسار دون نتيجة ذكاء اصطناعي، وfixture يعيد مرجعًا اصطناعيًا معلومًا.',
    ],
    next: [
      'Check input readiness in the workspace before running a registered model.',
      'تحقق من جاهزية المدخلات في مساحة العمل قبل تشغيل نموذج مسجل.',
    ],
    href: '/models',
  },
  {
    id: 'preprocessing',
    name: 'Preprocessing',
    title: ['Prepare images for the model', 'تجهيز الصور للنموذج'],
    audience: ['The AI development team', 'فريق تطوير الذكاء الاصطناعي'],
    purpose: [
      'Apply recorded image preparation steps and inspect how coordinates map back to the source image.',
      'نفّذ خطوات تجهيز مسجلة وافحص كيفية إعادة الإحداثيات إلى الصورة الأصلية.',
    ],
    needs: [
      'A supported scan and the processing recipe actually used by your model.',
      'فحص مدعوم وخطوات المعالجة التي يستخدمها نموذجكم فعلًا.',
    ],
    result: [
      'Processed files and transformation records. A geometric check does not prove that a clinical interpretation is correct.',
      'ملفات مجهزة وسجل تحويلات. التحقق الهندسي لا يثبت صحة التفسير الطبي.',
    ],
    next: [
      'Verify the recipe against reference cases before accepting model outputs.',
      'اختبر خطوات المعالجة على حالات مرجعية قبل اعتماد مخرجات النموذج.',
    ],
    href: '/workspace',
  },
  {
    id: 'dna',
    name: 'Lesion DNA',
    title: ['Measure the selected region', 'قياسات المنطقة المحددة'],
    audience: ['Anyone inspecting a selection', 'كل من يراجع المنطقة المحددة'],
    purpose: [
      'Measure the volume, connected parts and slice distribution of the selected mask. DNA is a feature name, not a genetic test.',
      'احسب حجم القناع وأجزاءه المتصلة وتوزيعه عبر المقاطع. DNA هنا اسم للميزة وليس تحليلًا جينيًا.',
    ],
    needs: [
      'A valid mask aligned to the scan. A mask is a layer marking selected image elements.',
      'قناع صالح ومحاذٍ للفحص. القناع طبقة تعلّم عناصر محددة من الصورة.',
    ],
    result: [
      'Geometric measurements of the selection. Size alone does not determine severity, diagnosis or recovery.',
      'قياسات هندسية للتحديد. الحجم وحده لا يحدد الشدة أو التشخيص أو فرص التعافي.',
    ],
    next: [
      'Check the mask source, then compare its outline with the original image.',
      'راجع مصدر القناع، ثم قارن حدوده بالصورة الأصلية.',
    ],
    href: '/workspace',
  },
  {
    id: 'trust',
    name: 'TrustMap',
    title: ['Understand model uncertainty', 'فهم عدم يقين النموذج'],
    audience: ['The AI team and reviewers', 'فريق الذكاء الاصطناعي والمراجعون'],
    purpose: [
      'Inspect probability and uncertainty layers and saved calibration analyses.',
      'استعرض طبقات الاحتمالات وعدم اليقين وتحليلات المعايرة المحفوظة.',
    ],
    needs: [
      'Appropriate probability outputs and documented methods for meaningful model uncertainty. Synthetic or mask-derived demonstrations are not calibrated model evidence.',
      'تحتاج دراسة عدم يقين النموذج إلى مخرجات احتمالية مناسبة وطرق موثقة. العروض الاصطناعية أو المشتقة من قناع ليست دليلًا على معايرة النموذج.',
    ],
    result: [
      'Statistical research maps, not a percentage chance that a person has a stroke or proof of salvageable tissue.',
      'خرائط إحصائية بحثية، وليست نسبة احتمال إصابة الشخص بالسكتة أو إثباتًا لوجود أنسجة قابلة للإنقاذ.',
    ],
    next: [
      'Inspect the inputs and method behind each run before interpreting its colours.',
      'افحص المدخلات والطريقة المستخدمة في كل تشغيل قبل تفسير الألوان.',
    ],
    href: '/workspace',
  },
  {
    id: 'challenge',
    name: 'Challenge Lab',
    title: ['Test image changes', 'اختبار تأثير تغيّر الصور'],
    audience: ['The AI development team', 'فريق تطوير الذكاء الاصطناعي'],
    purpose: [
      'Create controlled image changes such as noise, motion or lower resolution and compare the images.',
      'أنشئ تغييرات مضبوطة مثل التشويش أو الحركة أو تقليل الدقة وقارن الصور.',
    ],
    needs: [
      'A supported scan and recorded parameters. Studying prediction robustness also needs model runs on both versions.',
      'فحص مدعوم ومعلمات مسجلة. دراسة متانة التنبؤ تحتاج أيضًا تشغيل النموذج على النسختين.',
    ],
    result: [
      'Changed images and image-difference statistics. Image similarity scores alone do not measure model robustness.',
      'صور متغيرة وإحصاءات لفروق الصور. تشابه الصور وحده لا يقيس متانة النموذج.',
    ],
    next: [
      'Record the settings and random seed so the experiment can be repeated.',
      'احفظ الإعدادات والبذرة العشوائية لتستطيع إعادة التجربة.',
    ],
    href: '/lab/challenge',
  },
  {
    id: 'annotations',
    name: 'Human × AI / Annotations',
    title: ['Review and edit selections', 'مراجعة التحديد وتعديله'],
    audience: ['Authorised annotators and reviewers', 'أصحاب صلاحيات الرسم والمراجعة'],
    purpose: [
      'Draw or import masks, save versions and submit them for independent review.',
      'ارسم الأقنعة أو استوردها، واحفظ نسخها وأرسلها لمراجعة مستقلة.',
    ],
    needs: [
      'A scan, a suitably qualified reviewer and the appropriate project role.',
      'فحص ومراجع مؤهل وصلاحية مناسبة داخل المشروع.',
    ],
    result: [
      'Versioned selections and review decisions. A reference copied from the same prediction is not an independent evaluation.',
      'تحديدات وقرارات مراجعة محفوظة بإصدارات. نسخ التنبؤ نفسه لا يصنع مرجعًا مستقلًا لتقييمه.',
    ],
    next: [
      'Use an approved independent reference when evaluating model predictions.',
      'استخدم مرجعًا مستقلًا معتمدًا عند تقييم تنبؤات النموذج.',
    ],
    href: '/annotations',
  },
  {
    id: 'comparisons',
    name: 'Mask Comparison',
    title: ['Compare two selections', 'مقارنة تحديدين'],
    audience: ['Reviewers and the AI team', 'المراجعون وفريق الذكاء الاصطناعي'],
    purpose: [
      'Overlay two masks from the same scan and measure their agreement.',
      'اعرض قناعين من الفحص نفسه واحسب مدى تطابقهما.',
    ],
    needs: ['Two validated masks on the same image grid.', 'قناعان صالحان على شبكة الصورة نفسها.'],
    result: [
      'Overlap and boundary metrics such as Dice and HD95. Agreement between masks does not by itself prove accuracy.',
      'مقاييس تطابق وحدود مثل Dice وHD95. اتفاق القناعين وحده لا يثبت الدقة.',
    ],
    next: [
      'Inspect disagreements visually. Use the evaluation workflow for comparison with an approved reference.',
      'افحص مواضع الاختلاف بصريًا. استخدم مسار التقييم للمقارنة بمرجع معتمد.',
    ],
    href: '/comparisons',
  },
  {
    id: 'experiments',
    name: 'Experiments & Benchmark',
    title: ['Compare model performance', 'مقارنة أداء النماذج'],
    audience: ['The AI development team', 'فريق تطوير الذكاء الاصطناعي'],
    purpose: [
      'Run evaluations across a fixed dataset and compare model versions.',
      'نفّذ تقييمات على مجموعة بيانات ثابتة وقارن إصدارات النماذج.',
    ],
    needs: [
      'A dataset snapshot, predictions and approved references, with the required training exclusions.',
      'نسخة بيانات ثابتة وتنبؤات ومراجع معتمدة، مع استبعاد بيانات التدريب حسب متطلبات التقييم.',
    ],
    result: [
      'Per-case scores and aggregate summaries. Synthetic fixture scores test the pipeline, not trained AI performance.',
      'درجات لكل حالة وملخصات للمجموعة. درجات fixture الاصطناعية تختبر المسار ولا تقيس أداء نموذج مدرّب.',
    ],
    next: [
      'Review weak cases as well as the average and compare on the same snapshot and split.',
      'راجع الحالات الضعيفة إلى جانب المتوسط، وقارن على النسخة ومجموعة التقييم نفسيهما.',
    ],
    href: '/experiments',
  },
  {
    id: 'temporal',
    name: 'Longitudinal Follow-up',
    title: ['Compare scans over time', 'مقارنة الفحوص عبر الزمن'],
    audience: ['Research reviewers', 'المراجعون البحثيون'],
    purpose: [
      'Inspect changes in selected masks between time points.',
      'افحص التغيّر بين الأقنعة المحددة في أوقات مختلفة.',
    ],
    needs: [
      'Scans from the same subject, valid masks and verified spatial correspondence.',
      'فحوص للشخص نفسه وأقنعة صالحة وتوافق مكاني متحقق منه.',
    ],
    result: [
      'Research measurements of change. Different scan quality or alignment can affect them; they are not a recovery prediction.',
      'قياسات بحثية للتغيّر تتأثر بجودة الفحوص ومحاذاتها، وليست تنبؤًا بالتعافي.',
    ],
    next: [
      'Open the longitudinal tab within Comparisons and inspect alignment before interpreting change.',
      'افتح تبويب المتابعة الزمنية داخل المقارنات وافحص المحاذاة قبل تفسير التغيّر.',
    ],
    href: '/comparisons',
  },
  {
    id: 'replay',
    name: 'NeuroReplay',
    title: ['Follow processing history', 'متابعة سجل المعالجة'],
    audience: ['Anyone following a scan workflow', 'كل من يتابع سير عمل الفحص'],
    purpose: [
      'Read recorded events such as upload, job start and completion.',
      'اقرأ الأحداث المسجلة مثل رفع الملف وبدء المهمة واكتمالها.',
    ],
    needs: ['A registered scan with recorded activity.', 'فحص مسجل يحتوي سجل نشاط.'],
    result: [
      'A history of system events, not an explanation of internal model reasoning.',
      'تاريخ لأحداث النظام، وليس تفسيرًا للتفكير الداخلي للنموذج.',
    ],
    next: [
      'Check the saved event details when tracing how a result was produced.',
      'راجع تفاصيل الأحداث المحفوظة لتتبع كيفية إنتاج النتيجة.',
    ],
    href: '/workspace',
  },
  {
    id: 'reports',
    name: 'Research Reports',
    title: ['Read and export reports', 'قراءة التقارير وتصديرها'],
    audience: ['Anyone with report access', 'كل من لديه صلاحية التقارير'],
    purpose: [
      'Create and retrieve research PDFs and records with their sources and versions.',
      'أنشئ تقارير بحثية وملفات PDF واسترجعها مع مصادرها وإصداراتها.',
    ],
    needs: [
      'A registered scan and available results. Report generation requires the relevant permission.',
      'فحص مسجل ونتائج متاحة. إنشاء التقرير يحتاج الصلاحية المناسبة.',
    ],
    result: [
      'A research record of available evidence, not an automatically approved medical diagnosis.',
      'سجل بحثي للأدلة المتاحة، وليس تشخيصًا طبيًا معتمدًا تلقائيًا.',
    ],
    next: [
      'Check the source and review status before sharing or discussing a result.',
      'راجع المصدر وحالة المراجعة قبل مشاركة النتيجة أو مناقشتها.',
    ],
    href: '/reports',
  },
] as const satisfies readonly Feature[];

export type FeatureId = (typeof features)[number]['id'];
export const getFeature = (id: FeatureId) => features.find((feature) => feature.id === id)!;

export const glossary = [
  {
    id: 'mask',
    name: ['Mask / Segmentation', 'القناع / التجزئة'],
    meaning: [
      'A layer that marks selected voxels. It may come from a person, a model or a synthetic example; check its source.',
      'طبقة تحدد عناصر مختارة من الصورة. قد يرسمها شخص أو ينتجها نموذج أو تكون مثالًا اصطناعيًا؛ راجع مصدرها.',
    ],
  },
  {
    id: 'voxel',
    name: ['Voxel', 'فوكسل'],
    meaning: [
      'A small 3D image element, like a pixel with depth.',
      'عنصر صغير في صورة ثلاثية الأبعاد؛ يشبه البكسل لكن له عمق.',
    ],
  },
  {
    id: 'nifti',
    name: ['NIfTI / MRI sequences', 'NIfTI / تسلسلات الرنين'],
    meaning: [
      'NIfTI stores an image volume and its coordinates. DWI, ADC and FLAIR are different MRI image types, not interchangeable filenames. This app accepts supported 3D NIfTI-1 files.',
      'NIfTI صيغة تحفظ حجم الصورة وإحداثياته. DWI وADC وFLAIR أنواع صور رنين مختلفة وليست أسماء يمكن تبديلها. تقبل المنصة ملفات NIfTI-1 ثلاثية الأبعاد المدعومة.',
    ],
  },
  {
    id: 'dice',
    name: ['Dice / IoU', 'Dice / IoU'],
    meaning: [
      'Overlap scores between two selections; 1 means exact overlap when defined. Dice 0.80 is not an 80% chance of disease. Both-empty cases are undefined here.',
      'درجات تطابق بين تحديدين؛ القيمة 1 تعني تطابقًا كاملًا عندما يكون المقياس معرّفًا. Dice بقيمة 0.80 لا يعني احتمال إصابة 80%. عندما يكون القناعان فارغين يعرض النظام قيمة غير معرّفة.',
    ],
  },
  {
    id: 'hd95',
    name: ['HD95', 'HD95'],
    meaning: [
      'A distance between mask boundaries in millimetres. Smaller values generally indicate closer boundaries. It may be unavailable when a boundary is missing.',
      'مقياس لمسافة بين حدود القناعين بالمليمتر. القيم الأصغر تدل عادة على حدود أقرب. قد يتعذر حسابه عند غياب أحد الحدود.',
    ],
  },
  {
    id: 'volume',
    name: ['Volume / connected components', 'الحجم / الأجزاء المتصلة'],
    meaning: [
      'Volume measures selected 3D space in mL. Connected components count separate parts of a mask; they are not automatically a count of strokes.',
      'الحجم يقيس الحيز المحدد ثلاثي الأبعاد بالملليلتر. الأجزاء المتصلة تعد أجزاء القناع المنفصلة، ولا تعني تلقائيًا عدد السكتات.',
    ],
  },
  {
    id: 'uncertainty',
    name: ['Probability / uncertainty / calibration', 'الاحتمال / عدم اليقين / المعايرة'],
    meaning: [
      'These describe model outputs and their statistical behaviour. Calibration compares probability estimates with reference outcomes; it needs representative data. None is automatically a diagnosis confidence score.',
      'تصف هذه المصطلحات مخرجات النموذج وسلوكها الإحصائي. تقارن المعايرة تقديرات الاحتمال بالنتائج المرجعية وتحتاج بيانات ممثلة. لا تعني أي منها تلقائيًا درجة ثقة بالتشخيص.',
    ],
  },
  {
    id: 'snapshot',
    name: ['Snapshot / data split', 'النسخة الثابتة / تقسيم البيانات'],
    meaning: [
      'A frozen list of cases and their training, validation or test assignments. Keeping the same person out of different splits helps avoid misleading evaluation.',
      'قائمة ثابتة للحالات وتوزيعها بين التدريب والتحقق والاختبار. منع ظهور الشخص نفسه في مجموعات مختلفة يساعد على تجنب تقييم مضلل.',
    ],
  },
  {
    id: 'reference',
    name: ['Reference / ground truth', 'المرجع / التحديد المرجعي'],
    meaning: [
      'The selection used to evaluate a prediction. It should be independently prepared and reviewed; it is not made reliable just by naming it ground truth.',
      'التحديد الذي نقارن به تنبؤ النموذج. يحتاج إعدادًا مستقلًا ومراجعة؛ تسميته حقيقة مرجعية لا تكفي لإثبات موثوقيته.',
    ],
  },
  {
    id: 'provenance',
    name: ['Provenance / SHA-256', 'مصدر النتيجة / SHA-256'],
    meaning: [
      'Records of inputs, model versions and processing steps. A file fingerprint helps detect changed bytes; it does not prove medical correctness.',
      'سجل للمدخلات وإصدارات النموذج وخطوات المعالجة. تساعد بصمة الملف على كشف تغير محتواه، ولا تثبت صحته الطبية.',
    ],
  },
] as const;
