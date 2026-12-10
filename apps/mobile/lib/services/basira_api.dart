import 'dart:convert';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import '../models/patient_models.dart';

/// Connects to the NeuroStroke FastAPI backend with an automatic local safety
/// fallback so BE-FAST checks and safety-gated guidance never fail offline.
class BasiraApiClient {
  BasiraApiClient({http.Client? client, String? baseUrl})
      : _client = client ?? http.Client(),
        baseUrl = baseUrl ?? defaultBaseUrl();

  final http.Client _client;
  String baseUrl;
  String? _sessionToken;

  static String defaultBaseUrl() {
    if (kIsWeb) return 'http://127.0.0.1:8000';
    if (defaultTargetPlatform == TargetPlatform.android) {
      return 'http://10.0.2.2:8000';
    }
    return 'http://127.0.0.1:8000';
  }

  Map<String, String> _headers() => {
        'Content-Type': 'application/json',
        if (_sessionToken != null) 'Authorization': 'Bearer $_sessionToken',
      };

  void _captureSessionCookie(http.Response response) {
    final rawCookie = response.headers['set-cookie'];
    if (rawCookie == null) return;
    final match = RegExp(r'ns_session=([^;]+)').firstMatch(rawCookie);
    if (match != null) {
      _sessionToken = match.group(1);
    }
  }

  Future<bool> signInDemo() async {
    try {
      final res = await _client
          .post(Uri.parse('$baseUrl/api/v1/auth/demo'), headers: _headers())
          .timeout(const Duration(seconds: 4));
      if (res.statusCode == 200) {
        _captureSessionCookie(res);
        return true;
      }
      return false;
    } catch (_) {
      return false;
    }
  }

  Future<bool> signIn(String email, String password) async {
    try {
      final res = await _client
          .post(
            Uri.parse('$baseUrl/api/v1/auth/login'),
            headers: _headers(),
            body: jsonEncode({'email': email.trim(), 'password': password}),
          )
          .timeout(const Duration(seconds: 4));
      if (res.statusCode == 200) {
        _captureSessionCookie(res);
        return true;
      }
      return false;
    } catch (_) {
      return false;
    }
  }

  Future<BeFastResult> evaluateBeFast({
    required bool balanceLoss,
    required bool eyeVisionChange,
    required bool faceDrooping,
    required bool armWeakness,
    required bool speechDifficulty,
    required String onsetTimeNote,
    bool preferOffline = false,
  }) async {
    if (!preferOffline) {
      try {
        final res = await _client
            .post(
              Uri.parse('$baseUrl/api/v1/patient/befast'),
              headers: _headers(),
              body: jsonEncode({
                'balance_loss': balanceLoss,
                'eye_vision_change': eyeVisionChange,
                'face_drooping': faceDrooping,
                'arm_weakness': armWeakness,
                'speech_difficulty': speechDifficulty,
                'onset_time_note': onsetTimeNote,
              }),
            )
            .timeout(const Duration(seconds: 3));
        if (res.statusCode == 200) {
          return BeFastResult.fromJson(
            jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>,
          );
        }
      } catch (_) {
        // Fall through to deterministic local emergency evaluator.
      }
    }
    return evaluateBeFastLocally(
      balanceLoss: balanceLoss,
      eyeVisionChange: eyeVisionChange,
      faceDrooping: faceDrooping,
      armWeakness: armWeakness,
      speechDifficulty: speechDifficulty,
      onsetTimeNote: onsetTimeNote,
    );
  }

  Future<WellnessGuidance> fetchGuidance(
    WellnessProfile profile, {
    bool preferOffline = false,
  }) async {
    if (!preferOffline) {
      try {
        final res = await _client
            .post(
              Uri.parse('$baseUrl/api/v1/patient/guidance'),
              headers: _headers(),
              body: jsonEncode(profile.toJson()),
            )
            .timeout(const Duration(seconds: 3));
        if (res.statusCode == 200) {
          return WellnessGuidance.fromJson(
            jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>,
          );
        }
      } catch (_) {
        // Fall through to deterministic local safety-gated guidance.
      }
    }
    return buildGuidanceLocally(profile);
  }

