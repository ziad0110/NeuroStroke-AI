"""Patient-friendly companion logic: BE-FAST symptom check, safety-gated nutrition/exercise guidance,
and simplified Arabic/English summaries of verified study evidence.

Clinical safety boundaries:
- Educational & supportive companion ONLY — NOT clinical diagnosis, emergency dispatch, or personalized medical prescription.
- Nutrition and rehabilitation exercise guidance is strictly general (AHA/ASA & DASH principles) and MUST emit
  explicit safety alerts for dysphagia, warfarin/vitamin-K interaction, balance/fall risk, diabetes, and uncontrolled BP.
"""

from __future__ import annotations

from typing import Any


def evaluate_befast(symptoms: dict[str, Any]) -> dict[str, Any]:
    """Evaluate the 6-point BE-FAST acute stroke warning check (Balance, Eyes, Face, Arm, Speech, Time)."""
    checks = [
        ("balance_loss", "فقدان مفاجئ للتوازن أو دوخة شديدة", "Sudden loss of balance or severe dizziness"),
        (
            "eye_vision_change",
            "تغيّر مفاجئ في الرؤية بإحدى العينين أو كلتيهما",
            "Sudden vision loss or double vision",
        ),
        ("face_drooping", "تدلّي أو خدر في أحد جانبي الوجه", "Face drooping or numbness on one side"),
        (
            "arm_weakness",
            "ضعف أو تنميل في إحدى الذراعين أو الساقين",
            "Weakness or numbness in one arm or leg",
        ),
        (
            "speech_difficulty",
            "ثقل في اللسان أو صعوبة في الكلام أو الفهم",
            "Slurred speech or trouble understanding",
        ),
    ]
    triggered = []
    for key, label_ar, label_en in checks:
        if bool(symptoms.get(key, False)):
            triggered.append({"key": key, "label_ar": label_ar, "label_en": label_en})

    emergency = len(triggered) > 0
    onset = str(symptoms.get("onset_time_note", "")).strip()

    return {
        "emergency_alert": emergency,
        "triggered_count": len(triggered),
        "triggered_symptoms": triggered,
        "onset_time_note": onset or None,
        "urgency_level": "CALL_EMERGENCY_NOW" if emergency else "NO_ACUTE_BEFAST_SELECTED",
        "headline_ar": (
            "تنبيه طوارئ فوري: اتصل بالإسعاف أو توجّه للطوارئ الآن!"
            if emergency
            else "لم تُحدَّد علامات BE-FAST حادة الآن"
        ),
        "headline_en": (
            "EMERGENCY ALERT: Call emergency services or go to the ER immediately!"
            if emergency
            else "No acute BE-FAST warning signs selected"
        ),
        "action_ar": (
            "كل دقيقة مهمة جدًا في السكتة الدماغية. لا تقُد السيارة بنفسك ولا تنتظر تحسّن الأعراض، "
            "وسجّل الوقت الدقيق لآخر مرة كان فيها الشخص طبيعيًا لإبلاغ طبيب الطوارئ."
            if emergency
            else "هذا الفحص السريع لا ينفي كل الحالات الطبية؛ إذا شعرت بأي أعراض جديدة أو مقلقة راجع الطبيب فورًا."
        ),
        "action_en": (
            "Every minute counts in acute stroke. Do not drive yourself and do not wait for symptoms to pass. "
            "Note the exact time the person was last seen normal for the emergency team."
            if emergency
            else "This quick screen does not rule out all medical conditions. Seek medical care if you feel unwell."
        ),
        "research_and_education_disclaimer": True,
    }


