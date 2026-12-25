"""Monthly spend tracking and the cap check."""
import sqlite3

from .config.schema import AppConfig

_MONTH = "strftime('%Y-%m', ts) = strftime('%Y-%m', 'now')"


def month_spend(conn: sqlite3.Connection, channel_id: int | None) -> float:
    if channel_id is None:
        r = conn.execute(f"select coalesce(sum(usd),0) s from cost_entry where {_MONTH}").fetchone()
    else:
        r = conn.execute(f"select coalesce(sum(usd),0) s from cost_entry where channel_id=? and {_MONTH}",
                         (channel_id,)).fetchone()
    return float(r["s"])


def check(conn: sqlite3.Connection, cfg: AppConfig, channel_id: int | None,
          global_cfg: AppConfig | None = None) -> bool:
    """True when a run may start: the channel's spend is under its cap and total spend under the global cap."""
    if month_spend(conn, channel_id) >= cfg.budget.monthly_cap_usd:
        return False
    gcap = (global_cfg or cfg).budget.monthly_cap_usd
    return month_spend(conn, None) < gcap
