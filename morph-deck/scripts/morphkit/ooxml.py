"""Low-level OOXML pieces: namespaces, fills, effects, 3D rotation of shapes, custom geometry,
Morph transitions and TrueType font embedding (EOT parts that PowerPoint reads)."""
from __future__ import annotations

import re
import shutil
import struct
import tempfile
import zipfile
from pathlib import Path

NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "p14": "http://schemas.microsoft.com/office/powerpoint/2010/main",
    "p159": "http://schemas.microsoft.com/office/powerpoint/2015/09/main",
    "a16": "http://schemas.microsoft.com/office/drawing/2014/main",
}
A = NS["a"]
EMU_PX = 6350          # the canvas is 1920 x 1080 px = 12192000 x 6858000 EMU


def emu(px):
    return int(round(px * EMU_PX))


# --------------------------------------------------------------------------- colour
def hex6(c):
    c = c.lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return c.upper()


def clr(c, alpha=1.0):
    a = "" if alpha >= 0.999 else f'<a:alpha val="{int(round(max(0, alpha) * 100000))}"/>'
    return f'<a:srgbClr val="{hex6(c)}">{a}</a:srgbClr>'


def solid(c, alpha=1.0):
    return f"<a:solidFill>{clr(c, alpha)}</a:solidFill>"


def gradient(g, alpha=1.0):
    """g = {"stops": [(pos0..1, colour), ...], "angle": deg} or {"stops": [...], "radial": True}"""
    gs = "".join(f'<a:gs pos="{int(st[0] * 100000)}">{clr(st[1], alpha * (st[2] if len(st) > 2 else 1.0))}</a:gs>'
                 for st in g["stops"])
    if g.get("radial"):
        shade = ('<a:path path="circle"><a:fillToRect l="50000" t="50000" r="50000" b="50000"/></a:path>'
                 '<a:tileRect/>')
    else:
        shade = f'<a:lin ang="{int((g.get("angle", 90) % 360) * 60000)}" scaled="0"/>'
    return f'<a:gradFill rotWithShape="1"><a:gsLst>{gs}</a:gsLst>{shade}</a:gradFill>'


def line(stroke, alpha=1.0):
    """stroke = (colour, width_px) or None"""
    if not stroke:
        return "<a:ln><a:noFill/></a:ln>"
    c, w = stroke[0], stroke[1]
    return f'<a:ln w="{int(w * 9525)}" cap="rnd">{solid(c, alpha)}<a:round/></a:ln>'


def effects(glow=None, shadow=None, soft=None):
    """glow=(radius_px, colour, alpha); shadow=(blur_px, dist_px, angle_deg, colour, alpha); soft=radius_px"""
    parts = []
    if glow:
        r, c, a = (list(glow) + [None, None])[:3]
        parts.append(f'<a:glow rad="{emu(r)}">{clr(c or "#FFFFFF", a if a is not None else 0.6)}</a:glow>')
    if shadow:
        b, d, ang, c, a = shadow
        parts.append(f'<a:outerShdw blurRad="{emu(b)}" dist="{emu(d)}" dir="{int(ang * 60000)}" algn="ctr" '
                     f'rotWithShape="0">{clr(c, a)}</a:outerShdw>')
    if soft:
        parts.append(f'<a:softEdge rad="{emu(soft)}"/>')
    return f"<a:effectLst>{''.join(parts)}</a:effectLst>" if parts else ""


def scene3d(rx=0.0, ry=0.0, rz=0.0, persp="perspectiveRelaxed"):
    """3D rotation of a flat shape (card flip). ry turns around the vertical axis, rx tilts top/bottom.
    Verified: Morph interpolates these smoothly with perspective."""
    lat, lon, rev = (int(round((v % 360) * 60000)) % 21600000 for v in (rx, ry, rz))
    return (f'<a:scene3d><a:camera prst="{persp}"><a:rot lat="{lat}" lon="{lon}" rev="{rev}"/></a:camera>'
            f'<a:lightRig rig="threePt" dir="t"/></a:scene3d>')


