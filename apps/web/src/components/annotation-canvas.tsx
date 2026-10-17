'use client';
import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react';
import type { Niivue } from '@niivue/niivue';
import { api } from '@/lib/api';
import type { AnnotationDetail } from '@/lib/research-api';
import { useResearchText } from '@/lib/research-i18n';

export type DrawingHandle = {
  bytes: () => Promise<Uint8Array>;
  undo: () => void;
  redo: () => void;
};
type Props = {
  id: string;
  mode: 'navigate' | 'draw' | 'erase';
  brush: number;
  editable: boolean;
  slice: number;
  onChange: () => void;
  onHistory: (undo: boolean, redo: boolean) => void;
};
// History is bounded by both count and bytes; a large scan never accumulates unbounded bitmap copies.
const MAX_HISTORY_BYTES = 32 * 1024 * 1024;
export default forwardRef<DrawingHandle, Props>(function AnnotationCanvas(
  { id, mode, brush, editable, slice, onChange, onHistory },
  ref,
) {
  const r = useResearchText();
  const canvas = useRef<HTMLCanvasElement>(null);
  const nvRef = useRef<Niivue | null>(null);
  const history = useRef<Uint8Array[]>([]);
  const position = useRef(0);
  const callbacks = useRef({ onChange, onHistory });
  useEffect(() => {
    callbacks.current = { onChange, onHistory };
  }, [onChange, onHistory]);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);
  function restore(delta: number) {
    const nv = nvRef.current;
    const next = position.current + delta;
    if (!nv || next < 0 || next >= history.current.length) return;
    position.current = next;
    nv.drawBitmap = history.current[next].slice();
    nv.refreshDrawing(true);
    nv.drawScene();
    callbacks.current.onChange();
    callbacks.current.onHistory(next > 0, next < history.current.length - 1);
  }
  useImperativeHandle(ref, () => ({
    async bytes() {
      const value = await nvRef.current?.saveImage({
        filename: '',
        isSaveDrawing: true,
        volumeByIndex: 0,
      });
      if (!(value instanceof Uint8Array)) throw new Error('Drawing is not ready to save');
      return value;
    },
    undo: () => restore(-1),
    redo: () => restore(1),
  }));
  useEffect(() => {
    let disposed = false;
    let nv: Niivue | undefined;
    let pending = true;
    setReady(false);
    setError('');
    function release() {
      if (!nv) return;
      nv.onDrawingChanged = () => {};
      nv.cleanup();
      nv.gl?.getExtension('WEBGL_lose_context')?.loseContext();
    }
    async function load() {
      try {
        const [{ Niivue }, fresh] = await Promise.all([
          import('@niivue/niivue'),
          api<AnnotationDetail>(`/annotations/${id}`),
        ]);
        if (disposed || !canvas.current) return;
        nv = new Niivue({
          backColor: [0.015, 0.023, 0.035, 1],
          isRadiologicalConvention: true,
          dragAndDropEnabled: false,
          isColorbar: false,
          penSize: 1,
          maxDrawUndoBitmaps: 1,
        });
        await nv.attachToCanvas(canvas.current);
        await nv.loadVolumes([
          { url: fresh.reference.url, name: 'reference.nii.gz', colormap: 'gray' },
        ]);
        if (disposed) return;
        if (fresh.drawing) {
          const loaded = await nv.loadDrawingFromUrl(fresh.drawing.url, true);
          if (!loaded) throw new Error('Mask grid could not be loaded');
        } else nv.createEmptyDrawing();
        if (disposed || !nv.drawBitmap) return;
        nvRef.current = nv;
        history.current = [nv.drawBitmap.slice()];
        position.current = 0;
        callbacks.current.onHistory(false, false);
        nv.onDrawingChanged = (action) => {
          if (action !== 'draw' || !nv?.drawBitmap || disposed) return;
          const current = nv.drawBitmap;
          const previous = history.current[position.current];
          if (previous && current.every((value, index) => value === previous[index])) return;
          const items = history.current.slice(0, position.current + 1);
          items.push(current.slice());
          const max = Math.max(2, Math.min(12, Math.floor(MAX_HISTORY_BYTES / current.byteLength)));
          history.current = items.slice(-max);
          position.current = history.current.length - 1;
          callbacks.current.onChange();
          callbacks.current.onHistory(position.current > 0, false);
        };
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
      nvRef.current = null;
      history.current = [];
      if (!pending) release();
    };
  }, [id, attempt]);
  useEffect(() => {
    const nv = nvRef.current;
    if (!nv || !ready) return;
    nv.setSliceType(slice);
    nv.setDrawingEnabled(editable && mode !== 'navigate');
    nv.setPenValue(mode === 'erase' ? 0 : 1);
    nv.opts.penSize = brush;
  }, [mode, brush, editable, slice, ready]);
  return (
    <div
      className="annotation-canvas"
      dir="ltr"
      data-testid="annotation-canvas"
      data-ready={ready}
      aria-busy={!ready && !error}
    >
      <canvas key={attempt} ref={canvas} aria-label={r('maskEditor')} tabIndex={0} />
      {!ready && !error && (
        <div className="canvas-status" role="status">
          {r('loadingImage')}
        </div>
      )}
      {error && (
        <div className="canvas-status" role="alert">
          <p>{error}</p>
          <button className="button" onClick={() => setAttempt((n) => n + 1)}>
            {r('refreshFiles')}
          </button>
        </div>
      )}
    </div>
  );
});
