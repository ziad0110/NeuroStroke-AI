'use client';
import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { UploadCloud, ShieldCheck, LoaderCircle, FileCheck2 } from 'lucide-react';
import { api, type Account, type Study } from '@/lib/api';
import { useResource } from '@/lib/use-resource';
import { useLocale } from '@/lib/i18n';
import { PageHeading, Loading, ErrorState } from '@/components/ui';
export default function Upload() {
  const { t } = useLocale();
  const router = useRouter();
  const me = useResource<Account>('/me');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [filename, setFilename] = useState('');
  const [studyId, setStudyId] = useState<string | null>(null);
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const file = form.get('file') as File;
    if (file.size > 32 * 1024 ** 2) {
      setError('File exceeds 32 MB');
      return;
    }
    setBusy(true);
    setError('');
    try {
      let targetId = studyId;
      if (!targetId) {
        const study = await api<Study>('/studies', {
          method: 'POST',
          body: JSON.stringify({
            project_id: form.get('project'),
            study_code: form.get('study_code'),
            subject_code: form.get('subject_code'),
            deidentified_confirmed: form.get('deidentified') === 'on',
          }),
        });
        targetId = study.id;
        setStudyId(study.id);
      }
      const init = await api<{ upload_id: string }>('/uploads/init', {
        method: 'POST',
        body: JSON.stringify({
          study_id: targetId,
          sequence: form.get('sequence'),
          filename: file.name,
        }),
      });
      const body = new FormData();
      body.set('file', file);
      await api(`/uploads/complete?upload_id=${init.upload_id}`, { method: 'POST', body });
      router.push(`/workspace/${targetId}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  if (me.loading) return <Loading />;
  if (me.error) return <ErrorState error={me.error} retry={me.reload} />;
  return (
    <>
      <PageHeading eyebrow="STUDIES / NEW" title={t('upload')} description={t('uploadDesc')} />
      <div className="upload-layout">
        <form className="panel upload-form" onSubmit={submit}>
          <div className="section-label">
            <span>01</span>
            {t('details')}
          </div>
          <div className="form-grid">
            <label>
              {t('project')}
              <select name="project" required disabled={busy || !!studyId}>
                {me.data?.projects.map((p) => (
                  <option value={p.id} key={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {t('sequence')}
              <select name="sequence">
                <option>DWI</option>
                <option>ADC</option>
                <option>FLAIR</option>
              </select>
            </label>
            <label>
              {t('code')}
              <input
                name="study_code"
                placeholder="RES-001"
                pattern="[A-Za-z0-9_-]+"
                minLength={2}
                maxLength={64}
                required
                readOnly={!!studyId}
              />
            </label>
            <label>
              {t('subject')}
              <input
                name="subject_code"
                placeholder="SUB-001"
                pattern="[A-Za-z0-9_-]+"
                minLength={2}
                maxLength={64}
                required
                readOnly={!!studyId}
              />
            </label>
          </div>
          <p className="small muted">{t('notPatient')}</p>
          <div className="section-label">
            <span>02</span>
            {t('file')}
          </div>
          <label className="file-drop">
            <UploadCloud size={34} />
            <strong>{filename || t('file')}</strong>
            <span>{t('uploadHint')}</span>
            <input
              name="file"
              type="file"
              accept=".nii,.nii.gz"
              required
              onChange={(e) => setFilename(e.target.files?.[0]?.name || '')}
            />
          </label>
          <label className="checkbox-label">
            <input name="deidentified" type="checkbox" required />
            {t('attestation')}
          </label>
          {error && (
            <div className="inline-error" role="alert">
              {error}
            </div>
          )}
          <button className="button primary large" disabled={busy}>
            {busy ? <LoaderCircle className="spin" size={18} /> : <FileCheck2 size={18} />}{' '}
            {busy ? t('uploadBusy') : t('uploadButton')}
          </button>
        </form>
        <aside className="panel upload-info">
          <ShieldCheck size={30} />
          <h2>{t('research')}</h2>
          <p>{t('disclaimer')}</p>
          <hr />
          <p>{t('uploadHint')}</p>
          <p>{t('dryrun')}</p>
        </aside>
      </div>
    </>
  );
}
