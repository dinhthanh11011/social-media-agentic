"""What a platform adapter does: say whether its account works, and publish one post."""
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Protocol


@dataclass
class Post:
    id: int
    content_id: int
    account_id: int
    title: str
    caption: str  # the full text: caption, then the credits
    hashtags: list[str] = field(default_factory=list)
    youtube_description: str = ""
    format: str = "9x16"
    ai_label: bool = True
    scheduled_at: datetime | None = None
    options: dict = field(default_factory=dict)  # settings of the channel an adapter may use


@dataclass
class Published:
    id: str
    url: str


@dataclass
class AccountStatus:
    ok: bool
    message: str = ""
    private_only: bool = False  # e.g. an API project that the platform has not reviewed


class NeedsHuman(Exception):
    """The adapter cannot go on without a person (expired login, a check the platform wants)."""


class LoginExpired(NeedsHuman):
    """The account's login no longer works; a person signs in again. The service marks the account."""


class PlatformAdapter(Protocol):
    key: str
    formats: list[str]  # in order of preference

    async def check(self, account_id: int) -> AccountStatus: ...

    async def publish(self, post: Post, files: dict[str, Path]) -> Published: ...


def tags(hashtags: list[str]) -> str:
    return " ".join(h if h.startswith("#") else f"#{h}" for h in hashtags)
