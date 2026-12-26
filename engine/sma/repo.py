"""CRUD for platforms, accounts and channels."""
import json
import sqlite3
from dataclasses import dataclass, field

from . import paths


@dataclass
class Platform:
    id: int
    key: str
    name: str


@dataclass
class Account:
    id: int
    platform_id: int
    handle: str
    display_name: str
    profile_dir: str
    proxy: str | None
    health: str


@dataclass
class Channel:
    id: int
    account_id: int
    name: str
    topic: str
    persona: dict = field(default_factory=dict)
    brand: dict = field(default_factory=dict)
    playbook_md: str = ""
    active: bool = True
    also_post_to: list[int] = field(default_factory=list)  # other accounts every video of the channel goes to


def _platform(r) -> Platform:
    return Platform(r["id"], r["key"], r["name"])


def _account(r) -> Account:
    return Account(r["id"], r["platform_id"], r["handle"], r["display_name"], r["profile_dir"] or "",
                   r["proxy"], r["health"])


def _channel(r) -> Channel:
    return Channel(r["id"], r["account_id"], r["name"], r["topic"], json.loads(r["persona_json"]),
                   json.loads(r["brand_json"]), r["playbook_md"], bool(r["active"]), json.loads(r["also_post_to_json"]))


def ensure_platform(conn: sqlite3.Connection, key: str, name: str) -> Platform:
    conn.execute("insert or ignore into platform(key, name) values (?,?)", (key, name))
    return _platform(conn.execute("select * from platform where key=?", (key,)).fetchone())


def list_platforms(conn) -> list[Platform]:
    return [_platform(r) for r in conn.execute("select * from platform order by id")]


def create_account(conn, platform_id: int, handle: str, display_name: str) -> Account:
    pkey = conn.execute("select key from platform where id=?", (platform_id,)).fetchone()["key"]
    cur = conn.execute("insert into account(platform_id, handle, display_name) values (?,?,?)",
                       (platform_id, handle, display_name))
    aid = cur.lastrowid
    pdir = paths.profiles_dir() / f"{pkey}-{aid}"
    conn.execute("update account set profile_dir=? where id=?", (str(pdir), aid))
    return get_account(conn, aid)


def get_account(conn, account_id: int) -> Account | None:
    r = conn.execute("select * from account where id=?", (account_id,)).fetchone()
    return _account(r) if r else None


def list_accounts(conn) -> list[Account]:
    return [_account(r) for r in conn.execute("select * from account order by id")]


def create_channel(conn, account_id: int, name: str, topic: str, persona: dict, brand: dict) -> Channel:
    cur = conn.execute(
        "insert into channel(account_id, name, topic, persona_json, brand_json) values (?,?,?,?,?)",
        (account_id, name, topic, json.dumps(persona), json.dumps(brand)))
    return get_channel(conn, cur.lastrowid)


def get_channel(conn, channel_id: int) -> Channel | None:
    r = conn.execute("select * from channel where id=?", (channel_id,)).fetchone()
    return _channel(r) if r else None


def list_channels(conn) -> list[Channel]:
    return [_channel(r) for r in conn.execute("select * from channel order by id")]


_CHANNEL_COLS = {"name": "name", "topic": "topic", "persona": "persona_json", "brand": "brand_json",
                 "playbook_md": "playbook_md", "active": "active", "account_id": "account_id", "also_post_to": "also_post_to_json"}


def update_channel(conn, channel_id: int, **fields) -> Channel:
    for k, v in fields.items():
        col = _CHANNEL_COLS.get(k)
        if col is None:
            raise ValueError(f"unknown channel field {k}")
        if k in ("persona", "brand"):
            v = json.dumps(v)
        if k == "also_post_to":
            own = fields.get("account_id") or conn.execute("select account_id from channel where id=?", (channel_id,)).fetchone()[0]
            ids = list(dict.fromkeys(int(x) for x in v if int(x) != own))
            known = {r[0] for r in conn.execute(f"select id from account where id in ({','.join('?' * len(ids))})", ids)} if ids else set()
            if missing := [i for i in ids if i not in known]:
                raise ValueError(f"no account {', '.join(map(str, missing))}")
            v = json.dumps(ids)
        conn.execute(f"update channel set {col}=? where id=?", (v, channel_id))
    return get_channel(conn, channel_id)
