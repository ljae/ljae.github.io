import '../../widgets/content_loading.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/brand.dart';
import '../../core/env.dart';
import '../feedback/parent_voice_page.dart';
import 'home_explore.dart';
import 'parent_opening.dart';
import '../../core/theme.dart';
import '../../data/repository.dart';
import '../../widgets/app_shell.dart';
import '../../widgets/common.dart';

class HomePage extends ConsumerStatefulWidget {
  const HomePage({super.key});

  @override
  ConsumerState<HomePage> createState() => _HomePageState();
}

class _HomePageState extends ConsumerState<HomePage> {
  final _exploreKey = GlobalKey();
  bool _explorePending = false;
  void _explore() {
    final target = _exploreKey.currentContext;
    if (target != null) {
      Scrollable.ensureVisible(target, alignment: 0, duration: Duration.zero);
    } else if (!_explorePending) {
      _explorePending = true;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('학원 목록을 불러오고 있어요. 준비되면 선택한 조건으로 이어집니다.')),
      );
    }
  }

  void _search() {
    if (_explorePending) {
      _explorePending = false;
      ScaffoldMessenger.of(context).hideCurrentSnackBar();
    }
    showSearch(context: context, delegate: AcademySearch());
  }

  @override
  Widget build(BuildContext context) {
    final selection = ref.watch(selectionProvider);
    final notifier = ref.read(selectionProvider.notifier);
    final text = Theme.of(context).textTheme;
    final dark = Theme.of(context).brightness == Brightness.dark;
    return ref
        .watch(dataProvider)
        .when(
          loading: () => Env.parentOpeningEnabled
              ? ListView(
                  children: [
                    ParentOpening(
                      onExplore: _explore,
                      onSearch: _search,
                      onOpenCalendar: () => context.go('/calendar'),
                    ),
                    const ContentLoading(),
                  ],
                )
              : const ContentLoading(),
          error: (e, _) => Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Text('학원 목록을 불러오지 못했습니다. 잠시 후 다시 시도해주세요.'),
                TextButton(
                  onPressed: () => ref.invalidate(dataProvider),
                  child: const Text('학원 목록 다시 불러오기'),
                ),
              ],
            ),
          ),
          data: (data) {
            if (_explorePending) {
              WidgetsBinding.instance.addPostFrameCallback((_) {
                if (!mounted || !_explorePending) return;
                _explorePending = false;
                ScaffoldMessenger.of(context).hideCurrentSnackBar();
                _explore();
              });
            }
            final pinned = MediaQuery.sizeOf(context).width >= 1000;
            final list = ListView(
              children: [
                if (Env.parentOpeningEnabled)
                  ParentOpening(
                    onExplore: _explore,
                    onSearch: _search,
                    generatedAt: data.meta.generatedAt,
                    academyCount:
                        data.meta.evaluatedCount + data.meta.registryCount > 0
                        ? data.meta.evaluatedCount + data.meta.registryCount
                        : data.academies.length,
                    onSelectRegion: (regionId) {
                      notifier.setRegion(regionId);
                      _explore();
                    },
                    onOpenCalendar: () => context.go('/calendar'),
                  ),
                HomeExplore(
                  key: _exploreKey,
                  data: data,
                  selection: selection,
                  notifier: notifier,
                  onSearch: _search,
                  pinnedFacets: pinned,
                ),
                ContentWidth(
                  child: Padding(
                    padding: const EdgeInsets.symmetric(vertical: 32),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const SizedBox(height: 24),
                        Wrap(
                          spacing: 12,
                          runSpacing: 12,
                          children: [
                            FilledButton.icon(
                              onPressed: () => context.go('/rank'),
                              icon: const Icon(Icons.search, size: 18),
                              label: const Text('조건에 맞는 학원 더 보기'),
                            ),
                            OutlinedButton.icon(
                              onPressed: () => context.go('/map'),
                              icon: const Icon(Icons.map_outlined, size: 18),
                              label: const Text('학군 지도 살펴보기'),
                            ),
                            TextButton(
                              onPressed: () => context.go('/tree'),
                              child: const Text('학년별 학습 경로 →'),
                            ),
                            TextButton(
                              onPressed: () => context.go('/calendar'),
                              child: const Text('학원 설명회·테스트 일정 →'),
                            ),
                          ],
                        ),
                        if (Env.parentVoiceEnabled) ...[
                          const SizedBox(height: 24),
                          const VoiceInvite(pageType: 'home'),
                        ],
                        const SizedBox(height: 36),
                        Container(
                          padding: const EdgeInsets.all(24),
                          decoration: BoxDecoration(
                            color: AppColors.canvasDeepOn(dark),
                            borderRadius: BorderRadius.circular(16),
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                '정보가 확실한 만큼만 보여드립니다.',
                                style: text.titleLarge,
                              ),
                              const SizedBox(height: 10),
                              Text(
                                '공식 등록 정보와 후기 분석을 구분합니다. 광고·중복 글과 지점이 불명확한 글을 걸러내고, 표본이 부족하면 순위를 매기지 않습니다.',
                                style: text.bodyMedium,
                              ),
                              const SizedBox(height: 8),
                              const MethodLink(),
                            ],
                          ),
                        ),
                        const SizedBox(height: 32),
                        const Divider(height: 1),
                        const SizedBox(height: 20),
                        Wrap(
                          spacing: 20,
                          runSpacing: 8,
                          crossAxisAlignment: WrapCrossAlignment.center,
                          children: [
                            Text(Brand.name, style: text.titleMedium),
                            TextButton(
                              onPressed: () => context.go('/board'),
                              child: const Text('의견 나누기'),
                            ),
                            TextButton(
                              onPressed: () =>
                                  launchUrl(Uri.base.resolve('openedu/')),
                              child: const Text('운영사 Open Edu'),
                            ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        Text(
                          '최종 데이터 업데이트 ${data.meta.generatedAt.split("T").first} (매일 자동 갱신) · 수업 시간표와 셔틀은 학원에 직접 확인해주세요.',
                          style: text.bodySmall,
                        ),
                        const SizedBox(height: 8),
                        Text(
                          '운영사 Open Edu는 영어 교육 사업을 함께 운영합니다. 영어 과목에는 이해상충 가능성이 있습니다.',
                          style: text.bodySmall,
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            );
            if (!pinned) return list;
            // 넓은 화면: 왼쪽 필터는 제자리, 목록만 스크롤한다.
            return Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SizedBox(
                  width: 260,
                  child: SingleChildScrollView(
                    child: ExploreFacets(
                      data: data,
                      selection: selection,
                      notifier: notifier,
                      sidebar: true,
                    ),
                  ),
                ),
                Expanded(
                  child: DecoratedBox(
                    decoration: const BoxDecoration(
                      border: Border(
                        left: BorderSide(color: AppColors.darkLine),
                      ),
                    ),
                    child: list,
                  ),
                ),
              ],
            );
          },
        );
  }
}

class MethodLink extends StatelessWidget {
  static const label = '산식 · 데이터 출처';
  const MethodLink({super.key});
  @override
  Widget build(BuildContext context) => TextButton(
    onPressed: () => context.go('/method'),
    child: const Text(label),
  );
}
