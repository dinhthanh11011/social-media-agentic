# Phase 1: Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Python engine runs 24/7. It has a SQLite store, 4-layer config, a workflow runner with live progress, approval gates, rerun, resume, usage-limit and budget handling, and a `claude` CLI agent runner with terminal streaming. A SwiftUI Studio app manages it: Workflows, Run detail, Channels and Settings.

**Architecture:** The `engine/` package `sma` is a FastAPI app on `127.0.0.1:8765`. It persists everything to SQLite (WAL) and broadcasts every state change on a WebSocket event stream. Steps are async Python functions registered by type. Agent steps spawn `claude -p --output-format stream-json` in a PTY. `apps/studio` is a SwiftPM package: a `StudioCore` library (models, client, reducers; unit-tested) plus a `Studio` executable (SwiftUI views), bundled into an ad-hoc-signed `.app`.

**Tech Stack:**
- Engine: Python 3.12 (uv), FastAPI, uvicorn, pydantic 2, PyYAML, keyring, httpx, pytest, pytest-asyncio
- Studio: Swift 6 / SwiftUI with a macOS 15 target, SwiftTerm

**Spec:** [docs/superpowers/specs/2026-12-25-social-media-agentic-design.md](../specs/2026-12-25-social-media-agentic-design.md) (§5–§9, §12, §15–§16)

## Global Constraints

- macOS only (Apple Silicon); Studio deployment target macOS 15.
- The engine listens on `127.0.0.1` only. Every HTTP/WS request needs `Authorization: Bearer <token>`; WS accepts `?token=`. The token lives in the macOS Keychain (service `SocialAgentic`, account `engine-token`). The env `SMA_TOKEN` overrides it (tests).
- Data dir: `~/Library/Application Support/SocialAgentic/`. The env `SMA_HOME` overrides it (tests always set it to a tmp dir).
- Config precedence: `channel` > `account` > `platform` > `global` > code default.
- `publishing.ai_label` is always `true`; setting it `false` at any layer is rejected.
- Secrets never go into SQLite, logs or API responses. The API only reports whether a secret is present.
- Status values (exact strings):
  - run: `queued | running | waiting_approval | waiting_limit | blocked_budget | succeeded | failed | cancelled`
  - step: `pending | running | succeeded | failed | skipped | waiting_approval | waiting_limit | cancelled`
- Every state change is written to SQLite first, then published as an event.
- Language: UI copy may be Vietnamese. Code, identifiers and logs are English.

## Review Focus

1. **Engine killed mid-step.** On restart, `running` steps become `pending` and the run continues. No step's output is lost or duplicated. Test: `test_resume_after_crash` (Task 7).
2. **Studio opened while the engine is down, or after it restarts.** Studio shows "Engine offline", reconnects with backoff and re-syncs runs from `since_id`. It does not crash. Test: `testReconnectReplaysMissedEvents` (Task 11).
3. **A workflow edited while a run of the old version is in progress.** The running run keeps its pinned version; edits create a new version. Test: `test_run_pins_workflow_version` (Task 6).
4. **The `claude` binary is missing, not logged in, or hits the usage limit.** Missing or not logged in → the step fails with a readable message. Usage limit → `waiting_limit` with `retry_at`, never `failed`. Tests: `test_claude_missing_binary`, `test_usage_limit_sets_retry_at` (Task 9).
5. **A config value is invalid for its schema at a deep layer** (e.g. a string for `cadence.videos`). It is rejected at write time with the key path. Resolution never sees invalid data. Test: `test_set_rejects_invalid_value` (Task 3).

---

## File Structure

```text
Makefile                         # bootstrap, test, engine, studio, dev targets
scripts/bootstrap.sh             # install/check uv, rustup, ffmpeg, Xcode CLT
scripts/launchagent.sh           # install|uninstall|status com.socialagentic.engine
engine/pyproject.toml
engine/sma/__init__.py
engine/sma/paths.py              # data dirs
engine/sma/db.py                 # connect + migrate
engine/sma/migrations/0001_init.sql
engine/sma/config/schema.py      # pydantic AppConfig (all groups, defaults)
engine/sma/config/store.py       # ConfigStore: layers + resolve + provenance
engine/sma/repo.py               # platforms/accounts/channels CRUD
engine/sma/events.py             # EventBus (persist + fan-out + replay)
engine/sma/workflow/defs.py      # WorkflowDef/StepDef + YAML + validation + WorkflowRepo
engine/sma/workflow/steps.py     # registry + StepContext + demo steps
engine/sma/workflow/errors.py    # RetryLater, StepFailed
engine/sma/workflow/runner.py    # Runner
engine/sma/budget.py             # month spend + cap check
engine/sma/secrets.py            # keyring wrapper + engine token
engine/sma/agents/claude_cli.py  # ClaudeSession, UsageLimited
engine/sma/agents/terminals.py   # TerminalHub (PTY sessions, ring buffers)
engine/sma/api/app.py            # create_app + routes
engine/sma/scheduler.py          # tick loop
engine/sma/cli.py                # `sma serve|progress|run`
engine/tests/...                 # one test file per module
workflows/demo.yaml
apps/studio/Package.swift
apps/studio/Sources/StudioCore/{Models.swift,EngineClient.swift,EventStream.swift,RunStore.swift,ConfigForm.swift,Keychain.swift}
apps/studio/Sources/Studio/{StudioApp.swift,Sidebar.swift,WorkflowsView.swift,WorkflowEditor.swift,RunDetailView.swift,TerminalPane.swift,ChannelsView.swift,SettingsView.swift,Placeholders.swift}
apps/studio/Tests/StudioCoreTests/...
scripts/bundle-studio.sh         # → build/Studio.app (Info.plist, ad-hoc codesign)
```

