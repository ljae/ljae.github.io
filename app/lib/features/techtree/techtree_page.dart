import '../../widgets/content_loading.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/theme.dart';
import '../../data/models.dart';
import '../../data/repository.dart';
import '../../widgets/academy_card.dart';
import '../../widgets/annals.dart';
import '../../widgets/common.dart';
import '../../widgets/explore_banner.dart';
import 'roadmap_view.dart';

/// 테크트리 화면 — 나이 × 과목 로드맵 하나.
///
/// 과목·구간별 트리를 따로 두었었는데 없앴다. 같은 정보를 두 벌로
/// 유지하면 한쪽만 고쳐진다.
///
/// **목적성 축(목적지 × 과목 판)도 같은 이유로 걷어냈다.** 한때 같은
/// 그래프를 축만 바꿔 두 번 보여줬는데, 판이 둘이면 목적지 선택·칸 수
/// 세기·상태 표기를 두 곳에서 맞춰야 했다. 목적지를 고르는 일은 로드맵
/// 안의 목적지 줄(`_destinationBar`)이 이미 하고, 고르면 그 길이 밝아지고
/// 관문이 나이 축에 뜬다 — 판을 하나 더 둘 만큼의 답을 더 주지 못했다.
/// 목적지 데이터(`destinations`)와 단계 → 목적지 연결은 그대로 남아 있다.
class TechTreePage extends ConsumerWidget {
  const TechTreePage({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(dataProvider);
    final sel = ref.watch(selectionProvider);

    return async.when(
      loading: () => const ContentLoading(),
      error: (e, _) => Center(child: Text('데이터를 불러오지 못했습니다\n$e')),
      data: (data) {
        final region = data.regionById[sel.regionId]?.nameKo ?? '';
        final subjects = {for (final s in data.roadmap.stages) s.subject};
        return ContentWidth(
          max: 1400,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const SizedBox(height: AppSpace.md),
              // 판(로드맵)이 화면 높이를 다 쓰므로 머리는 낮게 둔다.
              ExploreBanner(
                compact: true,
                image: 'assets/brand/tile_tree.webp',
                glow: const Color(0xFF1A1206),
                title: '${region.isEmpty ? '' : '$region '}학습 경로',
                subtitle: '세로가 나이, 가로가 과목입니다. 단계를 누르면 그 단계의 학원이 열립니다.',
                tags: [
                  '과목 ${subjects.length}',
                  '단계 ${data.roadmap.stages.length}개',
                  if (data.destinations.isNotEmpty)
                    '진로 목적지 ${data.destinations.length}곳',
                ],
              ),
              Expanded(
                child: RoadmapView(data: data, regionId: sel.regionId),
              ),
            ],
          ),
        );
      },
    );
  }
}

/// 단계 상세 시트. 트리와 통합 로드맵이 같은 시트를 쓴다 —
/// 같은 단계가 화면마다 다른 얼굴을 하면 사용자가 길을 잃는다.
void showStageSheet(
    BuildContext context, Stage stage, EduTreeData data, String regionId) {
  showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    constraints: const BoxConstraints(maxWidth: 720),
    builder: (_) => _StageSheet(stage: stage, data: data, regionId: regionId),
  );
}

class _StageSheet extends ConsumerWidget {
  final Stage stage;
  final EduTreeData data;
  final String regionId;
  const _StageSheet(
      {required this.stage, required this.data, required this.regionId});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final text = Theme.of(context).textTheme;
    final track = data.trackById[stage.trackId]!;
    final accent = AppColors.subjectOn(
        track.subject, Theme.of(context).brightness == Brightness.dark);
    // 목록이 한두 곳이면 '이 단계에 어떤 학원이 있나'에 답하지 못한다.
    // 근거가 있는 곳을 먼저 다 보여주고, 모자라면 같은 과목·구간까지
    // 넓혀 채운다. 이어 붙인 곳은 카드에 그렇게 적힌다.
    final matches =
        data.academiesForStage(stage.id, regionId: regionId, fillTo: 8);
    final direct = matches.where((m) => m.isDirect).toList();
    final nearby = matches.where((m) => !m.isDirect).toList();
    final dests = data.destinationsForStage(stage.id);
    final incoming =
        track.edges.where((e) => e.to == stage.id && e.condition.isNotEmpty);
    final outgoing =
        track.edges.where((e) => e.from == stage.id && e.condition.isNotEmpty);

