'use client';
import dynamic from 'next/dynamic';
import { useState } from 'react';
import { api, type Account, type Study } from '@/lib/api';
import { useResource } from '@/lib/use-resource';
import { useResearchText } from '@/lib/research-i18n';
import { useProject } from '@/lib/project-context';
import { downloadJson } from '@/lib/research-api';
import { Badge, ErrorState, Loading } from './ui';
import { StudyPicker } from './study-picker';

const ChallengeViewer = dynamic(() => import('./challenge-viewer'), { ssr: false });

export type ChallengeRecord = {
  id: string;
  project_id: string;
  study_id: string;
  sequence: 'DWI' | 'ADC' | 'FLAIR';
  input_asset_id: string;
  variant_asset_id: string;
  parameters: {
    pipeline_version: string;
    recipe: string;
    seed: number;
    parameters: Record<string, unknown>;
    mae: number;
    mse: number;
    psnr_db: number;
    snr_db: number;
    correlation: number;
    original_stats: { mean: number; min: number; max: number };
    variant_stats: { mean: number; min: number; max: number };
    variant_sha256?: string;
    geometry?: Record<string, unknown>;
  };
  created_by: string;
  created_at: string;
  input_url: string | null;
  variant_url: string | null;
  input_sha256: string | null;
  variant_sha256: string | null;
};

type RecipeType =
  | 'rician_noise'
  | 'gaussian_noise'
  | 'motion_ghosting'
  | 'bias_field'
  | 'thick_slice';

export function ChallengeLab({ account, id }: { account: Account; id?: string }) {
  const { projectId, project } = useProject(account);
  if (id) {
    return <ChallengeDetail id={id} />;
  }
  if (!project) return null;
  return (
    <ChallengeDashboard
      projectId={projectId}
      writable={['admin', 'researcher', 'ml_engineer'].includes(project.role)}
    />
  );
}

function ChallengeDetail({ id }: { id: string }) {
  const r = useResearchText();
  const resource = useResource<ChallengeRecord>(`/challenges/${id}`);
  if (resource.loading) return <Loading />;
  if (resource.error) return <ErrorState error={resource.error} retry={resource.reload} />;
  const row = resource.data!;

  return (
    <section className="panel detail-panel">
      <div className="row wrap">
        <Badge tone="teal">{r('modelChallengeLab')}</Badge>
        <button
          type="button"
          className="button"
          onClick={() => downloadJson(`challenge-${row.id}.json`, row)}
        >
          {r('exportChallenge')}
        </button>
      </div>
      <p className="muted">{r('challengeDesc')}</p>
      {row.input_url && row.variant_url && (
        <ChallengeViewer inputUrl={row.input_url} variantUrl={row.variant_url} />
      )}
      <ChallengeMetricsCard parameters={row.parameters} />
      <details className="provenance">
        <summary>
          {r('details')} · {row.parameters.pipeline_version}
        </summary>
        <pre>{JSON.stringify(row, null, 2)}</pre>
      </details>
    </section>
  );
}

