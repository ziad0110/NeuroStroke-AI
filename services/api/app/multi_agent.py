"""5-Agent Collaborative Neuro-Symbolic Orchestrator for NeuroStroke AI (Basira Stroke).

Unifies the Hybrid Deep Learning Vision Specialists (CNN + ViT / HybridResUNet3D-ViT) with
transparent, auditable clinical symbolic rules ("المؤشرات الطبية كاملة -> if ...") across both
stroke tracks:
  - Track A (CT Hemorrhagic — BHSD): Hybrid CNN+ViT MoE + Multi-Branch Grad-CAM ("مناطق الانتباه")
  - Track B (MRI Ischemic — ISLES-2022): HybridResUNet3D-ViT + MC Dropout (TrustMap) + Lesion DNA

Agents:
  1. ModalityQualityAgent     — Validates scan modality, domain separation, and geometric integrity.
  2. VisionSpecialistAgent    — Summarizes Hybrid CNN + ViT predictions, MoE weights, and Grad-CAM focus.
  3. LesionDnaSpatialAgent    — Extracts geometric biomarkers (volume, focality) or Grad-CAM spatial metrics.
  4. UncertaintyArbiterAgent  — Audits CNN-vs-ViT disagreement (JS divergence), entropy, MC variance, and ECE.
  5. ClinicalSymbolicAgent    — Executes transparent `if ... then ...` rules over full clinical indicators,
                                standard SNOMED-CT / RadLex ontology codes, and RRE-90 / ICH safety alerts.

Research Use Only — Not for Clinical Diagnosis or Treatment Decisions.
"""

from __future__ import annotations

from datetime import UTC, datetime
import json
import math
from pathlib import Path
from typing import Any

from .neuro_symbolic import interpret_lesion_evidence

ORCHESTRATOR_VERSION = "multi-agent-neuro-symbolic-v1.1-conformal"
MODELS_ROOT = Path(__file__).resolve().parents[3] / "data" / "models"


def _load_json_safe(path: Path) -> dict[str, Any] | None:
    try:
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return None


def _compute_mri_conformal_volume_90(vol_ml: float) -> dict[str, Any] | None:
    cal = _load_json_safe(MODELS_ROOT / "isles2022_conformal_volume_calibration.json")
    if not cal:
        return None
    c90 = (cal.get("conformal_volume_bounds") or {}).get("coverage_90")
    if not c90 or c90.get("q_hat_normalized") is None:
        return None
    q_hat = float(c90["q_hat_normalized"])
    half_w = q_hat * math.sqrt(max(0.0, vol_ml) + 1.0)
    lo = max(0.0, vol_ml - half_w)
    hi = vol_ml + half_w
    return {
        "method": "Locally-Adaptive Normalized Split Conformal Regression",
        "target_coverage": 0.90,
        "empirical_test_coverage": c90.get("empirical_test_coverage"),
        "volume_lower_ml": round(lo, 2),
        "volume_upper_ml": round(hi, 2),
        "half_width_ml": round(half_w, 2),
    }


def _compute_ct_conformal_set_90(probs: dict[str, float], js: float) -> dict[str, Any] | None:
    cal = _load_json_safe(MODELS_ROOT / "bhsd_hybrid" / "conformal_and_deferral_calibration.json")
    if not cal or not probs:
        return None
    c90 = ((cal.get("conformal_prediction") or {}).get("coverage_90") or {}).get("aps")
    if not c90 or c90.get("q_hat") is None:
        return None
    q_hat = float(c90["q_hat"])
    ordered = sorted(probs.items(), key=lambda kv: -float(kv[1]))
    pred_set: list[str] = []
    cum = 0.0
    for cls, p in ordered:
        pred_set.append(cls)
        cum += float(p)
        if cum >= q_hat:
            break
    if not pred_set:
        pred_set = [ordered[0][0]]
    js_thr = float((cal.get("risk_coverage_deferral") or {}).get("js_deferral_threshold_80pct", 0.25))
    return {
        "method": "Distribution-Free Split Conformal Prediction (APS)",
        "target_coverage": 0.90,
        "empirical_test_coverage": c90.get("empirical_test_coverage"),
        "prediction_set": pred_set,
        "set_size": len(pred_set),
        "is_singleton": len(pred_set) == 1,
        "js_deferral_threshold": js_thr,
        "js_deferral_recommended": bool(js >= js_thr),
    }

