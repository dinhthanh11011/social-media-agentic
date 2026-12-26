# Phase 6: Grow the "Why?" channel — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The engine makes videos for the "Why?" channel on its own, on the cadence's schedule. Each one waits for the owner's approval (a setting) and carries a recurring mascot, plus the free scout ideas that make videos better.

**Architecture:**
- A `ProducerService` joins the scheduler tick. It keeps a small buffer of videos per channel (runs in progress + videos waiting for review or posting). It starts `make_video` when the buffer is short, within a daily cap and the budget.
- Review stays the gate (`autonomy.publish_mode`, default `review`). Videos not reviewed within `review_timeout_hours` follow `review_timeout_action`.
- The mascot is a fixed vector character drawn by scene-kit, so it looks the same in every video for free. A new `character` step picks its mood per scene.

**Tech Stack:** Python 3.12 (FastAPI, SQLite, pytest), Rust (scene-kit, fframes), SwiftUI (Studio config labels only).

**Spec:** `docs/superpowers/specs/2026-12-25-social-media-agentic-design.md` (§7 config, §8 workflow: the `character` step). This phase changes the roadmap's Phase 6. The owner deferred the Vietnamese channel, TikTok Shop affiliate tracking, product attach, multi-channel and proxies on 2026-12-26 ("tạm thời bỏ qua kênh này, tập trung kênh hiện tại trước"). The owner chose auto-production, the mascot and the scout ideas. Publishing: "có setting, default chờ duyệt".

## Global Constraints

- Everything free: no new paid service, no new account the owner must create.
- Default `autonomy.publish_mode` stays `"review"`. Nothing is posted without approval unless the owner switches it.
- Never interrupt live Studio jobs. Before restarting the live engine: no runs queued or running, no posts `publishing`, no comments `sending`. Back up the DB before any migration (none planned).
- Secrets only in the Keychain. Never in DB, logs, prompts, events.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- The make_video workflow reaches the live DB through `WorkflowRepo.seed_from_dir` at startup (a new YAML text becomes a new version). Do not edit the DB by hand.

## Review Focus

1. A run that fails fast (bad key, broken step) must not make the producer start run after run. Expect at most `ceil(videos/days)+1` auto starts per channel per local day, and at least 60 min between two auto starts.
2. Unreviewed videos pile up. Expect the buffer to count `needs_review`, so production stops while the owner is away. The review timeout then frees the buffer.
3. A paused channel (`active=0`), `cadence.videos=0`, `cadence.auto_produce=false` or an exhausted budget: expect no start. Expect one `budget.blocked` notice per month, not one per tick.
4. Old storyboards, scenes.json files without `mascot`, and `video.characters=off`: expect the video to render exactly as before.
5. Gemini returns 429 or `limit: 0` for images: expect one log line for the run and no request per scene, with stock pictures still used.

---

### Task 1: Review actions as functions + review timeout

**Files:**
- Create: `engine/sma/publish/review.py`
- Modify: `engine/sma/api/content.py` (approve/reject routes call the new functions)
- Test: `engine/tests/test_review.py`

**Interfaces:**
- Produces:
  - `async def approve(conn, runner, store, cid: int, now: datetime) -> None`: moves the logic now in the `POST /content/{cid}/approve` route. Raises `InvalidTransition` when the video is not `needs_review`.
  - `async def reject(conn, runner, cid: int, reason: str) -> None`: moves the logic of the reject route. It cancels scheduled posts or the waiting run, and raises `InvalidTransition` for `publishing`.
  - `def waiting_since(conn, cid: int) -> datetime | None`: the `finished_at` of the run's step in `waiting_approval`, else `content.created_at`.
  - `async def expire(conn, runner, store, now: datetime) -> list[int]`: every `needs_review` video waiting ≥ `autonomy.review_timeout_hours` (resolved per channel) is rejected with reason `"not reviewed within N h"` when the action is `skip`, or approved when it is `publish`. Returns the ids it handled.
- The API routes keep their responses and bus events (`content.updated`).

- [ ] **Step 1: Failing tests**:
  - `test_expire_skips_after_timeout`: a video waiting 25 h with defaults → status `rejected`, review_note `"not reviewed within 24 h"`, run cancelled.
  - `test_expire_publish_action_approves`: with action `publish` → status `scheduled`, one post.
  - `test_expire_leaves_fresh_videos`: waiting 2 h → untouched.
  - `test_expire_per_channel_timeout`: a channel layer with timeout 1 h → a 2 h wait expires.
  - The existing `test_content_api` approve/reject tests must still pass unchanged.
