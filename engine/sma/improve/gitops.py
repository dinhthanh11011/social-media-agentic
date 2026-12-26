"""The few git operations proposals need, on the repo the engine runs from. Nothing here pushes."""
import asyncio
from pathlib import Path

# Rolling back resets git only: a migration (the database) or the boot wrapper (which does the rollback) cannot be undone,
# and secrets never go in a commit.
FORBIDDEN = ("engine/sma/migrations/", "scripts/engine-boot.sh", "keys/", ".env", ".token")
MAX_DIFF = 200_000
BOT = ["-c", "user.name=Social Agentic", "-c", "user.email=agent@socialagentic.local"]


def forbidden(paths: list[str]) -> list[str]:
    def bad(p: str) -> bool:
        p = p.lower()  # APFS ignores case: Scripts/Engine-Boot.sh is the same file
        name = p.rsplit("/", 1)[-1]
        return any(p.startswith(f) for f in FORBIDDEN if f.endswith("/") or "/" in f) or name.startswith(".env") \
            or name.endswith(".token")
    return [p for p in paths if bad(p)]


class GitError(Exception):
    pass


class Repo:
    def __init__(self, root: Path):
        self.root = Path(root)

    async def git(self, *args: str, cwd: Path | None = None, check: bool = True) -> str:
        p = await asyncio.create_subprocess_exec("git", *BOT, "-C", str(cwd or self.root), *args,
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        out, err = await p.communicate()
        if check and p.returncode:
            raise GitError(f"git {' '.join(args)}: {err.decode(errors='replace').strip()[:400]}")
        return out.decode(errors="replace").strip()

    async def head(self, ref: str = "HEAD") -> str:
        return await self.git("rev-parse", ref)

    async def branch(self) -> str:
        return await self.git("branch", "--show-current")

    async def clean(self) -> bool:
        return not await self.git("status", "--porcelain", "--untracked-files=no")

    async def worktree(self, branch: str, path: Path, start: str = "main") -> None:
        await self.drop(branch, path)
        path.parent.mkdir(parents=True, exist_ok=True)
        await self.git("worktree", "add", "-q", "-b", branch, str(path), start)

    async def drop(self, branch: str, path: Path) -> None:
        """Remove a worktree and its branch if they are there (a rebuild starts fresh)."""
        if path.exists():
            await self.git("worktree", "remove", "--force", str(path), check=False)
        await self.git("worktree", "prune", check=False)
        await self.git("branch", "-D", branch, check=False)

    async def commit_all(self, cwd: Path, message: str) -> bool:
        await self.git("add", "-A", cwd=cwd)
        if not await self.git("status", "--porcelain", cwd=cwd):
            return False
        await self.git("commit", "-qm", message, cwd=cwd)
        return True

    async def changed(self, base: str, branch: str) -> list[str]:
        out = await self.git("diff", "--name-only", "--no-renames", f"{base}...{branch}")  # a rename lists both sides
        return [x for x in out.splitlines() if x]

    async def diff(self, base: str, branch: str) -> str:
        d = await self.git("diff", f"{base}...{branch}")
        return d if len(d) <= MAX_DIFF else d[:MAX_DIFF] + "\n… (cut: the diff is longer)"

    async def merges_cleanly(self, branch: str, onto: str = "main") -> bool:
        """A trial merge in memory: the work tree and the index are not touched."""
        p = await asyncio.create_subprocess_exec("git", "-C", str(self.root), "merge-tree", "--write-tree", "--quiet", onto, branch,
                                                 stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        return await p.wait() == 0

    async def merge(self, branch: str, message: str) -> str:
        base = await self.head()
        try:
            await self.git("merge", "--no-ff", "-m", message, branch)
        except GitError:
            await self.git("merge", "--abort", check=False)
            await self.git("reset", "-q", "--hard", base, check=False)
            raise
        return await self.head()

    async def reset_hard(self, commit: str) -> None:
        await self.git("reset", "--hard", commit)
