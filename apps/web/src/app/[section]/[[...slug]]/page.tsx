'use client';
import { use, useState } from 'react';
import { notFound } from 'next/navigation';
import Link from 'next/link';
import {
  Box,
  ArrowUpRight,
  LockKeyhole,
  Download,
  Printer,
  ShieldCheck,
  Database,
  FlaskConical,
  UserRoundCheck,
  GitCompareArrows,
} from 'lucide-react';
import {
  api,
  downloadEvidence,
  type Account,
  type Manifest,
  type Model,
  type Study,
} from '@/lib/api';
import { useResource } from '@/lib/use-resource';
import { useLocale } from '@/lib/i18n';
import { PageHeading, Loading, ErrorState, Badge } from '@/components/ui';
function Models({ id }: { id?: string }) {
  const { t } = useLocale();
  const r = useResource<Model[]>('/models');
  if (r.loading) return <Loading />;
  if (r.error) return <ErrorState error={r.error} retry={r.reload} />;
  const items = id ? r.data?.filter((m) => m.id === id) : r.data;
  return (
    <div className="model-grid">
      {items?.length ? (
        items.map((m) => (
          <section className="panel model-card" key={m.id}>
            <div className="row">
              <span className="panel-icon dna">
                <Box size={22} />
              </span>
              <Badge tone="amber">DEMO / {m.adapter}</Badge>
            </div>
            <h2>{m.name}</h2>
            <p className="mono">{m.version}</p>
            <p>{t('noWeights')}</p>
            <div className="row">
              {m.required_sequences.map((s) => (
                <Badge key={s}>{s}</Badge>
              ))}
            </div>
            <hr />
            <p className="small muted">{t('dryrun')}</p>
            {!id && (
              <Link className="button" href={`/models/${m.id}`}>
                {t('details')}
                <ArrowUpRight size={16} />
              </Link>
            )}
          </section>
        ))
      ) : (
        <div className="state">{t('unavailable')}</div>
      )}
    </div>
  );
}
function ReportRecords() {
  const { t } = useLocale();
  const studies = useResource<Study[]>('/studies');
  const [record, setRecord] = useState<Manifest | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  return (
    <section className="panel report-panel">
      <h2>{t('export')}</h2>
      <p>{t('research')} · JSON / Browser print</p>
      <p className="muted small">PDF templates / report history: {t('notImplemented')}</p>
      {studies.loading ? (
        <Loading />
      ) : studies.error ? (
        <ErrorState error={studies.error} />
      ) : (
        <label>
          {t('studies')}
          <select
            defaultValue=""
            disabled={busy}
            onChange={async (e) => {
              if (!e.target.value) return;
              setBusy(true);
              setRecord(null);
              setError('');
              try {
                setRecord(await api<Manifest>(`/studies/${e.target.value}/viewer-manifest`));
              } catch (e) {
                setError((e as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            <option disabled value="">
              —
            </option>
            {studies.data?.map((s) => (
              <option key={s.id} value={s.id}>
                {s.study_code}
              </option>
            ))}
          </select>
        </label>
      )}
      {busy && <Loading />}
      {error && <div className="inline-error">{error}</div>}
      {record && (
        <div className="report-record">
          <h2>{record.study.study_code}</h2>
          <Badge tone="amber">{record.study.is_demo ? t('demo') : t('research')}</Badge>
          <p>{t('dryrun')}</p>
          <p className="mono">
            {record.measurement?.pipeline_version ?? '—'} / {record.measurement?.source ?? '—'}
          </p>
          {record.measurement && (
            <p>
              {t('volume')}: {record.measurement.volume_ml} mL ({t('measured')})
            </p>
          )}
          <div className="row">
            <button className="button" onClick={() => downloadEvidence(record)}>
              <Download size={17} />
              {t('export')}
            </button>
            <button className="button" onClick={() => window.print()}>
              <Printer size={17} />
              {t('print')}
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
function Admin({ me }: { me: Account }) {
  const { t } = useLocale();
  const id = me.projects[0]?.id;
  const r = useResource<unknown[]>(`/admin/audit?project_id=${id}`);
  if (r.loading) return <Loading />;
  if (r.error) return <ErrorState error={r.error} />;
  return (
    <section className="panel detail-panel">
      <h2>{t('admin')}</h2>
      <pre>{JSON.stringify(r.data, null, 2)}</pre>
    </section>
  );
}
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
      {section === 'models' ? (
        <Models id={slug?.[0]} />
      ) : section === 'reports' ? (
        <ReportRecords />
      ) : section === 'admin' ? (
        <Admin me={me.data!} />
      ) : section === 'settings' ? (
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
