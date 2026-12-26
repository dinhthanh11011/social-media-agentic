"""Secrets in the macOS Keychain (service SocialAgentic). Values never leave this module except to callers."""
import os
import secrets as _rand

import keyring
import keyring.errors

SERVICE = "SocialAgentic"
ALLOWED = ("gemini_api_key", "pexels_api_key", "anthropic_api_key", "telegram_bot_token", "youtube_client", "tiktok_client")


def _check(name: str) -> None:
    if name not in ALLOWED:
        raise ValueError(f"unknown secret {name}")


def get_secret(name: str) -> str | None:
    _check(name)
    return keyring.get_password(SERVICE, name)


def set_secret(name: str, value: str) -> None:
    _check(name)
    keyring.set_password(SERVICE, name, value)


def has_secret(name: str) -> bool:
    return bool(get_secret(name))


def get_account_token(account_id: int) -> str | None:
    """The platform login of one account (JSON). Never sent to Studio, logs or prompts."""
    return keyring.get_password(SERVICE, f"account-token-{int(account_id)}")


def set_account_token(account_id: int, value: str) -> None:
    keyring.set_password(SERVICE, f"account-token-{int(account_id)}", value)


def delete_account_token(account_id: int) -> None:
    try:
        keyring.delete_password(SERVICE, f"account-token-{int(account_id)}")
    except keyring.errors.PasswordDeleteError:
        pass


def engine_token() -> str:
    env = os.environ.get("SMA_TOKEN")
    if env:
        return env
    tok = keyring.get_password(SERVICE, "engine-token")
    if not tok:
        tok = _rand.token_urlsafe(32)
        keyring.set_password(SERVICE, "engine-token", tok)
    _write_token_file(tok)
    return tok


def _write_token_file(tok: str) -> None:
    """Studio reads this (0600) instead of the Keychain: an ad-hoc signed app would re-prompt after every build."""
    from . import paths
    f = paths.home() / "engine.token"
    if f.exists() and f.read_text() == tok:
        return
    fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as h:
        h.write(tok)
    os.chmod(f, 0o600)
