import pytest

from sma import secrets


def test_secret_roundtrip():
    assert not secrets.has_secret("pexels_api_key")
    secrets.set_secret("pexels_api_key", "k")
    assert secrets.get_secret("pexels_api_key") == "k"
    assert secrets.has_secret("pexels_api_key")


def test_secret_name_whitelist():
    with pytest.raises(ValueError):
        secrets.set_secret("nope", "x")


def test_engine_token_env_override(monkeypatch):
    monkeypatch.setenv("SMA_TOKEN", "abc")
    assert secrets.engine_token() == "abc"


def test_engine_token_generated_and_stable(monkeypatch):
    monkeypatch.delenv("SMA_TOKEN")
    t = secrets.engine_token()
    assert len(t) >= 32 and secrets.engine_token() == t


def test_engine_token_written_to_private_file(monkeypatch):
    import stat

    from sma import paths
    monkeypatch.delenv("SMA_TOKEN")
    t = secrets.engine_token()
    f = paths.home() / "engine.token"
    assert f.read_text() == t
    assert stat.S_IMODE(f.stat().st_mode) == 0o600
