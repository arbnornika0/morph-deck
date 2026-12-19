---
name: morph-deck
description: Cinematic PowerPoint decks built on the Morph transition - objects that glide, zoom, rotate in real 3D and turn into each other between slides, choreographed like a keynote film. Use whenever someone asks for Morph, "morphing" slides, Apple-keynote-style motion, slides that animate into each other, 3D objects turning between slides, or wants Morph added to an existing deck. Not needed for ordinary static decks.
---

# Morph Deck

You are making a deck whose transitions are the show. The bar: a motion designer opens the file and
cannot tell it was generated. Morph only looks premium when every object has a planned path, copy
never collides, and one hero move leads each transition. This skill gives you an engine (morphkit)
that handles PowerPoint's quirks, a linter that simulates every transition, and a preview renderer,
so you can direct instead of debugging XML.

Everything here was measured in real PowerPoint (Mac 16.x and the Windows renderer share the same
Morph engine). Facts you can rely on are in `references/powerpoint-facts.md`.

## Workflow (do not skip steps)

1. **Brief.** Topic, audience, brand (colours, fonts, logo, photos), length. If the user gave an
   existing deck, read it (python-pptx) for content, images and brand - see "Existing decks".
2. **Storyboard first**, as a table in your scratch notes: one row per slide with *hero move*,
   *what follows*, *copy (≤ 25 words)*, *duration*. Read `references/choreography.md` before you
   write it - it is the craft. 8-16 slides is a typical film; every transition needs a reason.
   Show the storyboard to the user when they are around and the deck is long or high-stakes.

   | # | hero move | follows | copy | dur |
   |---|---|---|---|---|
   | 2 | phone rises turning 140° | title rises | "Money, finally calm." | 2.2 |
   | 3 | phone turns to face camera | copy (stagger) | "Everything at a glance." | 1.8 |
3. **Build** with morphkit (template below). Start from the closest example in `examples/`:
   `saturn.py` (poster, 3D planet hero, knock-out title), `halo.py` (product launch: 3D phone with
   the user's screenshot, camera dive, card stepping out of the screen), `annual.py` (data story:
   bars, record bar → panel, rolling counter, self-drawing line), `journey.py` (editorial: photo
   circle → full bleed, Ken Burns, camera travelling along a route). Read the whole example first.
4. **Lint until clean.** `build()` prints the report. Fix every ERROR and WARN - each one is a
   visible flaw (mid-transition text collisions, objects fading in place, 3D ghosts on canvas,
   text cross-fades). Do not ship with warnings.
5. **Look at the motion.** Open `<deck>_preview/overview.jpg` and every `transition-NN.jpg`
   (frames at 0, 8, 18, 30, 45, 65, 100 % of each Morph, real easing). Check the list in
   "Quality gate". Fix and rebuild. The preview approximates PowerPoint closely but 3D models are
   simplified.
6. **Optional, best:** if you can drive PowerPoint on the user's computer, open the .pptx, export
   it as a video (File > Export > MP4, 2 s per slide) and inspect frames the same way.
7. **Deliver** the .pptx (+ `motion.mp4`/GIF preview if useful). Tell the user: present in
   PowerPoint 2019 / 2021 / 2024 / Microsoft 365 (Windows or Mac) or PowerPoint for iPad/iPhone;
   PowerPoint for the web plays Morph but shows 3D models as still pictures; Keynote and Google
   Slides do not support Morph. Fonts are embedded.

## Setup

```bash
pip install python-pptx lxml numpy pillow fonttools   # ffmpeg optional (preview video)
```
```python
import sys; sys.path.insert(0, "<skill-dir>/scripts")
from morphkit import *
```

## Template

