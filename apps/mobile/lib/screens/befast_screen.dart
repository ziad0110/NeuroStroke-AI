import 'package:flutter/material.dart';

import '../state/app_state.dart';

class BeFastScreen extends StatefulWidget {
  const BeFastScreen({super.key, required this.state});

  final BasiraAppState state;

  @override
  State<BeFastScreen> createState() => _BeFastScreenState();
}

class _BeFastScreenState extends State<BeFastScreen> {
  late final TextEditingController _onsetController;

  @override
  void initState() {
    super.initState();
    _onsetController = TextEditingController(text: widget.state.onsetTimeNote);
  }

  @override
  void dispose() {
    _onsetController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final state = widget.state;
    final ar = state.isArabic;
    final res = state.befastResult;

    final checks = [
      (
        letter: 'B',
        value: state.balanceLoss,
        ar: 'فقدان مفاجئ للتوازن أو دوخة شديدة',
        en: 'Sudden loss of balance or severe dizziness',
        onChanged: (bool v) => state.updateBeFast(balance: v),
      ),
      (
        letter: 'E',
        value: state.eyeVisionChange,
        ar: 'تغيّر أو ازدواجية مفاجئة في الرؤية',
        en: 'Sudden vision loss or double vision',
        onChanged: (bool v) => state.updateBeFast(eyes: v),
      ),
      (
        letter: 'F',
        value: state.faceDrooping,
        ar: 'تدلّي أو خدر في أحد جانبي الوجه',
        en: 'Face drooping or numbness on one side',
        onChanged: (bool v) => state.updateBeFast(face: v),
      ),
      (
        letter: 'A',
        value: state.armWeakness,
        ar: 'ضعف أو تنميل في ذراع أو ساق واحدة',
        en: 'Weakness or numbness in one arm or leg',
        onChanged: (bool v) => state.updateBeFast(arm: v),
      ),
      (
        letter: 'S',
        value: state.speechDifficulty,
        ar: 'ثقل في اللسان أو صعوبة في الكلام أو الفهم',
        en: 'Slurred speech or trouble understanding',
        onChanged: (bool v) => state.updateBeFast(speech: v),
      ),
    ];

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
      children: [
        Text(
          ar
              ? 'فحص الطوارئ السريع لأعراض السكتة (BE-FAST)'
              : 'Acute Stroke Warning Screen (BE-FAST)',
          style: Theme.of(context)
              .textTheme
              .headlineSmall
              ?.copyWith(fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: 6),
        Text(
          ar
              ? 'حدّد أي علامة ظهرت بشكل مفاجئ الآن. يعمل هذا الفحص حتى بدون إنترنت.'
              : 'Tap any sudden warning sign present right now. Works even offline.',
          style: Theme.of(context).textTheme.bodyMedium,
        ),
        const SizedBox(height: 14),

        // Prominent Result Banner
        Container(
          key: const Key('befast-alert-banner'),
          padding: const EdgeInsets.all(18),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(16),
            color: res.emergencyAlert
                ? const Color(0xFFDC2626)
                : Theme.of(context).colorScheme.primaryContainer,
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(
                    res.emergencyAlert
                        ? Icons.warning_amber_rounded
                        : Icons.verified_user_rounded,
                    color: res.emergencyAlert
                        ? Colors.white
                        : Theme.of(context).colorScheme.primary,
                    size: 28,
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Text(
                      ar ? res.headlineAr : res.headlineEn,
                      style: Theme.of(context).textTheme.titleMedium?.copyWith(
                            fontWeight: FontWeight.w800,
                            color: res.emergencyAlert ? Colors.white : null,
                          ),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 8),
              Text(
                ar ? res.actionAr : res.actionEn,
                style: Theme.of(context).textTheme.bodyMedium?.copyWith(
                      color: res.emergencyAlert ? Colors.white : null,
                    ),
              ),
              if (res.onsetTimeNote != null) ...[
                const SizedBox(height: 8),
                Text(
                  ar
                      ? 'الوقت المسجّل لإبلاغ الطوارئ: ${res.onsetTimeNote}'
                      : 'Recorded onset time for ER: ${res.onsetTimeNote}',
                  style: Theme.of(context).textTheme.labelLarge?.copyWith(
                        fontWeight: FontWeight.bold,
                        color: res.emergencyAlert ? Colors.white : null,
                      ),
                ),
              ],
            ],
          ),
        ),
        const SizedBox(height: 16),

        for (final item in checks) ...[
          Card(
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(14),
              side: BorderSide(
                color: item.value
                    ? const Color(0xFFDC2626)
                    : Theme.of(context).dividerColor,
                width: item.value ? 2 : 1,
              ),
            ),
            child: CheckboxListTile(
              contentPadding:
                  const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
              value: item.value,
              activeColor: const Color(0xFFDC2626),
              secondary: CircleAvatar(
                backgroundColor: item.value
                    ? const Color(0xFFDC2626)
                    : Theme.of(context).colorScheme.primaryContainer,
                child: Text(
                  item.letter,
                  style: TextStyle(
                    fontWeight: FontWeight.w900,
                    color: item.value
                        ? Colors.white
                        : Theme.of(context).colorScheme.onPrimaryContainer,
                  ),
                ),
              ),
              title: Text(
                ar ? item.ar : item.en,
                style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
              ),
              onChanged: (v) => item.onChanged(v ?? false),
            ),
          ),
          const SizedBox(height: 8),
        ],

        const SizedBox(height: 8),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  ar
                      ? 'T — وقت بداية الأعراض (أو آخر مرة كان طبيعيًا)'
                      : 'T — Time symptoms began (last known normal)',
                  style: Theme.of(context)
                      .textTheme
                      .titleSmall
                      ?.copyWith(fontWeight: FontWeight.bold),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        controller: _onsetController,
                        decoration: InputDecoration(
                          hintText: ar ? 'مثال: 09:30 صباحًا' : 'e.g. 09:30 AM',
                          border: const OutlineInputBorder(),
                        ),
                        onSubmitted: (v) => state.updateBeFast(onset: v),
                      ),
                    ),
                    const SizedBox(width: 10),
                    FilledButton.tonal(
                      onPressed: () {
                        final now = TimeOfDay.now();
                        final label =
                            '${now.hour.toString().padLeft(2, '0')}:${now.minute.toString().padLeft(2, '0')}';
                        _onsetController.text = label;
                        state.updateBeFast(onset: label);
                      },
                      child: Text(ar ? 'الوقت الآن' : 'Stamp Now'),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ),
      ],
    );
  }
}
