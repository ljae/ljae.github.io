import 'package:flutter/material.dart';

/// 탐색판 얼굴의 화면 머리 — 학군지도처럼 카드 격자가 없는 화면에 쓴다.
///
/// 오른쪽에 서비스 브랜드 그림(Google Flow 로 만든 것)을 깔고 왼쪽에 제목을
/// 얹는다. 그림은 장식이다 — 제목·설명·수치는 전부 글자로 있어서 그림이
/// 안 와도 내용은 그대로 남는다.
class ExploreBanner extends StatelessWidget {
  final String image;
  final String title;
  final String? subtitle;

  /// 제목 아래 꼬리표(수치 등). 비면 그리지 않는다.
  final List<String> tags;
  final Color glow;

  /// 판이 화면 높이를 다 써야 하는 화면(학습 경로)용 — 머리를 낮게 둔다.
  final bool compact;
  const ExploreBanner({
    super.key,
    required this.image,
    required this.title,
    this.subtitle,
    this.tags = const [],
    this.glow = const Color(0xFF0E3B36),
    this.compact = false,
  });

  @override
  Widget build(BuildContext context) {
    final narrow = MediaQuery.sizeOf(context).width < 640;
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
                    colors: [Colors.black, glow],
                  ),
                ),
              ),
            ),
            if (compact)
              // 낮은 머리에서 cover 로 채우면 그림의 가운데 띠만 남는다.
              // 높이에 맞춰 오른쪽에 통째로 세우고, 왼쪽 가장자리를 바탕에
              // 녹여 그림 테두리가 선으로 보이지 않게 한다.
              Positioned(
                top: 0,
                right: 0,
                bottom: 0,
                child: ShaderMask(
                  blendMode: BlendMode.dstIn,
                  shaderCallback: (r) => const LinearGradient(
                    colors: [Color(0x00FFFFFF), Color(0xFFFFFFFF)],
                    stops: [0.0, 0.45],
                  ).createShader(r),
                  child: Image.asset(
                    image,
                    fit: BoxFit.fitHeight,
                    errorBuilder: (_, _, _) => const SizedBox.shrink(),
                  ),
                ),
              )
            else
              Positioned.fill(
                child: Image.asset(
                  image,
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
              constraints: BoxConstraints(
                minHeight: compact ? (narrow ? 120 : 168) : (narrow ? 200 : 260),
              ),
              child: Padding(
                padding: EdgeInsets.fromLTRB(
                  narrow ? 18 : 32,
                  compact ? (narrow ? 18 : 28) : (narrow ? 28 : 48),
                  narrow ? 18 : 32,
                  compact ? (narrow ? 16 : 24) : (narrow ? 22 : 32),
                ),
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 560),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(
                        title,
                        style: TextStyle(
                          fontSize: compact ? (narrow ? 24 : 32) : (narrow ? 28 : 40),
                          height: 1.2,
                          fontWeight: FontWeight.w800,
                          letterSpacing: -1.2,
                          color: Colors.white,
                        ),
                      ),
                      // 좁은 화면의 낮은 머리에서는 설명을 접는다. 판이 들어갈 자리가 먼저다.
                      if (subtitle != null && !(compact && narrow)) ...[
                        SizedBox(height: compact ? 6 : 10),
                        Text(
                          subtitle!,
                          style: const TextStyle(
                            fontSize: 14,
                            height: 1.55,
                            color: Colors.white70,
                          ),
                        ),
                      ],
                      if (tags.isNotEmpty) ...[
                        SizedBox(height: compact ? 12 : 16),
                        Wrap(
                          spacing: 6,
                          runSpacing: 6,
                          children: [
                            for (final t in tags)
                              Container(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 11,
                                  vertical: 5,
                                ),
                                decoration: ShapeDecoration(
                                  color: Colors.white.withValues(alpha: 0.12),
                                  shape: const StadiumBorder(),
                                ),
                                child: Text(
                                  t,
                                  style: const TextStyle(
                                    fontSize: 12.5,
                                    fontWeight: FontWeight.w700,
                                    color: Colors.white,
                                  ),
                                ),
                              ),
                          ],
                        ),
                      ],
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
