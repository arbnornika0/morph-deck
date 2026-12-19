"""
Choreography building blocks taken from professional Morph decks. Each returns elements (or lists of
elements) with ids and paths already set; put the same call on consecutive slides to keep them alive,
change the arguments to move them.
"""
from __future__ import annotations

import math
import random

from . import fonts as F
from .core import (H, W, fade, lift, off, point, rise, shape, text)

CARD = (28, 28, W - 56, H - 56)


def stage(fill="surface", margin=28, radius=22, full=False, gradient=None, id="stage"):
    """The 'card on a coloured frame' look: slide background = frame colour, this = the card.
    full=True makes it full-bleed (use on the opening slide: the card 'lands' when the frame appears)."""
    if full:
        return shape(id, 0, 0, W, H, fill, kind="rect", gradient=gradient, z=1)
    return shape(id, margin, margin, W - 2 * margin, H - 2 * margin, fill, kind="round" if radius else "rect",
                 radius=radius, gradient=gradient, z=1)


def label(id, txt, x, y, *, size=11, color="muted", font=None, spacing=3.0, bold=True, align="left", w=None, z=45,
          enter=None, exit=None):
    """Small caps-style label (kickers, lockups, footers)."""
    return text(id, txt, x, y, size=size, color=color, font=font, bold=bold, spacing=spacing, align=align, w=w, z=z,
                enter=enter if enter is not None else rise(70), exit=exit if exit is not None else lift(70))


def centered_x(txt, font, size, bold=False, spacing=0.0, cx=W / 2):
    return cx - F.measure(txt, font, size, bold, False, spacing) / 2


def eq_bars(prefix="eq", x=96, base=H - 28, color="accent", n=7, seed=3, heights=(90, 320), z=12):
    """Equaliser bars standing on a baseline. They grow out of the baseline on entry and sink on exit."""
    rnd = random.Random(seed)
    out, cx = [], x
    for i in range(n):
        w = rnd.choice([10, 12, 16, 22, 28, 34, 52])
        h = rnd.uniform(*heights)
        out.append(shape(f"{prefix}{i}", cx, base - h, w, h, color, z=z, enter={"dy": h + 30}, exit={"dy": h + 30}))
        cx += w + 14
    return out


def corner_stripes(prefix="st", corner="tr", color="accent", n=4, width=26, gap=46, start=64, card=CARD, z=12):
    """Diagonal stripes cut by a card corner. They fan in from beyond the corner. Make the slide background
    the same colour as the stripes so the part beyond the card is invisible."""
    x0, y0, cw, ch = card
    cx = x0 + cw if corner in ("tr", "br") else x0
    cy = y0 if corner in ("tr", "tl") else y0 + ch
    ux = -1 if corner in ("tr", "br") else 1
    uy = 1 if corner in ("tr", "tl") else -1
    k = math.sqrt(0.5)
    rot = 45 if (ux * uy) < 0 else 315
    out = []
    for i in range(n):
        d = start + gap * i
        mx, my = cx + ux * k * d, cy + uy * k * d
        L = 2.4 * (start + gap * n)
        travel = 300 + 70 * i
        mv = {"dx": -ux * k * travel, "dy": -uy * k * travel}
        out.append(shape(f"{prefix}{i}", mx - L / 2, my - width / 2, L, width, color, rotation=rot, z=z,
                         enter=mv, exit=mv))
    return out


def sweep(prefix="sw", side="left", color="accent", n=5, seed=7, z=48):
    """Transit-only accent: vertical bars that exist only DURING a transition. Put sweep(side='left') on
    slide A and sweep(side='right') on slide B: the bars cross the screen while A turns into B."""
    rnd = random.Random(seed)
    out = []
    for i in range(n):
        w = rnd.choice([18, 30, 60, 120, 14])
        lag = 120 + i * 140 + rnd.uniform(0, 80)
        x = -w - lag if side == "left" else W + lag
        out.append(shape(f"{prefix}{i}", x, -20, w, H + 40, color, z=z, enter=fade(), exit=fade()))
    return out


def vertical(id, txt, cx, cy=None, *, size=130, font=None, color="accent", bottom=H - 28, z=32, enter=None, exit=None):
    """Big rotated name reading bottom-to-top. cy=None sits it on `bottom`."""
    fam = font
    return _vertical(id, txt, cx, cy, size, fam, color, bottom, z, enter, exit)


def _vertical(id, txt, cx, cy, size, fam, color, bottom, z, enter, exit):
    e = text(id, txt, 0, 0, size=size, font=fam, color=color, rotation=270, align="center", valign="middle", z=z,
             enter=enter if enter is not None else {"dy": 700}, exit=exit if exit is not None else {"dy": 1100})
    e["_vertical"] = (cx, cy, bottom)
    return e


def place_vertical(e, theme):
    """Called by the resolver hook: centre the rotated box on (cx, cy)."""
    fam = e["font"] or theme.display
    w = F.measure(e["text"], fam, e["size"]) + 30
    h = F.line_height(fam, e["size"]) * 0.9
    cx, cy, bottom = e.pop("_vertical")
    if cy is None:
        cy = bottom - w / 2 - 10
    e.update(x=cx - w / 2, y=cy - h / 2, w=w, h=h, font=fam, wrap=False)
    return e


