'use client';

import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useState } from 'react';
import { BrainCircuit, ScanLine } from 'lucide-react';
import { useAnatomyText } from '@/lib/anatomy-text';
import { useLocale } from '@/lib/i18n';
import { Loading, PageHeading } from './ui';

const Surface = dynamic(() => import('./anatomy-workspace'), { ssr: false, loading: Loading });
const Interior = dynamic(() => import('./reference-mri'), { ssr: false, loading: Loading });

export default function BrainExplorer() {
  const a = useAnatomyText();
  const router = useRouter();
  const { t } = useLocale();
  const [mode, setMode] = useState<'interior' | 'surface'>('interior');
  return (
    <div className="brain-explorer">
      <PageHeading
        eyebrow="STROKELENS / ANATOMY"
        title={a('explorer')}
        description={a('intro')}
        action={
          <Link className="button" href="/workspace">
            <ScanLine size={16} />
            {t('backToMri')}
          </Link>
        }
      />
      <div className="workspace-view-switch" role="group" aria-label={a('explorer')}>
        <button aria-pressed={mode === 'interior'} onClick={() => setMode('interior')}>
          <ScanLine size={17} />
          {a('inside')}
        </button>
        <button aria-pressed={mode === 'surface'} onClick={() => setMode('surface')}>
          <BrainCircuit size={17} />
          {a('surface')}
        </button>
      </div>
      {mode === 'interior' ? (
        <Interior />
      ) : (
        <div className="workspace-grid">
          <Surface onStudy={() => router.push('/workspace')} />
        </div>
      )}
    </div>
  );
}
