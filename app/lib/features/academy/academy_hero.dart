import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/theme.dart';
import '../../data/models.dart';
import '../../data/repository.dart';
import '../../widgets/academy_mark.dart';
import '../home/home_explore.dart';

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
          Text(
            label,
            style: const TextStyle(
              fontSize: 12.5,
              fontWeight: FontWeight.w700,
              color: Colors.white,
            ),
          ),
        ],
      ),
    );

    // 부모 Column 이 왼쪽 정렬이라 폭을 안 정하면 글자만큼 줄어든다.
    return SizedBox(
      width: double.infinity,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(20),
        child: Stack(
          children: [
            Positioned.fill(
              child: DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                    colors: [
                      Color.lerp(
                        AppColors.subjectOn(subject, true),
                        Colors.black,
                        0.6,
                      )!,
                      AppColors.subjectOn(subject, true),
                    ],
                  ),
                ),
              ),
            ),
            // 과목 대표 그림(서비스 브랜드 그림). 학원 로고가 아니다.
            Positioned.fill(
              child: Image.asset(
                subjectTileImage(subject),
                fit: BoxFit.cover,
                alignment: Alignment.centerRight,
                errorBuilder: (_, _, _) => const SizedBox.shrink(),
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
            ConstrainedBox(
              constraints: BoxConstraints(minHeight: narrow ? 240 : 300),
              child: Padding(
                padding: EdgeInsets.fromLTRB(
                  narrow ? 18 : 32,
                  narrow ? 12 : 18,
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
                    SizedBox(height: narrow ? 28 : 44),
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
                        AcademyMark(id: id, name: name, size: narrow ? 48 : 64),
                        SizedBox(width: narrow ? 12 : 16),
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
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
