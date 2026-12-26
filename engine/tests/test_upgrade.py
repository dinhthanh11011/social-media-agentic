import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from sma.events import EventBus
from sma.improve import upgrade
from sma.improve.gitops import Repo

ROOT = Path(__file__).resolve().parents[2]


def git(root, *a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(root), *a], check=True,
                          capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    (root / "engine").mkdir(parents=True)
    (root / "engine" / "a.py").write_text("x = 1\n")
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "base")
    git(root, "checkout", "-qb", "proposal/1")
    (root / "engine" / "a.py").write_text("x = 2\n")
    git(root, "commit", "-qam", "change")
    git(root, "checkout", "-q", "main")
    return Repo(root)


@pytest.fixture
def ready(conn, repo):
    base = git(repo.root, "rev-parse", "main")
    return conn.execute("insert into proposal(kind, title, status, branch, base_commit) values ('code','Faster','ready','proposal/1',?)",
                        (base,)).lastrowid


async def test_apply_refuses_when_busy_dirty_or_not_main(conn, repo, ready, tmp_path):
    head = git(repo.root, "rev-parse", "HEAD")
    exits = []
    wf = conn.execute("insert into workflow(name, version, yaml, is_current) values ('w',1,'',1)").lastrowid
    rid = conn.execute("insert into run(workflow_id, status) values (?, 'running')", (wf,)).lastrowid
    with pytest.raises(upgrade.Busy):
        await upgrade.apply(conn, EventBus(conn), repo, tmp_path, ready, exit=exits.append)
    conn.execute("update run set status='done' where id=?", (rid,))
    (repo.root / "engine" / "a.py").write_text("dirty\n")
    with pytest.raises(upgrade.Dirty):
        await upgrade.apply(conn, EventBus(conn), repo, tmp_path, ready, exit=exits.append)
    git(repo.root, "checkout", "-q", "--", ".")
    git(repo.root, "checkout", "-q", "proposal/1")
    with pytest.raises(upgrade.Dirty):
        await upgrade.apply(conn, EventBus(conn), repo, tmp_path, ready, exit=exits.append)
    git(repo.root, "checkout", "-q", "main")
    conn.execute("update proposal set status='pending' where id=?", (ready,))
    with pytest.raises(upgrade.NotReady):
        await upgrade.apply(conn, EventBus(conn), repo, tmp_path, ready, exit=exits.append)
    assert git(repo.root, "rev-parse", "HEAD") == head and not exits and not (tmp_path / "upgrade.json").exists()


async def test_apply_refuses_a_branch_that_touches_migrations(conn, repo, ready, tmp_path):
    git(repo.root, "checkout", "-q", "proposal/1")
    (repo.root / "engine" / "sma" / "migrations").mkdir(parents=True)
    (repo.root / "engine" / "sma" / "migrations" / "0099.sql").write_text("drop table x;")
    git(repo.root, "add", "-A")
    git(repo.root, "commit", "-qm", "sneaky")
    git(repo.root, "checkout", "-q", "main")
    with pytest.raises(upgrade.NotReady, match="migrations"):
        await upgrade.apply(conn, EventBus(conn), repo, tmp_path, ready, exit=lambda c: None)


async def test_apply_merges_writes_marker_and_exits(conn, repo, ready, tmp_path):
    from sma import paths
    exits = []
    await upgrade.apply(conn, EventBus(conn), repo, tmp_path, ready, exit=exits.append, delay=0)
    import asyncio
    await asyncio.sleep(0.01)
    m = json.loads((tmp_path / "upgrade.json").read_text())
    assert m["proposal"] == ready and m["attempts"] == 0 and m["merged"] == git(repo.root, "rev-parse", "HEAD")
    assert m["base"] == git(repo.root, "rev-parse", "HEAD~1") and (repo.root / "engine" / "a.py").read_text() == "x = 2\n"
    r = conn.execute("select status, merged_commit from proposal where id=?", (ready,)).fetchone()
    assert r["status"] == "applying" and r["merged_commit"] == m["merged"] and exits == [0]
    assert (paths.db_path().parent / f"app.db.before-p{ready}").exists()


def test_boot_script_rolls_back_after_three_failed_starts(repo, tmp_path):
    (repo.root / "scripts").mkdir()
    shutil.copy(ROOT / "scripts" / "engine-boot.sh", repo.root / "scripts" / "engine-boot.sh")
    base = git(repo.root, "rev-parse", "main")
    git(repo.root, "merge", "-q", "--no-ff", "-m", "merge", "proposal/1")
    merged = git(repo.root, "rev-parse", "HEAD")
    home = tmp_path / "home"
    home.mkdir()
    (home / "upgrade.json").write_text(json.dumps({"proposal": 1, "base": base, "merged": merged, "attempts": 0}))
    fake = tmp_path / "uv"
    fake.write_text("#!/bin/bash\nexit 1\n")
    fake.chmod(0o755)
    env = {**os.environ, "SMA_HOME": str(home), "UV": str(fake)}
    for n in range(4):
        subprocess.run(["bash", str(repo.root / "scripts" / "engine-boot.sh")], env=env, capture_output=True)
        if n < 3:
            assert git(repo.root, "rev-parse", "HEAD") == merged
    m = json.loads((home / "upgrade.json").read_text())
    assert m["rolled_back"] is True and m["attempts"] == 4 and git(repo.root, "rev-parse", "HEAD") == base


