import asyncio
import json
import stat

import httpx

from sma import keys, secrets
from sma.publish import oauth, tiktok


def test_keys_folder_fills_an_empty_keychain(tmp_path):
    (tmp_path / "client_secret_575-abc.apps.googleusercontent.com.json").write_text(
        json.dumps({"installed": {"client_id": "cid", "client_secret": "s"}}))  # the file Google offers, as it is
    (tmp_path / "tiktok_client.json").write_text(json.dumps({"client_key": "ck", "client_secret": "cs"}))
    (tmp_path / "gemini_api_key.txt").write_text("g-123\n")
    (tmp_path / "README.md").write_text("not a key")
    assert sorted(keys.import_keys(tmp_path)) == ["gemini_api_key", "tiktok_client", "youtube_client"]
    assert json.loads(secrets.get_secret("youtube_client"))["installed"]["client_id"] == "cid"
    assert secrets.get_secret("gemini_api_key") == "g-123"


def test_the_keychain_wins_over_an_old_file(tmp_path):
    secrets.set_secret("gemini_api_key", "new")
    (tmp_path / "gemini_api_key.txt").write_text("old")
    assert keys.import_keys(tmp_path) == []
    assert secrets.get_secret("gemini_api_key") == "new"


def test_a_broken_json_key_is_skipped(tmp_path):
    (tmp_path / "tiktok_client.json").write_text("{not json")
    assert keys.import_keys(tmp_path) == []
    assert not secrets.has_secret("tiktok_client")


def test_export_for_a_new_mac(tmp_path):
    secrets.set_secret("tiktok_client", json.dumps({"client_key": "ck"}))
    secrets.set_secret("gemini_api_key", "g")
    out = tmp_path / "keys"
    assert sorted(keys.export_keys(out)) == ["gemini_api_key", "tiktok_client"]
    assert json.loads((out / "tiktok_client.json").read_text()) == {"client_key": "ck"}
    assert (out / "gemini_api_key.txt").read_text() == "g"
    for f in out.iterdir():
        assert stat.S_IMODE(f.stat().st_mode) == 0o600
    assert stat.S_IMODE(out.stat().st_mode) == 0o700


async def test_tiktok_sign_in_comes_back_to_the_registered_address():
    seen = {}

    def build(redirect, state):
        seen["redirect"], seen["state"] = redirect, state
        return "https://example.test/auth", "v"

    async def open_url(url):
        async with httpx.AsyncClient() as h:
            await h.get(seen["redirect"], params={"code": "c1", "state": seen["state"]})
    code, _, redirect = await oauth.receive_code(build, open_url, path="/callback/", port=tiktok.REDIRECT_PORT, timeout=5)
    assert code == "c1" and redirect == tiktok.REDIRECT == f"http://127.0.0.1:{tiktok.REDIRECT_PORT}/callback/"
