'use client';
import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react';
import type { Niivue } from '@niivue/niivue';
import { api, type Manifest } from '@/lib/api';
import { useLocale } from '@/lib/i18n';
import { useResearchText } from '@/lib/research-i18n';
import { useAnatomyText } from '@/lib/anatomy-text';
import { LoaderCircle, AlertCircle } from 'lucide-react';
export type View = 'axial' | 'sagittal' | 'coronal' | 'multi' | 'render';
export type ViewerHandle = {
  focus: (worldMm: number[]) => void;
  zoom: (factor: number) => void;
  reset: () => void;
  step: (delta: number) => void;
  perturb: (noise: number, gain: number, seed: number) => boolean;
};
type Props = {
  manifest: Manifest;
  sequence: string;
  view: View;
  mask: boolean;
  probability?: boolean;
  layer?: 'mask' | 'probability' | 'uncertainty';
  opacity: number;
  color: string;
  compare: boolean;
  split: number;
  onRetry: () => void;
};
export default forwardRef<ViewerHandle, Props>(function MriViewer(
  {
    manifest,
    sequence,
    view,
    mask,
    probability = false,
    layer,
    opacity,
    color,
    compare,
    split,
    onRetry,
  },
  ref,
) {
  const { t } = useLocale();
  const r = useResearchText();
  const a = useAnatomyText();
  const { locale } = useLocale();
  const canvas = useRef<HTMLCanvasElement>(null);
  const original = useRef<HTMLCanvasElement>(null);
  const instance = useRef<Niivue | null>(null);
  const originalInstance = useRef<Niivue | null>(null);
  const baseline = useRef<Float32Array | null>(null);
  const zoom = useRef(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [generation, setGeneration] = useState(0);
  const volume = manifest.volumes.find((v) => v.sequence === sequence);
  const volumeUrl = volume?.url;
  const maskUrl = manifest.aligned ? manifest.mask?.url : undefined;
  const lifecycle = `${volumeUrl}|${maskUrl}|${sequence}|${manifest.study.id}|${manifest.study.is_demo}|${manifest.prediction?.id}|${manifest.mask?.id}`;
  useImperativeHandle(
    ref,
    () => ({
      focus(worldMm) {
        const nv = instance.current;
        if (nv && worldMm.length === 3) {
          nv.scene.crosshairPos = nv.mm2frac([worldMm[0], worldMm[1], worldMm[2]]);
          nv.drawScene();
        }
      },
      zoom(factor) {
        zoom.current = Math.max(0.5, Math.min(4, zoom.current * factor));
        if (view === 'render') instance.current?.setScale(zoom.current);
        else instance.current?.setPan2Dxyzmm([0, 0, 0, zoom.current]);
      },
      reset() {
        zoom.current = 1;
        instance.current?.setScale(1);
        instance.current?.setPan2Dxyzmm([0, 0, 0, 1]);
        if (instance.current) {
          instance.current.scene.crosshairPos = [0.5, 0.5, 0.5];
          instance.current.drawScene();
        }
      },
      step(delta) {
        const vector =
          view === 'sagittal' ? [delta, 0, 0] : view === 'coronal' ? [0, delta, 0] : [0, 0, delta];
        instance.current?.moveCrosshairInVox(vector[0], vector[1], vector[2]);
      },
      perturb(noise, gain, seed) {
        const nv = instance.current;
        const base = baseline.current;
        if (!nv || !base) return false;
        let s = seed >>> 0;
        const random = () => {
          s = (Math.imul(s, 1664525) + 1013904223) >>> 0;
          return (s + 1) / 4294967297;
        };
        const arr = nv.volumes[0].img!;
        for (let i = 0; i < arr.length; i++) {
          const gaussian = Math.sqrt(-2 * Math.log(random())) * Math.cos(2 * Math.PI * random());
          arr[i] = base[i] === 0 ? 0 : base[i] * gain + gaussian * noise;
        }
        nv.updateGLVolume();
        nv.drawScene();
        return true;
      },
    }),
    [view],
  );
  useEffect(() => {
    let disposed = false;
    let pending = true;
    let nv: Niivue | undefined;
    let clean: Niivue | undefined;
    function release() {
      for (const viewer of [nv, clean]) {
        viewer?.cleanup();
        viewer?.gl?.getExtension('WEBGL_lose_context')?.loseContext();
      }
    }
    // Changing an image starts a new WebGL resource lifecycle.
    setLoading(true);
    setError(false);
    async function load() {
      if (!canvas.current || !original.current || !volumeUrl) {
        pending = false;
        return;
      }
      try {
        const query = manifest.prediction?.id
          ? `?prediction_id=${manifest.prediction.id}`
          : manifest.mask?.id
            ? `?mask_asset_id=${manifest.mask.id}`
            : '';
        const [{ Niivue, SLICE_TYPE }, fresh] = await Promise.all([
          import('@niivue/niivue'),
          api<Manifest>(`/studies/${manifest.study.id}/viewer-manifest${query}`),
        ]);
        if (disposed) return;
        const currentVolume = fresh.volumes.find((v) => v.sequence === sequence);
        if (!currentVolume) throw new Error('Registered volume is no longer available');
        const currentMask = fresh.aligned ? fresh.mask?.url : undefined;
        const currentProbability = fresh.aligned ? fresh.probability?.url : undefined;
        const currentUncertainty = fresh.aligned ? fresh.trustmap?.uncertainty_url : undefined;
        const options = {
          backColor: [0.015, 0.023, 0.035, 1] as [number, number, number, number],
          show3Dcrosshair: true,
          isRadiologicalConvention: true,
          crosshairWidth: 0.6,
          textHeight: 0.025,
          isColorbar: false,
          loadingText: 'Loading NIfTI…',
          isOrientCube: true,
          dragAndDropEnabled: false,
        };
        nv = new Niivue(options);
        clean = new Niivue(options);
        await nv.attachToCanvas(canvas.current!);
        await clean.attachToCanvas(original.current!);
        const images = [
          {
            url: currentVolume.url,
            name: `${sequence}.nii.gz`,
            colormap: 'gray',
            ...(manifest.study.is_demo ? { cal_min: 0, cal_max: 220 } : {}),
          },
          ...(currentMask
            ? [
                {
                  url: currentMask,
                  name: 'versioned-mask.nii.gz',
                  colormap: 'warm',
                  opacity: 0.65,
                  cal_min: 0,
                  cal_max: 1,
                },
              ]
            : []),
          ...(currentProbability
            ? [
                {
                  url: currentProbability,
                  name: 'documented-probability.nii.gz',
                  colormap: 'hot',
                  cal_min: 0,
                  cal_max: 1,
                  opacity: 0,
                },
              ]
            : []),
          ...(currentUncertainty
            ? [
                {
                  url: currentUncertainty,
                  name: 'uncertainty-map.nii.gz',
                  colormap: 'jet',
                  cal_min: 0,
                  cal_max: 1,
                  opacity: 0,
                },
              ]
            : []),
        ];
        await Promise.all([nv.loadVolumes(images), clean.loadVolumes([images[0]])]);
        if (disposed) {
          return;
        }
        instance.current = nv;
        originalInstance.current = clean;
        baseline.current = Float32Array.from(nv.volumes[0].img!);
        nv.setSliceType(SLICE_TYPE.AXIAL);
        clean.setSliceType(SLICE_TYPE.AXIAL);
        nv.broadcastTo(clean, { '2d': true, '3d': true });
        setGeneration((n) => n + 1);
        setLoading(false);
      } catch {
        if (!disposed) {
          setError(true);
          setLoading(false);
        }
      } finally {
        pending = false;
        if (disposed) release();
      }
    }
    void load();
    return () => {
      disposed = true;
      instance.current = null;
      originalInstance.current = null;
      baseline.current = null;
      if (!pending) release();
    };
  }, [
    volumeUrl,
    maskUrl,
    sequence,
    manifest.study.is_demo,
    manifest.study.id,
    manifest.mask?.id,
    manifest.prediction?.id,
    manifest.probability?.url,
    manifest.trustmap?.uncertainty_url,
  ]);
  useEffect(() => {
    const nv = instance.current;
    const clean = originalInstance.current;
    if (!nv || !clean) return;
    const slice = { axial: 0, coronal: 1, sagittal: 2, render: 4, multi: 3 }[view];
    nv.setSliceType(slice);
    clean.setSliceType(slice);
    const active = layer ?? (probability ? 'probability' : mask ? 'mask' : 'none');
    if (nv.volumes[1]) {
      nv.setOpacity(1, active === 'mask' ? opacity : 0);
      nv.setColormap(nv.volumes[1].id, color);
    }
    if (nv.volumes[2]) {
      nv.setOpacity(2, active === 'probability' ? opacity : 0);
    }
    if (nv.volumes[3]) {
      nv.setOpacity(3, active === 'uncertainty' ? opacity : 0);
    }
    nv.drawScene();
    clean.drawScene();
  }, [view, mask, probability, layer, opacity, color, generation]);
  return (
    <div
      className="mri-canvas-wrap"
      dir="ltr"
      data-testid="mri-viewer"
      data-ready={!loading && !error}
      aria-busy={loading}
    >
      <canvas
        key={lifecycle}
        ref={canvas}
        aria-label={`${sequence} NIfTI interactive volume`}
        tabIndex={0}
      />
      <div
        className="original-layer"
        style={{
          clipPath: `inset(0 ${100 - split}% 0 0)`,
          visibility: compare ? 'visible' : 'hidden',
        }}
      >
        <canvas key={lifecycle} ref={original} aria-label="Unmodified original comparison" />
      </div>
      {compare && (
        <>
          <div className="compare-line" style={{ left: `${split}%` }} />
          <span className="compare-label left">{t('original')}</span>
          <span className="compare-label right">{t('reference')}</span>
        </>
      )}
      <div className="volume-origin-label" dir={locale === 'ar' ? 'rtl' : 'ltr'}>
        {manifest.study.is_demo ? a('phantom') : a('uploaded')}
      </div>
      {loading && (
        <div className="viewer-state" role="status">
          <LoaderCircle className="spin" />
          {t('loading')}
        </div>
      )}
      {error && (
        <div className="viewer-state" role="alert">
          <AlertCircle />
          {t('viewerError')}
          <button className="button" onClick={onRetry}>
            {r('refreshFiles')}
          </button>
        </div>
      )}
      <div className="volume-caption">
        {sequence} <span>·</span> {volume?.geometry.orientation} <span>·</span>{' '}
        {volume?.geometry.shape.join(' × ')}
      </div>
    </div>
  );
});
