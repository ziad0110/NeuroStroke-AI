'use client';

import { useLocale } from './i18n';

const text = {
  explorer: ['Brain explorer', 'استكشاف الدماغ'],
  intro: [
    'Explore anatomy from the outside to the inside.',
    'استكشف تشريح الدماغ من السطح إلى الداخل.',
  ],
  surface: ['Anatomical surface', 'المجسم التشريحي'],
  inside: ['Inside the brain · MRI', 'داخل الدماغ · MRI'],
  template: ['Human MRI reference', 'مرجع من MRI بشري'],
  identity: ['ICBM152 · 2009c symmetric · T1w · 1 mm', 'ICBM152 · 2009c متناظر · T1w · ١ مم'],
  description: [
    'A population average derived from human MRI, published by McGill / MNI. A healthy anatomical reference, not an individual patient or a stroke case.',
    'متوسط تشريحي مشتق من صور MRI بشرية، نشرته McGill / MNI. مرجع لأدمغة سليمة، وليس فحص مريض فردي أو حالة سكتة.',
  ],
  separate: [
    'This MRI and the Z-Anatomy surface are separate references. No registration between them or to your study is assumed.',
    'هذا الحجم والمجسم Z-Anatomy مرجعان مستقلان. لا نفترض تطابقهما مكانيًا مع بعضهما أو مع فحصك.',
  ],
  volume: ['Whole brain · 3D', 'الدماغ كاملًا · 3D'],
  cutaway: ['Cut into the brain', 'اكشف داخل الدماغ'],
  cutAxis: ['Cut direction', 'اتجاه القطع'],
  depth: ['Cut depth', 'عمق القطع'],
  position: ['Slice position', 'موضع الشريحة'],
  zoom: ['Magnification', 'التقريب'],
  interaction: [
    'Drag to rotate · scroll to zoom · use the cut depth to reveal internal tissue.',
    'اسحب للتدوير · مرّر للتقريب · حرّك عمق القطع لكشف الأنسجة الداخلية.',
  ],
  sliceHelp: [
    'Scroll through slices · drag to move the crosshair · use magnification to inspect detail.',
    'مرّر للتنقل بين الشرائح · اسحب لتحريك المؤشر · استخدم التقريب لفحص التفاصيل.',
  ],
  sliceExplanation: [
    'A 2D slice is a cross-section through a volume. Its outline changes with the slice position.',
    'الشريحة الثنائية مقطع داخل حجم ثلاثي الأبعاد؛ يتغيّر محيطها عند تغيير موضع القطع.',
  ],
  provenance: ['Source & processing', 'المصدر والمعالجة'],
  processing: [
    'Original T1w at 1 mm. The published brain mask removes surrounding tissue; intensity is quantized to 8 bits for display. No lesion is added.',
    'حجم T1w الأصلي بدقة ١ مم. أُزيلت الأنسجة المحيطة بقناع الدماغ المنشور وحُوّلت الشدة إلى ٨ بت للعرض. لم تُضف أي آفة.',
  ],
  referenceOnly: ['ANATOMICAL REFERENCE · NO AI RESULT', 'مرجع تشريحي · دون نتيجة AI'],
  phantom: ['SYNTHETIC TEST VOLUME · NOT HUMAN MRI', 'حجم اختبار اصطناعي · ليس MRI بشريًا'],
  uploaded: [
    'UPLOADED VOLUME · SOURCE NOT INDEPENDENTLY VERIFIED',
    'حجم مرفوع · لم يُتحقق من مصدره بصورة مستقلة',
  ],
  invitation: [
    'Looking for the shape and inner structure of a real brain?',
    'تريد رؤية شكل الدماغ وبنيته الداخلية؟',
  ],
  testExplanation: [
    'This geometric phantom tests the software. It does not reproduce human anatomy.',
    'هذه عينة هندسية لاختبار البرنامج ولا تمثل تشريح الدماغ البشري.',
  ],
  open: ['Open brain explorer', 'افتح مستكشف الدماغ'],
  licence: ['McGill permission & attribution', 'ترخيص McGill ونسب المصدر'],
} as const;

export function useAnatomyText() {
  const { locale } = useLocale();
  return (key: keyof typeof text) => text[key][locale === 'ar' ? 1 : 0];
}
