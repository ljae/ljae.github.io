"""Tests for NEIS transient outage retry and bounded, validated cache continuity."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json

import pytest
import requests

from pipeline.edutree import neis, source_health

NOW = datetime(2027, 1, 2, 0, 0, tzinfo=timezone.utc)


class _FakeResp:
    def __init__(self, status: int = 200, body: object = None):
        self.status_code = status
        self._body = {"acaInsTiInfo": [{"head": [{"list_total_count": 0}]}, {"row": []}]} if body is None else body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


@pytest.fixture(autouse=True)
def _fast_retry_and_isolated_health(monkeypatch, tmp_path):
    monkeypatch.setattr(neis.time, "sleep", lambda _s: None)
    monkeypatch.setattr(source_health, "PATH", tmp_path / "source_health.json")
    source_health.reset()
    yield
    source_health.reset()


def _write_four_region_cache(cache_dir):
    rows = [
        {"id": "101", "name": "대치학원", "region_id": "daechi"},
        {"id": "102", "name": "목동학원", "region_id": "mokdong"},
        {"id": "103", "name": "반포학원", "region_id": "banpo"},
        {"id": "104", "name": "잠실학원", "region_id": "jamsil"},
    ]
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "neis_academies.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return rows


def test_request_retries_dns_and_5xx_then_raises_transient_error(monkeypatch):
    calls = []

    def flaky_get(*_args, **_kwargs):
        calls.append(1)
        raise requests.ConnectionError("Failed to resolve 'open.neis.go.kr'")

    monkeypatch.setattr(neis.requests, "get", flaky_get)
    with pytest.raises(neis.NeisTransientError):
        neis._request(1, "B10", "강남구")
    assert len(calls) == 5


def test_request_does_not_retry_client_4xx_or_invalid_json(monkeypatch):
    calls = []

    def forbidden_get(*_args, **_kwargs):
        calls.append(1)
        return _FakeResp(status=403)

    monkeypatch.setattr(neis.requests, "get", forbidden_get)
    with pytest.raises(requests.HTTPError):
        neis._request(1, "B10", "강남구")
    assert len(calls) == 1

    monkeypatch.setattr(neis.requests, "get", lambda *_a, **_kw: _FakeResp(200, ValueError("html gateway")))
    with pytest.raises(neis.NeisError) as exc_info:
        neis._request(1, "B10", "강남구")
    assert not isinstance(exc_info.value, neis.NeisTransientError)


def test_fetch_all_or_cached_falls_back_on_transient_error_without_resetting_sync_clock(
    monkeypatch, tmp_path, capsys
):
    cache_dir = tmp_path / "cache"
    export_dir = tmp_path / "export"
    export_dir.mkdir(parents=True)
    monkeypatch.setattr(neis.config, "CACHE_DIR", cache_dir)
    monkeypatch.setattr(neis.config, "EXPORT_DIR", export_dir)

    expected = _write_four_region_cache(cache_dir)
    initial_sync = (NOW - timedelta(days=2)).isoformat()
    (export_dir / "meta.json").write_text(
        json.dumps({"mode": "live", "generatedAt": initial_sync}), encoding="utf-8"
    )
    monkeypatch.setattr(
        neis, "fetch_all", lambda: (_ for _ in ()).throw(neis.NeisTransientError("DNS SERVFAIL"))
    )

    recovered = neis.fetch_all_or_cached(now=NOW)
    assert recovered == expected
    assert "::warning::NEIS 일시 연결 실패" in capsys.readouterr().out
    sync_meta = json.loads((cache_dir / "neis_sync.json").read_text(encoding="utf-8"))
    assert sync_meta["syncedAt"] == initial_sync
    assert sync_meta["lastFallbackAt"] == NOW.isoformat()
    assert source_health.load()["neis"]["status"] == "cached_fallback"

    # Even if meta.json generatedAt advances on subsequent nights, the 14-day clock stays anchored
    # to the true last live NEIS sync and fails closed past day 14.
    (export_dir / "meta.json").write_text(
        json.dumps({"mode": "live", "generatedAt": (NOW + timedelta(days=13)).isoformat()}),
        encoding="utf-8",
    )
    with pytest.raises(neis.NeisError, match="허용 범위"):
        neis.fetch_all_or_cached(now=NOW + timedelta(days=13))


def test_fetch_all_or_cached_fails_closed_on_missing_region_or_api_key_error(monkeypatch, tmp_path):
    cache_dir = tmp_path / "cache"
    export_dir = tmp_path / "export"
    cache_dir.mkdir(parents=True)
    export_dir.mkdir(parents=True)
    monkeypatch.setattr(neis.config, "CACHE_DIR", cache_dir)
    monkeypatch.setattr(neis.config, "EXPORT_DIR", export_dir)
    (export_dir / "meta.json").write_text(
        json.dumps({"mode": "live", "generatedAt": (NOW - timedelta(days=1)).isoformat()}),
        encoding="utf-8",
    )

    # Partial cache missing jamsil must fail closed.
    (cache_dir / "neis_academies.json").write_text(
        json.dumps([
            {"id": "1", "region_id": "daechi"},
            {"id": "2", "region_id": "mokdong"},
            {"id": "3", "region_id": "banpo"},
        ]),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        neis, "fetch_all", lambda: (_ for _ in ()).throw(neis.NeisTransientError("DNS SERVFAIL"))
    )
    with pytest.raises(neis.NeisError, match="학군이 누락"):
        neis.fetch_all_or_cached(now=NOW)

    # Non-transient API key / schema NeisError must never fall back even when cache is valid.
    _write_four_region_cache(cache_dir)
    monkeypatch.setattr(
        neis, "fetch_all", lambda: (_ for _ in ()).throw(neis.NeisError("ERROR-290: 인증키가 유효하지 않습니다."))
    )
    with pytest.raises(neis.NeisError, match="ERROR-290"):
        neis.fetch_all_or_cached(now=NOW)


def test_fetch_all_or_cached_records_live_sync_timestamp(monkeypatch, tmp_path):
    cache_dir = tmp_path / "cache"
    monkeypatch.setattr(neis.config, "CACHE_DIR", cache_dir)
    expected = _write_four_region_cache(cache_dir)
    monkeypatch.setattr(neis, "fetch_all", lambda: expected)

    rows = neis.fetch_all_or_cached(now=NOW)
    assert rows == expected
    sync_meta = json.loads((cache_dir / "neis_sync.json").read_text(encoding="utf-8"))
    assert sync_meta["syncedAt"] == NOW.isoformat()
    assert sync_meta["count"] == 4
    assert source_health.load()["neis"]["status"] == "available"
