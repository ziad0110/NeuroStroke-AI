'use client';
import { useState } from 'react';
import type { Study } from '@/lib/api';
import { useResource } from '@/lib/use-resource';
import { useResearchText } from '@/lib/research-i18n';
import { ErrorState, Loading } from './ui';

export type StudyPage = { items: Study[]; total: number; limit: number; offset: number };
export function StudyPicker({
  projectId,
  value,
  onChange,
}: {
  projectId: string;
  value?: Study | null;
  onChange: (study: Study) => void;
}) {
  const r = useResearchText();
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(0);
  const list = useResource<StudyPage>(
    `/study-library?project_id=${projectId}&q=${encodeURIComponent(query)}&offset=${page * 10}&limit=10`,
  );
  return (
    <div className="study-picker">
      <label>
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
      {value && (
        <p className="source-label">
          {value.study_code} · {value.subject_code}
        </p>
      )}
      {list.loading ? (
        <Loading />
      ) : list.error ? (
        <ErrorState error={list.error} retry={list.reload} />
      ) : (
        <>
          <div className="study-choice-list">
            {list.data?.items.map((study) => (
              <button
                type="button"
                key={study.id}
                aria-pressed={value?.id === study.id}
                onClick={() => onChange(study)}
              >
                <strong>{study.study_code}</strong>
                <span className="small muted">
                  {study.subject_code} · {study.sequences.join(' / ') || '—'}
                </span>
              </button>
            ))}
          </div>
          <div className="row wrap small">
            <span>
              {r('total')}: {list.data?.total ?? 0}
            </span>
            <button
              type="button"
              className="button small-button"
              disabled={!page}
              onClick={() => setPage((n) => n - 1)}
            >
              {r('previous')}
            </button>
            <button
              type="button"
              className="button small-button"
              disabled={(page + 1) * 10 >= (list.data?.total ?? 0)}
              onClick={() => setPage((n) => n + 1)}
            >
              {r('next')}
            </button>
          </div>
        </>
      )}
    </div>
  );
}
