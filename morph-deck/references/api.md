# morphkit API

```python
import sys; sys.path.insert(0, "<skill-dir>/scripts")
from morphkit import *
```
Canvas 1920×1080 px (`W`, `H`), 1 pt = 2 px. Colours: theme tokens (`"bg" "surface" "text" "muted"
"accent" "accent2" "ink"`) or `"#RRGGBB"`. Every element needs an `id`; the same id on neighbouring
slides is one object. `z` orders globally (higher = in front) - keep it the same for an id.

## Deck and slides

| Call | Meaning |
|---|---|
| `Deck(theme="poster", title="Deck", colors={...}, display="Font", body="Font")` | themes: `poster noir editorial swiss midnight luxe tech`; override any colour token or font |
| `deck.slide(dur=1.6, auto=None, mode="objects", notes=None, bg=None)` | `dur` = Morph INTO this slide (s). `auto=0` advances on its own right after its transition. `bg` = slide background token/colour. `notes` = speaker notes |
| `slide.add(*elements)` | lists/tuples are flattened |
| `slide.stagger(*ids_or_prefixes, dur=0.9)` | those elements arrive in a second, automatic Morph after the first one (copy follows the hero) |
| `deck.beat(drop=(), add=(), dur=0.6)` | new auto slide = previous slide minus `drop` (ids/prefixes) plus `add` |
| `slide.camera(center=(x, y), zoom=1.0)` | view the slide's elements through a camera; same world + different cameras = zoom/pan. Elements with `hud=True` (pass via `dict(el, hud=True)`) stay fixed |
| `build(deck, path, video=False, strict=False, preview=True)` | lint report → .pptx → `<path>_preview/overview.jpg` + `transition-NN.jpg` (+ `motion.mp4` with ffmpeg). `MORPHKIT_NO_PREVIEW=1` skips previews |
| `deck.save(path)` | write only |

## Elements

**`text(id, text, x, y=None, *, cap=None, w=None, size=24, font=None, color="text", bold=False, italic=False, align="left", ls=1.0, spacing=0, rotation=0, opacity=1, hl=None, outline=None, rx=0, ry=0, z=20, enter=None, exit=None)`**
- `cap=` puts the top of capital letters at that y (exact, from real font metrics). `y=` is the box top.
- `w=None` → single line, no wrap. With `w` it wraps with real metrics. `\n` forces breaks.
- `size` in pt. Default font: theme display face for size ≥ 30, body face below.
- `**word**` marks a highlight run in `hl` colour. `outline=(color, px)` for outlined display type.
- `spacing` letter spacing in pt. `ls` line spacing factor. `rx, ry` 3D tilt in degrees.

**`shape(id, x, y, w, h, fill="accent", *, kind="rect"|"round"|"pill"|"ellipse"|"path", radius=0, stroke=(color, px), gradient={...}, opacity=1, rotation=0, rx=0, ry=0, glow=(px, color, alpha), shadow=(blur_px, dist_px, angle_deg, color, alpha), soft=px, cmds=[...], z=10, enter=None, exit=None, role=None)`**
- `gradient={"stops": [(0, "#111"), (1, "#333", 0.0)], "angle": 90}` or `{"stops": [...], "radial": True}`; a 3rd stop value is alpha.
- `kind="path"` with `cmds` in box coordinates: `("M",(x,y)) ("L",(x,y)) ("Q",(cx,cy),(x,y)) ("C",(c1),(c2),(x,y)) ("Z",)`. Same number of commands on both slides → the outline morphs.
- `role="proxy"` marks an invisible stand-in (fades in place without lint warnings).

