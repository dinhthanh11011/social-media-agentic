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