def custgeom(w_px, h_px, cmds):
    """cmds: list of ('M',(x,y)) ('L',(x,y)) ('Q',c,p) ('C',c1,c2,p) ('Z',) in px relative to the shape box,
    plus ('arcTo', wR, hR, stAng, swAng). Even-odd style holes: draw holes with opposite winding."""
    def P(p):
        return f'<a:pt x="{emu(p[0])}" y="{emu(p[1])}"/>'
    out = []
    for c in cmds:
        k = c[0]
        if k == "M":
            out.append(f"<a:moveTo>{P(c[1])}</a:moveTo>")
        elif k == "L":
            out.append(f"<a:lnTo>{P(c[1])}</a:lnTo>")
        elif k == "Q":
            out.append(f"<a:quadBezTo>{P(c[1])}{P(c[2])}</a:quadBezTo>")
        elif k == "C":
            out.append(f"<a:cubicBezTo>{P(c[1])}{P(c[2])}{P(c[3])}</a:cubicBezTo>")
        elif k == "arcTo":
            out.append(f'<a:arcTo wR="{emu(c[1])}" hR="{emu(c[2])}" stAng="{int(c[3] * 60000)}" swAng="{int(c[4] * 60000)}"/>')
        elif k == "Z":
            out.append("<a:close/>")
    return (f'<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="0" t="0" r="r" b="b"/>'
            f'<a:pathLst><a:path w="{emu(w_px)}" h="{emu(h_px)}">{"".join(out)}</a:path></a:pathLst></a:custGeom>')


def rounded_rect_cmds(w, h, r):
    r = max(0.0, min(r, w / 2, h / 2))
    if r <= 0:
        return [("M", (0, 0)), ("L", (w, 0)), ("L", (w, h)), ("L", (0, h)), ("Z",)]
    return [("M", (r, 0)), ("L", (w - r, 0)), ("arcTo", r, r, 270, 90), ("L", (w, h - r)), ("arcTo", r, r, 0, 90),
            ("L", (r, h)), ("arcTo", r, r, 90, 90), ("L", (0, r)), ("arcTo", r, r, 180, 90), ("Z",)]


# --------------------------------------------------------------------------- transitions
def transition(dur, mode="objects", auto=None):
    """Morph transition (falls back to Fade on old PowerPoint). auto: seconds before auto-advance.
    advTm="0" is silently ignored by PowerPoint's video export, so 0 becomes 10 ms."""
    adv = "" if auto is None else f' advTm="{max(10, int(round(auto * 1000)))}"'
    opt = {"objects": "byObject", "words": "byWord", "chars": "byChar"}[mode]
    ms = int(round(dur * 1000))
    return (f'<mc:AlternateContent xmlns:mc="{NS["mc"]}"><mc:Choice xmlns:p159="{NS["p159"]}" Requires="p159">'
            f'<p:transition xmlns:p="{NS["p"]}" xmlns:p14="{NS["p14"]}" spd="slow" p14:dur="{ms}"{adv}>'
            f'<p159:morph option="{opt}"/></p:transition></mc:Choice><mc:Fallback>'
            f'<p:transition xmlns:p="{NS["p"]}" spd="slow"{adv}><p:fade/></p:transition></mc:Fallback>'
            f'</mc:AlternateContent>')


def fade_transition(dur=0.6, auto=None):
    adv = "" if auto is None else f' advTm="{max(10, int(round(auto * 1000)))}"'
    return (f'<mc:AlternateContent xmlns:mc="{NS["mc"]}"><mc:Choice xmlns:p14="{NS["p14"]}" Requires="p14">'
            f'<p:transition xmlns:p="{NS["p"]}" xmlns:p14="{NS["p14"]}" spd="med" p14:dur="{int(dur * 1000)}"{adv}>'
            f'<p:fade/></p:transition></mc:Choice><mc:Fallback><p:transition xmlns:p="{NS["p"]}" spd="med"{adv}>'
            f'<p:fade/></p:transition></mc:Fallback></mc:AlternateContent>')


