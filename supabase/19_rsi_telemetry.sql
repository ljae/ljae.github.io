-- RSI AI-Agent Traffic Telemetry & Experiment Ledger.
-- Apply after 09_admin_review.sql (public.is_admin) and 15_search_growth.sql.
-- Stores ONLY aggregate, zero-PII counts (no IP addresses, cookies, or query strings).
begin;

create table if not exists public.rsi_agent_traffic_daily (
  day date not null,
  bot_family text not null check (bot_family in (
    'oai_search','chatgpt_user','gptbot_train',
    'claude_search','claude_user','claudebot_train',
    'perplexity','perplexity_user',
    'google_ext','applebot_ext','meta_agent','other_agent'
  )),
  path_group text not null check (path_group in (
    'home','robots_txt','llms_txt','llms_full','openapi','agent_card',
    'ranking_hub','region_json','region_md','school_json','school_html',
    'track_html','explore','method','openedu_site','static_asset',
    'search_index','academy_json','academy_html','ranking_html',
    'sitemap','spa_route','other'
  )),
  status_class text not null check (status_class in ('2xx','3xx','4xx','5xx')),
  hits bigint not null default 0 check (hits >= 0),
  bytes_out bigint not null default 0 check (bytes_out >= 0),
  updated_at timestamptz not null default now(),
  primary key (day, bot_family, path_group, status_class)
);

create index if not exists rsi_agent_traffic_day_idx
  on public.rsi_agent_traffic_daily(day desc, bot_family);

-- Idempotent constraint upgrade for existing deployments when path_group taxonomy expands.
do $$
begin
  if exists (
    select 1
    from pg_constraint
    where conrelid = 'public.rsi_agent_traffic_daily'::regclass
      and conname = 'rsi_agent_traffic_daily_path_group_check'
      and pg_get_constraintdef(oid) not like '%spa_route%'
  ) then
    alter table public.rsi_agent_traffic_daily
      drop constraint rsi_agent_traffic_daily_path_group_check;
    alter table public.rsi_agent_traffic_daily
      add constraint rsi_agent_traffic_daily_path_group_check check (path_group in (
        'home','robots_txt','llms_txt','llms_full','openapi','agent_card',
        'ranking_hub','region_json','region_md','school_json','school_html',
        'track_html','explore','method','openedu_site','static_asset',
        'search_index','academy_json','academy_html','ranking_html',
        'sitemap','spa_route','other'
      ));
  end if;
end $$;

create table if not exists public.rsi_experiments (
  id text primary key,
  hypothesis_id text not null,
  title text not null,
  tier int not null check (tier in (1, 2)),
  surfaces jsonb not null default '[]'::jsonb check (jsonb_typeof(surfaces) = 'array'),
  change_ref text,
  baseline_window jsonb,
  baseline jsonb,
  eval_window jsonb,
  result jsonb,
  verdict text not null default 'proposed' check (verdict in (
    'proposed','pending','observing','keep','revert','inconclusive'
  )),
  notes text not null default '',
  updated_at timestamptz not null default now()
);

alter table public.rsi_agent_traffic_daily enable row level security;
alter table public.rsi_experiments enable row level security;

revoke all on public.rsi_agent_traffic_daily, public.rsi_experiments from anon, authenticated;
grant select on public.rsi_agent_traffic_daily, public.rsi_experiments to authenticated;
grant all on public.rsi_agent_traffic_daily, public.rsi_experiments to service_role;

drop policy if exists rsi_agent_traffic_admin_read on public.rsi_agent_traffic_daily;
create policy rsi_agent_traffic_admin_read on public.rsi_agent_traffic_daily
  for select to authenticated using (public.is_admin());

drop policy if exists rsi_experiments_admin_read on public.rsi_experiments;
create policy rsi_experiments_admin_read on public.rsi_experiments
  for select to authenticated using (public.is_admin());

-- Atomic aggregate ingest called only by the Cloudflare Worker (service_role).
create or replace function public.rsi_ingest_agent_traffic(p_rows jsonb)
returns jsonb
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
  v_count int := 0;
begin
  if jsonb_typeof(p_rows) <> 'array' then
    raise exception 'RSI_ROWS_ARRAY_REQUIRED';
  end if;
  if jsonb_array_length(p_rows) > 500 then
    raise exception 'RSI_BATCH_TOO_LARGE';
  end if;

  insert into public.rsi_agent_traffic_daily (day, bot_family, path_group, status_class, hits, bytes_out, updated_at)
  select
    (r->>'day')::date,
    r->>'bot_family',
    r->>'path_group',
    r->>'status_class',
    greatest(0, (r->>'hits')::bigint),
    greatest(0, coalesce((r->>'bytes_out')::bigint, 0)),
    now()
  from jsonb_array_elements(p_rows) as r
  on conflict (day, bot_family, path_group, status_class)
  do update set
    hits = public.rsi_agent_traffic_daily.hits + excluded.hits,
    bytes_out = public.rsi_agent_traffic_daily.bytes_out + excluded.bytes_out,
    updated_at = now();

  get diagnostics v_count = row_count;
  return jsonb_build_object('upserted', v_count);
end;
$$;

revoke all on function public.rsi_ingest_agent_traffic(jsonb) from public, anon, authenticated;
grant execute on function public.rsi_ingest_agent_traffic(jsonb) to service_role;

commit;
