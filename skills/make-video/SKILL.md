---
name: make-video
description: Make a narrated tutorial / setup-guide VIDEO of a software flow (desktop app, CLI, settings, install steps) as a re-enactment — the UI is rebuilt in HTML and rendered frame by frame, with camera zoom on the active spot, cursor + clicks, red callouts, numbered captions, a Gemini voice-over (one consistent voice via Gemini 3.8 Flash TTS) and a ducked royalty-free music bed. MP4 (+ silent GIF for a README), 16:9 or vertical 9:16 shorts with word-synced karaoke captions. No screen takeover. Two render engines: HTML + Edge (UI re-enactments, DOM snapshots) and fframes (Rust SVG on the GPU, ~2.6x faster, for motion-graphics shorts and explainers). Use when asked for a "video guide", "video hướng dẫn", "walkthrough video", "make a video of the setup", "guide video có tiếng / có nhạc", a motion-graphics short about a product/AI model "không dùng Premiere", or to turn a written guide (.md) into a video. NOT for live-action / AI-generated footage (flowkit-real-video, higgsfield) or for editing footage in Premiere (build-video-in-premiere memory).
---

# make-video

> In this repo the skill lives in `skills/make-video/`. The automated pipeline uses its sibling `skills/scene-kit/`
> (data-driven kit, sound effects); set `CARGO_TARGET_DIR` yourself when building a template by hand.

A tutorial video built like a web page: `guide.html` rebuilds the screens, `render(t)` places everything where it is
at second `t`, and `scripts/render.mjs` screenshots every frame (Edge headless, 30 fps, 1920×1200) into ffmpeg.
Crisp text, deterministic, re-renderable after any edit in ~1 s of render per 1 s of video.

Proven on refigma-mcp (2026-10-24): a macOS Claude Desktop setup (56 s, GIF in the README) and a Windows one with
voice + music (1:45). The user liked both ("khá hay", "ổn đấy"). Their sources are in `examples/`.

## Engine: pick one per video

| | **HTML + Edge** (`template/guide.html`, `render.mjs`) | **fframes** (`template/fframes/`, Rust) |
| --- | --- | --- |
| Use for | Rebuilt app UIs (windows, menus, settings, Claude Desktop, Windows/macOS chrome), snapshots of a running web app, anything that needs CSS layout | Motion graphics: **AI Daily and "Vì sao" shorts (the default since 13/12/2026, kit `template/fframes-short/`)**, explainers, charts, title cards, promos |
| Render | 20 s 1080p: 11.3 s (`--workers 4`) | 20 s 1080p: **4.3 s**; 12.5 s 9:16 with voice + music: 2.8 s |
| Edit loop | Edit HTML, stills in ~1 s | Edit Rust, rebuild ~5–15 s, then `frame`/`strip` |
| Captions / audio | `caps.js` + engine karaoke, ffmpeg mix + 2-pass loudnorm | `caps.json` → fframes `Captions` (Karaoke), fframes mix + ducking; loudness by `--master-db` |

Both engines share steps 1–4 and 7 of the workflow (storyboard, chunks.json, `tts_whole.py` → `split_contig.py` →
`align_caps.py`, music). Default: fframes for motion graphics, HTML for anything that imitates a real app UI.
Measured comparison: memory `fframes-vs-video-guide-benchmark`.

### fframes 9:16 short kit (AI Daily, Vì sao): `template/fframes-short/` (proven 13/12/2026, GLM-5.4 port)

The whole series frame of the HTML vertical kit (base.css + fx.js + engine.js), rewritten in Rust: aurora + particles + grid,
header (logo, name, chapter chip), progress bar, karaoke (dim upcoming words, active word in the chapter colour, lift),
wipe band at every cut, scene enter/exit (fade + scale + blur), camera push clamped like engine.js, `#safe` .84 scale,
voice per scene, ducked music, SFX policy (whoosh only on chapter change, pops ≥ 20 s apart at −20 dB). Stage =
**900 × 1600 units** (the HTML stage; root viewBox scales to 1080 × 1920), so HTML CSS values carry over 1:1.

- New project: `scripts/newff.sh <dir> <ai-daily|vi-sao> <scene-count>` → crate with placeholders `s00..sNN`, the channel
  brand (`src/brand.rs`: `AI_DAILY` with per-video accents, `VI_SAO` fixed palette, logo, watermark), starter scenes
  (AI Daily: intro `s00` + end card as the last scene; Vì sao: intro `s00`), `sfx/`, `out/vo`, `out/music`.
