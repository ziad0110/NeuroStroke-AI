'use client';
import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { api, type Account } from '@/lib/api';
import { useResearchText } from '@/lib/research-i18n';

export function AccountSecurity({ account }: { account: Account }) {
  const r = useResearchText();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function password(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      await api('/auth/password', {
        method: 'PUT',
        body: JSON.stringify({
          current_password: form.get('current'),
          new_password: form.get('new'),
        }),
      });
      router.replace('/login');
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }
  async function revoke() {
    setBusy(true);
    setError('');
    try {
      await api('/auth/revoke-sessions', { method: 'POST' });
      router.replace('/login');
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }
  return (
    <section className="panel detail-panel research-form">
      <h2>{r('accountSecurity')}</h2>
      {account.has_password ? (
        <form className="research-form" onSubmit={password}>
          <label>
            {r('currentPassword')}
            <input
              type="password"
              name="current"
              required
              autoComplete="current-password"
              maxLength={256}
            />
          </label>
          <label>
            {r('newPassword')}
            <input
              type="password"
              name="new"
              required
              minLength={12}
              maxLength={256}
              autoComplete="new-password"
            />
          </label>
          <button className="button" disabled={busy}>
            {r('changePassword')}
          </button>
        </form>
      ) : (
        <p className="muted">{r('demoPassword')}</p>
      )}
      <button className="button" disabled={busy} onClick={revoke}>
        {r('revokeSessions')}
      </button>
      {error && (
        <div className="inline-error" role="alert">
          {error}
        </div>
      )}
    </section>
  );
}
