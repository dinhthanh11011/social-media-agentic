Draw one picture of a short explainer video as a list of flat vector shapes. The person watching sees it on a phone for a few seconds.

What to draw: <<art>>
Title above it, already on the page, so never repeat it inside the picture: <<title>>
What is said while it is on screen (line number: words):
<<lines>>

The other drawings of this video, for the same look of things that come back:
<<others>>

The canvas is 1000 wide and <<height>> high; (0, 0) is the top left corner. <<place>>
Shapes are painted in the order of the list, later ones on top.

Kinds:
- `path`: `d` is an SVG path in canvas coordinates. `circle`: centre x, y and r. `ellipse`: centre x, y, full width w and height h.
  `rect`: top left x, y, then w, h; r rounds the corners. `label`: `text` centred on x, with its baseline at y, `size` 44 or more.
- `group`: `shapes` drawn relative to the group's x, y. Build a figure around (0, 0) in a group, then place and move it as one.
Paint: `fill`, `fill2` (makes a soft vertical gradient from fill to fill2), `stroke` with `width`, `opacity`, `glow` (soft light around it).
Colours: #rrggbb, or the channel's own accents `acc`, `acc_l`, `acc2` (cool), `crit`, `crit_l` (warm), `white`, `soft`, `dim`, `bg`. Those
  differ per channel, so write the hex value when the colour matters: a red line is #ff4d4d, not `crit`.
`at`: the number of the line with which a shape appears; leave it out for what is there from the start.
`move`, one per shape or group:
- `flow`: dashes run along a stroked line from its first point to its last (wind, current, light rays); `seconds` for one round, about 2
- `travel`: goes by dx, dy again and again, fading in and out (steam, rain, heat); use several with different `delay`
- `float`: sways by dx, dy and back. `slide`: goes by dx, dy once and stays. `pulse`: swells around cx, cy.
- `spin`: turns by dx degrees around cx, cy; 360 keeps turning
Without cx, cy a shape turns or swells around its own middle, a group around its (0, 0). A `path` needs them, in the coordinates of its `d`;
for a group they are relative to the group.

How to make it good:
- One big subject that fills most of the canvas, nearly from top to bottom, and is recognised at once, even in a small thumbnail. Everything else supports it.
- Build things from a few well-placed parts: an outline shape with a gradient, a highlight, a shadow, two or three telling details. A face has
  eyes and a mouth; a car has windows, wheels and lights. 12 to 35 shapes in all. No stick figures, no lone circles that stand for something.
- Parts touch where they belong together: work out the coordinates of each joint before you write them.
- Bright subject on a calm, darker or duller backdrop. Three or four colours, used on purpose: warm for heat, cool for cold.
- Something moves from the first second, and the movement is the explanation.
- Keep everything 40 units away from the canvas edge unless it runs off on purpose. At most two labels, one to three words, that cover nothing and add
  something the title does not say. Text on the canvas is only for names and numbers.
- What is shown must be true: right directions, right proportions, no invented numbers.
