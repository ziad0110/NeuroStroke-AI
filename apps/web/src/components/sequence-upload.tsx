'use client';
import { useRef, useState } from 'react';
import Link from 'next/link';
import { FileCheck2, LoaderCircle, UploadCloud } from 'lucide-react';
import { api, uploadWithProgress, type Account, type Study } from '@/lib/api';
import { useLocale } from '@/lib/i18n';
import { useResearchText } from '@/lib/research-i18n';
import { useResource } from '@/lib/use-resource';
import { useProject } from '@/lib/project-context';

const sequences = ['DWI', 'ADC', 'FLAIR'] as const;
type State = {
  phase: 'waiting' | 'uploading' | 'validating' | 'stored' | 'failed';
  progress: number;
  error?: string;
};
export function SequenceUpload({
  account,
  study,
  onComplete,
}: {
  account: Account;
  study?: Study;
  onComplete?: (id: string) => void;
}) {
  const { t } = useLocale();
  const { projectId } = useProject(account);
  const r = useResearchText();
  const caps = useResource<{ max_upload_mb: number }>('/capabilities');
  const [studyId, setStudyId] = useState(study?.id ?? '');
  const [files, setFiles] = useState<Record<string, File>>({});
  const [states, setStates] = useState<Record<string, State>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const uploadIds = useRef<Record<string, string>>({});
  const maxMb = caps.data?.max_upload_mb ?? 32;
  const writable = account.projects.filter((p) =>
    ['admin', 'ml_engineer', 'researcher'].includes(p.role),
  );
  const canWrite = study ? writable.some((p) => p.id === study.project_id) : !!writable.length;
  function update(sequence: string, value: State) {
    setStates((prior) => ({ ...prior, [sequence]: value }));
  }
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const selected = sequences.filter((seq) => files[seq] && states[seq]?.phase !== 'stored');
    if (!selected.length) {
      setError(r('selectOne'));
      return;
    }
    if (selected.some((seq) => files[seq].size > maxMb * 1024 ** 2)) {
      setError(`${r('uploadLimit')}: ${maxMb} MB`);
      return;
    }
    const data = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    let target = studyId;
    try {
      if (!target) {
        const created = await api<Study>('/studies', {
          method: 'POST',
          body: JSON.stringify({
            project_id: data.get('project'),
            study_code: data.get('study_code'),
            subject_code: data.get('subject_code'),
            deidentified_confirmed: data.get('deidentified') === 'on',
          }),
        });
        target = created.id;
        setStudyId(target);
      }
      let failed = false;
      for (const sequence of selected) {
        update(sequence, { phase: 'uploading', progress: 0 });
        try {
          let uploadId = uploadIds.current[sequence];
          if (uploadId) {
            const status = await api<{ status: string }>(`/uploads/${uploadId}`);
            if (status.status === 'validated') {
              update(sequence, { phase: 'stored', progress: 100 });
              continue;
            }
            if (status.status === 'expired') {
              uploadId = '';
              delete uploadIds.current[sequence];
            }
            if (status.status === 'validating') throw new Error(r('uploadStillValidating'));
          }
          if (!uploadId) {
            const init = await api<{ upload_id: string }>('/uploads/init', {
              method: 'POST',
              body: JSON.stringify({ study_id: target, sequence, filename: files[sequence].name }),
            });
            uploadId = init.upload_id;
            uploadIds.current[sequence] = uploadId;
          }
          await uploadWithProgress(
            `/uploads/complete?upload_id=${uploadId}`,
            files[sequence],
            (progress) => {
              update(sequence, { phase: progress === 100 ? 'validating' : 'uploading', progress });
            },
          );
          update(sequence, { phase: 'stored', progress: 100 });
        } catch (err) {
          failed = true;
          update(sequence, { phase: 'failed', progress: 0, error: (err as Error).message });
        }
      }
      if (!failed) onComplete?.(target);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="panel upload-form sequence-upload" onSubmit={submit}>
      {!study && (
        <>
          <div className="section-label">
            <span>01</span>
            {t('details')}
          </div>
          <div className="form-grid">
            <label>
              {t('project')}
              <select
                key={studyId || projectId}
                defaultValue={
                  writable.some((p) => p.id === projectId) ? projectId : writable[0]?.id
                }
                name="project"
                required
                disabled={busy || !!studyId}
              >
                {writable.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {t('code')}
              <input
                name="study_code"
                placeholder="RES-001"
                required
                minLength={2}
                maxLength={64}
                pattern="[A-Za-z0-9_-]+"
                readOnly={!!studyId}
              />
            </label>
            <label>
              {t('subject')}
              <input
                name="subject_code"
                placeholder="SUB-001"
                required
                minLength={2}
                maxLength={64}
                pattern="[A-Za-z0-9_-]+"
                readOnly={!!studyId}
              />
            </label>
          </div>
          <p className="small muted">{t('notPatient')}</p>
        </>
      )}
      <div className="section-label">
        <span>{study ? 'MRI' : '02'}</span>
        {r(study ? 'addSequences' : 'sequenceFiles')}
      </div>
      <p className="muted small">
        {r('selectFiles')} {r('uploadLimit')}: {maxMb} MB
      </p>
      <div className="sequence-upload-grid">
        {sequences.map((seq) => {
          const saved = study?.sequences.includes(seq) || states[seq]?.phase === 'stored';
          const state = states[seq];
          return (
            <div className="sequence-file" key={seq}>
              <label>
                <span className="row">
                  <UploadCloud size={17} />
                  <strong>{seq}</strong>
                  {saved && <FileCheck2 size={16} />}
                </span>
                <span className="small muted">
                  {saved ? r('stored') : files[seq]?.name || r('chooseFile')}
                </span>
                <input
                  aria-label={`${seq} NIfTI`}
                  type="file"
                  accept=".nii,.nii.gz"
                  disabled={busy || saved || !canWrite}
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) {
                      setFiles((prior) => ({ ...prior, [seq]: file }));
                      delete uploadIds.current[seq];
                      update(seq, { phase: 'waiting', progress: 0 });
                    }
                  }}
                />
              </label>
              {state && (
                <div role="status">
                  <span className="small">
                    {r(state.phase)}{' '}
                    {['uploading', 'validating'].includes(state.phase) ? `${state.progress}%` : ''}
                  </span>
                  <progress
                    aria-label={`${seq} upload progress`}
                    max={100}
                    value={state.progress}
                  />
                  {state.error && (
                    <p className="inline-error" role="alert">
                      {state.error}
                    </p>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
      {!study && (
        <label className="checkbox-label">
          <input name="deidentified" type="checkbox" required />
          {t('attestation')}
        </label>
      )}
      {error && (
        <div className="inline-error" role="alert">
          {error}
        </div>
      )}
      <div className="row wrap">
        <button className="button primary" disabled={busy || !canWrite}>
          {busy ? <LoaderCircle className="spin" size={16} /> : <UploadCloud size={16} />}
          {r('retryUploads')}
        </button>
        {studyId && (
          <Link className="button" href={`/workspace/${studyId}`}>
            {r('openStudy')}
          </Link>
        )}
        {!canWrite && <span className="muted small">{t('unauthorized')}</span>}
      </div>
    </form>
  );
}
