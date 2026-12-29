#!/usr/bin/env python3
"""검색엔진·AI가 읽을 수 있는 정적 HTML 을 만든다.

왜 필요한가
    앱은 CanvasKit 으로 캔버스에 그린다. 화면에 보이는 글자가 DOM 에 없어서
    구글·네이버 크롤러도, AI 답변 엔진도 내용을 하나도 읽지 못한다.
    정적 HTML이 이미 색인·검색 유입을 담당하므로 URL을 보존하며 개선한다.

무엇을 하는가
    학원 3,910곳 · 학교 136곳 · 학군 4곳 · 트랙 12개를 각각 정적 페이지로
    낸다. 사람이 보기에도 멀쩡한 요약 페이지이고, 본문은 전부 DOM 에 있다.
    각 페이지는 앱의 해당 화면으로 연결된다.

    구조화 데이터(JSON-LD)를 함께 넣는다. 검색 결과 리치 스니펫과
    AI 답변 엔진이 사실을 정확히 인용하는 데 쓰인다.

주의
    aggregateRating 은 넣지 않는다. 그 스키마는 '이용자 별점'을 뜻하는데
    트리스코어는 우리가 계산한 지표다. 형식만 맞추자고 의미가 다른 값을
    넣으면 검색엔진과 이용자 모두를 오도한다.
"""
from __future__ import annotations

from datetime import date
import html
import json
import sys
import re
from urllib.parse import quote, urlsplit

if __package__:
    from .edutree.public_page_model import (SUBJECTS, BANDS, academy_model, app_link,
                                            safe_phone, safe_url, validate_aliases)
else:
    from edutree.public_page_model import (SUBJECTS, BANDS, academy_model, app_link,
                                           safe_phone, safe_url, validate_aliases)
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "app" / "assets" / "data"
SITE = "https://openedu4u.com"



PILLAR_NAMES = {"reputation": "평판", "momentum": "화제성",
                "transparency": "투명성", "selectivity": "진입난이도"}

# 기둥별 계산 근거. 앱의 산식 화면(method_page.dart)과 같은 내용을 쓴다 —
# 두 곳이 다른 말을 하면 공개한 의미가 없다.
PILLAR_DETAIL = {
    "reputation": [
        "커뮤니티 게시물마다 감성 점수(-1 ~ +1)를 매깁니다.",
        "각 글의 가중치 = 신뢰도 × 최신성. 최신성은 반감기 180일 지수 감쇠입니다.",
        "신뢰도는 글 길이, 구체적 수치(학년·개월·등급), 1인칭 경험 서술, "
        "실제 수강 이력 언급으로 매깁니다.",
        "가중 평균을 같은 지역·과목 코호트 평균 쪽으로 축소합니다(베이지안 축소).",
        "축소한 값을 코호트 z점수로 옮깁니다 — 50 + 15z.",
    ],
    "selectivity": [
        "레벨테스트 난이도 언급 40% · 대기/마감 언급 30% · 정원 대비 언급량 30%.",
        "표본이 적으면 중앙(50)으로 끌어당깁니다(사전표본 10건) — "
        "12건으로 ‘난이도 100’ 은 측정이 아니라 잡음이기 때문입니다.",
        "공식 경쟁률이 아니라 커뮤니티 언급에서 추정한 값입니다.",
        "등급반(심화반·최상위반)별 난이도는 내놓지 않습니다.",
    ],
    "momentum": [
        "최근 90일 언급량을 로그 스케일로 잡고 코호트 안에서 z점수로 표준화합니다 (60%).",
        "최근 12개월 월별 언급량의 선형 추세 기울기를 봅니다 (40%).",
        "상승·보합·하락 화살표는 이 기울기에서 나옵니다.",
    ],
    "transparency": [
        "등록상태 정상 30점 — 휴원·폐원이면 감점.",
        "정원 공시 20점 · 교습과정 상세 25점.",
        "운영 지속기간 25점 — 개설일 기준 로그 스케일.",
        "네 기둥 중 유일하게 100% 검증 가능한 항목입니다.",
        "교습비 항목은 뺐습니다 — 아래 ‘교습비를 쓰지 않는 이유’ 를 보세요.",
    ],
}


def formula_parts(meta) -> list:
    """무거운 기둥부터 (이름, 퍼센트).

    가중치의 출처는 meta.json 하나뿐이다. 문서에 숫자를 박아 두면
    산식을 바꾼 뒤에도 옛 값이 남는다 — 실제로 llms.txt 와 학군 FAQ 가
    화제성 20% / 투명성 25% / 진입난이도 20% 라는 옛 값을 계속 내보내고 있었다.
    """
    w = (meta or {}).get("weights") or {}
    parts = [(PILLAR_NAMES[k], round(v * 100))
             for k, v in w.items() if k in PILLAR_NAMES]
    return sorted(parts, key=lambda nv: -nv[1])


def formula_line(meta, joiner: str = " + ") -> str:
    return joiner.join(f"{n} {pct}%" for n, pct in formula_parts(meta))


def min_sample(meta) -> int:
    return (meta or {}).get("minSampleForRank", 10)


def esc(v) -> str:
    return html.escape(str(v)) if v is not None else ""


def load(name: str):
    p = DATA / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


SEARCH_HINT = "학원 이름 · 동네 · 과목 (예: 대치 수학, ㄷㅊ)"


def site_chrome(json_alternate: str | None = None, md_alternate: str | None = None) -> tuple[str, str]:
    """Search box, explore link and machine-readable alternate shared by every page.

    Wrapped in site-chrome markers: navigation is not a fact about the page, so
    adding it must not move every page's semantic lastmod (inventory.semantic_hash).
    """
    head = ('<!-- site-chrome:start -->'
            + (f'<link rel="alternate" type="application/json" href="{esc(json_alternate)}">' if json_alternate else '')
            + (f'<link rel="alternate" type="text/markdown" href="{esc(md_alternate)}">' if md_alternate else '')
            + '<link rel="alternate" type="text/markdown" href="/llms.txt" title="AI 에이전트 안내 (llms.txt)">'
            + '<link rel="alternate" type="application/json" href="/search-index.json" title="학원 검색 색인">'
            + '<link rel="service-desc" type="application/openapi+json" href="/openapi.json" title="학원실록 OpenAPI 3.1 명세">'
            + '<script defer src="/search.js"></script><!-- site-chrome:end -->')
    nav = ('<!-- site-chrome:start --><nav class="site-nav" aria-label="사이트">'
           '<a href="/ranking/">학원 순위</a><a href="/explore/">학원 검색</a><a href="/browse/">학군·과목</a>'
           '<a href="/calendar/">설명회 일정</a><a href="/method.html">산식</a></nav>'
           '<a class="ai-chip" href="/llms.txt" title="AI·프로그램용 자료 안내">AI 데이터</a>'
           '<form class="site-search" action="/explore/" method="get" role="search">'
           '<label class="sr-only" for="site-q">학원 검색</label>'
           f'<input id="site-q" name="q" type="search" autocomplete="off" spellcheck="false" placeholder="{esc(SEARCH_HINT)}" '
           'aria-controls="site-q-results" aria-expanded="false" aria-autocomplete="list" role="combobox">'
           '<kbd aria-hidden="true">/</kbd>'
           '<div id="site-q-results" class="quick" role="listbox" hidden></div></form><!-- site-chrome:end -->')
    return head, nav


def freshness_pill(asof: str | None, extra: str = "") -> str:
    if not asof:
        return ""
    day = asof[:10]
    return (
        f'<p class="freshness-pill" data-generated-at="true">'
        f'<span class="dot" aria-hidden="true"></span>'
        f'<strong>최종 업데이트 <time datetime="{esc(day)}">{esc(day)}</time></strong>'
        f' · 매일 자동 갱신{esc(extra)}</p>'
    )


