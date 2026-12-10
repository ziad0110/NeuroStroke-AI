import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:basira_patient/main.dart';
import 'package:basira_patient/state/app_state.dart';

void main() {
  Future<void> tapVisible(WidgetTester tester, Finder finder) async {
    await tester.ensureVisible(finder);
    await tester.pumpAndSettle();
    await tester.tap(finder);
    await tester.pumpAndSettle();
  }

  testWidgets('defaults to Arabic RTL and toggles cleanly to English LTR', (
    WidgetTester tester,
  ) async {
    final state = BasiraAppState(preferOffline: true);
    await tester.pumpWidget(BasiraPatientApp(state: state));

    expect(find.text('أهلاً بك في بصيرة'), findsOneWidget);

    await tester.tap(find.byKey(const Key('toggle-language-btn')));
    await tester.pumpAndSettle();

    expect(find.text('Welcome to Basira Stroke'), findsOneWidget);
  });

  testWidgets('BE-FAST triggers urgent emergency banner immediately', (
    WidgetTester tester,
  ) async {
    final state = BasiraAppState(preferOffline: true);
    await tester.pumpWidget(BasiraPatientApp(state: state));

    await tester.tap(find.text('الطوارئ'));
    await tester.pumpAndSettle();

    expect(
      find.textContaining('لم تُحدَّد علامات BE-FAST حادة الآن'),
      findsOneWidget,
    );

    await tapVisible(tester, find.text('تدلّي أو خدر في أحد جانبي الوجه'));

    // Scroll back up to view the urgent banner at top
    await tester.drag(find.byType(ListView), const Offset(0, 400));
    await tester.pumpAndSettle();
    expect(find.textContaining('تنبيه طوارئ فوري'), findsOneWidget);
  });

  testWidgets(
    'Wellness safety check activates dysphagia/warfarin alerts and hides walking on seated_only',
    (WidgetTester tester) async {
      final state = BasiraAppState(preferOffline: true);
      await tester.pumpWidget(BasiraPatientApp(state: state));

      await tester.tap(find.text('العافية'));
      await tester.pumpAndSettle();

      await tapVisible(tester, find.byKey(const Key('switch-dysphagia')));
      await tapVisible(tester, find.byKey(const Key('switch-warfarin')));
      await tapVisible(tester, find.byKey(const Key('switch-balance')));

      // Scroll until each rendered safety alert card is visible
      final scrollable = find.byType(Scrollable).first;
      await tester.scrollUntilVisible(
        find.textContaining('تحذير أمان البلع'),
        200,
        scrollable: scrollable,
      );
      expect(find.textContaining('تحذير أمان البلع'), findsOneWidget);

      await tester.scrollUntilVisible(
        find.textContaining('تنبيه تداخل دواء الوارفارين'),
        200,
        scrollable: scrollable,
      );
      expect(find.textContaining('تنبيه تداخل دواء الوارفارين'), findsOneWidget);

      await tester.scrollUntilVisible(
        find.textContaining('تنبيه الوقاية من السقوط'),
        200,
        scrollable: scrollable,
      );
      expect(find.textContaining('تنبيه الوقاية من السقوط'), findsOneWidget);

      // Walking exercise must be excluded when balance impairment is selected.
      expect(
        state.guidance.exercisePlan.any((e) => e.level == 'walking'),
        isFalse,
      );
    },
  );

  testWidgets('Daily care tracks medications and flags hypertensive crisis BP', (
    WidgetTester tester,
  ) async {
    final state = BasiraAppState(preferOffline: true);
    await tester.pumpWidget(BasiraPatientApp(state: state));

    await tester.tap(find.text('متابعتي'));
    await tester.pumpAndSettle();

    await tapVisible(tester, find.text('دواء السيولة / الأسبرين (صباحًا)'));
    expect(state.medsDoneCount, 1);

    await tester.ensureVisible(find.byKey(const Key('bp-sys-field')));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const Key('bp-sys-field')), '185');
    await tester.enterText(find.byKey(const Key('bp-dia-field')), '122');
    await tapVisible(tester, find.byKey(const Key('bp-log-btn')));

    await tester.drag(find.byType(ListView), const Offset(0, -250));
    await tester.pumpAndSettle();
    expect(find.textContaining('ارتفاع خطر جدًا'), findsOneWidget);
  });
}
