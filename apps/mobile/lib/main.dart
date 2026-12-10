import 'package:flutter/material.dart';

import 'screens/befast_screen.dart';
import 'screens/daily_care_screen.dart';
import 'screens/home_screen.dart';
import 'screens/scans_screen.dart';
import 'screens/wellness_screen.dart';
import 'state/app_state.dart';

void main() {
  runApp(BasiraPatientApp());
}

class BasiraPatientApp extends StatefulWidget {
  BasiraPatientApp({super.key, BasiraAppState? state})
      : state = state ?? BasiraAppState();

  final BasiraAppState state;

  @override
  State<BasiraPatientApp> createState() => _BasiraPatientAppState();
}

class _BasiraPatientAppState extends State<BasiraPatientApp> {
  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: widget.state,
      builder: (context, _) {
        final state = widget.state;
        final ar = state.isArabic;

        final lightTheme = ThemeData(
          useMaterial3: true,
          colorScheme: ColorScheme.fromSeed(
            seedColor: const Color(0xFF0D9488),
            brightness: Brightness.light,
          ),
          cardTheme: CardThemeData(
            elevation: 0,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(16),
              side: BorderSide(color: Colors.grey.shade300),
            ),
          ),
        );

        final darkTheme = ThemeData(
          useMaterial3: true,
          colorScheme: ColorScheme.fromSeed(
            seedColor: const Color(0xFF14B8A6),
            brightness: Brightness.dark,
          ),
          cardTheme: CardThemeData(
            elevation: 0,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(16),
              side: BorderSide(color: Colors.teal.withValues(alpha: 0.25)),
            ),
          ),
        );

        return MaterialApp(
          debugShowCheckedModeBanner: false,
          title: ar ? 'بصيرة · رفيق مريض السكتة' : 'Basira · Stroke Companion',
          theme: lightTheme,
          darkTheme: darkTheme,
          themeMode: state.isDark ? ThemeMode.dark : ThemeMode.light,
          home: Directionality(
            textDirection: ar ? TextDirection.rtl : TextDirection.ltr,
            child: _BasiraShell(state: state),
          ),
        );
      },
    );
  }
}

class _BasiraShell extends StatelessWidget {
  const _BasiraShell({required this.state});

  final BasiraAppState state;

  void _openServerDialog(BuildContext context) {
    final ar = state.isArabic;
    final controller = TextEditingController(text: state.api.baseUrl);
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(ar ? 'عنوان خادم NeuroStroke' : 'NeuroStroke Server URL'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              ar
                  ? 'لمحاكي أندرويد استخدم http://10.0.2.2:8000، ولجوال حقيقي على نفس الشبكة استخدم عنوان IP لجهاز الحاسوب.'
                  : 'Use http://10.0.2.2:8000 on Android Emulator, or your PC LAN IP on a physical phone.',
              style: Theme.of(ctx).textTheme.bodySmall,
            ),
            const SizedBox(height: 12),
            TextField(
              controller: controller,
              decoration: const InputDecoration(
                border: OutlineInputBorder(),
                hintText: 'http://192.168.1.10:8000',
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: Text(ar ? 'إلغاء' : 'Cancel'),
          ),
          FilledButton(
            onPressed: () {
              state.updateServerUrl(controller.text);
              Navigator.of(ctx).pop();
            },
            child: Text(ar ? 'حفظ' : 'Save'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final ar = state.isArabic;
    final pages = [
      HomeScreen(state: state),
      BeFastScreen(state: state),
      ScansScreen(state: state),
      DailyCareScreen(state: state),
      WellnessScreen(state: state),
    ];

    return Scaffold(
      appBar: AppBar(
        title: Row(
          children: [
            Icon(
              Icons.psychology_alt_rounded,
              color: Theme.of(context).colorScheme.primary,
            ),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                ar ? 'بصيرة · رفيق المريض' : 'Basira · Patient Companion',
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontWeight: FontWeight.w800),
              ),
            ),
          ],
        ),
        actions: [
          IconButton(
            key: const Key('toggle-language-btn'),
            tooltip: ar ? 'Switch to English' : 'التبديل للعربية',
            icon: const Icon(Icons.translate_rounded),
            onPressed: state.toggleLanguage,
          ),
          IconButton(
            tooltip: ar ? 'تبديل المظهر' : 'Toggle theme',
            icon: Icon(
              state.isDark ? Icons.light_mode_rounded : Icons.dark_mode_rounded,
            ),
            onPressed: state.toggleTheme,
          ),
          IconButton(
            tooltip: ar ? 'إعدادات الخادم' : 'Server settings',
            icon: const Icon(Icons.dns_rounded),
            onPressed: () => _openServerDialog(context),
          ),
        ],
      ),
      body: SafeArea(child: pages[state.currentTab]),
      bottomNavigationBar: NavigationBar(
        selectedIndex: state.currentTab,
        onDestinationSelected: state.setTab,
        destinations: [
          NavigationDestination(
            icon: const Icon(Icons.home_outlined),
            selectedIcon: const Icon(Icons.home_rounded),
            label: ar ? 'الرئيسية' : 'Home',
          ),
          NavigationDestination(
            icon: const Icon(Icons.emergency_outlined),
            selectedIcon: const Icon(Icons.emergency_rounded),
            label: ar ? 'الطوارئ' : 'BE-FAST',
          ),
          NavigationDestination(
            icon: const Icon(Icons.description_outlined),
            selectedIcon: const Icon(Icons.description_rounded),
            label: ar ? 'فحوصاتي' : 'Scans',
          ),
          NavigationDestination(
            icon: const Icon(Icons.medication_outlined),
            selectedIcon: const Icon(Icons.medication_rounded),
            label: ar ? 'متابعتي' : 'Daily',
          ),
          NavigationDestination(
            icon: const Icon(Icons.spa_outlined),
            selectedIcon: const Icon(Icons.spa_rounded),
            label: ar ? 'العافية' : 'Wellness',
          ),
        ],
      ),
    );
  }
}
