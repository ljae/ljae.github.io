from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from datetime import date
from pipeline.growth import indexnow

XML = ('<urlset><url><loc>https://openedu4u.com/</loc><lastmod>2026-11-16</lastmod></url>'
       '<url><loc>https://openedu4u.com/openedu/</loc></url>'
       '<url><loc>https://openedu4u.com/g/daechi/math.html</loc><lastmod>2026-12-04</lastmod></url></urlset>')


def test_only_recent_pages_are_sent_unless_all():
    assert indexnow.changed_urls(XML, date(2026, 12, 3)) == ['https://openedu4u.com/g/daechi/math.html']
    assert len(indexnow.changed_urls(XML, None)) == 3


def test_key_file_is_published_with_the_site():
    root = Path(__file__).resolve().parents[2]
    assert (root / 'app/web' / f'{indexnow.KEY}.txt').read_text().strip() == indexnow.KEY
    body = indexnow.payloads(['https://openedu4u.com/'])[0]
    assert body['keyLocation'].endswith(f'/{indexnow.KEY}.txt') and body['host'] == 'openedu4u.com'
