"""Counts the YouTube Data API units spent each Pacific day, so reading numbers never eats the uploads' share.
Google counts per Cloud project, and every YouTube account here shares one OAuth client: so there is one count."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

READ_SHARE = 0.8  # reads stop at 80 % of the day's units at most
UPLOAD_UNITS = 1600  # what an upload has long cost; counting it high keeps more room for the next one
PROJECT = "youtube"


def pacific_day(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(ZoneInfo("America/Los_Angeles")).date().isoformat()


class QuotaBook:
    def __init__(self, conn, store):
        self.conn, self.store = conn, store

    def spent(self, account_id: int | None = None) -> int:
        r = self.conn.execute("select day, units from quota_day where name=?", (PROJECT,)).fetchone()
        return r["units"] if r and r["day"] == pacific_day() else 0

    def add(self, account_id: int | None, units: int) -> None:
        day = pacific_day()
        self.conn.execute("insert into quota_day(name, day, units) values (?,?,?) on conflict(name) do update set "
                          "units=case when day=excluded.day then units+excluded.units else excluded.units end, day=excluded.day",
                          (PROJECT, day, units))

    def may_read(self, account_id: int | None, units: int) -> bool:
        """Reads leave room for a full day of uploads (the cadence's most per day), and never less than a fifth."""
        cfg = self.store.resolve().values
        daily = cfg.publishing.youtube_daily_units
        keep = max(daily * (1 - READ_SHARE), UPLOAD_UNITS * cfg.cadence.max_per_day)
        return self.spent() + units <= daily - keep
