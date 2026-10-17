'use client';
import Link from 'next/link';
import { useState } from 'react';
import { ArrowUpRight, ScanLine, Plus, Files } from 'lucide-react';
import { type Study, type Account } from '@/lib/api';
import { useLocale } from '@/lib/i18n';
import { useProject } from '@/lib/project-context';
import { useResource } from '@/lib/use-resource';
import { useResearchText } from '@/lib/research-i18n';
import type { StudyPage } from './study-picker';
import { Badge, Loading, ErrorState } from './ui';
export function StudyLibrary({ account }: { account: Account }) {
  const { projectId } = useProject(account);
  return <PagedStudies key={projectId} projectId={projectId} />;
}
function PagedStudies({ projectId }: { projectId: string }) {
  const r = useResearchText();
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(0);
  const list = useResource<StudyPage>(
    projectId
      ? `/study-library?project_id=${projectId}&q=${encodeURIComponent(query)}&offset=${page * 30}&limit=30`
      : '',
  );
  return (
    <>
      <label className="library-search">
        {r('searchStudies')}
        <input
          aria-label={r('searchStudies')}
          value={query}
          maxLength={80}
          onChange={(e) => {
            setQuery(e.target.value);
            setPage(0);
          }}
        />
      </label>
      {list.loading ? (
        <Loading />
      ) : list.error ? (
        <ErrorState error={list.error} retry={list.reload} />
      ) : (
        <StudyTable studies={list.data?.items ?? []} total={list.data?.total ?? 0} />
      )}
      <div className="row wrap pagination">
        <span>
          {r('total')}: {list.data?.total ?? 0}
        </span>
        <button className="button" disabled={!page} onClick={() => setPage((n) => n - 1)}>
          {r('previous')}
        </button>
        <span>{page + 1}</span>
        <button
          className="button"
          disabled={(page + 1) * 30 >= (list.data?.total ?? 0)}
          onClick={() => setPage((n) => n + 1)}
        >
          {r('next')}
        </button>
      </div>
    </>
  );
}
export function StudyTable({ studies, total }: { studies: Study[]; total?: number }) {
  const { t, locale } = useLocale();
  const r = useResearchText();
  return (
    <section className="panel studies-panel">
      <div className="panel-title">
        <div className="row">
          <Files size={18} />
          <h2>{t('recent')}</h2>
          <Badge>{total ?? studies.length}</Badge>
        </div>
      </div>
      {!studies.length ? (
        <div className="state">
          <ScanLine />
          <h2>{studies.length ? t('noResults') : t('noStudies')}</h2>
          <Link className="button" href="/studies/new">
            <Plus size={16} />
            {t('new')}
          </Link>
        </div>
      ) : (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>{t('code')}</th>
                <th>{t('subject')}</th>
                <th>{t('sequences')}</th>
                <th>{t('status')}</th>
                <th>{t('created')}</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {studies.map((s) => (
                <tr key={s.id}>
                  <td>
                    <Link className="study-code" href={`/studies/${s.id}`}>
                      <span className="scan-tile">
                        <ScanLine size={21} />
                      </span>
                      <span>
                        {s.study_code}
                        <small>{s.is_demo ? t('demo') : 'NIfTI / Research'}</small>
                      </span>
                    </Link>
                  </td>
                  <td className="mono">{s.subject_code}</td>
                  <td>
                    <div className="row gap-small">
                      {s.sequences.length
                        ? s.sequences.map((seq) => <Badge key={seq}>{seq}</Badge>)
                        : '—'}
                    </div>
                  </td>
                  <td>
                    <Badge
                      tone={['passed', 'file_valid'].includes(s.qc_status) ? 'teal' : 'neutral'}
                    >
                      {['passed', 'file_valid'].includes(s.qc_status)
                        ? r('fileValid')
                        : t('pending')}
                    </Badge>
                  </td>
                  <td className="muted">
                    {new Date(s.created_at).toLocaleDateString(locale, { timeZone: 'Asia/Aden' })}
                  </td>
                  <td>
                    <Link
                      className="icon-button"
                      href={`/workspace/${s.id}`}
                      aria-label={`${t('open')} ${s.study_code}`}
                    >
                      <ArrowUpRight size={19} />
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
