import json
from datetime import datetime, timedelta, timezone

import pytest

from sma.insights import experiments as ex

NOW = datetime.now(timezone.utc)
AB = [{"name": "A", "hint": "open on a question"}, {"name": "B", "hint": "open on a surprising number"}]


@pytest.fixture
def ch(conn):
    p = conn.execute("insert into platform(key, name) values ('youtube','YouTube')").lastrowid
    a = conn.execute("insert into account(platform_id, handle) values (?, 'UC1')", (p,)).lastrowid
    conn.execute("insert into workflow(name, version, yaml, is_current) values ('make_video', 1, '', 1)")
    return conn.execute("insert into channel(account_id, name) values (?, 'Why?')", (a,)).lastrowid


def run_for(conn, ch, tag):
    return conn.execute("insert into run(workflow_id, channel_id, status, params_json) values (1,?,'done',?)",
                        (ch, json.dumps({"experiment": tag} if tag else {}))).lastrowid


def posted(conn, ch, tag, views72=None, avg=None):
    rid = run_for(conn, ch, tag)
    cid = conn.execute("insert into content(channel_id, run_id, status) values (?,?,'published')", (ch, rid)).lastrowid
    pid = conn.execute("insert into post(content_id, account_id, status) values (?,1,'published')", (cid,)).lastrowid
    if views72 is not None:
        conn.execute("insert into metric_snapshot(post_id, milestone, views, avg_view_s) values (?, '72h', ?, ?)",
                     (pid, views72, avg))
    return pid


def test_runs_alternate_between_variants(conn, ch):
    eid = ex.create(conn, ch, "hook", AB)
    got = []
    for _ in range(4):
        tag = ex.assign(conn, ch)
        got.append(tag["variant"])
        run_for(conn, ch, tag)
    assert got == ["A", "B", "A", "B"]
    assert tag == {"id": eid, "variant": "B", "dimension": "hook", "hint": "open on a surprising number"}


def test_one_running_experiment_per_channel(conn, ch):
    ex.create(conn, ch, "hook", AB)
    with pytest.raises(ValueError):
        ex.create(conn, ch, "pace", AB)
    with pytest.raises(ValueError):
        ex.create(conn, ch + 1, "pace", AB[:1])
    assert ex.assign(conn, ch + 1) is None


def test_judged_on_72h_only(conn, ch):
    eid = ex.create(conn, ch, "hook", AB)
    tag = lambda v: {"id": eid, "variant": v, "dimension": "hook", "hint": "h"}
    for v in (100, 120, 110):
        posted(conn, ch, tag("A"), v, 20.0)
    for v in (60, 70):
        posted(conn, ch, tag("B"), v)
    posted(conn, ch, tag("B"))  # no 72 h reading yet
    assert ex.evaluate(conn, eid, NOW) is None
    posted(conn, ch, tag("B"), 65)
    r = ex.evaluate(conn, eid, NOW)
    assert r["winner"] == "A" and r["lift"] == pytest.approx(110 / 65 - 1, abs=0.01)
    assert r["views"] == {"A": 110.0, "B": 65.0} and r["avg_view_s"] == {"A": 20.0, "B": None}
    row = conn.execute("select status, result_json, finished_at from experiment where id=?", (eid,)).fetchone()
    assert row["status"] == "finished" and json.loads(row["result_json"])["winner"] == "A" and row["finished_at"]
    assert ex.assign(conn, ch) is None


def test_no_clear_winner_under_20_percent(conn, ch):
    eid = ex.create(conn, ch, "hook", AB, min_per_variant=1)
    posted(conn, ch, {"id": eid, "variant": "A"}, 100)
    posted(conn, ch, {"id": eid, "variant": "B"}, 90)
    assert ex.evaluate(conn, eid, NOW)["winner"] is None


def test_variant_without_posts_does_not_count_and_it_expires_after_30_days(conn, ch):
    eid = ex.create(conn, ch, "hook", AB, min_per_variant=1)
    posted(conn, ch, {"id": eid, "variant": "A"}, 100)
    run_for(conn, ch, {"id": eid, "variant": "B"})  # a run that never made a post
    assert ex.evaluate(conn, eid, NOW) is None
    conn.execute("update experiment set created_at=? where id=?", ((NOW - timedelta(days=31)).strftime("%Y-%m-%d %H:%M:%S"), eid))
    assert ex.evaluate(conn, eid, NOW) is None
    assert conn.execute("select status from experiment where id=?", (eid,)).fetchone()[0] == "expired"


async def test_runner_start_tags_the_run(conn, ch):
    from sma.config.store import ConfigStore
    from sma.events import EventBus
    from sma.workflow import steps
    from sma.workflow.defs import WorkflowRepo
    from sma.workflow.runner import Runner
    repo = WorkflowRepo(conn)
    repo.save("name: make_video\nsteps:\n  - {id: a, type: demo.sleep, params: {seconds: 0, ticks: 1}}\n", set(steps.registry()))
    eid = ex.create(conn, ch, "hook", AB)
    rid = await Runner(conn, EventBus(conn), ConfigStore(conn), repo, backoff_base=0).start("make_video", ch)
    params = json.loads(conn.execute("select params_json from run where id=?", (rid,)).fetchone()[0])
    assert params["experiment"]["id"] == eid and params["experiment"]["variant"] == "A"
