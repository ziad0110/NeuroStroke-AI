'use client';
import Link from 'next/link';
import { Plus } from 'lucide-react';
import { useLocale } from '@/lib/i18n';
import { useResource } from '@/lib/use-resource';
import { type Account } from '@/lib/api';
import { Loading, ErrorState, PageHeading } from '@/components/ui';
import { StudyLibrary } from '@/components/studies';
import { FeatureHelp } from '@/components/feature-help';
export default function Studies() {
  const { t } = useLocale();
  const { data, error, loading, reload } = useResource<Account>('/me');
  return (
    <>
      <PageHeading
        eyebrow="RESEARCH / MRI"
        title={t('studies')}
        description={t('notPatient')}
        action={
          <Link className="button primary" href="/studies/new">
            <Plus size={17} />
            {t('new')}
          </Link>
        }
      />
      <FeatureHelp feature="studies" />
      {loading ? (
        <Loading />
      ) : error ? (
        <ErrorState error={error} retry={reload} />
      ) : (
        data && <StudyLibrary account={data} />
      )}
    </>
  );
}
