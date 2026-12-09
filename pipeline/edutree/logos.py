"""학원 로고 — 학원이 자기 홈페이지에 건 로고를 같은 판형으로 맞춘다.

화면의 학원 카드는 학원마다 제 얼굴을 가진다. 로고가 확인되면 로고를,
아니면 앱이 이름으로 만든 글자 표식(monogram)을 쓴다. 이 모듈은 앞의 것만 한다.

## 지키는 것 — official.py 와 같은 선

- **URL 을 추측하지 않는다.** 학원 자료의 `homepage`(주소 대조로 확인한 것)만 본다.
- **robots.txt 가 막으면 읽지 않는다.** 페이지와 로고 그림 둘 다 묻는다.
- **블로그·SNS 주소는 보지 않는다.** blog.naver.com·instagram 의 아이콘은
  그 플랫폼의 로고이지 학원의 로고가 아니다.
- **로고 말고는 남기지 않는다.** 페이지 본문은 읽고 버린다.

## 어디서 찾나 — 확신 높은 순 (2026-12-07 넓힘)

1. 학원 사이트가 스스로 '로고' 라고 이름 붙인 그림(img 의 src·class·id·alt 에
   logo/로고, og:image 주소에 logo).
2. 학원 사이트의 터치 아이콘(apple-touch-icon · 96px 이상 icon). 사이트
   주인이 '우리 얼굴' 로 걸어 둔 것이다. 이름에 logo 가 없는 공유 그림
   (og:image)은 쓰지 않는다 — 교실 사진·전단·사이트 화면이 들어왔다.

**플랫폼 프로필은 쓰지 않는다**(2026-12-07 확인). 홈페이지의 66% 가 네이버
블로그·인스타그램·카카오·유튜브인데, 블로그·인스타그램은 robots.txt 가
ClaudeBot 을 명시적으로 막고, 카카오 채널 페이지는 허용하지만 프로필 그림이 있는
k.kakaocdn.net 이 모든 봇을 막는다. 유튜브 그림 서버(yt3)는 robots.txt 를 주지
않는다(HTTP 400) — 가져오다 실패한 것은 거부로 친다. 스터디홀릭과 같은 기준이다.
도구를 바꿔 우회하지 않는다.

**빌더 기본 그림을 거른다.** 실측(2026-12-06)에서 WIX·React·카카오프렌즈 아이콘이
학원 로고 자리에 들어왔다. 같은 그림(픽셀 해시)이 서로 다른 도메인 둘 이상에서
나오면 그 그림은 학원의 얼굴이 아니라 도구의 얼굴이다 — 버린다. 유튜브가 이름
글자로 자동으로 만든 기본 프로필(주소에 /ytc/)도 버린다. 남은 것은 사람이 한 장씩
보고 REJECTED 에 사유와 함께 적는다.

## 같은 크기 · 같은 품질

로고는 사이트마다 크기·여백·바탕이 제각각이다. 바탕을 흰색으로 덮고 여백을
잘라 256px 흰 정사각형 안의 같은 상자(208×128)에 맞춘다. 너무 작거나(가로
80px 미만) 거의 한 색인 그림은 버린다 — 흐린 아이콘을 늘려 쓰느니 글자 표식이
낫다.

실행: python pipeline/edutree/logos.py  (Pillow·requests 필요, SVG 는 resvg-py 가 있을 때만)

야간 작업은 주 1회 --hold-new 로 돈다. 이미 들인 그림은 새로 고치고, 사이트가 사라졌거나
로고를 내렸으면 뺀다 —
확정 사유(_DEFINITIVE)가 있을 때만. **처음 찾은 그림은 게시하지 않는다** — 사람이 보고 들일 때까지
pipeline/.cache/logo_candidates 에 머문다(실측 2026-12-09: 새 그림 65장 중 10장이
사람 사진·인스타그램 로고·과정 표식이었다). 하룻밤 사이트가 죽거나 우리를 막아도
로고는 남는다.

지점 홈페이지에서 못 찾으면 pipeline/data/brand_sites.yaml 의 브랜드 공식 사이트
로고를 쓴다(brand 가 정확히 같을 때만). 껍데기 페이지의 meta refresh 는 한 번
따라간다. 로고 그림만은 robots.txt 의 4xx 를 RFC 9309 대로 허용으로 읽는다
(2026-12-09 사용자 결정 · 이미지 CDN 이 403 을 준다). 페이지는 그대로 엄격하다.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
import yaml
from PIL import Image, ImageChops, ImageStat

try:  # SVG 로고(요즘 학원 사이트의 절반쯤)를 그림으로 바꾼다. 없으면 SVG 만 건너뛴다.
    import resvg_py
except ImportError:                                      # pragma: no cover
    resvg_py = None

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
from edutree.official import UA, TIMEOUT, _allowed  # noqa: E402

ACADEMIES = ROOT / "app/assets/data/academies.json"
OUT_DIR = ROOT / "app/web/logos"
# 야간 수집이 다시 쓰는 assets/data 와 섞지 않는다. 이 파일은 이 스크립트만 쓴다.
MANIFEST = ROOT / "app/assets/brand/logos.json"
BRAND_SITES = ROOT / "pipeline/data/brand_sites.yaml"
# 흰 글자 로고(어두운 머리띠용)를 얹는 판. 흰 판에 얹으면 안 보인다.
DARK = (21, 23, 29)

SIZE = 256
BOX = (208, 128)
# 같은 그림이 이만큼 서로 다른 도메인에서 나오면 빌더·플랫폼 기본 그림이다.
SHARED_LIMIT = 2
MIN_W, MIN_H = 80, 24

# 학원의 사이트가 아니라 남의 플랫폼. 아이콘이 플랫폼 것이다.
PLATFORM_HOSTS = (
    "naver.com", "naver.me", "instagram.com", "youtube.com", "youtu.be",
    "kakao.com", "facebook.com", "litt.ly", "forms.gle", "google.com",
    "band.us", "modoo.at", "tistory.com", "linktr.ee", "notion.site",
    "x.com", "twitter.com", "threads.net", "daum.net",
)

# 사람이 보고 뺀 그림. 홈페이지 → 사유. 사유 없는 제외는 두지 않는다.
REJECTED = {
    "http://www.spassnonsul.com": "로딩 표시 그림(로고 아님)",
    "https://moonhyunsun.co.kr": "글자가 거의 안 보이는 옅은 그림",
    "https://www.djnsc.com/": "깃발 아이콘만 있음(이름 없음)",
    "https://grotonacademy.org/": "카카오프렌즈 그림(학원 로고 아님)",
    "https://jihoguitar.wixsite.com/jihoguitar": "WIX 로고(사이트 빌더)",
    "https://www.sntedu.co.kr/": "'S.' 아이콘 — 학원 이름(SNT)과 맞는지 확인 못 함",
    # 2026-12-09 사람이 그림을 보고 뺐다.
    "https://bornstar.co.kr/": "사람 사진(로고 아님)",
    "http://walnutenglish.co.kr": "인스타그램 로고(학원 로고 아님)",
    "http://www.campbellsec.com/": "사진 띠(로고 아님)",
    "https://pinnacletutoring.org": "'MiT' 표식 — 학원 이름(피나클)과 맞는지 확인 못 함",
    "https://www.gojls.com/branch?3900000": "fluenC — 정상(JLS)의 영어 과정 표식, 학원 로고 아님",
    "http://www.gojls.com/branch/?10000347": "fluenC — 정상(JLS)의 영어 과정 표식, 학원 로고 아님",
    "https://www.612.co.kr/": "가는 띠 그림(로고로 안 읽힘)",
    "https://www.soldrum.com/": "사물 사진(로고 아님)",
    "https://link.inpock.co.kr/medicalmath": "링크 페이지 서비스(인포크링크) 로고",
    "http://www.cncstudy.com": "단체 사진(로고 아님)",
}

_TAG = re.compile(r"<(img|link|meta)\b([^>]*)>", re.I)
_ATTR = re.compile(r"([a-zA-Z:_-]+)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)")


def _attrs(raw: str) -> dict:
    return {k.lower(): v.strip("\"'") for k, v in _ATTR.findall(raw)}


def _site(url: str) -> str:
    """등록 도메인(지점 하위 도메인을 한 사이트로) — daechi.kiparang.co.kr → kiparang.co.kr."""
    host = urlparse(url if "://" in url else "http://" + url).netloc.lower()
    host = host.split(":")[0].removeprefix("www.")
    parts = host.split(".")
    n = 3 if len(parts) >= 3 and parts[-2] in ("co", "or", "ac", "ne", "go", "re") else 2
    return ".".join(parts[-n:])


def _is_platform(url: str) -> bool:
    host = urlparse(url).netloc.lower()
    return any(host == h or host.endswith("." + h) for h in PLATFORM_HOSTS)


_LIGHT = re.compile(r"(white|light|_w\.|-w\.|_wh|reverse|negative)", re.I)


def candidates(html: str, base: str, names: tuple[str, ...] = ()) -> list[str]:
    """로고일 법한 그림 주소를 확신 높은 순으로.

    `names` 는 학원 이름(업종어를 뗀 알맹이 포함). alt 에 그 이름을 단 그림은
    사이트가 '이게 우리 이름' 이라고 적은 것이다.
    """
    scored: list[tuple[float, int, str]] = []
    for i, (tag, raw) in enumerate(_TAG.findall(html)):
        a = _attrs(raw)
        tag = tag.lower()
        if tag == "img":
            src = a.get("src") or a.get("data-src") or ""
            if not src or src.startswith("data:"):
                continue
            hay = " ".join(a.get(k, "") for k in ("src", "class", "id", "alt")).lower()
            alt = a.get("alt", "")
            if "logo" in hay or "로고" in hay:
                scored.append((0.5 if _LIGHT.search(src) else 0, i, src))
            elif any(n and len(n) >= 2 and n in alt for n in names):
                scored.append((0.7, i, src))
        # 파비콘·터치 아이콘은 쓰지 않는다. 실측(2026-12-06)에서 WIX·React·
        # 카카오프렌즈·빌더 기본 아이콘이 학원 로고 자리에 들어왔다 — 사이트를
        # 만든 도구의 얼굴이지 학원의 얼굴이 아니다.
        elif tag == "meta":
            prop = (a.get("property") or a.get("name") or "").lower()
            content = a.get("content", "")
            # 이름에 logo 가 없는 공유 그림은 쓰지 않는다. 실측(2026-12-07)에서
            # 교실 사진·전단·QR·원장 사진·사이트 화면이 로고 자리에 들어왔다.
            if prop == "og:image" and "logo" in content.lower():
                scored.append((1, i, content))
        elif tag == "link":
            rel = (a.get("rel") or "").lower()
            href = a.get("href") or ""
            if not href or href.startswith("data:"):
                continue
            if "apple-touch-icon" in rel:
                scored.append((2, i, href))
            elif "icon" in rel:
                sizes = re.findall(r"(\d+)x\d+", a.get("sizes", ""))
                if sizes and max(map(int, sizes)) >= 96:
                    scored.append((2, i, href))
    scored.sort()
    out: list[str] = []
    for _, _, src in scored:
        url = urljoin(base, src)
        if url not in out:
            out.append(url)
    return out[:8]


def rasterize(data: bytes, url: str = "") -> bytes | None:
    """SVG 면 PNG 로 그린다. 래스터면 그대로. 못 그리면 None."""
    head = data[:400].lstrip().lower()
    is_svg = url.lower().split("?")[0].endswith(".svg") or head.startswith(b"<svg") or (
        head.startswith(b"<?xml") and b"<svg" in data[:2000].lower())
    if not is_svg:
        return data
    if resvg_py is None:
        return None
    try:
        return bytes(resvg_py.svg_to_bytes(svg_string=data.decode("utf-8", "ignore"), width=800))
    except Exception:                                    # noqa: BLE001
        return None


def brand_color(img: Image.Image) -> str | None:
    """그림의 대표 색 — 흰·검·회색을 뺀 가장 많은 색. 없으면 None."""
    small = img.convert("RGB").resize((64, 64))
    counts: dict[tuple, int] = {}
    for r, g, b in small.getdata():
        hi, lo = max(r, g, b), min(r, g, b)
        if hi - lo < 40 or hi < 50 or lo > 225:
            continue
        key = (r // 24, g // 24, b // 24)
        counts[key] = counts.get(key, 0) + 1
    if not counts or max(counts.values()) < 40:
        return None
    r, g, b = (v * 24 + 12 for v in max(counts, key=counts.get))
    return f"#{r:02X}{g:02X}{b:02X}"


def normalize_square(data: bytes) -> Image.Image | None:
    """정사각형 프로필·아이콘 — 판 전체를 채운다(가운데를 정사각형으로)."""
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception:                                    # noqa: BLE001
        return None
    if getattr(img, "n_frames", 1) > 1:
        img.seek(0)
    if min(img.size) < 96:
        return None
    rgba = img.convert("RGBA")
    flat = Image.new("RGB", rgba.size, "white")
    flat.paste(rgba, mask=rgba.split()[3])
    if max(ImageStat.Stat(flat.convert("L")).stddev) < 10:
        return None
    s = min(flat.size)
    left, top = (flat.width - s) // 2, (flat.height - s) // 2
    return flat.crop((left, top, left + s, top + s)).resize((SIZE, SIZE), Image.LANCZOS)


def normalize(data: bytes) -> Image.Image | None:
    """흰 바탕 정사각형 위 같은 상자에 맞춘 로고. 못 쓰면 None."""
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception:                                    # noqa: BLE001
        return None
    if getattr(img, "n_frames", 1) > 1:
        img.seek(0)
    if img.width < MIN_W and img.height < MIN_W or min(img.size) < MIN_H:
        return None
    rgba = img.convert("RGBA")
    # 투명 바탕의 흰 로고(어두운 머리띠용)는 흰 판에서 사라진다 — 어두운 판에 얹는다.
    alpha = rgba.split()[3]
    opaque = alpha.point(lambda p: 255 if p > 128 else 0)
    bg = "white"
    if opaque.getbbox() and ImageStat.Stat(alpha).mean[0] < 250:
        lum = ImageStat.Stat(rgba.convert("L"), mask=opaque).mean[0]
        if lum > 215:
            bg = DARK
    flat = Image.new("RGB", rgba.size, bg)
    flat.paste(rgba, mask=alpha)
    # 여백(바탕색에 가까운 테두리)을 잘라 낸다.
    diff = ImageChops.difference(flat, Image.new("RGB", flat.size, bg))
    bbox = diff.convert("L").point(lambda p: 255 if p > 18 else 0).getbbox()
    if not bbox:
        return None
    flat = flat.crop(bbox)
    if flat.width < 40 or flat.height < 16:
        return None
    # 거의 한 색이면 로고가 아니다(빈 바탕·사진 조각).
    if max(ImageStat.Stat(flat.convert("L")).stddev) < 10:
        return None
    scale = min(BOX[0] / flat.width, BOX[1] / flat.height)
    # 작은 그림을 크게 늘리면 흐려진다. 두 배 넘게 키워야 하면 버린다.
    if scale > 2.0:
        return None
    w, h = max(1, round(flat.width * scale)), max(1, round(flat.height * scale))
    flat = flat.resize((w, h), Image.LANCZOS)
    canvas = Image.new("RGB", (SIZE, SIZE), bg)
    canvas.paste(flat, ((SIZE - w) // 2, (SIZE - h) // 2))
    return canvas


def _image_allowed(src: str, s: requests.Session) -> bool:
    """로고 그림 주소를 읽어도 되나.

    이미지 CDN(image.gojls.com·static.wixstatic.com)은 robots.txt 요청에 403 을
    돌려준다. RFC 9309 는 robots.txt 의 4xx 를 '규칙 없음'(허용)으로 읽는다.
    그 그림을 품은 페이지는 이미 robots 를 통과했으므로 **로고 그림에만** 이
    해석을 쓴다(2026-12-09 사용자 결정). 페이지·본문 읽기는 여전히 실패를
    거부로 본다. Disallow, 5xx, 연결 실패는 그대로 막는다.
    """
    ok, why = _allowed(src, s)
    if ok:
        return True
    return bool(re.fullmatch(r"robots\.txt HTTP 4\d\d", why))


_REFRESH = re.compile(r'<meta[^>]+http-equiv=["\']?refresh["\']?[^>]*url=([^"\'>\s]+)', re.I)


def fetch_logo(homepage: str, names: tuple[str, ...] = ()) -> tuple[Image.Image | None, str]:
    url = homepage if "://" in homepage else "http://" + homepage
    if homepage in REJECTED:
        return None, "사람이 뺌 — " + REJECTED[homepage]
    if _is_platform(url):
        return None, "플랫폼 주소"
    s = requests.Session()
    ok, why = _allowed(url, s)
    if not ok:
        return None, why
    try:
        r = s.get(url, timeout=TIMEOUT, headers={"User-Agent": UA})
    except Exception as exc:                             # noqa: BLE001
        return None, f"페이지 실패 — {type(exc).__name__}"
    if r.status_code >= 400 or "html" not in r.headers.get("content-type", "html"):
        return None, f"페이지 HTTP {r.status_code}"
    if not r.encoding or r.encoding.lower() == "iso-8859-1":
        r.encoding = r.apparent_encoding
    html = r.text
    # 껍데기 페이지가 meta refresh 로 새 주소를 가리키면 한 번만 따라간다(robots 다시 확인).
    m = _REFRESH.search(html) if len(html) < 2000 else None
    if m:
        nxt = urljoin(r.url, m.group(1))
        ok, why = _allowed(nxt, s)
        if not ok:
            return None, why
        try:
            r = s.get(nxt, timeout=TIMEOUT, headers={"User-Agent": UA})
        except Exception as exc:                         # noqa: BLE001
            return None, f"페이지 실패 — {type(exc).__name__}"
        if not r.encoding or r.encoding.lower() == "iso-8859-1":
            r.encoding = r.apparent_encoding
        html = r.text
    for src in candidates(html, r.url, names):
        if not _image_allowed(src, s):
            continue
        try:
            img = s.get(src, timeout=TIMEOUT, headers={"User-Agent": UA})
        except Exception:                                # noqa: BLE001
            continue
        if img.status_code >= 400:
            continue
        raw = rasterize(img.content, src)
        if raw is None:
            continue
        logo = normalize(raw)
        if logo is not None:
            return logo, "로고"
        # 아이콘·공유 그림은 정사각형 판으로도 본다(로고 상자에 안 맞는 그림).
        pic = normalize_square(raw)
        if pic is not None:
            return pic, "사이트 아이콘·공유 그림"
    return None, "쓸 만한 로고 없음"


_TRADE = re.compile(r"\s*(\(.*\))?\s*(어학원|학원|교습소|아카데미)?$")


def _names(a: dict) -> tuple[str, ...]:
    out = []
    for n in (a.get("displayName"), a.get("name"), a.get("brand")):
        if n:
            out += [n, _TRADE.sub("", n)]
    return tuple(dict.fromkeys(x for x in out if len(x) >= 2))


# 로고를 **뺄 수 있는** 확정 사유. 이 밖의 실패(연결 실패·5xx·403 차단·'쓸 만한
# 로고 없음')로는 지난번 로고를 빼지 않는다.
#
# 2026-12-09 첫 야간 실행이 이걸 가르쳤다: 깃허브 서버에서는 국내 학원 사이트
# 몇 곳이 robots.txt 에 403 을 주고(로컬 3곳 → 야간 7곳), 시간 초과도 늘었다.
# '우리가 막혔다' 를 '로고가 없어졌다' 로 읽어 하룻밤에 17곳의 로고가 사라졌다.
_DEFINITIVE = ("사람이 뺌", "robots.txt 가 거부", "Content-Signal", "플랫폼 주소",
               "주소 형식이 아님", "페이지 HTTP 404", "페이지 HTTP 410",
               "여러 사이트가 같은 그림")
CANDIDATES = ROOT / "pipeline/.cache/logo_candidates"


def main(argv: list[str] | None = None) -> None:
    import argparse
    ap = argparse.ArgumentParser(description="학원 로고 찾기")
    ap.add_argument(
        "--hold-new", action="store_true",
        help="처음 찾은 그림은 게시하지 않고 pipeline/.cache/logo_candidates 에 모은다"
             "(야간 작업용 — 사람이 보고 로컬 실행으로 들인다)")
    args = ap.parse_args(argv)

    data = json.loads(ACADEMIES.read_text(encoding="utf-8"))
    academies = data if isinstance(data, list) else data.get("academies", [])
    by_home: dict[str, list[str]] = {}
    names: dict[str, tuple[str, ...]] = {}
    for a in academies:
        if a.get("homepage"):
            home = a["homepage"].strip()
            by_home.setdefault(home, []).append(a["id"])
            names[home] = tuple(dict.fromkeys(names.get(home, ()) + _names(a)))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    try:
        prev = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        prev = {}
    prev_logos: dict[str, str] = prev.get("logos", {}) if prev.get("v") == 2 else {}
    approved = {f.name for f in OUT_DIR.glob("*.webp")}
    manifest: dict[str, str] = {}
    reasons: dict[str, int] = {}
    why_of: dict[str, str] = {}                          # 학원 → 이번에 못 찾은 사유
    colors: dict[str, str] = {}
    kinds: dict[str, str] = {}
    held: list[dict] = []

    def put(name: str, logo: Image.Image, why: str, ids: list[str], source: str) -> None:
        if args.hold_new and name not in approved:
            CANDIDATES.mkdir(parents=True, exist_ok=True)
            logo.save(CANDIDATES / name, "WEBP", quality=88, method=6)
            held.append({"file": name, "source": source, "kind": why, "academies": ids})
            return
        logo.save(OUT_DIR / name, "WEBP", quality=88, method=6)
        kinds[name] = "logo" if why == "로고" else "picture"
        c = brand_color(logo)
        if c:
            colors[name] = c
        for aid in ids:
            manifest[aid] = name

    def work(home: str):
        return home, *fetch_logo(home, names.get(home, ()))

    found: dict[str, tuple[Image.Image, str]] = {}
    with ThreadPoolExecutor(max_workers=8) as pool:
        for home, logo, why in pool.map(work, by_home):
            reasons[why] = reasons.get(why, 0) + len(by_home[home])
            if logo is not None:
                found[home] = (logo, why)
            else:
                for aid in by_home[home]:
                    why_of[aid] = why
    # 서로 다른 홈페이지에서 같은 그림이 나오면 빌더·플랫폼 기본 그림이다.
    by_pixels: dict[str, list[str]] = {}
    for home, (logo, _) in found.items():
        digest = hashlib.sha1(logo.resize((32, 32)).tobytes()).hexdigest()
        by_pixels.setdefault(digest, []).append(home)
    # 같은 브랜드의 지점 사이트(daechi.·songpa.kiparang.co.kr)는 같은 로고를 쓴다.
    # 도메인이 서로 다른 곳끼리 같은 그림일 때만 기본 그림으로 본다.
    shared = {h for homes in by_pixels.values()
              if len({_site(x) for x in homes}) >= SHARED_LIMIT
              for h in homes}
    for home, (logo, why) in found.items():
        if home in shared:
            reasons["여러 사이트가 같은 그림(기본 그림)"] = (
                reasons.get("여러 사이트가 같은 그림(기본 그림)", 0) + len(by_home[home]))
            for aid in by_home[home]:
                why_of[aid] = "여러 사이트가 같은 그림(기본 그림)"
            continue
        # 같은 홈페이지(본사 사이트 등)는 그림 하나를 나눠 쓴다.
        name = hashlib.sha1(home.encode()).hexdigest()[:12] + ".webp"
        put(name, logo, why, by_home[home], home)
    # 지점 홈페이지에서 로고를 못 찾은 학원은 **브랜드 공식 사이트**의 로고를
    # 쓴다. 학원 자료의 brand 가 목록과 정확히 같을 때만(brand_sites.yaml 설명).
    sites = (yaml.safe_load(BRAND_SITES.read_text(encoding="utf-8")) or {}).get("brands", {}) \
        if BRAND_SITES.exists() else {}
    by_brand: dict[str, list[str]] = {}
    for a in academies:
        b = a.get("brand")
        if b in sites and a["id"] not in manifest:
            by_brand.setdefault(b, []).append(a["id"])
    with ThreadPoolExecutor(max_workers=8) as pool:
        got = list(pool.map(lambda b: (b, *fetch_logo(sites[b], (b, _TRADE.sub("", b)))), by_brand))
    for b, logo, why in got:
        key = f"브랜드 공식 사이트 — {why}"
        reasons[key] = reasons.get(key, 0) + len(by_brand[b])
        if logo is None:
            # 이 학원들의 로고는 브랜드 사이트에서 왔다. 지점 홈페이지가 플랫폼
            # 주소(확정 사유)여도 브랜드 사이트가 하룻밤 실패한 것이면 남긴다.
            for aid in by_brand[b]:
                why_of[aid] = why
            continue
        name = hashlib.sha1(sites[b].encode()).hexdigest()[:12] + ".webp"
        put(name, logo, why, by_brand[b], sites[b])
    # 일시적 실패로 못 찾은 학원은 지난번 그림을 그대로 둔다.
    kept = 0
    for aid, name in prev_logos.items():
        if aid in manifest or why_of.get(aid, "").startswith(_DEFINITIVE):
            continue
        if not (OUT_DIR / name).exists():
            continue
        manifest[aid] = name
        if name in prev.get("kinds", {}):
            kinds[name] = prev["kinds"][name]
        if name in prev.get("colors", {}):
            colors[name] = prev["colors"][name]
        kept += 1
    keep = set(manifest.values())
    for f in OUT_DIR.glob("*.webp"):
        if f.name not in keep:
            f.unlink()
    # v2: 학원 → 그림, 그림 → 종류(logo: 흰 판 위 로고 / picture: 판을 채우는
    # 프로필·아이콘)와 대표 색. 앱은 v1(학원 → 그림)도 읽는다.
    MANIFEST.write_text(
        json.dumps({
            "v": 2,
            "logos": dict(sorted(manifest.items())),
            "kinds": dict(sorted(kinds.items())),
            "colors": dict(sorted(colors.items())),
        }, ensure_ascii=False, indent=0),
        encoding="utf-8",
    )
    print(f"로고: 학원 {len(manifest)}곳 · 그림 {len(keep)}장 / 홈페이지 {len(by_home)}곳"
          f" · 확정 사유 없이 못 찾아 유지 {kept}곳")
    for why, n in sorted(reasons.items(), key=lambda x: -x[1]):
        print(f"  {why}: {n}")
    if args.hold_new:
        CANDIDATES.mkdir(parents=True, exist_ok=True)
        (CANDIDATES / "candidates.json").write_text(
            json.dumps(held, ensure_ascii=False, indent=1), encoding="utf-8")
        if held:
            # 경고는 무엇을 해야 하는지까지 말한다(CLAUDE.md '같은 신고가 또 들어오면' 3).
            print(f"! 새 로고 후보 {len(held)}장 — 게시하지 않았다. 아티팩트 logo-candidates 의"
                  " 그림을 보고, 로고가 아니면 REJECTED 에 사유와 함께 적은 뒤 로컬에서"
                  " python pipeline/edutree/logos.py 로 들인다.")


if __name__ == "__main__":
    main()
