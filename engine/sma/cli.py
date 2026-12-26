"""`sma` command line: serve | progress | run."""
import argparse
import asyncio
import fcntl
import logging
import os
import re
import sys
from pathlib import Path

import httpx

DEFAULT_PORT = 8765
_TOKEN_RE = re.compile(r"token=[^&\s\"]+")


class RedactToken(logging.Filter):
    """WebSocket URLs carry the engine token in the query; keep it out of the log file."""

    def filter(self, record: logging.LogRecord) -> bool:
        if record.args:
            record.args = tuple(_TOKEN_RE.sub("token=***", a) if isinstance(a, str) else a for a in record.args)
        if isinstance(record.msg, str):
            record.msg = _TOKEN_RE.sub("token=***", record.msg)
        return True


def _serve(port: int) -> None:
    import uvicorn

    from . import paths
    from .api.app import EngineState, create_app
    from .scheduler import Scheduler

    lock = (paths.home() / "engine.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)  # held until this process ends
    except BlockingIOError:
        sys.exit(f"sma: another engine already works in {paths.home()}")
    from .keys import import_keys
    import_keys()  # a new Mac: keys carried in the repo's keys/ folder fill the empty Keychain
    state = EngineState.open(paths.home())
    app = create_app(state)

    async def _startup():
        await state.runner.resume_incomplete()
        state.extra["publisher"].recover()
        state.extra["engage"].recover()
        from .improve import upgrade
        upgrade.recover(state.conn, paths.home())
        asyncio.get_running_loop().create_task(Scheduler(state.runner, state.extra["publisher"], 15.0,
                                                      *(state.extra[k] for k in ("producer", "metrics", "engage", "learn", "scout", "notifier", "upgrade") if k in state.extra)).loop())
        asyncio.get_running_loop().create_task(state.extra["notifier"].run(state.bus))
        state.bus.publish("engine.started", {"pid": os.getpid()})

    app.router.on_startup.append(_startup)

    for name in ("uvicorn.access", "uvicorn.error"):
        logging.getLogger(name).addFilter(RedactToken())
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info", timeout_graceful_shutdown=3)


def _api() -> tuple[str, dict]:
    base = os.environ.get("SMA_API", f"http://127.0.0.1:{DEFAULT_PORT}")
    from .secrets import engine_token
    return base, {"Authorization": f"Bearer {engine_token()}"}


def _progress(pct: float, message: str) -> int:
    run_id, step_id = os.environ.get("SMA_RUN_ID"), os.environ.get("SMA_STEP_ID")
    if not run_id or not step_id:
        print("sma progress: SMA_RUN_ID / SMA_STEP_ID not set", file=sys.stderr)
        return 2
    base, h = _api()
    r = httpx.post(f"{base}/runs/{run_id}/steps/{step_id}/progress", json={"pct": pct, "message": message},
                   headers=h, timeout=10)
    return 0 if r.status_code == 200 else 1


def _run(workflow: str, channel: int | None) -> int:
    base, h = _api()
    r = httpx.post(f"{base}/runs", json={"workflow": workflow, "channel_id": channel}, headers=h, timeout=10)
    print(r.text)
    return 0 if r.status_code == 200 else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="sma")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=DEFAULT_PORT)
    g = sub.add_parser("progress")
    g.add_argument("pct", type=float)
    g.add_argument("message", nargs="*")
    r = sub.add_parser("run")
    r.add_argument("workflow")
    r.add_argument("--channel", type=int)
    k = sub.add_parser("keys", help="carry keys to another Mac through the repo's keys/ folder (ignored by git)")
    k.add_argument("action", choices=["export", "import"])
    y = sub.add_parser("youtube-channel", help="fill in a YouTube channel's About text, keywords and banner")
    y.add_argument("account", type=int, help="the app's account id of the channel")
    y.add_argument("--about", type=Path, required=True, help="a text file with the channel description")
    y.add_argument("--keywords", default="", help="comma-separated search keywords")
    y.add_argument("--language", help="the channel's language, such as en")
    y.add_argument("--banner", type=Path, help="a 2048x1152 PNG or JPEG, at most 6 MB")
    a = p.parse_args(argv)
    if a.cmd == "youtube-channel":
        from .publish.youtube import YouTubeAdapter
        cid = asyncio.run(YouTubeAdapter().set_branding(
            a.account, description=a.about.read_text().strip(), language=a.language, banner=a.banner,
            keywords=[w.strip() for w in a.keywords.split(",") if w.strip()]))
        print(f"updated https://www.youtube.com/channel/{cid}")
        return 0
    if a.cmd == "keys":
        from . import keys
        names = keys.export_keys() if a.action == "export" else keys.import_keys()
        print(f"{a.action}: {', '.join(names) or 'nothing'} ({keys.folder()})")
        return 0
    if a.cmd == "serve":
        _serve(a.port)
        return 0
    if a.cmd == "progress":
        return _progress(a.pct, " ".join(a.message))
    return _run(a.workflow, a.channel)


if __name__ == "__main__":
    sys.exit(main())
