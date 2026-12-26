from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sma.config.schema import Cadence
from sma.publish.calendar import next_slot

NY = ZoneInfo("America/New_York")


def ny(*a) -> datetime:
    return datetime(*a, tzinfo=NY)


def cad(**k) -> Cadence:
    return Cadence(**({"videos": 3, "days": 1, "posting_windows": ["11:00-13:00", "19:00-22:00"],
                       "timezone": "America/New_York", "min_gap_minutes": 180, "max_per_day": 3} | k))


def test_only_inside_windows_in_the_account_timezone():
    s = next_slot(cad(), [], ny(2027, 3, 1, 8, 0))
    assert s.astimezone(NY) == ny(2027, 3, 1, 11, 0)
    s = next_slot(cad(), [], ny(2027, 3, 1, 14, 0))
    assert s.astimezone(NY) == ny(2027, 3, 1, 19, 0)
    s = next_slot(cad(), [], ny(2027, 3, 1, 23, 0))  # after the last window: tomorrow morning
    assert s.astimezone(NY) == ny(2027, 3, 2, 11, 0)
    s = next_slot(cad(), [], ny(2027, 3, 1, 12, 7))  # inside a window: now, on the minute
    assert s.astimezone(NY) == ny(2027, 3, 1, 12, 7)
    assert s.tzinfo is not None


def test_min_gap():
    taken = [ny(2027, 3, 1, 11, 0)]
    assert next_slot(cad(), taken, ny(2027, 3, 1, 8, 0)).astimezone(NY) == ny(2027, 3, 1, 19, 0)
    taken = [ny(2027, 3, 1, 19, 0)]
    assert next_slot(cad(min_gap_minutes=120), taken, ny(2027, 3, 1, 18, 0)).astimezone(NY) == ny(2027, 3, 1, 21, 0)


def test_max_per_day():
    taken = [ny(2027, 3, 1, 11, 0), ny(2027, 3, 1, 19, 0)]
    s = next_slot(cad(max_per_day=2, min_gap_minutes=0), taken, ny(2027, 3, 1, 8, 0))
    assert s.astimezone(NY) == ny(2027, 3, 2, 11, 0)


def test_n_videos_every_d_days():
    c = cad(videos=1, days=2, min_gap_minutes=0)
    first = next_slot(c, [], ny(2027, 3, 1, 8, 0))
    assert first.astimezone(NY) == ny(2027, 3, 1, 11, 0)
    second = next_slot(c, [first], ny(2027, 3, 1, 8, 0))
    assert second.astimezone(NY) == ny(2027, 3, 3, 11, 0)  # one video per two days
    c = cad(videos=2, days=1, min_gap_minutes=0)
    taken = [ny(2027, 3, 1, 11, 0), ny(2027, 3, 1, 11, 30)]
    assert next_slot(c, taken, ny(2027, 3, 1, 8, 0)).astimezone(NY) == ny(2027, 3, 2, 11, 0)


def test_daylight_saving_change():
    # 2027-03-14: clocks in New York go from 02:00 to 03:00; the window stays 11:00 local, which is 15:00 UTC, not 16:00.
    before = next_slot(cad(), [], ny(2027, 3, 13, 8, 0))
    after = next_slot(cad(), [], ny(2027, 3, 14, 8, 0))
    assert before.astimezone(timezone.utc).hour == 16 and after.astimezone(timezone.utc).hour == 15
    # A window across the missing hour still gives a real time.
    c = cad(posting_windows=["02:00-04:00"], min_gap_minutes=0)
    s = next_slot(c, [], ny(2027, 3, 14, 0, 30))
    assert s.astimezone(NY).hour == 3


def test_utc_input_and_old_posts():
    now = datetime(2027, 3, 1, 13, 0, tzinfo=timezone.utc)  # 08:00 in New York
    taken = [now - timedelta(days=30)]
    assert next_slot(cad(), taken, now).astimezone(NY) == ny(2027, 3, 1, 11, 0)


def test_ready_content_gets_one_post_in_the_next_slot(conn):
    import json
    from sma.config.store import ConfigStore
    from sma.publish.calendar import schedule_ready
    p = conn.execute("insert into platform(key, name) values ('tiktok','TikTok')").lastrowid
    a = conn.execute("insert into account(platform_id, handle) values (?, 'why')", (p,)).lastrowid
    ch = conn.execute("insert into channel(account_id, name) values (?, 'Why?')", (a,)).lastrowid
    mk = lambda st: conn.execute("insert into content(channel_id, title, caption, credits_json, status) values (?,?,?,?,?)",
                                 (ch, "t", "Body", json.dumps(["Music: M"]), st)).lastrowid
    ready, ready2, rejected = mk("ready"), mk("ready"), mk("rejected")
    store = ConfigStore(conn)
    now = ny(2027, 3, 1, 8, 0)
    assert schedule_ready(conn, store, now) == 2
    assert schedule_ready(conn, store, now) == 0  # once only
    rows = conn.execute("select * from post order by scheduled_at").fetchall()
    assert [r["content_id"] for r in rows] == [ready, ready2]
    assert datetime.fromisoformat(rows[0]["scheduled_at"]).astimezone(NY) == ny(2027, 3, 1, 11, 0)
    assert datetime.fromisoformat(rows[1]["scheduled_at"]).astimezone(NY) == ny(2027, 3, 2, 11, 0)  # default: 1 a day
    assert rows[0]["caption"] == "Body\nMusic: M" and rows[0]["ai_label"] == 1 and rows[0]["status"] == "scheduled"
    assert {r["status"] for r in conn.execute("select status from content where id in (?,?)", (ready, ready2))} == {"scheduled"}
    assert conn.execute("select status from content where id=?", (rejected,)).fetchone()["status"] == "rejected"


