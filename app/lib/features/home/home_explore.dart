import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

import '../../core/theme.dart';
import '../../data/models.dart';
import '../../data/repository.dart';
import '../../widgets/academy_mark.dart';

/// 첫 화면의 탐색판 — 왼쪽 필터 + 카드 격자. 정적 /explore/ 와 같은 얼굴이다.
///
/// 순위 숫자는 랭킹 화면과 같은 규칙으로 센다: 조건에 맞는 목록에서
/// '표본 충분'(isRanked) 학원만 차례로 1, 2, 3 … 표본 부족은 등수 대신 '—'.
/// 정렬은 보는 방법이지 등수를 다시 매기는 것이 아니다.
class HomeExplore extends StatefulWidget {
  final EduTreeData data;
  final Selection selection;
  final SelectionNotifier notifier;
  final VoidCallback onSearch;

  /// 필터가 바깥(왼쪽 고정 열)에 있다. 이때는 칩·사이드바를 그리지 않는다.
  final bool pinnedFacets;
  const HomeExplore({
    super.key,
    required this.data,
    required this.selection,
    required this.notifier,
    required this.onSearch,
    this.pinnedFacets = false,
  });

  @override
  State<HomeExplore> createState() => _HomeExploreState();
}

enum _Sort { rank, sample, name }

class _HomeExploreState extends State<HomeExplore> {
  _Sort _sort = _Sort.rank;
  static const _shown = 12;

  @override
  Widget build(BuildContext context) {
    final sel = widget.selection;
    final data = widget.data;
    final rows = data.ranking(
      regionId: sel.regionId,
      subject: sel.subject,
      gradeBand: sel.gradeBand,
    );
    final rankOf = <String, int>{};
    for (final a in rows.where((a) => a.scoreFor(sel.subject).isRanked)) {
      rankOf[a.id] = rankOf.length + 1;
    }
    final sorted = [...rows];
    if (_sort == _Sort.sample) {
      sorted.sort(
        (a, b) => b
            .scoreFor(sel.subject)
            .sampleSize
            .compareTo(a.scoreFor(sel.subject).sampleSize),
      );
    } else if (_sort == _Sort.name) {
      sorted.sort((a, b) => a.displayName.compareTo(b.displayName));
    }
    final region = data.regionById[sel.regionId]?.nameKo ?? '전체 학군';
    final thick = [...rows]
      ..sort(
        (a, b) => b
            .scoreFor(sel.subject)
            .sampleSize
            .compareTo(a.scoreFor(sel.subject).sampleSize),
      );

    final groups = _exploreFacetGroups(data, sel, widget.notifier);

    return LayoutBuilder(
      builder: (context, c) {
        final wide = c.maxWidth >= (widget.pinnedFacets ? 740 : 1000);
        final pad = c.maxWidth < 640 ? 16.0 : 40.0;
        final main = Padding(
          padding: EdgeInsets.fromLTRB(pad, wide ? 32 : 20, pad, 0),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _Hero(
                onSearch: widget.onSearch,
                top: wide ? thick.take(5).toList() : const [],
                subject: sel.subject,
              ),
              const SizedBox(height: 28),
              Wrap(
                crossAxisAlignment: WrapCrossAlignment.center,
                spacing: 18,
                runSpacing: 6,
                children: [
                  Text(
                    '$region · ${gradeBandNames[sel.gradeBand] ?? ''} · ${subjectNames[sel.subject] ?? ''}',
                    style: Theme.of(context).textTheme.titleLarge?.copyWith(
                      fontWeight: FontWeight.w800,
                      letterSpacing: -0.6,
                    ),
                  ),
                  for (final (s, label) in const [
                    (_Sort.rank, '순위순'),
                    (_Sort.sample, '후기 많은 순'),
                    (_Sort.name, '이름순'),
                  ])
                    _SortTab(
                      label: label,
                      selected: _sort == s,
                      onTap: () => setState(() => _sort = s),
                    ),
                ],
              ),
              const SizedBox(height: 6),
              Text(
                '${rows.length}곳 · 순위는 공개된 글의 분석 결과(추정 지표)이며 추천이 아닙니다.',
                style: Theme.of(context).textTheme.bodySmall,
              ),
              const SizedBox(height: 20),
              if (rows.isEmpty)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 40),
                  child: Text('이 조건의 분석 근거를 모으고 있습니다. 전체 보기에서 등록된 학원도 확인해보세요.'),
                )
              else
                _Grid(
                  academies: sorted.take(_shown).toList(),
                  subject: sel.subject,
                  rankOf: rankOf,
                  regionLabel: region,
                ),
              const SizedBox(height: 24),
              if (rows.length > _shown)
                _PillButton(
                  label: '${rows.length}곳 전체 보기 →',
                  onTap: () => context.go('/rank'),
                ),
            ],
          ),
        );
        // 넓은 화면에서는 필터를 페이지(HomePage)가 왼쪽에 고정해 둔다 —
        // 목록과 함께 스크롤되면 아래에서 조건을 바꿀 수 없다.
        if (widget.pinnedFacets) return main;
        if (!wide) {
          return Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Padding(
                padding: EdgeInsets.fromLTRB(pad, 16, pad, 0),
                child: _FacetChips(groups: groups),
              ),
              main,
            ],
          );
        }
        // 계선은 본문 쪽 왼쪽에 긋는다. 본문이 사이드바보다 늘 길어서 끝까지 내려간다
        // (IntrinsicHeight 는 안의 LayoutBuilder 와 함께 못 쓴다).
        return Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SizedBox(width: 260, child: _FacetSidebar(groups: groups)),
            Expanded(
              child: DecoratedBox(
                decoration: const BoxDecoration(
                  border: Border(left: BorderSide(color: AppColors.darkLine)),
                ),
                child: main,
              ),
            ),
          ],
        );
      },
    );
  }
}

