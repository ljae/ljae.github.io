# AI Agent Traffic RSI Design — `openedu4u.com`

| Field | Value |
| --- | --- |
| Status | Draft |
| Date | 2026-12-26 |
| Owner | Open Edu (`openedu4u.com` / 학원실록) |
| Scope | Recursive Self-Improvement (RSI) loop for growing search + AI agent / answer-engine traffic |
| Non-scope | Changing academy scoring/ranking weights, fabricating/auto-renewing `grade_sources.json` verification dates, modifying `agent.openedu4u.com` protocol code |

---

## 1. Purpose

Build a **Recursive Self-Improvement (RSI) loop** for `openedu4u.com` that continuously:

1. **Measures** both **AI agent / answer-engine traffic** (retrieval crawlers, agent endpoint hits, citations, AI referrals) and human search traffic (GSC).
2. **Diagnoses** where AI agents and answer engines fail to discover, parse, truncate, or cite `openedu4u.com`.
3. **Proposes and tests** bounded, high-leverage improvements (sharded JSON, `llms.txt`, `openapi.json`, JSON-LD, FAQ/answer-first blocks, internal links).
4. **Gates** every mutation through existing factual-integrity and SEO/build checks.
5. **Learns** from 7–14 day measured outcomes in a persistent experiment ledger so winning patterns compound and losing patterns are reverted.

This extends the existing search growth infrastructure documented in [SEARCH_GROWTH_IMPLEMENTATION.md](SEARCH_GROWTH_IMPLEMENTATION.md) (`pipeline/growth/`, `.github/workflows/search-growth.yml`, `supabase/15_search_growth.sql`) rather than replacing it.

---

## 2. Current Baseline (Verified 2026-12-25)

### Already live and healthy
- **Discovery & AI surfaces:**
  - `app/web/robots.txt` explicitly allows 20+ AI bots/agents (`OAI-SearchBot`, `ChatGPT-User`, `GPTBot`, `Claude-SearchBot`, `Claude-User`, `ClaudeBot`, `PerplexityBot`, `Perplexity-User`, `Google-Extended`, `GoogleOther`, `Applebot`, `Applebot-Extended`, `Meta-ExternalAgent`, `Meta-ExternalFetcher`, `DuckAssistBot`, `Amazonbot`, `MistralAI-User`, `YouBot`, `CCBot`, `Yeti`).
  - `/llms.txt` and `/llms-full.txt` (`37 KB`, HTTP 200).
  - `/openapi.json` (`11.5 KB`, HTTP 200).
  - `/.well-known/agent-card.json` (`2.9 KB`, HTTP 200).
  - `/search-index.json` (`1.35 MB`, HTTP 200 — all 5,378 academies).
  - `/sitemap.xml` (`~2,962` URLs) + automated `IndexNow ping` after deploy.
- **Growth & data foundation:**
  - `pipeline/growth/` (GSC API sync, inventory checks, rule engine, SQLite local ledger, Supabase publish).
  - `app/web/analytics.js` (consent-gated GA4 stream `G-C20RTKJJGK`, sends origin-only `document.referrer`).
  - `pipeline/edutree/parent_daily.py` (pattern for bounded local-model triage with strict request/token/time budgets and source-binding checks).
  - All GitHub Actions workflows healthy as of `2026-12-25` (`Nightly data collection`, `Deploy to GitHub Pages`, `IndexNow ping`, `Parent service freshness and research queue`, `Search growth analysis`, `Parent voice retention cleanup`).
- **Search baseline (GSC `sc-domain:openedu4u.com`, 3 months ending 2026-12-21):**
  - 5 clicks, 254 impressions, 2.0% CTR, avg position 16.3.
  - 5,412 indexed pages; 546 not indexed (403 stale 404 tombstones awaiting re-crawl, 73 `Discovered - currently not indexed`, 42 `noindex`).

### Exact gaps blocking RSI today
1. **No AI-agent traffic sensor.** GitHub Pages serves static files without raw access logs, so requests from `OAI-SearchBot`, `ChatGPT-User`, `Claude-SearchBot`, `PerplexityBot`, `Google-Extended`, and MCP/A2A agents are completely invisible.
2. **Oversized monolithic index.** `/search-index.json` is `1.35 MB`; many agent fetch tools truncate responses above `100–256 KB` or skip large JSON blobs entirely.
3. **No automated agent-usability or citation benchmark.** Nothing measures whether an AI agent can actually retrieve and accurately answer real Korean parent queries using `openedu4u.com` endpoints.
4. **No closed-loop experiment ledger for AI traffic.** `growth_experiments` exists for GSC/human SEO tasks, not for AI-agent endpoint or citation experiments with automated keep/revert verdicts.

