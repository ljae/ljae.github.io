import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:edutree/widgets/academy_mark.dart';

void main() {
  test('글자 표식은 지역 접두어와 업종어를 뗀 이름에서 온다', () {
    expect(AcademyMonogram.initials('대치정상수학학원'), '정상');
    expect(AcademyMonogram.initials('목동씨앤씨학원'), '씨앤');
    expect(AcademyMonogram.initials('생각하는황소 대치'), '생각');
    expect(AcademyMonogram.initials('Talk Place 어학원'), 'TP');
    expect(AcademyMonogram.initials('학원'), '학원');
  });

  test('브랜드 목록은 v1 과 v2 를 모두 읽는다', () {
    expect(parseAcademyBrands({'1': 'a.webp'})['1']!.file, 'a.webp');
    final v2 = parseAcademyBrands({
      'v': 2,
      'logos': {'1': 'a.webp', '2': 'b.webp'},
      'kinds': {'a.webp': 'logo', 'b.webp': 'picture'},
      'colors': {'a.webp': '#0C246C', 'b.webp': 'nope'},
    });
    expect(v2['1']!.isLogo, isTrue);
    expect(v2['1']!.color, const Color(0xFF0C246C));
    expect(v2['2']!.isLogo, isFalse);
    expect(v2['2']!.color, isNull);
    expect(parseAcademyBrands('broken'), isEmpty);
  });

  test('표식 색은 실행마다 같다', () {
    expect(AcademyMonogram.stableHash('1000035161'),
        AcademyMonogram.stableHash('1000035161'));
    expect(AcademyMonogram.stableHash('a'), isNot(AcademyMonogram.stableHash('b')));
  });
}