---

### Task 1: Bootstrap, repo layout, paths

**Files:**
- Create: `Makefile`, `scripts/bootstrap.sh`, `engine/pyproject.toml`, `engine/sma/__init__.py`, `engine/sma/paths.py`
- Test: `engine/tests/test_paths.py`

**Interfaces:**
- Produces: `sma.paths.home() -> Path` (`$SMA_HOME` or `~/Library/Application Support/SocialAgentic`, created on first call), `db_path() -> Path` (`home()/app.db`), `runs_dir() -> Path` (`home()/runs`), `profiles_dir()`, `assets_dir()`, `skills_dir() -> Path` (repo `skills/`, found as `Path(__file__).parents[2]/"skills"`)

- [ ] **Step 1:** Write `bootstrap.sh`. It is idempotent: it checks and installs `uv` (brew), `rustup` with the stable toolchain (`curl https://sh.rustup.rs | sh -s -- -y`), `ffmpeg` (brew) and Xcode CLT (`xcode-select -p`), then runs `uv sync` in `engine/`. It prints a ✔/✘ table.
- [ ] **Step 2:** Write the `Makefile` targets:
  - `bootstrap`
  - `test` (`cd engine && uv run pytest -q` and `cd apps/studio && swift test`)
  - `engine` (`cd engine && uv run sma serve`)
  - `studio` (`scripts/bundle-studio.sh && open build/Studio.app`)
- [ ] **Step 3:** Set up `pyproject.toml`: project `sma`, `requires-python = ">=3.12"`, script `sma = "sma.cli:main"`, and the dependencies from the Tech Stack. In pytest config set `asyncio_mode = "auto"`.
- [ ] **Step 4: Write failing tests:**
  - `test_home_respects_env(tmp_path, monkeypatch)`: with `SMA_HOME=tmp_path/x` → `home() == tmp_path/"x"` and the directory exists
  - `test_subdirs_under_home`: `runs_dir().parent == home()`
- [ ] **Step 5:** Run `cd engine && uv run pytest tests/test_paths.py -q` → FAIL. Implement `paths.py`. Run again → PASS.
- [ ] **Step 6:** Run `./scripts/bootstrap.sh` → all ✔. Commit: `chore: bootstrap, engine skeleton, paths`.

### Task 2: SQLite schema and migrations

**Files:**
- Create: `engine/sma/db.py`, `engine/sma/migrations/0001_init.sql`
- Test: `engine/tests/test_db.py`

**Interfaces:**
- Produces:
  - `connect(path: Path) -> sqlite3.Connection`: WAL, `foreign_keys=ON`, `row_factory=sqlite3.Row`, `check_same_thread=False`
  - `migrate(conn) -> int`: applies `migrations/NNNN_*.sql` in order, tracks `PRAGMA user_version`, returns the version

Tables (all `id INTEGER PRIMARY KEY`, `created_at TEXT DEFAULT CURRENT_TIMESTAMP`, JSON columns stored as TEXT):

| table | columns |
|---|---|
| platform | key TEXT UNIQUE (`tiktok`), name |
| account | platform_id FK, handle, display_name, profile_dir, proxy TEXT NULL, health TEXT DEFAULT 'unknown' |
| channel | account_id FK, name, topic, persona_json, brand_json, playbook_md TEXT DEFAULT '', active INT DEFAULT 1 |
| config_layer | scope TEXT CHECK IN (global,platform,account,channel), scope_id INT NULL, data_json, updated_at; UNIQUE(scope, scope_id) |
| workflow | name, version INT, yaml TEXT, is_current INT; UNIQUE(name, version) |
| run | workflow_id FK, channel_id FK NULL, status, params_json, current_step, progress REAL, error, retry_at TEXT NULL, started_at, finished_at |
| step_run | run_id FK, step_id TEXT, type, status, progress REAL, message, input_json, output_json, error, attempts INT, retry_at, started_at, finished_at; UNIQUE(run_id, step_id) |
| step_log | step_run_id FK, ts, line |
| artifact | run_id FK, step_run_id FK, kind TEXT (`text,json,image,audio,video,dir,other`), label, path |
| cost_entry | run_id FK NULL, channel_id FK NULL, provider, units REAL, usd REAL, ts |
| event_log | ts, type, payload_json |
| content, post, metric_snapshot, trend_item, experiment, proposal | create with the columns listed in spec §6 now (unused until later phases) |

- [ ] **Step 1: Write failing tests:**
  - `test_migrate_creates_tables`: every table name above exists in `sqlite_master`
  - `test_migrate_idempotent`: calling it twice returns the same version and does not raise
  - `test_wal_and_fk`: `PRAGMA journal_mode` == `wal`, and an insert into `channel` with a bad `account_id` raises `IntegrityError`
- [ ] **Step 2:** Run → FAIL. Implement. Run → PASS.
- [ ] **Step 3:** Commit: `feat(engine): sqlite schema and migrations`.

