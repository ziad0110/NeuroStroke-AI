'use client';
import Link from 'next/link';
import { useState } from 'react';
import { ArrowUpRight, BookOpen, BrainCircuit, Compass, Play, Search } from 'lucide-react';
import { useLocale } from '@/lib/i18n';
import { useExperience } from '@/lib/experience-context';
import { features, glossary, localize } from '@/lib/learning-content';
import { useResource } from '@/lib/use-resource';
import { useProject } from '@/lib/project-context';
import { ApiError, type Account } from '@/lib/api';
import { Badge, ErrorState, PageHeading } from '@/components/ui';

function SampleEntry() {
  const { locale } = useLocale();
  const me = useResource<Account>('/me');
  const { projectId } = useProject(me.data);
  const overview = useResource<{ demo_study_id: string | null }>(
    projectId ? `/overview?project_id=${projectId}` : '',
  );
  if (me.loading || overview.loading)
    return (
      <p role="status">
        {locale === 'ar' ? 'جارٍ التحقق من العينة المتاحة…' : 'Checking the available sample…'}
      </p>
    );
  if (me.error)
    return me.error instanceof ApiError && me.error.status === 401 ? (
      <Link href="/login?next=guide" className="button primary">
        {locale === 'ar' ? 'سجّل الدخول لتجربة العينة' : 'Sign in to try the sample'}
        <ArrowUpRight size={16} />
      </Link>
    ) : (
      <ErrorState error={me.error} retry={me.reload} />
    );
  if (overview.error) return <ErrorState error={overview.error} retry={overview.reload} />;
  // Never substitute a real study when this project has no synthetic sample.
  if (!overview.data?.demo_study_id)
    return (
      <p className="muted">
        {locale === 'ar'
          ? 'لا توجد عينة اصطناعية في المشروع المختار. يمكنك استكشاف المرجع التشريحي أو اختيار مشروع آخر.'
          : 'This project has no synthetic sample. Explore the anatomical reference or choose another project.'}
      </p>
    );
  return (
    <Link className="button primary" href={`/workspace/${overview.data.demo_study_id}?tour=1`}>
      <Play size={16} />
      {locale === 'ar' ? 'ابدأ الجولة على العينة الاصطناعية' : 'Start the synthetic sample tour'}
    </Link>
  );
}

