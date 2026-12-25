# scene-kit

Draws a video from data: `scenes.json` + `brand.json` + voice, captions, pictures and music. Nothing is compiled per video.

```bash
export CARGO_TARGET_DIR=~/.cache/socialagentic/kit-target-0     # first build ~6 min, then ~20 s
cargo build --release && cargo test --release --lib
K=$CARGO_TARGET_DIR/release/scene-kit
cd fixtures/en                      # a project folder: scenes.json brand.json vo/ caps.json images/ sfx/ music/
$K inspect                          # missing glyphs, clipped text, missing media
$K strip -n 12 --columns 4          # contact sheet
$K render -o video.mp4              # 1080 x 1920
$K render --format 16x9 -o wide.mp4 # also 1x1 and 4x5, from the same files
```

- `TEMPLATES.md`: what each template is for, with examples. `schemas/`: the exact fields.
- `src/stage.rs`: frame shapes and the areas that TikTok, Reels and Shorts cover.
- `src/templates/`: one file per template; `wide` is its 16:9 layout. Text shrinks to fit, so new languages need no layout work.
- After a change here, run `python3 fixtures/make.py`, then `inspect` and `strip` in both fixtures and all four shapes.
- If `cargo` hangs at "Updating crates.io index", set `CARGO_HTTP_MULTIPLEXING=false`.
