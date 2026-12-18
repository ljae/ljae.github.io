import '../../core/env.dart';
import '../../data/academy_detail.dart';
import '../../data/contact_view_model.dart';
import '../feedback/parent_voice_page.dart';
import '../../widgets/content_loading.dart';
import '../../widgets/parent_journey.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/theme.dart';
import '../../data/models.dart';
import '../../data/repository.dart';
import '../../widgets/annals.dart';
import '../../widgets/common.dart';
import '../../data/claim_disputes.dart';
import '../../data/corrections.dart';
import 'academy_hero.dart';
import '../../data/leveltests.dart';
import '../../data/reservations.dart';
import '../../widgets/contact.dart';
import '../../widgets/rank_history_chart.dart';
import 'contact.dart';
import 'profile_section.dart';
import '../../widgets/academy_positioning.dart';
import '../../widgets/parent_essentials.dart';
import 'review_section.dart';

/// 학원 상세.
///
/// 화면 구성의 핵심은 '검증된 사실'과 '커뮤니티 추정'을 절대 섞어 보여주지
/// 않는 것이다. 위쪽은 NEIS 공시 사실, 아래쪽은 추정 신호이며 각각 배지가 다르다.
class AcademyPage extends ConsumerWidget {
  final String academyId;
  const AcademyPage({super.key, required this.academyId});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(academyDetailProvider(academyId));
    return async.when(
      loading: () => const ContentLoading(),
      error: (e, _) => Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text('학원 정보를 불러오지 못했습니다.'),
            TextButton(
              onPressed: () {
                if (ref.read(dataProvider).hasError) {
                  ref.invalidate(dataProvider);
                }
                ref.invalidate(registryProvider);
                ref.invalidate(academyDetailProvider(academyId));
              },
              child: const Text('다시 시도'),
            ),
          ],
        ),
      ),
      data: (detail) {
        if (detail == null) {
          return Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Text('학원을 찾을 수 없습니다'),
                TextButton(
                  onPressed: () => context.go('/rank'),
                  child: const Text('학원 탐색으로'),
                ),
              ],
            ),
          );
        }
        final data = ref.watch(dataProvider).requireValue;
        if (detail.registry != null) {
          return _RegistryBody(entry: detail.registry!, data: data);
        }
        return _Body(academy: detail.academy!, data: data);
      },
    );
  }
}

class _RegistryBody extends StatelessWidget {
  final RegistryEntry entry;
  final EduTreeData data;
  const _RegistryBody({required this.entry, required this.data});

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final region = data.regionById[entry.regionId]?.nameKo ?? '';
    final grades = <String>[];
    for (final subject in entry.subjects) {
      for (final band in entry.bandsForSubject(subject)) {
        final basis = entry.gradeBandBasis[subject]?[band];
        if (basis == null) continue;
        final label = const {
          'official': '공식 안내',
          'directory': '소개 자료 대조',
          'registered': '공시',
          'curated': '후기·단계 기준',
          'reviews': '후기·단계 기준',
        }[basis];
        if (label == null) continue;
        grades.add(
          '${subjectNames[subject] ?? '과목 미확인'} ${gradeBandNames[band] ?? band} ($label)',
        );
      }
    }
    return ListView(
      padding: const EdgeInsets.symmetric(vertical: AppSpace.lg),
      children: [
        ContentWidth(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              AcademyHero(
                id: entry.id,
                name: entry.displayName,
                regionId: entry.regionId,
                subjects: entry.subjects,
                verified: entry.isVerified,
                registryOnly: true,
                backLabel: '$region 학원 탐색',
                onBack: () => context.go('/rank?region=${entry.regionId}'),
              ),
              const SizedBox(height: AppSpace.md),
              AcademyDecisionSection(detail: AcademyDetail.listed(entry)),
              const SizedBox(height: AppSpace.lg),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(AppSpace.lg),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('핵심 확인 정보', style: text.titleLarge),
                      const SizedBox(height: AppSpace.md),
                      Text(
                        '대상 학년: ${grades.isEmpty ? '미확인' : grades.join(' · ')}',
                      ),
                      const SizedBox(height: AppSpace.sm),
                      SelectableText('주소: ${entry.address ?? '미확인'}'),
                      const SizedBox(height: AppSpace.sm),
                      Text('등록 상태: ${entry.registrationStatus ?? '미확인'}'),
                      Text(
                        '공시 정원: ${entry.capacity == null ? '미확인' : '${entry.capacity}명'}',
                      ),
                      const SizedBox(height: AppSpace.md),
                      const Text('수업 시간표와 현재 모집 학년은 학원에 직접 확인이 필요합니다.'),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: AppSpace.md),
              Text(
                '아직 커뮤니티 신호를 수집하지 않은 학원입니다. 공시 정보만 표시합니다.',
                style: text.bodyLarge,
              ),
              const Text('점수나 후기가 없다는 것이 학원의 품질이 낮다는 뜻은 아닙니다.'),
              const SizedBox(height: AppSpace.md),
              Text(
                '자료 생성일: ${data.meta.generatedAt.split('T').first} · 원 출처 확인일과 구분합니다.',
                style: text.bodySmall,
              ),
              const SizedBox(height: AppSpace.lg),
              ContactCard(
                contact: ContactViewModel.fromDetail(
                  AcademyDetail.listed(entry),
                ),
              ),
              if (Env.parentVoiceEnabled)
                VoiceInvite(
                  pageType: 'academy',
                  onReview: () => showAcademyReview(
                    context,
                    academyId: entry.id,
                    academyName: entry.displayName,
                  ),
                  onCorrection: () => showModalBottomSheet<void>(
                    context: context,
                    isScrollControlled: true,
                    useSafeArea: true,
                    builder: (_) => _CorrectionSheet(
                      academyKey: entry.id,
                      academyName: entry.displayName,
                    ),
                  ),
                ),
              _CorrectionNotice(
                academyKey: entry.id,
                academyName: entry.displayName,
              ),
              const SizedBox(height: AppSpace.xl),
            ],
          ),
        ),
      ],
    );
  }
}

class _Body extends StatelessWidget {
  final Academy academy;
  final EduTreeData data;
  const _Body({required this.academy, required this.data});

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final score = academy.score;
    final region = data.regionById[academy.regionId];
    final stages = academy.stages
        .map((s) => data.stageById[s])
        .whereType<Stage>()
        .toList();

