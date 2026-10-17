'use client';
import { useEffect, useRef, useState } from 'react';
import type { Niivue } from '@niivue/niivue';
import { api, type Manifest } from '@/lib/api';
import { useResearchText } from '@/lib/research-i18n';
import { useAnatomyText } from '@/lib/anatomy-text';
import { useLocale } from '@/lib/i18n';

export default function ComparisonViewer({
  studyId,
  firstId,
  secondId,
}: {
  studyId: string;
  firstId: string;
  secondId: string;
}) {
  const r = useResearchText();
  const a = useAnatomyText();
  const { locale } = useLocale();
  const [synthetic, setSynthetic] = useState(false);
  const canvas = useRef<HTMLCanvasElement>(null);
  const instance = useRef<Niivue | null>(null);
  const [first, setFirst] = useState(true);
  const [second, setSecond] = useState(true);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let disposed = false;
    let pending = true;
    let nv: Niivue | undefined;
    function release() {
      if (nv) {
        nv.cleanup();
        nv.gl?.getExtension('WEBGL_lose_context')?.loseContext();
      }
    }
    async function load() {
      try {
        const [{ Niivue }, a, b] = await Promise.all([
          import('@niivue/niivue'),
          api<Manifest>(`/studies/${studyId}/viewer-manifest?mask_asset_id=${firstId}`),
          api<Manifest>(`/studies/${studyId}/viewer-manifest?mask_asset_id=${secondId}`),
        ]);
        if (disposed || !canvas.current) return;
        setSynthetic(a.study.is_demo);
        if (!a.aligned || !b.aligned || !a.mask || !b.mask || !a.volumes.length)
          throw new Error('MRI and both masks must share a voxel grid for an overlay');
        nv = new Niivue({
          backColor: [0.015, 0.023, 0.035, 1],
          isRadiologicalConvention: true,
          dragAndDropEnabled: false,
          isColorbar: false,
        });
        await nv.attachToCanvas(canvas.current);
        await nv.loadVolumes([
          { url: a.volumes[0].url, name: 'MRI.nii.gz', colormap: 'gray' },
          {
            url: a.mask.url,
            name: 'first.nii.gz',
            colormap: 'warm',
            cal_min: 0,
            cal_max: 1,
            opacity: 0.45,
          },
          {
            url: b.mask.url,
            name: 'second.nii.gz',
            colormap: 'winter',
            cal_min: 0,
            cal_max: 1,
            opacity: 0.45,
          },
        ]);
        if (disposed) return;
        nv.setSliceType(3);
        instance.current = nv;
        setReady(true);
      } catch (err) {
        if (!disposed) setError((err as Error).message);
      } finally {
        pending = false;
        if (disposed) release();
      }
    }
    void load();
    return () => {
      disposed = true;
      instance.current = null;
      if (!pending) release();
    };
  }, [studyId, firstId, secondId, attempt]);
  useEffect(() => {
    if (ready && instance.current) {
      instance.current.setOpacity(1, first ? 0.45 : 0);
      instance.current.setOpacity(2, second ? 0.45 : 0);
    }
  }, [first, second, ready]);
  return (
    <>
      <div className="row wrap editor-toolbar">
        <button className="button" aria-pressed={first} onClick={() => setFirst(!first)}>
          {r('firstMask')} · Amber
        </button>
        <button className="button" aria-pressed={second} onClick={() => setSecond(!second)}>
          {r('secondMask')} · Cyan
        </button>
      </div>
      <div
        className="annotation-canvas"
        dir="ltr"
        data-testid="comparison-canvas"
        data-ready={ready}
      >
        <canvas key={attempt} ref={canvas} aria-label={r('compareMasks')} />
        {ready && (
          <div className="volume-origin-label" dir={locale === 'ar' ? 'rtl' : 'ltr'}>
            {synthetic ? a('phantom') : a('uploaded')}
          </div>
        )}
        {!ready && !error && (
          <div className="canvas-status" role="status">
            {r('loadingImage')}
          </div>
        )}
        {error && (
          <div className="canvas-status" role="alert">
            <p>{error}</p>
            <button
              className="button"
              onClick={() => {
                setReady(false);
                setError('');
                setAttempt((n) => n + 1);
              }}
            >
              {r('refreshFiles')}
            </button>
          </div>
        )}
      </div>
    </>
  );
}
