import 'package:flutter/material.dart';

import '../state/app_state.dart';

class WellnessScreen extends StatelessWidget {
  const WellnessScreen({super.key, required this.state});

  final BasiraAppState state;

  @override
  Widget build(BuildContext context) {
    final ar = state.isArabic;
    final p = state.profile;
    final g = state.guidance;

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
      children: [
        Text(
          ar ? 'فحص الأمان والتغذية والتمارين' : 'Safety-Gated Nutrition & Rehab',
          style: Theme.of(context)
              .textTheme
              .headlineSmall
              ?.copyWith(fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: 6),
        Text(
          ar
              ? 'حدّد حالتك أولًا لتفعيل تحذيرات البلع والوارفارين والوقاية من السقوط تلقائيًا.'
              : 'Select what applies first to activate swallowing, warfarin, and fall-prevention guards.',
          style: Theme.of(context).textTheme.bodyMedium,
        ),
        const SizedBox(height: 14),

        // Step A: Mandatory Safety Check Switches
        Card(
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  ar ? '🛡️ فحص الأمان قبل العرض' : '🛡️ Pre-Guidance Safety Check',
                  style: Theme.of(context)
                      .textTheme
                      .titleMedium
                      ?.copyWith(fontWeight: FontWeight.bold),
                ),
                SwitchListTile(
                  key: const Key('switch-dysphagia'),
                  contentPadding: EdgeInsets.zero,
                  title: Text(
                    ar
                        ? 'صعوبة بلع أو كحة أثناء الأكل/الشرب'
                        : 'Swallowing trouble / coughing (Dysphagia)',
                  ),
                  value: p.hasDysphagia,
                  onChanged: (v) =>
                      state.updateWellnessProfile(p.copyWith(hasDysphagia: v)),
                ),
                SwitchListTile(
                  key: const Key('switch-warfarin'),
                  contentPadding: EdgeInsets.zero,
                  title: Text(
                    ar
                        ? 'أتناول دواء سيولة الوارفارين (Warfarin)'
                        : 'Taking Warfarin (blood thinner)',
                  ),
                  value: p.takesWarfarin,
                  onChanged: (v) =>
                      state.updateWellnessProfile(p.copyWith(takesWarfarin: v)),
                ),
                SwitchListTile(
                  key: const Key('switch-balance'),
                  contentPadding: EdgeInsets.zero,
                  title: Text(
                    ar
                        ? 'ضعف توازن أو دوخة / خطر سقوط'
                        : 'Balance impairment or fall risk',
                  ),
                  value: p.hasBalanceImpairment,
                  onChanged: (v) => state.updateWellnessProfile(
                    p.copyWith(hasBalanceImpairment: v),
                  ),
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(ar ? 'مريض سكري' : 'Diabetes'),
                  value: p.hasDiabetes,
                  onChanged: (v) =>
                      state.updateWellnessProfile(p.copyWith(hasDiabetes: v)),
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(ar ? 'ارتفاع ضغط الدم' : 'High blood pressure'),
                  value: p.hasHypertension,
                  onChanged: (v) => state
                      .updateWellnessProfile(p.copyWith(hasHypertension: v)),
                ),
                const SizedBox(height: 8),
                DropdownButtonFormField<String>(
                  key: const Key('mobility-dropdown'),
                  initialValue: p.mobilityLevel,
                  decoration: InputDecoration(
                    labelText: ar ? 'مستوى الحركة الحالي' : 'Mobility level',
                    border: const OutlineInputBorder(),
                  ),
                  items: [
                    DropdownMenuItem(
                      value: 'seated_only',
                      child: Text(ar ? 'جلوس فقط (بدون مشي)' : 'Seated only'),
                    ),
                    DropdownMenuItem(
                      value: 'walking_with_care',
                      child: Text(
                        ar ? 'مشي خفيف بحذر أو بمرافق' : 'Walking with care',
                      ),
                    ),
                    DropdownMenuItem(
                      value: 'independent',
                      child: Text(ar ? 'مشي مستقل ومتوازن' : 'Independent'),
                    ),
                  ],
                  onChanged: (v) {
                    if (v != null) {
                      state.updateWellnessProfile(p.copyWith(mobilityLevel: v));
                    }
                  },
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 14),

        // Prominent Safety Alerts
        for (final alert in g.safetyAlerts) ...[
          Container(
            margin: const EdgeInsets.only(bottom: 10),
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(14),
              border: Border.all(
                color: alert.severity == 'critical'
                    ? const Color(0xFFDC2626)
                    : Colors.amber.shade700,
                width: 2,
              ),
              color: alert.severity == 'critical'
                  ? const Color(0xFFDC2626).withValues(alpha: 0.12)
                  : Colors.amber.withValues(alpha: 0.15),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '⚠️ ${ar ? alert.titleAr : alert.titleEn}',
                  style: const TextStyle(
                    fontWeight: FontWeight.w800,
                    fontSize: 16,
                  ),
                ),
                const SizedBox(height: 4),
                Text(ar ? alert.detailAr : alert.detailEn),
              ],
            ),
          ),
        ],

        // Nutrition Plan
        const SizedBox(height: 8),
        Text(
          ar
              ? '🥗 أفكار وجبات وقائية (DASH / البحر المتوسط)'
              : '🥗 Preventive Meal Ideas (DASH / Mediterranean)',
          style: Theme.of(context)
              .textTheme
              .titleLarge
              ?.copyWith(fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: 8),
        for (final meal in g.nutritionPlan)
          Card(
            margin: const EdgeInsets.only(bottom: 10),
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    ar ? meal.slotAr : meal.slotEn,
                    style: TextStyle(
                      fontWeight: FontWeight.w800,
                      color: Theme.of(context).colorScheme.primary,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    ar ? meal.ideaAr : meal.ideaEn,
                    style: const TextStyle(fontSize: 15),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    ar ? meal.benefitAr : meal.benefitEn,
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
              ),
            ),
          ),

        // Gentle Safe Exercises
        const SizedBox(height: 12),
        Text(
          ar ? '🧘 تمارين تأهيل لطيفة وآمنة' : '🧘 Gentle Safe Rehab Exercises',
          style: Theme.of(context)
              .textTheme
              .titleLarge
              ?.copyWith(fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: 8),
        for (final ex in g.exercisePlan)
          Card(
            margin: const EdgeInsets.only(bottom: 10),
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    ar ? ex.nameAr : ex.nameEn,
                    style: const TextStyle(
                      fontWeight: FontWeight.w800,
                      fontSize: 16,
                    ),
                  ),
                  const SizedBox(height: 4),
                  Text(ar ? ex.stepsAr : ex.stepsEn),
                  const SizedBox(height: 4),
                  Text(
                    ar ? ex.safetyAr : ex.safetyEn,
                    style: TextStyle(
                      fontSize: 13,
                      color: Theme.of(context).colorScheme.primary,
                    ),
                  ),
                ],
              ),
            ),
          ),

        // Medical Disclaimer
        const SizedBox(height: 8),
        Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(12),
            color: Theme.of(context)
                .colorScheme
                .surfaceContainerHighest
                .withValues(alpha: 0.6),
          ),
          child: Text(
            ar ? g.disclaimerAr : g.disclaimerEn,
            style: Theme.of(context).textTheme.bodySmall,
          ),
        ),
      ],
    );
  }
}
