"""PTY-backed terminals whose output is buffered and streamed to Studio."""
import asyncio
import fcntl
import json
import os
import pty
import signal
import struct
import sys
import termios
import uuid
from pathlib import Path
from typing import AsyncIterator

from ..events import EventBus

RING = 512 * 1024
KILL_AFTER = 5.0
TTY_EXEC = Path(__file__).with_name("tty_exec.py")


class Terminal:
    def __init__(self, tid: str, title: str, argv: list[str], interactive: bool, bus: EventBus):
        self.id, self.title, self.argv, self.interactive = tid, title, argv, interactive
        self.bus = bus
        self.buffer = bytearray()
        self.proc: asyncio.subprocess.Process | None = None
        self.master: int | None = None
        self.exit_code: int | None = None
        self._subs: list[asyncio.Queue] = []
        self._unsent = bytearray()
        self._closed = asyncio.Event()

    def _feed(self, data: bytes | None) -> None:
        if data:
            self.buffer += data
            if len(self.buffer) > RING:
                del self.buffer[: len(self.buffer) - RING]
        for q in self._subs:
            q.put_nowait(data)

    def write(self, data: bytes) -> None:
        if not self.interactive:
            raise PermissionError("terminal is read-only")
        if self.master is not None:
            idle = not self._unsent
            self._unsent += data
            if idle:
                self._flush()

    def _flush(self) -> None:
        """Sends what the program can take now and the rest when it has read some; never blocks the event loop."""
        loop = asyncio.get_running_loop()
        try:
            while self._unsent:
                del self._unsent[: os.write(self.master, self._unsent[:4096])]
        except BlockingIOError:
            loop.add_writer(self.master, self._flush)
            return
        except OSError:
            self._unsent.clear()
        loop.remove_writer(self.master)

    def resize(self, cols: int, rows: int) -> None:
        if self.master is not None:
            fcntl.ioctl(self.master, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))

    async def wait(self) -> int:
        await self._closed.wait()
        return self.exit_code if self.exit_code is not None else -1

    def close(self) -> None:
        """Stops the program and everything it started; forced after KILL_AFTER seconds."""
        if self.proc and self.proc.returncode is None:
            self._signal(signal.SIGTERM)
            asyncio.get_running_loop().call_later(KILL_AFTER, self._signal, signal.SIGKILL)

    def _signal(self, sig: int) -> None:
        if self.proc.returncode is None:
            try:
                os.killpg(self.proc.pid, sig)
            except (ProcessLookupError, PermissionError):
                pass

    async def subscribe(self) -> AsyncIterator[bytes]:
        q: asyncio.Queue = asyncio.Queue()
        snapshot = bytes(self.buffer)
        done = self._closed.is_set()
        self._subs.append(q)
        try:
            if snapshot:
                yield snapshot
            if done:
                return
            while True:
                data = await q.get()
                if data is None:
                    return
                yield data
        finally:
            self._subs.remove(q)

    def info(self) -> dict:
        return {"id": self.id, "title": self.title, "interactive": self.interactive,
                "running": not self._closed.is_set(), "exit_code": self.exit_code}


class TerminalHub:
    instance: "TerminalHub | None" = None

    def __init__(self, bus: EventBus):
        self.bus = bus
        self.terms: dict[str, Terminal] = {}
        TerminalHub.instance = self

    async def open(self, argv: list[str], cwd: Path, env: dict, title: str, interactive: bool,
                   size: tuple[int, int] = (160, 40)) -> Terminal:
        """`size` is (columns, rows)."""
        t = Terminal(f"t-{uuid.uuid4().hex[:10]}", title, argv, interactive, self.bus)
        master, slave = pty.openpty()
        t.master = master
        os.set_blocking(master, False)
        fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack("HHHH", size[1], size[0], 0, 0))
        full_env = {**os.environ, "TERM": "xterm-256color", **env}
        t.proc = await asyncio.create_subprocess_exec(
            sys.executable, "-IS", str(TTY_EXEC), *argv, cwd=str(cwd), env=full_env, stdin=slave, stdout=slave,
            stderr=slave, start_new_session=True)
        os.close(slave)
        loop = asyncio.get_running_loop()

        def on_read():
            try:
                data = os.read(master, 65536)
            except BlockingIOError:
                return
            except OSError:
                data = b""
            if data:
                t._feed(data)
            else:
                loop.remove_reader(master)
                loop.remove_writer(master)
                loop.create_task(self._finish(t))

        loop.add_reader(master, on_read)
        self.terms[t.id] = t
        self.bus.publish("terminal.opened", t.info())
        return t

    async def _finish(self, t: Terminal) -> None:
        t.exit_code = await t.proc.wait()
        try:
            os.close(t.master)
        except OSError:
            pass
        t.master = None
        t._closed.set()
        t._feed(None)
        self.bus.publish("terminal.closed", t.info())

    def get(self, tid: str) -> Terminal | None:
        return self.terms.get(tid)

    def list(self) -> list[dict]:
        return [t.info() for t in self.terms.values()]


def mount_terminal_routes(app, state, deps, token_ok) -> None:
    from fastapi import HTTPException, WebSocket, WebSocketDisconnect
    from pydantic import BaseModel, Field

    from .. import paths

    hub: TerminalHub = state.terminals

    class TermIn(BaseModel):
        kind: str = "claude"
        cwd: str | None = None
        # The pane's size: a program that starts wider leaves broken lines when the pane replays its output.
        cols: int = Field(160, ge=20, le=500)
        rows: int = Field(40, ge=5, le=300)

    @app.get("/terminals", dependencies=deps)
    async def terminals():
        return hub.list()

    @app.post("/terminals", dependencies=deps)
    async def new_terminal(b: TermIn):
        if b.kind != "claude":
            raise HTTPException(422, "only kind=claude is supported")
        import shutil
        exe = shutil.which("claude")
        if not exe:
            raise HTTPException(422, "claude CLI not found on PATH")
        cwd = Path(b.cwd) if b.cwd else paths.repo_dir()
        t = await hub.open([exe], cwd, {}, "Claude", interactive=True, size=(b.cols, b.rows))
        return t.info()

    @app.websocket("/terminals/{tid}")
    async def term_ws(ws: WebSocket, tid: str, token: str | None = None):
        t = hub.get(tid)
        if not token_ok(token) or t is None:
            await ws.close(code=4401 if t else 4404)
            return
        await ws.accept()

        async def pump_out():
            async for chunk in t.subscribe():
                await ws.send_bytes(chunk)
            await ws.close()

        out = asyncio.create_task(pump_out())
        try:
            while True:
                msg = json.loads(await ws.receive_text())
                if "input" in msg and t.interactive:
                    t.write(msg["input"].encode())
                elif "resize" in msg:
                    t.resize(*msg["resize"])
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            out.cancel()
