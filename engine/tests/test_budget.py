from sma import budget
from sma.config.schema import AppConfig


def test_month_spend_filters_channel_and_month(conn):
    conn.execute("insert into platform(key,name) values ('t','T')")
    conn.execute("insert into account(platform_id, handle) values (1,'a')")
    conn.execute("insert into channel(account_id, name) values (1,'c')")
    conn.execute("insert into cost_entry(channel_id, provider, usd) values (1, 'x', 2)")
    conn.execute("insert into cost_entry(channel_id, provider, usd) values (null, 'x', 3)")
    conn.execute("insert into cost_entry(channel_id, provider, usd, ts) values (1, 'x', 100, '2000-01-01 00:00:00')")
    assert budget.month_spend(conn, 1) == 2
    assert budget.month_spend(conn, None) == 5


def test_check_against_cap(conn):
    cfg = AppConfig.model_validate({"budget": {"monthly_cap_usd": 4}})
    assert budget.check(conn, cfg, None)
    conn.execute("insert into cost_entry(provider, usd) values ('x', 4)")
    assert not budget.check(conn, cfg, None)