    return DraggableScrollableSheet(
      expand: false,
      initialChildSize: 0.7,
      maxChildSize: 0.94,
      builder: (context, controller) => ListView(
        controller: controller,
        padding: const EdgeInsets.fromLTRB(
            AppSpace.lg, 0, AppSpace.lg, AppSpace.xl),
        children: [
          Row(children: [
            Chip2(stage.gradeLabel, color: accent, filled: true),
            const SizedBox(width: AppSpace.sm),
            Chip2(track.title, color: accent),
          ]),
          const SizedBox(height: AppSpace.sm),
          Text(stage.title, style: text.headlineLarge),
          if (stage.subtitle != null)
            Text(stage.subtitle!, style: text.bodyMedium),
          if (dests.isNotEmpty) ...[
            const SizedBox(height: AppSpace.md),
            // 목적지 → 단계만 있으면 로드맵에서 단계를 눌렀을 때 '이건
            // 어디로 이어지나'에 답하지 못한다. **엣지는 양쪽에서 읽을 수
            // 있어야 한다** — 글과 학원을 양쪽에서 잇는 것과 같은 이유다.
            Text('이 단계를 지나는 길', style: text.labelMedium),
            const SizedBox(height: 4),
            Wrap(
              spacing: AppSpace.sm,
              runSpacing: 4,
              children: [
                for (final d in dests)
                  InkWell(
                    onTap: () {
                      // 고르고 시트를 닫는다. 돌아간 판에 그 길이 밝혀져
                      // 있어야 '이 단계가 그 길의 어디쯤인지'가 보인다.
                      ref.read(destinationProvider.notifier).select(d.id);
                      Navigator.of(context).maybePop();
                    },
                    child: TagMark(
                      d.label,
                      color: AppColors.accentOn(
                          Theme.of(context).brightness == Brightness.dark),
                    ),
                  ),
              ],
            ),
          ],
          const SizedBox(height: AppSpace.lg),
          if (stage.goal != null)
            _Field(icon: Icons.flag_outlined, label: '이 단계의 목표', value: stage.goal!),
          if (stage.exitCriteria != null)
            _Field(
                icon: Icons.checklist_rtl,
                label: '다음 단계로 넘어가는 기준',
                value: stage.exitCriteria!),
          for (final e in incoming)
            _Field(
                icon: Icons.login,
                label: '${data.stageById[e.from]?.title ?? ""} 에서 진입',
                value: e.condition),
          for (final e in outgoing)
            _Field(
                icon: Icons.logout,
                label: '${data.stageById[e.to]?.title ?? ""} 로 진행',
                value: e.condition),
          const SizedBox(height: AppSpace.lg),
          SectionHeader('이 단계의 학원 ${direct.length}곳',
              subtitle: '${data.regionById[regionId]?.nameKo ?? ""} 기준 · 트리스코어 순'),
          if (direct.isEmpty)
            Text(
                '이 단계를 담당한다고 볼 근거가 있는 학원이 아직 없습니다.'
                '${nearby.isEmpty ? "" : " 같은 구간의 학원을 아래에 이어 둡니다."}',
                style: text.bodyMedium)
          else
            for (final m in direct)
              AcademyCard(
                  academy: m.academy,
                  showPillars: false,
                  stageContext: stage.id,
                  // 단계는 과목에 매인다. 대표 점수를 쓰면 수학 후기로
                  // 얻은 점수가 과학 단계 목록에 그대로 선다.
                  subject: track.subject,
                  stageBasis: m.basis),
          if (nearby.isNotEmpty) ...[
            const SizedBox(height: AppSpace.lg),
            // 이 단계 근거가 없는 곳이다. 위와 같은 제목으로 묶으면
            // 목록은 길어지고 뜻은 흐려진다.
            SectionHeader('같은 구간의 학원 ${nearby.length}곳',
                subtitle: '${track.title} · 이 단계를 특정할 근거는 없습니다'),
            for (final m in nearby)
              AcademyCard(
                  academy: m.academy,
                  showPillars: false,
                  stageContext: stage.id,
                  subject: track.subject,
                  stageBasis: m.basis),
          ],
        ],
      ),
    );
  }
}

class _Field extends StatelessWidget {
  final IconData icon;
  final String label;
  final String value;
  const _Field(
      {required this.icon, required this.label, required this.value});

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: AppSpace.md),
      child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Icon(icon, size: 16, color: AppColors.mist),
        const SizedBox(width: AppSpace.sm),
        Expanded(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(label, style: text.labelMedium),
            const SizedBox(height: 2),
            Text(value, style: text.bodyLarge),
          ]),
        ),
      ]),
    );
  }
}
