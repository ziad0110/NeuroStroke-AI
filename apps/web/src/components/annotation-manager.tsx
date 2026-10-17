'use client';
import Link from 'next/link';
import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { Plus, PencilRuler } from 'lucide-react';
import { api, type Account, type Manifest, type Study } from '@/lib/api';
import { useResource } from '@/lib/use-resource';
import { useProject } from '@/lib/project-context';
import { useResearchText } from '@/lib/research-i18n';
import type { Annotation } from '@/lib/research-api';
import { Badge, ErrorState, Loading } from './ui';
import { StudyPicker } from './study-picker';

function InitialMask({ studyId }: { studyId: string }) {
  const r = useResearchText();
  const masks = useResource<{ id: string; source: string; review_status: string | null }[]>(
    `/studies/${studyId}/masks`,
  );
  return (
    <label>
      {r('initialMask')}
      <select name="initial" defaultValue="blank">
        <option value="blank">{r('startBlank')}</option>
        <option value="reference">{r('startReference')}</option>
        {masks.data?.map((mask) => (
          <option key={mask.id} value={`asset:${mask.id}`}>
            {mask.source} · {mask.review_status ?? 'mask'} · {mask.id.slice(0, 8)}
          </option>
        ))}
      </select>
      {masks.error && <span className="inline-error">{masks.error.message}</span>}
    </label>
  );
}

export function AnnotationManager({ account }: { account: Account }) {
  const { projectId, project } = useProject(account);
  return (
    <AnnotationQueue
      key={projectId}
      account={account}
      projectId={projectId}
      writable={!!project && ['admin', 'researcher', 'annotator'].includes(project.role)}
    />
  );
}
function AnnotationQueue({
  account,
  projectId,
  writable,
}: {
  account: Account;
  projectId: string;
  writable: boolean;
}) {
  const r = useResearchText();
  const router = useRouter();
  const tasks = useResource<Annotation[]>(projectId ? `/annotations?project_id=${projectId}` : '');
  const [study, setStudy] = useState<Study | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function create(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!study) return;
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      const manifest = await api<Manifest>(`/studies/${study.id}/viewer-manifest`);
      const task = await api<Annotation>('/annotations', {
        method: 'POST',
        body: JSON.stringify({
          study_id: study.id,
          title: form.get('title'),
          reference_sequence: form.get('sequence'),
          initial_mask_asset_id:
            form.get('initial') === 'reference'
              ? (manifest.mask?.id ?? null)
              : String(form.get('initial')).startsWith('asset:')
                ? String(form.get('initial')).slice(6)
                : null,
        }),
      });
      router.push(`/annotations/${task.id}`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  if (!projectId) return <p className="state">{r('permissions')}</p>;
  return (
    <>
      {writable && (
        <form className="panel detail-panel research-form" onSubmit={create}>
          <h2>{r('createAnnotation')}</h2>
          <p className="muted">{r('annotationHelp')}</p>
          <StudyPicker projectId={projectId} value={study} onChange={setStudy} />
          <label>
            {r('annotationTitle')}
            <input name="title" required minLength={2} maxLength={160} />
          </label>
          <label>
            {r('referenceImage')}
            <select name="sequence" required>
              {(study?.sequences ?? []).map((seq) => (
                <option key={seq}>{seq}</option>
              ))}
            </select>
          </label>
          {study && <InitialMask key={study.id} studyId={study.id} />}
          {error && (
            <div role="alert" className="inline-error">
              {error}
            </div>
          )}
          <button className="button primary" disabled={busy || !study?.sequences.length}>
            <Plus size={16} />
            {r('createAnnotation')}
          </button>
        </form>
      )}
      <section className="panel detail-panel">
        <h2>{r('annotationQueue')}</h2>
        {tasks.loading ? (
          <Loading />
        ) : tasks.error ? (
          <ErrorState error={tasks.error} retry={tasks.reload} />
        ) : (
          <div className="research-list">
            {tasks.data?.map((item) => (
              <div className="research-list-item" key={item.id}>
                <div>
                  <strong>{item.title}</strong>
                  <p className="muted small">
                    {item.study_code} · {r('version')}: {item.revision} ·{' '}
                    {item.assigned_to === account.id ? account.display_name : item.assigned_to}
                  </p>
                </div>
                <Badge>
                  {item.locked_for_review ? r('reviewPending') : (item.head?.status ?? r('draft'))}
                </Badge>
                <Link className="button" href={`/annotations/${item.id}`}>
                  <PencilRuler size={16} />
                  {r('openEditor')}
                </Link>
              </div>
            ))}
            {!tasks.data?.length && <p className="muted">{r('noAnnotations')}</p>}
          </div>
        )}
      </section>
    </>
  );
}
