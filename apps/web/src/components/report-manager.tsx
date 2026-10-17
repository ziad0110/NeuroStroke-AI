'use client';
import Link from 'next/link';
import { useState } from 'react';
import { api, type Account, type Study } from '@/lib/api';
import { useLocale } from '@/lib/i18n';
import { useResearchText } from '@/lib/research-i18n';
import { useProject } from '@/lib/project-context';
import { useResource } from '@/lib/use-resource';
import { downloadJson } from '@/lib/research-api';
import { Badge, ErrorState, Loading } from './ui';
import { StudyPicker } from './study-picker';

type Report = {
  id: string;
  study_id: string;
  study_code: string;
  language: string;
  sha256: string;
  template_version: string;
  created_at: string;
  record?: Record<string, unknown>;
};
type Mask = {
  id: string;
  source: string;
  purpose: string;
  prediction_id: string | null;
  review_status: string | null;
};
export function ReportManager({ account, id }: { account: Account; id?: string }) {
  const { projectId, project } = useProject(account);
  if (id) return <ReportRecord key={id} id={id} />;
  if (!project) return null;
  return (
    <Reports
      key={projectId}
      projectId={projectId}
      writable={['admin', 'researcher', 'ml_engineer', 'reviewer'].includes(project.role)}
    />
  );
}
function ReportRecord({ id }: { id: string }) {
  const r = useResearchText();
  const report = useResource<Report>(`/reports/${id}`);
  if (report.loading) return <Loading />;
  if (report.error) return <ErrorState error={report.error} retry={report.reload} />;
  const row = report.data!;
  return (
    <section className="panel detail-panel">
      <h2>{row.study_code}</h2>
      <p>
        {row.template_version} · {row.language.toUpperCase()}
      </p>
      <div className="row wrap">
        <a className="button primary" href={`/api/v1/reports/${id}/content`} download>
          {r('downloadPdf')}
        </a>
        <button className="button" onClick={() => downloadJson(`report-${id}.json`, row.record)}>
          {r('exportRecord')}
        </button>
      </div>
      <p className="hash small">SHA-256: {row.sha256}</p>
      <details className="provenance">
        <summary>{r('sourceRecord')}</summary>
        <pre>{JSON.stringify(row.record, null, 2)}</pre>
      </details>
    </section>
  );
}
function Reports({ projectId, writable }: { projectId: string; writable: boolean }) {
  const r = useResearchText();
  const [study, setStudy] = useState<Study | null>(null);
  const [page, setPage] = useState(0);
  const reports = useResource<Report[]>(`/reports?project_id=${projectId}&offset=${page * 50}`);
  return (
    <>
      {writable && (
        <section className="panel detail-panel research-form">
          <h2>{r('createReport')}</h2>
          <p className="muted">{r('reportHelp')}</p>
          <StudyPicker projectId={projectId} value={study} onChange={setStudy} />
          {study && <ReportForm key={study.id} study={study} onCreated={reports.reload} />}
        </section>
      )}
      <section className="panel detail-panel">
        <h2>{r('reportHistory')}</h2>
        {reports.loading ? (
          <Loading />
        ) : reports.error ? (
          <ErrorState error={reports.error} retry={reports.reload} />
        ) : (
          <div className="research-list">
            {reports.data?.map((row) => (
              <div className="research-list-item" key={row.id}>
                <div>
                  <strong>{row.study_code}</strong>
                  <p className="small muted">
                    {new Date(row.created_at).toLocaleString()} · {row.template_version}
                  </p>
                </div>
                <Badge>{row.language.toUpperCase()}</Badge>
                <Link className="button" href={`/reports/${row.id}`}>
                  {r('details')}
                </Link>
                <a className="button" href={`/api/v1/reports/${row.id}/content`} download>
                  {r('downloadPdf')}
                </a>
              </div>
            ))}
            {!reports.data?.length && <p>{r('noRecords')}</p>}
          </div>
        )}
        <div className="row wrap pagination">
          <button className="button" disabled={!page} onClick={() => setPage((n) => n - 1)}>
            {r('previous')}
          </button>
          <button
            className="button"
            disabled={reports.data?.length !== 50}
            onClick={() => setPage((n) => n + 1)}
          >
            {r('next')}
          </button>
        </div>
      </section>
    </>
  );
}
function ReportForm({ study, onCreated }: { study: Study; onCreated: () => void }) {
  const r = useResearchText();
  const { locale } = useLocale();
  const masks = useResource<Mask[]>(`/studies/${study.id}/masks`);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [created, setCreated] = useState('');
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    const selected = masks.data?.find((m) => m.id === form.get('mask'));
    try {
      const report = await api<{ id: string }>('/reports', {
        method: 'POST',
        body: JSON.stringify({
          study_id: study.id,
          language: form.get('language'),
          ...(selected?.prediction_id
            ? { prediction_id: selected.prediction_id }
            : selected
              ? { mask_asset_id: selected.id }
              : {}),
        }),
      });
      setCreated(report.id);
      onCreated();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="research-form" onSubmit={submit}>
      <label>
        {r('maskVersion')}
        <select name="mask">
          <option value="">{r('currentReference')}</option>
          {masks.data?.map((mask) => (
            <option key={mask.id} value={mask.id}>
              {mask.source} · {mask.review_status ?? mask.purpose} · {mask.id.slice(0, 8)}
            </option>
          ))}
        </select>
      </label>
      <label>
        {r('reportLanguage')}
        <select name="language" defaultValue={locale}>
          <option value="en">English</option>
          <option value="ar">العربية</option>
        </select>
      </label>
      {masks.error && <ErrorState error={masks.error} retry={masks.reload} />}
      {error && (
        <div className="inline-error" role="alert">
          {error}
        </div>
      )}
      <button className="button primary" disabled={busy || masks.loading}>
        {r('createReport')}
      </button>
      {created && (
        <Link className="button" href={`/reports/${created}`}>
          {r('viewSavedResult')}
        </Link>
      )}
    </form>
  );
}
