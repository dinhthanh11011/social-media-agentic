"""Workflow definitions: YAML <-> WorkflowDef, DAG validation, versioned storage."""
import logging
import sqlite3
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from ..config.schema import AppConfig


log = logging.getLogger("sma.workflow")


class WorkflowError(Exception):
    pass


class StepDef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    type: str
    needs: list[str] = Field(default_factory=list)
    params: dict = Field(default_factory=dict)
    # True, or "config:<key>=<value>": wait for approval only while that setting has that value
    gate: bool | str = False
    enabled: bool = True
    retries: int = Field(0, ge=0)
    slot: str | None = None

    @field_validator("gate")
    @classmethod
    def _gate_rule(cls, v):
        if isinstance(v, str):
            _gate_setting(v, AppConfig())
        return v

    def gated(self, cfg: AppConfig) -> bool:
        if isinstance(self.gate, bool):
            return self.gate
        value, wanted = _gate_setting(self.gate, cfg)
        return value == wanted


def _gate_setting(rule: str, cfg: AppConfig) -> tuple[str, str]:
    key, _, wanted = rule.removeprefix("config:").partition("=")
    value = cfg
    for part in key.split("."):
        value = getattr(value, part, None)
    if not rule.startswith("config:") or not wanted or value is None or isinstance(value, BaseModel):
        raise ValueError(f"gate must be true, false or 'config:<setting>=<value>', got {rule!r}")
    return str(value), wanted


class WorkflowDef(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    description: str = ""
    trigger: dict = Field(default_factory=dict)
    steps: list[StepDef]


def topo_order(wf: WorkflowDef) -> list[str]:
    by_id = {s.id: s for s in wf.steps}
    order: list[str] = []
    state: dict[str, int] = {}

    def visit(sid: str, path: list[str]):
        if state.get(sid) == 2:
            return
        if state.get(sid) == 1:
            raise WorkflowError(f"cycle: {' -> '.join(path + [sid])}")
        state[sid] = 1
        for n in by_id[sid].needs:
            visit(n, path + [sid])
        state[sid] = 2
        order.append(sid)

    for s in wf.steps:
        visit(s.id, [])
    return order


def parse_yaml(text: str, known_types: set[str]) -> WorkflowDef:
    try:
        data = yaml.safe_load(text)
        wf = WorkflowDef.model_validate(data)
    except (yaml.YAMLError, ValidationError) as e:
        raise WorkflowError(str(e)) from None
    ids = [s.id for s in wf.steps]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        raise WorkflowError(f"duplicate step id: {', '.join(sorted(dup))}")
    for s in wf.steps:
        for n in s.needs:
            if n not in ids:
                raise WorkflowError(f"step {s.id} needs unknown step {n}")
        if s.type not in known_types:
            raise WorkflowError(f"step {s.id} has unknown type {s.type}")
    topo_order(wf)
    return wf


class WorkflowRepo:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def save(self, yaml_text: str, known_types: set[str]) -> tuple[int, int]:
        wf = parse_yaml(yaml_text, known_types)
        row = self.conn.execute("select max(version) v from workflow where name=?", (wf.name,)).fetchone()
        version = (row["v"] or 0) + 1
        self.conn.execute("update workflow set is_current=0 where name=?", (wf.name,))
        cur = self.conn.execute(
            "insert into workflow(name, version, yaml, is_current) values (?,?,?,1)", (wf.name, version, yaml_text))
        return cur.lastrowid, version

    def current(self, name: str) -> tuple[int, WorkflowDef]:
        r = self.conn.execute("select id, yaml from workflow where name=? and is_current=1", (name,)).fetchone()
        if not r:
            raise WorkflowError(f"unknown workflow {name}")
        return r["id"], WorkflowDef.model_validate(yaml.safe_load(r["yaml"]))

    def current_yaml(self, name: str) -> tuple[int, int, str]:
        r = self.conn.execute(
            "select id, version, yaml from workflow where name=? and is_current=1", (name,)).fetchone()
        if not r:
            raise WorkflowError(f"unknown workflow {name}")
        return r["id"], r["version"], r["yaml"]

    def get(self, row_id: int) -> WorkflowDef:
        r = self.conn.execute("select yaml from workflow where id=?", (row_id,)).fetchone()
        return WorkflowDef.model_validate(yaml.safe_load(r["yaml"]))

    def list(self) -> list[dict]:
        out = []
        for r in self.conn.execute("select id, name, version, yaml from workflow where is_current=1 order by name"):
            wf = WorkflowDef.model_validate(yaml.safe_load(r["yaml"]))
            out.append({"id": r["id"], "name": r["name"], "version": r["version"],
                        "steps": len(wf.steps), "description": wf.description})
        return out

    def seed_from_dir(self, path: Path, known_types: set[str]) -> None:
        for f in sorted(path.glob("*.yaml")):
            text = f.read_text()
            try:
                name = parse_yaml(text, known_types).name
            except WorkflowError as e:
                log.error("skipping %s: %s", f.name, e)
                continue
            seen = self.conn.execute("select 1 from workflow where name=? and yaml=?", (name, text)).fetchone()
            if not seen:
                self.save(text, known_types)
