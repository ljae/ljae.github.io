import 'package:flutter_test/flutter_test.dart';
import 'package:edutree/data/models.dart';
import 'package:edutree/widgets/app_shell.dart';

void main() {
  test('후기 링크의 작성일은 세 경우를 다른 말로 적는다', () {
    expect(postDateLabel('2026-11-14'), '작성 2026-11-14');
    expect(postDateLabel('2026-11-14T09:00:00'), '작성 2026-11-14');
    expect(postDateLabel('2026-11-24', 'discovery'), '작성 2026-11-24 무렵');
    expect(postDateLabel(null), '작성일 미확인');
    expect(postDateLabel(''), '작성일 미확인');
  });

  test('근거 행은 date_source 를 읽는다', () {
    final e = Evidence.fromJson({
      'source': 'naver_cafe',
      'url': 'https://cafe.naver.com/x/1',
      'posted_at': '2026-11-24',
      'date_source': 'discovery',
    });
    expect(postDateLabel(e.postedAt, e.dateSource), '작성 2026-11-24 무렵');
  });

  test('메뉴에 비교 노트가 없다', () {
    expect(navItems.map((n) => n.$1), isNot(contains('/compare')));
    expect(navItems.map((n) => n.$2), isNot(contains('비교 노트')));
  });
}
