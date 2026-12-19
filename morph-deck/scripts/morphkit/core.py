"""
morphkit core: elements with stable ids, motion paths, slides with cameras, and the .pptx writer.

Canvas: 1920 x 1080 px (16:9). 1 pt = 2 px. Every element has an `id`; the same id on two
neighbouring slides is the same object and Morph animates it. Objects that exist on only one side
get an explicit path (enter / exit) and are parked off the canvas, so nothing ever just fades in place.
"""
from __future__ import annotations

import copy
import io
import math
from pathlib import Path

from lxml import etree

from . import fonts as F
from . import ooxml as X
from .three import Model, model_xml, creation_guid, REL_MODEL3D

W, H = 1920, 1080

# --------------------------------------------------------------------------- themes
THEMES = {
    # palette tokens: bg, surface, text, muted, accent, accent2, ink (text on accent)
    "poster": dict(colors=dict(bg="#3D55FF", surface="#0B0B10", text="#F3F2EE", muted="#9C9CA8", accent="#3D55FF",
                               accent2="#F3F2EE", ink="#0B0B10"), display="Anton", body="Poppins"),
    "noir": dict(colors=dict(bg="#0A0A0A", surface="#141414", text="#F5F5F2", muted="#8E8E8A", accent="#FF3B2F",
                             accent2="#F5F5F2", ink="#0A0A0A"), display="Anton", body="Inter"),
    "editorial": dict(colors=dict(bg="#F1ECE3", surface="#E6DFD3", text="#141210", muted="#6F6A62", accent="#B5401A",
                                  accent2="#1F3A5F", ink="#F1ECE3"), display="Instrument Serif", body="Inter"),
    "swiss": dict(colors=dict(bg="#F4F4F1", surface="#FFFFFF", text="#0E0E0E", muted="#6B6B6B", accent="#D40511",
                              accent2="#0E0E0E", ink="#FFFFFF"), display="Inter Display", body="Inter"),
    "midnight": dict(colors=dict(bg="#070B1A", surface="#0F1630", text="#EEF2FF", muted="#8A93B5", accent="#5BE7FF",
                                 accent2="#8B5CFF", ink="#070B1A"), display="Inter Display", body="Inter"),
    "luxe": dict(colors=dict(bg="#0B0A08", surface="#16140F", text="#F4EEDF", muted="#9A9283", accent="#C9A45C",
                             accent2="#F4EEDF", ink="#0B0A08"), display="Instrument Serif", body="Inter"),
    "tech": dict(colors=dict(bg="#0C0D10", surface="#15171C", text="#ECEDEE", muted="#8B8F98", accent="#C6FF3D",
                             accent2="#5B8CFF", ink="#0C0D10"), display="Space Grotesk", body="Inter"),
}


class Theme:
    def __init__(self, name="poster", **over):
        base = copy.deepcopy(THEMES[name])
        cols = base["colors"]
        cols.update(over.pop("colors", {}))
        base.update(over)
        self.name = name
        self.colors = cols
        self.display = base["display"]
        self.body = base["body"]

    def color(self, c):
        if c is None:
            return None
        if isinstance(c, str) and c.startswith("#"):
            return c
        if c in self.colors:
            return self.colors[c]
        raise KeyError(f"unknown colour token '{c}' (tokens: {sorted(self.colors)}; or pass '#RRGGBB')")


# --------------------------------------------------------------------------- motion specs
def fade():
    """Fade in place. Fine for small accents; large objects should move (lint warns)."""
    return {"opacity": 0}


def rise(d=90):
    """Enter: come up from d px below while fading in. As exit: go down while fading (use lift for up)."""
    return {"dy": d, "opacity": 0}


def lift(d=90):
    return {"dy": -d, "opacity": 0}


def roll(height, gap=None):
    """Conveyor for copy changes in the same place: (enter, exit) for new/old text.
    Old text lifts by `height + gap` while the new text rises by the same distance, so the two never overlap
    at any moment of the Morph (separation stays constant). height = the taller text block in px."""
    d = height + (gap if gap is not None else max(24, 0.35 * height))
    return {"dy": d, "opacity": 0}, {"dy": -d, "opacity": 0}


def sink(d=420):
    return {"dy": d, "opacity": 0}


def slide_from(side, d=None, fade=False):
    """Move off the canvas on `side` ('left','right','top','bottom'). d=None -> fully off-canvas."""
    s = {"off": side}
    if d is not None:
        s = {"dx": {"left": -d, "right": d}.get(side, 0), "dy": {"top": -d, "bottom": d}.get(side, 0)}
    if fade:
        s["opacity"] = 0
    return s


off = slide_from


def point(x, y):
    """Shrink to / grow from a point (circles blooming, bars growing from a baseline...)."""
    return {"point": (x, y)}


