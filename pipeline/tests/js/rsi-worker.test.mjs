import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import worker, {
  classifyBot,
  classifyPath,
  botCanonicalRedirect,
  statusClass,
} from '../../../infra/cloudflare/rsi-telemetry-worker.js';

const SQL = readFileSync(new URL('../../../supabase/19_rsi_telemetry.sql', import.meta.url), 'utf8');
const ALLOWED_PATH_GROUPS = new Set(
  [...SQL.match(/path_group in \(([\s\S]*?)\)\)/)[1].matchAll(/'([a-z_]+)'/g)].map(m => m[1]),
);

test('every classified path group exists in supabase/19_rsi_telemetry.sql CHECK constraint', () => {
  const samplePaths = [
    ['/', 'home'],
    ['/index.html', 'home'],
    ['/robots.txt', 'robots_txt'],
    ['/llms.txt', 'llms_txt'],
    ['/llms-full.txt', 'llms_full'],
    ['/openapi.json', 'openapi'],
    ['/.well-known/agent-card.json', 'agent_card'],
    ['/.well-known/api-catalog', 'agent_card'],
    ['/search-index.json', 'search_index'],
    ['/g/daechi/search-index.json', 'search_index'],
    ['/sitemap.xml', 'sitemap'],
    ['/method.html', 'method'],
    ['/method.md', 'method'],
    ['/method', 'method'],
    ['/ranking', 'ranking_hub'],
    ['/ranking/', 'ranking_hub'],
    ['/ranking/index.json', 'ranking_hub'],
    ['/explore/', 'explore'],
    ['/browse/', 'explore'],
    ['/calendar/', 'explore'],
    ['/calendar/index.json', 'explore'],
    ['/openedu/', 'openedu_site'],
    ['/privacy/', 'openedu_site'],
    ['/g/daechi/schools.json', 'school_json'],
    ['/s/index.json', 'school_json'],
    ['/g/daechi.json', 'region_json'],
    ['/g/daechi/math.json', 'region_json'],
    ['/g/daechi/math.md', 'region_md'],
    ['/g/daechi.html', 'ranking_html'],
    ['/g/daechi/math.html', 'ranking_html'],
    ['/g/daechi/math', 'ranking_html'],
    ['/a/14212.json', 'academy_json'],
    ['/a/14212.md', 'academy_json'],
    ['/a/14212.html', 'academy_html'],
    ['/a/14212', 'academy_html'],
    ['/s/7010123.html', 'school_html'],
    ['/t/math_elem_low.html', 'track_html'],
    ['/t/english_high.html', 'track_html'],
    ['/t/index.json', 'track_html'],
    ['/academy/14212', 'spa_route'],
    ['/rank', 'spa_route'],
    ['/compare', 'spa_route'],
    ['/map', 'spa_route'],
    ['/assets/AssetManifest.bin', 'static_asset'],
    ['/assets/NOTICES', 'static_asset'],
    ['/canvaskit/skwasm.js.symbols', 'static_asset'],
    ['/main.dart.js', 'static_asset'],
  ];

  for (const [pathname, expected] of samplePaths) {
    const actual = classifyPath(pathname);
    assert.equal(actual, expected, `unexpected path_group for ${pathname}`);
    assert.ok(ALLOWED_PATH_GROUPS.has(actual), `${actual} missing from SQL CHECK constraint`);
  }
});

test('classifyBot separates retrieval and training agents from browsers', () => {
  assert.equal(classifyBot('Mozilla/5.0 (compatible; OAI-SearchBot/1.0)'), 'oai_search');
  assert.equal(classifyBot('Mozilla/5.0 ChatGPT-User/1.0'), 'chatgpt_user');
  assert.equal(classifyBot('Mozilla/5.0 GPTBot/1.2'), 'gptbot_train');
  assert.equal(classifyBot('Claude-SearchBot/1.0'), 'claude_search');
  assert.equal(classifyBot('PerplexityBot/1.0'), 'perplexity');
  assert.equal(classifyBot('Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36'), null);
  assert.equal(statusClass(200), '2xx');
  assert.equal(statusClass(301), '3xx');
  assert.equal(statusClass(404), '4xx');
  assert.equal(statusClass(502), '5xx');
});

