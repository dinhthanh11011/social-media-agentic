"""Tells the user when something needs them: a macOS notification and, if set up, a Telegram message.
A burst of one kind becomes one message; a sender that fails is logged (never with its token) and never stops the engine."""
import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

import httpx

from . import secrets

log = logging.getLogger("sma.notify")
logging.getLogger("httpx").setLevel(logging.WARNING)  # httpx logs request URLs at INFO, and a Telegram URL holds the token
WINDOW = timedelta(minutes=10)
TITLE = "Social Agentic"
# kind -> how a group of them reads: "4 more posts need you"
PLURAL = {"needs_human": "posts need you", "review": "videos wait for review", "run_failed": "runs failed",
          "budget_blocked": "things stopped at the budget", "login_expired": "accounts need a new sign-in",
          "comment_drafted": "replies wait for you in the Inbox"}
KIND_SETTING = {"review": "needs_human"}  # a video waiting for review is a "needs you" event too


def applescript_text(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


class MacSender:
    name = "macos"

    def enabled(self, cfg) -> bool:
        return cfg.notifications.macos

    @staticmethod
    def argv(title: str, text: str) -> list[str]:
        flat = " ".join(text.split())[:240]
        return ["/usr/bin/osascript", "-e", f"display notification {applescript_text(flat)} with title {applescript_text(title)}"]

    async def send(self, title: str, text: str) -> None:
        p = await asyncio.create_subprocess_exec(*self.argv(title, text), stdout=asyncio.subprocess.DEVNULL,
                                                 stderr=asyncio.subprocess.PIPE)
        _, err = await p.communicate()
        if p.returncode:
            raise RuntimeError(f"osascript: {err.decode(errors='replace')[:200]}")


class TelegramSender:
    name = "telegram"

    def __init__(self, store, transport: httpx.AsyncBaseTransport | None = None):
        self.store, self.transport = store, transport

    def enabled(self, cfg) -> bool:
        return cfg.notifications.telegram and bool(cfg.notifications.telegram_chat_id)

    async def send(self, title: str, text: str) -> None:
        token = secrets.get_secret("telegram_bot_token")
        if not token:
            raise RuntimeError("no Telegram bot token: add it in Settings")
        chat = self.store.resolve().values.notifications.telegram_chat_id
        try:
            async with httpx.AsyncClient(transport=self.transport, timeout=20) as h:
                r = await h.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat, "text": f"{title}: {text}"})
        except httpx.HTTPError as e:
            # httpx puts the URL in its messages, and the URL holds the token
            raise RuntimeError(f"Telegram could not be reached ({type(e).__name__})") from None
        if r.status_code != 200:
            raise RuntimeError(f"Telegram answered {r.status_code}: {r.text.replace(token, '***')[:200]}")


