import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../models/patient_models.dart';
import '../state/app_state.dart';

class DailyCareScreen extends StatefulWidget {
  const DailyCareScreen({super.key, required this.state});

  final BasiraAppState state;

  @override
  State<DailyCareScreen> createState() => _DailyCareScreenState();
}

class _DailyCareScreenState extends State<DailyCareScreen> {
  final _sysController = TextEditingController(text: '124');
  final _diaController = TextEditingController(text: '78');

  @override
  void dispose() {
    _sysController.dispose();
    _diaController.dispose();
    super.dispose();
  }

  void _logBp() {
    final sys = int.tryParse(_sysController.text.trim());
    final dia = int.tryParse(_diaController.text.trim());
    if (sys == null || dia == null || sys < 60 || sys > 260 || dia < 30 || dia > 160) {
      return;
    }
    widget.state.addBpReading(sys, dia);
  }

  String _bpLabel(BpReading r, bool ar) {
    switch (r.severity) {
      case 'critical':
        return ar
            ? 'ارتفاع خطر جدًا — تواصل مع الطوارئ أو طبيبك فورًا!'
            : 'Hypertensive crisis — contact emergency care or your doctor immediately!';
      case 'high':
        return ar
            ? 'مرتفع — استرح 5 دقائق وأعد القياس وأبلغ طبيبك'
            : 'High — rest 5 minutes, re-check, and inform your doctor';
      case 'elevated':
        return ar
            ? 'مرتفع قليلًا — استمر في تقليل الملح والمتابعة'
            : 'Slightly elevated — keep tracking and limit sodium';
      default:
        return ar ? 'ضمن النطاق الجيد' : 'Within good target range';
    }
  }

  @override
  Widget build(BuildContext context) {
    final state = widget.state;
    final ar = state.isArabic;

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
      children: [
        // Medication Checklist
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Text(
                      ar ? '💊 قائمة أدوية اليوم' : '💊 Today’s Medications',
                      style: Theme.of(context)
                          .textTheme
                          .titleLarge
                          ?.copyWith(fontWeight: FontWeight.w800),
                    ),
                    Chip(
                      label: Text('${state.medsDoneCount} / ${kDefaultMeds.length}'),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                for (final med in kDefaultMeds)
                  CheckboxListTile(
                    contentPadding: EdgeInsets.zero,
                    value: state.medsTaken[med.id] == true,
                    title: Text(
                      ar ? med.ar : med.en,
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w600,
                        decoration: state.medsTaken[med.id] == true
                            ? TextDecoration.lineThrough
                            : null,
                      ),
                    ),
                    onChanged: (v) => state.toggleMed(med.id, v ?? false),
                  ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 16),

        // Blood Pressure Logger
        Card(
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  ar ? '❤️ تسجيل ضغط الدم اليومي' : '❤️ Daily Blood Pressure Log',
                  style: Theme.of(context)
                      .textTheme
                      .titleLarge
                      ?.copyWith(fontWeight: FontWeight.w800),
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    Expanded(
                      child: TextField(
                        key: const Key('bp-sys-field'),
                        controller: _sysController,
                        keyboardType: TextInputType.number,
                        decoration: InputDecoration(
                          labelText: ar ? 'الانقباضي (العالي)' : 'Systolic',
                          border: const OutlineInputBorder(),
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: TextField(
                        key: const Key('bp-dia-field'),
                        controller: _diaController,
                        keyboardType: TextInputType.number,
                        decoration: InputDecoration(
                          labelText: ar ? 'الانبساطي (السفلي)' : 'Diastolic',
                          border: const OutlineInputBorder(),
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                    FilledButton(
                      key: const Key('bp-log-btn'),
                      onPressed: _logBp,
                      child: Text(ar ? 'حفظ' : 'Log'),
                    ),
                  ],
                ),
                const SizedBox(height: 14),
                if (state.bpLogs.isEmpty)
                  Text(
                    ar ? 'لم تُسجّل قراءات ضغط اليوم بعد.' : 'No BP readings logged today yet.',
                  )
                else
                  for (final r in state.bpLogs) ...[
                    Container(
                      margin: const EdgeInsets.only(bottom: 10),
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(12),
                        border: Border.all(
                          color: r.severity == 'critical'
                              ? const Color(0xFFDC2626)
                              : r.severity == 'high'
                                  ? Colors.amber.shade700
                                  : Theme.of(context).dividerColor,
                          width: r.severity == 'critical' ? 2 : 1,
                        ),
                        color: r.severity == 'critical'
                            ? const Color(0xFFDC2626).withValues(alpha: 0.12)
                            : null,
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text(
                                '${r.systolic} / ${r.diastolic} mmHg',
                                style: const TextStyle(
                                  fontWeight: FontWeight.w800,
                                  fontSize: 16,
                                ),
                              ),
                              Text(r.timeLabel),
                            ],
                          ),
                          const SizedBox(height: 4),
                          Text(_bpLabel(r, ar)),
                        ],
                      ),
                    ),
                  ],
              ],
            ),
          ),
        ),
        const SizedBox(height: 16),

        OutlinedButton.icon(
          onPressed: () {
            Clipboard.setData(
              ClipboardData(text: state.buildCaregiverSummaryText()),
            );
            ScaffoldMessenger.of(context).showSnackBar(
              SnackBar(
                content: Text(
                  ar ? 'تم نسخ ملخص اليوم للمرافق والطبيب' : 'Summary copied!',
                ),
              ),
            );
          },
          icon: const Icon(Icons.share_rounded),
          label: Text(
            ar ? 'نسخ ملخص اليوم للمرافق أو الطبيب' : 'Copy Summary for Caregiver / Doctor',
          ),
        ),
      ],
    );
  }
}
