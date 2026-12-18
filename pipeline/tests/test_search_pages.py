"""Search landing pages must retain useful facts and stable identities."""
from copy import deepcopy
import json
import re
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pipeline.edutree.public_page_model import academy_model, validate_aliases
from pipeline.growth.inventory import inventory
from pipeline import seo


def academy(aid='100'):
    return dict(id=aid, name='테스트학원', displayName='테스트학원', regionId='banpo',
                address='서초구 예시로 10', subjects=['english'], capacity=50,
                registrationStatus='개원', registrationIds=[], gradeBands=['high'])


def test_registry_detail_keeps_unknown_facts_and_matches_metadata(tmp_path):
    a = academy()
    model = academy_model(a, evaluated=False)
    assert model['grades'] == []  # gradeBands with no evidence is insufficient.
    assert 'tuition' not in model
    assert model['contact']['phone'] is None
    urls = seo.academy_pages(tmp_path, [], [a], [{'id': 'banpo', 'name_ko': '반포'}])
    html = (tmp_path/'a/100.html').read_text()
    assert '대상 학년 미확인' in html
    assert '교습비, 정원' not in html and '비용 · 수업 시간' not in html
    assert 'tel:' not in html and 'aggregateRating' not in html
    assert '/#/academy/100?region=banpo' in html
    assert '트리스코어 0' not in html
    assert '<nav class="breadcrumb"' in html
    assert urls == ['https://openedu4u.com/a/100.html']


def test_basis_is_subject_specific_and_raw_codes_are_not_user_labels(tmp_path):
    a = academy()
    a['subjects'] = ['arts', 'general']
    a['gradeTarget'] = {'bandBasis': {'english': {'high': 'official'}}}
    assert academy_model(a, evaluated=True)['grades'] == []
    seo.academy_pages(tmp_path, [a], [], [{'id': 'banpo', 'name_ko': '반포'}])
    html = (tmp_path/'a/100.html').read_text()
    assert '예체능' in html and '과목 미확인' in html
    assert ' · arts' not in html and ' · general' not in html


def test_only_verified_aliases_generate_compatibility_pages(tmp_path):
    a = academy()
    a['registrationIds'] = ['99']
    row = dict(oldId='99', canonicalId='100', status='candidate')
    assert validate_aliases([row], {'100': a}) == {}
    row.update(status='verified', evidence={'address': 'same verified address'}, reviewedAt='2026-10-17')
    aliases = validate_aliases([row], {'100': a})
    urls = seo.academy_pages(tmp_path, [], [a], [{'id': 'banpo', 'name_ko': '반포'}], aliases=aliases)
    old = (tmp_path/'a/99.html').read_text()
    assert 'href="https://openedu4u.com/a/100.html"' in old
    assert '통합되었습니다' in old
    assert 'https://openedu4u.com/a/99.html' not in urls
    with pytest.raises(ValueError):
        validate_aliases([row, row], {'100': a})
    row['canonicalId'] = 'missing'
    with pytest.raises(ValueError):
        validate_aliases([row], {'100': a})


def test_semantic_lastmod_changes_only_with_substantive_content(tmp_path):
    url = 'https://openedu4u.com/'
    html = '<link rel="canonical" href="https://openedu4u.com/"><main>내용</main><p data-generated-at="true">2026-10-17</p>'
    file = tmp_path/'index.html'
    file.write_text(html)
    first = inventory(tmp_path, [url], today='2026-10-17')
    assert first['pages'][url]['semanticUpdatedAt'] is None
    file.write_text(html.replace('2026-10-17', '2026-10-18'))
    second = inventory(tmp_path, [url], previous=first, today='2026-10-18')
    assert second['pages'][url]['semanticUpdatedAt'] is None
    file.write_text(html.replace('내용', '새 주요 내용'))
    third = inventory(tmp_path, [url], previous=second, today='2026-10-19')
    assert third['pages'][url]['semanticUpdatedAt'] == '2026-10-19'
    fourth = inventory(tmp_path, [url], previous=third, today='2026-10-20')
    assert fourth['pages'][url]['semanticUpdatedAt'] == '2026-10-19'
    seo.write_sitemap(tmp_path, [url], fourth)
    assert '<lastmod>2026-10-19</lastmod>' in (tmp_path/'sitemap.xml').read_text()


def test_inventory_fails_on_removed_urls_and_broken_app_routes(tmp_path):
    (tmp_path/'index.html').write_text('<link rel="canonical" href="https://openedu4u.com/">')
    previous = {'pages': {'https://openedu4u.com/a/99.html': {}}}
    with pytest.raises(ValueError, match='UNEXPECTED_URL_REMOVAL'):
        inventory(tmp_path, ['https://openedu4u.com/'], previous=previous)
    (tmp_path/'index.html').write_text('<link rel="canonical" href="https://openedu4u.com/"><a href="/#/academy/99">상세</a>')
    with pytest.raises(ValueError, match='BROKEN_INTERNAL_LINKS'):
        inventory(tmp_path, ['https://openedu4u.com/'])


