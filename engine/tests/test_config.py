import pytest

from sma import db, paths
from sma.config.store import ConfigError, ConfigStore


@pytest.fixture
def env():
    conn = db.connect(paths.db_path())
    db.migrate(conn)
    conn.execute("insert into platform(key, name) values ('tiktok', 'TikTok')")
    conn.execute("insert into account(platform_id, handle) values (1, 'a1')")
    conn.execute("insert into channel(account_id, name) values (1, 'c1')")
    conn.execute("insert into channel(account_id, name) values (1, 'c2')")
    return conn, ConfigStore(conn)


def test_default_when_no_layers(env):
    _, store = env
    r = store.resolve()
    assert r.values.video.min_seconds == 60
    assert r.source["video.min_seconds"] == "default"
    assert r.values.content.language == "en"


def test_channel_overrides_global(env):
    _, store = env
    store.set("global", None, "cadence.videos", 2)
    store.set("channel", 1, "cadence.videos", 3)
    r1 = store.resolve(channel_id=1)
    assert r1.values.cadence.videos == 3 and r1.source["cadence.videos"] == "channel"
    r2 = store.resolve(channel_id=2)
    assert r2.values.cadence.videos == 2 and r2.source["cadence.videos"] == "global"


def test_account_and_platform_chain(env):
    _, store = env
    store.set("platform", 1, "video.max_seconds", 80)
    store.set("account", 1, "cadence.days", 2)
    r = store.resolve(channel_id=1)
    assert r.values.video.max_seconds == 80 and r.source["video.max_seconds"] == "platform"
    assert r.values.cadence.days == 2 and r.source["cadence.days"] == "account"


def test_set_rejects_invalid_value(env):
    _, store = env
    with pytest.raises(ConfigError) as e:
        store.set("channel", 1, "cadence.videos", "abc")
    assert e.value.key == "cadence.videos"
    assert store.layer("channel", 1) == {}


def test_ai_label_cannot_be_false(env):
    _, store = env
    with pytest.raises(ConfigError):
        store.set("global", None, "publishing.ai_label", False)


def test_unknown_key_rejected(env):
    _, store = env
    with pytest.raises(ConfigError):
        store.set("global", None, "video.nope", 1)


def test_unset_restores_inheritance(env):
    _, store = env
    store.set("global", None, "cadence.videos", 2)
    store.set("channel", 1, "cadence.videos", 5)
    store.unset("channel", 1, "cadence.videos")
    r = store.resolve(channel_id=1)
    assert r.values.cadence.videos == 2 and r.source["cadence.videos"] == "global"


def test_language_per_channel(env):
    _, store = env
    store.set("channel", 2, "content.language", "vi")
    assert store.resolve(channel_id=2).values.content.language == "vi"
    assert store.resolve(channel_id=1).values.content.language == "en"


def test_dict_leaf_override_merges(env):
    _, store = env
    store.set("channel", 1, "video.voice.vi", "vi-VN-NamMinhNeural")
    v = store.resolve(channel_id=1).values.video.voice
    assert v["vi"] == "vi-VN-NamMinhNeural" and v["en"] == "en-US-AndrewNeural"


def test_unknown_timezone_is_refused():
    import pytest
    from pydantic import ValidationError
    from sma.config.schema import Cadence
    with pytest.raises(ValidationError):
        Cadence(timezone="Mars/Olympus")
    assert Cadence(timezone="Asia/Ho_Chi_Minh").timezone == "Asia/Ho_Chi_Minh"
