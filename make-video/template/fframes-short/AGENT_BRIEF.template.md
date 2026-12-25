# Brief: build scenes __SCENES__ of the __TITLE__ short in fframes (Rust)

<!-- Fill every __X__ before giving this to agents. Proven on GLM-5.4 (13/12/2026): 4 agents × 4 scenes, ~6 min each. -->

Vertical 9:16 motion-graphics short in Vietnamese, channel __CHANNEL__. The series frame (background, header, chapter chip,
progress bar, karaoke, wipe at cuts, scene enter/exit, safe-zone scale, camera push, voice, music, SFX) is done by the kit.
Your job: the **picture of your scenes**, `src/scenes/sNN.rs`: rich, clear, moving with the voice. Quality bar: "pro".

## Read first
- `src/kit.rs`: every helper, with doc comments (easing `out3 back inout prog vis`, timing `at`/`w`, numbers `num`/`count`,
  motion `pop`/`pop_with`/`pop_tf`/`fade`/`op`/`mv`, text `text`/`mono`/`kicker`/`rich`/`title`/`reveal`/`tw`, shapes
  `glass`/`glow`/`card`/`bar`/`badge`/`pill`/`tick`).
- `src/brand.rs`: colours `B.acc`, `B.acc_l`, `B.acc2`, `B.crit`, `B.crit_l`, `B.crit_d`, `B.warn`, `rgba(B.acc, .3)`.
  __PALETTE__
- `src/chrome.rs` `defs()`: shared ids `url(#g-acc)` `url(#g-acc2)` `url(#g-crit)` `url(#g-grey)` `url(#g-glass)`
  `url(#g-logo)`, filters `url(#f-shadow)` (blur 22) and `url(#f-soft)` (blur 8).
- `src/scenes/s00.rs` (intro) and a finished scene of an earlier video for the style:
  `~/coding/video/glm54-guide/ff/src/scenes/s05.rs` (bars + counters), `s10.rs` (3 panels in 15 s), `s11.rs` (stopwatch).
- `src/scenes/mod.rs`: `Def` (chap, crit, fx, push, min).
- `timeline.txt` (scene lengths, chunk times, **word indexes**), `chunks.json` (voice), `brief.md` (source of every number).
- fframes API: `~/.cache/make-video/fframes-docs/references/api.md` (svgr!, text, filters).

## Rules
- Stage = **900 × 1600** units (output 1080 × 1920). Content in **y 200 → 1150**, x 44 → 856. Title centred, baseline
  ≈ 245 for a 60 px `title()`. The kit scales scenes by .84 for the phone safe zone and pushes the camera: don't.
- `pub fn draw(t: f32, dur: f32) -> Svgr<'static>`, `t` = seconds from the scene start, a **pure function of t**
  (randomness only through `hash`). Everything appears ON its word: `w(N, chunk, word)`, `at(N, chunk, None)`.
- One main visual per scene (chart, table, gauge, comparison, quote with source …), never text alone. Keep small
  motion during holds (a pulse, a glow running round a card).
- `def()`: `chap: Some(("03", "Điểm mạnh"))` from the chapter list below; `crit: true` for critique scenes; at most
  **one** `(time, "pop", 0.5)` in `fx` (pops within 20 s of another are dropped anyway).
- No fade-out at the end (the kit does it). Counters: hidden before they start, final value before the scene ends.
- Only numbers from `brief.md` / the scene list below. A number with one source carries its source on screen in small
  text ("theo Artificial Analysis", "<Hãng> tự đo"). Company names as text, no drawn logos.
- `<text>` does not wrap: break lines yourself, measure with `tw`. Fonts: Inter 400–900, JetBrains Mono 400/500/700.
  **No italic, no CJK font. Inter has ✓ → ≈ × but NOT ✕; JetBrains Mono has neither ✓ nor ✕**: draw crosses/ticks
  as strokes (`tick()` in kit). CJK text: draw it as a path or leave it out.
- svgr! gotchas: literal text is quoted `"…"`; a number as a child needs `.to_string()`; attribute values must be owned
  (`B.acc.to_string()`, `format!(…)`); `pathLength` is ignored (use real lengths for dash animations); sizes animate
  from 0.5 not 0; `<defs>` ids unique per frame → prefix `sN-`; no italic.
- `inspect` sometimes reports "text outside the canvas" as info for text that is inside: check the frame PNG.

## Your own build (agents build at the same time: never in the shared project dir)
```bash
X=<your letter a|b|c|d>; P=__PROJECT__           # the project dir, e.g. ~/coding/video/<slug>-guide/ff
rsync -a --exclude frames --exclude strip.png $P/ $P-$X/
cd $P-$X && export CARGO_TARGET_DIR=~/.cache/make-video/fframes-target-$X   # warmed clone, see make-video SKILL
cargo build --release 2>&1 | grep -E '^(error|warning: unused)' -A12      # 15–30 s
V=$CARGO_TARGET_DIR/release/short
$V strip S05 -n 8 --columns 4 --width 300     # whole scene → strip.png, Read it
$V frame S05@3.2s -o frames                   # full size PNG for detail
$V inspect S05                                # glyphs, invalid SVG; fix errors
```
Check the start, the middle, the end and the moment each element appears.

## When done
`cp $P-$X/src/scenes/sNN.rs $P/src/scenes/` for each of your scenes; never edit kit files (`kit.rs chrome.rs lib.rs
brand.rs mod.rs`): write local helpers in your scene file and mention them. `rm -rf $P-$X`. Reply in ≤ 15 lines.

## Chapters
__CHAPTERS__

## Scenes (only numbers listed here / in brief.md)
__SCENE_LIST__
