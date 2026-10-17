'use client';
import { useEffect, useRef, useState } from 'react';
import type { Niivue } from '@niivue/niivue';
import { useResearchText } from '@/lib/research-i18n';
import { useAnatomyText } from '@/lib/anatomy-text';
import { useLocale } from '@/lib/i18n';

export default function ChallengeViewer({
  inputUrl,
  variantUrl,
  isSynthetic,
}: {
  inputUrl: string;
  variantUrl: string;
  isSynthetic?: boolean;
}) {
  const r = useResearchText();
  const a = useAnatomyText();
  const { locale } = useLocale();
  const canvas = useRef<HTMLCanvasElement>(null);
  const instance = useRef<Niivue | null>(null);
  const [sliceType, setSliceType] = useState<number>(3); // 3 = multiplanar
  const [mode, setMode] = useState<'original' | 'variant' | 'blend'>('variant');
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
        const { Niivue } = await import('@niivue/niivue');
        if (disposed || !canvas.current) return;

        nv = new Niivue({
          backColor: [0.015, 0.023, 0.035, 1],
          isRadiologicalConvention: true,
          dragAndDropEnabled: false,
          isColorbar: false,
        });

        await nv.attachToCanvas(canvas.current);
        await nv.loadVolumes([
          {
            url: inputUrl,
            name: 'Original.nii.gz',
            colormap: 'gray',
            opacity: 1.0,
          },
          {
            url: variantUrl,
            name: 'PerturbedVariant.nii.gz',
            colormap: 'gray',
            opacity: 1.0,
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
  }, [inputUrl, variantUrl, attempt]);

  useEffect(() => {
    if (ready && instance.current) {
      instance.current.setSliceType(sliceType);
    }
  }, [sliceType, ready]);

  useEffect(() => {
    if (ready && instance.current) {
      if (mode === 'original') {
        instance.current.setOpacity(0, 1.0);
        instance.current.setOpacity(1, 0.0);
      } else if (mode === 'variant') {
        instance.current.setOpacity(0, 0.0);
        instance.current.setOpacity(1, 1.0);
      } else {
        instance.current.setOpacity(0, 0.5);
        instance.current.setOpacity(1, 0.5);
      }
    }
  }, [mode, ready]);

  return (
    <div className="challenge-viewer-container">
      <div className="row wrap editor-toolbar">
        <div className="btn-group">
          <button
            type="button"
            className="button"
            aria-pressed={mode === 'original'}
            onClick={() => setMode('original')}
          >
            {r('originalSequence')}
          </button>
          <button
            type="button"
            className="button"
            aria-pressed={mode === 'variant'}
            onClick={() => setMode('variant')}
          >
            {r('challengeVariant')}
          </button>
          <button
            type="button"
            className="button"
            aria-pressed={mode === 'blend'}
            onClick={() => setMode('blend')}
          >
            Blend (50 / 50)
          </button>
        </div>
        <div className="btn-group">
          <button
            type="button"
            className="button"
            aria-pressed={sliceType === 0}
            onClick={() => setSliceType(0)}
          >
            Axial
          </button>
          <button
            type="button"
            className="button"
            aria-pressed={sliceType === 1}
            onClick={() => setSliceType(1)}
          >
            Coronal
          </button>
          <button
            type="button"
            className="button"
            aria-pressed={sliceType === 2}
            onClick={() => setSliceType(2)}
          >
            Sagittal
          </button>
          <button
            type="button"
            className="button"
            aria-pressed={sliceType === 3}
            onClick={() => setSliceType(3)}
          >
            Multiplanar
          </button>
        </div>
      </div>
      <div
        className="annotation-canvas"
        dir="ltr"
        data-testid="challenge-canvas"
        data-ready={ready}
      >
        <canvas key={attempt} ref={canvas} aria-label={r('modelChallengeLab')} />
        {ready && (
          <div className="volume-origin-label" dir={locale === 'ar' ? 'rtl' : 'ltr'}>
            {isSynthetic ? a('phantom') : a('uploaded')} · {mode.toUpperCase()}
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
              type="button"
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
    </div>
  );
}
