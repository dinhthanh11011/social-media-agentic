"""Small named values the services keep between ticks and restarts (last learn day, last scout run)."""


def get(conn, name: str) -> str | None:
    r = conn.execute("select value from service_state where name=?", (name,)).fetchone()
    return r[0] if r else None


def put(conn, name: str, value: str) -> None:
    conn.execute("insert into service_state(name, value) values (?,?) on conflict(name) do update set value=excluded.value, "
                 "updated_at=current_timestamp", (name, value))