**Others**
- `polyline(id, points, color, width)` - free line through canvas points.
- `blob(id, cx, cy, r, fill, seed, wobble, n=8)` - organic shape; same `n` → smooth morph between blobs.
- `glow(id, cx, cy, r, color, alpha)` - soft radial light disc.
- `image(id, src, x, y, w, h, *, zoom=1, focus=(0.5, 0.5), crop=None, radius=0, opacity=1, rotation=0, z=5)` - change `zoom`/`focus` between slides for Ken Burns; `radius` rounds corners.
- `model(id, asset, cx, cy, width, rot=(x, y, z), z=30, enter=..., exit=...)` - real 3D; `width` = visible width in px; enter/exit required and must be off-canvas.
- `knockout(id, x, y, w, h, word, *, font, size=None, fill, radius, text_dy, spacing, z=60)` - panel with the word cut out (windows onto what is behind). Keep the word identical on every slide.
- `right(x_right, txt, font, size)` → x so a single line ends at `x_right`.

## Motion specs (`enter=` where it comes from, `exit=` where it goes)

| Spec | Effect |
|---|---|
| `fade()` | opacity only (small things) |
| `rise(d=90)` / `lift(d=90)` | from below / to above by d px, fading |
| `sink(d=420)` | down and out, fading |
| `off(side, d=None, fade=False)` | fully off-canvas on `left/right/top/bottom` (or by d px) |
| `point(x, y)` | grow from / shrink to a point (text also fades) |
| `scale(k, opacity=None)` | scale about the centre |
| `fly_past(dx, dy, k, drot)` | 3D hero passes the camera |
| `path(dx=, dy=, scale=, drot=, opacity=, rot=, x=, y=, w=, h=, size=, color=, ...)` | any combination; absolute keys override |
| `roll(height, gap=None)` → `(enter, exit)` | conveyor swap without overlap |

Defaults when you give none: text rises 70 px in and lifts 70 px out; shapes fade; models must be given one.

## Patterns (`morphkit.patterns`, all exported)

- `stage(fill="surface", margin=28, radius=22, full=False, gradient=None)` - card-on-a-colour-frame look.
- `label(id, txt, x, y, size=11, color="muted", spacing=3)` - kicker/footer caps label.
- `centered_x(txt, font, size, bold, spacing, cx=960)`.
- `bars(prefix, values, x, y, w, h, color, gap, vmax, labels, radius, font)` - bar chart from shapes, grows from the baseline. Ids: `prefix0..`, labels `prefixl0..`.
- `line_chart(id, values, x, y, w, h, color, width, vmin, vmax)` - keep box and count constant.
- `ring_progress(prefix, cx, cy, r, frac, color, track, n=48)` - tick ring that recolours cleanly.
- `odometer(prefix, value, x, cap, size, font, color, bg)` - rolling counter; same prefix and character count on each slide; `bg` = colour behind it.
- `window_mask(id, x, y, w, h, holes, fill)` - solid panel with rectangular windows.
- `eq_bars`, `corner_stripes`, `sweep`, `vertical` - poster-style accents (see saturn.py).

## Text tools (`morphkit.fonts`)

`measure(text, family, size_pt, bold, italic, spacing_pt)` → px · `fit_size(text, family, width_px)` → pt ·
`wrap(text, family, size, width_px)` → lines · `register_font(family, regular, bold=None, italic=None)` ·
`FAMILIES` (bundled: Anton, Inter, Inter Display, Instrument Serif, Space Grotesk, Poppins).
Custom fonts must be TrueType outlines (.ttf); they are embedded in the .pptx.

## 3D assets (`morphkit.three`)

`planet(style)` (saturn jupiter titan mars neptune venus moon ice earth sun) · `orb(color, metallic, roughness)` ·
`ring_torus(color)` · `phone(screen=png, body, frame)` · `can(label=png)` · `bottle(color)` ·
`from_file("model.glb")`. See `3d.md`.

## Lint (runs in `build`)

ERROR: 3D ghost on canvas, knock-out word changes, unbalanced `**`, knock-out word wider than panel.
WARN: mid-transition text collisions (frame simulation), large objects fading in place, same id with
new words, stroked line collapsing to a point, path point-count change, 3D step > 150°, text outside
the 40 px safe area, body < 14 pt / labels < 10 pt, > 7 lines, contrast, text under a 3D model,
durations outside 0.5-3.6 s, beats < 0.4 s, word/char morph modes.
