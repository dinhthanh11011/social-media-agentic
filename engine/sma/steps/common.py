"""What several video steps need: the channel as prompt variables, and the project folder of the run."""
import json

from .. import repo
from ..video.project import VideoProject
from ..workflow.errors import StepFailed
from ..workflow.steps import StepContext

LANGUAGES = {"en": "English", "vi": "Vietnamese"}


def project(ctx: StepContext) -> VideoProject:
    return VideoProject.of_run(ctx.run_dir)


def channel(ctx: StepContext) -> repo.Channel:
    ch = repo.get_channel(ctx.conn, ctx.channel_id) if ctx.channel_id else None
    if ch is None:
        raise StepFailed("a video needs a channel: start this workflow from a channel")
    return ch


def channel_vars(ctx: StepContext) -> dict:
    ch = channel(ctx)
    acc = repo.get_account(ctx.conn, ch.account_id)
    persona = {k: v for k, v in ch.persona.items() if v and k not in ("banned", "banned_words")}
    banned = banned_words(ch)
    handle = (acc.handle if acc else "").strip().lstrip("@")
    return {"channel": ch.name, "channel_topic": ch.topic or ch.name,
            "persona": json.dumps(persona, ensure_ascii=False) if persona else "a curious, warm friend who explains clearly",
            "banned": ", ".join(banned) or "none", "playbook": ch.playbook_md.strip() or "nothing recorded yet",
            "handle": f"@{handle}" if handle else ch.name, "language": LANGUAGES[ctx.config.content.language],
            "experiment": experiment_text(ctx.params)}


def experiment_text(params: dict) -> str:
    """The A/B variant this run belongs to, as one line the writers follow; empty outside an experiment."""
    e = (params or {}).get("experiment") or {}
    return f"This video tests {e['dimension']}: {e['hint']}" if e.get("dimension") and e.get("hint") else ""


def banned_words(ch: repo.Channel) -> list[str]:
    b = ch.persona.get("banned_words") or ch.persona.get("banned") or []
    return [w.strip() for w in (b.split(",") if isinstance(b, str) else b) if w.strip()]


def feedback_block(ctx: StepContext) -> str:
    if not ctx.feedback:
        return ""
    return "A later check sent this back. Fix exactly this and keep what already works:\n" + "\n".join(f"- {n}" for n in ctx.feedback)
