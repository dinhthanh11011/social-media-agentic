# Phase 2: Video Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run the `make_video` workflow for a channel and get a QC-passed 60–90 s 9:16 "Why?"-style video with voice, karaoke captions, visuals, music and SFX, in English or Vietnamese depending on the channel's `content.language`. Target: ≤ 15 min and ≤ $1 per video.

**Architecture:**
- **Agent steps** (topic, facts, script, storyboard, QC, caption, bespoke hook) run `ClaudeSession` from Phase 1 with prompts in `engine/sma/prompts/` and return validated JSON.
- **Deterministic steps** (trend fetch, TTS, captions, visuals, render, checks) are plain Python.
- **Rendering** uses `skills/scene-kit`: a data-driven fork of make-video's fframes-short kit. It reads `scenes.json` + `brand.json` + images at runtime, so a normal video needs no Rust rebuild. Bespoke hook scenes compile into a per-run crate copy in its own render slot.

**Tech Stack:** Phase 1 stack, plus:
- `edge-tts`, `httpx`, `feedparser`, `jsonschema`, `Pillow`
- Rust stable with fframes 1.4.4, ffmpeg/ffprobe

**Spec:** [docs/superpowers/specs/2026-12-25-social-media-agentic-design.md](../specs/2026-12-25-social-media-agentic-design.md) (§8 make_video, §9 kit/bespoke, §15 cost/time targets, §16 language/voice/visuals)

**Depends on:** Phase 1 accepted (runner, StepContext, ClaudeSession, ConfigStore, API, Studio run detail).

## Global Constraints

- Output: 1080×1920, 30 fps, H.264. Loudness −16 ±1 LUFS integrated, true peak ≤ −1 dBFS. Audio duration = video duration ±0.05 s.
- Duration within `video.min_seconds`..`video.max_seconds` (defaults 60..90).
- Language comes from `content.language` (`en` | `vi`) and drives:
  - the voice: `video.voice[lang]`
  - the trend country: `research.country[lang]`
  - prompt language and the script, caption and hashtags
  - the duration estimate: `content.words_per_second[lang]`
- Stage units are 900×1600 (kit convention). All text must render without missing glyphs in both languages (Inter covers Vietnamese).
- Every agent step validates its JSON output against a schema in `engine/sma/schemas/` and re-asks once on a failure, with the validation error.
- Every artifact a step produces is registered via `ctx.artifact` so it shows in Studio.
- Every external cost is recorded via `ctx.cost`. Claude cost comes from the `result` event.
- Missing optional keys (Pexels, Gemini) degrade gracefully: the step falls back and logs why. They never fail the run.
- Music: Incompetech (CC BY 4.0). The credit line is appended to the post caption.

## Decisions made while building (they win over the text below)

- 2026-12-25, user: the video core comes first and must be the best it can be; platforms and publishing are add-ons.
- 2026-12-26: free photos are too unreliable to carry a video (rate limits, wrong subject). Template `drawing` and the cover picture are vector
  shapes in `scenes.json`: the storyboard says what to draw (`art`), one agent per scene draws, one agent looks at the rendered result and
  redraws what fails (`steps/draw.py`). Drawings are remembered per run, so a QC loop pays only for changed scenes.
- 2026-12-25, user: one video renders in several shapes. `scene-kit --format 9x16|16x9|1x1|4x5`; config `video.formats` (default `["9x16"]`).
  Script, voice, captions and pictures are shared; only the render and its checks run per shape.
- Kit defaults follow the project folder (`vo/vo.json`, `caps.json`), not make-video's `out/`.
- Scenes may have `bg` (a dimmed full-screen picture) and `cues` (caption chunk on which each element appears).
- The voice is chosen by comparison (Task 2), not fixed to edge-tts: `tts_provider` is `auto | edge | local`; Gemini TTS and `caption_align` were
  dropped (reasons in `docs/notes/spike-voice.md`). A voice that fails is replaced by the next one.
