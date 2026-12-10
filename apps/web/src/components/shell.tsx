'use client';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import {
  Activity,
  BrainCircuit,
  PanelsTopLeft,
  Files,
  Database,
  Box,
  FlaskConical,
  Microscope,
  PencilRuler,
  GitCompareArrows,
  FileChartColumn,
  ShieldCheck,
  Settings,
  Moon,
  Sun,
  Languages,
  Plus,
  ChevronRight,
  LogOut,
  Menu,
  X,
  BookOpen,
  ChevronDown,
  HeartPulse,
  Cpu,
} from 'lucide-react';
import { useState } from 'react';
import { api, type Account } from '@/lib/api';
import { useResource } from '@/lib/use-resource';
import { useProject } from '@/lib/project-context';
import { useResearchText } from '@/lib/research-i18n';
import { useLocale } from '@/lib/i18n';
import { useAnatomyText } from '@/lib/anatomy-text';
import { ResearchNotice } from './ui';
import { useExperience } from '@/lib/experience-context';
const nav = [
  ['/guide', 'guide', BookOpen],
  ['/multi-agent', 'multiAgent', Cpu],
  ['/workspace', 'workspace', BrainCircuit],
  ['/anatomy', 'anatomy', BrainCircuit],
  ['/dashboard', 'dashboard', PanelsTopLeft],
  ['/studies', 'studies', Files],
  ['/datasets', 'datasets', Database],
  ['/models', 'models', Box],
  ['/experiments', 'experiments', FlaskConical],
  ['/lab/challenge', 'lab', Microscope],
  ['/annotations', 'annotations', PencilRuler],
  ['/comparisons', 'comparisons', GitCompareArrows],
  ['/reports', 'reports', FileChartColumn],
  ['/admin', 'admin', ShieldCheck],
] as const;
const advancedSections = new Set([
  'datasets',
  'models',
  'experiments',
  'lab',
  'annotations',
  'comparisons',
  'admin',
]);
function ProjectPicker() {
  const me = useResource<Account>('/me');
  const { projectId, selectProject } = useProject(me.data);
  const r = useResearchText();
  const router = useRouter();
  if (!me.data?.projects.length) return null;
  return (
    <select
      className="project-picker"
      aria-label={r('activeProject')}
      value={projectId}
      onChange={(e) => {
        selectProject(e.target.value);
        router.push('/studies');
      }}
    >
      {me.data.projects.map((project) => (
        <option key={project.id} value={project.id}>
          {project.name}
        </option>
      ))}
    </select>
  );
}
export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const { t, locale, theme, toggleLocale, toggleTheme } = useLocale();
  const { mode, setMode } = useExperience();
  const a = useAnatomyText();
  const [menu, setMenu] = useState(false);
  const publicPage = path === '/' || path === '/login' || path.startsWith('/patient');
  const ar = locale === 'ar';
  const advancedNav = nav.filter(([, key]) => advancedSections.has(key));
  const basicNav = nav.filter(([, key]) => !advancedSections.has(key));
  function renderNav([href, key, Icon]: (typeof nav)[number]) {
    return (
      <Link
        onClick={() => setMenu(false)}
        className={`nav-item ${path.startsWith(href) ? 'active' : ''}`}
        href={href}
        key={href}
        aria-current={path.startsWith(href) ? 'page' : undefined}
      >
        <Icon size={18} />
        <span>{href === '/anatomy' ? a('explorer') : t(key)}</span>
        {path.startsWith(href) && <span className="nav-dot" />}
      </Link>
    );
  }
  const name = path.startsWith('/workspace')
    ? t('workspace')
    : nav.find((n) => path.startsWith(n[0]))
      ? path.startsWith('/anatomy')
        ? a('explorer')
        : t(nav.find((n) => path.startsWith(n[0]))![1])
      : t('settings');
  return (
    <div className={publicPage ? 'public-shell' : 'app-shell'}>
      {!publicPage && (
        <aside className={`sidebar ${menu ? 'is-open' : ''}`}>
          <Link href="/" className="brand">
            <span className="brand-mark">
              <BrainCircuit size={26} />
            </span>
            <span>
              NeuroStroke <em>AI</em>
              <small>{t('studio')}</small>
            </span>
          </Link>
          <Link
            href="/studies/new"
            className="button primary new-analysis"
            onClick={() => setMenu(false)}
          >
            <Plus size={18} />
            {t('new')}
          </Link>
          <div className="nav-caption">{t('workspace')}</div>
          <nav aria-label={t('workspace')}>
            {basicNav.map(renderNav)}
            {mode === 'simple' ? (
              <details
                className="advanced-navigation"
                key={path.split('/')[1]}
                open={advancedNav.some(([href]) => path.startsWith(href))}
              >
                <summary>
                  <FlaskConical size={17} />
                  <span>{ar ? 'أدوات البحث المتقدمة' : 'Advanced research tools'}</span>
                  <ChevronDown size={14} />
                </summary>
                <p>
                  {ar
                    ? 'التجارب والنماذج والمراجعة والإدارة، حسب صلاحيات حسابك.'
                    : 'Experiments, models, review and administration, subject to your account permissions.'}
                </p>
                {advancedNav.map(renderNav)}
              </details>
            ) : (
              advancedNav.map(renderNav)
            )}
          </nav>
          <div className="sidebar-bottom">
            <div className="project-card">
              <span className="live-dot" />
              <div>
                Evidence Studio<small>{t('phase')}</small>
              </div>
              <Activity size={17} />
            </div>
            <Link className="nav-item" href="/patient">
              <HeartPulse size={18} />
              {t('patientPortal')}
            </Link>
            <Link className="nav-item" href="/settings">
              <Settings size={18} />
              {t('settings')}
            </Link>
            <button
              className="nav-item"
              onClick={async () => {
                await api('/auth/logout', { method: 'POST' });
                router.push('/login');
              }}
            >
              <LogOut size={18} />
              {t('logout')}
            </button>
          </div>
        </aside>
      )}
      <div className="app-main">
        <header className="topbar">
          {publicPage ? (
            <Link href="/" className="brand compact">
              <BrainCircuit size={27} />
              <span>
                NeuroStroke <em>AI</em>
              </span>
            </Link>
          ) : (
            <div className="breadcrumb">
              <button
                className="icon-button mobile-menu"
                aria-label="Menu"
                onClick={() => setMenu(!menu)}
              >
                {menu ? <X /> : <Menu />}
              </button>
              <span>Evidence Studio</span>
              <ChevronRight size={14} />
              <strong>{name}</strong>
            </div>
          )}
          <div className="topbar-actions">
            {!publicPage && (
              <div
                className="experience-toggle"
                role="group"
                aria-label={ar ? 'طريقة عرض الأدوات' : 'Tool display mode'}
              >
                <button
                  type="button"
                  aria-pressed={mode === 'simple'}
                  onClick={() => setMode('simple')}
                >
                  {ar ? 'مبسّط' : 'Simple'}
                </button>
                <button
                  type="button"
                  aria-pressed={mode === 'advanced'}
                  onClick={() => setMode('advanced')}
                >
                  {ar ? 'متقدم' : 'Advanced'}
                </button>
              </div>
            )}
            {!publicPage && <ProjectPicker />}
            <span className="research-pill">
              <span className="live-dot" />
              {t('research')}
            </span>
            <button
              title={t('language')}
              aria-label="Toggle language"
              className="icon-button"
              onClick={toggleLocale}
            >
              <Languages size={18} />
            </button>
            <button
              title={t('theme')}
              aria-label="Toggle theme"
              className="icon-button"
              onClick={toggleTheme}
            >
              {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
            </button>
            {!publicPage && (
              <Link href="/settings" className="avatar" aria-label={t('settings')}>
                R
              </Link>
            )}
          </div>
        </header>
        <main id="main-content" className={publicPage ? 'public-content' : 'page-content'}>
          {children}
        </main>
        <footer>
          <ResearchNotice />
          <span>
            NeuroStroke AI <span className="muted">/ 0.1.0</span>
          </span>
        </footer>
      </div>
    </div>
  );
}
