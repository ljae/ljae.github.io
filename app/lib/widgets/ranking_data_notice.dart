import 'package:flutter/material.dart';

import '../core/theme.dart';
import 'freshness_badge.dart';

/// Dataset publication time is not a review's publication or verification date.
class RankingDataNotice extends StatelessWidget {
  const RankingDataNotice({super.key, required this.generatedAt, this.now});
  final String generatedAt;
  final DateTime? now;

  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    final text = Theme.of(context).textTheme;
    final info = FreshnessInfo.from(generatedAt, now: now);
    final dotColor = !info.valid || info.stale
        ? AppColors.estimated
        : AppColors.accentOn(dark);

    return Container(
      width: double.infinity,
      margin: const EdgeInsets.symmetric(vertical: 8),
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(
        color: AppColors.surfaceOn(dark),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(
          color: !info.valid || info.stale
              ? AppColors.estimated.withValues(alpha: 0.5)
              : AppColors.ruleOn(dark),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 8,
                height: 8,
                decoration: BoxDecoration(
                  color: dotColor,
                  shape: BoxShape.circle,
                ),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  info.valid
                      ? '최종 업데이트 ${info.ymd}${info.stale ? ' · 갱신 지연' : ' · 매일 자동 갱신'}'
                      : '자료 생성일 확인 필요',
                  style: text.labelLarge?.copyWith(
                    color: !info.valid || info.stale
                        ? AppColors.estimated
                        : AppColors.inkOn(dark),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 4),
          Text(
            '${!info.valid || info.stale ? '현재 모집 학년·수업·연락처는 해당 지점에 확인해 주세요. ' : ''}'
            'NEIS 공식 등록과 원문 확인 후기를 분리해 집계합니다. 별점·광고 없이 근거가 충분한 학원만 순위에 올립니다.',
            style: text.bodySmall,
          ),
        ],
      ),
    );
  }
}
