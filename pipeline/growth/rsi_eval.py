"""Deterministic AI-agent readiness and retrieval usability evaluator for openedu4u.com.

Zero cloud/LLM calls. Verifies public AI surfaces, byte/token budgets, JSON/OpenAPI validity,
exact fact parity against app/assets/data/academies.json, benchmark query coverage, and
optional live Supabase telemetry + GSC growth composite fitness scoring.
"""
from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

SITE = "https://openedu4u.com"
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BENCHMARK = REPO_ROOT / "pipeline" / "data" / "rsi_benchmark_queries.json"
DEFAULT_ACADEMIES = REPO_ROOT / "app" / "assets" / "data" / "academies.json"

# (path, kind, soft_budget_bytes, required)
ENDPOINTS: tuple[tuple[str, str, int, bool], ...] = (
    ("/robots.txt", "text", 8 * 1024, True),
    ("/llms.txt", "text", 16 * 1024, True),
    ("/llms-full.txt", "text", 64 * 1024, True),
    ("/openapi.json", "json", 24 * 1024, True),
    ("/.well-known/agent-card.json", "json", 16 * 1024, True),
    ("/ranking/index.json", "json", 96 * 1024, True),
    ("/g/daechi.json", "json", 32 * 1024, True),
    ("/g/daechi/math.json", "json", 64 * 1024, True),
    ("/g/daechi/math.md", "text", 24 * 1024, True),
    ("/g/mokdong/english.json", "json", 64 * 1024, True),
    ("/g/daechi/schools.json", "json", 128 * 1024, True),
    ("/g/daechi/search-index.json", "json", 256 * 1024, False),
    ("/g/mokdong/search-index.json", "json", 256 * 1024, False),
    ("/g/banpo/search-index.json", "json", 256 * 1024, False),
    ("/g/jamsil/search-index.json", "json", 256 * 1024, False),
    ("/s/index.json", "json", 64 * 1024, True),
    ("/search-index.json", "json", 256 * 1024, True),
    ("/sitemap.xml", "text", 1024 * 1024, True),
)

REQUIRED_BOTS = (
    "OAI-SearchBot",
    "ChatGPT-User",
    "Claude-SearchBot",
    "Claude-User",
    "PerplexityBot",
    "Perplexity-User",
)

RETRIEVAL_BOTS = frozenset({
    "oai_search",
    "chatgpt_user",
    "claude_search",
    "claude_user",
    "perplexity",
    "perplexity_user",
    "meta_agent",
})

HIGH_VALUE_PATHS = frozenset({
    "llms_txt",
    "llms_full",
    "openapi",
    "agent_card",
    "ranking_hub",
    "region_json",
    "region_md",
    "school_json",
    "academy_json",
    "academy_html",
    "ranking_html",
    "school_html",
    "track_html",
    "search_index",
})

FITNESS_WEIGHTS = {
    "agentRetrieval": 0.40,
    "citationsAndReferrals": 0.35,
    "agentUsability": 0.15,
    "humanSearchGrowth": 0.10,
}


