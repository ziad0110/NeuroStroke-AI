'use client';
import { TermHelp } from './feature-help';
import { useEffect, useState } from 'react';
import Link from 'next/link';
import { Trophy, Play, Download, ExternalLink, Plus, GitCompare } from 'lucide-react';
import { api, type Account } from '@/lib/api';
import { useResource } from '@/lib/use-resource';
import { useResearchText } from '@/lib/research-i18n';
import { useProject } from '@/lib/project-context';
import { downloadJson } from '@/lib/research-api';
import { Badge, ErrorState, Loading } from './ui';

export type ExperimentRecord = {
  id: string;
  project_id: string;
  name: string;
  objective: string | null;
  snapshot_id: string;
  snapshot_sha256: string | null;
  runs_count: number;
  created_by: string;
  created_at: string;
};

export type CaseResult = {
  study_id: string;
  study_code: string;
  subject_code: string;
  split: 'val' | 'test';
  status: 'evaluated' | 'pending_reference' | 'pending_prediction' | 'grid_mismatch';
  prediction_asset_id?: string;
  reference_asset_id?: string;
  dice?: number | null;
  iou?: number | null;
  hd95_mm?: number | null;
  volume_difference_ml?: number | null;
  first_volume_ml?: number | null;
  second_volume_ml?: number | null;
};

export type MetricDistribution = {
  mean: number | null;
  std: number | null;
  median: number | null;
  iqr: number | null;
  min: number | null;
  max: number | null;
};

export type ExperimentRunRecord = {
  id: string;
  project_id: string;
  experiment_id: string;
  experiment_name: string | null;
  snapshot_id: string | null;
  model_version_id: string;
  model_name: string | null;
  model_version: string | null;
  adapter: string | null;
  split: 'val' | 'test';
  status: string;
  parameters: Record<string, unknown>;
  aggregated_metrics: {
    case_count: number;
    evaluated_count: number;
    dice: MetricDistribution;
    iou: MetricDistribution;
    hd95_mm: MetricDistribution | null;
    volume_error_ml: MetricDistribution | null;
    success_rate_above_70: number;
  };
  case_results: CaseResult[];
  provenance: Record<string, unknown>;
  created_by: string;
  created_at: string;
};

type SnapshotItem = {
  id: string;
  dataset_id: string;
  dataset_name: string | null;
  sha256: string;
  case_count: number;
  created_at: string | null;
};

type ModelItem = {
  id: string;
  name: string;
  version: string;
  adapter: string;
  status: string;
};

type LeaderboardResponse = {
  snapshot_id: string;
  snapshot_sha256: string;
  split: 'val' | 'test';
  leaderboard: ExperimentRunRecord[];
};

export function ExperimentWorkbench({
  account,
  id,
  runId,
}: {
  account: Account;
  id?: string;
  runId?: string;
}) {
  const { projectId, project } = useProject(account);
  if (!project) return null;
  return (
    <ExperimentDashboard
      projectId={projectId}
      activeExperimentId={id}
      activeRunId={runId}
      writable={['admin', 'researcher', 'ml_engineer'].includes(project.role)}
    />
  );
}