def test_inventory_preserves_compatibility_urls_between_deployments(tmp_path):
    (tmp_path/'a').mkdir()
    url = 'https://openedu4u.com/a/100.html'
    html = f'<link rel="canonical" href="{url}">'
    (tmp_path/'a/100.html').write_text(html)
    (tmp_path/'a/99.html').write_text(html)
    first = inventory(tmp_path, [url], aliases={'99': '100'})
    (tmp_path/'a/99.html').unlink()
    with pytest.raises(ValueError, match='UNEXPECTED_URL_REMOVAL'):
        inventory(tmp_path, [url], previous=first)
    with pytest.raises(ValueError, match='INVALID_COMPATIBILITY_PAGE'):
        inventory(tmp_path, [url], previous=first, aliases={'99': '100'})


def test_reviewed_unavailable_page_preserves_url_without_stale_claims(tmp_path):
    url = 'https://openedu4u.com/'
    old = 'https://openedu4u.com/a/99.html'
    (tmp_path/'index.html').write_text(f'<link rel="canonical" href="{url}">')
    row = dict(id='99', name='이전 학원', status='reviewed', reviewedAt='2026-10-18', evidence={'prior': 'deployed snapshot'})
    notices = seo.unavailable_academy_pages(tmp_path, [row], {}, {})
    html = (tmp_path/'a/99.html').read_text()
    assert 'noindex, follow' in html
    assert '폐원이나 이전을 확인한 것은 아닙니다' in html
    assert 'tel:' not in html and 'aggregateRating' not in html
    first = inventory(tmp_path, [url], previous={'pages': {old: {}}}, notices=notices)
    assert first['unavailableUrls'] == {old: '2026-10-18'}
    assert old not in first['pages']
    with pytest.raises(ValueError, match='UNEXPECTED_URL_REMOVAL'):
        inventory(tmp_path, [url], previous=first)
    (tmp_path/'a/99.html').write_text(html.replace('noindex, follow', 'index, follow'))
    with pytest.raises(ValueError, match='INVALID_UNAVAILABLE_PAGE'):
        inventory(tmp_path, [url], notices=notices)
    assert seo.unavailable_academy_pages(tmp_path, [row], {'99': academy('99')}, {}) == {}
    with pytest.raises(ValueError, match='UNREVIEWED_MERGED_ID'):
        seo.unavailable_academy_pages(tmp_path, [row], {'100': {**academy(), 'registrationIds': ['99']}}, {})


def test_search_snippet_pilot_uses_recorded_facts_and_keeps_controls():
    a=academy('100');a['address']='서울특별시 서초구 예시로 10'
    a['gradeTarget']={'bandBasis':{'english':{'high':'official'}}}
    m=academy_model(a,evaluated=False)
    title,desc=seo.search_metadata(a,m,'반포',{'100'})
    assert '영어' in title and a['address'] in desc
    assert '공식 안내' in desc
    assert '후기' not in title+desc and '추천' not in title+desc
    old_title,old_desc=seo.search_metadata(a,m,'반포',set(),{'100'})
    assert old_title=='테스트학원 · 반포 학원 정보 | 학원실록'
    assert old_desc=='반포 테스트학원의 주소와 공시 등록 정보를 살펴보세요. 대상: 영어 고등.'
    a['gradeTarget']={};a['subjects']=['general'];a['tel']=None
    title,desc=seo.search_metadata(a,academy_model(a,evaluated=False),'반포',{'100'})
    assert '대상:' not in desc and '영어' not in desc and '전화:' not in desc


def test_pages_outside_the_pilot_say_what_the_page_knows():
    a = academy('200'); a['address'] = '서울특별시 서초구 예시로 10'
    a['score'] = {'sampleSize': 14}
    a['subjectScores'] = {'english': {'isRanked': True, 'rankInRegion': 3,
                                      'regionRankedCount': 40, 'sampleSize': 14}}
    title, desc = seo.search_metadata(a, academy_model(a, evaluated=True), '반포', set(), set())
    assert title == '테스트학원 | 반포 영어 학원 · 후기 근거 14건 | 학원실록'
    assert '반포 영어 후기 순위 3위/40곳(표본 14건)' in desc and a['address'] in desc
    a['subjectScores'] = {}
    _, desc = seo.search_metadata(a, academy_model(a, evaluated=True), '반포', set(), set())
    assert '표본 부족으로 순위 제외' in desc and '순위 3위' not in desc
    a['score'] = {}
    title, desc = seo.search_metadata(a, academy_model(a, evaluated=False), '반포', set(), set())
    assert '후기' not in title + desc and '추천' not in title + desc


def test_analytics_instrumentation_does_not_fake_article_freshness():
    from pipeline.growth.inventory import semantic_hash
    old='<head></head><main>Academy facts</main>'
    new=old.replace('</head>', '\n<!-- analytics:non-content:start --><script defer src="/analytics.js"></script><!-- analytics:non-content:end --></head>')
    assert semantic_hash(old)==semantic_hash(new)
    assert semantic_hash(new.replace('Academy facts','New verified academy facts'))!=semantic_hash(old)


