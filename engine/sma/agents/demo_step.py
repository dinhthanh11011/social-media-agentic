"""demo.claude: proves the agent loop end to end (terminal, progress reporting, cost)."""
from ..workflow.errors import StepFailed
from ..workflow.steps import StepContext, step_type
from .claude_cli import ClaudeSession
from .terminals import TerminalHub

PROMPT = ("You are testing a progress reporter. Run these shell commands one at a time with the Bash tool: "
          "`sma progress 20 step1`, then `sma progress 60 step2`, then `sma progress 100 done`. "
          "Then reply with exactly DONE.")


@step_type("demo.claude")
async def demo_claude(ctx: StepContext) -> dict:
    hub = TerminalHub.instance
    if hub is None:
        raise StepFailed("terminal hub not running")
    model = ctx.config.models.by_step.get("demo", ctx.config.models.by_step["default"])
    res = await ClaudeSession(hub, ctx.params.get("prompt", PROMPT), ctx.workdir, model,
                              ["Bash(sma progress:*)"], title=f"run {ctx.run_id} · {ctx.step_id}").run(ctx)
    return {"text": res.text, "cost_usd": res.cost_usd, "terminal_id": res.terminal_id}