function ExperimentDashboard({
  projectId,
  activeExperimentId,
  writable,
}: {
  projectId: string;
  activeExperimentId?: string;
  activeRunId?: string;
  writable: boolean;
}) {
  const r = useResearchText();
  const [selectedExperimentId, setSelectedExperimentId] = useState<string | null>(
    activeExperimentId || null,
  );
  const [selectedRun, setSelectedRun] = useState<ExperimentRunRecord | null>(null);
  const [showNewExperiment, setShowNewExperiment] = useState(false);
  const [activeSplit, setActiveSplit] = useState<'val' | 'test'>('val');

  // Form states for creating experiment
  const [newName, setNewName] = useState('');
  const [newObjective, setNewObjective] = useState('');
  const [newSnapshotId, setNewSnapshotId] = useState('');
  const [createBusy, setCreateBusy] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  // Form states for running benchmark
  const [selectedModelId, setSelectedModelId] = useState('');
  const [runSplit, setRunSplit] = useState<'val' | 'test'>('val');
  const [attestationConfirmed, setAttestationConfirmed] = useState(false);
  const [runBusy, setRunBusy] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);

  // Resources
  const experiments = useResource<ExperimentRecord[]>(`/experiments?project_id=${projectId}`);
  const snapshots = useResource<SnapshotItem[]>(`/dataset-snapshots?project_id=${projectId}`);
  const models = useResource<ModelItem[]>(`/models?project_id=${projectId}`);

  const activeExperiment = experiments.data?.find((e) => e.id === selectedExperimentId) || null;

  // Active snapshot id comes from selected experiment or fallback to first snapshot
  const currentSnapshotId = activeExperiment?.snapshot_id || snapshots.data?.[0]?.id || null;

  // Leaderboard resource
  const leaderboard = useResource<LeaderboardResponse>(
    currentSnapshotId
      ? `/experiments/leaderboard?snapshot_id=${currentSnapshotId}&split=${activeSplit}`
      : null,
  );

  // Runs for selected experiment
  const experimentRuns = useResource<ExperimentRunRecord[]>(
    selectedExperimentId ? `/experiments/${selectedExperimentId}/runs` : null,
  );

  const handleCreateExperiment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newName.trim() || !newSnapshotId) return;
    setCreateBusy(true);
    setCreateError(null);
    try {
      const res = await api<ExperimentRecord>('/experiments', {
        method: 'POST',
        body: JSON.stringify({
          name: newName.trim(),
          objective: newObjective.trim() || null,
          snapshot_id: newSnapshotId,
        }),
      });
      setShowNewExperiment(false);
      setNewName('');
      setNewObjective('');
      experiments.reload();
      setSelectedExperimentId(res.id);
    } catch (err) {
      setCreateError((err as Error).message);
    } finally {
      setCreateBusy(false);
    }
  };

  const handleRunBenchmark = async () => {
    if (!selectedExperimentId || !selectedModelId) return;
    if (runSplit === 'test' && !attestationConfirmed) {
      setRunError(r('exclusionAttestation'));
      return;
    }
    setRunBusy(true);
    setRunError(null);
    try {
      const res = await api<ExperimentRunRecord>(`/experiments/${selectedExperimentId}/runs`, {
        method: 'POST',
        body: JSON.stringify({
          model_version_id: selectedModelId,
          split: runSplit,
          parameters: {},
          training_exclusion_confirmed: attestationConfirmed,
          async_mode: true,
        }),
      });
      setSelectedRun(res);
      if (res.status === 'completed' || res.status === 'failed') {
        experimentRuns.reload();
        leaderboard.reload();
        experiments.reload();
      }
    } catch (err) {
      setRunError((err as Error).message);
    } finally {
      setRunBusy(false);
    }
  };

  // Poll asynchronous batch runs until completion or failure
  const reloadRuns = experimentRuns.reload;
  const reloadLeaderboard = leaderboard.reload;
  const reloadExperiments = experiments.reload;
  const pollingRunId =
    selectedRun && ['queued', 'running'].includes(selectedRun.status) ? selectedRun.id : null;
  useEffect(() => {
    if (!pollingRunId) return;
    let cancelled = false;
    const timer = setInterval(async () => {
      try {
        const updated = await api<ExperimentRunRecord>(`/experiment-runs/${pollingRunId}`);
        if (cancelled) return;
        setSelectedRun(updated);
        if (updated.status === 'completed' || updated.status === 'failed') {
          reloadRuns();
          reloadLeaderboard();
          reloadExperiments();
        }
      } catch {
        /* keep polling briefly if a transient proxy hiccup occurs */
      }
    }, 450);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [pollingRunId, reloadRuns, reloadLeaderboard, reloadExperiments]);

  if (experiments.loading || snapshots.loading) return <Loading />;
  if (experiments.error) return <ErrorState error={experiments.error} retry={experiments.reload} />;

  return (
    <div className="experiment-workbench-container">
      {/* Top Header / Actions */}
      <section className="panel detail-panel">
        <div className="row wrap justify-between align-center">
          <div className="row wrap align-center">
            <Badge tone="teal">{r('experimentsWorkbench')}</Badge>
            <Badge tone="neutral">ISLES Protocol 2022/2024</Badge>
          </div>
          {writable && (
            <button
              type="button"
              className="button button-primary"
              onClick={() => setShowNewExperiment(!showNewExperiment)}
            >
              <Plus size={16} />
              {r('newExperiment')}
            </button>
          )}
        </div>
        <h2>{r('experimentsWorkbench')}</h2>
        <p className="muted">{r('experimentsDesc')}</p>

        {/* Experiment Selector Bar */}
        <div className="form-group" style={{ marginTop: '1rem' }}>
          <label htmlFor="exp-select">{r('experimentDetail')}</label>
          <div className="row wrap gap-2 align-center">
            <select
              id="exp-select"
              className="select"
              value={selectedExperimentId || ''}
              onChange={(e) => {
                setSelectedExperimentId(e.target.value || null);
                setSelectedRun(null);
              }}
              style={{ minWidth: '280px' }}
            >
              <option value="">-- {r('selectSnapshot')} --</option>
              {experiments.data?.map((exp) => (
                <option key={exp.id} value={exp.id}>
                  {exp.name} ({exp.runs_count} runs)
                </option>
              ))}
            </select>

            {activeExperiment && (
              <span className="mono small muted">
                Snapshot: {activeExperiment.snapshot_sha256?.slice(0, 12)}…
              </span>
            )}
          </div>
        </div>
      </section>

      {/* New Experiment Modal/Drawer */}
      {showNewExperiment && (
        <section
          className="panel detail-panel"
          style={{ border: '1px solid var(--accent-indigo)' }}
        >
          <h3>{r('newExperiment')}</h3>
          <form onSubmit={handleCreateExperiment} className="experiment-form">
            <div className="form-group">
              <label htmlFor="new-exp-name">{r('experimentName')}</label>
              <input
                id="new-exp-name"
                className="input"
                type="text"
                required
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="e.g. Swin-UNETR vs nnU-Net on ISLES Val"
              />
            </div>

            <div className="form-group">
              <label htmlFor="new-exp-objective">{r('objective')}</label>
              <textarea
                id="new-exp-objective"
                className="input"
                rows={2}
                value={newObjective}
                onChange={(e) => setNewObjective(e.target.value)}
                placeholder="Scientific hypothesis, loss function, or dataset perturbation note..."
              />
            </div>

            <div className="form-group">
              <label htmlFor="new-exp-snapshot">{r('selectSnapshot')}</label>
              <select
                id="new-exp-snapshot"
                className="select"
                required
                value={newSnapshotId}
                onChange={(e) => setNewSnapshotId(e.target.value)}
              >
                <option value="">-- {r('selectSnapshot')} --</option>
                {snapshots.data?.map((sn) => (
                  <option key={sn.id} value={sn.id}>
                    {sn.dataset_name || 'Dataset'} · {sn.case_count} cases ({sn.sha256.slice(0, 10)}
                    )
                  </option>
                ))}
              </select>
            </div>

            {createError && <p className="error small">{createError}</p>}

            <div className="row gap-2">
              <button type="submit" className="button button-primary" disabled={createBusy}>
                {createBusy ? r('runningBenchmark') : r('createExperiment')}
              </button>
              <button type="button" className="button" onClick={() => setShowNewExperiment(false)}>
                Cancel
              </button>
            </div>
          </form>
        </section>
      )}

      {/* Leaderboard Section */}
      <section className="panel detail-panel" data-testid="leaderboard-section">
        <div className="row wrap justify-between align-center">
          <div className="row align-center gap-2">
            <Trophy size={20} className="text-amber" />
            <h3 style={{ margin: 0 }}>{r('leaderboard')}</h3>
          </div>
          <div className="btn-group">
            <button
              type="button"
              className="button small"
              aria-pressed={activeSplit === 'val'}
              onClick={() => setActiveSplit('val')}
            >
              {r('validationSplit')}
            </button>
            <button
              type="button"
              className="button small"
              aria-pressed={activeSplit === 'test'}
              onClick={() => setActiveSplit('test')}
            >
              {r('heldoutSplit')}
            </button>
          </div>
        </div>

        {leaderboard.loading ? (
          <Loading />
        ) : !leaderboard.data?.leaderboard.length ? (
          <p className="muted small" style={{ marginTop: '1rem' }}>
            {r('noRuns')}
          </p>
        ) : (
          <div className="table-responsive" style={{ marginTop: '1rem' }}>
            <table className="table leaderboard-table">
              <thead>
                <tr>
                  <th>{r('rank')}</th>
                  <th>{r('model')}</th>
                  <th>{r('diceMean')}</th>
                  <th>{r('diceMedian')}</th>
                  <th>{r('iouMean')}</th>
                  <th>{r('hd95Mean')}</th>
                  <th>{r('volDiffMean')}</th>
                  <th>{r('successRate')}</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {leaderboard.data.leaderboard.map((run, idx) => (
                  <tr
                    key={run.id}
                    className={selectedRun?.id === run.id ? 'selected-row' : ''}
                    onClick={() => setSelectedRun(run)}
                    style={{ cursor: 'pointer' }}
                  >
                    <td>
                      <span className="mono strong">#{idx + 1}</span>
                    </td>
                    <td>
                      <div className="model-cell">
                        <strong>{run.model_name || 'Model'}</strong>
                        <span className="small muted">v{run.model_version}</span>
                        <Badge tone={run.adapter === 'fixture' ? 'teal' : 'amber'}>
                          {run.adapter}
                        </Badge>
                      </div>
                    </td>
                    <td>
                      <span className="mono strong text-success">
                        {run.aggregated_metrics.dice.mean !== null
                          ? run.aggregated_metrics.dice.mean.toFixed(4)
                          : '—'}
                      </span>
                      {run.aggregated_metrics.dice.std !== null && (
                        <span className="mono small muted">
                          {' '}
                          ± {run.aggregated_metrics.dice.std.toFixed(3)}
                        </span>
                      )}
                    </td>
                    <td>
                      <span className="mono">
                        {run.aggregated_metrics.dice.median !== null
                          ? run.aggregated_metrics.dice.median.toFixed(4)
                          : '—'}
                      </span>
                      {run.aggregated_metrics.dice.iqr !== null && (
                        <span className="mono small muted">
                          {' '}
                          ({run.aggregated_metrics.dice.iqr.toFixed(3)})
                        </span>
                      )}
                    </td>
                    <td>
                      <span className="mono">
                        {run.aggregated_metrics.iou.mean !== null
                          ? run.aggregated_metrics.iou.mean.toFixed(4)
                          : '—'}
                      </span>
                    </td>
                    <td>
                      <span className="mono">
                        {run.aggregated_metrics.hd95_mm?.mean !== null
                          ? `${run.aggregated_metrics.hd95_mm?.mean.toFixed(2)} mm`
                          : '—'}
                      </span>
                    </td>
                    <td>
                      <span className="mono">
                        {typeof run.aggregated_metrics.volume_error_ml?.mean === 'number'
                          ? `${run.aggregated_metrics.volume_error_ml.mean.toFixed(2)} mL`
                          : '—'}
                      </span>
                    </td>
                    <td>
                      <span className="mono">
                        {(run.aggregated_metrics.success_rate_above_70 * 100).toFixed(1)}%
                      </span>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="button small"
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedRun(run);
                        }}
                      >
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Benchmark Runner Section */}
      {writable && selectedExperimentId && (
        <section className="panel detail-panel" style={{ marginTop: '1.5rem' }}>
          <div className="row align-center gap-2">
            <Play size={18} className="text-teal" />
            <h3 style={{ margin: 0 }}>{r('runBenchmark')}</h3>
          </div>
          <p className="muted small">{r('evaluationHelp')}</p>

          <div
            className="benchmark-run-form row wrap gap-4 align-end"
            style={{ marginTop: '1rem' }}
          >
            <div className="form-group">
              <label htmlFor="model-select">{r('selectModel')}</label>
              <select
                id="model-select"
                className="select"
                value={selectedModelId}
                onChange={(e) => setSelectedModelId(e.target.value)}
                style={{ minWidth: '220px' }}
              >
                <option value="">-- {r('selectModel')} --</option>
                {models.data?.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name} ({m.version}) · {m.adapter}
                  </option>
                ))}
              </select>
            </div>

            <div className="form-group">
              <label htmlFor="split-select">{r('evaluationPurpose')}</label>
              <select
                id="split-select"
                className="select"
                value={runSplit}
                onChange={(e) => setRunSplit(e.target.value as 'val' | 'test')}
              >
                <option value="val">{r('validationSplit')}</option>
                <option value="test">{r('heldoutSplit')}</option>
              </select>
            </div>

            {runSplit === 'test' && (
              <div className="form-group row align-center gap-2">
                <input
                  id="attestation-check"
                  type="checkbox"
                  checked={attestationConfirmed}
                  onChange={(e) => setAttestationConfirmed(e.target.checked)}
                />
                <label htmlFor="attestation-check" className="small">
                  {r('exclusionAttestation')}
                </label>
              </div>
            )}

            <button
              type="button"
              className="button button-primary"
              disabled={runBusy || !selectedModelId}
              onClick={handleRunBenchmark}
            >
              {runBusy ? r('runningBenchmark') : r('runBenchmark')}
            </button>
          </div>

          {runError && (
            <p className="error small" style={{ marginTop: '0.75rem' }}>
              {runError}
            </p>
          )}
        </section>
      )}

      {/* Selected Run Drill-down Panel */}
      {selectedRun && (
        <section
          className="panel detail-panel"
          data-testid="active-run-panel"
          style={{ marginTop: '1.5rem', border: '1px solid var(--accent-teal)' }}
        >
          <div className="row wrap justify-between align-center">
            <div className="row wrap align-center gap-2">
              <Badge tone="teal">Benchmark Run: {selectedRun.id.slice(0, 8)}</Badge>
              <Badge tone="neutral">
                {selectedRun.model_name} v{selectedRun.model_version} ({selectedRun.split})
              </Badge>
              <Badge
                tone={
                  selectedRun.status === 'completed'
                    ? 'teal'
                    : selectedRun.status === 'failed'
                      ? 'amber'
                      : 'neutral'
                }
              >
                {selectedRun.status}
              </Badge>
              {Boolean(selectedRun.provenance?.synthetic_self_reference_check) && (
                <Badge tone="amber">{r('syntheticMetrics')}</Badge>
              )}
            </div>
            <button
              type="button"
              className="button small"
              onClick={() => downloadJson(`benchmark-${selectedRun.id}.json`, selectedRun)}
            >
              <Download size={14} />
              {r('exportBenchmark')}
            </button>
          </div>

          {/* Aggregated Metric Cards */}
          <div className="metrics-grid" style={{ marginTop: '1.25rem' }}>
            <div className="metric-box">
              <span className="small muted">Cases</span>
              <span className="metric-val">
                {selectedRun.aggregated_metrics.evaluated_count} /{' '}
                {selectedRun.aggregated_metrics.case_count}
              </span>
            </div>
            <div className="metric-box">
              <span className="small muted">
                Mean Dice
                <TermHelp term="dice" />
              </span>
              <span className="metric-val text-success">
                {selectedRun.aggregated_metrics.dice.mean !== null
                  ? selectedRun.aggregated_metrics.dice.mean.toFixed(4)
                  : '—'}
              </span>
              <span className="small muted">
                Median: {selectedRun.aggregated_metrics.dice.median?.toFixed(4) ?? '—'}
              </span>
            </div>
            <div className="metric-box">
              <span className="small muted">Mean IoU</span>
              <span className="metric-val">
                {selectedRun.aggregated_metrics.iou.mean !== null
                  ? selectedRun.aggregated_metrics.iou.mean.toFixed(4)
                  : '—'}
              </span>
            </div>
            <div className="metric-box">
              <span className="small muted">
                HD95 Distance
                <TermHelp term="hd95" />
              </span>
              <span className="metric-val">
                {typeof selectedRun.aggregated_metrics.hd95_mm?.mean === 'number'
                  ? `${selectedRun.aggregated_metrics.hd95_mm.mean.toFixed(2)} mm`
                  : '—'}
              </span>
            </div>
            <div className="metric-box">
              <span className="small muted">|ΔV| Error</span>
              <span className="metric-val">
                {typeof selectedRun.aggregated_metrics.volume_error_ml?.mean === 'number'
                  ? `${selectedRun.aggregated_metrics.volume_error_ml.mean.toFixed(2)} mL`
                  : '—'}
              </span>
            </div>
          </div>

          {/* Per-case Breakdown Table */}
          <h4 style={{ marginTop: '1.5rem' }}>{r('caseBreakdown')}</h4>
          <div className="table-responsive">
            <table className="table per-case-table">
              <thead>
                <tr>
                  <th>{r('studyCode')}</th>
                  <th>{r('subjectCode')}</th>
                  <th>Status</th>
                  <th>Dice</th>
                  <th>IoU</th>
                  <th>HD95 (mm)</th>
                  <th>|ΔV| (mL)</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {selectedRun.case_results.map((c) => (
                  <tr key={c.study_id}>
                    <td>
                      <span className="mono strong">{c.study_code}</span>
                    </td>
                    <td>
                      <span className="mono small">{c.subject_code}</span>
                    </td>
                    <td>
                      <Badge tone={c.status === 'evaluated' ? 'teal' : 'amber'}>{c.status}</Badge>
                    </td>
                    <td>
                      <span className="mono strong text-success">
                        {c.dice !== null && c.dice !== undefined ? c.dice.toFixed(4) : '—'}
                      </span>
                    </td>
                    <td>
                      <span className="mono">
                        {c.iou !== null && c.iou !== undefined ? c.iou.toFixed(4) : '—'}
                      </span>
                    </td>
                    <td>
                      <span className="mono">
                        {c.hd95_mm !== null && c.hd95_mm !== undefined
                          ? `${c.hd95_mm.toFixed(2)} mm`
                          : '—'}
                      </span>
                    </td>
                    <td>
                      <span className="mono">
                        {c.volume_difference_ml !== null && c.volume_difference_ml !== undefined
                          ? `${c.volume_difference_ml.toFixed(2)} mL`
                          : '—'}
                      </span>
                    </td>
                    <td>
                      <div className="row gap-2 align-center">
                        <Link
                          href={`/workspace/${c.study_id}`}
                          className="button small"
                          title={r('openInWorkspace')}
                        >
                          <ExternalLink size={14} />
                          Workspace
                        </Link>
                        {c.prediction_asset_id && c.reference_asset_id && (
                          <Link
                            href={`/comparisons?first=${c.prediction_asset_id}&second=${c.reference_asset_id}`}
                            className="button small"
                            title={r('compareMasksAction')}
                          >
                            <GitCompare size={14} />
                            Compare
                          </Link>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <details className="provenance" style={{ marginTop: '1.25rem' }}>
            <summary>Cryptographic Provenance & Snapshot Hashes</summary>
            <pre>{JSON.stringify(selectedRun.provenance, null, 2)}</pre>
          </details>
        </section>
      )}
    </div>
  );
}
