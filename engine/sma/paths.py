"""Filesystem locations used by the engine."""
import os
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]


def home() -> Path:
    env = os.environ.get("SMA_HOME")
    p = Path(env) if env else Path.home() / "Library" / "Application Support" / "SocialAgentic"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _sub(name: str) -> Path:
    p = home() / name
    p.mkdir(parents=True, exist_ok=True)
    return p


def db_path() -> Path:
    return home() / "app.db"


def runs_dir() -> Path:
    return _sub("runs")


def profiles_dir() -> Path:
    return _sub("profiles")


def assets_dir() -> Path:
    return _sub("assets")


def repo_dir() -> Path:
    return _REPO


def skills_dir() -> Path:
    return _REPO / "skills"


def workflows_dir() -> Path:
    return _REPO / "workflows"
