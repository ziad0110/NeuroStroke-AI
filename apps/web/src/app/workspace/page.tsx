'use client';
import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { type Study } from '@/lib/api';
import { useResource } from '@/lib/use-resource';
import { useLocale } from '@/lib/i18n';
import { Loading, ErrorState } from '@/components/ui';
export default function WorkspaceEntry() {
  const r = useResource<Study[]>('/studies');
  const router = useRouter();
  const { t } = useLocale();
  const target = r.data?.find((s) => s.sequences.length)?.id;
  useEffect(() => {
    if (target) router.replace(`/workspace/${target}`);
  }, [target, router]);
  if (r.loading || target) return <Loading />;
  if (r.error) return <ErrorState error={r.error} retry={r.reload} />;
  return (
    <div className="state">
      <h1>{t('noStudies')}</h1>
      <Link className="button primary" href="/studies/new">
        {t('new')}
      </Link>
    </div>
  );
}
