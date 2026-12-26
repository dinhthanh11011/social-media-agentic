"""SQLite connection and migrations."""
import sqlite3
from pathlib import Path

_MIGRATIONS = Path(__file__).parent / "migrations"


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("pragma journal_mode=wal")
    conn.execute("pragma foreign_keys=on")
    conn.execute("pragma busy_timeout=5000")
    return conn


def migrate(conn: sqlite3.Connection) -> int:
    current = conn.execute("pragma user_version").fetchone()[0]
    for f in sorted(_MIGRATIONS.glob("[0-9][0-9][0-9][0-9]_*.sql")):
        version = int(f.name[:4])
        if version <= current:
            continue
        conn.executescript("begin;\n" + f.read_text() + f"\npragma user_version={version};\ncommit;")
        current = version
    return current
