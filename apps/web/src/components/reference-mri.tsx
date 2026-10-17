'use client';

import { useEffect, useRef, useState } from 'react';
import type { Niivue } from '@niivue/niivue';
import {
  AlertCircle,
  ExternalLink,
  Info,
  LoaderCircle,
  RotateCcw,
  ScanLine,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { useLocale } from '@/lib/i18n';
import { useAnatomyText } from '@/lib/anatomy-text';
import { Badge } from './ui';

type Reference = {
  id: string;
  volume_url: string;
  sha256: string;
  bytes: number;
  shape: number[];
  spacing_mm: number[];
  window: [number, number];
  source_url: string;
  source_archive_sha256: string;
  registered_to_study: false;
  used_for_measurements: false;
};
type Mode = 'whole' | 'cutaway' | 'axial' | 'coronal' | 'sagittal' | 'multi';
type Axis = 'axial' | 'coronal' | 'sagittal';
const cutPlanes = { axial: [0, 90], coronal: [0, 0], sagittal: [90, 0] } as const;

export default function ReferenceMri() {
  const a = useAnatomyText();
  const { t, locale } = useLocale();
  const canvas = useRef<HTMLCanvasElement>(null);
  const instance = useRef<Niivue | null>(null);
  const [reference, setReference] = useState<Reference | null>(null);
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [attempt, setAttempt] = useState(0);
  const [mode, setMode] = useState<Mode>('whole');
  const [axis, setAxis] = useState<Axis>('coronal');
  const [depth, setDepth] = useState(0);
  const [zoom, setZoom] = useState(1.15);
  const [position, setPosition] = useState(50);
  const [location, setLocation] = useState<number[]>([0, 0, 0]);
  const ready = status === 'ready';
  const render = mode === 'whole' || mode === 'cutaway';

  useEffect(() => {
    const abort = new AbortController();
    let disposed = false;
    let pending = true;
    let nv: Niivue | undefined;
    const release = () => {
      nv?.cleanup();
      nv?.gl?.getExtension('WEBGL_lose_context')?.loseContext();
    };
    async function load() {
      setStatus('loading');
      try {
        const [module, response] = await Promise.all([
          import('@niivue/niivue'),
          fetch('/anatomy/mni-reference.json', { signal: abort.signal }),
        ]);
        if (!response.ok) throw new Error('MRI reference metadata unavailable');
        const asset: Reference = await response.json();
        if (
          asset.id !== 'mni-icbm152-2009c-sym' ||
          asset.registered_to_study !== false ||
          asset.used_for_measurements !== false ||
          !/^\/anatomy\/mni-t1-brain-[a-f0-9]{12}\.nii\.gz$/.test(asset.volume_url)
        ) {
          throw new Error('Unexpected MRI reference');
        }
        const volumeResponse = await fetch(asset.volume_url, { signal: abort.signal });
        if (!volumeResponse.ok) throw new Error('MRI reference unavailable');
        const bytes = await volumeResponse.arrayBuffer();
        const sha = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), (v) =>
          v.toString(16).padStart(2, '0'),
        ).join('');
        if (sha !== asset.sha256 || bytes.byteLength !== asset.bytes)
          throw new Error('MRI reference checksum mismatch');
        if (disposed || !canvas.current) return;
        setReference(asset);
        nv = new module.Niivue({
          backColor: [0.025, 0.04, 0.065, 1],
          show3Dcrosshair: false,
          crosshairColor: [0.2, 0.8, 0.73, 0.75],
          crosshairWidth: 0.5,
          isRadiologicalConvention: false,
          isOrientCube: true,
          textHeight: 0.025,
          dragAndDropEnabled: false,
          clipPlaneHotKey: '',
          cycleClipPlaneHotKey: '',
          clipPlaneColor: [1, 1, 1, 0],
        });
        await nv.attachToCanvas(canvas.current);
        if (disposed) return;
        const image = await module.NVImage.loadFromUrl({
          url: bytes,
          name: 'mni-reference.nii.gz',
          colormap: 'gray',
          cal_min: asset.window[0],
          cal_max: asset.window[1],
        });
        if (disposed) return;
        nv.addVolume(image);
        nv.setSliceType(module.SLICE_TYPE.RENDER);
        nv.setRenderAzimuthElevation(235, 20);
        nv.setScale(1.15);
        await nv.setVolumeRenderIllumination(0.65);
        if (disposed) return;
        nv.onZoom3DChange = (value) => {
          if (disposed) return;
          const bounded = Math.min(4, Math.max(0.5, value));
          if (value !== bounded) nv?.setScale(bounded);
          setZoom(bounded);
        };
        nv.onLocationChange = (data) => {
          const point = (data as { mm?: ArrayLike<number> })?.mm;
          if (!disposed && point && point.length >= 3 && Number.isFinite(point[0])) {
            setLocation(Array.from(point).slice(0, 3));
            if (nv && nv.opts.sliceType < 4) {
              const index = nv.opts.sliceType === 2 ? 0 : nv.opts.sliceType === 1 ? 1 : 2;
              setPosition(Math.round(nv.scene.crosshairPos[index] * 100));
            }
          }
        };
        setLocation(Array.from(nv.frac2mm([0.5, 0.5, 0.5])).slice(0, 3));
        instance.current = nv;
        setStatus('ready');
      } catch {
        if (!disposed) setStatus('error');
      } finally {
        pending = false;
        if (disposed) release();
      }
    }
    void load();
    return () => {
      disposed = true;
      abort.abort();
      instance.current = null;
      if (!pending) release();
    };
  }, [attempt]);

  useEffect(() => {
    const nv = instance.current;
    if (!nv || !ready) return;
    nv.setSliceType({ whole: 4, cutaway: 4, axial: 0, coronal: 1, sagittal: 2, multi: 3 }[mode]);
    nv.setClipPlane(mode === 'cutaway' ? [depth / 100, ...cutPlanes[axis]] : [2, 0, 0]);
    if (render) nv.setScale(zoom);
    else nv.setPan2Dxyzmm([0, 0, 0, zoom]);
    nv.drawScene();
  }, [mode, axis, depth, zoom, ready, render]);

  function changePosition(value: number) {
    setPosition(value);
    const nv = instance.current;
    if (!nv) return;
    const index = mode === 'sagittal' ? 0 : mode === 'coronal' ? 1 : 2;
    nv.scene.crosshairPos[index] = value / 100;
    setLocation(Array.from(nv.frac2mm(nv.scene.crosshairPos)).slice(0, 3));
    nv.drawScene();
  }
  function changeMode(value: Mode) {
    setMode(value);
    const nv = instance.current;
    if (!nv) return;
    const index = value === 'sagittal' ? 0 : value === 'coronal' ? 1 : 2;
    setPosition(Math.round(nv.scene.crosshairPos[index] * 100));
  }
  function reset() {
    setZoom(1.15);
    setDepth(0);
    setPosition(50);
    const nv = instance.current;
    if (!nv) return;
    nv.scene.crosshairPos = [0.5, 0.5, 0.5];
    setLocation(Array.from(nv.frac2mm(nv.scene.crosshairPos)).slice(0, 3));
    nv.setRenderAzimuthElevation(235, 20);
    nv.setScale(1.15);
    nv.setPan2Dxyzmm([0, 0, 0, 1.15]);
    nv.drawScene();
  }
  return (
    <div className="workspace-grid reference-mri-grid">
      <section className="panel viewer-panel">
        <div className="viewer-header">
          <div className="row">
            <ScanLine size={20} />
            <h2>{a('inside')}</h2>
          </div>
          <Badge tone="teal">T1w / 1 mm</Badge>
        </div>
        <div className="anatomy-boundary">
          <Info size={16} />
          <span>{a('description')}</span>
        </div>
        <div className="view-tabs reference-tabs" role="group" aria-label={a('inside')}>
          {(['whole', 'cutaway', 'axial', 'sagittal', 'coronal', 'multi'] as const).map((key) => (
            <button
              key={key}
              disabled={!ready}
              aria-pressed={mode === key}
              onClick={() => changeMode(key)}
            >
              {key === 'whole' ? a('volume') : key === 'cutaway' ? a('cutaway') : t(key)}
            </button>
          ))}
        </div>
        <div
          className="anatomy-canvas-wrap reference-mri-canvas"
          data-testid="reference-mri-viewer"
          dir="ltr"
          data-ready={ready}
          data-mode={mode}
          data-depth={depth}
          data-zoom={zoom}
          aria-busy={status === 'loading'}
        >
          <canvas key={attempt} ref={canvas} tabIndex={0} aria-label={a('inside')} />
          {status === 'loading' && (
            <div className="viewer-state" role="status">
              <LoaderCircle className="spin" />
              {t('loading')}
            </div>
          )}
          {status === 'error' && (
            <div className="viewer-state" role="alert">
              <AlertCircle />
              <p>{t('anatomyError')}</p>
              <button className="button" onClick={() => setAttempt((v) => v + 1)}>
                {t('retry')}
              </button>
            </div>
          )}
          {ready && (
            <div className="anatomy-scene-label" dir={locale === 'ar' ? 'rtl' : 'ltr'}>
              {a('referenceOnly')}
            </div>
          )}
        </div>
        <div className="reference-controls">
          {mode === 'cutaway' && (
            <>
              <label>
                {a('cutAxis')}
                <select
                  aria-label={a('cutAxis')}
                  value={axis}
                  disabled={!ready}
                  onChange={(e) => setAxis(e.target.value as Axis)}
                >
                  {(['axial', 'coronal', 'sagittal'] as const).map((key) => (
                    <option key={key} value={key}>
                      {t(key)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="range-label">
                {a('depth')}
                <input
                  aria-label={a('depth')}
                  type="range"
                  min="-80"
                  max="80"
                  step="1"
                  value={depth}
                  disabled={!ready}
                  onChange={(e) => setDepth(+e.target.value)}
                />
                <output dir="ltr">{depth}%</output>
              </label>
            </>
          )}
          {!render && (
            <label className="range-label">
              {a('position')}
              <input
                type="range"
                min="0"
                max="100"
                value={position}
                disabled={!ready}
                aria-label={a('position')}
                onChange={(e) => changePosition(+e.target.value)}
              />
              <output>{position}%</output>
            </label>
          )}
          <label className="range-label">
            {a('zoom')}
            <input
              aria-label={a('zoom')}
              type="range"
              min="0.5"
              max="4"
              step="0.05"
              value={zoom}
              disabled={!ready}
              onChange={(e) => setZoom(+e.target.value)}
            />
            <output>{Math.round(zoom * 100)}%</output>
          </label>
          <div className="row gap-small">
            <button
              className="icon-button"
              aria-label={t('zoomin')}
              disabled={!ready}
              onClick={() => setZoom(Math.min(4, zoom * 1.15))}
            >
              <ZoomIn size={18} />
            </button>
            <button
              className="icon-button"
              aria-label={t('zoomout')}
              disabled={!ready}
              onClick={() => setZoom(Math.max(0.5, zoom / 1.15))}
            >
              <ZoomOut size={18} />
            </button>
            <button
              className="icon-button"
              aria-label={t('reset')}
              disabled={!ready}
              onClick={reset}
            >
              <RotateCcw size={18} />
            </button>
          </div>
        </div>
        <p className="reference-interaction">{render ? a('interaction') : a('sliceHelp')}</p>
      </section>
      <aside className="panel reference-notes">
        <Badge tone="teal">{a('template')}</Badge>
        <h2>ICBM152</h2>
        <p className="small muted">{a('identity')}</p>
        <p>{a('description')}</p>
        <p>{a('separate')}</p>
        <div className="reference-inspect">
          <h3>{a('provenance')}</h3>
          <p>{a('processing')}</p>
          {reference && (
            <>
              <code dir="ltr">
                {reference.shape.join(' × ')}
                <br />
                {reference.spacing_mm.join(' × ')} mm
              </code>
              <details className="provenance">
                <summary>SHA-256</summary>
                <p className="hash" dir="ltr">
                  {reference.sha256}
                </p>
              </details>
            </>
          )}
          <a
            className="text-link"
            href="https://www.mcgill.ca/bic/software/tools-data-analysis/anatomical-mri/atlases/icbm152-non-linear-2009"
            target="_blank"
            rel="noreferrer"
          >
            McGill / MNI <ExternalLink size={12} />
          </a>
          <a className="text-link" href="/anatomy/MNI-COPYING.txt" target="_blank" rel="noreferrer">
            {a('licence')} <ExternalLink size={12} />
          </a>
        </div>
        <p className="small muted">{a('sliceExplanation')}</p>
        {!render && <code dir="ltr">MNI mm: [{location.map((n) => n.toFixed(1)).join(', ')}]</code>}
      </aside>
    </div>
  );
}