def scale(k, opacity=None):
    s = {"scale": k}
    if opacity is not None:
        s["opacity"] = opacity
    return s


def fly_past(dx=2400, dy=-1400, k=2.2, drot=(10, 60, -30)):
    """3D hero leaves by flying past the camera (grows while leaving)."""
    return {"dx": dx, "dy": dy, "scale": k, "drot": drot}


def path(**kw):
    """Free combination: dx, dy, scale, drot, opacity, rot, x, y, w, h, size, color ..."""
    return dict(kw)


# --------------------------------------------------------------------------- elements
def _el(kind, id, z, enter, exit, **props):
    e = dict(kind=kind, id=id, z=z, enter=enter, exit=exit)
    e.update(props)
    return e


def text(id, text, x, y=None, *, cap=None, w=None, h=None, size=24, font=None, color="text", bold=False,
         italic=False, align="left", valign="top", ls=1.0, spacing=0.0, rotation=0.0, opacity=1.0, wrap=None,
         hl=None, outline=None, rx=0.0, ry=0.0, z=20, enter=None, exit=None, role=None):
    """Text box. Give `cap` instead of `y` to put the top of the capitals exactly at that pixel.
    w=None -> measured single line. Wrap is on when w is given and the text is longer than w.
    Inline emphasis: wrap words in ** and set hl='accent' to colour them.
    outline=(colour, width_px) draws hollow letters (set color=None for outline only)."""
    return _el("text", id, z, enter, exit, text=text, x=x, y=y, cap=cap, w=w, h=h, size=size, font=font,
               color=color, bold=bold, italic=italic, align=align, valign=valign, ls=ls, spacing=spacing,
               rotation=rotation, opacity=opacity, wrap=wrap, hl=hl, outline=outline, rx=rx, ry=ry, role=role)


def shape(id, x, y, w, h, fill="accent", *, kind="rect", radius=0.0, stroke=None, gradient=None, opacity=1.0,
          rotation=0.0, rx=0.0, ry=0.0, glow=None, shadow=None, soft=None, cmds=None, z=10, enter=None, exit=None,
          role=None):
    """kind: rect | round | pill | ellipse | path (cmds in px relative to the box).
    rx / ry: 3D tilt of the flat shape in degrees (card flips; Morph animates it with perspective)."""
    return _el("shape", id, z, enter, exit, x=x, y=y, w=w, h=h, fill=fill, shape=kind, radius=radius, stroke=stroke,
               gradient=gradient, opacity=opacity, rotation=rotation, rx=rx, ry=ry, glow=glow, shadow=shadow,
               soft=soft, cmds=cmds, role=role, _pw=w, _ph=h)


