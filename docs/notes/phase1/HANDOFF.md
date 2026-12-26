# Phase 1 handoff — resume here

Last update: 2026-12-26 11:30 (Asia/Ho_Chi_Minh). main has PRs #1–#3 (phases 1–3, keys, channels/branding) and, locally only, the
deferred-minor fixes (a22a4ac). Phase 4 is on branch `phase4-engage-metrics` (NOT pushed; ask before push/PR/merge).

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
- Phase 4 (`docs/superpowers/plans/2026-12-26-phase4-engage-metrics.md`, ledger `.superpowers/sdd/2026-12-26-phase4-engage-metrics/`):
  Tasks 1–5 complete, final review fixed. Live engine runs the branch (DB user_version 6, backups app.db.before-0005/0006).
  `autonomy.engage_mode` was set to `review` globally on the live engine (no reply goes out without the user).
  Phase 5 (branch phase5-learn-improve, not pushed): learn (daily 04:00 channel time), A/B experiments, proposals
  (soft/skill/code), build on worktree branch, apply = merge + restart via scripts/engine-boot.sh (rolls back after 3 failed
  starts), weekly rnd_scout. Live engine runs it since 2026-12-26 (migration 7, LaunchAgent now starts engine-boot.sh).
  Live: playbook written, hook experiment running, 7 scout ideas waiting in Proposals.
  PR #4 merged 2026-12-26 (ac1c831). Phase 4 items all verified live (reply sent, Telegram test sent); waiting on user acceptance, then Phase 5 plan.
  Branch youtube-wide: YouTube prefers 16:9, render adds each platform's shape. Test video 5izWoU2apVg set to unlisted so comments can be tried.
  TikTok reconnected 2026-12-26 with the reading scopes (followers read). Waiting on the user:
  (2) a real comment to answer: test video is private (comments off) — needs an unlisted/public video and a comment;
  (3) Telegram: bot via BotFather, token in Settings → API keys, chat id in Notifications, then Send test.
  Optional: reconnect YouTube once more + enable "YouTube Analytics API" in Google Cloud for watch time.
- Phase 5 merged (PR #6, 7a7b8fb). Phase 6 = "grow the Why? channel" (`docs/superpowers/plans/2026-12-26-phase6-grow-channel.md`,
  branch phase6-grow-channel, ledger `.superpowers/sdd/...` deleted after review). The owner deferred the VN channel, TikTok Shop,
  multi-channel and proxies (memory: vn-channel-deferred). Built: ProducerService (videos on the cadence, buffer `cadence.lead_days`,
  hold after an unreviewed skip until a video is started by hand), review timeout, mascot in scene-kit + `character` step,
  Gemini fail-soft, TikTok error messages, loop/hook prompt rules. Live engine runs the branch since 2026-12-26
  (backup app.db.before-phase6); channel 1 has video.characters=recurring and brand logo "?". First auto video: run 5 /
  content 2 "Why do your fingers get wrinkly in water?", QC 7.0, $2.66, waiting for review. Scout proposals 2–8 closed.
- TikTok account region is Vietnam and cannot be changed (TikTok sets it at sign-up; settings page has no option).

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
