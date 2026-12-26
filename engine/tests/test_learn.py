import json
from datetime import datetime, timezone

import pytest

from sma.config.store import ConfigStore
from sma.events import EventBus
from sma.improve import state
from sma.insights import experiments as ex
from sma.insights.learn import LearnService

UTC = timezone.utc
# today, after and before 04:00 in New York (the default cadence timezone), in winter or summer time
TODAY = datetime.now(UTC).date()
AFTER_FOUR = datetime(TODAY.year, TODAY.month, TODAY.day, 9, 1, tzinfo=UTC)
BEFORE_FOUR = datetime(TODAY.year, TODAY.month, TODAY.day, 7, 30, tzinfo=UTC)
ANSWER = {"playbook_md": "- Questions in the hook win", "summary": "question hooks did better",
          "soft_changes": [{"key": "video.max_seconds", "value": 70, "reason": "watch time drops late"},
                           {"key": "autonomy.publish_mode", "value": "auto", "reason": "sneaky"}],
          "experiment": {"dimension": "hook", "variants": [{"name": "question", "hint": "open on a question"},
                                                           {"name": "number", "hint": "open on a number"}]}}


class Learner:
    def __init__(self, answer=None):
        self.answer, self.prompts = answer or ANSWER, []

    async def ask(self, prompt, channel_id):
        self.prompts.append(prompt)
        return json.loads(json.dumps(self.answer))


@pytest.fixture
def ch(conn):
    p = conn.execute("insert into platform(key, name) values ('youtube','YouTube')").lastrowid
    a = conn.execute("insert into account(platform_id, handle) values (?, 'UC1')", (p,)).lastrowid
    return conn.execute("insert into channel(account_id, name, topic, playbook_md) values (?, 'Why?', 'science', 'old')",
                        (a,)).lastrowid


def video(conn, ch, title="Why is the sky blue?", views=100):
    cid = conn.execute("insert into content(channel_id, title, status) values (?,?,'published')", (ch, title)).lastrowid
    pid = conn.execute("insert into post(content_id, account_id, status, posted_at, format) values (?,1,'published',?, '16x9')",
                       (cid, datetime.now(UTC).isoformat())).lastrowid
    conn.execute("insert into metric_snapshot(post_id, milestone, views, likes, comments, avg_view_s) values (?, '72h', ?, 5, 1, 21.5)",
                 (pid, views))
    return pid


def svc(conn, learner=None):
    return LearnService(conn, EventBus(conn), ConfigStore(conn), learner or Learner())


async def test_no_new_numbers_means_no_agent_call(conn, ch):
    s = svc(conn)
    assert (await s.run(ch, AFTER_FOUR))["skipped"]  # nothing posted yet
    video(conn, ch)
    await s.run(ch, AFTER_FOUR)
    assert len(s.learner.prompts) == 1
    assert (await s.run(ch, AFTER_FOUR))["skipped"]  # the same numbers again
    assert len(s.learner.prompts) == 1


async def test_auto_mode_rewrites_playbook_and_records_a_proposal(conn, ch):
    video(conn, ch)
    s = svc(conn)
    out = await s.run(ch, AFTER_FOUR)
    assert conn.execute("select playbook_md from channel where id=?", (ch,)).fetchone()[0] == "- Questions in the hook win"
    assert ConfigStore(conn).resolve(channel_id=ch).values.video.max_seconds == 70
    row = conn.execute("select * from proposal where id=?", (out["proposal"],)).fetchone()
    assert row["kind"] == "soft" and row["status"] == "applied" and "question hooks" in row["summary"]
    prompt = s.learner.prompts[0]
    assert "Why is the sky blue?" in prompt and "old" in prompt and "21.5" in prompt


async def test_propose_mode_leaves_it_pending(conn, ch):
    ConfigStore(conn).set("global", None, "self_improve.soft_changes", "propose")
    video(conn, ch)
    out = await svc(conn).run(ch, AFTER_FOUR)
    assert conn.execute("select status from proposal where id=?", (out["proposal"],)).fetchone()[0] == "pending"
    assert conn.execute("select playbook_md from channel where id=?", (ch,)).fetchone()[0] == "old"


