'use client';

import { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ChevronDown,
  Layers,
  Play,
  Shield,
  Sliders,
  Sparkles,
} from 'lucide-react';
import { api, Manifest, TrustMapRun } from '@/lib/api';
import { useResearchText } from '@/lib/research-i18n';
import { Badge } from '@/components/ui';

type Props = {
  manifest: Manifest;
  studyId: string;
  activeLayer: 'mask' | 'probability' | 'uncertainty';
  onSelectLayer: (layer: 'mask' | 'probability' | 'uncertainty') => void;
  onRefreshManifest?: () => void;
};

export function TrustMapPanel({
  manifest,
  studyId,
  activeLayer,
  onSelectLayer,
  onRefreshManifest,
}: Props) {
  const r = useResearchText();
  const [runs, setRuns] = useState<TrustMapRun[]>([]);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Form states
  const [showConfig, setShowConfig] = useState(false);
  const [method, setMethod] = useState<
    'ensemble_variance' | 'temperature_scaling' | 'entropy' | 'mc_dropout'
  >('mc_dropout');
  const [varThreshold, setVarThreshold] = useState(0.04);
  const [entThreshold, setEntThreshold] = useState(0.5);
  const [numBins, setNumBins] = useState(10);
  const [hoveredBin, setHoveredBin] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function loadRuns() {
      try {
        const list = await api<TrustMapRun[]>(`/studies/${studyId}/trustmap`);
        if (!cancelled) {
          setRuns(list);
          if (list.length > 0) {
            setActiveRunId((prev) => prev ?? list[0].id);
          }
        }
      } catch (err) {
        if (!cancelled)
          setError(err instanceof Error ? err.message : 'Failed to load trustmap runs');
      }
    }
    loadRuns();
    return () => {
      cancelled = true;
    };
  }, [studyId]);

  const activeRun = runs.find((r) => r.id === activeRunId) || runs[0] || null;

  async function handleLaunchRun(e: React.FormEvent) {
    e.preventDefault();
    setIsSubmitting(true);
    setError(null);
    try {
      const newRun = await api<TrustMapRun>(`/studies/${studyId}/trustmap`, {
        method: 'POST',
        body: JSON.stringify({
          name: `${method === 'temperature_scaling' ? 'Temperature Calibrated' : 'Uncertainty'} Run (${new Date().toLocaleTimeString()})`,
          method,
          variance_threshold: varThreshold,
          entropy_threshold: entThreshold,
          num_bins: numBins,
          optimize_temperature: true,
        }),
      });
      setRuns((prev) => [newRun, ...prev]);
      setActiveRunId(newRun.id);
      setShowConfig(false);
      if (onRefreshManifest) {
        onRefreshManifest();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'TrustMap run failed');
    } finally {
      setIsSubmitting(false);
    }
  }

  const calibration = activeRun?.calibration_metrics;
  const breakdown = activeRun?.compartment_breakdown;
  const diagram = calibration?.reliability_diagram || [];

  return (
    <div className="trustmap-panel flex flex-col gap-5 p-1" data-testid="trustmap-panel">
      {/* Header & Overview */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border/40 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <Shield className="text-primary" size={20} />
            <h3 className="text-base font-semibold text-foreground">{r('trustMapWorkbench')}</h3>
            <Badge tone="neutral">{activeRun ? activeRun.method : 'Research Beta'}</Badge>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">{r('trustMapWorkbenchDesc')}</p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            className="button small"
            onClick={() => setShowConfig(!showConfig)}
            aria-expanded={showConfig}
          >
            <Sliders size={14} className="me-1" />
            {r('calibrationMethod')}
            <ChevronDown
              size={14}
              className={`transition-transform ${showConfig ? 'rotate-180' : ''}`}
            />
          </button>
        </div>
      </div>

      {/* Surrogate Binary Input Transparency Banner */}
      {Boolean(activeRun?.provenance?.surrogate_binary_input) && (
        <div
          className="rounded-md border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200"
          data-testid="trustmap-surrogate-warning"
        >
          <div className="flex items-center gap-2 font-medium">
            <AlertTriangle size={15} />
            <span>
              Surrogate boundary field synthesized from a binary mask — no raw model probability map
              was provided. Metrics shown do not establish model calibration.
            </span>
          </div>
        </div>
      )}

      {/* Manifest TrustMap Status / Notice */}
      {(!manifest.prediction || !manifest.trustmap.available) && (
        <div className="rounded-md border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
          <div className="flex items-center gap-2 font-medium">
            <AlertTriangle size={15} />
            <span>
              {!manifest.prediction
                ? 'No probability map or validated uncertainty method has been supplied. A binary mask cannot establish confidence.'
                : manifest.trustmap.reason ||
                  'No probability map or validated uncertainty method has been supplied. A binary mask cannot establish confidence.'}
            </span>
          </div>
        </div>
      )}

      {/* Launcher & Configuration Drawer */}
      {showConfig && (
        <form
          onSubmit={handleLaunchRun}
          className="rounded-lg border border-border/60 bg-card/60 p-4 shadow-sm backdrop-blur"
        >
          <div className="mb-4 flex items-center justify-between">
            <h4 className="text-sm font-medium">{r('launchCalibration')}</h4>
            <span className="text-xs text-muted-foreground">Deterministic sandboxed execution</span>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-muted-foreground">
                {r('calibrationMethod')}
              </label>
              <select
                className="input select small w-full"
                value={method}
                onChange={(e) =>
                  setMethod(
                    e.target.value as
                      | 'ensemble_variance'
                      | 'temperature_scaling'
                      | 'entropy'
                      | 'mc_dropout',
                  )
                }
              >
                <option value="mc_dropout">{r('methodMCDropout')}</option>
                <option value="temperature_scaling">{r('methodTemperature')}</option>
                <option value="ensemble_variance">{r('methodEnsemble')}</option>
                <option value="entropy">{r('methodEntropy')}</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-muted-foreground">
                {r('calibrationBinsCount')}: {numBins}
              </label>
              <input
                type="range"
                min={5}
                max={20}
                step={1}
                value={numBins}
                onChange={(e) => setNumBins(Number(e.target.value))}
                className="w-full accent-primary"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-muted-foreground">
                Variance Threshold: {varThreshold}
              </label>
              <input
                type="range"
                min={0.01}
                max={0.2}
                step={0.01}
                value={varThreshold}
                onChange={(e) => setVarThreshold(Number(e.target.value))}
                className="w-full accent-primary"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-muted-foreground">
                Entropy Threshold: {entThreshold}
              </label>
              <input
                type="range"
                min={0.2}
                max={0.9}
                step={0.05}
                value={entThreshold}
                onChange={(e) => setEntThreshold(Number(e.target.value))}
                className="w-full accent-primary"
              />
            </div>
          </div>

          <div className="mt-4 flex justify-end gap-2">
            <button
              type="button"
              className="button subtle small"
              onClick={() => setShowConfig(false)}
              disabled={isSubmitting}
            >
              Cancel
            </button>
            <button
              type="submit"
              className="button primary small"
              disabled={isSubmitting}
              data-testid="launch-trustmap-btn"
            >
              {isSubmitting ? (
                <>
                  <Activity size={14} className="animate-spin me-1" />
                  {r('runningTrustMap')}
                </>
              ) : (
                <>
                  <Play size={14} className="me-1" />
                  {r('launchCalibration')}
                </>
              )}
            </button>
          </div>
        </form>
      )}

      {error && (
        <div className="flex items-center gap-2 rounded border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-300">
          <AlertTriangle size={16} className="shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Layer Visualizer Selector */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border/40 bg-muted/20 p-3">
        <div className="flex items-center gap-2 text-xs font-medium text-foreground">
          <Layers size={16} className="text-primary" />
          <span>{r('layerVisualizer')}</span>
        </div>
        <div className="flex flex-wrap gap-1">
          <button
            type="button"
            className={`button small ${activeLayer === 'mask' ? 'active font-semibold' : 'subtle'}`}
            onClick={() => onSelectLayer('mask')}
            data-testid="layer-mask-btn"
          >
            {r('layerMask')}
          </button>
          <button
            type="button"
            className={`button small ${activeLayer === 'probability' ? 'active font-semibold' : 'subtle'}`}
            onClick={() => onSelectLayer('probability')}
            disabled={!manifest.probability?.url && !activeRun?.probability_url}
            data-testid="layer-prob-btn"
          >
            {r('layerProbability')}
          </button>
          <button
            type="button"
            className={`button small ${activeLayer === 'uncertainty' ? 'active font-semibold' : 'subtle'}`}
            onClick={() => onSelectLayer('uncertainty')}
            disabled={!manifest.trustmap.uncertainty_url && !activeRun?.uncertainty_url}
            data-testid="layer-unc-btn"
          >
            {r('layerUncertainty')}
          </button>
        </div>
      </div>

      {/* Saved Runs History Pills */}
      {runs.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-muted-foreground">{r('savedTrustRuns')}:</span>
          {runs.map((run) => (
            <button
              key={run.id}
              type="button"
              onClick={() => setActiveRunId(run.id)}
              className={`rounded-full px-2.5 py-1 text-xs transition-colors ${
                run.id === activeRun?.id
                  ? 'bg-primary text-primary-foreground font-medium shadow-sm'
                  : 'bg-muted/40 hover:bg-muted text-muted-foreground'
              }`}
            >
              {run.name.length > 28 ? `${run.name.slice(0, 26)}…` : run.name} · T={run.temperature}
            </button>
          ))}
        </div>
      )}

      {/* Main Analysis Cards */}
      {activeRun ? (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          {/* Left Column: Reliability Diagram (Calibration Curve) */}
          <div className="flex flex-col gap-3 rounded-lg border border-border/50 bg-card p-4 shadow-sm">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-semibold text-foreground flex items-center gap-1.5">
                <Activity size={15} className="text-primary" />
                {r('reliabilityDiagram')}
              </h4>
              {calibration?.ece !== null && calibration?.ece !== undefined && (
                <Badge tone={calibration.ece < 0.05 ? 'teal' : 'amber'}>
                  ECE: {(calibration.ece * 100).toFixed(1)}%
                </Badge>
              )}
            </div>

            {/* SVG Reliability Diagram */}
            <div className="relative mt-2 aspect-[4/3] w-full rounded border border-border/40 bg-background/50 p-2">
              <svg viewBox="0 0 300 240" className="h-full w-full overflow-visible">
                {/* Background grid lines */}
                {[0, 0.25, 0.5, 0.75, 1.0].map((v) => (
                  <g key={v}>
                    <line
                      x1="35"
                      y1={205 - v * 180}
                      x2="285"
                      y2={205 - v * 180}
                      stroke="currentColor"
                      strokeOpacity="0.1"
                      strokeDasharray="2,2"
                    />
                    <text
                      x="30"
                      y={209 - v * 180}
                      textAnchor="end"
                      fontSize="9"
                      fill="currentColor"
                      opacity="0.5"
                    >
                      {v.toFixed(2)}
                    </text>
                    <line
                      x1={35 + v * 250}
                      y1="25"
                      x2={35 + v * 250}
                      y2="205"
                      stroke="currentColor"
                      strokeOpacity="0.1"
                      strokeDasharray="2,2"
                    />
                    <text
                      x={35 + v * 250}
                      y="220"
                      textAnchor="middle"
                      fontSize="9"
                      fill="currentColor"
                      opacity="0.5"
                    >
                      {v.toFixed(1)}
                    </text>
                  </g>
                ))}

                {/* Perfect calibration line (y = x) */}
                <line
                  x1="35"
                  y1="205"
                  x2="285"
                  y2="25"
                  stroke="currentColor"
                  strokeOpacity="0.4"
                  strokeWidth="1.5"
                  strokeDasharray="4,4"
                />

                {/* Calibration gap shaded areas */}
                {diagram.map((b) => {
                  if (b.count === 0) return null;
                  const x = 35 + b.confidence * 250;
                  const yAcc = 205 - b.accuracy * 180;
                  const yConf = 205 - b.confidence * 180;
                  return (
                    <line
                      key={b.bin_idx}
                      x1={x}
                      y1={yConf}
                      x2={x}
                      y2={yAcc}
                      stroke="rgba(244, 63, 94, 0.6)"
                      strokeWidth="6"
                      strokeLinecap="round"
                    />
                  );
                })}

                {/* Calibration curve line & points */}
                {diagram.length > 1 && (
                  <polyline
                    fill="none"
                    stroke="#0284c7"
                    strokeWidth="2.5"
                    points={diagram
                      .filter((b) => b.count > 0)
                      .map((b) => `${35 + b.confidence * 250},${205 - b.accuracy * 180}`)
                      .join(' ')}
                  />
                )}

                {diagram.map((b) => {
                  if (b.count === 0) return null;
                  const cx = 35 + b.confidence * 250;
                  const cy = 205 - b.accuracy * 180;
                  const isHovered = hoveredBin === b.bin_idx;
                  return (
                    <g
                      key={b.bin_idx}
                      onMouseEnter={() => setHoveredBin(b.bin_idx)}
                      onMouseLeave={() => setHoveredBin(null)}
                      className="cursor-pointer"
                    >
                      <circle
                        cx={cx}
                        cy={cy}
                        r={isHovered ? 6 : 4}
                        fill="#0284c7"
                        stroke="#fff"
                        strokeWidth="1.5"
                      />
                    </g>
                  );
                })}

                {/* Axis Labels */}
                <text
                  x="160"
                  y="235"
                  textAnchor="middle"
                  fontSize="10"
                  fill="currentColor"
                  opacity="0.7"
                >
                  {r('meanConfidence')} (Predicted Probability)
                </text>
                <text
                  x="-115"
                  y="12"
                  textAnchor="middle"
                  fontSize="10"
                  fill="currentColor"
                  opacity="0.7"
                  transform="rotate(-90)"
                >
                  {r('empiricalAccuracy')}
                </text>
              </svg>

              {/* Tooltip on hover */}
              {hoveredBin !== null && diagram[hoveredBin] && (
                <div className="pointer-events-none absolute bottom-4 end-4 rounded bg-popover/90 p-2 text-xs text-popover-foreground shadow-md backdrop-blur border border-border">
                  <div className="font-semibold">
                    Bin [{diagram[hoveredBin].bin_lower} - {diagram[hoveredBin].bin_upper}]
                  </div>
                  <div>Conf: {(diagram[hoveredBin].confidence * 100).toFixed(1)}%</div>
                  <div>Acc: {(diagram[hoveredBin].accuracy * 100).toFixed(1)}%</div>
                  <div>Count: {diagram[hoveredBin].count.toLocaleString()} voxels</div>
                  <div className="text-rose-400">
                    Gap: {(diagram[hoveredBin].calibration_gap * 100).toFixed(1)}%
                  </div>
                </div>
              )}
            </div>

            {/* Metrics Mini-Grid */}
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 mt-1 text-center">
              <div className="rounded border border-border/40 bg-muted/20 p-2">
                <div className="text-[11px] text-muted-foreground">
                  {r('expectedCalibrationError')}
                </div>
                <div className="text-sm font-semibold">
                  {calibration?.ece !== null ? `${(calibration.ece * 100).toFixed(2)}%` : '—'}
                </div>
              </div>
              <div className="rounded border border-border/40 bg-muted/20 p-2">
                <div className="text-[11px] text-muted-foreground">{r('maxCalibrationError')}</div>
                <div className="text-sm font-semibold">
                  {calibration?.mce !== null ? `${(calibration.mce * 100).toFixed(2)}%` : '—'}
                </div>
              </div>
              <div className="rounded border border-border/40 bg-muted/20 p-2">
                <div className="text-[11px] text-muted-foreground">{r('brierScore')}</div>
                <div className="text-sm font-semibold">
                  {calibration?.brier_score !== null ? calibration?.brier_score?.toFixed(4) : '—'}
                </div>
              </div>
              <div className="rounded border border-border/40 bg-muted/20 p-2">
                <div className="text-[11px] text-muted-foreground">{r('optimalTemperature')}</div>
                <div className="text-sm font-semibold text-primary">
                  T = {activeRun.temperature.toFixed(2)}
                </div>
              </div>
            </div>

            <p className="text-[11px] text-muted-foreground">
              {activeRun.temperature > 1.05
                ? r('overconfidentDesc')
                : activeRun.temperature < 0.95
                  ? r('underconfidentDesc')
                  : r('wellCalibratedDesc')}
            </p>
          </div>

          {/* Right Column: Lesion Compartment Breakdown (Penumbra Analysis) */}
          <div className="flex flex-col gap-3 rounded-lg border border-border/50 bg-card p-4 shadow-sm">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-semibold text-foreground flex items-center gap-1.5">
                <Sparkles size={15} className="text-amber-400" />
                {r('lesionCompartments')}
              </h4>
              <Badge tone="neutral">{breakdown?.models_count || 1} models / passes</Badge>
            </div>

            {breakdown ? (
              <div className="flex flex-col gap-3 mt-1">
                {/* Volume breakdown bar */}
                <div className="space-y-1.5">
                  <div className="flex justify-between text-xs font-medium">
                    <span>Compartment Distribution</span>
                    <span>{breakdown.total_lesion_volume_ml} mL Total</span>
                  </div>
                  <div className="flex h-3 w-full overflow-hidden rounded-full bg-muted">
                    <div
                      className="bg-emerald-500 transition-all"
                      style={{
                        width: `${
                          breakdown.total_lesion_volume_ml > 0
                            ? (breakdown.core_volume_ml / breakdown.total_lesion_volume_ml) * 100
                            : 0
                        }%`,
                      }}
                      title={`Core: ${breakdown.core_volume_ml} mL`}
                    />
                    <div
                      className="bg-amber-500 transition-all"
                      style={{
                        width: `${
                          breakdown.total_lesion_volume_ml > 0
                            ? (breakdown.penumbra_boundary_volume_ml /
                                breakdown.total_lesion_volume_ml) *
                              100
                            : 0
                        }%`,
                      }}
                      title={`Penumbra: ${breakdown.penumbra_boundary_volume_ml} mL`}
                    />
                  </div>
                  <div className="flex justify-between text-[11px] text-muted-foreground">
                    <span className="flex items-center gap-1">
                      <span className="inline-block h-2 w-2 rounded-full bg-emerald-500" />
                      {r('highConfidenceCore')}
                    </span>
                    <span className="flex items-center gap-1">
                      <span className="inline-block h-2 w-2 rounded-full bg-amber-500" />
                      {r('ambiguousPenumbra')}
                    </span>
                  </div>
                </div>

                {/* Compartment Detailed Cards */}
                <div className="grid grid-cols-2 gap-3 mt-2">
                  <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 p-3">
                    <div className="text-xs font-medium text-emerald-400">
                      {r('highConfidenceCore')}
                    </div>
                    <div className="text-lg font-bold text-foreground">
                      {breakdown.core_volume_ml} <span className="text-xs font-normal">mL</span>
                    </div>
                    <div className="text-[11px] text-muted-foreground">
                      {breakdown.voxel_count_core.toLocaleString()} voxels (Low variance)
                    </div>
                  </div>

                  <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3">
                    <div className="text-xs font-medium text-amber-400">
                      {r('ambiguousPenumbra')}
                    </div>
                    <div className="text-lg font-bold text-foreground">
                      {breakdown.penumbra_boundary_volume_ml}{' '}
                      <span className="text-xs font-normal">mL</span>
                    </div>
                    <div className="text-[11px] text-muted-foreground">
                      {breakdown.voxel_count_penumbra.toLocaleString()} voxels (Borderline /
                      Disagreement)
                    </div>
                  </div>
                </div>

                {/* Additional Voxel Statistics */}
                <div className="grid grid-cols-2 gap-2 text-xs border-t border-border/40 pt-3">
                  <div>
                    <span className="text-muted-foreground">{r('meanLesionVariance')}: </span>
                    <span className="font-medium text-foreground">
                      {breakdown.mean_lesion_variance}
                    </span>
                  </div>
                  <div>
                    <span className="text-muted-foreground">{r('meanLesionEntropy')}: </span>
                    <span className="font-medium text-foreground">
                      {breakdown.mean_lesion_entropy}
                    </span>
                  </div>
                </div>
              </div>
            ) : (
              <p className="text-xs text-muted-foreground">
                Compartment breakdown not available for this run.
              </p>
            )}
          </div>
        </div>
      ) : (
        <div className="flex flex-col items-center justify-center gap-3 rounded-lg border border-dashed border-border/60 p-8 text-center">
          <Shield size={36} className="text-muted-foreground/50" />
          <p className="text-sm font-medium text-foreground">
            No Uncertainty Calibration Computed Yet
          </p>
          <p className="max-w-md text-xs text-muted-foreground">{manifest.trustmap.reason}</p>
          <button
            type="button"
            className="button primary small mt-2"
            onClick={() => setShowConfig(true)}
            data-testid="initial-launch-trustmap-btn"
          >
            <Play size={14} className="me-1" />
            {r('launchCalibration')}
          </button>
        </div>
      )}

      {/* Strict Medical Ethics Disclaimer */}
      <div className="rounded border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200/90 flex items-start gap-2.5">
        <AlertTriangle size={16} className="shrink-0 text-amber-400 mt-0.5" />
        <p className="leading-relaxed">{r('medicalEthicsNotice')}</p>
      </div>
    </div>
  );
}