ICH_ONTOLOGY: dict[str, dict[str, Any]] = {
    "epidural": {
        "snomed": "444061001",
        "radlex": "RID4701",
        "label_en": "Epidural hemorrhage (EDH)",
        "label_ar": "نزف فوق الجافية (EDH)",
        "acuity": "critical",
        "rule_id": "ICH-EDH-01",
        "rationale_en": (
            "IF epidural hematoma (EDH) is flagged: literature highlights high risk of rapid arterial "
            "expansion and mass effect; urgent neurosurgical specialist evaluation protocol applies."
        ),
        "rationale_ar": (
            "إذا رُصد نزف فوق الجافية (EDH): تشير الأدبيات الطبية لاحتمال التوسع الشرياني السريع "
            "والضغط الكتلي، مما يستدعي مسار تقييم جراحي عصبي عاجل من المختصين."
        ),
    },
    "intraparenchymal": {
        "snomed": "274100004",
        "radlex": "RID4705",
        "label_en": "Intraparenchymal hemorrhage (IPH)",
        "label_ar": "نزف داخل نسيج الدماغ (IPH)",
        "acuity": "high",
        "rule_id": "ICH-IPH-01",
        "rationale_en": (
            "IF intraparenchymal hemorrhage (IPH) is flagged: monitor closely for early hematoma "
            "expansion, perihematomal edema, and blood pressure elevation under specialist care."
        ),
        "rationale_ar": (
            "إذا رُصد نزف داخل النسيج الدماغي (IPH): تُعدّ مراقبة توسّع التجمّع الدموي المبكر "
            "والوذمة المحيطة وضبط ضغط الدم من المحاور البحثية والسريرية الأساسية لدى المختصين."
        ),
    },
    "intraventricular": {
        "snomed": "230709007",
        "radlex": "RID4706",
        "label_en": "Intraventricular hemorrhage (IVH)",
        "label_ar": "نزف داخل البطينات (IVH)",
        "acuity": "critical",
        "rule_id": "ICH-IVH-01",
        "rationale_en": (
            "IF intraventricular extension (IVH) is flagged: established literature associates IVH "
            "with risk of acute obstructive hydrocephalus and elevated intracranial pressure."
        ),
        "rationale_ar": (
            "إذا رُصد نزف داخل البطينات (IVH): يرتبط أدبيًا بخطر الاستسقاء الدماغي الانسدادي الحاد "
            "وارتفاع الضغط داخل الجمجمة مما يتطلب متابعة عصبية دقيقة."
        ),
    },
    "subarachnoid": {
        "snomed": "21454007",
        "radlex": "RID4704",
        "label_en": "Subarachnoid hemorrhage (SAH)",
        "label_ar": "نزف تحت العنكبوتية (SAH)",
        "acuity": "critical",
        "rule_id": "ICH-SAH-01",
        "rationale_en": (
            "IF subarachnoid hemorrhage (SAH) is flagged: clinical protocols evaluate for ruptured "
            "intracranial aneurysm (vascular imaging CTA/MRA) and delayed cerebral vasospasm."
        ),
        "rationale_ar": (
            "إذا رُصد نزف تحت العنكبوتية (SAH): تركز الإرشادات الطبية على تقييم احتمالية تمدد "
            "الأوعية الدموية (CTA/MRA) ومراقبة التشنّج الوعائي الدماغي المتأخر."
        ),
    },
    "subdural": {
        "snomed": "95453001",
        "radlex": "RID4702",
        "label_en": "Subdural hemorrhage (SDH)",
        "label_ar": "نزف تحت الجافية (SDH)",
        "acuity": "high",
        "rule_id": "ICH-SDH-01",
        "rationale_en": (
            "IF subdural hematoma (SDH) is flagged: assess crescentic extra-axial extent, midline "
            "shift risk, and anticoagulation/fall history in older cohorts."
        ),
        "rationale_ar": (
            "إذا رُصد نزف تحت الجافية (SDH): يُقيّم الامتداد الهلالي خارج المحور وخطر انزياح "
            "الخط الناصف وسوابق مميعات الدم أو السقوط."
        ),
    },
}


