# Phase 1 handoff — resume here

Last update: 2026-12-26 10:00 (Asia/Ho_Chi_Minh). Branch: `main` (phases 1–3 in PR #1, keys + TikTok app in PR #2).
Local commits on main NOT pushed yet (ask before pushing): search (12b1d6d), TikTok one-chunk fix, multi-account channels,
sign-in browser, YouTube channel branding, channel assets.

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
- Phase 2: done except the cost box ($1.73 per vi video, $1.60-1.82 en, against a $1 cap): the user decides whether to raise
  `per_video_cap_usd` or drop the drawn pictures. VI voice is now VieNeu "Minh Đức". Pexels has stopped issuing keys; keyless sources cover it.
- Phase 3 (`docs/superpowers/plans/2026-12-26-phase3-review-publish.md`, ledger `.superpowers/sdd/2026-12-26-phase3-review-publish/`):
  Tasks 1-6 complete, Task 7 folder acceptance passed. Open: whole-branch review fixes, then real YouTube/TikTok uploads, which need the user to
  create a free Google Cloud OAuth client and a TikTok developer app and say go.
- Phase 3 done: review fixes in, real private uploads worked (YouTube post 1, TikTok inbox post 2).
- Live setup: channel 1 "Why?" (en) posts to account 1 TikTok @why.daily.science and account 2 YouTube "Why?"
  (UCB94hLshLHlm9bCmUF9YOhg, scopes youtube.upload + youtube.force-ssl). Sign-in pages open in Brave
  (`publishing.sign_in_browser`). YouTube About/keywords/banner set with `sma youtube-channel`; the avatar can't be set
  by API: upload `assets/channel-why-avatar.png` in YouTube Studio by hand. After 2027-01-02 the TikTok nickname may change again.
- Next: `docs/superpowers/plans/2026-12-26-phase4-engage-metrics.md` (TikTok scopes user.info.stats, video.list are in the
  developer app but not yet in the engine's SCOPES).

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
