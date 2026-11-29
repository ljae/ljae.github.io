import pytest
import requests

from edutree import neis


class _Resp:
    def __init__(self, status=200, body=None):
        self.status_code = status
        self._body = body or {"ok": 1}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)

    def json(self):
        return self._body


@pytest.fixture(autouse=True)
def _nosleep(monkeypatch):
    monkeypatch.setattr(neis.time, "sleep", lambda s: None)


def _script(monkeypatch, items):
    calls = []

    def fake_get(*a, **k):
        calls.append(1)
        it = items[min(len(calls) - 1, len(items) - 1)]
        if isinstance(it, Exception):
            raise it
        return it

    monkeypatch.setattr(neis.requests, "get", fake_get)
    return calls


def test_retries_timeout_then_succeeds(monkeypatch):
    calls = _script(monkeypatch, [requests.ReadTimeout("t"), requests.ReadTimeout("t"), _Resp()])
    assert neis._request(1, "B10", None) == {"ok": 1}
    assert len(calls) == 3


def test_retries_5xx(monkeypatch):
    calls = _script(monkeypatch, [_Resp(503), _Resp()])
    assert neis._request(1, "B10", None) == {"ok": 1}
    assert len(calls) == 2


def test_gives_up_after_limit(monkeypatch):
    calls = _script(monkeypatch, [requests.ReadTimeout("t")])
    with pytest.raises(neis.NeisError):
        neis._request(1, "B10", None)
    assert len(calls) == neis.RETRIES


def test_4xx_not_retried(monkeypatch):
    calls = _script(monkeypatch, [_Resp(401)])
    with pytest.raises(requests.HTTPError):
        neis._request(1, "B10", None)
    assert len(calls) == 1
