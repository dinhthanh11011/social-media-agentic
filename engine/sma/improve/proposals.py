"""Proposals: soft ones (a channel's playbook and a few of its settings) apply here; skill and code ones go through
improve.build and improve.upgrade."""
import difflib
import json
from datetime import datetime, timezone

from pydantic import ValidationError

from ..config.schema import AppConfig
from ..config.store import _merge, _set_path

SOFT_KEYS = ("video.min_seconds", "video.max_seconds", "video.tts_rate", "video.visual_sources", "video.music",
             "cadence.posting_windows")
REJECTABLE = ("idea", "pending", "ready", "failed")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _effective(store, channel_id: int) -> dict:
    return store.resolve(channel_id=channel_id).values.model_dump()


def _get(d: dict, key: str):
    for k in key.split("."):
        d = d[k]
    return d


def validate_changes(store, channel_id: int, changes: list[dict]) -> tuple[list[dict], list[dict]]:
    """Keep the changes to allowed keys whose values the config accepts, each checked on top of the ones before it."""
    kept, dropped, data = [], [], json.loads(json.dumps(store.layer("channel", channel_id)))
    base = store.resolve(channel_id=channel_id).values.model_dump()
    for c in changes:
        if c.get("key") not in SOFT_KEYS:
            dropped.append(c)
            continue
        trial = json.loads(json.dumps(data))
        _set_path(trial, c["key"].split("."), c.get("value"))
        try:
            AppConfig.model_validate(_merge(base, trial))
        except ValidationError:
            dropped.append(c)
            continue
        data = trial
        kept.append(c)
    return kept, dropped


def soft(conn, channel_id: int, title: str, summary: str, changes: list[dict], playbook: str | None) -> int:
    from ..config.store import ConfigStore
    cur = _effective(ConfigStore(conn), channel_id)
    old = conn.execute("select playbook_md from channel where id=?", (channel_id,)).fetchone()[0] or ""
    lines = [f"{c['key']}: {json.dumps(_get(cur, c['key']), ensure_ascii=False)} → {json.dumps(c['value'], ensure_ascii=False)}"
             f"  ({c.get('reason', '')})" for c in changes]
    if playbook is not None and playbook.strip() != old.strip():
        lines += list(difflib.unified_diff(old.splitlines(), playbook.splitlines(), "playbook (now)", "playbook (new)",
                                           lineterm=""))
    return conn.execute("insert into proposal(kind, title, summary, diff, status, channel_id, payload_json, updated_at) "
                        "values ('soft',?,?,?,'pending',?,?,?)",
                        (title, summary, "\n".join(lines), channel_id,
                         json.dumps({"changes": changes, "playbook": playbook}), _now())).lastrowid


def _row(conn, pid: int):
    r = conn.execute("select * from proposal where id=?", (pid,)).fetchone()
    if r is None:
        raise LookupError(f"no proposal {pid}")
    return r


def apply_soft(conn, store, pid: int) -> None:
    r = _row(conn, pid)
    if r["kind"] != "soft" or r["status"] not in ("pending", "ready"):
        raise ValueError(f"proposal {pid} is {r['kind']} and {r['status']}: only a waiting soft one can be applied here")
    p, ch = json.loads(r["payload_json"]), r["channel_id"]
    layer = store.layer("channel", ch)
    before = {"settings": {}, "playbook": conn.execute("select playbook_md from channel where id=?", (ch,)).fetchone()[0]}
    for c in p.get("changes", []):
        try:
            before["settings"][c["key"]] = {"value": _get(layer, c["key"])}
        except (KeyError, TypeError):
            before["settings"][c["key"]] = None  # not set on the channel: undo removes it again
        store.set("channel", ch, c["key"], c["value"])
    if p.get("playbook") is not None:
        conn.execute("update channel set playbook_md=? where id=?", (p["playbook"], ch))
    conn.execute("update proposal set status='applied', applied_at=?, updated_at=?, payload_json=? where id=?",
                 (_now(), _now(), json.dumps({**p, "before": before}), pid))


def revert(conn, store, pid: int) -> None:
    r = _row(conn, pid)
    if r["kind"] != "soft" or r["status"] != "applied":
        raise ValueError(f"proposal {pid} is {r['status']}: only an applied soft proposal can be undone")
    p, ch = json.loads(r["payload_json"]), r["channel_id"]
    before = p.get("before", {})
    for key, was in before.get("settings", {}).items():
        if was is None:
            store.unset("channel", ch, key)
        else:
            store.set("channel", ch, key, was["value"])
    if p.get("playbook") is not None:
        conn.execute("update channel set playbook_md=? where id=?", (before.get("playbook") or "", ch))
    conn.execute("update proposal set status='reverted', updated_at=? where id=?", (_now(), pid))


def reject(conn, pid: int) -> None:
    r = _row(conn, pid)
    if r["status"] not in REJECTABLE:
        raise ValueError(f"proposal {pid} is {r['status']}: it cannot be declined now")
    conn.execute("update proposal set status='rejected', updated_at=? where id=?", (_now(), pid))
