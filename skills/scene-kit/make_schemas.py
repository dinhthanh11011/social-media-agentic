import json,os
def s(d,max=None,**k): return {"type":"string","description":d,"minLength":1,**({"maxLength":max} if max else {}),**k}
def opt(d,max=None): return {"type":"string","description":d,**({"maxLength":max} if max else {})}
def obj(p,req,desc=None): return {"type":"object","additionalProperties":False,"required":req,"properties":p,**({"description":desc} if desc else {})}
ICONS=["none","bolt","atom","leaf","globe","brain","clock","heart","drop","eye","moon","sun","flame","snow","thermometer","flask","house","paw","cup","ear","wave","tree","phone","star"]
icon={"type":"string","enum":ICONS,"description":"Line icon that fits the subject; none = the channel logo (hook) or no icon."}
side=lambda w: obj({"title":s(f"What the {w} side is",28),"value":s("The one figure or word to compare",14),"note":opt("Small print under it",48)},["title","value"])
T={
"hook_title":obj({"pill":opt("Small topic label",28),"line1":s("Start of the question",34),"keyword":s("The word that carries the question, in huge letters",14),
  "sub_runs":{"type":"array","maxItems":4,"description":"Teaser line as coloured runs; at most 46 characters in all","items":{"type":"array","minItems":2,"maxItems":2,"prefixItems":[{"type":"string"},{"enum":["acc","crit","fg"]}]}},
  "chips":{"type":"array","maxItems":2,"description":"Up to two [big, small] facts","items":{"type":"array","minItems":2,"maxItems":2,"prefixItems":[{"type":"string","maxLength":10},{"type":"string","maxLength":22}]}},"icon":icon},["line1","keyword"]),
"big_number":obj({"value":{"type":"number","description":"At most 4 significant digits; put the scale in `unit` (4 + \"billion tonnes a year\", not 4000000000)","minimum":-99999,"maximum":99999},
  "decimals":{"type":"integer","minimum":0,"maximum":3},"unit":opt("Unit with its scale",30),"label":s("What is counted",52),"note":opt("A comparison people can picture",80)},["value","label"]),
"fact_card":obj({"kicker":opt("Small line above the title",30),"title":s("The idea in a few words",44),"body":s("One short sentence that explains it",110),"icon":icon},["title","body"]),
"compare_2":obj({"left":side("left"),"right":side("right"),"verdict":opt("What the difference means",48)},["left","right"]),
"list_3":obj({"title":s("What the list is about",40),"items":{"type":"array","minItems":2,"maxItems":4,"items":s("One point",56)}},["title","items"]),
"image_caption":obj({"image":s("File name in images/"),"caption":s("What the viewer should notice",64),"credit":opt("Photo credit",90)},["image","caption"]),
"timeline":obj({"title":s("What happened over time",40),"points":{"type":"array","minItems":3,"maxItems":5,"items":obj({"year":s("When",18),"text":s("What happened",48)},["year","text"])}},["title","points"]),
"quote":obj({"text":s("A real, sourced quote",130),"author":s("Who said it",44)},["text","author"]),
"myth_fact":obj({"myth":s("What people wrongly believe",70),"fact":s("What is true",90)},["myth","fact"]),
"end_card":obj({"cta":s("One thing to do",44),"handle":opt("Channel handle",30),"next_hint":opt("Teaser for the next video",70)},["cta"]),
}
for k,v in T.items():
    json.dump({"$schema":"https://json-schema.org/draft/2020-12/schema","title":k,**v},open(f"schemas/{k}.json","w"),indent=1,ensure_ascii=False); open(f"schemas/{k}.json","a").write("\n")
WHEN={
"hook_title":"Scene 0 only. It is also the cover: everything is visible in the first frame. Line 1 + keyword read as one question.",
"big_number":"A single number is the surprise. One per video, two at most.",
"fact_card":"The default for an explanation step: one idea, one sentence. Avoid three in a row.",
"compare_2":"Two things differ and the difference is the point.",
"list_3":"Steps or parts, said one after another. Give each item its own caption chunk.",
"image_caption":"The real thing is more convincing than words: places, animals, objects, people. Full screen.",
"timeline":"Three to five moments in order.",
"quote":"Only a real quote with a source in the facts. Never invent one.",
"myth_fact":"Viewers believe something false. The myth is crossed out when the fact appears.",
"end_card":"The last scene only."}
fx=json.load(open("fixtures/en/scenes.json")); ex={x["template"]:x for x in fx}
md=["""# Templates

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
| `fx` | `[[second, "pop" \\| "click" \\| "typing" \\| "whoosh", volume 0..1]]`. Pops closer than 20 s are dropped |
| `min` | length in seconds of a scene without voice |
| `push`, `focus` | camera push (0.045) and its focus height; leave out |

Elements for `cues`: `hook_title` [title, teaser] · `big_number` [number, note] · `fact_card` [title, body] · `compare_2` [left, right, verdict] ·
`list_3` one per item · `timeline` one per point · `quote` [quote, author] · `myth_fact` [myth, fact] · `end_card` [call, next hint].

Rules that keep a video watchable:

- The screen shows the key word or figure; the voice tells the story. Do not put the spoken sentence on the screen.
- Never the same template twice in a row, and at least five different ones in a video.
- Text shrinks to fit, so short text is big text. Stay well below the limits in the schemas.
- Every frame shape (9:16, 16:9, 1:1, 4:5) is drawn from the same list; nothing in it depends on the shape.
- Icons: """+", ".join(f"`{i}`" for i in ICONS)+""".
"""]
for k in T:
    md.append(f"## {k}\n\n{WHEN[k]}\n\n```json\n{json.dumps({'template':k,'data':ex[k]['data']},ensure_ascii=False)}\n```\n")
open("TEMPLATES.md","w").write("\n".join(md))
