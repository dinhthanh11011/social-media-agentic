import pytest


@pytest.fixture(autouse=True)
def sma_home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("SMA_HOME", str(home))
    monkeypatch.setenv("SMA_TOKEN", "test-token")
    return home


import keyring
from keyring.backend import KeyringBackend


class MemoryKeyring(KeyringBackend):
    priority = 1

    def __init__(self):
        super().__init__()
        self.data = {}

    def get_password(self, service, username):
        return self.data.get((service, username))

    def set_password(self, service, username, password):
        self.data[(service, username)] = password

    def delete_password(self, service, username):
        self.data.pop((service, username), None)


@pytest.fixture(autouse=True)
def memory_keyring():
    kr = MemoryKeyring()
    keyring.set_keyring(kr)
    return kr


@pytest.fixture
def conn():
    from sma import db, paths
    c = db.connect(paths.db_path())
    db.migrate(c)
    yield c
    c.close()
