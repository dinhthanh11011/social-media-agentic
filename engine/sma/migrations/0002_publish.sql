-- Phase 3: review, calendar and publishing.
alter table content add column qc_score real;
alter table content add column qc_issues_json text not null default '[]';
alter table content add column credits_json text not null default '[]';
alter table content add column videos_json text not null default '{}';
alter table content add column youtube_description text not null default '';
alter table content add column review_note text not null default '';
alter table post add column adapter text not null default 'folder';
alter table post add column format text not null default '9x16';
alter table post add column caption text not null default '';
alter table post add column error text;
alter table post add column attempts integer not null default 0;
create unique index post_once on post(content_id, account_id);