class Notifier:
    def __init__(self, conn, store, senders: list):
        self.conn, self.store, self.senders = conn, store, senders
        self.last_sent: dict[str, datetime] = {}
        self.pending: dict[str, list[str]] = {}
        self.told: dict[tuple, str] = {}  # (kind of thing, id) -> state already told

    # ---- what an event means ----------------------------------------------------------------------------------------
    def _meaning(self, type: str, p: dict) -> tuple[str, str] | None:
        """(kind, line) for an event worth telling, once per change of state."""
        if type == "post.updated" and p.get("status") == "needs_human":
            return self._once(("post", p.get("id")), p["status"], "needs_human",
                              f"A post needs you: {p.get('error') or 'open the calendar'}")
        if type == "run.updated":
            st, rid = p.get("status"), p.get("run_id")
            if st == "failed":
                return self._once(("run", rid), st, "run_failed", f"Run {rid} failed: {p.get('error') or 'see its log'}")
            if st == "blocked_budget":
                return self._once(("run", rid), st, "budget_blocked", f"Run {rid} did not start: the monthly budget is used up")
            if st == "waiting_approval":
                return self._once(("run", rid), st, "review", f"Run {rid} waits for your review")
            self.told.pop(("run", rid), None)  # moving again: a later failure is news
            return None
        if type == "budget.blocked":
            return self._once(("budget", p.get("channel_id")), p.get("month") or "", "budget_blocked",
                              f"The monthly budget stopped {p.get('what') or 'work'}")
        if type == "account.updated":
            r = self.conn.execute("select a.handle, a.display_name, a.health, pl.name platform from account a "
                                  "join platform pl on pl.id=a.platform_id where a.id=?", (p.get("id"),)).fetchone()
            if r and r["health"] in ("login_expired", "needs_scope"):
                why = "a new permission is needed" if r["health"] == "needs_scope" else "the login expired"
                return self._once(("account", p.get("id")), r["health"], "login_expired",
                                  f"{r['platform']} account {r['display_name'] or r['handle']}: {why}; sign in again from Settings")
            self.told.pop(("account", p.get("id")), None)
            return None
        if type in ("proposal.created", "proposal.updated"):
            st, title = p.get("status"), p.get("title") or f"proposal {p.get('id')}"
            if st in ("pending", "ready"):
                return self._once(("proposal", p.get("id")), st, "proposal_ready", f"New proposal to look at: {title}")
            if st == "failed":
                return self._once(("proposal", p.get("id")), st, "proposal_ready",
                                  f"{title} could not be built; see Proposals")
            if st == "rolled_back":
                return self._once(("proposal", p.get("id")), st, "upgrade_failed",
                                  f"{title} was rolled back: the engine did not start with it")
            return None
        if type == "content.expired":
            return self._once(("content", p.get("id")), "expired", "review",
                              f"Video {p.get('id')} was skipped: nobody reviewed it in time. New videos wait until you start one in the Studio")
        if type == "comment.drafted":
            return "comment_drafted", "A reply waits for you in the Inbox"
        return None

    def _once(self, key: tuple, state: str, kind: str, line: str):
        if self.told.get(key) == state:
            return None
        self.told[key] = state
        return kind, line

    # ---- sending ----------------------------------------------------------------------------------------------------
    async def handle(self, type: str, payload: dict, now: datetime | None = None) -> None:
        now = now or datetime.now(timezone.utc)
        m = self._meaning(type, payload)
        if not m:
            return
        kind, line = m
        if KIND_SETTING.get(kind, kind) not in self.store.resolve().values.notifications.events:
            return
        last = self.last_sent.get(kind)
        if last is None or now - last >= WINDOW:
            self.last_sent[kind] = now
            await self._send(kind, line)
        else:
            held = self.pending.setdefault(kind, [0, ""])  # a count and the latest line: a burst never grows memory
            held[0], held[1] = held[0] + 1, line

    async def tick(self, now: datetime) -> None:
        for kind, (count, latest) in list(self.pending.items()):
            if count and now - self.last_sent.get(kind, now) >= WINDOW:
                del self.pending[kind]
                self.last_sent[kind] = now
                text = latest if count == 1 else f"{count} more {PLURAL.get(kind, 'things need you')}. Latest: {latest}"
                await self._send(kind, text)

    async def _send(self, kind: str, text: str) -> list[str]:
        cfg = self.store.resolve().values
        sent = []
        for s in self.senders:
            if hasattr(s, "enabled") and not s.enabled(cfg):
                continue
            try:
                await s.send(TITLE, text)
                sent.append(s.name)
            except Exception as e:  # noqa: BLE001 - a notification never stops the engine
                log.warning("%s notification not sent: %s", s.name, e)
        self.conn.execute("insert into notification(kind, text, channels_json) values (?,?,?)", (kind, text, json.dumps(sent)))
        return sent

    async def test(self) -> list[str]:
        return await self._send("test", "Notifications work. You will hear from the app here when something needs you.")

    async def run(self, bus) -> None:
        """Follows the event bus from now on."""
        start = self.conn.execute("select coalesce(max(id), 0) m from event_log").fetchone()["m"]
        async for ev in bus.subscribe(since_id=start):
            try:
                await self.handle(ev.type, ev.payload)
            except Exception:  # noqa: BLE001
                log.exception("notification for %s", ev.type)