def test_current_pilot_and_recovered_identity_inputs_have_public_evidence():
    root=Path(__file__).resolve().parents[2]
    entities={str(a['id']):a for f in ['academies','registry'] for a in json.loads((root/'app/assets/data'/f'{f}.json').read_text())}
    pilot=json.loads((root/'pipeline/data/search_content_pilot.json').read_text())
    assert len(pilot['treatmentIds'])==4 and not set(pilot['treatmentIds'])&set(pilot['controlIds'])
    # The experiment keeps its original assignments when a registration drops
    # out of a later NEIS snapshot. Only current entities receive snippets;
    # URL continuity is checked separately against the deployed manifest.
    for aid in set(pilot['treatmentIds']) & entities.keys():
        assert entities[aid]['address'] and set(entities[aid]['subjects'])-{'general'}
    mappings=json.loads((root/'pipeline/data/url_aliases.json').read_text())['entries']
    reviewed=validate_aliases(mappings,entities)
    assert reviewed['3000052565']=='3000030824'
    assert reviewed['3000052139']=='3000052110'


def test_missing_pilot_registration_does_not_block_or_create_a_phantom_page(tmp_path):
    pilot_path = seo.ROOT / 'pipeline/data/search_content_pilot.json'
    before = pilot_path.read_bytes()
    pilot = json.loads(before)
    present, absent = pilot['treatmentIds'][:2]
    urls = seo.academy_pages(tmp_path, [], [academy(present)],
                             [{'id': 'banpo', 'name_ko': '반포'}])
    assert urls == [f'{seo.SITE}/a/{present}.html']
    assert not (tmp_path / 'a' / f'{absent}.html').exists()
    assert pilot_path.read_bytes() == before  # Do not silently reassign the cohort.


def test_subject_directories_link_every_academy_including_unknown_subjects(tmp_path):
    from pipeline.growth.inventory import PageParser
    regions = [{'id': 'banpo', 'name_ko': '반포'}]
    rows = [academy(str(i)) for i in range(100, 112)]
    rows[0]['subjects'] = ['english', 'math']
    rows[1]['subjects'] = []
    rows[2]['subjects'] = ['general']
    rows[3]['subjects'] = ['unrecognized']
    rows[-1]['name'] = rows[-1]['displayName'] = '학원 <안내> & 상담'
    urls = seo.subject_pages(tmp_path, regions, rows[:5], rows[5:])
    assert set(urls) == {f'{seo.SITE}/g/banpo/{s}.html' for s in ('english', 'math', 'general')}
    linked = set()
    for url in urls:
        document = (tmp_path / url.removeprefix(seo.SITE + '/')).read_text()
        parser = PageParser()
        parser.feed(document)
        assert parser.canonical == url and not parser.noindex
        links = [link for link in parser.links if link.startswith('/a/')]
        assert len(links) == len(set(links))
        linked.update(links)
        assert 'aggregateRating' not in document
        assert 'ItemListUnordered' in document
        import re
        data = [json.loads(block) for block in re.findall(
            r'<script type="application/ld\+json">(.*?)</script>', document, re.S)]
        listing = next(block['mainEntity'] for block in data if block.get('@type') == 'CollectionPage')
        assert listing['numberOfItems'] == len(links)
        assert [item['url'] for item in listing['itemListElement']] == [seo.SITE + link for link in links]
    assert linked == {f'/a/{a["id"]}.html' for a in rows}
    english = (tmp_path / 'g/banpo/english.html').read_text()
    assert '학원 &lt;안내&gt; &amp; 상담' in english
    unknown = (tmp_path / 'g/banpo/general.html').read_text()
    assert '과목 미확인' in unknown and 'unrecognized' not in unknown


def test_region_hubs_offer_static_subject_links_and_keep_app_action(tmp_path):
    regions = [{'id': 'banpo', 'name_ko': '반포', 'dong_list': ['반포동']}]
    rows = [academy(), {**academy('101'), 'subjects': ['general']}]
    seo.region_pages(tmp_path, regions, [], rows, [], {})
    document = (tmp_path / 'g/banpo.html').read_text()
    assert 'href="/g/banpo/english.html"' in document
    assert 'href="/g/banpo/general.html"' in document
    assert 'href="/#/rank?region=banpo"' in document
    assert '</li><ul>' not in document


def test_browse_page_connects_regions_subjects_and_learning_tracks(tmp_path):
    from pipeline.growth.inventory import PageParser
    regions = [{'id': 'banpo', 'name_ko': '반포', 'dong_list': ['반포동']}]
    tracks = [{'id': 'english_middle', 'title': '중등 영어', 'grade_band': 'middle'}]
    urls = seo.browse_page(tmp_path, regions, [], [academy()], tracks)
    parser = PageParser()
    parser.feed((tmp_path / 'browse/index.html').read_text())
    assert urls == [f'{seo.SITE}/browse/'] and parser.canonical == urls[0]
    assert {'/g/banpo.html', '/g/banpo/english.html', '/t/english_middle.html'} <= set(parser.links)
    assert '/g/banpo/math.html' not in parser.links


def test_search_metadata_includes_consistent_accessible_share_cards():
    from html.parser import HTMLParser
    class Metadata(HTMLParser):
        def __init__(self):
            super().__init__()
            self.values = {}
        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            if tag == 'meta':
                self.values[a.get('name') or a.get('property')] = a.get('content')
    title, desc = '학원 <안내> & 비교', '주소와 "등록 정보"'
    document = seo.page(title, desc, f'{seo.SITE}/g/banpo.html', '<h1>반포</h1>')
    parser = Metadata()
    parser.feed(document)
    assert parser.values['twitter:title'] == parser.values['og:title'] == title
    assert parser.values['twitter:description'] == parser.values['description'] == desc
    assert parser.values['twitter:image'] == parser.values['og:image']
    assert parser.values['twitter:image:alt'] == parser.values['og:image:alt']
    assert parser.values['og:image:width'] == '1200'
    assert parser.values['og:image:height'] == '630'