def bars(prefix, values, x, y, w, h, color="accent", gap=0.35, vmax=None, labels=None, label_color="muted",
         radius=0.0, z=14, font=None):
    """Vertical bar chart from shapes (charts never morph; shapes do). Bars grow out of the baseline."""
    n = len(values)
    vmax = vmax or max(values)
    bw = w / (n + (n - 1) * gap)
    out = []
    for i, v in enumerate(values):
        bh = max(2, h * v / vmax)
        bx = x + i * bw * (1 + gap)
        out.append(shape(f"{prefix}{i}", bx, y + h - bh, bw, bh, color, kind="round" if radius else "rect",
                         radius=radius, z=z, enter=point(bx + bw / 2, y + h), exit=point(bx + bw / 2, y + h)))
        if labels:
            out.append(text(f"{prefix}l{i}", str(labels[i]), bx, y + h + 14, w=bw, size=12, color=label_color,
                            align="center", font=font, z=z + 1, enter=rise(40), exit=off("bottom")))
    return out


def line_chart(id, values, x, y, w, h, color="accent", width=5, vmin=None, vmax=None, z=15, enter=None, exit=None):
    """Polyline chart in a fixed box (x, y, w, h): keep the box and the number of values the same on every
    slide and the line morphs point by point (flat -> rising draws itself in)."""
    vmin = min(values) if vmin is None else vmin
    vmax = max(values) if vmax is None else vmax
    n = len(values)
    pts = [(w * i / (n - 1), h - h * (v - vmin) / max(1e-9, vmax - vmin)) for i, v in enumerate(values)]
    cmds = [("M", pts[0])] + [("L", p) for p in pts[1:]]
    return shape(id, x, y, w, h, None, kind="path", cmds=cmds, stroke=(color, width), z=z,
                 enter=enter or fade(), exit=exit or fade())


def ring_progress(prefix, cx, cy, r, frac, color="accent", track="muted", n=48, dot=None, z=14):
    """Progress ring made of n ticks (arc adjustments morph badly in PowerPoint; ticks recolour cleanly)."""
    out = []
    dot = dot or max(4, 2 * math.pi * r / n * 0.55)
    for i in range(n):
        a = -math.pi / 2 + 2 * math.pi * i / n
        on = i < round(frac * n)
        out.append(shape(f"{prefix}{i}", cx + r * math.cos(a) - dot / 2, cy + r * math.sin(a) - dot / 2, dot, dot,
                         color if on else track, kind="ellipse", opacity=1.0 if on else 0.35, z=z,
                         enter=point(cx, cy), exit=point(cx, cy)))
    return out


def window_mask(id, x, y, w, h, holes, fill="bg", z=36, enter=None, exit=None):
    """A solid rectangle with rectangular windows cut out (holes: list of (x, y, w, h) in canvas px).
    Paint it in the colour behind it: anything below it is only visible through the windows."""
    cmds = [("M", (0, 0)), ("L", (w, 0)), ("L", (w, h)), ("L", (0, h)), ("Z",)]
    for hx, hy, hw, hh in holes:
        lx, ly = hx - x, hy - y
        cmds += [("M", (lx, ly)), ("L", (lx, ly + hh)), ("L", (lx + hw, ly + hh)), ("L", (lx + hw, ly)), ("Z",)]
    return shape(id, x, y, w, h, fill, kind="path", cmds=cmds, z=z, enter=enter or fade(), exit=exit or fade())


def odometer(prefix, value, x, cap, size=200, font=None, color="text", bg="bg", align="left", z=3):
    """Rolling counter: every digit is a column '0..9' seen through a window mask, so changing `value` between
    slides rolls the digits like a mechanical counter (they also spin in on entry and spin out on exit).
    Keep `prefix` and the number of characters the same on every slide where it rolls.
    On entry the digits count up into place; on exit the number lifts out of its window (no false values).
    The mask is painted in `bg` (the colour behind the number) and sits at z=z+1: keep everything else on
    those slides at a higher z (the default for text and shapes is) so only the digit columns are masked."""
    fam = font
    s = str(value)
    if fam is None:
        raise ValueError("odometer needs font=...")
    LS = 1.6                                   # generous pitch: neighbouring digits stay outside the window
    lh = F.line_height(fam, size, LS)
    cap_h = F.cap_height_px(fam, size)
    digit_w = max(F.measure(str(d), fam, size) for d in range(10))
    widths = [digit_w if c.isdigit() else F.measure(c, fam, size) for c in s]
    total = sum(widths)
    x0 = x if align == "left" else x - total / 2 if align == "center" else x - total
    top = F.box_top_for_cap(cap, fam, size, LS)
    win_top = cap - 0.08 * cap_h
    win_h = cap_h * 1.16
    els, holes, cx = [], [], x0
    for i, (c, cw) in enumerate(zip(s, widths)):
        if c.isdigit():
            d = int(c)
            col = "\n".join(str(k) for k in range(10))
            els.append(text(f"{prefix}d{i}", col, cx, top - d * lh, w=cw + 4, size=size, font=fam, color=color,
                            align="center", z=z, ls=LS, enter={"dy": 4 * lh, "opacity": 0},
                            exit={"dy": -0.5 * lh, "opacity": 0}, role="masked"))
            holes.append((cx - 2, win_top, cw + 4, win_h))
        else:
            els.append(text(f"{prefix}c{i}", c, cx, top, size=size, font=fam, color=color, z=z, ls=LS,
                            enter={"dy": 4 * lh, "opacity": 0}, exit={"dy": -0.5 * lh, "opacity": 0}, role="masked"))
            holes.append((cx - 2, win_top, cw + 4, win_h))
        cx += cw
    band = 10 * lh
    stay = {"dx": 0}
    els.append(window_mask(f"{prefix}mask", x0 - 20, win_top - band, total + 40, win_h + 2 * band, holes, bg, z=z + 1,
                           enter=stay, exit=stay))
    return els
