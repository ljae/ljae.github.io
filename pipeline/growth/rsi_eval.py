"""Deterministic AI-agent readiness and retrieval usability evaluator for openedu4u.com.

Zero cloud/LLM calls. Verifies public AI surfaces, byte/token budgets, JSON/OpenAPI validity,
exact fact parity against app/assets/data/academies.json, and benchmark query coverage.
"""
from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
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


def check_fact_parity(search_index: object, academies: list[dict]) -> dict:
    """Verify sampled search-index entries match academies.json identities and regions."""
    rows = search_index.get("academies") if isinstance(search_index, dict) else None
    if not isinstance(rows, list):
        return {"ok": False, "checked": 0, "mismatches": ["missing_academies_list"]}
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
        idx_region = row.get("regionId") or row.get("region")
        if src_region and idx_region and src_region != idx_region:
            mismatches.append({"id": aid, "field": "region", "index": idx_region, "source": src_region})
        src_name = source.get("displayName") or source.get("name")
        idx_name = row.get("displayName") or row.get("name")
        if src_name and idx_name and src_name != idx_name:
            mismatches.append({"id": aid, "field": "name", "index": idx_name, "source": src_name})
        if len(mismatches) >= 20:
            break
    return {"ok": checked > 0 and not mismatches, "checked": checked, "mismatches": mismatches}


def eval_queries(queries: list[dict], corpus: dict[str, str]) -> dict:
    """Evaluate benchmark queries against tiered AI surfaces (llms.txt -> llms-full -> search-index)."""
    tier_order = ("/llms.txt", "/llms-full.txt", "/search-index.json")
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
        for path in tier_order:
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


def evaluate(
    fetcher: Callable[[str], tuple[int, bytes]],
    queries: list[dict],
    academies: list[dict] | None = None,
) -> dict:
    endpoints_report = {}
    parsed_json: dict[str, object] = {}
    corpus: dict[str, str] = {}
    budget_warnings = []
    failures = []

    for path, kind, budget, required in ENDPOINTS:
        status, raw = fetcher(path)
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
        check_fact_parity(parsed_json.get("/search-index.json"), academies)
        if academies is not None and "/search-index.json" in parsed_json
        else {"ok": None, "checked": 0, "mismatches": []}
    )
    benchmark = eval_queries(queries, corpus)

    return {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "endpoints": endpoints_report,
        "robotsCheck": robots_check,
        "openapiCheck": openapi_check,
        "factParity": parity_check,
        "budgetWarnings": budget_warnings,
        "failures": failures,
        "benchmark": benchmark,
        "fitness": {
            # Explicitly null until edge telemetry & citation checks are wired.
            "agentRetrieval": None,
            "citationsAndReferrals": None,
            "agentUsability": benchmark["usabilityScore"],
            "humanSearchGrowth": None,
        },
        "healthy": not failures and robots_check["ok"] and openapi_check["ok"] and parity_check["ok"] is not False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate AI-agent readiness and benchmark usability.")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--site-dir", type=Path, help="Read built static files from a local directory.")
    source.add_argument("--base-url", default=SITE, help=f"Base URL to probe (default: {SITE}).")
    parser.add_argument("--benchmark", type=Path, default=DEFAULT_BENCHMARK)
    parser.add_argument("--academies", type=Path, default=DEFAULT_ACADEMIES)
    parser.add_argument("--output", type=Path, help="Optional path to write full JSON report.")
    parser.add_argument("--fail-unhealthy", action="store_true")
    args = parser.parse_args(argv)

    fetcher = make_dir_fetcher(args.site_dir) if args.site_dir else make_http_fetcher(args.base_url)
    queries = json.loads(args.benchmark.read_text(encoding="utf-8"))["queries"]
    academies = json.loads(args.academies.read_text(encoding="utf-8")) if args.academies.is_file() else None
    report = evaluate(fetcher, queries, academies)

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = {
        "healthy": report["healthy"],
        "failures": report["failures"],
        "budgetWarnings": report["budgetWarnings"],
        "factParity": {"ok": report["factParity"]["ok"], "checked": report["factParity"]["checked"]},
        "benchmark": {
            "matched": report["benchmark"]["matched"],
            "total": report["benchmark"]["total"],
            "accuracy": report["benchmark"]["accuracy"],
            "avgHops": report["benchmark"]["avgHops"],
            "avgEstimatedTokens": report["benchmark"]["avgEstimatedTokens"],
            "usabilityScore": report["benchmark"]["usabilityScore"],
        },
        "fitness": report["fitness"],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if args.fail_unhealthy and not report["healthy"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
