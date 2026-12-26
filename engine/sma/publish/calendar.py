"""When the next post may go out: inside the posting windows of the account's time zone, apart from the others."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import logging

from ..config.schema import Cadence

log = logging.getLogger("sma.publish")

HORIZON_DAYS = 400


def _windows(cfg: Cadence) -> list[tuple[time, time]]:
    out = []
    for w in cfg.posting_windows:
        a, b = (time.fromisoformat(x.strip()) for x in w.split("-"))
        out.append((a, b))
    return sorted(out)


def _real(d: date, t: time, tz: ZoneInfo) -> datetime:
    """A wall-clock time made real: one that falls in the hour a clock change skips moves past it."""
    return datetime.combine(d, t, tzinfo=tz).astimezone(timezone.utc).astimezone(tz)


def next_slot(cfg: Cadence, taken: list[datetime], now: datetime) -> datetime:
    """The earliest time at or after `now` that is inside a window, at least `min_gap_minutes` from every taken slot,
    under `max_per_day` on its local day, and with fewer than `videos` posts within any `days` calendar days."""
    tz = ZoneInfo(cfg.timezone)
    # Gaps and order are counted in UTC, so a clock change never adds or hides minutes; the local clock only picks
    # the day and the window bounds.
    now = now.astimezone(timezone.utc).replace(second=0, microsecond=0)
    taken = [t.astimezone(timezone.utc) for t in taken]
    days_of = [t.astimezone(tz).date() for t in taken]
    gap = timedelta(minutes=cfg.min_gap_minutes)
    windows = _windows(cfg)
    if not windows or cfg.videos == 0 or cfg.max_per_day == 0:
        raise ValueError("the cadence allows no posts")

    def bounds(d: date, a: time, b: time) -> tuple[datetime, datetime]:
        return _real(d, a, tz).astimezone(timezone.utc), _real(d, b, tz).astimezone(timezone.utc)

    def ok(t: datetime) -> bool:
        d = t.astimezone(tz).date()
        if t < now or not any(lo <= t < hi for lo, hi in (bounds(d, a, b) for a, b in windows)):
            return False
        if any(abs(t - x) < gap for x in taken):
            return False
        if sum(x == d for x in days_of) >= cfg.max_per_day:
            return False
        return sum(abs((x - d).days) < cfg.days for x in days_of) < cfg.videos

    for k in range(HORIZON_DAYS):
        d = now.astimezone(tz).date() + timedelta(days=k)
        for a, b in windows:
            start, end = bounds(d, a, b)
            cands = [start, now, *(x + gap for x in taken)]
            for t in sorted(c for c in cands if start <= c < end):
                if ok(t):
                    return t.astimezone(tz)
    raise ValueError(f"no free slot in the next {HORIZON_DAYS} days")


CONNECTED = ("youtube", "tiktok")  # platforms with an adapter of their own


def prefers(conn, account_id: int) -> list[str]:
    """The frame shapes the account's platform takes, best first; an unknown platform takes any."""
    from .tiktok import TikTokAdapter
    from .youtube import YouTubeAdapter
    r = conn.execute("select p.key from account a join platform p on p.id=a.platform_id where a.id=?", (account_id,)).fetchone()
    return {"youtube": YouTubeAdapter.formats, "tiktok": TikTokAdapter.formats}.get(r["key"] if r else "", [])


def channel_formats(conn, channel_id: int) -> list[str]:
    """The best shape of every platform the channel posts to, in the order of its accounts."""
    import json
    ch = conn.execute("select account_id, also_post_to_json from channel where id=?", (channel_id,)).fetchone()
    if ch is None:
        return []
    shapes = [prefers(conn, a)[:1] for a in [ch["account_id"], *json.loads(ch["also_post_to_json"] or "[]")] if a]
    return list(dict.fromkeys(f for s in shapes for f in s))


def adapter_for(conn, account_id: int) -> str:
    """The account's own platform once it is connected; until then, a folder to post from by hand."""
    from .. import secrets
    r = conn.execute("select p.key from account a join platform p on p.id=a.platform_id where a.id=?", (account_id,)).fetchone()
    if r and r["key"] in CONNECTED and secrets.get_account_token(account_id):
        return r["key"]
    return "folder"


def schedule_ready(conn, store, now: datetime) -> int:
    """Give every `ready` video one post on its channel's account, in that account's next free slot.
    Returns how many posts were made. Rejected or unreviewed videos never get here."""
    import json
    made = 0
    rows = conn.execute("select c.*, ch.account_id, ch.also_post_to_json from content c join channel ch on ch.id=c.channel_id "
                        "where c.status='ready' order by c.id").fetchall()
    for c in rows:
        cfg = store.resolve(channel_id=c["channel_id"]).values
        credits = json.loads(c["credits_json"] or "[]")
        caption = "\n".join([(c["caption"] or "").rstrip(), *credits]) if credits else (c["caption"] or "").rstrip()
        videos = json.loads(c["videos_json"] or "{}")
        for account in [c["account_id"], *json.loads(c["also_post_to_json"] or "[]")]:
            taken = [datetime.fromisoformat(r["scheduled_at"]) for r in conn.execute(
                "select scheduled_at from post where account_id=? and scheduled_at is not null "
                "and status in ('scheduled','publishing','published','needs_human')", (account,))]
            try:
                at = next_slot(cfg.cadence, taken, now)
            except ValueError as e:  # e.g. a paused channel: the video waits, the other channels go on
                log.warning("content %s waits for account %s: %s", c["id"], account, e)
                continue
            # A post cancelled earlier comes back when the video is approved again; any other post stays as it is.
            cur = conn.execute(
                "insert into post(content_id, account_id, status, scheduled_at, caption, format, adapter, ai_label) "
                "values (?,?,'scheduled',?,?,?,?,1) on conflict(content_id, account_id) do update set status='scheduled', "
                "scheduled_at=excluded.scheduled_at, caption=excluded.caption, format=excluded.format, "
                "adapter=excluded.adapter, error=null where post.status='cancelled'",
                (c["id"], account, at.astimezone(timezone.utc).isoformat(), caption,
                 next((f for f in prefers(conn, account) if f in videos), next(iter(videos), "9x16")),
                 adapter_for(conn, account)))
            made += cur.rowcount
        live = conn.execute("select count(*) n from post where content_id=? and status in "
                            "('scheduled','publishing','needs_human','failed')", (c["id"],)).fetchone()["n"]
        if live:
            conn.execute("update content set status='scheduled' where id=? and status='ready'", (c["id"],))
    return made
