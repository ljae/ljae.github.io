import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:edutree/core/theme.dart';
import 'package:edutree/data/models.dart';
import 'package:edutree/data/repository.dart';
import 'package:edutree/features/home/home_explore.dart';
import 'package:edutree/features/home/home_page.dart';
import 'package:edutree/features/ranking/ranking_page.dart';
import 'package:edutree/widgets/app_shell.dart';

void main() {
  dynamic read(String name) =>
      jsonDecode(File('assets/data/$name.json').readAsStringSync());
  final data = EduTreeData(
    meta: Meta.fromJson(read('meta') as Map<String, dynamic>),
    regions: (read('regions') as List)
        .map((j) => Region.fromJson(j as Map<String, dynamic>))
        .toList(),
    tracks: (read('techtree')['tracks'] as List)
        .map((j) => Track.fromJson(j as Map<String, dynamic>))
        .toList(),
    academies: (read('academies') as List)
        .map((j) => Academy.fromJson(j as Map<String, dynamic>))
        .toList(),
  );
  for (final dark in [false, true]) {
    for (final width in [320.0, 375.0, 768.0, 1440.0]) {
      testWidgets(
        'home and explore preserve selection without overflow at $width dark=$dark',
        (tester) async {
          tester.view.physicalSize = Size(width, 1000);
          tester.view.devicePixelRatio = 1;
          addTearDown(tester.view.reset);
          final router = GoRouter(
            routes: [
              ShellRoute(
                builder: (_, _, child) => AppShell(child: child),
                routes: [
                  GoRoute(path: '/', builder: (_, _) => const HomePage()),
                  GoRoute(
                    path: '/rank',
                    builder: (_, _) => const RankingPage(),
                  ),
                ],
              ),
            ],
          );
          addTearDown(router.dispose);
          final container = ProviderContainer(
            overrides: [
              dataProvider.overrideWith((ref) async => data),
              registryProvider.overrideWith((ref) async => []),
            ],
          );
          addTearDown(container.dispose);
          await tester.pumpWidget(
            UncontrolledProviderScope(
              container: container,
              child: MaterialApp.router(
                theme: buildTheme(dark: dark),
                routerConfig: router,
              ),
            ),
          );
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
          expect(find.textContaining('원출처로 비교'), findsNothing);
          container.read(selectionProvider.notifier).setSubject('english');
          await tester.pumpAndSettle();
          router.go('/rank');
          await tester.pumpAndSettle();
          expect(
            tester
                .widget<ExploreFacets>(find.byType(ExploreFacets).first)
                .selection
                .subject,
            'english',
          );
          expect(find.textContaining('원출처로 비교'), findsNothing);
          expect(tester.takeException(), isNull);
          await tester.drag(
            find.byType(CustomScrollView),
            const Offset(0, -400),
          );
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
        },
      );
    }
  }

  testWidgets(
    'ranking cards with long names, multiple subjects, and all four grade bands never overflow at 320px',
    (tester) async {
      tester.view.physicalSize = const Size(320, 900);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      final dense = Academy.fromJson({
        'id': 'dense-1',
        'name': '대치아주긴이름의종합영어수학과학국어논술전문어학원본관',
        'displayName': '대치아주긴이름의종합영어수학과학국어논술전문어학원본관',
        'regionId': 'daechi',
        'subjects': ['english', 'math', 'korean', 'science'],
        'gradeBands': ['elem_low', 'elem_high', 'middle', 'high'],
        'gradeBandsBySubject': {
          'english': ['elem_low', 'elem_high', 'middle', 'high'],
        },
        'score': {
          'total': 75.0,
          'reputation': 60.0,
          'momentum': 60.0,
          'transparency': 90.0,
          'selectivity': 70.0,
          'sampleSize': 42,
          'isRanked': true,
          'confidence': 'high',
        },
        'subjectScores': {
          'english': {
            'total': 75.0,
            'reputation': 60.0,
            'momentum': 60.0,
            'transparency': 90.0,
            'selectivity': 70.0,
            'sampleSize': 42,
            'isRanked': true,
            'confidence': 'high',
          },
        },
      });
      final synthetic = EduTreeData(
        meta: data.meta,
        regions: data.regions,
        tracks: const [],
        academies: [dense],
      );
      final container = ProviderContainer(
        overrides: [
          dataProvider.overrideWith((ref) async => synthetic),
          registryProvider.overrideWith((ref) async => []),
        ],
      );
      addTearDown(container.dispose);
      container.read(selectionProvider.notifier).setRegion('daechi');
      container.read(selectionProvider.notifier).setSubject('english');
      container.read(selectionProvider.notifier).setGradeBand('elem_high');
      await tester.pumpWidget(
        UncontrolledProviderScope(
          container: container,
          child: MaterialApp(
            theme: buildTheme(dark: true),
            home: const Scaffold(body: RankingPage()),
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      expect(find.byType(RankCard), findsOneWidget);
    },
  );
}
