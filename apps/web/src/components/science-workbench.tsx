'use client';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useState } from 'react';
import { api, type Account, type Study, type Prediction } from '@/lib/api';
import { useResource } from '@/lib/use-resource';
import { useResearchText } from '@/lib/research-i18n';
import { useProject } from '@/lib/project-context';
import { downloadJson, type Dataset, type DatasetDetail } from '@/lib/research-api';
import { Badge, ErrorState, Loading } from './ui';
import { StudyPicker } from './study-picker';
import { TemporalWorkbench } from './temporal-workbench';
import { TermHelp, FeatureHelp } from './feature-help';
const ComparisonViewer = dynamic(() => import('./comparison-viewer'), { ssr: false });
type Mask = {
  id: string;
  purpose: string;
  source: string;
  review_status: string | null;
  annotation_version_id: string | null;
  prediction_id: string | null;
  created_at: string;
};
type Metrics = {
  pipeline_version: string;
  dice: number | null;
  iou: number | null;
  precision_first_vs_second: number | null;
  recall_second_vs_first: number | null;
  hd95_mm: number | null;
  absolute_volume_difference_ml: number;
  [key: string]: unknown;
};
type Comparison = {
  id: string;
  study_id: string;
  first_asset_id: string;
  second_asset_id: string;
  result: Metrics;
  created_at: string;
};
type Evaluation = {
  id: string;
  study_id: string;
  prediction_id: string;
  reference_version_id: string;
  snapshot_id: string;
  purpose: string;
  metrics: Metrics;
  provenance: { synthetic_pipeline_check: boolean; [key: string]: unknown };
  created_at: string;
};

