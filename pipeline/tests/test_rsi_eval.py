"""Tests for the deterministic AI-agent readiness and usability evaluator."""
import json

from pipeline.growth import rsi_eval


def _sample_site():
    academies = [
        {"id": "101", "name": "생각하는황소 대치", "regionId": "daechi"},
        {"id": "102", "name": "피아이어학원", "regionId": "daechi"},
    ]
    files = {
        "/robots.txt": (
            "User-agent: OAI-SearchBot\n"
            "User-agent: ChatGPT-User\n"
            "User-agent: Claude-SearchBot\n"
            "User-agent: Claude-User\n"
            "User-agent: PerplexityBot\n"
            "User-agent: Perplexity-User\n"
            "Allow: /\nSitemap: https://openedu4u.com/sitemap.xml\n"
        ),
        "/llms.txt": "# 학원실록\n대치 수학학원: 생각하는황소 대치 (daechi/math)\n",
        "/llms-full.txt": "피아이어학원 대치 영어\n",
        "/openapi.json": json.dumps({"openapi": "3.1.0", "paths": {"/search-index.json": {}}}),
        "/.well-known/agent-card.json": json.dumps({"name": "Hakwon Silok"}),
        "/ranking/index.json": json.dumps({"regions": ["daechi"]}),
        "/g/daechi.json": json.dumps({"region": "daechi"}),
        "/g/daechi/math.json": json.dumps({"region": "daechi", "subject": "math"}),
        "/g/daechi/math.md": "# 대치 수학\n",
        "/g/mokdong/english.json": json.dumps({"region": "mokdong", "subject": "english"}),
        "/g/daechi/schools.json": json.dumps({"region": "daechi", "schools": []}),
        "/s/index.json": json.dumps({"schools": []}),
        "/search-index.json": json.dumps({"academies": academies}, ensure_ascii=False),
        "/sitemap.xml": "<urlset></urlset>",
    }

    def fetcher(path):
        if path not in files:
            return 404, b""
        return 200, files[path].encode("utf-8")

    return fetcher, academies


def test_evaluate_healthy_and_scores_queries():
    fetcher, academies = _sample_site()
    queries = [
        {"id": "q1", "intent": "ranking", "expectedTerms": ["생각하는황소", "daechi/math"]},
        {"id": "q2", "intent": "fact", "expectedTerms": ["피아이어학원"]},
    ]
    report = rsi_eval.evaluate(fetcher, queries, academies)
    assert report["healthy"] is True
    assert report["factParity"]["ok"] is True
    assert report["factParity"]["checked"] == 2
    assert report["benchmark"]["matched"] == 2
    assert report["benchmark"]["accuracy"] == 1.0
    assert report["benchmark"]["avgHops"] == 1.5
    assert report["fitness"]["agentRetrieval"] is None
    assert report["fitness"]["agentUsability"] > 0


def test_fact_parity_catches_region_mismatch():
    academies = [{"id": "101", "name": "생각하는황소 대치", "regionId": "daechi"}]
    search_index = {"academies": [{"id": "101", "name": "생각하는황소 대치", "regionId": "mokdong"}]}
    parity = rsi_eval.check_fact_parity(search_index, academies)
    assert parity["ok"] is False
    assert parity["mismatches"][0]["field"] == "region"


def test_budget_warning_flags_oversized_search_index():
    fetcher, academies = _sample_site()
    big_payload = json.dumps(
        {"academies": academies, "pad": "x" * (260 * 1024)}, ensure_ascii=False
    ).encode("utf-8")

    def big_fetcher(path):
        if path == "/search-index.json":
            return 200, big_payload
        return fetcher(path)

    report = rsi_eval.evaluate(big_fetcher, [], academies)
    assert report["healthy"] is True
    assert any(w["path"] == "/search-index.json" for w in report["budgetWarnings"])


def test_missing_ai_bot_marks_robots_unhealthy():
    fetcher, academies = _sample_site()

    def bad_robots(path):
        if path == "/robots.txt":
            return 200, b"User-agent: *\nAllow: /\nSitemap: https://openedu4u.com/sitemap.xml\n"
        return fetcher(path)

    report = rsi_eval.evaluate(bad_robots, [], academies)
    assert report["healthy"] is False
    assert report["robotsCheck"]["ok"] is False
    assert "OAI-SearchBot" in report["robotsCheck"]["missingBots"]