function ChallengeMetricsCard({ parameters }: { parameters: ChallengeRecord['parameters'] }) {
  const r = useResearchText();
  const rows = [
    [r('psnr'), `${parameters.psnr_db.toFixed(2)} dB`],
    [r('snrDrop'), `${parameters.snr_db.toFixed(2)} dB`],
    [r('mae'), parameters.mae.toFixed(4)],
    [r('correlation'), parameters.correlation.toFixed(4)],
  ] as const;

  return (
    <div className="metrics-card">
      <h3>{r('degradationMetrics')}</h3>
      <div className="table-scroll">
        <table>
          <tbody>
            {rows.map(([name, val]) => (
              <tr key={name}>
                <th>{name}</th>
                <td className="mono">{val}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="stats-row">
        <div>
          <span className="small muted">Original Signal: </span>
          <span className="mono small">
            mean={parameters.original_stats.mean}, min={parameters.original_stats.min}, max=
            {parameters.original_stats.max}
          </span>
        </div>
        <div>
          <span className="small muted">Variant Signal: </span>
          <span className="mono small">
            mean={parameters.variant_stats.mean}, min={parameters.variant_stats.min}, max=
            {parameters.variant_stats.max}
          </span>
        </div>
      </div>
    </div>
  );
}

function ChallengeDashboard({ projectId, writable }: { projectId: string; writable: boolean }) {
  const r = useResearchText();
  const [study, setStudy] = useState<Study | null>(null);
  const [sequence, setSequence] = useState<'DWI' | 'ADC' | 'FLAIR'>('DWI');
  const [recipe, setRecipe] = useState<RecipeType>('rician_noise');
  const [sigma, setSigma] = useState<number>(8.0);
  const [ghostIntensity, setGhostIntensity] = useState<number>(0.15);
  const [ghostCount, setGhostCount] = useState<number>(2);
  const [biasSeverity, setBiasSeverity] = useState<number>(0.25);
  const [sliceFactor, setSliceFactor] = useState<number>(3);
  const [seed, setSeed] = useState<number>(42);
  const [activeChallenge, setActiveChallenge] = useState<ChallengeRecord | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const list = useResource<ChallengeRecord[]>(`/challenges?project_id=${projectId}&offset=0`);

  const handleStudyChange = (s: Study) => {
    setStudy(s);
    if (s.sequences.length > 0) {
      const match = s.sequences.find((seq) => seq === 'DWI') || s.sequences[0];
      setSequence(match as 'DWI' | 'ADC' | 'FLAIR');
    }
  };

  const handleGenerate = async () => {
    if (!study) return;
    setBusy(true);
    setError(null);
    try {
      let params: Record<string, unknown> = {};
      if (recipe === 'rician_noise' || recipe === 'gaussian_noise') {
        params = { sigma_percent: sigma };
      } else if (recipe === 'motion_ghosting') {
        params = { ghost_intensity: ghostIntensity, ghost_count: ghostCount };
      } else if (recipe === 'bias_field') {
        params = { severity: biasSeverity };
      } else if (recipe === 'thick_slice') {
        params = { slice_factor: sliceFactor };
      }

      const res = await api<ChallengeRecord>('/challenges', {
        method: 'POST',
        body: JSON.stringify({
          study_id: study.id,
          sequence,
          recipe,
          parameters: params,
          seed,
        }),
      });
      setActiveChallenge(res);
      list.reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <section className="panel detail-panel research-form">
        <div className="row wrap">
          <Badge tone="teal">{r('modelChallengeLab')}</Badge>
          <Badge tone="amber">{r('challengeVariantNotice')}</Badge>
        </div>
        <h2>{r('modelChallengeLab')}</h2>
        <p className="muted">{r('challengeDesc')}</p>

        {writable && (
          <>
            <StudyPicker projectId={projectId} value={study} onChange={handleStudyChange} />
            {study && (
              <div className="challenge-form-body">
                <div className="form-group">
                  <label htmlFor="challenge-seq-select">{r('selectSequence')}</label>
                  <div id="challenge-seq-select" className="btn-group">
                    {study.sequences.map((seq) => (
                      <button
                        type="button"
                        key={seq}
                        className="button"
                        aria-pressed={sequence === seq}
                        onClick={() => setSequence(seq as 'DWI' | 'ADC' | 'FLAIR')}
                      >
                        {seq}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="form-group">
                  <label htmlFor="challenge-recipe-select">{r('challengeRecipe')}</label>
                  <select
                    id="challenge-recipe-select"
                    className="select"
                    value={recipe}
                    onChange={(e) => setRecipe(e.target.value as RecipeType)}
                  >
                    <option value="rician_noise">{r('ricianNoise')}</option>
                    <option value="gaussian_noise">{r('gaussianNoise')}</option>
                    <option value="motion_ghosting">{r('motionGhosting')}</option>
                    <option value="bias_field">{r('biasField')}</option>
                    <option value="thick_slice">{r('thickSlice')}</option>
                  </select>
                </div>

                {(recipe === 'rician_noise' || recipe === 'gaussian_noise') && (
                  <div className="form-group">
                    <label htmlFor="challenge-sigma-slider">
                      {r('severity')}: <span className="mono">{sigma}%</span>
                    </label>
                    <input
                      id="challenge-sigma-slider"
                      type="range"
                      min={1}
                      max={35}
                      step={0.5}
                      value={sigma}
                      onChange={(e) => setSigma(parseFloat(e.target.value))}
                    />
                  </div>
                )}

                {recipe === 'motion_ghosting' && (
                  <>
                    <div className="form-group">
                      <label htmlFor="challenge-ghost-slider">
                        Ghost Intensity:{' '}
                        <span className="mono">{Math.round(ghostIntensity * 100)}%</span>
                      </label>
                      <input
                        id="challenge-ghost-slider"
                        type="range"
                        min={0.05}
                        max={0.4}
                        step={0.01}
                        value={ghostIntensity}
                        onChange={(e) => setGhostIntensity(parseFloat(e.target.value))}
                      />
                    </div>
                    <div className="form-group">
                      <label htmlFor="challenge-ghost-count">Ghost Count</label>
                      <div id="challenge-ghost-count" className="btn-group">
                        {[2, 4].map((count) => (
                          <button
                            type="button"
                            key={count}
                            className="button"
                            aria-pressed={ghostCount === count}
                            onClick={() => setGhostCount(count)}
                          >
                            {count} Ghosts
                          </button>
                        ))}
                      </div>
                    </div>
                  </>
                )}

                {recipe === 'bias_field' && (
                  <div className="form-group">
                    <label htmlFor="challenge-bias-slider">
                      Bias Field Inhomogeneity Severity:{' '}
                      <span className="mono">{Math.round(biasSeverity * 100)}%</span>
                    </label>
                    <input
                      id="challenge-bias-slider"
                      type="range"
                      min={0.1}
                      max={0.6}
                      step={0.02}
                      value={biasSeverity}
                      onChange={(e) => setBiasSeverity(parseFloat(e.target.value))}
                    />
                  </div>
                )}

                {recipe === 'thick_slice' && (
                  <div className="form-group">
                    <label htmlFor="challenge-slice-slider">
                      Z-Axis Downsampling / Slice Factor:{' '}
                      <span className="mono">{sliceFactor}x</span>
                    </label>
                    <input
                      id="challenge-slice-slider"
                      type="range"
                      min={2}
                      max={5}
                      step={1}
                      value={sliceFactor}
                      onChange={(e) => setSliceFactor(parseInt(e.target.value, 10))}
                    />
                  </div>
                )}

                <div className="form-group seed-group">
                  <label htmlFor="challenge-seed-input">
                    {r('seed')}:
                    <input
                      id="challenge-seed-input"
                      type="number"
                      className="input mono"
                      value={seed}
                      onChange={(e) => setSeed(parseInt(e.target.value, 10) || 0)}
                    />
                  </label>
                  <button
                    type="button"
                    className="button"
                    onClick={() => setSeed(Math.floor(Math.random() * 9999) + 1)}
                  >
                    Randomize
                  </button>
                </div>

                {error && <p className="error-message">{error}</p>}

                <div className="row">
                  <button
                    type="button"
                    className="button button-primary"
                    disabled={busy}
                    onClick={handleGenerate}
                  >
                    {busy ? 'Computing Challenge...' : r('generateChallenge')}
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </section>

      {activeChallenge && (
        <section className="panel detail-panel" data-testid="active-challenge-panel">
          <div className="row wrap">
            <Badge tone="teal">
              {activeChallenge.parameters.recipe.toUpperCase()} · {activeChallenge.sequence}
            </Badge>
            <button
              type="button"
              className="button"
              onClick={() => downloadJson(`challenge-${activeChallenge.id}.json`, activeChallenge)}
            >
              {r('exportChallenge')}
            </button>
          </div>
          {activeChallenge.input_url && activeChallenge.variant_url && (
            <ChallengeViewer
              inputUrl={activeChallenge.input_url}
              variantUrl={activeChallenge.variant_url}
              isSynthetic={study?.is_demo}
            />
          )}
          <ChallengeMetricsCard parameters={activeChallenge.parameters} />
        </section>
      )}

      <section className="panel detail-panel">
        <h2>{r('challengeHistory')}</h2>
        {list.loading ? (
          <Loading />
        ) : list.error ? (
          <ErrorState error={list.error} retry={list.reload} />
        ) : (
          <div className="research-list">
            {list.data?.map((item) => (
              <div
                className="research-list-item clickable"
                key={item.id}
                role="button"
                tabIndex={0}
                onClick={() => setActiveChallenge(item)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') setActiveChallenge(item);
                }}
              >
                <div>
                  <strong>
                    {item.sequence} · {item.parameters.recipe}
                  </strong>
                  <p className="small muted">
                    PSNR: {item.parameters.psnr_db} dB · MAE: {item.parameters.mae} · Seed:{' '}
                    {item.parameters.seed}
                  </p>
                  <p className="small muted">{new Date(item.created_at).toLocaleString()}</p>
                </div>
                <Badge tone="teal">{item.id.slice(0, 8)}</Badge>
              </div>
            ))}
            {list.data?.length === 0 && <p className="muted">{r('noRecords')}</p>}
          </div>
        )}
      </section>
    </>
  );
}