---

## 3. Architecture: Closed-Loop RSI Cycle

```mermaid
flowchart LR
  O["1. Observe<br/>Edge bot counts + GA4 AI refs +<br/>GSC + Citation Evals"] --> D["2. Diagnose<br/>Friction, truncation, missing shards,<br/>uncited queries, unindexed hubs"]
  D --> H["3. Hypothesize<br/>1-3 bounded mutations<br/>per cycle with expected delta"]
  H --> M["4. Mutate (Draft PR)<br/>llms.txt, JSON shards, openapi.json,<br/>JSON-LD, FAQ, internal links"]
  M --> G["5. Gate (CI)<br/>seo.py inventory + fact parity +<br/>size/token budgets + pytest"]
  G --> E["6. Measure (7-14d)<br/>Bot crawl, citations, referrals,<br/>GSC delta"]
  E --> L["7. Learn (Ledger)<br/>keep / revert / inconclusive;<br/>update hypothesis weights"]
  L --> O
```

**Core invariant:** Academy ranking scores, review integrity, `grade_sources.json` verification dates, and `agent.openedu4u.com` trust boundaries are **read-only inputs** to RSI. RSI may only improve how existing verified facts are discovered, sharded, structured, linked, and described.

---

## 4. Layer 1 — Observe (Telemetry & Sensors)

### 4.1 Edge AI-Bot Telemetry (Solves the GitHub Pages blind spot)
Place a free-tier Cloudflare proxy + lightweight Worker in front of `openedu4u.com` (CNAME remains pointing to GitHub Pages; no app migration needed).

For each request matching known bot user-agents or AI entrypoints (`/llms.txt`, `/llms-full.txt`, `/openapi.json`, `/search-index.json`, `/.well-known/*`, `/g/*.json`, `/a/*.html`, `/sitemap.xml`), increment an **aggregate, zero-PII** bucket:

| Column | Example | Purpose |
| --- | --- | --- |
| `day` | `2026-12-26` | Daily grain (UTC) |
| `bot_family` | `oai_search`, `chatgpt_user`, `claude_search`, `claude_user`, `perplexity`, `gptbot_train`, `claudebot_train`, `google_ext`, `other_agent` | Separate **retrieval/citation** bots from **training** bots |
| `path_group` | `llms_txt`, `llms_full`, `openapi`, `search_index`, `agent_card`, `region_json`, `academy_html`, `ranking_html`, `sitemap` | Identify which surfaces agents actually consume |
| `status_class` | `2xx`, `3xx`, `4xx`, `5xx` | Catch broken agent fetches immediately |
| `hits` | `42` | Request count |
| `bytes_out` | `1572864` | Detect truncation / bandwidth spikes |

Flush hourly/daily via Worker cron or buffered write to a new private Supabase table (`rsi_agent_traffic_daily`, service-role write only, admin-read only — matching `15_search_growth.sql` RLS rules). **No IP addresses, cookies, query strings, or full headers are stored.**

### 4.2 AI Referral Tracking (`app/web/analytics.js`)
Extend `analytics.js` (keeping the existing consent gate and origin-only referrer rule) to classify `safeReferrer()` into an `ai_source` event dimension on page views when consented:
- `chatgpt.com` / `chat.openai.com` → `chatgpt`
- `perplexity.ai` → `perplexity`
- `claude.ai` → `claude`
- `gemini.google.com` → `gemini`
- `copilot.microsoft.com` → `copilot`

### 4.3 Synthetic Agent-Readiness & Citation Benchmark (`pipeline/growth/rsi_eval.py`)
Maintain a versioned benchmark file `pipeline/data/rsi_benchmark_queries.json` with **40–60 representative Korean parent queries** spanning:
- District × subject rankings (`"대치동 초등 수학 학원 순위"`, `"목동 영어 학원 추천"`, `"반포 과학 학원"`, `"잠실 수학 학원"`)
- Brand / academy facts (`"생각하는황소 대치"`, `"트윈클 목동 대상 학년"`, `"하이원학원 주소"`)
- Comparison & process (`"대치 수학 학원 레벨테스트"`, `"목동 초등 영어 학원 비교"`, `"학원실록 순위 산정 방식"`)
- School-zone queries (`"대곡초등학교 배정 학군"`, `"잠실초 인근 학원"`)

