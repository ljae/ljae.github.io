# Cloudflare Worker — AI-Agent Telemetry Setup

Zero-PII edge telemetry for `openedu4u.com` that logs daily aggregate AI bot counts (`OAI-SearchBot`, `ChatGPT-User`, `Claude-SearchBot`, `PerplexityBot`, etc.) to Supabase `public.rsi_agent_traffic_daily`.

## 1. Apply the Supabase migration
Run [supabase/19_rsi_telemetry.sql](../../supabase/19_rsi_telemetry.sql) in the Supabase SQL Editor (after `09_admin_review.sql` and `15_search_growth.sql`).

## 2. Put `openedu4u.com` behind Cloudflare (Free tier)
1. Add `openedu4u.com` to Cloudflare and switch the domain nameservers to Cloudflare.
2. Keep the existing DNS records pointing to GitHub Pages with the orange cloud (**Proxied**) enabled.
3. Set SSL/TLS mode to **Full (strict)**.

## 3. Deploy the Worker
```bash
cd infra/cloudflare
npx wrangler init --yes --no-git   # skip if you already have wrangler.toml
npx wrangler secret put SUPABASE_URL
npx wrangler secret put SUPABASE_SERVICE_KEY
npx wrangler deploy rsi-telemetry-worker.js --name openedu-rsi-telemetry
```
Bind the Worker route to `openedu4u.com/*` in the Cloudflare dashboard (Workers & Pages → Routes).

## 4. Privacy & Safety Notes
- Stores **only** `(day, bot_family, path_group, status_class, hits, bytes_out)`.
- No IP addresses, cookies, query strings, or full `User-Agent` headers are stored.
- Human browser requests are returned untouched with zero Supabase calls.
- Bot telemetry uses `ctx.waitUntil(...)` and swallows errors so origin traffic is never blocked.
