'use client';
import { use } from 'react';
import Link from 'next/link';
import { ArrowUpRight } from 'lucide-react';
import { type Manifest } from '@/lib/api';
import { useResource } from '@/lib/use-resource';
import { useLocale } from '@/lib/i18n';
import { PageHeading, Loading, ErrorState, Badge } from '@/components/ui';
export default function StudyPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { t } = useLocale();
  const r = useResource<Manifest>(`/studies/${id}/viewer-manifest`);
  if (r.loading) return <Loading />;
  if (r.error) return <ErrorState error={r.error} retry={r.reload} />;
  const m = r.data!;
  return (
    <>
      <PageHeading
        eyebrow={t('viewStudy')}
        title={m.study.study_code}
        description={m.study.is_demo ? t('synthetic') : t('research')}
        action={
          <Link className="button primary" href={`/workspace/${id}`}>
            {t('open')}
            <ArrowUpRight size={18} />
          </Link>
        }
      />
      <section className="panel detail-panel">
        <Badge tone={m.study.is_demo ? 'amber' : 'teal'}>
          {m.study.is_demo ? t('demo') : t('research')}
        </Badge>
        <h2>{t('details')}</h2>
        <p className="mono">{m.study.subject_code}</p>
        {m.volumes.map((v) => (
          <div className="geometry-row" key={v.sequence}>
            <Badge>{v.sequence}</Badge>
            <span className="mono">{v.geometry.shape.join(' × ')}</span>
            <span>{v.geometry.spacing.join(' × ')} mm</span>
            <Badge tone="teal">{v.geometry.orientation}</Badge>
            <details>
              <summary>Affine</summary>
              <pre dir="ltr">{JSON.stringify(v.geometry.affine, null, 2)}</pre>
            </details>
          </div>
        ))}
        {!m.volumes.length && <p>{t('noImage')}</p>}
      </section>
    </>
  );
}