### Task 3: Config schema and layered store

**Files:**
- Create: `engine/sma/config/schema.py`, `engine/sma/config/store.py`
- Test: `engine/tests/test_config.py`

**Interfaces:**
- Produces:
  - `AppConfig` (pydantic, every field has a default), with these groups and exact defaults from spec §7 and §16:
    - `content.language: Literal["en","vi"] = "en"`, `content.words_per_second: dict = {"en": 2.6, "vi": 3.0}`
    - `autonomy.publish_mode: Literal["auto","review"]="review"`, `engage_mode: Literal["auto","review","off"]="auto"`, `review_timeout_hours: int = 24`, `review_timeout_action: Literal["skip","publish"]="skip"`
    - `self_improve.soft_changes: Literal["auto","propose","off"]="auto"`, `skill_changes: Literal["propose","off"]="propose"`, `code_changes: Literal["propose","off"]="propose"`, `experiments_enabled=True`, `rnd_schedule="weekly"`
    - `cadence.videos=1`, `cadence.days=1`, `posting_windows: list[str]=["11:00-13:00","19:00-22:00"]`, `timezone="America/New_York"`, `min_gap_minutes=180`, `max_per_day=3`
    - `budget.monthly_cap_usd=50.0`, `per_video_cap_usd=1.0`, `on_exceed: Literal["pause","downgrade_models"]="pause"`
    - `models.llm_auth: Literal["claude_cli","api_key"]="claude_cli"`, `concurrency=2`, `by_step: dict[str,str] = {"default": "sonnet", "script": "opus", "scenes": "opus"}`
    - `limits.renders=1`, `limits.browsers=1`
    - `video.min_seconds=60`, `max_seconds=90`, `render_mode: Literal["kit","bespoke","auto"]="auto"`, `tts_provider: Literal["edge","gemini"]="edge"`, `voice: dict = {"en": "en-US-AndrewNeural", "vi": "vi-VN-HoaiMyNeural"}`, `tts_rate="+8%"`, `music=True`, `visual_sources: Literal["ai_image","stock","both","none"]="both"`, `characters: Literal["off","recurring"]="off"`, `qc_min_score=7`, `qc_max_loops=2`
    - `research.sources=["google_trends","reddit","news"]`, `country: dict={"en":"US","vi":"VN"}`, `refresh_hours=6`
    - `engagement.reply_own_comments=True`, `replies_per_day=30`, `likes_per_day=40`, `watch_minutes_per_day=20`, `human_delay_range=[4,25]`
    - `publishing.adapter: Literal["browser","api","android"]="browser"`, `ai_label: Literal[True]=True`, `attach_products=False`, `warmup_days=3`, `max_shoppable_per_day=3`
    - `notifications.macos=True`, `telegram=False`, `events=["needs_human","run_failed","budget_blocked"]`
  - `Scope = Literal["global","platform","account","channel"]`
  - `ConfigStore(conn)` with:
    - `.set(scope, scope_id, key: str, value) -> None`: dotted key; validates by merging into the effective config and calling `AppConfig.model_validate`; raises `ConfigError(key, msg)`
    - `.unset(scope, scope_id, key) -> None`
    - `.layer(scope, scope_id) -> dict`
    - `.resolve(channel_id: int|None=None, account_id: int|None=None, platform_id: int|None=None) -> Resolved`: derives the missing parent ids from the DB
  - `Resolved(values: AppConfig, source: dict[str, str])`: the source is `"default"` or a scope name, per dotted leaf key
  - `json_schema() -> dict` (`AppConfig.model_json_schema()`)

- [ ] **Step 1: Write failing tests:**
  - `test_default_when_no_layers`: `resolve().values.video.min_seconds == 60` and `source["video.min_seconds"] == "default"`
  - `test_channel_overrides_global`: global `cadence.videos=2`, channel `=3` → 3 with source `"channel"`; a different channel → 2 with source `"global"`
  - `test_account_and_platform_chain`: a value set on the platform shows for a channel under it, with source `"platform"`
  - `test_set_rejects_invalid_value`: `set("channel", id, "cadence.videos", "abc")` raises `ConfigError` with `.key == "cadence.videos"`
  - `test_ai_label_cannot_be_false`: setting it `False` raises `ConfigError`
  - `test_unknown_key_rejected`: `"video.nope"` raises `ConfigError`
  - `test_unset_restores_inheritance`
- [ ] **Step 2:** Run → FAIL. Implement (deep-merge the dicts in precedence order, then validate; walk the leaves to build `source`). Run → PASS.
- [ ] **Step 3:** Commit: `feat(engine): layered config with provenance`.

### Task 4: Entities repo, secrets, event bus

**Files:**
- Create: `engine/sma/repo.py`, `engine/sma/secrets.py`, `engine/sma/events.py`
- Test: `engine/tests/test_repo.py`, `engine/tests/test_events.py`, `engine/tests/test_secrets.py`