def build_safe_wellness_guidance(profile: dict[str, Any]) -> dict[str, Any]:
    """Generate general AHA/ASA-aligned nutrition & gentle exercise guidance gated by explicit safety checks."""
    has_dysphagia = bool(profile.get("has_dysphagia", False))
    on_warfarin = bool(profile.get("takes_warfarin", False))
    has_balance_risk = bool(profile.get("has_balance_impairment", False))
    has_diabetes = bool(profile.get("has_diabetes", False))
    has_hypertension = bool(profile.get("has_hypertension", True))
    mobility = str(profile.get("mobility_level", "walking_with_care")).lower()

    safety_alerts: list[dict[str, str]] = []
    if has_dysphagia:
        safety_alerts.append(
            {
                "code": "SAFE-DYSPHAGIA",
                "severity": "critical",
                "title_ar": "تحذير أمان البلع (Dysphagia)",
                "title_en": "Swallowing Safety Warning (Dysphagia)",
                "detail_ar": (
                    "عند وجود صعوبة بلع أو كحة أثناء الأكل/الشرب، يمنع تعديل قوام الطعام أو السوائل دون "
                    "تقييم أخصائي البلع لتجنب الاختناق والالتهاب الرئوي."
                ),
                "detail_en": (
                    "If you have trouble swallowing or cough during meals, follow your speech/swallowing "
                    "therapist's texture recommendations strictly to prevent choking or aspiration."
                ),
            }
        )
    if on_warfarin:
        safety_alerts.append(
            {
                "code": "SAFE-WARFARIN",
                "severity": "critical",
                "title_ar": "تنبيه تداخل دواء الوارفارين مع فيتامين K",
                "title_en": "Warfarin & Vitamin-K Interaction Alert",
                "detail_ar": (
                    "لا تُكثر أو تقطع الورقيات الخضراء الداكنة (السبانخ، الجرجير، البروكلي) بشكل مفاجئ؛ "
                    "حافظ على كمية ثابتة يوميًا وراجع تحليل السيولة INR مع طبيبك."
                ),
                "detail_en": (
                    "Avoid sudden large increases or drops in vitamin-K-rich leafy greens (spinach, kale, broccoli); "
                    "keep intake consistent and monitor INR with your physician."
                ),
            }
        )
    if has_balance_risk or mobility == "seated_only":
        safety_alerts.append(
            {
                "code": "SAFE-FALL",
                "severity": "high",
                "title_ar": "تنبيه الوقاية من السقوط أثناء التمارين",
                "title_en": "Fall Prevention During Rehabilitation",
                "detail_ar": (
                    "ابدأ بتمارين الجلوس فقط مع وجود مرافق أو مسند ثابت، وتوقّف فورًا عند الشعور بدوخة أو ألم في الصدر."
                ),
                "detail_en": (
                    "Prefer seated exercises with a stable support or caregiver nearby. Stop immediately if dizzy or short of breath."
                ),
            }
        )
    if has_diabetes:
        safety_alerts.append(
            {
                "code": "SAFE-DIABETES",
                "severity": "moderate",
                "title_ar": "مراعاة السكري في الوجبات",
                "title_en": "Diabetes Meal Balance",
                "detail_ar": (
                    "وزّع الكربوهيدرات المعقدة باعتدال وتجنب العصائر المحلاة، وقِس السكر قبل التمارين إذا نصح طبيبك بذلك."
                ),
                "detail_en": (
                    "Favor low-glycemic whole foods, avoid sugary drinks, and follow your clinician's glucose monitoring plan."
                ),
            }
        )

    # General evidence-aligned nutrition ideas (DASH / Mediterranean principles)
    nutrition = [
        {
            "id": "meal-breakfast",
            "slot_ar": "فطور مقترح (متوازن قليل الملح)",
            "slot_en": "Suggested Balanced Breakfast (Low Sodium)",
            "idea_ar": (
                "شوفان مطبوخ قليل الملح مع شرائح تفاح مطهو أو مهروس + قليل من اللوز المطحون (أو زبادي قليل الدسم)."
                if has_dysphagia
                else "شوفان كامل بالحليب قليل الدسم مع قطع فاكهة طازجة وقبضة صغيرة من الجوز غير المملح."
            ),
            "idea_en": (
                "Soft cooked oatmeal with smooth stewed apple and low-fat yogurt (adjust texture per swallowing plan)."
                if has_dysphagia
                else "Whole oats with low-fat milk, fresh fruit, and a small handful of unsalted walnuts."
            ),
            "benefit_ar": "ألياف قابلة للذوبان تساعد على خفض الكوليسترول الضار واستقرار الطاقة.",
            "benefit_en": "Soluble fiber supports healthy cholesterol levels and steady energy.",
        },
        {
            "id": "meal-lunch",
            "slot_ar": "غداء مقترح (نمط البحر المتوسط / DASH)",
            "slot_en": "Suggested Lunch (Mediterranean / DASH Pattern)",
            "idea_ar": (
                "سمك مشوي طري (سلمون أو سردين) أو صدر دجاج مطهو جيدًا مع بطاطا حلوة مهروسة وخضار مطبوخة بدون ملح زائد + ملعقة زيت زيتون."
                if has_dysphagia
                else "سمك مشوي (غني بأوميغا-3) مع أرز بني أو برغل وخضار مطبوخة بزيت الزيتون والليمون بدل الملح."
            ),
            "idea_en": (
                "Tender baked fish or poultry with mashed sweet potato, soft steamed vegetables, and olive oil."
                if has_dysphagia
                else "Grilled omega-3-rich fish with brown rice/bulgur and olive-oil dressed vegetables."
            ),
            "benefit_ar": "يدعم صحة الأوعية الدموية ويقلل الصوديوم المسبب لارتفاع الضغط.",
            "benefit_en": "Supports vascular health and keeps sodium low for blood pressure control.",
        },
        {
            "id": "meal-dinner",
            "slot_ar": "عشاء خفيف وصحي",
            "slot_en": "Light Evening Meal",
            "idea_ar": "شوربة عدس أو خضار منزلية قليلة الملح مع خبز حبوب كاملة (وبكميات معتدلة من الورقيات إن كنت تتناول الوارفارين).",
            "idea_en": "Homemade low-sodium lentil or vegetable soup with whole-grain bread (keep leafy greens steady if on warfarin).",
            "benefit_ar": "بروتين نباتي خفيف سهل الهضم ولا يرفع ضغط الدم ليلًا.",
            "benefit_en": "Gentle plant protein that avoids heavy nocturnal sodium load.",
        },
    ]
    if has_hypertension:
        nutrition.append(
            {
                "id": "meal-sodium-rule",
                "slot_ar": "قاعدة ذهبية للضغط",
                "slot_en": "Blood Pressure Sodium Principle",
                "idea_ar": "تجنب المعلبات والمخللات والوجبات السريعة، واستبدل الملح بالليمون والكمون والزعتر.",
                "idea_en": "Avoid processed/canned salty foods and pickles; season with lemon, herbs, and spices.",
                "benefit_ar": "ضبط ضغط الدم هو أقوى عامل فردي للوقاية من تكرار السكتة الدماغية.",
                "benefit_en": "Blood pressure control is the single strongest modifiable factor for secondary stroke prevention.",
            }
        )

    # Gentle general rehabilitation/activity examples adapted to seated vs walking
    exercises = [
        {
            "id": "ex-breathing",
            "name_ar": "تمارين التنفس العميق البطيء (5 دقائق)",
            "name_en": "Slow Deep Breathing (5 minutes)",
            "level": "seated",
            "steps_ar": "اجلس بظهر مستقيم، خذ شهيقًا هادئًا من الأنف 4 ثوانٍ، ثم زفيرًا بطيئًا من الفم 6 ثوانٍ. كرّر 8 مرات.",
            "steps_en": "Sit upright, inhale calmly through the nose for 4 seconds, exhale slowly for 6 seconds. Repeat 8 times.",
            "safety_ar": "آمن أثناء الجلوس؛ يساعد على خفض التوتر وتحسين الأكسجة.",
            "safety_en": "Safe while seated; supports relaxation and steady breathing.",
        },
        {
            "id": "ex-hand-mobility",
            "name_ar": "فتح وإغلاق اليد وتمديد الأصابع بلطف (جلوس)",
            "name_en": "Gentle Hand Opening & Finger Extension (Seated)",
            "level": "seated",
            "steps_ar": "ضع ساعدك على وسادة مريحة، افتح أصابعك ببطء لمدة 5 ثوانٍ ثم أرخِها (يمكن مساعدة اليد المصابة باليد السليمة). 10 تكرارات.",
            "steps_en": "Rest forearm on a pillow, slowly open fingers for 5 seconds then relax (use unaffected hand to assist if needed). 10 reps.",
            "safety_ar": "بدون ألم أو شد عنيف — توقّف فورًا إذا ظهر ألم مفصلي.",
            "safety_en": "Keep movements gentle and pain-free; stop if joint pain occurs.",
        },
        {
            "id": "ex-ankle-pumps",
            "name_ar": "تحريك الكاحل أثناء الجلوس (تنشيط الدورة الدموية)",
            "name_en": "Seated Ankle Pumps (Circulation Support)",
            "level": "seated",
            "steps_ar": "وأنت جالس على كرسي ثابت، ارفع مقدمة القدم لأعلى ثم اخفضها ببطء 15 مرة لكل قدم.",
            "steps_en": "Seated on a sturdy chair, flex toes upward then point downward slowly, 15 repetitions per foot.",
            "safety_ar": "مفيد لتنشيط الدورة الدموية في الساقين دون خطر سقوط.",
            "safety_en": "Promotes lower-limb circulation with zero fall risk while seated.",
        },
    ]

    if mobility != "seated_only" and not has_balance_risk:
        exercises.append(
            {
                "id": "ex-guided-walk",
                "name_ar": "مشي خفيف ومنتظم في ممر مستوٍ (10 – 15 دقيقة)",
                "name_en": "Light Guided Walk on Flat Surface (10 – 15 min)",
                "level": "walking",
                "steps_ar": "امشِ بسرعة مريحة في مكان مستوٍ وإضاءة جيدة بحذاء ثابت، مع التوقف للراحة فور الشعور بالتعب.",
                "steps_en": "Walk at a comfortable pace on a flat, well-lit surface wearing supportive shoes; rest immediately if fatigued.",
                "safety_ar": "يُفضّل وجود مرافق في الأسابيع الأولى وموافقة طبيبك على مستوى النشاط.",
                "safety_en": "Walk with a companion during early recovery and confirm intensity with your physician.",
            }
        )

    return {
        "disclaimer_ar": (
            "إرشادات عامة للتوعية والوقاية فقط — ليست وصفة طبية ولا بديلاً عن طبيبك أو أخصائي العلاج الطبيعي والتغذية."
        ),
        "disclaimer_en": (
            "General educational wellness guidance only — NOT a medical prescription or substitute for your physician, "
            "physiotherapist, or dietitian."
        ),
        "safety_alerts": safety_alerts,
        "nutrition_plan": nutrition,
        "exercise_plan": exercises,
        "daily_habits": [
            {
                "id": "habit-meds",
                "ar": "تناول أدوية السيولة والضغط والكوليسترول في مواعيدها دون انقطاع",
                "en": "Take prescribed blood thinners, BP, and cholesterol medications on schedule",
            },
            {
                "id": "habit-bp",
                "ar": "قياس ضغط الدم وتسجيله في دفتر المتابعة اليومية",
                "en": "Measure and log daily blood pressure readings",
            },
            {
                "id": "habit-water",
                "ar": "شرب كمية كافية من الماء بانتظام (وفق تعليمات البلع والطبيب)",
                "en": "Stay well hydrated (following swallowing/fluid guidance from your doctor)",
            },
            {
                "id": "habit-smoke",
                "ar": "الامتناع التام عن التدخين ومراقبة أعراض BE-FAST",
                "en": "Avoid smoking completely and stay alert to BE-FAST warning signs",
            },
        ],
    }


