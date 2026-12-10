'use client';
import Link from 'next/link';
import * as Dialog from '@radix-ui/react-dialog';
import { BookOpen, CircleHelp, X } from 'lucide-react';
import { useLocale } from '@/lib/i18n';
import { useExperience } from '@/lib/experience-context';
import { getFeature, glossary, localize, type FeatureId } from '@/lib/learning-content';

export function FeatureHelp({
  feature,
  startCollapsed = false,
}: {
  feature: FeatureId;
  startCollapsed?: boolean;
}) {
  const { locale } = useLocale();
  const { mode } = useExperience();
  const entry = getFeature(feature);
  return (
    <details
      key={`${feature}:${mode}:${startCollapsed}`}
      className="feature-help"
      open={mode === 'simple' && !startCollapsed}
    >
      <summary>
        <BookOpen size={16} />
        {locale === 'ar' ? 'كيف أستخدم هذه الأداة؟' : 'How do I use this tool?'}
      </summary>
      <div className="feature-help-body">
        <p>{localize(entry.purpose, locale)}</p>
        <dl>
          <dt>{locale === 'ar' ? 'ما الذي أحتاجه؟' : 'What do I need?'}</dt>
          <dd>{localize(entry.needs, locale)}</dd>
          <dt>{locale === 'ar' ? 'كيف أقرأ النتيجة؟' : 'How do I read the result?'}</dt>
          <dd>{localize(entry.result, locale)}</dd>
          <dt>{locale === 'ar' ? 'الخطوة التالية' : 'Next step'}</dt>
          <dd>{localize(entry.next, locale)}</dd>
        </dl>
        <Link className="text-link" href={`/guide#feature-${feature}`}>
          {locale === 'ar' ? 'الشرح في دليل الميزات' : 'Read the feature guide'}
        </Link>
      </div>
    </details>
  );
}

export function TermHelp({ term }: { term: (typeof glossary)[number]['id'] }) {
  const { locale } = useLocale();
  const entry = glossary.find((item) => item.id === term)!;
  const title = localize(entry.name, locale);
  return (
    <Dialog.Root>
      <Dialog.Trigger asChild>
        <button
          type="button"
          className="term-help"
          aria-label={`${locale === 'ar' ? 'شرح' : 'Explain'} ${title}`}
        >
          <CircleHelp size={15} />
        </button>
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="dialog-overlay" />
        <Dialog.Content className="dialog-content">
          <Dialog.Title>{title}</Dialog.Title>
          <Dialog.Description>{localize(entry.meaning, locale)}</Dialog.Description>
          <Link href={`/guide#term-${term}`} className="text-link">
            {locale === 'ar' ? 'افتح قاموس المصطلحات' : 'Open the glossary'}
          </Link>
          <Dialog.Close
            className="icon-button dialog-close"
            aria-label={locale === 'ar' ? 'إغلاق الشرح' : 'Close explanation'}
          >
            <X size={18} />
          </Dialog.Close>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