**Interfaces:**
- Produces:
  - `repo.py`, dataclasses `Platform`, `Account`, `Channel` mirroring the table columns (with `persona: dict`, `brand: dict`), and functions:
    - `ensure_platform(conn, key, name) -> Platform`
    - `create_account(conn, platform_id, handle, display_name) -> Account`: sets `profile_dir = profiles_dir()/f"{platform_key}-{id}"`
    - `create_channel(conn, account_id, name, topic, persona, brand) -> Channel`
    - `get_channel`, `list_channels`, `update_channel(conn, id, **fields)`, `list_accounts`
  - `secrets.py`:
    - `get_secret(name) -> str|None`, `set_secret(name, value) -> None`, `has_secret(name) -> bool` (keyring service `SocialAgentic`)
    - `engine_token() -> str`: `$SMA_TOKEN`, or the Keychain value, or a newly generated `secrets.token_urlsafe(32)` that gets stored
    - Allowed names: `gemini_api_key`, `pexels_api_key`, `anthropic_api_key`, `telegram_bot_token`. Anything else → `ValueError`
  - `events.py`:
    - `Event(id: int, ts: str, type: str, payload: dict)`
    - `EventBus(conn)` with `.publish(type, payload) -> Event` (inserts into `event_log`, then puts into every subscriber queue) and `.subscribe(since_id: int = 0) -> AsyncIterator[Event]` (replays `event_log` rows with `id > since_id`, then streams live)
    - Event types used by later tasks: `run.updated`, `step.updated`, `step.log`, `artifact.added`, `config.updated`, `channel.updated`, `terminal.opened`, `terminal.closed`, `engine.started`
- [ ] **Step 1: Write failing tests:**
  - `test_create_channel_roundtrip`: the persona dict survives a round trip
  - `test_account_profile_dir_unique`
  - `test_publish_then_subscribe_replays(since_id=0)` gets both events in order
  - `test_live_delivery`: a subscriber receives an event published after it subscribed
  - `test_secret_name_whitelist`: an unknown name raises `ValueError` (use the `keyring.backends.null`/fail backend via a monkeypatched in-memory backend fixture)
  - `test_engine_token_env_override`
- [ ] **Step 2:** Run → FAIL. Implement. Run → PASS.
- [ ] **Step 3:** Commit: `feat(engine): entities, secrets, event bus`.

### Task 5: Workflow definitions

**Files:**
- Create: `engine/sma/workflow/defs.py`, `workflows/demo.yaml`
- Test: `engine/tests/test_workflow_defs.py`

**Interfaces:**
- Produces:
  - `StepDef(id: str, type: str, needs: list[str] = [], params: dict = {}, gate: bool = False, enabled: bool = True, retries: int = 0, slot: str|None = None)`
  - `WorkflowDef(name: str, description: str = "", trigger: dict = {}, steps: list[StepDef])`
  - `parse_yaml(text: str, known_types: set[str]) -> WorkflowDef`: raises `WorkflowError` on a duplicate id, an unknown `needs`, a cycle or an unknown type
  - `topo_order(wf) -> list[str]`
  - `WorkflowRepo(conn)` with:
    - `.save(yaml_text, known_types) -> tuple[int, int]` (workflow row id, version): bumps the version, sets `is_current`
    - `.current(name) -> (row_id, WorkflowDef)`
    - `.get(row_id) -> WorkflowDef`
    - `.list() -> list[dict]`: name, version, step count, description
    - `.seed_from_dir(path)`: saves each `workflows/*.yaml` whose content differs from the current version
- `workflows/demo.yaml`, in order: `prepare` (`demo.sleep`, seconds 3, ticks 5) → `think` (`demo.sleep`, needs prepare, gate true) → `render` (`demo.sleep`, slot renders) and `notes` (`demo.sleep`), both needing think → `finish` (`demo.sleep`, needs [render, notes])
- [ ] **Step 1: Write failing tests:**
  - `test_parse_demo`
  - `test_cycle_rejected`
  - `test_unknown_need_rejected`
  - `test_unknown_type_rejected`
  - `test_save_bumps_version`
  - `test_disabled_step_kept_in_order`: disabled steps stay in the definition; the runner skips them
- [ ] **Step 2:** Run → FAIL. Implement. Run → PASS.
- [ ] **Step 3:** Commit: `feat(engine): workflow definitions and versioning`.

### Task 6: Step registry and context

**Files:**
- Create: `engine/sma/workflow/steps.py`, `engine/sma/workflow/errors.py`
- Test: `engine/tests/test_steps.py`

**Interfaces:**
- Produces:
  - `errors.py`:
    - `StepFailed(message)`
    - `RetryLater(retry_at: datetime, reason: str)`
    - `Cancelled`
  - `@step_type(name: str)` registers `async def fn(ctx: StepContext) -> dict`; `registry() -> dict[str, Callable]`
  - `StepContext` fields: `run_id`, `step_id`, `step_run_id`, `channel_id`, `params: dict`, `inputs: dict[str, dict]` (outputs of the `needs` steps, by step id), `config: AppConfig`, `workdir: Path` (`runs_dir()/str(run_id)/step_id`, created)
  - `StepContext` async methods:
    - `progress(pct: float, message: str = "")`: clamps to 0..100, persists to `step_run`, emits `step.updated`
    - `log(line)`: `step_log` + `step.log`
    - `artifact(path, kind, label) -> int`
    - `cost(provider, usd, units=0)`
    - `check_cancelled()`: raises `Cancelled`
  - Built-in demo steps:
    - `demo.sleep`: params `seconds`, `ticks`; calls `progress` each tick, writes `note.txt` as an artifact, returns `{"ok": True}`
    - `demo.fail`: param `times`; fails the first `times` attempts, using a counter in the workdir