    // 이 학원의 단계가 놓인 진로 목적지 — 학원 → 목적지 방향.
    //
    // **근거가 확실한 단계만 쓴다.** 'inferred'(단서 없이 과목·학년의
    // 대표 단계로 추정)까지 끌어오면 실명 사업자에게 근거 없이 '의대
    // 학원' 딱지를 붙이는 셈이 된다 — 해시로 단계를 흩뿌리던 것을
    // 없앤 것과 같은 이유다. 'band' 는 애초에 데이터에 없다.
    final sure = {
      for (final id in academy.stages)
        if (academy.stageBasisOf(id) == 'curated' ||
            academy.stageBasisOf(id) == 'hinted')
          id,
    };
    final routes = data.destinations
        .where((d) => d.linkable && d.stageIds.any(sure.contains))
        .toList();
    final dark = Theme.of(context).brightness == Brightness.dark;

    return ListView(
      padding: const EdgeInsets.symmetric(vertical: AppSpace.lg),
      children: [
        ContentWidth(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // ── 헤더 · 탐색판과 같은 얼굴 ───────────────────────
              AcademyHero(
                id: academy.id,
                name: academy.displayName,
                regionId: academy.regionId,
                subjects: academy.subjects,
                verified: academy.isVerified,
                backLabel: '학원 탐색으로',
                onBack: () => context.go('/rank'),
              ),
              const SizedBox(height: AppSpace.md),

              // ── 전화 · 학원 홈페이지 ────────────────────────
              // 학부모가 다음에 하는 일은 둘이다. 전화번호를 글자로만
              // 보여 주면 옮겨 적어야 한다.
              AcademyDecisionSection(detail: AcademyDetail.evaluated(academy)),
              AcademyPositioning(academy: academy),
              const SizedBox(height: AppSpace.lg),
              ParentEssentials(
                academy: academy,
                generatedAt: data.meta.generatedAt,
              ),
              const SizedBox(height: AppSpace.lg),
              ContactCard(academy: academy),
              const SizedBox(height: AppSpace.xl),

              // ── 공식 정보 ──────────────────────────────────
              const _LayerLabel(
                step: 'LAYER 1 · 공식 공시',
                title: 'NEIS 교육청 등록 사실',
                verified: true,
              ),
              const SizedBox(height: AppSpace.sm),
              SectionHeader(
                '공식 등록 정보',
                subtitle: academy.isVerified
                    ? 'NEIS 학원교습소정보 공시 기준 — 검증된 사실입니다'
                    : '공식 등록 대조가 확인되지 않은 정보입니다. 학원에 확인해주세요.',
              ),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(AppSpace.md),
                  child: Column(
                    children: [
                      if (academy.registrationCount > 1)
                        _Row(
                          '등록 건수',
                          '${academy.registrationCount}건 (관·과정별 등록을 한 학원으로 묶음)',
                        ),
                      if (academy.brandLabel != null)
                        _Row('브랜드', academy.brandLabel!),
                      _Row('등록상태', academy.registrationStatus ?? '—'),
                      _Row(
                        '정원',
                        academy.capacity != null ? '${academy.capacity}명' : '—',
                      ),
                      _Row('개설일', academy.establishedOn ?? '—'),
                      _Row('주소', academy.address ?? '—'),
                      if (academy.tel != null) _Row('전화', academy.tel!),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: AppSpace.xl),

              // ── 기둥별 점수 ─────────────────────────────────
              // 근거가 한 건도 없으면 점수를 내지 않는다. 코호트 평균으로
              // 채운 50점이 '평가 결과' 처럼 읽히면 그게 곧 거짓이다.
              const _LayerLabel(
                step: 'LAYER 2 · 커뮤니티 신호',
                title: '원문 확인 후기 분석 (공시와 분리)',
                verified: false,
              ),
              const SizedBox(height: AppSpace.sm),
              if (!score.hasTotal)
                Card(
                  color: AppColors.estimated.withValues(alpha: 0.07),
                  child: Padding(
                    padding: const EdgeInsets.all(AppSpace.md),
                    child: Row(
                      children: [
                        const Icon(
                          Icons.info_outline,
                          size: 18,
                          color: AppColors.estimated,
                        ),
                        const SizedBox(width: AppSpace.sm),
                        Expanded(
                          child: Text(
                            score.sampleSize == 0
                                ? '아직 이 학원을 다룬 글을 찾지 못했습니다. 점수를 '
                                      '매기지 않았으며, 공식 등록 정보만 보여드립니다.'
                                : '후기는 ${score.sampleSize}건 모았지만 진입난이도를 '
                                      '잴 사건(레벨테스트·대기·마감)이 확인되지 않아 '
                                      '네 기둥을 다 채우지 못했습니다. 채운 기둥만 더한 '
                                      '값은 네 기둥 총점과 견줄 수 없어 순위를 매기지 '
                                      '않습니다.',
                            style: text.bodyMedium,
                          ),
                        ),
                      ],
                    ),
                  ),
                )
              else
                ExpansionTile(
                  tilePadding: EdgeInsets.zero,
                  title: Text(
                    '트리스코어 ${score.total.toStringAsFixed(1)} · 점수 구성',
                  ),
                  children: [
                    const SectionHeader(
                      '점수 구성',
                      subtitle:
                          '가중치가 큰 순서입니다. 각 기둥의 계산 근거를 '
                          '펼쳐 볼 수 있습니다.',
                    ),
                    // 무거운 기둥부터. 화면 순서가 곧 우선순위를 말한다.
                    // 예체능·기타는 채점하지 않은 기둥을 아예 내지 않는다 —
                    // 0 으로 그리면 '점수가 나쁘다'로 읽힌다.
                    for (final key
                        in (pillarNames.keys.toList()..sort(
                          (a, b) => (data.meta.weights[b] ?? 0).compareTo(
                            data.meta.weights[a] ?? 0,
                          ),
                        )))
                      if (score.pillarOrNull(key) != null)
                        _PillarPanel(
                          pillar: key,
                          value: score.pillar(key),
                          weight:
                              data.meta.weightsFor(score.subjectGroup)[key] ??
                              0,
                          breakdown:
                              (score.breakdown[key] as Map?)
                                  ?.cast<String, dynamic>() ??
                              const {},
                        ),
                  ],
                ),
              if (academy.subjectScores.length > 1) ...[
                const SizedBox(height: AppSpace.lg),
                _SubjectScores(academy: academy),
              ],
              const SizedBox(height: AppSpace.xl),

              // 공개 글 요약은 공식 안내와 분리하고 적합성 판단을 표시하지 않는다.
              if (academy.profile?.hasContent ?? false) ...[
                ProfilePanel(academy: academy),
                const SizedBox(height: AppSpace.xl),
              ],

              // ── 학부모가 말한 것 ────────────────────────────
              // 선생님·관리·숙제량… 관점별로 갈라 보여 준다. 한 숫자로
              // 뭉개면 '선생님은 좋은데 숙제가 많다' 가 사라진다.
              if (academy.aspects.isNotEmpty) ...[
                ExpansionTile(
                  tilePadding: EdgeInsets.zero,
                  title: const Text('후기에서 읽은 특징'),
                  subtitle: const Text('선생님 · 수업 · 관리에 대한 공개 후기'),
                  children: [_AspectPanel(academy: academy)],
                ),
                const SizedBox(height: AppSpace.lg),
              ],

              // ── 학부모가 묻는 것 ────────────────────────────
              // 점수가 아니라 사실이다. 트리스코어에 들어가지 않는다 —
              // 숙제가 많은 것은 좋은 것도 나쁜 것도 아니다.
              if (academy.facts.isNotEmpty) ...[
                const SectionHeader(
                  '수업과 과제',
                  subtitle:
                      '후기에서 뽑은 사실입니다. 점수에는 들어가지 않습니다. '
                      '근거가 한 건뿐이면 숫자를 내지 않습니다.',
                ),
                _FactCards(academy: academy),
                const SizedBox(height: AppSpace.xl),
              ],

              // ── 진입난이도 근거 ─────────────────────────────
              if (academy.selectivityEvidence.isNotEmpty) ...[
                SectionHeader(
                  '진입난이도 근거',
                  subtitle: score.selectivityLabel == null
                      ? '진입 관련 후기가 아직 없습니다.'
                      : '후기에서 확인된 사건입니다 (${score.selectivityLabel}). '
                            '틀린 줄이 있으면 이의를 눌러 주세요.',
                ),
                _SelectivityEvidence(academy: academy),
                const SizedBox(height: AppSpace.xl),
              ],

              // ── 상담 전에 물어볼 것 ─────────────────────────
              // 후기가 이미 말해 준 것은 '확인' 으로, 아직 모르는 것은
              // '질문' 으로 적는다. 전화 한 통의 값어치를 높이는 목록이다.
              const SectionHeader(
                '상담 전에 물어볼 것',
                subtitle:
                    '후기에서 확인된 것과 아직 모르는 것을 나눠 적었습니다. '
                    '전화하실 때 그대로 물어보세요.',
              ),
              ConsultChecklist(academy: academy),
              const SizedBox(height: AppSpace.xl),

              // ── 테크트리 위치 ───────────────────────────────
              if (stages.isNotEmpty) ...[
                const SectionHeader(
                  '단계별 진입 기준',
                  subtitle:
                      '이 학원이 담당하는 단계와, 각 단계를 넘어가려면 '
                      '무엇이 필요한지입니다. 커뮤니티 추정이 아니라 '
                      '큐레이션한 기준입니다.',
                ),
                Wrap(
                  spacing: AppSpace.sm,
                  runSpacing: AppSpace.sm,
                  children: [
                    for (final s in stages)
                      _StageLink(
                        stage: s,
                        track: data.trackById[s.trackId]!,
                        isFlagship: academy.isFlagshipOf(s.id),
                      ),
                  ],
                ),
                if (routes.isNotEmpty) ...[
                  const SizedBox(height: AppSpace.md),
                  Text('이 단계들이 놓인 길', style: text.labelMedium),
                  const SizedBox(height: 2),
                  Text(
                    '이 학원이 그 진로를 표방한다는 뜻이 아니라, 담당 단계가 '
                    '그 길 위에 있다는 뜻입니다. 근거가 분명한 단계만 셉니다.',
                    style: text.bodySmall,
                  ),
                  const SizedBox(height: 5),
                  Consumer(
                    builder: (context, ref, _) => Wrap(
                      spacing: AppSpace.sm,
                      runSpacing: 4,
                      children: [
                        for (final d in routes)
                          InkWell(
                            onTap: () {
                              ref
                                  .read(destinationProvider.notifier)
                                  .select(d.id);
                              context.go('/tree');
                            },
                            child: TagMark(
                              d.label,
                              color: AppColors.accentOn(dark),
                            ),
                          ),
                      ],
                    ),
                  ),
                ],
                const SizedBox(height: AppSpace.md),
                for (final s in stages)
                  if (s.exitCriteria != null && s.exitCriteria!.isNotEmpty)
                    _StageCriteria(stage: s),
                const SizedBox(height: AppSpace.xl),
              ],

              // ── 근거 ───────────────────────────────────────
              const SectionHeader(
                '평판 점수에 반영된 근거',
                subtitle:
                    '학원 이름이 나온 대목을 그대로 발췌했습니다. 번호는 아래 '
                    '출처 목록과 같습니다. 원문 링크로만 제공하며 본문을 전재하지 '
                    '않습니다.',
              ),
              if (academy.evidence.isEmpty)
                Text('표시할 근거가 없습니다.', style: text.bodyMedium)
              else ...[
                for (final e in academy.evidence)
                  _EvidenceTile(evidence: e, academy: academy),
                const SizedBox(height: AppSpace.sm),
                _SourceList(academy: academy),
              ],

              const SizedBox(height: AppSpace.xl),
              _RankTrend(academyId: academy.id, region: region?.nameKo ?? ''),

              const SizedBox(height: AppSpace.xl),
              _LevelTests(academyKey: academy.id),

              if (Env.parentVoiceEnabled)
                VoiceInvite(
                  pageType: 'academy',
                  onReview: () => showAcademyReview(
                    context,
                    academyId: academy.id,
                    academyName: academy.displayName,
                  ),
                  onCorrection: () => showModalBottomSheet<void>(
                    context: context,
                    isScrollControlled: true,
                    useSafeArea: true,
                    builder: (_) => _CorrectionSheet(
                      academyKey: academy.id,
                      academyName: academy.displayName,
                    ),
                  ),
                ),
              ReviewSection(
                academyId: academy.id,
                academyName: academy.displayName,
              ),

              const SizedBox(height: AppSpace.xl),
              _CorrectionNotice(
                academyKey: academy.id,
                academyName: academy.displayName,
              ),
              const SizedBox(height: AppSpace.xxl),
            ],
          ),
        ),
      ],
    );
  }
}