Weekly eval outputs two metrics:
1. **Local Retrieval Usability (deterministic, zero cloud cost):**
   - HTTP 200 & valid syntax on `/llms.txt`, `/llms-full.txt`, `/openapi.json`, `/.well-known/agent-card.json`, `/search-index.json`, and region/subject JSON shards.
   - Byte & estimated-token size against budget per endpoint (e.g., task entrypoint ≤ `12 KB`, region/subject shard ≤ `50 KB`).
   - Exact fact-parity check: top-N academy names, IDs, ranks, and addresses in `llms.txt` / JSON shards match `app/assets/data/academies.json` 100%.
   - Simulated agent hops & tokens required to answer each benchmark query (optionally triaged with local Qwen under `parent_daily.py` caps).
2. **External Citation Check (optional, budgeted):**
   - Track whether target queries cite `openedu4u.com`, which URL is cited, and whether the cited fact is accurate. Keep paid API calls at `0` by default until explicitly enabled with a budget env var.

### 4.4 Human Search & Indexing Signals (existing)
Reuse `pipeline/growth/cli.py` (`sync-gsc` + `inventory`):
- GSC impressions, clicks, CTR, average position by page and query.
- Index coverage deltas (`Discovered - currently not indexed` count, currently 73; 404 validation progress, currently 403 pending).

---

## 5. Layer 2 — Objective Function (Composite Fitness Score)

Each 14-day window computes a single normalized **RSI Fitness Score** (0–100) plus hard guardrails:

| Component | Weight | Metric |
| --- | --- | --- |
| **Agent Retrieval** | `40%` | Retrieval-bot hits (`oai_search`, `chatgpt_user`, `claude_search`, `claude_user`, `perplexity`) + unique high-value paths fetched |
| **Citations & AI Referrals** | `35%` | Benchmark citation rate + consented GA4 visits with `ai_source != null` |
| **Agent Usability** | `15%` | Benchmark answer accuracy ÷ (hops × token cost factor); rewards compact shards over monolithic dumps |
| **Human Search Growth** | `10%` | GSC impressions & clicks delta (prevents hurting Google/Naver while tuning for agents) |

**Hard Guardrails (automatic reject if violated):**
- Fact-parity failure between any AI artifact and `academies.json`
- Broken internal link, invalid JSON/OpenAPI, or `MASS_ACADEMY_URL_REMOVAL` violation
- Any drop in `sitemap.xml` valid canonical count caused by a mutation
- `4xx`/`5xx` spike on AI endpoints (> 1% of bot hits)

