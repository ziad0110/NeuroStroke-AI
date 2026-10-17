'use client';
import { useState } from 'react';
import Link from 'next/link';
import { Database, LockKeyhole, Plus } from 'lucide-react';
import { api, type Account, type Study } from '@/lib/api';
import {
  type DataSource,
  type Dataset,
  type DatasetDetail,
  downloadJson,
} from '@/lib/research-api';
import { useLocale } from '@/lib/i18n';
import { useProject } from '@/lib/project-context';
import { useResearchText } from '@/lib/research-i18n';
import { useResource } from '@/lib/use-resource';
import { Badge, ErrorState, Loading } from './ui';
import { StudyPicker } from './study-picker';

function DatasetWorkspace({ id, account }: { id: string; account: Account }) {
  const r = useResearchText();
  const [page, setPage] = useState(0);
  const dataset = useResource<DatasetDetail>(`/datasets/${id}?offset=${page * 50}&limit=50`);
  const [study, setStudy] = useState<Study | null>(null);
  const [split, setSplit] = useState('train');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function act(path: string, body?: unknown) {
    setBusy(true);
    setError('');
    try {
      await api(path, { method: 'POST', ...(body ? { body: JSON.stringify(body) } : {}) });
      dataset.reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  if (dataset.loading) return <Loading />;
  if (dataset.error) return <ErrorState error={dataset.error} retry={dataset.reload} />;
  const data = dataset.data!;
  const writable = account.projects.some(
    (p) => p.id === data.project_id && ['admin', 'researcher', 'ml_engineer'].includes(p.role),
  );
  return (
    <>
      <section className="panel detail-panel">
        <div className="row wrap">
          <Database size={21} />
          <h2>{data.name}</h2>
          <Badge tone={data.locked ? 'teal' : 'amber'}>{r(data.locked ? 'frozen' : 'draft')}</Badge>
        </div>
        <p>
          {r('subjects')}: {data.subject_count} · {r('cohort')}: {data.study_count} ·{' '}
          {data.required_sequences.join(' / ')}
        </p>
        <p className="muted small">{r('splitHelp')}</p>
        {writable && !data.locked && (
          <button
            className="button primary"
            disabled={busy || !data.study_count}
            onClick={() => act(`/datasets/${id}/snapshots`)}
          >
            <LockKeyhole size={16} />
            {r('freeze')}
          </button>
        )}
        {data.snapshots.map((snapshot) => (
          <div className="snapshot-record" key={snapshot.id}>
            <strong>{r('snapshot')}</strong>
            <code className="hash" dir="ltr">
              {snapshot.sha256}
            </code>
            <button
              className="button"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  downloadJson(
                    `snapshot-${snapshot.id}.json`,
                    await api(`/dataset-snapshots/${snapshot.id}`),
                  );
                } catch (err) {
                  setError((err as Error).message);
                } finally {
                  setBusy(false);
                }
              }}
            >
              {r('exportSnapshot')}
            </button>
          </div>
        ))}
      </section>
      {error && (
        <div className="inline-error" role="alert">
          {error}
        </div>
      )}
      {!data.locked && writable && (
        <section className="panel detail-panel research-form">
          <h2>{r('addCase')}</h2>
          <StudyPicker projectId={data.project_id} value={study} onChange={setStudy} />
          <label>
            {r('split')}
            <select
              aria-label={r('split')}
              value={split}
              onChange={(e) => setSplit(e.target.value)}
            >
              <option value="train">train</option>
              <option value="val">val</option>
              <option value="test">test</option>
            </select>
          </label>
          <button
            className="button primary"
            disabled={!study || busy}
            onClick={() => act(`/datasets/${id}/cases`, { study_id: study!.id, split })}
          >
            {r('addCase')}
          </button>
        </section>
      )}
      <section className="panel detail-panel">
        <h2>{r('cohort')}</h2>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Study</th>
                <th>{r('subjects')}</th>
                <th>{r('split')}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {data.cases.map((item) => (
                <tr key={item.id}>
                  <td>
                    <Link className="text-link" href={`/studies/${item.study_id}`}>
                      {item.study_code}
                    </Link>
                  </td>
                  <td>{item.subject_code}</td>
                  <td>
                    <Badge>{item.split}</Badge>
                  </td>
                  <td>
                    {!data.locked && writable && (
                      <button
                        className="button small-button"
                        disabled={busy}
                        onClick={async () => {
                          setBusy(true);
                          try {
                            await api(`/datasets/${id}/subjects/${item.subject_id}`, {
                              method: 'DELETE',
                            });
                            dataset.reload();
                          } catch (err) {
                            setError((err as Error).message);
                          } finally {
                            setBusy(false);
                          }
                        }}
                      >
                        {r('removeSubject')}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="row">
          <button className="button" disabled={!page} onClick={() => setPage((n) => n - 1)}>
            {r('previous')}
          </button>
          <button
            className="button"
            disabled={(page + 1) * 50 >= data.study_count}
            onClick={() => setPage((n) => n + 1)}
          >
            {r('next')}
          </button>
        </div>
      </section>
    </>
  );
}

export function DatasetManager({ account, id }: { account: Account; id?: string }) {
  const { projectId, project } = useProject(account);
  if (id) return <DatasetWorkspace key={id} id={id} account={account} />;
  if (!project) return <div className="state">No project membership</div>;
  return (
    <DatasetCollection
      key={projectId}
      projectId={projectId}
      writable={['admin', 'researcher', 'ml_engineer'].includes(project.role)}
    />
  );
}
function DatasetCollection({ projectId, writable }: { projectId: string; writable: boolean }) {
  const { t } = useLocale();
  const r = useResearchText();
  const sources = useResource<DataSource[]>(`/data-sources?project_id=${projectId}`);
  const datasets = useResource<Dataset[]>(`/datasets?project_id=${projectId}`);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function source(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      await api('/data-sources', {
        method: 'POST',
        body: JSON.stringify({
          project_id: projectId,
          name: form.get('name'),
          public_url: form.get('url'),
          license_text: form.get('license'),
          permission_confirmed: form.get('permission') === 'on',
        }),
      });
      sources.reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function create(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      await api('/datasets', {
        method: 'POST',
        body: JSON.stringify({
          project_id: projectId,
          name: form.get('name'),
          source_id: form.get('source'),
          required_sequences: form.getAll('sequence'),
        }),
      });
      datasets.reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      {error && (
        <div className="inline-error" role="alert">
          {error}
        </div>
      )}
      {writable && (
        <div className="research-two-col">
          <form className="panel detail-panel research-form" onSubmit={source}>
            <h2>{r('createSource')}</h2>
            <label>
              {r('sourceName')}
              <input name="name" required minLength={2} maxLength={160} />
            </label>
            <label>
              {r('sourceUrl')}
              <input name="url" type="url" maxLength={1024} />
            </label>
            <label>
              {r('sourceLicense')}
              <textarea name="license" required minLength={5} maxLength={4000} rows={3} />
            </label>
            <label className="checkbox-label">
              <input name="permission" type="checkbox" required />
              {r('sourcePermission')}
            </label>
            <button className="button" disabled={busy}>
              {r('createSource')}
            </button>
          </form>
          <form className="panel detail-panel research-form" onSubmit={create}>
            <h2>{r('createDataset')}</h2>
            <label>
              {r('datasetName')}
              <input name="name" required minLength={2} maxLength={160} />
            </label>
            <label>
              {r('dataSource')}
              <select name="source" required>
                {!sources.data?.length && <option value="">{r('noSources')}</option>}
                {sources.data?.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
            </label>
            <div>
              <span>{r('requiredSequences')}</span>
              <div className="row wrap">
                {['DWI', 'ADC', 'FLAIR'].map((sequence) => (
                  <label className="checkbox-label" key={sequence}>
                    <input
                      type="checkbox"
                      name="sequence"
                      value={sequence}
                      defaultChecked={sequence === 'DWI'}
                    />
                    {sequence}
                  </label>
                ))}
              </div>
            </div>
            <p className="muted small">{r('splitHelp')}</p>
            <button className="button primary" disabled={busy || !sources.data?.length}>
              <Plus size={16} />
              {r('createDataset')}
            </button>
          </form>
        </div>
      )}
      {sources.error && <ErrorState error={sources.error} retry={sources.reload} />}
      {datasets.loading ? (
        <Loading />
      ) : datasets.error ? (
        <ErrorState error={datasets.error} retry={datasets.reload} />
      ) : (
        <div className="model-grid">
          {datasets.data?.map((dataset) => (
            <section className="panel model-card" key={dataset.id}>
              <Database size={24} />
              <h2>{dataset.name}</h2>
              <Badge tone={dataset.locked ? 'teal' : 'amber'}>
                {r(dataset.locked ? 'frozen' : 'draft')}
              </Badge>
              <p>
                {r('subjects')}: {dataset.subject_count} · {t('studies')}: {dataset.study_count}
              </p>
              <Link className="button" href={`/datasets/${dataset.id}`}>
                {r('details')}
              </Link>
            </section>
          ))}
          {!datasets.data?.length && <div className="state">{r('noDatasets')}</div>}
        </div>
      )}
    </>
  );
}
