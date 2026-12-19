"""Bundled OFL fonts (embedded into every deck so it looks identical on any machine), exact text
measuring, and PowerPoint's text placement model.

Placement model (calibrated on PowerPoint for Mac exports): a paragraph line with spacing `ls`
(1.0 = single) is L = 1.2 * size * ls tall and its first baseline sits at
L * ascent / (ascent + descent) below the top of the text box (zero insets)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

FONT_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"

FAMILIES = {
    # family name used in the deck: {slot: file}
    "Anton": {"regular": "Anton-Regular.ttf"},
    "Instrument Serif": {"regular": "InstrumentSerif-Regular.ttf", "italic": "InstrumentSerif-Italic.ttf"},
    "Inter": {"regular": "Inter-Regular.ttf", "bold": "Inter-Bold.ttf"},
    "Inter Display": {"regular": "InterDisplay-SemiBold.ttf", "bold": "InterDisplay-ExtraBold.ttf"},
    "Space Grotesk": {"regular": "SpaceGrotesk-Medium.ttf", "bold": "SpaceGrotesk-Bold.ttf"},
    "Poppins": {"regular": "Poppins-Regular.ttf", "bold": "Poppins-Bold.ttf"},
}
PX_PER_PT = 2.0     # 1920 px canvas = 960 pt


def font_path(family, bold=False, italic=False):
    fam = FAMILIES.get(family)
    if fam is None:
        raise KeyError(f"font '{family}' is not bundled; use one of {sorted(FAMILIES)} "
                       f"(or register_font(family, regular=..., bold=...))")
    slot = ("boldItalic" if bold and italic else "bold" if bold else "italic" if italic else "regular")
    f = fam.get(slot) or fam.get("bold" if bold else "regular") or fam["regular"]
    return str(FONT_DIR / f) if not Path(f).is_absolute() else f


def register_font(family, regular, bold=None, italic=None, boldItalic=None):
    """Add your own TrueType (.ttf with glyf outlines) font. Variable / CFF (.otf) fonts cannot be embedded."""
    FAMILIES[family] = {k: str(v) for k, v in dict(regular=regular, bold=bold, italic=italic,
                                                       boldItalic=boldItalic).items() if v}


@lru_cache(maxsize=64)
def _tt(path):
    from fontTools.ttLib import TTFont
    f = TTFont(path)
    upm = f["head"].unitsPerEm
    cmap = f.getBestCmap()
    hmtx = f["hmtx"].metrics
    hh = f["hhea"]
    os2 = f["OS/2"]
    kern = {}
    try:   # pairwise kerning from the simplest GPOS format (good enough for headlines)
        gpos = f["GPOS"].table
        for lookup in gpos.LookupList.Lookup:
            if lookup.LookupType != 2:
                continue
            for st in lookup.SubTable:
                if getattr(st, "Format", 0) == 1 and hasattr(st, "PairSet"):
                    for g1, ps in zip(st.Coverage.glyphs, st.PairSet):
                        for pvr in ps.PairValueRecord:
                            v = getattr(pvr.Value1, "XAdvance", 0) if pvr.Value1 else 0
                            if v:
                                kern[(g1, pvr.SecondGlyph)] = v
    except Exception:
        pass
    return dict(upm=upm, cmap=cmap, hmtx=hmtx, asc=hh.ascent / upm, desc=abs(hh.descent) / upm,
                cap=getattr(os2, "sCapHeight", 0) / upm or 0.7, xh=getattr(os2, "sxHeight", 0) / upm or 0.5,
                kern=kern)


def metrics(family, bold=False, italic=False):
    m = _tt(font_path(family, bold, italic))
    return {k: m[k] for k in ("asc", "desc", "cap", "xh")}


def measure(text, family, size_pt, bold=False, italic=False, spacing_pt=0.0):
    """Width in px of one line (letter spacing in pt is added after every character, as PowerPoint does)."""
    m = _tt(font_path(family, bold, italic))
    s = size_pt * PX_PER_PT / m["upm"]
    w, prev = 0.0, None
    for ch in text:
        g = m["cmap"].get(ord(ch)) or m["cmap"].get(0x20)
        w += m["hmtx"].get(g, (m["upm"] * 0.5, 0))[0]
        if prev is not None:
            w += m["kern"].get((prev, g), 0)
        prev = g
    return w * s + spacing_pt * PX_PER_PT * len(text)


def line_height(family, size_pt, ls=1.0):
    return 1.2 * size_pt * PX_PER_PT * ls


def first_baseline(family, size_pt, ls=1.0, bold=False, italic=False):
    m = metrics(family, bold, italic)
    return line_height(family, size_pt, ls) * m["asc"] / (m["asc"] + m["desc"])


def box_top_for_cap(cap_top, family, size_pt, ls=1.0, bold=False, italic=False):
    """y of the text box so the capitals of the first line start exactly at cap_top (pixel-perfect alignment)."""
    m = metrics(family, bold, italic)
    return cap_top - (first_baseline(family, size_pt, ls, bold, italic) - m["cap"] * size_pt * PX_PER_PT)


def cap_height_px(family, size_pt, bold=False, italic=False):
    return metrics(family, bold, italic)["cap"] * size_pt * PX_PER_PT


def wrap(text, family, size_pt, width_px, bold=False, italic=False, spacing_pt=0.0):
    """Greedy word wrap with the real font metrics -> list of lines (how PowerPoint will break them, +-1 word)."""
    lines = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            t = word if not cur else cur + " " + word
            if measure(t, family, size_pt, bold, italic, spacing_pt) <= width_px * 0.985 or not cur:
                cur = t
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
    return lines


def fit_size(text, family, width_px, bold=False, italic=False, spacing_pt=0.0, max_pt=400):
    """Largest size (pt) at which one line of text fits width_px."""
    w = measure(text, family, 100, bold, italic, spacing_pt * 0) + spacing_pt * PX_PER_PT * len(text)
    return min(max_pt, 100 * (width_px - spacing_pt * PX_PER_PT * len(text)) / max(1, w - spacing_pt * PX_PER_PT * len(text)))
