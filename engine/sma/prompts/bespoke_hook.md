Draw the opening scene of a short video as animated vector art, in Rust. It decides whether someone stops scrolling.

The video: <<topic>>
What the surprise is: <<angle>>
What the voice says during this scene (<<seconds>> seconds): <<said>>
Text on this scene (already chosen, use it): <<data>>

You are in a copy of the scene kit. Edit only `src/templates/custom.rs`: its `draw` gets the text above as `d` and the time as `at.t`.
Read `src/templates/hook_title.rs` first (layout, how the text is set), then the signatures in `src/kit.rs` and `src/templates/mod.rs`.

Make one illustration of this very subject that moves and shows the contradiction: simple flat shapes, gradients, thin glowing lines, in the
colours of `crate::brand::B`. A viewer must recognise the thing without sound in half a second.
- Keep the question and the keyword large at the top as in hook_title; the illustration takes the place of the icon, y 620 to 1080, x 60 to 840.
- Frame 0 is the cover: the text and a recognisable illustration are complete at t = 0. After that things move; nothing fades in from empty.
- Everything is a function of `at.t`: no state, no randomness except `hash(a, b)`.
- When `stage().wide` is true, return `hook_title::draw(d, at)`.
- Do not draw a caption, logo or progress bar: the kit adds them. No text beyond the given text.

After each change run `./check.sh`. It builds and draws the scene at 0 s, 1 s and 2.5 s into `look/`; read those pictures, judge them like an art
director and improve. Two or three rounds are enough. Stop when it builds and looks right.
