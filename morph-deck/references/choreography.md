# Choreography: how premium Morph decks move

Morph is a single interpolation between two slide states. It has no timeline, no per-object delay and
one fixed easing. Premium motion comes from *staging*: what exists on each side, where hidden things
wait, and how many slides a moment is split into. This file is the grammar. Read it before the
storyboard.

## 1. The model in your head

- Each transition moves every paired object (same id) from state A to state B along a straight
  line in every property (x, y, w, h, rotation, 3D rotation, colour, radius, glow, crop...).
- Easing is fixed: measured `cubic-bezier(0.23, 0.09, 0.345, 1.0)`. About 25 % of the distance is
  covered in the first 30 % of the time, 74 % by the half, then a long soft landing. Motion reads as
  "launch, then glide". Whatever must be seen arriving should arrive late; whatever must clear the
  stage should leave early and fast (big distances).
- Objects only on A fade out during the first quarter (0-25 %). Objects only on B fade in during
  43-100 %. morphkit never relies on that: it parks every entering/leaving object on a path (a
  "ghost" on the neighbouring slide), so it really travels.
- A text whose words change cross-fades letter soup. Never do it. New words = new id.

## 2. The grammar (moves you combine)

| Move | How | Use for |
|---|---|---|
| **Hero travel** | same id, new x/y/size | the one big motion of a transition |
| **Turn** | `model(..., rot=...)` change, ≤150° per step | 3D product or planet showing another side |
| **Camera zoom/pan** | `slide.camera(center, zoom)` on a shared world | diving into a detail, travelling along a timeline |
| **Transform** | same id, different shape/size/colour (bar → full-bleed panel, dot → card) | continuity between sections |
| **Proxy hand-off** | invisible beat swaps a 3D/photo detail for a flat copy, which then moves | a UI card stepping out of a phone screen |
| **Stagger** | `.stagger("copy", "kicker")` | copy follows after the hero has landed |
| **Beat** | `deck.beat(drop=[...])` | clear the stage in 0.4-0.8 s before the next big move |
| **Roll** | `enter, exit = roll(height)` | same-place text swap without overlap (conveyor) |
| **Wipe** | a panel with its copy travels in together (same `enter`), old copy stays under it | new chapter |
| **Mask** | `window_mask`, `knockout`, `odometer` | counters, letters as windows, reveals |
| **Bloom / collapse** | `point(x, y)` | circles growing out of a hero, everything collapsing into a logo |
| **Fly past** | `fly_past()` exit on a model | the hero leaves by passing the camera |
| **Ken Burns** | `image(zoom=, focus=)` change | photos that breathe |

## 3. Rules (each one is a mistake we saw in real exports)

1. **One hero per transition.** If two things move big, one of them should wait (stagger) or leave
   first (beat).
2. **Copy never crosses copy.** The linter simulates every frame and warns when two legible texts
   overlap mid-transition. Fixes, in order of elegance:
   - `stagger` the arriving copy (it waits for the hero);
   - move the leaving copy off-canvas or behind a travelling panel;
   - `roll()` for a same-place swap: old lifts by its own height while new rises by the same
     distance - separation stays constant, never overlap;
   - `deck.beat(drop=...)`.
3. **Large things never fade in place.** Give them a direction: `off("left")`, `sink()`,
   `point(...)`, `path(dy=...)`. Fading is fine for small labels and thin lines.
4. **Lines and scrims fade, they do not collapse.** A stroked path shrunk to a point becomes a fat
   blob mid-Morph; a translucent gradient overlay shrunk to a point smears a dark box (PowerPoint's
   motion blur). Let them `fade()` or slide.
5. **3D models never fade.** Their ghost must be fully off-canvas (`off()`, `path(dy=1200)`,
   `fly_past()`); keep each rotation step under 150° or it turns the short way round.
6. **Same z order everywhere.** morphkit sorts globally by `z` then first appearance - give
   foreground copy a higher z than panels; the odometer mask sits just above its digits.
7. **Never change wrapped text width.** Size changes scale cleanly; a different line break
   cross-fades. Keep `w` and manual `\n` breaks identical on both sides, or use a new id.
8. **Beats under 0.4 s read as glitches** - except an invisible swap (proxy, mask) where nothing
   visible changes.
9. **Charts are shapes.** PowerPoint chart objects never morph. Use `bars()`, `line_chart()`,
   `ring_progress()`; keep the box and the number of points constant so values morph.
10. **Never change corner radius and aspect ratio together** (circle → rectangle, pill → card of
    another shape): PowerPoint twists the outline. For a circle that opens to full bleed, keep it a
    circle and grow it past the canvas corners (diameter ≥ 2210 px) - an iris.
11. **Arc/pie adjustments and byChar/byWord morphs look broken** in PowerPoint (measured). Use
    tick rings, separate word elements, or masks instead.

## 4. Timing

