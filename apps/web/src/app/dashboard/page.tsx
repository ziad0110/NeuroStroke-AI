'use client';
import Link from 'next/link';
import { Files, Layers3, Box, Users, ArrowUpRight, ScanLine } from 'lucide-react';
import { useLocale } from '@/lib/i18n';
import { useResource } from '@/lib/use-resource';
import { type Account } from '@/lib/api';
import { useProject } from '@/lib/project-context';
import { useResearchText } from '@/lib/research-i18n';
import type { StudyPage } from '@/components/study-picker';
import { Loading, ErrorState, PageHeading, Badge } from '@/components/ui';
import { StudyTable } from '@/components/studies';
export default function Dashboard() {
  const me = useResource<Account>('/me');
  if (me.loading) return <Loading />;
  if (me.error) return <ErrorState error={me.error} retry={me.reload} />;
  return me.data && <ProjectOverview account={me.data} />;
}
function ProjectOverview({ account }: { account: Account }) {
  const { t, locale } = useLocale();
  const r = useResearchText();
  const { projectId } = useProject(account);
  const studies = useResource<StudyPage>(
    projectId ? `/study-library?project_id=${projectId}&limit=8` : '',
  );
  const overview = useResource<{
    study_count: number;
    series_count: number;
    ready_model_versions: number;
    project_count: number;
    demo_study_id: string | null;
  }>(projectId ? `/overview?project_id=${projectId}` : '');
  if (studies.loading) return <Loading />;
  if (studies.error) return <ErrorState error={studies.error} retry={studies.reload} />;
  if (overview.error) return <ErrorState error={overview.error} retry={overview.reload} />;
  const items = studies.data?.items || [];
  const workspaceId =
    overview.data?.demo_study_id ?? items.find((study) => study.sequences.length)?.id;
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
      <div className="learning-dashboard-entry panel">
        <div>
          <strong>
            {locale === 'ar'
              ? 'جديد على المنصة؟ ابدأ بخطوات واضحة.'
              : 'New to the studio? Start with a guided introduction.'}
          </strong>
          <p>
            {locale === 'ar'
              ? 'افهم الأدوات وجرّب العينة الاصطناعية قبل العمل على بياناتك.'
              : 'Understand the tools and try the synthetic sample before working with your data.'}
          </p>
        </div>
        <Link href="/guide" className="button">
          {t('guide')}
          <ArrowUpRight size={16} />
        </Link>
      </div>
      <div className="metrics-grid">
        {[
          [Files, t('registered'), overview.data?.study_count ?? '—'],
          [Layers3, t('availableSeq'), overview.data?.series_count ?? '—'],
          [Box, r('activeModelVersions'), overview.data?.ready_model_versions ?? '—'],
          [Users, t('projects'), account.projects.length],
        ].map(([Icon, label, val], i) => {
          const I = Icon as typeof Files;
          return (
            <div className="panel metric" key={i}>
              <div className="row">
                <I size={18} />
                <span>{label as string}</span>
              </div>
              <strong>{val as number | string}</strong>
              <small>{t('source') + ' / API'}</small>
            </div>
          );
        })}
      </div>
      <div className="overview-callout">
        <div>
          <Badge tone="teal">STROKELENS / 01</Badge>
          <h2>{t('workspace')}</h2>
          <p>{overview.data?.demo_study_id ? t('synthetic') : t('overviewDesc')}</p>
          {workspaceId && (
            <Link className="button" href={`/workspace/${workspaceId}`}>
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
