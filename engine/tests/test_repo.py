from sma import repo


def test_create_channel_roundtrip(conn):
    p = repo.ensure_platform(conn, "tiktok", "TikTok")
    a = repo.create_account(conn, p.id, "why_en", "Why?")
    c = repo.create_channel(conn, a.id, "Why?", "everyday science", {"tone": "curious"}, {"name": "WHY?"})
    got = repo.get_channel(conn, c.id)
    assert got.persona == {"tone": "curious"}
    assert got.brand == {"name": "WHY?"}
    assert [x.id for x in repo.list_channels(conn)] == [c.id]


def test_ensure_platform_idempotent(conn):
    assert repo.ensure_platform(conn, "tiktok", "TikTok").id == repo.ensure_platform(conn, "tiktok", "TikTok").id


def test_account_profile_dir_unique(conn):
    p = repo.ensure_platform(conn, "tiktok", "TikTok")
    a1 = repo.create_account(conn, p.id, "a", "A")
    a2 = repo.create_account(conn, p.id, "b", "B")
    assert a1.profile_dir != a2.profile_dir
    assert a1.profile_dir.endswith(f"tiktok-{a1.id}")


def test_update_channel(conn):
    p = repo.ensure_platform(conn, "tiktok", "TikTok")
    a = repo.create_account(conn, p.id, "a", "A")
    c = repo.create_channel(conn, a.id, "x", "t", {}, {})
    repo.update_channel(conn, c.id, name="y", persona={"tone": "calm"})
    got = repo.get_channel(conn, c.id)
    assert got.name == "y" and got.persona == {"tone": "calm"}
