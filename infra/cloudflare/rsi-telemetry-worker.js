/**
 * Cloudflare Worker: Zero-PII AI-agent & crawler telemetry for openedu4u.com.
 *
 * Proxies requests transparently to origin (GitHub Pages) and aggregates daily
 * counts of AI retrieval/training bots per path group into Supabase via
 * POST /rest/v1/rpc/rsi_ingest_agent_traffic.
 *
 * Never stores IP addresses, cookies, query strings, or full User-Agent headers.
 * Never blocks or modifies the response returned to visitors or bots.
 */

const BOT_RULES = [
  ['oai-searchbot', 'oai_search'],
  ['chatgpt-user', 'chatgpt_user'],
  ['gptbot', 'gptbot_train'],
  ['claude-searchbot', 'claude_search'],
  ['claude-user', 'claude_user'],
  ['claudebot', 'claudebot_train'],
  ['perplexity-user', 'perplexity_user'],
  ['perplexitybot', 'perplexity'],
  ['google-extended', 'google_ext'],
  ['applebot-extended', 'applebot_ext'],
  ['meta-externalagent', 'meta_agent'],
  ['meta-externalfetcher', 'meta_agent'],
  ['duckassistbot', 'other_agent'],
  ['mistralai-user', 'other_agent'],
  ['youbot', 'other_agent'],
  ['amazonbot', 'other_agent'],
  ['ccbot', 'other_agent'],
];

function classifyBot(userAgent) {
  const ua = (userAgent || '').toLowerCase();
  for (const [needle, family] of BOT_RULES) {
    if (ua.includes(needle)) return family;
  }
  return null;
}

function classifyPath(pathname) {
  if (pathname === '/' || pathname === '/index.html') return 'home';
  if (pathname === '/robots.txt') return 'robots_txt';
  if (pathname === '/llms.txt') return 'llms_txt';
  if (pathname === '/llms-full.txt') return 'llms_full';
  if (pathname === '/openapi.json') return 'openapi';
  if (pathname === '/.well-known/agent-card.json') return 'agent_card';
  if (pathname === '/search-index.json') return 'search_index';
  if (pathname === '/sitemap.xml') return 'sitemap';
  if (pathname === '/method.html') return 'method';
  if (pathname.startsWith('/ranking/')) return 'ranking_hub';
  if (pathname.startsWith('/explore')) return 'explore';
  if (pathname.startsWith('/openedu')) return 'openedu_site';
  if (/^\/g\/[a-z]+\/schools\.(json|md)$/.test(pathname)) return 'school_json';
  if (/^\/g\/[a-z]+(\/[a-z]+)?\.json$/.test(pathname)) return 'region_json';
  if (/^\/g\/[a-z]+(\/[a-z]+)?\.md$/.test(pathname)) return 'region_md';
  if (/^\/g\/[a-z]+(\/[a-z]+)?\.html$/.test(pathname)) return 'ranking_html';
  if (/^\/a\/\d+\.json$/.test(pathname)) return 'academy_json';
  if (/^\/a\/\d+\.html$/.test(pathname)) return 'academy_html';
  if (/^\/s\/\d+\.html$/.test(pathname) || pathname === '/s/index.json') return 'school_html';
  if (/^\/t\/[a-z0-9-]+\.html$/.test(pathname)) return 'track_html';
  if (/\.(css|js|png|jpg|jpeg|webp|svg|ico|woff2?|wasm|json|txt)$/i.test(pathname)) return 'static_asset';
  return 'other';
}

function statusClass(status) {
  if (status >= 500) return '5xx';
  if (status >= 400) return '4xx';
  if (status >= 300) return '3xx';
  return '2xx';
}

async function flushBucket(env, row) {
  if (!env.SUPABASE_URL || !env.SUPABASE_SERVICE_KEY) return;
  try {
    await fetch(`${env.SUPABASE_URL.replace(/\/$/, '')}/rest/v1/rpc/rsi_ingest_agent_traffic`, {
      method: 'POST',
      headers: {
        apikey: env.SUPABASE_SERVICE_KEY,
        Authorization: `Bearer ${env.SUPABASE_SERVICE_KEY}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ p_rows: [row] }),
    });
  } catch (_) {
    // Telemetry must never affect origin serving.
  }
}

export default {
  async fetch(request, env, ctx) {
    const response = await fetch(request);
    const botFamily = classifyBot(request.headers.get('user-agent'));
    if (!botFamily) return response;

    const url = new URL(request.url);
    const bytesOut = Number(response.headers.get('content-length') || '0') || 0;
    const row = {
      day: new Date().toISOString().slice(0, 10),
      bot_family: botFamily,
      path_group: classifyPath(url.pathname),
      status_class: statusClass(response.status),
      hits: 1,
      bytes_out: bytesOut,
    };
    ctx.waitUntil(flushBucket(env, row));
    return response;
  },
};