class _FacetGroup {
  final String title;
  final List<_FacetOption> options;
  const _FacetGroup(this.title, this.options);
}

class _FacetOption {
  final String label;
  final int count;
  final bool selected;
  final VoidCallback onTap;
  const _FacetOption(this.label, this.count, this.selected, this.onTap);
}

class _FacetSidebar extends StatelessWidget {
  final List<_FacetGroup> groups;
  const _FacetSidebar({required this.groups});

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.fromLTRB(40, 32, 24, 40),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          for (final g in groups) ...[
            Text(
              g.title,
              style: text.labelMedium?.copyWith(color: AppColors.mutedOn(true)),
            ),
            const SizedBox(height: 8),
            for (final o in g.options) _FacetRow(option: o),
            const SizedBox(height: 22),
          ],
          Text('숫자는 다른 조건을 그대로 두고 고를 때의 학원 수입니다.', style: text.bodySmall),
        ],
      ),
    );
  }
}

class _FacetRow extends StatelessWidget {
  final _FacetOption option;
  const _FacetRow({required this.option});

  @override
  Widget build(BuildContext context) {
    final o = option;
    final accent = AppColors.accentOn(true);
    return Semantics(
      selected: o.selected,
      button: true,
      child: InkWell(
        onTap: o.onTap,
        borderRadius: BorderRadius.circular(8),
        child: SizedBox(
          height: 38,
          child: Row(
            children: [
              Container(
                width: 20,
                height: 20,
                decoration: BoxDecoration(
                  color: o.selected ? accent : Colors.transparent,
                  borderRadius: BorderRadius.circular(6),
                  border: Border.all(
                    color: o.selected ? accent : const Color(0xFF3A3F4A),
                    width: 1.5,
                  ),
                ),
                child: o.selected
                    ? const Icon(Icons.check, size: 14, color: Colors.black)
                    : null,
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Text(
                  o.label,
                  style: TextStyle(
                    fontSize: 14.5,
                    fontWeight: FontWeight.w600,
                    color: o.count == 0 && !o.selected
                        ? AppColors.mutedOn(true)
                        : AppColors.inkOn(true),
                  ),
                ),
              ),
              Text(
                '${o.count}',
                style: TextStyle(
                  fontSize: 12.5,
                  color: AppColors.mutedOn(true),
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _FacetChips extends StatelessWidget {
  final List<_FacetGroup> groups;
  const _FacetChips({required this.groups});

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      for (final g in groups)
        Padding(
          padding: const EdgeInsets.only(bottom: 8),
          child: SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            child: Row(
              children: [
                for (final o in g.options)
                  Padding(
                    padding: const EdgeInsets.only(right: 6),
                    child: _Chip(option: o),
                  ),
              ],
            ),
          ),
        ),
    ],
  );
}

class _Chip extends StatelessWidget {
  final _FacetOption option;
  const _Chip({required this.option});

  @override
  Widget build(BuildContext context) {
    final o = option;
    final fg = o.selected ? Colors.black : AppColors.inkOn(true);
    return Semantics(
      selected: o.selected,
      button: true,
      child: Material(
        color: o.selected ? AppColors.inkOn(true) : const Color(0xFF1C1F26),
        shape: const StadiumBorder(),
        child: InkWell(
          customBorder: const StadiumBorder(),
          onTap: o.onTap,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 13, vertical: 8),
            child: Text.rich(
              TextSpan(
                children: [
                  TextSpan(
                    text: o.label,
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w700,
                      color: fg,
                    ),
                  ),
                  TextSpan(
                    text: '  ${o.count}',
                    style: TextStyle(
                      fontSize: 11.5,
                      color: o.selected
                          ? Colors.black54
                          : AppColors.mutedOn(true),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _Hero extends StatelessWidget {
  final VoidCallback onSearch;
  final List<Academy> top;
  final String subject;
  const _Hero({
    required this.onSearch,
    required this.top,
    required this.subject,
  });

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final narrow = MediaQuery.sizeOf(context).width < 600;
    final intro = Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          '대치 · 목동 · 반포 · 잠실',
          style: text.labelLarge?.copyWith(color: AppColors.accentOn(true)),
        ),
        const SizedBox(height: 10),
        Text(
          '좋은 학원보다,\n우리 아이에게 맞는 학원.',
          style: text.displayMedium?.copyWith(
            fontSize: narrow ? 28 : 40,
            height: 1.25,
            letterSpacing: -1.4,
            fontWeight: FontWeight.w800,
            color: AppColors.inkOn(true),
          ),
        ),
        const SizedBox(height: 18),
        ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 520),
          child: Material(
            color: const Color(0xFF1C1F26),
            shape: const StadiumBorder(),
            child: InkWell(
              customBorder: const StadiumBorder(),
              onTap: onSearch,
              child: Padding(
                padding: const EdgeInsets.symmetric(
                  horizontal: 18,
                  vertical: 13,
                ),
                child: Row(
                  children: [
                    Icon(
                      Icons.search,
                      size: 20,
                      color: AppColors.mutedOn(true),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        '궁금한 학원 이름을 검색해보세요',
                        style: text.bodyMedium?.copyWith(
                          color: AppColors.mutedOn(true),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ],
    );
    if (top.isEmpty) return intro;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Expanded(child: intro),
        const SizedBox(width: 32),
        SizedBox(
          width: 300,
          child: _Top5(top: top, subject: subject),
        ),
      ],
    );
  }
}

class _Top5 extends StatelessWidget {
  final List<Academy> top;
  final String subject;
  const _Top5({required this.top, required this.subject});

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Container(
      padding: const EdgeInsets.fromLTRB(20, 18, 20, 14),
      decoration: BoxDecoration(
        color: const Color(0xFF121418),
        borderRadius: BorderRadius.circular(20),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '후기 근거가 가장 많은 학원',
            style: text.titleSmall?.copyWith(fontWeight: FontWeight.w800),
          ),
          const SizedBox(height: 8),
          for (final (i, a) in top.indexed)
            InkWell(
              onTap: () => context.go('/academy/${a.id}'),
              child: Padding(
                padding: const EdgeInsets.symmetric(vertical: 6),
                child: Row(
                  children: [
                    SizedBox(
                      width: 18,
                      child: Text('${i + 1}', style: text.bodySmall),
                    ),
                    Expanded(
                      child: Text(
                        a.displayName,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: text.bodyMedium?.copyWith(
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                    Text(
                      '${a.scoreFor(subject).sampleSize}건',
                      style: text.bodySmall,
                    ),
                  ],
                ),
              ),
            ),
          const SizedBox(height: 4),
          Text(
            '많이 회자된 순서이며 평가 순위가 아닙니다.',
            style: text.bodySmall?.copyWith(fontSize: 11.5),
          ),
        ],
      ),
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

class _PillButton extends StatelessWidget {
  final String label;
  final VoidCallback onTap;
  const _PillButton({required this.label, required this.onTap});

  @override
  Widget build(BuildContext context) => Material(
    color: const Color(0xFF1C1F26),
    shape: const StadiumBorder(),
    child: InkWell(
      customBorder: const StadiumBorder(),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 12),
        child: Text(
          label,
          style: TextStyle(
            fontWeight: FontWeight.w800,
            color: AppColors.inkOn(true),
          ),
        ),
      ),
    ),
  );
}

class _Grid extends StatelessWidget {
  final List<Academy> academies;
  final String subject;
  final Map<String, int> rankOf;
  final String regionLabel;
  const _Grid({
    required this.academies,
    required this.subject,
    required this.rankOf,
    required this.regionLabel,
  });

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, c) {
      final columns = c.maxWidth >= 1000
          ? 4
          : c.maxWidth >= 700
          ? 3
          : 2;
      final gap = c.maxWidth < 500 ? 12.0 : 22.0;
      final width = (c.maxWidth - (columns - 1) * gap) / columns;
      return Wrap(
        spacing: gap,
        runSpacing: 26,
        children: [
          for (final a in academies)
            SizedBox(
              width: width,
              child: RankCard(
                academy: a,
                subject: subject,
                rank: rankOf[a.id],
                regionLabel: regionLabel,
              ),
            ),
        ],
      );
    },
  );
}

/// 순위 카드 — 과목 색 타일에 큰 등수, 아래에 이름·과목·근거 수·학년.
class RankCard extends StatelessWidget {
  final Academy academy;
  final String subject;
  final int? rank;
  final String regionLabel;

  /// 카드 아래 덧붙이는 한 줄(예: 점수 순위 미산정 학원의 근거 요약).
  final String? note;
  const RankCard({
    super.key,
    required this.academy,
    required this.subject,
    required this.rank,
    required this.regionLabel,
    this.note,
  });

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final score = academy.scoreFor(subject);
    final tone = AppColors.subjectOn(subject, true);
    final deep = Color.lerp(tone, Colors.black, 0.55)!;
    final small = MediaQuery.sizeOf(context).width < 500;
    final bands = academy.bandsForSubject(subject);
    final subjects = orderedSubjects(
      academy.subjects,
    ).map((s) => subjectNames[s]).whereType<String>().join(', ');
    return Semantics(
      button: true,
      label:
          '${academy.displayName}${rank != null ? ', $regionLabel ${subjectNames[subject] ?? ''} $rank위' : ''}',
      excludeSemantics: false,
      child: InkWell(
        onTap: () => context.go('/academy/${academy.id}'),
        borderRadius: BorderRadius.circular(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            LayoutBuilder(
              builder: (context, box) {
                // 좁은 카드(휴대폰 두 칸)는 타일을 세로로 늘리고 숫자를 줄인다.
                // 고정 비율로 두면 320px 에서 높이 58px 에 숫자와 꼬리가 안 들어간다.
                final narrowCard = box.maxWidth < 200;
                return AspectRatio(
                  aspectRatio: narrowCard ? 1.15 : 16 / 10,
                  child: Container(
                    clipBehavior: Clip.antiAlias,
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(20),
                      gradient: LinearGradient(
                        begin: Alignment.topLeft,
                        end: Alignment.bottomRight,
                        colors: [deep, tone],
                      ),
                    ),
                    child: Stack(
                      fit: StackFit.expand,
                      children: [
                        // 과목 대표 그림(Google Flow 로 만든 서비스 브랜드 그림).
                        // 학원 로고가 아니다 — 남의 상표를 지어 그리지 않는다.
                        Image.asset(
                          subjectTileImage(subject),
                          fit: BoxFit.cover,
                          alignment: Alignment.centerRight,
                          errorBuilder: (_, _, _) => const SizedBox.shrink(),
                        ),
                        // 왼쪽을 어둡게 눌러 등수가 그림 위에서도 읽히게 한다.
                        const DecoratedBox(
                          decoration: BoxDecoration(
                            gradient: LinearGradient(
                              begin: Alignment.centerLeft,
                              end: Alignment.centerRight,
                              colors: [Color(0xCC000000), Color(0x00000000)],
                              stops: [0.0, 0.75],
                            ),
                          ),
                        ),
                        // 학원마다 제 얼굴. 로고가 확인된 곳은 로고, 아니면
                        // 글자 표식 — 모두 같은 크기의 정사각형이다.
                        Positioned(
                          top: narrowCard ? 10 : 14,
                          right: narrowCard ? 10 : 14,
                          child: AcademyMark(
                            id: academy.id,
                            name: academy.displayName,
                            size: narrowCard || small ? 36 : 44,
                          ),
                        ),
                        Padding(
                          padding: EdgeInsets.all(narrowCard ? 12 : 18),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              FittedBox(
                                fit: BoxFit.scaleDown,
                                alignment: Alignment.centerLeft,
                                child: Text.rich(
                                  TextSpan(
                                    children: [
                                      TextSpan(
                                        text: rank != null ? '$rank' : '',
                                        style: TextStyle(
                                          fontSize: narrowCard || small
                                              ? 36
                                              : 50,
                                          height: 1,
                                          fontWeight: FontWeight.w900,
                                          letterSpacing: -2.5,
                                          color: rank != null
                                              ? Colors.white
                                              : Colors.white54,
                                          fontFeatures: const [
                                            FontFeature.tabularFigures(),
                                          ],
                                        ),
                                      ),
                                      if (rank != null)
                                        const TextSpan(
                                          text: ' 위',
                                          style: TextStyle(
                                            fontSize: 17,
                                            fontWeight: FontWeight.w800,
                                            color: Colors.white,
                                          ),
                                        ),
                                    ],
                                  ),
                                ),
                              ),
                              Text(
                                rank != null
                                    ? '$regionLabel · ${subjectNames[subject] ?? ''}'
                                    : '표본 부족 · 등수 없음',
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(
                                  fontSize: 12.5,
                                  fontWeight: FontWeight.w700,
                                  color: Colors.white70,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                  ),
                );
              },
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(4, 12, 4, 0),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    academy.displayName,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: text.titleMedium?.copyWith(
                      fontWeight: FontWeight.w800,
                      letterSpacing: -0.4,
                    ),
                  ),
                  if (subjects.isNotEmpty)
                    Text(subjects, style: text.bodySmall),
                  Text(
                    score.sampleSize > 0
                        ? '후기 근거 ${score.sampleSize}건'
                        : '후기 근거 없음',
                    style: text.bodySmall,
                  ),
                  if (note != null) ...[
                    const SizedBox(height: 4),
                    Text(
                      note!,
                      maxLines: 3,
                      overflow: TextOverflow.ellipsis,
                      style: text.bodySmall?.copyWith(fontSize: 11.5),
                    ),
                  ],
                  if (bands.isNotEmpty) ...[
                    const SizedBox(height: 6),
                    Wrap(
                      spacing: 5,
                      runSpacing: 5,
                      children: [
                        for (final b in bands)
                          if (gradeBandNames[b] != null)
                            Container(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 9,
                                vertical: 2,
                              ),
                              decoration: const ShapeDecoration(
                                color: Color(0xFF1C1F26),
                                shape: StadiumBorder(),
                              ),
                              child: Text(
                                gradeBandNames[b]!,
                                style: const TextStyle(
                                  fontSize: 11.5,
                                  fontWeight: FontWeight.w700,
                                  color: Color(0xFFC9CCD3),
                                ),
                              ),
                            ),
                      ],
                    ),
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// 과목 타일 그림. 그림이 없는 과목은 기타 그림을 쓴다.
String subjectTileImage(String? subject) => switch (subject) {
  'math' ||
  'english' ||
  'korean' ||
  'science' ||
  'arts' => 'assets/brand/tile_$subject.webp',
  _ => 'assets/brand/tile_etc.webp',
};

const _exploreBands = ['elem_low', 'elem_high', 'middle', 'high'];

/// 학군·학년·과목 선택지와 각 선택지의 학원 수. 숫자는 다른 조건을 그대로
/// 두고 그것 하나만 바꿨을 때 첫 화면·랭킹 순위층에 서는 학원 수다.
List<_FacetGroup> _exploreFacetGroups(
  EduTreeData data,
  Selection sel,
  SelectionNotifier notifier,
) {
  int count({String? region, String? subject, String? band}) => data
      .ranking(
        regionId: region ?? sel.regionId,
        subject: subject ?? sel.subject,
        gradeBand: band ?? sel.gradeBand,
      )
      .length;
  return [
    _FacetGroup('학군', [
      for (final r in data.regions)
        _FacetOption(
          r.nameKo,
          count(region: r.id),
          sel.regionId == r.id,
          () => notifier.setRegion(r.id),
        ),
      _FacetOption(
        '전체 학군',
        count(region: 'all'),
        sel.regionId == 'all',
        () => notifier.setRegion('all'),
      ),
    ]),
    _FacetGroup('학년', [
      for (final b in _exploreBands)
        _FacetOption(
          gradeBandNames[b] ?? b,
          count(band: b),
          sel.gradeBand == b,
          () => notifier.setGradeBand(b),
        ),
    ]),
    _FacetGroup('과목', [
      for (final s in subjectOrder)
        _FacetOption(
          subjectNames[s] ?? s,
          count(subject: s),
          sel.subject == s,
          () => notifier.setSubject(s),
        ),
    ]),
  ];
}

/// 탐색 필터. [sidebar] 면 왼쪽 세로 목록(넓은 화면), 아니면 칩 줄(휴대폰).
class ExploreFacets extends StatelessWidget {
  final EduTreeData data;
  final Selection selection;
  final SelectionNotifier notifier;
  final bool sidebar;
  const ExploreFacets({
    super.key,
    required this.data,
    required this.selection,
    required this.notifier,
    required this.sidebar,
  });

  @override
  Widget build(BuildContext context) {
    final groups = _exploreFacetGroups(data, selection, notifier);
    return sidebar
        ? _FacetSidebar(groups: groups)
        : _FacetChips(groups: groups);
  }
}