  Future<PatientOverviewData> fetchOverview({bool allowDemoLogin = true}) async {
    try {
      if (_sessionToken == null && allowDemoLogin) {
        await signInDemo();
      }
      final res = await _client
          .get(Uri.parse('$baseUrl/api/v1/patient/overview'), headers: _headers())
          .timeout(const Duration(seconds: 4));
      if (res.statusCode == 200) {
        final body =
            jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>;
        return PatientOverviewData(
          userDisplayName: body['user_display_name'] as String? ?? 'Patient',
          studies: (body['studies'] as List<dynamic>? ?? [])
              .map(
                (e) =>
                    PatientStudySummary.fromJson(e as Map<String, dynamic>),
              )
              .toList(),
          reports: (body['reports'] as List<dynamic>? ?? [])
              .map((e) => PatientReportItem.fromJson(e as Map<String, dynamic>))
              .toList(),
          fromLiveServer: true,
        );
      }
    } catch (_) {
      // Return offline sample card so the mobile app stays informative offline.
    }
    return offlineSampleOverview();
  }

  static BeFastResult evaluateBeFastLocally({
    required bool balanceLoss,
    required bool eyeVisionChange,
    required bool faceDrooping,
    required bool armWeakness,
    required bool speechDifficulty,
    required String onsetTimeNote,
  }) {
    final triggered = <BeFastSymptom>[
      if (balanceLoss)
        const BeFastSymptom(
          key: 'balance_loss',
          labelAr: 'فقدان مفاجئ للتوازن أو دوخة شديدة',
          labelEn: 'Sudden loss of balance or severe dizziness',
        ),
      if (eyeVisionChange)
        const BeFastSymptom(
          key: 'eye_vision_change',
          labelAr: 'تغيّر مفاجئ في الرؤية بإحدى العينين أو كلتيهما',
          labelEn: 'Sudden vision loss or double vision',
        ),
      if (faceDrooping)
        const BeFastSymptom(
          key: 'face_drooping',
          labelAr: 'تدلّي أو خدر في أحد جانبي الوجه',
          labelEn: 'Face drooping or numbness on one side',
        ),
      if (armWeakness)
        const BeFastSymptom(
          key: 'arm_weakness',
          labelAr: 'ضعف أو تنميل في إحدى الذراعين أو الساقين',
          labelEn: 'Weakness or numbness in one arm or leg',
        ),
      if (speechDifficulty)
        const BeFastSymptom(
          key: 'speech_difficulty',
          labelAr: 'ثقل في اللسان أو صعوبة في الكلام أو الفهم',
          labelEn: 'Slurred speech or trouble understanding',
        ),
    ];
    final emergency = triggered.isNotEmpty;
    final cleanOnset = onsetTimeNote.trim();
    return BeFastResult(
      emergencyAlert: emergency,
      triggeredCount: triggered.length,
      triggeredSymptoms: triggered,
      onsetTimeNote: cleanOnset.isEmpty ? null : cleanOnset,
      headlineAr: emergency
          ? 'تنبيه طوارئ فوري: اتصل بالإسعاف أو توجّه للطوارئ الآن!'
          : 'لم تُحدَّد علامات BE-FAST حادة الآن',
      headlineEn: emergency
          ? 'EMERGENCY ALERT: Call emergency services or go to the ER immediately!'
          : 'No acute BE-FAST warning signs selected',
      actionAr: emergency
          ? 'كل دقيقة مهمة جدًا في السكتة الدماغية. لا تقُد السيارة بنفسك ولا تنتظر تحسّن الأعراض، وسجّل الوقت الدقيق لآخر مرة كان فيها الشخص طبيعيًا لإبلاغ الطوارئ.'
          : 'هذا الفحص السريع لا ينفي كل الحالات الطبية؛ إذا شعرت بأي أعراض جديدة أو مقلقة راجع الطبيب فورًا.',
      actionEn: emergency
          ? 'Every minute counts in acute stroke. Do not drive yourself and do not wait for symptoms to pass. Note the exact last-known-normal time for the ER team.'
          : 'This quick screen does not rule out all medical conditions. Seek medical care if you feel unwell.',
    );
  }