- Data: `align_caps.py chunks.json out/vo/vo.json out/caps.json`; `scripts/ff_timeline.py <dir>` → `timeline.txt` for agents.
- A scene = `src/scenes/sNN.rs` with `def() -> Def` (chap, crit, fx, push, min) and `draw(t, dur) -> Svgr<'static>`, pure
  in `t`, synced with `kit::w(scene, chunk, word)`. Helpers in `src/kit.rs` mirror fx.js: `pop`, `reveal`, `count`, `num`
  (1.048.576 / 39,7), `glass`, `glow`, `bar`, `badge`, `pill`, `tick`, `tw` (text width), shared gradients `url(#g-acc)` ….
- Parallel agents: brief template `template/fframes-short/AGENT_BRIEF.template.md`. Each agent builds its OWN copy
  (`rsync … <dir>-a/`) with its own target dir `CARGO_TARGET_DIR=~/.cache/make-video/fframes-target-a` (a…d). Make a slot
  with `cp -cR ~/.cache/make-video/fframes-target ~/.cache/make-video/fframes-target-a`: an APFS clone, 2 s, no rebuild of
  deps (measured: first build of a copied project 4 s, an edit 15–30 s). Agents copy their `sNN.rs` back when done.
- Checks: `$V timeline --music out/music/bed.mp3`, `$V inspect`, `$V strip 10.8s,13.9s,… -n 8 --columns 4 --width 300`,
  `$V audio analyze --music …` → render with `--master-db <-16 − integrated>` (GLM-5.4: −21.8 → 5.8 → −16.0 LUFS,
  true peak −1.2). `$V render -o x.mp4 --music out/music/bed.mp3 --master-db N`. `V=~/.cache/make-video/fframes-target/release/short`.
- Measured (GLM-5.4, 162.5 s, 4875 frames, M2): **render 54 s** (HTML `--workers 4`: 154 s); 4 agents ported 16 scenes
  from HTML in ~6 min each; the result matched the HTML stills at 32 checkpoints.

Kit gotchas (all hit on the GLM-5.4 port):
- `frame.text_width` wants the string to live as long as the context (`&'a str`): useless for strings built per frame.
  The kit measures with `ttf-parser` on the embedded TTFs (`kit::tw`), so helpers need no `frame`/`ctx`.
- Scene draw functions return `Svgr<'static>` (a `for<'a> fn(..) -> Svgr<'a>` pointer does not compile: E0581).
- `pathLength` is ignored by the renderer: dash animations need real lengths (ellipse 170×86 ≈ 826).
- Glyphs: Inter has ✓ → ≈ × but **not ✕**; JetBrains Mono has neither ✓ nor ✕; no italic, no CJK font (draw as paths).
- Scene lengths must be whole frames: round on the RUNNING sum (kit does), or every voice drifts up to a frame per scene
  and the video came out 1 s short.
- A blur filter with objectBoundingBox units on an empty group (first frame, opacity 0) is skipped with a warning: the
  kit uses `filterUnits="userSpaceOnUse"`.
- Caption word times must be ≥ 0 (`captions skipped: cues[0].words[0].start`): clamp after shifting.
- `inspect` reports some in-canvas text as "outside the canvas" (info): check the PNG.
- engine.js clamps the camera focus to keep the stage edges out of view; without the clamp the intro slid down 80 px.

### fframes engine workflow (tested 2026-12-13: 3 scenes, Vietnamese voice, karaoke, music, one silent scene)

1. `cp -R ~/.claude/skills/make-video/template/fframes <project>/ff && cd <project>/ff`. The template's
   `.cargo/config.toml` points every project at one shared target dir (`~/.cache/make-video/fframes-target`), so
   only the first build ever takes ~4 min; later projects build in ~15 s. Do not build two projects at once (same
   binary name `video`). Binary: `~/.cache/make-video/fframes-target/release/video` (there is no `./target`).
2. Voice exactly as for HTML, but write the captions as JSON:
   `align_caps.py chunks.json out/vo/vo.json out/caps.json` (a `.json` name switches the output format).
   Keep the music in its own folder (`out/music/bed.mp3`): the whole folder of the music and of `vo.json` is decoded.
3. Write scenes in `src/scenes.rs`: set `COUNT` (= entries of chunks.json) and `MIN_LEN` (length of scenes with no
   voice), one function per scene in `draw`. Scene time is local; `frame.animate(fframes::timeline!(..))` in an
   attribute for fixed motion, plain math on `frame.seconds()` for per-item stagger. `background()` is global.
   Scene lengths come from `vo.json` (`VO_LEAD = VO_PAD = 0` model); karaoke style and position: `captions()` and
   `CAPTION_RECT` in `src/lib.rs`. Format: `WIDTH`/`HEIGHT` in lib.rs + the viewBox in `Show::render_frame`
   (default 1080x1920). Fonts in `media/`: Inter 400/600/800 (Vietnamese verified) and JetBrains Mono 400; a
   weight that is not there falls back silently, so add the TTF.
