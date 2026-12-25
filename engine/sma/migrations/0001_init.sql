create table platform (
  id integer primary key, key text unique not null, name text not null,
  created_at text default current_timestamp);
create table account (
  id integer primary key, platform_id integer not null references platform(id),
  handle text not null, display_name text not null default '', profile_dir text,
  proxy text, health text not null default 'unknown', created_at text default current_timestamp);
create table channel (
  id integer primary key, account_id integer not null references account(id),
  name text not null, topic text not null default '', persona_json text not null default '{}',
  brand_json text not null default '{}', playbook_md text not null default '',
  active integer not null default 1, created_at text default current_timestamp);
create table config_layer (
  id integer primary key, scope text not null check (scope in ('global','platform','account','channel')),
  scope_id integer, data_json text not null default '{}', updated_at text default current_timestamp,
  created_at text default current_timestamp);
create unique index config_layer_scope on config_layer(scope, ifnull(scope_id, -1));
create table workflow (
  id integer primary key, name text not null, version integer not null, yaml text not null,
  is_current integer not null default 0, created_at text default current_timestamp,
  unique(name, version));
create table run (
  id integer primary key, workflow_id integer not null references workflow(id),
  channel_id integer references channel(id), status text not null, params_json text not null default '{}',
  current_step text, progress real not null default 0, error text, retry_at text,
  started_at text, finished_at text, created_at text default current_timestamp);
create table step_run (
  id integer primary key, run_id integer not null references run(id), step_id text not null,
  type text not null, status text not null, progress real not null default 0, message text not null default '',
  input_json text, output_json text, error text, attempts integer not null default 0, retry_at text,
  started_at text, finished_at text, created_at text default current_timestamp, unique(run_id, step_id));
create table step_log (
  id integer primary key, step_run_id integer not null references step_run(id),
  ts text default current_timestamp, line text not null);
create table artifact (
  id integer primary key, run_id integer not null references run(id),
  step_run_id integer references step_run(id),
  kind text not null check (kind in ('text','json','image','audio','video','dir','other')),
  label text not null default '', path text not null, created_at text default current_timestamp);
create table cost_entry (
  id integer primary key, run_id integer references run(id), channel_id integer references channel(id),
  provider text not null, units real not null default 0, usd real not null default 0,
  ts text default current_timestamp);
create table event_log (
  id integer primary key, ts text default current_timestamp, type text not null, payload_json text not null);
create table content (
  id integer primary key, channel_id integer not null references channel(id), run_id integer references run(id),
  topic text not null default '', title text not null default '', script_json text, video_path text,
  caption text, hashtags_json text, status text not null default 'draft', ai_label integer not null default 1,
  created_at text default current_timestamp);
create table post (
  id integer primary key, content_id integer not null references content(id),
  account_id integer not null references account(id), platform_post_id text, url text,
  status text not null default 'scheduled', scheduled_at text, posted_at text, products_json text,
  ai_label integer not null default 1, created_at text default current_timestamp);
create table metric_snapshot (
  id integer primary key, post_id integer references post(id), channel_id integer references channel(id),
  ts text default current_timestamp, views integer, likes integer, comments integer, shares integer,
  followers integer, watch_time_s real, data_json text);
create table trend_item (
  id integer primary key, source text not null, country text not null, title text not null, url text,
  score real, data_json text, fetched_at text default current_timestamp);
create table experiment (
  id integer primary key, channel_id integer references channel(id), name text not null,
  variants_json text not null default '[]', status text not null default 'running', result_json text,
  created_at text default current_timestamp);
create table proposal (
  id integer primary key, kind text not null check (kind in ('soft','skill','code')), title text not null,
  summary text not null default '', diff text, branch text, status text not null default 'pending',
  source_json text, created_at text default current_timestamp);