```python
deck = Deck("midnight", title="Launch")            # themes: poster noir editorial swiss midnight luxe tech
PHONE = phone("screen.png")                          # 3D phone showing the user's own screenshot

deck.slide().add(shape("bg", 0, 0, W, H, "bg"))      # slide 1: empty stage, the first click starts the film

deck.slide(dur=2.0).add(                             # dur = Morph INTO this slide
    shape("bg", 0, 0, W, H, "bg"),
    text("title", "Money,\nfinally calm.", 96, cap=300, size=100, ls=0.95, enter=rise(120)),
    model("phone", PHONE, 1420, 560, 520, rot=(8, -28, 4), enter=path(dy=1200, drot=(0, -140, 0))),
)
deck.slide(dur=1.8).add(
    shape("bg", 0, 0, W, H, "bg"),
    text("t2", "Everything at a glance.", 1300, cap=430, w=500, size=44),
    model("phone", PHONE, 960, 560, 470, rot=(0, 0, 0)),
).stagger("t2")                                      # the phone turns first, the copy follows
build(deck, "out/launch.pptx")                       # lint + .pptx + motion contact sheets
```
Canvas is 1920×1080 px, 1 pt = 2 px, `cap=` places the top of the capital letters exactly.
Same `id` on neighbouring slides = the same object; Morph animates every property in between.

## The rules that make it premium

- **One hero per transition.** One big move (zoom, turn, travel, transform) carries the eye;
  everything else is smaller, slower or waits (`stagger`).
- **Every object has a path.** Elements that appear or leave get `enter=` / `exit=`
  (`rise`, `lift`, `off("left")`, `point(x, y)`, `fly_past()`, `path(dx=, dy=, scale=, drot=)`).
  Large things never just fade in place; the linter catches it.
- **Copy never crosses copy.** Use `.stagger(ids)` (copy arrives after the hero has landed),
  `deck.beat(drop=...)` (clear the old copy in a short auto beat first), or `roll()` for a
  same-place swap. Never give a text id new words - make a new id.
- **Continuity beats cuts.** The bar becomes the panel, the card steps out of the phone screen, the
  planet's circle grows into the next slide's background. Find one per section.
- **3D is the signature.** Real glTF models (`planet`, `phone`, `can`, `bottle`, `orb`, or
  `from_file("x.glb")`) rotate in true 3D. Models cannot fade: enter/exit off-canvas. Keep each
  rotation step under 150°.
- **Camera moves** (`slide.camera(center, zoom)`) zoom into a detail and pan across one big
  composition - text scales cleanly.
- **Timing:** hero moves 1.6-2.2 s, follow-ups 0.7-0.9 s, beats 0.4-0.8 s, one long hero shot
  up to 3.6 s. PowerPoint's Morph easing is fixed (fast start, long soft landing) - design for it.
- **Restraint.** One idea per slide, ≤ 25 words, big type, generous margins (≥ 96 px), 2-3 colours.

Full grammar, recipes and anti-patterns: `references/choreography.md`.
Every function and parameter: `references/api.md`.
3D models, your own .glb files, screens on phones: `references/3d.md`.

## Quality gate (check on the contact sheets before delivering)

- [ ] At every frame of every transition, nothing is muddy: no two texts overlapping, no letters
      cross-fading, no object popping or flashing.
- [ ] Each transition has one obvious hero; the eye knows where to go at 30 %.
- [ ] Copy is readable at the end of each transition and never sits under a 3D model.
- [ ] Nothing leaves a trace (lines, ghosts, specks) on the final frame of any slide.
- [ ] The first slide is a calm start, the last slide resolves (logo, mark, call to action).
- [ ] Lint report: 0 errors, 0 warnings.

## Existing decks

- **Light touch:** `python scripts/morphify.py in.pptx out.pptx --dur 1.4` pairs objects across
  neighbouring slides (same picture, same text, same shape) with `!!` names and sets Morph on every
  slide. It reports big objects that will only fade - those are the places to redesign.
- **Real upgrade (what users usually want):** extract the deck's text, images, colours and fonts,
  storyboard the story as a film and rebuild it with morphkit (`image()` reuses their photos,
  `Deck(theme, colors={...}, display="...", body="...")` their brand, `register_font()` their font
  files). Keep their words; change the staging.

## Brand and assets

- Colours: `Deck("swiss", colors=dict(accent="#00A86B", bg="#FFFFFF"))`. Fonts: bundled families
  (Anton, Inter, Inter Display, Instrument Serif, Space Grotesk, Poppins - all OFL, embedded on
  save) or `register_font("Brand", "Brand-Regular.ttf", "Brand-Bold.ttf")`.
- Photos: `image(id, "photo.jpg", x, y, w, h, zoom=1.3, focus=(0.6, 0.4), radius=24)` - change
  `zoom`/`focus` between slides for a Ken Burns push that stays sharp.
- Never invent statistics, quotes or logos for a real company; ask or use clear placeholders.