/// 과목별 점수 — 여러 과목을 가르치는 학원에만 보인다.
///
/// 한 학원이 여러 과목을 가르치는 것은 정상이지만, **근거는 과목마다
/// 다르다.** 수학 후기가 496건이고 과학 후기가 30건이라면 그 둘을 한
/// 점수로 합쳐 보여줄 수 없다 — 과학 순위가 수학의 명성으로 올라간다.
class _SubjectScores extends StatelessWidget {
  final Academy academy;
  const _SubjectScores({required this.academy});

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final dark = Theme.of(context).brightness == Brightness.dark;
    final rows = academy.subjectScores.entries.toList()
      ..sort((a, b) => b.value.sampleSize.compareTo(a.value.sampleSize));

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const SectionHeader(
          '과목별 점수',
          subtitle:
              '랭킹은 과목마다 따로 매깁니다. 그 과목을 말한 후기만 '
              '그 과목의 근거로 씁니다.',
        ),
        for (final e in rows)
          Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: Row(
              children: [
                SizedBox(
                  width: 74,
                  child: Chip2(
                    subjectNames[e.key] ?? e.key,
                    color: AppColors.subjectOn(e.key, dark),
                  ),
                ),
                const SizedBox(width: AppSpace.sm),
                SizedBox(
                  width: 52,
                  child: Text(
                    e.value.sampleSize == 0
                        ? '—'
                        : e.value.total.toStringAsFixed(1),
                    style: text.titleMedium,
                  ),
                ),
                Expanded(
                  child: Text(
                    e.value.sampleSize == 0
                        ? '근거 없음'
                        : '후기 ${e.value.sampleSize}건'
                              '${e.value.isRanked ? " · 학군 ${e.value.rankInRegion}위" : " · 표본 부족으로 순위 제외"}',
                    style: text.bodySmall,
                  ),
                ),
              ],
            ),
          ),
      ],
    );
  }
}

