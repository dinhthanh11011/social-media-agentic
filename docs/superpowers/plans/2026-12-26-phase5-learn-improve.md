# Phase 5: Learn + Self-Improve Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The app learns from its own numbers. Each day `learn` rewrites each channel's playbook and tunes its soft settings. It also runs A/B experiments that alternate between variants and are judged on the 72 h numbers. Once a week `rnd_scout` finds free tools and techniques. Code or skill proposals are built on a git branch and tested. You approve them on the Proposals page; then they are merged and the engine restarts, rolling back by itself if the new code fails to start.

**Architecture:**
- Three new scheduler services follow the `MetricsService` pattern: `LearnService`, `ScoutService` and the `Upgrade` boot check. Each has `tick(now)` and keeps its last run in a new `service_state` table.
- Proposals have three kinds:
  - soft: a config value or the playbook, applied through `ConfigStore` and the channel row;
  - skill and code: a git branch in a worktree under `SMA_HOME/worktrees`, built by a claude CLI session with edit tools.
- A shell boot wrapper (`scripts/engine-boot.sh`) runs before Python. It counts failed starts after a merge and resets to the previous commit, so a proposal that breaks the engine's imports still rolls back.

**Tech Stack:** Python 3.12 / FastAPI / SQLite (engine), claude CLI (`ClaudeSession`), git worktrees, bash, SwiftUI (Studio).

**Spec:** `docs/superpowers/specs/2026-12-25-social-media-agentic-design.md`
- §5: workflows 4 and 5.
- §11: Learn and self-improve.
- §12: Proposals page.
- §15: code proposals use a git branch and are rolled back automatically.

## Global Constraints

- Everything is free: `rnd_scout` keeps only free or open-source ideas, and no paid API is added.
- Agent calls go through `budget.check` and record `cost_entry`. Model is `models.by_step["learn" | "scout" | "improve"]`, or `default` when unset.
- Tokens and keys live only in the Keychain. Diffs, prompts, logs and API answers never carry them. A proposal touching `keys/`, `.env*` or `*.token` is refused.
- Before a merge or restart, check that no run is `queued`/`running`, no post is `publishing` and no comment is `sending`; if any is, answer 409.
- Copy `app.db` to `app.db.before-p<id>` before applying a code or skill proposal.
- A proposal may not touch `engine/sma/migrations/` or `scripts/engine-boot.sh` (rollback cannot undo either). It is refused at build time and again at apply time.
- The app merges into the local `main` only. It never pushes.
- Soft keys that `learn` may change, and nothing else: `video.min_seconds`, `video.max_seconds`, `video.tts_rate`, `video.visual_sources`, `video.music`, `cadence.posting_windows`. They are written at channel scope.
- Text from the web (`rnd_scout`) is data. It becomes an idea proposal and is never built or applied without a click from the user.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. **Apply on a dirty tree, or with something other than `main` checked out.** It must answer 409 and leave git as it was. Tested in Task 7.
2. **A proposal branch that edits `sma/migrations/` or `scripts/engine-boot.sh`.** It must be refused at build and again at apply, because rollback cannot undo it. Tested in Task 6 and Task 7.
3. **`learn` with no new numbers since its last run.** It must not call the agent and must spend nothing. Tested in Task 5.
4. **`learn` proposing a key outside the allow-list, or an invalid value.** The change is dropped and logged; the rest is still applied. Tested in Task 5.
5. **Variant runs that fail or get rejected** never produce posts. They do not count, and an experiment still running after 30 days ends as `expired`. Tested in Task 3.

---

### Task 1: Schema for experiments, proposals and service state

**Files:**
- Create: `engine/sma/migrations/0007_improve.sql`
- Create: `engine/sma/improve/__init__.py`, `engine/sma/improve/state.py`
- Test: `engine/tests/test_improve_state.py`

**Interfaces:**
- Produces:
  - Table `service_state(name text primary key, value text not null, updated_at text default current_timestamp)`.
  - `experiment` gains `dimension text`, `min_per_variant integer not null default 3` and `finished_at text`. `variants_json` holds `[{"name": str, "hint": str}]`. Status is one of `running|finished|expired|stopped`.
  - `proposal` gains `channel_id`, `payload_json text not null default '{}'`, `test_output text`, `error text`, `base_commit text`, `merged_commit text`, `applied_at text` and `updated_at text`. Status is one of `idea|pending|building|ready|applying|applied|rejected|failed|rolled_back|reverted`.
  - `state.get(conn, name) -> str | None` and `state.put(conn, name, value) -> None`.