- [ ] **Step 2:** `cd engine && uv run pytest tests/test_review.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3:** Implement `review.py`; make the routes thin wrappers.
- [ ] **Step 4:** `uv run pytest tests/test_review.py tests/test_content_api.py -q`. Expected: PASS.
- [ ] **Step 5:** Commit `feat(review): review actions as functions, review timeout`.

### Task 2: ProducerService — videos made on the cadence's schedule

**Files:**
- Create: `engine/sma/publish/producer.py`
- Modify: `engine/sma/config/schema.py` (Cadence), `engine/sma/cli.py` (wire the service into the Scheduler), `apps/studio/Sources/StudioCore/ConfigCatalog.swift` (labels), `apps/studio/Tests/...` only if a catalog test lists every key
- Test: `engine/tests/test_producer.py`

**Interfaces:**
- Consumes: `review.expire` (Task 1), `Runner.start("make_video", channel_id, params)`, `budget.check(conn, cfg, channel_id, global_cfg)`.
- Produces:
  - New config fields: `Cadence.auto_produce: bool = True` and `Cadence.lead_days: int = Field(2, ge=1, le=7)`.
  - `class ProducerService: __init__(self, conn, bus, store, runner)`; `async def tick(self, now: datetime) -> None`. The tick runs `review.expire` first, then the channel check.
  - `def pending(conn, channel_id: int) -> int`: distinct videos in the buffer. A run is counted once, by run id. Count `make_video` runs in `queued | running | waiting_limit | waiting_approval`, plus content in `needs_review | ready | scheduled`; content without a run counts by content id.
  - `def wanted(cad: Cadence) -> int`: `max(1, ceil(cad.videos * cad.lead_days / cad.days))`, or 0 when `videos == 0`.
- Rules per active channel, in this order:
  1. Skip when `auto_produce` is false or `pending ≥ wanted`.
  2. Skip when the auto starts today exceed `ceil(videos/days) + 1`. "Today" is the local day in `cadence.timezone`. Auto starts are runs whose `params_json` has `"auto": true`.
  3. Skip when the last auto start was under 60 min ago.
  4. When `budget.check` fails: publish `budget.blocked` `{channel_id, month: "YYYY-MM", what: "new videos"}` and skip. The Notifier's `_once` sends it once a month.
  5. Otherwise call `runner.start("make_video", channel_id, {"auto": True})`. At most one start per channel per tick.
- Studio labels:
  - `cadence.auto_produce`: "Make videos automatically" / "Start a new video whenever fewer than the buffer are waiting. Each one still waits for your review when Publishing is Review."
  - `cadence.lead_days`: "Buffer (days)" / "How many days of videos to keep made ahead."

- [ ] **Step 1: Failing tests** (fake runner that records starts; channel tz America/New_York):
  - `test_starts_when_buffer_short`: no runs, cadence 1/1, lead 2 → one start with params `{"auto": true}`.
  - `test_one_start_per_tick`: one tick → exactly one start, even though wanted=2.
  - `test_stops_when_buffer_full`: one `needs_review` content + one running run → no start.
  - `test_run_and_its_content_count_once`: a run `waiting_approval` whose content is `needs_review` counts 1.
  - `test_daily_cap`: 2 auto runs today (both failed), cadence 1/1 → no start; the next local day → start.
  - `test_gap_between_starts`: last auto start 30 min ago → none; 61 min → start.
  - `test_skips_paused_off_and_zero`: active=0, auto_produce=false, videos=0 → no start.
  - `test_budget_blocked_event_once`: over budget → `budget.blocked` published and no start. Assert the Notifier's `_meaning` gives a line only the first time.
  - `test_tick_runs_review_expire`: a 25 h old `needs_review` video is rejected by the producer tick.
- [ ] **Step 2:** `uv run pytest tests/test_producer.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement; wire it in `cli.py` before metrics in the services list. Add the catalog labels.
- [ ] **Step 4:** `uv run pytest tests/test_producer.py tests/test_config.py -q && (cd ../apps/studio && swift test 2>&1 | tail -3)`. Expected: PASS.
- [ ] **Step 5:** Commit `feat(producer): make videos on the cadence's schedule`.

### Task 3: The mascot in scene-kit