class _PillarPanel extends StatelessWidget {
  final String pillar;
  final double value;
  final double weight;
  final Map<String, dynamic> breakdown;
  const _PillarPanel({
    required this.pillar,
    required this.value,
    required this.weight,
    required this.breakdown,
  });

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final color = AppColors.pillars[pillar]!;
    final estimated = pillar == 'selectivity';

    return Card(
      margin: const EdgeInsets.only(bottom: AppSpace.sm),
      child: Theme(
        data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
        child: ExpansionTile(
          tilePadding: const EdgeInsets.symmetric(horizontal: AppSpace.md),
          childrenPadding: const EdgeInsets.fromLTRB(
            AppSpace.md,
            0,
            AppSpace.md,
            AppSpace.md,
          ),
          // %는 여기서만 적는다. 목록 카드에서는 막대 폭이 그 정보를 담는다.
          title: PillarBar(
            pillar: pillar,
            value: value,
            weight: weight,
            showWeight: true,
          ),
          subtitle: Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Row(
              children: [
                Flexible(
                  child: Text(
                    pillarDescriptions[pillar] ?? '',
                    style: text.bodySmall,
                  ),
                ),
                if (estimated) ...[
                  const SizedBox(width: 6),
                  const Chip2('추정', color: AppColors.estimated),
                ],
              ],
            ),
          ),
          children: [
            for (final entry in breakdown.entries)
              Padding(
                padding: const EdgeInsets.only(bottom: 6),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    SizedBox(
                      width: 130,
                      child: Text(
                        entry.key,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: text.labelMedium?.copyWith(color: color),
                      ),
                    ),
                    Expanded(
                      child: Text('${entry.value}', style: text.bodySmall),
                    ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _StageLink extends StatelessWidget {
  final Stage stage;
  final Track track;
  final bool isFlagship;
  const _StageLink({
    required this.stage,
    required this.track,
    required this.isFlagship,
  });

  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    final color = AppColors.subjectOn(track.subject, dark);
    return InkWell(
      borderRadius: BorderRadius.circular(AppRadius.sm),
      onTap: () => context.go('/tree'),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 9),
        decoration: BoxDecoration(
          border: Border.all(color: color.withValues(alpha: 0.35)),
          borderRadius: BorderRadius.circular(AppRadius.sm),
          color: color.withValues(alpha: 0.06),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (isFlagship) ...[
              const Icon(Icons.star_rounded, size: 13, color: AppColors.gold),
              const SizedBox(width: 4),
            ],
            Text(
              '${track.title} · ${stage.title}',
              style: TextStyle(
                fontFamily: 'Paperlogy',
                fontSize: 13,
                fontWeight: FontWeight.w600,
                color: color,
              ),
            ),
            const SizedBox(width: 6),
            Text(
              stage.gradeLabel,
              style: const TextStyle(
                fontFamily: 'Paperlogy',
                fontSize: 11.5,
                color: AppColors.mist,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// 근거 한 줄. 번호 · 제목 · 이름을 품은 발췌 · 출처.
///
/// 발췌 안의 학원 이름을 굵게 찍는다. 이 글이 왜 이 학원의 근거인지가
/// 발췌 자체에서 읽혀야 한다 — 이름이 안 보이면 학부모는 오귀속으로
/// 읽고, 실제로 그렇게 신고가 들어왔다. 아래 '잘못 붙은 글' 로 신고하면
/// 다음 갱신 전에 운영자가 본다.
class _EvidenceTile extends ConsumerWidget {
  final Evidence evidence;
  final Academy academy;
  const _EvidenceTile({required this.evidence, required this.academy});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final text = Theme.of(context).textTheme;
    final dark = Theme.of(context).brightness == Brightness.dark;
    final positive = evidence.sentiment >= 0;
    final canReport = ref.watch(evidenceReportServiceProvider).enabled;
    return Card(
      margin: const EdgeInsets.only(bottom: AppSpace.sm),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(
          AppSpace.md,
          AppSpace.sm,
          AppSpace.sm,
          AppSpace.sm,
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            RefMark(evidence.ref),
            const SizedBox(width: AppSpace.sm),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  InkWell(
                    onTap: () => openExternal(evidence.url),
                    child: Text(
                      evidence.title,
                      style: text.titleMedium,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  // 작성일은 늘 보인다. 낡은 후기인지가 링크를 열기 전에
                  // 읽혀야 한다 — 칩 줄 끝에 두면 좁은 화면에서 밀려난다.
                  const SizedBox(height: 2),
                  Text(
                    '${postDateLabel(evidence.postedAt, evidence.dateSource)}'
                    ' · ${evidence.sourceLabel}',
                    style: text.labelMedium?.copyWith(
                      color: AppColors.mutedOn(dark),
                      fontFeatures: const [FontFeature.tabularFigures()],
                    ),
                  ),
                  const SizedBox(height: 4),
                  HighlightedText(
                    evidence.snippet,
                    terms: nameTerms(academy),
                    style: text.bodyMedium,
                    highlight: text.bodyMedium?.copyWith(
                      fontWeight: FontWeight.w700,
                      color: AppColors.accentOn(dark),
                    ),
                    maxLines: 4,
                  ),
                  const SizedBox(height: 6),
                  Wrap(
                    spacing: 6,
                    runSpacing: 4,
                    children: [
                      Chip2(
                        evidence.matchLabel,
                        color: evidence.inTitle
                            ? AppColors.verified
                            : AppColors.slate,
                      ),
                      Chip2(
                        positive ? '긍정' : '부정',
                        color: positive
                            ? AppColors.verified
                            : AppColors.momentum,
                      ),
                      Chip2(
                        '신뢰도 ${(evidence.credibility * 100).toStringAsFixed(0)}',
                        color: AppColors.reputation,
                      ),
                      // 지점을 밝히지 않은 글은 같은 브랜드 지점 여럿에 함께
                      // 반영된다. 밝히지 않으면 '중복'으로 읽힌다.
                      if (evidence.isBrandWide)
                        const Chip2('지점 불명 · 브랜드 공통', color: AppColors.mist),
                    ],
                  ),
                ],
              ),
            ),
            Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                IconButton(
                  tooltip: '원문 보기 [${evidence.ref}]',
                  icon: const Icon(Icons.open_in_new, size: 16),
                  onPressed: () => openExternal(evidence.url),
                ),
                if (canReport)
                  IconButton(
                    tooltip: '이 학원 글이 아니에요',
                    icon: const Icon(Icons.flag_outlined, size: 16),
                    onPressed: () => showModalBottomSheet<void>(
                      context: context,
                      isScrollControlled: true,
                      showDragHandle: true,
                      constraints: const BoxConstraints(maxWidth: 640),
                      builder: (_) => EvidenceReportSheet(
                        academy: academy,
                        evidence: evidence,
                      ),
                    ),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

/// 출처 목록. 근거·사실·진입난이도 인용이 가리키는 원문을 번호순으로.
class _SourceList extends StatelessWidget {
  final Academy academy;
  const _SourceList({required this.academy});

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final dark = Theme.of(context).brightness == Brightness.dark;
    final refs = academy.sourceRefs;
    if (refs.isEmpty) return const SizedBox.shrink();
    final titles = {for (final e in academy.evidence) e.url: e.title};
    final dates = academy.sourceDates;
    final rows = refs.entries.toList()..sort((a, b) => a.value - b.value);
    return DecoratedBox(
      decoration: BoxDecoration(
        border: Border(
          top: BorderSide(color: AppColors.ruleOn(dark), width: AppRule.hair),
        ),
      ),
      child: Padding(
        padding: const EdgeInsets.only(top: AppSpace.sm),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('출처', style: text.labelMedium),
            const SizedBox(height: 4),
            for (final r in rows)
              InkWell(
                onTap: () => openExternal(r.key),
                child: Padding(
                  padding: const EdgeInsets.symmetric(vertical: 2),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      RefMark(r.value, small: true),
                      const SizedBox(width: 6),
                      Expanded(
                        child: Text(
                          titles[r.key] ?? r.key,
                          style: text.bodySmall?.copyWith(
                            decoration: TextDecoration.underline,
                            decorationColor: AppColors.ruleOn(dark),
                          ),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      const SizedBox(width: AppSpace.sm),
                      Text(
                        dates[r.key] ?? postDateLabel(null),
                        style: text.labelSmall?.copyWith(
                          color: AppColors.mutedOn(dark),
                          fontFeatures: const [FontFeature.tabularFigures()],
                        ),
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

/// 학부모가 말한 관점 — 막대 하나가 '좋게 말한 사람 / 아쉽다고 말한 사람'.
class _AspectPanel extends StatelessWidget {
  final Academy academy;
  const _AspectPanel({required this.academy});

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final dark = Theme.of(context).brightness == Brightness.dark;
    final rows = academy.aspects.values.toList()
      ..sort((a, b) => b.n.compareTo(a.n));
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(AppSpace.md),
        child: Column(
          children: [
            for (final a in rows)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 6),
                child: Row(
                  children: [
                    SizedBox(
                      width: 110,
                      child: Text(
                        a.label,
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                        style: text.labelMedium,
                      ),
                    ),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          _ToneBar(
                            positive: a.positive,
                            negative: a.negative,
                            total: a.n,
                          ),
                          const SizedBox(height: 3),
                          Text(
                            '${a.tone} · 후기 ${a.n}건'
                            '${a.positive > 0 ? " · 긍정 ${a.positive}" : ""}'
                            '${a.negative > 0 ? " · 부정 ${a.negative}" : ""}',
                            style: text.bodySmall?.copyWith(
                              color: AppColors.mutedOn(dark),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// 긍정·부정 비율 막대. 색을 넓게 칠하지 않는다 — 계선 위에 두 칸.
class _ToneBar extends StatelessWidget {
  final int positive;
  final int negative;
  final int total;
  const _ToneBar({
    required this.positive,
    required this.negative,
    required this.total,
  });

  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    final n = total == 0 ? 1 : total;
    final neutral = (total - positive - negative).clamp(0, total);
    return SizedBox(
      height: 6,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (positive > 0)
            Expanded(
              flex: positive * 100 ~/ n,
              child: const ColoredBox(color: AppColors.verified),
            ),
          if (neutral > 0)
            Expanded(
              flex: neutral * 100 ~/ n,
              child: ColoredBox(color: AppColors.ruleOn(dark)),
            ),
          if (negative > 0)
            Expanded(
              flex: negative * 100 ~/ n,
              child: const ColoredBox(color: AppColors.momentum),
            ),
        ],
      ),
    );
  }
}

class _CorrectionNotice extends StatelessWidget {
  final String academyKey;
  final String academyName;
  const _CorrectionNotice({
    required this.academyKey,
    required this.academyName,
  });

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Card(
      color: AppColors.estimated.withValues(alpha: 0.07),
      child: Padding(
        padding: const EdgeInsets.all(AppSpace.md),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Icon(
              Icons.gavel_outlined,
              size: 18,
              color: AppColors.estimated,
            ),
            const SizedBox(width: AppSpace.sm),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('학원 운영자이신가요?', style: text.titleMedium),
                  const SizedBox(height: 4),
                  Text(
                    '표시된 정보에 사실과 다른 부분이 있다면 정정을 요청하실 수 있습니다. '
                    '접수되면 해당 항목에 "검토 중" 표시가 붙고, 7일 이내에 처리 결과를 회신합니다.',
                    style: text.bodyMedium,
                  ),
                  const SizedBox(height: AppSpace.sm),
                  OutlinedButton.icon(
                    onPressed: () => showModalBottomSheet<void>(
                      context: context,
                      isScrollControlled: true,
                      showDragHandle: true,
                      constraints: const BoxConstraints(maxWidth: 640),
                      builder: (_) => _CorrectionSheet(
                        academyKey: academyKey,
                        academyName: academyName,
                      ),
                    ),
                    icon: const Icon(Icons.edit_note, size: 16),
                    label: const Text('정정 요청하기'),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// 정정 요청 접수 시트.
///
/// 로그인 없이 받는다. 항목은 최소한으로 — 무엇이 틀렸고(내용),
/// 누구시고(성함·직함), 어디로 회신하면 되는지(연락처)면 충분하다.
/// 단계 하나의 진입·통과 기준.
///
/// 등급반별 난이도를 커뮤니티 언급에서 만들어 보려 했지만 표본이
/// 186건뿐이었고 광고글이 섞여 기초반이 최상위반보다 어렵게 나왔다.
/// 대신 사람이 정리한 이 기준을 보여준다 — 무엇을 통과해야 하는지가
/// 분명하고, 출처를 설명할 수 있다.
class _StageCriteria extends StatelessWidget {
  final Stage stage;
  const _StageCriteria({required this.stage});

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Card(
      margin: const EdgeInsets.only(bottom: AppSpace.sm),
      child: Padding(
        padding: const EdgeInsets.all(AppSpace.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Container(width: 3, height: 14, color: AppColors.navyBright),
                const SizedBox(width: 7),
                Text(stage.title, style: text.titleMedium),
                const SizedBox(width: 6),
                Chip2(stage.gradeLabel, color: AppColors.slate),
              ],
            ),
            if (stage.goal != null) ...[
              const SizedBox(height: 5),
              Text('목표 · ${stage.goal}', style: text.bodyMedium),
            ],
            const SizedBox(height: 3),
            Text(
              '다음 단계 기준 · ${stage.exitCriteria}',
              style: text.bodyMedium?.copyWith(color: AppColors.navy),
            ),
          ],
        ),
      ),
    );
  }
}

/// 순위 추이.
///
/// 화면의 상승·보합 화살표는 언급량 추세일 뿐 순위 변동이 아니다.
/// 학부모가 궁금해하는 '지난주보다 올랐나'는 이쪽이다.
///
/// 과거 이력이 없어 집계 시작일부터 쌓는다. 지어낸 과거를 채우지 않고,
/// 언제부터의 이야기인지 화면에 그대로 밝힌다.
class _RankTrend extends ConsumerWidget {
  final String academyId;
  final String region;
  const _RankTrend({required this.academyId, required this.region});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final text = Theme.of(context).textTheme;
    final hist = ref.watch(historyProvider).value;
    if (hist == null) return const SizedBox.shrink();
    final points = hist.forAcademy(academyId);
    if (points.isEmpty) return const SizedBox.shrink();

    final first = points.first, last = points.last;
    final moved = (first.rank != null && last.rank != null)
        ? first.rank! -
              last.rank! // 양수면 순위가 올라간 것
        : null;
    final since = points.first.day;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SectionHeader(
          '$region 순위 추이',
          subtitle:
              '${since.year}.${since.month}.${since.day} 집계 시작 이후. '
              '이전 기록은 없습니다 — 과거 순위를 만들어 넣지 않습니다.',
        ),
        if (moved != null && moved != 0)
          Padding(
            padding: const EdgeInsets.only(bottom: 6),
            child: Row(
              children: [
                Icon(
                  moved > 0 ? Icons.arrow_upward : Icons.arrow_downward,
                  size: 15,
                  color: moved > 0 ? AppColors.rising : AppColors.falling,
                ),
                const SizedBox(width: 4),
                Text(
                  '${moved.abs()}계단 ${moved > 0 ? "상승" : "하락"}',
                  style: text.titleMedium?.copyWith(
                    color: moved > 0 ? AppColors.rising : AppColors.falling,
                  ),
                ),
                const SizedBox(width: AppSpace.sm),
                Text(
                  '현재 ${last.rank}위 · 트리스코어 ${last.total}',
                  style: text.bodyMedium,
                ),
              ],
            ),
          ),
        RankHistoryChart(points: points),
      ],
    );
  }
}

/// 레벨테스트 일정.
///
/// 학원 공지와 학부모 제보를 구분해 표시한다 — 확실성이 다른 정보를
/// 섞어 '일정'이라 부르면 헛걸음의 책임이 우리에게 온다.
/// 일정이 없으면 섹션 자체를 내지 않는다. 빈 칸은 정보가 아니다.
class _LevelTests extends ConsumerWidget {
  final String academyKey;
  const _LevelTests({required this.academyKey});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final async = ref.watch(levelTestsProvider(academyKey));
    final rows = async.value ?? const [];
    if (rows.isEmpty) return const SizedBox.shrink();
    final text = Theme.of(context).textTheme;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const SectionHeader(
          '레벨테스트 일정',
          subtitle:
              '학원 공지와 학부모 제보를 구분해 표시합니다. '
              '제보는 확인 전이므로 방문 전 학원에 확인하세요.',
        ),
        for (final t in rows)
          Card(
            margin: const EdgeInsets.only(bottom: AppSpace.sm),
            child: Padding(
              padding: const EdgeInsets.all(AppSpace.md),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(
                    Icons.event_outlined,
                    size: 18,
                    color: t.official
                        ? AppColors.verified
                        : AppColors.estimated,
                  ),
                  const SizedBox(width: AppSpace.sm),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Text(t.whenLabel, style: text.titleMedium),
                            const SizedBox(width: 6),
                            Chip2(
                              t.official ? '학원 공지' : '학부모 제보',
                              color: t.official
                                  ? AppColors.verified
                                  : AppColors.estimated,
                            ),
                          ],
                        ),
                        if (t.targetBand != null || t.subject != null)
                          Text(
                            [
                              if (t.targetBand != null)
                                gradeBandNames[t.targetBand] ?? '',
                              if (t.subject != null)
                                subjectNames[t.subject] ?? '',
                            ].where((x) => x.isNotEmpty).join(' · '),
                            style: text.bodySmall,
                          ),
                        if (t.detail != null && t.detail!.isNotEmpty)
                          Text(t.detail!, style: text.bodyMedium),
                        if (t.applyUntil != null)
                          Text(
                            '접수 마감 ${t.applyUntil!.month}월 ${t.applyUntil!.day}일',
                            style: text.bodySmall?.copyWith(
                              color: AppColors.rising,
                            ),
                          ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ),
        const SizedBox(height: AppSpace.xl),
      ],
    );
  }
}

class _CorrectionSheet extends ConsumerStatefulWidget {
  final String academyKey;
  final String academyName;
  const _CorrectionSheet({required this.academyKey, required this.academyName});

  @override
  ConsumerState<_CorrectionSheet> createState() => _CorrectionSheetState();
}

class _CorrectionSheetState extends ConsumerState<_CorrectionSheet> {
  final _requester = TextEditingController();
  final _contact = TextEditingController();
  final _message = TextEditingController();
  String _kind = 'fix';
  bool _sending = false;
  String? _error;

  @override
  void dispose() {
    _requester.dispose();
    _contact.dispose();
    _message.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final service = ref.read(correctionServiceProvider);
    if (_message.text.trim().length < 10) {
      setState(() => _error = '정정하실 내용을 10자 이상 적어 주세요.');
      return;
    }
    if (_contact.text.trim().length < 5) {
      setState(() => _error = '회신받으실 연락처를 입력해 주세요.');
      return;
    }
    setState(() {
      _sending = true;
      _error = null;
    });
    try {
      await service.submit(
        academyKey: widget.academyKey,
        academyName: widget.academyName,
        requester: _requester.text.trim().isEmpty
            ? '미기재'
            : _requester.text.trim(),
        contact: _contact.text.trim(),
        kind: _kind,
        message: _message.text.trim(),
      );
      if (!mounted) return;
      Navigator.of(context).pop();
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('접수되었습니다. 검토 후 연락처로 회신드립니다.')),
      );
    } catch (_) {
      if (mounted) {
        setState(() {
          _sending = false;
          _error = '접수에 실패했습니다. 잠시 후 다시 시도해 주세요.';
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final enabled = ref.watch(correctionServiceProvider).enabled;

    return Padding(
      padding: EdgeInsets.only(
        left: AppSpace.md,
        right: AppSpace.md,
        bottom: MediaQuery.viewInsetsOf(context).bottom + AppSpace.lg,
      ),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('${widget.academyName} — 정보 정정 요청', style: text.titleLarge),
            const SizedBox(height: 4),
            Text(
              '접수 내용은 공개되지 않으며, 운영자 검토 후 데이터에 반영됩니다.',
              style: text.bodySmall,
            ),
            const SizedBox(height: AppSpace.md),
            if (!enabled)
              Text('현재 접수 기능을 사용할 수 없습니다.', style: text.bodyMedium)
            else ...[
              Wrap(
                spacing: AppSpace.sm,
                children: [
                  for (final (v, label) in const [
                    ('fix', '정보가 틀렸어요'),
                    ('claim', '학원 관계자입니다'),
                    ('remove', '삭제를 요청합니다'),
                  ])
                    ChoiceChip(
                      label: Text(label),
                      selected: _kind == v,
                      onSelected: (_) => setState(() => _kind = v),
                    ),
                ],
              ),
              const SizedBox(height: AppSpace.md),
              TextField(
                controller: _message,
                maxLines: 4,
                maxLength: 4000,
                decoration: const InputDecoration(
                  border: OutlineInputBorder(),
                  labelText: '어떤 정보가 어떻게 잘못되었나요? *',
                  helperText: '예: 정원이 변경되었습니다. 현재 80명입니다.',
                ),
              ),
              const SizedBox(height: AppSpace.sm),
              TextField(
                controller: _requester,
                decoration: const InputDecoration(
                  border: OutlineInputBorder(),
                  labelText: '성함 · 직함 (선택)',
                ),
              ),
              const SizedBox(height: AppSpace.sm),
              TextField(
                controller: _contact,
                decoration: const InputDecoration(
                  border: OutlineInputBorder(),
                  labelText: '회신받으실 연락처 (이메일 또는 전화) *',
                ),
              ),
              if (_error != null) ...[
                const SizedBox(height: AppSpace.sm),
                Text(
                  _error!,
                  style: text.bodySmall?.copyWith(color: AppColors.rising),
                ),
              ],
              const SizedBox(height: AppSpace.md),
              SizedBox(
                width: double.infinity,
                child: FilledButton(
                  onPressed: _sending ? null : _submit,
                  child: Text(_sending ? '접수 중…' : '정정 요청 접수'),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// 운영 사실 카드 — 숙제량 · 시험 횟수 · 수업 횟수 · 1회 수업.
///
/// 근거 건수에 따라 말할 수 있는 것이 다르다. 1건이면 숫자를 내지 않고
/// 인용문만 보여준다 — 한 사람의 아이 반 이야기를 그 학원의 사실로
/// 적으면 그건 측정이 아니라 확대다.
class _FactCards extends StatelessWidget {
  final Academy academy;
  const _FactCards({required this.academy});

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    // 파생값(주당 수업시간)을 맨 앞에. 학부모가 가장 먼저 보는 숫자다.
    final keys = academy.facts.keys.toList()
      ..sort((a, b) {
        if (a.startsWith('derived.') != b.startsWith('derived.')) {
          return a.startsWith('derived.') ? -1 : 1;
        }
        return a.compareTo(b);
      });

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(AppSpace.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            for (final k in keys) _factRow(context, t, academy.facts[k]!),
          ],
        ),
      ),
    );
  }

  Widget _factRow(BuildContext context, ThemeData t, FactCard card) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 7),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SizedBox(
              width: 96,
              child: Text(
                card.label,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: t.textTheme.labelMedium,
              ),
            ),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    // 값이 없으면 숫자 자리를 비운다. '—'조차 값처럼
                    // 읽히므로 무엇이 없는지를 말로 적는다.
                    card.hasValue ? card.text! : '후기 ${card.n}건 · 값을 내기엔 부족',
                    style: t.textTheme.bodyLarge?.copyWith(
                      color: card.stale ? t.disabledColor : null,
                      fontWeight: card.hasValue ? FontWeight.w600 : null,
                    ),
                  ),
                  Text(
                    [
                      '후기 ${card.n}건',
                      if (card.stale) '1년 이상 지난 값',
                      if (card.disputed) '후기마다 달라 하나로 정하지 않음',
                    ].join(' · '),
                    style: t.textTheme.bodySmall?.copyWith(
                      color: t.disabledColor,
                    ),
                  ),
                  // 구간마다 값이 실제로 다르면 갈라서 보여준다. 합치면
                  // 어느 반에도 없는 평균이 된다.
                  for (final e in card.byBand.entries)
                    Padding(
                      padding: const EdgeInsets.only(top: 3),
                      child: Text(
                        '${e.value.label} · ${e.value.text ?? "근거 부족"}',
                        style: t.textTheme.bodySmall,
                      ),
                    ),
                ],
              ),
            ),
          ],
        ),
        if (card.quotes.isNotEmpty)
          Padding(
            padding: const EdgeInsets.only(left: 96, top: 4),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                for (final q in card.quotes.take(2))
                  _ClaimQuote(academy: academy, claim: q),
              ],
            ),
          ),
      ],
    ),
  );
}

/// 진입난이도 근거. 줄마다 인용문과 '이의'.
///
/// 근거를 못 보여주는 점수는 내지 않는다는 원칙의 화면 쪽 절반이다.
class _SelectivityEvidence extends StatelessWidget {
  final Academy academy;
  const _SelectivityEvidence({required this.academy});

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final rate = academy.disputeRate;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(AppSpace.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            for (final c in academy.selectivityEvidence)
              _ClaimQuote(academy: academy, claim: c, showLabel: true),
            // 얼마나 빠졌는지를 숨기지 않는다. 숨기면 그 자체가 왜곡이다 —
            // 취소가 불리한 근거만 지우는 통로가 될 수 있다.
            if (rate != null && rate.dropped > 0)
              Padding(
                padding: const EdgeInsets.only(top: AppSpace.sm),
                child: Text(
                  '근거 ${rate.total}건 중 ${rate.dropped}건이 이의로 제외됐습니다.',
                  style: t.textTheme.bodySmall?.copyWith(
                    color: t.disabledColor,
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// 인용문 한 줄 + 출처 + 이의.
class _ClaimQuote extends ConsumerWidget {
  final Academy academy;
  final ClaimEvidence claim;
  final bool showLabel;
  const _ClaimQuote({
    required this.academy,
    required this.claim,
    this.showLabel = false,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final t = Theme.of(context);
    final dead = !claim.isActive;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 5),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (showLabel)
                  Text(
                    claim.label,
                    style: t.textTheme.labelSmall?.copyWith(
                      color: dead ? t.disabledColor : t.colorScheme.primary,
                    ),
                  ),
                Text(
                  '“${claim.quote}”',
                  style: t.textTheme.bodySmall?.copyWith(
                    color: dead ? t.disabledColor : null,
                    decoration: dead ? TextDecoration.lineThrough : null,
                  ),
                ),
                Text(
                  [
                    postDateLabel(claim.postedAt, claim.dateSource),
                    // 왜 빠졌는지가 보여야 한다. 그냥 사라지면 다음 사람이
                    // 같은 이의를 다시 제기한다.
                    if (dead) claim.statusLabel!,
                    if (claim.revokedReason != null) claim.revokedReason!,
                  ].join(' · '),
                  style: t.textTheme.labelSmall?.copyWith(
                    color: t.disabledColor,
                  ),
                ),
              ],
            ),
          ),
          if (claim.url != null) ...[
            // 같은 원문은 근거 목록과 같은 번호를 쓴다.
            if (academy.sourceRefs[claim.url!] case final n?)
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: RefMark(n, small: true),
              ),
            IconButton(
              tooltip: '원문 보기',
              icon: const Icon(Icons.open_in_new, size: 16),
              onPressed: () => openExternal(claim.url!),
            ),
          ],
          if (!dead && ref.read(claimDisputeServiceProvider).enabled)
            TextButton(
              onPressed: () => _openDisputeSheet(context, ref),
              child: const Text('이의'),
            ),
        ],
      ),
    );
  }

  void _openDisputeSheet(BuildContext context, WidgetRef ref) {
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => _DisputeSheet(academy: academy, claim: claim),
    );
  }
}

/// 이의 접수 시트.
///
/// 사유를 반드시 받는다. 이유 모르는 제외는 나중에 지우지도 못하고
/// 남는다 — crawl_rules 가 reason 을 요구하는 것과 같은 이유다.
class _DisputeSheet extends ConsumerStatefulWidget {
  final Academy academy;
  final ClaimEvidence claim;
  const _DisputeSheet({required this.academy, required this.claim});

  @override
  ConsumerState<_DisputeSheet> createState() => _DisputeSheetState();
}

class _DisputeSheetState extends ConsumerState<_DisputeSheet> {
  DisputeReason? _reason;
  final _note = TextEditingController();
  bool _sending = false;
  bool _sent = false;

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    if (_reason == null || _sending) return;
    setState(() => _sending = true);
    try {
      await ref
          .read(claimDisputeServiceProvider)
          .submit(
            claimId: widget.claim.claimId,
            academyKey: widget.academy.id,
            claimKind: widget.claim.kind,
            quote: widget.claim.quote,
            reason: _reason!,
            note: _note.text.trim().isEmpty ? null : _note.text.trim(),
          );
      if (mounted) setState(() => _sent = true);
    } catch (e) {
      if (mounted) {
        setState(() => _sending = false);
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text('접수하지 못했습니다: $e')));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Padding(
      padding: EdgeInsets.only(
        left: AppSpace.md,
        right: AppSpace.md,
        top: AppSpace.md,
        bottom: MediaQuery.of(context).viewInsets.bottom + AppSpace.md,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('이 근거에 이의', style: t.textTheme.titleMedium),
          const SizedBox(height: AppSpace.sm),
          Text('“${widget.claim.quote}”', style: t.textTheme.bodySmall),
          const SizedBox(height: AppSpace.md),
          if (_sent) ...[
            Text(
              '접수됐습니다. 운영자가 확인한 뒤 다음 갱신에 반영됩니다.\n'
              '바로 지워지지 않는 이유: 접수가 곧 편집권이 되면 그것도 왜곡입니다.',
              style: t.textTheme.bodyMedium,
            ),
            const SizedBox(height: AppSpace.md),
            Align(
              alignment: Alignment.centerRight,
              child: FilledButton(
                onPressed: () => Navigator.of(context).pop(),
                child: const Text('닫기'),
              ),
            ),
          ] else ...[
            Wrap(
              spacing: AppSpace.sm,
              runSpacing: AppSpace.xs,
              children: [
                for (final r in DisputeReason.values)
                  ChoiceChip(
                    label: Text(r.label),
                    selected: _reason == r,
                    onSelected: (on) => setState(() => _reason = on ? r : null),
                  ),
              ],
            ),
            const SizedBox(height: AppSpace.sm),
            TextField(
              controller: _note,
              maxLength: 200,
              decoration: const InputDecoration(
                labelText: '덧붙일 말 (선택)',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: AppSpace.sm),
            Align(
              alignment: Alignment.centerRight,
              child: FilledButton(
                onPressed: _reason == null || _sending ? null : _send,
                child: Text(_sending ? '보내는 중…' : '이의 접수'),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _Row extends StatelessWidget {
  final String label;
  final String value;
  const _Row(this.label, this.value);

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 7),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(
          width: 88,
          child: Text(
            label,
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: Theme.of(context).textTheme.labelMedium,
          ),
        ),
        Expanded(
          child: Text(value, style: Theme.of(context).textTheme.bodyLarge),
        ),
      ],
    ),
  );
}

class _LayerLabel extends StatelessWidget {
  final String step;
  final String title;
  final bool verified;
  const _LayerLabel({
    required this.step,
    required this.title,
    required this.verified,
  });

  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    final color = verified ? AppColors.accentOn(dark) : AppColors.estimated;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: color.withValues(alpha: dark ? 0.14 : 0.10),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: color.withValues(alpha: 0.35)),
      ),
      child: Wrap(
        spacing: 8,
        runSpacing: 2,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          Text(
            step,
            style: TextStyle(
              fontSize: 11.5,
              fontWeight: FontWeight.w800,
              letterSpacing: 0.3,
              color: color,
            ),
          ),
          Text(
            title,
            style: Theme.of(
              context,
            ).textTheme.labelSmall?.copyWith(color: AppColors.inkOn(dark)),
          ),
        ],
      ),
    );
  }
}
