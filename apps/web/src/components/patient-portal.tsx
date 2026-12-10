'use client';
import { useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import {
  AlertTriangle,
  Activity,
  Apple,
  CheckCircle2,
  ClipboardCopy,
  FileDown,
  HeartPulse,
  PhoneCall,
  Pill,
  ShieldAlert,
  Sparkles,
  UserCheck,
} from 'lucide-react';
import { api, ApiError } from '@/lib/api';
import { useLocale } from '@/lib/i18n';

type BeFastResponse = {
  emergency_alert: boolean;
  triggered_count: number;
  triggered_symptoms: Array<{ key: string; label_ar: string; label_en: string }>;
  onset_time_note: string | null;
  urgency_level: string;
  headline_ar: string;
  headline_en: string;
  action_ar: string;
  action_en: string;
};

type WellnessGuidance = {
  disclaimer_ar: string;
  disclaimer_en: string;
  safety_alerts: Array<{
    code: string;
    severity: string;
    title_ar: string;
    title_en: string;
    detail_ar: string;
    detail_en: string;
  }>;
  nutrition_plan: Array<{
    id: string;
    slot_ar: string;
    slot_en: string;
    idea_ar: string;
    idea_en: string;
    benefit_ar: string;
    benefit_en: string;
  }>;
  exercise_plan: Array<{
    id: string;
    name_ar: string;
    name_en: string;
    level: string;
    steps_ar: string;
    steps_en: string;
    safety_ar: string;
    safety_en: string;
  }>;
  daily_habits: Array<{ id: string; ar: string; en: string }>;
};

type PatientStudy = {
  study_id: string;
  study_code: string;
  subject_code: string;
  is_demo: boolean;
  created_at: string;
  sequences: string[];
  has_measurement: boolean;
  volume_ml: number | null;
  components: number | null;
  plain_summary_ar: string;
  plain_summary_en: string;
  rre90: {
    score: number;
    max_score: number;
    risk_band: string;
    risk_band_ar: string;
    imaging_points: number;
    clinical_points: number;
    educational_summary_ar: string;
    educational_summary_en: string;
  };
  date_prediction_scientific_note_ar: string;
  date_prediction_scientific_note_en: string;
  notice_ar: string;
  notice_en: string;
};

type PatientOverview = {
  user_display_name: string;
  studies: PatientStudy[];
  reports: Array<{
    id: string;
    study_id: string;
    language: string;
    created_at: string;
    download_path: string;
  }>;
  default_guidance: WellnessGuidance;
  research_use_only: boolean;
};

type DailyState = {
  date: string;
  meds: Record<string, boolean>;
  bpLogs: Array<{ time: string; systolic: number; diastolic: number }>;
};

const STORAGE_KEY = 'basira_patient_daily_v1';

const DEFAULT_MEDS = [
  {
    id: 'med-thinner',
    ar: 'دواء السيولة / الأسبرين (صباحًا)',
    en: 'Blood thinner / Aspirin (Morning)',
  },
  { id: 'med-bp', ar: 'دواء ضغط الدم', en: 'Blood pressure medication' },
  { id: 'med-statin', ar: 'دواء الكوليسترول (الستاتين)', en: 'Cholesterol medication (Statin)' },
  { id: 'med-evening', ar: 'الجرعة المسائية الموصوفة', en: 'Evening prescribed dose' },
];

function todayKey() {
  return new Date().toISOString().slice(0, 10);
}

function bpStatus(sys: number, dia: number, ar: boolean) {
  if (sys >= 180 || dia >= 120) {
    return {
      tone: 'critical',
      label: ar
        ? 'ارتفاع خطر جدًا — تواصل مع الطوارئ أو طبيبك فورًا!'
        : 'Hypertensive crisis — contact emergency care or your doctor immediately!',
    };
  }
  if (sys >= 140 || dia >= 90) {
    return {
      tone: 'warn',
      label: ar
        ? 'مرتفع — أعد القياس بعد 5 دقائق راحة وأبلغ طبيبك'
        : 'High — rest 5 minutes, re-check, and inform your doctor',
    };
  }
  if (sys >= 130 || dia >= 80) {
    return {
      tone: 'moderate',
      label: ar
        ? 'مرتفع قليلًا — واصل المتابعة وتقليل الملح'
        : 'Slightly elevated — continue low-sodium tracking',
    };
  }
  return {
    tone: 'good',
    label: ar ? 'ضمن النطاق الجيد' : 'Within good target range',
  };
}

export function PatientPortal() {
  const { locale } = useLocale();
  const ar = locale === 'ar';

  const [tab, setTab] = useState<'befast' | 'scans' | 'daily' | 'wellness'>('befast');
  const [caregiverMode, setCaregiverMode] = useState(false);

  // BE-FAST state
  const [befastInput, setBefastInput] = useState({
    balance_loss: false,
    eye_vision_change: false,
    face_drooping: false,
    arm_weakness: false,
    speech_difficulty: false,
    onset_time_note: '',
  });
  const [befastResult, setBefastResult] = useState<BeFastResponse | null>(null);
  const [befastBusy, setBefastBusy] = useState(false);

  // Scans & Reports state
  const [overview, setOverview] = useState<PatientOverview | null>(null);
  const [authNeeded, setAuthNeeded] = useState(false);
  const [overviewBusy, setOverviewBusy] = useState(false);
  const [overviewError, setOverviewError] = useState<string | null>(null);

  // Daily Care state
  const [daily, setDaily] = useState<DailyState>({
    date: todayKey(),
    meds: {},
    bpLogs: [],
  });
  const [sysInput, setSysInput] = useState('124');
  const [diaInput, setDiaInput] = useState('78');
  const [copiedNotice, setCopiedNotice] = useState(false);

  // Wellness & Safety Check state
  const [profile, setProfile] = useState({
    has_dysphagia: false,
    takes_warfarin: false,
    has_balance_impairment: false,
    has_diabetes: false,
    has_hypertension: true,
    mobility_level: 'walking_with_care' as 'seated_only' | 'walking_with_care' | 'independent',
  });
  const [guidance, setGuidance] = useState<WellnessGuidance | null>(null);
  const [guidanceBusy, setGuidanceBusy] = useState(false);

  // Load persisted daily tracker safely after mount without synchronous setState in effect
  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (!active) return;
      try {
        const raw = window.localStorage.getItem(STORAGE_KEY);
        if (raw) {
          const parsed = JSON.parse(raw) as DailyState;
          if (parsed.date === todayKey()) {
            setDaily(parsed);
          }
        }
      } catch {
        /* ignore localStorage restrictions */
      }
    });
    return () => {
      active = false;
    };
  }, []);

  const persistDaily = useCallback((next: DailyState) => {
    setDaily(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      /* ignore localStorage restrictions */
    }
  }, []);

  const refreshOverview = useCallback(async () => {
    setOverviewBusy(true);
    setOverviewError(null);
    try {
      const data = await api<PatientOverview>('/patient/overview');
      setOverview(data);
      setAuthNeeded(false);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setAuthNeeded(true);
      } else {
        setOverviewError(err instanceof Error ? err.message : 'Unable to load scan summary');
      }
    } finally {
      setOverviewBusy(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    api<PatientOverview>('/patient/overview')
      .then((data) => {
        if (!active) return;
        setOverview(data);
        setAuthNeeded(false);
      })
      .catch((err) => {
        if (!active) return;
        if (err instanceof ApiError && err.status === 401) {
          setAuthNeeded(true);
        } else {
          setOverviewError(err instanceof Error ? err.message : 'Unable to load scan summary');
        }
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    api<WellnessGuidance>('/patient/guidance', {
      method: 'POST',
      body: JSON.stringify(profile),
    })
      .then((res) => {
        if (!active) return;
        setGuidance(res);
        setGuidanceBusy(false);
      })
      .catch(() => {
        if (!active) return;
        setGuidanceBusy(false);
      });
    return () => {
      active = false;
    };
  }, [profile]);

  async function runBeFast(nextInput: typeof befastInput) {
    setBefastInput(nextInput);
    setBefastBusy(true);
    try {
      const res = await api<BeFastResponse>('/patient/befast', {
        method: 'POST',
        body: JSON.stringify(nextInput),
      });
      setBefastResult(res);
    } catch {
      /* ignore transient error */
    } finally {
      setBefastBusy(false);
    }
  }

  async function enterDemoForPatient() {
    setOverviewBusy(true);
    try {
      await api('/auth/demo', { method: 'POST' });
      await refreshOverview();
    } catch (err) {
      setOverviewError(err instanceof Error ? err.message : 'Demo login unavailable');
    } finally {
      setOverviewBusy(false);
    }
  }

  function addBpReading(e: React.FormEvent) {
    e.preventDefault();
    const sys = Number(sysInput);
    const dia = Number(diaInput);
    if (
      !Number.isFinite(sys) ||
      !Number.isFinite(dia) ||
      sys < 60 ||
      sys > 260 ||
      dia < 30 ||
      dia > 160
    ) {
      return;
    }
    const time = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    persistDaily({
      ...daily,
      date: todayKey(),
      bpLogs: [{ time, systolic: sys, diastolic: dia }, ...daily.bpLogs].slice(0, 12),
    });
  }

  async function copyCaregiverSummary() {
    const takenCount = DEFAULT_MEDS.filter((m) => daily.meds[m.id]).length;
    const latestBp = daily.bpLogs[0];
    const alerts =
      guidance?.safety_alerts.map((a) => (ar ? a.title_ar : a.title_en)).join(' | ') ||
      (ar ? 'لا يوجد' : 'None');
    const summary = ar
      ? `ملخص متابعة المريض (${daily.date})\n- الأدوية اليوم: ${takenCount}/${DEFAULT_MEDS.length}\n- آخر قياس ضغط: ${latestBp ? `${latestBp.systolic}/${latestBp.diastolic} (${latestBp.time})` : 'لم يُسجّل اليوم'}\n- تنبيهات الأمان المفعّلة: ${alerts}\n* هذا ملخص متابعة مساعدة وليس تشخيصًا طبيًا.`
      : `Patient Daily Care Summary (${daily.date})\n- Medications taken: ${takenCount}/${DEFAULT_MEDS.length}\n- Latest BP: ${latestBp ? `${latestBp.systolic}/${latestBp.diastolic} (${latestBp.time})` : 'Not logged today'}\n- Active safety flags: ${alerts}\n* Supportive care log only — not a medical diagnosis.`;
    try {
      await navigator.clipboard.writeText(summary);
      setCopiedNotice(true);
      setTimeout(() => setCopiedNotice(false), 3000);
    } catch {
      /* ignore clipboard denial */
    }
  }

  const medsDone = DEFAULT_MEDS.filter((m) => daily.meds[m.id]).length;
  const latestBp = daily.bpLogs[0];

  const befastItems: Array<{
    key:
      | 'balance_loss'
      | 'eye_vision_change'
      | 'face_drooping'
      | 'arm_weakness'
      | 'speech_difficulty';
    letter: string;
    ar: string;
    en: string;
  }> = [
    {
      key: 'balance_loss',
      letter: 'B',
      ar: 'فقدان مفاجئ للتوازن أو دوخة شديدة',
      en: 'Sudden loss of balance or severe dizziness',
    },
    {
      key: 'eye_vision_change',
      letter: 'E',
      ar: 'تغيّر أو ازدواجية مفاجئة في الرؤية',
      en: 'Sudden vision loss or double vision',
    },
    {
      key: 'face_drooping',
      letter: 'F',
      ar: 'تدلّي أو خدر في أحد جانبي الوجه',
      en: 'Face drooping or numbness on one side',
    },
    {
      key: 'arm_weakness',
      letter: 'A',
      ar: 'ضعف أو تنميل في ذراع أو ساق واحدة',
      en: 'Weakness or numbness in one arm or leg',
    },
    {
      key: 'speech_difficulty',
      letter: 'S',
      ar: 'ثقل في اللسان أو صعوبة في الكلام أو الفهم',
      en: 'Slurred speech or trouble understanding',
    },
  ];

  return (
    <div
      style={{
        maxWidth: 1040,
        margin: '0 auto',
        padding: '24px 16px 56px',
        display: 'flex',
        flexDirection: 'column',
        gap: 20,
      }}
    >
      {/* Friendly Header */}
      <section
        style={{
          border: '1px solid var(--border)',
          borderRadius: 18,
          padding: 24,
          background: 'var(--surface)',
          display: 'flex',
          flexWrap: 'wrap',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: 16,
        }}
      >
        <div style={{ maxWidth: 680 }}>
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 8,
              padding: '4px 12px',
              borderRadius: 999,
              background: 'rgba(20, 184, 166, 0.14)',
              color: 'var(--teal)',
              fontSize: 13,
              fontWeight: 700,
            }}
          >
            <HeartPulse size={16} />
            <span>
              {ar
                ? 'بوابة المريض والمرافق · بصيرة (Basira Companion)'
                : 'Patient & Caregiver Companion · Basira'}
            </span>
          </div>
          <h1
            style={{
              fontSize: 'clamp(1.6rem, 3vw, 2.2rem)',
              margin: '10px 0 8px',
              lineHeight: 1.25,
            }}
          >
            {ar
              ? 'رفيقك المبسط للوقاية والمتابعة اليومية بعد السكتة الدماغية'
              : 'Your simple daily companion for stroke recovery & prevention'}
          </h1>
          <p style={{ margin: 0, color: 'var(--muted)', fontSize: 16, lineHeight: 1.65 }}>
            {ar
              ? 'واجهة واضحة بدون تعقيد طبي: فحص أعراض الطوارئ BE-FAST، ملخص فحوصاتك بلغة مفهومة، متابعة الدواء وضغط الدم، وإرشادات تغذية وتمارين محكومة بفحص أمان.'
              : 'A calm, jargon-free companion: BE-FAST emergency check, plain-language scan summaries, medication & BP log, and safety-gated nutrition & gentle rehab guidance.'}
          </p>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
          <button
            type="button"
            className={`button ${caregiverMode ? 'primary' : ''}`}
            onClick={() => setCaregiverMode((v) => !v)}
            style={{ fontSize: 15, padding: '10px 16px' }}
          >
            <UserCheck size={18} />
            {caregiverMode
              ? ar
                ? 'وضع المرافق مفعّل'
                : 'Caregiver mode ON'
              : ar
                ? 'وضع المرافق / العائلة'
                : 'Caregiver mode'}
          </button>
          <Link href="/login" className="button" style={{ fontSize: 14 }}>
            {ar ? 'بوابة الباحثين' : 'Researcher Studio'}
          </Link>
        </div>
      </section>

      {/* Optional Caregiver Quick Summary Banner */}
      {caregiverMode && (
        <section
          role="region"
          aria-label={ar ? 'ملخص المرافق' : 'Caregiver summary'}
          style={{
            border: '2px solid var(--teal)',
            borderRadius: 16,
            padding: 18,
            background: 'rgba(20, 184, 166, 0.08)',
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 14,
          }}
        >
          <div>
            <strong style={{ fontSize: 17, display: 'block', marginBottom: 4 }}>
              {ar ? 'لوحة المرافق / الأسرة السريعة' : 'Caregiver Quick Snapshot'}
            </strong>
            <p style={{ margin: 0, fontSize: 15 }}>
              {ar
                ? `الأدوية اليوم: ${medsDone} من ${DEFAULT_MEDS.length} · آخر ضغط مسجّل: ${latestBp ? `${latestBp.systolic}/${latestBp.diastolic}` : 'غير مسجّل'} · تنبيهات الأمان: ${guidance?.safety_alerts.length ?? 0}`
                : `Meds today: ${medsDone}/${DEFAULT_MEDS.length} · Latest BP: ${latestBp ? `${latestBp.systolic}/${latestBp.diastolic}` : 'None yet'} · Active safety alerts: ${guidance?.safety_alerts.length ?? 0}`}
            </p>
          </div>
          <button type="button" className="button primary" onClick={copyCaregiverSummary}>
            <ClipboardCopy size={16} />
            {copiedNotice
              ? ar
                ? 'تم النسخ!'
                : 'Copied!'
              : ar
                ? 'نسخ ملخص لزيارة الطبيب'
                : 'Copy doctor visit summary'}
          </button>
        </section>
      )}

      {/* Large Accessible Navigation Tabs */}
      <div
        role="tablist"
        aria-label={ar ? 'أقسام بوابة المريض' : 'Patient companion sections'}
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))',
          gap: 12,
        }}
      >
        {[
          {
            id: 'befast',
            icon: PhoneCall,
            ar: '🚨 فحص الطوارئ (BE-FAST)',
            en: '🚨 Emergency Check (BE-FAST)',
          },
          { id: 'scans', icon: Sparkles, ar: '🧠 فحوصاتي وتقاريري', en: '🧠 My Scans & Reports' },
          { id: 'daily', icon: Pill, ar: '💊 الدواء وضغط الدم', en: '💊 Meds & Blood Pressure' },
          {
            id: 'wellness',
            icon: Apple,
            ar: '🥗 التغذية والتمارين الآمنة',
            en: '🥗 Safe Nutrition & Exercise',
          },
        ].map((item) => {
          const Icon = item.icon;
          const active = tab === item.id;
          return (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setTab(item.id as typeof tab)}
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: 10,
                padding: '16px 14px',
                borderRadius: 14,
                fontSize: 16,
                fontWeight: 700,
                cursor: 'pointer',
                border: active ? '2px solid var(--teal)' : '1px solid var(--border)',
                background: active ? 'rgba(20, 184, 166, 0.16)' : 'var(--surface)',
                color: 'var(--text)',
              }}
            >
              <Icon size={20} />
              <span>{ar ? item.ar : item.en}</span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: BE-FAST EMERGENCY */}
      {tab === 'befast' && (
        <section
          style={{
            border: '1px solid var(--border)',
            borderRadius: 18,
            padding: 24,
            background: 'var(--surface)',
            display: 'flex',
            flexDirection: 'column',
            gap: 18,
          }}
        >
          <div>
            <h2 style={{ margin: '0 0 6px', fontSize: 22 }}>
              {ar
                ? 'هل تظهر أي من علامات السكتة المفاجئة الآن؟ (BE-FAST)'
                : 'Any sudden stroke warning signs right now? (BE-FAST)'}
            </h2>
            <p style={{ margin: 0, color: 'var(--muted)', fontSize: 15 }}>
              {ar
                ? 'اضغط على أي علامة موجودة الآن ليظهر لك التنبيه الفوري. لا حاجة لتسجيل الدخول.'
                : 'Tap any symptom present right now for immediate guidance. No sign-in required.'}
            </p>
          </div>

          <div style={{ display: 'grid', gap: 12 }}>
            {befastItems.map((item) => {
              const checked = befastInput[item.key];
              return (
                <label
                  key={item.key}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 14,
                    padding: '16px 18px',
                    borderRadius: 14,
                    cursor: 'pointer',
                    border: checked ? '2px solid #ef4444' : '1px solid var(--border)',
                    background: checked ? 'rgba(239, 68, 68, 0.12)' : 'var(--surface2)',
                    fontSize: 17,
                    fontWeight: 600,
                  }}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={(e) =>
                      void runBeFast({ ...befastInput, [item.key]: e.target.checked })
                    }
                    style={{ width: 22, height: 22, accentColor: '#ef4444' }}
                  />
                  <span
                    style={{
                      display: 'inline-grid',
                      placeItems: 'center',
                      width: 34,
                      height: 34,
                      borderRadius: 10,
                      background: checked ? '#ef4444' : 'var(--surface)',
                      color: checked ? '#fff' : 'var(--teal)',
                      fontWeight: 800,
                    }}
                  >
                    {item.letter}
                  </span>
                  <span>{ar ? item.ar : item.en}</span>
                </label>
              );
            })}
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
            <label
              style={{
                flex: 1,
                minWidth: 240,
                display: 'flex',
                flexDirection: 'column',
                gap: 6,
                fontSize: 15,
                fontWeight: 600,
              }}
            >
              <span>
                {ar
                  ? 'T — وقت بداية الأعراض (أو آخر مرة كان الشخص طبيعيًا):'
                  : 'T — Time symptoms started (or last seen normal):'}
              </span>
              <input
                type="text"
                value={befastInput.onset_time_note}
                onChange={(e) =>
                  setBefastInput({ ...befastInput, onset_time_note: e.target.value })
                }
                onBlur={() => void runBeFast(befastInput)}
                placeholder={ar ? 'مثال: 09:30 صباحًا' : 'e.g. 09:30 AM'}
                style={{
                  padding: '12px 14px',
                  borderRadius: 10,
                  border: '1px solid var(--border)',
                  background: 'var(--bg)',
                  color: 'var(--text)',
                  fontSize: 15,
                }}
              />
            </label>
            <button
              type="button"
              className="button"
              style={{ alignSelf: 'flex-end', padding: '12px 16px' }}
              onClick={() => {
                const now = new Date().toLocaleTimeString([], {
                  hour: '2-digit',
                  minute: '2-digit',
                });
                void runBeFast({ ...befastInput, onset_time_note: now });
              }}
            >
              {ar ? 'تسجيل الوقت الآن' : 'Stamp current time'}
            </button>
          </div>

          {befastResult && (
            <div
              role="alert"
              style={{
                borderRadius: 16,
                padding: 20,
                border: befastResult.emergency_alert
                  ? '2px solid #ef4444'
                  : '1px solid var(--teal)',
                background: befastResult.emergency_alert
                  ? 'rgba(239, 68, 68, 0.16)'
                  : 'rgba(20, 184, 166, 0.10)',
              }}
            >
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 10,
                  fontSize: 20,
                  fontWeight: 800,
                  marginBottom: 8,
                }}
              >
                {befastResult.emergency_alert ? (
                  <AlertTriangle size={26} color="#ef4444" />
                ) : (
                  <CheckCircle2 size={24} color="var(--teal)" />
                )}
                <span>{ar ? befastResult.headline_ar : befastResult.headline_en}</span>
              </div>
              <p style={{ margin: 0, fontSize: 16, lineHeight: 1.65 }}>
                {ar ? befastResult.action_ar : befastResult.action_en}
              </p>
              {befastResult.onset_time_note && (
                <p style={{ margin: '10px 0 0', fontWeight: 700, fontSize: 15 }}>
                  {ar
                    ? `الوقت المسجّل لإبلاغ الطوارئ: ${befastResult.onset_time_note}`
                    : `Recorded onset time for ER: ${befastResult.onset_time_note}`}
                </p>
              )}
            </div>
          )}
          {befastBusy && (
            <p style={{ margin: 0, color: 'var(--muted)' }}>
              {ar ? 'جارٍ التقييم الفوري…' : 'Evaluating…'}
            </p>
          )}
        </section>
      )}

      {/* TAB 2: MY SCANS & REPORTS */}
      {tab === 'scans' && (
        <section
          style={{
            border: '1px solid var(--border)',
            borderRadius: 18,
            padding: 24,
            background: 'var(--surface)',
            display: 'flex',
            flexDirection: 'column',
            gap: 18,
          }}
        >
          <div
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: 12,
            }}
          >
            <div>
              <h2 style={{ margin: '0 0 6px', fontSize: 22 }}>
                {ar ? 'ملخص فحوصات الدماغ بلغة مبسّطة' : 'Your brain scans in plain language'}
              </h2>
              <p style={{ margin: 0, color: 'var(--muted)', fontSize: 15 }}>
                {ar
                  ? 'نترجم القياسات العلمية ومؤشر الوقاية خلال 90 يومًا (RRE-90) لكلام واضح تناقشه مع طبيبك.'
                  : 'Plain explanations of scan findings and 90-day preventive risk level (RRE-90) to discuss with your doctor.'}
              </p>
            </div>
            {overview && (
              <span style={{ fontSize: 14, color: 'var(--teal)', fontWeight: 700 }}>
                {ar
                  ? `الحساب: ${overview.user_display_name}`
                  : `Signed in: ${overview.user_display_name}`}
              </span>
            )}
          </div>

          {authNeeded && (
            <div
              style={{
                border: '1px solid var(--border)',
                borderRadius: 14,
                padding: 20,
                background: 'var(--surface2)',
                display: 'flex',
                flexDirection: 'column',
                gap: 12,
              }}
            >
              <strong style={{ fontSize: 17 }}>
                {ar
                  ? 'سجّل الدخول لعرض فحوصاتك أو جرّب العرض التجريبي بضغطة واحدة'
                  : 'Sign in to view your scans or open the one-click preview'}
              </strong>
              <p style={{ margin: 0, color: 'var(--muted)' }}>
                {ar
                  ? 'تُعرض فحوصات المريض فقط بعد التحقق من الحساب حفاظًا على الخصوصية.'
                  : 'Scans are protected behind account sign-in for privacy.'}
              </p>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
                <button
                  type="button"
                  className="button primary"
                  onClick={enterDemoForPatient}
                  disabled={overviewBusy}
                >
                  {ar ? 'فتح عرض تجريبي مبسّط' : 'Open demo patient preview'}
                </button>
                <Link href="/login?next=patient" className="button">
                  {ar ? 'تسجيل الدخول بحسابي' : 'Sign in with my account'}
                </Link>
              </div>
            </div>
          )}

          {overviewError && (
            <div role="alert" className="inline-error">
              {overviewError}
            </div>
          )}

          {overview && (
            <>
              <div style={{ display: 'grid', gap: 14 }}>
                {overview.studies.map((st) => (
                  <article
                    key={st.study_id}
                    style={{
                      border: '1px solid var(--border)',
                      borderRadius: 16,
                      padding: 20,
                      background: 'var(--surface2)',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: 10,
                    }}
                  >
                    <div
                      style={{
                        display: 'flex',
                        flexWrap: 'wrap',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        gap: 8,
                      }}
                    >
                      <strong style={{ fontSize: 19 }}>
                        {st.study_code}{' '}
                        <span style={{ fontWeight: 400, color: 'var(--muted)', fontSize: 14 }}>
                          ({st.subject_code})
                        </span>
                      </strong>
                      <span
                        style={{
                          padding: '4px 12px',
                          borderRadius: 999,
                          fontSize: 13,
                          fontWeight: 700,
                          background:
                            st.rre90.risk_band === 'high'
                              ? 'rgba(239, 68, 68, 0.16)'
                              : st.rre90.risk_band === 'moderate'
                                ? 'rgba(245, 158, 11, 0.18)'
                                : 'rgba(20, 184, 166, 0.16)',
                        }}
                      >
                        {ar
                          ? `مؤشر الوقاية 90 يومًا (RRE-90): ${st.rre90.risk_band_ar} (${st.rre90.score}/${st.rre90.max_score})`
                          : `90-day preventive risk (RRE-90): ${st.rre90.risk_band} (${st.rre90.score}/${st.rre90.max_score})`}
                      </span>
                    </div>

                    <p style={{ margin: 0, fontSize: 16, lineHeight: 1.65 }}>
                      {ar ? st.plain_summary_ar : st.plain_summary_en}
                    </p>

                    {st.volume_ml !== null && (
                      <p style={{ margin: 0, fontSize: 14, color: 'var(--muted)' }}>
                        {ar
                          ? `الحجم المقاس: ${st.volume_ml} مل · عدد البؤر: ${st.components ?? '—'} · التسلسلات: ${st.sequences.join('، ')}`
                          : `Measured volume: ${st.volume_ml} mL · Components: ${st.components ?? '—'} · Sequences: ${st.sequences.join(', ')}`}
                      </p>
                    )}

                    <div
                      style={{
                        padding: 12,
                        borderRadius: 10,
                        background: 'var(--surface)',
                        border: '1px solid var(--border)',
                        fontSize: 14,
                        lineHeight: 1.6,
                      }}
                    >
                      <strong>
                        {ar
                          ? 'ملاحظة علمية مهمة حول التنبؤ بالتواريخ:'
                          : 'Important scientific note on recurrence dates:'}
                      </strong>{' '}
                      {ar
                        ? st.date_prediction_scientific_note_ar
                        : st.date_prediction_scientific_note_en}
                    </div>
                  </article>
                ))}
              </div>

              {overview.reports.length > 0 && (
                <div style={{ borderTop: '1px solid var(--border)', paddingTop: 16 }}>
                  <h3 style={{ margin: '0 0 10px', fontSize: 18 }}>
                    {ar ? 'التقارير المحفوظة (PDF)' : 'Saved PDF Reports'}
                  </h3>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
                    {overview.reports.map((rep) => (
                      <a
                        key={rep.id}
                        href={rep.download_path}
                        target="_blank"
                        rel="noreferrer"
                        className="button"
                      >
                        <FileDown size={16} />
                        {ar
                          ? `تحميل تقرير (${rep.language.toUpperCase()})`
                          : `Download PDF (${rep.language.toUpperCase()})`}
                      </a>
                    ))}
                  </div>
                </div>
              )}
            </>
          )}
        </section>
      )}

      {/* TAB 3: DAILY CARE & BP */}
      {tab === 'daily' && (
        <section
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))',
            gap: 18,
          }}
        >
          {/* Medications */}
          <div
            style={{
              border: '1px solid var(--border)',
              borderRadius: 18,
              padding: 22,
              background: 'var(--surface)',
              display: 'flex',
              flexDirection: 'column',
              gap: 14,
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <h2 style={{ margin: 0, fontSize: 20 }}>
                {ar ? '💊 قائمة أدوية اليوم' : '💊 Today’s Medication Checklist'}
              </h2>
              <span style={{ fontWeight: 700, color: 'var(--teal)' }}>
                {medsDone} / {DEFAULT_MEDS.length}
              </span>
            </div>
            <p style={{ margin: 0, color: 'var(--muted)', fontSize: 14 }}>
              {ar
                ? 'الالتزام بأدوية الطبيب يوميًا يقلل خطر تكرار السكتة بشكل كبير.'
                : 'Consistent daily medication adherence strongly reduces recurrence risk.'}
            </p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              {DEFAULT_MEDS.map((med) => {
                const done = Boolean(daily.meds[med.id]);
                return (
                  <label
                    key={med.id}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 12,
                      padding: '14px 16px',
                      borderRadius: 12,
                      cursor: 'pointer',
                      border: done ? '2px solid var(--teal)' : '1px solid var(--border)',
                      background: done ? 'rgba(20, 184, 166, 0.12)' : 'var(--surface2)',
                      fontSize: 16,
                      fontWeight: 600,
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={done}
                      onChange={(e) =>
                        persistDaily({
                          ...daily,
                          date: todayKey(),
                          meds: { ...daily.meds, [med.id]: e.target.checked },
                        })
                      }
                      style={{ width: 20, height: 20, accentColor: 'var(--teal)' }}
                    />
                    <span style={{ textDecoration: done ? 'line-through' : 'none' }}>
                      {ar ? med.ar : med.en}
                    </span>
                  </label>
                );
              })}
            </div>
          </div>

          {/* Blood Pressure Log */}
          <div
            style={{
              border: '1px solid var(--border)',
              borderRadius: 18,
              padding: 22,
              background: 'var(--surface)',
              display: 'flex',
              flexDirection: 'column',
              gap: 14,
            }}
          >
            <h2 style={{ margin: 0, fontSize: 20 }}>
              <Activity size={18} style={{ verticalAlign: 'middle', marginInlineEnd: 6 }} />
              {ar ? 'تسجيل ضغط الدم اليومي' : 'Daily Blood Pressure Log'}
            </h2>
            <form
              onSubmit={addBpReading}
              style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'flex-end' }}
            >
              <label
                style={{
                  flex: 1,
                  minWidth: 110,
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 6,
                  fontSize: 14,
                }}
              >
                <span>{ar ? 'الانقباضي (العالي)' : 'Systolic (Top)'}</span>
                <input
                  type="number"
                  min={60}
                  max={260}
                  value={sysInput}
                  onChange={(e) => setSysInput(e.target.value)}
                  style={{
                    padding: '10px 12px',
                    borderRadius: 10,
                    border: '1px solid var(--border)',
                    background: 'var(--bg)',
                    color: 'var(--text)',
                    fontSize: 16,
                  }}
                />
              </label>
              <label
                style={{
                  flex: 1,
                  minWidth: 110,
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 6,
                  fontSize: 14,
                }}
              >
                <span>{ar ? 'الانبساطي (السفلي)' : 'Diastolic (Bottom)'}</span>
                <input
                  type="number"
                  min={30}
                  max={160}
                  value={diaInput}
                  onChange={(e) => setDiaInput(e.target.value)}
                  style={{
                    padding: '10px 12px',
                    borderRadius: 10,
                    border: '1px solid var(--border)',
                    background: 'var(--bg)',
                    color: 'var(--text)',
                    fontSize: 16,
                  }}
                />
              </label>
              <button type="submit" className="button primary" style={{ padding: '11px 18px' }}>
                {ar ? 'حفظ القياس' : 'Log BP'}
              </button>
            </form>

            {daily.bpLogs.length === 0 ? (
              <p style={{ margin: 0, color: 'var(--muted)', fontSize: 14 }}>
                {ar
                  ? 'لم تُسجّل قراءات اليوم بعد.'
                  : 'No blood pressure readings logged today yet.'}
              </p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {daily.bpLogs.map((entry, idx) => {
                  const status = bpStatus(entry.systolic, entry.diastolic, ar);
                  const borderColor =
                    status.tone === 'critical'
                      ? '#ef4444'
                      : status.tone === 'warn'
                        ? '#f59e0b'
                        : 'var(--border)';
                  return (
                    <div
                      key={`${entry.time}-${idx}`}
                      style={{
                        padding: 12,
                        borderRadius: 12,
                        border: `1.5px solid ${borderColor}`,
                        background:
                          status.tone === 'critical' ? 'rgba(239,68,68,0.12)' : 'var(--surface2)',
                      }}
                    >
                      <div
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          fontWeight: 700,
                          fontSize: 16,
                        }}
                      >
                        <span>
                          {entry.systolic} / {entry.diastolic} mmHg
                        </span>
                        <span style={{ color: 'var(--muted)', fontSize: 13 }}>{entry.time}</span>
                      </div>
                      <p style={{ margin: '4px 0 0', fontSize: 14 }}>{status.label}</p>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </section>
      )}

      {/* TAB 4: SAFE NUTRITION & GENTLE EXERCISE */}
      {tab === 'wellness' && (
        <section style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          {/* Step A: Mandatory Safety Check */}
          <div
            style={{
              border: '1px solid var(--border)',
              borderRadius: 18,
              padding: 22,
              background: 'var(--surface)',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 8 }}>
              <ShieldAlert size={22} color="#f59e0b" />
              <h2 style={{ margin: 0, fontSize: 21 }}>
                {ar
                  ? 'فحص الأمان قبل عرض التغذية والتمارين'
                  : 'Safety Check Before Nutrition & Exercise Guidance'}
              </h2>
            </div>
            <p style={{ margin: '0 0 16px', color: 'var(--muted)', fontSize: 15 }}>
              {ar
                ? 'حدّد ما ينطبق عليك ليقوم النظام تلقائيًا بتفعيل تحذيرات البلع وتداخل الوارفارين ومنع تمارين السقوط.'
                : 'Select what applies to automatically activate swallowing, warfarin, and fall-prevention safety guards.'}
            </p>
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))',
                gap: 10,
              }}
            >
              {[
                {
                  key: 'has_dysphagia',
                  ar: 'صعوبة في البلع أو كحة أثناء الأكل/الشرب',
                  en: 'Difficulty swallowing / coughing with food',
                },
                {
                  key: 'takes_warfarin',
                  ar: 'أتناول دواء سيولة الوارفارين (Warfarin)',
                  en: 'Taking Warfarin (blood thinner)',
                },
                {
                  key: 'has_balance_impairment',
                  ar: 'ضعف توازن أو دوخة / خطر سقوط',
                  en: 'Balance impairment or fall risk',
                },
                { key: 'has_diabetes', ar: 'مريض سكري', en: 'Diabetes' },
                { key: 'has_hypertension', ar: 'ارتفاع ضغط الدم', en: 'High blood pressure' },
              ].map((item) => {
                const k = item.key as
                  | 'has_dysphagia'
                  | 'takes_warfarin'
                  | 'has_balance_impairment'
                  | 'has_diabetes'
                  | 'has_hypertension';
                const checked = profile[k];
                return (
                  <label
                    key={item.key}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 10,
                      padding: 12,
                      borderRadius: 12,
                      cursor: 'pointer',
                      border: checked ? '2px solid #f59e0b' : '1px solid var(--border)',
                      background: checked ? 'rgba(245, 158, 11, 0.12)' : 'var(--surface2)',
                      fontSize: 15,
                      fontWeight: 600,
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={(e) => setProfile({ ...profile, [k]: e.target.checked })}
                      style={{ width: 18, height: 18 }}
                    />
                    <span>{ar ? item.ar : item.en}</span>
                  </label>
                );
              })}

              <label
                style={{
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 6,
                  padding: 12,
                  borderRadius: 12,
                  border: '1px solid var(--border)',
                  background: 'var(--surface2)',
                  fontSize: 14,
                  fontWeight: 600,
                }}
              >
                <span>{ar ? 'مستوى الحركة الحالي' : 'Current mobility level'}</span>
                <select
                  value={profile.mobility_level}
                  onChange={(e) =>
                    setProfile({
                      ...profile,
                      mobility_level: e.target.value as typeof profile.mobility_level,
                    })
                  }
                  style={{
                    padding: 8,
                    borderRadius: 8,
                    border: '1px solid var(--border)',
                    background: 'var(--bg)',
                    color: 'var(--text)',
                  }}
                >
                  <option value="seated_only">{ar ? 'جلوس فقط (بدون مشي)' : 'Seated only'}</option>
                  <option value="walking_with_care">
                    {ar ? 'مشي خفيف بحذر أو بمرافق' : 'Walking with care / companion'}
                  </option>
                  <option value="independent">
                    {ar ? 'مشي مستقل ومتوازن' : 'Independent walking'}
                  </option>
                </select>
              </label>
            </div>
          </div>

          {guidance && (
            <>
              {/* Active Safety Alerts */}
              {guidance.safety_alerts.length > 0 && (
                <div
                  style={{ display: 'grid', gap: 12 }}
                  role="region"
                  aria-label={ar ? 'تنبيهات الأمان' : 'Safety alerts'}
                >
                  {guidance.safety_alerts.map((alert) => (
                    <div
                      key={alert.code}
                      role="alert"
                      style={{
                        padding: 16,
                        borderRadius: 14,
                        border:
                          alert.severity === 'critical' ? '2px solid #ef4444' : '2px solid #f59e0b',
                        background:
                          alert.severity === 'critical'
                            ? 'rgba(239, 68, 68, 0.14)'
                            : 'rgba(245, 158, 11, 0.14)',
                      }}
                    >
                      <strong style={{ display: 'block', fontSize: 17, marginBottom: 4 }}>
                        ⚠️ {ar ? alert.title_ar : alert.title_en}
                      </strong>
                      <p style={{ margin: 0, fontSize: 15, lineHeight: 1.6 }}>
                        {ar ? alert.detail_ar : alert.detail_en}
                      </p>
                    </div>
                  ))}
                </div>
              )}

              {/* Nutrition & Exercises Grid */}
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(310px, 1fr))',
                  gap: 18,
                }}
              >
                <div
                  style={{
                    border: '1px solid var(--border)',
                    borderRadius: 18,
                    padding: 20,
                    background: 'var(--surface)',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 12,
                  }}
                >
                  <h3 style={{ margin: 0, fontSize: 20 }}>
                    {ar
                      ? '🥗 أفكار وجبات وقائية (نمط DASH / البحر المتوسط)'
                      : '🥗 Preventive Meal Ideas (DASH / Mediterranean)'}
                  </h3>
                  {guidance.nutrition_plan.map((meal) => (
                    <div
                      key={meal.id}
                      style={{
                        padding: 14,
                        borderRadius: 12,
                        background: 'var(--surface2)',
                        border: '1px solid var(--border)',
                      }}
                    >
                      <strong style={{ display: 'block', marginBottom: 4, color: 'var(--teal)' }}>
                        {ar ? meal.slot_ar : meal.slot_en}
                      </strong>
                      <p style={{ margin: '0 0 6px', fontSize: 15, lineHeight: 1.6 }}>
                        {ar ? meal.idea_ar : meal.idea_en}
                      </p>
                      <small style={{ color: 'var(--muted)' }}>
                        {ar ? meal.benefit_ar : meal.benefit_en}
                      </small>
                    </div>
                  ))}
                </div>

                <div
                  style={{
                    border: '1px solid var(--border)',
                    borderRadius: 18,
                    padding: 20,
                    background: 'var(--surface)',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 12,
                  }}
                >
                  <h3 style={{ margin: 0, fontSize: 20 }}>
                    {ar ? '🧘 تمارين تأهيل لطيفة وآمنة' : '🧘 Gentle Safe Rehabilitation Exercises'}
                  </h3>
                  {guidance.exercise_plan.map((ex) => (
                    <div
                      key={ex.id}
                      style={{
                        padding: 14,
                        borderRadius: 12,
                        background: 'var(--surface2)',
                        border: '1px solid var(--border)',
                      }}
                    >
                      <strong style={{ display: 'block', marginBottom: 4 }}>
                        {ar ? ex.name_ar : ex.name_en}
                      </strong>
                      <p style={{ margin: '0 0 6px', fontSize: 15, lineHeight: 1.6 }}>
                        {ar ? ex.steps_ar : ex.steps_en}
                      </p>
                      <small style={{ color: 'var(--teal)' }}>
                        {ar ? ex.safety_ar : ex.safety_en}
                      </small>
                    </div>
                  ))}
                </div>
              </div>

              <div
                style={{
                  padding: 14,
                  borderRadius: 12,
                  border: '1px solid var(--border)',
                  background: 'var(--surface)',
                  fontSize: 14,
                  color: 'var(--muted)',
                }}
              >
                <strong>{ar ? 'إخلاء مسؤولية طبية: ' : 'Medical disclaimer: '}</strong>
                {ar ? guidance.disclaimer_ar : guidance.disclaimer_en}
                {guidanceBusy && (ar ? ' (جارٍ التحديث…)' : ' (Updating…)')}
              </div>
            </>
          )}
        </section>
      )}
    </div>
  );
}
