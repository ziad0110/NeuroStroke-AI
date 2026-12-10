'use client';
import { useState } from 'react';
import { useRouter } from 'next/navigation';
import { BrainCircuit, ArrowRight, FlaskConical, LoaderCircle } from 'lucide-react';
import { api } from '@/lib/api';
import { useLocale } from '@/lib/i18n';
import { Badge } from '@/components/ui';
export default function Login() {
  const { t } = useLocale();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function signIn(demo: boolean, form?: FormData) {
    setBusy(true);
    setError('');
    try {
      await api(demo ? '/auth/demo' : '/auth/login', {
        method: 'POST',
        body: demo
          ? undefined
          : JSON.stringify({ email: form?.get('email'), password: form?.get('password') }),
      });
      const next = new URLSearchParams(window.location.search).get('next');
      router.push(next === 'guide' ? '/guide' : next === 'patient' ? '/patient' : '/dashboard');
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="login-wrap">
      <div className="login-story">
        <div className="eyebrow">NEUROSTROKE AI / EVIDENCE STUDIO</div>
        <h1>{t('subtitle')}</h1>
        <p>{t('landingDesc')}</p>
        <BrainCircuit size={120} strokeWidth={0.7} />
        <Badge tone="amber">{t('research')}</Badge>
      </div>
      <section className="panel login-card">
        <span className="brand-mark">
          <BrainCircuit />
        </span>
        <h2>{t('signRequired')}</h2>
        <p>{t('loginDesc')}</p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void signIn(false, new FormData(e.currentTarget));
          }}
        >
          <label>
            {t('email')}
            <input name="email" type="email" autoComplete="username" required />
          </label>
          <label>
            {t('password')}
            <input name="password" type="password" autoComplete="current-password" required />
          </label>
          <button className="button primary" disabled={busy}>
            {busy ? <LoaderCircle className="spin" size={18} /> : <ArrowRight size={18} />}{' '}
            {t('login')}
          </button>
        </form>
        <div className="divider">DEMO</div>
        <button className="button demo-login" disabled={busy} onClick={() => void signIn(true)}>
          <FlaskConical size={18} />
          {t('demoLogin')}
        </button>
        <p className="small muted">{t('synthetic')}</p>
        {error && (
          <div role="alert" className="inline-error">
            {error}
          </div>
        )}
      </section>
    </div>
  );
}