4. Check (run in the project dir, pass the same `--music`/`--vo` every time):
   `cargo build --release && V=~/.cache/make-video/fframes-target/release/video`
   `$V timeline --music out/music/bed.mp3` (scene ranges, every track) · `$V inspect` (missing glyphs, text off the
   canvas, bad SVG) · `$V strip -n 12` → `strip.png`, Read it · `$V frame 6.5s` → `frames/6.5s.png`.
   `$V preview 8s` opens a real-time window with sound for the user (it takes the screen: offer it, do not just run it).
5. Loudness: fframes does not normalise. `$V audio analyze --music …` → integrated LUFS, then render with
   `--master-db <-16 minus that>` (the `say` test voice: -21.5 LUFS → `--master-db 5.5` → -16.0, peak -1.6 dBFS).
   `--music-db` (default -16) sets the bed under the voice; ducking adds -12 dB while the voice speaks.
6. `$V render -o x.mp4 --music out/music/bed.mp3 --master-db N`, then the same file checks as step 9 of the workflow.

fframes gotchas:
- The `vo.json` next to the wavs logs "skipped media file … animations require the lottie feature": harmless.
- `inspect` warns "Rect has an invalid width/height" for a size animated from 0: start the timeline at 1.0.
- `StaticMedia::prepare()` needs `use fframes::StaticMediaProvider` (trait method).
- Negative CLI numbers need `allow_hyphen_values` (already on `--music-db`/`--master-db`).
- A full `git clone` of the fframes repo is >160 MB of example footage and crawls; read single files from
  raw.githubusercontent.com. The fframes agent skill (API, captions, audio, 3D): `skills/fframes-video/` in that repo.

## Files

| Path | What |
| --- | --- |
| `template/fframes-short/` | **9:16 short kit for AI Daily / Vì sao** (series frame, brand presets, `kit.rs` helpers, starters, agent brief template). `scripts/newff.sh` creates a project, `scripts/ff_timeline.py` writes timeline.txt |
| `template/fframes/` | fframes engine: Rust crate (`src/scenes.rs` = your scenes, `src/lib.rs` = vo/caps/music wiring + karaoke, `src/main.rs` = CLI flags `--vo --caps --music --music-db --master-db`) |
| `template/guide.html` + `template/engine.js` | HTML engine, start here: copy both into the project (e.g. `.github/video/`). Small runnable example. |
| `scripts/render.mjs` | `--stills t,t,…` to check scenes · `--out x.mp4 [--vo vo.json] [--music m.mp3] [--gif x.gif]` · **`--workers 4`** (parallel browsers) · `--draft` (15 fps, 0.6 scale preview) |
| `scripts/tts_whole.py` | **Default voice.** Whole script in ONE Gemini 3.8 Flash TTS request (one part, one style) → one WAV |
| `scripts/split_contig.py` | Process that WAV once (pause tighten, light compressor, atempo) and cut it at gap midpoints → `vo-<i>.wav` + `vo.json` that rejoin bit-exactly (use with `VO_LEAD = VO_PAD = 0`) |
| `scripts/align_caps.py` | Forced alignment (MMS_FA) of `chunks.json` → `caps.js` (word times for karaoke captions and for `at(scene, chunk, word)` sync) |
| `scripts/voicestats.py` · `scripts/speakersim.py` | Measure voice consistency per line: median F0 / centroid / level / pace, and Resemblyzer speaker similarity |
| `scripts/narrate.py` · `takes.py` · `pick_takes.py` | Gemini **Live** voice (one session per line; takes + pick-by-pitch). Fallback only, see "Voice" |
| `template/vertical/base.css` + `fx.js` | 9:16 short kit (stage 900×1600): aurora bg, particles, grain, header + chapter chip, progress, karaoke, wipe transitions, glass cards, spring `pop`, word-by-word `reveal`, `gauge()`, SFX list. Example: `~/coding/video/mercury3-guide/v3/guide.html` |
| `scripts/music.py` | Incompetech search / download / loudness envelope (CC BY 4.0, needs credit). No-credit music + SFX: Mixkit, see "Music" |
| `scripts/contact.py` | Contact sheet of stills or of frames from the finished MP4 |
| `scripts/winshot.sh` | Screenshot a real app window as a design reference, without focusing it |
| `examples/claude-desktop-macos.html` | macOS menu bar + menu, Dock, Finder, TextEdit-like editor, Claude Desktop (chat, Settings modal as of 2026-10 incl. Developer → Local MCP servers with a Running badge, connectors, tool calls), Keychain prompt; also shows how to insert a step into an absolute timeline (`renderBase` + shift) |
| `~/coding/video/qc-portal-install-windows/guide.html` | Windows: Edge with downloads flyout, SmartScreen (More info → Run anyway), Inno Setup install-mode dialog + wizard (Ready / Installing / Finish), conhost PowerShell console, desktop shortcut, Edge `--app` window; uses engine.js |
| `examples/claude-desktop-windows.html` | Windows 11 taskbar + tray flyout + context menu, Windows Terminal (tabs, winget), Explorer, Notepad, Edge sign-in window, Claude Desktop on Windows |

