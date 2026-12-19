"""morphify - add Morph to an EXISTING .pptx without rebuilding it.

    python scripts/morphify.py in.pptx out.pptx [--dur 1.4] [--slides 2-9] [--mode objects]

What it does
  1. Pairs objects across neighbouring slides: same picture (byte hash), same text, or the same kind of
     shape with the same fill. Pairs get matching '!!name' names, so PowerPoint morphs them even when
     they moved, resized, recoloured or were re-cropped (its own guessing misses many of these).
  2. Sets a Morph transition (with a Fade fallback for old viewers) on the chosen slides.
  3. Prints a report: what pairs, and the big objects that will only fade (candidates for a
     re-design with morphkit: give them a place on the neighbouring slide).

It never changes positions, text or design. For real choreography (cameras, 3D, staging), rebuild the
story with morphkit and reuse the deck's images, colours and fonts.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import re
import sys

from lxml import etree
from pptx import Presentation
from pptx.util import Emu

P = "http://schemas.openxmlformats.org/presentationml/2006/main"
MC = "http://schemas.openxmlformats.org/markup-compatibility/2006"
P14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
P159 = "http://schemas.microsoft.com/office/powerpoint/2015/09/main"


def _text(sh):
    if not sh.has_text_frame:
        return ""
    return re.sub(r"\s+", " ", sh.text_frame.text).strip().lower()


def _kind(sh):
    from pptx.shapes.group import GroupShape
    from pptx.shapes.picture import Picture
    if isinstance(sh, Picture) or (hasattr(sh, "image") and _img_hash(sh)):
        return "picture"
    if isinstance(sh, GroupShape):
        return "group"
    if getattr(sh, "has_chart", False) and sh.has_chart:
        return "chart"
    if getattr(sh, "has_table", False) and sh.has_table:
        return "table"
    if sh.has_text_frame and _text(sh):
        return "text"
    return "shape"


def _img_hash(sh):
    try:
        return hashlib.sha1(sh.image.blob).hexdigest()
    except Exception:
        return None


def _fill(sh):
    try:
        f = sh.fill
        if f.type is not None and "SOLID" in str(f.type):
            return str(f.fore_color.rgb)
    except Exception:
        pass
    return None


def _geom(sh):
    try:
        return str(sh.auto_shape_type)
    except Exception:
        return None


def _box(sh, sw, shh):
    try:
        return (sh.left / sw, sh.top / shh, sh.width / sw, sh.height / shh)
    except Exception:
        return (0, 0, 0, 0)


def score(a, b, sw, sh_):
    ka, kb = _kind(a), _kind(b)
    if ka != kb:
        return 0.0
    if ka == "picture":
        ha, hb = _img_hash(a), _img_hash(b)
        return 1.0 if ha and ha == hb else 0.0
    if ka == "text":
        ta, tb = _text(a), _text(b)
        if ta == tb:
            return 0.95
        r = difflib.SequenceMatcher(None, ta, tb).ratio()
        return 0.0   if r < 0.9 else 0.6 * r     # changed words cross-fade in place: only near-identical text pairs
    if ka in ("chart", "table"):
        return 0.0
    if ka == "group":
        return 0.7 if len(a.shapes) == len(b.shapes) else 0.0
    # plain shapes: same geometry and fill; nearer = better
    if _geom(a) != _geom(b):
        return 0.0
    s = 0.62 + (0.1 if _fill(a) and _fill(a) == _fill(b) else 0)        # recolours morph nicely too
    ba, bb = _box(a, sw, sh_), _box(b, sw, sh_)
    d = abs(ba[0] - bb[0]) + abs(ba[1] - bb[1])
    return max(0.0, s - 0.06 * d)


def _set_name(sh, name):
    sh._element.xpath("./*[1]/p:cNvPr")[0].set("name", name)


def _morph_xml(dur_ms, mode):
    return etree.fromstring(
        f'<mc:AlternateContent xmlns:mc="{MC}" xmlns:p="{P}" xmlns:p14="{P14}" xmlns:p159="{P159}">'
        f'<mc:Choice Requires="p159"><p:transition spd="slow" p14:dur="{dur_ms}">'
        f'<p159:morph option="{mode}"/></p:transition></mc:Choice>'
        f'<mc:Fallback><p:transition spd="slow"><p:fade/></p:transition></mc:Fallback></mc:AlternateContent>')


def set_transition(slide, dur, mode="byObject"):
    el = slide._element
    for old in etree.ElementBase.xpath(el, "./p:transition | ./mc:AlternateContent[.//p:transition]",
                                       namespaces={"p": P, "mc": MC}):
        el.remove(old)
    node = _morph_xml(int(dur * 1000), mode)
    # transition goes after cSld / clrMapOvr, before timing / extLst
    anchor = None
    for tag in ("timing", "extLst"):
        f = el.find(f"{{{P}}}{tag}")
        if f is not None:
            anchor = f
            break
    if anchor is not None:
        anchor.addprevious(node)
    else:
        el.append(node)


def _range(spec, n):
    if not spec:
        return list(range(2, n + 1))
    out = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return [i for i in out if 2 <= i <= n]


def morphify(src, dst, dur=1.4, slides=None, mode="objects", quiet=False):
    prs = Presentation(src)
    sw, sh_ = prs.slide_width, prs.slide_height
    n = len(prs.slides)
    targets = _range(slides, n)
    counter = [0]
    report = []

    def new_name():
        counter[0] += 1
        return f"!!m{counter[0]}"

    for i in targets:
        A, B = prs.slides[i - 2], prs.slides[i - 1]
        a_sh, b_sh = list(A.shapes), list(B.shapes)
        cands = []
        for x in a_sh:
            for y in b_sh:
                s = score(x, y, sw, sh_)
                if s >= 0.55:
                    cands.append((s, id(x), id(y), x, y))
        cands.sort(key=lambda c: -c[0])
        used_a, used_b, pairs = set(), set(), []
        for s, ia, ib, x, y in cands:
            if ia in used_a or ib in used_b:
                continue
            used_a.add(ia)
            used_b.add(ib)
            pairs.append((x, y, s))
        paired_b = {id(y) for _, y, _ in pairs}
        taken = {y.name for y in b_sh if id(y) not in paired_b}       # names of B objects we do not touch
        for x, y, s in pairs:
            nm = x.name if x.name.startswith("!!") else new_name()
            if nm in taken:                     # an unrelated object on B already carries this name
                continue
            _set_name(x, nm)
            _set_name(y, nm)
        set_transition(B, dur, {"objects": "byObject", "words": "byWord", "chars": "byChar"}[mode])
        big_fades = []
        for sh in a_sh:
            if id(sh) not in used_a:
                bx = _box(sh, sw, sh_)
                if bx[2] * bx[3] > 0.08:
                    big_fades.append(f"out: {sh.name} ({_kind(sh)})")
        for sh in b_sh:
            if id(sh) not in used_b:
                bx = _box(sh, sw, sh_)
                if bx[2] * bx[3] > 0.08:
                    big_fades.append(f"in:  {sh.name} ({_kind(sh)})")
        report.append((i, len(pairs), big_fades))
    prs.save(dst)
    if not quiet:
        for i, k, fades in report:
            print(f"slide {i:2d}: {k} pairs morph" + ("" if not fades else "; large objects that only fade:"))
            for f in fades:
                print("            " + f)
        print("wrote", dst)
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--dur", type=float, default=1.4, help="Morph duration in seconds (default 1.4)")
    ap.add_argument("--slides", help="slides that get Morph INTO them, e.g. 2-6,9 (default: all but the first)")
    ap.add_argument("--mode", default="objects", choices=["objects", "words", "chars"])
    a = ap.parse_args()
    morphify(a.src, a.dst, a.dur, a.slides, a.mode)