- The script is written twice: a draft, then an editor pass. `script.json` is `{title, scenes: [{beat, lines: [{say, show}]}]}`.
- Pictures: Pexels (key), Openverse, Wikimedia Commons, NASA (no key). An agent looks at the candidates and picks; credits are kept.
- Music: Incompetech, or a bed composed on the Mac (`providers/bed.py`) when the download fails.
- QC looks at two frames of every scene of the finished file, not at evenly spaced frames.
- `render_mode` defaults to `kit`. Drawing the opening costs about as much as the rest of the video, so `auto` and `bespoke` are a choice.
- Task 7's duration rule: up to 8 % off is fixed by speaking slightly faster or slower; more sends the run back to `script` once.

## Review Focus

1. **The agent returns a script that is too long or too short for 60–90 s.** The `script` step re-asks with the measured estimate before any TTS spend. After TTS, a real duration outside the range sends the run back to `script` once. Tests: `test_script_length_guard`, `test_voice_duration_out_of_range_requests_rerun` (Tasks 6, 7).
2. **The storyboard names a template, or a template field, that does not exist,** or an image query returns nothing. Validation against the kit schemas rejects it before render. A missing image swaps the scene to `fact_card`. Tests: `test_storyboard_rejects_unknown_template`, `test_visuals_fallback_to_fact_card` (Tasks 6, 8).
3. **Vietnamese diacritics and long words overflow the stage.** Kit templates shrink text to fit a max width using `kit::tw`. `short inspect` must report no outside-canvas text on the vi fixture. Test: `vi_fixture_inspect_clean` (Task 3).
4. **Two runs render at the same time.** Each render uses its slot's own `CARGO_TARGET_DIR` and its own output dir. Neither corrupts the other. Test: `test_render_slots_isolated` (Task 9).
5. **edge-tts network failure or throttling mid-script.** The voice step retries per line with backoff. After 3 failures it raises `RetryLater` (now + 10 min), not `failed`. Test: `test_tts_transient_failure_retries_later` (Task 5).

---

## File Structure

```text
skills/make-video/                      # moved from make-video/ (git mv), paths fixed
skills/scene-kit/                       # Rust crate (fork of fframes-short), data-driven
  Cargo.toml  .cargo/config.toml (no target-dir)  media/ (fonts)  sfx/gen_sfx.sh
  src/{lib.rs,main.rs,kit.rs,chrome.rs,brand.rs,spec.rs}
  src/templates/{mod.rs,hook_title.rs,big_number.rs,fact_card.rs,compare_2.rs,list_3.rs,
                 image_caption.rs,timeline.rs,quote.rs,myth_fact.rs,end_card.rs}
  schemas/<template>.json               # JSON Schema of each template's `data`
  TEMPLATES.md                          # human/agent-readable template catalog
  fixtures/{en,vi}/                     # scenes.json brand.json out/vo out/caps.json
skills/script-writer/SKILL.md           # hook/retention rules for agents (en + vi)
engine/sma/providers/tts/{base.py,edge.py,gemini.py}
engine/sma/providers/visuals/{pexels.py,gemini_image.py}
engine/sma/providers/music.py           # wraps skills/make-video/scripts/music.py
engine/sma/research/sources.py          # google_trends, reddit, news
engine/sma/video/{captions.py,render.py,qc.py,project.py}
engine/sma/prompts/{topic_pick,research_facts,script,storyboard,qc_review,caption_post,bespoke_hook}.md
engine/sma/schemas/{topic,facts,script,storyboard,qc,caption}.json
engine/sma/steps/{research.py,writing.py,media.py,render.py,qc.py,publish_prep.py}
workflows/make_video.yaml
docs/notes/spike-voice.md
```

`video/project.py` defines the per-run video project dir (`runs/<run_id>/video/`). This is the single place that knows the file layout:
- `chunks.json`, `vo/vo.json`, `vo/vo-<i>.wav`, `caps.json`, `scenes.json`, `brand.json`
- `images/`, `music/bed.mp3`, `sfx/`, `out/video.mp4`, `out/strip.png`

---

### Task 1: Move make-video into skills/ and fix machine-specific paths

**Files:**
- Move: `make-video/` → `skills/make-video/` (`git mv`)
- Modify: `skills/make-video/template/*/.cargo/config.toml` (delete the `target-dir` line), `skills/make-video/scripts/newff.sh` (SFX source → `skills/scene-kit/sfx`), `skills/make-video/SKILL.md` (note the repo location)
- Create: `skills/scene-kit/sfx/gen_sfx.sh`