The examples predate `engine.js` (same ideas, inlined); lift their markup + CSS for those UIs.

## Workflow

1. **Ask once, briefly** (AskUserQuestion): real screen recording vs re-enactment (real recording takes over the
   screen and may restart apps — the user has picked re-enactment), language of voice + captions, output
   (MP4 / GIF for README). Default: re-enactment, English (match the docs), MP4 + GIF, voice Kore, music on.
2. **Storyboard from the source of truth** (the guide .md / README / code): one scene per step, in the order the
   user really does it (install → then check, not the reverse). For each scene write: caption number, imperative
   caption, a short sub-line (why / gotcha), the narration line, and what moves on screen.
   Verify facts against the code or a real run before filming them (commands, paths, error texts, tool names).
3. **Reference the real UI**: `scripts/winshot.sh "<App>" ref.png` (no activation), then Read the PNG. Reuse the
   example UIs. Use realistic but fake data (`you@example.com`, "Hao" only if it's the user's own name); real
   numbers from a real run are good (e.g. measured match %, real tree output).
4. **Narration first** (see "Voice" below): write `chunks.json` (per scene `[[vo, sub], …]`, null = silent scene),
   derive `lines.json`, then `tts_whole.py lines.json out/take.wav` → `split_contig.py lines.json out/take.wav out/vo/vo --tempo 1.12`
   → `align_caps.py chunks.json out/vo/vo.json caps.js`. Scene length = its voice segment (`VO_LEAD = VO_PAD = 0`).
   Editing a line means regenerating the whole take (1 TTS request).
5. **Build `guide.html`** from the template: the set (windows, menus, cards; give everything per-scene the class
   `el`), then `SCENES` with `cur` / `cam` / `clicks` / `caption` / `draw`. Time inside a scene is local (`lt`).
6. **Check stills before rendering**: `render.mjs guide.html --vo out/vo.json --stills 2,9,19,…` (a few per scene,
   mid-action), `contact.py sheet.png out/guide-*.png`, Read the sheet. Fix overlaps, clipping, camera framing.
7. **Music**: `music.py search --feel Bright,Calming --min 120` → `music.py get "Inspired" out/`. Keep the mp3 out
   of git (out/ is ignored); put the printed credit on the end card and next to the video link. If the user does
   not want a credit, use Mixkit (see "Music").
8. **Render**: check timing first with `--draft --workers 4` (~45 s for 2.5 min), then the real one with `--workers 4`:
   `render.mjs guide.html --workers 4 --out ../assets/x.mp4 --vo out/vo.json --music out/music-inspired.mp3 [--gif ../assets/x.gif]`.
9. **Verify the file, not the intent**:
   - `ffprobe` audio duration = video duration (±0.05 s).
   - Integrated loudness ≈ −16 LUFS (`ffmpeg -af ebur128`).
   - Voice ~8–12 dB above music-only gaps (`volumedetect` on a speech span vs a gap).
   - Speech starts at the scene starts (`silencedetect`, voice-only render or before music).
   - `contact.py sheet.png --video x.mp4 <transition times>` and Read it.
10. **Deliver**: `open x.mp4` for the user to watch; embed the GIF in the README (an MP4 committed to a repo does not
    play inline on GitHub — link it); commit/push only when the user says so.

## Rules that came from mistakes

- `render(t)` must be a pure function of `t`: no CSS transitions/animations, no timers, no Math.random.
  Typing = `ctx.typed(str, start, dur)`; spinners = `rotate(${t*400}deg)`.
- Opaque menus: a translucent menu shows the text behind it in a still. Use solid backgrounds for popovers.
- Callout labels collide with neighbours: use `mark(n, r, label, a, b, 'right' | 'below')`; separate two marks
  vertically. Re-check stills after adding a mark.