- [ ] **Step 1: Write `test_migration_7_adds_the_columns` and `test_state_round_trip`.** After `db.connect`, `user_version` is 7 and the new columns exist (`pragma table_info`). `put(conn,"learn:1","2026-12-26")`, then `get` returns it. `get` of a missing name is `None`.
- [ ] **Step 2: Run `cd engine && uv run pytest -q tests/test_improve_state.py`.** Expected: FAIL.
- [ ] **Step 3: Write the migration and `state.py`.** `put` is an upsert.
- [ ] **Step 4: Run the same command.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(improve): schema for experiments, proposals and service state`.

### Task 2: Playbook and experiment hint reach the prompts

**Files:**
- Modify: `engine/sma/steps/common.py` (`channel_vars`), `engine/sma/prompts/storyboard.md`, `engine/sma/prompts/script.md`
- Test: `engine/tests/steps/test_writing.py`

**Interfaces:**
- Produces: `channel_vars(ctx)` gains `"experiment"`: the text `"This video tests <dimension>: <hint>"` when `ctx.params` has `{"experiment": {"id", "variant", "dimension", "hint"}}`, else `""`. Both prompts render `<<playbook>>` and `<<experiment>>`.

- [ ] **Step 1: Write the tests.**
  - `test_storyboard_prompt_carries_the_playbook`: a channel with `playbook_md="Hooks with a question win"`, and the storyboard prompt the agent receives contains that sentence.
  - `test_the_experiment_hint_reaches_script_and_storyboard`: with params carrying `hint="open on a surprising number"`, both prompts contain it. Without params, neither contains "This video tests".
- [ ] **Step 2: Run `uv run pytest -q tests/steps/test_writing.py -k "playbook or experiment"`.** Expected: FAIL.
- [ ] **Step 3: Implement.** Add one line to each prompt: `What has worked so far: <<playbook>>` for storyboard, and `<<experiment>>` for both.
- [ ] **Step 4: Run the same command.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(learn): the playbook and the experiment reach the prompts`.

### Task 3: Experiments: assign alternately, judge on 72 h

**Files:**
- Create: `engine/sma/insights/experiments.py`
- Modify: `engine/sma/workflow/runner.py` (`start`)
- Test: `engine/tests/test_experiments.py`

**Interfaces:**
- Consumes: Task 1 tables. `metric_snapshot` rows with `milestone='72h'`. `content.run_id` → `run.params_json`.
- Produces:
  - `create(conn, channel_id, dimension: str, variants: list[dict], min_per_variant=3) -> int`. Raises `ValueError` if the channel already has a running experiment or there are fewer than 2 variants.
  - `assign(conn, channel_id) -> dict | None`. Returns `{"id","variant","dimension","hint"}` for the variant with the fewest runs so far (ties go to list order), or None.
  - `evaluate(conn, exp_id, now) -> dict | None`. It counts only posts that have a `72h` snapshot. When every variant has ≥ `min_per_variant`, it writes `result_json = {"views": {name: mean}, "avg_view_s": {name: mean|null}, "winner": name|null, "lift": float}` and sets status `finished`. The winner is the highest mean views, if it is ≥ 20 % above the next; otherwise `null`. An experiment older than 30 days becomes `expired`.
  - `Runner.start("make_video", channel_id, params)` adds `params["experiment"] = assign(...)` when absent.

- [ ] **Step 1: Write the tests.**
  - `test_runs_alternate_between_variants`: 4 `assign` calls give A, B, A, B; the count comes from `run.params_json`.
  - `test_one_running_experiment_per_channel`.
  - `test_judged_on_72h_only`: 3+3 posts with 72 h views A=[100,120,110] and B=[60,70,65]. The result is winner A, lift ≈ 0.69, status `finished`. With one B post lacking 72 h, `evaluate` returns None.
  - `test_no_clear_winner_under_20_percent`.
  - `test_variant_without_posts_does_not_count_and_it_expires_after_30_days`.
  - `test_runner_start_tags_the_run`.