def test_homepage_has_useful_html_navigation_before_flutter_loads():
    from pipeline.growth.inventory import PageParser
    document = (seo.ROOT / 'app/web/index.html').read_text()
    parser = PageParser()
    parser.feed(document)
    assert '/browse/' in parser.links
    assert all(f'/g/{region}.html' in parser.links for region in ('daechi', 'mokdong', 'banpo', 'jamsil'))
    assert '학원 정보를<br>불러오고 있어요</h1>' not in document


def test_reachability_gate_does_not_treat_app_hash_links_as_directory_links(tmp_path):
    home, detail = f'{seo.SITE}/', f'{seo.SITE}/a/100.html'
    (tmp_path / 'a').mkdir()
    (tmp_path / 'a/100.html').write_text(f'<link rel="canonical" href="{detail}">')
    template = f'<link rel="canonical" href="{home}"><a href="{{}}">학원 정보</a>'
    (tmp_path / 'index.html').write_text(template.format('/#/academy/100'))
    with pytest.raises(ValueError, match='UNREACHABLE_SEARCH_PAGES'):
        inventory(tmp_path, [home, detail], require_reachable=True)
    (tmp_path / 'index.html').write_text(template.format('/a/100.html'))
    result = inventory(tmp_path, [home, detail], require_reachable=True)
    assert not result['issues']


def test_mechanical_url_changes_are_recorded_without_a_hand_written_entry(tmp_path):
    """11-29: one merged registration and six vanished ids blocked two deploys."""
    url = 'https://openedu4u.com/'
    (tmp_path/'index.html').write_text(f'<link rel="canonical" href="{url}">')
    previous = {'pages': {f'https://openedu4u.com/a/{i}.html': {} for i in ('99', '98', '100')},
                'academyNames': {'98': '사라진학원'}}
    entities = {'100': {**academy(), 'registrationIds': ['100', '99']}}
    aliases = seo.automatic_aliases(previous, entities, {})
    assert aliases == {'99': '100'}
    notices, names = seo.automatic_notices(tmp_path, previous, entities, aliases, {}, '2026-11-30')
    assert notices == {'98': '2026-11-30'} and names == {'98': '사라진학원'}
    html = (tmp_path/'a/98.html').read_text()
    assert '사라진학원' in html and 'noindex, follow' in html
    # The first check date is kept on later deployments.
    later = {'pages': {}, 'unavailableUrls': {'https://openedu4u.com/a/98.html': '2026-11-30'}}
    assert seo.automatic_notices(tmp_path, later, entities, aliases, {}, '2026-12-05')[0] == {'98': '2026-11-30'}
    # A reviewed record or a recovered entity takes precedence.
    assert seo.automatic_notices(tmp_path, previous, entities, aliases, {'98': '2026-11-01'}, '2026-11-30')[0] == {}
    assert seo.automatic_notices(tmp_path, previous, {**entities, '98': academy('98')}, aliases, {}, '2026-11-30')[0] == {}


def test_mass_academy_url_removal_still_needs_a_person(tmp_path):
    previous = {'pages': {f'https://openedu4u.com/a/{i}.html': {} for i in range(1000, 1040)}}
    with pytest.raises(ValueError, match='MASS_ACADEMY_URL_REMOVAL'):
        seo.automatic_notices(tmp_path, previous, {}, {}, {}, '2026-11-30')
    notices, _ = seo.automatic_notices(tmp_path, previous, {}, {}, {}, '2026-11-30', allow_removals=True)
    assert len(notices) == 40


def test_ambiguous_registration_owner_is_not_aliased():
    previous = {'pages': {'https://openedu4u.com/a/99.html': {}}}
    entities = {'100': {**academy(), 'registrationIds': ['99']},
                '101': {**academy('101'), 'registrationIds': ['99']}}
    assert seo.automatic_aliases(previous, entities, {}) == {}


def test_ids_from_before_the_page_record_get_a_notice_not_a_404(tmp_path):
    """12-02: 223 ids removed before the page record (10-17) stayed 404 in Search Console."""
    record = {'checkedAt': '2026-12-02', 'academies': {
        '97': {'name': '옛학원', 'lastSeen': '2026-09-01'},
        '99': {'name': '흡수된관', 'lastSeen': '2026-09-01'},
        '100': {'name': '돌아온학원', 'lastSeen': '2026-09-01'}}}
    entities = {'100': {**academy(), 'registrationIds': ['100', '99']}}
    notices, names = seo.retired_academy_notices(tmp_path, record, entities, {'99': '100'}, {})
    assert notices == {'97': '2026-12-02'} and names == {'97': '옛학원'}
    html = (tmp_path/'a/97.html').read_text()
    assert '옛학원' in html and 'noindex, follow' in html
    assert seo.retired_academy_notices(tmp_path, record, entities, {}, {'97': '2026-11-30'})[0] == {}