def page(title: str, desc: str, canonical: str, body: str,
         jsonld: dict | list | None = None, breadcrumb: list | None = None,
         *, og_type: str = "website", json_alternate: str | None = None,
         md_alternate: str | None = None, modified_time: str | None = None) -> str:
    # Internal navigation works in preview and production; canonical metadata stays absolute.
    body = body.replace(f'href="{SITE}/', 'href="/')
    blocks = []
    if jsonld:
        blocks.append(json.dumps(jsonld, ensure_ascii=False).replace("<", "\\u003c"))
    if breadcrumb:
        blocks.append(json.dumps({
            "@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": n, "item": u}
                for i, (n, u) in enumerate(breadcrumb)],
        }, ensure_ascii=False).replace("<", "\\u003c"))
    scripts = "\n".join(f'<script type="application/ld+json">{b}</script>' for b in blocks)
    chrome_head, chrome_nav = site_chrome(json_alternate, md_alternate)
    freshness_head = ""
    if modified_time:
        mod_day = modified_time[:10]
        freshness_head = (
            f'\n<!-- freshness:start -->'
            f'<meta property="article:modified_time" content="{esc(modified_time)}">'
            f'<meta name="last-modified" content="{esc(mod_day)}">'
            f'<!-- freshness:end -->'
        )

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canonical)}">
<meta name="robots" content="index, follow, max-snippet:-1, max-image-preview:large">
<meta property="og:type" content="{esc(og_type)}">
<meta property="og:site_name" content="학원실록">
<meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{SITE}/og-image.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="학원실록 — 대치·목동·반포·잠실 학원 안내">{freshness_head}
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{SITE}/og-image.png">
<meta name="twitter:image:alt" content="학원실록 — 대치·목동·반포·잠실 학원 안내">
<link rel="icon" href="{SITE}/favicon.ico" sizes="any">
{scripts}
<link rel="stylesheet" href="/seo.css">{chrome_head}
<!-- analytics:non-content:start --><script defer src="/analytics.js"></script><!-- analytics:non-content:end -->
</head>
<body>
<a class="skip-link" href="#main-content">본문으로 건너뛰기</a>
<header><a class="brand" href="/">학원실록</a><span class="by">by Open Edu</span>{chrome_nav}</header>
<main id="main-content">
{('<nav class="breadcrumb" aria-label="현재 위치">' + ' › '.join(f'<a href="{esc(u.removeprefix(SITE))}">{esc(n)}</a>' for n, u in breadcrumb[:-1]) + ' › ' + esc(breadcrumb[-1][0]) + '</nav>') if breadcrumb else ''}
{body}
</main>
<footer>
<nav aria-label="학원 정보 안내"><a href="/browse/">학군·과목별 학원 목록</a> · <a href="/method.html">평가 기준</a> · <a href="/privacy/">개인정보 안내</a></nav>
<p>출처: NEIS 학원·학교 공시정보, 네이버 검색 API. 산식은 <a href="/method.html">공개</a>합니다.</p>
<p>운영: <a href="/openedu/">Open Edu</a> · Open Edu는 영어 교육 사업자입니다.</p>
</footer>
</body>
</html>
"""


def ranked_scores(a) -> dict:
    """Subject scores that carry a published rank (same values the app shows)."""
    return {k: v for k, v in (a.get('subjectScores') or {}).items()
            if isinstance(v, dict) and v.get('isRanked') and v.get('rankInRegion')}


def evidence_metadata(a, model, region):
    """Title and snippet from recorded facts only: subject, review count, rank, address.

    Search Console (2026-11-30): impressions came almost only from academy-name
    searches at position ~9 with a 2.3% click rate, and every page carried the same
    generic sentence. The snippet now says what this page knows that others do not.
    """
    name = model['displayName']
    subjects = [row['label'] for row in model['subjects'] if row['id'] != 'general']
    subj = '·'.join(subjects)
    score = a.get('score') or {}
    sample = score.get('sampleSize') or 0
    ranked = ranked_scores(a)
    head = f"{name} | {region} {subj} 학원".rstrip() if subj else f"{name} | {region} 학원"
    if sample:
        title = f"{head} · 후기 근거 {sample}건 | 학원실록"
    else:
        title = f"{head} 정보 | 학원실록"
    parts = [f"{region} {name}" + (f"({subj})" if subj else "") + "."]
    for key, s in sorted(ranked.items(), key=lambda kv: kv[1]['rankInRegion']):
        label = SUBJECTS.get(key, key)
        parts.append(f"{region} {label} 후기 순위 {s['rankInRegion']}위/{s.get('regionRankedCount') or '?'}곳"
                     f"(표본 {s.get('sampleSize', 0)}건).")
        break
    else:
        if sample:
            parts.append(f"커뮤니티 후기 근거 {sample}건(표본 부족으로 순위 제외).")
    if model['grades']:
        parts.append('대상: ' + ', '.join(g['label'] for g in model['grades']) + '.')
    if model['address']:
        parts.append(f"주소 {model['address']}.")
    if model['contact']['phone']:
        parts.append("전화번호·공식 등록 정보 확인.")
    else:
        parts.append("공식 등록 정보 확인.")
    return title, ' '.join(parts)


def search_metadata(a, model, region, treatment_ids, control_ids=frozenset()):
    """Small factual snippet pilot; pilot controls keep the original wording.

    Pages outside the pilot use evidence_metadata(). The pilot (2026-11-09, review
    after 28 days) keeps its treatment and control groups unchanged until reviewed.
    """
    name = model['displayName']
    if str(a['id']) not in treatment_ids and str(a['id']) not in control_ids:
        return evidence_metadata(a, model, region)
    title = f"{name} · {region} 학원 정보 | 학원실록"
    desc = f"{region} {name}의 주소와 공시 등록 정보를 살펴보세요."
    if str(a['id']) in treatment_ids:
        subjects = '·'.join(row['label'] for row in model['subjects'] if row['id'] != 'general')
        title = f"{name} | {region} {subjects} · 주소·등록정보 | 학원실록"
        desc = f"{region} {name}."
        if subjects:
            desc += f" 등록 과목: {subjects}."
        if model['address']:
            desc += f" 주소: {model['address']}."
        if model['contact']['phone']:
            desc += f" 전화: {model['contact']['phone']}."
    if model['grades']:
        desc += ' 대상: ' + ', '.join(g['label'] + (' (' + g['basisLabel'] + ')' if str(a['id']) in treatment_ids else '') for g in model['grades']) + '.'
    return title, desc


_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TREND_LABELS = {"rising": "상승", "stable": "보합", "falling": "하락"}
SELECTIVITY_LABELS = {"high": "높음", "medium": "보통", "low": "낮음"}


def _iso_date(v) -> str | None:
    s = str(v).strip()[:10] if v else ""
    return s if _ISO_DATE.match(s) else None


def evidence_links(a, limit: int = 5) -> list[dict]:
    """The source links an academy page shows: gate-surviving, http(s), de-duplicated."""
    links, seen = [], set()
    for e in a.get("evidence", []):
        if not isinstance(e, dict):
            continue
        url = e.get("url") or e.get("sourceUrl")
        if not url or urlsplit(url).scheme not in ("http", "https") or url in seen:
            continue
        seen.add(url)
        item = {"title": e.get("title") or "후기 원문", "url": url}
        posted = _iso_date(e.get("posted_at") or e.get("postedAt"))
        if posted:
            item["postedAt"] = posted
        if isinstance(e.get("source"), str) and e["source"]:
            item["source"] = e["source"]
        links.append(item)
        if len(links) == limit:
            break
    return links


def _clean_profile(a: dict) -> dict | None:
    """Verified quote-backed review profile (only sections already verified by profiles.py)."""
    raw = a.get("profile")
    if not isinstance(raw, dict):
        return None
    out: dict = {}
    if _iso_date(raw.get("generatedAt")):
        out["generatedAt"] = _iso_date(raw.get("generatedAt"))
    for key in ("levelTest", "homework", "curriculum", "fit", "ops"):
        sec = raw.get(key)
        if not isinstance(sec, dict):
            continue
        clean: dict = {}
        for field in ("band", "hard", "load", "note", "shuttle", "goodFor", "caution"):
            val = sec.get(field)
            if val is not None and val != "" and val != []:
                clean[field] = val
        quotes = []
        for q in sec.get("quotes") or []:
            if not isinstance(q, dict) or not q.get("quote"):
                continue
            qurl = safe_url(q.get("url"))
            qrow = {"quote": q["quote"]}
            if qurl:
                qrow["url"] = qurl
            qdate = _iso_date(q.get("postedAt") or q.get("posted_at"))
            if qdate:
                qrow["postedAt"] = qdate
            quotes.append(qrow)
        if quotes:
            clean["quotes"] = quotes[:4]
        if clean:
            out[key] = clean
    return out if any(k in out for k in ("levelTest", "homework", "curriculum", "fit", "ops")) else None


def academy_indexable(a, evaluated: bool) -> bool:
    """Ask search engines to index an academy page only when it holds review evidence.

    A page with only a name and an address says nothing that NEIS and map services
    do not already say. Thousands of them made the whole site read as thin to search
    engines (2026-12-11 decision). Such pages stay live and linked with
    'noindex, follow'; they come back to the sitemap the day evidence arrives.
    """
    if not evaluated:
        return False
    scores = [a.get("score"), *((a.get("subjectScores") or {}).values())]
    return any((s or {}).get("sampleSize") for s in scores)


def academy_pages(out: Path, academies, registry, regions, meta=None,
                  aliases=None, held: list | None = None,
                  models: dict[str, dict] | None = None) -> list[str]:
    """Indexable academy URLs. With [held], pages without evidence are written as
    noindex and their URLs go to [held] instead of the returned (sitemap) list."""
    region_name = {r["id"]: r["name_ko"] for r in regions}
    all_entities = list(academies) + list(registry)
    entities = {str(a["id"]): a for a in all_entities}
    if len(entities) != len(all_entities):
        raise ValueError("Duplicate academy ID in SEO input")
    evaluated_ids = {str(a["id"]) for a in academies}
    pilot = json.loads((ROOT/'pipeline/data/search_content_pilot.json').read_text())
    treatment_ids = set(pilot['treatmentIds'])
    control_ids = set(pilot.get('controlIds') or [])
    # The snippet experiment's pages stay indexed whatever their evidence.
    pilot_ids = {str(i) for i in treatment_ids | control_ids}
    groups = {}
    for a in all_entities:
        for subject in a.get("subjects") or []:
            if subject != "general":
                groups.setdefault((a.get("regionId"), subject), []).append(a)
    for rows in groups.values():
        rows.sort(key=lambda a: (a.get("displayName") or a["name"], str(a["id"])))
    urls = []
    documents = {}
    (out / "a").mkdir(parents=True, exist_ok=True)
    generated = (meta or {}).get("generatedAt", "")
    for a in all_entities:
        aid = str(a["id"])
        model = (models.get(aid) if models is not None else None)
        if model is None:
            model = academy_model(a, evaluated=aid in evaluated_ids, generated_at=generated)
            if models is not None:
                models[aid] = model
        name = model["displayName"]
        rid = model["regionId"]
        reg = region_name.get(rid, "")
        subs = " · ".join(x["label"] for x in model["subjects"])
        title, desc = search_metadata(a, model, reg, treatment_ids, control_ids)
        asof = (model["dataGeneratedAt"] or "")[:10]
        score = a.get("score") or {}
        sample = score.get("sampleSize") or 0
        ranked_map = ranked_scores(a)
        grade_labels = []
        for g in model["grades"]:
            if g["label"] not in grade_labels:
                grade_labels.append(g["label"])
        tldr_parts = [
            f"{name}은(는) {reg} 학군 {subs or '학원'} "
            f"(NEIS 공식 등록 {a.get('registrationStatus') or '확인'}"
            + (f", {a['dong']}" if a.get("dong") else "")
            + ")입니다."
        ]
        if grade_labels:
            tldr_parts.append(f"확인된 대상 학년은 {', '.join(grade_labels[:4])}입니다.")
        if sample:
            rk_bits = [
                f"{reg} {SUBJECTS.get(sk, sk)} {sv['rankInRegion']}위"
                for sk, sv in ranked_map.items()
            ]
            tldr_parts.append(
                f"공개 후기 {sample}건 기준 트리스코어 {(score.get('total') or 0):.0f}점"
                + (f" ({', '.join(rk_bits[:2])})" if rk_bits else "")
                + "이며, 광고·별점 없이 원문 링크와 함께 제공합니다."
            )
        elif model["evidenceStatus"] == "not_collected":
            tldr_parts.append("커뮤니티 후기는 미수집 상태이며 NEIS 공식 등록 사실만 표시합니다.")
        else:
            tldr_parts.append("유효 후기 근거가 아직 없어 점수를 매기지 않고 공식 등록 정보만 제공합니다.")
        tldr_text = " ".join(tldr_parts)

        body = [f'<h1>{esc(name)}</h1>', f'<p class="sub">{esc(reg)} · {esc(subs)}</p>']
        if asof:
            body.append(freshness_pill(asof, " · NEIS 공시 + 후기 분리 검증"))
        body.append(
            f'<section class="tldr" aria-label="핵심 요약">'
            f'<span class="tldr-label">한눈에 요약</span>'
            f'<p>{esc(tldr_text)}</p></section>'
        )
        grade_text = "<br>".join(f'{esc(g["label"])} <small>({esc(g["basisLabel"])})</small>'
                                  for g in model["grades"]) or "대상 학년 미확인"
        extra_fact_dt, extra_fact_dd = None, None
        meta_bits = []
        if _iso_date(a.get("establishedOn")):
            meta_bits.append(f"개설 {_iso_date(a.get('establishedOn'))}")
        if a.get("capacity"):
            meta_bits.append(f"정원 {a['capacity']}명")
        if meta_bits:
            extra_fact_dt, extra_fact_dd = "공시 연혁 · 정원", " · ".join(meta_bits)
        elif sample:
            extra_fact_dt, extra_fact_dd = "검증 후기 근거", f"유효 표본 {sample}건"
        body.append('<section class="panel"><h2>핵심 확인 정보</h2><dl class="quickfacts">'
                    f'<div><dt>수업 과목</dt><dd>{esc(subs) or "과목 미확인"}</dd></div>'
                    f'<div><dt>등록 상태</dt><dd>{esc(a.get("registrationStatus")) or "미확인"}</dd></div>'
                    f'<div><dt>대상 학년</dt><dd>{grade_text}</dd></div>'
                    + (f'<div><dt>{esc(extra_fact_dt)}</dt><dd>{esc(extra_fact_dd)}</dd></div>' if extra_fact_dt else '')
                    + '</dl>')
        if model["gradeNote"]:
            body.append(f'<p class="note">{esc(model["gradeNote"])}</p>')
        body.append('<div class="actions">')
        phone, homepage = model["contact"]["phone"], model["contact"]["officialUrl"]
        if phone:
            digits = re.sub(r"[^0-9+]", "", phone)
            body.append(f'<a class="cta" href="tel:{digits}">전화 {esc(phone)}</a>')
        if homepage:
            body.append(f'<a class="cta" href="{esc(homepage)}" rel="noopener noreferrer">공식 홈페이지</a>')
        if a.get("address"):
            address_link = "https://map.naver.com/p/search/" + quote(a["address"], safe="")
            body.append(f'<a class="cta secondary" href="{address_link}" rel="noopener noreferrer">주소로 위치 찾기</a>')
        body.append(f'<a class="cta secondary" href="{SITE}/g/{esc(rid)}.html">{esc(reg)} 다른 학원 찾기</a></div></section>')
        subject_links = [f'<a href="{SITE}/g/{esc(rid)}/{esc(s)}.html">{esc(reg)} {esc(SUBJECTS[s])}학원 순위·목록</a>'
                         for s in (a.get("subjects") or []) if s in SUBJECTS and s != "general"]
        if subject_links:
            body.append('<p class="note">' + ' · '.join(subject_links) + '</p>')
        if phone or homepage:
            body.append('<p class="note">수집 자료의 연락처 · 지점별 원출처 대조일과 최근 연결 여부 미확인. 현재 모집 반과 수업 시간표는 해당 학원에 직접 확인해 주세요.</p>')
        if not phone and not homepage:
            body.append('<p class="note">확인된 전화번호와 공식 홈페이지가 아직 없습니다. '
                        '대상 학년과 모집 정보는 학원에 직접 확인해 주세요.</p>')
        rows = [("등록명", a["name"]), ("주소", a.get("address")),
                ("공시 정원", f'{a["capacity"]}명' if a.get("capacity") else None)]
        if a.get("dong"):
            rows.append(("법정동", a["dong"]))
        if _iso_date(a.get("establishedOn")):
            rows.append(("개설일", _iso_date(a.get("establishedOn"))))
        if a.get("registrationCount", 1) > 1:
            rows.append(("등록 건수", f'{a["registrationCount"]}건 (관·과정별 등록 통합)'))
        body.append('<section class="panel"><span class="layer-badge official">LAYER 1 · NEIS 공식 공시</span>'
                    '<h2>공식 등록 정보</h2><table>'
                    '<caption>NEIS 공시 기반 · 실제 모집 안내와 다를 수 있습니다</caption>'
                    + "".join(f'<tr><th scope="row">{esc(k)}</th><td>{esc(v) or "미확인"}</td></tr>' for k, v in rows)
                    + '</table>')
        if model["dataGeneratedAt"]:
            body.append(f'<p class="note" data-generated-at="true">자료 생성일 {esc(model["dataGeneratedAt"][:10])} '
                        '· 원 출처 확인일과 구분합니다.</p>')
        body.append('</section>')
        body.append('<section class="panel"><span class="layer-badge community">LAYER 2 · 검증 후기 분석</span>'
                    '<h2>후기 자료와 분석</h2>')
        if score.get("sampleSize"):
            metrics = [f'유효 표본 {score["sampleSize"]}건', f'트리스코어 {(score.get("total") or 0):.0f}점',
                       '순위 대상' if score.get("isRanked") else '표본 부족으로 순위 제외']
            if score.get("positiveRate") is not None:
                metrics.append(f'긍정률 {score["positiveRate"]:.1f}%')
            if score.get("momentumDirection") in TREND_LABELS:
                metrics.append(f'언급 추세 {TREND_LABELS[score["momentumDirection"]]}')
            if score.get("selectivityTier") in SELECTIVITY_LABELS:
                metrics.append(f'진입난이도 {SELECTIVITY_LABELS[score["selectivityTier"]]}')
            body.append(f'<p>{" · ".join(metrics)}</p>'
                        '<p class="note">이용자 별점이 아닌 커뮤니티 신호 기반 추정 지표입니다. '
                        f'<a href="{SITE}/method.html">산식과 한계</a></p>')
            # The live pipeline already validates snippets. Only link to those surviving gates.
            links = [f'<li><a href="{esc(e["url"])}" rel="noopener noreferrer">{esc(e["title"])}</a>'
                     + (f' <small>({esc(e["postedAt"])})</small>' if e.get("postedAt") else '') + '</li>'
                     for e in evidence_links(a)]
            if links:
                body.append('<ul>' + ''.join(links) + '</ul>')
        elif model["evidenceStatus"] == "not_collected":
            body.append('<p>아직 커뮤니티 신호를 수집하지 않은 학원입니다. 공시 정보만 표시합니다.</p>')
        else:
            body.append('<p>수집한 글에서 이 학원의 유효한 후기 근거를 찾지 못했습니다. 점수를 내지 않습니다.</p>')
        body.append('<p class="note">자료가 부족하다는 것이 학원의 품질이 낮다는 뜻은 아닙니다.</p></section>')
        profile = _clean_profile(a) if model["kind"] == "evaluated" and score.get("sampleSize") else None
        if profile:
            prof_rows = []
            if profile.get("levelTest"):
                lt = profile["levelTest"]
                val = " · ".join(x for x in (lt.get("band"), lt.get("hard"), lt.get("note")) if x)
                if val:
                    prof_rows.append(("레벨테스트", val))
            if profile.get("homework"):
                hw = profile["homework"]
                val = " · ".join(x for x in (f'숙제 {hw["load"]}' if hw.get("load") else None, hw.get("note")) if x)
                if val:
                    prof_rows.append(("숙제량", val))
            if profile.get("curriculum") and profile["curriculum"].get("note"):
                prof_rows.append(("커리큘럼", profile["curriculum"]["note"]))
            if profile.get("fit"):
                fit_parts = []
                if profile["fit"].get("goodFor"):
                    fit_parts.append("적합: " + ", ".join(profile["fit"]["goodFor"]))
                if profile["fit"].get("caution"):
                    fit_parts.append("확인: " + ", ".join(profile["fit"]["caution"]))
                if fit_parts:
                    prof_rows.append(("잘 맞는 아이·확인할 것", " / ".join(fit_parts)))
            if profile.get("ops") and profile["ops"].get("note"):
                prof_rows.append(("위치·운영", profile["ops"]["note"]))
            if prof_rows:
                body.append('<section class="panel"><h2>후기 기반 학원 프로필</h2>'
                            '<p class="note">서로 다른 공개 후기 2건 이상에서 반복된 내용만 원문 인용과 함께 정리했습니다. 점수에는 쓰지 않습니다.</p><dl class="quickfacts">'
                            + "".join(f'<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>' for k, v in prof_rows)
                            + '</dl></section>')
        candidates = []
        for subject in a.get("subjects") or []:
            candidates.extend(groups.get((rid, subject), []))
        def _peer_key(c):
            cs = c.get("score") or {}
            sample = cs.get("sampleSize") or 0
            ranked = 0 if cs.get("isRanked") and sample else 1
            return (ranked, -(sample), -(cs.get("total") or 0), str(c.get("displayName") or c.get("name") or ""))
        deduped = list({str(c["id"]): c for c in candidates if str(c["id"]) != aid}.values())
        deduped.sort(key=_peer_key)
        related = deduped[:6]
        if related:
            body.append(f'<section class="panel"><h2>{esc(reg)} 같은 과목의 다른 학원</h2>'
                        '<p class="note">추천 순위가 아니며 후기 표본이 있는 학원을 먼저 보여줍니다. 대상 학년은 각 상세에서 확인하세요.</p><ul class="related">')
            for c in related:
                cs = c.get("score") or {}
                sample = cs.get("sampleSize") or 0
                sub = f'후기 근거 {sample}건 · {c.get("address") or ""}'.rstrip(' ·') if sample else (c.get("address") or '')
                body.append(f'<li><a href="{SITE}/a/{esc(c["id"])}.html">{esc(c.get("displayName") or c["name"])}</a>'
                            f'<small>{esc(sub)}</small></li>')
            body.append('</ul></section>')
        body.append(f'<a class="cta secondary" href="{SITE}{esc(app_link("academy/" + aid, region=rid))}">'
                    '앱에서 정보·정정 안내 보기</a>')
        page_url = f'{SITE}/a/{aid}.html'
        org_ld = {"@context": "https://schema.org", "@type": "EducationalOrganization",
                  "@id": f"{page_url}#org", "name": name, "url": page_url, "areaServed": reg}
        alt_names = []
        if a.get("name") and a["name"] != name:
            alt_names.append(a["name"])
        for x in a.get("aliases") or []:
            if isinstance(x, str) and x and x != name and x not in alt_names:
                alt_names.append(x)
        if alt_names:
            org_ld["alternateName"] = alt_names[:5]
        if a.get("address"):
            addr_ld = {"@type": "PostalAddress", "streetAddress": a["address"], "addressCountry": "KR"}
            if a.get("dong"):
                addr_ld["addressLocality"] = a["dong"]
            org_ld["address"] = addr_ld
        if isinstance(a.get("lat"), (int, float)) and isinstance(a.get("lng"), (int, float)):
            org_ld["geo"] = {"@type": "GeoCoordinates", "latitude": a["lat"], "longitude": a["lng"]}
        if _iso_date(a.get("establishedOn")):
            org_ld["foundingDate"] = _iso_date(a.get("establishedOn"))
        known_subs = [row["label"] for row in model["subjects"] if row["id"] != "general"]
        if known_subs:
            org_ld["knowsAbout"] = known_subs
        if phone:
            org_ld["telephone"] = phone
        if homepage:
            org_ld["sameAs"] = homepage

        webpage_ld = {
            "@context": "https://schema.org", "@type": "WebPage",
            "@id": f"{page_url}#webpage", "url": page_url, "name": title,
            "description": desc, "inLanguage": "ko-KR",
            **({"dateModified": asof} if asof else {}),
            "mainEntity": {"@id": f"{page_url}#org"},
            "publisher": {"@type": "Organization", "name": "Open Edu", "url": f"{SITE}/openedu/"},
            "speakable": {"@type": "SpeakableSpecification", "cssSelector": [".tldr", ".quickfacts"]},
        }
        ld_graph = [org_ld, webpage_ld]

        # Fact-only FAQPage for AEO: generated strictly from recorded facts, never invented.
        faq_items = []
        if known_subs or grade_labels:
            ans_parts = [f"{name}은(는) {reg} 학군의 {', '.join(known_subs) if known_subs else '학원'}입니다."]
            if grade_labels:
                ans_parts.append(f"확인된 대상 학년은 {', '.join(grade_labels)}입니다.")
            else:
                ans_parts.append("대상 학년은 아직 확인되지 않았으므로 학원에 직접 확인해 주세요.")
            faq_items.append((f"{name}의 대상 학년과 수업 과목은 무엇인가요?", " ".join(ans_parts)))
        if a.get("address") or phone or homepage:
            loc_parts = []
            if a.get("address"):
                loc_parts.append(f"주소는 {a['address']}입니다.")
            if phone:
                loc_parts.append(f"연락처는 {phone}입니다.")
            if homepage:
                loc_parts.append(f"공식 홈페이지는 {homepage}입니다.")
            if _iso_date(a.get("establishedOn")):
                loc_parts.append(f"NEIS 공시 개설일은 {_iso_date(a.get('establishedOn'))}입니다.")
            faq_items.append((f"{name}의 위치와 연락처는 어떻게 되나요?", " ".join(loc_parts)))
        if sample:
            rev_parts = [
                f"유효 공개 후기 {sample}건을 바탕으로 트리스코어 {(score.get('total') or 0):.0f}점입니다."
            ]
            if score.get("positiveRate") is not None:
                rev_parts.append(f"긍정률은 {score['positiveRate']:.1f}%입니다.")
            if profile and profile.get("homework") and profile["homework"].get("note"):
                rev_parts.append(f"숙제: {profile['homework']['note']}")
            if profile and profile.get("levelTest") and profile["levelTest"].get("note"):
                rev_parts.append(f"레벨테스트: {profile['levelTest']['note']}")
            rev_parts.append("이용자 별점이 아닌 공개 후기 기반 지표입니다.")
            faq_items.append((f"{name}의 공개 후기와 특징은 어떤가요?", " ".join(rev_parts)))
        if faq_items:
            ld_graph.append({
                "@context": "https://schema.org", "@type": "FAQPage",
                "mainEntity": [
                    {"@type": "Question", "name": q,
                     "acceptedAnswer": {"@type": "Answer", "text": ans}}
                    for q, ans in faq_items
                ],
            })

        breadcrumb = [("학원실록", f"{SITE}/"), (reg, f"{SITE}/g/{rid}.html"), (name, page_url)]
        document = page(
            title, desc, page_url, '\n'.join(body), ld_graph, breadcrumb,
            json_alternate=f'/a/{aid}.json',
            md_alternate=f'/a/{aid}.md' if aid in evaluated_ids else None,
            modified_time=model["dataGeneratedAt"] or None,
        )
        if held is not None and aid not in pilot_ids and not academy_indexable(a, aid in evaluated_ids):
            document = document.replace('index, follow,', 'noindex, follow,', 1)
            held.append(f'{SITE}/a/{aid}.html')
        else:
            urls.append(f'{SITE}/a/{aid}.html')
        documents[aid] = document
        (out / "a" / f'{aid}.html').write_text(document, encoding="utf-8")
    for old, new in (aliases or {}).items():
        # Same useful content, current canonical. GitHub Pages serves HTTP 200, not 301.
        notice = f'<p class="panel">이 등록 정보는 <a href="/a/{new}.html">현재 학원 정보</a>로 통합되었습니다.</p>'
        document = documents[new].replace('<main id="main-content">', '<main id="main-content">' + notice, 1)
        (out / "a" / f'{old}.html').write_text(document, encoding="utf-8")
    return urls


def school_pages(out: Path, schools, regions) -> list[str]:
    region_name = {r["id"]: r["name_ko"] for r in regions}
    urls = []
    (out / "s").mkdir(parents=True, exist_ok=True)
    for s in schools:
        sid = s["id"]
        reg = region_name.get(s.get("regionId"), "")
        title = f"{s['name']} — {reg} {s.get('levelLabel','')} | 학원실록"
        apt_n = len(s.get("apartments") or [])
        desc = (f"{reg} {s['name']} 위치와 배정 정보."
                + (f" 배정 아파트 {apt_n}단지." if apt_n else "")
                + f" {s.get('foundation','')} {s.get('coed','')}").strip()
        rows = [("학교급", s.get("levelLabel")), ("학군", reg),
                ("설립", s.get("foundation")), ("남녀공학", s.get("coed")),
                ("주소", s.get("address")), ("법정동", s.get("dong"))]
        apts = s.get("apartments") or []
        certain = s.get("level") == "elementary" and any(a.get("certain") for a in apts)
        if s.get("zoneName"):
            rows.append(("학구", s["zoneName"]))
        if apts:
            rows.append(("배정 아파트",
                         f"{len(apts)}단지"
                         + (f" · {s['apartmentHouseholds']:,}세대"
                            if s.get("apartmentHouseholds") else "")))

        body = [f"<h1>{esc(s['name'])}</h1>",
                f'<p class="sub">{esc(reg)} · {esc(s.get("levelLabel"))}</p>',
                "<table>" + "".join(
                    f"<tr><th>{esc(k)}</th><td>{esc(v) or '—'}</td></tr>"
                    for k, v in rows) + "</table>"]

        if apts:
            body.append("<h2>" + ("이 학교로 배정되는 아파트"
                                  if certain else "이 학교군에 속한 아파트") + "</h2>")
            body.append("<ul>" + "".join(
                f"<li>{esc(a['name'])}"
                + (f" — {a['households']:,}세대" if a.get("households") else "")
                + "</li>" for a in apts[:40]) + "</ul>")
            body.append("<p>" + ("초등학교는 통학구역이 1:1 이라 배정이 확정됩니다. "
                                 "구역은 해마다 조정될 수 있으니 관할 교육지원청 공고를 확인하세요."
                                 if certain else
                                 "중·고등학교는 학교군 추첨이라 반드시 이 학교로 배정되는 것은 아닙니다.")
                        + "</p>")

        body.append(f'<a class="cta" href="{SITE}{esc(app_link("map", school=sid, region=s.get("regionId")))}">학군지도에서 위치 보기</a>')
        ld = {"@context": "https://schema.org", "@type": "School",
              "name": s["name"], "url": f"{SITE}/s/{sid}.html", "areaServed": reg}
        if s.get("address"):
            ld["address"] = {"@type": "PostalAddress",
                             "streetAddress": s["address"], "addressCountry": "KR"}
        if s.get("lat"):
            ld["geo"] = {"@type": "GeoCoordinates",
                         "latitude": s["lat"], "longitude": s["lng"]}
        rid = s.get("regionId") or ""
        school_twins = ({"json_alternate": f"/g/{rid}/schools.json", "md_alternate": f"/g/{rid}/schools.md"}
                        if rid else {})
        (out / "s" / f"{sid}.html").write_text(
            page(title, desc, f"{SITE}/s/{sid}.html", "\n".join(body), ld,
                 [("학원실록", f"{SITE}/"), (reg, f"{SITE}/g/{rid}.html"),
                  (s["name"], f"{SITE}/s/{sid}.html")], **school_twins), encoding="utf-8")
        urls.append(f"{SITE}/s/{sid}.html")
    return urls


def subject_groups(academies) -> dict[str, list[dict]]:
    """Complete, deterministic discovery lists; missing subjects remain unknown."""
    groups = {subject: [] for subject in SUBJECTS}
    for academy in academies:
        subjects = set(academy.get("subjects") or []) & SUBJECTS.keys()
        for subject in subjects or {"general"}:
            groups[subject].append(academy)
    return {subject: sorted(rows, key=lambda a: ((a.get("displayName") or a["name"]).casefold(), str(a["id"])))
            for subject, rows in groups.items() if rows}


def browse_page(out: Path, regions, academies, registry, tracks) -> list[str]:
    """An ordinary HTML entry point for every region, subject and learning path."""
    url = f"{SITE}/browse/"
    title = "대치·목동·반포·잠실 학원 찾기 — 학군·과목별 목록 | 학원실록"
    desc = "대치·목동·반포·잠실의 학원을 지역과 과목별로 찾아보세요. 학원 주소와 등록 정보, 학군별 학교와 학년별 학습 경로를 함께 확인할 수 있습니다."
    body = ['<h1>학군·과목별 학원 찾기</h1>', f'<p class="sub">{esc(desc)}</p>',
            '<p><a href="/ranking/">대치·목동·반포·잠실 과목별 학원 순위 한눈에 보기 →</a> · '
            '<a href="/calendar/">다가오는 학원 설명회 일정 →</a></p>']
    entities = list(academies) + list(registry)
    for region in regions:
        rid, name = region['id'], region['name_ko']
        rows = [a for a in entities if a.get('regionId') == rid]
        body.append(f'<section class="panel"><h2><a href="/g/{esc(rid)}.html">{esc(name)} 학원·학교</a></h2>'
                    f'<p>등록 학원·교습소 {len(rows):,}곳 · {esc(" · ".join(region.get("dong_list", [])))}</p>'
                    '<ul class="directory-links">')
        for subject, group in subject_groups(rows).items():
            body.append(f'<li><a href="/g/{esc(rid)}/{subject}.html">{esc(SUBJECTS[subject])} {len(group):,}곳</a></li>')
        body.append('</ul></section>')
    if tracks:
        body.append('<section class="panel"><h2>학년·과목별 학습 경로</h2><ul class="directory-links">')
        for track in tracks:
            body.append(f'<li><a href="/t/{esc(track["id"])}.html">{esc(track["title"])}</a></li>')
        body.append('</ul><p class="note">학습 경로는 큐레이션 자료입니다. 현재 모집 대상과 입학 조건은 각 학원에 확인하세요.</p></section>')
    ld = {"@context": "https://schema.org", "@type": "CollectionPage",
          "name": title, "description": desc, "url": url, "inLanguage": "ko-KR"}
    (out / 'browse').mkdir(parents=True, exist_ok=True)
    (out / 'browse/index.html').write_text(page(title, desc, url, '\n'.join(body), ld,
        [("학원실록", f"{SITE}/"), ("학군·과목별 학원 찾기", url)]), encoding='utf-8')
    return [url]


def _ranked_section(rows, subject, region_name, label) -> tuple[list[str], list[dict]]:
    """The ranked layer for one region × subject, then the same split by grade band.

    Unknown grades stay out of band lists (CLAUDE.md 2026-09-20) and are counted.
    """
    ranked = sorted(((a, ranked_scores(a)[subject]) for a in rows if subject in ranked_scores(a)),
                    key=lambda r: (r[1]['rankInRegion'], str(r[0]['id'])))
    if not ranked:
        return [], []

    def item(a, s):
        name = a.get('displayName') or a['name']
        thin = '' if (s.get('sampleSize') or 0) >= 10 else ' · 표본 부족'
        return (f'<li><a href="/a/{esc(a["id"])}.html">{s["rankInRegion"]}위 {esc(name)}</a>'
                f'<small>후기 근거 {s.get("sampleSize", 0)}건 · 트리스코어 {s.get("total", 0):.0f}{thin}</small></li>')

    html = [f'<section class="panel" aria-labelledby="ranked-list"><h2 id="ranked-list">'
            f'{esc(region_name)} {esc(label)}학원 후기 순위 {len(ranked)}곳</h2>',
            '<p class="note">커뮤니티 후기 신호로 계산한 추정 지표이며 이용자 별점이나 추천이 아닙니다. '
            f'표본 수를 함께 적습니다. <a href="{SITE}/method.html">산식과 한계</a></p><ol class="related">']
    html += [item(a, s) for a, s in ranked[:20]]
    html.append('</ol>')
    unknown = 0
    for band, band_label in BANDS.items():
        in_band = [(a, s) for a, s in ranked
                   if band in ((a.get('gradeBandsBySubject') or {}).get(subject) or [])]
        if in_band:
            html.append(f'<h3>{esc(region_name)} {esc(band_label)} {esc(label)}학원</h3><ol class="related">')
            html += [item(a, s) for a, s in in_band[:10]]
            html.append('</ol>')
    unknown = sum(1 for a, _ in ranked if not ((a.get('gradeBandsBySubject') or {}).get(subject)))
    if unknown:
        html.append(f'<p class="note">대상 학년을 아직 확인하지 못한 {unknown}곳은 학년별 목록에서 뺐습니다.</p>')
    html.append('</section>')
    return html, [a for a, _ in ranked]


def subject_pages(out: Path, regions, academies, registry, meta=None) -> list[str]:
    """Stable topic URLs expose the full directory, including unscored academies.

    Each current group has fewer than 600 entries. Render the complete lightweight
    HTML list instead of hiding discovery behind an app filter or a load-more button.
    """
    urls = []
    entities = list(academies) + list(registry)
    for region in regions:
        rid, name = region['id'], region['name_ko']
        groups = subject_groups(a for a in entities if a.get('regionId') == rid)
        (out / 'g' / rid).mkdir(parents=True, exist_ok=True)
        for subject, rows in groups.items():
            label = SUBJECTS[subject]
            ranked_html, ranked_rows = (_ranked_section(rows, subject, name, label)
                                        if subject != 'general' else ([], []))
            stamp = ((meta or {}).get('generatedAt') or '')[:7].replace('-', '.')
            if ranked_rows:
                heading = f"{name} {label}학원 순위 · 후기 근거"
                title = (f"{name} {label}학원 순위 {len(ranked_rows)}곳 · 전체 {len(rows):,}곳 목록"
                         + (f" ({stamp})" if stamp else "") + " | 학원실록")
                top = ', '.join(f"{i + 1}위 {a.get('displayName') or a['name']}"
                                for i, a in enumerate(ranked_rows[:3]))
                desc = (f"{name} {label} 학원·교습소 {len(rows):,}곳 중 후기 근거로 순위를 매긴 "
                        f"{len(ranked_rows)}곳: {top}. 예비초~초3·초4~초6·중등·고등별 순위와 표본 수, "
                        "전체 목록을 함께 봅니다.")
            else:
                heading = f"{name} {label} 학원 목록"
                title = f"{heading} — 주소·등록 정보 | 학원실록"
                desc = f"{name} 지역의 {label} 학원·교습소 {len(rows):,}곳을 이름순으로 살펴보세요. 주소와 등록 정보를 확인하고 상세 페이지에서 대상 학년과 연락처의 확인 상태를 비교할 수 있습니다."
            url = f'{SITE}/g/{rid}/{subject}.html'
            asof = ((meta or {}).get('generatedAt') or '')[:10]
            tldr_block = []
            if ranked_rows:
                top_txt = ', '.join(f"{i + 1}위 {a.get('displayName') or a['name']}"
                                    for i, a in enumerate(ranked_rows[:5]))
                tldr_block = [
                    f'<section class="tldr" aria-label="핵심 요약"><span class="tldr-label">한눈에 요약</span>'
                    f'<p>{esc(name)} {esc(label)} 학원 {len(rows):,}곳 중 {esc(asof + " 기준 " if asof else "")}'
                    f'공개 후기 근거로 집계된 {len(ranked_rows)}곳의 상위권은 {esc(top_txt)}입니다. '
                    'NEIS 공식 등록과 원문 확인 후기를 분리해 매일 자동 갱신합니다.</p></section>'
                ]
            body = [f'<h1>{esc(heading)}</h1>', f'<p class="sub">{esc(desc)}</p>',
                    *([freshness_pill(asof, " · NEIS 공시 + 후기 분리 검증")] if asof else []),
                    *tldr_block,
                    *ranked_html,
                    '<p class="note">이름순 목록이며 추천 순위가 아닙니다. 과목은 공개 자료의 분류입니다. 현재 모집 학년·과정은 학원에 직접 확인하세요.</p>',
                    '<nav aria-label="같은 학군의 다른 과목"><ul class="directory-links">']
            for other, group in groups.items():
                current = ' aria-current="page"' if other == subject else ''
                body.append(f'<li><a href="/g/{esc(rid)}/{other}.html"{current}>{esc(SUBJECTS[other])} {len(group):,}곳</a></li>')
            body.append(f'</ul></nav><section aria-labelledby="academy-list"><h2 id="academy-list">{esc(name)} {esc(label)} 학원·교습소 전체 {len(rows):,}곳 (이름순)</h2><ul class="related">')
            items = []
            for academy in rows:
                aid = str(academy['id'])
                display_name = academy.get('displayName') or academy['name']
                body.append(f'<li><a href="/a/{esc(aid)}.html">{esc(display_name)}</a>'
                            f'<small>{esc(academy.get("address")) or "주소 미확인"}</small></li>')
                items.append({"@type": "ListItem", "position": len(items) + 1,
                              "name": display_name, "url": f'{SITE}/a/{aid}.html'})
            body.append('</ul></section>')
            body.append(f'<a class="cta" href="{esc(app_link("rank", region=rid, subject=subject if subject != "general" else None))}">앱에서 조건을 바꿔 탐색하기</a>')
            ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": heading,
                  "description": desc, "url": url, "inLanguage": "ko-KR",
                  **({"dateModified": asof} if asof else {}),
                  "speakable": {"@type": "SpeakableSpecification", "cssSelector": [".tldr", ".sub"]},
                  "publisher": {"@type": "Organization", "name": "Open Edu", "url": f"{SITE}/openedu/"},
                  "mainEntity": {"@type": "ItemList", "itemListOrder": "https://schema.org/ItemListUnordered",
                                 "numberOfItems": len(items), "itemListElement": items}}
            twins = ({"json_alternate": f"/g/{rid}/{subject}.json", "md_alternate": f"/g/{rid}/{subject}.md"}
                     if subject != 'general' else {})
            document = page(title, desc, url, '\n'.join(body), ld,
                [("학원실록", f"{SITE}/"), (name, f"{SITE}/g/{rid}.html"), (f"{label} 학원", url)],
                modified_time=(meta or {}).get('generatedAt') or None, **twins)
            (out / 'g' / rid / f'{subject}.html').write_text(document, encoding='utf-8')
            urls.append(url)
    return urls


def region_pages(out: Path, regions, academies, registry, schools, meta) -> list[str]:
    urls = []
    (out / "g").mkdir(parents=True, exist_ok=True)
    for r in regions:
        rid, name = r["id"], r["name_ko"]
        acs = [a for a in academies if a.get("regionId") == rid]
        allac = acs + [a for a in registry if a.get("regionId") == rid]
        sch = [s for s in schools if s.get("regionId") == rid]

        title = f"{name} 학원·학교 — 학군 정보 | 학원실록"
        desc = (f"{name} 학군의 학원 {len(allac):,}곳과 학교 {len(sch)}곳. "
                f"NEIS 공시로 검증하고 커뮤니티 신호로 읽은 학군 정보.")

        asof = ((meta or {}).get("generatedAt") or "")[:10]
        body = [f"<h1>{esc(name)} 학군</h1>",
                f'<p class="sub">{esc(r.get("tagline",""))}</p>',
                *([freshness_pill(asof, " · NEIS 공시 + 후기 분리 검증")] if asof else []),
                f"<p>등록 학원 <strong>{len(allac):,}곳</strong> · "
                f"채점 완료 {len(acs)}곳 · 학교 {len(sch)}곳 "
                f"({', '.join(r['dong_list'])})</p>"]

        body.append('<section class="panel"><h2>과목별 학원 찾기</h2><ul>')
        for subject, rows in subject_groups(allac).items():
            label = SUBJECTS[subject]
            body.append(f'<li><a href="/g/{esc(rid)}/{subject}.html">{esc(name)} {esc(label)} {len(rows):,}곳 전체 보기</a>')
            body.append('<ul>' + ''.join(f'<li><a href="{SITE}/a/{esc(a["id"])}.html">{esc(a.get("displayName") or a["name"])}</a></li>' for a in rows[:8]) + '</ul></li>')
        body.append('</ul><p class="note">이름순 탐색 목록입니다. 실제 모집 학년은 각 상세에서 확인해 주세요.</p></section>')

        for lv, label in (("elementary", "초등학교"), ("middle", "중학교"), ("high", "고등학교")):
            rows = [s for s in sch if s.get("level") == lv]
            if rows:
                body.append(f"<h2>{esc(name)} {label} {len(rows)}곳</h2><ul>")
                body += [f'<li><a href="{SITE}/s/{s["id"]}.html">{esc(s["name"])}</a>'
                         f' — {esc(s.get("foundation",""))}</li>' for s in rows]
                body.append("</ul>")

        body.append(f'<a class="cta" href="{SITE}{esc(app_link("rank", region=rid))}">{esc(name)} 학원 탐색</a>')

        # AEO: 답변 엔진이 그대로 인용할 수 있는 문답 구조
        faq = [
            (f"{name} 학군에 학원이 몇 곳 있나요?",
             f"NEIS 공시 기준 {name} 학군(={', '.join(r['dong_list'])})에 "
             f"학원·교습소가 {len(allac):,}곳 등록돼 있습니다. "
             f"이 중 {len(acs)}곳을 트리스코어로 채점했습니다."),
            (f"{name} 학군에는 어떤 학교가 있나요?",
             f"초등학교 {sum(1 for s in sch if s['level']=='elementary')}곳, "
             f"중학교 {sum(1 for s in sch if s['level']=='middle')}곳, "
             f"고등학교 {sum(1 for s in sch if s['level']=='high')}곳이 있습니다."),
            ("트리스코어는 어떻게 계산되나요?",
             f"{formula_line(meta, ', ')}를 합산합니다. "
             f"후기 근거 {min_sample(meta)}건 미만도 순위에 넣되 '표본 부족'으로 표시하고 근거가 두꺼운 학원 아래에 둡니다. "
             f"자세한 산식은 {SITE}/method.html 에 전부 공개합니다."),
        ]
        body.append("<h2>자주 묻는 질문</h2>")
        for q, a_ in faq:
            body.append(f"<h3>{esc(q)}</h3><p>{esc(a_)}</p>")

        ld = [{"@context": "https://schema.org", "@type": "WebPage", "name": title,
               "description": desc, "url": f"{SITE}/g/{rid}.html", "inLanguage": "ko-KR",
               **({"dateModified": asof} if asof else {}),
               "publisher": {"@type": "Organization", "name": "Open Edu", "url": f"{SITE}/openedu/"}},
              {"@context": "https://schema.org", "@type": "FAQPage",
               "mainEntity": [{"@type": "Question", "name": q,
                               "acceptedAnswer": {"@type": "Answer", "text": a_}}
                              for q, a_ in faq]}]
        (out / "g" / f"{rid}.html").write_text(
            page(title, desc, f"{SITE}/g/{rid}.html", "\n".join(body), ld,
                 [("학원실록", f"{SITE}/"), (name, f"{SITE}/g/{rid}.html")],
                 json_alternate=f"/g/{rid}.json", md_alternate=f"/g/{rid}.md",
                 modified_time=(meta or {}).get("generatedAt") or None),
            encoding="utf-8")
        urls.append(f"{SITE}/g/{rid}.html")
    return urls


def track_pages(out: Path, tracks, academies) -> list[str]:
    urls = []
    (out / "t").mkdir(parents=True, exist_ok=True)
    for t in tracks:
        tid = t["id"]
        band = BANDS.get(t.get("grade_band"), "")
        title = f"{t['title']} 테크트리 — 학원 진학 경로 | 학원실록"
        # 학년대를 설명에 박아 둔다. '초4 수학학원' 같은 검색어가 실제로 많다.
        desc = t.get("summary") or f"{t['title']} 진학 경로와 단계별 학원."
        if band and band not in desc:
            desc = f"{band} 구간. {desc}"
        body = [f"<h1>{esc(t['title'])} 테크트리</h1>",
                f'<p class="sub">{esc(t.get("summary",""))}</p>']
        for st in t["stages"]:
            body.append(f"<h2>{esc(st['title'])}"
                        + (f" — {esc(st.get('subtitle'))}" if st.get("subtitle") else "")
                        + "</h2>")
            if st.get("goal"):
                body.append(f"<p><strong>목표</strong> {esc(st['goal'])}</p>")
            if st.get("exit_criteria"):
                body.append(f"<p><strong>다음 단계 기준</strong> {esc(st['exit_criteria'])}</p>")
            rows = [a for a in academies if st["id"] in (a.get("stages") or [])][:12]
            if rows:
                body.append("<ul>")
                body += [f'<li><a href="{SITE}/a/{a["id"]}.html">'
                         f'{esc(a.get("displayName") or a["name"])}</a></li>' for a in rows]
                body.append("</ul>")
        body.append(f'<a class="cta" href="{SITE}{esc(app_link("tree", track=tid, subject=t.get("subject"), band=t.get("grade_band")))}">학습 경로 보기</a>')
        stage_items = [{"@type": "ListItem", "position": i + 1, "name": st["title"],
                        **({"description": st["goal"]} if st.get("goal") else {})}
                       for i, st in enumerate(t["stages"])]
        ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": title,
              "description": desc, "url": f"{SITE}/t/{tid}.html", "inLanguage": "ko-KR",
              "publisher": {"@type": "Organization", "name": "Open Edu", "url": f"{SITE}/openedu/"},
              "mainEntity": {"@type": "ItemList", "itemListOrder": "https://schema.org/ItemListOrderAscending",
                             "numberOfItems": len(stage_items), "itemListElement": stage_items}}
        (out / "t" / f"{tid}.html").write_text(
            page(title, desc, f"{SITE}/t/{tid}.html", "\n".join(body), ld,
                 [("학원실록", f"{SITE}/"), (t["title"], f"{SITE}/t/{tid}.html")],
                 json_alternate=f"/t/{tid}.json", md_alternate=f"/t/{tid}.md"),
            encoding="utf-8")
        urls.append(f"{SITE}/t/{tid}.html")
    return urls


def method_page(out: Path, meta) -> list[str]:
    """산식 공개 페이지의 정적 판본.

    앱에도 같은 페이지가 있지만 그것은 해시 라우트(/#/method)라 서버로
    전달되지 않는다. 크롤러가 그 주소를 받으면 빈 SPA 껍데기를 받는다 —
    llms.txt 가 AI 답변 엔진에게 인용하라고 안내하던 주소가 바로 그것이었다.
    실명 사업자를 점수로 줄 세우면서 계산 방법을 못 읽게 두면 공개한 것이 아니다.
    """
    parts = formula_parts(meta)
    ms = min_sample(meta)
    prior = (meta or {}).get("reputationPriorCount", 12)
    half = (meta or {}).get("recencyHalflifeDays", 180)

    b = []
    b.append("<h1>트리스코어는 어떻게 계산되나요</h1>")
    b.append('<p class="sub">학원실록은 랭킹 산식을 공개합니다. 점수가 어떻게 나왔는지 '
             '설명할 수 없다면, 그 점수로 학원을 줄 세울 자격도 없다고 봅니다.</p>')

    b.append("<h2>산식</h2>")
    b.append("<p><strong>트리스코어 = " + esc(formula_line(meta)) + "</strong></p>")
    b.append(f"<p>유효 표본 {ms}건 미만은 순위를 매기지 않습니다. "
             f"표본이 0건이면 점수 자체를 내지 않습니다 — 근거가 없는 것과 "
             f"점수가 낮은 것은 다른 상태입니다.</p>")

    b.append("<h2>네 기둥</h2>")
    for name, pct in parts:
        key = next(k for k, v in PILLAR_NAMES.items() if v == name)
        b.append(f"<h3>{esc(name)} · {pct}%</h3><ul>")
        for line in PILLAR_DETAIL.get(key, []):
            b.append(f"<li>{esc(line)}</li>")
        b.append("</ul>")

    if len(parts) >= 4:
        b.append("<h2>무엇을 가장 무겁게 보나요</h2>")
        b.append(f"<p>가장 무겁게 두는 것은 {esc(parts[0][0])} {parts[0][1]}%, "
                 f"{esc(parts[1][0])} {parts[1][1]}% 입니다. 학부모가 실제로 묻는 것이 "
                 f"‘평이 좋은가’와 ‘가고 싶어도 갈 수 있는가’ 둘이기 때문입니다. "
                 f"들어가기 어렵다는 사실 자체가 수요의 가장 정직한 표현이고, 자리가 남는 "
                 f"학원과 대기를 거는 학원을 같은 저울에 놓으면 지금 학원가의 현황이 "
                 f"보이지 않습니다.</p>")
        b.append(f"<p>나머지는 {esc(parts[2][0])} {parts[2][1]}%, "
                 f"{esc(parts[3][0])} {parts[3][1]}% 입니다. 화제성은 좋고 나쁨이 아니라 "
                 f"‘지금 많이 이야기되는가’일 뿐이고, 투명성은 공시를 성실히 했는지를 볼 뿐 "
                 f"수업의 질과는 다른 이야기이기 때문입니다.</p>")

    b.append("<h2>표본이 적으면 순위를 매기지 않습니다</h2>")
    b.append("<p>후기 3건으로 만점을 받은 학원이 후기 200건으로 평균을 받은 학원보다 위에 "
             "오는 것은 통계가 아니라 사고입니다. 그래서 두 가지 장치를 둡니다.</p>")
    b.append(f"<p>첫째, 베이지안 축소. 모든 학원의 평판 점수를 같은 지역·과목 코호트의 평균 "
             f"쪽으로 {prior}건만큼 끌어당깁니다. 표본이 적을수록 평균에 가깝게 눌립니다.</p>")
    b.append(f"<p>둘째, 최소 표본. 유효 후기 {ms}건 미만인 학원은 순위에서 아예 빼고 별도 "
             f"목록으로 보여줍니다. 점수가 나빠서가 아니라, 적은 표본으로 등수를 매기는 것이 "
             f"그 학원에 부당하기 때문입니다.</p>")

    b.append("<h2>예체능·기타는 두 가지만 봅니다</h2>")
    b.append("<p>미술·음악·체육 학원과 그 외 학원은 평판 60%, 화제성 40% 두 축으로만 순위를 "
             "냅니다. 투명성을 빼는 이유는 예능 학원의 교습과정 공시가 ‘미술’ 한 줄인 경우가 "
             "많아, 상세도를 점수로 치면 학원의 실제 차이가 아니라 공시 습관을 재게 되기 "
             "때문입니다. 진입난이도를 빼는 이유는 레벨테스트나 대기 개념이 없는 곳이 "
             "대부분이라 신호가 잡히지 않기 때문입니다. 없는 것을 0점으로 치면 그것이 곧 "
             "왜곡입니다.</p>")
    b.append("<p>순위는 과목별로만 냅니다. 수학 학원과 미술 학원을 한 줄에 세우면 그 순위가 "
             "무엇을 뜻하는지 설명할 수 없습니다.</p>")

    b.append("<h2>긍정률은 무엇인가요</h2>")
    b.append(f"<p>분모는 의견을 낸 후기만 셉니다. 좋다고도 나쁘다고도 하지 않은 중립 서술은 "
             f"빼고, 긍정과 부정을 표현한 글만 놓고 그중 긍정의 비율을 냅니다. 중립까지 넣으면 "
             f"어디나 25~40%에 몰려 변별이 되지 않습니다 — 국내 커뮤니티 글에는 정보 전달 "
             f"위주의 중립 서술이 많기 때문입니다. 유효 후기가 {ms}건 미만이면 표시하지 "
             f"않습니다. 설문으로 받은 추천 의향이 아니므로 다른 서비스의 추천율과 같은 값이 "
             f"아닙니다.</p>")

    b.append("<h2>최근 글에 더 무게를 둡니다</h2>")
    b.append(f"<p>학원은 강사가 바뀌고 반 편성이 바뀝니다. 3년 전 후기와 지난달 후기가 같은 "
             f"무게일 수 없습니다. 그래서 모든 글에 반감기 {half}일의 감쇠를 겁니다 — 6개월 된 "
             f"글은 0.37, 1년 된 글은 0.13의 무게를 받습니다. 평판·화제성·진입난이도 모두에 "
             f"적용됩니다.</p>")
    b.append("<p>작성일을 알 수 없는 글(카페 검색 결과는 날짜를 주지 않습니다)은 6개월 된 글과 "
             "같은 무게로 둡니다. 모르는 것을 최신으로도, 오래된 것으로도 취급하지 않기 "
             "위해서입니다.</p>")

    b.append("<h2>과목마다 따로 셉니다</h2>")
    b.append("<p>한 학원이 여러 과목을 가르치는 것은 정상입니다. 하지만 랭킹은 과목마다 따로 "
             "매깁니다. 수학 후기가 수백 건인 종합학원이 그 점수를 그대로 들고 과학 랭킹 상위에 "
             "오르면, 그 순위는 ‘이 학원의 과학이 좋다’가 아니라 ‘이 학원이 유명하다’를 뜻하게 "
             "되기 때문입니다.</p>")
    b.append("<p>과목 판별은 학원 이름 근처(앞뒤 45자)에 나온 과목어만 봅니다. 글 전체에서 "
             "찾으면 지역 잡담이 전부 그 학원의 근거가 됩니다. 과목을 밝히지 않은 후기는 그 "
             "학원의 대표 과목에만 넣습니다.</p>")

    b.append("<h2>지점을 가려서 셉니다</h2>")
    b.append("<p>유명 학원은 여러 곳에 지점이 있는데 후기는 브랜드 이름으로 쓰입니다. 그대로 "
             "두면 분당 지점 후기가 대치 지점의 점수가 됩니다. 글이 지역을 밝히면 그 권역의 "
             "지점만 근거로 삼고, 네 학군 밖(분당·평촌·송도 등)을 가리키는 글은 어느 지점에도 "
             "넣지 않습니다.</p>")
    b.append("<p>글이 지역을 밝히지 않으면 이름이 걸리는 지점 전부에 똑같이 반영하고 ‘지점 불명 "
             "· 브랜드 공통’으로 표시합니다 — 같은 글이 여러 지점에 보이는 것은 오류가 "
             "아닙니다. 지역 판별은 제목을 우선합니다. 본문에 나오는 지역 이름은 다른 학원의 "
             "상호에 박혀 있는 경우가 많기 때문입니다.</p>")

    b.append("<h2>후기마다 무게가 다릅니다</h2>")
    b.append("<p>커뮤니티에서 수집한 글이 가장 낮습니다. 작성자를 확인할 수 없고 광고가 섞이기 "
             "때문입니다. 로그인해 남긴 후기는 그보다 높고, 재원 증빙이 확인된 후기가 가장 "
             "높습니다. 재원 인증에 만점을 주지는 않습니다 — 확인한 것은 ‘실제로 다녔다’이지 "
             "‘이 평가가 옳다’가 아니기 때문입니다.</p>")

    b.append("<h2>광고와 후기를 어떻게 구분하나요</h2>")
    b.append("<p>체험단·원고료·협찬 문구, 연락처와 외부 링크, 해시태그 도배, 같은 어절의 기계적 "
             "반복 — 이런 신호를 모아 게시물마다 스팸 점수를 매깁니다. 0.6을 넘으면 점수 "
             "계산에서 제외하고, 그 아래여도 신뢰도 가중치를 그만큼 깎습니다. 한 작성자가 같은 "
             "학원에 네 번 이상 등장하면 바이럴로 보고 가중치를 반비례로 줄입니다.</p>")

    b.append("<h2>교습비를 쓰지 않는 이유</h2>")
    b.append("<p>NEIS 공시는 금액을 주지만 교습시간을 주지 않습니다. 주 2회 26만원과 주 5회 "
             "26만원이 같은 값으로 나란히 서게 됩니다. 비교가 성립하지 않는 숫자를 화면에 "
             "올리면 그것은 정보가 아니라 오해의 원인입니다. 그래서 점수에서도 화면에서도 "
             "뺐습니다.</p>")

    b.append("<h2>등급반별 난이도를 내놓지 않는 이유</h2>")
    b.append("<p>반 이름 주변에서 난이도·대기 언급을 세어 만들어 봤지만 되지 않았습니다. 채점 "
             "대상 400곳 전체에서 반 이름과 난이도 표현이 함께 붙은 글이 186건뿐이었고, 계산 "
             "결과도 기초반이 최상위반보다 어렵게 나왔습니다. 숫자를 내면 정밀해 보이지만 "
             "근거가 없습니다. 대신 테크트리의 단계별 진입 기준을 보세요.</p>")

    b.append("<h2>데이터는 어디서 오나요</h2>")
    b.append("<table>"
             "<tr><th>NEIS 학원교습소정보</th>"
             "<td>학원명·주소·정원·교습과정·등록상태 (공공데이터)</td></tr>"
             "<tr><th>네이버 검색 오픈 API</th>"
             "<td>카페글·블로그·지식iN 스니펫 (공식 API)</td></tr>"
             "<tr><th>큐레이션 테크트리</th>"
             "<td>단계 구성과 진급 경로 (직접 작성)</td></tr></table>")

    b.append("<h2>무엇을 하지 않나요</h2><ul>")
    for line in [
        "게시물 본문을 저장하거나 재배포하지 않습니다. 원문은 링크로만 안내합니다.",
        "작성자의 아이디·닉네임을 저장하지 않습니다. 중복 판별용 해시만 남깁니다.",
        "광고비를 받고 순위를 바꾸지 않습니다.",
        "표본이 부족한 학원에 순위를 붙이지 않습니다.",
        "‘최악의 학원’ 같은 하위 랭킹을 만들지 않습니다.",
        "수집을 거부한 사이트의 글을 가져오지 않습니다. robots.txt 를 먼저 확인하고 "
        "도구를 바꿔 우회하지 않습니다.",
        "근거가 모자란 지표를 만들어 내지 않습니다. 교습비와 등급반별 난이도가 그래서 "
        "빠져 있습니다.",
    ]:
        b.append(f"<li>{esc(line)}</li>")
    b.append("</ul>")

    b.append("<h2>이해상충 고지</h2>")
    b.append("<p>학원실록의 운영사 Open Edu 는 1:1 원어민 영어 교육 사업을 함께 운영합니다. "
             "영어 과목의 평가에 이해상충 소지가 있으므로 이를 명시합니다. Open Edu 의 자체 "
             "서비스는 랭킹 대상에 포함하지 않습니다.</p>")

    b.append("<h2>틀린 것을 발견하셨다면</h2>")
    b.append("<p>정정을 요청해 주세요. 접수한 내용은 사람이 확인하고 처리합니다.</p>")
    b.append(f'<a class="cta" href="{SITE}/#/method">정정 요청하기</a>')

    gen = (meta or {}).get("generatedAt", "")
    cnt = (meta or {}).get("mentionCount", 0)
    b.append(f'<p class="sub" data-generated-at="true">데이터 생성 시각: {esc(gen) or "—"} · 분석 글 {cnt:,}건</p>')

    title = "트리스코어 산식 — 학원 랭킹 계산 방법 전면 공개 | 학원실록"
    desc = ("학원실록이 학원 순위를 매기는 방법을 전부 공개합니다. "
            + formula_line(meta, ", ")
            + f". 유효 표본 {ms}건 미만은 순위를 매기지 않습니다.")
    ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": "트리스코어는 어떻게 계산되나요",
        "description": desc,
        "inLanguage": "ko-KR",
        "url": f"{SITE}/method.html",
        "publisher": {"@type": "Organization", "name": "Open Edu",
                      "url": f"{SITE}/openedu/"},
    }
    (out / "method.html").write_text(
        page(title, desc, f"{SITE}/method.html", "\n".join(b), ld,
             [("학원실록", f"{SITE}/"), ("트리스코어 산식", f"{SITE}/method.html")],
             og_type="article", md_alternate="/method.md"),
        encoding="utf-8")
    md_lines = [
        "# 트리스코어는 어떻게 계산되나요 (TreeScore Methodology)",
        "",
        f"> {desc}",
        "",
        f"출처: {SITE}/method.html · 데이터 생성 시각: {gen or '—'} · 분석 글 {cnt:,}건",
        "",
        "## 산식",
        f"- 학술 과목(수학·영어·국어·과학): **{formula_line(meta)}**",
        "- 예체능·기타: **평판 60% + 화제성 40%** (다른 저울이라 학술 과목과 비교하지 않습니다)",
        f"- 베이지안 축소: 같은 지역·과목 코호트 평균 쪽으로 사전표본 {prior}건 축소",
        f"- 최신성 감쇠: 반감기 {half}일 지수 감쇠",
        f"- 최소 표본 기준: 유효 표본 {ms}건 미만은 '표본 부족'으로 표시해 근거가 두꺼운 학원 아래에 둡니다. 표본 0건이면 점수를 내지 않습니다.",
        "",
        "## 네 기둥",
    ]
    for name, pct in parts:
        key = next(k for k, v in PILLAR_NAMES.items() if v == name)
        md_lines.append(f"### {name} ({pct}%)")
        for line in PILLAR_DETAIL.get(key, []):
            md_lines.append(f"- {line}")
        md_lines.append("")
    md_lines += [
        "## 무엇을 하지 않나요",
        "- 교습비를 비교하지 않습니다 (NEIS 공시에 교습시간이 없어 금액만으로는 비교가 성립하지 않습니다).",
        "- 등급반별 난이도나 '최악의 학원' 하위 랭킹을 만들지 않습니다.",
        "- 광고비를 받고 순위를 바꾸지 않으며, 운영사 Open Edu(1:1 영어 교육 사업자)의 서비스는 랭킹 대상에서 제외합니다.",
        "- 게시물 본문·작성자 아이디를 저장·재배포하지 않고 원문 링크로만 안내합니다.",
        "",
        "## 데이터 출처",
        "- NEIS 학원교습소정보 (공공데이터): 학원명·주소·정원·교습과정·등록상태",
        "- 네이버 검색 오픈 API: 카페글·블로그·지식iN 스니펫",
        "- 큐레이션 테크트리: 단계 구성과 진급 경로",
        "",
    ]
    (out / "method.md").write_text("\n".join(md_lines), encoding="utf-8")
    return [f"{SITE}/method.html"]


def calendar_pages(out: Path, regions, calendar_data: dict | None, meta=None) -> list[str]:
    """Static HTML + JSON + Markdown for upcoming academy briefings & test schedules."""
    url = f"{SITE}/calendar/"
    cal = calendar_data if isinstance(calendar_data, dict) else {}
    asof = ((cal.get("generatedAt") or (meta or {}).get("generatedAt") or "")[:10])
    region_name = {r["id"]: r["name_ko"] for r in regions}
    raw_events = cal.get("events") or []
    events = []
    for ev in raw_events:
        if not isinstance(ev, dict) or not ev.get("title"):
            continue
        ev_url = safe_url(ev.get("url"))
        dates = [d for d in (ev.get("dates") or []) if _iso_date(d)]
        ev_regions = [r for r in (ev.get("regions") or []) if r in region_name]
        ev_bands = [b for b in (ev.get("bands") or []) if b in BANDS]
        events.append({
            "title": ev["title"],
            "url": ev_url,
            "kind": ev.get("kind") or "session",
            "label": ev.get("label") or "설명회",
            "source": ev.get("source") or "",
            "postedAt": _iso_date(ev.get("postedAt")),
            "dates": dates,
            "regions": ev_regions,
            "regionNames": [region_name[r] for r in ev_regions],
            "bands": ev_bands,
            "bandLabels": [BANDS[b] for b in ev_bands],
        })
    events.sort(key=lambda e: (e["dates"][0] if e["dates"] else "9999-99-99", e["title"]))

    title = "대치·목동·반포·잠실 학원 설명회·입학 일정 | 학원실록"
    desc = (f"대치·목동·반포·잠실 학원의 다가오는 설명회와 입학 일정 {len(events)}건. "
            "학원 공식 홈페이지와 공개 안내 글에서 모아 날짜와 원문 링크를 함께 정리합니다.")
    body = [f"<h1>학원 설명회 · 입학 일정</h1>", f'<p class="sub">{esc(desc)}</p>']
    if asof:
        body.append(freshness_pill(asof, " · 학원 공식 안내·블로그 자동 수집"))
        body.append('<p class="note">일정과 신청 여부는 각 학원 원문 안내에서 직접 확인하세요.</p>')
    for r in regions:
        rid, rname = r["id"], r["name_ko"]
        r_events = [e for e in events if rid in e["regions"]]
        body.append(f'<section class="panel"><h2>{esc(rname)} 학군 일정 ({len(r_events)}건)</h2>')
        if r_events:
            body.append('<ul class="related">')
            for e in r_events[:30]:
                dtxt = ", ".join(e["dates"]) if e["dates"] else "일정 원문 확인"
                btxt = (" · " + ", ".join(e["bandLabels"])) if e["bandLabels"] else ""
                if e["url"]:
                    body.append(f'<li><a href="{esc(e["url"])}" rel="noopener noreferrer">{esc(e["title"])}</a>'
                                f'<small>{esc(dtxt)}{esc(btxt)}</small></li>')
                else:
                    body.append(f'<li><span>{esc(e["title"])}</span><small>{esc(dtxt)}{esc(btxt)}</small></li>')
            body.append('</ul>')
        else:
            body.append('<p class="note">현재 확인된 다가오는 일정이 없습니다.</p>')
        body.append('</section>')
    body.append(f'<p><a class="cta" href="{SITE}{esc(app_link("calendar"))}">앱에서 달력으로 보기</a> '
                '<a class="cta secondary" href="/ranking/">학군별 학원 순위 보기</a></p>')
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": title,
          "description": desc, "url": url, "inLanguage": "ko-KR",
          **({"dateModified": asof} if asof else {}),
          "publisher": {"@type": "Organization", "name": "Open Edu", "url": f"{SITE}/openedu/"}}
    (out / "calendar").mkdir(parents=True, exist_ok=True)
    (out / "calendar/index.html").write_text(
        page(title, desc, url, "\n".join(body), ld, [("학원실록", f"{SITE}/"), ("설명회 일정", url)],
             json_alternate="/calendar/index.json", md_alternate="/calendar/index.md",
             modified_time=cal.get("generatedAt") or (meta or {}).get("generatedAt") or None),
        encoding="utf-8")

    payload = {
        "schemaVersion": 1, "asOf": asof, "windowDays": cal.get("windowDays", 62),
        "title": "대치·목동·반포·잠실 학원 설명회·입학 일정",
        "count": len(events), "regions": region_name, "bands": BANDS,
        "events": events, "sourcePage": url, "markdown": f"{SITE}/calendar/index.md",
        "notes": ["학원 공식 홈페이지와 공개 블로그 안내에서 수집한 일정입니다.",
                  "정원 마감·시간 변경이 잦으므로 신청 전 원문 링크(url)에서 직접 확인하세요."],
    }
    (out / "calendar/index.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    md = [f"# 대치·목동·반포·잠실 학원 설명회·입학 일정", "", f"> {desc}", "",
          f"자료 기준 {asof} · 출처 {url}", ""]
    for r in regions:
        rid, rname = r["id"], r["name_ko"]
        r_events = [e for e in events if rid in e["regions"]]
        if not r_events:
            continue
        md += [f"## {rname} ({len(r_events)}건)", "", "| 날짜 | 학년 | 일정 | 출처 |", "|---|---|---|---|"]
        for e in r_events[:30]:
            dtxt = ", ".join(e["dates"]) or "원문 확인"
            btxt = ", ".join(e["bandLabels"]) or "미확인"
            md.append(f"| {dtxt} | {btxt} | {e['title']} | {e['url'] or '—'} |")
        md.append("")
    (out / "calendar/index.md").write_text("\n".join(md), encoding="utf-8")
    return [url]


def _rank_entry(s) -> dict:
    return {"rank": s["rankInRegion"], "of": s.get("regionRankedCount"),
            "sample": s.get("sampleSize") or 0, "score": round(s.get("total") or 0, 1),
            "thinSample": (s.get("sampleSize") or 0) < 10}


def _grade_map(model) -> dict:
    grades = {}
    for g in model["grades"]:
        grades.setdefault(g["subject"], [])
        if g["band"] not in grades[g["subject"]]:
            grades[g["subject"]].append(g["band"])
    return grades


def index_row(a, model) -> dict:
    """One academy in /search-index.json. Same facts as the HTML page, nothing estimated here."""
    aid = model["entityId"]
    row = {"id": aid, "name": model["displayName"], "region": model["regionId"],
           "subjects": [s["id"] for s in model["subjects"]], "kind": model["kind"],
           "url": f"/a/{aid}.html", "json": f"/a/{aid}.json"}
    if a.get("name") and a["name"] != model["displayName"]:
        row["registeredName"] = a["name"]
    aka = [x for x in (a.get("aliases") or []) if isinstance(x, str) and x not in (a.get("name"), model["displayName"])]
    if aka:
        row["aka"] = aka[:5]
    grades = _grade_map(model)
    if grades:
        row["grades"] = grades
    ranks = {k: _rank_entry(s) for k, s in ranked_scores(a).items()}
    if ranks:
        row["ranks"] = ranks
    sample = (a.get("score") or {}).get("sampleSize") or 0
    if model["kind"] == "evaluated" and sample:
        row["sample"] = sample
    if model["address"]:
        row["address"] = model["address"]
    return row


def _score_summary(s: dict) -> dict:
    """Compact recorded score pillars and signals; never fabricates missing fields."""
    out = {"total": round(s.get("total") or 0, 1),
           "sampleSize": s.get("sampleSize") or 0,
           "isRanked": bool(s.get("isRanked"))}
    for key in ("confidence", "subjectGroup", "momentumDirection", "selectivityTier"):
        if s.get(key):
            out[key] = s[key]
    for key in ("reputation", "selectivity", "momentum", "transparency", "positiveRate"):
        if isinstance(s.get(key), (int, float)):
            out[key] = round(s[key], 1)
    if s.get("rankInRegion"):
        out["rankInRegion"] = s["rankInRegion"]
    if s.get("regionRankedCount"):
        out["regionRankedCount"] = s["regionRankedCount"]
    return out


def academy_record(a, model, region_name: str) -> dict:
    """/a/{id}.json — the academy page as data. Score only when there is evidence (표본 0 은 점수 없음)."""
    score = a.get("score") or {}
    sample = score.get("sampleSize") or 0
    has_evidence = model["kind"] == "evaluated" and bool(sample)
    aid = model["entityId"]
    rid = model["regionId"]
    asof = (model.get("dataGeneratedAt") or "")[:10]
    first_sub = next((s["id"] for s in model["subjects"] if s["id"] != "general"), None)
    rec = {**model, "name": model["displayName"], "registeredName": a.get("name"),
           "regionName": region_name, "htmlUrl": f"{SITE}/a/{aid}.html",
           **({"markdownUrl": f"{SITE}/a/{aid}.md"} if model["kind"] == "evaluated" else {}),
           "freshness": {"updatedAt": asof, "cadence": "daily"},
           "nextLinks": {
               "html": f"{SITE}/a/{aid}.html",
               "district": f"{SITE}/g/{rid}.html",
               **({"subjectRanking": f"{SITE}/g/{rid}/{first_sub}.html"} if first_sub else {}),
               "calendar": f"{SITE}/calendar/",
           },
           "registrationStatus": a.get("registrationStatus"), "capacity": a.get("capacity"),
           "registrationCount": a.get("registrationCount", 1),
           "gradesBySubject": _grade_map(model),
           "ranks": {k: _rank_entry(s) for k, s in ranked_scores(a).items()},
           "score": (_score_summary(score) if has_evidence else None),
           "evidence": evidence_links(a) if sample else [],
           "notes": ["트리스코어는 이용자 별점·추천이 아니라 공개 커뮤니티 글에서 계산한 추정 지표입니다.",
                     "점수가 없는 것은 낮은 점수가 아니라 근거가 아직 없다는 뜻입니다.",
                     "NEIS 공식 등록 정보와 커뮤니티 후기 분석을 분리해 매일 자동 갱신합니다."],
           "method": f"{SITE}/method.html"}
    if a.get("dong"):
        rec["dong"] = a["dong"]
    if _iso_date(a.get("establishedOn")):
        rec["establishedOn"] = _iso_date(a.get("establishedOn"))
    if isinstance(a.get("lat"), (int, float)) and isinstance(a.get("lng"), (int, float)):
        rec["geo"] = {"lat": a["lat"], "lng": a["lng"]}
    aka = [x for x in (a.get("aliases") or []) if isinstance(x, str) and x and x not in (a.get("name"), model["displayName"])]
    if aka:
        rec["aliases"] = aka[:8]
    if a.get("brand"):
        rec["brand"] = a["brand"]
    if a.get("stages"):
        rec["stages"] = list(a["stages"])
    if has_evidence:
        sub_scores = {k: _score_summary(v) for k, v in (a.get("subjectScores") or {}).items()
                      if isinstance(v, dict) and v.get("sampleSize")}
        if sub_scores:
            rec["subjectScores"] = sub_scores
        aspects = {}
        for k, v in (a.get("aspects") or {}).items():
            if isinstance(v, dict) and (v.get("n") or 0) >= 2:
                aspects[k] = {"label": v.get("label") or k, "n": v["n"],
                              "positive": v.get("positive", 0), "negative": v.get("negative", 0)}
        if aspects:
            rec["aspects"] = aspects
        profile = _clean_profile(a)
        if profile:
            rec["profile"] = profile
    return rec


def _academy_markdown(rec: dict) -> str:
    """/a/{id}.md — compact, citation-ready Markdown twin for evaluated academies."""
    asof = (rec.get("freshness") or {}).get("updatedAt") or (rec.get("dataGeneratedAt") or "")[:10]
    subs = " · ".join(s["label"] for s in rec.get("subjects") or []) or "과목 미확인"
    grades = ", ".join(f"{g['label']} ({g['basisLabel']})" for g in rec.get("grades") or []) or "대상 학년 미확인"
    lines = [
        f"# {rec['name']} ({rec.get('regionName', '')} · {subs})",
        "",
        f"> 최종 업데이트: {asof or '확인 중'} (매일 자동 갱신 · NEIS 공식 등록과 공개 후기 분리)  ",
        f"> 페이지: {rec['htmlUrl']} · JSON: {SITE}/a/{rec['entityId']}.json",
        "",
        "## LAYER 1 · NEIS 공식 등록 사실",
        f"- 등록명: {rec.get('registeredName') or rec['name']}",
        f"- 등록 상태: {rec.get('registrationStatus') or '미확인'}",
        f"- 주소: {rec.get('address') or '미확인'}",
        f"- 수업 과목: {subs}",
        f"- 대상 학년: {grades}",
    ]
    if rec.get("establishedOn"):
        lines.append(f"- 개설일: {rec['establishedOn']}")
    if rec.get("capacity"):
        lines.append(f"- 공시 정원: {rec['capacity']}명")
    contact = rec.get("contact") or {}
    if contact.get("phone"):
        lines.append(f"- 전화: {contact['phone']}")
    if contact.get("officialUrl"):
        lines.append(f"- 공식 홈페이지: {contact['officialUrl']}")

    lines += ["", "## LAYER 2 · 검증 후기 분석 (이용자 별점 아님)"]
    sc = rec.get("score")
    if sc:
        bits = [f"유효 표본 {sc.get('sampleSize', 0)}건", f"트리스코어 {sc.get('total', 0)}점"]
        if sc.get("positiveRate") is not None:
            bits.append(f"긍정률 {sc['positiveRate']}%")
        if sc.get("selectivityTier") in SELECTIVITY_LABELS:
            bits.append(f"진입난이도 {SELECTIVITY_LABELS[sc['selectivityTier']]}")
        if sc.get("momentumDirection") in TREND_LABELS:
            bits.append(f"언급 추세 {TREND_LABELS[sc['momentumDirection']]}")
        lines.append("- 요약 지표: " + " · ".join(bits))
        for sk, rk in (rec.get("ranks") or {}).items():
            thin = " (표본 부족)" if rk.get("thinSample") else ""
            lines.append(
                f"- 학군 순위 ({rec.get('regionName', '')} {SUBJECTS.get(sk, sk)}): "
                f"{rk['rank']}위 / {rk.get('of') or '—'}곳 (표본 {rk.get('sample', 0)}건{thin})"
            )
    else:
        lines.append("- 유효 후기 근거가 아직 없어 점수를 매기지 않았습니다.")

    prof = rec.get("profile") or {}
    if prof:
        lines += ["", "### 후기 기반 학원 프로필"]
        if (prof.get("levelTest") or {}).get("note"):
            lines.append(f"- 레벨테스트: {prof['levelTest']['note']}")
        if (prof.get("homework") or {}).get("note"):
            load = f"({prof['homework']['load']}) " if prof["homework"].get("load") else ""
            lines.append(f"- 숙제량: {load}{prof['homework']['note']}")
        if (prof.get("curriculum") or {}).get("note"):
            lines.append(f"- 커리큘럼: {prof['curriculum']['note']}")
        if (prof.get("ops") or {}).get("note"):
            lines.append(f"- 위치·운영: {prof['ops']['note']}")

    ev = rec.get("evidence") or []
    if ev:
        lines += ["", "### 확인된 원문 후기 링크"]
        for item in ev[:10]:
            dt = f" ({item['postedAt']})" if item.get("postedAt") else ""
            lines.append(f"- [{item['title']}]({item['url']}){dt}")

    nxt = rec.get("nextLinks") or {}
    lines += [
        "",
        "## 직접 확인 가능한 1차 자료",
        f"- 학원 상세 및 원문 후기 전체: {rec['htmlUrl']}",
    ]
    if nxt.get("subjectRanking"):
        lines.append(f"- 같은 학군·과목 순위표: {nxt['subjectRanking']}")
    lines += [
        f"- 이번 달 학원 설명회·입학 일정: {SITE}/calendar/",
        f"- 평가 산식과 한계: {SITE}/method.html",
        "",
    ]
    return "\n".join(lines)


def agent_data(out: Path, academies, registry, regions, meta=None,
               models: dict[str, dict] | None = None) -> dict:
    """Machine-readable twins of the HTML: search index, per-academy JSON, and evaluated Markdown."""
    region_name = {r["id"]: r["name_ko"] for r in regions}
    evaluated_ids = {str(a["id"]) for a in academies}
    generated = (meta or {}).get("generatedAt", "")
    rows = []
    a_dir = out / "a"
    a_dir.mkdir(parents=True, exist_ok=True)
    for a in list(academies) + list(registry):
        aid = str(a["id"])
        model = (models.get(aid) if models is not None else None)
        if model is None:
            model = academy_model(a, evaluated=aid in evaluated_ids, generated_at=generated)
            if models is not None:
                models[aid] = model
        rows.append(index_row(a, model))
        rec = academy_record(a, model, region_name.get(model["regionId"], ""))
        (a_dir / f"{aid}.json").write_text(json.dumps(rec, ensure_ascii=False, separators=(",", ":")),
                                           encoding="utf-8")
        if aid in evaluated_ids:
            (a_dir / f"{aid}.md").write_text(_academy_markdown(rec), encoding="utf-8")
    rows.sort(key=lambda r: (r["region"], r["name"], r["id"]))
    index = {
        "schemaVersion": 1, "site": SITE, "generatedAt": generated,
        "about": "학원실록 학원 검색 색인. 각 행은 /a/{id}.html 페이지와 같은 사실이다. "
                 "ranks 는 과목별·학군별 후기 순위(추정 지표, 추천 아님). grades 는 근거가 있는 학년만. "
                 "sample 은 후기 근거 수. 값이 없으면 모르는 것이다.",
        "fields": {"id": "NEIS 학원지정번호", "name": "표시명", "registeredName": "NEIS 등록명(다를 때만)",
                   "aka": "다른 이름", "region": "학군 id", "subjects": "과목 id",
                   "grades": "과목별 근거 있는 학년 구간", "ranks": "과목별 {rank, of, sample, score, thinSample}",
                   "sample": "후기 근거 수", "kind": "evaluated | registry_only", "url": "HTML", "json": "상세 JSON"},
        "regions": region_name, "subjects": SUBJECTS, "bands": BANDS,
        "regionShards": {rid: f"{SITE}/g/{rid}/search-index.json" for rid in region_name},
        "count": len(rows), "academies": rows,
    }
    (out / "search-index.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")),
                                           encoding="utf-8")
    for rid, rname in region_name.items():
        shard_rows = []
        for r in rows:
            if r["region"] != rid:
                continue
            compact = {"id": r["id"], "name": r["name"], "subjects": r["subjects"], "kind": r["kind"]}
            for opt_key in ("registeredName", "aka", "grades", "ranks", "sample"):
                if opt_key in r:
                    compact[opt_key] = r[opt_key]
            shard_rows.append(compact)
        shard_dir = out / "g" / rid
        shard_dir.mkdir(parents=True, exist_ok=True)
        shard = {
            "schemaVersion": 1, "site": SITE, "generatedAt": generated,
            "region": rid, "regionName": rname,
            "urlTemplate": "/a/{id}.html", "jsonTemplate": "/a/{id}.json",
            "about": f"{rname} 학군 경량 학원 이름·ID 검색 색인. 주소·공시·후기 근거 상세는 /a/{{id}}.json 에 있습니다.",
            "subjects": SUBJECTS, "bands": BANDS,
            "count": len(shard_rows), "academies": shard_rows,
        }
        (shard_dir / "search-index.json").write_text(
            json.dumps(shard, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return index


AGENT_NOTES = [
    "트리스코어는 이용자 별점·추천이 아니라 공개 커뮤니티 글에서 계산한 추정 지표입니다.",
    "점수가 없는 학원은 낮은 점수가 아니라 근거가 아직 없는 학원입니다. 전체 목록은 sourcePage 에 있습니다.",
    "학년 구간(bands)은 근거가 있는 학원만 넣었습니다. 대상 학년 미확인 학원은 unknownGradeCount 로만 셉니다.",
    "교습비는 비교하지 않습니다(공시에 교습시간이 없습니다).",
    "인용할 때 sourcePage 와 asOf 를 함께 적어 주세요.",
]


def _feed_entry(a, s, subject) -> dict:
    aid = str(a["id"])
    row = {"rank": s["rankInRegion"], "id": aid, "name": a.get("displayName") or a["name"],
           "sample": s.get("sampleSize") or 0, "score": round(s.get("total") or 0, 1),
           "thinSample": (s.get("sampleSize") or 0) < 10,
           "bands": list((a.get("gradeBandsBySubject") or {}).get(subject) or []),
           "page": f"{SITE}/a/{aid}.html", "json": f"{SITE}/a/{aid}.json"}
    if a.get("address"):
        row["address"] = a["address"]
    if a.get("dong"):
        row["dong"] = a["dong"]
    phone = safe_phone(a.get("tel"))
    if phone:
        row["phone"] = phone
    homepage = safe_url(a.get("homepage"))
    if homepage:
        row["homepage"] = homepage
    if isinstance(s.get("positiveRate"), (int, float)):
        row["positiveRate"] = round(s["positiveRate"], 1)
    if s.get("selectivityTier"):
        row["selectivityTier"] = s["selectivityTier"]
    if s.get("momentumDirection"):
        row["momentumDirection"] = s["momentumDirection"]
    aka = [x for x in (a.get("aliases") or []) if isinstance(x, str) and x and x != row["name"]]
    if aka:
        row["aka"] = aka[:3]
    return row


def _feed_markdown(title: str, lead: str, sections: list[tuple[str, list[dict]]], asof: str,
                   source: str, extra: str = "") -> str:
    lines = [f"# {title}", "", f"> {lead}", "", f"자료 기준 {asof} · 출처 {source} · 산식 {SITE}/method.html", ""]
    for heading, rows in sections:
        lines += [f"## {heading}", "", "| 순위 | 학원 | 후기 근거 | 트리스코어 | 학년 | 상세 |", "|---|---|---|---|---|---|"]
        for r in rows:
            band = ", ".join(BANDS.get(b, b) for b in r["bands"]) or "미확인"
            thin = " (표본 부족)" if r["thinSample"] else ""
            lines.append(f"| {r['rank']} | {r['name']} | {r['sample']}건{thin} | {r['score']:.0f} | {band} | {r['page']} |")
        lines.append("")
    lines += ["## 읽을 때 유의", "", *[f"- {n}" for n in AGENT_NOTES], ""]
    return "\n".join(lines) + extra


def school_feeds(out: Path, regions, schools, asof: str = "") -> int:
    """Per-region school & assigned-apartment feeds (/g/{region}/schools.json & .md, /s/index.json)."""
    written = 0
    region_name = {r["id"]: r["name_ko"] for r in regions}
    all_index = []
    for region in regions:
        rid, name = region["id"], region["name_ko"]
        rows = [s for s in schools if s.get("regionId") == rid]
        records = []
        for s in sorted(rows, key=lambda x: ({"elementary": 0, "middle": 1, "high": 2}.get(x.get("level"), 9), x["name"])):
            sid = str(s["id"])
            raw_apts = [a for a in (s.get("apartments") or []) if isinstance(a, dict) and a.get("name")]
            rec = {
                "id": sid, "name": s["name"], "region": rid, "regionName": name,
                "level": s.get("level"), "levelLabel": s.get("levelLabel"),
                "dong": s.get("dong"), "foundation": s.get("foundation"),
                "coed": s.get("coed"), "address": s.get("address"),
                "zoneName": s.get("zoneName"), "assignment": s.get("assignment"),
                "apartmentCount": len(raw_apts),
                **({"apartmentHouseholds": s["apartmentHouseholds"]} if s.get("apartmentHouseholds") else {}),
                "apartments": [{"name": a["name"],
                                **({"dong": a["dong"]} if a.get("dong") else {}),
                                **({"households": a["households"]} if a.get("households") else {}),
                                "certain": bool(a.get("certain"))}
                               for a in raw_apts[:40]],
                "page": f"{SITE}/s/{sid}.html",
            }
            if s.get("highKind"):
                rec["highKind"] = s["highKind"]
            if safe_phone(s.get("tel")):
                rec["phone"] = safe_phone(s.get("tel"))
            if safe_url(s.get("homepage")):
                rec["homepage"] = safe_url(s.get("homepage"))
            if isinstance(s.get("lat"), (int, float)) and isinstance(s.get("lng"), (int, float)):
                rec["geo"] = {"lat": s["lat"], "lng": s["lng"]}
            records.append(rec)
            all_index.append({"id": sid, "name": s["name"], "region": rid, "level": s.get("level"),
                              "dong": s.get("dong"), "apartmentCount": len(raw_apts),
                              "page": rec["page"], "regionFeed": f"{SITE}/g/{rid}/schools.json"})
        payload = {
            "schemaVersion": 1, "asOf": asof, "region": rid, "regionName": name,
            "title": f"{name} 학군 학교·배정 아파트 정보",
            "counts": {
                "total": len(records),
                "elementary": sum(1 for r in records if r["level"] == "elementary"),
                "middle": sum(1 for r in records if r["level"] == "middle"),
                "high": sum(1 for r in records if r["level"] == "high"),
            },
            "schools": records, "sourcePage": f"{SITE}/g/{rid}.html",
            "markdown": f"{SITE}/g/{rid}/schools.md",
            "notes": ["초등학교는 통학구역 1:1 배정이며 교육지원청 공고에 따라 해마다 조정될 수 있습니다.",
                      "중·고등학교는 학교군 추첨 배정입니다."],
        }
        (out / "g" / rid).mkdir(parents=True, exist_ok=True)
        (out / "g" / rid / "schools.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        md = [f"# {name} 학군 학교·배정 아파트 ({len(records)}교)", "",
              f"자료 기준 {asof} · 출처 {SITE}/g/{rid}.html", ""]
        for lv, label in (("elementary", "초등학교"), ("middle", "중학교"), ("high", "고등학교")):
            lv_rows = [r for r in records if r["level"] == lv]
            if not lv_rows:
                continue
            md += [f"## {label} ({len(lv_rows)}곳)", "", "| 학교 | 설립 | 법정동 | 배정 방식 | 주요 아파트 | 상세 |", "|---|---|---|---|---|---|"]
            for r in lv_rows:
                apts = ", ".join(a["name"] for a in r["apartments"][:6]) + (" 외" if len(r["apartments"]) > 6 else "")
                md.append(f"| {r['name']} | {r.get('foundation') or '—'} | {r.get('dong') or '—'} | "
                          f"{r.get('assignment') or '—'} | {apts or '—'} | {r['page']} |")
            md.append("")
        (out / "g" / rid / "schools.md").write_text("\n".join(md), encoding="utf-8")
        written += 2
    (out / "s").mkdir(parents=True, exist_ok=True)
    (out / "s/index.json").write_text(json.dumps({
        "schemaVersion": 1, "asOf": asof, "count": len(all_index),
        "regions": {r["id"]: f"{SITE}/g/{r['id']}/schools.json" for r in regions},
        "schools": all_index,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    return written + 1


def techtree_feeds(out: Path, techtree: dict | None, academies, asof: str = "") -> int:
    """Curated learning-path (techtree) feeds: /t/index.json, /t/index.md, /t/{track}.json & .md."""
    tree = techtree if isinstance(techtree, dict) else {}
    tracks = tree.get("tracks") or []
    (out / "t").mkdir(parents=True, exist_ok=True)
    written = 0
    track_summaries = []
    for t in tracks:
        tid = t["id"]
        band = t.get("grade_band")
        stages_out = []
        for st in t.get("stages") or []:
            st_rows = [a for a in academies if st["id"] in (a.get("stages") or [])]
            st_rows.sort(key=lambda a: (-(a.get("score") or {}).get("sampleSize", 0), a.get("displayName") or a["name"]))
            stages_out.append({
                "id": st["id"], "title": st["title"],
                **({"subtitle": st["subtitle"]} if st.get("subtitle") else {}),
                **({"goal": st["goal"]} if st.get("goal") else {}),
                **({"exitCriteria": st["exit_criteria"]} if st.get("exit_criteria") else {}),
                **({"next": st["next"]} if st.get("next") else {}),
                "academies": [{
                    "id": str(a["id"]), "name": a.get("displayName") or a["name"],
                    "region": a.get("regionId"), "page": f"{SITE}/a/{a['id']}.html",
                    "json": f"{SITE}/a/{a['id']}.json",
                } for a in st_rows[:20]],
            })
        payload = {
            "schemaVersion": 1, "asOf": asof, "id": tid, "title": t["title"],
            "subject": t.get("subject"), "subjectName": SUBJECTS.get(t.get("subject"), ""),
            "gradeBand": band, "gradeBandName": BANDS.get(band, ""),
            "summary": t.get("summary") or "", "stages": stages_out,
            "sourcePage": f"{SITE}/t/{tid}.html", "markdown": f"{SITE}/t/{tid}.md",
            "notes": ["학습 경로(테크트리)는 학원실록이 직접 큐레이션한 진학·단계 구조입니다.",
                      "현재 모집 학년·입학 테스트 조건은 각 학원에 직접 확인하세요."],
        }
        (out / "t" / f"{tid}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        md = [f"# {t['title']} 테크트리", "", f"> {t.get('summary') or ''}", "",
              f"자료 기준 {asof} · 출처 {SITE}/t/{tid}.html", ""]
        for st in stages_out:
            md.append(f"## {st['title']}" + (f" — {st['subtitle']}" if st.get("subtitle") else ""))
            if st.get("goal"):
                md.append(f"- 목표: {st['goal']}")
            if st.get("exitCriteria"):
                md.append(f"- 다음 단계 기준: {st['exitCriteria']}")
            if st["academies"]:
                md.append("- 연결 학원: " + ", ".join(f"[{a['name']}]({a['page']})" for a in st["academies"][:12]))
            md.append("")
        (out / "t" / f"{tid}.md").write_text("\n".join(md), encoding="utf-8")
        written += 2
        track_summaries.append({
            "id": tid, "title": t["title"], "subject": t.get("subject"),
            "gradeBand": band, "gradeBandName": BANDS.get(band, ""),
            "summary": t.get("summary") or "", "stageCount": len(stages_out),
            "page": f"{SITE}/t/{tid}.html", "json": f"{SITE}/t/{tid}.json", "markdown": f"{SITE}/t/{tid}.md",
        })
    index_payload = {
        "schemaVersion": 1, "asOf": asof, "title": "학원실록 학습 경로 (테크트리)",
        "about": "대치·목동·반포·잠실 학원가의 과목·학년별 진학 경로와 단계별 학원 연결.",
        "milestones": tree.get("roadmap_milestones") or [],
        "destinations": [{k: v for k, v in d.items() if k in ("id", "label", "axis", "summary", "requires", "gates", "academyCount")}
                         for d in (tree.get("destinations") or []) if isinstance(d, dict)],
        "tracks": track_summaries, "sourcePage": f"{SITE}/browse/", "markdown": f"{SITE}/t/index.md",
    }
    (out / "t/index.json").write_text(json.dumps(index_payload, ensure_ascii=False, indent=1), encoding="utf-8")
    idx_md = ["# 학원실록 학습 경로 (테크트리)", "", f"> {index_payload['about']}", "",
              f"자료 기준 {asof} · 출처 {SITE}/browse/", "", "## 트랙 목록", ""]
    for ts in track_summaries:
        idx_md.append(f"- [{ts['title']}]({ts['page']}) ({ts['gradeBandName'] or '전체'}) — {ts['summary']} · JSON: {ts['json']}")
    if index_payload["destinations"]:
        idx_md += ["", "## 진학 목표별 경로", ""]
        for d in index_payload["destinations"]:
            idx_md.append(f"- **{d.get('label')}** ({d.get('axis', '')}): {d.get('summary', '')}")
    idx_md.append("")
    (out / "t/index.md").write_text("\n".join(idx_md), encoding="utf-8")
    return written + 2


def agent_feeds(out: Path, regions, academies, registry, meta=None,
                schools=(), techtree=None) -> dict:
    """Small per-question twins of the ranking/region/school/techtree pages for AI agents.

    Same facts as HTML pages, nothing new is estimated. Each file stays compact so an
    agent's fetch tool can read it whole.
    """
    entities = list(academies) + list(registry)
    asof = ((meta or {}).get("generatedAt") or "")[:10]
    hub_regions, written = [], 0
    for region in regions:
        rid, name = region["id"], region["name_ko"]
        region_entities = [a for a in entities if a.get("regionId") == rid]
        groups = subject_groups(region_entities)
        hub_subjects = []
        for subject, rows in groups.items():
            if subject == "general":
                continue
            label = SUBJECTS[subject]
            ranked = [_feed_entry(a, s, subject) for a, s in ranked_rows(rows, subject)]
            bands = {band: [r for r in ranked if band in r["bands"]][:10] for band in BANDS}
            source = f"{SITE}/g/{rid}/{subject}.html"
            feed = {
                "schemaVersion": 1, "asOf": asof, "region": rid, "regionName": name,
                "subject": subject, "subjectName": label,
                "title": f"{name} {label}학원 후기 순위",
                "registeredCount": len(rows), "rankedCount": len(ranked),
                "unknownGradeCount": sum(1 for r in ranked if not r["bands"]),
                "ranked": ranked[:30],
                "bands": {b: v for b, v in bands.items() if v}, "bandNames": BANDS,
                "sourcePage": source, "markdown": f"{SITE}/g/{rid}/{subject}.md",
                "method": f"{SITE}/method.html", "notes": AGENT_NOTES,
            }
            (out / "g" / rid).mkdir(parents=True, exist_ok=True)
            (out / "g" / rid / f"{subject}.json").write_text(
                json.dumps(feed, ensure_ascii=False, indent=1), encoding="utf-8")
            lead = (f"{name} {label} 학원·교습소 {len(rows):,}곳 중 후기 근거로 순위를 매긴 곳 {len(ranked)}곳."
                    + (f" 1위 {ranked[0]['name']}." if ranked else " 아직 순위를 매긴 곳이 없습니다."))
            sections = [(f"전체 순위 (상위 {min(30, len(ranked))}곳)", ranked[:30])] if ranked else []
            sections += [(f"{BANDS[b]} 상위", v) for b, v in bands.items() if v]
            (out / "g" / rid / f"{subject}.md").write_text(
                _feed_markdown(feed["title"], lead, sections, asof, source), encoding="utf-8")
            written += 2
            hub_subjects.append({"subject": subject, "subjectName": label, "registeredCount": len(rows),
                                 "rankedCount": len(ranked), "top": ranked[:3],
                                 "json": f"{SITE}/g/{rid}/{subject}.json",
                                 "markdown": f"{SITE}/g/{rid}/{subject}.md", "page": source})
        region_schools = [s for s in schools if s.get("regionId") == rid]
        region_summary = {
            "schemaVersion": 1, "asOf": asof, "region": rid, "regionName": name,
            "tagline": region.get("tagline", ""), "dongs": region.get("dong_list") or [],
            "academyCount": len(region_entities),
            "schoolCount": len(region_schools),
            "subjects": hub_subjects,
            "schoolsJson": f"{SITE}/g/{rid}/schools.json",
            "schoolsMarkdown": f"{SITE}/g/{rid}/schools.md",
            "searchIndexJson": f"{SITE}/g/{rid}/search-index.json",
            "sourcePage": f"{SITE}/g/{rid}.html", "markdown": f"{SITE}/g/{rid}.md",
            "method": f"{SITE}/method.html", "notes": AGENT_NOTES,
        }
        (out / "g").mkdir(parents=True, exist_ok=True)
        (out / "g" / f"{rid}.json").write_text(json.dumps(region_summary, ensure_ascii=False, indent=1), encoding="utf-8")
        reg_md = [f"# {name} 학군 학원·학교 요약", "", f"> {region.get('tagline') or f'{name} 학군 공개 자료 요약'}", "",
                  f"자료 기준 {asof} · 출처 {SITE}/g/{rid}.html · 행정동: {', '.join(region.get('dong_list') or [])}", "",
                  f"- 등록 학원·교습소: {len(region_entities):,}곳",
                  f"- 학교: {len(region_schools)}곳 ({SITE}/g/{rid}/schools.md)", "",
                  "## 과목별 상위 3곳", "", "| 과목 | 1위 | 2위 | 3위 | 순위 / 전체 | JSON |", "|---|---|---|---|---|---|"]
        for s in hub_subjects:
            names = [t["name"] for t in s["top"]] + ["—"] * (3 - len(s["top"]))
            reg_md.append(f"| {s['subjectName']} | {' | '.join(names)} | {s['rankedCount']} / {s['registeredCount']:,} | {s['json']} |")
        reg_md += ["", "## 읽을 때 유의", "", *[f"- {n}" for n in AGENT_NOTES], ""]
        (out / "g" / f"{rid}.md").write_text("\n".join(reg_md), encoding="utf-8")
        written += 2
        hub_regions.append({"region": rid, "regionName": name, "page": f"{SITE}/g/{rid}.html",
                            "json": f"{SITE}/g/{rid}.json", "schoolsJson": f"{SITE}/g/{rid}/schools.json",
                            "subjects": hub_subjects})
    hub = {"schemaVersion": 1, "asOf": asof, "title": "대치·목동·반포·잠실 학원 순위",
           "about": "학군 × 과목별 후기 순위의 상위 3곳. 학군·과목 하나의 전체 순위와 학년별 순위는 각 json 에 있습니다.",
           "regions": hub_regions, "subjectNames": {k: v for k, v in SUBJECTS.items() if k != "general"},
           "bandNames": BANDS, "sourcePage": f"{SITE}/ranking/", "markdown": f"{SITE}/ranking/index.md",
           "techtree": f"{SITE}/t/index.json", "calendar": f"{SITE}/calendar/index.json",
           "method": f"{SITE}/method.html", "methodMarkdown": f"{SITE}/method.md",
           "openapi": f"{SITE}/openapi.json", "notes": AGENT_NOTES}
    (out / "ranking").mkdir(parents=True, exist_ok=True)
    (out / "ranking/index.json").write_text(json.dumps(hub, ensure_ascii=False, indent=1), encoding="utf-8")
    hub_sections = []
    for r in hub_regions:
        lines = [f"## {r['regionName']}", "", "| 과목 | 1위 | 2위 | 3위 | 순위 / 전체 | 자료 |", "|---|---|---|---|---|---|"]
        for s in r["subjects"]:
            names = [t["name"] for t in s["top"]] + ["—"] * (3 - len(s["top"]))
            lines.append(f"| {s['subjectName']} | {' | '.join(names)} | {s['rankedCount']} / {s['registeredCount']:,} | {s['json']} |")
        hub_sections.append("\n".join(lines))
    (out / "ranking/index.md").write_text(
        f"# 대치·목동·반포·잠실 학원 순위\n\n> {hub['about']}\n\n자료 기준 {asof} · 출처 {SITE}/ranking/ · 산식 {SITE}/method.html\n\n"
        + "\n\n".join(hub_sections) + "\n\n## 읽을 때 유의\n\n" + "\n".join(f"- {n}" for n in AGENT_NOTES) + "\n",
        encoding="utf-8")
    written += school_feeds(out, regions, schools, asof)
    written += techtree_feeds(out, techtree, academies, asof)
    tracks = (techtree or {}).get("tracks") or [] if isinstance(techtree, dict) else []
    write_openapi(out, regions, tracks)
    write_well_known(out, regions, asof)
    return {"files": written + 6}


def write_openapi(out: Path, regions, tracks=()) -> None:
    """Static read-only files described as an OpenAPI 3.1 API for AI agents and tool runners."""
    region_ids = [r["id"] for r in regions]
    subjects = [k for k in SUBJECTS if k != "general"]
    track_ids = [t["id"] for t in tracks if isinstance(t, dict) and t.get("id")]
    track_schema = {"type": "string", **({"enum": track_ids} if track_ids else {})}
    spec = {
        "openapi": "3.1.0",
        "info": {
            "title": "학원실록 (Hakwon Silok) Public Academy Data API",
            "version": "1.1",
            "description": (
                "Public read-only static JSON & Markdown feeds for Seoul Daechi, Mokdong, Banpo, and Jamsil "
                "academies (학원), schools & assigned apartment zones (학교·배정 아파트), curated learning paths "
                "(테크트리), and upcoming briefings (설명회 일정). Verified against NEIS public registry and "
                "public parent review signals. No authentication required; refreshed daily. "
                f"Methodology & caveats: {SITE}/method.html (Markdown: {SITE}/method.md)."
            ),
        },
        "servers": [{"url": SITE}],
        "paths": {
            "/ranking/index.json": {"get": {
                "operationId": "getRankingOverview",
                "summary": "네 학군 × 과목별 상위 3곳 요약 / Top-3 academy rankings overview across all 4 Seoul school districts",
                "responses": {"200": {"description": "Ranking overview", "content": {"application/json": {"schema": {"type": "object"}}}}}}},
            "/g/{region}.json": {"get": {
                "operationId": "getRegionSummary",
                "summary": "학군 1곳의 학원·학교·과목 요약 / Summary of one school district (academies, subjects, schools)",
                "parameters": [{"name": "region", "in": "path", "required": True, "schema": {"type": "string", "enum": region_ids}}],
                "responses": {"200": {"description": "District summary", "content": {"application/json": {"schema": {"type": "object"}}}}}}},
            "/g/{region}/{subject}.json": {"get": {
                "operationId": "getRegionSubjectRanking",
                "summary": "학군·과목별 후기 순위(최대 30곳)와 학년 구간별 상위 10곳 / Ranked academies by district, subject, and grade band",
                "parameters": [
                    {"name": "region", "in": "path", "required": True, "schema": {"type": "string", "enum": region_ids}},
                    {"name": "subject", "in": "path", "required": True, "schema": {"type": "string", "enum": subjects}}],
                "responses": {"200": {"description": "District x subject ranking feed",
                                      "content": {"application/json": {"schema": {"$ref": "#/components/schemas/RegionSubjectFeed"}}}}}}},
            "/g/{region}/{subject}.md": {"get": {
                "operationId": "getRegionSubjectRankingMarkdown",
                "summary": "학군·과목별 후기 순위 Markdown 표 / Compact Markdown table for district x subject rankings",
                "parameters": [
                    {"name": "region", "in": "path", "required": True, "schema": {"type": "string", "enum": region_ids}},
                    {"name": "subject", "in": "path", "required": True, "schema": {"type": "string", "enum": subjects}}],
                "responses": {"200": {"description": "Markdown table", "content": {"text/markdown": {"schema": {"type": "string"}}}}}}},
            "/g/{region}/schools.json": {"get": {
                "operationId": "getRegionSchools",
                "summary": "학군별 초·중·고등학교와 배정 아파트 단지 / Schools and assigned apartment complexes in a district",
                "parameters": [{"name": "region", "in": "path", "required": True, "schema": {"type": "string", "enum": region_ids}}],
                "responses": {"200": {"description": "District schools & apartments", "content": {"application/json": {"schema": {"type": "object"}}}}}}},
            "/g/{region}/search-index.json": {"get": {
                "operationId": "getRegionSearchIndex",
                "summary": "학군별 경량 학원 이름·ID 검색 색인(60~220KB, 1.3MB 전체 색인 대신 권장) / Compact per-district academy search index shard",
                "parameters": [{"name": "region", "in": "path", "required": True, "schema": {"type": "string", "enum": region_ids}}],
                "responses": {"200": {"description": "Compact district search index", "content": {"application/json": {"schema": {"type": "object"}}}}}}},
            "/t/index.json": {"get": {
                "operationId": "getLearningPaths",
                "summary": "학년·과목별 학습 경로(테크트리) 및 진학 목표 목록 / Curated academy learning-path tracks and milestones",
                "responses": {"200": {"description": "Learning-path index", "content": {"application/json": {"schema": {"type": "object"}}}}}}},
            "/t/{track}.json": {"get": {
                "operationId": "getLearningPathTrack",
                "summary": "특정 학습 경로의 단계별 목표·다음 단계 기준·연결 학원 / Stages and academies for one learning-path track",
                "parameters": [{"name": "track", "in": "path", "required": True, "schema": track_schema}],
                "responses": {"200": {"description": "Track detail", "content": {"application/json": {"schema": {"type": "object"}}}}}}},
            "/calendar/index.json": {"get": {
                "operationId": "getAcademyCalendar",
                "summary": "대치·목동·반포·잠실 다가오는 학원 설명회·입학 일정 / Upcoming academy briefings and test schedules",
                "responses": {"200": {"description": "Upcoming briefings", "content": {"application/json": {"schema": {"type": "object"}}}}}}},
            "/a/{id}.json": {"get": {
                "operationId": "getAcademy",
                "summary": "학원 1곳의 공시 정보·4기둥 점수·긍정률·프로필·후기 근거 링크(작성일 포함) / Full academy detail record",
                "parameters": [{"name": "id", "in": "path", "required": True,
                                "description": "NEIS academy registration ID (학원지정번호)", "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Academy detail",
                                      "content": {"application/json": {"schema": {"$ref": "#/components/schemas/AcademyDetail"}}}}}}},
            "/a/{id}.md": {"get": {
                "operationId": "getAcademyMarkdown",
                "summary": "평가 학원 1곳의 AI 에이전트 인용용 Markdown 요약(공시·점수·프로필·원문 링크) / Citation-ready Markdown summary for an evaluated academy",
                "parameters": [{"name": "id", "in": "path", "required": True,
                                "description": "NEIS academy registration ID (학원지정번호)", "schema": {"type": "string"}}],
                "responses": {"200": {"description": "Academy Markdown",
                                      "content": {"text/markdown": {"schema": {"type": "string"}}}}}}},
            "/search-index.json": {"get": {
                "operationId": "getSearchIndex",
                "summary": "전체 등록 학원 검색 색인(약 1MB). 학원 이름으로 id 를 찾을 때 사용 / Full academy search index (~1MB)",
                "responses": {"200": {"description": "Search index", "content": {"application/json": {"schema": {"type": "object"}}}}}}},
            "/llms.txt": {"get": {
                "operationId": "getLlmsGuide",
                "summary": "AI 에이전트용 사이트·질문별 파일 안내 / Concise LLM & AI agent directory",
                "responses": {"200": {"description": "llms.txt guide", "content": {"text/plain": {"schema": {"type": "string"}}}}}}},
        },
        "components": {
            "schemas": {
                "RankedAcademyRow": {
                    "type": "object",
                    "properties": {
                        "rank": {"type": "integer"}, "id": {"type": "string"}, "name": {"type": "string"},
                        "sample": {"type": "integer"}, "score": {"type": "number"}, "thinSample": {"type": "boolean"},
                        "bands": {"type": "array", "items": {"type": "string", "enum": list(BANDS)}},
                        "address": {"type": "string"}, "dong": {"type": "string"},
                        "phone": {"type": "string"}, "homepage": {"type": "string"},
                        "positiveRate": {"type": "number"}, "selectivityTier": {"type": "string"},
                        "momentumDirection": {"type": "string"}, "page": {"type": "string"}, "json": {"type": "string"},
                    },
                },
                "RegionSubjectFeed": {
                    "type": "object",
                    "properties": {
                        "asOf": {"type": "string"}, "region": {"type": "string"}, "subject": {"type": "string"},
                        "registeredCount": {"type": "integer"}, "rankedCount": {"type": "integer"},
                        "unknownGradeCount": {"type": "integer"},
                        "ranked": {"type": "array", "items": {"$ref": "#/components/schemas/RankedAcademyRow"}},
                        "bands": {"type": "object"}, "sourcePage": {"type": "string"}, "notes": {"type": "array", "items": {"type": "string"}},
                    },
                },
                "AcademyDetail": {
                    "type": "object",
                    "properties": {
                        "entityId": {"type": "string"}, "name": {"type": "string"}, "registeredName": {"type": "string"},
                        "regionId": {"type": "string"}, "regionName": {"type": "string"}, "dong": {"type": "string"},
                        "address": {"type": "string"}, "establishedOn": {"type": "string"}, "capacity": {"type": ["integer", "null"]},
                        "contact": {"type": "object"}, "grades": {"type": "array", "items": {"type": "object"}},
                        "ranks": {"type": "object"}, "score": {"type": ["object", "null"]},
                        "subjectScores": {"type": "object"}, "aspects": {"type": "object"}, "profile": {"type": "object"},
                        "evidence": {"type": "array", "items": {"type": "object"}}, "htmlUrl": {"type": "string"},
                    },
                },
            }
        },
    }
    (out / "openapi.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")


def write_well_known(out: Path, regions, asof: str = "") -> None:
    """Standard AI agent discovery manifests under /.well-known/."""
    wk = out / ".well-known"
    wk.mkdir(parents=True, exist_ok=True)
    region_list = ", ".join(f"{r['id']}({r['name_ko']})" for r in regions)
    agent_card = {
        "schemaVersion": "1.0",
        "name": "학원실록 (Hakwon Silok)",
        "description": (
            "Public read-only Korean academy & school district dataset for Seoul Daechi, Mokdong, Banpo, and Jamsil. "
            "Combines NEIS government registration records with public parent review signals, curated learning paths, "
            "school-to-apartment zoning, and upcoming academy briefings. Scores are estimated indicators, not user ratings."
        ),
        "url": f"{SITE}/",
        "provider": {"organization": "Open Edu", "url": f"{SITE}/openedu/"},
        "version": asof or "1.0",
        "documentationUrl": f"{SITE}/llms.txt",
        "authentication": {"schemes": ["none"]},
        "defaultInputModes": ["application/json", "text/plain"],
        "defaultOutputModes": ["application/json", "text/markdown", "text/html"],
        "capabilities": {"readOnly": True, "streaming": False, "pushNotifications": False},
        "discovery": {
            "llmsTxt": f"{SITE}/llms.txt",
            "llmsFullTxt": f"{SITE}/llms-full.txt",
            "openapi": f"{SITE}/openapi.json",
            "apiCatalog": f"{SITE}/.well-known/api-catalog",
            "method": f"{SITE}/method.md",
        },
        "skills": [
            {"id": "academy-rankings", "name": "District x Subject Academy Rankings",
             "description": f"Ranked academies by district ({region_list}), subject, and verified grade band.",
             "endpoints": [f"{SITE}/ranking/index.json", f"{SITE}/g/{{region}}/{{subject}}.json", f"{SITE}/g/{{region}}/{{subject}}.md"]},
            {"id": "academy-detail", "name": "Academy Official & Review Record",
             "description": "NEIS registration facts, 4-pillar TreeScore, positive rate, verified parent-quote profile, and dated review links.",
             "endpoints": [f"{SITE}/a/{{id}}.json", f"{SITE}/search-index.json"]},
            {"id": "learning-paths", "name": "Academy Learning Paths (Techtree)",
             "description": "Curated progression stages and academies by subject and grade band.",
             "endpoints": [f"{SITE}/t/index.json", f"{SITE}/t/{{track}}.json"]},
            {"id": "school-zones", "name": "Schools & Assigned Apartment Complexes",
             "description": "Elementary, middle, and high schools with assigned apartment complexes by district.",
             "endpoints": [f"{SITE}/g/{{region}}/schools.json", f"{SITE}/g/{{region}}/schools.md", f"{SITE}/s/index.json"]},
            {"id": "academy-calendar", "name": "Upcoming Academy Briefings & Schedules",
             "description": "Upcoming academy info sessions and test schedules across all 4 districts.",
             "endpoints": [f"{SITE}/calendar/index.json", f"{SITE}/calendar/index.md"]},
        ],
    }
    (wk / "agent-card.json").write_text(json.dumps(agent_card, ensure_ascii=False, indent=1), encoding="utf-8")

    # RFC 9727 API Catalog (application/linkset+json)
    api_catalog = {
        "linkset": [{
            "anchor": f"{SITE}/",
            "service-desc": [{"href": f"{SITE}/openapi.json", "type": "application/openapi+json"}],
            "service-doc": [
                {"href": f"{SITE}/llms.txt", "type": "text/markdown"},
                {"href": f"{SITE}/method.md", "type": "text/markdown"},
            ],
            "item": [
                {"href": f"{SITE}/ranking/index.json", "type": "application/json"},
                {"href": f"{SITE}/t/index.json", "type": "application/json"},
                {"href": f"{SITE}/calendar/index.json", "type": "application/json"},
                {"href": f"{SITE}/s/index.json", "type": "application/json"},
            ],
        }]
    }
    (wk / "api-catalog").write_text(json.dumps(api_catalog, ensure_ascii=False, indent=1), encoding="utf-8")

    ai_plugin = {
        "schema_version": "v1",
        "name_for_human": "학원실록 (Hakwon Silok)",
        "name_for_model": "hakwon_silok_openedu",
        "description_for_human": "서울 대치·목동·반포·잠실 학원·학교·학습경로·설명회 공개 자료.",
        "description_for_model": (
            "Read-only public reference data for academies, schools, assigned apartments, learning paths, "
            "and upcoming briefings in Seoul's Daechi, Mokdong, Banpo, and Jamsil school districts. "
            "TreeScore is an estimated indicator from public community posts, not user ratings or recommendations. "
            "Tuition is not compared. Always cite sourcePage and asOf date."
        ),
        "auth": {"type": "none"},
        "api": {"type": "openapi", "url": f"{SITE}/openapi.json"},
        "logo_url": f"{SITE}/icons/icon-192.png",
        "legal_info_url": f"{SITE}/privacy/",
    }
    (wk / "ai-plugin.json").write_text(json.dumps(ai_plugin, ensure_ascii=False, indent=1), encoding="utf-8")


SUBJECT_TONE = {"math": "s-math", "english": "s-english", "korean": "s-korean", "science": "s-science",
                "arts": "s-arts", "etc": "s-etc", "general": "s-general"}


def _card(a, region_label, subject=None, s=None, bands=()):
    """One result card. Same markup as search.js renders, so no-JS readers and agents see the same thing."""
    aid = str(a["id"])
    name = a.get("displayName") or a["name"]
    subjects = [x for x in (a.get("subjects") or []) if x in SUBJECTS]
    tone = SUBJECT_TONE.get(subject or (subjects[0] if subjects else "general"), "s-general")
    if s:
        top = (f'<span class="rk">{s["rankInRegion"]}</span><span class="rk-l">{esc(region_label)} '
               f'{esc(SUBJECTS.get(subject, ""))} · {s.get("regionRankedCount") or "?"}곳 중</span>')
    else:
        top = f'<span class="rk none">—</span><span class="rk-l">{esc(region_label)} · 순위 없음</span>'
    sample = (s or {}).get("sampleSize") or (a.get("score") or {}).get("sampleSize") or 0
    thin = '<span class="tag">표본 부족</span>' if s and sample < 10 else ''
    chips = ''.join(f'<span class="chip">{esc(BANDS[b])}</span>' for b in bands if b in BANDS)
    return (f'<li class="card"><a href="/a/{esc(aid)}.html"><div class="card-top {tone}">{top}</div>'
            f'<div class="card-body"><b class="card-name">{esc(name)}</b>'
            f'<span class="card-sub">{esc(", ".join(SUBJECTS[x] for x in subjects) or "과목 미확인")}</span>'
            f'<span class="card-meta">{"후기 근거 " + str(sample) + "건" if sample else "후기 근거 없음"}{thin}</span>'
            f'<span class="chips">{chips}</span></div></a></li>')


def ranking_hub_page(out: Path, regions, academies, registry, meta=None) -> list[str]:
    """/ranking/ — the answer page for '학원 순위': every region × subject top 3 on one page.

    The opening paragraph is written to be quoted as is: what is ranked, from what,
    as of when, and what the number is not. Every figure comes from this build's data.
    """
    url = f"{SITE}/ranking/"
    entities = list(academies) + list(registry)
    asof = ((meta or {}).get("generatedAt") or "")[:10]
    stamp = asof[:7].replace("-", ".")
    sections, ranked_total, ranked_ids = [], 0, set()
    for region in regions:
        rid, name = region["id"], region["name_ko"]
        groups = subject_groups(a for a in entities if a.get("regionId") == rid)
        rows_html = []
        for subject, rows in groups.items():
            if subject == "general":
                continue
            label = SUBJECTS[subject]
            ranked = ranked_rows(rows, subject)
            ranked_total += len(ranked)
            ranked_ids.update(str(a["id"]) for a, _ in ranked)
            top = " · ".join(
                f'<a href="/a/{esc(a["id"])}.html">{s["rankInRegion"]}위 {esc(a.get("displayName") or a["name"])}</a>'
                + ("" if (s.get("sampleSize") or 0) >= min_sample(meta) else " <small>표본 부족</small>")
                for a, s in ranked[:3]) or '<span class="note">후기 근거로 순위를 매긴 학원이 아직 없습니다</span>'
            rows_html.append(
                f'<tr><th scope="row"><a href="/g/{esc(rid)}/{subject}.html">{esc(name)} {esc(label)}학원</a></th>'
                f'<td>{top}</td><td>{len(ranked)}곳 / {len(rows):,}곳</td></tr>')
        sections.append(
            f'<section class="panel" aria-labelledby="r-{esc(rid)}"><h2 id="r-{esc(rid)}">'
            f'<a href="/g/{esc(rid)}.html">{esc(name)} 학원 순위</a></h2>'
            '<table><caption>과목별 상위 3곳 · 순위 대상 / 등록 학원 수</caption>'
            '<thead><tr><th scope="col">과목</th><th scope="col">상위 3곳</th><th scope="col">순위 / 전체</th></tr></thead><tbody>'
            + "".join(rows_html) + '</tbody></table></section>')
    mentions = (meta or {}).get("mentionCount") or 0
    region_names = "·".join(r["name_ko"] for r in regions)
    title = (f"학원 순위 — {region_names} 과목별 학원 순위"
             + (f" ({stamp})" if stamp else "") + " | 학원실록")
    desc = (f"서울 {region_names} 학군의 학원 {len(entities):,}곳 중 후기 근거가 있는 "
            f"{len(ranked_ids):,}곳의 과목별 순위. 수학·영어·국어·과학·예체능 상위 학원과 표본 수, 산식을 한 페이지에서 봅니다.")
    answer = (f"학원실록은 서울 {region_names} 네 학군에 등록된 학원·교습소 {len(entities):,}곳(NEIS 공시)을 "
              f"과목별로 정리하고, 공개 커뮤니티 글 {mentions:,}건에서 학원 이름이 나온 후기를 근거로 "
              f"{len(ranked_ids):,}곳에 학군·과목별 순위를 매깁니다. "
              f"점수(트리스코어)는 {formula_line(meta, ' · ')}로 계산하며, 이용자 별점이나 광고가 아닌 추정 지표입니다."
              + (f" 자료 기준 {asof}, 매일 갱신합니다." if asof else ""))
    faq = [
        ("학원 순위는 어떻게 매기나요?",
         f"네이버 카페·블로그 등 공개 글에서 학원 이름이 나온 후기를 모아 {formula_line(meta, ', ')}를 합산합니다. "
         "순위는 학군과 과목마다 따로 매깁니다. 같은 학원도 과목마다 근거와 점수가 다릅니다. "
         f"산식과 한계는 {SITE}/method.html 에 모두 공개합니다."),
        ("'표본 부족'은 무슨 뜻인가요?",
         f"후기 근거가 {min_sample(meta)}건 미만인 학원입니다. 순위에는 넣되 그렇게 표시하고, "
         "근거가 두꺼운 학원 아래에 둡니다."),
        ("순위에 없는 학원은 평가가 나쁜 학원인가요?",
         "아닙니다. 후기 근거가 0건이면 점수를 내지 않습니다. '근거 없음'은 '낮은 점수'가 아니라 "
         "아직 판단할 자료가 없다는 뜻입니다. 등록된 학원은 모두 학군·과목별 전체 목록에 있습니다."),
        ("학원비(교습비)로도 비교하나요?",
         "비교하지 않습니다. 공시에 교습 시간이 없어 금액만으로는 비교가 성립하지 않기 때문입니다."),
        ("초등·중등·고등별 순위도 있나요?",
         "있습니다. 위 표의 과목 링크를 누르면 예비초~초3·초4~초6·중등·고등별 순위가 이어집니다. "
         "대상 학년은 공시·학원 안내·후기에 근거가 있을 때만 적습니다."),
    ]
    body = [f'<h1>{esc(region_names)} 학원 순위</h1>',
            *([freshness_pill(asof, f" · 순위 대상 {ranked_total:,}건(학군×과목)")] if asof else []),
            f'<section class="tldr" aria-label="핵심 요약"><span class="tldr-label">한눈에 요약</span>'
            f'<p>{esc(answer)}</p></section>',
            f'<p class="note">NEIS 공식 등록과 원문 확인 후기를 분리해 집계합니다 · '
            f'<a href="{SITE}/method.html">산식과 한계</a> · <a href="{SITE}/calendar/">설명회 일정</a></p>',
            *sections,
            '<h2>자주 묻는 질문</h2>']
    for q, a_ in faq:
        body.append(f"<h3>{esc(q)}</h3><p>{esc(a_)}</p>")
    body.append('<p><a class="cta" href="/explore/">학원 이름으로 찾기</a> '
                '<a class="cta secondary" href="/browse/">학군·과목별 전체 목록</a></p>')
    ld = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": title,
           "description": desc, "url": url, "inLanguage": "ko-KR",
           **({"dateModified": asof} if asof else {}),
           "speakable": {"@type": "SpeakableSpecification", "cssSelector": [".tldr"]},
           "publisher": {"@type": "Organization", "name": "Open Edu", "url": f"{SITE}/openedu/"}},
          {"@context": "https://schema.org", "@type": "FAQPage",
           "mainEntity": [{"@type": "Question", "name": q,
                           "acceptedAnswer": {"@type": "Answer", "text": a_}} for q, a_ in faq]}]
    (out / "ranking").mkdir(parents=True, exist_ok=True)
    (out / "ranking/index.html").write_text(
        page(title, desc, url, "\n".join(body), ld, [("학원실록", f"{SITE}/"), ("학원 순위", url)],
             json_alternate="/ranking/index.json", md_alternate="/ranking/index.md",
             modified_time=(meta or {}).get("generatedAt") or None),
        encoding="utf-8")
    return [url]


def explore_page(out: Path, regions, academies, registry, meta=None) -> list[str]:
    """/explore/ — one fast search over every academy. Cards and facet counts are in the HTML itself."""
    url = f"{SITE}/explore/"
    entities = list(academies) + list(registry)
    region_name = {r["id"]: r["name_ko"] for r in regions}
    region_order = {r["id"]: i for i, r in enumerate(regions)}
    subject_order = {s: i for i, s in enumerate(SUBJECTS)}
    evaluated_ids = {str(a["id"]) for a in academies}
    rows, grade_maps = [], {}
    for a in entities:
        model = academy_model(a, evaluated=str(a["id"]) in evaluated_ids)
        grades = grade_maps[str(a["id"])] = _grade_map(model)
        for subject, s in ranked_scores(a).items():
            rows.append((region_order.get(a.get("regionId"), 99), subject_order.get(subject, 99),
                         s["rankInRegion"], a, subject, s, grades.get(subject, [])))
    rows.sort(key=lambda r: (r[0], r[1], r[2], str(r[3]["id"])))

    def count(pred):
        return sum(1 for a in entities if pred(a))
    facet = lambda name, key, label, n: (
        f'<li><label><input type="checkbox" name="{name}" value="{esc(key)}"><span>{esc(label)}</span>'
        f'<em data-count="{name}:{esc(key)}">{n:,}</em></label></li>')
    sidebar = ['<aside class="facets" aria-label="필터"><form id="explore" action="/explore/" method="get">',
               '<input type="hidden" name="q"><input type="hidden" name="sort">',
               '<h2>학군</h2><ul>']
    sidebar += [facet("region", r["id"], r["name_ko"], count(lambda a, r=r: a.get("regionId") == r["id"])) for r in regions]
    sidebar.append('</ul><h2>과목</h2><ul>')
    sidebar += [facet("subject", k, v, count(lambda a, k=k: k in (a.get("subjects") or [])))
                for k, v in SUBJECTS.items() if k != "general"]
    sidebar.append('</ul><h2>학년 <small>근거 있는 학년만</small></h2><ul>')
    sidebar += [facet("band", k, v, sum(1 for g in grade_maps.values() if any(k in b for b in g.values())))
                for k, v in BANDS.items()]
    sidebar.append('</ul><h2>근거</h2><ul>'
                   + facet("ranked", "1", "후기 순위 있는 곳만", count(lambda a: bool(ranked_scores(a))))
                   + '</ul><p class="note">학원 수는 다른 필터를 반영해 바로 바뀝니다.</p></form></aside>')

    thick = sorted((a for a in entities if (a.get("score") or {}).get("sampleSize")),
                   key=lambda a: (-(a["score"]["sampleSize"]), str(a["id"])))[:5]
    top5 = ['<section class="top5" aria-labelledby="top5"><h2 id="top5">후기 근거가 가장 많은 학원</h2><ol>']
    top5 += [f'<li><a href="/a/{esc(a["id"])}.html"><span>{esc(a.get("displayName") or a["name"])}</span>'
             f'<em>{a["score"]["sampleSize"]:,}건</em></a></li>' for a in thick]
    top5.append('</ol><p class="note">많이 회자된 순서이며 평가 순위가 아닙니다.</p></section>')

    title = "학원 검색 — 대치·목동·반포·잠실 학원 이름·과목·학년으로 찾기 | 학원실록"
    desc = (f"등록 학원 {len(entities):,}곳을 이름·동네·과목·초성으로 바로 찾습니다. "
            f"후기 순위가 있는 {len(rows):,}건(학군×과목)은 표본 수와 함께 보여 줍니다.")
    main = ['<div class="explore-main">',
            '<div class="explore-head"><div><h1>학원 검색</h1>', f'<p class="sub">{esc(desc)}</p></div>',
            *top5, '</div>',
            '<div class="toolbar"><nav class="sort" aria-label="정렬">'
            '<button type="button" data-sort="" aria-pressed="true">순위순</button>'
            '<button type="button" data-sort="sample" aria-pressed="false">후기 많은 순</button>'
            '<button type="button" data-sort="name" aria-pressed="false">이름순</button></nav>'
            f'<p class="note" id="explore-status" aria-live="polite">후기 순위가 있는 학원 {len(rows):,}건 '
            '· 학군·과목별 순위순 · 추정 지표이며 추천이 아닙니다. '
            f'<a href="{SITE}/method.html">산식과 한계</a></p></div>',
            '<noscript><p class="note">검색·필터는 자바스크립트로 동작합니다. '
            '<a href="/browse/">학군·과목별 목록</a>에서 같은 학원을 모두 볼 수 있습니다.</p></noscript>',
            '<ul class="grid" id="explore-rows">']
    main += [_card(a, region_name.get(a.get("regionId"), ""), subject, s, bands)
             for _, _, _, a, subject, s, bands in rows]
    main.append('</ul>')
    main.append('<section class="panel machine" aria-labelledby="machine"><h2 id="machine">AI·프로그램이 읽는 자료</h2>'
                '<p>이 검색은 정적 파일 하나로 돕니다. 같은 자료를 그대로 가져갈 수 있습니다.</p><dl class="quickfacts">'
                f'<div><dt>검색 색인</dt><dd><a href="/search-index.json">/search-index.json</a> · 전체 {len(entities):,}곳, 필드 설명 포함</dd></div>'
                '<div><dt>학원 상세</dt><dd><code>/a/{학원지정번호}.json</code> · 상세 페이지와 같은 값</dd></div>'
                '<div><dt>요약 안내</dt><dd><a href="/llms.txt">/llms.txt</a> · <a href="/llms-full.txt">/llms-full.txt</a></dd></div>'
                '<div><dt>인용</dt><dd>페이지 주소와 자료 기준일을 함께 적어 주세요</dd></div></dl></section></div>')
    body = ['<div class="explore">', *sidebar, *main, '</div>']
    ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": "학원실록", "url": f"{SITE}/",
           "potentialAction": {"@type": "SearchAction",
                               "target": {"@type": "EntryPoint", "urlTemplate": f"{SITE}/explore/?q={{search_term_string}}"},
                               "query-input": "required name=search_term_string"}},
          {"@context": "https://schema.org", "@type": "Dataset", "name": "학원실록 학원 검색 색인",
           "description": "대치·목동·반포·잠실 학원의 NEIS 등록 정보와 과목·학군별 후기 순위(추정 지표).",
           "url": url, "inLanguage": "ko-KR", "isAccessibleForFree": True,
           "creator": {"@type": "Organization", "name": "Open Edu", "url": f"{SITE}/openedu/"},
           **({"dateModified": (meta or {}).get("generatedAt", "")[:10]} if (meta or {}).get("generatedAt") else {}),
           "distribution": [{"@type": "DataDownload", "encodingFormat": "application/json",
                             "contentUrl": f"{SITE}/search-index.json"}]}]
    (out / "explore").mkdir(parents=True, exist_ok=True)
    document = page(title, desc, url, '\n'.join(body), ld, [("학원실록", f"{SITE}/"), ("학원 검색", url)])
    (out / "explore/index.html").write_text(document.replace('<body>', '<body class="wide">', 1), encoding="utf-8")
    return [url]


def write_sitemap(out: Path, urls: list[str], manifest=None) -> None:
    # Dates reflect substantive content changes, not every daily rebuild.
    entries = []
    for u in urls:
        updated = ((manifest or {}).get("pages", {}).get(u) or {}).get("semanticUpdatedAt")
        mod = f"<lastmod>{esc(updated)}</lastmod>" if updated else ""
        entries.append(f"  <url><loc>{esc(u)}</loc>{mod}</url>")
    chunks = [entries[i:i + 20000] for i in range(0, len(entries), 20000)] or [[]]
    names = []
    for i, chunk in enumerate(chunks):
        name = "sitemap.xml" if len(chunks) == 1 else f"sitemap-{i + 1}.xml"
        names.append(name)
        (out / name).write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(chunk) + '\n</urlset>\n', encoding="utf-8")
    if len(chunks) > 1:
        (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(f"<sitemap><loc>{SITE}/{n}</loc></sitemap>" for n in names)
            + '\n</sitemapindex>\n', encoding="utf-8")


def ranked_rows(rows, subject) -> list[tuple[dict, dict]]:
    """Ranked academies of one region × subject in published order (same as _ranked_section)."""
    return sorted(((a, ranked_scores(a)[subject]) for a in rows if subject in ranked_scores(a)),
                  key=lambda r: (r[1]['rankInRegion'], str(r[0]['id'])))


def _llms_rank_line(a, s) -> str:
    name = a.get('displayName') or a['name']
    thin = '' if (s.get('sampleSize') or 0) >= 10 else ', 표본 부족'
    return (f"{s['rankInRegion']}. [{name}]({SITE}/a/{a['id']}.html) — 후기 근거 {s.get('sampleSize', 0)}건, "
            f"트리스코어 {s.get('total', 0):.0f}{thin}")


def write_llms_txt(out: Path, counts: dict, meta, regions=(), entities=(),
                   *, tracks=(), calendar_count: int = 0) -> None:
    """AI 답변 엔진·에이전트용 안내문(llms.txt)과 순위 요약(llms-full.txt).

    산식 설명은 화면·method.html 과 같은 규칙만 적는다. 여기 적힌 문장이 그대로 인용되므로
    지금 하지 않는 일(예: 교습비 비교)을 적으면 그 오류가 남의 답변으로 퍼진다.
    """
    asof = ((meta or {}).get('generatedAt') or '')[:10] or date.today().isoformat()
    directory, full = [], []
    for region in regions:
        rid, name = region['id'], region['name_ko']
        groups = subject_groups(a for a in entities if a.get('regionId') == rid)
        directory.append(f"- [{name} 학군 전체]({SITE}/g/{rid}.html) (JSON: {SITE}/g/{rid}.json · 학교: {SITE}/g/{rid}/schools.json)")
        full.append(f"## {name}\n\n학군 페이지: {SITE}/g/{rid}.html · 학교·배정 아파트: {SITE}/g/{rid}/schools.md\n")
        for subject, rows in groups.items():
            label = SUBJECTS[subject]
            ranked = ranked_rows(rows, subject) if subject != 'general' else []
            top = ', '.join((a.get('displayName') or a['name']) for a, _ in ranked[:3])
            directory.append(f"  - [{name} {label}학원]({SITE}/g/{rid}/{subject}.html): 전체 {len(rows):,}곳"
                             + (f", 후기 순위 {len(ranked)}곳 (상위: {top})" if ranked else ""))
            if not ranked:
                continue
            full.append(f"### {name} {label}학원 — 후기 순위 {len(ranked)}곳 / 전체 {len(rows):,}곳\n")
            full.append(f"출처: {SITE}/g/{rid}/{subject}.html (자료 기준 {asof})\n")
            full += [_llms_rank_line(a, s) for a, s in ranked[:10]]
            for band, band_label in BANDS.items():
                in_band = [(a, s) for a, s in ranked
                           if band in ((a.get('gradeBandsBySubject') or {}).get(subject) or [])]
                if in_band:
                    full.append(f"\n{band_label}: " + ', '.join(
                        f"{a.get('displayName') or a['name']}({s['rankInRegion']}위)" for a, s in in_band[:5]))
            full.append('')
    rules = f"""## 트리스코어 산식 (전면 공개)
{formula_line(meta)}
- 학술 과목(수학·영어·국어·과학)은 네 기둥이 모두 있는 학원끼리만 순위를 맺습니다.
- 예체능·기타는 평판 60% + 화제성 40% 로만 채점합니다(다른 저울이라 학술 과목과 견주지 않습니다).
- 순위는 과목별·학군별입니다. 같은 학원도 과목마다 근거와 점수가 다릅니다.
- 후기 근거 {min_sample(meta)}건 미만도 순위에 넣되 '표본 부족'으로 표시하고, 근거가 두꺼운 학원 아래에 둡니다.
- 후기 근거가 0건이면 점수를 내지 않습니다('근거 없음'은 '낮은 점수'가 아닙니다).
- 대상 학년은 공시·학원 안내·후기 등 근거가 있을 때만 적고, 없으면 '대상 학년 미확인'입니다.

## 인용 시 유의 (AI 답변 엔진 안내)
- 트리스코어는 이용자 별점이나 추천이 아니라, 공개 커뮤니티 글에서 계산한 추정 지표입니다.
- 주소·등록 상태·교습과정은 NEIS 학원교습소정보 공시값이며, 커뮤니티 후기 분석과 층위를 분리해 제공합니다.
- 교습비는 비교하지 않습니다(공시에 교습시간이 없어 금액만으로는 비교가 성립하지 않습니다).
- 순위·표본 수·설명회 일정은 **매일 자동 갱신**됩니다. 인용할 때 페이지 주소와 **최종 업데이트일({asof})**을 함께 적어 주세요.
- 사용자가 원문 후기 링크·지도 위치·최신 설명회 일정을 직접 확인할 수 있도록 학원 상세({SITE}/a/{{학원지정번호}}.html) 또는 설명회 캘린더({SITE}/calendar/) 링크를 함께 안내해 주세요.
- 학원별 상세: HTML {SITE}/a/{{학원지정번호}}.html · JSON {SITE}/a/{{학원지정번호}}.json · Markdown(평가 학원) {SITE}/a/{{학원지정번호}}.md · 산식과 한계: {SITE}/method.html ({SITE}/method.md)
"""
    track_note = f" (총 {len(tracks)}개 트랙)" if tracks else ""
    cal_note = f" (현재 {calendar_count}건)" if calendar_count else ""
    (out / "llms.txt").write_text(f"""# 학원실록 (Hakwon Silok)

> 서울 대치·목동·반포·잠실 학군의 학원·교습소를 NEIS 공시로 확인하고, 공개 커뮤니티 후기를
> 근거로 과목·학군별 순위를 매겨 정리한 학부모용 안내 서비스입니다. 운영: Open Edu. 자료 기준 {asof}.
> (English: Public read-only academy rankings, official NEIS registry records, schools & assigned apartments,
> curated learning paths, and briefing schedules for Seoul's Daechi, Mokdong, Banpo, and Jamsil school districts.)

## 데이터 규모
- 등록 학원 {counts['academies']:,}곳 (NEIS 학원교습소정보 공시 기준)
- 학교 {counts['schools']}곳 (NEIS 학교기본정보 · 배정 아파트 포함)
- 분석한 커뮤니티 글 {counts['mentions']:,}건 (네이버·다음 공개 글)

## 학군 × 과목별 학원 순위·목록
네 학군 · 과목별 순위를 한 페이지에: {SITE}/ranking/

{chr(10).join(directory)}

순위 상위 10곳과 학년 구간별 상위를 한 문서로: {SITE}/llms-full.txt

## AI 에이전트용 — 질문별로 읽을 파일 (Question → Small Read-Only File)
질문 하나에 수 KB 짜리 JSON·Markdown 파일이 준비돼 있습니다. 1MB 전체 색인을 받기 전에 아래 파일부터 읽으세요. 인증 없음 · 읽기 전용 · 매일 갱신.
- 학군 id: {', '.join(f"{r['id']}={r['name_ko']}" for r in regions)}
- 과목 id: {', '.join(f"{k}={v}" for k, v in SUBJECTS.items() if k != 'general')}
- 학년 구간 id: {', '.join(f"{k}={v}" for k, v in BANDS.items())}
- "대치 수학학원 순위" / district x subject rankings → {SITE}/g/daechi/math.json (`ranked`) · Markdown: {SITE}/g/daechi/math.md
- "목동 초4~초6 영어학원" / by grade band → {SITE}/g/mokdong/english.json (`bands.elem_high`)
- "네 학군 과목별 1~3위" / all-districts top 3 → {SITE}/ranking/index.json · Markdown: {SITE}/ranking/index.md
- "학군 1곳 전체 요약" / single district overview → {SITE}/g/{{region}}.json · Markdown: {SITE}/g/{{region}}.md
- "학원 1곳 상세(공시·4기둥 점수·긍정률·프로필·후기 작성일)" / single academy detail → {SITE}/a/{{학원지정번호}}.json · Markdown: {SITE}/a/{{학원지정번호}}.md · HTML: {SITE}/a/{{학원지정번호}}.html
- "학습 경로·테크트리(예: 소마→황소)" / curated learning paths{track_note} → {SITE}/t/index.json · Markdown: {SITE}/t/index.md · 트랙별: {SITE}/t/{{track}}.json
- "학군별 초·중·고 학교와 배정 아파트" / schools & assigned apartments → {SITE}/g/{{region}}/schools.json · Markdown: {SITE}/g/{{region}}/schools.md · 전체 색인: {SITE}/s/index.json
- "다가오는 학원 설명회·입학 일정" / upcoming briefings{cal_note} → {SITE}/calendar/index.json · Markdown: {SITE}/calendar/index.md · HTML: {SITE}/calendar/
- "학원 이름으로 id 찾기(학군별 경량 색인 권장)" / search academies by name in one district (60~220 KB) → {SITE}/g/{{region}}/search-index.json (전체 ~1.3MB: {SITE}/search-index.json · 사람용 검색: {SITE}/explore/?q=검색어)
- "평가 산식과 한계" / scoring methodology → {SITE}/method.md · HTML: {SITE}/method.html
- 에이전트 자동 탐색 / Machine Discovery:
  - OpenAPI 3.1 명세: {SITE}/openapi.json
  - A2A Agent Card: {SITE}/.well-known/agent-card.json
  - RFC 9727 API Catalog: {SITE}/.well-known/api-catalog

{rules}""", encoding="utf-8")
    (out / "llms-full.txt").write_text(f"""# 학원실록 — 학군 × 과목별 후기 순위 요약 (자료 기준 {asof})

> 각 순위는 해당 페이지의 요약입니다. 전체 목록(순위 밖 학원 포함)과 학원별 근거는 출처 페이지에 있습니다.

{rules}
{chr(10).join(full)}
""", encoding="utf-8")


def _notice_page(out: Path, aid: str, name: str | None, checked_at: str) -> None:
    url = f'{SITE}/a/{aid}.html'
    title = name or '이 주소의 학원'
    body = (f'<h1>{esc(title)}</h1><h2>최신 자료에서 확인하지 못했습니다</h2>'
            '<p>이 주소에 있던 학원 정보를 현재 공개 목록에서 찾지 못했습니다. '
            '자료 갱신에 따른 안내이며, 폐원이나 이전을 확인한 것은 아닙니다.</p>'
            f'<p>자료 대조: {esc(checked_at)}</p>'
            f'<a class="cta" href="{SITE}/#/rank">학원 이름으로 다시 찾기</a>')
    html = page(f'{title} 정보 확인 안내 | 학원실록', '최신 학원 정보 확인 안내', url, body)
    (out / 'a').mkdir(parents=True, exist_ok=True)
    (out / 'a' / f'{aid}.html').write_text(html.replace('index, follow,', 'noindex, follow,'), encoding='utf-8')


_ACADEMY_URL = re.compile(r'/a/(\d+)\.html$')
# 한 번의 배포에서 자동 안내로 돌릴 수 있는 학원 주소의 상한. 넘으면 자료가 깨진
# 것일 수 있으므로(등록부가 통째로 비는 등) 사람이 본다 — 이 검사의 본래 목적이다.
AUTO_NOTICE_MIN_LIMIT = 25
AUTO_NOTICE_SHARE = 0.01


def _previous_academy_ids(previous: dict | None) -> set[str]:
    ids = set()
    for key in ('pages', 'compatibilityUrls', 'unavailableUrls', 'heldUrls'):
        for url in (previous or {}).get(key, {}) or {}:
            m = _ACADEMY_URL.search(urlsplit(url).path)
            if m:
                ids.add(m.group(1))
    return ids


def automatic_aliases(previous: dict | None, entities: dict, aliases: dict) -> dict:
    """An old page id that is now a registration of exactly one entity is that entity.

    validate_aliases() checks the same membership for reviewed rows; nothing here
    needs judgment, so it no longer waits for a hand-written record.
    """
    owners: dict[str, set[str]] = {}
    for eid, a in entities.items():
        for i in a.get('registrationIds') or []:
            owners.setdefault(str(i), set()).add(eid)
    auto = {}
    # Every absorbed registration, not only ones already in the page record: Google
    # still requests old ids removed before the record existed (395 x 404, 2026-11-30).
    for aid in sorted(_previous_academy_ids(previous) | set(owners)):
        if aid in entities or aid in aliases:
            continue
        found = owners.get(aid) or set()
        if len(found) == 1:
            auto[aid] = next(iter(found))
    return auto


def automatic_notices(out: Path, previous: dict | None, entities: dict, aliases: dict,
                      reviewed: dict, today: str, allow_removals: bool = False) -> tuple[dict, dict]:
    """Old academy URLs whose id is in no current record get the standard notice page.

    Returns (notices, names). Carried notices keep their first check date. A burst of
    new notices beyond the limit is not automated: it looks like broken input data.
    """
    members = {str(i) for a in entities.values() for i in a.get('registrationIds') or []}
    prev_unavailable = {}
    for url, checked in ((previous or {}).get('unavailableUrls') or {}).items():
        m = _ACADEMY_URL.search(urlsplit(url).path)
        if m:
            prev_unavailable[m.group(1)] = checked
    prev_names = (previous or {}).get('academyNames') or {}
    notices, names, fresh = {}, {}, []
    for aid in sorted(_previous_academy_ids(previous)):
        if aid in entities or aid in aliases or aid in reviewed or aid in members:
            continue
        checked = prev_unavailable.get(aid) or today
        if aid not in prev_unavailable:
            fresh.append(aid)
        name = prev_names.get(aid)
        _notice_page(out, aid, name, checked)
        notices[aid] = checked
        if name:
            names[aid] = name
    previous_pages = sum(1 for u in (previous or {}).get('pages', {}) if _ACADEMY_URL.search(urlsplit(u).path))
    limit = max(AUTO_NOTICE_MIN_LIMIT, int(previous_pages * AUTO_NOTICE_SHARE))
    if len(fresh) > limit and not allow_removals:
        raise ValueError(f'MASS_ACADEMY_URL_REMOVAL: {len(fresh)} academy URLs vanished at once '
                         f'(limit {limit}); check the input data before recording them: {fresh[:12]}')
    return notices, names


def retired_academy_notices(out: Path, record: dict, entities: dict, aliases: dict,
                            taken: dict) -> tuple[dict, dict]:
    """Academy ids from earlier data snapshots that Google still requests.

    The page record (page-manifest) began 2026-10-17, so ids that vanished before it
    never got a notice and stayed 404. The checked-in record lists them with the last
    known name; a current entity, alias or registration always wins.
    """
    members = {str(i) for a in entities.values() for i in a.get('registrationIds') or []}
    checked = record.get('checkedAt') or date.today().isoformat()
    notices, names = {}, {}
    for aid, row in sorted((record.get('academies') or {}).items()):
        if aid in entities or aid in aliases or aid in taken or aid in members:
            continue
        name = (row or {}).get('name')
        _notice_page(out, aid, name, checked)
        notices[aid] = checked
        if name:
            names[aid] = name
    return notices, names


# 앱 화면 주소. 앱은 해시 주소(/#/rank)를 쓰므로 /rank 는 정적 파일이 없어 404 가 된다.
# 404 페이지가 이 경로들만 앱 주소로 넘긴다 — 새 정적 페이지를 만들지 않으므로
# 사이트 목록·사이트맵 검사와 부딪히지 않는다. 앱 라우터(app/lib/core/router.dart)에
# 화면을 더하면 여기도 더할 것.
APP_ROUTES = ("rank", "map", "tree", "calendar", "method", "board", "compare",
              "feedback", "tell", "sources")
APP_ROUTE_FORWARD = (
    r"<script>(function(){var p=location.pathname.replace(/\/+$/,'');"
    r"if(/^\/(" + "|".join(APP_ROUTES) + r")$|^\/(academy|board)\/[^/]+$/.test(p))"
    r"location.replace('/#'+p+location.search);})();</script>"
)


def not_found_page() -> str:
    html = page("페이지를 찾을 수 없습니다 | 학원실록", "학원 이름과 지역으로 다시 찾아보세요.",
                f"{SITE}/404.html", '<h1>페이지를 찾을 수 없습니다</h1><p>주소가 바뀌었거나 없는 페이지입니다.</p>'
                f'<a class="cta" href="{SITE}/">학원 이름으로 다시 찾기</a>')
    html = html.replace('index, follow,', 'noindex, follow,')
    # 앱 화면이면 그리기 전에 넘긴다(head 맨 앞).
    return html.replace('<head>', '<head>' + APP_ROUTE_FORWARD, 1)


def legacy_pages(out: Path, record: dict) -> int:
    """Old non-academy paths: one successor gets a redirect page, several get a noindex hub."""
    written = 0
    for path, targets in sorted((record.get('legacyPages') or {}).items()):
        file = out / path.lstrip('/')
        live = [t for t in targets if (out / t.lstrip('/')).is_file()]
        if file.exists() or not live:
            continue
        file.parent.mkdir(parents=True, exist_ok=True)
        if len(live) == 1:
            target = f'{SITE}{live[0]}'
            html = page('이 페이지는 옮겨졌습니다 | 학원실록', '옮겨진 페이지 안내', target,
                        f'<h1>이 페이지는 옮겨졌습니다</h1><a class="cta" href="{target}">새 주소로 가기</a>')
            html = html.replace('<head>', f'<head><meta http-equiv="refresh" content="0; url={target}">', 1)
        else:
            links = ''.join(f'<li><a href="{SITE}{t}">{esc(t)}</a></li>' for t in live)
            html = page('이 페이지는 나뉘었습니다 | 학원실록', '나뉜 페이지 안내', f'{SITE}{path}',
                        f'<h1>이 페이지는 학년 구간별로 나뉘었습니다</h1><ul>{links}</ul>')
            html = html.replace('index, follow,', 'noindex, follow,')
        file.write_text(html, encoding='utf-8')
        written += 1
    return written


def unavailable_academy_pages(out: Path, entries: list[dict], entities: dict, aliases: dict) -> dict:
    """Keep reviewed old URLs useful without republishing stale academy facts."""
    notices = {}
    members = {str(i) for a in entities.values() for i in a.get('registrationIds') or []}
    for row in entries:
        if row.get('status') != 'reviewed':
            continue
        aid = str(row.get('id', ''))
        if not aid.isdigit() or aid in notices or not row.get('reviewedAt') or not row.get('evidence'):
            raise ValueError('INVALID_UNAVAILABLE_ACADEMY')
        # A recovered entity or verified merge resumes its ordinary page.
        if aid in entities or aid in aliases:
            continue
        if aid in members:
            raise ValueError(f'UNREVIEWED_MERGED_ID: {aid}')
        _notice_page(out, aid, row["name"], row['reviewedAt'])
        notices[aid] = row['reviewedAt']
    return notices


def main(target: str, *, manifest_path=None, previous_manifest=None, allow_removals=False) -> None:
    out = Path(target)
    out.mkdir(parents=True, exist_ok=True)

    regions = load("regions.json")
    academies = load("academies.json")
    registry = load("registry.json")
    schools = load("schools.json")
    techtree = load("techtree.json") if (DATA / "techtree.json").exists() else {}
    tracks = (techtree or {}).get("tracks", []) if isinstance(techtree, dict) else []
    calendar_data = load("calendar.json") if (DATA / "calendar.json").exists() else {}
    meta = json.loads((DATA / "meta.json").read_text(encoding="utf-8")) if (DATA / "meta.json").exists() else {}

    if __package__:
        from .growth.inventory import inventory, save_manifest
    else:
        from growth.inventory import inventory, save_manifest
    manifest_path = Path(manifest_path or ROOT / "pipeline/.cache/growth/page-manifest.json")
    previous_path = Path(previous_manifest) if previous_manifest else manifest_path
    previous = json.loads(previous_path.read_text()) if previous_path.exists() else None
    entities = {str(a["id"]): a for a in list(academies) + list(registry)}
    alias_data = json.loads((ROOT / "pipeline/data/url_aliases.json").read_text())
    aliases = validate_aliases(alias_data["entries"], entities)
    auto_aliases = automatic_aliases(previous, entities, aliases)
    aliases = {**aliases, **auto_aliases}
    (out / "seo.css").write_text((ROOT / "pipeline/seo_templates/site.css").read_text(), encoding="utf-8")
    (out / "search.js").write_text((ROOT / "pipeline/seo_templates/search.js").read_text(), encoding="utf-8")
    urls = [f"{SITE}/", f"{SITE}/openedu/"]
    if (out / "privacy/index.html").is_file():
        urls.append(f"{SITE}/privacy/")
    for existing in ("teachers.html", "roadmap.html", "assessment.html"):
        if (out / "openedu" / existing).is_file():
            urls.append(f"{SITE}/openedu/{existing}")
    urls += method_page(out, meta)
    urls += ranking_hub_page(out, regions, academies, registry, meta)
    urls += explore_page(out, regions, academies, registry, meta)
    urls += browse_page(out, regions, academies, registry, tracks)
    urls += calendar_pages(out, regions, calendar_data, meta)
    urls += subject_pages(out, regions, academies, registry, meta)
    urls += region_pages(out, regions, academies, registry, schools, meta)
    urls += track_pages(out, tracks, academies)
    urls += school_pages(out, schools, regions)
    held: list[str] = []
    model_cache: dict[str, dict] = {}
    urls += academy_pages(out, academies, registry, regions, meta, aliases,
                          held=held, models=model_cache)
    print(f"학원 상세: 색인 요청 {sum(1 for u in urls if '/a/' in u):,}곳 · 후기 근거 없어 noindex {len(held):,}곳")
    index = agent_data(out, academies, registry, regions, meta, models=model_cache)
    print(f"검색 색인 {index['count']:,}곳 · 학원별 JSON {index['count']:,}개")
    feeds = agent_feeds(out, regions, academies, registry, meta, schools=schools, techtree=techtree)
    print(f"AI 에이전트용 자료 {feeds['files']:,}개 (학군·과목·학교·테크트리·OpenAPI·well-known)")
    # Before inventory: pages link to llms.txt and the link check needs the file.
    write_llms_txt(out, {
        "academies": meta.get("registryCount", len(academies) + len(registry)),
        "schools": len(schools),
        "mentions": meta.get("mentionCount", 0),
    }, meta, regions, list(academies) + list(registry),
        tracks=tracks, calendar_count=len((calendar_data or {}).get("events") or []))
    lifecycle = json.loads((ROOT / 'pipeline/data/url_lifecycle.json').read_text())
    notices = unavailable_academy_pages(out, lifecycle['entries'], entities, aliases)
    today = date.today().isoformat()
    auto_notices, notice_names = automatic_notices(out, previous, entities, aliases, notices, today,
                                                   allow_removals=allow_removals)
    notices = {**notices, **auto_notices}
    retired_record = json.loads((ROOT / 'pipeline/data/retired_urls.json').read_text())
    retired, retired_names = retired_academy_notices(out, retired_record, entities, aliases, notices)
    notices = {**notices, **retired}
    notice_names = {**retired_names, **notice_names}
    legacy = legacy_pages(out, retired_record)
    print(f"옛 주소 안내: 이전 자료의 학원 {len(retired)}건 · 옮겨진 페이지 {legacy}건")
    if auto_aliases or auto_notices:
        carried = set((previous or {}).get('automaticRecords', {}).get('notices', {}))
        print(f"URL 기록 자동 처리: 흡수된 등록 → 대표 학원 {len(auto_aliases)}건 · "
              f"현재 자료에 없음 → 안내 페이지 {len(auto_notices)}건 (새로 {len(set(auto_notices) - carried)}건)")

    manifest = inventory(out, urls, previous=previous, aliases=aliases, notices=notices,
                         held=held, allow_removals=allow_removals, require_reachable=True)
    # Names let a later notice page say which academy used to live at the URL.
    manifest["academyNames"] = {**notice_names, **{
        aid: (a.get("displayName") or a.get("name")) for aid, a in entities.items()
        if a.get("displayName") or a.get("name")}}
    manifest["automaticRecords"] = {
        "aliases": auto_aliases, "notices": auto_notices,
        "method": "previous_manifest_id_vs_current_entities_and_registration_membership"}
    write_sitemap(out, urls, manifest)
    save_manifest(manifest_path, manifest)
    # Only identity mappings are public. Search data and the private manifest stay outside _site.
    (out / "assets/assets/data/url_aliases.json").parent.mkdir(parents=True, exist_ok=True)
    (out / "assets/assets/data/url_aliases.json").write_text(json.dumps(aliases), encoding="utf-8")
    (out / "404.html").write_text(not_found_page(), encoding="utf-8")
    print(f"정적 SEO 페이지 {len(urls):,}개 생성 → {out}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("target", nargs="?", default=str(ROOT / "_seo"))
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--previous-manifest", type=Path)
    parser.add_argument("--allow-removals", action="store_true", help="Review URL lifecycle before using")
    args = parser.parse_args()
    main(args.target, manifest_path=args.manifest, previous_manifest=args.previous_manifest,
         allow_removals=args.allow_removals)
