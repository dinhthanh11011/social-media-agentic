-- One count per Google Cloud project (every YouTube account here shares the one OAuth client and its daily quota).
create table quota_day (name text primary key, day text not null, units integer not null default 0);
