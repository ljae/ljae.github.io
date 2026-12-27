"""Tell IndexNow engines (Bing, Naver, Yandex …) which pages changed after a deploy.

ChatGPT search reads Bing's index, so a page Bing has not recrawled is a page ChatGPT
cannot cite. Google ignores IndexNow; it keeps reading the sitemap.

The key file is public by design (it proves we own the host): app/web/<KEY>.txt.
Only pages whose sitemap <lastmod> is recent are sent; --all sends every URL once.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from datetime import date, timedelta

HOST = "openedu4u.com"
KEY = "9aad6d71ddb014ab10feb22fd6facd39"
ENDPOINT = "https://api.indexnow.org/indexnow"
BATCH = 10_000  # protocol limit per request

_ENTRY = re.compile(r"<url><loc>([^<]+)</loc>(?:<lastmod>([^<]+)</lastmod>)?</url>")


def changed_urls(sitemap_xml: str, since: date | None) -> list[str]:
    urls = []
    for loc, lastmod in _ENTRY.findall(sitemap_xml):
        if since is None or (lastmod and lastmod[:10] >= since.isoformat()):
            urls.append(loc)
    return urls


def payloads(urls: list[str]) -> list[dict]:
    return [{"host": HOST, "key": KEY, "keyLocation": f"https://{HOST}/{KEY}.txt",
             "urlList": urls[i:i + BATCH]} for i in range(0, len(urls), BATCH)]


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--all", action="store_true", help="send every sitemap URL")
    p.add_argument("--days", type=int, default=2, help="lastmod window when not --all")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)
    sreq = urllib.request.Request(f"https://{HOST}/sitemap.xml", headers={"User-Agent": "OpenEdu-IndexNow/1.0 (+https://openedu4u.com/llms.txt)"})
    with urllib.request.urlopen(sreq, timeout=60) as r:
        xml = r.read().decode("utf-8")
    since = None if args.all else date.today() - timedelta(days=args.days)
    urls = changed_urls(xml, since)
    print(f"IndexNow: {len(urls)} URLs" + ("" if args.all else f" (lastmod >= {since})"))
    if not urls or args.dry_run:
        return 0
    for body in payloads(urls):
        req = urllib.request.Request(ENDPOINT, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json; charset=utf-8"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                print(f"  {len(body['urlList'])} sent: HTTP {r.status}")
        except urllib.error.HTTPError as e:
            # 202 = accepted pending key check; 4xx means the key or URLs were rejected.
            print(f"  rejected: HTTP {e.code} {e.read()[:200]!r}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