def test_moved_and_split_pages_point_to_their_successors(tmp_path):
    for p in ('openedu/assessment.html', 't/math_elem_low.html', 't/math_elem_high.html'):
        (tmp_path/p).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path/p).write_text('x')
    record = {'legacyPages': {'/assessment.html': ['/openedu/assessment.html'],
                              '/t/math_elementary.html': ['/t/math_elem_low.html', '/t/math_elem_high.html'],
                              '/t/gone.html': ['/t/missing.html']}}
    assert seo.legacy_pages(tmp_path, record) == 2
    moved = (tmp_path/'assessment.html').read_text()
    assert 'url=https://openedu4u.com/openedu/assessment.html' in moved
    assert 'rel="canonical" href="https://openedu4u.com/openedu/assessment.html"' in moved
    split = (tmp_path/'t/math_elementary.html').read_text()
    assert 'noindex, follow' in split and '/t/math_elem_low.html' in split and '/t/math_elem_high.html' in split
    assert not (tmp_path/'t/gone.html').exists()


def test_llms_txt_states_only_current_rules_and_lists_topic_pages(tmp_path):
    a = {**academy(), 'subjectScores': {'english': {'isRanked': True, 'rankInRegion': 1, 'sampleSize': 4, 'total': 61.2}},
         'gradeBandsBySubject': {'english': ['high']}}
    seo.write_llms_txt(tmp_path, {'academies': 1, 'schools': 0, 'mentions': 0},
                       {'generatedAt': '2026-12-01T05:00:00+00:00'}, [{'id': 'banpo', 'name_ko': '반포'}], [a])
    text = (tmp_path/'llms.txt').read_text()
    assert 'https://openedu4u.com/g/banpo/english.html' in text and '2026-12-01' in text
    assert '교습비는 비교하지 않습니다' in text and '교습비·정원·등록상태는' not in text
    assert '미만은 순위를 매기지 않습니다' not in text
    full = (tmp_path/'llms-full.txt').read_text()
    assert '1. [테스트학원](https://openedu4u.com/a/100.html) — 후기 근거 4건, 트리스코어 61, 표본 부족' in full



# --- 검색 색인 · 학원별 JSON · /explore/ (2026-12-06) ---

def ranked_academy(aid='200'):
    a = academy(aid)
    a.update(name='대치테스트수학학원', displayName='테스트수학', regionId='banpo', subjects=['math'],
             score={'sampleSize': 30, 'total': 61.2, 'isRanked': True},
             subjectScores={'math': {'isRanked': True, 'rankInRegion': 1, 'regionRankedCount': 9,
                                     'sampleSize': 30, 'total': 61.2}},
             gradeTarget={'bandBasis': {'math': {'middle': 'registered'}}},
             evidence=[{'url': 'https://blog.example/1', 'title': '후기'}, {'url': 'javascript:x'}])
    return a


REGIONS = [{'id': 'banpo', 'name_ko': '반포'}]


def test_search_index_carries_page_facts_and_no_score_without_evidence(tmp_path):
    ranked, bare = ranked_academy(), academy('100')
    index = seo.agent_data(tmp_path, [ranked], [bare], REGIONS, {'generatedAt': '2026-12-06T00:00:00'})
    rows = {r['id']: r for r in json.loads((tmp_path/'search-index.json').read_text())['academies']}
    assert index['count'] == 2
    assert rows['200']['ranks']['math'] == {'rank': 1, 'of': 9, 'sample': 30, 'score': 61.2, 'thinSample': False}
    assert rows['200']['grades'] == {'math': ['middle']}
    assert rows['200']['registeredName'] == '대치테스트수학학원'
    # Registry-only academy: no score, no grades, no sample — unknown stays unknown.
    assert 'ranks' not in rows['100'] and 'grades' not in rows['100'] and 'sample' not in rows['100']
    detail = json.loads((tmp_path/'a/100.json').read_text())
    assert detail['score'] is None and detail['evidence'] == []
    assert detail['canonicalPath'] == '/a/100.html'
    ranked_detail = json.loads((tmp_path/'a/200.json').read_text())
    assert [e['url'] for e in ranked_detail['evidence']] == ['https://blog.example/1']


def test_explore_page_lists_ranked_rows_and_declares_search(tmp_path):
    urls = seo.explore_page(tmp_path, REGIONS, [ranked_academy()], [academy('100')])
    html = (tmp_path/'explore/index.html').read_text()
    assert urls == ['https://openedu4u.com/explore/']
    assert 'href="/a/200.html"' in html and '<span class="rk">1</span>' in html and '반포 수학' in html
    assert 'href="/a/100.html"' not in html  # 순위 없는 학원은 처음 카드에 없다
    assert 'SearchAction' in html and '/search-index.json' in html
    assert 'name="region" value="banpo"' in html and 'name="band"' in html
    assert 'data-count="ranked:1">1<' in html  # 필터 옆 학원 수
    assert '표본 부족' not in html  # 표본 30건


def test_site_chrome_does_not_move_semantic_lastmod(tmp_path):
    from pipeline.growth.inventory import semantic_hash
    with_chrome = seo.page('t', 'd', 'https://openedu4u.com/x', '<p>본문</p>', json_alternate='/a/1.json')
    without = re.sub(r'<!-- site-chrome:start -->.*?<!-- site-chrome:end -->', '', with_chrome, flags=re.S)
    assert '/search.js' in with_chrome and 'role="search"' in with_chrome
    assert semantic_hash(with_chrome) == semantic_hash(without)


