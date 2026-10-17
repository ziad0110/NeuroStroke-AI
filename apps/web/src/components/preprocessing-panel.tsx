'use client';
import { useState } from 'react';
import {
  Cpu,
  Layers,
  CheckCircle2,
  Play,
  RotateCcw,
  Eye,
  Sliders,
  LoaderCircle,
} from 'lucide-react';
import { api, type Manifest, type PreprocessingRun } from '@/lib/api';
import { useResource } from '@/lib/use-resource';
import { useLocale } from '@/lib/i18n';
import { useResearchText } from '@/lib/research-i18n';
import { Badge, Loading } from './ui';

interface PreprocessingPanelProps {
  manifest: Manifest;
  onPreviewVolume?: (url: string, label: string) => void;
}

export function PreprocessingPanel({ manifest, onPreviewVolume }: PreprocessingPanelProps) {
  const { t } = useLocale();
  const r = useResearchText();
  const studyId = manifest.study.id;

  const runsResource = useResource<PreprocessingRun[]>(`/studies/${studyId}/preprocessing`);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);

  // Form State
  const availableSeqs = manifest.volumes.map((v) => v.sequence);
  const [sequence, setSequence] = useState(availableSeqs[0] || 'DWI');
  const [pipelineName, setPipelineName] = useState('Standard DWI Isotropic & Extraction');
  const [resamplingMode, setResamplingMode] = useState<'iso10' | 'iso15' | 'native'>('iso10');
  const [skullStrip, setSkullStrip] = useState(true);
  const [intensityNorm, setIntensityNorm] = useState<
    'z_score' | 'min_max' | 'percentile_clip' | 'none'
  >('z_score');
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Mapping state
  const [mappingMask, setMappingMask] = useState(false);
  const [mappingResult, setMappingResult] = useState<string | null>(null);

  const runs = runsResource.data || [];
  const activeRun = runs.find((run) => run.id === selectedRunId) || runs[0] || null;

  async function handleRunPipeline(e: React.FormEvent) {
    e.preventDefault();
    setRunning(true);
    setError(null);
    setMappingResult(null);
    try {
      let targetSpacing = [1.0, 1.0, 1.0];
      let doResample = true;
      if (resamplingMode === 'iso15') {
        targetSpacing = [1.5, 1.5, 1.5];
      } else if (resamplingMode === 'native') {
        doResample = false;
      }

      const res = await api<PreprocessingRun>(`/studies/${studyId}/preprocessing`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          sequence,
          pipeline_name: pipelineName,
          resample: doResample,
          target_spacing: targetSpacing,
          skull_strip: skullStrip,
          intensity_norm: intensityNorm,
        }),
      });

      await runsResource.reload();
      setSelectedRunId(res.id);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Pipeline execution failed');
    } finally {
      setRunning(false);
    }
  }

  async function handleMapMaskBack() {
    if (!activeRun) return;
    const maskIdToMap = activeRun.mask_asset_id || manifest.mask?.id;
    if (!maskIdToMap) {
      setError('No mask asset available to map back to native space');
      return;
    }
    setMappingMask(true);
    setError(null);
    setMappingResult(null);
    try {
      const res = await api<{
        preprocessing_run_id: string;
        native_mask_asset_id: string;
        native_voxel_count: number;
        inverse_verified: boolean;
      }>(`/preprocessing/${activeRun.id}/map-mask`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mask_asset_id: maskIdToMap }),
      });
      setMappingResult(
        `${r('mappedToNativeSuccess')} (${res.native_voxel_count} voxels, ${r('verifiedIntegrity')})`,
      );
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Mask mapping failed');
    } finally {
      setMappingMask(false);
    }
  }

  return (
    <div className="preprocessing-workbench" data-testid="preprocessing-workbench">
      <div className="pipeline-intro">
        <p className="small muted">{r('preprocessingHelp')}</p>
      </div>

      {error && <div className="inline-error">{error}</div>}
      {mappingResult && (
        <div
          className="inline-success"
          style={{
            padding: '0.75rem',
            borderRadius: '6px',
            background: 'rgba(16, 185, 129, 0.1)',
            border: '1px solid rgba(16, 185, 129, 0.3)',
            color: '#10b981',
            marginBottom: '1rem',
          }}
        >
          <CheckCircle2 size={16} style={{ display: 'inline', marginRight: '6px' }} />
          {mappingResult}
        </div>
      )}

      {/* Pipeline Launch Form */}
      <form onSubmit={handleRunPipeline} className="pipeline-form card">
        <div className="form-header">
          <h3>
            <Sliders size={18} /> {r('runPreprocessing')}
          </h3>
          <Badge tone="teal">{r('pipelineName')}</Badge>
        </div>

        <div className="form-grid">
          <label>
            {t('sequence')}
            <select
              value={sequence}
              onChange={(e) => setSequence(e.target.value)}
              aria-label={t('sequence')}
            >
              {availableSeqs.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </label>

          <label>
            {r('pipelineName')}
            <input
              type="text"
              value={pipelineName}
              onChange={(e) => setPipelineName(e.target.value)}
              aria-label={r('pipelineName')}
              required
            />
          </label>

          <label>
            {r('resamplingMode')}
            <select
              value={resamplingMode}
              onChange={(e) => setResamplingMode(e.target.value as 'iso10' | 'iso15' | 'native')}
              aria-label={r('resamplingMode')}
            >
              <option value="iso10">{r('isotropic1mm')}</option>
              <option value="iso15">{r('isotropic15mm')}</option>
              <option value="native">{r('keepNativeSpacing')}</option>
            </select>
          </label>

          <label>
            {r('intensityNorm')}
            <select
              value={intensityNorm}
              onChange={(e) =>
                setIntensityNorm(
                  e.target.value as 'z_score' | 'min_max' | 'percentile_clip' | 'none',
                )
              }
              aria-label={r('intensityNorm')}
            >
              <option value="z_score">{r('zScoreNorm')}</option>
              <option value="min_max">{r('minMaxNorm')}</option>
              <option value="percentile_clip">{r('percentileClip')}</option>
              <option value="none">{r('noneNorm')}</option>
            </select>
          </label>
        </div>

        <div
          className="form-checkbox-row"
          style={{ marginTop: '0.75rem', display: 'flex', alignItems: 'center', gap: '0.5rem' }}
        >
          <input
            type="checkbox"
            id="skull-strip-toggle"
            checked={skullStrip}
            onChange={(e) => setSkullStrip(e.target.checked)}
          />
          <label htmlFor="skull-strip-toggle" style={{ cursor: 'pointer', margin: 0 }}>
            {r('skullStrip')} <span className="small muted">({r('skullStripHelp')})</span>
          </label>
        </div>

        <div
          className="form-actions"
          style={{ marginTop: '1rem', display: 'flex', justifyContent: 'flex-end' }}
        >
          <button
            type="submit"
            className="button primary"
            disabled={running}
            data-testid="run-preprocessing-button"
          >
            {running ? <LoaderCircle className="spin" size={16} /> : <Play size={16} />}
            {r('runPreprocessing')}
          </button>
        </div>
      </form>

      {/* Runs History */}
      {runsResource.loading ? (
        <Loading />
      ) : runs.length > 0 ? (
        <div className="runs-history-section" style={{ marginTop: '1.5rem' }}>
          <div
            className="section-header"
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              marginBottom: '0.75rem',
            }}
          >
            <h4>
              {r('inverseTransformTracking')} ({runs.length})
            </h4>
          </div>

          <div
            className="runs-pills"
            style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '1rem' }}
          >
            {runs.map((run) => (
              <button
                key={run.id}
                type="button"
                className={`run-pill-button ${activeRun?.id === run.id ? 'active' : ''}`}
                onClick={() => setSelectedRunId(run.id)}
                style={{
                  padding: '0.4rem 0.8rem',
                  borderRadius: '20px',
                  border:
                    activeRun?.id === run.id
                      ? '1px solid var(--accent, #0ea5e9)'
                      : '1px solid var(--border, #334155)',
                  background: activeRun?.id === run.id ? 'rgba(14, 165, 233, 0.15)' : 'transparent',
                  color: 'inherit',
                  cursor: 'pointer',
                  fontSize: '0.82rem',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.4rem',
                }}
              >
                <Cpu size={14} />
                <span>
                  {run.sequence} · {run.pipeline_name}
                </span>
                <Badge tone={run.status === 'completed' ? 'teal' : 'amber'}>{run.status}</Badge>
              </button>
            ))}
          </div>

          {activeRun && (
            <div
              className="run-inspection card"
              style={{
                padding: '1rem',
                borderRadius: '8px',
                border: '1px solid var(--border, #334155)',
              }}
            >
              <div
                className="inspection-header"
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  borderBottom: '1px solid var(--border, #334155)',
                  paddingBottom: '0.75rem',
                  marginBottom: '1rem',
                }}
              >
                <div>
                  <h4 style={{ margin: 0 }}>{activeRun.pipeline_name}</h4>
                  <span className="small muted">
                    {activeRun.sequence} · {activeRun.pipeline_version} ·{' '}
                    {new Date(activeRun.created_at).toLocaleString()}
                  </span>
                </div>
                {activeRun.inverse_transform_metadata?.inverse_transform_verified ? (
                  <Badge tone="teal">
                    <CheckCircle2 size={12} style={{ display: 'inline', marginRight: '4px' }} />
                    {r('verifiedIntegrity')}
                  </Badge>
                ) : (
                  <Badge tone="amber">Geometry Unverified</Badge>
                )}
              </div>

              {/* Inverse Coordinate Tracking Grid */}
              <div
                className="inverse-grid"
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
                  gap: '1rem',
                  marginBottom: '1rem',
                }}
              >
                <div
                  className="grid-card"
                  style={{
                    background: 'var(--surface-sunken, rgba(0,0,0,0.2))',
                    padding: '0.75rem',
                    borderRadius: '6px',
                  }}
                >
                  <div className="small muted">{r('nativeGrid')}</div>
                  <div style={{ fontWeight: 600, fontSize: '0.95rem', marginTop: '0.25rem' }}>
                    Shape: [{activeRun.inverse_transform_metadata.native_shape.join(' × ')}]
                  </div>
                  <div className="small muted" style={{ marginTop: '0.2rem' }}>
                    Spacing: [{activeRun.inverse_transform_metadata.native_spacing.join(', ')}] mm
                  </div>
                </div>

                <div
                  className="grid-card"
                  style={{
                    background: 'var(--surface-sunken, rgba(0,0,0,0.2))',
                    padding: '0.75rem',
                    borderRadius: '6px',
                  }}
                >
                  <div className="small muted">{r('prepGrid')}</div>
                  <div style={{ fontWeight: 600, fontSize: '0.95rem', marginTop: '0.25rem' }}>
                    Shape: [{activeRun.inverse_transform_metadata.preprocessed_shape.join(' × ')}]
                  </div>
                  <div className="small muted" style={{ marginTop: '0.2rem' }}>
                    Spacing: [{activeRun.inverse_transform_metadata.preprocessed_spacing.join(', ')}
                    ] mm
                  </div>
                </div>

                <div
                  className="grid-card"
                  style={{
                    background: 'var(--surface-sunken, rgba(0,0,0,0.2))',
                    padding: '0.75rem',
                    borderRadius: '6px',
                  }}
                >
                  <div className="small muted">{r('cornerError')}</div>
                  <div
                    style={{
                      fontWeight: 600,
                      fontSize: '0.95rem',
                      color: '#10b981',
                      marginTop: '0.25rem',
                    }}
                  >
                    {activeRun.inverse_transform_metadata.roundtrip_max_corner_error_mm.toFixed(6)}{' '}
                    mm
                  </div>
                  <div className="small muted" style={{ marginTop: '0.2rem' }}>
                    Zoom: [{activeRun.inverse_transform_metadata.zoom_factors.join(', ')}]
                  </div>
                </div>
              </div>

              {/* QC Statistics */}
              <div
                className="qc-stats-block"
                style={{
                  marginBottom: '1rem',
                  padding: '0.75rem',
                  background: 'var(--surface-sunken, rgba(0,0,0,0.15))',
                  borderRadius: '6px',
                }}
              >
                <div style={{ fontWeight: 600, fontSize: '0.85rem', marginBottom: '0.5rem' }}>
                  {r('qcStatistics')}
                </div>
                <div
                  style={{ display: 'flex', gap: '1.5rem', flexWrap: 'wrap', fontSize: '0.82rem' }}
                >
                  {activeRun.qc_metrics.brain_volume_ml !== null && (
                    <div>
                      <span className="muted">{r('brainVolumeMl')}: </span>
                      <strong>{activeRun.qc_metrics.brain_volume_ml} mL</strong>
                    </div>
                  )}
                  {activeRun.qc_metrics.brain_mask_voxels !== null && (
                    <div>
                      <span className="muted">{r('brainMaskVoxels')}: </span>
                      <strong>{activeRun.qc_metrics.brain_mask_voxels}</strong>
                    </div>
                  )}
                  <div>
                    <span className="muted">Native Signal: </span>
                    <span>
                      μ={activeRun.qc_metrics.native_stats.mean}, σ=
                      {activeRun.qc_metrics.native_stats.std} [
                      {activeRun.qc_metrics.native_stats.min},{' '}
                      {activeRun.qc_metrics.native_stats.max}]
                    </span>
                  </div>
                  <div>
                    <span className="muted">Prep Signal: </span>
                    <span>
                      μ={activeRun.qc_metrics.preprocessed_stats.mean}, σ=
                      {activeRun.qc_metrics.preprocessed_stats.std} [
                      {activeRun.qc_metrics.preprocessed_stats.min},{' '}
                      {activeRun.qc_metrics.preprocessed_stats.max}]
                    </span>
                  </div>
                </div>
              </div>

              {/* Inspection Actions */}
              <div
                className="inspection-actions"
                style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}
              >
                {activeRun.output_url && onPreviewVolume && (
                  <button
                    type="button"
                    className="button"
                    onClick={() =>
                      onPreviewVolume(activeRun.output_url!, `${activeRun.sequence} (Preprocessed)`)
                    }
                  >
                    <Eye size={16} />
                    {r('previewInStrokeLens')}
                  </button>
                )}
                {activeRun.mask_url && onPreviewVolume && (
                  <button
                    type="button"
                    className="button"
                    onClick={() =>
                      onPreviewVolume(activeRun.mask_url!, `${activeRun.sequence} (Brain Mask)`)
                    }
                  >
                    <Layers size={16} />
                    Brain Mask Preview
                  </button>
                )}
                <button
                  type="button"
                  className="button primary"
                  disabled={mappingMask}
                  onClick={handleMapMaskBack}
                >
                  {mappingMask ? (
                    <LoaderCircle className="spin" size={16} />
                  ) : (
                    <RotateCcw size={16} />
                  )}
                  {r('mapMaskBack')}
                </button>
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="empty-state" style={{ padding: '2rem 1rem', textAlign: 'center' }}>
          <p className="muted">{r('noRecordedPreprocessing')}</p>
        </div>
      )}
    </div>
  );
}