Note: Until Cloudflare edge telemetry is live (Phase 1), **Agent Retrieval** is marked `unavailable` rather than imputed as `0`, and weights renormalize cleanly over measured signals (consistent with `pipeline/growth/rules.py`'s explicit-uncertainty discipline).

---

## 6. Layer 3 — Bounded Mutation Space

| Tier | Allowed Surfaces | Examples | Approval Mode |
| --- | --- | --- | --- |
| **Tier 1 (Low risk, reversible)** | `pipeline/seo.py` AI artifact templates | Add compact sharded endpoints (`/g/<region>/<subject>.json`, `/a/<id>.json` top-ranked); tighten `llms.txt` routing examples to match real benchmark/GSC queries; clarify `openapi.json` parameter descriptions & examples | Draft PR in Phase 2 → eligible for auto-merge in Phase 3 |
| **Tier 2 (Structural SEO/AEO)** | Static HTML templates in `pipeline/seo.py` | Answer-first summary sentences; `JSON-LD` (`FAQPage`, `Dataset`, `BreadcrumbList`, `dateModified`); internal links from high-crawl hubs to `Discovered - currently not indexed` pages | Draft PR (human merge) |
| **Tier 3 (Forbidden to RSI)** | Core data & policy | Ranking formula/weights, `academies.json` scores, `grade_sources.json` `reviewBy` dates, `robots.txt` bot allow/disallow policy, `supabase/` auth/RLS, `agent.openedu4u.com` | **Never auto-mutated** |

### First 3 high-confidence starter hypotheses
1. **H1 — Shard `/search-index.json`:** Expose compact `/g/<region>/<subject>.json` (≤ 30–50 KB each) and link them prominently in `/llms.txt` and `/openapi.json` so agents stop truncating the `1.35 MB` monolith.
2. **H2 — Query-aligned `llms.txt` task routing:** Add a concise "Common Questions → Exact URL" table mapped directly to top GSC + benchmark queries so retrieval agents hit the exact URL in 1 hop instead of scanning.
3. **H3 — Hub-to-unindexed internal links:** Surface links to the 73 `Discovered - currently not indexed` academy/school pages from relevant `/g/<region>/<subject>.html` pages to lift crawl discovery for both search and AI bots.

---

## 7. Layer 4 — Experiment Ledger & Learning Memory

Track every cycle in a private table (`rsi_experiments` in Supabase) and/or checked-in summary (`pipeline/data/rsi_experiments.json`):

```json
{
  "id": "rsi-2026-12-w1-01",
  "hypothesisId": "H1",
  "tier": 1,
  "changeRef": "commit_or_pr_url",
  "surfaces": ["/g/daechi/math.json", "/llms.txt", "/openapi.json"],
  "baselineWindow": ["2026-12-12", "2026-12-25"],
  "baseline": {
    "retrievalHits": null,
    "aiReferrals": 0,
    "benchmarkAccuracy": 0.72,
    "avgTokensPerQuery": 48000,
    "gscImpressions": 254
  },
  "evalWindow": ["2026-12-26", "2027-01-08"],
  "result": null,
  "verdict": "pending",
  "notes": "Pending 14-day measurement."
}
```

At the end of the 14-day evaluation window:
- **`keep`**: Fitness improved without violating any guardrail → lock in as new baseline and boost similar hypothesis class weight.
- **`revert`**: Fitness regressed or guardrail failed → open revert PR and record failure pattern so future cycles don't retry it.
- **`inconclusive`**: Signal delta within noise band (e.g., low traffic volume) → keep only if it improves deterministic usability (bytes/hops/accuracy), otherwise archive and move to higher-leverage hypothesis.

---

## 8. Safety, Cost, and Governance Controls

1. **Zero silent paid model spend:** Follow [parent_daily.py](../pipeline/edutree/parent_daily.py) discipline — default `cloud_fallback: false`, explicit request/token/time caps, local Qwen for triage where needed.
2. **Existing CI gates mandatory:** Every RSI PR must pass `pytest pipeline/tests`, `node --test pipeline/tests/js/*.test.mjs`, `pipeline/seo.py` inventory + `MASS_ACADEMY_URL_REMOVAL`, and the new `rsi_eval.py` parity + size-budget gate.
3. **One variable group per PR:** At most 1–3 small, non-overlapping experiments per weekly cycle so 14-day attribution stays readable.
4. **Kill switch:** Single env/config flag (`RSI_PAUSED=true`) stops proposal PR generation immediately without affecting nightly collection or deploys.

---

## 9. Phased Rollout Plan

| Phase | Target | Deliverables | Exit Criteria |
| --- | --- | --- | --- |
| **Phase 1 — Observe & Benchmark** | Week 1 | `pipeline/data/rsi_benchmark_queries.json`, `pipeline/growth/rsi_eval.py`, `ai_source` classification in `app/web/analytics.js`, `rsi_experiments.json` ledger, Cloudflare Worker telemetry snippet + `supabase/19_rsi_telemetry.sql` | Baseline usability score & parity check run in CI; edge telemetry recording real bot families in Supabase |
| **Phase 2 — Proposal Engine (Human-in-the-Loop)** | Weeks 2–3 | Weekly GitHub Actions workflow `.github/workflows/rsi-cycle.yml` (runs after `search-growth.yml`), ships H1/H2/H3 as Draft PRs with baseline metrics and rollback plan | 2–3 weekly cycles merged or reverted with clean 14-day ledger verdicts |
| **Phase 3 — Bounded Auto-Apply** | Week 4+ | Pre-approved Tier 1 mutation classes auto-merge on passing gates with automatic 14-day keep/revert PR creation; hypothesis weights updated from ledger history | Sustained positive delta in retrieval-bot hits, benchmark usability, and AI referrals with zero guardrail violations |

---

## 10. Files & Integration Map

| File | Action | Purpose |
| --- | --- | --- |
| `pipeline/data/rsi_benchmark_queries.json` | New | Fixed 40–60 Korean parent query benchmark set |
| `pipeline/growth/rsi_eval.py` | New | Deterministic endpoint health, size/token budget, fact-parity, and retrieval benchmark |
| `pipeline/data/rsi_experiments.json` | New | Versioned experiment ledger & verdict history |
| `supabase/19_rsi_telemetry.sql` | New | Private `rsi_agent_traffic_daily` & `rsi_experiments` tables (service-role write, admin read) |
| `app/web/analytics.js` | Extend | Classify origin-only `document.referrer` into `ai_source` when consented |
| `pipeline/seo.py` | Extend (H1–H3) | Emit lightweight `/g/<region>/<subject>.json` shards, query-aligned `llms.txt` routing, internal links |
| `.github/workflows/rsi-cycle.yml` | New | Weekly RSI diagnose → propose → gate workflow |
| `docs/RSI_AI_TRAFFIC_DESIGN.md` | This doc | Architecture and governance reference |
