'use client';

import { useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  BrainCircuit,
  CheckCircle2,
  Cpu,
  Eye,
  FileUp,
  FlaskConical,
  Layers,
  Play,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import { api, type Study } from '@/lib/api';
import { useLocale } from '@/lib/i18n';
import { Badge, ErrorState, Loading } from '@/components/ui';

type BhsdSample = {
  id: 'epidural' | 'intraparenchymal' | 'intraventricular' | 'subarachnoid' | 'subdural';
  volume_file: string;
  slice_index: number;
  gt_label: string;
  title_en: string;
  title_ar: string;
};

type AgentRecord = {
  agent_id: string;
  role_en: string;
  role_ar: string;
  status: string;
  summary_en: string;
  summary_ar: string;
  evidence: Record<string, unknown>;
};

type SymbolicRule = {
  rule_id: string;
  fired: boolean;
  severity: string;
  title_en: string;
  title_ar: string;
  rationale_en: string;
  rationale_ar: string;
};

type OntologyConcept = {
  ontology: string;
  code: string;
  label_en: string;
  label_ar: string;
};

type MultiAgentResult = {
  orchestrator_version: string;
  modality_track: string;
  research_use_only: boolean;
  review_gate: string;
  conformal_guarantee?: {
    method?: string;
    target_coverage?: number;
    empirical_test_coverage?: number;
    prediction_set?: string[];
    set_size?: number;
    is_singleton?: boolean;
    js_deferral_threshold?: number;
    js_deferral_recommended?: boolean;
    volume_lower_ml?: number;
    volume_upper_ml?: number;
    half_width_ml?: number;
  } | null;
  agents: AgentRecord[];
  symbolic_rules: SymbolicRule[];
  ontology_concepts: OntologyConcept[];
  disclaimer_en: string;
  disclaimer_ar: string;
  sample_reference?: {
    sample_id: string;
    volume_file: string;
    slice_index: number;
    ground_truth_subtype: string;
    held_out_test_split: boolean;
  };
  rre90?: {
    score: number;
    max_score: number;
    risk_tier: string;
    risk_band_en: string;
    risk_band_ar: string;
  };
  vision_summary?: {
    predicted_class: string;
    predicted_class_ar: string;
    detected_subtypes: string[];
    probabilities: Record<string, number>;
    gradcam?: {
      method?: string;
      target_class?: string;
      peak_xy_norm?: number[];
      attention_area_ge_05?: number;
      hemisphere_bias?: string;
      overlay_png_base64?: string | null;
    };
  };
};

type BenchmarksResponse = {
  research_use_only: boolean;
  model_service_health: {
    reachable: boolean;
    arch?: string | null;
    ct_hybrid_loaded?: boolean;
    ct_hybrid_arch?: string | null;
    device?: string;
    reason?: string;
  };
  bhsd_dataset_available: boolean;
  bhsd_samples: BhsdSample[];
  ablation_reports: Record<
    string,
    {
      task_mode: string;
      input_mode: string;
      split_sha256: string;
      models: Record<
        string,
        {
          accuracy: number;
          macro_f1: number;
          macro_auroc: number | null;
          calibration_after_T?: { ece: number; mce: number; brier_score: number };
          gradcam_pointing_game_hit_rate: number;
          gradcam_mean_energy_inside_mask: number | null;
          mean_gate_weights?: { cnn: number; vit: number };
          mean_disagreement_js?: number;
          temperature_T?: number;
        }
      >;
      statistical_significance?: Record<
        string,
        {
          mcnemar_accuracy?: {
            p_value: number;
            significant_p05: boolean;
            discordant_pairs: number;
          };
          wilcoxon_gradcam_energy?: {
            p_value: number;
            significant_p05: boolean;
            mean_diff_b_minus_a: number;
          };
        }
      >;
    }
  >;
  cv5_reports: Record<
    string,
    {
      arch_mode: string;
      task_mode: string;
      aggregate_5fold: Record<string, { mean: number | null; std: number | null }>;
    }
  >;
  isles_evaluations: Array<{
    file: string;
    arch?: string;
    sequences?: string[];
    case_count?: number;
    aggregate?: Record<string, { mean: number | null; median: number | null } | number>;
  }>;
  figures: Array<{ name: string; png_base64: string }>;
};

const SUBTYPE_LABELS_AR: Record<string, string> = {
  epidural: 'فوق الجافية (EDH)',
  intraparenchymal: 'داخل النسيج (IPH)',
  intraventricular: 'داخل البطينات (IVH)',
  subarachnoid: 'تحت العنكبوتية (SAH)',
  subdural: 'تحت الجافية (SDH)',
};

function severityTone(sev: string): 'amber' | 'teal' | 'neutral' {
  if (sev === 'critical' || sev === 'high') return 'amber';
  if (sev === 'moderate' || sev === 'low') return 'teal';
  return 'neutral';
}

export function MultiAgentStudio() {
  const { locale } = useLocale();
  const ar = locale === 'ar';

  const [tab, setTab] = useState<'ct' | 'mri' | 'research'>('ct');
  const [benchmarks, setBenchmarks] = useState<BenchmarksResponse | null>(null);
  const [studies, setStudies] = useState<Study[]>([]);
  const [loadingInit, setLoadingInit] = useState(true);
  const [initError, setInitError] = useState<Error | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  // CT Hybrid inputs
  const [sampleId, setSampleId] = useState<BhsdSample['id']>('epidural');
  const [customFileB64, setCustomFileB64] = useState<string | null>(null);
  const [customFileName, setCustomFileName] = useState<string | null>(null);
  const [sliceOverride, setSliceOverride] = useState<string>('');
  const [enableTta, setEnableTta] = useState(true);

  // MRI study selection
  const [selectedStudyId, setSelectedStudyId] = useState<string>('');
  const [onsetHours, setOnsetHours] = useState<string>('3.5');
  const [recentTia, setRecentTia] = useState(false);
  const [etiology, setEtiology] = useState<
    | 'undetermined'
    | 'small_vessel'
    | 'cardioembolic'
    | 'uncommon_high_risk'
    | 'large_artery_atherosclerosis'
  >('undetermined');

  // Shared clinical indicators ("المؤشرات الطبية كاملة")
  const [ageYears, setAgeYears] = useState<string>('68');
  const [systolicBp, setSystolicBp] = useState<string>('175');
  const [diastolicBp, setDiastolicBp] = useState<string>('102');
  const [anticoag, setAnticoag] = useState(false);
  const [dysphagia, setDysphagia] = useState(false);

  // Results
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [ctResult, setCtResult] = useState<MultiAgentResult | null>(null);
  const [mriResult, setMriResult] = useState<MultiAgentResult | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function fetchAll() {
      try {
        const [bench, stList] = await Promise.all([
          api<BenchmarksResponse>('/multi-agent/research-benchmarks'),
          api<Study[]>('/studies').catch(() => [] as Study[]),
        ]);
        if (!cancelled) {
          setBenchmarks(bench);
          setStudies(stList);
          setInitError(null);
          if (stList.length > 0) {
            setSelectedStudyId((prev) => prev || stList[0].id);
          }
        }
      } catch (err) {
        if (!cancelled) {
          setInitError(err instanceof Error ? err : new Error('Failed to load Multi-Agent Studio'));
        }
      } finally {
        if (!cancelled) setLoadingInit(false);
      }
    }
    fetchAll();
    return () => {
      cancelled = true;
    };
  }, [refreshTick]);

  function reloadStudio() {
    setLoadingInit(true);
    setRefreshTick((t) => t + 1);
  }

  async function handleFileSelect(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) {
      setCustomFileB64(null);
      setCustomFileName(null);
      return;
    }
    const buf = await file.arrayBuffer();
    const bytes = new Uint8Array(buf);
    let bin = '';
    const chunk = 0x8000;
    for (let i = 0; i < bytes.length; i += chunk) {
      bin += String.fromCharCode(...bytes.subarray(i, i + chunk));
    }
    setCustomFileB64(btoa(bin));
    setCustomFileName(file.name);
  }

  async function runCtHybridAnalysis(e: React.FormEvent) {
    e.preventDefault();
    setRunning(true);
    setRunError(null);
    try {
      const sharedClinical = {
        age_years: ageYears ? Number(ageYears) : null,
        systolic_bp: systolicBp ? Number(systolicBp) : null,
        diastolic_bp: diastolicBp ? Number(diastolicBp) : null,
        anticoagulant_use: anticoag,
        dysphagia_risk: dysphagia,
      };
      const sliceNum = sliceOverride.trim() ? Number(sliceOverride) : null;
      let res: MultiAgentResult;
      if (customFileB64) {
        res = await api<MultiAgentResult>('/multi-agent/analyze-ct', {
          method: 'POST',
          body: JSON.stringify({
            study_id: customFileName || 'uploaded-ct',
            ct_nii_gz_base64: customFileB64,
            slice_index: sliceNum,
            enable_tta: enableTta,
            render_gradcam_png: true,
            ...sharedClinical,
          }),
        });
      } else {
        res = await api<MultiAgentResult>('/multi-agent/sample-bhsd-ct', {
          method: 'POST',
          body: JSON.stringify({
            sample_id: sampleId,
            slice_index: sliceNum,
            enable_tta: enableTta,
            ...sharedClinical,
          }),
        });
      }
      setCtResult(res);
    } catch (err) {
      setRunError(err instanceof Error ? err.message : 'CT Hybrid analysis failed');
    } finally {
      setRunning(false);
    }
  }

  async function runMriMultiAgent(e: React.FormEvent) {
    e.preventDefault();
    if (!selectedStudyId) return;
    setRunning(true);
    setRunError(null);
    try {
      const res = await api<MultiAgentResult>(`/studies/${selectedStudyId}/multi-agent-review`, {
        method: 'POST',
        body: JSON.stringify({
          age_years: ageYears ? Number(ageYears) : null,
          systolic_bp: systolicBp ? Number(systolicBp) : null,
          diastolic_bp: diastolicBp ? Number(diastolicBp) : null,
          anticoagulant_use: anticoag,
          dysphagia_risk: dysphagia,
          symptom_onset_hours: onsetHours ? Number(onsetHours) : null,
          recent_tia_or_stroke_1m: recentTia,
          stroke_etiology: etiology,
        }),
      });
      setMriResult(res);
    } catch (err) {
      setRunError(err instanceof Error ? err.message : 'MRI Multi-Agent review failed');
    } finally {
      setRunning(false);
    }
  }

  if (loadingInit) return <Loading />;
  if (initError) return <ErrorState error={initError} retry={reloadStudio} />;

  const health = benchmarks?.model_service_health;
  const ablationKeys = Object.keys(benchmarks?.ablation_reports || {});
  const cv5Keys = Object.keys(benchmarks?.cv5_reports || {});

  function renderAgentTrace(result: MultiAgentResult) {
    const escalated = result.review_gate === 'mandatory_specialist_escalation';
    return (
      <div style={{ display: 'grid', gap: 16 }}>
        <div
          className="panel"
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 12,
          }}
        >
          <div>
            <strong>
              {ar ? 'حكم منظومة الوكلاء الخمسة (5-Agent Verdict)' : '5-Agent Orchestrator Verdict'}
            </strong>
            <p style={{ margin: '4px 0 0', opacity: 0.85, fontSize: '0.9rem' }}>
              {ar ? result.disclaimer_ar : result.disclaimer_en}
            </p>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <Badge tone={escalated ? 'amber' : 'teal'}>
              {escalated
                ? ar
                  ? 'تصعيد إلزامي لمراجعة مختص'
                  : 'Mandatory Specialist Escalation'
                : ar
                  ? 'توافق بحثي — بانتظار المراجعة البشرية'
                  : 'Research Consensus — Human Sign-off'}
            </Badge>
            <Badge tone="neutral">{result.modality_track}</Badge>
            {result.conformal_guarantee && (
              <Badge tone="teal">
                {result.conformal_guarantee.prediction_set
                  ? ar
                    ? `ضمان توافقي 90%: {${result.conformal_guarantee.prediction_set.join('، ')}}`
                    : `90% Conformal Set: {${result.conformal_guarantee.prediction_set.join(', ')}}`
                  : result.conformal_guarantee.volume_lower_ml !== undefined
                    ? ar
                      ? `حجم مضمون 90%: [${result.conformal_guarantee.volume_lower_ml}–${result.conformal_guarantee.volume_upper_ml}] مل`
                      : `90% Conformal Vol: [${result.conformal_guarantee.volume_lower_ml}–${result.conformal_guarantee.volume_upper_ml}] mL`
                    : '90% Conformal'}
              </Badge>
            )}
          </div>
        </div>

        {/* 5 Agents Timeline */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
            gap: 12,
          }}
        >
          {result.agents.map((ag, idx) => (
            <div key={ag.agent_id} className="panel" style={{ display: 'grid', gap: 8 }}>
              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: 8,
                }}
              >
                <span style={{ fontWeight: 700, fontSize: '0.92rem' }}>
                  {idx + 1}. {ar ? ag.role_ar : ag.role_en}
                </span>
                <Badge
                  tone={ag.status === 'escalated' || ag.status === 'warning' ? 'amber' : 'teal'}
                >
                  {ag.status}
                </Badge>
              </div>
              <p style={{ margin: 0, fontSize: '0.88rem', lineHeight: 1.55, opacity: 0.9 }}>
                {ar ? ag.summary_ar : ag.summary_en}
              </p>
            </div>
          ))}
        </div>

        {/* Symbolic Clinical if... Rules + Ontology */}
        <div className="panel" style={{ display: 'grid', gap: 12 }}>
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              flexWrap: 'wrap',
              gap: 8,
            }}
          >
            <h3 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
              <ShieldAlert size={18} />
              {ar
                ? 'القواعد السريرية العصبية-الرمزية (المؤشرات الطبية ← if ...)'
                : 'Neuro-Symbolic Clinical Rules (if ... then ...)'}
            </h3>
            <span style={{ fontSize: '0.85rem', opacity: 0.75 }}>
              {result.symbolic_rules.length} {ar ? 'قواعد مُفعّلة' : 'fired rules'}
            </span>
          </div>
          <div style={{ display: 'grid', gap: 8 }}>
            {result.symbolic_rules.map((rule) => (
              <div
                key={rule.rule_id}
                style={{
                  padding: '10px 12px',
                  borderRadius: 10,
                  border: '1px solid var(--border)',
                  background: 'var(--surface-2, rgba(255,255,255,0.03))',
                }}
              >
                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: 8,
                    flexWrap: 'wrap',
                  }}
                >
                  <strong>
                    [{rule.rule_id}] {ar ? rule.title_ar : rule.title_en}
                  </strong>
                  <Badge tone={severityTone(rule.severity)}>{rule.severity}</Badge>
                </div>
                <p style={{ margin: '6px 0 0', fontSize: '0.88rem', opacity: 0.9 }}>
                  {ar ? rule.rationale_ar : rule.rationale_en}
                </p>
              </div>
            ))}
          </div>

          {result.ontology_concepts.length > 0 && (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, paddingTop: 6 }}>
              {result.ontology_concepts.map((c, idx) => (
                <Badge key={`${c.ontology}-${c.code}-${idx}`} tone="teal">
                  {c.ontology}: {c.code} · {ar ? c.label_ar : c.label_en}
                </Badge>
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  return (
    <div style={{ display: 'grid', gap: 18 }}>
      {/* Live Runtime Status Strip */}
      <div
        className="panel"
        style={{
          display: 'flex',
          flexWrap: 'wrap',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 12,
        }}
      >
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
          <Badge tone={health?.reachable ? 'teal' : 'amber'}>
            {health?.reachable
              ? ar
                ? `خدمة النماذج متصلة (${health.device || 'ready'})`
                : `Model Service Online (${health.device || 'ready'})`
              : ar
                ? 'خدمة النماذج غير شغّالة (المنفذ 8100)'
                : 'Model Service Offline (:8100)'}
          </Badge>
          <Badge tone={health?.ct_hybrid_loaded ? 'teal' : 'neutral'}>
            {health?.ct_hybrid_loaded
              ? `CT Hybrid: ${health.ct_hybrid_arch}`
              : ar
                ? 'CT Hybrid: بانتظار أوزان BHSD'
                : 'CT Hybrid: awaiting weights'}
          </Badge>
          <Badge tone={health?.arch ? 'teal' : 'neutral'}>
            {`MRI 3D: ${health?.arch || 'ResUNet3D'}`}
          </Badge>
        </div>
        <button className="button" type="button" onClick={reloadStudio}>
          <Activity size={15} />
          {ar ? 'تحديث الحالة' : 'Refresh status'}
        </button>
      </div>

      {/* Section Tabs */}
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        <button
          type="button"
          className={`button ${tab === 'ct' ? 'primary' : ''}`}
          onClick={() => setTab('ct')}
        >
          <Cpu size={16} />
          {ar ? 'النموذج الهجين CT (CNN + ViT + Grad-CAM)' : 'CT Hybrid Lab (CNN + ViT + Grad-CAM)'}
        </button>
        <button
          type="button"
          className={`button ${tab === 'mri' ? 'primary' : ''}`}
          onClick={() => setTab('mri')}
        >
          <BrainCircuit size={16} />
          {ar
            ? 'مراجعة الوكلاء الـ5 لـ MRI (ISLES + RRE-90)'
            : '5-Agent MRI Review (ISLES + RRE-90)'}
        </button>
        <button
          type="button"
          className={`button ${tab === 'research' ? 'primary' : ''}`}
          onClick={() => setTab('research')}
        >
          <FlaskConical size={16} />
          {ar
            ? 'نتائج المسار البحثي C (Ablation + 5-Fold + p-values)'
            : 'Research Track C Benchmarks'}
        </button>
      </div>

      {runError && (
        <div className="panel" style={{ borderColor: 'var(--warn, #f59e0b)' }}>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <AlertTriangle size={18} />
            <span>{runError}</span>
          </div>
        </div>
      )}

      {/* TAB 1: CT HYBRID CNN+ViT + GRAD-CAM + 5 AGENTS */}
      {tab === 'ct' && (
        <div style={{ display: 'grid', gap: 16 }}>
          <form
            className="panel"
            onSubmit={runCtHybridAnalysis}
            style={{ display: 'grid', gap: 14 }}
          >
            <h2 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
              <Sparkles size={18} />
              {ar
                ? 'تشغيل النموذج الهجين (CNN + ViT MoE) + مناطق الانتباه Grad-CAM + المؤشرات الطبية'
                : 'Run Hybrid CNN + ViT (MoE) + Grad-CAM + Full Clinical Indicators'}
            </h2>

            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
                gap: 12,
              }}
            >
              <label style={{ display: 'grid', gap: 6 }}>
                <span>
                  {ar
                    ? 'عينة اختبار حقيقية معزولة (BHSD Held-Out Test)'
                    : 'Held-Out BHSD Test Sample'}
                </span>
                <select
                  value={sampleId}
                  onChange={(e) => {
                    setSampleId(e.target.value as BhsdSample['id']);
                    setCustomFileB64(null);
                    setCustomFileName(null);
                  }}
                >
                  {(benchmarks?.bhsd_samples || []).map((s) => (
                    <option key={s.id} value={s.id}>
                      {ar ? s.title_ar : s.title_en} (slice #{s.slice_index})
                    </option>
                  ))}
                </select>
              </label>

              <label style={{ display: 'grid', gap: 6 }}>
                <span>
                  <FileUp size={14} style={{ verticalAlign: 'middle', marginInlineEnd: 4 }} />
                  {ar ? 'أو رفع ملف CT NIfTI (.nii.gz)' : 'Or Upload CT NIfTI (.nii.gz)'}
                </span>
                <input type="file" accept=".nii,.nii.gz,.gz" onChange={handleFileSelect} />
                {customFileName && <small>{customFileName}</small>}
              </label>

              <label style={{ display: 'grid', gap: 6 }}>
                <span>
                  {ar ? 'رقم الشريحة المحورية (اختياري)' : 'Axial Slice Index (optional)'}
                </span>
                <input
                  type="number"
                  min={0}
                  max={256}
                  placeholder={ar ? 'تلقائي من العينة' : 'Auto from sample'}
                  value={sliceOverride}
                  onChange={(e) => setSliceOverride(e.target.value)}
                />
              </label>
            </div>

            {/* Full Clinical Indicators */}
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))',
                gap: 12,
                paddingTop: 6,
                borderTop: '1px solid var(--border)',
              }}
            >
              <label style={{ display: 'grid', gap: 4 }}>
                <span>{ar ? 'العمر (سنة)' : 'Age (years)'}</span>
                <input
                  type="number"
                  value={ageYears}
                  onChange={(e) => setAgeYears(e.target.value)}
                />
              </label>
              <label style={{ display: 'grid', gap: 4 }}>
                <span>{ar ? 'الضغط الانقباضي' : 'Systolic BP'}</span>
                <input
                  type="number"
                  value={systolicBp}
                  onChange={(e) => setSystolicBp(e.target.value)}
                />
              </label>
              <label style={{ display: 'grid', gap: 4 }}>
                <span>{ar ? 'الضغط الانبساطي' : 'Diastolic BP'}</span>
                <input
                  type="number"
                  value={diastolicBp}
                  onChange={(e) => setDiastolicBp(e.target.value)}
                />
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, paddingTop: 18 }}>
                <input
                  type="checkbox"
                  checked={anticoag}
                  onChange={(e) => setAnticoag(e.target.checked)}
                />
                <span>{ar ? 'يتناول مميعات دم (Warfarin/DOAC)' : 'Anticoagulant use'}</span>
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, paddingTop: 18 }}>
                <input
                  type="checkbox"
                  checked={dysphagia}
                  onChange={(e) => setDysphagia(e.target.checked)}
                />
                <span>{ar ? 'خطر صعوبة البلع (Dysphagia)' : 'Dysphagia risk'}</span>
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, paddingTop: 18 }}>
                <input
                  type="checkbox"
                  checked={enableTta}
                  onChange={(e) => setEnableTta(e.target.checked)}
                />
                <span>{ar ? 'تفعيل TTA (تعزيز وقت الاختبار)' : 'Enable TTA'}</span>
              </label>
            </div>

            <div>
              <button className="button primary" type="submit" disabled={running}>
                <Play size={16} />
                {running
                  ? ar
                    ? 'جارٍ تشغيل الوكلاء والنموذج الهجين...'
                    : 'Running Hybrid CNN+ViT & 5 Agents...'
                  : ar
                    ? 'تشغيل التحليل الهجين (CNN + ViT + Grad-CAM + 5 وكلاء)'
                    : 'Run Hybrid CNN + ViT + Grad-CAM + 5 Agents'}
              </button>
            </div>
          </form>

          {ctResult && (
            <div style={{ display: 'grid', gap: 16 }}>
              {/* Visual Grad-CAM + CNN vs ViT vs Hybrid Breakdown */}
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))',
                  gap: 16,
                }}
              >
                {/* Grad-CAM Card */}
                <div className="panel" style={{ display: 'grid', gap: 10 }}>
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: 8,
                    }}
                  >
                    <h3 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
                      <Eye size={18} />
                      {ar
                        ? 'مناطق الانتباه (Multi-Branch Grad-CAM)'
                        : 'Attention Map (Multi-Branch Grad-CAM)'}
                    </h3>
                    {ctResult.sample_reference && (
                      <Badge
                        tone={
                          ctResult.sample_reference.ground_truth_subtype ===
                          ctResult.vision_summary?.predicted_class
                            ? 'teal'
                            : 'amber'
                        }
                      >
                        {ar ? 'المرجع الحقيقي:' : 'GT:'}{' '}
                        {ctResult.sample_reference.ground_truth_subtype}
                      </Badge>
                    )}
                  </div>
                  {ctResult.vision_summary?.gradcam?.overlay_png_base64 ? (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img
                      src={`data:image/png;base64,${ctResult.vision_summary.gradcam.overlay_png_base64}`}
                      alt="Hybrid Grad-CAM Overlay"
                      style={{
                        width: '100%',
                        maxWidth: 340,
                        borderRadius: 12,
                        border: '1px solid var(--border)',
                        marginInline: 'auto',
                      }}
                    />
                  ) : (
                    <p>{ar ? 'لا تتوفر صورة Grad-CAM.' : 'No Grad-CAM overlay returned.'}</p>
                  )}
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, fontSize: '0.85rem' }}>
                    <Badge tone="teal">
                      {ar ? 'التصنيف:' : 'Predicted:'}{' '}
                      {ar
                        ? ctResult.vision_summary?.predicted_class_ar
                        : ctResult.vision_summary?.predicted_class}
                    </Badge>
                    <Badge tone="neutral">
                      {ar ? 'تركيز الانتباه:' : 'Area ≥0.5:'}{' '}
                      {(
                        (ctResult.vision_summary?.gradcam?.attention_area_ge_05 || 0) * 100
                      ).toFixed(1)}
                      %
                    </Badge>
                  </div>
                </div>

                {/* Specialist Probabilities & MoE Gate Weights */}
                <div className="panel" style={{ display: 'grid', gap: 12 }}>
                  <h3 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
                    <Layers size={18} />
                    {ar
                      ? 'دمج CNN + ViT (أوزان بوابة MoE واحتمالات الفئات)'
                      : 'CNN + ViT MoE Fusion & Subtype Probabilities'}
                  </h3>

                  {(() => {
                    const a2ev = ctResult.agents[1]?.evidence as {
                      moe_gate_weights?: { cnn: number; vit: number };
                      cnn_specialist_probs?: Record<string, number> | null;
                      vit_specialist_probs?: Record<string, number> | null;
                    };
                    const a4ev = ctResult.agents[3]?.evidence as { disagreement_js?: number };
                    const gw = a2ev?.moe_gate_weights || { cnn: 0.5, vit: 0.5 };
                    const probs = ctResult.vision_summary?.probabilities || {};
                    return (
                      <>
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                          <Badge tone="teal">CNN Gate: {(gw.cnn * 100).toFixed(1)}%</Badge>
                          <Badge tone="teal">ViT Gate: {(gw.vit * 100).toFixed(1)}%</Badge>
                          <Badge tone={(a4ev?.disagreement_js || 0) >= 0.25 ? 'amber' : 'teal'}>
                            JS Disagreement: {(a4ev?.disagreement_js || 0).toFixed(3)}
                          </Badge>
                        </div>

                        <div style={{ display: 'grid', gap: 10 }}>
                          {Object.entries(probs).map(([cls, p]) => {
                            const pCnn = a2ev?.cnn_specialist_probs?.[cls];
                            const pVit = a2ev?.vit_specialist_probs?.[cls];
                            return (
                              <div key={cls} style={{ display: 'grid', gap: 4 }}>
                                <div
                                  style={{
                                    display: 'flex',
                                    justifyContent: 'space-between',
                                    fontSize: '0.88rem',
                                  }}
                                >
                                  <strong>{ar ? SUBTYPE_LABELS_AR[cls] || cls : cls}</strong>
                                  <span>
                                    <strong>{(p * 100).toFixed(1)}%</strong>
                                    {pCnn !== undefined && pVit !== undefined && (
                                      <small style={{ opacity: 0.7, marginInlineStart: 8 }}>
                                        (CNN {(pCnn * 100).toFixed(0)}% · ViT{' '}
                                        {(pVit * 100).toFixed(0)}%)
                                      </small>
                                    )}
                                  </span>
                                </div>
                                <div
                                  style={{
                                    height: 8,
                                    borderRadius: 99,
                                    background: 'var(--border)',
                                    overflow: 'hidden',
                                  }}
                                >
                                  <div
                                    style={{
                                      width: `${Math.min(100, Math.max(2, p * 100))}%`,
                                      height: '100%',
                                      background:
                                        p >= 0.5
                                          ? 'var(--accent, #38bdf8)'
                                          : 'rgba(148,163,184,0.55)',
                                    }}
                                  />
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </>
                    );
                  })()}
                </div>
              </div>

              {renderAgentTrace(ctResult)}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: 5-AGENT MRI ISCHEMIC REVIEW */}
      {tab === 'mri' && (
        <div style={{ display: 'grid', gap: 16 }}>
          <form className="panel" onSubmit={runMriMultiAgent} style={{ display: 'grid', gap: 14 }}>
            <h2 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
              <BrainCircuit size={18} />
              {ar
                ? 'مراجعة الوكلاء الـ5 لحالات MRI (ISLES-2022 + RRE-90)'
                : '5-Agent MRI Ischemic Review (ISLES-2022 + RRE-90)'}
            </h2>

            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                gap: 12,
              }}
            >
              <label style={{ display: 'grid', gap: 4 }}>
                <span>{ar ? 'اختر الفحص المسجل' : 'Select MRI Study'}</span>
                <select
                  value={selectedStudyId}
                  onChange={(e) => setSelectedStudyId(e.target.value)}
                >
                  {studies.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.study_code} ({s.subject_code})
                    </option>
                  ))}
                </select>
              </label>

              <label style={{ display: 'grid', gap: 4 }}>
                <span>{ar ? 'زمن بدء الأعراض (ساعات)' : 'Symptom Onset (hours)'}</span>
                <input
                  type="number"
                  step="0.5"
                  value={onsetHours}
                  onChange={(e) => setOnsetHours(e.target.value)}
                />
              </label>

              <label style={{ display: 'grid', gap: 4 }}>
                <span>{ar ? 'السبب السريري (Etiology)' : 'Stroke Etiology'}</span>
                <select
                  value={etiology}
                  onChange={(e) => setEtiology(e.target.value as typeof etiology)}
                >
                  <option value="undetermined">{ar ? 'غير محدد' : 'Undetermined'}</option>
                  <option value="large_artery_atherosclerosis">
                    {ar ? 'تصلب الشرايين الكبيرة (+2)' : 'Large Artery Atherosclerosis (+2)'}
                  </option>
                  <option value="uncommon_high_risk">
                    {ar ? 'سبب نادر عالي الخطورة (+1)' : 'Uncommon High Risk (+1)'}
                  </option>
                  <option value="cardioembolic">{ar ? 'صمّي قلبي' : 'Cardioembolic'}</option>
                  <option value="small_vessel">{ar ? 'أوعية دقيقة' : 'Small Vessel'}</option>
                </select>
              </label>

              <label style={{ display: 'grid', gap: 4 }}>
                <span>{ar ? 'الضغط الانقباضي / الانبساطي' : 'Systolic BP'}</span>
                <input
                  type="number"
                  value={systolicBp}
                  onChange={(e) => setSystolicBp(e.target.value)}
                />
              </label>

              <label style={{ display: 'flex', alignItems: 'center', gap: 8, paddingTop: 18 }}>
                <input
                  type="checkbox"
                  checked={recentTia}
                  onChange={(e) => setRecentTia(e.target.checked)}
                />
                <span>{ar ? 'سوابق TIA/سكتة خلال شهر (+1)' : 'Prior TIA/Stroke (1 mo)'}</span>
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, paddingTop: 18 }}>
                <input
                  type="checkbox"
                  checked={anticoag}
                  onChange={(e) => setAnticoag(e.target.checked)}
                />
                <span>{ar ? 'استخدام مميعات الدم' : 'Anticoagulant use'}</span>
              </label>
            </div>

            <div>
              <button
                className="button primary"
                type="submit"
                disabled={running || !selectedStudyId}
              >
                <Play size={16} />
                {running
                  ? ar
                    ? 'جارٍ تنفيذ المراجعة...'
                    : 'Running review...'
                  : ar
                    ? 'تشغيل الوكلاء الخمسة على فحص MRI'
                    : 'Run 5-Agent MRI Review'}
              </button>
            </div>
          </form>

          {mriResult && (
            <div style={{ display: 'grid', gap: 16 }}>
              {mriResult.rre90 && (
                <div
                  className="panel"
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    flexWrap: 'wrap',
                    gap: 12,
                  }}
                >
                  <div>
                    <strong>
                      {ar
                        ? 'مؤشر الوقاية خلال 90 يومًا (RRE-90)'
                        : '90-Day Recurrence Risk Estimator (RRE-90)'}
                    </strong>
                    <p style={{ margin: '4px 0 0', opacity: 0.85 }}>
                      {ar ? mriResult.rre90.risk_band_ar : mriResult.rre90.risk_band_en}
                    </p>
                  </div>
                  <Badge tone={mriResult.rre90.risk_tier === 'high' ? 'amber' : 'teal'}>
                    {mriResult.rre90.score} / {mriResult.rre90.max_score} (
                    {mriResult.rre90.risk_tier})
                  </Badge>
                </div>
              )}
              {renderAgentTrace(mriResult)}
            </div>
          )}
        </div>
      )}

      {/* TAB 3: RESEARCH TRACK C ABLATION, 5-FOLD CV & PUBLICATION FIGURES */}
      {tab === 'research' && (
        <div style={{ display: 'grid', gap: 16 }}>
          {ablationKeys.length === 0 && cv5Keys.length === 0 ? (
            <div className="panel">
              <p style={{ margin: 0 }}>
                {ar
                  ? 'لا توجد تقارير Ablation أو 5-Fold محفوظة بعد في data/models/bhsd_hybrid/. بمجرد اكتمال التدريب ستظهر الجداول والرسومات واختبارات McNemar وWilcoxon هنا تلقائيًا.'
                  : 'No saved ablation or 5-fold reports found in data/models/bhsd_hybrid/ yet. Run training to populate tables and publication figures automatically.'}
              </p>
            </div>
          ) : (
            ablationKeys.map((key) => {
              const rep = benchmarks!.ablation_reports[key];
              return (
                <div
                  key={key}
                  className="panel"
                  style={{ display: 'grid', gap: 14, overflowX: 'auto' }}
                >
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      flexWrap: 'wrap',
                      gap: 8,
                    }}
                  >
                    <h3 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
                      <CheckCircle2 size={18} />
                      {ar
                        ? 'جدول المقارنة الاستبعادية (CNN مقابل ViT مقابل الهجين)'
                        : 'Ablation Benchmark Table'}{' '}
                      — <code>{rep.task_mode}</code>
                    </h3>
                    <Badge tone="neutral">Split SHA: {rep.split_sha256.slice(0, 12)}</Badge>
                  </div>

                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.88rem' }}>
                    <thead>
                      <tr style={{ borderBottom: '1px solid var(--border)', textAlign: 'start' }}>
                        <th style={{ padding: 8 }}>{ar ? 'المعمارية' : 'Architecture'}</th>
                        <th style={{ padding: 8 }}>Accuracy</th>
                        <th style={{ padding: 8 }}>Macro F1</th>
                        <th style={{ padding: 8 }}>Macro AUROC</th>
                        <th style={{ padding: 8 }}>ECE (T*)</th>
                        <th style={{ padding: 8 }}>Grad-CAM Pointing</th>
                        <th style={{ padding: 8 }}>Energy-in-Mask</th>
                        <th style={{ padding: 8 }}>JS Disagreement</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(rep.models).map(([mName, m]) => (
                        <tr
                          key={mName}
                          style={{
                            borderBottom: '1px solid var(--border)',
                            fontWeight: mName === 'hybrid_moe_guided' ? 700 : 400,
                          }}
                        >
                          <td style={{ padding: 8 }}>
                            <code>{mName}</code>
                          </td>
                          <td style={{ padding: 8 }}>{(m.accuracy * 100).toFixed(2)}%</td>
                          <td style={{ padding: 8 }}>{(m.macro_f1 * 100).toFixed(2)}%</td>
                          <td style={{ padding: 8 }}>
                            {m.macro_auroc !== null ? (m.macro_auroc * 100).toFixed(2) + '%' : '—'}
                          </td>
                          <td style={{ padding: 8 }}>
                            {m.calibration_after_T?.ece?.toFixed(4) ?? '—'}
                          </td>
                          <td style={{ padding: 8 }}>
                            {(m.gradcam_pointing_game_hit_rate * 100).toFixed(1)}%
                          </td>
                          <td style={{ padding: 8 }}>
                            {m.gradcam_mean_energy_inside_mask !== null
                              ? (m.gradcam_mean_energy_inside_mask * 100).toFixed(1) + '%'
                              : '—'}
                          </td>
                          <td style={{ padding: 8 }}>
                            {m.mean_disagreement_js?.toFixed(4) ?? '0.0000'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>

                  {rep.statistical_significance && (
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
                      {Object.entries(rep.statistical_significance).map(([pair, tests]) => (
                        <div
                          key={pair}
                          style={{
                            padding: '8px 12px',
                            borderRadius: 10,
                            border: '1px solid var(--border)',
                            fontSize: '0.84rem',
                          }}
                        >
                          <strong>{pair}</strong>
                          <div>
                            McNemar p={tests.mcnemar_accuracy?.p_value ?? '—'}{' '}
                            {tests.mcnemar_accuracy?.significant_p05 ? '★ (p<0.05)' : ''}
                          </div>
                          <div>
                            Wilcoxon CAM p={tests.wilcoxon_gradcam_energy?.p_value ?? '—'}{' '}
                            {tests.wilcoxon_gradcam_energy?.significant_p05 ? '★ (p<0.05)' : ''}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })
          )}

          {/* 5-Fold CV Summaries */}
          {cv5Keys.map((k) => {
            const cv = benchmarks!.cv5_reports[k];
            return (
              <div key={k} className="panel" style={{ display: 'grid', gap: 10 }}>
                <h3 style={{ margin: 0 }}>
                  5-Fold Stratified Patient-Prefix CV — <code>{cv.arch_mode}</code> ({cv.task_mode})
                </h3>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
                  {Object.entries(cv.aggregate_5fold).map(([metric, vals]) => (
                    <Badge key={metric} tone="teal">
                      {metric}: {vals.mean ?? '—'} ± {vals.std ?? '—'}
                    </Badge>
                  ))}
                </div>
              </div>
            );
          })}

          {/* Publication Figures */}
          {(benchmarks?.figures || []).length > 0 && (
            <div style={{ display: 'grid', gap: 16 }}>
              {benchmarks!.figures.map((fig) => (
                <div key={fig.name} className="panel" style={{ display: 'grid', gap: 8 }}>
                  <strong>{fig.name}</strong>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={`data:image/png;base64,${fig.png_base64}`}
                    alt={fig.name}
                    style={{
                      width: '100%',
                      maxWidth: 920,
                      borderRadius: 10,
                      border: '1px solid var(--border)',
                    }}
                  />
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
