"""morphkit - choreographed PowerPoint Morph decks.

    from morphkit import *
    deck = Deck("poster")
    s = deck.slide()
    s.add(stage(full=True))
    s = deck.slide(dur=2.0)
    s.add(stage(), text("title", "SATURN", 120, cap=230, size=300, font="Anton", color="accent"),
          model("planet", planet("saturn"), 960, 700, 1300, rot=(12, 0, -8), enter=off("left")))
    build(deck, "out/saturn.pptx")          # lint + pptx + motion preview
"""
from . import three
from .core import (H, W, Deck, Theme, THEMES, blob, fade, roll, fly_past, glow, image, knockout, lift, model, off, path, point, right,
                   polyline, rise, scale, shape, sink, slide_from, text)
from .fonts import FAMILIES, box_top_for_cap, cap_height_px, fit_size, measure, register_font, wrap
from .patterns import (bars, centered_x, corner_stripes, eq_bars, label, line_chart, odometer, ring_progress, stage, sweep, window_mask,
                       vertical)
from .three import Model, bottle, can, from_file, orb, phone, planet, ring_torus


def build(deck, path, preview_dir=None, video=False, strict=False, width=480, preview=True):
    """Lint, write the .pptx and render the motion contact sheets. Returns the lint report text."""
    from pathlib import Path

    from .core import resolve
    from .lint import report
    from .preview import contact_sheets, overview
    from .preview import video as _video
    slides = resolve(deck)
    rep, errors, warns = report(deck, slides)
    print(rep)
    if errors and strict:
        raise SystemExit("lint errors - fix them before writing the deck")
    deck.save(path)
    print("wrote", path)
    import os
    if not preview or os.environ.get("MORPHKIT_NO_PREVIEW"):
        return rep
    pdir = Path(preview_dir or Path(path).with_suffix("").as_posix() + "_preview")
    files = contact_sheets(deck, pdir, width=width, slides=resolve(deck))
    ov = overview(deck, pdir / "overview.jpg", slides=resolve(deck))
    print("preview:", ov, f"+ {len(files)} transition strips in {pdir}")
    if video:
        print("video:", _video(deck, pdir / "motion.mp4", slides=resolve(deck)))
    return rep


__all__ = [n for n in dir() if not n.startswith("_")]