def test_fall_back_night_counts_real_minutes():
    # 2027-11-07: New York goes from 02:00 EDT back to 01:00 EST. 00:50 EDT is 04:50 UTC, 01:20 EST is 06:20 UTC.
    c = cad(posting_windows=["01:00-03:00"], min_gap_minutes=60)
    taken = [datetime(2027, 11, 7, 4, 50, tzinfo=timezone.utc)]
    now = datetime(2027, 11, 7, 6, 20, tzinfo=timezone.utc)
    s = next_slot(c, taken, now).astimezone(timezone.utc)
    assert s == now  # never in the past, and 90 real minutes from the taken slot is enough


def test_gap_across_the_spring_change_counts_real_minutes():
    # 01:50 EST (06:50 UTC) and 03:10 EDT (07:10 UTC) are 20 minutes apart, not 80.
    c = cad(posting_windows=["00:00-05:00"], min_gap_minutes=60)
    taken = [datetime(2027, 3, 14, 6, 50, tzinfo=timezone.utc)]
    s = next_slot(c, taken, datetime(2027, 3, 14, 6, 55, tzinfo=timezone.utc)).astimezone(timezone.utc)
    assert s == datetime(2027, 3, 14, 7, 50, tzinfo=timezone.utc)


def test_one_video_gets_a_post_on_every_account_of_its_channel(conn):
    import json
    from sma import repo
    from sma.config.store import ConfigStore
    from sma.publish.calendar import schedule_ready
    t = conn.execute("insert into platform(key, name) values ('tiktok','TikTok')").lastrowid
    y = conn.execute("insert into platform(key, name) values ('youtube','YouTube')").lastrowid
    a = conn.execute("insert into account(platform_id, handle) values (?, 'why')", (t,)).lastrowid
    b = conn.execute("insert into account(platform_id, handle) values (?, 'why-yt')", (y,)).lastrowid
    ch = conn.execute("insert into channel(account_id, name) values (?, 'Why?')", (a,)).lastrowid
    repo.update_channel(conn, ch, also_post_to=[b])
    cid = conn.execute("insert into content(channel_id, title, caption, credits_json, status) values (?,?,?,?,'ready')",
                       (ch, "t", "Body", json.dumps(["Music: M"]))).lastrowid
    assert schedule_ready(conn, ConfigStore(conn), ny(2027, 3, 1, 8, 0)) == 2
    rows = conn.execute("select account_id, caption, status from post where content_id=? order by account_id", (cid,)).fetchall()
    assert [r["account_id"] for r in rows] == [a, b] and {r["caption"] for r in rows} == {"Body\nMusic: M"}
    assert conn.execute("select status from content where id=?", (cid,)).fetchone()["status"] == "scheduled"
    assert schedule_ready(conn, ConfigStore(conn), ny(2027, 3, 1, 8, 0)) == 0


def test_each_post_names_the_shape_its_platform_prefers(conn):
    import json
    from sma.config.store import ConfigStore
    from sma.publish.calendar import schedule_ready
    tt = conn.execute("insert into platform(key, name) values ('tiktok','TikTok')").lastrowid
    yt = conn.execute("insert into platform(key, name) values ('youtube','YouTube')").lastrowid
    a = conn.execute("insert into account(platform_id, handle) values (?, 'why')", (tt,)).lastrowid
    b = conn.execute("insert into account(platform_id, handle) values (?, 'UC1')", (yt,)).lastrowid
    ch = conn.execute("insert into channel(account_id, name, also_post_to_json) values (?, 'Why?', ?)", (a, json.dumps([b]))).lastrowid
    conn.execute("insert into content(channel_id, title, caption, videos_json, status) values (?,?,?,?,'ready')",
                 (ch, "t", "Body", json.dumps({"9x16": "/v.mp4", "16x9": "/v-16x9.mp4"})))
    schedule_ready(conn, ConfigStore(conn), ny(2027, 3, 1, 8, 0))
    got = dict(conn.execute("select account_id, format from post").fetchall())
    assert got == {a: "9x16", b: "16x9"}
