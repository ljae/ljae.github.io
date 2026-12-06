import 'dart:convert';
import 'dart:io';

import 'package:edutree/core/selection_route.dart';
import 'package:edutree/core/theme.dart';
import 'package:edutree/data/models.dart';
import 'package:edutree/data/repository.dart';
import 'package:edutree/features/home/home_page.dart';
import 'package:edutree/features/ranking/ranking_page.dart';
import 'package:edutree/widgets/app_shell.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

/// 왼쪽 필터를 누르면 주소의 ?region=… 이 바뀐다. 그 주소 변경을 새 화면으로
/// 보고 로딩을 띄우면 목록이 떨어졌다 붙으며 맨 위로 튄다(2026-12-06 신고:
/// '메뉴를 누르면 사이트 맨 위로 올라가 검색이 헷갈린다').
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

  for (final path in ['/', '/rank']) {
    testWidgets('changing a filter keeps the scroll position on $path', (
      tester,
    ) async {
      tester.view.physicalSize = const Size(1440, 900);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      final router = GoRouter(
        initialLocation: path,
        routes: [
          ShellRoute(
            builder: (_, _, child) => AppShell(child: child),
            routes: [
              GoRoute(
                path: '/',
                builder: (_, state) =>
                    SelectionRoute(uri: state.uri, child: const HomePage()),
              ),
              GoRoute(
                path: '/rank',
                builder: (_, state) =>
                    SelectionRoute(uri: state.uri, child: const RankingPage()),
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
            theme: buildTheme(dark: false),
            routerConfig: router,
          ),
        ),
      );
      await tester.pumpAndSettle();
      // 목록(가장 긴 스크롤)을 아래로 내린다.
      final list = find.byWidgetPredicate(
        (w) => w is Scrollable && w.axisDirection == AxisDirection.down,
      );
      ScrollPosition position() => tester
          .stateList<ScrollableState>(list)
          .map((s) => s.position)
          .reduce((a, b) => a.maxScrollExtent >= b.maxScrollExtent ? a : b);
      position().jumpTo(600);
      await tester.pumpAndSettle();
      expect(position().pixels, 600);

      await tester.tap(find.text('목동').first);
      await tester.pumpAndSettle();

      expect(container.read(selectionProvider).regionId, 'mokdong');
      expect(
        router.routeInformationProvider.value.uri.queryParameters['region'],
        'mokdong',
      );
      expect(
        position().pixels,
        greaterThan(0),
        reason: 'filter tap must not jump to the top',
      );
      expect(tester.takeException(), isNull);
    });
  }
}
