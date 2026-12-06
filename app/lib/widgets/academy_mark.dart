import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// 학원 id → 로고 파일 이름. 파이프라인 `edutree/logos.py` 가 만든다.
///
/// 학원이 자기 홈페이지에 '로고' 라고 걸어 둔 그림만 있다(robots.txt 확인,
/// 플랫폼 주소 제외, 사람이 본 제외 목록 반영). 파일이 없거나 깨져도 빈
/// 목록이다 — 그때는 모두 글자 표식으로 나온다.
final academyLogosProvider = FutureProvider<Map<String, String>>((ref) async {
  try {
    final raw = await rootBundle.loadString('assets/brand/logos.json');
    return (jsonDecode(raw) as Map).cast<String, String>();
  } catch (_) {
    return const {};
  }
});

/// 학원마다 제 얼굴 — 같은 크기·같은 모서리의 정사각형.
///
/// 로고가 확인된 학원은 흰 바탕 위 로고(모두 256px 같은 판형으로 맞춰 둔
/// 것), 아니면 이름에서 만든 글자 표식. 표식의 색은 학원 id 로 정해서
/// 화면·회차가 바뀌어도 같은 학원은 같은 색이다. 표식은 우리가 만든
/// 것이지 학원의 상표가 아니므로 로고처럼 꾸미지 않는다 — 글자와 색뿐이다.
class AcademyMark extends ConsumerWidget {
  final String id;
  final String name;
  final double size;
  const AcademyMark({
    super.key,
    required this.id,
    required this.name,
    this.size = 44,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final logo = ref.watch(academyLogosProvider).value?[id];
    final radius = BorderRadius.circular(size * 0.24);
    final monogram = AcademyMonogram(id: id, name: name, size: size);
    return Semantics(
      label: '$name 표식',
      excludeSemantics: true,
      child: SizedBox.square(
        dimension: size,
        child: logo == null
            ? monogram
            : ClipRRect(
                borderRadius: radius,
                child: ColoredBox(
                  color: Colors.white,
                  child: Image.network(
                    'logos/$logo',
                    fit: BoxFit.cover,
                    filterQuality: FilterQuality.medium,
                    errorBuilder: (_, _, _) => monogram,
                    frameBuilder: (_, child, frame, sync) =>
                        frame == null && !sync ? monogram : child,
                  ),
                ),
              ),
      ),
    );
  }
}

class AcademyMonogram extends StatelessWidget {
  final String id;
  final String name;
  final double size;
  const AcademyMonogram({
    super.key,
    required this.id,
    required this.name,
    required this.size,
  });

  // 깊은 색 열 가지. 흰 글자가 모두 4.5:1 이상으로 읽힌다.
  static const palette = [
    Color(0xFF1F4E79),
    Color(0xFF2E5E4E),
    Color(0xFF6B2D5C),
    Color(0xFF7A3B12),
    Color(0xFF3B3F8C),
    Color(0xFF0F5C63),
    Color(0xFF7D2632),
    Color(0xFF4B4F18),
    Color(0xFF52357A),
    Color(0xFF2F4858),
  ];

  /// 회차·기기와 무관하게 같은 값(Dart 의 hashCode 는 보장하지 않는다).
  static int stableHash(String s) {
    var h = 0x811C9DC5;
    for (final c in s.codeUnits) {
      h = ((h ^ c) * 0x01000193) & 0xFFFFFFFF;
    }
    return h;
  }

  static final _region = RegExp(
    r'^(대치동?|목동|반포|잠실|서초|송파|강남|도곡|개포|방배|역삼|신천|문정|가락|방이|신목동|서울)\s*',
  );
  static final _trade = RegExp(
    r'\s*(\(.*\))?\s*(어학원|학원|교습소|아카데미|에듀|스쿨|센터|연구소|공부방)?$',
  );

  /// 표식 글자 — 지역 접두어와 업종어를 뗀 이름의 앞 두 글자(영문은 머리글자).
  static String initials(String name) {
    var core = name.replaceAll(_region, '').replaceAll(_trade, '').trim();
    if (core.isEmpty) core = name.trim();
    final latin = RegExp(r'^[A-Za-z]').hasMatch(core);
    if (latin) {
      final words = core.split(RegExp(r'[\s·&-]+')).where((w) => w.isNotEmpty);
      final caps = words.map((w) => w[0].toUpperCase()).take(2).join();
      return caps.length == 2
          ? caps
          : core.substring(0, core.length.clamp(0, 2)).toUpperCase();
    }
    return core.characters.take(2).toString();
  }

  @override
  Widget build(BuildContext context) {
    final base = palette[stableHash(id) % palette.length];
    return Container(
      width: size,
      height: size,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(size * 0.24),
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [Color.lerp(base, Colors.white, 0.12)!, base],
        ),
        border: Border.all(color: Colors.white.withValues(alpha: 0.18)),
      ),
      child: Text(
        initials(name),
        maxLines: 1,
        style: TextStyle(
          fontSize: size * 0.36,
          height: 1,
          fontWeight: FontWeight.w800,
          letterSpacing: -0.5,
          color: Colors.white,
        ),
      ),
    );
  }
}
