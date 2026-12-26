-- Accounts on other platforms that a channel's videos also go to (its own account is channel.account_id).
alter table channel add column also_post_to_json text not null default '[]';
