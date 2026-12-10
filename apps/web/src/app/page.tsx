'use client';
import Link from 'next/link';
import {
  ArrowUpRight,
  Scan,
  Fingerprint,
  GitBranch,
  MoveUpRight,
  Orbit,
  Layers3,
} from 'lucide-react';
import { useLocale } from '@/lib/i18n';
import { Badge } from '@/components/ui';
export default function Landing() {
  const { t } = useLocale();
  return (
    <div className="landing">
      <section className="hero">
        <div className="hero-copy">
          <Badge tone="teal">{t('phase')}</Badge>
          <h1>{t('landingTitle')}</h1>
          <p>{t('landingDesc')}</p>
          <div className="row">
            <Link href="/login" className="button primary large">
              {t('start')}
              <ArrowUpRight size={19} />
            </Link>
            <Link href="/patient" className="button large">
              {t('patientPortal')}
              <MoveUpRight size={17} />
            </Link>
            <Link href="/studies" className="text-link">
              {t('studies')}
              <MoveUpRight size={16} />
            </Link>
            <Link href="/guide" className="text-link">
              {t('guide')}
            </Link>
          </div>
          <div className="hero-tags">
            <span>DWI</span>
            <span>ADC</span>
            <span>FLAIR</span>
            <span>NIfTI / 3D</span>
          </div>
        </div>
        <div className="hero-art" aria-hidden="true">
          <div className="orbital orbital-one" />
          <div className="orbital orbital-two" />
          <div className="orbital orbital-three" />
          <div className="hero-scan">
            <Scan size={158} strokeWidth={0.6} />
            <Fingerprint className="fingerprint" size={100} strokeWidth={0.8} />
          </div>
          <span className="art-coordinate">
            X +32.0 / Y −14.0 / Z +48.0
            <br />
            CONCEPTUAL COORDINATES
          </span>
          <div className="art-label">
            <span className="live-dot" />
            STROKELENS<span>01 / EVIDENCE IN CONTEXT</span>
          </div>
        </div>
      </section>
      <section className="feature-grid">
        {[
          [Scan, 'StrokeLens', t('workspace')],
          [Fingerprint, t('dna'), t('dnaDesc')],
          [GitBranch, t('replay'), t('replayDesc')],
        ].map(([Icon, title, desc], i) => {
          const I = Icon as typeof Scan;
          return (
            <div className="feature-card" key={i}>
              <span className="feature-number">0{i + 1}</span>
              <I size={24} />
              <h2>{title as string}</h2>
              <p>{desc as string}</p>
            </div>
          );
        })}
      </section>
      <div className="landing-foot">
        <Orbit size={17} />
        <span>Explore the Lesion. Examine the Evidence. Challenge the Model.</span>
        <Layers3 size={17} />
      </div>
    </div>
  );
}
