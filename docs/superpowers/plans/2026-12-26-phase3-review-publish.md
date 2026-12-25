# Phase 3 — Review, calendar and publishing

> For agentic workers: use superpowers:executing-plans (inline, as in Phases 1 and 2) or superpowers:subagent-driven-development.
> Steps use checkboxes.

**Goal:** A finished video goes from `make_video` to a review page, onto a calendar, and out: as a ready-to-post folder at first, then through
connected platforms.

**Architecture:** `content` rows (Phase 2) get `post` rows, one per connected account. A `PlatformAdapter` publishes a post; the calendar decides when.
The first adapter, `folder`, needs no account, so the whole path works before any platform is connected. Platforms are add-ons (user, 2026-12-25).

**Tech stack:** FastAPI, SQLite, httpx (official platform APIs), SwiftUI + AVKit.

## Global constraints

- The AI label is always on and cannot be switched off (`publishing.ai_label`).
- Nothing is published without the approval that `autonomy.publish_mode` asks for. `needs_review` content (failed QC) always asks.
- One post is published at most once, also after a crash or a retry.
- Tokens live in the Keychain, never in the database, logs or prompts.
- Tests use fakes; a real upload happens only in the acceptance task and only with the user's go-ahead.

## Decision for the user before Task 6

The spec names a browser adapter with a stealth browser (Camoufox or Patchright) for TikTok. Such browsers exist to hide automation from the
platform; this breaks TikTok's terms, puts the account at risk, and web uploads are reported to get no views. This plan replaces it with the
official APIs plus the folder adapter, from which posting by phone takes about a minute. The interface stays open for other adapters.

## Files

```text
engine/sma/migrations/0002_publish.sql      post: format, caption, error, attempts, unique(content_id, account_id); content: qc_score
engine/sma/publish/{base,folder,youtube,tiktok}.py
engine/sma/publish/calendar.py              next free slot from cadence, windows, gaps
engine/sma/publish/service.py               due posts -> adapter, retries, events
engine/sma/api/content.py                   /content, /posts routes
apps/studio/Sources/Studio/{ReviewView,CalendarView,ConnectionsView}.swift
```

## Task 1: Content API

- Produces: `GET /content?status=`, `GET /content/{id}` (videos per format, script, caption, hashtags, credits, QC score and issues),
  `PATCH /content/{id}` (caption, hashtags, title), `POST /content/{id}/{approve|reject|redo}`. `redo` takes `from: script|storyboard` and a note,
  and uses the runner's feedback path from Phase 2.
- [ ] Failing tests: `test_edit_caption_keeps_credits`, `test_redo_passes_the_note_to_the_step`, `test_reject_never_reaches_the_calendar`
- [ ] Implement, pass, commit `feat(api): content`.

## Task 2: Calendar

- Produces: `next_slot(cfg: Cadence, taken: list[datetime], now: datetime) -> datetime`; approving content creates `post` rows with `scheduled_at`.
- [ ] Failing tests: `test_n_videos_every_d_days`, `test_only_inside_windows_in_the_account_timezone`, `test_min_gap`, `test_max_per_day`,
  `test_daylight_saving_change`
- [ ] Implement, pass, commit `feat(publish): calendar`.

## Task 3: Adapter interface, folder adapter and service

- Produces: `PlatformAdapter.check() -> AccountStatus`, `.publish(post: Post, files: dict[str, Path]) -> Published(id, url)`,
  `.formats: list[str]` in order of preference. `folder` writes `~/Movies/SocialAgentic/<date> <title>/` with the videos, `cover.jpg`, `post.txt`.
- The service claims a post in one SQL update (`scheduled` -> `publishing`) before it calls the adapter. A post found in `publishing` after a crash
  becomes `needs_human`: it may already be out.
- [ ] Failing tests: `test_a_post_is_claimed_once`, `test_crash_while_publishing_asks_a_person`, `test_folder_has_everything_needed_to_post`,
  `test_retry_later_moves_the_slot`
- [ ] Implement, pass, commit `feat(publish): folder adapter and service`.

## Task 4: Studio review and calendar

- [ ] Review page: list by status; player with a shape picker; caption editor with a character count; QC notes by scene; Approve, Redo with a note, Reject.
- [ ] Calendar page: a week of slots, drag to move, "post now", and the folder in Finder. Reuse `VideoPreview` from `RunDetailView.swift`.
- [ ] Swift tests for the models; screenshots to `docs/notes/phase3/`; commit `feat(studio): review and calendar`.

## Task 5: YouTube

- First read the current YouTube Data API documentation on upload, quota, verification, and the field that declares synthetic content.
  An API project that Google has not verified may only be able to upload private videos: show that in Studio, do not fail silently.
- OAuth with a loopback redirect; the user creates the client in their own Google account.
- Uses `16x9`, or `9x16` for Shorts; title and description from `caption_post` with the credits.
- [ ] Failing tests with a fake transport: `test_resumable_upload_continues`, `test_token_refresh`, `test_ai_disclosure_is_sent`, `test_quota_error_retries_tomorrow`
- [ ] Implement, pass, commit `feat(publish): youtube`.

## Task 6: TikTok (after the decision above)

- First read the current Content Posting API documentation: direct post or upload to the inbox, limits for apps that are not audited, AI content flag.
- [ ] Failing tests with a fake transport: `test_inbox_upload`, `test_ai_flag_is_sent`, `test_expired_login_marks_the_account`
- [ ] Implement, pass, commit `feat(publish): tiktok`.

## Task 7: Acceptance

- [ ] Three approved videos land in their folders at their calendar times; the engine is killed once in between and nothing is posted twice.
- [ ] With the user's go-ahead and account: one private YouTube upload and one TikTok inbox upload, checked in both apps.
- [ ] superpowers:requesting-code-review on the phase; fix; tick the roadmap with evidence; write the Phase 4 plan.

## Review focus

1. A post goes out twice after a crash or a slow network. Test: `test_crash_while_publishing_asks_a_person`.
2. The time zone of the windows is wrong around a clock change. Test: `test_daylight_saving_change`.
3. Editing the caption drops a photo or music credit that the licence requires. Test: `test_edit_caption_keeps_credits`.
