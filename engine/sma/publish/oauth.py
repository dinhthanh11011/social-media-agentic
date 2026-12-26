"""Sign-in for a desktop app (RFC 8252): a one-time server on 127.0.0.1 receives the platform's redirect with the code."""
import asyncio
import secrets as _rand
from urllib.parse import parse_qs, urlparse

DONE_PAGE = (b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\n\r\n"
             b"<!doctype html><title>Social Agentic</title><body style='font:16px system-ui;padding:40px'>"
             b"<h2>Signed in.</h2><p>You can close this tab and go back to Studio.</p></body>")


async def receive_code(build, open_url, path: str = "", timeout: float = 300, port: int = 0) -> tuple[str, str, str]:
    """`build(redirect_uri, state)` returns (url, verifier). Opens the url and waits for the redirect.
    `port` 0 takes any free port (Google allows that); a platform that checks the exact address gets a fixed one.
    Returns (code, verifier, redirect_uri)."""
    state = _rand.token_urlsafe(24)
    got: asyncio.Future = asyncio.get_running_loop().create_future()

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            line = (await reader.readline()).decode(errors="replace")
            while (await reader.readline()) not in (b"\r\n", b"\n", b""):
                pass
            q = parse_qs(urlparse(line.split(" ")[1] if " " in line else "/").query)
            writer.write(DONE_PAGE)
            await writer.drain()
            if not got.done() and ("code" in q or "error" in q):
                got.set_result(q)
        finally:
            writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", port)
    redirect = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}{path}"
    url, verifier = build(redirect, state)
    try:
        opener = asyncio.ensure_future(open_url(url))
        q = await asyncio.wait_for(got, timeout)
        await opener
    finally:
        server.close()
    if q.get("state", [""])[0] != state:
        raise RuntimeError("the sign-in came back with a different state: it was not started here, so it was ignored")
    if "error" in q:
        raise RuntimeError(f"the sign-in was cancelled: {q['error'][0]}")
    return q["code"][0], verifier, redirect