- Hero transitions 1.6-2.2 s. A single long hero shot (planet driving behind letters) up to 3.6 s.
- Follow-up stagger 0.7-0.9 s. Beats 0.4-0.8 s. Copy-only transitions 1.2-1.4 s.
- `auto=0` on a slide = it advances by itself as soon as its own transition ends (chains a beat
  or stagger into one click). `stagger()` and `beat()` set this for you.
- A 10-slide film with two staggers and one beat is about one click per idea and feels like a
  produced video when clicked through.

## 5. Story shapes that work

**Product launch (dark, 3D):** darkness + glow seed → product rises turning, title → product faces
you, copy stagger → camera dives into the screen → proxy card steps out → feature cards fan in
with 3D tilt → data line draws itself → everything collapses into the app icon → logo + CTA.
(`examples/halo.py`)

**Poster / editorial hero:** full-bleed colour card → giant title + 3D hero entering from the side
→ hero grows and pitches, title shrinks into the corner → circle blooms out of the hero, stats
roll in → colour panel wipes in with chapter copy → new subject rises with a colour block, vertical
name → knock-out word panel, hero drives behind the letters. (`examples/saturn.py`)

**Data story (light, Swiss):** the year rises huge → year settles, bars grow out of the baseline →
bars re-sort, headline rolls → the record bar becomes the full-bleed red panel with the quote →
rolling counter → line draws itself, ring fills → collapse into the mark. (`examples/annual.py`)

**Timeline / roadmap:** one wide world (3-5 screens long) with all milestones; each slide is the
same world with `camera(center=milestone, zoom=1.0-1.6)`; a progress line grows; finish with
`camera(zoom=0.35)` to show the whole journey at once.

**Portfolio / case study:** photo grid → one photo grows to full bleed (same id, same aspect as its
cell) with Ken Burns → caption rolls in → photo shrinks back into its grid cell while the next grows.

**Editorial / travel:** a round photo next to a serif title → the circle irises open past the
canvas → captions roll over Ken Burns → the photo shrinks into the first dot of a route → the camera
travels the route → zoom out to the whole journey → a blob blooms into the end card.
(`examples/journey.py`)

## 6. Recipes

```python
# Copy follows the hero (no collisions)
deck.slide(dur=1.9).add(..., model("hero", M, 1580, 720, 1700, rot=(62, 0, -20)),
                        text("body", "...", 96, 436, w=500, size=16)).stagger("body", "kicker")

# Same-place headline swap, conveyor style
enter, exit = roll(180)                    # 180 = height of the taller text block in px
s1.add(text("h1", "Revenue grew.", 96, cap=280, size=44, exit=exit))
s2.add(text("h2", "Subscribers tripled.", 96, cap=280, size=44, enter=enter))

# Bars grow out of the baseline, then the record bar becomes the next slide's panel
s.add(*bars("bar", values, 760, 300, 1000, 520, labels=list("JFMAMJJASOND")))
nxt.add(shape("bar11", 1060, 0, 860, H, "accent", z=14))      # same id as the 12th bar

# Camera dive: same world, closer camera
s = deck.slide(dur=1.6); s.add(*world); s.camera(center=(1420, 520), zoom=2.2)

# Circle blooms out of the hero and collapses back
shape("circle", 1000, 80, 1040, 1040, "accent", kind="ellipse", z=5,
      enter=point(1520, 600), exit=point(1520, 600))

# Letters as windows onto a moving 3D hero
ko = knockout("ko", 70, 70, 1780, 940, "SATURN", font="Anton", size=290, radius=44, enter=path(dy=1015))

# Rolling counter (digits count up into place, lift out on exit)
s.add(*odometer("od", "12,840", 96, 420, size=220, font="Inter Display", bg="bg"))
nxt.add(*odometer("od", "37,215", 96, 420, size=220, font="Inter Display", bg="bg", color="accent"))

# Ken Burns on a photo
image("photo", "city.jpg", 0, 0, W, H, zoom=1.0)  ->  image("photo", "city.jpg", 0, 0, W, H, zoom=1.35, focus=(0.7, 0.4))

# Proxy hand-off: flat copy appears exactly over a 3D screen detail, then steps out (see halo.py)
deck.beat(dur=0.45, add=[shape("card", **ON_SCREEN, kind="round", radius=52, role="proxy"), ...])
deck.slide(dur=1.8).add(shape("card", 460, 190, 1000, 560, kind="round", radius=64, glow=(70, "accent", 0.3)), ...)
```

## 7. Anti-patterns (what amateur Morph decks do)

- Everything moves at once, same speed, same direction.
- Titles cross-fading into new titles in the same spot.
- Objects popping in at full size or fading in place in the middle of the slide.
- Flat clip-art "3D", or a 3D model that only slides without turning.
- Bullet lists. Six things on a slide. Body text under 14 pt.
- Random rotation for its own sake; spins over 150° that turn the wrong way.
- Charts as chart objects (they cut, they never morph).
- Decorative transitions between unrelated slides - if nothing pairs, use a beat or a wipe.
