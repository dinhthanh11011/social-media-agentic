import pytest


@pytest.fixture(autouse=True)
def sma_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("SMA_HOME", str(home))
    monkeypatch.setenv("SMA_TOKEN", "test-token")
    return home
