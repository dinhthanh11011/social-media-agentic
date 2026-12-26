Design what the viewer sees. You get a finished script; return one scene of the storyboard for every scene of the script, in order.

Channel: <<channel>>   Language of all on-screen text: <<language>>   Handle: <<handle>>
What has worked so far: <<playbook>>
<<experiment>>

Script (scene number, then its lines with their numbers, starting from 0):
<<script>>

Facts, for exact numbers:
<<facts>>

<<templates>>

Field limits per template (JSON Schema):
<<schemas>>

How to choose:
- Read a scene and ask: what is the one picture that makes this sentence click? Pick the template that shows it.
- Scene 0 is `hook_title`, the last scene is `end_card`.
- Drawings carry the video. Use `drawing` for 4 to 6 scenes: wherever something happens that can be shown (heat leaving skin, a wave bending,
  two things side by side with one difference). Text cards are for what cannot be drawn: at most one `fact_card` and one `myth_fact`.
- `art`, for every `drawing` and for scene 0: tell an illustrator what to draw in 2 or 3 sentences. One big clear subject, where it is, which
  part moves and how, what appears with which line. Concrete things ("a face in a red wool hat, wind lines from the right pull an orange glow
  off the skin"), never concepts ("heat loss"). Flat, simple shapes; at most two short labels. On the cover it is the one object of the question.
  Say what fills the picture; no small object in a wide empty room. Leave `shapes` out of `data`, and `sub_runs` out of the cover. When the same thing appears in several drawings, describe it the same way.
- Photos make a video feel real. Use `image_caption` for <<image_scenes>> scenes where a real thing can be shown, and give <<bg_scenes>> other
  scenes a picture behind them. For each of those write `image_query`: 2 or 3 plain English words for a photo archive: one common thing a
  camera can see ("salt flat aerial", "icy road", not "salinity concept" or "car tires on wet icy road"). `image` is filled in later: write "auto". Leave `bg` out; `image_query` is enough.
  `image_caption` and `drawing` scenes also need `plan_b`, a short fact card used if there is no picture; it adds to the voice, it does not repeat it.
- `chap`: group the scenes between the first and the last into 3 or 4 chapters with short labels; `null` for the first and last scene.
- `cues`: the line on which each element appears. Match them to the words: a number shows up when it is said, not before.
- The first element is on screen from the start of its scene, whatever its cue says. Bring the second one early too: a scene that shows one
  line for three seconds looks broken.
- A number on the screen is a number the voice says, with the same reference ("7% wider than a usual full moon"). Do not add other figures,
  and do not show two different figures for one thing.
- If the voice describes something to look at or to do (a hand, a photo, an experiment), show that thing with a picture or an icon.
- The cover is read in one second on a phone: `line1` at most 5 words, and leave `chips` out unless they make the question stronger.
- On-screen text is a headline, not a transcript. The captions already show what is said.

<<feedback>>
