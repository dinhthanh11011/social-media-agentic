"""Small named values the services keep between ticks and restarts (last learn day, last scout run)."""


def get(conn, name: str) -> str | None:
    r = conn.execute("select value from service_state where name=?", (name,)).fetchone()
    return r[0] if r else None


def put(conn, name: str, value: str) -> None:
    conn.execute("insert into service_state(name, value) values (?,?) on conflict(name) do update set value=excluded.value, "
                 "updated_at=current_timestamp", (name, value))


class Background:
    """For scheduler services whose work takes minutes: tick starts it and returns; one piece of work at a time."""
    _task = None

    @property
    def busy(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self, coro) -> None:
        import asyncio
        self._task = asyncio.get_running_loop().create_task(coro)

    async def idle(self) -> None:
        if self._task is not None:
            await self._task