async def test_watch_marks_rolled_back_and_confirms_applied(conn, repo, ready, tmp_path):
    bus = EventBus(conn)
    watch = upgrade.UpgradeWatch(conn, bus, repo, tmp_path)
    (tmp_path / "upgrade.json").write_text(json.dumps({"proposal": ready, "base": "abcdef1234", "merged": "x", "attempts": 4,
                                                       "rolled_back": True}))
    await watch.tick(None)
    assert conn.execute("select status from proposal where id=?", (ready,)).fetchone()[0] == "ready"  # waits one good tick
    await watch.tick(None)
    r = conn.execute("select status, error from proposal where id=?", (ready,)).fetchone()
    assert r["status"] == "rolled_back" and "abcdef1" in r["error"] and not (tmp_path / "upgrade.json").exists()
    (tmp_path / "upgrade.json").write_text(json.dumps({"proposal": ready, "base": "b", "merged": "m", "attempts": 1}))
    await upgrade.UpgradeWatch(conn, bus, repo, tmp_path).tick(None)
    w2 = upgrade.UpgradeWatch(conn, bus, repo, tmp_path)
    await w2.tick(None)
    await w2.tick(None)
    r = conn.execute("select status, applied_at from proposal where id=?", (ready,)).fetchone()
    assert r["status"] == "applied" and r["applied_at"] and not (tmp_path / "upgrade.json").exists()


@pytest.fixture(autouse=True)
def booted(monkeypatch):
    monkeypatch.setenv("SMA_BOOT", "1")  # the engine runs through engine-boot.sh


async def test_a_conflicting_branch_is_refused_and_git_is_untouched(conn, repo, ready, tmp_path):
    (repo.root / "engine" / "a.py").write_text("x = 99\n")  # main moved on and edits the same line
    git(repo.root, "commit", "-qam", "main moves")
    head = git(repo.root, "rev-parse", "HEAD")
    with pytest.raises(upgrade.NotReady, match="conflict"):
        await upgrade.apply(conn, EventBus(conn), repo, tmp_path, ready, exit=lambda c: None)
    assert git(repo.root, "rev-parse", "HEAD") == head and await repo.clean()
    assert not (repo.root / ".git" / "MERGE_HEAD").exists() and not (tmp_path / "upgrade.json").exists()


async def test_renaming_the_boot_script_is_caught(conn, repo, ready, tmp_path):
    (repo.root / "scripts").mkdir()
    (repo.root / "scripts" / "engine-boot.sh").write_text("#!/bin/bash\n")
    git(repo.root, "add", "-A")
    git(repo.root, "commit", "-qm", "boot")
    git(repo.root, "checkout", "-q", "proposal/1")
    git(repo.root, "merge", "-q", "main")
    git(repo.root, "mv", "scripts/engine-boot.sh", "scripts/boot2.sh")
    git(repo.root, "commit", "-qm", "rename")
    git(repo.root, "checkout", "-q", "main")
    with pytest.raises(upgrade.NotReady, match="engine-boot.sh"):
        await upgrade.apply(conn, EventBus(conn), repo, tmp_path, ready, exit=lambda c: None)


def test_forbidden_ignores_case():
    from sma.improve.gitops import forbidden
    assert forbidden(["Scripts/Engine-Boot.sh", "engine/sma/Migrations/0009.sql"]) == ["Scripts/Engine-Boot.sh",
                                                                                     "engine/sma/Migrations/0009.sql"]


async def test_apply_refuses_while_another_apply_or_a_build_is_going(conn, repo, ready, tmp_path):
    (tmp_path / "upgrade.json").write_text("{}")
    with pytest.raises(upgrade.Busy, match="restart"):
        await upgrade.apply(conn, EventBus(conn), repo, tmp_path, ready, exit=lambda c: None)
    (tmp_path / "upgrade.json").unlink()
    with pytest.raises(upgrade.Busy, match="built"):
        await upgrade.apply(conn, EventBus(conn), repo, tmp_path, ready, exit=lambda c: None, building=True)


async def test_apply_needs_the_boot_wrapper(conn, repo, ready, tmp_path, monkeypatch):
    monkeypatch.delenv("SMA_BOOT")
    with pytest.raises(upgrade.NotReady, match="install"):
        await upgrade.apply(conn, EventBus(conn), repo, tmp_path, ready, exit=lambda c: None)


def test_recover_unsticks_building_and_applying(conn, tmp_path):
    b = conn.execute("insert into proposal(kind, title, status) values ('code','B','building')").lastrowid
    a = conn.execute("insert into proposal(kind, title, status) values ('code','A','applying')").lastrowid
    upgrade.recover(conn, tmp_path)
    got = dict(conn.execute("select id, status from proposal").fetchall())
    assert got == {b: "failed", a: "failed"}
    assert "restart" in conn.execute("select error from proposal where id=?", (b,)).fetchone()[0]
