import '../../widgets/content_loading.dart';
import '../../widgets/ranking_data_notice.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/theme.dart';
import '../../data/models.dart';
import '../../data/repository.dart';
import '../../data/source_notes.dart';
import '../home/home_explore.dart';
import '../../widgets/common.dart';

class RankingPage extends ConsumerStatefulWidget {
  const RankingPage({super.key});

  @override
  ConsumerState<RankingPage> createState() => _RankingPageState();
}

/// 정렬 기준. 트리스코어가 기본이고, 나머지는 보조 축이다.
enum _Sort { score, selectivity, positive, sample }

class _RankingPageState extends ConsumerState<RankingPage> {
  /// 학술 과목인가. 정의는 `models.academicSubjects` 하나뿐이다 —
  /// 여기 따로 두면 과목이 늘 때 한쪽만 고치게 된다.
  static bool _isAcademic(String s) => isAcademicSubject(s);
  _Sort _sort = _Sort.score;
  String _query = '';
  bool _onlyVerified = false; // 공식 검증(NEIS 대조) 학원만

  @override
  Widget build(BuildContext context) {
    final async = ref.watch(dataProvider);
    final sel = ref.watch(selectionProvider);
    final subject = sel.subject;

    return async.when(
      loading: () => const ContentLoading(),
      error: (e, _) => Center(child: Text('데이터를 불러오지 못했습니다\n$e')),
      data: (data) {
        final sourceGroups = ref.watch(sourceNotesProvider).value ?? const [];
        final demandNotes = <String, String>{};
        for (final group in sourceGroups) {
          final academy = data.academyById[group.academyId];
          if (academy == null || academy.regionId != sel.regionId) continue;
          final note = group.notes
              .where((n) => n.topic == '학부모 선호·진입경쟁' && n.supports(subject))
              .firstOrNull;
          final admission = group.notes
              .where((n) => n.topic == '입학·레벨테스트' && n.supports(subject))
              .firstOrNull;
          if (note == null && admission == null) continue;
          final sample = academy.scoreFor(subject).sampleSize;
          demandNotes[academy.id] = [
            if (admission != null) admission.shortSummary ?? admission.title,
            if (note != null) note.shortSummary ?? note.title,
            '자체 후기 표본 $sample건 · 점수 순위 미산정',
          ].join(' · ');
        }
        var ranked = data.ranking(
          regionId: sel.regionId,
          subject: subject,
          gradeBand: sel.gradeBand, // 헤더 선택기와 연동
        );
        // 미확인 학원도 선택한 학년의 후보로 보여주되, 확인된 학원과
        // 같은 순위를 부여하지 않는다. 근거가 들어오면 자동으로 위 목록으로 이동한다.
        ranked = ranked
            .where((a) => a.bandsForSubject(subject).isNotEmpty)
            .toList();
        // 상세 필터. 정렬을 바꿔도 순위 숫자는 트리스코어 순위 그대로다 —
        // 정렬은 보는 방법이지 등수를 다시 매기는 것이 아니다.
        final rankOf = <String, int>{};
        for (final a in ranked.where((a) => a.scoreFor(subject).isRanked)) {
          rankOf[a.id] = rankOf.length + 1;
        }
        bool matches(Academy a) =>
            (!_onlyVerified || a.isVerified) &&
            (_query.isEmpty ||
                [
                  a.name,
                  a.displayName,
                  ...a.aliases,
                  a.address ?? '',
                ].any((v) => v.toLowerCase().contains(_query)));
        ranked = ranked.where(matches).toList();
        final sort = !_isAcademic(subject) && _sort == _Sort.selectivity
            ? _Sort.score
            : _sort;
        switch (sort) {
          case _Sort.score:
            break;
          case _Sort.positive:
            ranked.sort(
              (a, b) => (b.scoreFor(subject).positiveRate ?? -1).compareTo(
                a.scoreFor(subject).positiveRate ?? -1,
              ),
            );
          case _Sort.sample:
            ranked.sort(
              (a, b) => b
                  .scoreFor(subject)
                  .sampleSize
                  .compareTo(a.scoreFor(subject).sampleSize),
            );
          case _Sort.selectivity:
            ranked.sort(
              (a, b) => (b.scoreFor(subject).selectivity ?? -1).compareTo(
                a.scoreFor(subject).selectivity ?? -1,
              ),
            );
        }
        final unranked = data
            .unscored(sel.regionId, subject: subject, gradeBand: sel.gradeBand)
            .where((a) => a.bandsForSubject(subject).isNotEmpty)
            .where(matches)
            .toList();
        final unknown = data
            .unconfirmedGrades(regionId: sel.regionId, subject: subject)
            .where(matches)
            .toList();
        // 미확인은 '근거 없음' 이 아니다. 표본이 얼마나 있는지 함께 적는다.
        final unknownNotes = {
          for (final a in unknown)
            a.id: a.scoreFor(subject).sampleSize > 0
                ? '표본 ${a.scoreFor(subject).sampleSize}건 · 대상 학년 미확인'
                : '대상 학년 미확인',
        };
        final registryAsync = ref.watch(registryProvider);
        final registry = registryAsync.value ?? const <RegistryEntry>[];
        bool matchesRegistry(RegistryEntry r) =>
            (!_onlyVerified || r.isVerified) &&
            (_query.isEmpty ||
                r.matchesQuery(_query) ||
                (r.address ?? '').toLowerCase().contains(_query));
        final listed = data
            .registryMatches(
              registry,
              regionId: sel.regionId,
              subject: subject,
              gradeBand: sel.gradeBand,
            )
            .where(matchesRegistry)
            .toList();
        final unknownListed = data
            .registryMatches(
              registry,
              regionId: sel.regionId,
              subject: subject,
              unknownGradeOnly: true,
            )
            .where(matchesRegistry)
            .toList();
        final unscoredHits = [
          ...unranked.map(SearchHit.scored),
          ...listed.map(SearchHit.listed),
        ];
        final unknownHits = [
          ...unknown.map(SearchHit.scored),
          ...unknownListed.map(SearchHit.listed),
        ];
        final total = ranked.length + unscoredHits.length + unknownHits.length;
        final region = data.regionById[sel.regionId];
        final text = Theme.of(context).textTheme;

        final regionLabel = region?.nameKo ?? '전체 학군';
        final notifier = ref.read(selectionProvider.notifier);
        final width = MediaQuery.sizeOf(context).width;
        final wide = width >= 1000;
        final pad = width < 640 ? 16.0 : 40.0;
        // 비학술 과목에는 진입난이도가 없다. 그 정렬을 고른 채 과목을 바꾸면
        // 기본 정렬로 본다.
        final sorts = [
          (_Sort.score, '순위순'),
          if (_isAcademic(subject)) (_Sort.selectivity, '진입난이도순'),
          (_Sort.positive, '긍정률순'),
          (_Sort.sample, '근거 많은 순'),
        ];
        // 랭킹은 100곳이 넘는다. 보이는 행만 만든다(SliverList of lazy rows).
        // 고정 mainAxisExtent(SliverGrid)는 320/375px에서 학원명 2줄 + 학년 칩 2~3줄이
        // 겹칠 때 하단 RenderFlex 오버플로를 낸다. 행 단위 SliverList로 각 카드가
        // 자기 내용 높이를 자연스럽게 쓰도록 둔다.
        final scroll = CustomScrollView(
          slivers: [
            SliverToBoxAdapter(
              child: Padding(
                padding: EdgeInsets.fromLTRB(pad, wide ? 32 : 16, pad, 0),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (!wide) ...[
                      ExploreFacets(
                        data: data,
                        selection: sel,
                        notifier: notifier,
                        sidebar: false,
                      ),
                      const SizedBox(height: 16),
                    ],
                    Text(
                      '$regionLabel · ${gradeBandNames[sel.gradeBand] ?? ''} · ${subjectNames[subject] ?? ''}',
                      style: text.headlineSmall?.copyWith(
                        fontWeight: FontWeight.w800,
                        letterSpacing: -0.8,
                      ),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      '선택한 학군·과목·학년의 학원을 보여줍니다. 과목을 고르지 않은 전체 순위는 두지 않습니다 — 수학 학원과 미술 학원을 한 줄에 세우면 그 순위가 무엇을 뜻하는지 설명할 수 없습니다.',
                      style: text.bodySmall,
                    ),
                    const SizedBox(height: 12),
                    RankingDataNotice(generatedAt: data.meta.generatedAt),
                    const SizedBox(height: 8),
                    ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 560),
                      child: TextField(
                        onChanged: (value) =>
                            setState(() => _query = value.trim().toLowerCase()),
                        decoration: InputDecoration(
                          hintText: '이 목록에서 학원 이름·별칭·도로명 찾기',
                          prefixIcon: const Icon(Icons.search),
                          filled: true,
                          fillColor: const Color(0xFF1C1F26),
                          isDense: true,
                          border: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(999),
                            borderSide: BorderSide.none,
                          ),
                          enabledBorder: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(999),
                            borderSide: BorderSide.none,
                          ),
                          focusedBorder: OutlineInputBorder(
                            borderRadius: BorderRadius.circular(999),
                            borderSide: BorderSide(
                              color: AppColors.accentOn(true),
                            ),
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(height: 18),
                    Wrap(
                      spacing: 18,
                      runSpacing: 6,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        for (final (s, label) in sorts)
                          _SortTab(
                            label: label,
                            selected: sort == s,
                            onTap: () => setState(() => _sort = s),
                          ),
                        _VerifiedToggle(
                          selected: _onlyVerified,
                          onTap: () =>
                              setState(() => _onlyVerified = !_onlyVerified),
                        ),
                      ],
                    ),
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        Expanded(
                          child: Text(
                            '총 $total곳 · 순위 대상 ${ranked.where((a) => a.scoreFor(subject).isRanked).length}곳 · 대상 학년 미확인 ${unknownHits.length}곳',
                            style: text.bodySmall,
                          ),
                        ),
                        TextButton(
                          onPressed: () => context.go('/method'),
                          child: const Text('평가 기준'),
                        ),
                      ],
                    ),
                    const SizedBox(height: 16),
                  ],
                ),
              ),
            ),
            if (total == 0 &&
                !registryAsync.isLoading &&
                !registryAsync.hasError)
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.symmetric(vertical: AppSpace.xl),
                  child: Center(
                    child: Text(
                      '조건에 맞는 분석 결과가 없습니다.\n검색어나 필터를 바꿔보세요.',
                      style: text.bodyMedium,
                      textAlign: TextAlign.center,
                    ),
                  ),
                ),
              ),
            if (ranked.isNotEmpty)
              SliverPadding(
                padding: EdgeInsets.symmetric(horizontal: pad),
                sliver: SliverLayoutBuilder(
                  builder: (context, c) {
                    final w = c.crossAxisExtent;
                    final columns = w >= 1000
                        ? 4
                        : w >= 700
                        ? 3
                        : 2;
                    final gap = w < 500 ? 12.0 : 22.0;
                    final rowCount = (ranked.length + columns - 1) ~/ columns;
                    return SliverList(
                      delegate: SliverChildBuilderDelegate(
                        childCount: rowCount,
                        (context, rowIndex) {
                          final start = rowIndex * columns;
                          return Padding(
                            padding: EdgeInsets.only(
                              bottom: rowIndex == rowCount - 1 ? 0 : 26,
                            ),
                            child: Row(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                for (var col = 0; col < columns; col++) ...[
                                  if (col > 0) SizedBox(width: gap),
                                  Expanded(
                                    child: start + col < ranked.length
                                        ? () {
                                            final academy = ranked[start + col];
                                            return RankCard(
                                              key: ValueKey(academy.id),
                                              academy: academy,
                                              subject: subject,
                                              rank: rankOf[academy.id],
                                              regionLabel: regionLabel,
                                              note: academy
                                                      .scoreFor(subject)
                                                      .isRanked
                                                  ? null
                                                  : demandNotes[academy.id],
                                            );
                                          }()
                                        : const SizedBox.shrink(),
                                  ),
                                ],
                              ],
                            ),
                          );
                        },
                      ),
                    );
                  },
                ),
              ),
            if (unscoredHits.isNotEmpty) ...[
              _listHeader(
                '함께 살펴볼 학원 · ${unscoredHits.length}곳',
                '선택한 학년의 등록 정보가 있는 학원입니다. 분석 근거 수집 중이거나 순위 대상이 아닌 곳도 포함합니다.',
              ),
              _academyLinks(unscoredHits, listed, notes: demandNotes),
            ],
            if (unknownHits.isNotEmpty) ...[
              _listHeader(
                '대상 학년 미확인 · ${unknownHits.length}곳',
                '선택한 학년의 후보입니다. 학원에 대상 학년을 확인하면 학년별 순위에 반영됩니다.',
              ),
              _academyLinks(unknownHits, unknownListed, notes: unknownNotes),
            ],
            if (registryAsync.isLoading)
              const SliverToBoxAdapter(
                child: ContentWidth(
                  child: Padding(
                    padding: EdgeInsets.all(AppSpace.md),
                    child: Text('등록부 학원을 불러오는 중입니다.'),
                  ),
                ),
              ),
            if (registryAsync.hasError)
              SliverToBoxAdapter(
                child: ContentWidth(
                  child: TextButton.icon(
                    onPressed: () => ref.invalidate(registryProvider),
                    icon: const Icon(Icons.refresh),
                    label: const Text('등록부를 불러오지 못했습니다. 다시 시도'),
                  ),
                ),
              ),
            const SliverToBoxAdapter(child: SizedBox(height: 48)),
          ],
        );
        if (!wide) return scroll;
        // 넓은 화면: 왼쪽 필터는 제자리에 두고 목록만 스크롤한다.
        return Row(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            SizedBox(
              width: 260,
              child: SingleChildScrollView(
                child: ExploreFacets(
                  data: data,
                  selection: sel,
                  notifier: notifier,
                  sidebar: true,
                ),
              ),
            ),
            Expanded(
              child: DecoratedBox(
                decoration: const BoxDecoration(
                  border: Border(left: BorderSide(color: AppColors.darkLine)),
                ),
                child: scroll,
              ),
            ),
          ],
        );
      },
    );
  }

  Widget _listHeader(String title, String subtitle) => SliverToBoxAdapter(
    child: ContentWidth(
      child: Padding(
        padding: const EdgeInsets.only(top: AppSpace.xl, bottom: AppSpace.sm),
        child: SectionHeader(title, subtitle: subtitle),
      ),
    ),
  );

  Widget _academyLinks(
    List<SearchHit> hits,
    List<RegistryEntry> registry, {
    Map<String, String> notes = const {},
  }) {
    final reasons = {for (final r in registry) r.id: r.notRanked};
    return SliverList.builder(
      itemCount: hits.length,
      itemBuilder: (context, index) {
        final hit = hits[index];
        return ContentWidth(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              ListTile(
                key: ValueKey(hit.id),
                title: Text(hit.name),
                subtitle: Text(
                  notes[hit.id] ??
                      reasons[hit.id] ??
                      (hit.evaluated ? '학원 정보 보기' : '등록 정보 보기'),
                ),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => context.go('/academy/${hit.id}'),
              ),
            ],
          ),
        );
      },
    );
  }
}

