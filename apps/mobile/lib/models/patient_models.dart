class BeFastSymptom {
  const BeFastSymptom({
    required this.key,
    required this.labelAr,
    required this.labelEn,
  });

  final String key;
  final String labelAr;
  final String labelEn;

  factory BeFastSymptom.fromJson(Map<String, dynamic> json) => BeFastSymptom(
        key: json['key'] as String? ?? '',
        labelAr: json['label_ar'] as String? ?? '',
        labelEn: json['label_en'] as String? ?? '',
      );
}

class BeFastResult {
  const BeFastResult({
    required this.emergencyAlert,
    required this.triggeredCount,
    required this.triggeredSymptoms,
    required this.onsetTimeNote,
    required this.headlineAr,
    required this.headlineEn,
    required this.actionAr,
    required this.actionEn,
  });

  final bool emergencyAlert;
  final int triggeredCount;
  final List<BeFastSymptom> triggeredSymptoms;
  final String? onsetTimeNote;
  final String headlineAr;
  final String headlineEn;
  final String actionAr;
  final String actionEn;

  factory BeFastResult.fromJson(Map<String, dynamic> json) => BeFastResult(
        emergencyAlert: json['emergency_alert'] as bool? ?? false,
        triggeredCount: (json['triggered_count'] as num?)?.toInt() ?? 0,
        triggeredSymptoms: (json['triggered_symptoms'] as List<dynamic>? ?? [])
            .map((e) => BeFastSymptom.fromJson(e as Map<String, dynamic>))
            .toList(),
        onsetTimeNote: json['onset_time_note'] as String?,
        headlineAr: json['headline_ar'] as String? ?? '',
        headlineEn: json['headline_en'] as String? ?? '',
        actionAr: json['action_ar'] as String? ?? '',
        actionEn: json['action_en'] as String? ?? '',
      );
}

class SafetyAlertItem {
  const SafetyAlertItem({
    required this.code,
    required this.severity,
    required this.titleAr,
    required this.titleEn,
    required this.detailAr,
    required this.detailEn,
  });

  final String code;
  final String severity;
  final String titleAr;
  final String titleEn;
  final String detailAr;
  final String detailEn;

  factory SafetyAlertItem.fromJson(Map<String, dynamic> json) => SafetyAlertItem(
        code: json['code'] as String? ?? '',
        severity: json['severity'] as String? ?? 'moderate',
        titleAr: json['title_ar'] as String? ?? '',
        titleEn: json['title_en'] as String? ?? '',
        detailAr: json['detail_ar'] as String? ?? '',
        detailEn: json['detail_en'] as String? ?? '',
      );
}

class MealSuggestion {
  const MealSuggestion({
    required this.id,
    required this.slotAr,
    required this.slotEn,
    required this.ideaAr,
    required this.ideaEn,
    required this.benefitAr,
    required this.benefitEn,
  });

  final String id;
  final String slotAr;
  final String slotEn;
  final String ideaAr;
  final String ideaEn;
  final String benefitAr;
  final String benefitEn;

  factory MealSuggestion.fromJson(Map<String, dynamic> json) => MealSuggestion(
        id: json['id'] as String? ?? '',
        slotAr: json['slot_ar'] as String? ?? '',
        slotEn: json['slot_en'] as String? ?? '',
        ideaAr: json['idea_ar'] as String? ?? '',
        ideaEn: json['idea_en'] as String? ?? '',
        benefitAr: json['benefit_ar'] as String? ?? '',
        benefitEn: json['benefit_en'] as String? ?? '',
      );
}

class ExerciseSuggestion {
  const ExerciseSuggestion({
    required this.id,
    required this.nameAr,
    required this.nameEn,
    required this.level,
    required this.stepsAr,
    required this.stepsEn,
    required this.safetyAr,
    required this.safetyEn,
  });

  final String id;
  final String nameAr;
  final String nameEn;
  final String level;
  final String stepsAr;
  final String stepsEn;
  final String safetyAr;
  final String safetyEn;

  factory ExerciseSuggestion.fromJson(Map<String, dynamic> json) =>
      ExerciseSuggestion(
        id: json['id'] as String? ?? '',
        nameAr: json['name_ar'] as String? ?? '',
        nameEn: json['name_en'] as String? ?? '',
        level: json['level'] as String? ?? 'seated',
        stepsAr: json['steps_ar'] as String? ?? '',
        stepsEn: json['steps_en'] as String? ?? '',
        safetyAr: json['safety_ar'] as String? ?? '',
        safetyEn: json['safety_en'] as String? ?? '',
      );
}

class WellnessGuidance {
  const WellnessGuidance({
    required this.disclaimerAr,
    required this.disclaimerEn,
    required this.safetyAlerts,
    required this.nutritionPlan,
    required this.exercisePlan,
  });

  final String disclaimerAr;
  final String disclaimerEn;
  final List<SafetyAlertItem> safetyAlerts;
  final List<MealSuggestion> nutritionPlan;
  final List<ExerciseSuggestion> exercisePlan;

