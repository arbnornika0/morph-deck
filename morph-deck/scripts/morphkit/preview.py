"""
Motion preview without PowerPoint. Renders the in-between frames of every Morph transition using the
timing measured on real PowerPoint exports:

  * every paired property follows cubic-bezier(0.23, 0.09, 0.345, 1.0) - fast start, long ease-out
    (at half time ~74 % of the distance is done)
  * 3D rotations take the shorter way round on each axis

Use it to catch what a static render never shows: copy crossing copy, objects passing in front of
text, panels that do not cover what they should, things fading in place.
"""
from __future__ import annotations

import math
import subprocess
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from . import fonts as F
from .core import H, W, crop_of, knockout_cmds, resolve
from .three import rot_matrix

EASE = (0.23, 0.09, 0.345, 1.0)
_s = np.linspace(0, 1, 2001)
_BX = 3 * (1 - _s) ** 2 * _s * EASE[0] + 3 * (1 - _s) * _s ** 2 * EASE[2] + _s ** 3
_BY = 3 * (1 - _s) ** 2 * _s * EASE[1] + 3 * (1 - _s) * _s ** 2 * EASE[3] + _s ** 3


def ease(u):
    return float(np.interp(u, _BX, _BY))


def _rgb(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _lerp(a, b, t):
    return a + (b - a) * t


def _lerp_rgb(a, b, t):
    return tuple(int(round(_lerp(x, y, t))) for x, y in zip(a, b))


def _ang(a, b, t):
    d = ((b - a + 180) % 360) - 180
    return a + d * t


@lru_cache(maxsize=256)
def _font(path, px):
    return ImageFont.truetype(path, max(1, int(round(px))))


# --------------------------------------------------------------------------- path flattening
def _flatten(cmds, sx, sy):
    polys, cur, pos = [], [], (0, 0)
    for c in cmds:
        k = c[0]
        if k == "M":
            if len(cur) > 2:
                polys.append(cur)
            pos = c[1]
            cur = [pos]
        elif k == "L":
            pos = c[1]
            cur.append(pos)
        elif k == "Q":
            p0, p1, p2 = pos, c[1], c[2]
            for t in np.linspace(0, 1, 8)[1:]:
                cur.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                            (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]))
            pos = p2
        elif k == "C":
            p0, p1, p2, p3 = pos, c[1], c[2], c[3]
            for t in np.linspace(0, 1, 12)[1:]:
                a, b, cc, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
                cur.append((a * p0[0] + b * p1[0] + cc * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + cc * p2[1] + d * p3[1]))
            pos = p3
        elif k == "arcTo":
            wr, hr, st, sw = c[1], c[2], math.radians(c[3]), math.radians(c[4])
            cx, cy = pos[0] - wr * math.cos(st), pos[1] - hr * math.sin(st)
            for t in np.linspace(0, 1, 10)[1:]:
                a = st + sw * t
                cur.append((cx + wr * math.cos(a), cy + hr * math.sin(a)))
            pos = cur[-1]
        elif k == "Z":
            if len(cur) > 2:
                polys.append(cur)
            cur = []
    if len(cur) > 1:
        polys.append(cur)
    return [[(p[0] * sx, p[1] * sy) for p in poly] for poly in polys]


