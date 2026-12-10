"""Deterministic Neuro-Symbolic ontology reasoning & RRE-90 90-day recurrence risk stratification.

Scientific & clinical boundaries:
- Research Use Only — NOT for clinical diagnosis, prognosis, or treatment decisions.
- Symbolic rules operate transparently on verified geometric measurements (`Lesion DNA`).
- Ontology concepts map to standard SNOMED-CT / RadLex identifiers without asserting unregistered atlas anatomy.
- RRE-90 (adapted from Ay et al., Neurology 2010) provides population-level 90-day recurrence risk bands.
  Deterministic calendar date prediction of future stroke is scientifically impossible and explicitly rejected.
"""

from __future__ import annotations

from typing import Any

PIPELINE_VERSION = "neuro-symbolic-rre90-v1"


def interpret_lesion_evidence(
    measurement: dict[str, Any] | None,
    clinical: dict[str, Any] | None = None,
    *,
    is_demo: bool = False,
) -> dict[str, Any]:
    """Evaluate auditable symbolic rules, ontology concepts, and RRE-90 90-day recurrence risk."""
    clin = clinical or {}
    rules: list[dict[str, Any]] = []
    concepts: list[dict[str, str]] = [
        {
            "ontology": "SNOMED-CT",
            "code": "422504002",
            "label_en": "Ischemic stroke (research domain)",
            "label_ar": "السكتة الدماغية الإقفارية (نطاق البحث)",
        }
    ]

    volume_ml = (
        float(measurement["volume_ml"]) if measurement and measurement.get("volume_ml") is not None else 0.0
    )
    components = (
        int(measurement["components"]) if measurement and measurement.get("components") is not None else 0
    )
    voxel_count = (
        int(measurement["voxel_count"]) if measurement and measurement.get("voxel_count") is not None else 0
    )

    # 1. Volume burden symbolic rule
    if not measurement or voxel_count == 0:
        burden = "none"
        rules.append(
            {
                "rule_id": "NS-VOL-00",
                "fired": True,
                "severity": "neutral",
                "title_en": "No Segmented Lesion Volume",
                "title_ar": "لا يوجد حجم آفة مُعلّم",
                "rationale_en": "Active mask has 0 lesion voxels; empty mask does not rule out clinical pathology.",
                "rationale_ar": "القناع النشط يحتوي على 0 فوكسل؛ القناع الفارغ لا ينفي وجود إصابة سريريًا.",
                "evidence": {"volume_ml": 0.0, "voxel_count": 0},
            }
        )
    elif volume_ml < 5.0:
        burden = "small"
        rules.append(
            {
                "rule_id": "NS-VOL-01",
                "fired": True,
                "severity": "low",
                "title_en": "Small / Focal Infarct Burden (< 5 mL)",
                "title_ar": "عبء احتشاء صغير / بؤري (< 5 مل)",
                "rationale_en": f"Measured lesion volume is {volume_ml:.2f} mL (< 5 mL threshold).",
                "rationale_ar": f"حجم الآفة المقاس هو {volume_ml:.2f} مل (أقل من عتبة 5 مل).",
                "evidence": {"volume_ml": round(volume_ml, 3), "threshold_ml": 5.0},
            }
        )
        concepts.append(
            {
                "ontology": "RadLex",
                "code": "RID38780",
                "label_en": "Focal diffusion-restricted lesion",
                "label_ar": "آفة بؤرية محدودة الانتشار",
            }
        )
    elif volume_ml < 30.0:
        burden = "moderate"
        rules.append(
            {
                "rule_id": "NS-VOL-02",
                "fired": True,
                "severity": "moderate",
                "title_en": "Moderate Infarct Burden (5 – 30 mL)",
                "title_ar": "عبء احتشاء متوسط (5 – 30 مل)",
                "rationale_en": f"Measured lesion volume is {volume_ml:.2f} mL (between 5 and 30 mL).",
                "rationale_ar": f"حجم الآفة المقاس هو {volume_ml:.2f} مل (ضمن النطاق المتوسط 5 إلى 30 مل).",
                "evidence": {"volume_ml": round(volume_ml, 3), "range_ml": [5.0, 30.0]},
            }
        )
        concepts.append(
            {
                "ontology": "RadLex",
                "code": "RID38780",
                "label_en": "Acute/subacute ischemic infarct core",
                "label_ar": "قلب احتشاء إقفاري حاد/تحت حاد",
            }
        )
    elif volume_ml <= 70.0:
        burden = "large"
        rules.append(
            {
                "rule_id": "NS-VOL-03",
                "fired": True,
                "severity": "high",
                "title_en": "Large Infarct Burden (30 – 70 mL)",
                "title_ar": "عبء احتشاء كبير (30 – 70 مل)",
                "rationale_en": f"Measured lesion volume is {volume_ml:.2f} mL; large territorial involvement in research cohorts.",
                "rationale_ar": f"حجم الآفة المقاس هو {volume_ml:.2f} مل؛ يمثل إصابة حجمية كبيرة في المجموعات البحثية.",
                "evidence": {"volume_ml": round(volume_ml, 3), "range_ml": [30.0, 70.0]},
            }
        )
        concepts.append(
            {
                "ontology": "RadLex",
                "code": "RID49546",
                "label_en": "Large territorial ischemic infarct",
                "label_ar": "احتشاء إقفاري نطاقي كبير",
            }
        )
    else:
        burden = "extensive"
        rules.append(
            {
                "rule_id": "NS-VOL-04",
                "fired": True,
                "severity": "high",
                "title_en": "Extensive Infarct Burden (> 70 mL)",
                "title_ar": "عبء احتشاء واسع جدًا (> 70 مل)",
                "rationale_en": f"Measured volume ({volume_ml:.2f} mL) exceeds 70 mL, associated in literature with elevated edema watch.",
                "rationale_ar": f"الحجم المقاس ({volume_ml:.2f} مل) يتجاوز 70 مل، وهو مرتبط أدبيًا بارتفاع مراقبة الوذمة الدماغية.",
                "evidence": {"volume_ml": round(volume_ml, 3), "threshold_ml": 70.0},
            }
        )
        concepts.append(
            {
                "ontology": "RadLex",
                "code": "RID49546",
                "label_en": "Extensive ischemic infarct (>70 mL)",
                "label_ar": "احتشاء إقفاري واسع (>70 مل)",
            }
        )

    # 2. Focality / Multiplicity rule (key imaging biomarker for RRE-90 recurrence risk!)
    auto_multifocal = components >= 2
    if components == 1:
        rules.append(
            {
                "rule_id": "NS-FOC-01",
                "fired": True,
                "severity": "low",
                "title_en": "Unifocal Lesion Distribution (1 Connected Component)",
                "title_ar": "توزّع بؤري مفرد (مكوّن متصل واحد)",
                "rationale_en": "6-connected component analysis detected a single contiguous lesion region.",
                "rationale_ar": "تحليل الاتصال السداسي رصد منطقة آفة متصلة واحدة فقط.",
                "evidence": {"components": components},
            }
        )
        concepts.append(
            {
                "ontology": "RadLex",
                "code": "RID5799",
                "label_en": "Solitary / Unifocal distribution",
                "label_ar": "توزع منفرد / أحادي البؤرة",
            }
        )
    elif components >= 2:
        rules.append(
            {
                "rule_id": "NS-FOC-02",
                "fired": True,
                "severity": "high",
                "title_en": f"Multifocal / Scattered Pattern ({components} Components)",
                "title_ar": f"نمط متعدد البؤر ({components} مكوّنات منفصلة)",
                "rationale_en": (
                    "Multiple disconnected ischemic foci are an established imaging biomarker associated "
                    "with embolic etiology and elevated 90-day stroke recurrence risk (RRE-90 +1)."
                ),
                "rationale_ar": (
                    "تعدّد البؤر الإقفارية المنفصلة مؤشر تصويري معروف يرتبط بالمنشأ الصمّي "
                    "وارتفاع احتمالية تكرار السكتة خلال 90 يومًا (+1 في مقياس RRE-90)."
                ),
                "evidence": {"components": components},
            }
        )
        concepts.append(
            {
                "ontology": "RadLex",
                "code": "RID5800",
                "label_en": "Multifocal lesion distribution",
                "label_ar": "توزع آفات متعدد البؤر",
            }
        )

    # 3. Atlas registration transparency rule
    rules.append(
        {
            "rule_id": "NS-ATL-00",
            "fired": True,
            "severity": "neutral",
            "title_en": "Anatomical Atlas Co-Registration Status: Not Applied",
            "title_ar": "حالة المحاذاة مع الأطلس التشريحي: غير مطبّقة",
            "rationale_en": (
                "Vascular territory and cortical lobe labels are intentionally withheld until "
                "verified patient-to-MNI152 registration is executed."
            ),
            "rationale_ar": (
                "تم حجب أسماء الفصوص الدماغية والشرايين عمدًا حفاظًا على النزاهة العلمية "
                "لحين تنفيذ محاذاة مكانية موثّقة بين فحص المريض وأطلس MNI152."
            ),
            "evidence": {"atlas_registered": False},
        }
    )

    # 4. RRE-90 (90-Day Recurrence Risk Estimator — research adaptation of Ay et al., Neurology 2010)
    multiple_acute = bool(clin.get("multiple_acute_infarcts", auto_multifocal))
    recent_tia_or_stroke = bool(clin.get("recent_tia_or_stroke_1m", False))
    multiple_circulations = bool(clin.get("multiple_vascular_circulations", False))
    different_ages = bool(clin.get("infarcts_different_ages", False))
    isolated_cortical = bool(clin.get("isolated_cortical_infarct", False))
    etiology = str(clin.get("stroke_etiology", "undetermined")).lower()

    etiology_points = (
        2 if etiology == "large_artery_atherosclerosis" else 1 if etiology == "uncommon_high_risk" else 0
    )
    breakdown = [
        {
            "factor": "multiple_acute_infarcts",
            "label_en": "Multiple acute infarcts (auto-detected from Lesion DNA)",
            "label_ar": "تعدّد الاحتشاءات الحادة (مُستخرج تلقائيًا من Lesion DNA)",
            "active": multiple_acute,
            "points": 1 if multiple_acute else 0,
            "source": "imaging_lesion_dna" if "multiple_acute_infarcts" not in clin else "user_input",
        },
        {
            "factor": "recent_tia_or_stroke_1m",
            "label_en": "History of TIA or ischemic stroke within prior month",
            "label_ar": "سوابق نوبة إقفارية عابرة أو سكتة خلال الشهر السابق",
            "active": recent_tia_or_stroke,
            "points": 1 if recent_tia_or_stroke else 0,
            "source": "clinical_input",
        },
        {
            "factor": "stroke_etiology",
            "label_en": f"High-risk admission etiology ({etiology})",
            "label_ar": f"سبب السكتة عالي الخطورة ({etiology})",
            "active": etiology_points > 0,
            "points": etiology_points,
            "source": "clinical_input",
        },
        {
            "factor": "multiple_vascular_circulations",
            "label_en": "Simultaneous infarcts in multiple vascular territories",
            "label_ar": "احتشاءات متزامنة في أكثر من نطاق وعائي",
            "active": multiple_circulations,
            "points": 1 if multiple_circulations else 0,
            "source": "clinical_input",
        },
        {
            "factor": "infarcts_different_ages",
            "label_en": "Co-existing infarcts of different ages",
            "label_ar": "وجود احتشاءات بأعمار زمنية مختلفة معًا",
            "active": different_ages,
            "points": 1 if different_ages else 0,
            "source": "clinical_input",
        },
        {
            "factor": "isolated_cortical_infarct",
            "label_en": "Isolated cortical infarct involvement",
            "label_ar": "إصابة قشرية معزولة",
            "active": isolated_cortical,
            "points": 1 if isolated_cortical else 0,
            "source": "clinical_input",
        },
    ]

    score = min(7, sum(int(item["points"]) for item in breakdown))
    if score <= 1:
        risk_tier = "low"
        band_en = "Low empirical 90-day recurrence risk band (~1% – 3% cohort reference)"
        band_ar = "فئة خطورة منخفضة إحصائيًا خلال 90 يومًا (~1% – 3% مرجعيًا)"
    elif score <= 3:
        risk_tier = "moderate"
        band_en = "Moderate empirical 90-day recurrence risk band (~5% – 10% cohort reference)"
        band_ar = "فئة خطورة متوسطة إحصائيًا خلال 90 يومًا (~5% – 10% مرجعيًا)"
    else:
        risk_tier = "high"
        band_en = "High empirical 90-day recurrence risk band (~15% – 30%+ cohort reference)"
        band_ar = "فئة خطورة مرتفعة إحصائيًا خلال 90 يومًا (~15% – 30%+ مرجعيًا)"

    return {
        "pipeline_version": PIPELINE_VERSION,
        "is_demo_study": is_demo,
        "research_use_only": True,
        "exact_date_prediction_possible": False,
        "date_prediction_scientific_note_en": (
            "Recurrent stroke is a stochastic clinical event; no AI model can predict an exact future "
            "calendar date. RRE-90 provides a literature-grounded 90-day risk stratum for research use only."
        ),
        "date_prediction_scientific_note_ar": (
            "تكرار السكتة الدماغية حدث احتمالي لا يمكن لأي نموذج ذكاء اصطناعي تحديد تاريخ ميلادي حتمي له؛ "
            "يقدّم مقياس RRE-90 تقديرًا إحصائيًا لفئة الخطورة خلال 90 يومًا للأغراض البحثية فقط."
        ),
        "imaging_summary": {
            "volume_ml": round(volume_ml, 3),
            "components": components,
            "voxel_count": voxel_count,
            "burden_category": burden,
            "mask_sha256": measurement.get("mask_sha256") if measurement else None,
            "mask_source": measurement.get("source") if measurement else None,
        },
        "symbolic_rules": rules,
        "ontology_concepts": concepts,
        "rre90": {
            "reference": "Adapted from Ay et al., Neurology 2010 (Recurrence Risk Estimator at 90 Days)",
            "score": score,
            "max_score": 7,
            "risk_tier": risk_tier,
            "risk_band_en": band_en,
            "risk_band_ar": band_ar,
            "auto_multifocal_detected": auto_multifocal,
            "scoring_breakdown": breakdown,
        },
    }
