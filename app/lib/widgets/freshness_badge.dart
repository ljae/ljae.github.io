import 'package:flutter/material.dart';

import '../core/theme.dart';

/// Parses an ISO timestamp into KST date info for user-facing freshness badges.
class FreshnessInfo {
  final DateTime? dateKst;
  final bool valid;
  final bool stale;

  const FreshnessInfo({
    required this.dateKst,
    required this.valid,
    required this.stale,
  });

  factory FreshnessInfo.from(String? generatedAt, {DateTime? now}) {
    final parsed = generatedAt == null || generatedAt.isEmpty
        ? null
        : DateTime.tryParse(generatedAt)?.toUtc();
    final clockUtc = (now ?? DateTime.now()).toUtc();
    final valid = parsed != null && !parsed.isAfter(clockUtc);
    final stale = valid && clockUtc.difference(parsed).inDays >= 3;
    final kst = valid ? parsed.add(const Duration(hours: 9)) : null;
    return FreshnessInfo(dateKst: kst, valid: valid, stale: stale);
  }

  String get ymd {
    final d = dateKst;
    if (d == null) return '확인 필요';
    final mm = d.month.toString().padLeft(2, '0');
    final dd = d.day.toString().padLeft(2, '0');
    return '${d.year}.$mm.$dd';
  }
}

/// Compact pill emphasizing daily data updates across home, ranking, and detail views.
class FreshnessPill extends StatelessWidget {
  final String? generatedAt;
  final String? suffix;
  final DateTime? now;
  final bool onDark;

  const FreshnessPill({
    super.key,
    required this.generatedAt,
    this.suffix,
    this.now,
    this.onDark = false,
  });

  @override
  Widget build(BuildContext context) {
    final dark = onDark || Theme.of(context).brightness == Brightness.dark;
    final info = FreshnessInfo.from(generatedAt, now: now);
    final dotColor = !info.valid || info.stale
        ? AppColors.estimated
        : AppColors.accentOn(dark);
    final label = !info.valid
        ? '업데이트 일자 확인 중'
        : info.stale
        ? '${info.ymd} 업데이트 · 갱신 지연'
        : '${info.ymd} 업데이트${suffix == null ? '' : ' · $suffix'}';

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: BoxDecoration(
        color: onDark
            ? Colors.white.withValues(alpha: 0.12)
            : AppColors.surfaceOn(dark),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(
          color: onDark
              ? Colors.white.withValues(alpha: 0.16)
              : AppColors.ruleOn(dark),
        ),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 7,
            height: 7,
            decoration: BoxDecoration(color: dotColor, shape: BoxShape.circle),
          ),
          const SizedBox(width: 7),
          Flexible(
            child: Text(
              label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(
                fontSize: 12.5,
                fontWeight: FontWeight.w700,
                color: onDark ? Colors.white : AppColors.inkOn(dark),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