- [ ] **Step 1: Write failing tests:**
  - `test_registry_has_demo_steps`
  - `test_progress_clamped_and_persisted`: `progress(150)` → the DB stores 100
  - `test_artifact_recorded_with_event`
- [ ] **Step 2:** Run → FAIL. Implement. Run → PASS.
- [ ] **Step 3:** Commit: `feat(engine): step registry and context`.

### Task 7: Runner (gates, retries, rerun, resume, slots, budget)

**Files:**
- Create: `engine/sma/workflow/runner.py`, `engine/sma/budget.py`
- Test: `engine/tests/test_runner.py`, `engine/tests/test_budget.py`

**Interfaces:**
- Consumes: Tasks 3–6
- Produces:
  - `budget.month_spend(conn, channel_id: int|None) -> float`
  - `budget.check(conn, cfg: AppConfig, channel_id) -> bool`: True when the run may start; compares the channel spend and the global spend against `monthly_cap_usd`
  - `Runner(conn, bus, store: ConfigStore, workflows: WorkflowRepo)` with:
    - `async start(workflow_name: str, channel_id: int|None, params: dict = {}) -> int`: pins the current workflow row id; status `blocked_budget` if `budget.check` fails, otherwise `queued`, and schedules execution
    - `async approve(run_id, step_id)`, `async reject(run_id, step_id, reason)`
    - `async cancel(run_id)`
    - `async rerun_from(run_id, step_id)`: that step and all transitive dependents become `pending`, then execution restarts
    - `async resume_incomplete()`: `running` steps → `pending`, then resumes runs in `queued`/`running`
    - `async tick_retries(now)`: re-queues steps in `waiting_limit` whose `retry_at <= now`
    - `slots: dict[str, asyncio.Semaphore]` from `limits` plus `agents = models.concurrency`
- Execution rules:
  - Ready steps (all `needs` succeeded or skipped) run concurrently.
  - Disabled steps → `skipped`.
  - Exceptions:
    - `StepFailed` or any other exception → retry up to `retries` times with backoff 2^attempt seconds, then `failed`; the run becomes `failed`
    - `RetryLater` → step `waiting_limit` with `retry_at`, run `waiting_limit`
    - `Cancelled` → `cancelled`
  - `gate: true` → after success the step becomes `waiting_approval` and its dependents wait.
  - Run `progress` = mean of the enabled steps' progress.
  - The run's `current_step` = the id of a running step (the first in topo order).
- [ ] **Step 1: Write failing tests** (all against the demo steps with `seconds=0`):
  - `test_run_succeeds_in_topo_order`
  - `test_parallel_branches_both_run`
  - `test_gate_waits_then_approve_continues`
  - `test_reject_cancels_run`
  - `test_retry_then_fail` (`demo.fail` with times=3, retries=1 → failed, attempts=2)
  - `test_retry_then_succeed` (times=1, retries=1)
  - `test_rerun_from_keeps_upstream`: upstream `finished_at` unchanged, downstream rerun
  - `test_resume_after_crash`: create a run, mark a step `running` in the DB, build a new Runner, `resume_incomplete()` → the run succeeds
  - `test_run_pins_workflow_version`: start a run, save v2 of the workflow, the run executes v1 steps
  - `test_usage_limit_waits` (a test step raising `RetryLater`) → `waiting_limit`; `tick_retries(after)` → succeeds
  - `test_budget_blocks_start`: a cost entry ≥ cap → status `blocked_budget`
  - `test_slot_limits_concurrency`: two runs with the `renders` slot = 1 never overlap (record timestamps)
  - `test_events_emitted_for_transitions`
- [ ] **Step 2:** Run → FAIL. Implement. Run → PASS (also run the whole suite).
- [ ] **Step 3:** Commit: `feat(engine): workflow runner`.

### Task 8: HTTP/WS API and `sma` CLI

**Files:**
- Create: `engine/sma/api/app.py`, `engine/sma/cli.py`, `engine/sma/scheduler.py`
- Test: `engine/tests/test_api.py`, `engine/tests/test_scheduler.py`

**Interfaces:**
- Consumes: Tasks 2–7
- Produces:
  - `create_app(state: EngineState) -> FastAPI`
  - `EngineState(conn, bus, store, workflows, runner, terminals)` is built by `EngineState.open(home)`
- Routes (JSON; 401 without a valid token):

