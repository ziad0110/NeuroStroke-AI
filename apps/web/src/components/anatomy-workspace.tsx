'use client';

import { useEffect, useRef, useState } from 'react';
import type { Niivue } from '@niivue/niivue';
import {
  BrainCircuit,
  ScanLine,
  ZoomIn,
  ZoomOut,
  RotateCcw,
  ArrowLeft,
  ArrowRight,
  Info,
  LoaderCircle,
  AlertCircle,
  ExternalLink,
} from 'lucide-react';
import { useLocale } from '@/lib/i18n';
import { Badge } from './ui';
import Link from 'next/link';
import { useAnatomyText } from '@/lib/anatomy-text';

type Reference = {
  id: string;
  name: string;
  mesh_url: string;
  sha256: string;
  licence: string;
  licence_url: string;
  source_url: string;
  source_revision: string;
  attribution: string;
  triangles: number;
  registered_to_study: false;
  used_for_measurements: false;
};
const surfaceColours = {
  porcelain: [161, 197, 224, 255],
  neutral: [205, 208, 211, 255],
  teal: [88, 193, 184, 255],
} as const;
const views = { obliqueView: [235, 20], sideView: [270, 12], topView: [270, 90] } as const;

export default function AnatomyWorkspace({ onStudy }: { onStudy: () => void }) {
  const { t } = useLocale();
  const a = useAnatomyText();
  const canvas = useRef<HTMLCanvasElement>(null);
  const nvRef = useRef<Niivue | null>(null);
  const [reference, setReference] = useState<Reference | null>(null);
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [attempt, setAttempt] = useState(0);
  const [opacity, setOpacity] = useState(1);
  const [colour, setColour] = useState<keyof typeof surfaceColours>('porcelain');
  const [lighting, setLighting] = useState('Phong');
  const [camera, setCamera] = useState<keyof typeof views | null>('obliqueView');
  const [zoom, setZoom] = useState(1.05);

  function reset() {
    const nv = nvRef.current;
    if (!nv) return;
    nv.setRenderAzimuthElevation(...views.obliqueView);
    nv.setScale(1.05);
    setCamera('obliqueView');
    nv.drawScene();
  }
  function rotate(delta: number) {
    const nv = nvRef.current;
    if (!nv) return;
    nv.setRenderAzimuthElevation(nv.scene.renderAzimuth + delta, nv.scene.renderElevation);
    setCamera(null);
    nv.drawScene();
  }
  function scale(factor: number) {
    const nv = nvRef.current;
    if (!nv) return;
    nv.setScale(Math.max(0.5, Math.min(3, nv.scene.volScaleMultiplier * factor)));
  }

  useEffect(() => {
    let disposed = false;
    let inFlight = true;
    let nv: Niivue | undefined;
    const abort = new AbortController();
    function release() {
      if (!nv) return;
      nv.cleanup();
      nv.gl?.getExtension('WEBGL_lose_context')?.loseContext();
    }
    async function load() {
      setStatus('loading');
      try {
        const [module, response] = await Promise.all([
          import('@niivue/niivue'),
          fetch('/anatomy/reference.json', { signal: abort.signal }),
        ]);
        if (!response.ok) throw new Error('Reference metadata unavailable');
        const asset: Reference = await response.json();
        if (
          asset.registered_to_study !== false ||
          asset.used_for_measurements !== false ||
          !/^\/anatomy\/brain-surface-[a-f0-9]{12}\.ply$/.test(asset.mesh_url)
        ) {
          throw new Error('Invalid anatomical reference');
        }
        if (disposed || !canvas.current) return;
        setReference(asset);
        nv = new module.Niivue({
          backColor: [0.025, 0.04, 0.065, 1],
          show3Dcrosshair: false,
          crosshairWidth: 0,
          isOrientCube: false,
          isOrientationTextVisible: false,
          dragAndDropEnabled: false,
        });
        await nv.attachToCanvas(canvas.current);
        if (disposed) return;
        await nv.loadMeshes([
          {
            url: asset.mesh_url,
            name: 'anatomical-reference.ply',
            rgba255: [...surfaceColours.porcelain],
          },
        ]);
        if (disposed) return;
        if (!nv.meshes.length) throw new Error('Reference geometry unavailable');
        nv.setSliceType(module.SLICE_TYPE.RENDER);
        nv.setRenderAzimuthElevation(...views.obliqueView);
        nv.setScale(1.05);
        nv.onZoom3DChange = (value) => {
          if (!disposed) setZoom(value);
        };
        nvRef.current = nv;
        setStatus('ready');
      } catch {
        if (!disposed) setStatus('error');
      } finally {
        inFlight = false;
        if (disposed) release();
      }
    }
    void load();
    return () => {
      disposed = true;
      abort.abort();
      nvRef.current = null;
      if (inFlight) nv?.cleanup();
      else release();
    };
  }, [attempt]);

  useEffect(() => {
    const nv = nvRef.current;
    const mesh = nv?.meshes[0];
    if (!nv || !mesh || status !== 'ready') return;
    mesh.setProperty('opacity', opacity, nv.gl);
    mesh.setProperty('rgba255', new Uint8Array(surfaceColours[colour]), nv.gl);
    nv.updateGLVolume();
    nv.setMeshShader(mesh.id, lighting);
    nv.drawScene();
  }, [opacity, colour, lighting, status]);

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if (
        /INPUT|SELECT|TEXTAREA/.test((event.target as HTMLElement).tagName) ||
        event.ctrlKey ||
        event.metaKey ||
        event.altKey
      )
        return;
      const nv = nvRef.current;
      if (!nv) return;
      if (event.key.toLowerCase() === 'r') {
        nv.setRenderAzimuthElevation(...views.obliqueView);
        nv.setScale(1.05);
        setCamera('obliqueView');
      } else if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
        event.preventDefault();
        nv.setRenderAzimuthElevation(
          nv.scene.renderAzimuth + (event.key === 'ArrowLeft' ? -15 : 15),
          nv.scene.renderElevation,
        );
        setCamera(null);
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, []);

  const ready = status === 'ready';
  return (
    <>
      <section className="panel viewer-panel anatomy-panel">
        <div className="viewer-header">
          <div className="row">
            <BrainCircuit size={20} />
            <h2>{t('anatomyTitle')}</h2>
          </div>
          <Badge tone="teal">Z-Anatomy</Badge>
        </div>
        <div className="anatomy-boundary">
          <Info size={16} />
          <span>{t('anatomyBoundary')}</span>
        </div>
        <div className="anatomy-view-presets" role="group" aria-label={t('anatomy')}>
          {(Object.keys(views) as (keyof typeof views)[]).map((key) => (
            <button
              key={key}
              aria-pressed={camera === key}
              disabled={!ready}
              onClick={() => {
                const [azimuth, elevation] = views[key];
                nvRef.current?.setRenderAzimuthElevation(azimuth, elevation);
                setCamera(key);
              }}
            >
              {t(key)}
            </button>
          ))}
        </div>
        <div
          className="anatomy-canvas-wrap"
          dir="ltr"
          data-testid="anatomy-viewer"
          data-ready={ready}
          aria-busy={status === 'loading'}
          data-opacity={opacity}
          data-lighting={lighting}
        >
          <canvas key={attempt} ref={canvas} aria-label={t('anatomyTitle')} tabIndex={0} />
          {status === 'loading' && (
            <div className="viewer-state" role="status">
              <LoaderCircle className="spin" />
              {t('anatomyLoading')}
            </div>
          )}
          {status === 'error' && (
            <div className="viewer-state" role="alert">
              <AlertCircle />
              <span>{t('anatomyError')}</span>
              <button className="button" onClick={() => setAttempt((v) => v + 1)}>
                {t('retry')}
              </button>
            </div>
          )}
          {ready && (
            <div className="anatomy-scene-label">
              <span className="live-dot" />
              {t('generalReference')}
            </div>
          )}
        </div>
        <div className="viewer-tools anatomy-tools">
          <div className="row gap-small">
            <button
              className="icon-button"
              title={t('zoomin')}
              aria-label={t('zoomin')}
              disabled={!ready}
              onClick={() => scale(1.15)}
            >
              <ZoomIn size={18} />
            </button>
            <button
              className="icon-button"
              title={t('zoomout')}
              aria-label={t('zoomout')}
              disabled={!ready}
              onClick={() => scale(1 / 1.15)}
            >
              <ZoomOut size={18} />
            </button>
            <button
              className="icon-button"
              title={t('reset')}
              aria-label={t('reset')}
              disabled={!ready}
              onClick={reset}
            >
              <RotateCcw size={17} />
            </button>
            <span className="tool-divider" />
            <button
              className="icon-button"
              title={t('rotateLeft')}
              aria-label={t('rotateLeft')}
              disabled={!ready}
              onClick={() => rotate(-15)}
            >
              <ArrowLeft size={18} />
            </button>
            <button
              className="icon-button"
              title={t('rotateRight')}
              aria-label={t('rotateRight')}
              disabled={!ready}
              onClick={() => rotate(15)}
            >
              <ArrowRight size={18} />
            </button>
          </div>
          <output className="anatomy-zoom" aria-label={t('zoomin')}>
            {Math.round(zoom * 100)}%
          </output>
          <span className="small muted">{t('anatomyHelp')}</span>
        </div>
        <div className="anatomy-display-controls">
          <label className="range-label">
            {t('surfaceOpacity')}
            <input
              aria-label={t('surfaceOpacity')}
              type="range"
              min="0.15"
              max="1"
              step="0.05"
              value={opacity}
              disabled={!ready}
              onChange={(e) => setOpacity(+e.target.value)}
            />
            <span>{Math.round(opacity * 100)}%</span>
          </label>
          <label>
            {t('surfaceColor')}
            <select
              aria-label={t('surfaceColor')}
              value={colour}
              disabled={!ready}
              onChange={(e) => setColour(e.target.value as keyof typeof surfaceColours)}
            >
              {(Object.keys(surfaceColours) as (keyof typeof surfaceColours)[]).map((key) => (
                <option key={key} value={key}>
                  {t(key)}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t('illumination')}
            <select
              aria-label={t('illumination')}
              value={lighting}
              disabled={!ready}
              onChange={(e) => setLighting(e.target.value)}
            >
              <option value="Phong">{t('matte')}</option>
              <option value="Matcap">{t('polished')}</option>
            </select>
          </label>
        </div>
        <div className="anatomy-attribution">
          Z-Anatomy · BodyParts3D / DBCLS · Brain Project / Itay Inbar{' '}
          <a href="/anatomy/ATTRIBUTION.md" target="_blank" rel="noreferrer">
            CC BY-SA 4.0 <ExternalLink size={10} />
          </a>
        </div>
      </section>
      <aside className="panel anatomy-evidence" data-testid="anatomy-evidence">
        <div className="panel-title">
          <h2>{t('referenceDetails')}</h2>
          <BrainCircuit size={17} />
        </div>
        <div className="anatomy-reference-card">
          <span className="anatomy-reference-icon">
            <BrainCircuit size={45} strokeWidth={1} />
          </span>
          <Badge tone="teal">{t('generalReference')}</Badge>
          <h2>Z-Anatomy</h2>
          <p>{t('anatomyPurpose')}</p>
          <div className="anatomy-parts">
            {(['cortex', 'cerebellum', 'brainstem'] as const).map((key) => (
              <span key={key}>
                <span className="live-dot" />
                {t(key)}
              </span>
            ))}
          </div>
          <p className="anatomy-measurement-note">
            <Info size={16} />
            {t('referenceMeasured')}
          </p>
          <button className="button" onClick={onStudy}>
            <ScanLine size={16} />
            {t('backToMri')}
          </button>
          <Link className="button primary" href="/anatomy">
            {a('inside')}
          </Link>
        </div>
        <div className="anatomy-source">
          <h3>{t('referenceSource')}</h3>
          <p>{reference?.attribution ?? 'Z-Anatomy / BodyParts3D / DBCLS'}</p>
          <a
            className="text-link"
            href={reference?.source_url ?? 'https://github.com/itayinbarr/brainproject'}
            target="_blank"
            rel="noreferrer"
          >
            Brain Project <ExternalLink size={12} />
          </a>
          <div className="anatomy-licence">
            <span>{t('licence')}</span>
            <a href="/anatomy/LICENSE-CC-BY-SA-4.0.txt" target="_blank" rel="noreferrer">
              CC BY-SA 4.0 <ExternalLink size={11} />
            </a>
          </div>
          <p className="small muted">{t('anatomyQuality')}</p>
          {reference && (
            <details className="provenance">
              <summary>{t('source')}</summary>
              <p className="hash" dir="ltr">
                SHA-256: {reference.sha256}
                <br />
                Source revision: {reference.source_revision}
              </p>
            </details>
          )}
        </div>
      </aside>
    </>
  );
}
