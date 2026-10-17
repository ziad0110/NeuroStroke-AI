'use client';
import { useRouter } from 'next/navigation';
import { ShieldCheck } from 'lucide-react';
import { type Account } from '@/lib/api';
import { useResource } from '@/lib/use-resource';
import { useLocale } from '@/lib/i18n';
import { PageHeading, Loading, ErrorState } from '@/components/ui';
import { SequenceUpload } from '@/components/sequence-upload';
export default function Upload() {
  const { t } = useLocale();
  const router = useRouter();
  const me = useResource<Account>('/me');
  if (me.loading) return <Loading />;
  if (me.error) return <ErrorState error={me.error} retry={me.reload} />;
  return (
    <>
      <PageHeading eyebrow="STUDIES / NEW" title={t('upload')} description={t('uploadDesc')} />
      <div className="upload-layout">
        <SequenceUpload account={me.data!} onComplete={(id) => router.push(`/workspace/${id}`)} />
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
