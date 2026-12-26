from sma.improve import state


def cols(conn, table):
    return {r[1] for r in conn.execute(f"pragma table_info({table})")}


def test_migration_7_adds_the_columns(conn):
    assert conn.execute("pragma user_version").fetchone()[0] >= 7
    assert {"dimension", "min_per_variant", "finished_at"} <= cols(conn, "experiment")
    assert {"channel_id", "payload_json", "test_output", "error", "base_commit", "merged_commit", "applied_at",
            "updated_at"} <= cols(conn, "proposal")
    assert {"name", "value", "updated_at"} <= cols(conn, "service_state")


def test_state_round_trip(conn):
    assert state.get(conn, "learn:1") is None
    state.put(conn, "learn:1", "2026-12-26")
    state.put(conn, "learn:1", "2026-12-27")
    assert state.get(conn, "learn:1") == "2026-12-27"