export default function GuidePage() {
  const { locale } = useLocale();
  const { mode, setMode } = useExperience();
  const [query, setQuery] = useState('');
  const ar = locale === 'ar';
  const visible = features.filter((feature) =>
    [feature.name, ...feature.title, ...feature.purpose, ...feature.audience]
      .join(' ')
      .toLocaleLowerCase()
      .includes(query.trim().toLocaleLowerCase()),
  );
  return (
    <div className="learning-page">
      <PageHeading
        eyebrow="NEUROSTROKE / GUIDE"
        title={ar ? 'ابدأ هنا' : 'Start here'}
        description={
          ar
            ? 'تعرّف على الأدوات، ثم جرّبها خطوة بخطوة. لا تحتاج إلى خبرة سابقة بالتصوير الطبي.'
            : 'Understand the tools, then try them step by step. No prior imaging experience is needed.'
        }
      />
      <section className="panel learning-hero">
        <div className="learning-hero-copy">
          <Badge tone="teal">
            {ar ? 'من الصورة إلى نتيجة قابلة للفهم' : 'From an image to an understandable result'}
          </Badge>
          <h2>{ar ? 'كل أداة لها سؤال تجيب عنه.' : 'Each tool answers a question.'}</h2>
          <p>
            {ar
              ? 'ابدأ بمشاهدة الصور وفهم التحديد. انتقل إلى التجارب وتقييم النماذج عندما تحتاج إلى الإجابة: كيف نعرف أن النموذج يعمل جيدًا؟'
              : 'Start by viewing images and understanding the selection. Move to experiments and model evaluation when you need to answer: how do we know the model works well?'}
          </p>
          <div className="row wrap">
            <a className="button" href="#features">
              <BookOpen size={16} />
              {ar ? 'افهم الميزات' : 'Understand the features'}
            </a>
            <a className="text-link" href="#glossary">
              {ar ? 'قاموس المصطلحات' : 'Term glossary'}
            </a>
          </div>
        </div>
        <div className="learning-mode-card">
          <Compass size={28} />
          <strong>{ar ? 'اختر طريقة العرض المناسبة لك' : 'Choose how you explore'}</strong>
          <p>
            {ar
              ? 'المبسّط يوضح الأدوات ويجمع خيارات البحث في قائمة قابلة للفتح. المتقدم يعرض جميع روابط الأدوات مباشرة. الصلاحيات واحدة في الوضعين.'
              : 'Simple explains tools and groups research options in an expandable menu. Advanced shows every tool link directly. Both modes keep the same account permissions.'}
          </p>
          <button
            className="button"
            onClick={() => setMode(mode === 'simple' ? 'advanced' : 'simple')}
          >
            {mode === 'simple'
              ? ar
                ? 'التبديل إلى المتقدم'
                : 'Switch to advanced'
              : ar
                ? 'التبديل إلى المبسّط'
                : 'Switch to simple'}
          </button>
        </div>
      </section>
      <section className="learning-paths" aria-label={ar ? 'مسارات البداية' : 'Ways to start'}>
        <article className="panel learning-path">
          <span className="learning-number">01</span>
          <h2>{ar ? 'جرّب فحصًا تعليميًا' : 'Try an educational scan'}</h2>
          <p>
            {ar
              ? 'تعلّم عرض المقاطع والتحديد والمقارنة والقياسات باستخدام عينة هندسية اصطناعية؛ دون بيانات مرضى أو تشغيل نموذج.'
              : 'Learn slices, masks, comparison and measurements using a synthetic geometric sample, without patient data or a model run.'}
          </p>
          <SampleEntry />
        </article>
        <article className="panel learning-path">
          <BrainCircuit size={28} />
          <h2>{ar ? 'استكشف الدماغ' : 'Explore the brain'}</h2>
          <p>
            {ar
              ? 'ابدأ بمرجع تشريحي تفاعلي دون رفع ملفات. هذا المرجع مستقل عن أي فحص خاص بالمستخدم.'
              : 'Explore an interactive anatomical reference without uploading files. It is separate from any user scan.'}
          </p>
          <Link className="button" href="/anatomy">
            {ar ? 'افتح مستكشف الدماغ' : 'Open brain explorer'}
            <ArrowUpRight size={16} />
          </Link>
        </article>
      </section>
      <section className="panel learning-roadmap">
        <h2>{ar ? 'كيف ترتبط أدوات المشروع؟' : 'How do the project tools connect?'}</h2>
        <ol>
          {[
            [
              ar ? 'الفحوص' : 'Scans',
              ar
                ? 'أضف صور البحث أو اختر عينة متاحة.'
                : 'Add research images or choose an available sample.',
            ],
            [
              ar ? 'التجهيز والنموذج' : 'Preparation & model',
              ar
                ? 'طابق تجهيز الصور مع متطلبات نموذجكم؛ التدريب يتم خارج المنصة.'
                : 'Match preparation to your model requirements; training happens outside this app.',
            ],
            [
              ar ? 'الاستكشاف والمراجعة' : 'Exploration & review',
              ar
                ? 'شاهد التحديد وافحصه مع مراجع مؤهل.'
                : 'Inspect the selection with a qualified reviewer.',
            ],
            [
              ar ? 'التقييم والتقرير' : 'Evaluation & report',
              ar
                ? 'قارن بمرجع مستقل واحفظ النتائج ومصادرها.'
                : 'Compare with an independent reference and save results with their sources.',
            ],
          ].map(([title, text]) => (
            <li key={title}>
              <strong>{title}</strong>
              <span>{text}</span>
            </li>
          ))}
        </ol>
        <p className="small muted">
          {ar
            ? 'هذه خريطة عمل؛ الجولة التعليمية تستعرض العينة فقط ولا تنفذ تدريبًا أو مراجعة أو تشخيصًا.'
            : 'This is a workflow overview. The sample tour only demonstrates exploration; it does not train, review or diagnose.'}
        </p>
      </section>
      <section id="features" className="learning-section">
        <div className="learning-section-heading">
          <div>
            <div className="eyebrow">FEATURE GUIDE</div>
            <h2>{ar ? 'دليل الميزات' : 'Feature guide'}</h2>
          </div>
          <label className="learning-search">
            <Search size={17} />
            <span className="sr-only">{ar ? 'ابحث في الميزات' : 'Search features'}</span>
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder={ar ? 'اسم الأداة أو ما تريد فعله…' : 'Tool name or what you want to do…'}
              type="search"
            />
          </label>
        </div>
        <p className="muted">
          {ar
            ? 'وجود الأداة لا يعني أن مدخلاتها متوفرة لكل فحص. راجع حالة الجاهزية ومصدر النتيجة داخل الأداة.'
            : 'A tool may need inputs that are missing for a particular scan. Check its readiness and result source.'}
        </p>
        <p role="status" className="small muted">
          {visible.length} / {features.length} {ar ? 'ميزة' : 'features'}
        </p>
        <div className="learning-feature-grid">
          {visible.map((feature) => (
            <article
              className="panel learning-feature"
              id={`feature-${feature.id}`}
              key={feature.id}
            >
              <span className="eyebrow">{feature.name}</span>
              <h3>{localize(feature.title, locale)}</h3>
              <span className="learning-audience">{localize(feature.audience, locale)}</span>
              <p>{localize(feature.purpose, locale)}</p>
              <dl>
                <dt>{ar ? 'ماذا تحتاج؟' : 'What do you need?'}</dt>
                <dd>{localize(feature.needs, locale)}</dd>
                <dt>{ar ? 'ماذا تعني النتيجة؟' : 'What does the result mean?'}</dt>
                <dd>{localize(feature.result, locale)}</dd>
                <dt>{ar ? 'ماذا أفعل بعدها؟' : 'What comes next?'}</dt>
                <dd>{localize(feature.next, locale)}</dd>
              </dl>
              <Link href={feature.href} className="text-link">
                {ar ? 'افتح الأداة' : 'Open tool'}
                <ArrowUpRight size={15} />
              </Link>
            </article>
          ))}
        </div>
        {!visible.length && (
          <div className="panel learning-empty">
            <p>
              {ar
                ? 'لا توجد ميزة مطابقة. جرّب كلمة أخرى أو امسح البحث.'
                : 'No matching feature. Try another word or clear the search.'}
            </p>
            <button className="button" onClick={() => setQuery('')}>
              {ar ? 'عرض كل الميزات' : 'Show all features'}
            </button>
          </div>
        )}
      </section>
      <section id="glossary" className="learning-section">
        <div className="eyebrow">GLOSSARY</div>
        <h2>{ar ? 'المصطلحات ببساطة' : 'Terms in plain language'}</h2>
        <div className="learning-glossary">
          {glossary.map((term) => (
            <article className="panel" id={`term-${term.id}`} key={term.id}>
              <h3>{localize(term.name, locale)}</h3>
              <p>{localize(term.meaning, locale)}</p>
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