- Marks are slots: calling `mark(n, …)` twice in one frame (e.g. an early label and a later one on slot 0) leaves only the
  last call, which hides the first. Give every label in a scene its own index; raise `makeVideo(SCENES, { marks: 5 })`.
- Inside `draw()` measure with `ctx.rectOf(el)` (or pass a selector to `mark`): `V.R()` / `V.P()` return screen
  coordinates and are only right with the camera at rest, i.e. in setup (cursor targets are resolved there).
- Camera clamps to the stage; when a window's edge is cut, nudge the focus x/y rather than the scale.
- Narration for TTS: "re-figma M C P" not "refigma-mcp", numbers as words, "slash c", "dot json". The Live
  transcript compare is letters-only, so "M C P" vs "MCP" still matches.
- The Live transcript is sometimes empty or truncated while the audio is complete: check the WAV ends in silence
  (`silencedetect`) or transcribe it with gemini-2.5-flash before re-recording.
- Mixing: the sidechain output ends with its key, so pad the voice to full length (`apad=whole_dur`) — without it
  the end card had no music (audio 100.5 s vs video 105 s). render.mjs does this.
- Loudness: one-pass (dynamic) `loudnorm` starts with a high gain, so a music-only title card came out ~3 dB LOUDER
  than the voice (QC Portal video, 2026-10-24). render.mjs now does two-pass linear loudnorm. Music at the default
  0.16 left voice only ~4.5 dB above the gaps; `--music-vol 0.07` gave ~12 dB. Measure a mid-video gap (not the
  fading end card) against a speech span.
- Don't call `render.mjs` with the old positional style; it needs the page path first. A wrong arg once re-rendered
  the wrong video.
- zsh: `for r in "a b"; do set -- $r` does not split — use python for measurement loops.
- Match the real UI of today, not memory: the user corrected Claude Desktop's Settings (it is a modal with Search,
  Settings / This computer / Customize groups, "Edit config" on top, and a server list with a Running badge). Take a
  fresh `winshot.sh` or ask for a screenshot before rebuilding an app's screens.
- Leave nothing running: render.mjs closes its browser; delete temp dirs on remote machines you tested on.
- Camera drift between scenes (vibe-coding lessons, 2026-11-22): a scene with no `cam` (or whose last keyframe is early)
  used to ease all the way toward the NEXT scene's first camera keyframe, so a scene before a zoomed scene slowly zoomed
  in and cut its content off (left card off-screen in 7.2). engine.js now holds each scene's last camera keyframe until the
  scene ends (`ck.push([t0 + s.len - .001, …])`). Copies of an older engine.js in projects need the same patch.
- Invisible text in the MP4 but fine in `--stills` (vibe-coding intro, 2026-11-22): Google Fonts loads each weight and the
  Vietnamese unicode-range subset lazily, and `document.fonts.ready` only waits for fonts already in use. The terminal's
  JetBrains Mono 400 (drawn only in a later scene) was blank in every worker frame. Preload every weight with sample text:
  `Promise.all(FONTS.map(f => document.fonts.load(f, 'ạếờưđ✓…'))).then(() => document.fonts.ready)` before `makeVideo`.
- render.mjs sometimes writes the MP4 ("total N s" printed) and then never exits (seen twice, 2026-11-22, 16:9 `--workers 4`).
  Check the log/mtime and `pkill -f make-video/scripts/render.mjs`; the file is complete.
- Voice from VieNeu-TTS (Windows, giọng Hải Đăng) works with the same pipeline: gen the whole script in ONE `infer` call,
  then `split_contig.py --tempo 1.05` + `align_caps.py` (MMS_FA aligns VieNeu fine). Example: `~/coding/video/vibe-coding-course/intro/`.
- Black band at the bottom of every rendered frame (100 px of 1200, both refigma videos, 2026-10-27; `--stills` were
  fine): opening a CDP session for the fast capture dropped Playwright's viewport emulation, so the page laid out at
  the headless window's 1592x916. render.mjs now re-sends `Emulation.setDeviceMetricsOverride` on that session (clip
  scale 1, the DPR is in the metrics). `--window-size` did NOT help. Check a frame of the MP4 itself, not only stills.

## Voice: one consistent voice (measured 2026-10-25, Mercury 3 short)

The user hears a voice change between scenes long before any metric flags it. What was measured:

| Method | Result |
| --- | --- |
| Gemini **Live**, one session per line (`narrate.py`) | Each session re-casts the voice: 5.4-semitone spread in median F0 between lines. The user's verdict: "mỗi cảnh một giọng" |
| Live, whole script in one turn | Pitch drifts UP the longer it reads: +3.5 st over 93 s, 141 → 260 Hz over 168 s (shouting at the end) |
| Live, one session with several turns | The model replies "This is a placeholder for the generated audio…". Dead end |
| Live, 3 takes per line + pick by F0/centroid (`takes.py` + `pick_takes.py`) | F0 spread 1.5 st, but the timbre still differs. Rejected |
| **Gemini 3.8 Flash TTS, whole script in ONE request, ONE text part, ONE style** (`tts_whole.py`) | No drift; adjacent-line speaker similarity 0.932 (Resemblyzer), higher than two halves of the same line (0.90). The user rated it 80–85 % → good once the edit was fixed (next row) |
| …plus **contiguous edit** (`split_contig.py`, `VO_LEAD = VO_PAD = 0`) | The remaining "khác giọng" came from the EDIT: trimming every clip and re-spacing it reset breath and level at each cut, the music swelled in the gaps, and the whoosh. Now the clips rejoin bit-exactly into the one take. Approved |

Rules:
- Default: `tts_whole.py --parts one` (the default), voice **Orus** (warm male, Vietnamese), style
  `"warm, calm male Vietnamese tech YouTuber talking to a friend; natural, steady energy, brisk pace"`, then `--tempo 1.12`.
  Do NOT send one part per line: style is turn-level and re-applies per part (worst pair 0.835 instead of 0.897).
- Model choice: generate a couple of takes and keep the one with the best `speakersim.py` adjacent min.
- Cost / quota: `gemini-3.8-flash-tts` is on the **free tier** for this key (the pricing page lists input and output
  as free of charge), but only ~10 requests/day/model plus a per-minute cap. One video = 1 request, ~30 s for ~170 s
  of audio. When the quota is gone, use `gemini-3.8-flash-lite-tts` / `gemini-3.1-flash-tts-preview` (separate quotas).
  Paid would be ~$0.0135/min. Free-tier data is used by Google to improve products.
- API: `client.interactions.create(model='gemini-3.8-flash-tts', input=[{type:'user_input', content:[{type:'text', text,
  annotations:[{type:'speech_metadata', style}]}]}], response_format={'type':'audio'}, generation_config={'speech_config':[{'voice':'Orus'}]})`.
  Needs google-genai ≥ 2.25 (the gemini-live-bot venv has it). It returns base64 WAV (RIFF). The text is read
  verbatim, so instructions go in `style`, never in the text.
- Write `vo` for the ear: Vietnamese numbers as words, "Mercury ba", "GPT sáu Luna", "Open Router". Write `sub` in
  correct spelling for the karaoke line.
- Check it read the script: transcribe with gemini-2.5-flash and diff. Expect ASR noise (digits, "Haiku" → "hai q").
- Measure, don't trust: `voicestats.py out/vo/vo.json lines.json` and
  `~/coding/video/mercury3-guide/tools/.venv/bin/python speakersim.py out/vo/vo.json`. That venv holds Resemblyzer;
  it needs `setuptools<81` for pkg_resources.
- Live is still fine for a single short line (title, demo). Its voices sound slightly more "conversational".
  For more than one scene, use TTS.

## Music and SFX without credit

- Mixkit License = free, no attribution. Music: `curl -A "Mozilla/5.0" https://mixkit.co/free-stock-music/tag/technology/`
  → mp3 `https://assets.mixkit.co/music/<id>/<id>.mp3`. 744 "Digital Clouds" (113 s, steady from 0 s) has been used.
  For a longer video, join two copies with `acrossfade=d=4`. It is ~6 dB louder than Incompetech beds: `--music-vol 0.1`.
- SFX: `https://mixkit.co/free-sound-effects/whoosh/` (click, …) → `assets.mixkit.co/active_storage/sfx/<id>/<id>-preview.mp3`.
  Trim them, and boost the quiet ones. In the page: `window.SFX = [{t, file, vol}]`, which render.mjs mixes after
  the ducking. The vertical kit adds a whoosh at every cut (`WHOOSH_VOL` .12) plus per-scene `fx` and clicks.
- FreePD has shut down, and Pixabay is blocked by Cloudflare.
- **Keep SFX sparse.** The user said the highlight "pop" was "to và tần suất nhiều quá". In the Mercury v4 build,
  subagents had put ~45 pops + 16 clicks into 144 s, on top of a whoosh at every one of the 18 cuts. `fx.js` now
  enforces this, whatever the scenes ask for:
  - Accents ('pop', and 'click' in scenes without a visible cursor) play at 40 % volume (`POP_GAIN`), at least
    20 s apart (`POP_GAP`). That gives about 7 per 2.5 min.
  - Whoosh plays only on a chapter change, at vol .08.
  - The pop file is already +18 dB, so never raise its volume.

