'use client';
import Link from 'next/link';
import { Files, Layers3, Box, Users, ArrowUpRight, ScanLine } from 'lucide-react';
import { useLocale } from '@/lib/i18n';
import { useResource } from '@/lib/use-resource';
import { type Study, type Account, type Model } from '@/lib/api';
import { Loading, ErrorState, PageHeading, Badge } from '@/components/ui';
import { StudyTable } from '@/components/studies';
export default function Dashboard() {
  const { t } = useLocale();
  const studies = useResource<Study[]>('/studies');
  const me = useResource<Account>('/me');
  const models = useResource<Model[]>('/models');
  if (studies.loading) return <Loading />;
  if (studies.error) return <ErrorState error={studies.error} retry={studies.reload} />;
  const items = studies.data || [];
  return (
    <>
      <PageHeading
        eyebrow={t('studio')}
        title={t('dashboard')}
        description={t('overviewDesc')}
        action={
          <Link className="button primary" href="/studies/new">
            {t('new')}
            <ArrowUpRight size={17} />
          </Link>
        }
      />
      <div className="metrics-grid">
        {[
          [Files, t('registered'), items.length],
          [Layers3, t('availableSeq'), items.reduce((v, s) => v + s.sequences.length, 0)],
          [
            Box,
            t('connected'),
            models.data ? models.data.filter((m) => m.weights_available).length : '—',
          ],
          [Users, t('projects'), me.data?.projects.length ?? '—'],
        ].map(([Icon, label, val], i) => {
          const I = Icon as typeof Files;
          return (
            <div className="panel metric" key={i}>
              <div className="row">
                <I size={18} />
                <span>{label as string}</span>
              </div>
              <strong>{val as number | string}</strong>
              <small>{i === 2 ? t('noWeights') : t('source') + ' / API'}</small>
            </div>
          );
        })}
      </div>
      <div className="overview-callout">
        <div>
          <Badge tone="teal">STROKELENS / 01</Badge>
          <h2>{t('workspace')}</h2>
          <p>{t('synthetic')}</p>
          {items.find((s) => s.is_demo) && (
            <Link className="button" href={`/workspace/${items.find((s) => s.is_demo)!.id}`}>
              {t('open')}
              <ArrowUpRight size={17} />
            </Link>
          )}
        </div>
        <ScanLine size={100} strokeWidth={0.7} />
      </div>
      <StudyTable studies={items} />
    </>
  );
}