# --------------------------------------------------------------------------- element painters
class Painter:
    def __init__(self, theme, scale):
        self.th, self.k = theme, scale

    def col(self, c):
        return _rgb(self.th.color(c))

    # geometry mask of a shape in its own box, SS supersampled
    def mask(self, e, wpx, hpx, ss=2):
        w, h = max(1, int(round(wpx * ss))), max(1, int(round(hpx * ss)))
        m = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(m)
        k = e.get("shape", "rect")
        if e["kind"] == "knockout":
            dz = e.get("_design", e)
            sx, sy = w / max(1e-6, dz["w"]), h / max(1e-6, dz["h"])
            acc = np.zeros((h, w), bool)
            for poly in _flatten(knockout_cmds(e), sx, sy):
                mm = Image.new("L", (w, h), 0)
                ImageDraw.Draw(mm).polygon(poly, fill=255)
                acc ^= np.asarray(mm) > 127
            return Image.fromarray((acc * 255).astype(np.uint8)), ss
        if k == "ellipse":
            d.ellipse([0, 0, w - 1, h - 1], fill=255)
        elif k in ("round", "pill"):
            r = min(w, h) / 2 if k == "pill" else min(e.get("radius", 0) * ss * self.k, min(w, h) / 2)
            d.rounded_rectangle([0, 0, w - 1, h - 1], radius=r, fill=255)
        elif k == "path":
            sx, sy = w / max(1e-6, e.get("_pw", e["w"])), h / max(1e-6, e.get("_ph", e["h"]))
            polys = _flatten(e["cmds"], sx, sy)
            if e.get("fill") not in (None, "none"):
                acc = np.zeros((h, w), bool)
                for poly in polys:
                    if len(poly) > 2:
                        mm = Image.new("L", (w, h), 0)
                        ImageDraw.Draw(mm).polygon(poly, fill=255)
                        acc ^= np.asarray(mm) > 127
                m = Image.fromarray((acc * 255).astype(np.uint8))
        else:
            d.rectangle([0, 0, w - 1, h - 1], fill=255)
        return m, ss

    def stroke_layer(self, e, wpx, hpx, ss=2):
        w, h = max(1, int(round(wpx * ss))), max(1, int(round(hpx * ss)))
        m = Image.new("L", (w, h), 0)
        sx, sy = w / max(1e-6, e.get("_pw", e["w"])), h / max(1e-6, e.get("_ph", e["h"]))
        for poly in _flatten(e["cmds"], sx, sy):
            ImageDraw.Draw(m).line(poly, fill=255, width=max(1, int(round(e["stroke"][1] * self.k * ss))), joint="curve")
        return m

    def fill_img(self, e, size):
        w, h = size
        if e.get("gradient"):
            g = e["gradient"]
            stops = [(st[0], np.array(self.col(st[1]) + (255 * (st[2] if len(st) > 2 else 1.0),), float))
                     for st in g["stops"]]
            if g.get("radial"):
                yy, xx = np.mgrid[0:h, 0:w]
                t = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2) / math.sqrt(2) * 1.414
            else:
                a = math.radians(g.get("angle", 90))
                yy, xx = np.mgrid[0:h, 0:w]
                t = ((xx / max(1, w - 1)) * math.cos(a) + (yy / max(1, h - 1)) * math.sin(a))
                t = (t - t.min()) / max(1e-6, t.max() - t.min())
            t = np.clip(t, 0, 1)
            xs = [p for p, _ in stops]
            arr = np.stack([np.interp(t, xs, [c[i] for _, c in stops]) for i in range(4)], -1)
            return Image.fromarray(arr.astype(np.uint8), "RGBA")
        return Image.new("RGBA", (w, h), self.col(e["fill"]) + (255,))

    def paste(self, canvas, layer_rgb, alpha, e, x, y, w, h):
        """Paste a box-sized layer at (x,y,w,h) in canvas px, applying rotation and 3D tilt."""
        k = self.k
        rgba = layer_rgb.convert("RGBA")
        rgba.putalpha(alpha)
        tw, th = max(1, int(round(w * k))), max(1, int(round(h * k)))
        rgba = rgba.resize((tw, th), Image.LANCZOS)
        rx, ry = e.get("rx", 0) or 0, e.get("ry", 0) or 0
        if rx or ry:
            rgba = _tilt(rgba, rx, ry)
        rot = e.get("rotation", 0) or 0
        cx, cy = (x + w / 2) * k, (y + h / 2) * k
        if rot:
            rgba = rgba.rotate(-rot, resample=Image.BICUBIC, expand=True)
        canvas.alpha_composite(rgba, (int(round(cx - rgba.width / 2)), int(round(cy - rgba.height / 2)))
                               if _inside(canvas, cx, cy, rgba) else (0, 0)) if _inside(canvas, cx, cy, rgba) else None

    def shape(self, canvas, e):
        op = e.get("opacity", 1.0)
        if op <= 0.003 or e["w"] < 0.5 or e["h"] < 0.5:
            return
        if _offscreen(e["x"], e["y"], e["w"], e["h"], e.get("rotation", 0)):
            return
        k = self.k
        w, h = e["w"] * k, e["h"] * k
        if e.get("glow"):
            r = e["glow"][0] * k
            gc = self.col(e["glow"][1] if len(e["glow"]) > 1 else e["fill"])
            ga = e["glow"][2] if len(e["glow"]) > 2 else 0.6
            m, ss = self.mask(e, w + 0, h + 0, 1)
            pad = int(r * 2 + 2)
            big = Image.new("L", (m.width + 2 * pad, m.height + 2 * pad), 0)
            big.paste(m, (pad, pad))
            big = big.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(r * 0.8))
            big = big.point(lambda v: int(min(255, v * 1.6 * ga * op)))
            lay = Image.new("RGBA", big.size, gc + (0,))
            lay.putalpha(big)
            canvas.alpha_composite(lay, (int(e["x"] * k - pad), int(e["y"] * k - pad)))
        if e["kind"] == "knockout" or e.get("fill") not in (None, "none") or e.get("gradient"):
            m, ss = self.mask(e, w, h)
            if e.get("soft"):
                rr = max(1, int(e["soft"] * k * ss * 0.5))
                m = m.filter(ImageFilter.MinFilter(min(2 * rr + 1, 61))).filter(ImageFilter.GaussianBlur(rr))
            fill = self.fill_img(e, m.size)
            fa = np.asarray(fill.getchannel("A"), np.float32) / 255
            m = Image.fromarray((np.asarray(m, np.float32) * fa * op).astype(np.uint8))
            self._place(canvas, fill.convert("RGB"), m, e)
        if e.get("stroke") and e.get("shape") == "path":
            m = self.stroke_layer(e, w, h)
            m = m.point(lambda v: int(v * op))
            self._place(canvas, Image.new("RGB", m.size, self.col(e["stroke"][0])), m, e)

    def _place(self, canvas, rgb, alpha, e):
        k = self.k
        rgba = rgb.convert("RGBA")
        rgba.putalpha(alpha)
        tw, th = max(1, int(round(e["w"] * k))), max(1, int(round(e["h"] * k)))
        rgba = rgba.resize((tw, th), Image.LANCZOS)
        rx, ry = e.get("rx", 0) or 0, e.get("ry", 0) or 0
        if rx or ry:
            rgba = _tilt(rgba, rx, ry)
        rot = e.get("rotation", 0) or 0
        cx, cy = (e["x"] + e["w"] / 2) * k, (e["y"] + e["h"] / 2) * k
        if rot:
            rgba = rgba.rotate(-rot, resample=Image.BICUBIC, expand=True)
        _composite(canvas, rgba, cx - rgba.width / 2, cy - rgba.height / 2)

    def text(self, canvas, e):
        op = e.get("opacity", 1.0)
        if op <= 0.003 or e["size"] < 0.6:
            return
        if _offscreen(e["x"], e["y"], e["w"], e["h"], e.get("rotation", 0)):
            return
        k = self.k
        fam = e["font"]
        path = F.font_path(fam, e["bold"], e["italic"])
        px = e["size"] * F.PX_PER_PT * k
        ss = 2 if px < 60 else 1
        fnt = _font(path, px * ss)
        lh = F.line_height(fam, e["size"], e["ls"]) * k * ss
        b1 = F.first_baseline(fam, e["size"], e["ls"], e["bold"], e["italic"]) * k * ss
        bw, bh = max(1, int(e["w"] * k * ss)), max(1, int(e["h"] * k * ss))
        lines = e.get("_lines") or e["text"].replace("**", "").split("\n")
        tot_h = lh * len(lines)
        oy = 0 if e["valign"] == "top" else (bh - tot_h) / 2 if e["valign"] == "middle" else bh - tot_h
        lay = Image.new("RGBA", (bw + 4, bh + int(lh)), (0, 0, 0, 0))
        d = ImageDraw.Draw(lay)
        col = self.col(e["color"]) if e["color"] else None
        hl = self.col(e["hl"]) if e.get("hl") else col
        sp = e["spacing"] * F.PX_PER_PT * k * ss
        # map highlight segments to characters
        raw = e["text"].replace("\n", " ")
        flags, on = [], False
        i = 0
        while i < len(raw):
            if raw.startswith("**", i):
                on = not on
                i += 2
                continue
            flags.append(on)
            i += 1
        ci = 0
        for li, line in enumerate(lines):
            lw = F.measure(line, fam, e["size"], e["bold"], e["italic"], e["spacing"]) * k * ss
            x0 = 0 if e["align"] == "left" else (bw - lw) / 2 if e["align"] == "center" else bw - lw
            y = oy + b1 + li * lh
            x = x0
            for ch in line:
                c = hl if (ci < len(flags) and flags[ci]) else col
                if e.get("outline"):
                    oc = self.col(e["outline"][0])
                    d.text((x, y), ch, font=fnt, fill=(c + (255,)) if c else (0, 0, 0, 0), anchor="ls",
                           stroke_width=max(1, int(e["outline"][1] * k * ss)), stroke_fill=oc + (255,))
                    if not c:
                        d.text((x, y), ch, font=fnt, fill=(0, 0, 0, 0), anchor="ls")
                elif c:
                    d.text((x, y), ch, font=fnt, fill=c + (255,), anchor="ls")
                x += fnt.getlength(ch) + sp
                ci += 1
            ci += 1
        if ss > 1:
            lay = lay.resize((max(1, lay.width // ss), max(1, lay.height // ss)), Image.LANCZOS)
        if op < 0.999:
            a = lay.getchannel("A").point(lambda v: int(v * op))
            lay.putalpha(a)
        rot = e.get("rotation", 0) or 0
        cx, cy = (e["x"] + e["w"] / 2) * k, (e["y"] + e["h"] / 2) * k
        full = Image.new("RGBA", (max(1, int(e["w"] * k) + 2), max(1, int(e["h"] * k) + int(lh / ss))), (0, 0, 0, 0))
        full.alpha_composite(lay.crop((0, 0, full.width, full.height)))
        if e.get("rx") or e.get("ry"):
            full = _tilt(full, e.get("rx", 0), e.get("ry", 0))
        if rot:
            full = full.rotate(-rot, resample=Image.BICUBIC, expand=True)
            _composite(canvas, full, cx - full.width / 2, cy - full.height / 2 + (lh / ss) / 2 * 0)
        else:
            _composite(canvas, full, e["x"] * k, e["y"] * k)

    def model(self, canvas, e):
        m = e["asset"]
        k = self.k
        b = m.visible_box(e["cx"], e["cy"], e["d"], e["rot"])
        if b[2] < 0 or b[0] > W or b[3] < 0 or b[1] > H:
            return
        w, h, S = m.frame(e["d"], e["rot"])
        Spx = S * k
        rs = int(min(max(64, Spx), 520)) // 16 * 16 + 16
        img = _render_cached(m, rs, tuple(round(v * 2) / 2 for v in e["rot"]))
        img = img.resize((max(1, int(Spx)), max(1, int(Spx))), Image.BICUBIC)
        _composite(canvas, img, e["cx"] * k - Spx / 2, e["cy"] * k - Spx / 2)

    def image(self, canvas, e):
        op = e.get("opacity", 1.0)
        if op <= 0.003 or _offscreen(e["x"], e["y"], e["w"], e["h"], e.get("rotation", 0)):
            return
        im = _img(e["src"])
        l, t, r, b = e["_crop"]
        iw, ih = im.size
        c = im.crop((int(l * iw), int(t * ih), int(iw - r * iw), int(ih - b * ih)))
        k = self.k
        c = c.resize((max(1, int(e["w"] * k)), max(1, int(e["h"] * k))), Image.LANCZOS).convert("RGBA")
        a = Image.new("L", c.size, int(255 * op))
        if e.get("radius"):
            a = Image.new("L", c.size, 0)
            ImageDraw.Draw(a).rounded_rectangle([0, 0, c.width - 1, c.height - 1], radius=e["radius"] * k,
                                                fill=int(255 * op))
        c.putalpha(a)
        rot = e.get("rotation", 0) or 0
        if rot:
            c = c.rotate(-rot, resample=Image.BICUBIC, expand=True)
        _composite(canvas, c, (e["x"] + e["w"] / 2) * k - c.width / 2, (e["y"] + e["h"] / 2) * k - c.height / 2)


_RC = {}


def _render_cached(m, rs, rot):
    key = (id(m), rs, rot)
    if key not in _RC:
        if len(_RC) > 400:
            _RC.clear()
        _RC[key] = m.render(rs, rot)
    return _RC[key]


@lru_cache(maxsize=32)
def _img(src):
    return Image.open(src).convert("RGB")


def _inside(canvas, cx, cy, img):
    return True


def _composite(canvas, img, x, y):
    x, y = int(round(x)), int(round(y))
    if x >= canvas.width or y >= canvas.height or x + img.width <= 0 or y + img.height <= 0:
        return
    l, t = max(0, -x), max(0, -y)
    r, b = min(img.width, canvas.width - x), min(img.height, canvas.height - y)
    canvas.alpha_composite(img.crop((l, t, r, b)), (x + l, y + t))


def _offscreen(x, y, w, h, rot):
    m = max(w, h) if rot else 0
    return x + w + m < 0 or x - m > W or y + h + m < 0 or y - m > H


def _tilt(img, rx, ry):
    """Perspective view of a flat card rotated rx (top/bottom) and ry (left/right) degrees."""
    w, h = img.size
    f = 2.2 * max(w, h)
    R = rot_matrix(-rx, ry, 0)
    pts = []
    for x, y in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        p = R @ np.array([x, -y, 0.0])
        s = f / (f - p[2])
        pts.append((p[0] * s + w / 2, -p[1] * s + h / 2))
    src = [(0, 0), (w, 0), (w, h), (0, h)]
    A, B = [], []
    for (X, Y), (x, y) in zip(pts, src):
        A.append([X, Y, 1, 0, 0, 0, -x * X, -x * Y])
        A.append([0, 0, 0, X, Y, 1, -y * X, -y * Y])
        B += [x, y]
    try:
        coef = np.linalg.solve(np.array(A, float), np.array(B, float))
    except np.linalg.LinAlgError:
        return img
    return img.transform((w, h), Image.PERSPECTIVE, tuple(coef), Image.BICUBIC)


# --------------------------------------------------------------------------- interpolation
NUM = ("x", "y", "w", "h", "size", "opacity", "radius", "cx", "cy", "d", "spacing", "text_dy")


def interp(a, b, t):
    e = dict(b)
    for k in NUM:
        if k in a and k in b and a[k] is not None and b[k] is not None:
            e[k] = _lerp(a[k], b[k], t)
    for k in ("rotation", "rx", "ry"):
        e[k] = _lerp(a.get(k, 0) or 0, b.get(k, 0) or 0, t)
    if a["kind"] == "model":
        e["rot"] = tuple(_ang(x, y, t) for x, y in zip(a["rot"], b["rot"]))
    for k in ("fill", "color"):
        ca, cb = a.get(k), b.get(k)
        if ca and cb and ca != cb and isinstance(ca, str) and isinstance(cb, str):
            e[k] = "#%02X%02X%02X" % _lerp_rgb(_rgb(_P.th.color(ca)), _rgb(_P.th.color(cb)), t)
    if a.get("glow") and b.get("glow"):
        e["glow"] = (_lerp(a["glow"][0], b["glow"][0], t),) + tuple(b["glow"][1:])
    elif b.get("glow") or a.get("glow"):
        g = b.get("glow") or a.get("glow")
        r = g[0] * (t if b.get("glow") else 1 - t)
        e["glow"] = (r,) + tuple(g[1:])
    if a.get("stroke") and b.get("stroke"):
        e["stroke"] = (b["stroke"][0], _lerp(a["stroke"][1], b["stroke"][1], t))
    if a["kind"] == "shape" and a.get("shape") == "path" and b.get("shape") == "path" and a.get("cmds") and b.get("cmds") \
            and len(a["cmds"]) == len(b["cmds"]):
        e["cmds"] = [_lerp_cmd(ca, cb, t, a, b) for ca, cb in zip(a["cmds"], b["cmds"])]
    if a["kind"] == "image":
        e["_crop"] = tuple(_lerp(x, y, t) for x, y in zip(a["_crop"], b["_crop"]))
    if a["kind"] == "text" and a["text"] != b["text"]:
        e["_xfade"] = (a, t)
    return e


def _lerp_cmd(ca, cb, t, a, b):
    if ca[0] != cb[0] or ca[0] in ("Z", "arcTo"):
        return cb
    out = [cb[0]]
    for pa, pb in zip(ca[1:], cb[1:]):
        out.append((_lerp(pa[0] * 1, pb[0], t), _lerp(pa[1], pb[1], t)))
    return tuple(out)


class _P:
    th = None


# --------------------------------------------------------------------------- rendering
def render_state(els, theme, bg, width=960):
    k = width / W
    _P.th = theme
    canvas = Image.new("RGBA", (width, int(round(H * k))), _rgb(theme.color(bg)) + (255,))
    p = Painter(theme, k)
    for e in els:
        kind = e["kind"]
        if kind == "text":
            if e.get("_xfade"):
                a, t = e["_xfade"]
                p.text(canvas, dict(a, opacity=a.get("opacity", 1) * (1 - t), x=e["x"], y=e["y"]))
                p.text(canvas, dict(e, opacity=e.get("opacity", 1) * t))
            else:
                p.text(canvas, e)
        elif kind in ("shape", "knockout"):
            p.shape(canvas, e)
        elif kind == "model":
            p.model(canvas, e)
        elif kind == "image":
            p.image(canvas, e)
    return canvas.convert("RGB")


def _prep(slides):
    from PIL import Image as _I
    for sl in slides:
        for e in sl["els"]:
            if e["kind"] == "image":
                im = _img(e["src"])
                e["_crop"] = crop_of(e, *im.size)


def frames_for(slides, theme, i, us, width=960):
    """Frames of the transition INTO slide i at normalised times us (0..1)."""
    A, B = slides[i - 1], slides[i]
    amap = {e["id"]: e for e in A["els"]}
    bg_a, bg_b = A["slide"].bg or "bg", B["slide"].bg or "bg"
    out = []
    for u in us:
        t = ease(u)
        els = []
        for e in B["els"]:
            a = amap.get(e["id"])
            els.append(interp(a, e, t) if a else dict(e, opacity=e.get("opacity", 1) * max(0, (u - 0.43) / 0.57)))
        for a in A["els"]:
            if a["id"] not in {e["id"] for e in B["els"]}:
                els.append(dict(a, opacity=a.get("opacity", 1) * max(0, 1 - u / 0.25)))
        bg = bg_b if t > 0.5 else bg_a
        out.append(render_state(els, theme, bg, width))
    return out


def contact_sheets(deck, out_dir="preview", width=480, us=(0.0, 0.08, 0.18, 0.32, 0.5, 0.72, 1.0), slides=None):
    """One strip per transition (left: start, right: end) + an overview sheet. Returns file paths."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    slides = slides or resolve(deck)
    _prep(slides)
    th = deck.theme
    files = []
    hgt = int(round(H * width / W))
    first = render_state(slides[0]["els"], th, slides[0]["slide"].bg or "bg", width)
    rows = [("slide 1", [first])]
    for i in range(1, len(slides)):
        rows.append((f"{i} -> {i + 1}", frames_for(slides, th, i, us, width)))
    for name, fr in rows:
        strip = Image.new("RGB", (width * len(fr) + 6 * (len(fr) - 1), hgt + 22), (24, 24, 26))
        d = ImageDraw.Draw(strip)
        for j, f in enumerate(fr):
            strip.paste(f, (j * (width + 6), 22))
            if len(fr) > 1:
                d.text((j * (width + 6) + 4, 4), f"{name}  t={us[j]:.2f}", fill=(255, 220, 0))
            else:
                d.text((4, 4), name, fill=(255, 220, 0))
        fn = out_dir / f"transition-{name.split(' ')[0].replace('slide', '00').zfill(2)}.jpg"
        strip.save(fn, quality=85)
        files.append(str(fn))
    return files


def overview(deck, path="preview/overview.jpg", width=640, cols=3, slides=None):
    """End state of every slide in a grid."""
    slides = slides or resolve(deck)
    _prep(slides)
    th = deck.theme
    imgs = [render_state(s["els"], th, s["slide"].bg or "bg", width) for s in slides]
    hgt = imgs[0].height
    rows = math.ceil(len(imgs) / cols)
    sheet = Image.new("RGB", (cols * (width + 8), rows * (hgt + 26)), (24, 24, 26))
    d = ImageDraw.Draw(sheet)
    for i, im in enumerate(imgs):
        x, y = (i % cols) * (width + 8), (i // cols) * (hgt + 26)
        sheet.paste(im, (x, y + 22))
        d.text((x + 4, y + 4), f"slide {i + 1}", fill=(255, 220, 0))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path, quality=85)
    return path


def video(deck, path="preview/motion.mp4", width=960, fps=30, hold=1.0, slides=None):
    """Whole-deck motion preview (MP4 via ffmpeg if available, else GIF)."""
    slides = slides or resolve(deck)
    _prep(slides)
    th = deck.theme
    frames = []
    first = render_state(slides[0]["els"], th, slides[0]["slide"].bg or "bg", width)
    frames += [first] * int(hold * fps)
    for i in range(1, len(slides)):
        dur = slides[i]["slide"].dur
        n = max(2, int(dur * fps))
        frames += frames_for(slides, th, i, [j / (n - 1) for j in range(n)], width)
        auto = slides[i]["slide"].auto
        frames += [frames[-1]] * int((hold if auto is None else auto) * fps)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                              f"{frames[0].width}x{frames[0].height}", "-r", str(fps), "-i", "-", "-c:v", "libx264",
                              "-preset", "veryfast", "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)
        for f in frames:
            p.stdin.write(f.tobytes())
        p.stdin.close()
        p.wait()
        if p.returncode == 0:
            return str(path)
    except FileNotFoundError:
        pass
    gif = path.with_suffix(".gif")
    small = [f.resize((480, int(480 * f.height / f.width))) for f in frames[::2]]
    small[0].save(gif, save_all=True, append_images=small[1:], duration=int(2000 / fps), loop=0)
    return str(gif)
