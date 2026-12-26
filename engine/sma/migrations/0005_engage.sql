alter table metric_snapshot add column account_id integer references account(id);
alter table metric_snapshot add column milestone text;
alter table metric_snapshot add column age_hours real;
alter table metric_snapshot add column avg_view_s real;
create unique index metric_post_milestone on metric_snapshot(post_id, milestone) where post_id is not null;
create unique index metric_account_day on metric_snapshot(account_id, milestone) where post_id is null;

create table comment (
  id integer primary key, account_id integer not null references account(id), post_id integer references post(id),
  platform_comment_id text not null, platform_post_id text not null, author_id text, author_name text not null default '',
  text text not null, published_at text, parent_id text, reply_text text, reply_id text,
  status text not null default 'new', error text, send_after text, created_at text default current_timestamp,
  sent_at text, unique(account_id, platform_comment_id));

create table notification (
  id integer primary key, kind text not null, text text not null, channels_json text not null default '[]',
  created_at text default current_timestamp);
alter table account add column quota_json text not null default '{}';
alter table account add column platform_user_id text;
