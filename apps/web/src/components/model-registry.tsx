'use client';
import { useState } from 'react';
import Link from 'next/link';
import { Box, Plus, LoaderCircle, Check, UploadCloud } from 'lucide-react';
import { api, type Account, type Model } from '@/lib/api';
import { useLocale } from '@/lib/i18n';
import { useResearchText } from '@/lib/research-i18n';
import { useResource } from '@/lib/use-resource';
import { Badge, ErrorState, Loading } from './ui';

const initialProfile = JSON.stringify(
  {
    contract_version: '1.0',
    required_sequences: ['DWI', 'ADC', 'FLAIR'],
    input_array_order: 'ijk',
    spatial_units: 'mm',
    output_grid: 'source',
    labels: { background: 0, lesion: 1 },
    preprocessing_owner: 'service',
    preprocessing_recipe: 'REPLACE_WITH_TEAM_RECIPE',
    postprocessing_recipe: 'REPLACE_WITH_TEAM_RECIPE',
    probability_semantics: null,
    uncertainty_method: null,
    calibration_limitations: null,
  },
  null,
  2,
);

export function ModelRegistry({ id }: { id?: string }) {
  const { t } = useLocale();
  const r = useResearchText();
  const models = useResource<Model[]>('/models');
  const me = useResource<Account>('/me');
  const [showForm, setShowForm] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState('');
  const [profile, setProfile] = useState(initialProfile);
  const writable = me.data?.projects.filter((p) => ['admin', 'ml_engineer'].includes(p.role)) ?? [];
  async function register(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy('register');
    setError('');
    try {
      await api('/models', {
        method: 'POST',
        body: JSON.stringify({
          project_id: form.get('project'),
          name: form.get('name'),
          version: form.get('version'),
          adapter: 'http',
          profile: JSON.parse(profile),
          weights_sha256: form.get('sha'),
          source_revision: form.get('revision'),
          environment: JSON.parse(String(form.get('environment'))),
        }),
      });
      setShowForm(false);
      models.reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy('');
    }
  }
  async function status(model: Model, value: 'ready' | 'disabled') {
    setBusy(model.id);
    setError('');
    try {
      await api(`/models/${model.id}/status`, {
        method: 'POST',
        body: JSON.stringify({ status: value }),
      });
      models.reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy('');
    }
  }
  async function weights(model: Model, file: File) {
    setBusy(model.id);
    setError('');
    try {
      const body = new FormData();
      body.set('file', file);
      await api(`/models/${model.id}/weights`, { method: 'POST', body });
      models.reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy('');
    }
  }
  if (models.loading) return <Loading />;
  if (models.error) return <ErrorState error={models.error} retry={models.reload} />;
  const items = id ? models.data?.filter((m) => m.id === id) : models.data;
  return (
    <>
      {!id && !!writable.length && (
        <button className="button primary" onClick={() => setShowForm((value) => !value)}>
          <Plus size={16} />
          {r('registerModel')}
        </button>
      )}
      {error && (
        <div className="inline-error" role="alert">
          {error}
        </div>
      )}
      {showForm && (
        <form className="panel detail-panel research-form" onSubmit={register}>
          <h2>{r('registerModel')}</h2>
          <p className="muted">{r('registerHelp')}</p>
          <div className="form-grid">
            <label>
              {t('project')}
              <select name="project">
                {writable.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {r('modelName')}
              <input name="name" required maxLength={120} minLength={2} />
            </label>
            <label>
              {r('version')}
              <input
                name="version"
                required
                maxLength={32}
                pattern="[A-Za-z0-9._-]+"
                placeholder="1.0.0"
              />
            </label>
            <label>
              {r('sourceRevision')}
              <input name="revision" required minLength={7} maxLength={128} />
            </label>
          </div>
          <label>
            {r('weightsSha')}
            <input name="sha" required pattern="[a-f0-9]{64}" className="mono" dir="ltr" />
          </label>
          <label>
            {r('environment')}
            <textarea
              name="environment"
              required
              defaultValue={'{\n  "python": "3.12",\n  "framework": "REPLACE_WITH_TEAM_VERSION"\n}'}
              dir="ltr"
              rows={4}
            />
          </label>
          <label>
            {r('profile')}
            <textarea
              value={profile}
              onChange={(e) => setProfile(e.target.value)}
              rows={16}
              dir="ltr"
              required
            />
          </label>
          <button className="button primary" disabled={!!busy}>
            {busy ? <LoaderCircle size={16} className="spin" /> : <Check size={16} />}
            {r('registerModel')}
          </button>
        </form>
      )}
      <div className="model-grid">
        {items?.map((m) => {
          const canWrite = writable.some((p) => p.id === m.project_id);
          return (
            <section className="panel model-card" key={m.id}>
              <div className="row wrap">
                <span className="panel-icon dna">
                  <Box size={22} />
                </span>
                <Badge tone={m.status === 'ready' ? 'teal' : 'amber'}>{r(m.status)}</Badge>
              </div>
              <h2>{m.name}</h2>
              <p className="mono">{m.version}</p>
              <p>
                {m.adapter === 'fixture'
                  ? r('fixture')
                  : m.adapter === 'mock'
                    ? r('mock')
                    : r('modelOutput')}
              </p>
              <div className="row wrap">
                {m.required_sequences.map((seq) => (
                  <Badge key={seq}>{seq}</Badge>
                ))}
              </div>
              {m.weights_sha256 && (
                <p className="hash" dir="ltr">
                  SHA-256: {m.weights_sha256}
                </p>
              )}
              {m.source_revision && (
                <p className="small muted">
                  {r('sourceRevision')}: {m.source_revision}
                </p>
              )}
              {id && (
                <details className="provenance">
                  <summary>{r('profile')}</summary>
                  <pre dir="ltr">{JSON.stringify(m.profile, null, 2)}</pre>
                </details>
              )}
              <div className="row wrap">
                {!id && (
                  <Link className="button" href={`/models/${m.id}`}>
                    {r('details')}
                  </Link>
                )}
                {canWrite && (
                  <button
                    className="button"
                    disabled={!!busy}
                    onClick={() => status(m, m.status === 'ready' ? 'disabled' : 'ready')}
                  >
                    {r(m.status === 'ready' ? 'disable' : 'activate')}
                  </button>
                )}
              </div>
              {canWrite && m.status === 'draft' && !m.weights_available && (
                <label className="artifact-upload">
                  <UploadCloud size={15} />
                  {r('weightsFile')}
                  <input
                    aria-label={r('weightsFile')}
                    type="file"
                    disabled={!!busy}
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      if (file) void weights(m, file);
                    }}
                  />
                </label>
              )}
            </section>
          );
        })}
        {!items?.length && <div className="state">{t('unavailable')}</div>}
      </div>
    </>
  );
}
