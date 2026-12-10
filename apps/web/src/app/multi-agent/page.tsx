'use client';

import { useLocale } from '@/lib/i18n';
import { PageHeading } from '@/components/ui';
import { MultiAgentStudio } from '@/components/multi-agent-studio';

export default function MultiAgentPage() {
  const { locale } = useLocale();
  const ar = locale === 'ar';
  return (
    <>
      <PageHeading
        eyebrow="PLAN A + RESEARCH TRACK C · HYBRID CNN + ViT + 5 AGENTS"
        title={ar ? 'النموذج الهجين ومنظومة الوكلاء الخمسة' : 'Hybrid CNN + ViT & 5-Agent Studio'}
        description={
          ar
            ? 'دمج CNN + ViT بآلية MoE مع خرائط Grad-CAM (مناطق الانتباه) والقواعد السريرية العصبية-الرمزية (المؤشرات الطبية ← if ...) ونتائج المقارنة الإحصائية.'
            : 'Confidence-Gated CNN + ViT MoE fusion, Multi-Branch Grad-CAM localization, 5-agent Neuro-Symbolic reasoning, and paired statistical ablation benchmarks.'
        }
      />
      <MultiAgentStudio />
    </>
  );
}
