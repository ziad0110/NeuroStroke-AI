'use client';
import { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import Link from 'next/link';
import { type Account } from '@/lib/api';
import { useProject } from '@/lib/project-context';
import type { StudyPage } from '@/components/study-picker';
import { useResource } from '@/lib/use-resource';
import { useLocale } from '@/lib/i18n';
import { Loading, ErrorState } from '@/components/ui';
export default function WorkspaceEntry() {
  const me = useResource<Account>('/me');
  if (me.loading) return <Loading />;
  if (me.error) return <ErrorState error={me.error} retry={me.reload} />;
  return me.data && <ProjectWorkspace account={me.data} />;
}
function ProjectWorkspace({ account }: { account: Account }) {
  const { projectId } = useProject(account);
  const r = useResource<StudyPage>(
    projectId ? `/study-library?project_id=${projectId}&has_images=true&limit=1` : '',
  );
  const router = useRouter();
  const { t } = useLocale();
  const target = r.data?.items[0]?.id;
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