  factory WellnessGuidance.fromJson(Map<String, dynamic> json) =>
      WellnessGuidance(
        disclaimerAr: json['disclaimer_ar'] as String? ?? '',
        disclaimerEn: json['disclaimer_en'] as String? ?? '',
        safetyAlerts: (json['safety_alerts'] as List<dynamic>? ?? [])
            .map((e) => SafetyAlertItem.fromJson(e as Map<String, dynamic>))
            .toList(),
        nutritionPlan: (json['nutrition_plan'] as List<dynamic>? ?? [])
            .map((e) => MealSuggestion.fromJson(e as Map<String, dynamic>))
            .toList(),
        exercisePlan: (json['exercise_plan'] as List<dynamic>? ?? [])
            .map((e) => ExerciseSuggestion.fromJson(e as Map<String, dynamic>))
            .toList(),
      );
}

class WellnessProfile {
  const WellnessProfile({
    this.hasDysphagia = false,
    this.takesWarfarin = false,
    this.hasBalanceImpairment = false,
    this.hasDiabetes = false,
    this.hasHypertension = true,
    this.mobilityLevel = 'walking_with_care',
  });

  final bool hasDysphagia;
  final bool takesWarfarin;
  final bool hasBalanceImpairment;
  final bool hasDiabetes;
  final bool hasHypertension;
  final String mobilityLevel;

  WellnessProfile copyWith({
    bool? hasDysphagia,
    bool? takesWarfarin,
    bool? hasBalanceImpairment,
    bool? hasDiabetes,
    bool? hasHypertension,
    String? mobilityLevel,
  }) =>
      WellnessProfile(
        hasDysphagia: hasDysphagia ?? this.hasDysphagia,
        takesWarfarin: takesWarfarin ?? this.takesWarfarin,
        hasBalanceImpairment: hasBalanceImpairment ?? this.hasBalanceImpairment,
        hasDiabetes: hasDiabetes ?? this.hasDiabetes,
        hasHypertension: hasHypertension ?? this.hasHypertension,
        mobilityLevel: mobilityLevel ?? this.mobilityLevel,
      );

  Map<String, dynamic> toJson() => {
        'has_dysphagia': hasDysphagia,
        'takes_warfarin': takesWarfarin,
        'has_balance_impairment': hasBalanceImpairment,
        'has_diabetes': hasDiabetes,
        'has_hypertension': hasHypertension,
        'mobility_level': mobilityLevel,
      };
}

class PatientStudySummary {
  const PatientStudySummary({
    required this.studyId,
    required this.studyCode,
    required this.subjectCode,
    required this.isDemo,
    required this.sequences,
    required this.volumeMl,
    required this.components,
    required this.plainSummaryAr,
    required this.plainSummaryEn,
    required this.rreScore,
    required this.rreMax,
    required this.rreBand,
    required this.rreBandAr,
    required this.dateNoteAr,
    required this.dateNoteEn,
  });

  final String studyId;
  final String studyCode;
  final String subjectCode;
  final bool isDemo;
  final List<String> sequences;
  final double? volumeMl;
  final int? components;
  final String plainSummaryAr;
  final String plainSummaryEn;
  final int rreScore;
  final int rreMax;
  final String rreBand;
  final String rreBandAr;
  final String dateNoteAr;
  final String dateNoteEn;

  factory PatientStudySummary.fromJson(Map<String, dynamic> json) {
    final rre = json['rre90'] as Map<String, dynamic>? ?? {};
    return PatientStudySummary(
      studyId: json['study_id'] as String? ?? '',
      studyCode: json['study_code'] as String? ?? '',
      subjectCode: json['subject_code'] as String? ?? '',
      isDemo: json['is_demo'] as bool? ?? false,
      sequences: (json['sequences'] as List<dynamic>? ?? [])
          .map((e) => e.toString())
          .toList(),
      volumeMl: (json['volume_ml'] as num?)?.toDouble(),
      components: (json['components'] as num?)?.toInt(),
      plainSummaryAr: json['plain_summary_ar'] as String? ?? '',
      plainSummaryEn: json['plain_summary_en'] as String? ?? '',
      rreScore: (rre['score'] as num?)?.toInt() ?? 0,
      rreMax: (rre['max_score'] as num?)?.toInt() ?? 7,
      rreBand: rre['risk_band'] as String? ?? 'low',
      rreBandAr: rre['risk_band_ar'] as String? ?? 'منخفض',
      dateNoteAr: json['date_prediction_scientific_note_ar'] as String? ?? '',
      dateNoteEn: json['date_prediction_scientific_note_en'] as String? ?? '',
    );
  }
}

class PatientReportItem {
  const PatientReportItem({
    required this.id,
    required this.language,
    required this.downloadPath,
  });

  final String id;
  final String language;
  final String downloadPath;

  factory PatientReportItem.fromJson(Map<String, dynamic> json) =>
      PatientReportItem(
        id: json['id'] as String? ?? '',
        language: json['language'] as String? ?? 'ar',
        downloadPath: json['download_path'] as String? ?? '',
      );
}

class PatientOverviewData {
  const PatientOverviewData({
    required this.userDisplayName,
    required this.studies,
    required this.reports,
    required this.fromLiveServer,
  });

  final String userDisplayName;
  final List<PatientStudySummary> studies;
  final List<PatientReportItem> reports;
  final bool fromLiveServer;
}

class BpReading {
  const BpReading({
    required this.timeLabel,
    required this.systolic,
    required this.diastolic,
  });

  final String timeLabel;
  final int systolic;
  final int diastolic;

  String get severity {
    if (systolic >= 180 || diastolic >= 120) return 'critical';
    if (systolic >= 140 || diastolic >= 90) return 'high';
    if (systolic >= 130 || diastolic >= 80) return 'elevated';
    return 'good';
  }
}
