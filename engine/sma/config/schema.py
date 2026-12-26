"""Typed application config. Every field has a default (spec §7, §16)."""
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


class _G(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class Content(_G):
    language: Literal["en", "vi"] = "en"
    words_per_second: dict[str, float] = Field(default_factory=lambda: {"en": 3.0, "vi": 3.3})


class Autonomy(_G):
    publish_mode: Literal["auto", "review"] = "review"
    engage_mode: Literal["auto", "review", "off"] = "auto"
    review_timeout_hours: int = Field(24, ge=1)
    review_timeout_action: Literal["skip", "publish"] = "skip"


class SelfImprove(_G):
    soft_changes: Literal["auto", "propose", "off"] = "auto"
    skill_changes: Literal["propose", "off"] = "propose"
    code_changes: Literal["propose", "off"] = "propose"
    experiments_enabled: bool = True
    rnd_schedule: Literal["daily", "weekly", "off"] = "weekly"


def _zone(v: str) -> str:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        ZoneInfo(v)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError(f"unknown time zone {v!r}; use a name such as America/New_York") from None
    return v


class Cadence(_G):
    videos: int = Field(1, ge=0)
    days: int = Field(1, ge=1)
    posting_windows: list[str] = Field(default_factory=lambda: ["11:00-13:00", "19:00-22:00"])
    timezone: Annotated[str, AfterValidator(_zone)] = "America/New_York"
    min_gap_minutes: int = Field(180, ge=0)
    max_per_day: int = Field(3, ge=0)
    auto_produce: bool = True  # start a new video whenever fewer than `lead_days` of videos are made or waiting
    lead_days: int = Field(2, ge=1, le=7)


class Budget(_G):
    monthly_cap_usd: float = Field(50.0, ge=0)
    per_video_cap_usd: float = Field(2.0, ge=0)
    on_exceed: Literal["pause", "downgrade_models"] = "pause"


class Models(_G):
    llm_auth: Literal["claude_cli", "api_key"] = "claude_cli"
    concurrency: int = Field(2, ge=1)
    by_step: dict[str, str] = Field(
        default_factory=lambda: {"default": "sonnet", "script": "opus", "scenes": "opus"})


class Limits(_G):
    renders: int = Field(1, ge=1)
    browsers: int = Field(1, ge=1)


class Video(_G):
    min_seconds: int = Field(60, ge=5)
    max_seconds: int = Field(90, ge=5)
    formats: list[Literal["9x16", "16x9", "1x1", "4x5"]] = Field(default_factory=lambda: ["9x16"], min_length=1)
    render_mode: Literal["kit", "bespoke", "auto"] = "kit"
    tts_provider: Literal["auto", "edge", "local"] = "auto"
    voice: dict[str, str] = Field(
        default_factory=lambda: {"en": "en-US-AndrewNeural", "vi": "vi-VN-HoaiMyNeural"})
    local_voice: dict[str, str] = Field(default_factory=lambda: {"en": "am_michael", "vi": "Minh Đức"})
    tts_rate: str = Field("+8%", pattern=r"^[+-]\d{1,2}%$")
    music: bool = True
    visual_sources: Literal["ai_image", "stock", "both", "none"] = "both"
    characters: Literal["off", "recurring"] = "off"
    qc_min_score: int = Field(7, ge=0, le=10)
    qc_max_loops: int = Field(2, ge=0)


class Research(_G):
    sources: list[str] = Field(default_factory=lambda: ["google_trends", "wikipedia", "reddit", "news"])
    country: dict[str, str] = Field(default_factory=lambda: {"en": "US", "vi": "VN"})
    refresh_hours: int = Field(6, ge=1)


class Engagement(_G):
    reply_own_comments: bool = True
    replies_per_day: int = Field(30, ge=0)
    likes_per_day: int = Field(40, ge=0)
    watch_minutes_per_day: int = Field(20, ge=0)
    human_delay_range: list[float] = Field(default_factory=lambda: [4, 25])


class Publishing(_G):
    adapter: Literal["browser", "api", "android"] = "browser"
    ai_label: Literal[True] = True
    youtube_privacy: Literal["private", "unlisted", "public"] = "private"
    tiktok_mode: Literal["inbox", "direct"] = "inbox"
    tiktok_privacy: Literal["SELF_ONLY", "MUTUAL_FOLLOW_FRIENDS", "FOLLOWER_OF_CREATOR", "PUBLIC_TO_EVERYONE"] = "SELF_ONLY"
    attach_products: bool = False
    warmup_days: int = Field(3, ge=0)
    max_shoppable_per_day: int = Field(3, ge=0)
    # The browser that sign-in pages open in: an app name such as "Brave Browser"; empty = the Mac's default browser.
    youtube_daily_units: int = Field(10000, ge=0)  # the Google Cloud project's daily quota; reads keep 20 % free for uploads
    sign_in_browser: str = Field("", max_length=60, pattern=r"^[\w .()-]*$")


class Notifications(_G):
    macos: bool = True
    telegram: bool = False
    telegram_chat_id: str = Field("", max_length=40)  # your chat with the bot: message the bot, then open getUpdates
    events: list[str] = Field(default_factory=lambda: ["needs_human", "run_failed", "budget_blocked", "login_expired",
                                                       "comment_drafted", "proposal_ready", "upgrade_failed"])


class AppConfig(_G):
    content: Content = Field(default_factory=Content)
    autonomy: Autonomy = Field(default_factory=Autonomy)
    self_improve: SelfImprove = Field(default_factory=SelfImprove)
    cadence: Cadence = Field(default_factory=Cadence)
    budget: Budget = Field(default_factory=Budget)
    models: Models = Field(default_factory=Models)
    limits: Limits = Field(default_factory=Limits)
    video: Video = Field(default_factory=Video)
    research: Research = Field(default_factory=Research)
    engagement: Engagement = Field(default_factory=Engagement)
    publishing: Publishing = Field(default_factory=Publishing)
    notifications: Notifications = Field(default_factory=Notifications)


def json_schema() -> dict:
    return AppConfig.model_json_schema()