def estimate_tokens(text_or_bytes: str | bytes) -> int:
    """Rough conservative token estimate for mixed Korean/English/JSON payloads."""
    raw = text_or_bytes if isinstance(text_or_bytes, bytes) else text_or_bytes.encode("utf-8")
    return max(1, (len(raw) + 2) // 3)


def make_http_fetcher(base_url: str = SITE, timeout: int = 20) -> Callable[[str], tuple[int, bytes]]:
    base = base_url.rstrip("/")

    def fetch(path: str) -> tuple[int, bytes]:
        req = urllib.request.Request(
            base + path,
            headers={"User-Agent": "OpenEdu-RSI-Eval/1.0 (+https://openedu4u.com/llms.txt)"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as err:
            return err.code, b""
        except urllib.error.URLError:
            return 0, b""

    return fetch


def make_dir_fetcher(site_dir: Path) -> Callable[[str], tuple[int, bytes]]:
    root = Path(site_dir)

    def fetch(path: str) -> tuple[int, bytes]:
        target = root / path.lstrip("/")
        if not target.is_file():
            return 404, b""
        return 200, target.read_bytes()

    return fetch


def check_robots(text: str) -> dict:
    missing = [bot for bot in REQUIRED_BOTS if bot not in text]
    return {"ok": not missing and "Sitemap:" in text, "missingBots": missing}


def check_openapi(data: object) -> dict:
    if not isinstance(data, dict):
        return {"ok": False, "error": "not_object"}
    version = str(data.get("openapi") or "")
    paths = data.get("paths")
    ok = version.startswith("3.") and isinstance(paths, dict) and bool(paths)
    return {"ok": ok, "version": version, "pathCount": len(paths) if isinstance(paths, dict) else 0}


def check_fact_parity(
    search_index: object,
    academies: list[dict],
    *,
    source_as_of: str | None = None,
) -> dict:
    """Verify sampled search-index entries match academies.json identities and regions."""
    rows = search_index.get("academies") if isinstance(search_index, dict) else None
    if not isinstance(rows, list):
        return {"ok": False, "checked": 0, "mismatches": ["missing_academies_list"]}
    index_region = search_index.get("region") if isinstance(search_index, dict) else None
    index_as_of = str((search_index.get("generatedAt") if isinstance(search_index, dict) else "") or "")[:10] or None
    by_id = {str(a["id"]): a for a in academies if "id" in a}
    mismatches = []
    checked = 0
    for row in rows:
        if not isinstance(row, dict) or "id" not in row:
            continue
        aid = str(row["id"])
        source = by_id.get(aid)
        if source is None:
            continue
        checked += 1
        src_region = source.get("regionId") or source.get("region_id")
        idx_region = row.get("regionId") or row.get("region") or index_region
        if src_region and idx_region and src_region != idx_region:
            mismatches.append({"id": aid, "field": "region", "index": idx_region, "source": src_region})
        src_name = source.get("displayName") or source.get("name")
        idx_name = row.get("displayName") or row.get("name")
        if src_name and idx_name and src_name != idx_name:
            mismatches.append({"id": aid, "field": "name", "index": idx_name, "source": src_name})
        if len(mismatches) >= 20:
            break
    out = {"ok": checked > 0 and not mismatches, "checked": checked, "mismatches": mismatches}
    if source_as_of or index_as_of:
        out["sourceAsOf"] = source_as_of
        out["indexAsOf"] = index_as_of
        if source_as_of and index_as_of and source_as_of != index_as_of:
            out["staleLocalSource"] = source_as_of < index_as_of
    return out


def _candidate_tiers(item: dict, corpus: dict[str, str]) -> tuple[str, ...]:
    """Select ordered AI surfaces for a query, preferring compact district/subject shards over the 1.35MB monolith."""
    tiers: list[str] = ["/llms.txt"]
    region = item.get("region")
    subject = item.get("subject")
    if region and subject and item.get("intent") in ("ranking", "comparison"):
        subject_shard = f"/g/{region}/{subject}.json"
        if subject_shard in corpus:
            tiers.append(subject_shard)
    tiers.append("/llms-full.txt")
    if region and subject:
        subject_shard = f"/g/{region}/{subject}.json"
        if subject_shard in corpus:
            tiers.append(subject_shard)
    if region:
        region_index = f"/g/{region}/search-index.json"
        if region_index in corpus:
            tiers.append(region_index)
    tiers.append("/search-index.json")
    return tuple(dict.fromkeys(tiers))


def eval_queries(queries: list[dict], corpus: dict[str, str]) -> dict:
    """Evaluate benchmark queries against tiered AI surfaces (llms.txt -> compact shards -> llms-full -> search-index)."""
    tier_tokens = {k: estimate_tokens(v) for k, v in corpus.items()}
    results = []
    matched = 0
    total_tokens = 0
    total_hops = 0

    for item in queries:
        terms = [t.casefold() for t in item.get("expectedTerms") or []]
        if not terms:
            continue
        found_tier = None
        cumulative_tokens = 0
        hops = 0
        hit_terms: list[str] = []
        for path in _candidate_tiers(item, corpus):
            text = corpus.get(path)
            if text is None:
                continue
            hops += 1
            cumulative_tokens += tier_tokens[path]
            low = text.casefold()
            for term in terms:
                if term in low and term not in hit_terms:
                    hit_terms.append(term)
            if len(hit_terms) == len(terms):
                found_tier = path
                break
        ok = found_tier is not None
        if ok:
            matched += 1
        total_tokens += cumulative_tokens
        total_hops += hops
        results.append({
            "id": item["id"],
            "intent": item.get("intent"),
            "ok": ok,
            "resolvedAt": found_tier,
            "hops": hops,
            "estimatedTokens": cumulative_tokens,
            "missingTerms": [t for t in terms if t not in hit_terms],
        })

    count = len(results) or 1
    accuracy = matched / count
    avg_tokens = total_tokens / count
    avg_hops = total_hops / count
    # Usability score rewards high accuracy, low hops (ideal 1), and low tokens (<= 20k ideal).
    token_factor = min(1.0, 20_000 / max(avg_tokens, 1.0))
    hop_factor = min(1.0, 1.0 / max(avg_hops, 1.0))
    usability_score = round(100.0 * accuracy * (0.6 * token_factor + 0.4 * hop_factor), 2)

    return {
        "total": len(results),
        "matched": matched,
        "accuracy": round(accuracy, 4),
        "avgHops": round(avg_hops, 2),
        "avgEstimatedTokens": round(avg_tokens),
        "usabilityScore": usability_score,
        "unresolved": [r for r in results if not r["ok"]],
        "details": results,
    }


def compute_agent_retrieval(traffic_rows: list[dict] | None) -> tuple[float | None, dict | None]:
    """Score live edge AI-bot retrieval volume, surface breadth, and error-rate guardrails."""
    if not traffic_rows:
        return None, None
    total_hits = 0
    retrieval_hits = 0
    error_hits = 0
    other_hits = 0
    total_bytes = 0
    days: set[str] = set()
    high_value: set[str] = set()

    for row in traffic_rows:
        hits = int(row.get("hits") or 0)
        if hits <= 0:
            continue
        total_hits += hits
        total_bytes += int(row.get("bytes_out") or 0)
        if row.get("day"):
            days.add(str(row["day"]))
        status_cls = row.get("status_class") or "2xx"
        path_grp = row.get("path_group") or "other"
        bot = row.get("bot_family") or ""
        if status_cls in ("4xx", "5xx"):
            error_hits += hits
        elif bot in RETRIEVAL_BOTS:
            retrieval_hits += hits
        if path_grp == "other":
            other_hits += hits
        if path_grp in HIGH_VALUE_PATHS and status_cls in ("2xx", "3xx"):
            high_value.add(path_grp)

    if total_hits == 0:
        return None, None

    days_observed = max(1, len(days))
    daily_retrieval = retrieval_hits / days_observed
    volume_score = min(100.0, 100.0 * daily_retrieval / 200.0)
    breadth_score = min(100.0, 100.0 * len(high_value) / 8.0)
    error_rate = error_hits / total_hits
    other_share = other_hits / total_hits
    error_factor = 1.0 if error_rate <= 0.01 else max(0.5, 1.0 - min(0.5, (error_rate - 0.01) * 5.0))
    score = round((0.7 * volume_score + 0.3 * breadth_score) * error_factor, 2)

    warnings: list[str] = []
    if error_rate > 0.01:
        warnings.append(f"edge_4xx_5xx_rate_above_1pct ({error_rate * 100:.2f}%)")
    if other_share > 0.15:
        warnings.append(f"unclassified_other_path_share_high ({other_share * 100:.1f}%)")

    summary = {
        "daysObserved": days_observed,
        "totalHits": total_hits,
        "retrievalHits": retrieval_hits,
        "dailyRetrievalAvg": round(daily_retrieval, 1),
        "errorHits": error_hits,
        "errorRate": round(error_rate, 4),
        "otherHits": other_hits,
        "otherShare": round(other_share, 4),
        "bytesOut": total_bytes,
        "uniqueHighValuePaths": sorted(high_value),
        "warnings": warnings,
    }
    return score, summary


def compute_human_search_growth(growth_reports: list[dict] | None) -> tuple[float | None, dict | None]:
    """Score GSC impressions/clicks trend across recent Search Growth snapshots (50 = steady baseline)."""
    if not growth_reports:
        return None, None
    ordered = sorted(
        (r for r in growth_reports if isinstance(r, dict) and r.get("range_end")),
        key=lambda r: str(r.get("range_end")),
    )
    if not ordered:
        return None, None

    def _totals(row: dict) -> tuple[int, int]:
        totals = row.get("totals")
        if not isinstance(totals, dict):
            snap = row.get("snapshot")
            totals = snap.get("totals") if isinstance(snap, dict) else {}
        totals = totals if isinstance(totals, dict) else {}
        return int(totals.get("impressions") or 0), int(totals.get("clicks") or 0)

    curr_imp, curr_clicks = _totals(ordered[-1])
    base_imp, base_clicks = _totals(ordered[0])
    if len(ordered) == 1:
        if curr_imp <= 0 and curr_clicks <= 0:
            return None, None
        score = 50.0
    else:
        base_signal = base_imp + 5 * base_clicks
        curr_signal = curr_imp + 5 * curr_clicks
        if base_signal <= 0:
            score = 50.0 if curr_signal <= 0 else 100.0
        else:
            score = round(max(0.0, min(100.0, 50.0 * (curr_signal / base_signal))), 2)

    summary = {
        "snapshotsCompared": len(ordered),
        "baselineEnd": ordered[0].get("range_end"),
        "latestEnd": ordered[-1].get("range_end"),
        "baselineImpressions": base_imp,
        "latestImpressions": curr_imp,
        "baselineClicks": base_clicks,
        "latestClicks": curr_clicks,
    }
    return score, summary


def compute_fitness(
    usability_score: float,
    traffic_rows: list[dict] | None = None,
    growth_reports: list[dict] | None = None,
    citations_score: float | None = None,
) -> tuple[dict, dict | None, dict | None]:
    """Compute composite RSI fitness score, renormalizing weights over measured signals."""
    retrieval_score, telemetry_summary = compute_agent_retrieval(traffic_rows)
    search_score, search_summary = compute_human_search_growth(growth_reports)
    components = {
        "agentRetrieval": retrieval_score,
        "citationsAndReferrals": citations_score,
        "agentUsability": usability_score,
        "humanSearchGrowth": search_score,
    }
    active_weight = round(
        sum(w for key, w in FITNESS_WEIGHTS.items() if components.get(key) is not None),
        4,
    )
    composite = (
        round(
            sum(FITNESS_WEIGHTS[key] * float(components[key]) for key in FITNESS_WEIGHTS if components.get(key) is not None)
            / active_weight,
            2,
        )
        if active_weight > 0
        else None
    )
    return {**components, "composite": composite, "activeWeight": active_weight}, telemetry_summary, search_summary


def fetch_supabase_signals(
    supabase_url: str,
    service_key: str,
    *,
    days: int = 14,
    timeout: int = 15,
) -> tuple[list[dict] | None, list[dict] | None]:
    """Fetch aggregate zero-PII RSI bot telemetry and GSC report totals from Supabase REST."""
    base = supabase_url.rstrip("/")
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Accept": "application/json",
    }
    cutoff = (datetime.now(timezone.utc).date() - timedelta(days=max(1, days) - 1)).isoformat()

    def _get(path: str) -> list[dict] | None:
        req = urllib.request.Request(base + path, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data if isinstance(data, list) else None
        except (urllib.error.URLError, UnicodeDecodeError, json.JSONDecodeError):
            return None

    traffic = _get(
        f"/rest/v1/rsi_agent_traffic_daily?select=day,bot_family,path_group,status_class,hits,bytes_out"
        f"&day=gte.{cutoff}&order=day.desc&limit=2000"
    )
    growth = _get(
        "/rest/v1/growth_reports?select=range_start,range_end,totals:snapshot->totals"
        "&source=eq.gsc_api_final&order=range_end.desc&limit=15"
    )
    return traffic, growth


def evaluate(
    fetcher: Callable[[str], tuple[int, bytes]],
    queries: list[dict],
    academies: list[dict] | None = None,
    *,
    source_as_of: str | None = None,
    traffic_rows: list[dict] | None = None,
    growth_reports: list[dict] | None = None,
) -> dict:
    endpoints_report = {}
    parsed_json: dict[str, object] = {}
    corpus: dict[str, str] = {}
    budget_warnings = []
    failures = []

    for path, kind, budget, required in ENDPOINTS:
        status, raw = fetcher(path)
        if not required and status == 404:
            continue
        size = len(raw)
        ok = status == 200 and size > 0
        row = {
            "status": status,
            "bytes": size,
            "estimatedTokens": estimate_tokens(raw) if size else 0,
            "softBudgetBytes": budget,
            "overBudget": size > budget,
            "ok": ok,
        }
        if ok and kind == "json":
            try:
                data = json.loads(raw.decode("utf-8"))
                parsed_json[path] = data
                corpus[path] = raw.decode("utf-8")
            except (UnicodeDecodeError, json.JSONDecodeError) as err:
                row["ok"] = False
                row["error"] = f"invalid_json: {err}"
        elif ok:
            corpus[path] = raw.decode("utf-8", errors="replace")

        if row["overBudget"]:
            budget_warnings.append({"path": path, "bytes": size, "budget": budget})
        if required and not row["ok"]:
            failures.append({"path": path, "status": status, "error": row.get("error")})
        endpoints_report[path] = row

    robots_check = check_robots(corpus.get("/robots.txt", ""))
    openapi_check = check_openapi(parsed_json.get("/openapi.json"))
    parity_check = (
        check_fact_parity(parsed_json.get("/search-index.json"), academies, source_as_of=source_as_of)
        if academies is not None and "/search-index.json" in parsed_json
        else {"ok": None, "checked": 0, "mismatches": []}
    )
    for shard_path in ("/g/daechi/search-index.json", "/g/mokdong/search-index.json", "/g/banpo/search-index.json", "/g/jamsil/search-index.json"):
        if academies is not None and shard_path in parsed_json and parity_check["ok"] is True:
            shard_parity = check_fact_parity(parsed_json[shard_path], academies, source_as_of=source_as_of)
            if not shard_parity["ok"]:
                parity_check = {**shard_parity, "failedShard": shard_path}
                break

    benchmark = eval_queries(queries, corpus)
    fitness, telemetry_summary, search_summary = compute_fitness(
        benchmark["usabilityScore"],
        traffic_rows=traffic_rows,
        growth_reports=growth_reports,
    )

    return {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "endpoints": endpoints_report,
        "robotsCheck": robots_check,
        "openapiCheck": openapi_check,
        "factParity": parity_check,
        "budgetWarnings": budget_warnings,
        "failures": failures,
        "benchmark": benchmark,
        "telemetry": telemetry_summary,
        "searchGrowth": search_summary,
        "fitness": fitness,
        "healthy": not failures and robots_check["ok"] and openapi_check["ok"] and parity_check["ok"] is not False,
    }


def _load_source_as_of(academies_path: Path) -> str | None:
    meta_path = academies_path.parent / "meta.json"
    if not meta_path.is_file():
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return str(meta.get("generatedAt") or "")[:10] or None
    except (OSError, json.JSONDecodeError):
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate AI-agent readiness and benchmark usability.")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--site-dir", type=Path, help="Read built static files from a local directory.")
    source.add_argument("--base-url", default=SITE, help=f"Base URL to probe (default: {SITE}).")
    parser.add_argument("--benchmark", type=Path, default=DEFAULT_BENCHMARK)
    parser.add_argument("--academies", type=Path, default=DEFAULT_ACADEMIES)
    parser.add_argument("--supabase-url", default=os.environ.get("SUPABASE_URL", ""))
    parser.add_argument("--supabase-service-key", default=os.environ.get("SUPABASE_SERVICE_KEY", ""))
    parser.add_argument("--no-supabase", action="store_true", help="Skip live Supabase telemetry & GSC queries.")
    parser.add_argument("--window-days", type=int, default=14)
    parser.add_argument("--output", type=Path, help="Optional path to write full JSON report.")
    parser.add_argument("--fail-unhealthy", action="store_true")
    args = parser.parse_args(argv)

    fetcher = make_dir_fetcher(args.site_dir) if args.site_dir else make_http_fetcher(args.base_url)
    queries = json.loads(args.benchmark.read_text(encoding="utf-8"))["queries"]
    academies = json.loads(args.academies.read_text(encoding="utf-8")) if args.academies.is_file() else None
    source_as_of = _load_source_as_of(args.academies) if academies is not None else None

    traffic_rows = None
    growth_reports = None
    if not args.no_supabase and args.supabase_url and args.supabase_service_key:
        traffic_rows, growth_reports = fetch_supabase_signals(
            args.supabase_url,
            args.supabase_service_key,
            days=args.window_days,
        )

    report = evaluate(
        fetcher,
        queries,
        academies,
        source_as_of=source_as_of,
        traffic_rows=traffic_rows,
        growth_reports=growth_reports,
    )

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = {
        "healthy": report["healthy"],
        "failures": report["failures"],
        "budgetWarnings": report["budgetWarnings"],
        "factParity": {
            "ok": report["factParity"]["ok"],
            "checked": report["factParity"]["checked"],
            **(
                {"staleLocalSource": report["factParity"]["staleLocalSource"]}
                if "staleLocalSource" in report["factParity"]
                else {}
            ),
        },
        "benchmark": {
            "matched": report["benchmark"]["matched"],
            "total": report["benchmark"]["total"],
            "accuracy": report["benchmark"]["accuracy"],
            "avgHops": report["benchmark"]["avgHops"],
            "avgEstimatedTokens": report["benchmark"]["avgEstimatedTokens"],
            "usabilityScore": report["benchmark"]["usabilityScore"],
        },
        "telemetry": report["telemetry"],
        "searchGrowth": report["searchGrowth"],
        "fitness": report["fitness"],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if args.fail_unhealthy and not report["healthy"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
