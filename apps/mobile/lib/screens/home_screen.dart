import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../state/app_state.dart';

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key, required this.state});

  final BasiraAppState state;

  @override
  Widget build(BuildContext context) {
    final ar = state.isArabic;
    final cs = Theme.of(context).colorScheme;
    final latestBp = state.bpLogs.isNotEmpty ? state.bpLogs.first : null;

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
      children: [
        // Welcome Header Card
        Card(
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Icon(Icons.favorite_rounded, color: cs.primary, size: 28),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        ar ? 'أهلاً بك في بصيرة' : 'Welcome to Basira Stroke',
                        style: Theme.of(context)
                            .textTheme
                            .headlineSmall
                            ?.copyWith(fontWeight: FontWeight.w800),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Text(
                  ar
                      ? 'رفيقك المبسط لمتابعة الدواء والضغط والوقاية اليومية بعد السكتة الدماغية بدون تعقيد طبي.'
                      : 'Your calm daily companion for medication tracking, blood pressure, and safe stroke recovery.',
                  style: Theme.of(context).textTheme.bodyLarge,
                ),
                const SizedBox(height: 14),
                Wrap(
                  spacing: 10,
                  runSpacing: 8,
                  children: [
                    FilterChip(
                      selected: state.caregiverMode,
                      avatar: const Icon(Icons.family_restroom_rounded, size: 18),
                      label: Text(
                        state.caregiverMode
                            ? (ar ? 'وضع المرافق مفعّل' : 'Caregiver Mode ON')
                            : (ar ? 'تفعيل وضع المرافق / العائلة' : 'Enable Caregiver Mode'),
                      ),
                      onSelected: (_) => state.toggleCaregiverMode(),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 14),

        // Caregiver Snapshot Banner
        if (state.caregiverMode) ...[
          Card(
            color: cs.primaryContainer,
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    ar ? 'ملخص سريع للمرافق والطبيب' : 'Caregiver & Doctor Snapshot',
                    style: Theme.of(context)
                        .textTheme
                        .titleMedium
                        ?.copyWith(fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    ar
                        ? 'الأدوية اليوم: ${state.medsDoneCount}/${kDefaultMeds.length} · آخر ضغط: ${latestBp != null ? '${latestBp.systolic}/${latestBp.diastolic}' : 'غير مسجّل'} · تنبيهات الأمان: ${state.guidance.safetyAlerts.length}'
                        : 'Meds today: ${state.medsDoneCount}/${kDefaultMeds.length} · Latest BP: ${latestBp != null ? '${latestBp.systolic}/${latestBp.diastolic}' : 'None'} · Safety alerts: ${state.guidance.safetyAlerts.length}',
                  ),
                  const SizedBox(height: 10),
                  FilledButton.icon(
                    onPressed: () {
                      Clipboard.setData(
                        ClipboardData(text: state.buildCaregiverSummaryText()),
                      );
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(
                          content: Text(
                            ar
                                ? 'تم نسخ ملخص المتابعة لإرساله للطبيب أو العائلة'
                                : 'Daily summary copied for your doctor or family',
                          ),
                        ),
                      );
                    },
                    icon: const Icon(Icons.copy_rounded),
                    label: Text(ar ? 'نسخ ملخص اليوم' : 'Copy Today’s Summary'),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 14),
        ],

        // Urgent BE-FAST CTA Card
        Card(
          color: const Color(0xFFDC2626).withValues(alpha: 0.12),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(18),
            side: const BorderSide(color: Color(0xFFDC2626), width: 1.6),
          ),
          child: InkWell(
            borderRadius: BorderRadius.circular(18),
            onTap: () => state.setTab(1),
            child: Padding(
              padding: const EdgeInsets.all(20),
              child: Row(
                children: [
                  const CircleAvatar(
                    radius: 26,
                    backgroundColor: Color(0xFFDC2626),
                    child: Icon(Icons.emergency_rounded, color: Colors.white, size: 28),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          ar ? 'فحص الطوارئ السريع (BE-FAST)' : 'Quick Emergency Check (BE-FAST)',
                          style: Theme.of(context).textTheme.titleMedium?.copyWith(
                                fontWeight: FontWeight.w800,
                                color: const Color(0xFFB91C1C),
                              ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          ar
                              ? 'اضغط هنا فورًا عند ظهور تدلّي وجه أو ضعف ذراع أو ثقل كلام'
                              : 'Tap immediately for face droop, arm weakness, or slurred speech',
                          style: Theme.of(context).textTheme.bodyMedium,
                        ),
                      ],
                    ),
                  ),
                  const Icon(Icons.chevron_right_rounded, size: 28),
                ],
              ),
            ),
          ),
        ),
        const SizedBox(height: 16),

        // Quick 2x2 Action Cards
        GridView.count(
          crossAxisCount: 2,
          shrinkWrap: true,
          physics: const NeverScrollableScrollPhysics(),
          mainAxisSpacing: 12,
          crossAxisSpacing: 12,
          childAspectRatio: 1.05,
          children: [
            _QuickTile(
              icon: Icons.medication_rounded,
              color: cs.primary,
              title: ar ? 'أدويتي اليوم' : 'Today’s Meds',
              subtitle: '${state.medsDoneCount} / ${kDefaultMeds.length}',
              onTap: () => state.setTab(3),
            ),
            _QuickTile(
              icon: Icons.monitor_heart_rounded,
              color: Colors.indigo,
              title: ar ? 'ضغط الدم' : 'Blood Pressure',
              subtitle: latestBp != null
                  ? '${latestBp.systolic}/${latestBp.diastolic}'
                  : (ar ? 'سجّل الآن' : 'Log now'),
              onTap: () => state.setTab(3),
            ),
            _QuickTile(
              icon: Icons.psychology_rounded,
              color: Colors.teal,
              title: ar ? 'فحوصاتي' : 'My Scans',
              subtitle: ar ? 'ملخص مبسّط + RRE-90' : 'Plain summary + RRE-90',
              onTap: () => state.setTab(2),
            ),
            _QuickTile(
              icon: Icons.restaurant_rounded,
              color: Colors.orange.shade800,
              title: ar ? 'التغذية والتمارين' : 'Food & Rehab',
              subtitle: ar ? 'محكومة بفحص أمان' : 'Safety-gated tips',
              onTap: () => state.setTab(4),
            ),
          ],
        ),
        const SizedBox(height: 16),

        // Clear Educational & Medical Safety Footer
        Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(14),
            color: cs.surfaceContainerHighest.withValues(alpha: 0.6),
          ),
          child: Text(
            ar
                ? 'تنبيه مهم: هذا التطبيق رفيق توعوي ومتابعة يومية فقط — ليس تشخيصًا طبيًا ولا بديلاً عن طبيبك أو خدمات الطوارئ.'
                : 'Important notice: Educational & supportive companion only — not clinical diagnosis or a substitute for your doctor or emergency care.',
            style: Theme.of(context).textTheme.bodySmall,
          ),
        ),
      ],
    );
  }
}

class _QuickTile extends StatelessWidget {
  const _QuickTile({
    required this.icon,
    required this.color,
    required this.title,
    required this.subtitle,
    required this.onTap,
  });

  final IconData icon;
  final Color color;
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              CircleAvatar(
                radius: 22,
                backgroundColor: color.withValues(alpha: 0.14),
                child: Icon(icon, color: color, size: 24),
              ),
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: Theme.of(context)
                        .textTheme
                        .titleMedium
                        ?.copyWith(fontWeight: FontWeight.w700),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    subtitle,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
