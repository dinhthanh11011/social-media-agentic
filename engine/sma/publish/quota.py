"""Counts the YouTube Data API units an account spends each Pacific day, so reading numbers never eats the uploads' share."""
import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

READ_SHARE = 0.8  # reads stop at 80 % of the day's units: the rest is kept for uploads


def pacific_day(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).astimezone(ZoneInfo("America/Los_Angeles")).date().isoformat()


class QuotaBook:
    def __init__(self, conn, store):
        self.conn, self.store = conn, store

    def spent(self, account_id: int) -> int:
        r = self.conn.execute("select quota_json from account where id=?", (account_id,)).fetchone()
        d = json.loads(r["quota_json"] or "{}") if r else {}
        return d.get("units", 0) if d.get("day") == pacific_day() else 0

    def add(self, account_id: int, units: int) -> None:
        self.conn.execute("update account set quota_json=? where id=?",
                          (json.dumps({"day": pacific_day(), "units": self.spent(account_id) + units}), account_id))

    def may_read(self, account_id: int, units: int) -> bool:
        daily = self.store.resolve(account_id=account_id).values.publishing.youtube_daily_units
        return self.spent(account_id) + units <= daily * READ_SHARE
