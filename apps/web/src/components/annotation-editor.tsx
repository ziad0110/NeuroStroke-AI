'use client';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Save, Undo2, Redo2, Send } from 'lucide-react';
import { api, type Account } from '@/lib/api';
import type { AnnotationDetail } from '@/lib/research-api';
import { useResearchText } from '@/lib/research-i18n';
import { useResource } from '@/lib/use-resource';
import { Badge, ErrorState, Loading } from './ui';
import type { DrawingHandle } from './annotation-canvas';
const DrawingCanvas = dynamic(() => import('./annotation-canvas'), { ssr: false });

export function AnnotationEditor({ id, account }: { id: string; account: Account }) {
  const resource = useResource<AnnotationDetail>(`/annotations/${id}`);
  if (resource.loading) return <Loading />;
  if (resource.error) return <ErrorState error={resource.error} retry={resource.reload} />;
  if (!resource.data) return null;
  return (
    <Editor
      key={`${id}:${resource.data.revision}:${resource.data.head?.status}`}
      data={resource.data}
      account={account}
      reload={resource.reload}
    />
  );
}
function Editor({
  data,
  account,
  reload,
}: {
  data: AnnotationDetail;
  account: Account;
  reload: () => void;
}) {
  const r = useResearchText();
  const canvas = useRef<DrawingHandle>(null);
  const started = useRef(0);
  const [mode, setMode] = useState<'navigate' | 'draw' | 'erase'>('navigate');
  const [brush, setBrush] = useState(3);
  const [slice, setSlice] = useState(0);
  const [dirty, setDirty] = useState(false);
  const [history, setHistory] = useState([false, false]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [reason, setReason] = useState('');
  const changed = useCallback(() => {
    setDirty(true);
    if (!started.current) started.current = Date.now();
  }, []);
  const historyChanged = useCallback(
    (undo: boolean, redo: boolean) => setHistory([undo, redo]),
    [],
  );
  useEffect(() => {
    const before = (event: BeforeUnloadEvent) => {
      if (dirty) event.preventDefault();
    };
    window.addEventListener('beforeunload', before);
    return () => window.removeEventListener('beforeunload', before);
  }, [dirty]);
  async function save() {
    if (!canvas.current) return;
    setBusy(true);
    setError('');
    try {
      const bytes = await canvas.current.bytes();
      const form = new FormData();
      form.set(
        'file',
        new Blob([bytes.slice().buffer], { type: 'application/octet-stream' }),
        'annotation.nii',
      );
      form.set('expected_revision', String(data.revision));
      const source = data.head?.source_prediction_id ?? data.initial_prediction_id;
      form.set('method', source ? 'ai_assisted' : 'manual');
      if (source) form.set('source_prediction_id', source);
      form.set(
        'client_edit_seconds',
        String(
          Math.min(86400, started.current ? Math.floor((Date.now() - started.current) / 1000) : 0),
        ),
      );
      await api(`/annotations/${data.id}/versions`, { method: 'POST', body: form });
      setDirty(false);
      reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function submit() {
    if (!data.head) return;
    setBusy(true);
    setError('');
    try {
      await api(`/annotation-versions/${data.head.id}/submit`, { method: 'POST' });
      reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function importMask(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    form.set('expected_revision', String(data.revision));
    form.set('method', 'manual');
    form.set('origin', 'manual_import');
    setBusy(true);
    setError('');
    try {
      await api(`/annotations/${data.id}/versions`, { method: 'POST', body: form });
      setDirty(false);
      reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function review(decision: string) {
    if (!data.head) return;
    setBusy(true);
    setError('');
    try {
      await api(`/annotation-versions/${data.head.id}/reviews`, {
        method: 'POST',
        body: JSON.stringify({ decision, reason }),
      });
      reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <section className="panel detail-panel">
        <div className="row wrap">
          <h2>{data.title}</h2>
          <Badge>{data.study_code}</Badge>
          <Badge>
            {r('version')} {data.revision}
          </Badge>
          {dirty && <Badge tone="amber">{r('unsaved')}</Badge>}
        </div>
        <p className="muted">{r('annotationHelp')}</p>
        <div className="row wrap editor-toolbar">
          {(['navigate', 'draw', 'erase'] as const).map((tool) => (
            <button
              className={`button ${tool === mode ? 'selected' : ''}`}
              key={tool}
              disabled={tool !== 'navigate' && (!data.can_edit || busy)}
              aria-pressed={tool === mode}
              onClick={() => setMode(tool)}
            >
              {r(tool)}
            </button>
          ))}
          <label>
            {r('brush')}
            <input
              type="range"
              min="1"
              max="15"
              value={brush}
              disabled={!data.can_edit || busy}
              onChange={(e) => setBrush(+e.target.value)}
            />
            <span>{brush} voxels</span>
          </label>
          <label>
            {r('plane')}
            <select value={slice} onChange={(e) => setSlice(+e.target.value)}>
              <option value="0">Axial</option>
              <option value="1">Coronal</option>
              <option value="2">Sagittal</option>
              <option value="3">Multiplanar</option>
            </select>
          </label>
          <button
            className="icon-button"
            aria-label={r('undo')}
            disabled={!data.can_edit || busy || !history[0]}
            onClick={() => canvas.current?.undo()}
          >
            <Undo2 size={18} />
          </button>
          <button
            className="icon-button"
            aria-label={r('redo')}
            disabled={!data.can_edit || busy || !history[1]}
            onClick={() => canvas.current?.redo()}
          >
            <Redo2 size={18} />
          </button>
        </div>
        <DrawingCanvas
          ref={canvas}
          id={data.id}
          mode={mode}
          brush={brush}
          editable={data.can_edit && !busy}
          slice={slice}
          onChange={changed}
          onHistory={historyChanged}
        />
        {error && (
          <div className="inline-error" role="alert">
            {error}
          </div>
        )}
        <div className="row wrap editor-actions">
          {data.can_edit && (
            <button
              className="button primary"
              disabled={busy || (!dirty && !!data.head)}
              onClick={save}
            >
              <Save size={16} />
              {r('saveDraft')}
            </button>
          )}
          {data.can_edit && data.head?.status === 'draft' && data.head.author_id === account.id && (
            <button className="button" disabled={busy || dirty} onClick={submit}>
              <Send size={16} />
              {r('submitReview')}
            </button>
          )}
          {data.locked_for_review && <Badge tone="amber">{r('reviewPending')}</Badge>}
          <Link
            className="button"
            href={`/workspace/${data.study_id}${data.head ? `?mask_asset_id=${data.head.mask_asset_id}` : ''}`}
          >
            {r('openStudy')}
          </Link>
        </div>
        {data.can_review && (
          <div className="research-form review-form">
            <label>
              {r('reviewReason')}
              <textarea
                minLength={5}
                maxLength={2000}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
            </label>
            <div className="row wrap">
              <button
                className="button primary"
                disabled={busy || reason.trim().length < 5}
                onClick={() => review('approved')}
              >
                {r('approve')}
              </button>
              <button
                className="button"
                disabled={busy || reason.trim().length < 5}
                onClick={() => review('rejected')}
              >
                {r('reject')}
              </button>
            </div>
          </div>
        )}
        {data.can_edit && !data.initial_prediction_id && !data.head?.source_prediction_id && (
          <form className="research-form review-form" onSubmit={importMask}>
            <h3>{r('importReference')}</h3>
            <p className="small muted">{r('importReferenceHelp')}</p>
            <label>
              {r('referenceFile')}
              <input
                type="file"
                name="file"
                accept=".nii,.nii.gz"
                required
                disabled={busy || dirty}
              />
            </label>
            <button className="button" disabled={busy || dirty}>
              {r('importReference')}
            </button>
          </form>
        )}
      </section>
      <section className="panel detail-panel">
        <h2>{r('versionHistory')}</h2>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>{r('version')}</th>
                <th>{r('reviewStatus')}</th>
                <th>{r('method')}</th>
                <th>{r('editTiming')}</th>
                <th>{r('reviewReason')}</th>
              </tr>
            </thead>
            <tbody>
              {data.versions.map((v) => (
                <tr key={v.id}>
                  <td>{v.number}</td>
                  <td>
                    <Badge>{v.status}</Badge>
                  </td>
                  <td>{r(v.method === 'manual' ? 'manual' : 'aiAssisted')}</td>
                  <td>{v.client_edit_seconds} s</td>
                  <td>
                    {data.reviews.find((review) => review.version_id === v.id)?.reason ?? '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
