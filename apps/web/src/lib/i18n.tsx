'use client';
import { createContext, useContext, useEffect, useState } from 'react';
const words = {
  guide: ['Start here', 'ابدأ هنا'],
  multiAgent: ['Hybrid & Agents', 'الهجين والوكلاء'],
  patientPortal: ['Patient Companion', 'بوابة المريض'],
  workspace: ['Workspace', 'مساحة العمل'],
  studies: ['Studies', 'الفحوص'],
  datasets: ['Datasets', 'مجموعات البيانات'],
  models: ['Models', 'النماذج'],
  experiments: ['Experiments', 'التجارب'],
  lab: ['Research Lab', 'مختبر الأبحاث'],
  annotations: ['Annotations', 'المراجعات'],
  comparisons: ['Comparisons', 'المقارنات'],
  reports: ['Reports', 'التقارير'],
  admin: ['Administration', 'الإدارة'],
  settings: ['Settings', 'الإعدادات'],
  dashboard: ['Overview', 'نظرة عامة'],
  new: ['New analysis', 'تحليل جديد'],
  research: ['RESEARCH USE ONLY', 'للاستخدام البحثي فقط'],
  disclaimer: [
    'Not for clinical diagnosis or treatment decisions.',
    'غير مخصص للتشخيص السريري أو قرارات العلاج.',
  ],
  demo: ['SYNTHETIC DEMO', 'عرض اصطناعي'],
  synthetic: [
    'Analytic phantom · No patient data · No AI prediction',
    'نموذج هندسي اصطناعي · دون بيانات مرضى أو تنبؤ AI',
  ],
  studio: ['EVIDENCE STUDIO', 'استوديو الأدلة'],
  subtitle: ['Explore the lesion. Examine the evidence.', 'استكشف الآفة. افحص الأدلة.'],
  load: ['Load & review', 'تحميل ومراجعة'],
  preprocessing: ['Preprocessing', 'المعالجة الأولية'],
  prediction: ['AI prediction', 'تنبؤ الذكاء الاصطناعي'],
  exploration: ['Exploration', 'الاستكشاف'],
  review: ['Human review', 'المراجعة البشرية'],
  report: ['Report', 'التقرير'],
  evidence: ['Evidence panel', 'لوحة الأدلة'],
  export: ['Export evidence', 'تصدير الأدلة'],
  original: ['Original', 'الأصل'],
  reference: ['Synthetic reference', 'مرجع اصطناعي'],
  overlay: ['Mask overlay', 'طبقة القناع'],
  opacity: ['Opacity', 'الشفافية'],
  color: ['Mask color', 'لون القناع'],
  compare: ['Compare', 'مقارنة'],
  reset: ['Reset view', 'إعادة ضبط العرض'],
  zoomin: ['Zoom in', 'تكبير'],
  zoomout: ['Zoom out', 'تصغير'],
  axial: ['Axial', 'محوري'],
  sagittal: ['Sagittal', 'سهمي'],
  coronal: ['Coronal', 'إكليلي'],
  multi: ['Multiplanar', 'متعدد المحاور'],
  render: ['3D volume', 'حجم ثلاثي الأبعاد'],
  anatomy: ['Anatomical reference', 'المرجع التشريحي'],
  anatomyTitle: ['Brain anatomy · 3D', 'تشريح الدماغ · ثلاثي الأبعاد'],
  mriMode: ['MRI & segmentation', 'صور MRI والتجزئة'],
  studyVolume: ['Study volume · 3D', 'حجم الفحص · 3D'],
  generalReference: ['GENERAL ANATOMICAL REFERENCE', 'مرجع تشريحي عام'],
  anatomyBoundary: [
    'Not registered to this study. No lesion overlay or study measurements are applied to this model.',
    'غير محاذى لهذا الفحص. لا تُسقط أقنعة الآفة أو قياسات الفحص على هذا المجسم.',
  ],
  anatomyPurpose: [
    'Explore the cortical surface, cerebellum and brainstem with a general educational model.',
    'استكشف سطح المخ والمخيخ وجذع الدماغ عبر مجسم تعليمي عام.',
  ],
  anatomyHelp: [
    'Drag: rotate · Scroll: zoom · R: reset · Arrow keys: rotate',
    'السحب: دوران · التمرير: تكبير · R: إعادة الضبط · الأسهم: دوران',
  ],
  anatomyLoading: ['Loading anatomical surface…', 'جارٍ تحميل سطح الدماغ التشريحي…'],
  anatomyError: [
    'Could not load the anatomical reference. WebGL2 is required; try loading it again.',
    'تعذر تحميل المرجع التشريحي. يلزم WebGL2؛ حاول تحميله مجددًا.',
  ],
  rotateLeft: ['Rotate left', 'تدوير لليسار'],
  rotateRight: ['Rotate right', 'تدوير لليمين'],
  surfaceOpacity: ['Surface opacity', 'عتامة السطح'],
  surfaceColor: ['Surface colour', 'لون السطح'],
  illumination: ['Lighting', 'الإضاءة'],
  matte: ['Soft', 'ناعمة'],
  polished: ['Polished', 'لامعة'],
  porcelain: ['Porcelain blue', 'أزرق خزفي'],
  neutral: ['Neutral', 'محايد'],
  teal: ['Teal', 'فيروزي'],
  sideView: ['Side view', 'منظر جانبي'],
  obliqueView: ['Oblique view', 'منظر مائل'],
  topView: ['Top view', 'منظر علوي'],
  referenceDetails: ['Reference details', 'تفاصيل المرجع'],
  referenceSource: ['Source & attribution', 'المصدر والإسناد'],
  licence: ['Licence', 'الترخيص'],
  cortex: ['Cortical surface', 'سطح المخ'],
  cerebellum: ['Cerebellum', 'المخيخ'],
  brainstem: ['Brainstem', 'جذع الدماغ'],
  backToMri: ['Return to study MRI', 'العودة إلى صور الفحص'],
  referenceMeasured: [
    'Study measurements are available in MRI & segmentation mode.',
    'تتوفر قياسات الفحص في وضع صور MRI والتجزئة.',
  ],
  anatomyQuality: [
    'Educational surface model. Its shape and detail come from the source geometry.',
    'مجسم سطحي تعليمي. يستمد شكله وتفاصيله من هندسة المصدر.',
  ],
  dna: ['Lesion DNA', 'بصمة الآفة'],
  dnaDesc: ['A reproducible geometric fingerprint', 'بصمة هندسية قابلة لإعادة الإنتاج'],
  volume: ['Mask volume', 'حجم القناع'],
  components: ['Connected components', 'المكونات المتصلة'],
  voxels: ['Labelled voxels', 'فوكسلات القناع'],
  centroid: ['Centroid · world mm', 'المركز · مم عالمي'],
  distribution: ['Slice distribution · voxel axis 2', 'التوزيع عبر المقاطع · محور فوكسل 2'],
  measured: ['MEASURED FROM SYNTHETIC MASK', 'محسوب من قناع اصطناعي'],
  source: ['Provenance', 'مصدر القياس'],
  trust: ['TrustMap', 'خريطة عدم اليقين'],
  unavailable: ['Not available', 'غير متاح'],
  trustReason: [
    'No probability map or validated uncertainty method has been supplied. A binary mask cannot establish confidence.',
    'لم تتوفر خريطة احتمالات أو طريقة موثقة لتقييم عدم اليقين. لا يمكن استنتاج الثقة من قناع ثنائي.',
  ],
  challenge: ['Model Challenge Lab', 'مختبر تحدي النماذج'],
  challengeDesc: [
    'Controlled perturbations. Traceable parameters.',
    'تغييرات مضبوطة ومعلمات قابلة للتتبع.',
  ],
  challengeWait: [
    'Model comparison requires a connected model. Preview intensity and noise changes on the synthetic volume only.',
    'تتطلب مقارنة التنبؤات نموذجًا متصلًا. يمكن معاينة تغييرات الشدة والتشويش على الحجم الاصطناعي فقط.',
  ],
  human: ['Human × AI', 'الإنسان × الذكاء الاصطناعي'],
  humanWait: [
    'Versioned editing and reviewer decisions are planned for the research integration phase. No review has been performed.',
    'تحرير الأقنعة بنسخ محفوظة وقرارات المراجعين ضمن مرحلة التكامل البحثي. لم تُجرَ مراجعة.',
  ],
  replay: ['NeuroReplay', 'سجل المعالجة'],
  replayDesc: [
    'Recorded events, not internal model reasoning.',
    'أحداث مسجلة؛ لا تمثل التفكير الداخلي للنموذج.',
  ],
  run: ['Run demo pipeline', 'تشغيل المسار التجريبي'],
  dryrun: [
    'Dry run only · No model inference or segmentation',
    'اختبار مسار فقط · دون استدلال أو تجزئة بنموذج',
  ],
  pending: ['Awaiting input', 'بانتظار المدخلات'],
  ready: ['Ready to explore', 'جاهز للاستكشاف'],
  locked: ['Requires model integration', 'يتطلب ربط النموذج'],
  loading: ['Loading research data…', 'جارٍ تحميل بيانات البحث…'],
  retry: ['Try again', 'إعادة المحاولة'],
  login: ['Sign in', 'تسجيل الدخول'],
  demoLogin: ['Enter synthetic demo', 'دخول العرض الاصطناعي'],
  logout: ['Sign out', 'تسجيل الخروج'],
  email: ['Email', 'البريد الإلكتروني'],
  password: ['Password', 'كلمة المرور'],
  signRequired: ['Sign in to your research workspace', 'سجّل الدخول لمساحة البحث'],
  loginDesc: [
    'Use your research account, or explore a clearly labelled synthetic study.',
    'استخدم حسابك البحثي أو استكشف فحصًا اصطناعيًا موسومًا بوضوح.',
  ],
  backendError: [
    'The API is unavailable. Start the backend using the README instructions.',
    'الخلفية غير متاحة. شغّل API وفق تعليمات README.',
  ],
  open: ['Open workspace', 'فتح مساحة العمل'],
  viewStudy: ['Study details', 'تفاصيل الفحص'],
  search: ['Filter by study or subject code…', 'تصفية برمز الفحص أو العينة…'],
  all: ['All studies', 'جميع الفحوص'],
  sequences: ['MRI sequences', 'تسلسلات MRI'],
  status: ['Status', 'الحالة'],
  created: ['Created', 'تاريخ الإنشاء'],
  subject: ['Subject code', 'رمز العينة'],
  code: ['Study code', 'رمز الفحص'],
  noStudies: ['No studies yet', 'لا توجد فحوص بعد'],
  noResults: ['No matching studies', 'لا توجد فحوص مطابقة'],
  overviewDesc: [
    'Your research, grounded in traceable evidence.',
    'بحثك قائم على أدلة قابلة للتتبع.',
  ],
  registered: ['Registered studies', 'الفحوص المسجلة'],
  availableSeq: ['Registered sequences', 'التسلسلات المسجلة'],
  connected: ['Connected AI weights', 'أوزان AI المتصلة'],
  projects: ['Accessible projects', 'المشاريع المتاحة'],
  recent: ['Study library', 'مكتبة الفحوص'],
  upload: ['Upload & inspect MRI', 'رفع وفحص MRI'],
  uploadDesc: [
    'Register a de-identified study, then validate a 3D NIfTI sequence. Files remain private.',
    'سجّل فحصًا منزوع الهوية ثم تحقق من تسلسل NIfTI ثلاثي الأبعاد. تُحفظ الملفات بشكل خاص.',
  ],
  project: ['Project', 'المشروع'],
  sequence: ['Sequence', 'التسلسل'],
  file: ['NIfTI file', 'ملف NIfTI'],
  attestation: [
    'I confirm this research file is de-identified and contains no personal clinical information.',
    'أؤكد أن الملف البحثي منزوع الهوية ولا يحتوي معلومات سريرية شخصية.',
  ],
  uploadButton: ['Validate & register', 'التحقق والتسجيل'],
  uploadBusy: ['Validating and storing…', 'جارٍ التحقق والتخزين…'],
  uploadHint: [
    'NIfTI-1 · 3D · explicit mm units and affine · up to 32 MB',
    'NIfTI-1 · ثلاثي الأبعاد · وحدات مم وتحويل affine صريح · حتى 32 MB',
  ],
  notPatient: [
    'Use research codes only. Do not enter names or identifying details.',
    'استخدم رموزًا بحثية فقط. لا تدخل أسماء أو معلومات تعريفية.',
  ],
  notImplemented: ['Planned research capability', 'قدرة بحثية مخططة'],
  nextPhase: [
    'This module awaits its data model and validated research workflow. The current release implements the study-to-viewer foundation.',
    'تنتظر هذه الوحدة نموذج بياناتها ومسارًا بحثيًا متحققًا منه. يطبق الإصدار الحالي أساس الفحوص والمستعرض.',
  ],
  back: ['Back to studies', 'العودة للفحوص'],
  modelDesc: [
    'Versioned adapters and explicit input requirements.',
    'موائمات بإصدارات ومتطلبات مدخلات صريحة.',
  ],
  noWeights: ['No trained weights connected', 'لم يتم ربط أوزان مدرّبة'],
  theme: ['Theme', 'المظهر'],
  language: ['Language', 'اللغة'],
  dark: ['Dark', 'داكن'],
  light: ['Light', 'فاتح'],
  saved: ['Preferences are saved on this device.', 'تُحفظ التفضيلات على هذا الجهاز.'],
  noImage: ['No validated volume available', 'لا يوجد حجم متحقق منه'],
  noImageDesc: [
    'Upload a supported NIfTI sequence to enable StrokeLens.',
    'ارفع تسلسل NIfTI مدعومًا لتفعيل StrokeLens.',
  ],
  noMask: [
    'No aligned mask is available. Measurements remain unavailable until a valid mask exists.',
    'لا يتوفر قناع محاذى. تبقى القياسات غير متاحة حتى توفير قناع صالح.',
  ],
  viewerError: [
    'The viewer could not load. WebGL2 is required; reload to renew file access.',
    'تعذر تحميل المستعرض. يلزم WebGL2؛ أعد التحميل لتجديد صلاحية الملفات.',
  ],
  help: [
    'Scroll: slices · Drag: crosshair · Right drag: contrast · Shift drag: pan',
    'التمرير: المقاطع · السحب: المؤشر · السحب الأيمن: التباين · Shift والسحب: التحريك',
  ],
  shortcut: ['M: mask · R: reset · Arrow keys: slices', 'M: القناع · R: الضبط · الأسهم: المقاطع'],
  preview: ['Perturbation preview', 'معاينة تغيير الصورة'],
  noise: ['Noise σ', 'التشويش σ'],
  intensity: ['Intensity gain', 'معامل الشدة'],
  seed: ['Random seed', 'البذرة العشوائية'],
  apply: ['Apply preview', 'تطبيق المعاينة'],
  previewOnly: [
    'Preview only — no prediction comparison or clinical simulation',
    'معاينة فقط — دون مقارنة تنبؤات أو محاكاة سريرية',
  ],
  landingTitle: ['Make every voxel an open question.', 'اجعل كل فوكسل بداية سؤال.'],
  landingDesc: [
    'An evidence workspace for ischemic stroke MRI research. Explore volumes, inspect segmentation geometry, and build a reproducible path from data to review.',
    'مساحة أدلة لبحث السكتة الدماغية الإقفارية بصور MRI. استكشف الأحجام وافحص هندسة الأقنعة وابنِ مسارًا قابلًا لإعادة الإنتاج من البيانات إلى المراجعة.',
  ],
  start: ['Explore the studio', 'استكشف المنصة'],
  phase: ['FOUNDATION RELEASE · 0.1', 'الإصدار التأسيسي · 0.1'],
  print: ['Print research record', 'طباعة سجل البحث'],
  unauthorized: ['Access restricted by your project role', 'الوصول مقيّد بصلاحية دورك في المشروع'],
  details: ['Geometry & provenance', 'الهندسة والمصدر'],
} as const;
type Key = keyof typeof words;
type Context = {
  locale: 'ar' | 'en';
  theme: 'dark' | 'light';
  t: (key: Key) => string;
  toggleLocale: () => void;
  toggleTheme: () => void;
};
const LocaleContext = createContext<Context | null>(null);
export function Providers({ children }: { children: React.ReactNode }) {
  const [locale, setLocale] = useState<'ar' | 'en'>('en');
  const [theme, setTheme] = useState<'dark' | 'light'>('dark');
  useEffect(() => {
    // Restore device preferences after hydration, preserving deterministic server HTML.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLocale(localStorage.getItem('ns-locale') === 'ar' ? 'ar' : 'en');
    setTheme(localStorage.getItem('ns-theme') === 'light' ? 'light' : 'dark');
  }, []);
  useEffect(() => {
    document.documentElement.lang = locale;
    document.documentElement.dir = locale === 'ar' ? 'rtl' : 'ltr';
    localStorage.setItem('ns-locale', locale);
  }, [locale]);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('ns-theme', theme);
  }, [theme]);
  return (
    <LocaleContext.Provider
      value={{
        locale,
        theme,
        t: (k) => words[k][locale === 'ar' ? 1 : 0],
        toggleLocale: () => setLocale((v) => (v === 'ar' ? 'en' : 'ar')),
        toggleTheme: () => setTheme((v) => (v === 'dark' ? 'light' : 'dark')),
      }}
    >
      {children}
    </LocaleContext.Provider>
  );
}
export function useLocale() {
  const ctx = useContext(LocaleContext);
  if (!ctx) throw new Error('Missing locale provider');
  return ctx;
}