**Files:**
- Create: `skills/scene-kit/src/mascot.rs`
- Modify: `skills/scene-kit/src/spec.rs` (`Raw.mascot`, `Def.mascot`), `skills/scene-kit/src/brand.rs` (`mascot: bool`, default false), `skills/scene-kit/src/kit.rs` (draw it), `skills/scene-kit/src/templates/end_card.rs` (waving mascot in place of the logo square when the brand has it), `skills/scene-kit/TEMPLATES.md`, `skills/scene-kit/schemas/*` via `make_schemas.py` when the scene schema lists fields
- Test: unit tests in `mascot.rs` and `spec.rs`; frames into `docs/notes/phase6/`

**Interfaces:**
- Produces:
  - scenes.json gains an optional `"mascot": "curious" | "surprised" | "thinking" | "happy" | "wow" | "skeptical" | "wave"`. When absent, the scene draws no mascot.
  - brand.json gains `"mascot": true|false`; with `false`, every `mascot` field is ignored.
  - `pub enum Mood { Curious, Surprised, Thinking, Happy, Wow, Skeptical, Wave }` (serde lowercase).
  - `pub fn mascot<'a>(mood: Mood, t: f32, x: f32, y: f32, size: f32) -> Svgr<'a>`.
- Look:
  - The channel logo square: a rounded square in `B.acc` with a gradient to `B.acc2`, and the "?" as a tuft on top.
  - Two eyes with blinks (every ~3.5 s, 120 ms), a mouth per mood, and eyebrows for skeptical and thinking. A gentle bob of 4 px at 0.5 Hz, and a pop-in over 250 ms at the scene start.
  - `Wave` adds a waving hand.
- Place: bottom-right, just above the caption band, size 150 px at 1080-wide 9:16 (scale with the stage). It must never cover the caption lines or template text. Check this in 9:16 and 16:9 frames.

- [ ] **Step 1: Failing tests**:
  - `mood_parses_lowercase`.
  - `scene_without_mascot_is_none`.
  - `brand_mascot_defaults_off`.
  - `mascot_svg_has_eyes_for_every_mood`: each mood's SVG string contains two eye elements; `Wave` contains the hand group.
- [ ] **Step 2:** `cd skills/scene-kit && cargo test -q 2>&1 | tail -5`. Expected: compile errors or FAIL.
- [ ] **Step 3:** Implement and draw in `kit.rs` after the template and before the captions.
- [ ] **Step 4:** `cargo test -q`. Expected: PASS. Then render frames from `fixtures/` with mascot moods added in 9x16 and 16x9. Use the kit's `frame` command, as `draw.py` does. Look at them: no overlap with text. Save them as `docs/notes/phase6/mascot-9x16.jpg` and `mascot-16x9.jpg`.
- [ ] **Step 5:** Commit `feat(scene-kit): recurring mascot with moods`.

### Task 4: The `character` step

**Files:**
- Create: `engine/sma/steps/character.py`, `engine/sma/prompts/character.md`, `engine/sma/schemas/character.json`
- Modify:
  - `workflows/make_video.yaml`: add `{id: character, type: character, needs: [script, storyboard], slot: agents, retries: 1}`; `visuals` needs `character`.
  - `engine/sma/steps/media.py`: `kit_scene(..., mood: str | None = None)` sets `s["mascot"] = mood` when given.
  - `engine/sma/video/render.py`: `write_brand` sets `"mascot": True` when `video.characters == "recurring"`. Pass the config value in from `render.py` and `draw.py`.
- Test: `engine/tests/test_character.py`, plus additions to `tests/test_media.py` (or wherever `kit_scene` is tested)

**Interfaces:**
- Consumes: Task 3's moods and brand flag.
- Produces:
  - `character` step output: `{"moods": {"<scene index>": "<mood>"}}`, or `{}` when `video.characters == "off"`. In that case no agent call is made.
  - The agent (default model, via `run_json`) gets the script lines and storyboard templates.
  - Its rules: the mascot appears on the hook (`curious` or `surprised`), on 3–5 middle scenes (a fitting mood, never on two scenes in a row), and on the end card (`wave`).
  - The check rejects unknown moods and indexes out of range, and forces `wave` on the end card.
- Visuals: `moods = ctx.inputs.get("character", {}).get("moods", {})`.

- [ ] **Step 1: Failing tests**:
  - `test_off_makes_no_call` (fake agent asserts not called).
  - `test_recurring_returns_moods` (fake agent output → normalized dict with int-string keys).
  - `test_check_rejects_unknown_mood_and_range`.
  - `test_end_card_gets_wave`.
  - `test_kit_scene_sets_mascot`.
  - `test_brand_has_mascot_when_recurring`.
  - `test_workflow_yaml_valid` (parse `make_video.yaml` with the known step types; `visuals` needs `character`).