def polyline(id, points, color="text", width=4, z=15, enter=None, exit=None, closed=False, fill=None):
    """A line through points (px). Morphs point-by-point when the count stays the same (line charts)."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    x0, y0 = min(xs) - width, min(ys) - width
    w, h = max(xs) - x0 + width, max(ys) - y0 + width
    cmds = [("M", (points[0][0] - x0, points[0][1] - y0))] + [("L", (p[0] - x0, p[1] - y0)) for p in points[1:]]
    if closed:
        cmds.append(("Z",))
    return shape(id, x0, y0, max(w, 1), max(h, 1), fill=fill, kind="path", cmds=cmds, stroke=(color, width), z=z,
                 enter=enter, exit=exit)


def blob(id, cx, cy, r, fill="accent", seed=0, wobble=0.22, n=8, z=10, enter=None, exit=None, **kw):
    """Organic closed shape with a fixed number of points: two blobs with the same n morph smoothly."""
    import random
    rnd = random.Random(seed)
    pts = []
    for i in range(n):
        a = 2 * math.pi * i / n
        rr = r * (1 + wobble * (rnd.random() * 2 - 1))
        pts.append((r * 1.3 + rr * math.cos(a), r * 1.3 + rr * math.sin(a)))
    cmds = [("M", pts[0])]
    for i in range(n):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        cmds.append(("C", c1, c2, p2))
    cmds.append(("Z",))
    s = 2.6 * r
    return shape(id, cx - s / 2, cy - s / 2, s, s, fill=fill, kind="path", cmds=cmds, z=z, enter=enter, exit=exit, **kw)


def glow(id, cx, cy, r, color="accent", alpha=0.55, z=2, enter=None, exit=None):
    """Soft light: a radial gradient disc fading to transparent (better than soft edges)."""
    return shape(id, cx - r, cy - r, 2 * r, 2 * r, color, kind="ellipse", z=z,
                 gradient={"radial": True, "stops": [(0, color, alpha), (0.55, color, alpha * 0.35), (1, color, 0.0)]},
                 enter=enter if enter is not None else point(cx, cy), exit=exit if exit is not None else point(cx, cy))


def right(x_right, txt, font, size, bold=False, spacing=0.0):
    """x for a single line of text so that it ends exactly at x_right."""
    return x_right - F.measure(txt, font, size, bold, False, spacing)


def model(id, asset: Model, cx, cy, width, rot=(0, 0, 0), z=30, enter=None, exit=None):
    """Real 3D model (rotates under Morph). width = visible width in px. rot = (x, y, z) degrees.
    enter/exit are REQUIRED unless the model is on both neighbouring slides: models cannot fade."""
    return _el("model", id, z, enter, exit, asset=asset, cx=cx, cy=cy, d=width, rot=tuple(rot))


def knockout(id, x, y, w, h, word, *, font=None, size=None, fill="accent", radius=0.0, text_dy=0.0, spacing=0.0,
             z=60, enter=None, exit=None, opacity=1.0):
    """Solid panel with `word` cut out of it: whatever is behind (a 3D model, a photo) shows through the letters."""
    return _el("knockout", id, z, enter, exit, x=x, y=y, w=w, h=h, word=word, font=font, size=size, fill=fill,
               radius=radius, text_dy=text_dy, spacing=spacing, opacity=opacity)


def image(id, src, x, y, w, h, *, crop=None, zoom=1.0, focus=(0.5, 0.5), radius=0.0, opacity=1.0, rotation=0.0,
          z=5, enter=None, exit=None):
    """Picture. Ken-Burns by changing zoom/focus between slides (Morph animates the crop window).
    crop=(l,t,r,b) fractions overrides zoom/focus."""
    return _el("image", id, z, enter, exit, src=str(src), x=x, y=y, w=w, h=h, crop=crop, zoom=zoom, focus=focus,
               radius=radius, opacity=opacity, rotation=rotation)


# --------------------------------------------------------------------------- slides & deck
class Slide:
    def __init__(self, deck, dur=1.6, auto=None, mode="objects", notes=None, bg=None, transition="morph"):
        self.deck, self.dur, self.auto, self.mode, self.notes, self.bg = deck, dur, auto, mode, notes, bg
        self.transition = transition
        self.els = []
        self.cam = None
        self.later = None

    def add(self, *els):
        for e in els:
            if isinstance(e, (list, tuple)):
                self.add(*e)
            elif e is not None:
                self.els.append(copy.copy(e))
        return self

    def stagger(self, *ids, dur=0.9):
        """Delay: the elements whose id equals or starts with one of `ids` arrive in a second Morph
        (`dur` seconds) that starts on its own right after the first one. Morph has no per-object delay;
        this is how you get one: the hero moves first, the copy follows - no mid-air collisions."""
        self.later = (ids, dur)
        return self

    def camera(self, center=(W / 2, H / 2), zoom=1.0):
        """View the slide's world through a camera: the world point `center` lands in the middle of the
        screen, magnified `zoom` times. Elements with hud=True stay put. Same world + different cameras
        on consecutive slides = Prezi-style zooms and pans."""
        self.cam = (center, zoom)
        return self


class Deck:
    def __init__(self, theme="poster", title="Deck", **theme_over):
        self.theme = theme if isinstance(theme, Theme) else Theme(theme, **theme_over)
        self.title = title
        self.slides: list[Slide] = []

    def slide(self, dur=1.6, auto=None, mode="objects", notes=None, bg=None, transition="morph"):
        """dur: Morph duration INTO this slide (s). auto: seconds after the transition before the next slide
        starts on its own (beats of one click). mode: objects (default) | words | chars."""
        s = Slide(self, dur, auto, mode, notes, bg, transition)
        self.slides.append(s)
        return s

    def beat(self, drop=(), dur=0.6, add=(), notes=None):
        """A one-click beat: copies the previous slide minus `drop` (ids or id prefixes), auto-advances.
        Use it to clear copy BEFORE new copy arrives in the same place (no cross-fades)."""
        prev = self.slides[-1]
        s = self.slide(dur=dur, auto=0, notes=notes)
        keep = [e for e in prev.els if not any(e["id"] == d or e["id"].startswith(d) for d in drop)]
        s.add(*keep, *add)
        s.cam = prev.cam
        return s

    # -- resolution ------------------------------------------------------------
    def resolved(self):
        return resolve(self)

    def save(self, path, embed=True):
        slides = resolve(self)
        write_pptx(self, slides, path, embed)
        return slides


# --------------------------------------------------------------------------- geometry helpers
def text_geometry(e, theme):
    fam = e["font"] or (theme.display if e["size"] >= 30 else theme.body)     # headlines get the display face
    lines = None
    if e["w"] is None:
        lines = e["text"].split("\n")
        w = max(F.measure(l, fam, e["size"], e["bold"], e["italic"], e["spacing"]) for l in lines) + 2
    else:
        w = e["w"]
    wrap = e["wrap"]
    if wrap is None:
        wrap = e["w"] is not None and any(
            F.measure(l, fam, e["size"], e["bold"], e["italic"], e["spacing"]) > w * 0.99 for l in e["text"].split("\n"))
    lines = F.wrap(e["text"].replace("**", ""), fam, e["size"], w, e["bold"], e["italic"], e["spacing"]) if wrap \
        else e["text"].replace("**", "").split("\n")
    lh = F.line_height(fam, e["size"], e["ls"])
    h = e["h"] if e["h"] is not None else lh * len(lines)
    y = e["y"]
    if e["cap"] is not None:
        y = F.box_top_for_cap(e["cap"], fam, e["size"], e["ls"], e["bold"], e["italic"])
    if y is None:
        y = 0
    return dict(x=e["x"], y=y, w=w, h=h, wrap=wrap, lines=lines, family=fam)


def bbox(e, theme=None):
    k = e["kind"]
    if k == "model":
        return e["asset"].visible_box(e["cx"], e["cy"], e["d"], e["rot"])
    if k == "text":
        return (e["x"], e["y"], e["x"] + e["w"], e["y"] + e["h"])
    return (e["x"], e["y"], e["x"] + e["w"], e["y"] + e["h"])


def _rot_box(b, deg):
    if not deg:
        return b
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    hw, hh = (b[2] - b[0]) / 2, (b[3] - b[1]) / 2
    c, s = abs(math.cos(math.radians(deg))), abs(math.sin(math.radians(deg)))
    return (cx - hw * c - hh * s, cy - hw * s - hh * c, cx + hw * c + hh * s, cy + hw * s + hh * c)


def screen_box(e, theme=None):
    b = bbox(e, theme)
    return _rot_box(b, e.get("rotation", 0)) if e["kind"] != "model" else b


def offcanvas(b, margin=0):
    return b[2] <= -margin or b[0] >= W + margin or b[3] <= -margin or b[1] >= H + margin


# --------------------------------------------------------------------------- resolve: camera + ghosts
def _apply_camera(e, center, zoom):
    e = dict(e)
    if e.get("hud"):
        return e
    cx, cy = center

    def tx(x):
        return W / 2 + zoom * (x - cx)

    def ty(y):
        return H / 2 + zoom * (y - cy)
    if e["kind"] == "model":
        e["cx"], e["cy"], e["d"] = tx(e["cx"]), ty(e["cy"]), e["d"] * zoom
        return e
    e["x"], e["y"] = tx(e["x"]), ty(e["y"])
    for k in ("w", "h"):
        if e.get(k) is not None:
            e[k] = e[k] * zoom
    if e["kind"] == "text":
        e["size"] = e["size"] * zoom
        e["spacing"] = e["spacing"] * zoom
    if e["kind"] == "shape":
        e["radius"] = e["radius"] * zoom
        if e.get("stroke"):
            e["stroke"] = (e["stroke"][0], e["stroke"][1] * zoom)
        if e.get("glow"):
            g = list(e["glow"])
            g[0] *= zoom
            e["glow"] = tuple(g)
    return e


def _finalize(e, theme):
    """Fill in computed geometry (text boxes, knockout sizes)."""
    e = dict(e)
    if e["kind"] == "text" and "_vertical" in e:
        from .patterns import place_vertical
        e = place_vertical(e, theme)
        e["cap"] = None
        e["_lines"] = [e["text"]]
        return e
    if e["kind"] == "text":
        g = text_geometry(e, theme)
        e.update(x=g["x"], y=g["y"], w=g["w"], h=g["h"], wrap=g["wrap"], _lines=g["lines"], font=g["family"])
        e["cap"] = None
    elif e["kind"] == "knockout":
        e["font"] = e["font"] or theme.display
        if not e["size"]:
            e["size"] = F.fit_size(e["word"], e["font"], e["w"] * 0.9, spacing_pt=e["spacing"])
        e["_design"] = dict(w=e["w"], h=e["h"], size=e["size"], text_dy=e["text_dy"], radius=e["radius"],
                            spacing=e["spacing"], word=e["word"], font=e["font"])
    return e


def _apply_spec(e, spec):
    g = dict(e)
    g["_ghost"] = True
    for k, v in spec.items():
        if k == "dx":
            if g["kind"] == "model":
                g["cx"] += v
            else:
                g["x"] += v
        elif k == "dy":
            if g["kind"] == "model":
                g["cy"] += v
            else:
                g["y"] += v
        elif k == "scale":
            if g["kind"] == "model":
                g["d"] *= v
            else:
                cx, cy = g["x"] + g["w"] / 2, g["y"] + g["h"] / 2
                g["w"] *= v
                g["h"] *= v
                g["x"], g["y"] = cx - g["w"] / 2, cy - g["h"] / 2
                if g["kind"] == "text":
                    g["size"] = max(1, g["size"] * v)
                    g["spacing"] = g.get("spacing", 0) * v
        elif k == "point":
            px, py = v
            if g["kind"] == "model":
                g["cx"], g["cy"], g["d"] = px, py, max(1, g["d"] * 0.01)
            else:
                g["x"], g["y"], g["w"], g["h"] = px - 1, py - 1, 2, 2
                if g["kind"] == "text":
                    g["size"] = 1
                    g["spacing"] = 0
                    g.setdefault("opacity", 1)
                    if "opacity" not in spec:
                        g["opacity"] = 0
                if g.get("stroke"):
                    g["stroke"] = (g["stroke"][0], 0.5)
        elif k == "drot":
            g["rot"] = tuple(a + b for a, b in zip(g["rot"], v))
        elif k == "off":
            continue
        else:
            g[k] = v
    if "off" in spec:
        b = screen_box(g)
        m = 40
        side = spec["off"]
        dx = {"left": -b[2] - m, "right": W - b[0] + m}.get(side, 0)
        dy = {"top": -b[3] - m, "bottom": H - b[1] + m}.get(side, 0)
        if g["kind"] == "model":
            g["cx"] += dx
            g["cy"] += dy
        else:
            g["x"] += dx
            g["y"] += dy
    return g


def default_enter(e):
    if e.get("role") == "proxy":          # proxies swap in place, invisibly
        return fade()
    if e["kind"] == "text":
        return rise(70)
    if e["kind"] == "model":
        return None
    return fade()


def default_exit(e):
    """Copy leaves upwards (the reading direction keeps flowing: old goes up, new comes from below)."""
    if e["kind"] == "text":
        return lift(70)
    return default_enter(e)


def resolve(deck: Deck):
    """Returns a list of slides (dicts) where every id that appears on a slide also appears on its
    neighbours (ghosts parked on their enter/exit path), in global z order."""
    th = deck.theme
    raw = []
    expanded = []
    for s in deck.slides:
        if s.later:
            ids, d2 = s.later
            first = Slide(deck, s.dur, 0, s.mode, None, s.bg, s.transition)
            first.els = [e for e in s.els if not any(e["id"] == p or e["id"].startswith(p) for p in ids)]
            first.cam = s.cam
            second = Slide(deck, d2, s.auto, s.mode, s.notes, s.bg, s.transition)
            second.els, second.cam = s.els, s.cam
            expanded += [first, second]
        else:
            expanded.append(s)
    for s in expanded:
        els = []
        for e in s.els:
            e = _finalize(e, th)
            if s.cam:
                e = _apply_camera(e, *s.cam)
                if e["kind"] == "text":
                    e = dict(e, w=e["w"], h=e["h"])
            els.append(e)
        ids = [e["id"] for e in els]
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            raise ValueError(f"slide {len(raw) + 1}: duplicate ids {sorted(dup)}")
        raw.append(dict(slide=s, els=els))
    order = {}
    for sl in raw:
        for e in sl["els"]:
            order.setdefault(e["id"], len(order))
    out = [dict(slide=r["slide"], els=[dict(e) for e in r["els"]]) for r in raw]
    for i in range(1, len(raw)):
        prev_ids = {e["id"] for e in raw[i - 1]["els"]}
        for e in raw[i]["els"]:
            if e["id"] in prev_ids:
                continue
            spec = e.get("enter") or default_enter(e)
            if spec is None:
                raise ValueError(f"slide {i + 1}: 3D model '{e['id']}' needs an enter path (models cannot fade), "
                                 f"e.g. enter=off('right') or fly_past()")
            out[i - 1]["els"].append(_apply_spec(e, spec))
    for i in range(len(raw) - 1):
        next_ids = {e["id"] for e in raw[i + 1]["els"]}
        for e in raw[i]["els"]:
            if e["id"] in next_ids:
                continue
            spec = e.get("exit") or default_exit(e)
            if spec is None:
                raise ValueError(f"slide {i + 1}: 3D model '{e['id']}' needs an exit path (models cannot fade)")
            out[i + 1]["els"].append(_apply_spec(e, spec))
    for sl in out:
        sl["els"].sort(key=lambda e: (e["z"], order[e["id"]]))
    return out


# --------------------------------------------------------------------------- writer
def _ext(key):
    return (f'<a:extLst><a:ext uri="{{FF2B5EF4-FFF2-40B4-BE49-F238E27FC236}}"><a16:creationId '
            f'xmlns:a16="{X.NS["a16"]}" id="{creation_guid(key)}"/></a:ext></a:extLst>')


def _xfrm(e, x, y, w, h):
    rot = e.get("rotation", 0) % 360
    r = f' rot="{int(round(rot * 60000))}"' if rot else ""
    return f'<a:xfrm{r}><a:off x="{X.emu(x)}" y="{X.emu(y)}"/><a:ext cx="{max(1, X.emu(w))}" cy="{max(1, X.emu(h))}"/></a:xfrm>'


def _fill(e, th):
    op = e.get("opacity", 1.0)
    if e.get("gradient"):
        g = dict(e["gradient"])
        g["stops"] = [(st[0], th.color(st[1])) + tuple(st[2:]) for st in g["stops"]]
        return X.gradient(g, op)
    if e.get("fill") in (None, "none"):
        return "<a:noFill/>"
    return X.solid(th.color(e["fill"]), op)


def _geom(e):
    k = e["shape"]
    if k == "path":
        return X.custgeom(e.get("_pw", e["w"]), e.get("_ph", e["h"]), e["cmds"])
    if k in ("round", "pill", "rect"):
        # rect is written as a roundRect with square corners, so rect <-> round morphs as one geometry
        r = min(e["w"], e["h"]) / 2 if k == "pill" else e["radius"] if k == "round" else 0
        adj = int(round(min(0.5, r / max(1e-6, min(e["w"], e["h"]))) * 100000))
        return f'<a:prstGeom prst="roundRect"><a:avLst><a:gd name="adj" fmla="val {adj}"/></a:avLst></a:prstGeom>'
    prst = {"rect": "rect", "ellipse": "ellipse"}.get(k, k)
    return f'<a:prstGeom prst="{prst}"><a:avLst/></a:prstGeom>'


def _shape_xml(sid, e, th):
    ln = X.line((th.color(e["stroke"][0]), e["stroke"][1]), e.get("opacity", 1.0)) if e.get("stroke") else X.line(None)
    fx = X.effects(glow=None if not e.get("glow") else (e["glow"][0], th.color(e["glow"][1]) if len(e["glow"]) > 1 else
                                                        th.color(e["fill"]), *(e["glow"][2:] or [0.6])),
                   shadow=e.get("shadow") and (*e["shadow"][:3], th.color(e["shadow"][3]), e["shadow"][4]),
                   soft=e.get("soft"))
    s3 = X.scene3d(e.get("rx", 0), e.get("ry", 0)) if (e.get("rx") or e.get("ry")) else ""
    return (f'<p:sp xmlns:p="{X.NS["p"]}" xmlns:a="{X.A}"><p:nvSpPr><p:cNvPr id="{sid}" name="!!{e["id"]}">'
            f'{_ext(e["id"])}</p:cNvPr><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>{_xfrm(e, e["x"], e["y"], e["w"], e["h"])}'
            f'{_geom(e)}{_fill(e, th)}{ln}{fx}{s3}</p:spPr></p:sp>')


def _esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _runs(e, th):
    fam = e["font"]
    col = th.color(e["color"])
    hl = th.color(e["hl"]) if e.get("hl") else col
    ol = ""
    if e.get("outline"):
        ol = f'<a:ln w="{int(e["outline"][1] * 9525)}">{X.solid(th.color(e["outline"][0]), e.get("opacity", 1.0))}</a:ln>'
    op = e.get("opacity", 1.0)
    noproof = ' noProof="1"' if op < 0.05 or e.get("_ghost") else ""      # no squiggles on invisible ghosts
    paras = []
    for para in e["text"].split("\n"):
        segs = para.split("**")
        rs = []
        for i, seg in enumerate(segs):
            if not seg:
                continue
            c = hl if i % 2 else col
            rs.append(f'<a:r><a:rPr lang="en-US" sz="{int(round(e["size"] * 100))}" b="{int(bool(e["bold"]))}" '
                      f'i="{int(bool(e["italic"]))}" spc="{int(round(e["spacing"] * 100))}"'
                      f'{noproof} dirty="0">{ol}'
                      f'{X.solid(c, op) if c else "<a:noFill/>"}'
                      f'<a:latin typeface="{fam}"/><a:ea typeface="{fam}"/><a:cs typeface="{fam}"/></a:rPr>'
                      f'<a:t>{_esc(seg)}</a:t></a:r>')
        algn = {"left": "l", "center": "ctr", "right": "r", "justify": "just"}[e["align"]]
        paras.append(f'<a:p><a:pPr algn="{algn}"><a:lnSpc><a:spcPct val="{int(round(e["ls"] * 100000))}"/></a:lnSpc>'
                     f'<a:spcBef><a:spcPts val="0"/></a:spcBef><a:spcAft><a:spcPts val="0"/></a:spcAft></a:pPr>'
                     f'{"".join(rs)}<a:endParaRPr lang="en-US" sz="{int(round(e["size"] * 100))}" dirty="0">'
                     f'<a:latin typeface="{fam}"/></a:endParaRPr></a:p>')
    return "".join(paras)


def _text_xml(sid, e, th):
    anchor = {"top": "t", "middle": "ctr", "bottom": "b"}[e["valign"]]
    wrap = "square" if e["wrap"] else "none"
    return (f'<p:sp xmlns:p="{X.NS["p"]}" xmlns:a="{X.A}"><p:nvSpPr><p:cNvPr id="{sid}" name="!!{e["id"]}">'
            f'{_ext(e["id"])}</p:cNvPr><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr>'
            f'{_xfrm(e, e["x"], e["y"], e["w"], e["h"])}<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/>'
            f'{X.scene3d(e.get("rx", 0), e.get("ry", 0)) if (e.get("rx") or e.get("ry")) else ""}'
            f'</p:spPr><p:txBody><a:bodyPr wrap="{wrap}" lIns="0" tIns="0" rIns="0" bIns="0" anchor="{anchor}" '
            f'rtlCol="0"><a:noAutofit/></a:bodyPr><a:lstStyle/>{_runs(e, th)}</p:txBody></p:sp>')


def knockout_cmds(e):
    """Rounded panel minus glyph outlines (holes wound the other way), in the panel's design space."""
    e = dict(e, **e.get("_design", {}))
    from fontTools.pens.basePen import BasePen
    from fontTools.ttLib import TTFont
    path = F.font_path(e["font"])
    f = TTFont(path)
    gs, cmap, upm = f.getGlyphSet(), f.getBestCmap(), f["head"].unitsPerEm
    s = e["size"] * F.PX_PER_PT / upm
    names = [cmap.get(ord(c), cmap.get(32)) for c in e["word"]]
    sp = e["spacing"] * F.PX_PER_PT
    total = sum(gs[n].width for n in names) * s + sp * (len(names) - 1)
    cap = F.cap_height_px(e["font"], e["size"])
    base = e["h"] / 2 + cap / 2 + e["text_dy"]
    cmds = X.rounded_rect_cmds(e["w"], e["h"], e["radius"])
    out = []

    class Pen(BasePen):
        def __init__(self, ox):
            super().__init__(gs)
            self.ox = ox

        def T(self, p):
            return (self.ox + p[0] * s, base - p[1] * s)

        def _moveTo(self, p):
            out.append(("M", self.T(p)))

        def _lineTo(self, p):
            out.append(("L", self.T(p)))

        def _qCurveToOne(self, p1, p2):
            out.append(("Q", self.T(p1), self.T(p2)))

        def _curveToOne(self, p1, p2, p3):
            out.append(("C", self.T(p1), self.T(p2), self.T(p3)))

        def _closePath(self):
            out.append(("Z",))

        _endPath = _closePath

    x = (e["w"] - total) / 2
    for n in names:
        gs[n].draw(Pen(x))
        x += gs[n].width * s + sp
    return cmds + out