def summarize_study_for_patient(
    study: dict[str, Any], measurement: dict[str, Any] | None, neuro_sym: dict[str, Any]
) -> dict[str, Any]:
    """Translate technical study & Lesion DNA metrics into clear, calm, patient-friendly Arabic & English."""
    vol = measurement["volume_ml"] if measurement else None
    comps = measurement["components"] if measurement else None
    burden = neuro_sym.get("imaging_summary", {}).get("burden_category", "none")

    burden_text_ar = {
        "none": "لا توجد منطقة مُعلّمة حاليًا في هذا الفحص.",
        "small": "تُظهر الصورة البحثية منطقة محدودة الحجم (< 5 مل).",
        "moderate": "تُظهر الصورة البحثية منطقة متوسطة الحجم (5 – 30 مل).",
        "large": "تُظهر الصورة البحثية منطقة كبيرة نسبيًا (30 – 70 مل) تتطلب متابعة لصيقة مع طبيبك.",
        "extensive": "تُظهر الصورة البحثية منطقة واسعة (> 70 مل) تستدعي متابعة طبية متخصصة ومستمرة.",
    }.get(burden, "فحص مسجّل للمراجعة الطبية.")

    burden_text_en = {
        "none": "No segmented region is currently recorded for this scan.",
        "small": "The research scan shows a small focal region (< 5 mL).",
        "moderate": "The research scan shows a moderate-sized region (5 – 30 mL).",
        "large": "The research scan shows a relatively large region (30 – 70 mL); follow up closely with your doctor.",
        "extensive": "The research scan shows an extensive region (> 70 mL); specialized clinical follow-up is essential.",
    }.get(burden, "Recorded scan awaiting clinical review.")

    return {
        "study_id": study["id"],
        "study_code": study["study_code"],
        "subject_code": study["subject_code"],
        "is_demo": study["is_demo"],
        "created_at": study["created_at"],
        "sequences": study["sequences"],
        "has_measurement": measurement is not None,
        "volume_ml": round(float(vol), 2) if vol is not None else None,
        "components": comps,
        "plain_summary_ar": burden_text_ar,
        "plain_summary_en": burden_text_en,
        "rre90": neuro_sym["rre90"],
        "date_prediction_scientific_note_ar": neuro_sym["date_prediction_scientific_note_ar"],
        "date_prediction_scientific_note_en": neuro_sym["date_prediction_scientific_note_en"],
        "notice_ar": (
            "هذا ملخص توضيحي مبسّط لمساعدتك على فهم فحصك ومناقشته مع طبيبك — لا يُستخدم للتشخيص الذاتي أو تعديل الأدوية."
        ),
        "notice_en": (
            "This simplified summary helps you discuss your scan with your doctor — never use it to self-diagnose or change medication."
        ),
    }
