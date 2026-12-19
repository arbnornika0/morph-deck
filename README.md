<p align="center">
  <img src="docs/hero.png" alt="morph-deck - PowerPoint decks that move like film" width="100%">
</p>

<p align="center">
  <a href="morph-deck.skill?raw=true"><img src="https://img.shields.io/badge/download-morph--deck.skill-3D55FF?style=for-the-badge" alt="Download the skill"></a>
  <img src="https://img.shields.io/badge/Claude-skill-D97757?style=for-the-badge" alt="Claude skill">
  <img src="https://img.shields.io/badge/ChatGPT%20%C2%B7%20Codex-compatible-10A37F?style=for-the-badge" alt="ChatGPT and Codex compatible">
  <img src="https://img.shields.io/badge/license-MIT-F3F2EE?style=for-the-badge" alt="MIT licence">
</p>

<p align="center">
  <b>Give it to Claude, ChatGPT or Codex. Ask for a Morph presentation.<br>
  Get a <code>.pptx</code> with real 3D, camera moves and choreographed transitions - checked frame by frame against PowerPoint.</b>
</p>

<br>

| Poster + 3D hero | Product launch |
|---|---|
| ![Saturn](docs/saturn.gif) | ![HALO](docs/halo.gif) |
| `examples/saturn.py` - a planet drives in, the title shrinks into the corner, letters become windows | `examples/halo.py` - a 3D phone with your screenshot, camera dive, the card steps out of the screen |
| **Data story** | **Editorial / photo** |
| ![Annual report](docs/annual.gif) | ![Journey](docs/journey.gif) |
| `examples/annual.py` - bars grow, the record bar becomes the page, a rolling counter | `examples/journey.py` - a photo opens from a circle, Ken Burns, a camera travels the route |

<p align="center"><sub>Unedited video exports from PowerPoint for Mac (File → Export → MP4) of decks the skill generated.
Run any example to get the <code>.pptx</code> and play it yourself.</sub></p>

## Quick start

1. **Install** - Claude (claude.ai / desktop): download [`morph-deck.skill`](morph-deck.skill?raw=true) and add it
   under *Settings → Capabilities → Skills*. Claude Code: copy `morph-deck/` to `~/.claude/skills/`.
   ChatGPT / Codex: upload the folder as a skill (`~/.codex/skills/` for Codex).
2. **Ask** - *"Make a Morph presentation launching our app, dark and cinematic, with the phone in 3D."*
3. **Present** - open the `.pptx` in PowerPoint (Microsoft 365 / 2019+, Windows or Mac) and press play.

## Why this exists

Ask any model for "a presentation with Morph" and you get slides that slide. Morph only looks
premium when every object has a planned path, copy never collides mid-transition, one hero leads
each move and 3D objects actually turn. That is choreography, and PowerPoint gives you no timeline
to do it. This skill brings:

- **morphkit** - a Python engine that writes Morph-ready `.pptx`: stable `!!` pairing, hidden
  "ghost" positions for everything that enters or leaves, global z-order, cameras (zoom/pan a whole
  composition), staggers and beats (Morph has no delays - these split a moment into chained
  slides), masks, rolling counters, knock-out lettering, charts built from morphable shapes.
- **Real 3D** - procedural planets, a phone with your own screenshot, cans, bottles, or any `.glb`.
  Morph rotates them in true 3D.
- **A choreography linter** - simulates every transition with PowerPoint's measured easing and
  flags what designers would wince at: two texts overlapping at 35 % of a Morph, large objects
  fading in place, letters cross-fading, lines collapsing into blobs, 3D ghosts on canvas.
- **A motion preview** - contact sheets of every transition (and an MP4) rendered with real fonts,
  so the agent can *see* its work before you do.
- **Measured PowerPoint facts** - easing curve, fade windows, text metrics, what morphs cleanly and
  what breaks; all from frame-by-frame analysis of PowerPoint's own video export.
- **morphify** - add Morph to an existing deck (pairs pictures, text and shapes across slides).
- Embedded open-licence fonts (Anton, Inter, Inter Display, Instrument Serif, Space Grotesk, Poppins).

## Requirements

The skill runs Python 3.10+ in the agent's sandbox (Claude and ChatGPT have it built in):

```bash
pip install python-pptx lxml numpy pillow fonttools      # ffmpeg optional for preview videos
```

The folder follows the open Agent Skills layout (`SKILL.md` + `scripts/` + `references/`), so any
agent that reads skills can use it.

## Prompts that work

> "Make a Morph presentation launching our budgeting app, dark and cinematic, with the phone in 3D.
> Here is the app screenshot."

> "Turn this deck into a Morph film" *(attach .pptx)*

> "Annual report in Swiss style, 10 slides, with Morph - numbers below."

The agent storyboards, builds with morphkit, lints until clean, checks the motion previews and
hands you the `.pptx`. Present it in PowerPoint for Microsoft 365 / 2019+ (Windows, Mac),
iPad or iPhone. PowerPoint for the web plays Morph but shows 3D models as pictures. Keynote and
Google Slides do not support Morph - export a video for those audiences.

## Write decks yourself

```python
import sys; sys.path.insert(0, "morph-deck/scripts")
from morphkit import *

deck = Deck("poster")
SAT = planet("saturn")
deck.slide().add(stage(full=True))
deck.slide(dur=2.0).add(
    stage(),
    text("title", "SATURN", centered_x("SATURN", "Anton", 300), cap=230, size=300, color="accent",
         enter=rise(760)),
    model("saturn", SAT, 960, 700, 1300, rot=(12, 0, -8), enter=path(dx=-1950, drot=(0, 0, -40))),
)
deck.slide(dur=1.9).add(
    stage(),
    text("title", "SATURN", 96, cap=150, size=112, color="accent"),
    text("body", "The sixth planet from the Sun.", 96, 436, w=500, size=16, color="muted"),
    model("saturn", SAT, 1580, 720, 1700, rot=(62, 0, -20)),
).stagger("body")                       # the planet and title move first, the copy follows
build(deck, "saturn.pptx")              # lint report + .pptx + saturn_preview/*.jpg
```

Docs: [`SKILL.md`](morph-deck/SKILL.md) · [choreography](morph-deck/references/choreography.md) ·
[API](morph-deck/references/api.md) · [3D](morph-deck/references/3d.md) ·
[PowerPoint facts](morph-deck/references/powerpoint-facts.md)

## Licence

Code: MIT. Bundled fonts: SIL Open Font License 1.1 (licence files in `morph-deck/assets/fonts`).
Example content is fictional.
