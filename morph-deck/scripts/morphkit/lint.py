"""
Choreography linter. Every rule comes from a defect seen in a real PowerPoint export.
Run it on every build; fix all ERRORs, and every WARN unless you can say why it is intended.
"""
from __future__ import annotations

import math

from . import fonts as F
from .core import H, W, offcanvas, resolve, screen_box

SAFE = 40          # px: copy closer than this to the canvas edge looks accidental


def _area(b):
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _inter(a, b):
    return (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))


def _overlap(a, b):
    i = _inter(a, b)
    return _area(i) if i[2] > i[0] and i[3] > i[1] else 0.0


def _lum(hexc):
    c = [int(hexc.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _text_bbox(e):
    """Tight-ish box of the visible glyphs (not the text frame)."""
    b = screen_box(e)
    if e.get("rotation") or e["kind"] != "text":
        return b
    fam = e["font"]
    lines = e.get("_lines") or [e["text"]]
    wmax = max(F.measure(l, fam, e["size"], e["bold"], e["italic"], e["spacing"]) for l in lines)
    x0 = e["x"] if e["align"] == "left" else e["x"] + (e["w"] - wmax) / 2 if e["align"] == "center" else e["x"] + e["w"] - wmax
    top = e["y"] + F.first_baseline(fam, e["size"], e["ls"]) - F.cap_height_px(fam, e["size"])
    desc = 0.22 if any(c in "gjpqyQ(),;[]{}|" for c in lines[-1]) else 0.03
    bot = e["y"] + F.first_baseline(fam, e["size"], e["ls"]) + (len(lines) - 1) * F.line_height(fam, e["size"], e["ls"]) \
        + desc * e["size"] * 2
    return (x0, top, x0 + wmax, bot)


def _under_color(e, els, theme, bg):
    """Colour behind the text centre: the top-most filled shape below it, else the slide background."""
    b = _text_bbox(e)
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    col = theme.color(bg)
    for o in els:
        if o is e:
            break
        if o["kind"] in ("shape", "knockout") and o.get("fill") not in (None, "none") and o.get("opacity", 1) > 0.6 \
                and not o.get("gradient") and not o.get("rx") and not o.get("ry"):
            if o.get("shape") == "path":
                continue
            ang = math.radians(-(o.get("rotation", 0) or 0))
            ox, oy = o["x"] + o["w"] / 2, o["y"] + o["h"] / 2
            lx = (cx - ox) * math.cos(ang) - (cy - oy) * math.sin(ang)
            ly = (cx - ox) * math.sin(ang) + (cy - oy) * math.cos(ang)
            if abs(lx) <= o["w"] / 2 and abs(ly) <= o["h"] / 2:
                col = theme.color(o["fill"])
    return col


_BG = {}


def _rendered_under(i, sl, e, th, bg):
    """Mean colour actually behind the text: render the slide without its text (photos, gradients,
    scrims, 3D included) and average the pixels under the glyph box."""
    try:
        key = (id(sl), i)
        if key not in _BG:
            from .preview import _prep, render_state
            _prep([sl])
            els = [o for o in sl["els"] if not o.get("_ghost") and o["kind"] != "text"]
            _BG[key] = render_state(els, th, bg, width=480)
        im = _BG[key]
        k = im.width / W
        b = _text_bbox(e)
        box = (max(0, int(b[0] * k)), max(0, int(b[1] * k)), min(im.width, int(b[2] * k) + 1),
               min(im.height, int(b[3] * k) + 1))
        if box[2] <= box[0] or box[3] <= box[1]:
            return th.color(bg)
        import numpy as np
        px = np.asarray(im.crop(box).convert("RGB"), np.float32).reshape(-1, 3)
        r, g, b_ = px.mean(0)
        return "#%02X%02X%02X" % (int(r), int(g), int(b_))
    except Exception:
        return _under_color(e, sl["els"], th, bg)


def lint(deck, slides=None):
    th = deck.theme
    slides = slides or resolve(deck)
    msgs = []

    def add(level, i, eid, msg):
        msgs.append((level, i + 1, eid, msg))

    for i, sl in enumerate(slides):
        s = sl["slide"]
        live = [e for e in sl["els"] if not e.get("_ghost")]
        bg = s.bg or "bg"
        # --- per element, final state -----------------------------------------
        for e in live:
            k = e["kind"]
            if k == "text" and e.get("role") == "masked":
                continue
            if k == "text":
                b = _text_bbox(e)
                if not e.get("rotation") and (b[0] < SAFE - 1 or b[2] > W - SAFE + 1 or b[1] < SAFE - 6 or b[3] > H - SAFE + 6):
                    if not (b[2] < 0 or b[0] > W or b[3] < 0 or b[1] > H):
                        add("WARN", i, e["id"], f"text runs into the {SAFE}px safe margin {tuple(round(v) for v in b)}")
                zoomed_out = s.cam is not None and s.cam[1] < 0.7
                if e["size"] < (14 if e["wrap"] else 10) and e.get("role") != "legal":
                    add("INFO" if zoomed_out else "WARN", i, e["id"], f"{e['size']:.0f}pt is too small to read on a projector "
                                            f"(min {'14pt for body copy' if e['wrap'] else '10pt for labels'})")
                if e["wrap"]:
                    lines = e.get("_lines") or []
                    longest = max((len(l) for l in lines), default=0)
                    if longest > 75:
                        add("WARN", i, e["id"], f"lines of ~{longest} characters: narrow the box (45-70 reads best)")
                    if len(lines) > 7:
                        add("WARN", i, e["id"], f"{len(lines)} lines of body copy on one slide: cut it")
                if e["color"]:
                    under = _rendered_under(i, sl, e, th, bg)
                    cr = contrast(th.color(e["color"]), under)
                    need = 3.0 if e["size"] >= 24 or (e["bold"] and e["size"] >= 18) else 4.5
                    if cr < need and e.get("opacity", 1) > 0.9:
                        add("WARN", i, e["id"], f"contrast {cr:.1f}:1 against {under} (need {need}:1)")
                if e["text"].count("**") % 2:
                    add("ERROR", i, e["id"], "unbalanced ** highlight markers")
            if k == "model":
                vb = e["asset"].visible_box(e["cx"], e["cy"], e["d"], e["rot"])
                for t in live:
                    if t["kind"] == "text" and t["z"] < e["z"] and t.get("opacity", 1) > 0.5:
                        ov = _overlap(_text_bbox(t), vb)
                        tb = _text_bbox(t)
                        if ov > 0.12 * max(1, _area(tb)) and t["size"] < 60:
                            add("WARN", i, e["id"], f"3D model covers text '{t['id']}' ({ov / max(1, _area(tb)):.0%})")
            if k == "knockout" and e.get("size") and F.measure(e["word"], e["font"], e["size"], spacing_pt=e["spacing"]) > e["w"] * 0.96:
                add("ERROR", i, e["id"], "knock-out word is wider than its panel")
        # --- text across the edge of a picture / panel ---------------------------
        for t in live:
            if t["kind"] != "text" or t.get("rotation") or t.get("opacity", 1) < 0.5 or t.get("role") == "masked":
                continue
            tb = _text_bbox(t)
            ta = max(1, _area(tb))
            for o in live:
                if o is t or o["z"] >= t["z"] or o.get("opacity", 1) < 0.5 or o.get("role") == "proxy" \
                        or o.get("rotation") or o.get("rx") or o.get("ry"):
                    continue
                if o["kind"] == "image" or (o["kind"] == "shape" and o.get("fill") not in (None, "none")
                                            and o.get("shape") != "path" and not o.get("gradient")):
                    ob = screen_box(o)
                    if (ob[2] - ob[0]) > 0.95 * W and (ob[3] - ob[1]) > 0.95 * H:
                        continue                      # a background, not an object
                    if _area(ob) < 0.02 * W * H:
                        continue
                    frac = _overlap(tb, ob) / ta
                    if 0.08 < frac < 0.92:
                        add("WARN", i, t["id"], f"text runs across the edge of '{o['id']}' ({frac:.0%} on it): "
                                                "keep copy fully on or fully off pictures and panels")
        # --- text over text ----------------------------------------------------
        texts = [e for e in live if e["kind"] == "text" and e.get("opacity", 1) > 0.3 and not e.get("rotation")
                 and e.get("role") != "masked"]
        for a in range(len(texts)):
            for b in range(a + 1, len(texts)):
                ta, tb = _text_bbox(texts[a]), _text_bbox(texts[b])
                ov = _overlap(ta, tb)
                if ov > 0.08 * min(_area(ta), _area(tb)):
                    add("WARN", i, texts[a]["id"], f"overlaps text '{texts[b]['id']}'")
        # --- transition into this slide -----------------------------------------
        if i == 0:
            continue
        chained = slides[i - 1]["slide"].auto is not None
        if not ((0.3 if chained else 0.5) <= s.dur <= 3.6):
            add("WARN", i, "-", f"Morph duration {s.dur}s (0.8-2.2s for moves, up to 3.6s for one hero move)")
        if s.mode != "objects":
            add("WARN", i, "-", f"morph by {s.mode}: PowerPoint cross-fades letters/words; looks clean only when "
                                "the same words/letters just move (no reordering through each other)")
        prev = {e["id"]: e for e in slides[i - 1]["els"]}
        cur = {e["id"]: e for e in sl["els"]}
        leaving = [e for e in sl["els"] if e.get("_ghost") and e["id"] in prev and not prev[e["id"]].get("_ghost")]
        arriving = [e for e in slides[i - 1]["els"] if e.get("_ghost") and e["id"] in cur
                    and not cur[e["id"]].get("_ghost")]
        for e in leaving + arriving:
            st = prev[e["id"]] if e in leaving else cur[e["id"]]       # the visible state
            gh = e
            moved = (abs(_c(st)[0] - _c(gh)[0]) + abs(_c(st)[1] - _c(gh)[1])) > 2 or abs(_sz(st) - _sz(gh)) > 2 \
                or (st.get("cmds") is not None and st.get("cmds") != gh.get("cmds"))
            if e["kind"] == "shape" and e.get("stroke") and e.get("shape") == "path" and _sz(gh) < 8 and _sz(st) > 60:
                add("WARN", i, e["id"], "stroked line collapses to a point: PowerPoint turns it into a thick blob "
                                        "mid-Morph. Let lines fade (exit=fade()) or slide off instead")
            if e["kind"] == "model":
                if not offcanvas(screen_box(gh), 0):
                    add("ERROR", i, e["id"], "3D model ghost is still on the canvas: models cannot fade; move it "
                                             "fully off-canvas (off('left'), fly_past(), ...)")
                continue
            area = _area(screen_box(st))
            invisible = (e["kind"] == "shape" and e.get("fill") and not e.get("gradient") and
                         th.color(e["fill"]) == th.color(s.bg or "bg")) or \
                (e["kind"] == "shape" and not e.get("fill") and e.get("stroke")) or \
                (e["kind"] == "shape" and e.get("gradient")
                 and any(len(st) > 2 and st[2] < 0.95 for st in e["gradient"]["stops"]))   # a scrim / light
            if not moved and area > 0.06 * W * H and not invisible and st.get("role") != "proxy" \
                    and st.get("opacity", 1) > 0.05:
                add("WARN", i, e["id"], f"large {e['kind']} {'leaves' if e in leaving else 'enters'} by fading in "
                                        "place: give it a direction (off(), point(), sink())")
        # copy collisions DURING the transition: simulate Morph (measured easing, fade windows) and look for
        # two legible texts on top of each other at any moment (the classic muddy cross-fade).
        from .preview import ease as _ease
        pv = {e["id"]: e for e in slides[i - 1]["els"]}
        cv = {e["id"]: e for e in sl["els"]}
        tids = [k for k in dict.fromkeys(list(pv) + list(cv))
                if (pv.get(k) or cv.get(k))["kind"] == "text" and (pv.get(k) or cv.get(k)).get("role") != "masked"
                and not (pv.get(k) or cv.get(k)).get("rotation")]

        def _state(k, u):
            a, b = pv.get(k), cv.get(k)
            if a and b:
                t = _ease(u)
                ba, bb = _text_bbox(a), _text_bbox(b)
                box = tuple(x + (y - x) * t for x, y in zip(ba, bb))
                al = a.get("opacity", 1) + (b.get("opacity", 1) - a.get("opacity", 1)) * t
                return box, al
            if a:
                return _text_bbox(a), a.get("opacity", 1) * max(0, 1 - u / 0.25)
            return _text_bbox(b), b.get("opacity", 1) * max(0, (u - 0.43) / 0.57)

        def _static_overlap(x, y):
            for side in (pv, cv):
                if x in side and y in side and not side[x].get("_ghost") and not side[y].get("_ghost"):
                    if _overlap(_text_bbox(side[x]), _text_bbox(side[y])) > 0:
                        return True
            return False

        def _converge(x, y):
            gx, gy = cv.get(x), cv.get(y)
            return gx and gy and gx.get("_ghost") and gy.get("_ghost") and \
                math.hypot(_c(gx)[0] - _c(gy)[0], _c(gx)[1] - _c(gy)[1]) < 12 and _sz(gx) < 40 and _sz(gy) < 40

        def _shape_at(k, u):
            a, b = pv.get(k), cv.get(k)
            if a and b:
                t = _ease(u)
                ba, bb = screen_box(a), screen_box(b)
                return tuple(p + (q - p) * t for p, q in zip(ba, bb)), \
                    a.get("opacity", 1) + (b.get("opacity", 1) - a.get("opacity", 1)) * t
            if a:
                return screen_box(a), a.get("opacity", 1) * max(0, 1 - u / 0.25)
            return screen_box(b), b.get("opacity", 1) * max(0, (u - 0.43) / 0.57)

        sids = [k for k in dict.fromkeys(list(pv) + list(cv)) if (pv.get(k) or cv.get(k))["kind"] in ("shape", "knockout")
                and not (pv.get(k) or cv.get(k)).get("gradient") and (pv.get(k) or cv.get(k)).get("fill")]

        def _hidden(x, y, bx, by, u):
            """True if an opaque shape between the two texts (z-wise) covers their intersection at time u."""
            zx = (pv.get(x) or cv.get(x))["z"]
            zy = (pv.get(y) or cv.get(y))["z"]
            lo, hi = min(zx, zy), max(zx, zy)
            ib = (max(bx[0], by[0]), max(bx[1], by[1]), min(bx[2], by[2]), min(bx[3], by[3]))
            for k in sids:
                z = (pv.get(k) or cv.get(k))["z"]
                if lo < z < hi or (z > hi):
                    sb, so = _shape_at(k, u)
                    if so > 0.85 and _overlap(sb, ib) > 0.85 * max(1, _area(ib)):
                        return True
            return False

        mids = [k for k in dict.fromkeys(list(pv) + list(cv))
                if (pv.get(k) or cv.get(k))["kind"] in ("image", "shape") and k in pv and k in cv
                and (pv[k].get("fill") not in (None, "none") or pv[k]["kind"] == "image")
                and not (pv.get(k) or cv.get(k)).get("gradient")]
        for x in tids:
            a, b = pv.get(x), cv.get(x)
            if not a or a.get("_ghost") or (b is not None and not b.get("_ghost") and b.get("opacity", 1) > 0.1):
                continue                                   # only copy that is leaving
            zt = a["z"]
            for k in mids:
                if pv[k]["z"] >= zt or _area(screen_box(cv[k])) < 0.06 * W * H:
                    continue
                b0 = _overlap(_text_bbox(a), screen_box(pv[k]))
                if b0 > 0.1 * _area(_text_bbox(a)):
                    continue                               # it was already on it
                for u in [j / 20 for j in range(2, 19)]:
                    bx, ax = _state(x, u)
                    sb, so = _shape_at(k, u)
                    if ax >= 0.4 and so > 0.8 and _overlap(bx, sb) > 0.3 * _area(bx):
                        add("WARN", i, x, f"leaving copy sits on '{k}' while it grows under it ({u:.0%}): let the "
                                          "copy leave first (deck.beat) or send it off-canvas")
                        break
        reported = set()
        for xi in range(len(tids)):
            for yi in range(xi + 1, len(tids)):
                x, y = tids[xi], tids[yi]
                if _static_overlap(x, y) or _converge(x, y):
                    continue
                run = 0
                for u in [j / 20 for j in range(1, 20)]:
                    bx, ax = _state(x, u)
                    by, ay = _state(y, u)
                    ov = _overlap(bx, by)
                    hit = min(ax, ay) >= 0.4 and ov > 0.12 * min(_area(bx), _area(by)) and not _hidden(x, y, bx, by, u)
                    run = run + 1 if hit else 0
                    if run >= 2 and (x, y) not in reported:
                        reported.add((x, y))
                        add("WARN", i, x, f"mid-transition collision with '{y}' at {u:.0%} of the Morph: both "
                                          f"legible ({ax:.0%}/{ay:.0%} opacity) on top of each other. Roll them "
                                          "(roll(): old lifts by its height while new rises by the same distance), "
                                          "send the old one off-canvas, or clear it with a beat slide (deck.beat())")
                        break
        # same id but changed text = PowerPoint cross-fades the letters in place
        for eid, e in cur.items():
            a = prev.get(eid)
            if a and e["kind"] == "text" and a["text"] != e["text"] and not e.get("_ghost") and not a.get("_ghost"):
                add("WARN", i, eid, "same id, different words: Morph cross-fades the text in place (muddy). Use a new "
                                    "id with an exit/enter path, or keep the words")
            if a and e["kind"] == "knockout" and a["word"] != e["word"]:
                add("ERROR", i, eid, "knock-out word changes: PowerPoint cannot morph shapes with many holes")
            if a and e["kind"] == "model":
                d = [abs(((y - x + 180) % 360) - 180) for x, y in zip(a["rot"], e["rot"])]
                raw = [abs(y - x) for x, y in zip(a["rot"], e["rot"])]
                if max(d) > 150:
                    add("WARN", i, eid, f"3D rotation step {max(d):.0f} deg on one axis: >150 deg may turn the short "
                                        "way round. Split it over two slides")
                if any(r > 180 for r in raw):
                    add("INFO", i, eid, "rotation wraps past 180 deg: Morph will take the shorter way "
                                        f"({tuple(round(v) for v in d)} deg)")
            if a and not a.get("_ghost") and not e.get("_ghost") and (e["kind"] == "image" or e.get("shape") == "round"):
                def _rr(o):
                    return min(0.5, (o.get("radius") or 0) / max(1e-6, min(o["w"], o["h"])))
                asp_a, asp_b = a["w"] / max(1e-6, a["h"]), e["w"] / max(1e-6, e["h"])
                if abs(_rr(a) - _rr(e)) > 0.1 and abs(math.log(asp_a / asp_b)) > 0.1:
                    add("WARN", i, eid, "corner radius and aspect ratio change together: PowerPoint twists the "
                                        "outline mid-Morph. Keep one fixed (e.g. grow a circle past the canvas "
                                        "corners instead of turning it into a rectangle)")
            if a and e["kind"] == "shape" and a.get("shape") != e.get("shape") and {a.get("shape"), e.get("shape")} - {"rect", "round", "pill"}:
                add("INFO", i, eid, f"shape changes {a.get('shape')} -> {e.get('shape')}: geometry morph, check preview")
            if a and e["kind"] == "shape" and a.get("shape") == "path" and e.get("shape") == "path" \
                    and len(a.get("cmds") or []) != len(e.get("cmds") or []):
                add("WARN", i, eid, "path changes its number of points: Morph falls back to a cross-fade")
        # z-order must not differ between neighbours
        # (resolve() sorts by global z, so this only triggers if someone edits slides by hand)
        if s.auto is not None and s.auto < 0.05 and i + 1 < len(slides) and slides[i + 1]["slide"].dur < 0.4:
            add("WARN", i, "-", "beat slide shorter than 0.4s reads as a glitch")
    return msgs


def _c(e):
    if e["kind"] == "model":
        return (e["cx"], e["cy"])
    return (e["x"] + e["w"] / 2, e["y"] + e["h"] / 2)


def _sz(e):
    return e["d"] if e["kind"] == "model" else e["w"] + e["h"]


def _grow(b, m):
    return (b[0] - m, b[1] - m, b[2] + m, b[3] + m)


def report(deck, slides=None, show_info=False):
    msgs = lint(deck, slides)
    order = {"ERROR": 0, "WARN": 1, "INFO": 2}
    msgs.sort(key=lambda m: (order[m[0]], m[1]))
    lines = []
    for lvl, s, eid, msg in msgs:
        if lvl == "INFO" and not show_info:
            continue
        lines.append(f"{lvl:5} slide {s:>2}  {eid:<14} {msg}")
    errors = sum(1 for m in msgs if m[0] == "ERROR")
    warns = sum(1 for m in msgs if m[0] == "WARN")
    lines.append(f"-- {errors} error(s), {warns} warning(s)")
    return "\n".join(lines), errors, warns