  static WellnessGuidance buildGuidanceLocally(WellnessProfile p) {
    final alerts = <SafetyAlertItem>[];
    if (p.hasDysphagia) {
      alerts.add(
        const SafetyAlertItem(
          code: 'SAFE-DYSPHAGIA',
          severity: 'critical',
          titleAr: 'تحذير أمان البلع (Dysphagia)',
          titleEn: 'Swallowing Safety Warning (Dysphagia)',
          detailAr:
              'عند وجود صعوبة بلع أو كحة أثناء الأكل/الشرب، يمنع تعديل قوام الطعام أو السوائل دون تقييم أخصائي البلع لتجنب الاختناق.',
          detailEn:
              'If you have trouble swallowing or cough during meals, follow your swallowing therapist’s texture plan strictly to avoid choking or aspiration.',
        ),
      );
    }
    if (p.takesWarfarin) {
      alerts.add(
        const SafetyAlertItem(
          code: 'SAFE-WARFARIN',
          severity: 'critical',
          titleAr: 'تنبيه تداخل دواء الوارفارين مع فيتامين K',
          titleEn: 'Warfarin & Vitamin-K Interaction Alert',
          detailAr:
              'لا تُكثر أو تقطع الورقيات الخضراء الداكنة (السبانخ، الجرجير، البروكلي) بشكل مفاجئ؛ حافظ على كمية ثابتة يوميًا وراجع تحليل السيولة INR مع طبيبك.',
          detailEn:
              'Avoid sudden increases or drops in vitamin-K-rich leafy greens (spinach, kale, broccoli); keep intake consistent and monitor INR with your doctor.',
        ),
      );
    }
    if (p.hasBalanceImpairment || p.mobilityLevel == 'seated_only') {
      alerts.add(
        const SafetyAlertItem(
          code: 'SAFE-FALL',
          severity: 'high',
          titleAr: 'تنبيه الوقاية من السقوط أثناء التمارين',
          titleEn: 'Fall Prevention During Rehabilitation',
          detailAr:
              'ابدأ بتمارين الجلوس فقط مع وجود مرافق أو مسند ثابت، وتوقّف فورًا عند الشعور بدوخة أو ألم في الصدر.',
          detailEn:
              'Prefer seated exercises with stable support or a caregiver nearby. Stop immediately if dizzy or short of breath.',
        ),
      );
    }
    if (p.hasDiabetes) {
      alerts.add(
        const SafetyAlertItem(
          code: 'SAFE-DIABETES',
          severity: 'moderate',
          titleAr: 'مراعاة السكري في الوجبات',
          titleEn: 'Diabetes Meal Balance',
          detailAr:
              'وزّع الكربوهيدرات المعقدة باعتدال وتجنب العصائر المحلاة، وقِس السكر قبل التمارين إذا نصح طبيبك بذلك.',
          detailEn:
              'Favor low-glycemic whole foods, avoid sugary drinks, and follow your clinician’s glucose plan.',
        ),
      );
    }

    final meals = <MealSuggestion>[
      MealSuggestion(
        id: 'meal-breakfast',
        slotAr: 'فطور مقترح (متوازن قليل الملح)',
        slotEn: 'Balanced Low-Sodium Breakfast',
        ideaAr: p.hasDysphagia
            ? 'شوفان مطبوخ قليل الملح مع تفاح مطهو/مهروس وزبادي قليل الدسم (حسب قوام البلع الموصى به).'
            : 'شوفان كامل بالحليب قليل الدسم مع قطع فاكهة طازجة وقبضة صغيرة من الجوز غير المملح.',
        ideaEn: p.hasDysphagia
            ? 'Soft cooked oatmeal with smooth stewed apple and low-fat yogurt (per swallowing plan).'
            : 'Whole oats with low-fat milk, fresh fruit, and unsalted walnuts.',
        benefitAr: 'ألياف تساعد على خفض الكوليسترول الضار واستقرار الطاقة.',
        benefitEn: 'Soluble fiber supports healthy cholesterol and steady energy.',
      ),
      MealSuggestion(
        id: 'meal-lunch',
        slotAr: 'غداء مقترح (نمط DASH / البحر المتوسط)',
        slotEn: 'Mediterranean / DASH Lunch',
        ideaAr: p.hasDysphagia
            ? 'سمك مشوي طري أو دجاج مطهو جيدًا مع بطاطا حلوة مهروسة وخضار مطبوخة بدون ملح زائد + زيت زيتون.'
            : 'سمك مشوي (غني بأوميغا-3) مع أرز بني أو برغل وخضار بزيت الزيتون والليمون بدل الملح.',
        ideaEn: p.hasDysphagia
            ? 'Tender baked fish/poultry with mashed sweet potato and soft vegetables with olive oil.'
            : 'Grilled omega-3 fish with brown rice/bulgur and olive-oil dressed vegetables.',
        benefitAr: 'يدعم الأوعية الدموية ويقلل الصوديوم المسبب لارتفاع الضغط.',
        benefitEn: 'Supports vascular health while keeping sodium low.',
      ),
      const MealSuggestion(
        id: 'meal-dinner',
        slotAr: 'عشاء خفيف وصحي',
        slotEn: 'Light Evening Meal',
        ideaAr:
            'شوربة عدس أو خضار منزلية قليلة الملح مع خبز حبوب كاملة (بكمية ثابتة من الورقيات لمرضى الوارفارين).',
        ideaEn:
            'Homemade low-sodium lentil or vegetable soup with whole-grain bread.',
        benefitAr: 'بروتين نباتي خفيف لا يرفع ضغط الدم ليلًا.',
        benefitEn: 'Gentle plant protein that keeps evening sodium low.',
      ),
      if (p.hasHypertension)
        const MealSuggestion(
          id: 'meal-sodium',
          slotAr: 'قاعدة ذهبية لضغط الدم',
          slotEn: 'Blood Pressure Sodium Rule',
          ideaAr:
              'تجنب المعلبات والمخللات والوجبات السريعة، واستبدل الملح بالليمون والكمون والزعتر.',
          ideaEn:
              'Avoid canned/salty processed foods and pickles; season with lemon and herbs.',
          benefitAr: 'ضبط الضغط هو أقوى عامل فردي للوقاية من تكرار السكتة.',
          benefitEn:
              'BP control is the single strongest modifiable factor to prevent recurrent stroke.',
        ),
    ];

    final exercises = <ExerciseSuggestion>[
      const ExerciseSuggestion(
        id: 'ex-breathing',
        nameAr: 'تمارين التنفس العميق البطيء (5 دقائق)',
        nameEn: 'Slow Deep Breathing (5 minutes)',
        level: 'seated',
        stepsAr:
            'اجلس بظهر مستقيم، شهيق هادئ من الأنف 4 ثوانٍ ثم زفير بطيء من الفم 6 ثوانٍ. كرّر 8 مرات.',
        stepsEn:
            'Sit upright, inhale calmly for 4 seconds, exhale slowly for 6 seconds. Repeat 8 times.',
        safetyAr: 'آمن أثناء الجلوس؛ يساعد على خفض التوتر وتحسين الأكسجة.',
        safetyEn: 'Safe while seated; supports relaxation and steady breathing.',
      ),
      const ExerciseSuggestion(
        id: 'ex-hand',
        nameAr: 'فتح وإغلاق اليد وتمديد الأصابع بلطف (جلوس)',
        nameEn: 'Gentle Hand Opening & Finger Extension (Seated)',
        level: 'seated',
        stepsAr:
            'ضع ساعدك على وسادة، افتح أصابعك ببطء 5 ثوانٍ ثم أرخِها (يمكن مساعدة اليد المصابة بالسليمة). 10 مرات.',
        stepsEn:
            'Rest forearm on a pillow, open fingers gently for 5 seconds then relax (assist with unaffected hand if needed). 10 reps.',
        safetyAr: 'بدون ألم أو شد عنيف — توقّف فورًا إذا ظهر ألم مفصلي.',
        safetyEn: 'Keep movements gentle and pain-free; stop if joint pain occurs.',
      ),
      const ExerciseSuggestion(
        id: 'ex-ankle',
        nameAr: 'تحريك الكاحل أثناء الجلوس (تنشيط الدورة الدموية)',
        nameEn: 'Seated Ankle Pumps (Circulation Support)',
        level: 'seated',
        stepsAr:
            'على كرسي ثابت، ارفع مقدمة القدم لأعلى ثم اخفضها ببطء 15 مرة لكل قدم.',
        stepsEn:
            'On a sturdy chair, flex toes upward then downward slowly, 15 times per foot.',
        safetyAr: 'ينشّط الدورة الدموية في الساقين دون خطر سقوط.',
        safetyEn: 'Supports lower-limb circulation with zero fall risk.',
      ),
      if (p.mobilityLevel != 'seated_only' && !p.hasBalanceImpairment)
        const ExerciseSuggestion(
          id: 'ex-walk',
          nameAr: 'مشي خفيف ومنتظم في ممر مستوٍ (10 – 15 دقيقة)',
          nameEn: 'Light Guided Walk on Flat Surface (10 – 15 min)',
          level: 'walking',
          stepsAr:
              'امشِ بسرعة مريحة في مكان مستوٍ وإضاءة جيدة بحذاء ثابت، وتوقف للراحة فور التعب.',
          stepsEn:
              'Walk at a comfortable pace on a flat, well-lit surface with supportive shoes; rest when tired.',
          safetyAr: 'يُفضّل وجود مرافق في الأسابيع الأولى وموافقة طبيبك.',
          safetyEn:
              'Walk with a companion during early recovery and confirm intensity with your doctor.',
        ),
    ];

    return WellnessGuidance(
      disclaimerAr:
          'إرشادات عامة للتوعية والوقاية فقط — ليست وصفة طبية ولا بديلاً عن طبيبك أو أخصائي العلاج الطبيعي والتغذية.',
      disclaimerEn:
          'General educational wellness guidance only — NOT a medical prescription or substitute for your physician, physiotherapist, or dietitian.',
      safetyAlerts: alerts,
      nutritionPlan: meals,
      exercisePlan: exercises,
    );
  }