test('worker counts streamed bytes when Content-Length header is omitted', async () => {
  const originalFetch = globalThis.fetch;
  const supabasePayloads = [];
  const htmlPayload = '<h1>생각하는황소 대치</h1><p>트리스코어 및 후기 근거</p>';
  const expectedBytes = new TextEncoder().encode(htmlPayload).byteLength;

  globalThis.fetch = async (input, init) => {
    const url = typeof input === 'string' ? input : input.url;
    if (url.includes('/rest/v1/rpc/rsi_ingest_agent_traffic')) {
      supabasePayloads.push(JSON.parse(init.body));
      return new Response('{"upserted":1}', {status: 200});
    }
    // Simulated HTTP/2 compressed response without Content-Length header
    return new Response(htmlPayload, {
      status: 200,
      headers: {'content-type': 'text/html; charset=utf-8'},
    });
  };

  try {
    const pending = [];
    const ctx = {waitUntil: p => pending.push(p)};
    const env = {SUPABASE_URL: 'https://example.supabase.co', SUPABASE_SERVICE_KEY: 'svc-key'};
    const req = new Request('https://openedu4u.com/a/3000035580.html', {
      headers: {'user-agent': 'Mozilla/5.0 ChatGPT-User/1.0'},
    });
    const res = await worker.fetch(req, env, ctx);
    assert.equal(res.status, 200);
    assert.equal(await res.text(), htmlPayload);
    await Promise.all(pending);

    assert.equal(supabasePayloads.length, 1);
    const row = supabasePayloads[0].p_rows[0];
    assert.equal(row.bot_family, 'chatgpt_user');
    assert.equal(row.path_group, 'academy_html');
    assert.equal(row.status_class, '2xx');
    assert.equal(row.bytes_out, expectedBytes);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('worker redirects AI bots away from hashless SPA 404s while leaving browsers untouched', async () => {
  assert.equal(
    botCanonicalRedirect(new URL('https://openedu4u.com/academy/14212')),
    'https://openedu4u.com/a/14212.html',
  );
  assert.equal(
    botCanonicalRedirect(new URL('https://openedu4u.com/rank')),
    'https://openedu4u.com/ranking/',
  );

  const originalFetch = globalThis.fetch;
  const calls = [];
  globalThis.fetch = async (input, init) => {
    const url = typeof input === 'string' ? input : input.url;
    calls.push({url, init});
    return new Response('spa-404-forwarder', {status: 404});
  };

  try {
    const pending = [];
    const ctx = {waitUntil: p => pending.push(p)};
    const env = {SUPABASE_URL: 'https://example.supabase.co', SUPABASE_SERVICE_KEY: 'svc-key'};

    // Human browser passes straight to origin 404.html SPA forwarder with zero telemetry calls.
    const humanRes = await worker.fetch(
      new Request('https://openedu4u.com/academy/14212', {headers: {'user-agent': 'Mozilla/5.0 Safari/605.1'}}),
      env,
      ctx,
    );
    assert.equal(humanRes.status, 404);
    assert.equal(calls.length, 1);

    // AI bot receives 301 canonical redirect to /a/14212.html instead of a dead 404.
    const botRes = await worker.fetch(
      new Request('https://openedu4u.com/academy/14212', {headers: {'user-agent': 'ChatGPT-User/1.0'}}),
      env,
      ctx,
    );
    await Promise.all(pending);
    assert.equal(botRes.status, 301);
    assert.equal(botRes.headers.get('Location'), 'https://openedu4u.com/a/14212.html');
    const telemetryCall = calls.find(c => c.url.includes('rsi_ingest_agent_traffic'));
    assert.ok(telemetryCall);
    const row = JSON.parse(telemetryCall.init.body).p_rows[0];
    assert.equal(row.path_group, 'spa_route');
    assert.equal(row.status_class, '3xx');
  } finally {
    globalThis.fetch = originalFetch;
  }
});