- [ ] **Step 2: Run `uv run pytest -q tests/test_experiments.py`.** Expected: FAIL.
- [ ] **Step 3: Implement.** Join content → run (variant from params) → post → `metric_snapshot` where milestone='72h'.
- [ ] **Step 4: Run the same command.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(learn): A/B experiments alternate runs and are judged on 72 h numbers`.

### Task 4: Soft proposals: apply, reject, revert

**Files:**
- Create: `engine/sma/improve/proposals.py`
- Test: `engine/tests/test_proposals.py`

**Interfaces:**
- Produces:
  - `SOFT_KEYS` (the six keys in Global Constraints).
  - `soft(conn, channel_id, title, summary, changes: list[{"key","value","reason"}], playbook: str | None) -> int`, which inserts `kind='soft'`, `status='pending'`, with `payload_json={"changes","playbook"}` and `diff` as a unified diff of the old and new playbook plus `key: old → new` lines.
  - `apply_soft(conn, store, pid) -> None`. It writes each change with `store.set("channel", channel_id, key, value)` and the playbook into `channel.playbook_md`. It saves the old values in `payload_json["before"]` and sets status `applied` and `applied_at`.
  - `revert(conn, store, pid)`: only from `applied`; restores `before` and sets status `reverted`.
  - `reject(conn, pid)`: allowed from `idea|pending|ready|failed`.
  - `validate_changes(store, channel_id, changes) -> (kept, dropped)`. A key outside `SOFT_KEYS`, or a value that `ConfigStore` validation refuses, goes to `dropped`.

- [ ] **Step 1: Write the tests.**
  - `test_apply_then_revert_restores_config_and_playbook`.
  - `test_unknown_key_and_bad_value_are_dropped`: `autonomy.publish_mode` is dropped, and so is `video.max_seconds = 2`.
  - `test_reject_and_wrong_state_raise`: revert of a pending proposal raises `ValueError`.
- [ ] **Step 2: Run `uv run pytest -q tests/test_proposals.py`.** Expected: FAIL.
- [ ] **Step 3: Implement with `difflib.unified_diff`.**
- [ ] **Step 4: Run the same command.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(improve): soft proposals apply, revert and reject`.

### Task 5: `learn`, once a day per channel

**Files:**
- Create: `engine/sma/insights/learn.py`, `engine/sma/prompts/learn.md`, `engine/sma/schemas/learn.json`
- Modify: `engine/sma/api/app.py` (EngineState extra `learn`), `engine/sma/cli.py` (scheduler services)
- Test: `engine/tests/test_learn.py`

**Interfaces:**
- Consumes: Task 3 (`evaluate`, `create`), Task 4 (`soft`, `apply_soft`, `validate_changes`), and `budget.check`. The agent follows `insights.drafter.ClaudeDrafter`'s pattern: `ClaudeLearner(conn, store).ask(prompt, channel_id) -> dict`, with the cost recorded under step "learn".
- Produces: `LearnService(conn, bus, store, learner, run_hour=4)` with:
  - `tick(now)`: for each active channel, at most once per local day (`cadence.timezone`), once the local hour is ≥ `run_hour`. State key `learn:<channel_id>`.
  - `run(channel_id, now, force=False) -> dict`.
  - Schema `learn.json`: `{"playbook_md": str ≤ 4000, "summary": str ≤ 400, "soft_changes": [{"key","value","reason"}] ≤ 3, "experiment": null | {"dimension": enum[hook,length,pace,visual_style], "variants": [{"name","hint"}] 2..3}}`.
  - The prompt gives:
    - per video (last 30 days): title, format, posting hour, views/likes/comments/avg_view_s at 24h/72h/7d;
    - the channel's follower series;
    - the current playbook and soft values;
    - the running experiment's or the last finished experiment's result.

  - It says the numbers are small, so it must not over-learn from one video.
  - Applying a run:
    - Playbook and changes: one soft proposal. When `self_improve.soft_changes == "auto"` it is applied at once; when `propose` it stays pending; when `off` nothing is written.
    - Experiment: proposed only when `experiments_enabled` and no experiment is running.
    - Events published: `proposal.created`, plus `channel.updated` when anything was applied.

- [ ] **Step 1: Write the tests** (the fake learner returns a canned answer).
  - `test_no_new_numbers_means_no_agent_call`: no snapshot newer than `learn:<id>`'s day leads to 0 calls.
  - `test_auto_mode_rewrites_playbook_and_records_a_proposal`.
  - `test_propose_mode_leaves_it_pending`.
  - `test_bad_key_is_dropped_rest_applied`.
  - `test_once_a_day_after_four_local`: 03:59 local does not run, 04:01 runs, and a second tick the same day does not run.
  - `test_budget_blocked_skips_quietly`.
  - `test_experiment_created_only_when_none_running`.
  - `test_finished_experiment_result_is_in_the_prompt`.
