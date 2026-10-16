'use client';
import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react';
import type { Niivue } from '@niivue/niivue';
import type { Manifest } from '@/lib/api';
import { useLocale } from '@/lib/i18n';
import { LoaderCircle, AlertCircle } from 'lucide-react';
export type View = 'axial' | 'sagittal' | 'coronal' | 'multi' | 'render';
export type ViewerHandle = {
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
  opacity: number;
  color: string;
  compare: boolean;
  split: number;
};
export default forwardRef<ViewerHandle, Props>(function MriViewer(
  { manifest, sequence, view, mask, opacity, color, compare, split },
  ref,
) {
  const { t } = useLocale();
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
  const maskUrl = manifest.aligned ? manifest.mask?.url : undefined;
  useImperativeHandle(
    ref,
    () => ({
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
    let nv: Niivue | undefined;
    let clean: Niivue | undefined;
    // Changing an image starts a new WebGL resource lifecycle.
    setLoading(true);
    setError(false);
    async function load() {
      if (!canvas.current || !original.current || !volume) return;
      try {
        const { Niivue, SLICE_TYPE } = await import('@niivue/niivue');
        if (disposed) return;
        const options = {
          backColor: [0.015, 0.023, 0.035, 1] as [number, number, number, number],
          show3Dcrosshair: true,
          isRadiologicalConvention: true,
          crosshairWidth: 0.6,
          textHeight: 0.025,
          showColorbar: false,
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
            url: volume!.url,
            name: `${sequence}.nii.gz`,
            colormap: 'gray',
            ...(manifest.study.is_demo ? { cal_min: 0, cal_max: 220 } : {}),
          },
          ...(maskUrl
            ? [
                {
                  url: maskUrl,
                  name: 'synthetic-mask.nii.gz',
                  colormap: 'warm',
                  opacity: 0.65,
                  cal_min: 0,
                  cal_max: 1,
                },
              ]
            : []),
        ];
        await Promise.all([nv.loadVolumes(images), clean.loadVolumes([images[0]])]);
        if (disposed) {
          nv.cleanup();
          clean.cleanup();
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
      }
    }
    void load();
    return () => {
      disposed = true;
      instance.current = null;
      originalInstance.current = null;
      nv?.cleanup();
      clean?.cleanup();
    };
  }, [volume, maskUrl, sequence, manifest.study.is_demo]);
  useEffect(() => {
    const nv = instance.current;
    const clean = originalInstance.current;
    if (!nv || !clean) return;
    const slice = { axial: 0, coronal: 1, sagittal: 2, render: 4, multi: 3 }[view];
    nv.setSliceType(slice);
    clean.setSliceType(slice);
    if (nv.volumes[1]) {
      nv.setOpacity(1, mask ? opacity : 0);
      nv.setColormap(nv.volumes[1].id, color);
    }
    nv.drawScene();
    clean.drawScene();
  }, [view, mask, opacity, color, generation]);
  return (
    <div
      className="mri-canvas-wrap"
      dir="ltr"
      data-testid="mri-viewer"
      data-ready={!loading && !error}
      aria-busy={loading}
    >
      <canvas ref={canvas} aria-label={`${sequence} NIfTI interactive volume`} tabIndex={0} />
      <div
        className="original-layer"
        style={{
          clipPath: `inset(0 ${100 - split}% 0 0)`,
          visibility: compare ? 'visible' : 'hidden',
        }}
      >
        <canvas ref={original} aria-label="Unmodified original comparison" />
      </div>
      {compare && (
        <>
          <div className="compare-line" style={{ left: `${split}%` }} />
          <span className="compare-label left">{t('original')}</span>
          <span className="compare-label right">{t('reference')}</span>
        </>
      )}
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
        </div>
      )}
      <div className="volume-caption">
        {sequence} <span>·</span> {volume?.geometry.orientation} <span>·</span>{' '}
        {volume?.geometry.shape.join(' × ')}
      </div>
    </div>
  );
});
