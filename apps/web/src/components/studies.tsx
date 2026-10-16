'use client';
import Link from 'next/link';
import { useState } from 'react';
import { ArrowUpRight, Search, ScanLine, Plus, Files } from 'lucide-react';
import { type Study } from '@/lib/api';
import { useLocale } from '@/lib/i18n';
import { Badge } from './ui';
export function StudyTable({ studies }: { studies: Study[] }) {
  const { t, locale } = useLocale();
  const [filter, setFilter] = useState('');
  const filtered = studies.filter((s) =>
    `${s.study_code} ${s.subject_code}`.toLowerCase().includes(filter.toLowerCase()),
  );
  return (
    <section className="panel studies-panel">
      <div className="panel-title">
        <div className="row">
          <Files size={18} />
          <h2>{t('recent')}</h2>
          <Badge>{studies.length}</Badge>
        </div>
        <label className="search-field">
          <Search size={16} />
          <input
            aria-label={t('search')}
            placeholder={t('search')}
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
        </label>
      </div>
      {!filtered.length ? (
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
              {filtered.map((s) => (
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
                    <Badge tone={s.qc_status === 'passed' ? 'teal' : 'neutral'}>
                      {s.qc_status === 'passed' ? t('ready') : t('pending')}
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