| Method | Path | Notes |
|---|---|---|
| GET | `/health` | `{ok, version, pid}` (no auth) |
| GET/POST | `/platforms`, `/accounts`, `/channels` | POST bodies mirror the `repo.create_*` arguments |
| GET/PATCH | `/channels/{id}` | |
| GET | `/config/schema` | JSON schema |
| GET | `/config?scope=&scope_id=` | `{layer, effective, source}`; `effective` resolves for that scope |
| PUT | `/config` | body `{scope, scope_id, key, value}`; 422 `{key, message}` on `ConfigError` |
| DELETE | `/config` | body `{scope, scope_id, key}` |
| GET | `/workflows` | |
| GET | `/workflows/{name}` | `{version, yaml, def, step_types}` |
| PUT | `/workflows/{name}` | body `{yaml}` → new version; 422 on `WorkflowError` |
| GET | `/runs?channel_id=&status=&limit=` | |
| GET | `/runs/{id}` | run + steps + artifacts |
| POST | `/runs` | body `{workflow, channel_id, params}` |
| POST | `/runs/{id}/cancel` | |
| POST | `/runs/{id}/steps/{step}/approve` | |
| POST | `/runs/{id}/steps/{step}/reject` | |
| POST | `/runs/{id}/steps/{step}/rerun` | |
| POST | `/runs/{id}/steps/{step}/progress` | body `{pct, message}` (used by `sma progress`) |
| GET | `/runs/{id}/steps/{step}/logs?after=` | |
| GET | `/artifacts/{id}` | file response |
| GET | `/secrets` | `{name: bool}` |
| PUT | `/secrets/{name}` | body `{value}` |
| WS | `/events?since_id=` | JSON events |

- `cli.py`:
  - `sma serve [--port 8765]`: opens the state, `migrate`, `seed_from_dir(workflows/)`, `resume_incomplete()`, starts the scheduler, serves uvicorn on 127.0.0.1
  - `sma progress <pct> [message]`: reads `SMA_API`, `SMA_TOKEN`, `SMA_RUN_ID`, `SMA_STEP_ID`
  - `sma run <workflow> [--channel ID]`
- `scheduler.Scheduler(runner).tick(now)`: calls `runner.tick_retries(now)`. The loop runs every 15 s. Later phases add cadence jobs here.
- [ ] **Step 1: Write failing tests** (httpx `AsyncClient` with `ASGITransport`; `SMA_HOME` and `SMA_TOKEN` set):
  - `test_requires_token`
  - `test_channel_crud`
  - `test_config_put_invalid_returns_422_with_key`
  - `test_start_demo_run_and_poll_until_waiting_approval_then_approve`
  - `test_ws_events_replay_since_id`
  - `test_progress_endpoint_updates_step`
  - `test_secrets_never_returned`: `GET /secrets` returns only booleans
  - `test_scheduler_tick_resumes_due_retry`
- [ ] **Step 2:** Run → FAIL. Implement. Run → PASS.
- [ ] **Step 3:** Manual check: `make engine`, then `curl -H "Authorization: Bearer $SMA_TOKEN" localhost:8765/workflows` lists `demo`.
- [ ] **Step 4:** Commit: `feat(engine): API, CLI, scheduler`.

### Task 9: Claude CLI agent runner and terminals

**Files:**
- Create: `engine/sma/agents/claude_cli.py`, `engine/sma/agents/terminals.py`
- Modify: `engine/sma/api/app.py` (terminal routes), `engine/sma/workflow/steps.py` (`demo.claude` step)
- Test: `engine/tests/test_claude_cli.py`, `engine/tests/fixtures/fake_claude.py`

**Interfaces:**
- Produces:
  - `TerminalHub` with:
    - `.open(argv: list[str], cwd: Path, env: dict, title: str, interactive: bool) -> Terminal`: runs the process in a PTY (`pty.openpty` + `asyncio.create_subprocess_exec`), keeps a 512 KiB ring buffer, emits `terminal.opened`/`terminal.closed`
    - `.get(id)`, `.list()`
  - `Terminal` with `.id`, `.write(bytes)` (interactive only), `.resize(cols, rows)`, `.wait() -> int`, `.subscribe() -> AsyncIterator[bytes]` (buffer replay, then live)
  - `ClaudeSession(hub, prompt: str, cwd: Path, model: str, allowed_tools: list[str], append_system: str = "", env: dict = {}, title: str = "")` with `async run(ctx: StepContext|None) -> AgentResult`:
    - argv: `claude -p <prompt> --output-format stream-json --verbose --model <model> --allowedTools <...> [--append-system-prompt ...]`
    - env adds `SMA_API`, `SMA_TOKEN`, `SMA_RUN_ID`, `SMA_STEP_ID`
    - parses JSON lines (strip ANSI first) and logs assistant text to `ctx.log`
    - the final `result` event sets the result: `AgentResult(text: str, is_error: bool, cost_usd: float, session_id: str, terminal_id: str)`; records `ctx.cost("claude", cost_usd)`
  - `UsageLimited(RetryLater)`: raised when the output matches `/usage limit|limit reached|resets? (at )?(\d{1,2}(:\d\d)?\s?[ap]m)/i`. `retry_at` = the parsed reset time (local tz), or now + 30 min when unparseable.
  - Missing binary → `StepFailed("claude CLI not found on PATH; install Claude Code and run `claude` once to log in")`.
  - Routes:
    - `GET /terminals`
    - `POST /terminals` (body `{kind: "claude", cwd?}` → interactive `claude` in `skills_dir().parent`)
    - `WS /terminals/{id}`: server→client bytes; client→server `{"input": "..."}` or `{"resize": [c, r]}`
  - `demo.claude` step: prompt "Run `sma progress 20 step1`, then `sma progress 60 step2`, then `sma progress 100 done`, then reply DONE". Model `by_step.default`; allowed tools `Bash(sma progress:*)`.
