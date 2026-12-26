import asyncio

import httpx

from sma.publish import oauth


async def test_a_stray_request_does_not_end_the_sign_in():
    async def opener(url):
        q = httpx.URL(url).params
        redirect, state = q["redirect_uri"], q["state"]
        async with httpx.AsyncClient() as h:
            stray = await h.get(f"{redirect}?code=evil&state=wrong")  # another program on this Mac
            assert "did not" in stray.text
            await h.get(f"{redirect}/favicon.ico")
            ok = await h.get(f"{redirect}?code=good&state={state}")
            assert "Signed in." in ok.text

    def build(redirect, state):
        return str(httpx.URL("https://example.test/auth", params={"redirect_uri": redirect, "state": state})), "v"

    code, verifier, _ = await asyncio.wait_for(oauth.receive_code(build, opener, timeout=5), 10)
    assert (code, verifier) == ("good", "v")


async def test_a_cancelled_sign_in_does_not_say_signed_in():
    pages = []

    async def opener(url):
        q = httpx.URL(url).params
        async with httpx.AsyncClient() as h:
            pages.append((await h.get(f"{q['redirect_uri']}?error=access_denied&state={q['state']}")).text)

    def build(redirect, state):
        return str(httpx.URL("https://example.test/auth", params={"redirect_uri": redirect, "state": state})), "v"

    try:
        await oauth.receive_code(build, opener, timeout=5)
    except RuntimeError as e:
        assert "cancelled" in str(e)
    else:
        raise AssertionError("a cancelled sign-in must fail")
    assert "Signed in." not in pages[0] and "cancelled" in pages[0]
