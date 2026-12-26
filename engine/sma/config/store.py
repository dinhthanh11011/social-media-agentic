"""Layered config: channel > account > platform > global > defaults, with provenance."""
import copy
import json
import sqlite3
import typing
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError

from .schema import AppConfig

SCOPES = ("global", "platform", "account", "channel")


class ConfigError(Exception):
    def __init__(self, key: str, message: str):
        super().__init__(f"{key}: {message}")
        self.key = key
        self.message = message


@dataclass
class Resolved:
    values: AppConfig
    source: dict[str, str]


def _check_key(key: str) -> None:
    parts = key.split(".")
    model: type[BaseModel] | None = AppConfig
    for i, p in enumerate(parts):
        if model is None:
            raise ConfigError(key, "unknown key")
        field = model.model_fields.get(p)
        if field is None:
            raise ConfigError(key, "unknown key")
        ann = field.annotation
        if isinstance(ann, type) and issubclass(ann, BaseModel):
            model = ann
            continue
        rest = parts[i + 1:]
        if typing.get_origin(ann) is dict:
            if len(rest) <= 1:
                return
        elif not rest:
            return
        raise ConfigError(key, "unknown key")
    raise ConfigError(key, "key must name a value, not a group")


def _set_path(d: dict, parts: list[str], value) -> None:
    for p in parts[:-1]:
        d = d.setdefault(p, {})
    d[parts[-1]] = value


def _del_path(d: dict, parts: list[str]) -> None:
    stack = []
    for p in parts[:-1]:
        if p not in d:
            return
        stack.append((d, p))
        d = d[p]
    d.pop(parts[-1], None)
    for parent, p in reversed(stack):
        if not parent[p]:
            del parent[p]


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _leaves(d: dict, prefix: str = "") -> list[str]:
    out = []
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict) and v:
            out += _leaves(v, key + ".")
        else:
            out.append(key)
    return out


class ConfigStore:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def layer(self, scope: str, scope_id: int | None) -> dict:
        row = self.conn.execute(
            "select data_json from config_layer where scope=? and ifnull(scope_id,-1)=ifnull(?,-1)",
            (scope, scope_id)).fetchone()
        return json.loads(row["data_json"]) if row else {}

    def _save(self, scope: str, scope_id: int | None, data: dict) -> None:
        self.conn.execute(
            "insert into config_layer(scope, scope_id, data_json) values (?,?,?) "
            "on conflict(scope, ifnull(scope_id,-1)) do update set data_json=excluded.data_json, "
            "updated_at=current_timestamp", (scope, scope_id, json.dumps(data)))

    def _chain(self, scope: str, scope_id: int | None) -> list[tuple[str, int | None]]:
        """Layers from lowest to highest precedence up to and including (scope, scope_id)."""
        ids = {"global": None, "platform": None, "account": None, "channel": None}
        if scope == "channel":
            ids["channel"] = scope_id
            r = self.conn.execute("select account_id from channel where id=?", (scope_id,)).fetchone()
            ids["account"] = r["account_id"] if r else None
        elif scope == "account":
            ids["account"] = scope_id
        elif scope == "platform":
            ids["platform"] = scope_id
        if ids["account"] is not None:
            r = self.conn.execute("select platform_id from account where id=?", (ids["account"],)).fetchone()
            ids["platform"] = r["platform_id"] if r else None
        chain = [("global", None)]
        for s in ("platform", "account", "channel"):
            if ids[s] is not None:
                chain.append((s, ids[s]))
        return chain

    def _effective(self, chain) -> tuple[dict, dict[str, str]]:
        merged: dict = AppConfig().model_dump()
        source: dict[str, str] = {}
        for s, i in chain:
            data = self.layer(s, i)
            merged = _merge(merged, data)
            for k in _leaves(data):
                source[k] = s
        return merged, source

    def set(self, scope: str, scope_id: int | None, key: str, value) -> None:
        if scope not in SCOPES:
            raise ConfigError(key, f"unknown scope {scope}")
        _check_key(key)
        data = self.layer(scope, scope_id)
        _set_path(data, key.split("."), value)
        chain = self._chain(scope, scope_id)
        merged, _ = self._effective(chain[:-1])
        try:
            AppConfig.model_validate(_merge(merged, data))
        except ValidationError as e:
            raise ConfigError(key, e.errors()[0]["msg"]) from None
        self._save(scope, scope_id, data)

    def unset(self, scope: str, scope_id: int | None, key: str) -> None:
        data = self.layer(scope, scope_id)
        _del_path(data, key.split("."))
        self._save(scope, scope_id, data)

    def resolve(self, channel_id: int | None = None, account_id: int | None = None,
                platform_id: int | None = None) -> Resolved:
        if channel_id is not None:
            chain = self._chain("channel", channel_id)
        elif account_id is not None:
            chain = self._chain("account", account_id)
        elif platform_id is not None:
            chain = self._chain("platform", platform_id)
        else:
            chain = [("global", None)]
        merged, layer_source = self._effective(chain)
        values = AppConfig.model_validate(merged)
        source = {}
        for k in _leaves(values.model_dump()):
            hit = next((layer_source[p] for p in _prefixes(k) if p in layer_source), "default")
            source[k] = hit
        return Resolved(values, source)


def _prefixes(key: str) -> list[str]:
    parts = key.split(".")
    return [".".join(parts[:n]) for n in range(len(parts), 0, -1)]
