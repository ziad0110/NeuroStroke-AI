'use client';

import { useEffect, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ChevronDown,
  Clock,
  Download,
  Layers,
  Play,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import type { Niivue } from '@niivue/niivue';
import { api, type Account, type SubjectStudySummary, type TemporalAnalysis } from '@/lib/api';
import { useResearchText } from '@/lib/research-i18n';
import { Badge, Loading } from '@/components/ui';

type Props = {
  account: Account;
  initialSubjectId?: string;
  initialAnalysisId?: string;
};

export function TemporalWorkbench({ account, initialSubjectId, initialAnalysisId }: Props) {
  const r = useResearchText();
  const isWritable = account
    ? account.projects.some((p) => ['admin', 'researcher', 'ml_engineer'].includes(p.role))
    : true;
  const [analyses, setAnalyses] = useState<TemporalAnalysis[]>([]);
  const [activeAnalysisId, setActiveAnalysisId] = useState<string | null>(
    initialAnalysisId || null,
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Subject and studies for new run
  const [subjects, setSubjects] = useState<Array<{ id: string; code: string }>>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState<string>(initialSubjectId || '');
  const [subjectStudies, setSubjectStudies] = useState<SubjectStudySummary[]>([]);
  const [showLauncher, setShowLauncher] = useState(false);

  // Form states
  const [baselineStudyId, setBaselineStudyId] = useState('');
  const [followupStudyId, setFollowupStudyId] = useState('');
  const [baselineMaskId, setBaselineMaskId] = useState('');
  const [followupMaskId, setFollowupMaskId] = useState('');
  const [timeIntervalDays, setTimeIntervalDays] = useState('2.0');
  const [analysisName, setAnalysisName] = useState('Longitudinal Lesion Evolution');
  const [submitting, setSubmitting] = useState(false);

  // 3D Visualizer state
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const nvInstance = useRef<Niivue | null>(null);
  const [viewerReady, setViewerReady] = useState(false);
  const [viewerError, setViewerError] = useState<string | null>(null);

  // Load existing analyses and subjects
  useEffect(() => {
    let cancelled = false;
    async function init() {
      try {
        setLoading(true);
        const [analysisList, studiesRes] = await Promise.all([
          api<TemporalAnalysis[]>('/temporal-analyses'),
          api<{ items: Array<{ subject_id: string; subject_code: string }> }>(
            '/study-library?limit=100',
          ),
        ]);
        if (cancelled) return;
        setAnalyses(analysisList);
        setActiveAnalysisId(
          (prev) => prev || (analysisList.length > 0 ? analysisList[0].id : null),
        );

        // Unique subjects
        const subjMap = new Map<string, string>();
        for (const item of studiesRes.items) {
          if (item.subject_id) {
            subjMap.set(item.subject_id, item.subject_code);
          }
        }
        const subjArray = Array.from(subjMap.entries()).map(([id, code]) => ({ id, code }));
        setSubjects(subjArray);

        const initialSubj = initialSubjectId || (subjArray.length > 0 ? subjArray[0].id : '');
        setSelectedSubjectId(initialSubj);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load temporal analyses');
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    init();
    return () => {
      cancelled = true;
    };
  }, [initialAnalysisId, initialSubjectId]);

  // Load studies when selected subject changes
  useEffect(() => {
    if (!selectedSubjectId) return;
    let cancelled = false;
    async function loadSubjectStudies() {
      try {
        const list = await api<SubjectStudySummary[]>(`/subjects/${selectedSubjectId}/studies`);
        if (cancelled) return;
        setSubjectStudies(list);
        if (list.length >= 2) {
          setBaselineStudyId(list[0].id);
          setFollowupStudyId(list[1].id);
          if (list[0].masks.length > 0) setBaselineMaskId(list[0].masks[0].id);
          if (list[1].masks.length > 0) setFollowupMaskId(list[1].masks[0].id);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load subject studies');
        }
      }
    }
    loadSubjectStudies();
    return () => {
      cancelled = true;
    };
  }, [selectedSubjectId]);

  // Active analysis object
  const activeAnalysis = analyses.find((a) => a.id === activeAnalysisId) || analyses[0] || null;

  const evolutionMapUrl = activeAnalysis?.evolution_map_url;

  // Load 3D Evolution Map in NiiVue when active analysis changes
  useEffect(() => {
    if (!evolutionMapUrl || !canvasRef.current) return;
    let disposed = false;
    let nv: Niivue | null = null;

    async function loadNiiVue(volumeUrl: string) {
      try {
        setViewerReady(false);
        setViewerError(null);
        const { Niivue } = await import('@niivue/niivue');
        if (disposed || !canvasRef.current) return;

        nv = new Niivue({
          backColor: [0.03, 0.05, 0.08, 1],
          isRadiologicalConvention: true,
          dragAndDropEnabled: false,
          isColorbar: false,
        });
        await nv.attachToCanvas(canvasRef.current);
        await nv.loadVolumes([
          {
            url: volumeUrl,
            name: 'evolution_map.nii.gz',
            colormap: 'jet',
            cal_min: 0,
            cal_max: 3,
            opacity: 0.9,
          },
        ]);
        if (disposed) {
          nv.cleanup();
          return;
        }
        nv.setSliceType(3); // Multiplanar
        nvInstance.current = nv;
        setViewerReady(true);
      } catch (err) {
        if (!disposed) {
          setViewerError(err instanceof Error ? err.message : 'Failed to render 3D evolution map');
        }
      }
    }
    loadNiiVue(evolutionMapUrl);

    return () => {
      disposed = true;
      if (nv) {
        nv.cleanup();
      }
      nvInstance.current = null;
    };
  }, [evolutionMapUrl]);

  // Handle launching new temporal analysis
  async function handleLaunch(e: React.FormEvent) {
    e.preventDefault();
    if (!baselineStudyId || !followupStudyId || !baselineMaskId || !followupMaskId) {
      setError('Please select both baseline and follow-up studies and their masks');
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const newAnalysis = await api<TemporalAnalysis>('/temporal-analyses', {
        method: 'POST',
        body: JSON.stringify({
          name: analysisName,
          baseline_study_id: baselineStudyId,
          followup_study_id: followupStudyId,
          baseline_mask_asset_id: baselineMaskId,
          followup_mask_asset_id: followupMaskId,
          time_interval_days: parseFloat(timeIntervalDays) || null,
        }),
      });
      setAnalyses((prev) => [newAnalysis, ...prev]);
      setActiveAnalysisId(newAnalysis.id);
      setShowLauncher(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Temporal analysis failed');
    } finally {
      setSubmitting(false);
    }
  }

  if (loading) return <Loading />;

  const m = activeAnalysis?.metrics;

  return (
    <div className="temporal-workbench flex flex-col gap-6 p-2" data-testid="temporal-workbench">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-border/40 pb-4">
        <div>
          <div className="flex items-center gap-2">
            <Clock className="text-primary" size={22} />
            <h3 className="text-lg font-semibold text-foreground">{r('temporalWorkbench')}</h3>
            <Badge tone="teal">R14 Longitudinal Engine</Badge>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">{r('temporalWorkbenchDesc')}</p>
        </div>

        <button
          type="button"
          className="button small"
          onClick={() => setShowLauncher(!showLauncher)}
          aria-expanded={showLauncher}
        >
          <Play size={14} className="me-1 text-primary" />
          {r('launchTemporalAnalysis')}
          <ChevronDown
            size={14}
            className={`transition-transform ${showLauncher ? 'rotate-180' : ''}`}
          />
        </button>
      </div>

      {error && (
        <div className="rounded-md border border-destructive/40 bg-destructive/10 p-3 text-xs text-destructive">
          <div className="flex items-center gap-2">
            <AlertTriangle size={15} />
            <span>{error}</span>
          </div>
        </div>
      )}

      {/* Analysis Launcher Drawer */}
      {showLauncher && (
        <form
          onSubmit={handleLaunch}
          className="rounded-lg border border-border/60 bg-card/60 p-5 shadow-sm backdrop-blur"
        >
          <div className="mb-4 flex items-center justify-between">
            <h4 className="text-sm font-semibold">{r('launchTemporalAnalysis')}</h4>
            <span className="text-xs text-muted-foreground">
              Rigid/Grid-Aligned Multi-Timepoint Registration
            </span>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-muted-foreground">
                {r('selectSubject')}
              </label>
              <select
                className="input select"
                value={selectedSubjectId}
                onChange={(e) => setSelectedSubjectId(e.target.value)}
              >
                {subjects.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.code}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-muted-foreground">
                {r('baselineStudy')}
              </label>
              <select
                className="input select"
                value={baselineStudyId}
                onChange={(e) => {
                  setBaselineStudyId(e.target.value);
                  const st = subjectStudies.find((s) => s.id === e.target.value);
                  if (st && st.masks.length > 0) setBaselineMaskId(st.masks[0].id);
                }}
              >
                {subjectStudies.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.study_code} ({new Date(s.created_at).toLocaleDateString()})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-muted-foreground">
                {r('followupStudy')}
              </label>
              <select
                className="input select"
                value={followupStudyId}
                onChange={(e) => {
                  setFollowupStudyId(e.target.value);
                  const st = subjectStudies.find((s) => s.id === e.target.value);
                  if (st && st.masks.length > 0) setFollowupMaskId(st.masks[0].id);
                }}
              >
                {subjectStudies.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.study_code} ({new Date(s.created_at).toLocaleDateString()})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-muted-foreground">
                {r('daysElapsed')}
              </label>
              <input
                type="number"
                step="0.1"
                min="0.1"
                max="365"
                className="input"
                value={timeIntervalDays}
                onChange={(e) => setTimeIntervalDays(e.target.value)}
              />
            </div>
          </div>

          <div className="mt-3">
            <label className="mb-1 block text-xs font-medium text-muted-foreground">
              Analysis Name
            </label>
            <input
              type="text"
              className="input"
              value={analysisName}
              onChange={(e) => setAnalysisName(e.target.value)}
              placeholder="Longitudinal Lesion Evolution"
            />
          </div>

          <div className="mt-4 flex items-center justify-end gap-3 border-t border-border/30 pt-3">
            <button type="button" className="button text-xs" onClick={() => setShowLauncher(false)}>
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting || subjectStudies.length < 2 || !isWritable}
              className="button primary small font-medium"
            >
              {submitting ? 'Running analysis...' : r('launchTemporalAnalysis')}
            </button>
          </div>
        </form>
      )}

      {/* Saved Analyses Pills */}
      {analyses.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-muted-foreground">{r('savedTemporalAnalyses')}:</span>
          {analyses.map((a) => (
            <button
              key={a.id}
              type="button"
              onClick={() => setActiveAnalysisId(a.id)}
              className={`rounded-full px-3 py-1 text-xs transition-colors ${
                a.id === activeAnalysis?.id
                  ? 'bg-primary text-primary-foreground font-semibold shadow-sm'
                  : 'bg-muted/40 hover:bg-muted text-muted-foreground'
              }`}
            >
              {a.baseline_study_code} → {a.followup_study_code} (ΔV:{' '}
              {a.metrics?.volume_change_ml > 0 ? '+' : ''}
              {a.metrics?.volume_change_ml} mL)
            </button>
          ))}
        </div>
      )}

      {activeAnalysis && m ? (
        <div className="flex flex-col gap-6">
          {/* Main Trajectory & Dynamic Metrics Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {/* Trajectory Card */}
            <div className="rounded-lg border border-border/50 bg-card p-4 shadow-sm">
              <div className="flex items-center justify-between">
                <span className="text-xs text-muted-foreground">Evolution Trajectory</span>
                <Badge
                  tone={
                    m.evolution_trajectory === 'expansion'
                      ? 'amber'
                      : m.evolution_trajectory === 'contraction'
                        ? 'teal'
                        : 'neutral'
                  }
                >
                  {m.evolution_trajectory === 'expansion' ? (
                    <TrendingUp size={12} className="me-1 inline" />
                  ) : m.evolution_trajectory === 'contraction' ? (
                    <TrendingDown size={12} className="me-1 inline" />
                  ) : null}
                  {m.evolution_trajectory === 'expansion'
                    ? r('trajectoryExpanding')
                    : m.evolution_trajectory === 'contraction'
                      ? r('trajectoryContracting')
                      : r('trajectoryStable')}
                </Badge>
              </div>
              <div className="mt-3 flex items-baseline gap-2">
                <strong className="text-2xl font-bold tracking-tight">
                  {m.volume_change_ml > 0 ? '+' : ''}
                  {m.volume_change_ml.toFixed(2)}
                </strong>
                <span className="text-xs text-muted-foreground">
                  mL (
                  {m.volume_change_percent !== null
                    ? `${m.volume_change_percent.toFixed(1)}%`
                    : '—'}
                  )
                </span>
              </div>
              <p className="mt-1 text-xs text-muted-foreground">
                Baseline {m.baseline_volume_ml.toFixed(1)} mL → Follow-up{' '}
                {m.followup_volume_ml.toFixed(1)} mL
              </p>
            </div>

            {/* Growth Rate Card */}
            <div className="rounded-lg border border-border/50 bg-card p-4 shadow-sm">
              <div className="flex items-center justify-between">
                <span className="text-xs text-muted-foreground">{r('growthRate')}</span>
                <Clock size={15} className="text-muted-foreground" />
              </div>
              <div className="mt-3 flex items-baseline gap-2">
                <strong className="text-2xl font-bold tracking-tight">
                  {m.growth_rate_ml_per_day !== null ? (
                    <>
                      {m.growth_rate_ml_per_day > 0 ? '+' : ''}
                      {m.growth_rate_ml_per_day.toFixed(2)}
                    </>
                  ) : (
                    '—'
                  )}
                </strong>
                <span className="text-xs text-muted-foreground">mL / day</span>
              </div>
              <p className="mt-1 text-xs text-muted-foreground">
                Over {m.time_interval_days ?? '—'} days interval
              </p>
            </div>

            {/* Persistent Core Card */}
            <div className="rounded-lg border border-border/50 bg-card p-4 shadow-sm">
              <div className="flex items-center justify-between">
                <span className="text-xs text-muted-foreground">{r('persistentCore')}</span>
                <span className="h-2.5 w-2.5 rounded-full bg-blue-500" title="Core label: 1" />
              </div>
              <div className="mt-3 flex items-baseline gap-2">
                <strong className="text-2xl font-bold tracking-tight">
                  {m.persistent_core_volume_ml.toFixed(2)}
                </strong>
                <span className="text-xs text-muted-foreground">mL</span>
              </div>
              <p className="mt-1 text-xs text-muted-foreground">
                {m.voxel_count_core.toLocaleString()} overlapping voxels (Dice:{' '}
                {m.dice_overlap?.toFixed(3) ?? '—'})
              </p>
            </div>

            {/* Expansion vs Contraction Card */}
            <div className="rounded-lg border border-border/50 bg-card p-4 shadow-sm">
              <div className="flex items-center justify-between">
                <span className="text-xs text-muted-foreground">Expansion / Contraction</span>
                <div className="flex items-center gap-1">
                  <span className="h-2 w-2 rounded-full bg-red-500" title="Expansion: 2" />
                  <span className="h-2 w-2 rounded-full bg-emerald-500" title="Contraction: 3" />
                </div>
              </div>
              <div className="mt-3 flex items-baseline gap-3">
                <div>
                  <span className="text-xs text-red-400">
                    +{m.expansion_volume_ml.toFixed(1)} mL
                  </span>
                  <small className="ms-1 text-[10px] text-muted-foreground">exp</small>
                </div>
                <span className="text-muted-foreground">·</span>
                <div>
                  <span className="text-xs text-emerald-400">
                    -{m.contraction_volume_ml.toFixed(1)} mL
                  </span>
                  <small className="ms-1 text-[10px] text-muted-foreground">res</small>
                </div>
              </div>
              <p className="mt-1 text-xs text-muted-foreground">
                Infarct progression vs edema clearance
              </p>
            </div>
          </div>

          {/* Evolution Visualizer & Chart Row */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            {/* Left: 3D Evolution Map in NiiVue */}
            <div className="flex flex-col gap-3 rounded-lg border border-border/50 bg-card p-4 shadow-sm">
              <div className="flex items-center justify-between">
                <h4 className="flex items-center gap-2 text-sm font-semibold text-foreground">
                  <Layers size={16} className="text-primary" />
                  {r('evolutionMap')}
                </h4>
                {activeAnalysis.evolution_map_url && (
                  <a
                    href={activeAnalysis.evolution_map_url}
                    download={`${activeAnalysis.name.replace(/\s+/g, '_')}_evolution_map.nii.gz`}
                    className="button small text-xs"
                    title="Download 3D Multi-label Evolution NIfTI"
                  >
                    <Download size={13} className="me-1" />
                    Download NIfTI
                  </a>
                )}
              </div>

              {/* Color Legend */}
              <div className="flex flex-wrap items-center gap-4 rounded border border-border/40 bg-background/50 p-2.5 text-xs">
                <div className="flex items-center gap-1.5">
                  <span className="h-3 w-3 rounded-sm bg-blue-500" />
                  <span>Persistent Core (1)</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <span className="h-3 w-3 rounded-sm bg-red-500" />
                  <span>New Expansion (2)</span>
                </div>
                <div className="flex items-center gap-1.5">
                  <span className="h-3 w-3 rounded-sm bg-emerald-500" />
                  <span>Contraction / Clearance (3)</span>
                </div>
              </div>

              {/* Canvas viewport */}
              <div className="relative aspect-[4/3] w-full overflow-hidden rounded border border-border/40 bg-black">
                <canvas
                  ref={canvasRef}
                  className="h-full w-full"
                  data-testid="temporal-niivue-canvas"
                />
                {!viewerReady && !viewerError && (
                  <div className="absolute inset-0 flex items-center justify-center bg-black/60 text-xs text-muted-foreground">
                    Initializing StrokeLens multiplanar volume...
                  </div>
                )}
                {viewerError && (
                  <div className="absolute inset-0 flex items-center justify-center p-4 text-center text-xs text-destructive">
                    {viewerError}
                  </div>
                )}
              </div>
            </div>

            {/* Right: Volumetric Distribution Stacked Chart & Concordance */}
            <div className="flex flex-col justify-between gap-4 rounded-lg border border-border/50 bg-card p-4 shadow-sm">
              <div>
                <h4 className="flex items-center gap-2 text-sm font-semibold text-foreground">
                  <Activity size={16} className="text-primary" />
                  Volumetric Compartment Shift (T₁ vs T₂)
                </h4>
                <p className="mt-1 text-xs text-muted-foreground">
                  Quantifying tissue fate: Core infarct vs expansion vs tissue salvage.
                </p>

                {/* SVG Stacked Bar Comparison */}
                <div className="mt-6 flex flex-col gap-5">
                  {/* T1 Baseline Bar */}
                  <div>
                    <div className="mb-1.5 flex justify-between text-xs">
                      <span className="font-medium text-foreground">
                        T₁ Baseline ({activeAnalysis.baseline_study_code}):{' '}
                        {m.baseline_volume_ml.toFixed(1)} mL
                      </span>
                      <span className="text-muted-foreground">
                        {m.voxel_count_baseline.toLocaleString()} voxels
                      </span>
                    </div>
                    <div className="flex h-6 w-full overflow-hidden rounded bg-muted/30">
                      <div
                        style={{
                          width: `${(m.persistent_core_volume_ml / Math.max(m.baseline_volume_ml, 0.001)) * 100}%`,
                        }}
                        className="bg-blue-500 transition-all"
                        title={`Persistent Core: ${m.persistent_core_volume_ml} mL`}
                      />
                      <div
                        style={{
                          width: `${(m.contraction_volume_ml / Math.max(m.baseline_volume_ml, 0.001)) * 100}%`,
                        }}
                        className="bg-emerald-500 transition-all"
                        title={`Contracting Tissue: ${m.contraction_volume_ml} mL`}
                      />
                    </div>
                  </div>

                  {/* T2 Follow-up Bar */}
                  <div>
                    <div className="mb-1.5 flex justify-between text-xs">
                      <span className="font-medium text-foreground">
                        T₂ Follow-up ({activeAnalysis.followup_study_code}):{' '}
                        {m.followup_volume_ml.toFixed(1)} mL
                      </span>
                      <span className="text-muted-foreground">
                        {m.voxel_count_followup.toLocaleString()} voxels
                      </span>
                    </div>
                    <div className="flex h-6 w-full overflow-hidden rounded bg-muted/30">
                      <div
                        style={{
                          width: `${(m.persistent_core_volume_ml / Math.max(m.followup_volume_ml, 0.001)) * 100}%`,
                        }}
                        className="bg-blue-500 transition-all"
                        title={`Persistent Core: ${m.persistent_core_volume_ml} mL`}
                      />
                      <div
                        style={{
                          width: `${(m.expansion_volume_ml / Math.max(m.followup_volume_ml, 0.001)) * 100}%`,
                        }}
                        className="bg-red-500 transition-all"
                        title={`New Expansion: ${m.expansion_volume_ml} mL`}
                      />
                    </div>
                  </div>
                </div>

                {/* Quantitative Table */}
                <div className="mt-6 border-t border-border/40 pt-4">
                  <table className="w-full text-xs">
                    <tbody>
                      <tr className="border-b border-border/20">
                        <td className="py-1.5 text-muted-foreground">
                          Spatial Overlap (Dice Coefficient)
                        </td>
                        <td className="py-1.5 text-right font-mono font-medium">
                          {m.dice_overlap?.toFixed(4) ?? '—'}
                        </td>
                      </tr>
                      <tr className="border-b border-border/20">
                        <td className="py-1.5 text-muted-foreground">Jaccard Index (IoU)</td>
                        <td className="py-1.5 text-right font-mono font-medium">
                          {m.jaccard_overlap?.toFixed(4) ?? '—'}
                        </td>
                      </tr>
                      <tr className="border-b border-border/20">
                        <td className="py-1.5 text-muted-foreground">Persistent Core Fraction</td>
                        <td className="py-1.5 text-right font-mono font-medium">
                          {(
                            (m.persistent_core_volume_ml / Math.max(m.followup_volume_ml, 0.001)) *
                            100
                          ).toFixed(1)}
                          %
                        </td>
                      </tr>
                      <tr>
                        <td className="py-1.5 text-muted-foreground">
                          New Infarct Expansion Fraction
                        </td>
                        <td className="py-1.5 text-right font-mono font-medium text-red-400">
                          {(
                            (m.expansion_volume_ml / Math.max(m.followup_volume_ml, 0.001)) *
                            100
                          ).toFixed(1)}
                          %
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Research Disclaimer */}
              <div className="rounded-md border border-amber-500/20 bg-amber-500/10 p-3 text-xs text-amber-200">
                <div className="flex items-start gap-2">
                  <AlertTriangle size={15} className="mt-0.5 shrink-0 text-amber-400" />
                  <p>{r('evolutionDisclaimer')}</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      ) : (
        <div className="rounded-lg border border-border/50 bg-card p-8 text-center text-muted-foreground">
          <Clock size={36} className="mx-auto mb-2 text-muted-foreground/60" />
          <p className="text-sm font-medium">No longitudinal analyses recorded yet.</p>
          <p className="mt-1 text-xs">
            Click &ldquo;Launch Longitudinal Analysis&rdquo; above to compare multi-timepoint MRI
            studies.
          </p>
        </div>
      )}
    </div>
  );
}