def _knockout_xml(sid, e, th):
    return (f'<p:sp xmlns:p="{X.NS["p"]}" xmlns:a="{X.A}"><p:nvSpPr><p:cNvPr id="{sid}" name="!!{e["id"]}">'
            f'{_ext(e["id"])}</p:cNvPr><p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>{_xfrm(e, e["x"], e["y"], e["w"], e["h"])}'
            f'{X.custgeom(e.get("_design", e)["w"], e.get("_design", e)["h"], knockout_cmds(e))}'
            f'{X.solid(th.color(e["fill"]), e.get("opacity", 1))}'
            f'{X.line(None)}</p:spPr></p:sp>')


def crop_of(e, img_w, img_h):
    if e.get("crop"):
        return e["crop"]
    # cover-fit the picture into the frame, then zoom around focus
    fr = e["w"] / max(1e-6, e["h"])
    ir = img_w / img_h
    if ir > fr:
        vw, vh = fr / ir, 1.0
    else:
        vw, vh = 1.0, ir / fr
    vw, vh = vw / e["zoom"], vh / e["zoom"]
    fx, fy = e["focus"]
    l = min(max(fx - vw / 2, 0), 1 - vw)
    t = min(max(fy - vh / 2, 0), 1 - vh)
    return (l, t, 1 - vw - l, 1 - vh - t)


