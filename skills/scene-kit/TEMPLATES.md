# Templates

A video is `scenes.json`: a list with one entry per scene, in the same order as `chunks.json`.

```json
{"template": "fact_card", "chap": ["01", "The cause"], "data": {"title": "…", "body": "…"}, "bg": "rain.jpg", "cues": [0, 2]}
```

| field | meaning |
|---|---|
| `template`, `data` | one of the templates below; the data is checked against `schemas/<template>.json` |
| `chap` | `[badge, label]` of the chapter chip. Scenes of one chapter share it; a light sweep and a whoosh mark each change. `null` for the first and last scene |
| `bg` | optional picture in `images/`, shown dimmed behind the scene. Good on every second or third scene |
| `cues` | caption chunk (from 0) on which each element appears. Left out = spread evenly |
| `crit` | `true` shows the chip and the spoken word in the highlight colour: myths, warnings |
| `fx` | `[[second, "pop" \| "click" \| "typing" \| "whoosh", volume 0..1]]`. Pops closer than 20 s are dropped |
| `min` | length in seconds of a scene without voice |
| `push`, `focus` | camera push (0.045) and its focus height; leave out |
| `mascot` | the channel's character beside the captions in this mood: `curious` `surprised` `thinking` `happy` `wow` `skeptical` `wave`. Only drawn when brand.json has `"mascot": true`; on the end card it waves in place of the logo |

Elements for `cues`: `hook_title` [title, teaser] · `big_number` [number, note] · `fact_card` [title, body] · `compare_2` [left, right, verdict] ·
`list_3` one per item · `timeline` one per point · `quote` [quote, author] · `myth_fact` [myth, fact] · `end_card` [call, next hint].

Rules that keep a video watchable:

- The screen shows the key word or figure; the voice tells the story. Do not put the spoken sentence on the screen.
- Never the same template twice in a row, and at least five different ones in a video.
- Text shrinks to fit, so short text is big text. Stay well below the limits in the schemas.
- Every frame shape (9:16, 16:9, 1:1, 4:5) is drawn from the same list; nothing in it depends on the shape.
- Icons: `none`, `bolt`, `atom`, `leaf`, `globe`, `brain`, `clock`, `heart`, `drop`, `eye`, `moon`, `sun`, `flame`, `snow`, `thermometer`, `flask`, `house`, `paw`, `cup`, `ear`, `wave`, `tree`, `phone`, `star`.

## hook_title

Scene 0 only. It is also the cover: everything is visible in the first frame. Line 1 + keyword read as one question.

```json
{"template": "hook_title", "data": {"pill": "Everyday science", "line1": "Why is the ocean", "keyword": "SALTY?", "icon": "drop", "sub_runs": [["…when every river tastes ", "fg"], ["fresh", "acc"]], "chips": [["35 g", "salt per litre"], ["97%", "of all water"]]}}
```

## big_number

A single number is the surprise. One per video, two at most.

```json
{"template": "big_number", "data": {"value": 4, "unit": "billion tonnes a year", "label": "Salt that rivers carry to the sea", "note": "That is about 11 million tonnes every single day."}}
```

## fact_card

The default for an explanation step: one idea, one sentence. Avoid three in a row.

```json
{"template": "fact_card", "data": {"kicker": "It starts with rain", "title": "Rain slowly dissolves rock", "icon": "atom", "body": "Raindrops are slightly acidic, so they pull minerals out of stone."}}
```

## compare_2

Two things differ and the difference is the point.

```json
{"template": "compare_2", "data": {"left": {"title": "River water", "value": "0.1 g", "note": "of salt in every litre"}, "right": {"title": "Sea water", "value": "35 g", "note": "of salt in every litre"}, "verdict": "The sea is 350 times saltier"}}
```

## list_3

Steps or parts, said one after another. Give each item its own caption chunk.

```json
{"template": "list_3", "data": {"title": "How the salt gets trapped", "items": ["Rivers bring in dissolved minerals", "The sun evaporates only the water", "The salt stays behind, year after year"]}}
```

## drawing

An illustration made for this one scene, with moving parts: how something works, what happens where nobody can see it. The strongest way to explain. You write `title` and say in `art` what to draw; an illustrator adds the shapes.

```json
{"template": "drawing", "data": {"title": "Rivers carry the salt down"}}
```

## image_caption

The real thing is more convincing than words: places, animals, objects, people. Full screen.

```json
{"template": "image_caption", "data": {"image": "test.png", "caption": "Salt flats are what an old sea leaves behind", "credit": "Photo: Test Photographer / Pexels"}}
```

## timeline

Three to five moments in order.

```json
{"template": "timeline", "data": {"title": "Four billion years of salt", "points": [{"year": "4 bn years ago", "text": "The first oceans form, nearly fresh"}, {"year": "3.8 bn", "text": "Rain and volcanoes add minerals"}, {"year": "500 m", "text": "Saltiness settles near today's level"}, {"year": "Today", "text": "Salt in equals salt out"}]}}
```

## quote

Only a real quote with a source in the facts. Never invent one.

```json
{"template": "quote", "data": {"text": "The cure for anything is salt water: sweat, tears or the sea.", "author": "Isak Dinesen, writer"}}
```

## myth_fact

Viewers believe something false. The myth is crossed out when the fact appears.

```json
{"template": "myth_fact", "data": {"myth": "The sea gets saltier every year", "fact": "Its salt level has been stable for millions of years"}}
```

## end_card

The last scene only.

```json
{"template": "end_card", "data": {"cta": "Follow for one why a day", "handle": "@why.daily", "next_hint": "Next: why is the sky blue, but sunsets red?"}}
```
