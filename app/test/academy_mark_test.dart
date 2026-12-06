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

  test('표식 색은 실행마다 같다', () {
    expect(AcademyMonogram.stableHash('1000035161'),
        AcademyMonogram.stableHash('1000035161'));
    expect(AcademyMonogram.stableHash('a'), isNot(AcademyMonogram.stableHash('b')));
  });
}
