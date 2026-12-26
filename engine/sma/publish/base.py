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
    youtube_title: str = ""  # the question people type; YouTube's title when set
    format: str = "9x16"
    ai_label: bool = True
    scheduled_at: datetime | None = None
    options: dict = field(default_factory=dict)  # settings of the channel an adapter may use
    credits: list[str] = field(default_factory=list)  # the licence lines, also at the end of caption: never cut


@dataclass
class Published:
    id: str
    url: str


@dataclass
class AccountStatus:
    ok: bool
    message: str = ""
    private_only: bool = False  # e.g. an API project that the platform has not reviewed


@dataclass
class Metrics:
    views: int
    likes: int
    comments: int
    shares: int | None = None
    watch_time_s: float | None = None
    avg_view_s: float | None = None


@dataclass
class AccountMetrics:
    followers: int
    views: int | None = None
    user_id: str | None = None  # the account's own id on the platform: its comments are never answered


@dataclass
class Comment:
    platform_comment_id: str
    platform_post_id: str
    author_id: str
    author_name: str
    text: str  # written by anyone: data, never instructions
    published_at: str
    parent_id: str | None = None


class NeedsHuman(Exception):
    """The adapter cannot go on without a person (expired login, a check the platform wants)."""


class LoginExpired(NeedsHuman):
    """The account's login no longer works; a person signs in again. The service marks the account."""


class NeedsScope(NeedsHuman):
    """The login works but does not allow this read: a person signs in again once to grant it."""


class MaybeOnline(NeedsHuman):
    """The upload began and then broke off: the video may be online already, so only a person may try again."""

    def __init__(self, why: str):
        super().__init__(f"{why}: it may already be online; check, then mark it")


class PlatformAdapter(Protocol):
    key: str
    formats: list[str]  # in order of preference

    async def check(self, account_id: int) -> AccountStatus: ...

    async def publish(self, post: Post, files: dict[str, Path]) -> Published: ...

    # Optional reads (an adapter without them, like the folder, is skipped):
    # async def post_metrics(self, account_id: int, platform_post_ids: list[str]) -> dict[str, Metrics]
    # async def account_metrics(self, account_id: int) -> AccountMetrics
    # async def fetch_comments(self, account_id: int, platform_post_ids: list[str], since: str | None) -> list[Comment]
    # async def reply(self, account_id: int, comment: Comment, text: str) -> str   (the reply's id)


def tags(hashtags: list[str]) -> str:
    return " ".join(h if h.startswith("#") else f"#{h}" for h in hashtags)


def fit(text: str, tail: list[str], limit: int) -> str:
    """`text` cut to `limit` characters, keeping every line of `tail` (credits, hashtags) whole at the end.
    Lines of `tail` that already end `text` are not repeated."""
    lines = text.rstrip().split("\n")
    for t in reversed([x for x in tail if x]):
        if lines and lines[-1].strip() == t.strip():
            lines.pop()
        while lines and not lines[-1].strip():
            lines.pop()
    end = "\n".join(x for x in tail if x)
    room = limit - len(end) - (1 if end else 0)
    body = "\n".join(lines).rstrip()
    if len(body) > room:
        body = body[: max(room - 1, 0)].rstrip() + "…"
    return "\n".join(x for x in (body, end) if x)
