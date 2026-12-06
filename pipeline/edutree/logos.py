"""학원 로고 — 학원이 자기 홈페이지에 건 로고를 같은 판형으로 맞춘다.

화면의 학원 카드는 학원마다 제 얼굴을 가진다. 로고가 확인되면 로고를,
아니면 앱이 이름으로 만든 글자 표식(monogram)을 쓴다. 이 모듈은 앞의 것만 한다.

## 지키는 것 — official.py 와 같은 선

- **URL 을 추측하지 않는다.** 학원 자료의 `homepage`(주소 대조로 확인한 것)만 본다.
- **robots.txt 가 막으면 읽지 않는다.** 페이지와 로고 그림 둘 다 묻는다.
- **블로그·SNS 주소는 보지 않는다.** blog.naver.com·instagram 의 아이콘은
  그 플랫폼의 로고이지 학원의 로고가 아니다.
- **로고 말고는 남기지 않는다.** 페이지 본문은 읽고 버린다.

파비콘은 보지 않는다. 사이트가 스스로 '로고' 라고 이름 붙인 그림(img 의
src·class·id·alt 에 logo/로고, og:image 주소에 logo)만 쓴다.

## 같은 크기 · 같은 품질

로고는 사이트마다 크기·여백·바탕이 제각각이다. 바탕을 흰색으로 덮고 여백을
잘라 256px 흰 정사각형 안의 같은 상자(208×128)에 맞춘다. 너무 작거나(가로
80px 미만) 거의 한 색인 그림은 버린다 — 흐린 아이콘을 늘려 쓰느니 글자 표식이
낫다.

실행: python pipeline/edutree/logos.py  (Pillow·requests 필요, 야간 작업 밖)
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
from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))
from edutree.official import UA, TIMEOUT, _allowed  # noqa: E402

ACADEMIES = ROOT / "app/assets/data/academies.json"
OUT_DIR = ROOT / "app/web/logos"
# 야간 수집이 다시 쓰는 assets/data 와 섞지 않는다. 이 파일은 이 스크립트만 쓴다.
MANIFEST = ROOT / "app/assets/brand/logos.json"

SIZE = 256
BOX = (208, 128)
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
}

_TAG = re.compile(r"<(img|link|meta)\b([^>]*)>", re.I)
_ATTR = re.compile(r"([a-zA-Z:_-]+)\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)")


def _attrs(raw: str) -> dict:
    return {k.lower(): v.strip("\"'") for k, v in _ATTR.findall(raw)}


def _is_platform(url: str) -> bool:
    host = urlparse(url).netloc.lower()
    return any(host == h or host.endswith("." + h) for h in PLATFORM_HOSTS)


def candidates(html: str, base: str) -> list[str]:
    """로고일 법한 그림 주소를 확신 높은 순으로."""
    scored: list[tuple[int, int, str]] = []
    for i, (tag, raw) in enumerate(_TAG.findall(html)):
        a = _attrs(raw)
        tag = tag.lower()
        if tag == "img":
            src = a.get("src") or a.get("data-src") or ""
            if not src or src.startswith("data:"):
                continue
            hay = " ".join(a.get(k, "") for k in ("src", "class", "id", "alt")).lower()
            if "logo" in hay or "로고" in hay:
                scored.append((0, i, src))
        # 파비콘·터치 아이콘은 쓰지 않는다. 실측(2026-12-06)에서 WIX·React·
        # 카카오프렌즈·빌더 기본 아이콘이 학원 로고 자리에 들어왔다 — 사이트를
        # 만든 도구의 얼굴이지 학원의 얼굴이 아니다.
        elif tag == "meta":
            prop = (a.get("property") or a.get("name") or "").lower()
            content = a.get("content", "")
            if prop == "og:image" and "logo" in content.lower():
                scored.append((1, i, content))
    scored.sort()
    out: list[str] = []
    for _, _, src in scored:
        url = urljoin(base, src)
        if url not in out and not url.lower().split("?")[0].endswith(".svg"):
            out.append(url)
    return out[:6]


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
    flat = Image.new("RGB", rgba.size, "white")
    flat.paste(rgba, mask=rgba.split()[3])
    # 여백(흰색에 가까운 테두리)을 잘라 낸다.
    diff = ImageChops.difference(flat, Image.new("RGB", flat.size, "white"))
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
    canvas = Image.new("RGB", (SIZE, SIZE), "white")
    canvas.paste(flat, ((SIZE - w) // 2, (SIZE - h) // 2))
    return canvas


def fetch_logo(homepage: str) -> tuple[Image.Image | None, str]:
    url = homepage if "://" in homepage else "http://" + homepage
    if _is_platform(url):
        return None, "플랫폼 주소"
    if homepage in REJECTED:
        return None, "사람이 뺌 — " + REJECTED[homepage]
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
    for src in candidates(r.text, r.url):
        ok, _ = _allowed(src, s)
        if not ok:
            continue
        try:
            img = s.get(src, timeout=TIMEOUT, headers={"User-Agent": UA})
        except Exception:                                # noqa: BLE001
            continue
        if img.status_code >= 400:
            continue
        logo = normalize(img.content)
        if logo is not None:
            return logo, "로고"
    return None, "쓸 만한 로고 없음"


def main() -> None:
    data = json.loads(ACADEMIES.read_text(encoding="utf-8"))
    academies = data if isinstance(data, list) else data.get("academies", [])
    by_home: dict[str, list[str]] = {}
    for a in academies:
        if a.get("homepage"):
            by_home.setdefault(a["homepage"].strip(), []).append(a["id"])
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, str] = {}
    reasons: dict[str, int] = {}

    def work(home: str):
        return home, *fetch_logo(home)

    with ThreadPoolExecutor(max_workers=8) as pool:
        for home, logo, why in pool.map(work, by_home):
            reasons[why] = reasons.get(why, 0) + len(by_home[home])
            if logo is None:
                continue
            # 같은 홈페이지(본사 사이트 등)는 그림 하나를 나눠 쓴다.
            name = hashlib.sha1(home.encode()).hexdigest()[:12] + ".webp"
            logo.save(OUT_DIR / name, "WEBP", quality=88, method=6)
            for aid in by_home[home]:
                manifest[aid] = name
    keep = set(manifest.values())
    for f in OUT_DIR.glob("*.webp"):
        if f.name not in keep:
            f.unlink()
    MANIFEST.write_text(
        json.dumps(dict(sorted(manifest.items())), ensure_ascii=False, indent=0),
        encoding="utf-8",
    )
    print(f"로고: 학원 {len(manifest)}곳 · 그림 {len(keep)}장 / 홈페이지 {len(by_home)}곳")
    for why, n in sorted(reasons.items(), key=lambda x: -x[1]):
        print(f"  {why}: {n}")


if __name__ == "__main__":
    main()