  static PatientOverviewData offlineSampleOverview() => const PatientOverviewData(
        userDisplayName: 'وضع العرض غير المتصل (Offline Preview)',
        fromLiveServer: false,
        studies: [
          PatientStudySummary(
            studyId: 'offline-preview',
            studyCode: 'ISLES22-PREVIEW',
            subjectCode: 'DEMO-PATIENT',
            isDemo: true,
            sequences: ['DWI', 'ADC'],
            volumeMl: 8.4,
            components: 1,
            plainSummaryAr:
                'نموذج معاينة محلي (شغّل خادم NeuroStroke واضغط «مزامنة» لعرض فحوصاتك الحقيقية). تُظهر الصورة البحثية منطقة متوسطة الحجم للمتابعة مع الطبيب.',
            plainSummaryEn:
                'Local preview card (start the NeuroStroke server and tap Sync to load your live scans). Research scan shows a moderate region for doctor follow-up.',
            rreScore: 2,
            rreMax: 7,
            rreBand: 'moderate',
            rreBandAr: 'متوسط',
            dateNoteAr:
                'علميًا لا يمكن لأي نموذج تحديد تاريخ تقويمي دقيق لسكتة مستقبلية؛ مؤشر RRE-90 يوضّح مستوى خطر الوقاية خلال 90 يومًا لتوجيه المتابعة الطبية.',
            dateNoteEn:
                'Scientifically, no model can predict an exact calendar date of a future stroke; RRE-90 expresses 90-day preventive risk strata to guide follow-up.',
          ),
        ],
        reports: [],
      );
}