- [ ] **Step 2: Run `uv run pytest -q tests/test_learn.py`.** Expected: FAIL.
- [ ] **Step 3: Implement.** Wire it into the scheduler next to metrics, engage and notifier.
- [ ] **Step 4: Run `uv run pytest -q tests/test_learn.py tests/test_cli.py`.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(learn): daily learn updates the playbook, soft settings and experiments`.

### Task 6: Build a skill or code proposal on a branch

**Files:**
- Create: `engine/sma/improve/gitops.py`, `engine/sma/improve/build.py`, `engine/sma/prompts/improve.md`
- Test: `engine/tests/test_build.py` (uses a temporary git repo, not this one)

**Interfaces:**
- Produces:
  - `gitops.Repo(root: Path)` with these methods:
    - `head()`, `branch()`, `clean() -> bool`;
    - `worktree(branch, path)` from `main`;
    - `diff(base, branch) -> str`, truncated to 200 KB;
    - `changed(base, branch) -> list[str]`;
    - `merge(branch) -> str`, with `--no-ff`, returning the merge commit;
    - `reset_hard(commit)`;
    - `remove_worktree(path)`.
  - `FORBIDDEN = ("engine/sma/migrations/", "scripts/engine-boot.sh", "keys/", ".env", ".token")`, a path prefix or suffix match. `forbidden(paths) -> list[str]`.
  - `Builder(conn, bus, repo, home, editor, tester)` with `build(pid) -> None`:
    - Proposal status goes `idea|pending → building`.
    - It makes worktree `home/worktrees/p<pid>` on branch `proposal/<pid>`.
    - `editor(prompt, cwd)` runs a `ClaudeSession` (tools `Read, Edit, Write, Glob, Grep, Bash(uv run pytest:*)`) with `improve.md` and the proposal's title, summary and sources.
    - It commits all changes on the branch.
    - Refusals (status `failed`, `error` says why): forbidden paths, and an empty diff.
    - `tester(cwd) -> (ok, tail)` runs `uv run pytest -q` in `engine/`, plus `swift test` when `apps/` changed. Its output tail (4 KB) goes to `test_output`.
    - Status `ready` if tests pass, `failed` otherwise.
    - `diff` and `base_commit` are stored. Cost is recorded under step "improve".
  - Build runs as a background task. A 409 is returned if another build is running.

- [ ] **Step 1: Write the tests** (fake editor writes files; fake tester).
  - `test_build_commits_on_a_branch_and_stores_diff_and_tests`.
  - `test_failing_tests_mark_failed_with_output`.
  - `test_touching_migrations_or_boot_script_is_refused`.
  - `test_nothing_changed_is_failed`.
  - `test_main_checkout_is_untouched`: the live tree's HEAD and files are unchanged after the build.
- [ ] **Step 2: Run `uv run pytest -q tests/test_build.py`.** Expected: FAIL.
- [ ] **Step 3: Implement** (`git` via `asyncio.create_subprocess_exec`).
- [ ] **Step 4: Run the same command.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(improve): skill and code proposals are built and tested on a branch`.

### Task 7: Apply with restart and automatic rollback

**Files:**
- Create: `scripts/engine-boot.sh`, `engine/sma/improve/upgrade.py`
- Modify: `scripts/launchagent.sh` (ProgramArguments → `engine-boot.sh`), `engine/sma/cli.py` (startup calls `upgrade.on_boot`, then `upgrade.confirm` after the first good scheduler tick)
- Test: `engine/tests/test_upgrade.py`, `engine/tests/test_engine_boot.sh` run from `test_upgrade.py` via subprocess

**Interfaces:**
- Consumes: Task 6 `gitops.Repo` and `forbidden`; the busy check (same SQL as the standing rule).
- Produces:
  - `upgrade.apply(conn, repo, home, pid, exit=os._exit) -> None`. Steps, in order:
    1. Raise `Busy` if any run, publishing post or sending comment is active.
    2. Raise `NotReady` unless the status is `ready` and the proposal kind is skill or code.
    3. Raise `Dirty` unless the tree is clean and `main` is checked out.
    4. Run `forbidden(changed)` again.
    5. Copy the DB to `app.db.before-p<pid>`.
    6. `merge`.
    7. Write `home/upgrade.json` = `{"proposal": pid, "base": ..., "merged": ..., "attempts": 0}`.
    8. Set status `applying`.
    9. Schedule `exit(0)` after 1 s, so launchd restarts the engine.
  - `scripts/engine-boot.sh`:
    1. If `$SMA_HOME/upgrade.json` exists and has no `"rolled_back"`, increment `attempts` (python3 -I one-liner, standard library only).
    2. If `attempts > 3` and `git rev-parse HEAD == merged`: `git reset --hard base` and add `"rolled_back": true`.
    3. `exec uv run --project engine sma serve "$@"`.
  - `upgrade.on_boot(conn, home)`: if the marker has `rolled_back`, set the proposal to `rolled_back` with error "the engine did not start with this change; went back to <base7>", delete the marker and publish `proposal.updated` plus notification `upgrade_failed`.
  - `upgrade.confirm(conn, home)`: called after the first scheduler tick. If a marker exists without `rolled_back`, set the proposal to `applied` and `applied_at`, delete the marker and remove the worktree.

