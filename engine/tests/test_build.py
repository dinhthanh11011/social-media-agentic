import subprocess

import pytest

from sma.events import EventBus
from sma.improve.build import Builder
from sma.improve.gitops import Repo, forbidden


def git(root, *a):
    return subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    (root / "engine" / "sma").mkdir(parents=True)
    (root / "engine" / "sma" / "app.py").write_text("x = 1\n")
    git(root, "init", "-q", "-b", "main")
    git(root, "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
    git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "start")
    return Repo(root)


def idea(conn, kind="code"):
    return conn.execute("insert into proposal(kind, title, summary, status, source_json) values (?,?,?,'idea',?)",
                        (kind, "Faster captions", "use a smaller model", '{"sources": ["https://example.org"]}')).lastrowid


def editor_writing(files):
    calls = []

    async def edit(prompt, cwd):
        calls.append((prompt, cwd))
        for rel, text in files.items():
            (cwd / rel).parent.mkdir(parents=True, exist_ok=True)
            (cwd / rel).write_text(text)
        return 0.12
    edit.calls = calls
    return edit


def fake_tester(ok=True):
    async def run(cwd, changed):
        return ok, "5 passed" if ok else "1 failed: test_x"
    return run


def builder(conn, repo, tmp_path, files, ok=True):
    return Builder(conn, EventBus(conn), repo, tmp_path / "home", editor_writing(files), fake_tester(ok))


async def test_build_commits_on_a_branch_and_stores_diff_and_tests(conn, repo, tmp_path):
    pid = idea(conn)
    b = builder(conn, repo, tmp_path, {"engine/sma/app.py": "x = 2\n"})
    await b.build(pid)
    r = conn.execute("select * from proposal where id=?", (pid,)).fetchone()
    assert r["status"] == "ready" and r["branch"] == f"proposal/{pid}" and r["test_output"] == "5 passed"
    assert "-x = 1" in r["diff"] and "+x = 2" in r["diff"] and r["base_commit"] == git(repo.root, "rev-parse", "main")
    assert "Faster captions" in b.editor.calls[0][0] and "https://example.org" in b.editor.calls[0][0]
    assert git(repo.root, "show", f"proposal/{pid}:engine/sma/app.py") == "x = 2"
    assert conn.execute("select sum(usd) from cost_entry").fetchone()[0] == pytest.approx(0.12)


async def test_failing_tests_mark_failed_with_output(conn, repo, tmp_path):
    pid = idea(conn)
    await builder(conn, repo, tmp_path, {"engine/sma/app.py": "x = 3\n"}, ok=False).build(pid)
    r = conn.execute("select status, test_output, error from proposal where id=?", (pid,)).fetchone()
    assert r["status"] == "failed" and "test_x" in r["test_output"] and "tests" in r["error"]


@pytest.mark.parametrize("path", ["engine/sma/migrations/0099_x.sql", "scripts/engine-boot.sh", "keys/a.json", "engine/.env"])
async def test_touching_migrations_or_boot_script_is_refused(conn, repo, tmp_path, path):
    pid = idea(conn)
    await builder(conn, repo, tmp_path, {path: "x"}).build(pid)
    r = conn.execute("select status, error from proposal where id=?", (pid,)).fetchone()
    assert r["status"] == "failed" and path in r["error"]


async def test_nothing_changed_is_failed(conn, repo, tmp_path):
    pid = idea(conn)
    await builder(conn, repo, tmp_path, {}).build(pid)
    r = conn.execute("select status, error from proposal where id=?", (pid,)).fetchone()
    assert r["status"] == "failed" and "nothing" in r["error"]


async def test_main_checkout_is_untouched(conn, repo, tmp_path):
    head = git(repo.root, "rev-parse", "HEAD")
    pid = idea(conn)
    await builder(conn, repo, tmp_path, {"engine/sma/app.py": "x = 9\n"}).build(pid)
    assert git(repo.root, "rev-parse", "HEAD") == head and git(repo.root, "branch", "--show-current") == "main"
    assert (repo.root / "engine/sma/app.py").read_text() == "x = 1\n" and await repo.clean()


async def test_a_rebuild_starts_from_a_fresh_branch(conn, repo, tmp_path):
    pid = idea(conn)
    await builder(conn, repo, tmp_path, {"engine/sma/app.py": "x = 3\n"}, ok=False).build(pid)
    conn.execute("update proposal set status='idea' where id=?", (pid,))
    await builder(conn, repo, tmp_path, {"engine/sma/app.py": "x = 4\n"}).build(pid)
    assert conn.execute("select status from proposal where id=?", (pid,)).fetchone()[0] == "ready"


def test_forbidden_paths():
    assert forbidden(["engine/sma/app.py", "skills/scene-kit/src/a.rs"]) == []
    assert forbidden(["engine/sma/migrations/0008.sql", "a/b.token", ".env.local"]) == [
        "engine/sma/migrations/0008.sql", "a/b.token", ".env.local"]


async def test_over_budget_the_agent_is_not_called(conn, repo, tmp_path):
    pid = idea(conn)
    b = Builder(conn, EventBus(conn), repo, tmp_path / "home", editor_writing({"engine/sma/app.py": "x = 2\n"}), fake_tester(),
                allowed=lambda: False)
    await b.build(pid)
    r = conn.execute("select status, error from proposal where id=?", (pid,)).fetchone()
    assert r["status"] == "failed" and "budget" in r["error"] and not b.editor.calls


def test_the_editor_cannot_run_commands():
    from sma.improve.build import TOOLS
    assert not any(t.startswith("Bash") for t in TOOLS)


def test_test_steps_follow_what_changed(tmp_path):
    from sma.improve.build import test_steps
    names = lambda changed: [s[0][-1] if s[0][0] != "sandbox-exec" else " ".join(s[0][3:]) for s in test_steps(tmp_path, changed)]
    assert names(["engine/sma/a.py"]) == ["uv run pytest -q"]
    got = names(["apps/studio/X.swift", "skills/scene-kit/src/a.rs"])
    assert got == ["uv run pytest -q", "swift test", "cargo build --offline"]
    argv, where, env = test_steps(tmp_path, ["engine/a.py"])[0]
    assert argv[:2] == ["sandbox-exec", "-p"] and "deny network" in argv[2] and str(tmp_path) in argv[2]
    assert env["UV_OFFLINE"] == "1" and not any(k.startswith("SMA_") for k in env)


async def test_the_sandbox_blocks_writes_outside_and_the_network(tmp_path):
    import asyncio
    import os
    from sma.improve.build import profile
    outside = os.path.expanduser("~/.sma-sandbox-probe")
    p = await asyncio.create_subprocess_exec(
        "sandbox-exec", "-p", profile(tmp_path), "bash", "-c",
        f"echo ok > {tmp_path}/in; echo no > {outside}; curl -s -m 3 https://example.com >/dev/null && echo NET",
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    out, _ = await p.communicate()
    assert (tmp_path / "in").exists() and not os.path.exists(outside) and b"NET" not in out