def test_not_found_page_forwards_app_routes_to_hash_addresses():
    """/rank 같은 앱 화면 주소는 정적 파일이 없어 404 가 된다. 404 가 앱 주소로 넘긴다."""
    html = seo.not_found_page()
    head = html[html.index("<head>"):html.index("</head>")]
    script = head[head.index("<script>"):head.index("</script>")]
    assert head.index("<script>") < head.index("<meta charset")  # 그리기 전에 넘긴다
    pattern = re.search(r"if\((/.*/)\.test\(p\)\)", script).group(1)[1:-1]
    rx = re.compile(pattern.replace("\\/", "/"))
    for path in ("/rank", "/map", "/tree", "/calendar", "/academy/123", "/board/abc"):
        assert rx.search(path), path
    for path in ("/a/123.html", "/explore", "/rankings", ""):
        assert not rx.search(path), path
    assert "location.replace('/#'+p+location.search)" in script
    assert "noindex, follow," in html


# ── 후기 근거 없는 학원 상세는 noindex 로 남는다 (2026-12-11) ─────────────

def _scored(aid, sample):
    return {**academy(aid), 'score': {'sampleSize': sample, 'total': 50, 'isRanked': sample > 0}}


def test_academy_without_evidence_is_live_noindex_and_out_of_sitemap(tmp_path):
    regions = [{'id': 'banpo', 'name_ko': '반포'}]
    held = []
    urls = seo.academy_pages(tmp_path, [_scored('100', 12), _scored('101', 0)], [academy('102')],
                             regions, held=held)
    base = 'https://openedu4u.com/a/'
    assert urls == [base + '100.html']
    assert held == [base + '101.html', base + '102.html']
    assert 'noindex, follow' in (tmp_path/'a/101.html').read_text()
    assert 'noindex, follow' in (tmp_path/'a/102.html').read_text()
    assert 'noindex' not in (tmp_path/'a/100.html').read_text()
    # Without [held] the old behaviour stays: every page indexable.
    assert len(seo.academy_pages(tmp_path, [_scored('101', 0)], [], regions)) == 1


def test_moving_a_page_to_held_is_not_a_removal(tmp_path):
    url = 'https://openedu4u.com/a/100.html'
    (tmp_path/'a').mkdir()

    def write(robots):
        (tmp_path/'a/100.html').write_text(
            f'<link rel="canonical" href="{url}"><meta name="robots" content="{robots}, follow">')
    write('index')
    (tmp_path/'index.html').write_text('<link rel="canonical" href="https://openedu4u.com/">')
    first = inventory(tmp_path, ['https://openedu4u.com/', url], today='2026-12-10')
    write('noindex')
    second = inventory(tmp_path, ['https://openedu4u.com/'], previous=first, held=[url])
    assert second['heldUrls'] == [url] and second['removed'] == []
    # Held pages must really be noindex …
    write('index')
    with pytest.raises(ValueError, match='INVALID_HELD_PAGE'):
        inventory(tmp_path, ['https://openedu4u.com/'], previous=first, held=[url])
    # … and a held page that then disappears is still a removal.
    with pytest.raises(ValueError, match='UNEXPECTED_URL_REMOVAL'):
        inventory(tmp_path, ['https://openedu4u.com/'], previous=second)


def test_ranking_hub_states_counts_and_links_every_subject_page(tmp_path):
    regions = [{'id': 'banpo', 'name_ko': '반포', 'dong_list': ['반포동']}]
    ranked = {**_scored('100', 12), 'subjectScores': {'english': {
        'sampleSize': 12, 'total': 61, 'rankInRegion': 1, 'isRanked': True}}}
    meta = {'generatedAt': '2026-12-11T00:00:00', 'mentionCount': 1234,
            'weights': {'reputation': 0.35, 'selectivity': 0.35, 'momentum': 0.15, 'transparency': 0.15}}
    assert seo.ranking_hub_page(tmp_path, regions, [ranked], [academy('101')], meta) == [
        'https://openedu4u.com/ranking/']
    html = (tmp_path/'ranking/index.html').read_text()
    assert '학원·교습소 2곳' in html and '1,234건' in html and '2026-12-11' in html
    assert '/g/banpo/english.html' in html and '/a/100.html' in html
    assert '"FAQPage"' in html and 'index, follow' in html