## Vertical short (9:16) and analysis videos

- Set `window.STAGE_W = 900; STAGE_H = 1600` before engine.js, and render with `--size 900x1600` (×1.2 = 1080×1920).
  Keep content between y 200 and 1150. The karaoke sits at bottom 236 px, clear of the Shorts UI. Strong camera
  zoom pushes content under the fixed header: use a gentle push (1 → 1.045).
- **Side safe zone (user saw it cropped on iPhone, 2026-10-25).** The YouTube Shorts app fills a 19.5:9 phone, so it
  crops ~9 % off each side of a 9:16 video (≈ 97 px of 1080). Keep everything ≥ ~90 stage px from the left and right edges:
  wrap the scenes in `<div id="safe">` inside `#cam` (`scale(.84)`, in the template base.css and parallel/assemble.py),
  set header/progress at left/right 96 px and karaoke at 92 px. Check stills with a red line drawn at 9 % on both sides.
- **Verify the output size, every time:** `ffprobe` must say 1080×1920. Before the CDP capture got an explicit `clip`, the
  `--workers` render silently produced 892×1516 (wrong aspect ratio). That made phones crop it even more, and the
  Mercury 3 short was uploaded like that.
- Sync visuals to the voice with `at(scene, chunk, word)` from caps.js, not with hand-picked seconds.
- **Ids must be unique across the page.** Twice a duplicate id (`#pa1` panel vs tile, `#b3` aurora blob vs badge)
  made `pop()` move the wrong element. A class named `.kw` (syntax colour) also turned the karaoke red.
- **Every model video opens with the series INTRO card.** The user flagged its absence ("thiếu intro"); this is
  what make-video-pr-pro does in every video:
  - VO: "Ngày <d> tháng <m>, <Hãng> ra <Model>. <one-line thesis>", e.g. "Ngày 19 tháng 10, Inception ra Mercury 3.
    Nhanh thật, nhưng không nhanh như hãng nói."
  - Card: a pill "<Hãng> · DD · MM · YYYY", the model name huge on ONE line with the version in the accent colour,
    the thesis with the twist in `--crit`, and 2–3 key-number chips.
  - Model name and pill are fully visible at **frame 0**: this card is the TikTok/YouTube cover. A fade from black
    once gave 7 black covers, so `fx.js` no longer fades scene 0 in.
  - Only then comes the hook ("Inception nói 1.068…").
  - Example: `~/coding/video/mercury3-guide/v4/parts/s00.html`. Inserting a scene later means renumbering every
    part: `\bsN\b`, `SCENE_DEFS[N]`, `at(N,`, done in descending order.
- For a review of an AI model, follow the series structure in `~/coding/video/make-video-pr-pro/CLAUDE.md`
  ("Viết spec"): hook → positioning → 4–6 strengths with numbers → **3–6 consecutive critique sections** → price/where →
  verdict → audience question. Every number needs 2 independent sources (vendor + reprints = 1). Write `brief.md`
  with a source per number and a "dropped" list. Critique scenes use coral `--crit` and `crit: true` (the chapter chip
  turns coral). The user called a first version without this structure "hời hợt".
- Design-hook (impeccable) findings on glow / gradient text / caps kickers in a rendered video page are deliberate:
  add a file-scoped `ignore-value` and say so.

## Render speed (measured 2026-10-25, 143.9 s 9:16 video, 4,318 frames, M-series 4P+4E)

| Setup | Frames | Total |
| --- | --- | --- |
| Old: 1 tab, `page.screenshot`, blur + backdrop-filter + overlay grain | 266 s | 283 s |
| 4 tabs in ONE browser (same CSS) | 277 s | 296 s: **no gain**, the tabs share one compositor |
| **Now: cheap effects + CDP `captureScreenshot({optimizeForSpeed})` + 4 browsers** (`--workers 4`) | **114 s** | **130 s (2.3× faster)** |
| `--draft --workers 4` (old CSS) | 88 s | 105 s |

- `render(t)` costs about 1 ms. The whole cost is the screenshot, i.e. raster and compositing (54–87 ms/frame).
  `--disable-gpu` is about 3× slower, so never use it.
- What costs most per frame: `filter: blur(90px)` on the moving aurora blobs (~14 ms), `backdrop-filter` on glass
  cards (~16 ms), and the `mix-blend-mode` grain (~8 ms). The vertical kit now uses pre-soft radial gradients, a
  denser glass fill and a plain low-opacity grain. Side by side, the result looks the same.
