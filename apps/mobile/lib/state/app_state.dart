import 'package:flutter/material.dart';

import '../models/patient_models.dart';
import '../services/basira_api.dart';

class MedItem {
  const MedItem({required this.id, required this.ar, required this.en});

  final String id;
  final String ar;
  final String en;
}

const List<MedItem> kDefaultMeds = [
  MedItem(
    id: 'med-thinner',
    ar: 'دواء السيولة / الأسبرين (صباحًا)',
    en: 'Blood thinner / Aspirin (Morning)',
  ),
  MedItem(
    id: 'med-bp',
    ar: 'دواء ضغط الدم',
    en: 'Blood pressure medication',
  ),
  MedItem(
    id: 'med-statin',
    ar: 'دواء الكوليسترول (الستاتين)',
    en: 'Cholesterol medication (Statin)',
  ),
  MedItem(
    id: 'med-evening',
    ar: 'الجرعة المسائية الموصوفة',
    en: 'Evening prescribed dose',
  ),
];

class BasiraAppState extends ChangeNotifier {
  BasiraAppState({BasiraApiClient? api, this.preferOffline = false})
      : api = api ?? BasiraApiClient() {
    guidance = BasiraApiClient.buildGuidanceLocally(profile);
    befastResult = BasiraApiClient.evaluateBeFastLocally(
      balanceLoss: false,
      eyeVisionChange: false,
      faceDrooping: false,
      armWeakness: false,
      speechDifficulty: false,
      onsetTimeNote: '',
    );
  }

  final BasiraApiClient api;
  final bool preferOffline;

  bool isArabic = true;
  bool isDark = false;
  bool caregiverMode = false;
  int currentTab = 0;

  // BE-FAST state
  bool balanceLoss = false;
  bool eyeVisionChange = false;
  bool faceDrooping = false;
  bool armWeakness = false;
  bool speechDifficulty = false;
  String onsetTimeNote = '';
  late BeFastResult befastResult;

  // Daily care state
  final Map<String, bool> medsTaken = {};
  final List<BpReading> bpLogs = [];

  // Wellness state
  WellnessProfile profile = const WellnessProfile();
  late WellnessGuidance guidance;

  // Scans overview state
  PatientOverviewData? overview;
  bool loadingOverview = false;

  int get medsDoneCount =>
      kDefaultMeds.where((m) => medsTaken[m.id] == true).length;

  void setTab(int index) {
    currentTab = index;
    notifyListeners();
  }

  void toggleLanguage() {
    isArabic = !isArabic;
    notifyListeners();
  }

  void toggleTheme() {
    isDark = !isDark;
    notifyListeners();
  }

  void toggleCaregiverMode() {
    caregiverMode = !caregiverMode;
    notifyListeners();
  }

  void updateServerUrl(String url) {
    final trimmed = url.trim().replaceAll(RegExp(r'/+$'), '');
    if (trimmed.isNotEmpty) {
      api.baseUrl = trimmed;
      notifyListeners();
    }
  }

  Future<void> updateBeFast({
    bool? balance,
    bool? eyes,
    bool? face,
    bool? arm,
    bool? speech,
    String? onset,
  }) async {
    balanceLoss = balance ?? balanceLoss;
    eyeVisionChange = eyes ?? eyeVisionChange;
    faceDrooping = face ?? faceDrooping;
    armWeakness = arm ?? armWeakness;
    speechDifficulty = speech ?? speechDifficulty;
    onsetTimeNote = onset ?? onsetTimeNote;

    // Immediate deterministic evaluation so emergency alert has 0ms lag!
    befastResult = BasiraApiClient.evaluateBeFastLocally(
      balanceLoss: balanceLoss,
      eyeVisionChange: eyeVisionChange,
      faceDrooping: faceDrooping,
      armWeakness: armWeakness,
      speechDifficulty: speechDifficulty,
      onsetTimeNote: onsetTimeNote,
    );
    notifyListeners();

    if (!preferOffline) {
      befastResult = await api.evaluateBeFast(
        balanceLoss: balanceLoss,
        eyeVisionChange: eyeVisionChange,
        faceDrooping: faceDrooping,
        armWeakness: armWeakness,
        speechDifficulty: speechDifficulty,
        onsetTimeNote: onsetTimeNote,
      );
      notifyListeners();
    }
  }

  void toggleMed(String id, bool value) {
    medsTaken[id] = value;
    notifyListeners();
  }

  void addBpReading(int systolic, int diastolic) {
    final now = TimeOfDay.now();
    final hh = now.hour.toString().padLeft(2, '0');
    final mm = now.minute.toString().padLeft(2, '0');
    bpLogs.insert(
      0,
      BpReading(timeLabel: '$hh:$mm', systolic: systolic, diastolic: diastolic),
    );
    if (bpLogs.length > 15) {
      bpLogs.removeLast();
    }
    notifyListeners();
  }

  Future<void> updateWellnessProfile(WellnessProfile next) async {
    profile = next;
    guidance = BasiraApiClient.buildGuidanceLocally(profile);
    notifyListeners();

    if (!preferOffline) {
      guidance = await api.fetchGuidance(profile);
      notifyListeners();
    }
  }

  Future<void> syncOverview() async {
    loadingOverview = true;
    notifyListeners();
    if (preferOffline) {
      overview = BasiraApiClient.offlineSampleOverview();
    } else {
      overview = await api.fetchOverview();
    }
    loadingOverview = false;
    notifyListeners();
  }

  String buildCaregiverSummaryText() {
    final latest = bpLogs.isNotEmpty ? bpLogs.first : null;
    final alerts = guidance.safetyAlerts
        .map((a) => isArabic ? a.titleAr : a.titleEn)
        .join(' | ');
    if (isArabic) {
      return 'ملخص متابعة المريض (تطبيق بصيرة)\n'
          '- الأدوية اليوم: $medsDoneCount من ${kDefaultMeds.length}\n'
          '- آخر قياس ضغط: ${latest != null ? '${latest.systolic}/${latest.diastolic} (${latest.timeLabel})' : 'لم يُسجّل اليوم'}\n'
          '- تنبيهات الأمان المفعّلة: ${alerts.isEmpty ? 'لا يوجد' : alerts}\n'
          '* ملخص متابعة مساعدة فقط وليس تشخيصًا طبيًا.';
    }
    return 'Patient Daily Care Summary (Basira App)\n'
        '- Medications taken: $medsDoneCount/${kDefaultMeds.length}\n'
        '- Latest BP: ${latest != null ? '${latest.systolic}/${latest.diastolic} (${latest.timeLabel})' : 'Not logged today'}\n'
        '- Active safety alerts: ${alerts.isEmpty ? 'None' : alerts}\n'
        '* Supportive care log only — not a medical diagnosis.';
  }
}