class _SortTab extends StatelessWidget {
  final String label;
  final bool selected;
  final VoidCallback onTap;
  const _SortTab({
    required this.label,
    required this.selected,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) => Semantics(
    selected: selected,
    button: true,
    child: InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: Text(
          label,
          style: TextStyle(
            fontSize: 14.5,
            fontWeight: FontWeight.w800,
            color: selected ? AppColors.inkOn(true) : const Color(0xFF5D626D),
          ),
        ),
      ),
    ),
  );
}

/// 공식 검증(NEIS 대조) 학원만 보기. 정렬 줄 끝의 알약 하나.
class _VerifiedToggle extends StatelessWidget {
  final bool selected;
  final VoidCallback onTap;
  const _VerifiedToggle({required this.selected, required this.onTap});

  @override
  Widget build(BuildContext context) => Semantics(
    selected: selected,
    button: true,
    child: Material(
      color: selected ? AppColors.inkOn(true) : const Color(0xFF1C1F26),
      shape: const StadiumBorder(),
      child: InkWell(
        customBorder: const StadiumBorder(),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 7),
          child: Text(
            selected ? '✓ 공시 확인' : '공시 확인',
            style: TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w700,
              color: selected ? Colors.black : AppColors.inkOn(true),
            ),
          ),
        ),
      ),
    ),
  );
}
