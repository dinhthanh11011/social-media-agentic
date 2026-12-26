"""Event bus: every event is persisted to event_log, then fanned out to live subscribers."""
import asyncio
import json
import sqlite3
import threading
from dataclasses import dataclass
from typing import AsyncIterator


@dataclass
class Event:
    id: int
    ts: str
    type: str
    payload: dict

    def to_dict(self) -> dict:
        return {"id": self.id, "ts": self.ts, "type": self.type, "payload": self.payload}


class EventBus:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self._subs: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = set()
        self._lock = threading.Lock()

    def publish(self, type: str, payload: dict) -> Event:
        with self._lock:
            cur = self.conn.execute("insert into event_log(type, payload_json) values (?,?)",
                                    (type, json.dumps(payload, default=str)))
            row = self.conn.execute("select id, ts from event_log where id=?", (cur.lastrowid,)).fetchone()
        ev = Event(row["id"], row["ts"], type, payload)
        for loop, q in list(self._subs):
            try:
                running = asyncio.get_running_loop()
            except RuntimeError:
                running = None
            if running is loop:
                q.put_nowait(ev)
            else:
                loop.call_soon_threadsafe(q.put_nowait, ev)
        return ev

    async def subscribe(self, since_id: int = 0) -> AsyncIterator[Event]:
        q: asyncio.Queue = asyncio.Queue()
        sub = (asyncio.get_running_loop(), q)
        self._subs.add(sub)
        try:
            last = since_id
            rows = self.conn.execute(
                "select id, ts, type, payload_json from event_log where id>? order by id", (since_id,)).fetchall()
            for r in rows:
                last = r["id"]
                yield Event(r["id"], r["ts"], r["type"], json.loads(r["payload_json"]))
            while True:
                ev = await q.get()
                if ev.id <= last:
                    continue
                last = ev.id
                yield ev
        finally:
            self._subs.discard(sub)
