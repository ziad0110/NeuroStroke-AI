'use client';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import * as Dialog from '@radix-ui/react-dialog';
import { useEffect, useRef, useState } from 'react';
import {
  ScanLine,
  Fingerprint,
  Shield,
  FlaskConical,
  UserRoundCheck,
  History,
  Download,
  ArrowUpRight,
  Eye,
  EyeOff,
  ZoomIn,
  ZoomOut,
  RotateCcw,
  ChevronLeft,
  ChevronRight,
  Layers3,
  X,
  Play,
  LoaderCircle,
  Check,
  Clock,
  Info,
  Sliders,
} from 'lucide-react';
import {
  api,
  downloadEvidence,
  type Manifest,
  type Job,
  type Model,
  type Timeline,
  type Prediction,
  type Readiness,
  type Account,
} from '@/lib/api';
import { useResource } from '@/lib/use-resource';
import { useLocale } from '@/lib/i18n';
import { useAnatomyText } from '@/lib/anatomy-text';
import { useResearchText } from '@/lib/research-i18n';
import { Loading, ErrorState, Badge } from './ui';
import { LesionComponents } from './lesion-components';
import { NeuroSymbolicPanel } from './neuro-symbolic-panel';
import { PreprocessingPanel } from './preprocessing-panel';
import { TrustMapPanel } from './trustmap-panel';
import { FeatureHelp, TermHelp } from './feature-help';
import { WorkspaceTour } from './workspace-tour';
import { useExperience } from '@/lib/experience-context';
import { getFeature, localize, type FeatureId } from '@/lib/learning-content';
import type { ViewerHandle, View } from './mri-viewer';
const MriViewer = dynamic(() => import('./mri-viewer'), { ssr: false, loading: () => <Loading /> });
const AnatomyWorkspace = dynamic(() => import('./anatomy-workspace'), {
  ssr: false,
  loading: () => <Loading />,
});
const ReferenceMri = dynamic(() => import('./reference-mri'), {
  ssr: false,
  loading: () => <Loading />,
});
type SceneMode = 'mri' | 'anatomy' | 'interior';
type Panel = 'dna' | 'trust' | 'challenge' | 'human' | 'replay' | 'preprocessing';
const panelFeatures: Record<Panel, FeatureId> = {
  dna: 'dna',
  trust: 'trust',
  challenge: 'challenge',
  human: 'annotations',
  replay: 'replay',
  preprocessing: 'preprocessing',
};
function Workflow({
  manifest,
  job,
  adapter,
  onSelectStep,
}: {
  manifest: Manifest;
  job: Job | null;
  adapter?: string;
  onSelectStep?: (panel: Panel) => void;
}) {
  const { t } = useLocale();
  const r = useResearchText();
  const loaded = !!manifest.volumes.length;
  const selected = manifest.prediction;
  const preprocessingVersion = selected?.provenance.preprocessing_version;
  const predictionStep = selected
    ? {
        state: 'done',
        label: r(
          selected.source === 'model_output'
            ? 'modelOutput'
            : selected.source === 'synthetic_fixture'
              ? 'fixture'
              : 'mock',
        ),
      }
    : job?.status === 'failed'
      ? { state: 'failed', label: r('failed') }
      : job?.status === 'completed'
        ? { state: 'done', label: adapter === 'mock' ? r('mock') : r('storedResultAvailable') }
        : job
          ? { state: 'current', label: job.status }
          : { state: '', label: t('pending') };
  const review = manifest.annotation_version;
  const reportCount = manifest.workflow?.saved_report_count ?? 0;
  const steps = [
    { key: 'load', state: loaded ? 'done' : '', label: loaded ? r('fileValid') : t('pending') },
    {
      key: 'preprocessing',
      state: preprocessingVersion ? 'done' : job?.status === 'preprocessing' ? 'current' : '',
      label: preprocessingVersion ? String(preprocessingVersion) : r('noRecordedPreprocessing'),
    },
    { key: 'prediction', ...predictionStep },
    {
      key: 'exploration',
      state: loaded ? 'current' : '',
      label: loaded ? 'StrokeLens' : t('pending'),
    },
    {
      key: 'review',
      state:
        review?.status === 'approved' ? 'done' : review?.status === 'submitted' ? 'current' : '',
      label: review?.status ?? t('pending'),
    },
    {
      key: 'report',
      state: reportCount ? 'done' : '',
      label: reportCount ? `${r('saved')}: ${reportCount}` : t('pending'),
    },
  ] as const;
  return (
    <div className="workflow">
      {steps.map(({ key, state, label }, i) => (
        <div
          className={`workflow-step ${state}`}
          key={key}
          style={key === 'preprocessing' && onSelectStep ? { cursor: 'pointer' } : undefined}
          onClick={
            key === 'preprocessing' && onSelectStep
              ? () => onSelectStep('preprocessing')
              : undefined
          }
        >
          <span className="step-number">
            {state === 'done' ? <Check size={15} /> : state === 'failed' ? <X size={15} /> : i + 1}
          </span>
          <div>
            <strong>{t(key)}</strong>
            <small title={label}>{label}</small>
          </div>
          {i < 5 && <ChevronRight className="step-arrow" size={16} />}
        </div>
      ))}
    </div>
  );
}
function DNA({ m, focus }: { m: Manifest; focus: (point: number[]) => void }) {
  const { t } = useLocale();
  const r = useResearchText();
  const data = m.measurement;
  if (!data)
    return (
      <div className="state compact-state">
        <Fingerprint />
        <p>{t('noMask')}</p>
      </div>
    );
  const counts = data.slice_distribution_axial_voxel_axis_2;
  const max = Math.max(...counts, 1);
  return (
    <div className="dna-content">
      <div className="source-label">
        <span className="live-dot" />
        {data.source === 'synthetic_reference' ? t('measured') : r('measuredMask')}
      </div>
      <div className="dna-volume">
        <span>
          {t('volume')}
          <TermHelp term="volume" />
        </span>
        <strong>
          {data.volume_ml.toFixed(2)}
          <small>mL</small>
        </strong>
      </div>
      <div className="dna-stats">
        <div>
          <span>
            {t('components')}
            <TermHelp term="volume" />
          </span>
          <strong>{data.components}</strong>
        </div>
        <div>
          <span>
            {t('voxels')}
            <TermHelp term="voxel" />
          </span>
          <strong>{data.voxel_count.toLocaleString()}</strong>
        </div>
      </div>
      <div className="chart-label">{t('distribution')}</div>
      <div className="slice-chart" role="img" aria-label={t('distribution')}>
        {counts.map((c, i) => (
          <span
            key={i}
            style={{ height: `${Math.max(2, (c / max) * 100)}%` }}
            title={`z=${i}: ${c} voxels`}
          />
        ))}
      </div>
      <div className="chart-axis">
        <span>0</span>
        <span>{counts.length - 1}</span>
      </div>
      <div className="centroid">
        <span>{t('centroid')}</span>
        <code dir="ltr">[{data.centroid_world_mm?.join(', ') ?? '—'}]</code>
      </div>
      <div className="centroid">
        <span>{r('bbox')}</span>
        <code dir="ltr">
          {data.bbox_voxel_inclusive?.map((point) => `[${point.join(', ')}]`).join(' → ') ?? '—'}
        </code>
      </div>
      <details className="provenance">
        <summary>{t('source')}</summary>
        <dl>
          <dt>Source</dt>
          <dd>{data.source}</dd>
          <dt>Pipeline</dt>
          <dd>{data.pipeline_version}</dd>
          <dt>Mask SHA-256</dt>
          <dd className="hash">{data.mask_sha256}</dd>
          <dt>Connectivity</dt>
          <dd>6 neighbours</dd>
        </dl>
      </details>
      {m.mask && <LesionComponents key={m.mask.id} maskId={m.mask.id} focus={focus} />}
      <NeuroSymbolicPanel studyId={m.study.id} maskAssetId={m.mask?.id ?? null} />
    </div>
  );
}
function Replay({ id }: { id: string }) {
  const { t, locale } = useLocale();
  const r = useResource<Timeline[]>(`/studies/${id}/timeline`);
  if (r.loading) return <Loading />;
  if (r.error) return <ErrorState error={r.error} retry={r.reload} />;
  return (
    <div className="replay">
      <p className="muted small">{t('replayDesc')}</p>
      {r.data?.map((e) => (
        <div className="replay-event" key={e.id}>
          <span className="live-dot" />
          <div>
            <strong>{e.kind}</strong>
            <small>
              {new Date(e.created_at).toLocaleString(locale, { timeZone: 'Asia/Aden' })}
            </small>
            <details>
              <summary>{t('details')}</summary>
              <pre>{JSON.stringify(e.detail, null, 2)}</pre>
            </details>
          </div>
        </div>
      ))}
      <button className="button" onClick={r.reload}>
        <RotateCcw size={15} />
        {t('retry')}
      </button>
    </div>
  );
}
export default function Workspace({
  id,
  initialView = 'axial',
  initialMaskId = '',
  initialMode,
  initialTour = false,
}: {
  id: string;
  initialView?: View;
  initialMaskId?: string;
  initialMode?: SceneMode;
  initialTour?: boolean;
}) {
  const { t, locale } = useLocale();
  const { mode } = useExperience();
  const r = useResearchText();
  const a = useAnatomyText();
  const [predictionId, setPredictionId] = useState('');
  const [maskId, setMaskId] = useState(initialMaskId);
  const [modelId, setModelId] = useState('');
  const resource = useResource<Manifest>(
    `/studies/${id}/viewer-manifest${predictionId ? `?prediction_id=${predictionId}` : maskId ? `?mask_asset_id=${maskId}` : ''}`,
  );
  const models = useResource<Model[]>('/models');
  const me = useResource<Account>('/me');
  const jobs = useResource<Job[]>(`/studies/${id}/jobs`);
  const predictions = useResource<Prediction[]>(`/studies/${id}/predictions`);
  const reloadJobs = jobs.reload;
  const reloadPredictions = predictions.reload;
  const availableModels =
    models.data?.filter((model) => model.project_id === resource.data?.study.project_id) ?? [];
  const selectedModel =
    availableModels.find((model) => model.id === modelId) ??
    availableModels.find((model) => model.adapter === 'mock') ??
    availableModels[0];
  const inputs = useResource<Readiness>(
    `/studies/${id}/readiness${selectedModel ? `?model_version_id=${selectedModel.id}` : ''}`,
  );
  const requestKey = useRef<{ modelId: string; key: string } | null>(null);
  const viewer = useRef<ViewerHandle>(null);
  const [sequence, setSequence] = useState('DWI');
  const [view, setView] = useState<View>(initialView);
  const [viewerMode, setViewerMode] = useState<SceneMode>(
    initialMode ?? (initialView === 'render' ? 'anatomy' : 'mri'),
  );
  const [mask, setMask] = useState(!initialTour);
  const [tourStep, setTourStep] = useState<number | null>(initialTour ? 0 : null);
  const [probability, setProbability] = useState(false);
  const [trustLayer, setTrustLayer] = useState<'mask' | 'probability' | 'uncertainty'>('mask');
  const [opacity, setOpacity] = useState(0.65);
  const [color, setColor] = useState('warm');
  const [compare, setCompare] = useState(false);
  const [split, setSplit] = useState(50);
  const [panel, setPanel] = useState<Panel>('dna');
  const [job, setJob] = useState<Job | null>(null);
  const activeJob = job ?? jobs.data?.[0] ?? null;
  const [jobBusy, setJobBusy] = useState(false);
  const [jobError, setJobError] = useState('');
  const [noise, setNoise] = useState(8);
  const [gain, setGain] = useState(1);
  const [seed, setSeed] = useState(42);
  const [preview, setPreview] = useState<Record<string, unknown> | null>(null);
  function switchMode(mode: SceneMode) {
    setPreview(null);
    setViewerMode(mode);
    const url = new URL(window.location.href);
    url.searchParams.set('scene', mode);
    if (mode !== 'mri') {
      setTourStep(null);
      url.searchParams.delete('tour');
    }
    window.history.replaceState(null, '', url);
  }
  function selectTourStep(step: number | null) {
    setTourStep(step);
    if (step === null) {
      const url = new URL(window.location.href);
      url.searchParams.delete('tour');
      window.history.replaceState(null, '', url);
      return;
    }
    switchMode('mri');
    setView('axial');
    setMask(step !== 0);
    setProbability(false);
    setTrustLayer('mask');
    setCompare(step === 2);
    setPanel('dna');
  }
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (viewerMode !== 'mri') return;
      if (
        /INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement).tagName) ||
        (e.target as HTMLElement).closest('[role="dialog"]') ||
        e.ctrlKey ||
        e.metaKey ||
        e.altKey
      )
        return;
      if (e.key.toLowerCase() === 'm') setMask((v) => !v);
      if (e.key.toLowerCase() === 'r') {
        viewer.current?.reset();
        viewer.current?.perturb(0, 1, 0);
        setPreview(null);
      }
      if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        e.preventDefault();
        viewer.current?.step(e.key === 'ArrowRight' ? 1 : -1);
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [viewerMode]);
  useEffect(() => {
    if (!activeJob || ['completed', 'failed'].includes(activeJob.status)) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      api<Job>(`/inference-jobs/${activeJob.job_id}`)
        .then(async (j) => {
          if (cancelled) return;
          if (j.status === 'completed' && j.prediction_id) {
            const p = await api<Prediction>(`/predictions/${j.prediction_id}`);
            if (cancelled) return;
            if (p.mask_asset_id) {
              setPredictionId(p.id);
              setPreview(null);
            }
          }
          setJob(j);
          if (['completed', 'failed'].includes(j.status)) {
            reloadJobs();
            reloadPredictions();
          }
        })
        .catch((e) => {
          if (!cancelled) {
            setJobError(e.message);
            setJob(null);
          }
        });
    }, 750);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [activeJob, reloadJobs, reloadPredictions]);
  async function run() {
    if (!selectedModel) return;
    setJobBusy(true);
    setJobError('');
    try {
      if (!requestKey.current || requestKey.current.modelId !== selectedModel.id)
        requestKey.current = { modelId: selectedModel.id, key: crypto.randomUUID() };
      setJob(
        await api<Job>('/inference-jobs', {
          method: 'POST',
          headers: { 'Idempotency-Key': requestKey.current.key },
          body: JSON.stringify({ study_id: id, model_version_id: selectedModel.id }),
        }),
      );
      requestKey.current = null;
      jobs.reload();
    } catch (e) {
      setJobError((e as Error).message);
    } finally {
      setJobBusy(false);
    }
  }
  if (resource.loading) return <Loading />;
  if (resource.error) return <ErrorState error={resource.error} retry={resource.reload} />;
  const m = resource.data!;
  const canTour =
    m.study.is_demo && m.measurement?.source === 'synthetic_reference' && !predictionId && !maskId;
  const canRun = me.data?.projects.some(
    (p) => p.id === m.study.project_id && ['admin', 'ml_engineer', 'researcher'].includes(p.role),
  );
  const activeSeq = m.volumes.some((v) => v.sequence === sequence)
    ? sequence
    : m.volumes[0]?.sequence;
  const panels = [
    ['dna', Fingerprint, t('dna')],
    ['trust', Shield, t('trust')],
    ['challenge', FlaskConical, t('challenge')],
    ['human', UserRoundCheck, t('human')],
    ['replay', History, t('replay')],
    ['preprocessing', Sliders, r('preprocessingPipeline')],
  ] as const;
  return (
    <div
      className="workspace"
      data-experience={mode}
      data-learning-step={canTour ? (tourStep ?? undefined) : undefined}
    >
      {viewerMode === 'mri' && (
        <AnatomyInvitation synthetic={m.study.is_demo} onExplore={() => switchMode('interior')} />
      )}
      <div className="workspace-heading">
        <div>
          <div className="eyebrow">
            {t('workspace')}
            <span className="eyebrow-line" />
          </div>
          <div className="workspace-title">
            <h1>{m.study.study_code}</h1>
            <Badge tone={m.study.is_demo ? 'amber' : 'teal'}>
              {m.study.is_demo ? t('demo') : t('research')}
            </Badge>
            <span className="muted small">
              {m.study.is_demo ? t('synthetic') : m.study.subject_code}
            </span>
            <Link
              href="/comparisons"
              className="button small"
              title="Inspect longitudinal follow-up and stroke lesion evolution (R14)"
            >
              <Clock size={13} className="me-1 text-primary" />
              Longitudinal Evolution (R14)
            </Link>
          </div>
        </div>
        <div className="row">
          <Dialog.Root>
            <Dialog.Trigger asChild>
              <button className="icon-button" aria-label="Viewer help">
                <Info size={18} />
              </button>
            </Dialog.Trigger>
            <Dialog.Portal>
              <Dialog.Overlay className="dialog-overlay" />
              <Dialog.Content className="dialog-content">
                <Dialog.Title>StrokeLens</Dialog.Title>
                <Dialog.Description>
                  {viewerMode === 'anatomy' ? t('anatomyHelp') : t('help')}
                </Dialog.Description>
                <p>{viewerMode === 'anatomy' ? t('anatomyBoundary') : t('shortcut')}</p>
                <Dialog.Close className="icon-button dialog-close" aria-label="Close">
                  <X size={18} />
                </Dialog.Close>
              </Dialog.Content>
            </Dialog.Portal>
          </Dialog.Root>
          {viewerMode === 'mri' && (
            <button className="button" onClick={() => downloadEvidence(m, preview)}>
              <Download size={16} />
              {t('export')}
            </button>
          )}
        </div>
      </div>
      <WorkspaceTour isDemo={canTour} hasMask={!!m.mask} step={tourStep} onStep={selectTourStep} />
      <Workflow
        manifest={m}
        job={activeJob}
        adapter={models.data?.find((model) => model.id === activeJob?.model_version_id)?.adapter}
        onSelectStep={(p) => setPanel(p)}
      />
      {viewerMode === 'mri' && (
        <section className="panel inference-controls">
          <div className="form-grid">
            <label>
              {r('modelVersion')}
              <select
                aria-label={r('modelVersion')}
                value={selectedModel?.id ?? ''}
                onChange={(e) => setModelId(e.target.value)}
              >
                {!availableModels.length && <option value="">{t('noWeights')}</option>}
                {availableModels.map((model) => (
                  <option key={model.id} value={model.id}>
                    {model.name} · {model.version} · {r(model.status)}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {r('maskVersion')}
              <select
                aria-label={r('maskVersion')}
                value={maskId && !predictionId ? `mask:${maskId}` : predictionId}
                onChange={(e) => {
                  setTourStep(null);
                  setMaskId('');
                  setPredictionId(e.target.value);
                  setPreview(null);
                }}
              >
                <option value="">{m.study.is_demo ? r('originalReference') : r('noResult')}</option>
                {maskId && (
                  <option value={`mask:${maskId}`}>
                    {r('measuredMask')} · {maskId.slice(0, 8)}
                  </option>
                )}
                {predictions.data?.map((p) => (
                  <option key={p.id} value={p.id} disabled={!p.mask_asset_id}>
                    {p.source === 'synthetic_fixture'
                      ? r('fixture')
                      : p.source === 'mock'
                        ? r('mock')
                        : r('modelOutput')}{' '}
                    · {String(p.provenance.model_version ?? '')} ·{' '}
                    {new Date(p.created_at).toLocaleTimeString()}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="row wrap small">
            <Badge tone={inputs.data?.model_ready ? 'teal' : 'amber'}>
              {r('inputReadiness')}:{' '}
              {inputs.loading
                ? t('loading')
                : inputs.data?.model_ready
                  ? r('ready')
                  : r('missingInputs')}
            </Badge>
            <span className="muted">
              {selectedModel?.adapter === 'fixture'
                ? r('fixture')
                : selectedModel?.adapter === 'mock'
                  ? r('mock')
                  : r('noClinicalQc')}
            </span>
          </div>
          {inputs.data?.reasons.map((reason) => (
            <p className="small muted" key={reason}>
              {reason}
            </p>
          ))}
          {inputs.error && <ErrorState error={inputs.error} retry={inputs.reload} />}
        </section>
      )}
      {m.warnings.map((w) => (
        <div className="inline-error" key={w}>
          {w}
        </div>
      ))}
      <div
        id="stroke-view-mode"
        className="workspace-view-switch"
        role="group"
        aria-label={t('workspace')}
      >
        <button aria-pressed={viewerMode === 'mri'} onClick={() => switchMode('mri')}>
          <ScanLine size={17} />
          {t('mriMode')}
        </button>
        <button aria-pressed={viewerMode === 'interior'} onClick={() => switchMode('interior')}>
          <ScanLine size={17} />
          {a('inside')}
        </button>
        <button aria-pressed={viewerMode === 'anatomy'} onClick={() => switchMode('anatomy')}>
          <Layers3 size={17} />
          {t('anatomy')}
        </button>
        <span>
          {viewerMode !== 'mri'
            ? t('generalReference')
            : m.study.is_demo
              ? t('demo')
              : t('research')}
        </span>
      </div>
      <div className={viewerMode === 'interior' ? '' : 'workspace-grid'}>
        {viewerMode === 'interior' ? (
          <ReferenceMri />
        ) : viewerMode === 'anatomy' ? (
          <AnatomyWorkspace onStudy={() => switchMode('mri')} />
        ) : (
          <>
            <section className="panel viewer-panel">
              <div className="viewer-header">
                <div className="row">
                  <ScanLine size={19} />
                  <h2>
                    {mode === 'simple'
                      ? localize(getFeature('workspace').title, locale)
                      : 'StrokeLens'}
                  </h2>
                  <TermHelp term="nifti" />
                  <span className="viewer-live">NIfTI / WebGL2</span>
                </div>
                <button
                  className="button viewer-interior-button"
                  onClick={() => switchMode('interior')}
                >
                  <Layers3 size={16} />
                  {a('inside')}
                </button>
                <Link href={`/studies/${id}`} className="text-link small">
                  {t('details')}
                  <ArrowUpRight size={13} />
                </Link>
              </div>
              {mode === 'simple' && (
                <p className="workspace-plain-help">
                  {locale === 'ar'
                    ? 'مرّر فوق الصورة للتنقل بين المقاطع. الطبقة الملوّنة تحدد عناصر من الصورة؛ راجع مصدرها أسفل العرض.'
                    : 'Scroll over the image to move through slices. The coloured layer marks image elements; check its source below the viewer.'}
                </p>
              )}
              <div className="viewer-layout">
                <div className="sequence-rail">
                  {['DWI', 'ADC', 'FLAIR'].map((seq) => (
                    <button
                      title={seq}
                      aria-label={seq}
                      className={`sequence-tile ${activeSeq === seq ? 'selected' : ''}`}
                      disabled={!m.volumes.some((v) => v.sequence === seq)}
                      onClick={() => {
                        setSequence(seq);
                        setPreview(null);
                      }}
                      key={seq}
                    >
                      <ScanLine size={27} strokeWidth={1} />
                      <strong>{seq}</strong>
                      <span>{m.volumes.some((v) => v.sequence === seq) ? 'NIfTI' : '—'}</span>
                    </button>
                  ))}
                  <div className="rail-separator" />
                  <button
                    className="sequence-tile"
                    onClick={() => switchMode('anatomy')}
                    title={t('anatomy')}
                    aria-label={t('anatomyTitle')}
                  >
                    <Layers3 size={24} />
                    <strong>3D</strong>
                  </button>
                </div>
                <div className="viewer-stage">
                  <div className="view-tabs" role="group" aria-label="Image orientation">
                    {(['axial', 'sagittal', 'coronal', 'multi', 'render'] as const).map((v) => (
                      <button aria-pressed={view === v} key={v} onClick={() => setView(v)}>
                        {v === 'render' ? t('studyVolume') : t(v)}
                      </button>
                    ))}
                  </div>
                  {activeSeq ? (
                    <MriViewer
                      key={activeSeq}
                      ref={viewer}
                      manifest={m}
                      sequence={activeSeq}
                      view={view}
                      mask={mask}
                      probability={probability && !!m.probability}
                      layer={trustLayer}
                      opacity={opacity}
                      color={color}
                      compare={compare}
                      split={split}
                      onRetry={resource.reload}
                    />
                  ) : (
                    <div className="state no-volume">
                      <ScanLine size={46} />
                      <h2>{t('noImage')}</h2>
                      <p>{t('noImageDesc')}</p>
                      <Link href={`/studies/${id}`} className="button">
                        {t('upload')}
                      </Link>
                    </div>
                  )}
                  <div className="viewer-tools">
                    <div className="row gap-small">
                      <button
                        className="icon-button"
                        title={t('zoomin')}
                        aria-label={t('zoomin')}
                        onClick={() => viewer.current?.zoom(1.2)}
                        disabled={!activeSeq}
                      >
                        <ZoomIn size={18} />
                      </button>
                      <button
                        className="icon-button"
                        title={t('zoomout')}
                        aria-label={t('zoomout')}
                        onClick={() => viewer.current?.zoom(1 / 1.2)}
                        disabled={!activeSeq}
                      >
                        <ZoomOut size={18} />
                      </button>
                      <button
                        className="icon-button"
                        title={t('reset')}
                        aria-label={t('reset')}
                        onClick={() => {
                          viewer.current?.reset();
                          viewer.current?.perturb(0, 1, 0);
                          setPreview(null);
                        }}
                        disabled={!activeSeq}
                      >
                        <RotateCcw size={17} />
                      </button>
                      <span className="tool-divider" />
                      <button
                        className="icon-button"
                        aria-label="Previous slice"
                        onClick={() => viewer.current?.step(-1)}
                        disabled={!activeSeq}
                      >
                        <ChevronLeft size={18} />
                      </button>
                      <button
                        className="icon-button"
                        aria-label="Next slice"
                        onClick={() => viewer.current?.step(1)}
                        disabled={!activeSeq}
                      >
                        <ChevronRight size={18} />
                      </button>
                    </div>
                    <span className="small muted">{t('shortcut')}</span>
                  </div>
                </div>
              </div>
              <div className="overlay-controls">
                <button
                  className={`button small-button ${mask ? 'selected-button' : ''}`}
                  onClick={() => setMask(!mask)}
                  disabled={!m.mask}
                  aria-pressed={mask}
                >
                  {mask ? <Eye size={16} /> : <EyeOff size={16} />} {t('overlay')}
                </button>
                <TermHelp term="mask" />
                <label className="range-label">
                  {t('opacity')}
                  <input
                    aria-label={t('opacity')}
                    type="range"
                    min="0"
                    max="1"
                    step="0.05"
                    value={opacity}
                    onChange={(e) => setOpacity(+e.target.value)}
                    disabled={!m.mask}
                  />
                  <span>{Math.round(opacity * 100)}%</span>
                </label>
                <label className="color-control">
                  <span className="sr-only">{t('color')}</span>
                  <select
                    aria-label={t('color')}
                    value={color}
                    disabled={!m.mask}
                    onChange={(e) => setColor(e.target.value)}
                  >
                    <option value="warm">Amber</option>
                    <option value="red">Red</option>
                    <option value="winter">Teal</option>
                  </select>
                </label>
                <button
                  className={`button small-button ${compare ? 'selected-button' : ''}`}
                  aria-pressed={compare}
                  disabled={!m.mask}
                  onClick={() => setCompare(!compare)}
                >
                  {t('compare')}
                </button>
              </div>
              {compare && (
                <label className="comparison-slider">
                  {t('original')}
                  <input
                    type="range"
                    aria-label="Comparison divider"
                    min="0"
                    max="100"
                    value={split}
                    onChange={(e) => setSplit(+e.target.value)}
                  />
                  {t('reference')}
                </label>
              )}
              <div className="viewer-footnote">
                <span className="amber-dot" />
                {m.mask?.source ?? t('noMask')}
                {preview && <Badge tone="amber">{t('previewOnly')}</Badge>}
              </div>
            </section>
            <aside className="panel evidence-panel">
              <div className="panel-title">
                <h2>{t('evidence')}</h2>
                <Badge>
                  {String(panels.findIndex((p) => p[0] === panel) + 1).padStart(2, '0')} /{' '}
                  {String(panels.length).padStart(2, '0')}
                </Badge>
              </div>
              <div className="evidence-tabs" role="tablist" aria-label={t('evidence')}>
                {panels.map(([key, Icon, label]) => (
                  <button
                    role="tab"
                    aria-selected={panel === key}
                    aria-label={label}
                    aria-describedby={mode === 'simple' ? `panel-label-${key}` : undefined}
                    title={label}
                    className={panel === key ? 'active' : ''}
                    key={key}
                    onClick={() => setPanel(key)}
                  >
                    <Icon size={20} />
                    {mode === 'simple' && (
                      <span id={`panel-label-${key}`}>
                        {localize(getFeature(panelFeatures[key]).title, locale)}
                      </span>
                    )}
                  </button>
                ))}
              </div>
              <div className="evidence-heading">
                <span className={`panel-icon ${panel}`}>
                  {(() => {
                    const Icon = panels.find((p) => p[0] === panel)![1];
                    return <Icon size={22} />;
                  })()}
                </span>
                <div>
                  <h2>{localize(getFeature(panelFeatures[panel]).title, locale)}</h2>
                  <span className="small muted">{panels.find((p) => p[0] === panel)![2]}</span>
                  <p>
                    {panel === 'dna'
                      ? t('dnaDesc')
                      : panel === 'replay'
                        ? t('replayDesc')
                        : panel === 'preprocessing'
                          ? r('preprocessingHelp')
                          : t('research')}
                  </p>
                </div>
              </div>
              <FeatureHelp feature={panelFeatures[panel]} />
              {panel === 'dna' && (
                <DNA
                  m={m}
                  focus={(point) => {
                    setView('multi');
                    viewer.current?.focus(point);
                  }}
                />
              )}{' '}
              {panel === 'trust' && (
                <TrustMapPanel
                  manifest={m}
                  studyId={id}
                  activeLayer={trustLayer}
                  onSelectLayer={(l) => {
                    setTrustLayer(l);
                    if (l === 'probability') {
                      setProbability(true);
                      setMask(false);
                    } else if (l === 'mask') {
                      setMask(true);
                      setProbability(false);
                    } else {
                      setMask(false);
                      setProbability(false);
                    }
                  }}
                  onRefreshManifest={() => {
                    predictions.reload();
                  }}
                />
              )}
              {panel === 'human' && (
                <div className="pending-feature">
                  <UserRoundCheck size={46} strokeWidth={1} />
                  <p>{r('annotationHelp')}</p>
                  <Link className="button" href="/annotations">
                    {r('openEditor')}
                    <ArrowUpRight size={15} />
                  </Link>
                </div>
              )}
              {panel === 'replay' && <Replay id={id} />}
              {panel === 'challenge' && (
                <div className="challenge-controls">
                  <p className="small muted">{t('challengeWait')}</p>
                  <label>
                    {t('noise')}
                    <input
                      type="range"
                      min="0"
                      max="30"
                      value={noise}
                      onChange={(e) => setNoise(+e.target.value)}
                    />
                    <span>{noise}</span>
                  </label>
                  <label>
                    {t('intensity')}
                    <input
                      type="range"
                      min="0.5"
                      max="1.5"
                      step="0.05"
                      value={gain}
                      onChange={(e) => setGain(+e.target.value)}
                    />
                    <span>{gain.toFixed(2)}</span>
                  </label>
                  <label>
                    {t('seed')}
                    <input
                      type="number"
                      min="0"
                      max="4294967295"
                      value={seed}
                      onChange={(e) => setSeed(Math.max(0, Math.min(4294967295, +e.target.value)))}
                    />
                  </label>
                  <button
                    disabled={!m.study.is_demo || !activeSeq}
                    className="button"
                    onClick={() => {
                      if (viewer.current?.perturb(noise, gain, seed)) {
                        setPreview({
                          noise_sigma: noise,
                          intensity_gain: gain,
                          seed,
                          sequence: activeSeq,
                          algorithm: 'lcg32-boxmuller-v1',
                          scope: 'client preview only; not inference',
                        });
                      }
                    }}
                  >
                    {t('apply')}
                    <FlaskConical size={15} />
                  </button>
                  <p className="small amber-text">{t('previewOnly')}</p>
                </div>
              )}
              {panel === 'preprocessing' && (
                <PreprocessingPanel
                  manifest={m}
                  onPreviewVolume={(url, label) => {
                    setPreview({ url, label, sequence: activeSeq });
                  }}
                />
              )}
            </aside>
          </>
        )}
      </div>
      <div className="research-cards">
        {panels
          .filter((p) => p[0] !== 'replay')
          .map(([key, Icon, title], i) => (
            <button
              onClick={() => {
                setPanel(key);
                switchMode('mri');
              }}
              className={`research-card ${panel === key ? 'active' : ''}`}
              key={key}
            >
              <div className="row">
                <span className={`panel-icon ${key}`}>
                  <Icon size={21} />
                </span>
                <span className="research-card-number">0{i + 1}</span>
                <ArrowUpRight size={15} />
              </div>
              <h3>
                {mode === 'simple' ? localize(getFeature(panelFeatures[key]).title, locale) : title}
              </h3>
              <p>{localize(getFeature(panelFeatures[key]).purpose, locale)}</p>
              <span className="card-status">
                <span className={key === 'dna' && m.mask ? 'live-dot' : 'neutral-dot'} />
                {key === 'dna'
                  ? (m.mask?.source ?? t('unavailable'))
                  : key === 'challenge'
                    ? t('preview')
                    : key === 'trust'
                      ? m.trustmap.available
                        ? r('ready')
                        : r('missingInputs')
                      : locale === 'ar'
                        ? 'افتح الأداة'
                        : 'Open tool'}
              </span>
            </button>
          ))}
      </div>
      {viewerMode === 'mri' && (
        <>
          <div className="pipeline-bar">
            <div className="row">
              <span className="pipeline-icon">
                <Play size={17} />
              </span>
              <div>
                <strong>{selectedModel?.adapter === 'mock' ? t('run') : r('runSelected')}</strong>
                <p>
                  {selectedModel?.adapter === 'fixture'
                    ? r('fixture')
                    : selectedModel?.adapter === 'mock'
                      ? t('dryrun')
                      : r('modelOutput')}
                </p>
              </div>
            </div>
            <div className="row">
              {activeJob && (
                <Badge tone={activeJob.status === 'failed' ? 'amber' : 'teal'}>
                  {activeJob.status}
                </Badge>
              )}
              <button
                className="button primary"
                disabled={
                  !activeSeq ||
                  !selectedModel ||
                  !inputs.data?.model_ready ||
                  !canRun ||
                  jobBusy ||
                  (!!activeJob && !['completed', 'failed'].includes(activeJob.status))
                }
                onClick={() => void run()}
              >
                {jobBusy ? <LoaderCircle className="spin" size={16} /> : <Play size={15} />}{' '}
                {selectedModel?.adapter === 'mock' ? t('run') : r('runSelected')}
              </button>
              <button
                className="icon-button"
                aria-label={t('replay')}
                title={t('replay')}
                onClick={() => setPanel('replay')}
              >
                <History size={20} />
              </button>
            </div>
          </div>
          {activeJob?.status_message && (
            <p className="small muted" role="status">
              {activeJob.status_message}
            </p>
          )}
          {jobError && (
            <div className="inline-error" role="alert">
              {jobError}
            </div>
          )}
          <details className="panel job-history">
            <summary>
              {r('jobHistory')} ({jobs.data?.length ?? 0})
            </summary>
            {jobs.data?.map((entry) => (
              <div className="job-row" key={entry.job_id}>
                <div>
                  <strong>
                    {entry.model_name} · {entry.model_version}
                  </strong>
                  <p className="muted small">
                    {entry.status} · {entry.attempts} attempt(s)
                  </p>
                  {entry.status_message && <p className="small">{entry.status_message}</p>}
                </div>
                {entry.prediction_id && (
                  <button
                    className="button"
                    onClick={() => {
                      setPredictionId(entry.prediction_id!);
                      setPreview(null);
                    }}
                  >
                    {r('viewResult')}
                  </button>
                )}
                {entry.status === 'failed' && canRun && (
                  <button
                    className="button"
                    onClick={async () => {
                      try {
                        setJob(
                          await api<Job>(`/inference-jobs/${entry.job_id}/retry`, {
                            method: 'POST',
                            headers: { 'Idempotency-Key': crypto.randomUUID() },
                          }),
                        );
                        jobs.reload();
                      } catch (error) {
                        setJobError((error as Error).message);
                      }
                    }}
                  >
                    {r('retryJob')}
                  </button>
                )}
              </div>
            ))}
          </details>
          <div className="small muted workspace-help">{t('help')}</div>
        </>
      )}
    </div>
  );
}

function AnatomyInvitation({
  synthetic,
  onExplore,
}: {
  synthetic: boolean;
  onExplore: () => void;
}) {
  const a = useAnatomyText();
  return (
    <div className="anatomy-invitation">
      <Info size={20} />
      <div>
        <strong>{a('invitation')}</strong>
        <p>{synthetic ? a('testExplanation') : a('sliceExplanation')}</p>
      </div>
      <button className="button" onClick={onExplore}>
        {a('open')}
        <ArrowUpRight size={16} />
      </button>
    </div>
  );
}
