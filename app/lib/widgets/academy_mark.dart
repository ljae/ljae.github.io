import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// 학원의 실제 브랜드 — 학원이 자기 홈페이지에 건 로고와 그 대표 색.
class AcademyBrand {
  final String file;

  /// 로고(흰 판 위에 얹는다) 인지, 판을 채우는 아이콘 그림인지.
  final bool isLogo;

  /// 로고에서 뽑은 대표 색. 흰·검·회색뿐인 로고면 없다.
  final Color? color;
  const AcademyBrand({required this.file, this.isLogo = true, this.color});
}

/// 학원 id → 브랜드. 파이프라인 `edutree/logos.py` 가 만든다.
///
/// 학원이 자기 홈페이지에 걸어 둔 로고·아이콘만 있다(robots.txt 확인,
/// 플랫폼 주소 제외, 빌더 기본 그림 제외, 사람이 본 제외 목록 반영). 파일이
/// 없거나 깨져도 빈 목록이다 — 그때는 모두 글자 표식으로 나온다.
final academyBrandsProvider =
    FutureProvider<Map<String, AcademyBrand>>((ref) async {
  try {
    final raw = await rootBundle.loadString('assets/brand/logos.json');
    return parseAcademyBrands(jsonDecode(raw));
  } catch (_) {
    return const {};
  }
});

/// v1(학원 → 그림)과 v2(`logos`·`kinds`·`colors`)를 모두 읽는다.
Map<String, AcademyBrand> parseAcademyBrands(Object? json) {
  if (json is! Map) return const {};
  if (json['v'] != 2) {
    return {
      for (final e in json.entries)
        if (e.value is String)
          '${e.key}': AcademyBrand(file: e.value as String),
    };
  }
  final logos = (json['logos'] as Map?) ?? const {};
  final kinds = (json['kinds'] as Map?) ?? const {};
  final colors = (json['colors'] as Map?) ?? const {};
  Color? parse(Object? hex) {
    if (hex is! String || hex.length != 7 || !hex.startsWith('#')) return null;
    final v = int.tryParse(hex.substring(1), radix: 16);
    return v == null ? null : Color(0xFF000000 | v);
  }

  return {
    for (final e in logos.entries)
      if (e.value is String)
        '${e.key}': AcademyBrand(
          file: e.value as String,
          isLogo: kinds[e.value] != 'picture',
          color: parse(colors[e.value]),
        ),
  };
}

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
    final logo = ref.watch(academyBrandsProvider).value?[id]?.file;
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

/// 카드·상세 머리의 바탕 — 학원마다 **제 브랜드**.
///
/// 예전에는 과목 그림(서비스가 만든 것)을 모든 학원이 나눠 썼다. 같은 과목
/// 학원 스무 곳이 같은 그림이면 카드가 학원을 말하지 못한다.
///
/// - 로고가 확인된 학원: 로고에서 뽑은 대표 색을 바탕으로 깔고, 오른쪽에
///   로고를 크게 세운다.
/// - 로고가 없는 학원: 이름에서 만든 글자 표식의 색을 바탕으로, 글자를 옅게
///   크게 깐다. **로고처럼 꾸미지 않는다** — 우리가 만든 표식이지 학원의
///   상표가 아니다. 글자와 색뿐이다.
///
/// 왼쪽은 비워 둔다 — 등수·이름이 그 위에 얹힌다.
class AcademyBrandBackdrop extends ConsumerWidget {
  final String id;
  final String name;

  /// 주면 로고를 이 크기로 오른쪽 위 모서리에 둔다. 글자가 판 폭을 다 쓰는
  /// 좁은 화면에서 로고가 이름을 덮지 않게 한다.
  final double? cornerTile;
  const AcademyBrandBackdrop({
    super.key,
    required this.id,
    required this.name,
    this.cornerTile,
  });

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final brand = ref.watch(academyBrandsProvider).value?[id];
    final base = brand == null
        ? AcademyMonogram.palette[
            AcademyMonogram.stableHash(id) % AcademyMonogram.palette.length]
        : (brand.color ?? const Color(0xFF2A2F3A));
    return LayoutBuilder(
      builder: (context, box) {
        final h = box.maxHeight.isFinite ? box.maxHeight : 200.0;
        final w = box.maxWidth.isFinite ? box.maxWidth : 320.0;
        final corner = cornerTile;
        final tile = corner ?? (h * 0.58).clamp(40.0, w * 0.42);
        return Stack(
          fit: StackFit.expand,
          children: [
            DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                  colors: [
                    Color.lerp(base, Colors.black, 0.72)!,
                    Color.lerp(base, Colors.black, 0.25)!,
                  ],
                ),
              ),
            ),
            if (brand != null)
              Positioned(
                right: corner != null ? 14 : w * 0.07,
                top: corner != null ? 12 : (h - tile) / 2,
                child: Container(
                  width: tile,
                  height: tile,
                  clipBehavior: Clip.antiAlias,
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(tile * 0.18),
                    boxShadow: const [
                      BoxShadow(color: Color(0x66000000), blurRadius: 24),
                    ],
                  ),
                  child: Image.network(
                    'logos/${brand.file}',
                    fit: BoxFit.cover,
                    filterQuality: FilterQuality.medium,
                    errorBuilder: (_, _, _) => const SizedBox.shrink(),
                  ),
                ),
              )
            else
              Positioned(
                right: w * 0.05,
                top: 0,
                bottom: 0,
                child: Center(
                  child: Text(
                    AcademyMonogram.initials(name),
                    maxLines: 1,
                    style: TextStyle(
                      fontSize: h * 0.46,
                      height: 1,
                      fontWeight: FontWeight.w900,
                      letterSpacing: -2,
                      color: Colors.white.withValues(alpha: 0.16),
                    ),
                  ),
                ),
              ),
          ],
        );
      },
    );
  }
}

/// 이 학원에 확인된 로고가 있나 — 바탕에 로고를 크게 세운 화면은 작은 표식을
/// 또 붙이지 않는다(같은 것을 두 번 말한다).
bool hasAcademyBrand(WidgetRef ref, String id) =>
    ref.watch(academyBrandsProvider).value?.containsKey(id) ?? false;
