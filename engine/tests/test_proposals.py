import json

import pytest

from sma.config.store import ConfigStore
from sma.improve import proposals as pr


@pytest.fixture
def ch(conn):
    p = conn.execute("insert into platform(key, name) values ('tiktok','TikTok')").lastrowid
    a = conn.execute("insert into account(platform_id, handle) values (?, 'why')", (p,)).lastrowid
    return conn.execute("insert into channel(account_id, name, playbook_md) values (?, 'Why?', 'old lesson')", (a,)).lastrowid


def test_apply_then_revert_restores_config_and_playbook(conn, ch):
    store = ConfigStore(conn)
    store.set("channel", ch, "video.max_seconds", 80)
    pid = pr.soft(conn, ch, "Shorter videos", "watch time drops after 50 s",
                  [{"key": "video.max_seconds", "value": 55, "reason": "r"}, {"key": "video.music", "value": False, "reason": "r"}],
                  "new lesson")
    row = conn.execute("select * from proposal where id=?", (pid,)).fetchone()
    assert row["kind"] == "soft" and row["status"] == "pending" and row["channel_id"] == ch
    assert "-old lesson" in row["diff"] and "+new lesson" in row["diff"] and "video.max_seconds: 80 → 55" in row["diff"]
    pr.apply_soft(conn, store, pid)
    cfg = store.resolve(channel_id=ch).values
    assert cfg.video.max_seconds == 55 and cfg.video.music is False
    assert conn.execute("select playbook_md from channel where id=?", (ch,)).fetchone()[0] == "new lesson"
    row = conn.execute("select status, applied_at from proposal where id=?", (pid,)).fetchone()
    assert row["status"] == "applied" and row["applied_at"]
    pr.revert(conn, store, pid)
    cfg = store.resolve(channel_id=ch).values
    assert cfg.video.max_seconds == 80 and cfg.video.music is True and "music" not in store.layer("channel", ch).get("video", {})
    assert conn.execute("select playbook_md from channel where id=?", (ch,)).fetchone()[0] == "old lesson"
    assert conn.execute("select status from proposal where id=?", (pid,)).fetchone()[0] == "reverted"


def test_unknown_key_and_bad_value_are_dropped(conn, ch):
    kept, dropped = pr.validate_changes(ConfigStore(conn), ch, [
        {"key": "autonomy.publish_mode", "value": "auto", "reason": "r"},
        {"key": "video.max_seconds", "value": 2, "reason": "r"},
        {"key": "video.tts_rate", "value": "+4%", "reason": "r"}])
    assert [c["key"] for c in kept] == ["video.tts_rate"]
    assert [c["key"] for c in dropped] == ["autonomy.publish_mode", "video.max_seconds"]
    assert ConfigStore(conn).layer("channel", ch) == {}  # checking writes nothing


def test_reject_and_wrong_state_raise(conn, ch):
    store = ConfigStore(conn)
    pid = pr.soft(conn, ch, "t", "s", [], "x")
    with pytest.raises(ValueError):
        pr.revert(conn, store, pid)
    pr.reject(conn, pid)
    assert conn.execute("select status from proposal where id=?", (pid,)).fetchone()[0] == "rejected"
    with pytest.raises(ValueError):
        pr.apply_soft(conn, store, pid)
    with pytest.raises(ValueError):
        pr.reject(conn, pid)


def test_a_change_that_no_longer_fits_applies_nothing(conn, ch):
    store = ConfigStore(conn)
    pid = pr.soft(conn, ch, "t", "s", [{"key": "video.music", "value": False, "reason": "r"}], "new lesson")
    conn.execute("update proposal set payload_json=? where id=?", (json.dumps(
        {"changes": [{"key": "video.music", "value": False}, {"key": "video.max_seconds", "value": 2}], "playbook": "new lesson"}), pid))
    with pytest.raises(ValueError, match="max_seconds"):
        pr.apply_soft(conn, store, pid)
    assert store.resolve(channel_id=ch).values.video.music is True
    assert conn.execute("select playbook_md from channel where id=?", (ch,)).fetchone()[0] == "old lesson"
    assert conn.execute("select status from proposal where id=?", (pid,)).fetchone()[0] == "pending"
