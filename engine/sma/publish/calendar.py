"""When the next post may go out: inside the posting windows of the account's time zone, apart from the others."""
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from ..config.schema import Cadence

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
    now = now.astimezone(tz).replace(second=0, microsecond=0)
    taken = [t.astimezone(tz) for t in taken]
    gap = timedelta(minutes=cfg.min_gap_minutes)
    windows = _windows(cfg)
    if not windows or cfg.videos == 0 or cfg.max_per_day == 0:
        raise ValueError("the cadence allows no posts")

    def ok(t: datetime) -> bool:
        d = t.date()
        if t < now or not any(_real(d, a, tz) <= t < _real(d, b, tz) for a, b in windows):
            return False
        if any(abs(t - x) < gap for x in taken):
            return False
        if sum(x.date() == d for x in taken) >= cfg.max_per_day:
            return False
        return sum(abs((x.date() - d).days) < cfg.days for x in taken) < cfg.videos

    for k in range(HORIZON_DAYS):
        d = now.date() + timedelta(days=k)
        for a, b in windows:
            start, end = _real(d, a, tz), _real(d, b, tz)
            cands = [start, now, *(x + gap for x in taken)]
            for t in sorted(c for c in cands if start <= c < end):
                if ok(t):
                    return t
    raise ValueError(f"no free slot in the next {HORIZON_DAYS} days")


CONNECTED = ("youtube", "tiktok")  # platforms with an adapter of their own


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
    rows = conn.execute("select c.*, ch.account_id from content c join channel ch on ch.id=c.channel_id "
                        "where c.status='ready' order by c.id").fetchall()
    for c in rows:
        cfg = store.resolve(channel_id=c["channel_id"]).values
        taken = [datetime.fromisoformat(r["scheduled_at"]) for r in conn.execute(
            "select scheduled_at from post where account_id=? and scheduled_at is not null "
            "and status in ('scheduled','publishing','published','needs_human')", (c["account_id"],))]
        at = next_slot(cfg.cadence, taken, now)
        credits = json.loads(c["credits_json"] or "[]")
        caption = "\n".join([(c["caption"] or "").rstrip(), *credits]) if credits else (c["caption"] or "").rstrip()
        videos = json.loads(c["videos_json"] or "{}")
        cur = conn.execute(
            "insert or ignore into post(content_id, account_id, status, scheduled_at, caption, format, adapter, ai_label) "
            "values (?,?,'scheduled',?,?,?,?,1)",
            (c["id"], c["account_id"], at.astimezone(timezone.utc).isoformat(), caption, next(iter(videos), "9x16"),
             adapter_for(conn, c["account_id"])))
        conn.execute("update content set status='scheduled' where id=? and status='ready'", (c["id"],))
        made += cur.rowcount
    return made