async def test_bad_key_is_dropped_rest_applied(conn, ch):
    video(conn, ch)
    out = await svc(conn).run(ch, AFTER_FOUR)
    assert ConfigStore(conn).resolve(channel_id=ch).values.autonomy.publish_mode == "review"
    assert out["dropped"] == ["autonomy.publish_mode"]
    diff = conn.execute("select diff from proposal where id=?", (out["proposal"],)).fetchone()[0]
    assert "publish_mode" not in diff


async def test_once_a_day_after_four_local(conn, ch):
    video(conn, ch)
    s = svc(conn)
    await s.tick(BEFORE_FOUR)
    await s.idle()
    assert not s.learner.prompts
    await s.tick(AFTER_FOUR)
    await s.idle()
    video(conn, ch, "another")
    await s.tick(AFTER_FOUR.replace(hour=20))
    await s.idle()
    assert len(s.learner.prompts) == 1 and state.get(conn, f"learn:{ch}") == TODAY.isoformat()


async def test_budget_blocked_skips_quietly(conn, ch):
    ConfigStore(conn).set("global", None, "budget.monthly_cap_usd", 0)
    video(conn, ch)
    s = svc(conn)
    assert (await s.run(ch, AFTER_FOUR))["skipped"] == "budget"
    assert not s.learner.prompts


async def test_experiment_created_only_when_none_running(conn, ch):
    video(conn, ch)
    s = svc(conn)
    out = await s.run(ch, AFTER_FOUR)
    e = ex.running(conn, ch)
    assert out["experiment"] == e["id"] and e["dimension"] == "hook"
    video(conn, ch, "another")
    await s.run(ch, AFTER_FOUR)
    assert conn.execute("select count(*) from experiment").fetchone()[0] == 1
    assert "hook" in s.learner.prompts[1] and "open on a number" in s.learner.prompts[1]


async def test_finished_experiment_result_is_in_the_prompt(conn, ch):
    eid = ex.create(conn, ch, "pace", [{"name": "fast", "hint": "f"}, {"name": "calm", "hint": "c"}])
    conn.execute("update experiment set status='finished', result_json=? where id=?",
                 (json.dumps({"views": {"fast": 300, "calm": 100}, "avg_view_s": {}, "winner": "fast", "lift": 2.0}), eid))
    video(conn, ch)
    s = svc(conn)
    await s.run(ch, AFTER_FOUR)
    assert "winner" in s.learner.prompts[0] and "fast" in s.learner.prompts[0]


async def test_experiments_off_means_none_created(conn, ch):
    ConfigStore(conn).set("global", None, "self_improve.experiments_enabled", False)
    video(conn, ch)
    await svc(conn).run(ch, AFTER_FOUR)
    assert ex.running(conn, ch) is None


async def test_tick_does_not_wait_for_the_agent(conn, ch):
    import asyncio
    video(conn, ch)
    gate = asyncio.Event()

    class Slow(Learner):
        async def ask(self, prompt, channel_id):
            await gate.wait()
            return await super().ask(prompt, channel_id)
    s = svc(conn, Slow())
    await asyncio.wait_for(s.tick(AFTER_FOUR), 1)  # returns while the agent still thinks
    assert s.busy
    gate.set()
    await s.idle()
    assert len(s.learner.prompts) == 1 and not s.busy


async def test_an_old_experiment_expires_even_without_new_numbers(conn, ch):
    from datetime import timedelta
    eid = ex.create(conn, ch, "hook", [{"name": "a", "hint": "a"}, {"name": "b", "hint": "b"}])
    conn.execute("update experiment set created_at=? where id=?",
                 ((datetime.now(UTC) - timedelta(days=31)).strftime("%Y-%m-%d %H:%M:%S"), eid))
    await svc(conn).tick(BEFORE_FOUR)  # not even learn's hour
    assert conn.execute("select status from experiment where id=?", (eid,)).fetchone()[0] == "expired"
