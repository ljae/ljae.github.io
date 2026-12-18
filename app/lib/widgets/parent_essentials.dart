import 'package:flutter/material.dart';
import '../core/theme.dart';
import '../data/models.dart';
import 'freshness_badge.dart';

/// 확인된 후기 사실만 요약한다. 없는 수업 시간이나 비용은 추정하지 않는다.
String parentClassSummary(Academy academy) {
  final labels = <String, String>{
    'fact.class_freq': '주',
    'fact.class_minutes': '1회',
  };
  return [
    for (final entry in labels.entries)
      if (academy.facts[entry.key] case final fact?)
        if (fact.hasValue) '${entry.value} ${fact.text}',
  ].join(' · ');
}

class ParentEssentials extends StatelessWidget {
  final Academy academy;
  final String? generatedAt;
  const ParentEssentials({super.key, required this.academy, this.generatedAt});

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final dark = Theme.of(context).brightness == Brightness.dark;
    final grades = academy.gradeBands
        .map((g) => gradeBandNames[g] ?? g)
        .join(' · ');
    final schedule = parentClassSummary(academy);
    final score = academy.score;
    final freshness = FreshnessInfo.from(generatedAt);

    final items = <(IconData, String, String)>[
      (Icons.school_outlined, '대상 학년', grades.isEmpty ? '학원에 직접 확인' : grades),
      (Icons.place_outlined, '통학 위치', academy.address ?? '주소 확인 중'),
      if (schedule.isNotEmpty)
        (Icons.schedule_outlined, '수업 횟수·시간', '$schedule (후기 기준)')
      else if (academy.establishedOn != null || academy.capacity != null)
        (
          Icons.verified_outlined,
          '공시 연혁 · 정원',
          [
            if (academy.establishedOn != null) '개설 ${academy.establishedOn}',
            if (academy.capacity != null) '정원 ${academy.capacity}명',
          ].join(' · '),
        ),
      if (freshness.valid)
        (
          Icons.update_rounded,
          '데이터 기준일 · 근거',
          '${freshness.ymd} 업데이트 · NEIS 공시'
              '${score.sampleSize > 0 ? ' + 후기 ${score.sampleSize}건' : ''}',
        ),
    ];

    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: AppColors.surfaceOn(dark),
        borderRadius: BorderRadius.circular(AppRadius.lg),
        border: Border.all(color: AppColors.ruleOn(dark)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 10,
            runSpacing: 8,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text('핵심 확인 정보', style: text.titleLarge),
              if (freshness.valid) FreshnessPill(generatedAt: generatedAt),
            ],
          ),
          const SizedBox(height: 18),
          LayoutBuilder(
            builder: (context, constraints) {
              final width = constraints.maxWidth >= 620
                  ? (constraints.maxWidth - 24) / 2
                  : constraints.maxWidth;
              return Wrap(
                spacing: 24,
                runSpacing: 20,
                children: [
                  for (final item in items)
                    SizedBox(
                      width: width,
                      child: Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Icon(
                            item.$1,
                            size: 21,
                            color: AppColors.accentOn(dark),
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(item.$2, style: text.labelLarge),
                                const SizedBox(height: 4),
                                Text(item.$3, style: text.bodyMedium),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                ],
              );
            },
          ),
        ],
      ),
    );
  }
}