function MetricTable({ value }: { value: Metrics }) {
  const r = useResearchText();
  const rows = [
    ['Dice', value.dice],
    ['IoU', value.iou],
    [r('precision'), value.precision_first_vs_second],
    [r('recall'), value.recall_second_vs_first],
    ['HD95 (mm)', value.hd95_mm],
    [r('volumeDifference'), value.absolute_volume_difference_ml],
  ] as const;
  return (
    <>
      <div className="table-scroll">
        <table>
          <tbody>
            {rows.map(([name, number]) => (
              <tr key={name}>
                <th>
                  {name}
                  {name === 'Dice' || name === 'IoU' ? (
                    <TermHelp term="dice" />
                  ) : name === 'HD95 (mm)' ? (
                    <TermHelp term="hd95" />
                  ) : null}
                </th>
                <td className="mono">{number === null ? '—' : number.toFixed(4)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small muted">{r('metricHelp')}</p>
      <details className="provenance">
        <summary>
          {r('details')} · {value.pipeline_version}
        </summary>
        <pre>{JSON.stringify(value, null, 2)}</pre>
      </details>
    </>
  );
}
function maskLabel(mask: Mask) {
  return `${mask.source} · ${mask.review_status ?? mask.purpose} · ${mask.id.slice(0, 8)}`;
}

export function ScienceWorkbench({
  account,
  kind,
  id,
}: {
  account: Account;
  kind: 'comparisons' | 'evaluations';
  id?: string;
}) {
  const { projectId, project } = useProject(account);
  const [subTab, setSubTab] = useState<'comparison' | 'temporal'>('comparison');
  if (id) return <ScienceRecord key={`${kind}:${id}`} id={id} kind={kind} />;
  if (!project) return null;
  return (
    <div className="flex flex-col gap-4">
      {kind === 'comparisons' && (
        <div className="flex items-center gap-2 border-b border-border/40 pb-3">
          <button
            type="button"
            className={`button small ${subTab === 'comparison' ? 'selected-button font-medium' : ''}`}
            onClick={() => setSubTab('comparison')}
          >
            Single-Study Mask Comparison
          </button>
          <button
            type="button"
            className={`button small ${subTab === 'temporal' ? 'selected-button font-medium' : ''}`}
            onClick={() => setSubTab('temporal')}
          >
            Longitudinal Follow-up & Lesion Evolution (R14)
          </button>
        </div>
      )}
      {subTab === 'temporal' && kind === 'comparisons' ? (
        <>
          <FeatureHelp feature="temporal" />
          <TemporalWorkbench account={account} />
        </>
      ) : (
        <Workbench
          key={`${kind}:${projectId}`}
          projectId={projectId}
          writable={['admin', 'researcher', 'ml_engineer'].includes(project.role)}
          kind={kind}
        />
      )}
    </div>
  );
}
function ScienceRecord({ id, kind }: { id: string; kind: 'comparisons' | 'evaluations' }) {
  const r = useResearchText();
  const resource = useResource<Comparison | Evaluation>(`/${kind}/${id}`);
  if (resource.loading) return <Loading />;
  if (resource.error) return <ErrorState error={resource.error} retry={resource.reload} />;
  const row = resource.data!;
  return (
    <section className="panel detail-panel">
      <div className="row wrap">
        <Badge>{r(kind === 'comparisons' ? 'maskAgreement' : 'evaluationRecord')}</Badge>
        <button className="button" onClick={() => downloadJson(`${kind}-${id}.json`, row)}>
          {r('exportRecord')}
        </button>
      </div>
      <p className="muted">{r('agreementHelp')}</p>
      {'result' in row ? (
        <>
          <ComparisonViewer
            studyId={row.study_id}
            firstId={row.first_asset_id}
            secondId={row.second_asset_id}
          />
          <MetricTable value={row.result} />
        </>
      ) : (
        <>
          {row.provenance.synthetic_pipeline_check && (
            <Badge tone="amber">{r('syntheticMetrics')}</Badge>
          )}
          <MetricTable value={row.metrics} />
          <details className="provenance">
            <summary>{r('sourceRecord')}</summary>
            <pre>{JSON.stringify(row.provenance, null, 2)}</pre>
          </details>
        </>
      )}
    </section>
  );
}
function Workbench({
  projectId,
  writable,
  kind,
}: {
  projectId: string;
  writable: boolean;
  kind: 'comparisons' | 'evaluations';
}) {
  const r = useResearchText();
  const [study, setStudy] = useState<Study | null>(null);
  const [page, setPage] = useState(0);
  const records = useResource<(Comparison | Evaluation)[]>(
    `/${kind}?project_id=${projectId}&offset=${page * 50}`,
  );
  return (
    <>
      <section className="panel detail-panel research-form">
        <h2>{r(kind === 'comparisons' ? 'compareMasks' : 'evaluatePrediction')}</h2>
        <p className="muted">{r('agreementHelp')}</p>
        {writable && (
          <>
            <StudyPicker projectId={projectId} value={study} onChange={setStudy} />
            {study && (
              <ScienceForm
                key={`${kind}:${study.id}`}
                study={study}
                kind={kind}
                onCreated={records.reload}
              />
            )}
          </>
        )}
      </section>
      <section className="panel detail-panel">
        <h2>{r('history')}</h2>
        {records.loading ? (
          <Loading />
        ) : records.error ? (
          <ErrorState error={records.error} retry={records.reload} />
        ) : (
          <div className="research-list">
            {records.data?.map((item) => (
              <div className="research-list-item" key={item.id}>
                <div>
                  <strong>{item.id.slice(0, 8)}</strong>
                  <p className="small muted">{new Date(item.created_at).toLocaleString()}</p>
                </div>
                <Badge>
                  {'metrics' in item && item.provenance.synthetic_pipeline_check
                    ? r('syntheticMetrics')
                    : r('maskAgreement')}
                </Badge>
                <Link
                  className="button"
                  href={
                    kind === 'comparisons'
                      ? `/comparisons/${item.id}`
                      : `/lab/evaluations/${item.id}`
                  }
                >
                  {r('details')}
                </Link>
              </div>
            ))}
            {!records.data?.length && <p className="muted">{r('noRecords')}</p>}
          </div>
        )}
        <div className="row wrap pagination">
          <button className="button" disabled={!page} onClick={() => setPage((n) => n - 1)}>
            {r('previous')}
          </button>
          <button
            className="button"
            disabled={records.data?.length !== 50}
            onClick={() => setPage((n) => n + 1)}
          >
            {r('next')}
          </button>
        </div>
      </section>
    </>
  );
}
function ScienceForm({
  study,
  kind,
  onCreated,
}: {
  study: Study;
  kind: 'comparisons' | 'evaluations';
  onCreated: () => void;
}) {
  const r = useResearchText();
  const masks = useResource<Mask[]>(`/studies/${study.id}/masks`);
  const predictions = useResource<Prediction[]>(
    kind === 'evaluations' ? `/studies/${study.id}/predictions` : '',
  );
  const datasets = useResource<Dataset[]>(
    kind === 'evaluations' ? `/datasets?project_id=${study.project_id}` : '',
  );
  const [datasetId, setDatasetId] = useState('');
  const selectedDataset = datasetId || datasets.data?.find((item) => item.locked)?.id || '';
  const dataset = useResource<DatasetDetail>(selectedDataset ? `/datasets/${selectedDataset}` : '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [created, setCreated] = useState('');
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    const payload =
      kind === 'comparisons'
        ? {
            study_id: study.id,
            first_asset_id: form.get('first'),
            second_asset_id: form.get('second'),
          }
        : {
            prediction_id: form.get('prediction'),
            reference_version_id: form.get('reference'),
            snapshot_id: form.get('snapshot'),
            purpose: form.get('purpose'),
            training_exclusion_confirmed: form.get('exclusion') === 'on',
          };
    try {
      const row = await api<{ id: string }>(`/${kind}`, {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      setCreated(row.id);
      onCreated();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="research-form" onSubmit={submit}>
      {masks.loading && <Loading />}
      {masks.error && <ErrorState error={masks.error} retry={masks.reload} />}
      {kind === 'comparisons' ? (
        <>
          {(['first', 'second'] as const).map((name) => (
            <label key={name}>
              {r(name === 'first' ? 'firstMask' : 'secondMask')}
              <select name={name} required>
                {masks.data?.map((mask) => (
                  <option value={mask.id} key={mask.id}>
                    {maskLabel(mask)}
                  </option>
                ))}
              </select>
            </label>
          ))}
        </>
      ) : (
        <>
          <label>
            {r('predictionVersion')}
            <select name="prediction" required>
              {predictions.data
                ?.filter((p) => p.mask_asset_id)
                .map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.source} · {p.id.slice(0, 8)}
                  </option>
                ))}
            </select>
          </label>
          <label>
            {r('approvedReference')}
            <select name="reference" required>
              {masks.data
                ?.filter((m) => m.review_status === 'approved')
                .map((m) => (
                  <option value={m.annotation_version_id!} key={m.id}>
                    {maskLabel(m)}
                  </option>
                ))}
            </select>
          </label>
          <label>
            {r('frozenDataset')}
            <select value={selectedDataset} onChange={(e) => setDatasetId(e.target.value)}>
              {datasets.data
                ?.filter((d) => d.locked)
                .map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name}
                  </option>
                ))}
            </select>
          </label>
          <label>
            {r('snapshot')}
            <select name="snapshot" required>
              {dataset.data?.snapshots.map((s) => (
                <option value={s.id} key={s.id}>
                  {s.sha256.slice(0, 16)}
                </option>
              ))}
            </select>
          </label>
          <label>
            {r('evaluationPurpose')}
            <select name="purpose">
              <option value="validation">{r('validationSplit')}</option>
              <option value="held_out">{r('heldoutSplit')}</option>
            </select>
          </label>
          <label className="checkbox-label">
            <input name="exclusion" type="checkbox" />
            {r('exclusionAttestation')}
          </label>
          <p className="small muted">{r('evaluationHelp')}</p>
          {predictions.error && <ErrorState error={predictions.error} retry={predictions.reload} />}
          {datasets.error && <ErrorState error={datasets.error} retry={datasets.reload} />}
          {dataset.error && <ErrorState error={dataset.error} retry={dataset.reload} />}
        </>
      )}
      {error && (
        <div className="inline-error" role="alert">
          {error}
        </div>
      )}
      <button className="button primary" disabled={busy || !masks.data?.length}>
        {r(kind === 'comparisons' ? 'computeAgreement' : 'computeEvaluation')}
      </button>
      {created && (
        <Link
          className="button"
          href={kind === 'comparisons' ? `/comparisons/${created}` : `/lab/evaluations/${created}`}
        >
          {r('viewSavedResult')}
        </Link>
      )}
    </form>
  );
}