def test_agent_feeds_match_the_ranking_and_keep_unknown_grades_out_of_bands(tmp_path):
    regions = [{'id': 'banpo', 'name_ko': '반포', 'dong_list': ['반포동']}]
    first = {**_scored('100', 12), 'gradeBandsBySubject': {'english': ['elem_high']},
             'subjectScores': {'english': {'sampleSize': 12, 'total': 61, 'rankInRegion': 1, 'isRanked': True}}}
    second = {**_scored('102', 3), 'gradeBandsBySubject': {},
              'subjectScores': {'english': {'sampleSize': 3, 'total': 55, 'rankInRegion': 2, 'isRanked': True}}}
    meta = {'generatedAt': '2026-12-11T00:00:00'}
    seo.agent_feeds(tmp_path, regions, [second, first], [academy('101')], meta)
    feed = json.loads((tmp_path/'g/banpo/english.json').read_text())
    assert [r['id'] for r in feed['ranked']] == ['100', '102']
    assert feed['registeredCount'] == 3 and feed['rankedCount'] == 2 and feed['asOf'] == '2026-12-11'
    assert feed['ranked'][1]['thinSample'] is True
    assert [r['id'] for r in feed['bands']['elem_high']] == ['100'] and feed['unknownGradeCount'] == 1
    assert feed['sourcePage'] == 'https://openedu4u.com/g/banpo/english.html'
    md = (tmp_path/'g/banpo/english.md').read_text()
    assert '| 2 |' in md and '(표본 부족)' in md and '추천이 아니라' in md
    hub = json.loads((tmp_path/'ranking/index.json').read_text())
    assert hub['regions'][0]['subjects'][0]['top'][0]['id'] == '100'
    spec = json.loads((tmp_path/'openapi.json').read_text())
    assert '/g/{region}/{subject}.json' in spec['paths']


def test_academy_detail_and_json_expose_evidence_dates_pillars_profile_and_schema(tmp_path):
    regions = [{'id': 'daechi', 'name_ko': '대치', 'dong_list': ['대치동']}]
    a = ranked_academy('200')
    a.update(
        regionId='daechi', dong='대치동', aliases=['테수', '테스트'], establishedOn='2015-03-02',
        lat=37.501, lng=127.067, tel='02-555-1234', homepage='https://example.com',
        score={'sampleSize': 30, 'total': 61.2, 'isRanked': True, 'reputation': 55.4,
               'selectivity': 72.0, 'momentum': 60.5, 'transparency': 95.0,
               'positiveRate': 82.5, 'momentumDirection': 'rising', 'selectivityTier': 'high'},
        evidence=[{'url': 'https://blog.example/1', 'title': '후기 1', 'posted_at': '2026-10-03', 'source': 'naver_blog'}],
        aspects={'커리큘럼': {'label': '커리큘럼·진도', 'n': 12, 'positive': 10, 'negative': 2}},
        profile={'generatedAt': '2026-11-01',
                 'homework': {'load': '중상', 'note': '과제가 꾸준한 편입니다.',
                              'quotes': [{'quote': '숙제가 매일 나옵니다', 'url': 'https://blog.example/1', 'postedAt': '2026-10-03'}]}},
    )
    seo.academy_pages(tmp_path, [a], [academy('100')], regions, {'generatedAt': '2026-12-15T00:00:00'})
    seo.agent_data(tmp_path, [a], [academy('100')], regions, {'generatedAt': '2026-12-15T00:00:00'})
    html = (tmp_path/'a/200.html').read_text()
    assert '(2026-10-03)' in html and '긍정률 82.5%' in html and '후기 기반 학원 프로필' in html
    assert '"alternateName"' in html and '"foundingDate": "2015-03-02"' in html and '"GeoCoordinates"' in html
    assert '"@type": "WebPage"' in html and '"dateModified": "2026-12-15"' in html and '"SpeakableSpecification"' in html
    assert '"@type": "FAQPage"' in html
    assert 'article:modified_time' in html and '최종 업데이트' in html
    assert 'class="tldr"' in html and 'LAYER 1 · NEIS 공식 공시' in html and 'LAYER 2 · 검증 후기 분석' in html
    assert 'href="/a/200.md"' in html
    assert 'aggregateRating' not in html
    rec = json.loads((tmp_path/'a/200.json').read_text())
    assert rec['evidence'][0]['postedAt'] == '2026-10-03' and rec['evidence'][0]['source'] == 'naver_blog'
    assert rec['score']['reputation'] == 55.4 and rec['score']['positiveRate'] == 82.5
    assert rec['dong'] == '대치동' and rec['establishedOn'] == '2015-03-02'
    assert rec['profile']['homework']['load'] == '중상' and rec['aspects']['커리큘럼']['n'] == 12
    assert rec['markdownUrl'].endswith('/a/200.md') and rec['freshness']['updatedAt'] == '2026-12-15'
    assert rec['nextLinks']['calendar'].endswith('/calendar/')
    md = (tmp_path/'a/200.md').read_text()
    assert '최종 업데이트: 2026-12-15' in md and 'LAYER 1 · NEIS 공식 등록 사실' in md and '(2026-10-03)' in md
    assert not (tmp_path/'a/100.md').exists()
    # Registry-only academy still exposes no invented score or evidence.
    bare = json.loads((tmp_path/'a/100.json').read_text())
    assert bare['score'] is None and bare['evidence'] == [] and 'profile' not in bare
    # Freshness-only date bumps must not move semantic_hash.
    from pipeline.growth.inventory import semantic_hash
    h1 = semantic_hash(html)
    seo.academy_pages(tmp_path, [a], [academy('100')], regions, {'generatedAt': '2026-12-16T00:00:00'})
    h2 = semantic_hash((tmp_path/'a/200.html').read_text())
    assert h1 == h2


