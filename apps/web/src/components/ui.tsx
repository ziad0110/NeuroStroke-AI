'use client';
import Link from 'next/link';
import { AlertCircle, ArrowRight, LoaderCircle, FlaskConical } from 'lucide-react';
import { ApiError } from '@/lib/api';
import { useLocale } from '@/lib/i18n';
export function Loading() {
  const { t } = useLocale();
  return (
    <div className="state" role="status">
      <LoaderCircle className="spin" />
      <p>{t('loading')}</p>
    </div>
  );
}
export function ErrorState({ error, retry }: { error: Error; retry?: () => void }) {
  const { t } = useLocale();
  const denied = error instanceof ApiError && error.status === 401;
  return (
    <div className="state error" role="alert">
      <AlertCircle />
      <h2>
        {denied
          ? t('signRequired')
          : error instanceof ApiError && error.status === 403
            ? t('unauthorized')
            : error.message.includes('fetch') || error.message.includes('502')
              ? t('backendError')
              : error.message}
      </h2>
      {denied ? (
        <Link className="button primary" href="/login">
          {t('login')}
          <ArrowRight size={16} />
        </Link>
      ) : (
        retry && (
          <button className="button" onClick={retry}>
            {t('retry')}
          </button>
        )
      )}
    </div>
  );
}
export function ResearchNotice() {
  const { t } = useLocale();
  return (
    <div className="research-notice">
      <FlaskConical size={14} />
      <strong>{t('research')}</strong>
      <span>{t('disclaimer')}</span>
    </div>
  );
}
export function Badge({
  children,
  tone = 'neutral',
}: {
  children: React.ReactNode;
  tone?: 'neutral' | 'teal' | 'amber';
}) {
  return <span className={`badge ${tone}`}>{children}</span>;
}
export function PageHeading({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        {eyebrow && <div className="eyebrow">{eyebrow}</div>}
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {action}
    </div>
  );
}
