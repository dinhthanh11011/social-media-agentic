# Phase 1 handoff — resume here

Last update: 2026-12-25 17:0x (Asia/Ho_Chi_Minh). Branch: `phase1-foundation` (pushed). `main` holds spec + plans only.

## How to resume ("làm tiếp")
1. Read: spec `docs/superpowers/specs/2026-12-25-social-media-agentic-design.md`,
   plan `docs/superpowers/plans/2026-12-25-phase1-foundation.md`, roadmap `docs/superpowers/plans/roadmap.md`.
2. Ledger (git-ignored, local): `.superpowers/sdd/2026-12-25-phase1-foundation/progress.md` — tasks with
   `Task N: complete` are DONE. Execution mode: superpowers:executing-plans (native/inline), user chose it.
3. Continue at the first unchecked item below.

## Status
- Tasks 1–11: complete (see ledger).
- Task 12 (Studio shell, workflows, run detail, terminals): code committed; ledger `complete` line still to be
  written with `task-done` after the remaining checks below (BASE = 1f8d302).
- Task 13 (Channels + Settings views): NOT started — `ChannelsView.swift`, `SettingsView.swift` are stubs.
- Task 14 (acceptance, final review, roadmap ticks, finishing branch): NOT started.
- Phase 2 plan exists: `docs/superpowers/plans/2026-12-25-phase2-video-pipeline.md` (not started).

## Task 12 — remaining
- [ ] PTY size: `TerminalPane` sends a fixed resize `[140,40]`; Claude's TUI lines mis-wrap when the pane size differs.
      Fix: compute cols/rows from the view (SwiftTerm 1.99 `TerminalView` reports via
      `terminalDelegate.sizeChanged(source:newCols:newRows:)`; `send` already overridden in `RemoteTerminalView`).
      Either adopt `TerminalViewDelegate` on the coordinator (many required methods) or override `setFrameSize`
      and derive cols/rows from font cell size, then send `{"resize":[cols,rows]}`.
- [ ] Verify WorkflowEditor: open `socialagentic://workflow/demo`, toggle `notes` off, Save → new version; screenshot.
- [ ] Verify rerun-from on a finished run; screenshot.
- [ ] `swift test` (apps/studio) + `uv run pytest -q` (engine) green, then
      `task-done PLAN 12 1f8d302 -- bash -c 'cd apps/studio && swift test 2>&1 | tail -1 && cd ../../engine && uv run pytest -q'`.
- [ ] Add the Task 12 ruling lines below to the ledger (not yet written there).

### Task 12 rulings (to copy into ledger)
- Task 12: Ruling: main scene is `Window("Studio", id:"main")` not WindowGroup — deep links opened a new window each time — low
- Task 12: Ruling: added deep links `socialagentic://run/<id>`, `workflow/<name>`, `terminal/<id>` (DeepLink in StudioCore, tested) — low
- Task 12: Ruling: terminals live INSIDE the main window (new sidebar page "Terminals": list + live pane + "New Claude terminal"); separate terminal window removed — user asked "terminal in app" — low
- Task 12: Ruling: SwiftTerm pinned `exact: 1.99.6` (1.21.0 needs Metal toolchain, not installed). 1.99 renderer pauses drawing while the window is fully occluded — this was the "blank terminal" — low
- Task 12: Ruling: uvicorn logs redact `token=` query values (RedactToken filter, RED/GREEN test); old log lines were sed-redacted — the engine token was in the log before the fix — medium (rotate token if log was shared)
- Task 12: Ruling: approve/reject only when step is `waiting_approval` → InvalidTransition → HTTP 409 (RED/GREEN) — low
- Task 12: Ruling: gated step gets `finished_at` when its work ends; approve doesn't overwrite it (RED/GREEN) — low
- Task 12: Ruling: TerminalPane sends fixed resize [140,40] — TEMPORARY, see remaining item — medium (TUI wrapping)

## Known observations / for final message
- User may have seen a macOS Keychain dialog during Task 11 (a `security` read hung on a GUI prompt; it was stopped).
- Once, a deep link right after launch showed the Analytics page; not reproducible afterwards (logged page changes were correct).
- Agent-step terminals show raw stream-json (readable text is already in run-detail logs); prettier view = possible later polish.
- Engine runs as LaunchAgent `com.socialagentic.engine` (scripts/launchagent.sh); Studio bundle: `scripts/bundle-studio.sh` → `build/Studio.app`.
- An interactive Claude terminal `t2` may still be running in the engine (harmless; ends with engine restart).

## Task 13 / 14 pointers
See plan Tasks 13–14. Task 13 must include: per-channel language picker writing `content.language` at channel scope (user request),
cadence/autonomy/self-improve overrides at every scope, `publishing.ai_label` shown locked true, secrets section (no values ever displayed).
Task 14: `make test`, usage-limit sim (fake_claude FAKE_MODE=limit) + budget block, roadmap ticks with evidence,
final whole-branch review via `review-package` on the most capable model, one fix pass, finishing-a-development-branch
(do NOT merge/push to main without asking).