- [ ] **Step 1:** Write the fixture `fake_claude.py`. It takes `FAKE_MODE` = `ok | limit | error`. It prints stream-json lines (`system`, `assistant` text, `result` with `total_cost_usd: 0.01`), or for `limit` prints `Claude usage limit reached. Your limit will reset at 5pm` and exits 1. Tests put it on PATH as `claude` via a tmp bin dir.
- [ ] **Step 2: Write failing tests:**
  - `test_session_ok_parses_result_and_cost`
  - `test_usage_limit_sets_retry_at`: hour == 17
  - `test_claude_missing_binary`: empty PATH → `StepFailed` with the message
  - `test_terminal_replay_buffer`: a late subscriber gets the earlier output
  - `test_interactive_terminal_write_echo`: argv `cat` echoes the input
- [ ] **Step 3:** Run → FAIL. Implement. Run → PASS.
- [ ] **Step 4:** Manual: `sma run demo_claude` (add `workflows/demo_claude.yaml` with the single step) against the real `claude` → succeeds, progress reaches 100.
- [ ] **Step 5:** Commit: `feat(engine): claude CLI sessions and PTY terminals`.

### Task 10: LaunchAgent

**Files:**
- Create: `scripts/launchagent.sh`

- [ ] **Step 1:** Write `install`. It writes `~/Library/LaunchAgents/com.socialagentic.engine.plist` with:
  - `ProgramArguments = [<abs uv>, "run", "--project", "<repo>/engine", "sma", "serve"]`
  - `RunAtLoad`, `KeepAlive = true`
  - `StandardOut/ErrorPath = $HOME/Library/Logs/SocialAgentic/engine.log`
  - `EnvironmentVariables.PATH` including `~/.local/bin:/opt/homebrew/bin:~/.cargo/bin:/usr/bin:/bin`, so `claude` and `ffmpeg` resolve

  Then `launchctl bootstrap gui/$UID <plist>`. `uninstall` runs `bootout` and removes the plist; `status` runs `launchctl print`.
- [ ] **Step 2:** Verify: run `install`, `curl localhost:8765/health` → ok; `kill <pid>` → within 10 s `/health` shows a new pid.
- [ ] **Step 3:** Commit: `chore: launchagent for engine`.

### Task 11: Studio core (models, client, event stream, stores)

**Files:**
- Create: `apps/studio/Package.swift`, `apps/studio/Sources/StudioCore/*.swift`
- Test: `apps/studio/Tests/StudioCoreTests/{DecodingTests,RunStoreTests,EventStreamTests,ConfigFormTests}.swift` with JSON fixtures in `Tests/StudioCoreTests/Fixtures/`

**Interfaces:**
- Produces:
  - `Package.swift`: platforms `.macOS(.v15)`; products: library `StudioCore`, executable `Studio`; dependency SwiftTerm `from: "1.2.0"`
  - Models (Codable, snake_case decoding): `Channel`, `Account`, `Platform`, `WorkflowSummary`, `WorkflowDetail`, `Run`, `StepRun`, `Artifact`, `EngineEvent(id, ts, type, payload: JSONValue)`, `RunStatus`/`StepStatus` enums matching the Global Constraints strings, `JSONValue`
  - `EngineClient(baseURL: URL, token: String)`: async methods for every route in Task 8 that Studio uses; throws `EngineError.offline | .http(status, body)`
  - `Keychain.engineToken() -> String?` (service `SocialAgentic`, account `engine-token`)
  - `EventStream(client)`: `AsyncStream<EngineEvent>` over `URLSessionWebSocketTask`; tracks `lastId`; reconnects with backoff 1, 2, 4 … 30 s using `since_id = lastId`
  - `@Observable RunStore`: `runs: [Int: Run]`, `steps: [Int: [StepRun]]`, `logs: [stepRunId: [String]]`; `apply(_ e: EngineEvent)`; `load(runId)`
  - `ConfigForm.fields(schema: JSONValue, effective: JSONValue, source: [String: String]) -> [ConfigField]`, where `ConfigField(key, title, kind: .bool | .int | .double | .string | .enumeration([String]) | .stringList | .json, value, source, isOverridden)`
- [ ] **Step 1: Write failing tests:**
  - `testDecodeRunWithSteps` (fixture from the real `GET /runs/{id}` output saved during Task 8)
  - `testRunStoreAppliesStepUpdated`
  - `testRunStoreIgnoresStaleEvent`: an event with a lower id than already applied is ignored
  - `testReconnectReplaysMissedEvents`: EventStream against a mock `WebSocketConnecting` protocol: the drop then reconnect uses `since_id = lastId`
  - `testConfigFormBuildsEnumAndSource`: `autonomy.publish_mode` → `.enumeration(["auto","review"])` with the source `"global"`
- [ ] **Step 2:** Run `cd apps/studio && swift test` → FAIL. Implement. Run → PASS.
- [ ] **Step 3:** Commit: `feat(studio): core models, client, event stream, stores`.

### Task 12: Studio app shell, Workflows, Run detail, Terminal

**Files:**
- Create: `apps/studio/Sources/Studio/{StudioApp,Sidebar,WorkflowsView,WorkflowEditor,RunDetailView,TerminalPane,Placeholders}.swift`, `scripts/bundle-studio.sh`