def write_pptx(deck, slides, path, embed=True):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.oxml.ns import qn
    from pptx.opc.package import Part
    from pptx.util import Emu
    from PIL import Image as PILImage

    th = deck.theme
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(X.emu(W)), Emu(X.emu(H))
    prs.core_properties.title = deck.title
    used = set()
    glb_parts = {}
    for i, sl in enumerate(slides):
        s = sl["slide"]
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        bg = slide.background.fill
        bg.solid()
        bg.fore_color.rgb = RGBColor.from_string(X.hex6(th.color(s.bg or "bg")))
        tree = slide.shapes._spTree
        sid = 10
        for e in sl["els"]:
            sid += 1
            k = e["kind"]
            if k == "text":
                used.add((e["font"], bool(e["bold"]), bool(e["italic"])))
                tree.append(etree.fromstring(_text_xml(sid, e, th)))
            elif k == "shape":
                tree.append(etree.fromstring(_shape_xml(sid, e, th)))
            elif k == "knockout":
                used.add((e["font"], False, False))
                tree.append(etree.fromstring(_knockout_xml(sid, e, th)))
            elif k == "image":
                img = PILImage.open(e["src"])
                pic = slide.shapes.add_picture(e["src"], Emu(X.emu(e["x"])), Emu(X.emu(e["y"])), Emu(X.emu(e["w"])),
                                               Emu(X.emu(e["h"])))
                l, t, r, b = crop_of(e, *img.size)
                pic.crop_left, pic.crop_top, pic.crop_right, pic.crop_bottom = l, t, r, b
                pic.name = "!!" + e["id"]
                if e.get("rotation"):
                    pic.rotation = e["rotation"]
                el = pic._element
                cnv = el.find(".//" + qn("p:cNvPr"))
                cnv.append(etree.fromstring(_ext(e["id"]).replace("<a:extLst>", f'<a:extLst xmlns:a="{X.A}">')))
                if e.get("opacity", 1) < 0.999:
                    blip = el.find(".//" + qn("a:blip"))
                    blip.append(etree.fromstring(f'<a:alphaModFix xmlns:a="{X.A}" amt="{int(e["opacity"] * 100000)}"/>'))
                if True:            # always roundRect (adj 0 = square corners): circle <-> full bleed morphs cleanly
                    geom = el.find(".//" + qn("a:prstGeom"))
                    adj = int(min(0.5, (e.get("radius") or 0) / max(1e-6, min(e["w"], e["h"]))) * 100000)
                    geom.set("prst", "roundRect")
                    av = geom.find(qn("a:avLst"))
                    av.append(etree.fromstring(f'<a:gd xmlns:a="{X.A}" name="adj" fmla="val {adj}"/>'))
            elif k == "model":
                m: Model = e["asset"]
                w, h, S = m.frame(e["d"], e["rot"])
                x, y = e["cx"] - w / 2, e["cy"] - h / 2
                rs = 900
                full = m.render(rs, e["rot"])
                fx, fy = (S - w) / 2 / S * rs, (S - h) / 2 / S * rs
                crop = full.crop((int(fx), int(fy), int(rs - fx), int(rs - fy)))
                buf = io.BytesIO()
                crop.save(buf, "PNG")
                buf.seek(0)
                _, img_rid = slide.part.get_or_add_image_part(buf)
                pkg = slide.part.package
                if id(m) not in glb_parts:
                    glb_parts[id(m)] = Part(pkg.next_partname("/ppt/media/model3d%d.glb"), "model/gltf.binary", pkg, m.glb)
                glb_rid = slide.part.relate_to(glb_parts[id(m)], REL_MODEL3D)
                tree.append(etree.fromstring(model_xml(sid, e["id"], m, x, y, w, h, S, e["rot"], glb_rid, img_rid, X.emu)))
        sld = slide._element
        anchor = sld.find(qn("p:clrMapOvr"))
        if i == 0 or s.transition == "fade":
            node = X.fade_transition(0.6 if i == 0 else s.dur, s.auto)
        elif s.transition == "none":
            node = None
        else:
            node = X.transition(s.dur, s.mode, s.auto)
        if node:
            anchor.addnext(etree.fromstring(node))
        if s.notes:
            slide.notes_slide.notes_text_frame.text = s.notes
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    prs.save(path)
    if embed:
        fams = {}
        for fam, b, it in used:
            fams.setdefault(fam, set()).add((b, it))
        lst = []
        for fam, styles in sorted(fams.items()):
            ent = {"typeface": fam}
            slots = {"regular"} | {("boldItalic" if b and it else "bold" if b else "italic" if it else "regular")
                                   for b, it in styles}
            have = F.FAMILIES.get(fam, {})
            for slot in slots:
                if have.get(slot):
                    ent[slot] = F.font_path(fam, bold="old" in slot, italic="talic" in slot)
            if len(ent) > 1:
                lst.append(ent)
        X.embed_fonts(path, lst)
    return path