- [x] **Step 1:** `git mv make-video skills/make-video`. Remove the hard-coded `/Users/hao.nguyen/...` target dir; builds use `CARGO_TARGET_DIR` from the engine.
- [x] **Step 2:** Write `gen_sfx.sh`. It generates `whoosh_s.wav` (0.6 s band-passed pink noise with a rising sweep and fade), `pop_s.wav` (60 ms 880→440 Hz sine with exp decay), `click_s.wav` (15 ms noise burst) and `typing_s.wav` (8 random clicks over 0.8 s), using `ffmpeg -f lavfi`, at 48 kHz mono, peak −3 dBFS.
- [x] **Step 3:** Verify: `bash skills/scene-kit/sfx/gen_sfx.sh && ffprobe` on each file shows the expected durations. `grep -r "hao.nguyen" skills/` returns nothing.
- [x] **Step 4:** Commit: `chore: move make-video into skills, generate SFX locally`.

### Task 2: Voice spike (en + vi)

**Files:**
- Create: `docs/notes/spike-voice.md`, `engine/scripts/spike_voice.py` (throwaway; kept for reference)

- [x] **Step 1:** Run edge-tts on the same 3 lines in en (`en-US-AndrewNeural`, `en-US-AvaNeural`, `en-US-BrianNeural`) and vi (`vi-VN-HoaiMyNeural`, `vi-VN-NamMinhNeural`) at rates `+0%`, `+8%`, `+15%`. Collect the `WordBoundary` events.
- [x] **Step 2:** For each line, compare the edge word timings with MMS_FA alignment (`skills/make-video/scripts/align_caps.py`, needs `torch`/`torchaudio` in the engine's optional `align` extra). Record the mean absolute start offset per language.
- [x] **Step 3:** Render one kit-less still with Vietnamese text (`Vì sao nước biển MẶN?`, `Điều kỳ diệu`) through the fframes-short template (`short frame 0.5s`) to confirm the glyphs.
- [x] **Step 4:** Write `spike-voice.md`:
  - the recommended default voice and rate per language
  - whether edge word timings are good enough (< 80 ms mean offset) to skip MMS_FA (keep `video.caption_align = "edge" | "mms"` as a config key, default from the result)
  - links to the samples
- [x] **Step 5:** Add `video.caption_align` to `AppConfig` (Phase 1 Task 3 schema) with the chosen default and a test that it resolves. Commit: `docs: voice spike results; feat(config): caption_align`.

### Task 3: scene-kit crate (data-driven fframes kit)

**Files:**
- Create: `skills/scene-kit/**` (copy fframes-short first: `kit.rs`, `chrome.rs`, `media/` unchanged), `src/spec.rs`, `src/brand.rs` (runtime), `src/templates/*.rs`, `schemas/*.json`, `TEMPLATES.md`, `fixtures/{en,vi}/`
- Test: `skills/scene-kit/src/spec.rs` (`#[cfg(test)]`), plus fixture checks

**Interfaces:**
- Produces: binary `scene-kit`. Same subcommands as `short` (`render`, `frame`, `strip`, `inspect`, `timeline`, `audio analyze`) and flags (`--vo --caps --music --music-db --master-db --sfx`), plus:
  - `--scenes scenes.json` (default `scenes.json`)
  - `--brand brand.json` (default `brand.json`)
  - `--images DIR` (default `images`)
- `scenes.json` is an array. Its length must equal the number of chunks; voice-less scenes use `min`:

  ```json
  {"template": "big_number", "chap": ["01", "The cause"], "crit": false, "push": 0.045, "focus": [800, 760],
   "fx": [[0.4, "pop", 0.8]], "min": 4.0, "data": { ... per schemas/big_number.json ... }}
  ```

- `brand.json` mirrors `Brand` with owned strings: `name`, `logo: {"text": "?"} | {"text": "AI"}`, `watermark`, `acc`, `acc_l`, `acc2`, `crit`, `crit_l`, `crit_d`, `warn`, `bg`, `blobs[3]`, `particle`. At startup it is leaked to `&'static` via `Box::leak` and stored in a `OnceLock<Brand>`; `B` becomes `brand::b()`.
- Templates: `fn draw(t: f32, dur: f32, d: &serde_json::Value) -> Svgr<'static>`. Text may sync to speech with `kit::w(scene, chunk, word)`, where `scene` is passed via a thread-local set before draw.

| template | data fields (all text strings unless noted) |
|---|---|
| hook_title | pill, line1, keyword, sub_runs [[text, "acc"\|"crit"\|"fg"]], chips [[big, small]] ≤2 |
| big_number | value (number), decimals (int), unit, label, note |
| fact_card | kicker, title, body, icon ("bolt"\|"atom"\|"leaf"\|"globe"\|"brain"\|"clock"\|"heart"\|"none") |
| compare_2 | left {title, value, note}, right {title, value, note}, verdict |
| list_3 | title, items [string] 2..4 |
| image_caption | image (file name in images/), caption, credit |
| timeline | title, points [{year, text}] 3..5 |
| quote | text, author |
| myth_fact | myth, fact |
| end_card | cta, handle, next_hint |

- [x] **Step 1:** Write failing Rust tests in `spec.rs`:
  - `parses_fixture_scenes`
  - `rejects_unknown_template` (an error naming the template)
  - `brand_from_json_roundtrip`
- [x] **Step 2:** Run `cd skills/scene-kit && cargo test` (first build ~4 min) → FAIL. Implement `spec.rs` and `brand.rs`. Replace `scenes/mod.rs` dispatch with `templates::draw(&spec, t, dur)`. Run → PASS.
- [x] **Step 3:** Implement the 10 templates, porting the layouts from `starters/` and the kit helpers (`title`, `reveal`, `pop`, `glass`, `card`, `bar`, `badge`, `pill`, `count`). Every text line goes through `fit(text, max_w, size)`, which reduces the size until `kit::tw` ≤ `max_w`. `image_caption` loads the image as a data URI read from `--images`; if fframes media lookup works for images, prefer that. Write `schemas/<template>.json` and `TEMPLATES.md`, with one example and a one-line "when to use" per template.
- [x] **Step 4:** Build the fixtures:
  - `fixtures/en` and `fixtures/vi`: 10 scenes each (one per template), silent `vo.json` with `dur` 3 s each, an empty caps file
  - `cargo build --release`, then in each fixture dir run `scene-kit inspect` and `scene-kit strip -n 10 --columns 5 --width 300`
- [x] **Step 5:** Verify:
  - `inspect` shows no missing glyphs and no real outside-canvas text (check the PNG for the known false positives)
  - Read both `strip.png` files: no overlap or clipping
  - Save the strips to `docs/notes/phase2/kit-{en,vi}.png`
- [x] **Step 6:** Commit: `feat(scene-kit): data-driven fframes kit with 10 templates`.

### Task 4: Video project layout, captions builder

**Files:**
- Create: `engine/sma/video/project.py`, `engine/sma/video/captions.py`
- Test: `engine/tests/video/test_captions.py`, `engine/tests/video/test_project.py`

**Interfaces:**
- Produces:
  - `VideoProject(root: Path)` with properties for every path listed under File Structure, and `ensure()`
  - `Chunks = list[list[tuple[str, str]] | None]`: per scene, `[(vo, sub)]` as in make-video's `chunks.json`
  - `WordTime(word: str, start: float, end: float)`
  - `build_caps(chunks: Chunks, words: dict[int, list[WordTime]]) -> list[list[dict] | None]`: per scene, `[{sub, a, b, w}]` exactly like `align_caps.py`. `words[i]` holds the spoken words of scene i, in order, relative to that scene's wav. Mapping: walk the vo words of each chunk; `a` = start of the chunk's first word, `b` = end of its last; `w[j]` = the start of vo word `int(j * n_vo / n_sub)`.
- [x] **Step 1: Write failing tests:**
  - `test_build_caps_one_chunk`: 3 words → a=first.start, b=last.end, len(w)==len(sub.split())
  - `test_build_caps_sub_differs_from_vo` (sub has fewer words) → w is monotonic
  - `test_silent_scene_none`
  - `test_vietnamese_words_preserved` (`"Vì sao"` survives into `sub`)
- [x] **Step 2:** Run → FAIL. Implement. Run → PASS.
- [x] **Step 3:** Commit: `feat(video): project layout and caption builder`.

### Task 5: TTS providers

**Files:**
- Create: `engine/sma/providers/tts/{base.py,edge.py,gemini.py}`
- Test: `engine/tests/providers/test_tts.py`

**Interfaces:**
- Produces:
  - `TTSProvider.synthesize(lines: list[str|None], voice: str, rate: str, out_dir: Path) -> TTSResult`:
    - writes `vo-<i>.wav` (24 kHz mono) for each non-null line
    - returns `TTSResult(vo: list[{"i", "dur", "text", "wav"}], words: dict[int, list[WordTime]])`
  - The caller writes `vo.json` as the `vo` list, which is the exact make-video format.
  - `EdgeTTS`:
    - one request per line, with `WordBoundary` → `WordTime` (offsets in 100 ns units → s)
    - mp3 → wav via ffmpeg, trimming leading silence beyond 0.12 s and adding 0.25 s of tail
    - retry 3× with backoff 2/4/8 s, then `RetryLater(now+10min)`
  - `GeminiTTS`:
    - available only if `has_secret("gemini_api_key")`
    - uses `skills/make-video/scripts/tts_whole.py` + `split_contig.py` (subprocess, with the key in env) and returns `words` via MMS_FA
    - `get_tts(cfg) -> TTSProvider` falls back to Edge with a log line when the key is missing
- [x] **Step 1: Write failing tests** (EdgeTTS with a monkeypatched `edge_tts.Communicate` that yields fake audio chunks + boundaries; ffmpeg real):
  - `test_edge_writes_wavs_and_words`
  - `test_null_line_skipped`
  - `test_tts_transient_failure_retries_later`
  - `test_get_tts_falls_back_without_gemini_key`
- [x] **Step 2:** Run → FAIL. Implement. Run → PASS.
- [x] **Step 3:** Commit: `feat(providers): edge and gemini TTS`.

### Task 6: Research and writing steps (agent steps)

**Files:**
- Create: `engine/sma/research/sources.py`, `engine/sma/steps/research.py`, `engine/sma/steps/writing.py`, `engine/sma/prompts/{topic_pick,research_facts,script,storyboard}.md`, `engine/sma/schemas/{topic,facts,script,storyboard}.json`, `skills/script-writer/SKILL.md`, `engine/sma/agents/json_agent.py`
- Test: `engine/tests/steps/test_research.py`, `engine/tests/steps/test_writing.py`

**Interfaces:**
- Consumes: `ClaudeSession` (Phase 1 Task 9), `StepContext`, the Task 3 schemas, `TEMPLATES.md`
- Produces:
  - `json_agent.run_json(ctx, prompt_name: str, variables: dict, schema_name: str, model_key: str, tools: list[str] = []) -> dict`:
    - renders `prompts/<name>.md` with `str.format_map`
    - tells the agent to write the result to `ctx.workdir/"out.json"`
    - validates against the schema; on failure re-asks once with the error appended
    - registers `out.json` as an artifact
  - `sources.fetch(source: str, country: str, topic: str) -> list[TrendItem(source, title, url, score, country)]`:
    - `google_trends`: `https://trends.google.com/trending/rss?geo={country}`
    - `reddit`: `https://www.reddit.com/r/{sub}/top.json?t=day`, with subs by language (en: todayilearned, askscience, explainlikeimfive, science; vi: none → skip)
    - `news`: Google News RSS `https://news.google.com/rss/search?q={topic}&hl={lang}&gl={country}`
    - User-Agent `SocialAgentic/0.1`
  - Step types:
    - `trend_scan`: params `limit=30`; stores `trend_item` rows; output `{"items": [...]}`
    - `topic_pick`: output schema `topic.json` = `{topic, angle, why_now, keywords[], hook_idea}`. The prompt gets the channel topic/persona/playbook, the trend items and the last 60 days of `content.topic` for this channel (to avoid repeats).
    - `research_facts`: tools `WebSearch`, `WebFetch`; schema `facts.json` = `{facts: [{claim, source_url}] min 4}`
    - `script`: schema `script.json` = `{title, chunks: [[[vo, sub], ...] | null], cta}`
      - Rules from `skills/script-writer/SKILL.md`: hook in the first 2 s, one idea per scene, 8–14 scenes, the last scene is the CTA, `sub` ≤ 6 words per chunk.
      - Language = `content.language`.
      - Length guard: `n_words / words_per_second[lang]` must be within `[min_seconds, max_seconds]`; otherwise re-ask with the measured estimate.
    - `storyboard`: schema `storyboard.json` = `{scenes: [scene spec as in Task 3, plus optional "image_query"]}`. Its length must equal the script's chunks. Each `data` is validated against `skills/scene-kit/schemas/<template>.json`; unknown templates are rejected.
- [x] **Step 1: Write failing tests** (`ClaudeSession` replaced by a fake that writes a given `out.json`; HTTP via `respx`):
  - `test_trend_scan_parses_google_rss`
  - `test_reddit_skipped_for_vi`
  - `test_topic_pick_excludes_recent_topics_in_prompt`
  - `test_run_json_reasks_once_on_invalid`
  - `test_script_length_guard`: too short → second call made with the estimate in the prompt
  - `test_storyboard_rejects_unknown_template`
  - `test_storyboard_count_must_match_chunks`
- [x] **Step 2:** Run → FAIL. Implement the steps, prompts and schemas. Run → PASS.
- [x] **Step 3:** Commit: `feat(steps): trend scan, topic, facts, script, storyboard`.

### Task 7: Voice and captions steps

**Files:**
- Create: `engine/sma/steps/media.py` (voice, captions)
- Test: `engine/tests/steps/test_media.py`

**Interfaces:**
- Produces:
  - Step `voice`:
    - input from `script`; writes `chunks.json` (the `vo` texts joined per scene)
    - calls `get_tts(cfg).synthesize(lines = [" ".join(vo for vo,_ in scene) | None])` with `video.voice[lang]` and `video.tts_rate`
    - writes `vo/vo.json`
    - output `{"duration": total_s, "words_path": "vo/words.json"}`
    - if the total is outside `[min_seconds, max_seconds]` → `StepFailed("voice duration X s outside range")` plus the marker `{"rerun_from": "script"}` in the step output; the runner then performs one automatic `rerun_from("script")` per run (add the support to the runner: a step's output may carry `rerun_from`, honoured once, counted in `run.params_json.auto_reruns`)
  - Step `captions`: `build_caps(chunks, words)` → `caps.json`, or MMS_FA when `video.caption_align == "mms"`
- [x] **Step 1: Write failing tests:**
  - `test_voice_writes_vo_json_in_make_video_format`
  - `test_voice_duration_out_of_range_requests_rerun`
  - `test_runner_honours_rerun_from_once`
  - `test_captions_written_per_scene`
- [x] **Step 2:** Run → FAIL. Implement. Run → PASS.
- [x] **Step 3:** Commit: `feat(steps): voice and captions`.

### Task 8: Visuals and music

**Files:**
- Create: `engine/sma/providers/visuals/{pexels.py,gemini_image.py}`, `engine/sma/providers/music.py`; add `visuals` and `music` to `engine/sma/steps/media.py`
- Test: `engine/tests/steps/test_visuals.py`

**Interfaces:**
- Produces:
  - `pexels.search_photo(query, orientation="portrait") -> Path|None` (downloads `src.large2x` to `images/`; returns the photographer credit)
  - `gemini_image.generate(prompt, out) -> Path|None` (only with a key)
  - Step `visuals`, for each storyboard scene with `image_query`, in order of preference by `video.visual_sources`:
    - stock: `pexels`, if the key is present
    - ai_image: `gemini`, if the key is present
    - otherwise rewrite the scene to `fact_card` using its caption
    - writes the final `scenes.json`; output `{"images": n, "fallbacks": m}`
  - Step `music`: when `video.music` is on, picks a track from a curated list in `providers/music.py` (Inspired, Wallpaper, Carefree, Life of Riley, Daily Beetle), deterministically by `hash(topic)`. Downloads once to `assets_dir()/music/` and copies it to `music/bed.mp3`. Output `{"credit": "..."}`.
- [x] **Step 1: Write failing tests:**
  - `test_visuals_uses_pexels_when_key`
  - `test_visuals_fallback_to_fact_card` (no keys)
  - `test_music_deterministic_and_credit`
- [x] **Step 2:** Run → FAIL. Implement. Run → PASS.
- [x] **Step 3:** Commit: `feat(steps): visuals and music`.

### Task 9: Render step with slots and loudness

**Files:**
- Create: `engine/sma/video/render.py`, `engine/sma/steps/render.py`
- Test: `engine/tests/video/test_render.py` (marker `slow`; `make test` runs slow tests only with `SMA_SLOW=1`)

**Interfaces:**
- Produces:
  - `kit_binary(slot: int) -> Path`:
    - the slot target dir is `~/.cache/socialagentic/kit-target-{slot}`
    - slot 0 is built with `cargo build --release` in `skills/scene-kit`
    - other slots are created by `cp -c -R` (APFS clone) from slot 0
    - rebuilds when the `skills/scene-kit` source mtime > the binary mtime
  - `render(project: VideoProject, slot: int, brand: dict) -> RenderResult(mp4: Path, lufs: float, duration: float)`:
    1. writes `brand.json` from `channel.brand` (defaults to the "Why?" palette: VI_SAO colours with `name: "WHY?"`, `logo: {"text": "?"}`)
    2. `scene-kit audio analyze --music …` → parse the integrated LUFS
    3. `master_db = -16 - lufs`
    4. `scene-kit render -o out/video.mp4 --music music/bed.mp3 --master-db {master_db}`
    5. reports progress by parsing the frame counter in stdout
  - Step `render`: slot = acquired from the runner's `renders` semaphore (the index of the semaphore holder); output `{"mp4", "lufs", "duration"}`; registers the mp4 artifact
- [x] **Step 1: Write failing tests** (slow):
  - `test_render_fixture_en`: copy `skills/scene-kit/fixtures/en` with real edge voice from Task 5 → the mp4 exists, 1080×1920, `abs(audio_dur - video_dur) <= 0.05`
  - `test_render_slots_isolated`: two renders on slots 0 and 1 concurrently both succeed
  - `test_loudness_within_target`: ffmpeg `ebur128` integrated within −16 ±1
- [x] **Step 2:** Run `SMA_SLOW=1 uv run pytest tests/video/test_render.py` → FAIL. Implement. Run → PASS.
- [x] **Step 3:** Commit: `feat(render): scene-kit render with slots and loudness`.

### Task 10: QC and post caption

**Files:**
- Create: `engine/sma/video/qc.py`, `engine/sma/steps/qc.py`, `engine/sma/steps/publish_prep.py`, `engine/sma/prompts/{qc_review,caption_post}.md`, `engine/sma/schemas/{qc,caption}.json`
- Test: `engine/tests/steps/test_qc.py`

**Interfaces:**
- Produces:
  - `qc.technical(mp4) -> list[str]` (empty = pass). It checks:
    - resolution
    - fps
    - duration range
    - |audio−video| ≤ 0.05
    - loudness −16 ±1
    - true peak ≤ −1
    - `blackdetect` (no black > 0.5 s)
    - `silencedetect` (no silence > 1.5 s)
  - Step `qc`:
    1. technical checks
    2. `scene-kit strip -n 12 --columns 4 --width 300` → `out/strip.png`
    3. `run_json("qc_review", schema "qc")` with the strip path, script and facts. The agent Reads the image. Schema: `{score 0..10, issues: [{scene, problem}], fix_from: "storyboard"|"script"|null}`
    4. score < `qc_min_score` or a technical failure → output `rerun_from = fix_from or "storyboard"`. The runner limit is `video.qc_max_loops` (generalise the Task 7 counter to `max(1, qc_max_loops)` for qc).
  - Step `caption_post`:
    - schema `caption.json` = `{caption ≤ 150 chars, hashtags 3..5, cover_text}` in the channel language
    - appends the music credit
    - creates a `content` row: `status = "ready"`, paths, topic, run_id, `ai_label = 1`
- [x] **Step 1: Write failing tests:**
  - `test_technical_flags_wrong_resolution` (tiny generated ffmpeg clip)
  - `test_qc_low_score_requests_rerun`
  - `test_qc_loop_limit_respected`
  - `test_caption_post_creates_content_row_with_ai_label`
- [x] **Step 2:** Run → FAIL. Implement. Run → PASS.
- [x] **Step 3:** Commit: `feat(steps): qc and post caption`.

### Task 11: Bespoke hook scene (render_mode auto/bespoke)

**Files:**
- Create: `engine/sma/steps/bespoke.py`, `engine/sma/prompts/bespoke_hook.md`
- Modify: `skills/scene-kit/src/templates/mod.rs` (a `custom` template dispatching to `templates/custom.rs`, which defaults to `hook_title` behaviour)

**Interfaces:**
- Produces: step `scenes_bespoke`, which runs only when `render_mode` is `auto` (scene 0 only) or `bespoke` (every scene the agent chooses, max 3):
  1. copies `skills/scene-kit` to `runs/<id>/kit/` (excluding `target/`)
  2. the agent writes `src/templates/custom.rs` following `TEMPLATES.md` and the kit helpers (tools: Read, Write, Edit, `Bash(cargo build:*)`, `Bash(scene-kit frame:*)`)
  3. builds with the render slot's `CARGO_TARGET_DIR`
  4. renders `frame` stills at 0.5 s and 2 s for the agent to check
  5. sets those scenes to `"template": "custom"`
  6. the output `{"kit_dir"}` makes `render` use this kit dir's binary

  On a build failure after 3 agent attempts: log it, keep the kit template, and succeed with `{"fallback": true}`.
- [x] **Step 1: Write failing tests** (fake agent writes a trivially valid `custom.rs`; slow marker for the cargo build):
  - `test_bespoke_skipped_in_kit_mode`
  - `test_bespoke_fallback_on_build_failure`
  - `test_render_uses_run_kit_dir`
- [x] **Step 2:** Run → FAIL. Implement. Run → PASS.
- [x] **Step 3:** Commit: `feat(steps): bespoke hook scene`.

### Task 12: make_video workflow and Studio content preview

**Files:**
- Create: `workflows/make_video.yaml`
- Modify: `apps/studio/Sources/Studio/RunDetailView.swift` (inline `VideoPlayer` for mp4 artifacts, image grid for `images/`, script viewer rendering `script.json` as scene → lines)

`make_video.yaml` steps and needs:
- `trend_scan` → `topic_pick` → `research_facts` → `script` → `storyboard` → [`voice` → `captions`], [`visuals`], [`music`] → `scenes_bespoke` (needs storyboard, captions) → `render` (needs all above; slot renders) → `qc` → `caption_post` (gate: `autonomy.publish_mode == "review"`)

The runner evaluates the gate from config when `gate: "config:autonomy.publish_mode=review"`. Extend `StepDef.gate` to `bool | str` with a test `test_config_gate_resolves`.

- [x] **Step 1:** Write the failing test `test_config_gate_resolves` (Phase 1 runner tests) → FAIL. Implement. → PASS.
- [x] **Step 2:** Write the YAML; `sma serve` seeds it.
- [x] **Step 3:** Add the Studio previews; verify with a finished run.
- [x] **Step 4:** Commit: `feat: make_video workflow and content preview`.

### Task 13: Phase 2 acceptance

- [x] **Step 1:** (runs started through the API, not by clicking) In Studio, create the channel "Why?" (en; brand defaults) and run `make_video` 3 times. For each run record the total time, cost and QC score in the roadmap log.
- [ ] **Step 2:** (contact sheets and loudness checked, sheets saved; **nobody has listened yet**) Watch each video. Check karaoke sync, no clipping and audible music under the voice. Save `out/strip.png` copies to `docs/notes/phase2/`.
- [x] **Step 3:** (a second channel with `vi` was used) Switch the channel to `content.language = vi` at the channel layer and run once. Confirm the Vietnamese voice, script, trends and captions. Switch back.
- [ ] **Step 4:** (no key part done; needs a key) With no Pexels key → a video with no images; set the key → images appear.
- [ ] **Step 5:** Tick every Phase 2 checkbox in [roadmap.md](roadmap.md) with evidence. Run superpowers:requesting-code-review on the phase and fix the findings. Set the status to "xong". Commit and push: `docs: phase 2 accepted`.
- [x] **Step 6:** Write the Phase 3 detailed plan (superpowers:writing-plans) using the roadmap's Phase 3 criteria and what Phases 1–2 taught.
