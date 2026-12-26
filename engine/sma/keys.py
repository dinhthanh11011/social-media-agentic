"""Moving keys between Macs. The Keychain stays the place keys are used from; a folder only carries them.

`keys/` in the repo is ignored by git. On start the engine copies every key it finds there into an empty Keychain
entry, so a new Mac needs only the folder. `sma keys export` writes the folder from this Mac's Keychain.
Account logins are not carried: each account signs in again on the new Mac."""
import json
import logging
import os
from pathlib import Path

from . import paths, secrets

log = logging.getLogger("sma.keys")
JSON_KEYS = ("youtube_client", "tiktok_client")


def folder() -> Path:
    return Path(os.environ.get("SMA_KEYS") or paths.repo_dir() / "keys")


def _name_of(f: Path) -> str | None:
    if f.name.startswith("client_secret_") and f.suffix == ".json":
        return "youtube_client"  # the file Google's console offers to download
    return f.stem if f.stem in secrets.ALLOWED and f.suffix in (".json", ".txt") else None


def import_keys(where: Path | None = None) -> list[str]:
    """Copies keys from the folder into Keychain entries that are empty. Returns the names it copied."""
    where = where or folder()
    done = []
    if not where.is_dir():
        return done
    for f in sorted(where.iterdir()):
        name = _name_of(f)
        if not name or name in done or secrets.has_secret(name):
            continue
        value = f.read_text().strip()
        if name in JSON_KEYS:
            try:
                json.loads(value)
            except ValueError:
                log.warning("keys: %s is not valid JSON; skipped", f.name)
                continue
        if value:
            secrets.set_secret(name, value)
            done.append(name)
    if done:
        log.info("keys: copied %s from %s into the Keychain", ", ".join(done), where)
    return done


def export_keys(where: Path | None = None) -> list[str]:
    """Writes this Mac's keys into the folder (readable by this user only). Returns the names written."""
    where = where or folder()
    where.mkdir(parents=True, exist_ok=True)
    where.chmod(0o700)
    done = []
    for name in secrets.ALLOWED:
        value = secrets.get_secret(name)
        if not value:
            continue
        f = where / f"{name}{'.json' if name in JSON_KEYS else '.txt'}"
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as out:
            out.write(value)
        f.chmod(0o600)
        done.append(name)
    return done
