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
  Info,
  LockKeyhole,
} from 'lucide-react';
import {
  api,
  downloadEvidence,
  type Manifest,
  type Job,
  type Model,
  type Timeline,
} from '@/lib/api';
import { useResource } from '@/lib/use-resource';
import { useLocale } from '@/lib/i18n';
import { Loading, ErrorState, Badge } from './ui';
import type { ViewerHandle, View } from './mri-viewer';
const MriViewer = dynamic(() => import('./mri-viewer'), { ssr: false, loading: () => <Loading /> });
const AnatomyWorkspace = dynamic(() => import('./anatomy-workspace'), {
  ssr: false,
  loading: () => <Loading />,
});
type Panel = 'dna' | 'trust' | 'challenge' | 'human' | 'replay';
function Workflow({ loaded }: { loaded: boolean }) {
  const { t } = useLocale();
  return (
    <div className="workflow">
      {(['load', 'preprocessing', 'prediction', 'exploration', 'review', 'report'] as const).map(
        (key, i) => (
          <div
            className={`workflow-step ${i === 0 && loaded ? 'done' : ''} ${i === 3 && loaded ? 'current' : ''}`}
            key={key}
          >
            <span className="step-number">{i === 0 && loaded ? <Check size={15} /> : i + 1}</span>
            <div>
              <strong>{t(key)}</strong>
              <small>
                {i === 0 && loaded
                  ? 'NIfTI / QC'
                  : i === 3 && loaded
                    ? 'StrokeLens'
                    : i === 1 || i === 2
                      ? t('locked')
                      : t('pending')}
              </small>
            </div>
            {i < 5 && <ChevronRight className="step-arrow" size={16} />}
          </div>
        ),
      )}
    </div>
  );
}
function DNA({ m }: { m: Manifest }) {
  const { t } = useLocale();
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
        {t('measured')}
      </div>
      <div className="dna-volume">
        <span>{t('volume')}</span>
        <strong>
          {data.volume_ml.toFixed(2)}
          <small>mL</small>
        </strong>
      </div>
      <div className="dna-stats">
        <div>
          <span>{t('components')}</span>
          <strong>{data.components}</strong>
        </div>
        <div>
          <span>{t('voxels')}</span>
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
}: {
  id: string;
  initialView?: View;
}) {
  const { t } = useLocale();
  const resource = useResource<Manifest>(`/studies/${id}/viewer-manifest`);
  const models = useResource<Model[]>('/models');
  const selectedModel = models.data?.find(
    (model) => model.project_id === resource.data?.study.project_id && model.adapter === 'mock',
  );
  const viewer = useRef<ViewerHandle>(null);
  const [sequence, setSequence] = useState('DWI');
  const [view, setView] = useState<View>(initialView);
  const [viewerMode, setViewerMode] = useState<'mri' | 'anatomy'>(
    initialView === 'render' ? 'anatomy' : 'mri',
  );
  const [mask, setMask] = useState(true);
  const [opacity, setOpacity] = useState(0.65);
  const [color, setColor] = useState('warm');
  const [compare, setCompare] = useState(false);
  const [split, setSplit] = useState(50);
  const [panel, setPanel] = useState<Panel>('dna');
  const [job, setJob] = useState<Job | null>(null);
  const [jobBusy, setJobBusy] = useState(false);
  const [jobError, setJobError] = useState('');
  const [noise, setNoise] = useState(8);
  const [gain, setGain] = useState(1);
  const [seed, setSeed] = useState(42);
  const [preview, setPreview] = useState<Record<string, unknown> | null>(null);
  function switchMode(mode: 'mri' | 'anatomy') {
    setPreview(null);
    setViewerMode(mode);
  }
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (viewerMode !== 'mri') return;
      if (
        /INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement).tagName) ||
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
    if (!job || ['completed', 'failed'].includes(job.status)) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      api<Job>(`/inference-jobs/${job.job_id}`)
        .then((j) => {
          if (!cancelled) setJob(j);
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
  }, [job]);
  async function run() {
    if (!selectedModel) return;
    setJobBusy(true);
    setJobError('');
    try {
      setJob(
        await api<Job>('/inference-jobs', {
          method: 'POST',
          body: JSON.stringify({ study_id: id, model_version_id: selectedModel.id }),
        }),
      );
    } catch (e) {
      setJobError((e as Error).message);
    } finally {
      setJobBusy(false);
    }
  }
  if (resource.loading) return <Loading />;
  if (resource.error) return <ErrorState error={resource.error} retry={resource.reload} />;
  const m = resource.data!;
  const activeSeq = m.volumes.some((v) => v.sequence === sequence)
    ? sequence
    : m.volumes[0]?.sequence;
  const panels = [
    ['dna', Fingerprint, t('dna')],
    ['trust', Shield, t('trust')],
    ['challenge', FlaskConical, t('challenge')],
    ['human', UserRoundCheck, t('human')],
    ['replay', History, t('replay')],
  ] as const;
  return (
    <div className="workspace">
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
      <Workflow loaded={!!m.volumes.length} />
      {m.warnings.map((w) => (
        <div className="inline-error" key={w}>
          {w}
        </div>
      ))}
      <div className="workspace-view-switch" role="group" aria-label={t('workspace')}>
        <button aria-pressed={viewerMode === 'mri'} onClick={() => switchMode('mri')}>
          <ScanLine size={17} />
          {t('mriMode')}
        </button>
        <button aria-pressed={viewerMode === 'anatomy'} onClick={() => switchMode('anatomy')}>
          <Layers3 size={17} />
          {t('anatomy')}
        </button>
        <span>
          {viewerMode === 'anatomy'
            ? t('generalReference')
            : m.study.is_demo
              ? t('demo')
              : t('research')}
        </span>
      </div>
      <div className="workspace-grid">
        {viewerMode === 'anatomy' ? (
          <AnatomyWorkspace onStudy={() => switchMode('mri')} />
        ) : (
          <>
            <section className="panel viewer-panel">
              <div className="viewer-header">
                <div className="row">
                  <ScanLine size={19} />
                  <h2>StrokeLens</h2>
                  <span className="viewer-live">NIfTI / WebGL2</span>
                </div>
                <Link href={`/studies/${id}`} className="text-link small">
                  {t('details')}
                  <ArrowUpRight size={13} />
                </Link>
              </div>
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
                      opacity={opacity}
                      color={color}
                      compare={compare}
                      split={split}
                    />
                  ) : (
                    <div className="state no-volume">
                      <ScanLine size={46} />
                      <h2>{t('noImage')}</h2>
                      <p>{t('noImageDesc')}</p>
                      <Link href="/studies/new" className="button">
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
                {m.mask ? t('reference') : t('noMask')}
                {preview && <Badge tone="amber">{t('previewOnly')}</Badge>}
              </div>
            </section>
            <aside className="panel evidence-panel">
              <div className="panel-title">
                <h2>{t('evidence')}</h2>
                <Badge>
                  {String(panels.findIndex((p) => p[0] === panel) + 1).padStart(2, '0')} / 05
                </Badge>
              </div>
              <div className="evidence-tabs" role="tablist">
                {panels.map(([key, Icon, label]) => (
                  <button
                    role="tab"
                    aria-selected={panel === key}
                    aria-label={label}
                    title={label}
                    className={panel === key ? 'active' : ''}
                    key={key}
                    onClick={() => setPanel(key)}
                  >
                    <Icon size={20} />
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
                  <h2>{panels.find((p) => p[0] === panel)![2]}</h2>
                  <p>
                    {panel === 'dna'
                      ? t('dnaDesc')
                      : panel === 'replay'
                        ? t('replayDesc')
                        : t('research')}
                  </p>
                </div>
              </div>
              {panel === 'dna' && <DNA m={m} />}{' '}
              {panel === 'trust' && (
                <div className="pending-feature">
                  <Shield size={46} strokeWidth={1} />
                  <Badge>{t('unavailable')}</Badge>
                  <p>{t('trustReason')}</p>
                </div>
              )}
              {panel === 'human' && (
                <div className="pending-feature">
                  <UserRoundCheck size={46} strokeWidth={1} />
                  <p>{t('humanWait')}</p>
                  <button className="button" disabled>
                    <LockKeyhole size={15} />
                    {t('notImplemented')}
                  </button>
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
              <h3>{title}</h3>
              <p>
                {key === 'dna'
                  ? t('dnaDesc')
                  : key === 'trust'
                    ? t('unavailable')
                    : key === 'challenge'
                      ? t('challengeDesc')
                      : t('notImplemented')}
              </p>
              <span className="card-status">
                <span className={key === 'dna' ? 'live-dot' : 'neutral-dot'} />
                {key === 'dna'
                  ? t('reference')
                  : key === 'challenge'
                    ? t('preview')
                    : t('unavailable')}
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
                <strong>{t('run')}</strong>
                <p>{t('dryrun')}</p>
              </div>
            </div>
            <div className="row">
              {job && <Badge tone={job.status === 'failed' ? 'amber' : 'teal'}>{job.status}</Badge>}
              <button
                className="button primary"
                disabled={
                  !activeSeq ||
                  !selectedModel ||
                  jobBusy ||
                  (!!job && !['completed', 'failed'].includes(job.status))
                }
                onClick={() => void run()}
              >
                {jobBusy ? <LoaderCircle className="spin" size={16} /> : <Play size={15} />}{' '}
                {t('run')}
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
          {job?.status_message && (
            <p className="small muted" role="status">
              {job.status_message}
            </p>
          )}
          {jobError && (
            <div className="inline-error" role="alert">
              {jobError}
            </div>
          )}
          <div className="small muted workspace-help">{t('help')}</div>
        </>
      )}
    </div>
  );
}
