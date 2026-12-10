'use client';

import { useState } from 'react';
import { BrainCircuit, ShieldAlert } from 'lucide-react';
import { useLocale } from '@/lib/i18n';
import { useResource } from '@/lib/use-resource';
import { Badge } from './ui';

type SymbolicRule = {
  rule_id: string;
  fired: boolean;
  severity: 'neutral' | 'low' | 'moderate' | 'high';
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

type ScoringFactor = {
  factor: string;
  label_en: string;
  label_ar: string;
  active: boolean;
  points: number;
  source: string;
};

type NeuroSymbolicResponse = {
  pipeline_version: string;
  is_demo_study: boolean;
  research_use_only: boolean;
  exact_date_prediction_possible: boolean;
  date_prediction_scientific_note_en: string;
  date_prediction_scientific_note_ar: string;
  symbolic_rules: SymbolicRule[];
  ontology_concepts: OntologyConcept[];
  rre90: {
    reference: string;
    score: number;
    max_score: number;
    risk_tier: 'low' | 'moderate' | 'high';
    risk_band_en: string;
    risk_band_ar: string;
    auto_multifocal_detected: boolean;
    scoring_breakdown: ScoringFactor[];
  };
};

export function NeuroSymbolicPanel({
  studyId,
  maskAssetId,
}: {
  studyId: string;
  maskAssetId: string | null;
}) {
  const { locale } = useLocale();
  const isAr = locale === 'ar';

  const [recentTia, setRecentTia] = useState(false);
  const [etiology, setEtiology] = useState<
    | 'undetermined'
    | 'small_vessel'
    | 'cardioembolic'
    | 'uncommon_high_risk'
    | 'large_artery_atherosclerosis'
  >('undetermined');
  const [multiCirc, setMultiCirc] = useState(false);
  const [diffAges, setDiffAges] = useState(false);
  const [cortical, setCortical] = useState(false);

  const params = new URLSearchParams();
  if (maskAssetId) params.set('mask_asset_id', maskAssetId);
  if (recentTia) params.set('recent_tia_or_stroke_1m', 'true');
  if (etiology !== 'undetermined') params.set('stroke_etiology', etiology);
  if (multiCirc) params.set('multiple_vascular_circulations', 'true');
  if (diffAges) params.set('infarcts_different_ages', 'true');
  if (cortical) params.set('isolated_cortical_infarct', 'true');

  const query = params.toString();
  const res = useResource<NeuroSymbolicResponse>(
    `/studies/${studyId}/neuro-symbolic${query ? `?${query}` : ''}`,
  );

  const data = res.data;
  if (!data) return null;

  const riskTone =
    data.rre90.risk_tier === 'high'
      ? 'amber'
      : data.rre90.risk_tier === 'moderate'
        ? 'neutral'
        : 'teal';

  return (
    <details className="provenance" data-testid="neuro-symbolic-panel">
      <summary className="flex items-center gap-2">
        <BrainCircuit size={14} />
        <span>
          {isAr
            ? 'التفسير الدلالي (Neuro-Symbolic) ومقياس خطر التكرار (RRE-90)'
            : 'Neuro-Symbolic Ontology & 90-Day Recurrence Risk (RRE-90)'}
        </span>
      </summary>
      <div className="flex flex-col gap-3 pt-2 text-xs">
        <div className="flex flex-wrap gap-1.5">
          {data.ontology_concepts.map((c) => (
            <Badge key={`${c.ontology}-${c.code}`} tone="neutral">
              {c.ontology}:{c.code} · {isAr ? c.label_ar : c.label_en}
            </Badge>
          ))}
        </div>

        <div className="flex flex-col gap-1.5">
          {data.symbolic_rules.map((rule) => (
            <div key={rule.rule_id} className="rounded border border-border/50 p-2">
              <div className="flex items-center justify-between gap-2">
                <strong>{isAr ? rule.title_ar : rule.title_en}</strong>
                <code className="text-[10px] opacity-75">{rule.rule_id}</code>
              </div>
              <p className="muted mt-1">{isAr ? rule.rationale_ar : rule.rationale_en}</p>
            </div>
          ))}
        </div>

        <div className="rounded border border-border/60 p-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <strong>
              {isAr
                ? `مقياس RRE-90 البحثي: ${data.rre90.score} / ${data.rre90.max_score}`
                : `RRE-90 Research Score: ${data.rre90.score} / ${data.rre90.max_score}`}
            </strong>
            <Badge tone={riskTone}>
              {isAr ? data.rre90.risk_band_ar : data.rre90.risk_band_en}
            </Badge>
          </div>
          <p className="muted mt-1 text-[11px]">{data.rre90.reference}</p>

          <div className="mt-2 flex flex-col gap-1.5">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={recentTia}
                onChange={(e) => setRecentTia(e.target.checked)}
              />
              <span>
                {isAr
                  ? 'سوابق نوبة إقفارية عابرة/سكتة خلال الشهر الماضي (+1)'
                  : 'Prior TIA/stroke within past month (+1)'}
              </span>
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={multiCirc}
                onChange={(e) => setMultiCirc(e.target.checked)}
              />
              <span>
                {isAr
                  ? 'احتشاءات متزامنة في أكثر من نطاق شرياني (+1)'
                  : 'Simultaneous infarcts in multiple vascular circulations (+1)'}
              </span>
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={diffAges}
                onChange={(e) => setDiffAges(e.target.checked)}
              />
              <span>
                {isAr ? 'احتشاءات بأعمار زمنية مختلفة (+1)' : 'Infarcts of different ages (+1)'}
              </span>
            </label>
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={cortical}
                onChange={(e) => setCortical(e.target.checked)}
              />
              <span>{isAr ? 'احتشاء قشري معزول (+1)' : 'Isolated cortical infarct (+1)'}</span>
            </label>
            <label className="flex flex-col gap-1">
              <span>{isAr ? 'السبب المرجّح للسكتة:' : 'Admission stroke etiology:'}</span>
              <select
                className="select"
                value={etiology}
                onChange={(e) => setEtiology(e.target.value as typeof etiology)}
              >
                <option value="undetermined">
                  {isAr ? 'غير محدد / أخرى (+0)' : 'Undetermined / Other (+0)'}
                </option>
                <option value="small_vessel">
                  {isAr ? 'أوعية دقيقة (+0)' : 'Small-vessel occlusion (+0)'}
                </option>
                <option value="cardioembolic">
                  {isAr ? 'صمّة قلبية (+0)' : 'Cardioembolic (+0)'}
                </option>
                <option value="uncommon_high_risk">
                  {isAr ? 'سبب غير شائع عالي الخطورة (+1)' : 'Uncommon high-risk etiology (+1)'}
                </option>
                <option value="large_artery_atherosclerosis">
                  {isAr ? 'تصلّب شريان كبير (+2)' : 'Large-artery atherosclerosis (+2)'}
                </option>
              </select>
            </label>
          </div>

          <div className="mt-2.5 flex items-start gap-2 rounded border border-amber-500/30 bg-amber-500/10 p-2 text-[11px]">
            <ShieldAlert size={14} className="mt-0.5 shrink-0" />
            <span>
              {isAr
                ? data.date_prediction_scientific_note_ar
                : data.date_prediction_scientific_note_en}
            </span>
          </div>
        </div>
      </div>
    </details>
  );
}
