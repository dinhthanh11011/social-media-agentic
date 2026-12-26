import sqlite3

import pytest

from sma import db, paths

TABLES = {
    "platform", "account", "channel", "config_layer", "workflow", "run", "step_run", "step_log",
    "artifact", "cost_entry", "event_log", "content", "post", "metric_snapshot", "trend_item",
    "experiment", "proposal",
}


@pytest.fixture
def conn():
    c = db.connect(paths.db_path())
    yield c
    c.close()


def test_migrate_creates_tables(conn):
    db.migrate(conn)
    names = {r["name"] for r in conn.execute("select name from sqlite_master where type='table'")}
    assert TABLES <= names


def test_migrate_idempotent(conn):
    v1 = db.migrate(conn)
    v2 = db.migrate(conn)
    assert v1 == v2 >= 1


def test_wal_and_fk(conn):
    db.migrate(conn)
    assert conn.execute("pragma journal_mode").fetchone()[0] == "wal"
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("insert into channel(account_id, name, topic) values (999, 'x', 'y')")