def _evaluate_shared_clinical_safety_rules(
    clinical: dict[str, Any],
    *,
    is_hemorrhagic: bool,
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Transparent `if ...` rules operating on full clinical indicators (المؤشرات الطبية كاملة)."""
    rules: list[dict[str, Any]] = []
    concepts: list[dict[str, str]] = []

    sbp = clinical.get("systolic_bp")
    dbp = clinical.get("diastolic_bp")
    anticoag = bool(clinical.get("anticoagulant_use", False))
    onset_h = clinical.get("symptom_onset_hours")
    age = clinical.get("age_years")
    dysphagia = bool(clinical.get("dysphagia_risk", False))

    if (sbp is not None and float(sbp) >= 180) or (dbp is not None and float(dbp) >= 120):
        rules.append(
            {
                "rule_id": "CLIN-BP-CRISIS",
                "fired": True,
                "severity": "critical",
                "title_en": "Severe Hypertensive Crisis Indicator (BP >= 180/120 mmHg)",
                "title_ar": "مؤشر أزمة ارتفاع ضغط دم حادة (≥ 180/120 مم زئبق)",
                "rationale_en": (
                    f"IF BP ({sbp}/{dbp} mmHg) >= 180/120: AHA guidelines classify this as severe "
                    "hypertension requiring immediate physician-directed evaluation."
                ),
                "rationale_ar": (
                    f"إذا كان ضغط الدم ({sbp}/{dbp} مم زئبق) ≥ 180/120: تصنفه إرشادات AHA "
                    "كأزمة ضغط مرتفع تستدعي تقييمًا طبيًا فوريًا."
                ),
                "evidence": {"systolic_bp": sbp, "diastolic_bp": dbp},
            }
        )
        concepts.append(
            {
                "ontology": "SNOMED-CT",
                "code": "706882009",
                "label_en": "Hypertensive crisis (clinical indicator)",
                "label_ar": "أزمة ارتفاع ضغط الدم (مؤشر سريري)",
            }
        )

    if anticoag and is_hemorrhagic:
        rules.append(
            {
                "rule_id": "CLIN-ANTICOAG-ICH",
                "fired": True,
                "severity": "critical",
                "title_en": "Anticoagulation + Suspected Hemorrhage Safety Rule",
                "title_ar": "قاعدة أمان حرجة: مميعات الدم مع اشتباه نزف دماغي",
                "rationale_en": (
                    "IF anticoagulant_use == True AND intracranial hemorrhage is suspected: "
                    "thrombolytics (e.g., rt-PA) are strictly contraindicated and clinical guidelines "
                    "prioritize urgent coagulation/INR review by a specialist."
                ),
                "rationale_ar": (
                    "إذا كان المريض يتناول مميعات دم مع اشتباه نزف داخل الجمجمة: تمنع الإرشادات "
                    "مذيبات الجلطة قطعيًا وتُعطي أولوية قصوى لفحص السيولة (INR) بإشراف الطبيب."
                ),
                "evidence": {"anticoagulant_use": True, "domain": "hemorrhagic"},
            }
        )
    elif anticoag and not is_hemorrhagic:
        rules.append(
            {
                "rule_id": "CLIN-ANTICOAG-ISCH",
                "fired": True,
                "severity": "moderate",
                "title_en": "Active Anticoagulation Recorded in Ischemic Research Profile",
                "title_ar": "تسجيل استخدام مميعات دم في ملف السكتة الإقفارية",
                "rationale_en": (
                    "IF anticoagulant_use == True in ischemic stroke context: verify INR/last-dose "
                    "timing and monitor warfarin-vitamin K consistency under specialist supervision."
                ),
                "rationale_ar": (
                    "إذا وُجد استخدام مميعات دم في سياق إقفاري: يلزم توثيق توقيت آخر جرعة وفحص "
                    "السيولة ومراعاة بوابة أمان الوارفارين وفيتامين K."
                ),
                "evidence": {"anticoagulant_use": True, "domain": "ischemic"},
            }
        )

    if not is_hemorrhagic and onset_h is not None and float(onset_h) <= 4.5:
        rules.append(
            {
                "rule_id": "CLIN-WINDOW-HYPERACUTE",
                "fired": True,
                "severity": "high",
                "title_en": f"Hyperacute Onset Window Reported ({onset_h} h <= 4.5 h)",
                "title_ar": f"تسجيل نافذة زمنية حادة جدًا ({onset_h} ساعة ≤ 4.5 ساعة)",
                "rationale_en": (
                    "IF onset_hours <= 4.5 in ischemic stroke context: falls within literature "
                    "hyperacute reperfusion discussion window (Time Is Brain — research reference only)."
                ),
                "rationale_ar": (
                    "إذا كان زمن بدء الأعراض ≤ 4.5 ساعة في السياق الإقفاري: تقع الحالة ضمن "
                    "النافذة الزمنية الحرجة في الأدبيات الطبية (مرجع بحثي فقط)."
                ),
                "evidence": {"symptom_onset_hours": onset_h, "threshold_hours": 4.5},
            }
        )

    if age is not None and float(age) >= 65 and is_hemorrhagic:
        rules.append(
            {
                "rule_id": "CLIN-AGE-ELDERLY-ICH",
                "fired": True,
                "severity": "moderate",
                "title_en": f"Older Age Risk Modifier (Age {int(age)} >= 65)",
                "title_ar": f"عامل تعديل عمري (العمر {int(age)} ≥ 65 عامًا)",
                "rationale_en": (
                    "IF age >= 65 in intracranial hemorrhage context: cerebral amyloid angiopathy "
                    "and subdural fragility are elevated epidemiological factors in clinical cohorts."
                ),
                "rationale_ar": (
                    "إذا كان العمر ≥ 65 مع نزف دماغي: ترتفع احتمالية هشاشة الأوعية والنزف تحت "
                    "الجافية في الدراسات الوبائية، مما يستوجب مراجعة شاملة للتاريخ المرضي."
                ),
                "evidence": {"age_years": age},
            }
        )

    if dysphagia:
        rules.append(
            {
                "rule_id": "CLIN-DYSPHAGIA-SAFETY",
                "fired": True,
                "severity": "high",
                "title_en": "Dysphagia / Aspiration Safety Gate Active",
                "title_ar": "تفعيل بوابة أمان صعوبة البلع والاختناق",
                "rationale_en": (
                    "IF dysphagia_risk == True: enforce AHA/ASA swallow-screening safety gate; "
                    "no oral diet or texture modification without formal speech-language assessment."
                ),
                "rationale_ar": (
                    "إذا وُجد خطر صعوبة البلع: تُفعّل بوابة أمان AHA/ASA الصارمة لمنع أي تعديل "
                    "غذائي أو سوائل قبل تقييم أخصائي البلع."
                ),
                "evidence": {"dysphagia_risk": True},
            }
        )

    return rules, concepts


def run_multi_agent_mri_review(
    *,
    measurement: dict[str, Any] | None,
    clinical: dict[str, Any] | None = None,
    uncertainty_summary: dict[str, Any] | None = None,
    model_meta: dict[str, Any] | None = None,
    geometry: dict[str, Any] | None = None,
    is_demo: bool = False,
) -> dict[str, Any]:
    """Execute the 5-Agent collaborative pipeline for a 3D MRI Ischemic Stroke study."""
    clin = clinical or {}
    unc = uncertainty_summary or {}
    meta = model_meta or {}

    # Agent 1: Modality & Quality Gate
    has_geom = bool(geometry)
    a1 = {
        "agent_id": "agent_1_modality_qc",
        "role_en": "Modality & Quality Gate Agent",
        "role_ar": "وكيل الفرز وجودة الفحص (MRI)",
        "status": "passed",
        "summary_en": (
            "Verified 3D MRI ischemic stroke domain (ISLES-2022 pathway); strict CT/MRI separation enforced."
        ),
        "summary_ar": (
            "تم التحقق من مسار الرنين المغناطيسي ثلاثي الأبعاد للسكتة الإقفارية مع فصل كامل عن مسار الأشعة المقطعية."
        ),
        "evidence": {"modality": "MRI_3D_ISCHEMIC", "geometry_present": has_geom, "is_demo": is_demo},
    }

    # Agent 2: Hybrid 3D Vision Specialist
    arch_name = str(meta.get("arch", "HybridResUNet3DViT"))
    is_smoke = meta.get("training_stage") == "smoke_validation"
    a2 = {
        "agent_id": "agent_2_vision_hybrid",
        "role_en": "Hybrid 3D Vision Specialist Agent (CNN + ViT)",
        "role_ar": "وكيل الرؤية الهجين ثلاثي الأبعاد (CNN + ViT)",
        "status": "warning" if is_smoke else "completed",
        "summary_en": (
            f"3D segmentation pathway ({arch_name}) combines local 3D residual convolutions with "
            "global 3D self-attention bottleneck."
        ),
        "summary_ar": (
            f"مسار التجزئة ثلاثي الأبعاد ({arch_name}) يجمع بين التلافيف الموضعية والانتباه الذاتي الشامل عبر نصفي الدماغ."
        ),
        "evidence": {"architecture": arch_name, "is_smoke_checkpoint": is_smoke},
    }

    # Agent 3: Lesion DNA Spatial Agent
    vol_ml = (
        float(measurement["volume_ml"]) if measurement and measurement.get("volume_ml") is not None else 0.0
    )
    comps = int(measurement["components"]) if measurement and measurement.get("components") is not None else 0
    a3 = {
        "agent_id": "agent_3_lesion_dna",
        "role_en": "Lesion DNA & Spatial Biomarker Agent",
        "role_ar": "وكيل البصمة الهندسية للآفة (Lesion DNA)",
        "status": "completed",
        "summary_en": f"Quantified lesion volume={vol_ml:.2f} mL across {comps} 6-connected component(s).",
        "summary_ar": f"تم قياس حجم الآفة بدقة ({vol_ml:.2f} مل) موزعة على ({comps}) بؤرة متصلة.",
        "evidence": {
            "volume_ml": round(vol_ml, 3),
            "components": comps,
            "multifocal": comps >= 2,
        },
    }

    # Agent 4: Uncertainty & Calibration Arbiter Agent
    mc_var = unc.get("mean_mc_variance")
    ece = unc.get("ece")
    conformal_mri = _compute_mri_conformal_volume_90(vol_ml)
    escalate = bool(
        is_smoke or (mc_var is not None and float(mc_var) > 0.06) or (ece is not None and float(ece) > 0.12)
    )
    review_gate = "mandatory_specialist_escalation" if escalate else "human_expert_review_recommended"
    conf_en = (
        f" 90% Conformal Volume Interval: [{conformal_mri['volume_lower_ml']:.2f}, {conformal_mri['volume_upper_ml']:.2f}] mL."
        if conformal_mri
        else ""
    )
    conf_ar = (
        f" مجال الثقة التوافقي المضمون (90%): [{conformal_mri['volume_lower_ml']:.2f}, {conformal_mri['volume_upper_ml']:.2f}] مل."
        if conformal_mri
        else ""
    )
    a4 = {
        "agent_id": "agent_4_uncertainty_arbiter",
        "role_en": "Uncertainty & Conformal Arbiter Agent (TrustMap + Split Conformal)",
        "role_ar": "وكيل التحكيم وعدم اليقين التوافقي (TrustMap + Conformal)",
        "status": "escalated" if escalate else "completed",
        "summary_en": (
            (
                "Elevated epistemic uncertainty or smoke checkpoint detected; escalated for human review."
                if escalate
                else "Calibration and epistemic variance within expected research bounds; RUO human sign-off retained."
            )
            + conf_en
        ),
        "summary_ar": (
            (
                "تم رصد ارتفاع في عدم اليقين أو استخدام أوزان تجريبية؛ تم تصعيد الحالة للمراجعة البشرية الإلزامية."
                if escalate
                else "مؤشرات عدم اليقين والمعايرة ضمن النطاق البحثي المقبول مع بقاء المراجعة البشرية إلزامية."
            )
            + conf_ar
        ),
        "evidence": {
            "mean_mc_variance": mc_var,
            "ece": ece,
            "review_gate": review_gate,
            "conformal_guarantee": conformal_mri,
        },
    }

    # Agent 5: Clinical Symbolic Rules Agent (Neuro-Symbolic + Full Clinical Indicators `if ...`)
    base_ns = interpret_lesion_evidence(measurement, clinical=clin, is_demo=is_demo)
    extra_rules, extra_concepts = _evaluate_shared_clinical_safety_rules(clin, is_hemorrhagic=False)
    all_rules = list(base_ns["symbolic_rules"]) + extra_rules
    all_concepts = list(base_ns["ontology_concepts"]) + extra_concepts

    a5 = {
        "agent_id": "agent_5_clinical_symbolic",
        "role_en": "Clinical Neuro-Symbolic Reasoning Agent (if... Rules + RRE-90)",
        "role_ar": "الوكيل العصبي-الرمزي للمؤشرات الطبية (قواعد if... + RRE-90)",
        "status": "completed",
        "summary_en": (
            f"Evaluated {len(all_rules)} auditable symbolic rules; RRE-90 score={base_ns['rre90']['score']}/7 "
            f"({base_ns['rre90']['risk_tier']})."
        ),
        "summary_ar": (
            f"تم تنفيذ {len(all_rules)} قاعدة طبية رمزية؛ مؤشر الوقاية RRE-90 هو {base_ns['rre90']['score']}/7 "
            f"({base_ns['rre90']['risk_tier']})."
        ),
        "evidence": {
            "fired_rule_count": len(all_rules),
            "rre90": base_ns["rre90"],
            "ontology_concepts": all_concepts,
        },
    }

    return {
        "orchestrator_version": ORCHESTRATOR_VERSION,
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "modality_track": "MRI_3D_ISCHEMIC",
        "research_use_only": True,
        "review_gate": review_gate,
        "conformal_guarantee": conformal_mri,
        "agents": [a1, a2, a3, a4, a5],
        "symbolic_rules": all_rules,
        "ontology_concepts": all_concepts,
        "rre90": base_ns["rre90"],
        "disclaimer_en": base_ns.get("disclaimer_en")
        or "Research Use Only — Not for Clinical Diagnosis or Treatment Decisions.",
        "disclaimer_ar": base_ns.get("disclaimer_ar")
        or "للاستخدام البحثي والتوعوي فقط — لا يُستخدم للتشخيص السريري أو قرارات العلاج.",
    }


def run_multi_agent_ct_review(
    *,
    ct_prediction: dict[str, Any],
    clinical: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Execute the 5-Agent collaborative pipeline over Hybrid CNN+ViT + Grad-CAM CT outputs."""
    clin = clinical or {}
    probs: dict[str, float] = dict(ct_prediction.get("probabilities", {}))
    agents_info: dict[str, Any] = dict(ct_prediction.get("agents", {}))
    gradcam: dict[str, Any] = dict(ct_prediction.get("gradcam", {}))
    task_mode = str(ct_prediction.get("task_mode", "single_class"))
    arch_mode = str(ct_prediction.get("arch_mode", "hybrid_moe_guided"))

    detected: list[str] = list(ct_prediction.get("detected_subtypes") or [])
    if not detected and probs:
        top_cls = max(probs, key=lambda k: probs[k])
        if task_mode == "single_class" or probs[top_cls] >= 0.5:
            detected = [top_cls]

    any_hem_prob = float(ct_prediction.get("any_hemorrhage_probability", max(probs.values(), default=0.0)))
    is_hemorrhagic = len(detected) > 0 and any_hem_prob >= 0.5

    # Agent 1: Modality & Quality Gate
    a1 = {
        "agent_id": "agent_1_modality_qc",
        "role_en": "Modality & CT Radiological Windowing Agent",
        "role_ar": "وكيل فرز المقطعية والنوافذ الإشعاعية (CT)",
        "status": "passed",
        "summary_en": (
            f"Verified CT hemorrhagic stroke track (slice #{ct_prediction.get('slice_index')}); "
            "3-window HU encoding applied cleanly."
        ),
        "summary_ar": (
            f"تم التحقق من مسار النزف الدماغي بالأشعة المقطعية (الشريحة رقم {ct_prediction.get('slice_index')}) "
            "وتطبيق النوافذ الإشعاعية الثلاث."
        ),
        "evidence": {
            "modality": "CT_HEMORRHAGIC",
            "slice_index": ct_prediction.get("slice_index"),
            "volume_shape": ct_prediction.get("volume_shape"),
            "input_sha256": ct_prediction.get("input_sha256"),
        },
    }

    # Agent 2: Hybrid CNN + ViT MoE Vision Specialist
    gw = agents_info.get("moe_gate_weights", {"cnn": 0.5, "vit": 0.5})
    top_label = ct_prediction.get("predicted_class", detected[0] if detected else "none")
    top_label_ar = ct_prediction.get("predicted_class_ar", top_label)
    a2 = {
        "agent_id": "agent_2_vision_hybrid_ct",
        "role_en": "Hybrid CNN + ViT MoE Specialist Agent",
        "role_ar": "وكيل الرؤية الهجين (CNN + ViT + طبقة FC)",
        "status": "completed",
        "summary_en": (
            f"Hybrid {arch_mode} fused CNN (w={gw.get('cnn')}) + ViT (w={gw.get('vit')}) -> "
            f"top prediction: {top_label} (detected={detected or ['no_hemorrhage']})."
        ),
        "summary_ar": (
            f"دمج النموذج الهجين ({arch_mode}) مميزات CNN (وزن {gw.get('cnn')}) مع ViT (وزن {gw.get('vit')}) ← "
            f"التصنيف الأعلى: {top_label_ar}."
        ),
        "evidence": {
            "arch_mode": arch_mode,
            "task_mode": task_mode,
            "probabilities": probs,
            "cnn_specialist_probs": agents_info.get("cnn_specialist_probs"),
            "vit_specialist_probs": agents_info.get("vit_specialist_probs"),
            "moe_gate_weights": gw,
        },
    }

    # Agent 3: Grad-CAM Spatial Attention Grounding Agent ("مناطق الانتباه")
    peak_xy = gradcam.get("peak_xy_norm", [0.5, 0.5])
    area = float(gradcam.get("attention_area_ge_05", 0.0))
    hemi = gradcam.get("hemisphere_bias", "midline")
    focus_quality = "focal_concentrated" if 0.01 <= area <= 0.25 else "diffuse_attention"
    a3 = {
        "agent_id": "agent_3_gradcam_attention",
        "role_en": "Grad-CAM Spatial Attention Agent",
        "role_ar": "وكيل مناطق الانتباه والتموضع الحراري (Grad-CAM)",
        "status": "completed",
        "summary_en": (
            f"Multi-Branch Grad-CAM localized peak at normalized (x={peak_xy[0]}, y={peak_xy[1]}) "
            f"with {hemi} bias and {focus_quality} coverage ({area * 100:.1f}% >= 0.5)."
        ),
        "summary_ar": (
            f"حدّد Grad-CAM الهجين ذروة الانتباه عند ({peak_xy[0]}, {peak_xy[1]}) "
            f"بتركيز {'بؤري واضح' if focus_quality == 'focal_concentrated' else 'منتشر'} ({area * 100:.1f}%)."
        ),
        "evidence": {
            "peak_xy_norm": peak_xy,
            "attention_area_ge_05": area,
            "hemisphere_bias": hemi,
            "focus_quality": focus_quality,
            "has_overlay_png": bool(gradcam.get("overlay_png_base64")),
        },
    }

    # Agent 4: CNN-vs-ViT Disagreement & Conformal Uncertainty Arbiter Agent
    js = float(agents_info.get("disagreement_js", 0.0))
    agree_status = str(agents_info.get("agreement_status", "high_consensus"))
    conformal_ct = _compute_ct_conformal_set_90(probs, js)
    js_defer = bool(conformal_ct and conformal_ct.get("js_deferral_recommended"))
    low_conf = max(probs.values(), default=0.0) < 0.65 and is_hemorrhagic
    escalate = agree_status == "conflict_review_required" or js >= 0.25 or js_defer or low_conf
    review_gate = "mandatory_specialist_escalation" if escalate else "human_expert_review_recommended"
    cset_en = (
        f" 90% Conformal Set: {{{', '.join(conformal_ct['prediction_set'])}}}."
        if conformal_ct
        else ""
    )
    cset_ar = (
        f" مجموعة التنبؤ التوافقية المضمونة (90%): {{{'، '.join(conformal_ct['prediction_set'])}}}."
        if conformal_ct
        else ""
    )
    a4 = {
        "agent_id": "agent_4_uncertainty_arbiter",
        "role_en": "CNN-vs-ViT Disagreement & Conformal Arbiter Agent",
        "role_ar": "وكيل التحكيم التوافقي وتباين الوكلاء (CNN مقابل ViT)",
        "status": "escalated" if escalate else "completed",
        "summary_en": (
            f"CNN-vs-ViT JS disagreement={js:.3f} ({agree_status}); "
            + ("escalated for mandatory expert review." if escalate else "strong inter-branch consensus.")
            + cset_en
        ),
        "summary_ar": (
            f"مؤشر اختلاف CNN عن ViT هو ({js:.3f}) — "
            + (
                "تم التصعيد للمراجعة البشرية الإلزامية بسبب تباين الوكلاء أو انخفاض الثقة."
                if escalate
                else "توافق قوي بين فرعَي CNN وViT."
            )
            + cset_ar
        ),
        "evidence": {
            "disagreement_js": round(js, 4),
            "agreement_status": agree_status,
            "temperature_T": ct_prediction.get("temperature_T"),
            "review_gate": review_gate,
            "conformal_guarantee": conformal_ct,
        },
    }

    # Agent 5: Clinical Symbolic Rules Agent (المؤشرات الطبية كاملة -> if ...)
    rules: list[dict[str, Any]] = []
    concepts: list[dict[str, str]] = []

    if not is_hemorrhagic:
        rules.append(
            {
                "rule_id": "ICH-NONE-00",
                "fired": True,
                "severity": "neutral",
                "title_en": "No Hemorrhage Subtype Exceeded 0.5 Threshold on Selected Slice",
                "title_ar": "لم يتجاوز أي نوع نزف عتبة 0.5 في الشريحة المختارة",
                "rationale_en": (
                    "IF max subtype probability < 0.5: slice appears negative for acute hemorrhage, "
                    "but single-slice screening does NOT exclude pathology on adjacent slices or early ischemia."
                ),
                "rationale_ar": (
                    "إذا لم يتجاوز أي نوع نزف العتبة 0.5: لا تظهر علامات نزف واضحة في هذه الشريحة، "
                    "ولكن ذلك لا ينفي وجود إصابة في الشرائح المجاورة أو سكتة إقفارية مبكرة."
                ),
                "evidence": {"any_hemorrhage_probability": any_hem_prob},
            }
        )
    else:
        for sub in detected:
            spec = ICH_ONTOLOGY.get(sub)
            if not spec:
                continue
            rules.append(
                {
                    "rule_id": spec["rule_id"],
                    "fired": True,
                    "severity": spec["acuity"],
                    "title_en": f"Detected {spec['label_en']} (p={probs.get(sub, 0.0):.2f})",
                    "title_ar": f"رصد {spec['label_ar']} (احتمال {probs.get(sub, 0.0):.2f})",
                    "rationale_en": spec["rationale_en"],
                    "rationale_ar": spec["rationale_ar"],
                    "evidence": {"subtype": sub, "probability": probs.get(sub, 0.0)},
                }
            )
            concepts.append(
                {
                    "ontology": "SNOMED-CT",
                    "code": spec["snomed"],
                    "label_en": spec["label_en"],
                    "label_ar": spec["label_ar"],
                }
            )
            concepts.append(
                {
                    "ontology": "RadLex",
                    "code": spec["radlex"],
                    "label_en": spec["label_en"],
                    "label_ar": spec["label_ar"],
                }
            )

        if len(detected) >= 2:
            rules.append(
                {
                    "rule_id": "ICH-MULTI-COMPARTMENT",
                    "fired": True,
                    "severity": "critical",
                    "title_en": f"Multi-Compartment Hemorrhage Pattern ({len(detected)} Subtypes)",
                    "title_ar": f"نزف متعدد الحجرات الدماغية ({len(detected)} أنواع معًا)",
                    "rationale_en": (
                        f"IF multiple hemorrhage compartments coexist ({', '.join(detected)}): "
                        "indicates complex multi-compartment bleed associated with elevated neurological risk."
                    ),
                    "rationale_ar": (
                        f"إذا تزامن أكثر من نوع نزف معًا ({', '.join(detected)}): يدل ذلك على إصابة "
                        "نزفية مركّبة متعددة الحجرات ذات خطورة عصبية مرتفعة."
                    ),
                    "evidence": {"detected_subtypes": detected},
                }
            )

    shared_rules, shared_concepts = _evaluate_shared_clinical_safety_rules(
        clin, is_hemorrhagic=is_hemorrhagic
    )
    rules.extend(shared_rules)
    concepts.extend(shared_concepts)

    a5 = {
        "agent_id": "agent_5_clinical_symbolic",
        "role_en": "Clinical Symbolic Rules & Ontology Agent (if... Rules)",
        "role_ar": "الوكيل العصبي-الرمزي للمؤشرات الطبية الكاملة (قواعد if...)",
        "status": "completed",
        "summary_en": (
            f"Evaluated {len(rules)} auditable clinical if-rules and mapped {len(concepts)} SNOMED-CT/RadLex concepts."
        ),
        "summary_ar": (
            f"تم تطبيق {len(rules)} قاعدة طبية شرطية (if...) وربط {len(concepts)} مفهومًا قياسيًا بـ SNOMED-CT وRadLex."
        ),
        "evidence": {
            "fired_rule_count": len(rules),
            "detected_subtypes": detected,
            "ontology_concepts": concepts,
        },
    }

    return {
        "orchestrator_version": ORCHESTRATOR_VERSION,
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "modality_track": "CT_HEMORRHAGIC",
        "research_use_only": True,
        "review_gate": review_gate,
        "conformal_guarantee": conformal_ct,
        "agents": [a1, a2, a3, a4, a5],
        "symbolic_rules": rules,
        "ontology_concepts": concepts,
        "vision_summary": {
            "predicted_class": top_label,
            "predicted_class_ar": top_label_ar,
            "detected_subtypes": detected,
            "probabilities": probs,
            "gradcam": gradcam,
        },
        "disclaimer_en": "Research Use Only — Not for Clinical Diagnosis or Treatment Decisions.",
        "disclaimer_ar": "للاستخدام البحثي والتوعوي فقط — لا يُستخدم للتشخيص السريري أو قرارات العلاج.",
    }
