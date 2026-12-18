import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

import 'package:edutree/core/theme.dart';
import 'package:edutree/data/academy_calendar.dart';
import 'package:edutree/data/models.dart';
import 'package:edutree/data/repository.dart';
import 'package:edutree/features/academy/academy_page.dart';
import 'package:edutree/features/calendar/calendar_page.dart';
import 'package:edutree/features/home/home_page.dart';
import 'package:edutree/features/ranking/ranking_page.dart';
import 'package:edutree/widgets/app_shell.dart';

EduTreeData _loadLiveData() {
  dynamic read(String name) =>
      jsonDecode(File('assets/data/$name.json').readAsStringSync());
  return EduTreeData(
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
}

EduTreeData _buildStressData(EduTreeData live) {
  Map<String, dynamic> denseAcademy(String id, int rank, String regionId) => {
    'id': id,
    'name': '대치아주긴이름의종합영어수학과학국어논술사고력전문어학원본관$rank',
    'displayName': '대치아주긴이름의종합영어수학과학국어논술사고력전문어학원본관$rank',
    'regionId': regionId,
    'dong': '대치동',
    'address': '서울특별시 강남구 도곡로 아주긴상세도로명주소 123-45 교육빌딩 2층 3층 4층 전관',
    'tel': '02-555-1234',
    'homepage': 'https://example.com/very-long-academy-path',
    'subjects': ['english', 'math', 'korean', 'science'],
    'gradeBands': ['elem_low', 'elem_high', 'middle', 'high'],
    'gradeBandsBySubject': {
      'english': ['elem_low', 'elem_high', 'middle', 'high'],
      'math': ['elem_low', 'elem_high', 'middle', 'high'],
    },
    'gradeTarget': {
      'bandBasis': {
        'english': {
          'elem_low': 'reviews',
          'elem_high': 'reviews',
          'middle': 'curated',
          'high': 'registered',
        },
        'math': {
          'elem_low': 'registered',
          'elem_high': 'registered',
          'middle': 'registered',
          'high': 'registered',
        },
      },
    },
    'score': {
      'total': 78.5 - rank,
      'reputation': 65.0,
      'momentum': 62.0,
      'transparency': 92.0,
      'selectivity': 74.0,
      'sampleSize': 128,
      'isRanked': true,
      'confidence': 'high',
    },
    'subjectScores': {
      'english': {
        'total': 78.5 - rank,
        'reputation': 65.0,
        'momentum': 62.0,
        'transparency': 92.0,
        'selectivity': 74.0,
        'sampleSize': 128,
        'isRanked': true,
        'confidence': 'high',
      },
      'math': {
        'total': 76.0 - rank,
        'reputation': 64.0,
        'momentum': 60.0,
        'transparency': 90.0,
        'selectivity': 70.0,
        'sampleSize': 96,
        'isRanked': true,
        'confidence': 'high',
      },
    },
    'profile': {
      'oneLiner':
          '레벨테스트 상 · 과제량 많음 · 대형 반 수업 · 주 3회 정규반과 첨삭 보강 운영',
      'summary':
          '후기에서 레벨테스트 난이도와 주간 과제량이 자주 언급되며 학년별 반 편성이 세분화되어 있다는 의견이 반복됩니다.',
    },
  };

  return EduTreeData(
    meta: live.meta,
    regions: live.regions,
    tracks: live.tracks,
    academies: [
      for (var i = 1; i <= 6; i++)
        Academy.fromJson(denseAcademy('stress-$i', i, 'daechi')),
    ],
  );
}

String _stressCalendarJson() => jsonEncode({
  'generatedAt': '2026-12-17T00:00:00Z',
  'events': [
    {
      'title':
          '2027학년도 초등·중등·고등 대치동 영어·수학·과학 통합 겨울방학 특강 및 입학 레벨테스트 대규모 학부모 설명회 안내',
      'url': 'https://example.com/calendar/1',
      'postedAt': '2026-12-16',
      'kind': 'session',
      'source': 'homepage',
      'dates': ['2026-12-18', '2026-12-20'],
      'bands': ['elem_low', 'elem_high', 'middle', 'high'],
      'regions': ['daechi'],
      'label': '아주긴이름학원 설명회',
    },
    {
      'title': '예비중1·초6 겨울학기 신규생 진단평가 및 반배치고사 접수 마감 안내',
      'url': 'https://example.com/calendar/2',
      'postedAt': '2026-12-16',
      'kind': 'test',
      'source': 'blog',
      'dates': ['2026-12-18', '2026-12-22'],
      'bands': ['elem_high', 'middle'],
      'regions': ['daechi'],
      'label': '진단평가 테스트',
    },
    {
      'title': '1월 정규반 개강 및 특강 시간표 공지',
      'url': 'https://example.com/calendar/3',
      'postedAt': '2026-12-16',
      'kind': 'open',
      'source': 'news',
      'dates': ['2027-01-04'],
      'bands': ['elem_low', 'elem_high', 'middle', 'high'],
      'regions': ['daechi'],
      'label': '정규반 개강',
    },
  ],
});

void main() {
  final liveData = _loadLiveData();
  final stressData = _buildStressData(liveData);

  for (final dark in [false, true]) {
    testWidgets(
      'core screens survive 320px + 1.5x text scale with dense synthetic data (dark=$dark)',
      (tester) async {
        tester.view.physicalSize = const Size(320, 900);
        tester.view.devicePixelRatio = 1;
        addTearDown(tester.view.reset);

        final router = GoRouter(
          routes: [
            ShellRoute(
              builder: (_, _, child) => AppShell(child: child),
              routes: [
                GoRoute(
                  path: '/',
                  pageBuilder: (_, _) =>
                      const NoTransitionPage(child: HomePage()),
                ),
                GoRoute(
                  path: '/rank',
                  pageBuilder: (_, _) =>
                      const NoTransitionPage(child: RankingPage()),
                ),
                GoRoute(
                  path: '/academy/:id',
                  pageBuilder: (_, s) => NoTransitionPage(
                    child: AcademyPage(academyId: s.pathParameters['id']!),
                  ),
                ),
                GoRoute(
                  path: '/calendar',
                  pageBuilder: (_, _) =>
                      const NoTransitionPage(child: CalendarPage()),
                ),
              ],
            ),
          ],
        );
        addTearDown(router.dispose);

        final container = ProviderContainer(
          overrides: [
            dataProvider.overrideWith((ref) async => stressData),
            registryProvider.overrideWith((ref) async => []),
            calendarSourceProvider.overrideWithValue(
              () async => _stressCalendarJson(),
            ),
            calendarTodayProvider.overrideWithValue(DateTime.utc(2026, 12, 17)),
          ],
        );
        addTearDown(container.dispose);

        await tester.pumpWidget(
          UncontrolledProviderScope(
            container: container,
            child: MaterialApp.router(
              theme: buildTheme(dark: dark),
              routerConfig: router,
              builder: (context, child) => MediaQuery(
                data: MediaQuery.of(
                  context,
                ).copyWith(textScaler: const TextScaler.linear(1.5)),
                child: child!,
              ),
            ),
          ),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        // Ranking page with dense cards + scrolling.
        container.read(selectionProvider.notifier).setRegion('daechi');
        container.read(selectionProvider.notifier).setSubject('english');
        router.go('/rank');
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        await tester.drag(
          find.byType(CustomScrollView).first,
          const Offset(0, -500),
        );
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        // Academy detail page with long metadata + scrolling.
        router.go('/academy/stress-1');
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        expect(find.text('비교 담기'), findsNothing);
        expect(find.text('교습비'), findsNothing);
        expect(find.textContaining('업데이트'), findsWidgets);
        await tester.drag(find.byType(ListView).first, const Offset(0, -600));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);

        // Calendar page with dense events + scrolling.
        router.go('/calendar');
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
        await tester.drag(find.byType(ListView).first, const Offset(0, -600));
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull);
      },
    );
  }

  testWidgets(
    'live data ranking renders without overflow across all regions and subjects at 320px',
    (tester) async {
      tester.view.physicalSize = const Size(320, 900);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);

      final router = GoRouter(
        initialLocation: '/rank',
        routes: [
          ShellRoute(
            builder: (_, _, child) => AppShell(child: child),
            routes: [
              GoRoute(path: '/rank', builder: (_, _) => const RankingPage()),
            ],
          ),
        ],
      );
      addTearDown(router.dispose);

      final container = ProviderContainer(
        overrides: [
          dataProvider.overrideWith((ref) async => liveData),
          registryProvider.overrideWith((ref) async => []),
        ],
      );
      addTearDown(container.dispose);

      await tester.pumpWidget(
        UncontrolledProviderScope(
          container: container,
          child: MaterialApp.router(
            theme: buildTheme(dark: false),
            routerConfig: router,
          ),
        ),
      );
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);

      const regions = ['daechi', 'mokdong', 'banpo', 'jamsil'];
      const subjects = ['math', 'english', 'korean', 'science', 'arts', 'etc'];

      for (final region in regions) {
        container.read(selectionProvider.notifier).setRegion(region);
        for (final subject in subjects) {
          container.read(selectionProvider.notifier).setSubject(subject);
          await tester.pumpAndSettle();
          expect(
            tester.takeException(),
            isNull,
            reason: 'Overflow on live data for region=$region subject=$subject',
          );
          final scrollable = find.byType(CustomScrollView);
          if (scrollable.evaluate().isNotEmpty) {
            await tester.drag(scrollable.first, const Offset(0, -350));
            await tester.pumpAndSettle();
            expect(
              tester.takeException(),
              isNull,
              reason:
                  'Scroll overflow on live data for region=$region subject=$subject',
            );
          }
        }
      }
    },
  );

  test(
    'feature pages do not use fixed mainAxisExtent SliverGrid delegates for dynamic cards',
    () {
      final featuresDir = Directory('lib/features');
      final violations = <String>[];
      final gridDelegate = RegExp(
        r'SliverGridDelegateWith(?:FixedCrossAxisCount|MaxCrossAxisExtent)',
      );
      final fixedExtent = RegExp(r'\bmainAxisExtent\s*:');

      for (final entity in featuresDir.listSync(recursive: true)) {
        if (entity is! File || !entity.path.endsWith('.dart')) continue;
        final src = entity.readAsStringSync();
        if (gridDelegate.hasMatch(src) && fixedExtent.hasMatch(src)) {
          violations.add(entity.path);
        }
      }

      expect(
        violations,
        isEmpty,
        reason:
            'Fixed mainAxisExtent SliverGrids overflow on narrow viewports '
            'when nightly data grows (2026-12-17 deploy outage). '
            'Use a row-based SliverList with IntrinsicHeight or natural-height columns instead.',
      );
    },
  );
}
