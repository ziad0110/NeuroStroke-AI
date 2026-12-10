'use client';
import { use } from 'react';
import { notFound } from 'next/navigation';
import Link from 'next/link';
import {
  ArrowUpRight,
  LockKeyhole,
  ShieldCheck,
  Database,
  FlaskConical,
  UserRoundCheck,
  GitCompareArrows,
} from 'lucide-react';
import { type Account } from '@/lib/api';
import { useResource } from '@/lib/use-resource';
import { useLocale } from '@/lib/i18n';
import { PageHeading, Loading, ErrorState, Badge } from '@/components/ui';
import { ReportManager } from '@/components/report-manager';
import { ModelRegistry } from '@/components/model-registry';
import { DatasetManager } from '@/components/dataset-manager';
import { AnnotationManager } from '@/components/annotation-manager';
import { AnnotationEditor } from '@/components/annotation-editor';
import { ProjectAdmin } from '@/components/project-admin';
import { AccountSecurity } from '@/components/account-security';
import { ScienceWorkbench } from '@/components/science-workbench';
import { ChallengeLab } from '@/components/challenge-lab';
import { ExperimentWorkbench } from '@/components/experiment-workbench';
import { FeatureHelp } from '@/components/feature-help';
import { type FeatureId } from '@/lib/learning-content';
export default function ModulePage({
  params,
}: {
  params: Promise<{ section: string; slug?: string[] }>;
}) {
  const { section, slug } = use(params);
  const { t, locale, theme, toggleLocale, toggleTheme } = useLocale();
  const me = useResource<Account>('/me');
  const titles = {
    datasets: 'datasets',
    models: 'models',
    experiments: 'experiments',
    lab: 'lab',
    annotations: 'annotations',
    comparisons: 'comparisons',
    reports: 'reports',
    admin: 'admin',
    settings: 'settings',
  } as const;
  if (!(section in titles)) notFound();
  const key = titles[section as keyof typeof titles];
  const helpFeatures: Record<string, FeatureId> = {
    datasets: 'datasets',
    models: 'models',
    experiments: 'experiments',
    annotations: 'annotations',
    comparisons: 'comparisons',
    reports: 'reports',
    lab: slug?.[0] === 'evaluations' ? 'experiments' : 'challenge',
  };
  if (me.loading) return <Loading />;
  if (me.error) return <ErrorState error={me.error} retry={me.reload} />;
  return (
    <>
      <PageHeading
        eyebrow="EVIDENCE STUDIO / RESEARCH"
        title={t(key)}
        description={
          section === 'models' ? t('modelDesc') : section === 'settings' ? t('saved') : undefined
        }
      />
      {helpFeatures[section] && (
        <FeatureHelp
          feature={helpFeatures[section]}
          startCollapsed={section === 'annotations' && !!slug?.[0]}
        />
      )}
      {section === 'models' ? (
        <ModelRegistry id={slug?.[0]} />
      ) : section === 'experiments' ? (
        <ExperimentWorkbench account={me.data!} id={slug?.[0]} runId={slug?.[2]} />
      ) : section === 'datasets' ? (
        <DatasetManager account={me.data!} id={slug?.[0]} />
      ) : section === 'annotations' ? (
        slug?.[0] ? (
          <AnnotationEditor key={slug[0]} id={slug[0]} account={me.data!} />
        ) : (
          <AnnotationManager account={me.data!} />
        )
      ) : section === 'reports' ? (
        <ReportManager account={me.data!} id={slug?.[0]} />
      ) : section === 'comparisons' ? (
        <ScienceWorkbench account={me.data!} kind="comparisons" id={slug?.[0]} />
      ) : section === 'lab' && slug?.[0] === 'evaluations' ? (
        <ScienceWorkbench account={me.data!} kind="evaluations" id={slug?.[1]} />
      ) : section === 'lab' ? (
        <ChallengeLab account={me.data!} id={slug?.[0]} />
      ) : section === 'admin' ? (
        <ProjectAdmin account={me.data!} />
      ) : section === 'settings' ? (
        <>
          <section className="panel settings-panel">
            <div>
              <h2>{t('language')}</h2>
              <button className="button" onClick={toggleLocale}>
                {locale === 'en' ? 'العربية / RTL' : 'English / LTR'}
              </button>
            </div>
            <div>
              <h2>{t('theme')}</h2>
              <button className="button" onClick={toggleTheme}>
                {theme === 'dark' ? t('light') : t('dark')}
              </button>
            </div>
            <div>
              <h2>{me.data?.display_name}</h2>
              {me.data?.projects.map((p) => (
                <p key={p.id}>
                  {p.name} <Badge>{p.role}</Badge>
                </p>
              ))}
            </div>
          </section>
          <AccountSecurity account={me.data!} />
        </>
      ) : (
        <section className="panel planned-module">
          <div className="module-orbit">
            {section === 'datasets' ? (
              <Database />
            ) : section === 'annotations' ? (
              <UserRoundCheck />
            ) : section === 'comparisons' ? (
              <GitCompareArrows />
            ) : section === 'lab' ? (
              <FlaskConical />
            ) : (
              <ShieldCheck />
            )}
          </div>
          <Badge tone="amber">{t('notImplemented')}</Badge>
          <h2>
            {section === 'lab'
              ? slug?.[0] === 'evaluations'
                ? 'Evaluation / Ground truth'
                : t('challenge')
              : t(key)}
          </h2>
          <p>
            {section === 'annotations'
              ? t('humanWait')
              : section === 'lab'
                ? t('challengeWait')
                : t('nextPhase')}
          </p>
          <div className="row">
            <Link className="button" href="/studies">
              {t('back')}
              <ArrowUpRight size={16} />
            </Link>
            <button className="button" disabled>
              <LockKeyhole size={14} />
              {t('notImplemented')}
            </button>
          </div>
        </section>
      )}
    </>
  );
}
