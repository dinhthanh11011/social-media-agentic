import json
import logging
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from sma import secrets
from sma.config.store import ConfigStore
from sma.events import EventBus
from sma.notify import MacSender, Notifier, TelegramSender, applescript_text

T0 = datetime(2027, 3, 1, 16, 0, tzinfo=timezone.utc)


class Box:
    name = "box"

    def __init__(self, fail=None):
        self.got, self.fail = [], fail

    async def send(self, title, text):
        if self.fail:
            raise self.fail
        self.got.append(text)


@pytest.fixture
def store(conn):
    return ConfigStore(conn)


def notifier(conn, store, *boxes):
    return Notifier(conn, store, list(boxes))


def post(pid, status="needs_human", error="TikTok wants a check"):
    return "post.updated", {"id": pid, "content_id": 1, "status": status, "error": error}


async def test_only_configured_events(conn, store):
    store.set("global", None, "notifications.events", ["run_failed"])
    b = Box()
    n = notifier(conn, store, b)
    await n.handle(*post(1), T0)
    await n.handle("run.updated", {"run_id": 4, "status": "failed", "error": "render broke"}, T0)
    await n.handle("run.updated", {"run_id": 5, "status": "running"}, T0)
    assert len(b.got) == 1 and "render broke" in b.got[0]


async def test_burst_is_grouped(conn, store):
    b = Box()
    n = notifier(conn, store, b)
    for i in range(5):
        await n.handle(*post(i), T0 + timedelta(seconds=20 * i))
    assert len(b.got) == 1  # the first one at once
    await n.tick(T0 + timedelta(minutes=5))
    assert len(b.got) == 1  # the rest wait for the window
    await n.tick(T0 + timedelta(minutes=10, seconds=1))
    assert len(b.got) == 2 and b.got[1].startswith("4 more posts need you")
    assert conn.execute("select count(*) from notification").fetchone()[0] == 2


async def test_the_same_state_is_told_once(conn, store):
    b = Box()
    n = notifier(conn, store, b)
    await n.handle("run.updated", {"run_id": 4, "status": "failed", "error": "x"}, T0)
    await n.handle("run.updated", {"run_id": 4, "status": "failed", "error": "x", "progress": 1}, T0 + timedelta(hours=1))
    assert len(b.got) == 1


async def test_telegram_token_never_logged(conn, store, caplog):
    secrets.set_secret("telegram_bot_token", "123:SECRET-TOKEN")
    store.set("global", None, "notifications.telegram", True)
    store.set("global", None, "notifications.telegram_chat_id", "42")

    def api(req):
        raise httpx.ConnectError(f"cannot reach {req.url}")  # httpx puts the URL, token and all, in its errors

    t = TelegramSender(store, transport=httpx.MockTransport(api))
    n = notifier(conn, store, t)
    with caplog.at_level(logging.DEBUG):
        await n.handle(*post(1), T0)
    assert "SECRET-TOKEN" not in caplog.text and "telegram" in caplog.text.lower()


async def test_telegram_message_is_sent(conn, store):
    secrets.set_secret("telegram_bot_token", "123:abc")
    store.set("global", None, "notifications.telegram_chat_id", "42")
    seen = {}

    def api(req):
        seen["path"], seen["body"] = req.url.path, req.content.decode()
        return httpx.Response(200, json={"ok": True})

    await TelegramSender(store, transport=httpx.MockTransport(api)).send("Social Agentic", "1 post needs you")
    body = json.loads(seen["body"])
    assert seen["path"] == "/bot123:abc/sendMessage" and body["chat_id"] == "42" and "1 post needs you" in body["text"]


async def test_failed_send_does_not_stop_the_engine(conn, store):
    good, bad = Box(), Box(fail=RuntimeError("offline"))
    n = notifier(conn, store, bad, good)
    await n.handle(*post(1), T0)
    assert good.got and conn.execute("select channels_json from notification").fetchone()[0] == '["box"]'


def test_mac_text_is_escaped():
    assert applescript_text('Say "hi" \\ bye') == '"Say \\"hi\\" \\\\ bye"'
    argv = MacSender.argv("Title", 'a "quote"\nnew line')
    assert argv[0] == "/usr/bin/osascript" and '\\"quote\\"' in argv[2] and "\n" not in argv[2]


async def test_login_and_drafts_and_budget(conn, store):
    p = conn.execute("insert into platform(key, name) values ('youtube','YouTube')").lastrowid
    a = conn.execute("insert into account(platform_id, handle, health) values (?, 'Why?', 'needs_scope')", (p,)).lastrowid
    store.set("global", None, "notifications.events", ["login_expired", "comment_drafted", "budget_blocked"])
    b = Box()
    n = notifier(conn, store, b)
    await n.handle("account.updated", {"id": a}, T0)
    await n.handle("comment.drafted", {"id": 3, "account_id": a}, T0)
    await n.handle("run.updated", {"run_id": 9, "status": "blocked_budget"}, T0)
    assert len(b.got) == 3 and "YouTube account Why?" in b.got[0] and "sign in" in b.got[0]


async def test_test_message_route(conn):
    from sma import paths
    from sma.api.app import EngineState, create_app
    s = EngineState.open(paths.home())
    sent = []

    class Fake:
        name = "fake"

        async def send(self, title, text):
            sent.append(text)

    s.extra["notifier"].senders = [Fake()]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(s)), base_url="http://t",
                                 headers={"Authorization": "Bearer test-token"}) as c:
        r = await c.post("/notifications/test")
    assert r.status_code == 200 and r.json()["sent_to"] == ["fake"] and sent
    s.conn.close()


async def test_budget_stops_are_told_once_and_pending_stays_small(conn, store):
    b = Box()
    n = notifier(conn, store, b)
    for i in range(50):
        await n.handle("budget.blocked", {"channel_id": 1, "what": "comment replies"}, T0 + timedelta(seconds=i))
    assert len(b.got) == 1
    for i in range(500):
        await n.handle(*post(i), T0 + timedelta(seconds=i))
    assert len(n.pending["needs_human"]) <= 2
    await n.tick(T0 + timedelta(hours=1))
    assert b.got[-1].startswith("499 more posts need you")


def test_httpx_never_logs_request_urls():
    import sma.notify  # noqa: F401
    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING


async def test_notifier_tells_about_ready_and_rolled_back(conn, store):
    b = Box()
    n = notifier(conn, store, b)
    await n.handle("proposal.updated", {"id": 3, "title": "Faster captions", "status": "ready"}, T0)
    await n.handle("proposal.updated", {"id": 3, "title": "Faster captions", "status": "applying"}, T0)
    await n.handle("proposal.updated", {"id": 3, "title": "Faster captions", "status": "rolled_back"}, T0 + timedelta(minutes=20))
    await n.handle("proposal.created", {"id": 4, "title": "Idea", "status": "idea"}, T0 + timedelta(minutes=40))
    assert len(b.got) == 2 and "Faster captions" in b.got[0] and "rolled back" in b.got[1]


def test_failed_build_is_told(conn, store):
    n = Notifier(conn, store, [])
    kind, line = n._meaning("proposal.updated", {"id": 5, "title": "Faster captions", "status": "failed"})
    assert kind == "proposal_ready" and "could not be built" in line
