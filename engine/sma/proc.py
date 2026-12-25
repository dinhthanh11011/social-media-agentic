"""Child processes that never outlive the step that started them."""
import asyncio
import contextlib
import os
import signal


@contextlib.asynccontextmanager
async def child(*argv, **kw):
    """A program in its own process group. Leaving the block early (a cancelled step) ends it and all it has started."""
    p = await asyncio.create_subprocess_exec(*map(str, argv), start_new_session=True, **kw)
    try:
        yield p
    finally:
        if p.returncode is None:
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(p.pid, signal.SIGKILL)
            await p.wait()
