import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/theme.dart';
import '../../data/models.dart';
import '../../data/repository.dart';
import '../../widgets/academy_mark.dart';
import '../../widgets/freshness_badge.dart';

/// 학원 상세 머리 — 탐색판(첫 화면·학원 탐색)과 같은 얼굴.
///
/// 과목 그림 위에 이름과 꼬리표를 얹는다. 등수는 **지금 고른 조건**(학군은
/// 이 학원의 학군, 학년·과목은 상단 선택)에서 랭킹 목록이 매기는 것과 같은
/// 규칙으로 센다 — 목록에서 3위로 보고 들어왔는데 여기서 다른 숫자가 뜨면
/// 안 된다. 그 조건의 순위층에 없으면 등수를 적지 않는다.
class AcademyHero extends ConsumerWidget {
  final String id;
  final String name;
  final String regionId;
  final List<String> subjects;
  final bool verified;

  /// 채점 대상이 아닌 등록부 학원. 등수·근거 수를 적지 않는다(층을 섞지 않는다).
  final bool registryOnly;
  final VoidCallback onBack;
  final String backLabel;
  const AcademyHero({
    super.key,
    required this.id,
    required this.name,
    required this.regionId,
    required this.subjects,
    required this.verified,
    required this.onBack,
    required this.backLabel,
    this.registryOnly = false,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final data = ref.watch(dataProvider).value;
    final sel = ref.watch(selectionProvider);
    final ordered = orderedSubjects(subjects);
    final subject = ordered.contains(sel.subject)
        ? sel.subject
        : (ordered.isEmpty ? null : ordered.first);
    final region = data?.regionById[regionId]?.nameKo ?? '';

    int? rank;
    int? sample;
    if (!registryOnly && data != null && subject != null) {
      final academy = data.academyById[id];
      sample = academy?.scoreFor(subject).sampleSize;
      final rows = data.ranking(
        regionId: regionId,
        subject: subject,
        gradeBand: sel.gradeBand,
      );
      var n = 0;
      for (final a in rows.where((a) => a.scoreFor(subject).isRanked)) {
        n++;
        if (a.id == id) {
          rank = n;
          break;
        }
      }
    }
    final width = MediaQuery.sizeOf(context).width;
    final narrow = width < 640;
    final subjectLabel = subject == null ? '' : (subjectNames[subject] ?? '');
    final freshness = FreshnessInfo.from(data?.meta.generatedAt);

    Widget pill(String label, {Color? dot}) => Container(
      padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 5),
      decoration: ShapeDecoration(
        color: Colors.white.withValues(alpha: 0.12),
        shape: const StadiumBorder(),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          if (dot != null) ...[
            Container(
              width: 7,
              height: 7,
              decoration: BoxDecoration(color: dot, shape: BoxShape.circle),
            ),
            const SizedBox(width: 6),
          ],
          Flexible(
            child: Text(
              label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                fontSize: 12.5,
                fontWeight: FontWeight.w700,
                color: Colors.white,
              ),
            ),
          ),
        ],
      ),
    );

    final content = ConstrainedBox(
      constraints: BoxConstraints(minHeight: narrow ? 0 : 300),
      child: Padding(
        padding: EdgeInsets.fromLTRB(
          narrow ? 18 : 32,
          narrow ? 6 : 18,
          narrow ? 18 : 32,
          narrow ? 20 : 30,
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            TextButton.icon(
              onPressed: onBack,
              icon: const Icon(Icons.arrow_back, size: 16),
              label: Text(backLabel),
              style: TextButton.styleFrom(
                foregroundColor: Colors.white70,
                padding: EdgeInsets.zero,
              ),
            ),
            SizedBox(height: narrow ? 6 : 44),
            if (rank != null)
              Text.rich(
                TextSpan(
                  children: [
                    TextSpan(
                      text: '$rank',
                      style: TextStyle(
                        fontSize: narrow ? 44 : 60,
                        height: 1,
                        fontWeight: FontWeight.w900,
                        letterSpacing: -2.5,
                        color: Colors.white,
                        fontFeatures: const [
                          FontFeature.tabularFigures(),
                        ],
                      ),
                    ),
                    TextSpan(
                      text:
                          ' 위  $region · ${gradeBandNames[sel.gradeBand] ?? ''} · $subjectLabel',
                      style: const TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w800,
                        color: Colors.white,
                      ),
                    ),
                  ],
                ),
              ),
            if (rank != null) const SizedBox(height: 10),
            Row(
              children: [
                // 표식은 액자(좁으면 모서리)에 있다. 이름 옆에 또 붙이지 않는다.
                Flexible(
                  child: Text(
                    name,
                    style: TextStyle(
                      fontSize: narrow ? 28 : 40,
                      height: 1.2,
                      fontWeight: FontWeight.w800,
                      letterSpacing: -1.2,
                      color: Colors.white,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 14),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                if (region.isNotEmpty) pill(region),
                for (final s in ordered)
                  if (subjectNames[s] != null)
                    pill(
                      subjectNames[s]!,
                      dot: AppColors.subjectOn(s, true),
                    ),
                pill(
                  verified ? '공시 확인' : '공시 대조 미확인',
                  dot: verified ? AppColors.accentOn(true) : null,
                ),
                if (registryOnly)
                  pill('등록부 · 미수집')
                else if (sample != null)
                  pill(sample > 0 ? '후기 근거 $sample건' : '근거 없음'),
                if (freshness.valid)
                  pill(
                    '${freshness.ymd} 업데이트',
                    dot: freshness.stale
                        ? AppColors.estimated
                        : AppColors.accentOn(true),
                  ),
              ],
            ),
          ],
        ),
      ),
    );

    // 부모 Column 이 왼쪽 정렬이라 폭을 안 정하면 글자만큼 줄어든다.
    return SizedBox(
      width: double.infinity,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(20),
        child: narrow
            // 휴대폰: 이름이 판 폭을 다 쓰므로 액자를 위 띠로 올린다.
            // 로고(없으면 이름 글자)가 액자 한가운데 — 카드와 같은 얼굴.
            ? Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  SizedBox(
                    height: 200,
                    child: AcademyBrandBackdrop(
                      id: id,
                      name: name,
                      subject: subject,
                      centered: true,
                    ),
                  ),
                  ColoredBox(color: const Color(0xFF101218), child: content),
                ],
              )
            : Stack(
                children: [
                  // 과목 액자(Google Flow) 안에 학원의 얼굴(실제 로고, 없으면
                  // 이름 글자 표식) — 카드와 같은 자리·같은 비율.
                  Positioned.fill(
                    child: AcademyBrandBackdrop(
                      id: id,
                      name: name,
                      subject: subject,
                    ),
                  ),
                  const Positioned.fill(
                    child: DecoratedBox(
                      decoration: BoxDecoration(
                        gradient: LinearGradient(
                          begin: Alignment.centerLeft,
                          end: Alignment.centerRight,
                          colors: [
                            Color(0xF0000000),
                            Color(0x99000000),
                            Color(0x00000000),
                          ],
                          stops: [0.0, 0.45, 0.85],
                        ),
                      ),
                    ),
                  ),
                  content,
                ],
              ),
      ),
    );
  }
}