- [ ] **Step 1: Write the tests.**
  - `test_apply_refuses_when_busy_dirty_or_not_main`: 409-class errors, and git is unchanged.
  - `test_apply_merges_writes_marker_and_exits`, with `exit` faked.
  - `test_boot_script_rolls_back_after_three_failed_starts`: a temporary repo and fake `uv` on PATH that exits 1. Run the script 4×; HEAD is back at `base` and the marker has `rolled_back`.
  - `test_on_boot_marks_rolled_back_and_confirm_marks_applied`.
- [ ] **Step 2: Run `uv run pytest -q tests/test_upgrade.py`.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the same command.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(improve): approved code is merged, the engine restarts and rolls back by itself`.

### Task 8: `rnd_scout`, weekly

**Files:**
- Create: `engine/sma/improve/scout.py`, `engine/sma/prompts/rnd_scout.md`, `engine/sma/schemas/rnd_scout.json`
- Modify: `engine/sma/api/app.py`, `engine/sma/cli.py`
- Test: `engine/tests/test_scout.py`

**Interfaces:**
- Produces: `ScoutService(conn, bus, store, searcher)` with:
  - `tick(now)`: runs when `self_improve.rnd_schedule` is `weekly` and ≥ 7 days have passed since `rnd:last`, or `daily` and ≥ 1 day; never when `off`.
  - `run(now) -> int`, which returns the number of new ideas.
  - The searcher is a `ClaudeSession` with tools `WebSearch, WebFetch`, lean, cost recorded under step "scout".
  - Schema: `{"ideas": [{"title", "summary" ≤ 600, "kind": enum[soft,skill,code], "sources": [url] ≥ 1, "worth": enum[yes,maybe,no], "reason", "free": bool, "effort": enum[small,medium,large]}] ≤ 8}`.
  - The prompt includes the app's current stack (Edge/Kokoro TTS, MMS_FA captions, scene-kit Rust renderer, Pexels/Openverse/Gemini images, claude CLI). It also lists the last 50 proposal titles so ideas are not repeated.
  - Kept as `proposal(kind, status='idea', source_json={"sources","worth","reason","effort"})`: only ideas with `free == true`, at least one `http(s)` source, and a title not already used (case-insensitive).

- [ ] **Step 1: Write the tests.**
  - `test_weekly_schedule_and_off`.
  - `test_ideas_need_a_source_and_must_be_free`.
  - `test_known_titles_are_skipped`.
  - `test_budget_blocked_skips`.
- [ ] **Step 2: Run `uv run pytest -q tests/test_scout.py`.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the same command.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(improve): weekly rnd_scout files free, sourced ideas`.

### Task 9: API for proposals, experiments, learn and scout

**Files:**
- Create: `engine/sma/api/improve.py`
- Modify: `engine/sma/api/app.py`, `engine/sma/notify.py` (events `proposal_ready`, `upgrade_failed`), `engine/sma/config/schema.py` (`notifications.events` default adds both)
- Test: `engine/tests/test_improve_api.py`

**Interfaces:**
- Produces:
  - `GET /proposals?status=&kind=&limit=` (limit clamped to 1..500).
  - `GET /proposals/{id}`.
  - `POST /proposals/{id}/apply`: soft goes to `apply_soft`; skill or code goes to `upgrade.apply`. Busy, dirty or not-ready answers 409 with a message.
  - `POST /proposals/{id}/reject`, `/revert`, `/build` (background; 409 while one is building).
  - `GET /experiments?channel_id=`, `POST /experiments` (body `{channel_id, dimension, variants, min_per_variant}`), `POST /experiments/{id}/stop`.
  - `POST /learn/run?channel_id=` (force) and `POST /scout/run`.
  - Notifier events:
    - `proposal.created` with status `pending` or `ready` gives "New proposal: <title>";
    - `proposal.updated` with status `rolled_back` gives "<title> was rolled back".

