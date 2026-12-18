import 'package:flutter/material.dart';
import '../../core/theme.dart';
import '../../widgets/common.dart';
import '../../widgets/freshness_badge.dart';

/// Differentiated opening: leads with daily freshness, fact/review separation,
/// and 1-click entry into districts instead of comparison trays or ads.
class ParentOpening extends StatelessWidget {
  final VoidCallback onExplore, onSearch;
  final ValueChanged<String>? onSelectRegion;
  final VoidCallback? onOpenCalendar;
  final String? generatedAt;
  final int? academyCount;

  const ParentOpening({
    super.key,
    required this.onExplore,
    required this.onSearch,
    this.onSelectRegion,
    this.onOpenCalendar,
    this.generatedAt,
    this.academyCount,
  });

  static const _regions = [
    ('daechi', '대치'),
    ('mokdong', '목동'),
    ('banpo', '반포'),
    ('jamsil', '잠실'),
  ];

  static const _pillars = [
    (
      Icons.verified_outlined,
      '공시 · 후기 층위 분리',
      'NEIS 공식 등록과 원문 날짜가 확인된 후기를 섞지 않습니다.',
    ),
    (
      Icons.shield_outlined,
      '광고 차단 · 무별점 원칙',
      '체험단·조작 별점 대신 근거 건수와 표본 부족 여부를 투명 공개합니다.',
    ),
    (
      Icons.update_rounded,
      '매일 새벽 자동 갱신',
      '4대 학군 순위와 이번 달 설명회·레벨테스트 일정을 매일 반영합니다.',
    ),
  ];

  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    final text = Theme.of(context).textTheme;
    final countSuffix = academyCount != null && academyCount! > 0
        ? '매일 자동 갱신 · ${_fmt(academyCount!)}곳'
        : '매일 자동 갱신';

    return ColoredBox(
      color: AppColors.openingCanvasOn(dark),
      child: ContentWidth(
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 28),
          child: LayoutBuilder(
            builder: (context, constraints) {
              final wide = constraints.maxWidth >= 850;
              final introduction = Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Wrap(
                    spacing: 10,
                    runSpacing: 8,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      FreshnessPill(
                        generatedAt: generatedAt,
                        suffix: countSuffix,
                      ),
                      Text(
                        '대치 · 목동 · 반포 · 잠실',
                        style: text.labelLarge?.copyWith(
                          color: AppColors.accentOn(dark),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 16),
                  Text(
                    '광고는 거르고,\n진짜 기록만 남겼습니다.',
                    style: text.displayMedium?.copyWith(
                      fontSize: wide ? 42 : 28,
                      height: 1.28,
                      letterSpacing: -1.2,
                    ),
                  ),
                  const SizedBox(height: 10),
                  Text(
                    '대한민국 학원 데이터 플랫폼, 학원실록',
                    style: text.labelLarge?.copyWith(
                      color: AppColors.mutedOn(dark),
                    ),
                  ),
                  const SizedBox(height: 14),
                  Text(
                    'NEIS 공식 등록 정보와 원문 링크가 확인된 공개 후기를 분리해 보여드립니다. '
                    '표본이 부족하면 순위를 매기지 않으며, 매일 새벽 최신 데이터를 반영합니다.',
                    style: text.bodyLarge?.copyWith(height: 1.65),
                  ),
                  const SizedBox(height: 20),
                  Wrap(
                    spacing: 10,
                    runSpacing: 10,
                    children: [
                      FilledButton.icon(
                        onPressed: onExplore,
                        icon: const Icon(Icons.tune, size: 18),
                        label: const Text('학원 살펴보기'),
                      ),
                      if (onOpenCalendar != null)
                        OutlinedButton.icon(
                          onPressed: onOpenCalendar,
                          icon: const Icon(Icons.event_note_outlined, size: 18),
                          label: const Text('설명회·테스트 일정'),
                        ),
                    ],
                  ),
                ],
              );

              final search = Container(
                width: double.infinity,
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  color: AppColors.surfaceOn(dark),
                  borderRadius: BorderRadius.circular(16),
                  border: Border.all(color: AppColors.ruleOn(dark)),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('알아보고 있는 학원이 있나요?', style: text.titleMedium),
                    const SizedBox(height: 6),
                    Text(
                      '학원 이름으로 공식 등록과 후기 근거를 바로 확인하세요.',
                      style: text.bodySmall,
                    ),
                    const SizedBox(height: 14),
                    SizedBox(
                      width: double.infinity,
                      child: OutlinedButton.icon(
                        onPressed: onSearch,
                        icon: const Icon(Icons.search, size: 19),
                        label: const Text('학원 이름으로 바로 찾기'),
                      ),
                    ),
                    if (onSelectRegion != null) ...[
                      const SizedBox(height: 16),
                      Text('학군별 바로 보기', style: text.labelMedium),
                      const SizedBox(height: 8),
                      Wrap(
                        spacing: 8,
                        runSpacing: 8,
                        children: [
                          for (final (id, label) in _regions)
                            ActionChip(
                              label: Text(label),
                              onPressed: () => onSelectRegion!(id),
                            ),
                        ],
                      ),
                    ],
                  ],
                ),
              );

              final proofCards = LayoutBuilder(
                builder: (context, box) {
                  final cols = box.maxWidth >= 720 ? 3 : 1;
                  final cardWidth = cols == 3
                      ? (box.maxWidth - 24) / 3
                      : box.maxWidth;
                  return Wrap(
                    spacing: 12,
                    runSpacing: 12,
                    children: [
                      for (final (icon, title, desc) in _pillars)
                        SizedBox(
                          width: cardWidth,
                          child: Container(
                            padding: const EdgeInsets.all(14),
                            decoration: BoxDecoration(
                              color: AppColors.surfaceOn(dark),
                              borderRadius: BorderRadius.circular(14),
                              border: Border.all(color: AppColors.ruleOn(dark)),
                            ),
                            child: Row(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Icon(
                                  icon,
                                  size: 19,
                                  color: AppColors.accentOn(dark),
                                ),
                                const SizedBox(width: 10),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Text(title, style: text.titleSmall),
                                      const SizedBox(height: 4),
                                      Text(desc, style: text.bodySmall),
                                    ],
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                    ],
                  );
                },
              );

              return Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (wide)
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.center,
                      children: [
                        Expanded(flex: 7, child: introduction),
                        const SizedBox(width: 36),
                        Expanded(flex: 5, child: search),
                      ],
                    )
                  else ...[
                    introduction,
                    const SizedBox(height: 18),
                    search,
                  ],
                  const SizedBox(height: 20),
                  proofCards,
                ],
              );
            },
          ),
        ),
      ),
    );
  }
}

String _fmt(int n) {
  final s = n.toString();
  final buf = StringBuffer();
  for (var i = 0; i < s.length; i++) {
    if (i > 0 && (s.length - i) % 3 == 0) buf.write(',');
    buf.write(s[i]);
  }
  return buf.toString();
}
