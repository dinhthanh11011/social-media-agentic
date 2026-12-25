Design what the viewer sees. You get a finished script; return one scene of the storyboard for every scene of the script, in order.

Channel: <<channel>>   Language of all on-screen text: <<language>>   Handle: <<handle>>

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
- Pictures make a video feel real. Use `image_caption` for <<image_scenes>> scenes where a real thing can be shown, and give <<bg_scenes>> other
  scenes a picture behind them. For each of those write `image_query`: 2 or 3 plain English words for a photo archive: one common thing a
  camera can see ("salt flat aerial", "icy road", not "salinity concept" or "car tires on wet icy road"). `image` is filled in later: write "auto". Leave `bg` out; `image_query` is enough.
  An `image_caption` scene also needs `plan_b`, a short fact card used if no good photo is found; it adds to the voice, it does not repeat it.
- `chap`: group the scenes between the first and the last into 3 or 4 chapters with short labels; `null` for the first and last scene.
- `cues`: the line on which each element appears. Match them to the words: a number shows up when it is said, not before.
- On-screen text is a headline, not a transcript. The captions already show what is said.

<<feedback>>