- [ ] **Step 2:** `cd engine && uv run pytest tests/test_character.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** `uv run pytest tests/test_character.py tests/test_media.py tests/test_workflow*.py -q`. Expected: PASS.
- [ ] **Step 5:** Commit `feat(character): recurring mascot step`.

### Task 5: Scout ideas worth doing now

Do proposals 3 (Gemini fail-soft), 6 (TikTok errors) and 8 (loop endings + 2-second hook). Close 2, 4, 5 and 7 with a reason.

**Files:**
- Modify: `engine/sma/steps/media.py` (`_photos`), `engine/sma/publish/tiktok.py` (`_raise`), `engine/sma/prompts/script.md`, `engine/sma/prompts/qc_review.md`
- Test: `engine/tests/test_media.py`, `engine/tests/test_tiktok.py`, `engine/tests/test_writing.py`

**Interfaces:**
- Gemini: the first `httpx.HTTPStatusError` with status 429, or a body containing `"limit: 0"`, stops Gemini for the rest of that `_photos` call. It logs once: `"generated pictures are not available now (Gemini quota); using stock pictures"`.
- TikTok `_raise`:
  - `unaudited_client_can_only_post_to_private_accounts` → `NeedsHuman("TikTok allows this app to post only to a private account until TikTok audits it: post from the inbox, or set the account to private")`.
  - `privacy_level_option_mismatch` → `NeedsHuman("TikTok refused the privacy setting: choose another TikTok privacy in Settings")`.
- script.md adds two rules:
  - "The first two seconds must make a viewer stay: open on the question or the surprise, never on a greeting or the channel name."
  - "The last sentence leads back into the first: end on a line that makes the opening question feel new again, so the video loops."
- qc_review.md: the score counts whether the hook lands in 2 seconds and whether the ending loops. Name either in `issues` when it fails.

- [ ] **Step 1: Failing tests**:
  - `test_gemini_quota_stops_after_first_429`: a fake transport returns 429. Three wanted scenes → exactly 1 Gemini request and 1 log line.
  - `test_tiktok_unaudited_is_needs_human`.
  - `test_tiktok_privacy_mismatch_is_needs_human`.
  - `test_script_prompt_has_loop_and_hook_rules`: render the script prompt and assert both sentences.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** `uv run pytest tests/test_media.py tests/test_tiktok.py tests/test_writing.py -q`. Expected: PASS. Then the full suite: `uv run pytest -q 2>&1 | tail -3`. Expected: all pass.
- [ ] **Step 5:** Commit `feat: scout ideas — Gemini fail-soft, TikTok error messages, loop endings`.

### Task 6: Live switch-on, acceptance, docs

**Files:**
- Modify: `docs/superpowers/plans/roadmap.md`
  - Phase 5 → "xong 2026-12-26".
  - The Phase 6 row is renamed "Làm kênh Why? lớn lên" and links this plan. Its old criteria move under a "Hoãn theo yêu cầu (2026-12-26)" list.
  - New criteria: auto-production, the review gate with timeout, the mascot, the scout ideas.
  - A log entry.
- Modify: `docs/notes/phase1/HANDOFF.md`.
- Create: `docs/notes/phase6/` evidence.

- [ ] **Step 1:** Throwaway engine. Set `SMA_HOME=<tmp>` and `rnd_schedule=off` before the first tick. Use one channel with no account and `characters=recurring`.
  - Start one make_video run by hand. Expected: a `needs_review` video whose frames show the mascot. Save a contact frame to `docs/notes/phase6/video-mascot.jpg`.
  - Check the producer on the same engine: with a fake account, see one auto start, then none while the buffer is full.
- [ ] **Step 2:** Live engine.
  - Check it is idle: no runs queued or running, no posts `publishing`, no comments `sending`.
  - Set the channel layer `video.characters=recurring`. `cadence.auto_produce` is on by default; `autonomy.publish_mode` stays `review`.
  - Restart via launchctl kickstart.
  - Expected: within a tick or two the producer starts one run with `{"auto": true}`. It ends `needs_review`, and Telegram says a video waits for review.
- [ ] **Step 3:** Close proposals 2–8 through `POST /proposals/{id}/reject`. Reasons:
  - 3, 6, 8: "done in Phase 6".
  - 2: "deferred: needs a Cloudflare account; stock pictures and drawings cover it".
  - 4, 5: "Vietnamese channel on hold".
  - 7: "noted for learn: unconfirmed".
- [ ] **Step 4:** Update the roadmap and HANDOFF. Commit `docs: phase 6 plan, acceptance evidence`.