def test_school_techtree_calendar_and_well_known_agent_feeds(tmp_path):
    regions = [{'id': 'daechi', 'name_ko': '대치', 'dong_list': ['대치동'], 'tagline': '대치 학군'}]
    a = ranked_academy('200')
    a.update(regionId='daechi', dong='대치동', tel='02-555-1234', stages=['math_el'])
    schools = [{'id': '701', 'name': '대치초등학교', 'regionId': 'daechi', 'level': 'elementary',
                'levelLabel': '초등학교', 'dong': '대치동', 'foundation': '공립', 'assignment': '통학구역 1:1',
                'apartments': [{'name': '래미안대치팰리스', 'dong': '대치동', 'households': 1608, 'certain': True}]}]
    techtree = {'roadmap_milestones': [{'grade': 4, 'label': '본격 레이스'}],
                'destinations': [{'id': 'dest_med', 'label': '의대', 'axis': '국내입시', 'summary': '수학·과탐'}],
                'tracks': [{'id': 'math_el_low', 'title': '초등 수학', 'subject': 'math', 'grade_band': 'elem_low',
                            'summary': '사고력 중심', 'stages': [{'id': 'math_el', 'title': '사고력', 'goal': '개념'}]}]}
    cal = {'generatedAt': '2026-12-15T00:00:00', 'windowDays': 62,
           'events': [{'title': '대치 수학 설명회', 'url': 'https://blog.example/ev', 'regions': ['daechi'],
                       'dates': ['2026-12-20'], 'bands': ['elem_high']}]}
    meta = {'generatedAt': '2026-12-15T00:00:00',
            'weights': {'reputation': 0.35, 'selectivity': 0.35, 'momentum': 0.15, 'transparency': 0.15}}

    assert seo.method_page(tmp_path, meta) == ['https://openedu4u.com/method.html']
    assert (tmp_path/'method.md').is_file() and '평판 35%' in (tmp_path/'method.md').read_text()
    assert seo.calendar_pages(tmp_path, regions, cal, meta) == ['https://openedu4u.com/calendar/']
    cal_json = json.loads((tmp_path/'calendar/index.json').read_text())
    assert cal_json['count'] == 1 and cal_json['events'][0]['dates'] == ['2026-12-20']
    assert '대치 수학 설명회' in (tmp_path/'calendar/index.md').read_text()

    seo.agent_feeds(tmp_path, regions, [a], [], meta, schools=schools, techtree=techtree)
    reg_feed = json.loads((tmp_path/'g/daechi.json').read_text())
    assert reg_feed['schoolCount'] == 1 and reg_feed['schoolsJson'].endswith('/g/daechi/schools.json')
    sch_feed = json.loads((tmp_path/'g/daechi/schools.json').read_text())
    assert sch_feed['schools'][0]['apartments'][0]['name'] == '래미안대치팰리스'
    assert '래미안대치팰리스' in (tmp_path/'g/daechi/schools.md').read_text()
    assert json.loads((tmp_path/'s/index.json').read_text())['count'] == 1
    t_idx = json.loads((tmp_path/'t/index.json').read_text())
    assert t_idx['tracks'][0]['id'] == 'math_el_low'
    t_detail = json.loads((tmp_path/'t/math_el_low.json').read_text())
    assert t_detail['stages'][0]['academies'][0]['id'] == '200'

    spec = json.loads((tmp_path/'openapi.json').read_text())
    for path in ('/ranking/index.json', '/g/{region}.json', '/g/{region}/{subject}.json',
                 '/g/{region}/schools.json', '/t/index.json', '/t/{track}.json',
                 '/calendar/index.json', '/a/{id}.json', '/a/{id}.md', '/search-index.json', '/llms.txt'):
        assert path in spec['paths'], path
    assert 'AcademyDetail' in spec['components']['schemas']
    card = json.loads((tmp_path/'.well-known/agent-card.json').read_text())
    assert card['authentication']['schemes'] == ['none'] and len(card['skills']) >= 5
    cat = json.loads((tmp_path/'.well-known/api-catalog').read_text())
    assert cat['linkset'][0]['service-desc'][0]['href'].endswith('/openapi.json')
    plugin = json.loads((tmp_path/'.well-known/ai-plugin.json').read_text())
    assert plugin['api']['url'].endswith('/openapi.json')

    seo.write_llms_txt(tmp_path, {'academies': 1, 'schools': 1, 'mentions': 10}, meta, regions, [a],
                       tracks=techtree['tracks'], calendar_count=1)
    llms = (tmp_path/'llms.txt').read_text()
    for needle in ('/g/daechi/schools.json', '/t/index.json', '/calendar/index.json',
                   '/method.md', '/.well-known/agent-card.json', '/openapi.json'):
        assert needle in llms, needle


def test_robots_and_homepage_expose_ai_agent_discovery():
    robots = (seo.ROOT / 'app/web/robots.txt').read_text()
    for bot in ('OAI-SearchBot', 'Claude-SearchBot', 'PerplexityBot', 'Google-Extended',
                'Applebot', 'Meta-ExternalAgent', 'DuckAssistBot', 'MistralAI-User'):
        assert f'User-agent: {bot}' in robots, bot
    assert 'openapi.json' in robots and 'agent-card.json' in robots
    home = (seo.ROOT / 'app/web/index.html').read_text()
    for needle in ('/ranking/', '/explore/', '/browse/', '/calendar/', '/llms.txt',
                   '/openapi.json', 'SearchAction'):
        assert needle in home, needle