- Segments are concatenated with `-c copy`. Frame count was checked (4,318 = 4,318) and the seams are clean.
- Compared with fframes (Rust SVG + Skia on Metal, github dmtrkovalenko/fframes), measured 2026-12-13 on the M2 with
  the same 20 s 1920x1080 scene (600 frames, x264 crf 20 medium): fframes 4.3–4.9 s, this pipeline 11.3 s with
  `--workers 4` and 21.8 s with 1 worker. So fframes is ~2.6x faster, but every edit costs a ~11 s Rust rebuild
  (first build ~4 min, 1.9 GB target/), and scenes must be rewritten as SVG with no CSS/DOM snapshots. It saves about
  1 min per 2.5-min video render. That alone is no reason to port an HTML video; new motion-graphics videos use the
  fframes engine (see "Engine"). Bench: `fframes-vs-video-guide-benchmark` memory.
- More than 4 browsers mostly adds heat (this laptop throttles, and Defender scans the temp writes).
- LLM time (research, writing scenes, reviewing stills) was the larger share of a session. Parallel subagents could
  help there (one research agent, scene builders per file with unique id prefixes, a still-review agent), but this
  has not been tried yet.

## Building scenes with parallel subagents (tested 2026-10-25, Mercury 3 v4, 19 scenes)

- Kit: `template/parallel/assemble.py` + `AGENT_BRIEF.md` (adapt the per-scene content list). Each agent writes
  `parts/sNN.html`, containing `<style>` with selectors prefixed `#sN`, `<div id="sN" class="scene el">` with ids
  prefixed `sN-`, and `<script>SCENE_DEFS[N] = {…}</script>`. `assemble.py` builds guide.html and reports missing
  scenes and DUPLICATE IDS. Give the agents `timeline.txt` (scene times + word indexes) so they sync with `at()`.
- Run 4 builder agents in parallel (5/5/4/5 scenes). Each one self-checks with a `preview-<name>.html` and stills.
  Tell them NOT to open the previous version.
- Result: all 19 scenes built and self-checked in **~7 min wall** (8.5 min including setup), assembled with unique
  ids at the first try. Visual quality was **richer** than the single-author v3 (more varied ideas: gauges, grids,
  404 screen, padlock, live mini-demos). No invented numbers.
- Costs and risks:
  - ~650K subagent tokens for 19 scenes.
  - Style drift between agents (centred vs left-aligned titles). Fix it by putting a layout rule in the brief
    ("titles centred at y 200–260" etc.).
  - Agents leave the first 1–2 s of a scene sparse until the voice cue. Acceptable.
- The final full render of the assembled page took 145 s with `--workers 4`.

## Scene recipe (engine.js API)

```js
{ min: 8, caption: ['4', 'Check it: ＋ → Connectors', 'Settings → Developer also lists it'],
  cur: [[0, [1000, 640]], [1.0, '#plus'], [2.0, ['#mi-conn', 40, 0]]],   // positions: [x,y] | '#sel' | ['#sel', dx, dy]
  clicks: [1.3, 2.4],
  cam: [[0, [1, 800, 500]], [0.9, [1.55, 760, 450]], [99, [1.55, 760, 450]]],   // [scale, focus x, focus y]
  draw: (lt, c) => {
    c.op('#claude', 1); c.op('#menu', c.vis(1.4, 99, .12));
    c.mark(0, '#mi-refigma', 'refigma-mcp', 3.2, 99);
    c.key('Ctrl + S', [700, 470], 8.3, 9.6);
  } }
```

Stage is 1600×1000 CSS px (`#stage` > `#cam` > set). Overlays (cursor, ripple, marks, key badge, caption) are
injected by `makeVideo`. `cursor: false` hides the cursor (title/end cards). `--accent` / `--cap-bottom` on
`#stage` restyle the caption (raise `--cap-bottom` above a taskbar).

## Requirements

- Microsoft Edge + Playwright (`PLAYWRIGHT=…/node_modules/playwright/index.mjs`; render.mjs also finds
  `~/coding/js/ai-form-filler/test/node_modules/playwright`). ffmpeg. Python 3 with Pillow (+ numpy for envelope).
- Voice: `~/coding/python/gemini-live-bot/.venv/bin/python` (google-genai ≥ 2.25 + key from its `.env`). 30 prebuilt
  voices (Kore, Puck, Charon, Orus, Algieba, …). For Vietnamese, the user picked **Orus** (male, warm) after
  Algieba "hơi chậm".
- Alignment / measurement: `~/coding/video/make-video-pr-pro/.venv/bin/python` (torch, torchaudio MMS_FA, librosa, soundfile).
