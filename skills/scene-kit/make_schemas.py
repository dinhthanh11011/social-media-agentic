import json,os
def s(d,max=None,**k): return {"type":"string","description":d,"minLength":1,**({"maxLength":max} if max else {}),**k}
def opt(d,max=None): return {"type":"string","description":d,**({"maxLength":max} if max else {})}
def obj(p,req,desc=None): return {"type":"object","additionalProperties":False,"required":req,"properties":p,**({"description":desc} if desc else {})}
ICONS=["none","bolt","atom","leaf","globe","brain","clock","heart","drop","eye","moon","sun","flame","snow","thermometer","flask","house","paw","cup","ear","wave","tree","phone","star"]
icon={"type":"string","enum":ICONS,"description":"Line icon that fits the subject; none = the channel logo (hook) or no icon."}
side=lambda w: obj({"title":s(f"What the {w} side is",28),"value":s("The one figure or word to compare",14),"note":opt("Small print under it",48)},["title","value"])
COLOR={"type":"string","pattern":"^(acc|acc_l|acc2|crit|crit_l|bg|white|soft|dim|#[0-9a-fA-F]{6})$"}
def num(d=None,**k): return {"type":"number","minimum":-2000,"maximum":2000,**({"description":d} if d else {}),**k}
MOVE=obj({"kind":{"enum":["float","slide","travel","spin","pulse","flow"]},"dx":num(),"dy":num(),"cx":num(),"cy":num(),
  "seconds":num(minimum=0.3,maximum=30),"delay":num(minimum=0,maximum=20)},["kind"])
def shape(kinds,**more): return obj({"kind":{"enum":kinds},"d":{"type":"string","maxLength":1500,"pattern":"^[MmLlHhVvCcSsQqTtAaZz0-9eE,. +-]*$"},
  "x":num(),"y":num(),"w":num(minimum=0),"h":num(minimum=0),"r":num(minimum=0),"text":{"type":"string","maxLength":24},"size":num(minimum=30,maximum=200),
  "fill":COLOR,"fill2":COLOR,"stroke":COLOR,"width":num(minimum=1,maximum=80),"opacity":num(minimum=0,maximum=1),"glow":{"type":"boolean"},
  "at":{"type":"integer","minimum":0,"maximum":12},"move":MOVE,**more},["kind"])
BASIC=["path","circle","ellipse","rect","label"]
SHAPES={"type":"array","minItems":3,"maxItems":45,"description":"The picture, see drawing.rs",
  "items":shape(BASIC+["group"],shapes={"type":"array","minItems":1,"maxItems":30,"items":shape(BASIC)})}
T={
"hook_title":obj({"pill":opt("Small topic label",28),"line1":s("Start of the question",34),"keyword":s("The word that carries the question, in huge letters",14),
  "sub_runs":{"type":"array","maxItems":4,"description":"Teaser line as coloured runs; at most 46 characters in all","items":{"type":"array","minItems":2,"maxItems":2,"prefixItems":[{"type":"string"},{"enum":["acc","crit","fg"]}]}},
  "chips":{"type":"array","maxItems":2,"description":"Up to two [big, small] facts","items":{"type":"array","minItems":2,"maxItems":2,"prefixItems":[{"type":"string","maxLength":10},{"type":"string","maxLength":22}]}},"icon":icon,"shapes":SHAPES},["line1","keyword"]),
"big_number":obj({"value":{"type":"number","description":"At most 4 significant digits; put the scale in `unit` (4 + \"billion tonnes a year\", not 4000000000)","minimum":-99999,"maximum":99999},
  "decimals":{"type":"integer","minimum":0,"maximum":3},"unit":opt("Unit with its scale",30),"label":s("What is counted",52),"note":opt("A comparison people can picture",80)},["value","label"]),
"fact_card":obj({"kicker":opt("Small line above the title",30),"title":s("The idea in a few words",44),"body":s("One short sentence that explains it",110),"icon":icon},["title","body"]),
"compare_2":obj({"left":side("left"),"right":side("right"),"verdict":opt("What the difference means",48)},["left","right"]),
"list_3":obj({"title":s("What the list is about",40),"items":{"type":"array","minItems":2,"maxItems":4,"items":s("One point",56)}},["title","items"]),
"drawing":obj({"title":s("What the picture shows, as a statement",44),"shapes":SHAPES},["title","shapes"]),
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
"drawing":"An illustration made for this one scene, with moving parts: how something works, what happens where nobody can see it. The strongest way to explain. You write `title` and say in `art` what to draw; an illustrator adds the shapes.",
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
    md.append(f"## {k}\n\n{WHEN[k]}\n\n```json\n{json.dumps({'template':k,'data':{a:b for a,b in ex[k]['data'].items() if a!='shapes'}},ensure_ascii=False)}\n```\n")
open("TEMPLATES.md","w").write("\n".join(md))
