# Phase 1 handoff — resume here

Last update: 2026-12-26 01:4x (Asia/Ho_Chi_Minh). Branch: `phase1-foundation`. `main` holds spec + plans only.

## How to resume ("làm tiếp")
1. Read: spec `docs/superpowers/specs/2026-12-25-social-media-agentic-design.md`,
   plan `docs/superpowers/plans/2026-12-25-phase1-foundation.md`, roadmap `docs/superpowers/plans/roadmap.md`.
2. Ledger (git-ignored, local): `.superpowers/sdd/2026-12-25-phase1-foundation/progress.md` — tasks with
   `Task N: complete` are DONE. Execution mode: superpowers:executing-plans (native/inline), user chose it.
3. Continue at the first unchecked item below.

## Status
- Tasks 1–13: complete (see ledger). Studio UI was redesigned in the same change; rules in `docs/notes/studio-ui.md`,
  screenshots `docs/notes/phase1/ui-*.png`.
- Task 14: complete; review findings fixed. Only open item: bootstrap on a clean machine.
- Phase 2: built and run end to end (4 en + 1 vi videos, sheets in `docs/notes/phase2/`). Open: someone listens to the videos, a Pexels key, and
  the cost ($1.60-1.82 per video against a $1 limit; see the roadmap).
- Next: `docs/superpowers/plans/2026-12-26-phase3-review-publish.md`. Its Task 6 needs the user's decision first (official APIs or a browser).

## Not checked by hand
Automatic clicking is blocked on this Mac (no Accessibility permission), so buttons were not clicked. The calls behind
them pass in `LiveEngineTests` (edit workflow, override/reset settings, edit channel, approve, rerun). Click through once:
typing in the terminal, drag to reorder steps, colour pickers, saving an API key.

## Known observations / for final message
- User may have seen a macOS Keychain dialog during Task 11 (a `security` read hung on a GUI prompt; it was stopped).
- Once, a deep link right after launch showed the Analytics page; not reproducible afterwards (logged page changes were correct).
- Agent-step terminals show raw stream-json (readable text is already in run-detail logs); prettier view = possible later polish.
- Engine runs as LaunchAgent `com.socialagentic.engine` (scripts/launchagent.sh); Studio bundle: `scripts/bundle-studio.sh` → `build/Studio.app`.
- An interactive Claude terminal `t2` may still be running in the engine (harmless; ends with engine restart).

## Task 14 pointers
The LaunchAgent engine must be restarted once to load the new `cols`/`rows` of `POST /terminals` (ends open terminals).
Do NOT merge or push to main without asking.
