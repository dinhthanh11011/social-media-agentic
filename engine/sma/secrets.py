"""Secrets in the macOS Keychain (service SocialAgentic). Values never leave this module except to callers."""
import os
import secrets as _rand

import keyring

SERVICE = "SocialAgentic"
ALLOWED = ("gemini_api_key", "pexels_api_key", "anthropic_api_key", "telegram_bot_token")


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


def engine_token() -> str:
    env = os.environ.get("SMA_TOKEN")
    if env:
        return env
    tok = keyring.get_password(SERVICE, "engine-token")
    if not tok:
        tok = _rand.token_urlsafe(32)
        keyring.set_password(SERVICE, "engine-token", tok)
    return tok
