import 'package:flutter/material.dart';

import '../state/app_state.dart';

class ScansScreen extends StatelessWidget {
  const ScansScreen({super.key, required this.state});

  final BasiraAppState state;

  @override
  Widget build(BuildContext context) {
    final ar = state.isArabic;
    final cs = Theme.of(context).colorScheme;
    final overview = state.overview;

    return ListView(
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 32),
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                ar ? 'ملخص فحوصاتي وتقاريري' : 'My Scans & Reports',
                style: Theme.of(context)
                    .textTheme
                    .headlineSmall
                    ?.copyWith(fontWeight: FontWeight.w800),
              ),
            ),
            FilledButton.icon(
              onPressed: state.loadingOverview ? null : () => state.syncOverview(),
              icon: const Icon(Icons.sync_rounded),
              label: Text(ar ? 'مزامنة' : 'Sync'),
            ),
          ],
        ),
        const SizedBox(height: 6),
        Text(
          ar
              ? 'الخادم الحالي: ${state.api.baseUrl}'
              : 'Backend server: ${state.api.baseUrl}',
          style: Theme.of(context).textTheme.bodySmall,
        ),
        const SizedBox(height: 14),

        if (state.loadingOverview)
          const Padding(
            padding: EdgeInsets.all(32),
            child: Center(child: CircularProgressIndicator()),
          )
        else if (overview == null)
          Card(
            child: Padding(
              padding: const EdgeInsets.all(20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    ar
                        ? 'اضغط «مزامنة» لعرض ملخص فحوصاتك بلغة مبسّطة'
                        : 'Tap Sync to load your plain-language scan summaries',
                    style: Theme.of(context)
                        .textTheme
                        .titleMedium
                        ?.copyWith(fontWeight: FontWeight.bold),
                  ),
                  const SizedBox(height: 8),
                  Text(
                    ar
                        ? 'إذا كان خادم NeuroStroke يعمل على جهازك، ستظهر فحوصاتك الحقيقية (ISLES22 وSYN-001)؛ وإذا كان غير متصل ستظهر بطاقة معاينة توضيحية.'
                        : 'When the NeuroStroke server is running, live scans load automatically; otherwise a safe offline preview is shown.',
                  ),
                  const SizedBox(height: 14),
                  FilledButton.icon(
                    onPressed: () => state.syncOverview(),
                    icon: const Icon(Icons.cloud_download_rounded),
                    label: Text(ar ? 'تحميل ملخص الفحوصات' : 'Load Scan Summaries'),
                  ),
                ],
              ),
            ),
          )
        else ...[
          Chip(
            avatar: Icon(
              overview.fromLiveServer
                  ? Icons.cloud_done_rounded
                  : Icons.offline_bolt_rounded,
              size: 18,
            ),
            label: Text(
              overview.fromLiveServer
                  ? (ar
                      ? 'متصل بالخادم · ${overview.userDisplayName}'
                      : 'Live Server · ${overview.userDisplayName}')
                  : (ar
                      ? 'وضع غير متصل آمن (معاينة)'
                      : 'Offline Safe Preview'),
            ),
          ),
          const SizedBox(height: 12),
          for (final st in overview.studies) ...[
            Card(
              child: Padding(
                padding: const EdgeInsets.all(18),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(
                          st.studyCode,
                          style: Theme.of(context)
                              .textTheme
                              .titleLarge
                              ?.copyWith(fontWeight: FontWeight.w800),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 10,
                            vertical: 5,
                          ),
                          decoration: BoxDecoration(
                            borderRadius: BorderRadius.circular(999),
                            color: st.rreBand == 'high'
                                ? Colors.red.withValues(alpha: 0.16)
                                : st.rreBand == 'moderate'
                                    ? Colors.amber.withValues(alpha: 0.22)
                                    : cs.primaryContainer,
                          ),
                          child: Text(
                            ar
                                ? 'RRE-90: ${st.rreBandAr} (${st.rreScore}/${st.rreMax})'
                                : 'RRE-90: ${st.rreBand} (${st.rreScore}/${st.rreMax})',
                            style: const TextStyle(
                              fontWeight: FontWeight.bold,
                              fontSize: 13,
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 10),
                    Text(
                      ar ? st.plainSummaryAr : st.plainSummaryEn,
                      style: Theme.of(context).textTheme.bodyLarge,
                    ),
                    if (st.volumeMl != null) ...[
                      const SizedBox(height: 8),
                      Text(
                        ar
                            ? 'الحجم المقاس: ${st.volumeMl} مل · التسلسلات: ${st.sequences.join('، ')}'
                            : 'Measured volume: ${st.volumeMl} mL · Sequences: ${st.sequences.join(', ')}',
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ],
                    const SizedBox(height: 12),
                    Container(
                      padding: const EdgeInsets.all(12),
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(12),
                        color: cs.surfaceContainerHighest.withValues(alpha: 0.6),
                      ),
                      child: Text(
                        ar ? st.dateNoteAr : st.dateNoteEn,
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),
          ],
          if (overview.reports.isNotEmpty) ...[
            Text(
              ar ? 'التقارير المحفوظة (PDF)' : 'Saved PDF Reports',
              style: Theme.of(context)
                  .textTheme
                  .titleMedium
                  ?.copyWith(fontWeight: FontWeight.bold),
            ),
            const SizedBox(height: 8),
            for (final rep in overview.reports)
              ListTile(
                leading: const Icon(Icons.picture_as_pdf_rounded),
                title: Text(
                  ar
                      ? 'تقرير محفوظ (${rep.language.toUpperCase()})'
                      : 'Saved Report (${rep.language.toUpperCase()})',
                ),
                subtitle: Text('${state.api.baseUrl}${rep.downloadPath}'),
              ),
          ],
        ],
      ],
    );
  }
}
