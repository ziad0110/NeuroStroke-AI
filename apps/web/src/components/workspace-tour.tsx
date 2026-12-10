'use client';
import Link from 'next/link';
import { BookOpen, ChevronLeft, ChevronRight, Play, X } from 'lucide-react';
import { useLocale } from '@/lib/i18n';
import { localize } from '@/lib/learning-content';

const steps = [
  {
    title: ['Start with the original image', 'ابدأ بالصورة الأصلية'],
    text: [
      'The mask is hidden. Scroll over the image to move through slices, or use the slice arrows. The sample is a geometric phantom, not a patient scan.',
      'التحديد مخفي الآن. مرّر فوق الصورة للتنقل بين المقاطع أو استخدم أسهم المقاطع. العينة نموذج هندسي اصطناعي وليست فحص مريض.',
    ],
  },
  {
    title: ['Show the selected region', 'أظهر المنطقة المحددة'],
    text: [
      'The coloured mask is now visible. Toggle Mask overlay to compare your view. The percentage beside Opacity only controls colour visibility; it is not model confidence.',
      'ظهرت طبقة التحديد الملوّنة. استخدم زر طبقة القناع لإظهارها وإخفائها. النسبة بجانب الشفافية تتحكم بوضوح اللون فقط، ولا تعني ثقة النموذج.',
    ],
  },
  {
    title: ['Compare with the original', 'قارن بالصورة الأصلية'],
    text: [
      'Move the comparison divider below the image. It separates the original view from the same image with its mask. This sample mask is a known synthetic reference.',
      'حرّك فاصل المقارنة أسفل الصورة. يفصل بين الأصل والصورة نفسها مع التحديد. قناع هذه العينة مرجع اصطناعي معلوم.',
    ],
  },
  {
    title: ['Read the measurements', 'افهم القياسات'],
    text: [
      'Look at the measurements panel. Volume describes the coloured selection in mL. Connected components count separate mask parts, not automatically separate strokes. Use the question marks for explanations.',
      'انظر إلى لوحة القياسات. الحجم يصف الحيز الملوّن بالملليلتر. الأجزاء المتصلة تعد أجزاء القناع المنفصلة، ولا تعني تلقائيًا سكتات منفصلة. افتح علامات الاستفهام لقراءة الشرح.',
    ],
  },
  {
    title: ['Know where results come from', 'تعرّف على مصدر النتائج'],
    text: [
      'Export evidence saves the current research record. Reports provides saved PDF workflows subject to your role. This tour has not run AI, approved a review or created a report.',
      'تصدير الأدلة يحفظ سجل البحث الحالي. صفحة التقارير تتيح مسارات PDF المحفوظة حسب صلاحياتك. هذه الجولة لم تشغّل ذكاء اصطناعيًا ولم تعتمد مراجعة أو تنشئ تقريرًا.',
    ],
  },
] as const;

export function WorkspaceTour({
  isDemo,
  hasMask,
  step,
  onStep,
}: {
  isDemo: boolean;
  hasMask: boolean;
  step: number | null;
  onStep: (step: number | null) => void;
}) {
  const { locale } = useLocale();
  const ar = locale === 'ar';
  if (!isDemo || !hasMask)
    return (
      <div className="learning-workspace-entry">
        <BookOpen size={16} />
        <Link href="/guide" className="text-link">
          {ar
            ? 'تعرّف على الأدوات في دليل البداية'
            : 'Understand the tools in the getting started guide'}
        </Link>
      </div>
    );
  if (step === null)
    return (
      <div className="learning-workspace-entry">
        <span>{ar ? 'أول مرة تستخدم مساحة العمل؟' : 'First time in the workspace?'}</span>
        <button className="button small-button" onClick={() => onStep(0)}>
          <Play size={15} />
          {ar ? 'ابدأ الجولة التعليمية' : 'Start guided tour'}
        </button>
        <Link className="text-link small" href="/guide">
          {ar ? 'دليل الميزات' : 'Feature guide'}
        </Link>
      </div>
    );
  const current = steps[step];
  return (
    <section
      className="panel workspace-tour"
      aria-label={ar ? 'الجولة التعليمية' : 'Guided tour'}
      data-testid="workspace-tour"
    >
      <div className="tour-top">
        <span className="eyebrow">
          {ar
            ? `الخطوة ${step + 1} من ${steps.length} · عينة اصطناعية`
            : `Step ${step + 1} of ${steps.length} · Synthetic sample`}
        </span>
        <button
          className="icon-button"
          aria-label={ar ? 'إغلاق الجولة' : 'Close tour'}
          onClick={() => onStep(null)}
        >
          <X size={17} />
        </button>
      </div>
      <div aria-live="polite" aria-atomic="true">
        <h2>{localize(current.title, locale)}</h2>
        <p>{localize(current.text, locale)}</p>
      </div>
      <div className="tour-bottom">
        <div className="tour-progress" aria-hidden="true">
          {steps.map((_, index) => (
            <span className={index === step ? 'active' : ''} key={index} />
          ))}
        </div>
        <div className="row wrap">
          {step === steps.length - 1 && (
            <Link href="/reports" className="text-link">
              {ar ? 'افتح صفحة التقارير' : 'Open reports'}
            </Link>
          )}
          <button
            className="button small-button"
            disabled={step === 0}
            onClick={() => onStep(step - 1)}
          >
            <ChevronLeft size={16} />
            {ar ? 'السابق' : 'Previous'}
          </button>
          <button
            className="button primary small-button"
            onClick={() => onStep(step === steps.length - 1 ? null : step + 1)}
          >
            {step === steps.length - 1
              ? ar
                ? 'إنهاء الجولة'
                : 'Finish tour'
              : ar
                ? 'التالي'
                : 'Next'}
            <ChevronRight size={16} />
          </button>
        </div>
      </div>
    </section>
  );
}