**Interfaces:**
- Consumes: Task 11
- Produces:
  - **App shell:** `StudioApp` has a `WindowGroup` with a `NavigationSplitView` sidebar: Dashboard, Channels, Workflows, Review, Calendar, Analytics, Trends, Proposals, Settings. Not-yet-built pages show `Placeholders.comingIn(phase:)`. A `MenuBarExtra` shows the engine status (online/offline, running runs count, waiting approvals) with buttons Open Studio / Start Engine / Stop Engine (`launchctl kickstart`/`bootout` via `Process`).
  - **WorkflowsView:** two tabs, Templates and Runs.
    - Templates: a list with name, version and steps. Selecting one opens `WorkflowEditor`: a table of steps with enabled toggle, gate toggle, drag-reorder (rewrites the order; `needs` stays), a params JSON editor and retries; an "Advanced: YAML" text view; Save → `PUT /workflows/{name}`, with 422 errors shown inline; "Run now" (channel picker).
    - Runs: a list filtered by channel/status with a progress bar and the current step.
  - **RunDetailView:** follows the sketch in spec §8.
    - Each step row shows a status icon, name, duration, cost, % bar and message.
    - Expanding a row shows the live log tail and artifacts. An artifact opens in a QuickLook preview (`.quickLookPreview`); text/json opens in an inline viewer.
    - Toolbar: Cancel, Rerun from… (step menu). Approve/Reject buttons appear on a `waiting_approval` step.
    - Footer: total time and cost against `per_video_cap_usd`.
    - A `waiting_limit` step shows its retry time.
  - **TerminalPane:** a SwiftTerm `TerminalView` bound to `WS /terminals/{id}`. A run's agent steps show a "Terminal" button. A sidebar footer button "New Claude terminal" → `POST /terminals`.
  - **`bundle-studio.sh`:**
    1. `swift build -c release`
    2. creates `build/Studio.app/Contents/{MacOS,Info.plist}` (bundle id `com.socialagentic.studio`, `LSMinimumSystemVersion` 15.0)
    3. `codesign --force -s - build/Studio.app`
- [ ] **Step 1:** Implement the shell and bundle script. `make studio` opens the app; the sidebar shows all 9 pages; with the engine stopped the menu bar shows Offline.
- [ ] **Step 2:** Implement WorkflowsView and WorkflowEditor. Verify: toggle the `notes` step off and save → `GET /workflows/demo` shows a new version with `enabled: false`.
- [ ] **Step 3:** Implement RunDetailView. Verify:
  - Run `demo` → progress moves live, then stops at `think` waiting approval. Approve → finishes.
  - Open the `note.txt` artifact.
  - Rerun from `render` → only `render` and `finish` rerun.
- [ ] **Step 4:** Implement TerminalPane. Verify:
  - Run `demo_claude` → its terminal shows claude's output live.
  - "New Claude terminal" gives an interactive session where typing works.
- [ ] **Step 5:** Take screenshots of each verified state and save them to `docs/notes/phase1/` (used as evidence in the roadmap). Commit: `feat(studio): shell, workflows, run detail, terminals`.

### Task 13: Studio Channels and Settings (config editor, secrets)

**Files:**
- Create: `apps/studio/Sources/Studio/{ChannelsView,SettingsView}.swift`

**Interfaces:**
- Consumes: Task 11 (`ConfigForm`, `EngineClient`)
- Produces:
  - **ChannelsView:** accounts and channels list.
    - New Account sheet: platform (TikTok), handle, display name.
    - New Channel sheet: account, name, topic, **language picker (English / Tiếng Việt)**. The picker writes `content.language` at the channel layer.
    - Persona editor: tone, point of view, banned words.
    - Brand editor: name, accent colours, logo text.
  - **SettingsView:**
    - A scope picker: Global / Platform / Account / Channel, plus an entity picker.
    - Grouped `ConfigForm` fields. Each field shows its effective value and a source badge ("from Global" etc.); "Override here" makes it editable, "Reset" unsets it. 422 errors appear under the field.
    - A Secrets section lists the allowed names with Set/Replace (a SecureField) and a present ✔ indicator, plus a help link for each key (Gemini: aistudio.google.com/apikey, Pexels: pexels.com/api).
    - An Engine section: status, log file path, Start/Stop.
- [ ] **Step 1:** Implement. Verify:
  - Create the account `why-en` and the channel "Why?" with language English.
  - In Settings → Global set `cadence.videos=2`. Channel "Why?" shows 2 "from Global". Override to 1 → shows "Channel". Reset → back to 2.
  - Set `publishing.ai_label` → the control is disabled (always on).
- [ ] **Step 2:** Commit: `feat(studio): channels and layered settings`.

### Task 14: Phase 1 acceptance

- [ ] **Step 1:** On the current machine run `make bootstrap && make test` → all green; paste the summary into the roadmap log.
- [ ] **Step 2:** Go through every Phase 1 checkbox in [roadmap.md](roadmap.md). Tick each with evidence: a command output line or a screenshot path in `docs/notes/phase1/`. Simulate the usage limit by running `demo_claude` with `PATH` pointing to `fake_claude.py` in `FAKE_MODE=limit`. Simulate the budget block by inserting a `cost_entry` ≥ cap.
- [ ] **Step 3:** Request a code review (superpowers:requesting-code-review) of the whole phase and fix the findings.
- [ ] **Step 4:** Update the roadmap status to "xong" with the date. Commit and push: `docs: phase 1 accepted`.