# --------------------------------------------------------------------------- font embedding
def ttf_to_eot(ttf_path):
    """Uncompressed EOT (v0x00020001) wrapping the TrueType file - what PowerPoint stores in ppt/fonts/*.fntdata."""
    from fontTools.ttLib import TTFont
    data = Path(ttf_path).read_bytes()
    f = TTFont(ttf_path)
    os2, head, name = f["OS/2"], f["head"], f["name"]

    def nm(i):
        s = name.getDebugName(i) or ""
        b = s.encode("utf-16-le")
        return struct.pack("<H", len(b)) + b

    panose = os2.panose
    pan = bytes([panose.bFamilyType, panose.bSerifStyle, panose.bWeight, panose.bProportion, panose.bContrast,
                 panose.bStrokeVariation, panose.bArmStyle, panose.bLetterForm, panose.bMidline, panose.bXHeight])
    italic = 1 if (os2.fsSelection & 1) else 0
    body = (struct.pack("<II", len(data), 0x00020001) + struct.pack("<I", 0) + pan + bytes([1, italic])
            + struct.pack("<I", os2.usWeightClass) + struct.pack("<H", 0) + struct.pack("<H", 0x504C)
            + struct.pack("<IIII", os2.ulUnicodeRange1, os2.ulUnicodeRange2, os2.ulUnicodeRange3, os2.ulUnicodeRange4)
            + struct.pack("<II", os2.ulCodePageRange1, getattr(os2, "ulCodePageRange2", 0))
            + struct.pack("<I", head.checkSumAdjustment) + b"\0" * 16
            + struct.pack("<H", 0) + nm(1) + struct.pack("<H", 0) + nm(2) + struct.pack("<H", 0) + nm(5)
            + struct.pack("<H", 0) + nm(4) + struct.pack("<H", 0) + struct.pack("<H", 0))
    total = 4 + len(body) + len(data)
    return struct.pack("<I", total) + body + data


def embed_fonts(pptx_path, fonts):
    """fonts: [{"typeface": "Inter", "regular": path, "bold": path, "italic": path, "boldItalic": path}, ...]"""
    if not fonts:
        return
    src = Path(pptx_path)
    tmp = Path(tempfile.mkdtemp()) / "x.pptx"
    with zipfile.ZipFile(src) as zin:
        items = {n: zin.read(n) for n in zin.namelist()}
    rels_name = "ppt/_rels/presentation.xml.rels"
    rels = items[rels_name].decode()
    pres = items["ppt/presentation.xml"].decode()
    ct = items["[Content_Types].xml"].decode()
    if 'Extension="fntdata"' not in ct:
        ct = ct.replace("<Default ", '<Default Extension="fntdata" ContentType="application/x-fontdata"/><Default ', 1)
    if 'Extension="glb"' not in ct and any(n.endswith(".glb") for n in items):
        ct = ct.replace("<Default ", '<Default Extension="glb" ContentType="model/gltf.binary"/><Default ', 1)
    ct = re.sub(r'<Override PartName="/ppt/media/[^"]+\.glb"[^>]*/>', "", ct)
    rid_n = max([int(x) for x in re.findall(r'Id="rId(\d+)"', rels)] + [0]) + 1
    entries, k = [], 1
    for f in fonts:
        slots = []
        for slot in ("regular", "bold", "italic", "boldItalic"):
            if f.get(slot):
                part = f"ppt/fonts/font{k}.fntdata"
                k += 1
                items[part] = ttf_to_eot(f[slot])
                rid = f"rId{rid_n}"
                rid_n += 1
                rels = rels.replace("</Relationships>", f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/'
                                    f'officeDocument/2006/relationships/font" Target="fonts/{Path(part).name}"/></Relationships>')
                slots.append(f'<p:{slot} r:id="{rid}"/>')
        entries.append(f'<p:embeddedFont><p:font typeface="{f["typeface"]}"/>{"".join(slots)}</p:embeddedFont>')
    lst = f'<p:embeddedFontLst>{"".join(entries)}</p:embeddedFontLst>'
    pres = re.sub(r"<p:embeddedFontLst>.*?</p:embeddedFontLst>", "", pres, flags=re.S)
    pres = re.sub(r"(<p:notesSz[^>]*/>)", r"\1" + lst, pres, count=1)
    if "embedTrueTypeFonts" not in pres:
        pres = pres.replace("<p:presentation ", '<p:presentation embedTrueTypeFonts="1" ', 1)
    items[rels_name] = rels.encode()
    items["ppt/presentation.xml"] = pres.encode()
    items["[Content_Types].xml"] = ct.encode()
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for n in ["[Content_Types].xml"] + [n for n in items if n != "[Content_Types].xml"]:
            zout.writestr(n, items[n])
    shutil.move(str(tmp), src)
