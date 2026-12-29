/**
 * Cloudflare Worker: Zero-PII AI-agent & crawler telemetry for openedu4u.com.
 *
 * Proxies human browser requests transparently to origin (GitHub Pages) with zero
 * telemetry calls. For known AI retrieval/training bots, aggregates daily zero-PII
 * counts per path group into Supabase via POST /rest/v1/rpc/rsi_ingest_agent_traffic,
 * streams chunk byte counts when Content-Length is omitted, and redirects hashless
 * SPA aliases (/academy/{id}, /rank) to canonical static HTML so non-JS agents do
 * not hit dead 404 pages.
 *
 * Never stores IP addresses, cookies, query strings, or full User-Agent headers.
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

export function classifyBot(userAgent) {
  const ua = (userAgent || '').toLowerCase();
  for (const [needle, family] of BOT_RULES) {
    if (ua.includes(needle)) return family;
  }
  return null;
}

export function classifyPath(pathname) {
  if (pathname === '/' || pathname === '/index.html') return 'home';
  if (pathname === '/robots.txt') return 'robots_txt';
  if (pathname === '/llms.txt') return 'llms_txt';
  if (pathname === '/llms-full.txt') return 'llms_full';
  if (pathname === '/openapi.json') return 'openapi';
  if (pathname === '/.well-known/agent-card.json' || pathname.startsWith('/.well-known/')) return 'agent_card';
  if (pathname === '/search-index.json' || /^\/g\/[a-z]+\/search-index\.json$/.test(pathname)) return 'search_index';
  if (pathname === '/sitemap.xml') return 'sitemap';
  if (/^\/method(?:\.(?:html|md))?\/?$/.test(pathname)) return 'method';
  if (pathname === '/ranking' || pathname.startsWith('/ranking/')) return 'ranking_hub';
  if (
    pathname === '/explore' || pathname.startsWith('/explore/') ||
    pathname === '/browse' || pathname.startsWith('/browse/') ||
    pathname === '/calendar' || pathname.startsWith('/calendar/')
  ) return 'explore';
  if (
    pathname === '/openedu' || pathname.startsWith('/openedu/') ||
    pathname === '/privacy' || pathname.startsWith('/privacy/')
  ) return 'openedu_site';
  if (/^\/g\/[a-z]+\/schools\.(?:json|md)$/.test(pathname) || pathname === '/s/index.json') return 'school_json';
  if (/^\/g\/[a-z]+(?:\/[a-z]+)?\.json$/.test(pathname)) return 'region_json';
  if (/^\/g\/[a-z]+(?:\/[a-z]+)?\.md$/.test(pathname)) return 'region_md';
  if (/^\/g\/[a-z]+(?:\/[a-z]+)?(?:\.html)?\/?$/.test(pathname)) return 'ranking_html';
  if (/^\/a\/\d+\.(?:json|md)$/.test(pathname)) return 'academy_json';
  if (/^\/a\/\d+(?:\.html)?\/?$/.test(pathname)) return 'academy_html';
  if (/^\/s\/[a-z0-9_-]+(?:\.html)?\/?$/i.test(pathname)) return 'school_html';
  if (/^\/t\/[a-z0-9_-]+(?:\.(?:html|json|md))?\/?$/.test(pathname)) return 'track_html';
  if (
    /^\/academy(?:\/.*)?$/.test(pathname) ||
    /^\/(?:rank|map|tree|board|compare|feedback|tell|sources)(?:\/.*)?$/.test(pathname)
  ) return 'spa_route';
  if (
    pathname.startsWith('/assets/') ||
    pathname.startsWith('/canvaskit/') ||
    pathname.startsWith('/icons/') ||
    /\.(?:css|js|mjs|png|jpg|jpeg|webp|svg|ico|woff2?|ttf|otf|wasm|bin|symbols|frag|json|txt|xml)$/i.test(pathname)
  ) return 'static_asset';
  return 'other';
}

export function statusClass(status) {
  if (status >= 500) return '5xx';
  if (status >= 400) return '4xx';
  if (status >= 300) return '3xx';
  return '2xx';
}

export function botCanonicalRedirect(url) {
  const academyMatch = /^\/academy\/(\d+)\/?$/.exec(url.pathname);
  if (academyMatch) return `${url.origin}/a/${academyMatch[1]}.html`;
  if (/^\/rank\/?$/.test(url.pathname)) return `${url.origin}/ranking/`;
  return null;
}

async function countStreamBytes(clone) {
  if (!clone || !clone.body) return 0;
  let total = 0;
  try {
    for await (const chunk of clone.body) {
      total += chunk ? (chunk.byteLength ?? chunk.length ?? 0) : 0;
    }
  } catch (_) {
    // Ignore interrupted streams; keep partial or zero count.
  }
  return total;
}

async function flushBucket(env, row) {
  if (!env || !env.SUPABASE_URL || !env.SUPABASE_SERVICE_KEY) return;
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
    const botFamily = classifyBot(request.headers.get('user-agent'));
    if (!botFamily) return fetch(request);

    const url = new URL(request.url);
    const day = new Date().toISOString().slice(0, 10);
    const pathGroup = classifyPath(url.pathname);

    if (request.method === 'GET' || request.method === 'HEAD') {
      const redirectTarget = botCanonicalRedirect(url);
      if (redirectTarget) {
        ctx.waitUntil(flushBucket(env, {
          day,
          bot_family: botFamily,
          path_group: pathGroup,
          status_class: '3xx',
          hits: 1,
          bytes_out: 0,
        }));
        return new Response(null, {
          status: 301,
          headers: {
            Location: redirectTarget,
            'Cache-Control': 'public, max-age=3600',
          },
        });
      }
    }

    const response = await fetch(request);
    const headerBytes = Number(response.headers.get('content-length') || '0') || 0;
    const shouldStreamCount = headerBytes === 0 && request.method !== 'HEAD' && Boolean(response.body);
    const clone = shouldStreamCount ? response.clone() : null;

    ctx.waitUntil((async () => {
      const bytesOut = headerBytes > 0 ? headerBytes : await countStreamBytes(clone);
      await flushBucket(env, {
        day,
        bot_family: botFamily,
        path_group: pathGroup,
        status_class: statusClass(response.status),
        hits: 1,
        bytes_out: bytesOut,
      });
    })());
    return response;
  },
};