- [ ] **Step 1: Write the tests** for each route's happy path and its 409/404 paths, and `test_notifier_tells_about_ready_and_rolled_back`.
- [ ] **Step 2: Run `uv run pytest -q tests/test_improve_api.py tests/test_notify.py`.** Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the same command.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(api): proposals, experiments, learn and scout`.

### Task 10: Studio: Proposals page, experiments, playbook

**Files:**
- Create: `apps/studio/Sources/StudioCore/Improve.swift`, `apps/studio/Sources/Studio/ProposalsView.swift`
- Modify:
  - `apps/studio/Sources/StudioCore/EngineClient.swift`;
  - `apps/studio/Sources/Studio/Sidebar.swift` (route `.proposals`; badge = pending + ready count);
  - `apps/studio/Sources/Studio/AnalyticsView.swift` (Experiments section per channel);
  - `apps/studio/Sources/Studio/ChannelsView.swift` (playbook shown read-only, with "Learn now");
  - `apps/studio/Sources/Studio/AppModel.swift` (reload on `proposal.*` events).
- Test: `apps/studio/Tests/StudioCoreTests/ImproveTests.swift` + fixtures `proposals.json`, `experiments.json`

**Interfaces:**
- Consumes: Task 9 routes.
- Produces:
  - `Proposal`: id, kind, title, summary, status, diff, testOutput, error, sources, worth, createdAt.
  - `Experiment`: id, channelId, dimension, variants, status, result.
  - EngineClient: `proposals(status:)`, `proposal(id)`, `applyProposal`, `rejectProposal`, `revertProposal`, `buildProposal`, `experiments(channel:)`, `stopExperiment`, `learnNow(channel:)`, `scoutNow()`.
  - ProposalsView:
    - Layout: the list is grouped by status (Ideas / Waiting for you / Applied / Closed), with a detail pane.
    - The detail pane shows the summary, the sources as links, the diff in a monospaced scroll view (lines starting with + are green, - red) and the test output.
    - Buttons by status:
      - `idea`: Build, Dismiss;
      - `pending` or `ready`: Apply, Decline;
      - `applied` and soft: Undo.
    - A 409 message is shown inline.

- [ ] **Step 1: Write `ImproveTests`.** The fixtures decode; `Proposal.isWaiting` is true for pending and ready; `Experiment.result.winner` decodes, including when it is null.
- [ ] **Step 2: Run `cd apps/studio && swift test --filter ImproveTests`.** Expected: FAIL.
- [ ] **Step 3: Implement the models, then the views.**
- [ ] **Step 4: Run `swift test` and `scripts/bundle-studio.sh`.** Expected: PASS, and the app builds.
- [ ] **Step 5: Screenshot the Proposals and Analytics pages** against a throwaway engine with fixture data into `docs/notes/phase5/`. Then commit `feat(studio): Proposals page, experiments and playbook`.

### Task 11: Acceptance and docs

- [ ] **learn:**
  - Throwaway engine (`SMA_HOME=<tmp> SMA_TOKEN=t`, port 8799) seeded with 6 posts and 72 h snapshots.
  - Call `POST /learn/run?channel_id=` with the real claude CLI.
  - Check that the playbook changed and that the next `script` prompt contains it.
- [ ] **A/B:**
  - Create an experiment and start 4 runs; they alternate A/B (from `run.params_json`).
  - Seed 72 h numbers, run `evaluate`, and read the result with its winner.
- [ ] **Code proposal round trip:**
  - Use a throwaway clone of this repo with `engine-boot.sh` under a throwaway LaunchAgent label.
  - Run (a) a harmless code proposal: build, tests pass, apply, restart, `applied`.
  - Run (b) a proposal that raises at import: apply, 4 failed starts, reset to base, `rolled_back`, notification sent.
- [ ] **rnd_scout:** run once on the live engine (`POST /scout/run`, the user's subscription) and check that the ideas have sources.
- [ ] **Live engine:**
  - Do the busy check and back up the DB.
  - Run `scripts/launchagent.sh install`, which now uses `engine-boot.sh`.
  - Confirm `/health` answers and migration 7 ran.
- [ ] **Docs:**
  - Tick the Phase 5 roadmap items with evidence.
  - Update HANDOFF.
  - Write the ledger.
