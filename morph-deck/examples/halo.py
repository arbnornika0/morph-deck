"""HALO - product launch in the 'midnight' style: a real 3D phone (your own screenshot on its display),
camera moves, a UI card that steps out of the screen, 3D card flips and a morphing line chart.
Run:  python examples/halo.py"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from morphkit import *  # noqa: E402
from morphkit.fonts import font_path  # noqa: E402

OUT = ROOT / "out"
OUT.mkdir(exist_ok=True)


# ---------------------------------------------------------------- the app screenshot (use your own PNG instead)
def app_screen(path):
    W_, H_ = 720, 1560
    im = Image.new("RGB", (W_, H_), (7, 11, 26))
    d = ImageDraw.Draw(im)
    for y in range(H_):
        t = y / H_
        d.line([(0, y), (W_, y)], fill=(int(7 + 10 * t), int(11 + 8 * t), int(26 + 30 * t)))
    glow = Image.new("L", (W_, H_), 0)
    ImageDraw.Draw(glow).ellipse([-200, 180, 900, 1000], fill=140)
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    im = Image.composite(Image.new("RGB", (W_, H_), (60, 70, 190)), im, glow)
    d = ImageDraw.Draw(im)
    fb = lambda s: ImageFont.truetype(font_path("Inter Display"), s)
    fr = lambda s: ImageFont.truetype(font_path("Inter"), s)
    d.text((56, 110), "9:41", font=fr(30), fill=(238, 242, 255))
    d.text((56, 220), "Good morning, Mia", font=fr(34), fill=(138, 147, 181))
    d.text((56, 270), "CHF 12,480", font=fb(96), fill=(238, 242, 255))
    d.text((56, 390), "+ 2.4 % this month", font=fr(30), fill=(91, 231, 255))
    # balance card
    d.rounded_rectangle([40, 470, 680, 820], radius=44, fill=(91, 231, 255))
    d.text((84, 512), "HALO CARD", font=fb(30), fill=(7, 11, 26))
    d.text((84, 700), "•••• 4417", font=fr(36), fill=(7, 11, 26))
    d.ellipse([560, 690, 620, 750], fill=(7, 11, 26))
    # spending ring
    d.arc([60, 880, 300, 1120], 0, 360, fill=(40, 48, 80), width=26)
    d.arc([60, 880, 300, 1120], -90, 170, fill=(139, 92, 255), width=26)
    d.text((340, 930), "Spent", font=fr(30), fill=(138, 147, 181))
    d.text((340, 975), "CHF 1,920", font=fb(54), fill=(238, 242, 255))
    d.text((340, 1050), "of 2,800 budget", font=fr(28), fill=(138, 147, 181))
    for i, (n, a) in enumerate([("Coop", "– 48.20"), ("SBB", "– 12.80"), ("Salary", "+ 6,450.00")]):
        y = 1190 + i * 110
        d.rounded_rectangle([40, y, 680, y + 92], radius=26, fill=(17, 24, 52))
        d.text((84, y + 28), n, font=fr(32), fill=(238, 242, 255))
        d.text((660, y + 28), a, font=fr(32), fill=(91, 231, 255) if a.startswith("+") else (238, 242, 255), anchor="ra")
    im.save(path)
    return path


SCREEN = app_screen(OUT / "halo_screen.png")
PHONE = phone(Image.open(SCREEN), body="#101320", frame="#2A2F45", name="3D model of the HALO phone")
deck = Deck("midnight", title="HALO")
DISP, BODY = "Inter Display", "Inter"
GLOW_BG = {"stops": [(0, "#16204A"), (1, "#070B1A")], "radial": True}


def backdrop():
    return shape("bg", -200, -200, W + 400, H + 400, "bg", gradient=GLOW_BG, z=0)


def orb_glow(cx, cy, r, color="accent2", a=0.45, id="halo_glow"):
    return glow(id, cx, cy, r, color, alpha=a)


brand = label("brand", "HALO", 96, 64, size=14, color="text", spacing=8, font=DISP)

# 0 - darkness, a seed of light ------------------------------------------------------------------
deck.slide(notes="Click: the glow blooms, the phone rises.").add(
    backdrop(), orb_glow(960, 560, 40, a=0.0))

# 1 - title + phone rising ------------------------------------------------------------------------
deck.slide(dur=2.2).add(
    backdrop(), orb_glow(1340, 560, 520), brand,
    text("t1", "Money,\nfinally calm.", 96, cap=300, size=100, font=DISP, color="text", ls=0.95,
         enter=rise(120), exit=off("left", fade=True)),
    text("s1", "HALO sorts every franc the moment it lands: bills, savings, the fun part.", 96, 730, w=520, size=18,
         color="muted", ls=1.4, exit=off("left", fade=True)),
    model("phone", PHONE, 1420, 560, 520, rot=(8, -28, 4), enter=path(dy=1200, drot=(0, -140, 0))),
)

# 2 - the phone turns to face you, copy steps aside -----------------------------------------------
deck.slide(dur=1.8).add(
    backdrop(), orb_glow(960, 540, 600, a=0.35), brand,
    label("k2", "ONE SCREEN", 1300, 380, color="accent"),
    text("t2", "Everything you have, at a glance.", 1300, cap=430, w=500, size=44, font=DISP, color="text", ls=1.05),
    label("k2b", "WHAT YOU SEE", 120, 380, color="accent"),
    text("s2", "Balance, budget and the next bill. Nothing else on the home screen.", 120, 430, w=440, size=18,
         color="muted", ls=1.4),
    model("phone", PHONE, 960, 560, 470, rot=(0, 0, 0)),
).stagger("k2", "t2", "k2b", "s2", dur=0.9)       # the phone turns first, then the copy arrives

# 3 - camera dives into the card on the screen; the card steps out into the room -----------------
# The phone's screen texture is mapped onto the display; at this zoom the card on it sits exactly here:
SX, SY = 537.0, -208.5                      # screen top-left on the slide (px)
KX, KY = 846 / 720, 1809 / 1560             # texture px -> slide px
ON_SCREEN = dict(x=SX + 40 * KX, y=SY + 470 * KY, w=640 * KX, h=350 * KY)
deck.slide(dur=1.6, auto=0).add(
    backdrop(), brand,
    model("phone", PHONE, 960, 696, 900, rot=(0, 0, 0)),
)
# proxy hand-off: a flat copy of the on-screen card fades in exactly on top of the screen (invisible swap),
# so the next Morph can lift a real, crisp vector card out of the 3D phone.
from fontTools.ttLib import TTFont  # noqa: E402


def cap_off(fam, px):          # PIL draws text from the ascender line; return the cap top offset in px
    f = TTFont(font_path(fam))
    return (f["hhea"].ascent - f["OS/2"].sCapHeight) * px / f["head"].unitsPerEm


def slot(cy, k):
    """Empty card holder on the phone screen (phone centred at (960, cy), scaled k vs. the 900px view)."""
    return shape("slot", 960 + (ON_SCREEN["x"] - 960) * k, cy + (ON_SCREEN["y"] - 696) * k, ON_SCREEN["w"] * k,
                 ON_SCREEN["h"] * k, "#141A3E", kind="round", radius=44 * KX * k, z=39, role="proxy",
                 stroke=("#2A3572", 2 * k), opacity=1.0)


deck.beat(dur=0.45, add=[
    # fill sampled from PowerPoint's own render of the screen (lit texture), so the swap is invisible;
    # the next Morph brightens it to the accent as the card lifts out
    shape("card", **ON_SCREEN, fill="#6AE7F1", kind="round", radius=44 * KX, z=40, role="proxy"),
    text("cardname", "HALO CARD", SX + 84 * KX, cap=SY + (512 + cap_off("Inter Display", 30)) * KY,
         size=30 * KY / 2, font=DISP, color="ink", z=41, role="proxy"),
    text("cardnum", "•••• 4417", SX + 84 * KX, cap=SY + (700 + cap_off("Inter", 36)) * KY,
         size=36 * KY / 2, font=BODY, color="ink", z=41, role="proxy"),
    shape("chip", SX + 560 * KX, SY + 690 * KY, 60 * KX, 60 * KY, "ink", kind="ellipse", z=41, role="proxy"),
])
deck.beat(dur=0.4, add=[slot(696, 1.0)])     # the empty holder slides in UNDER the opaque card: invisible
CARD = dict(x=460, y=190, w=1000, h=560)
deck.slide(dur=1.8).add(
    backdrop(), brand,
    model("phone", PHONE, 960, 2300, 540, rot=(0, 0, 0), exit=path(dy=600)),
    dict(slot(2300, 540 / 900), exit=path(dy=600)),
    shape("card", **CARD, fill="accent", kind="round", radius=64, z=40, glow=(70, "accent", 0.3)),
    text("cardname", "HALO CARD", 530, cap=260, size=34, font=DISP, color="ink", z=41),
    text("cardnum", "•••• 4417", 530, cap=660, size=44, font=BODY, color="ink", z=41),
    shape("chip", 1330, 640, 70, 70, "ink", kind="ellipse", z=41),
    label("k3", "THE CARD", 460, 812, color="accent", z=42),
    text("t3", "Spends from the right pot,\nautomatically.", 460, cap=852, size=34, font=DISP, color="text", z=42,
         ls=1.1),
).stagger("k3", "t3", dur=0.8)

# 4 - the card flips; three rule cards fan in with 3D tilt ----------------------------------------
RULES = [("01", "Bills first", "Rent and insurance are set aside on payday."),
         ("02", "Save the rest", "Whatever is left after a week rounds up into savings."),
         ("03", "Spend freely", "The fun pot is yours. No guilt, no spreadsheets.")]
s4 = deck.slide(dur=1.9)
s4.add(backdrop(), brand,
       shape("card", 120, 300, 520, 300, fill="accent", kind="round", radius=40, z=40, ry=0, exit=off("left")),
       text("cardname", "HALO CARD", 160, cap=340, size=22, font=DISP, color="ink", z=41, exit=off("left")),
       text("cardnum", "•••• 4417", 160, cap=540, size=26, font=BODY, color="ink", z=41, exit=off("left")),
       shape("chip", 560, 528, 40, 40, "ink", kind="ellipse", z=41, exit=off("left")),
       text("t4", "Three rules.\nZero effort.", 120, cap=690, size=40, font=DISP, color="text", z=42, ls=1.05,
            exit=off("left")),
       label("k3", "THE CARD", 120, 640, color="accent", z=42, exit=off("left")))
s4.stagger("t4", dur=0.7)
for i, (n, h, b) in enumerate(RULES):
    x = 760 + i * 350
    s4.add(shape(f"r{i}", x, 300, 320, 620, "surface", kind="round", radius=32, z=30,
                 enter=path(dx=900 + i * 260, ry=-70, opacity=0), exit=path(dy=900, rx=-60, opacity=0)),
           text(f"rn{i}", n, x + 36, cap=344, size=20, font=DISP, color="accent", z=31,
                enter=path(dx=900 + i * 260, opacity=0)),
           text(f"rh{i}", h, x + 36, cap=640, size=22, font=DISP, color="text", z=31,
                enter=path(dx=900 + i * 260, opacity=0)),
           text(f"rb{i}", b, x + 36, 690, w=250, size=16, color="muted", ls=1.4, z=31,
                enter=path(dx=900 + i * 260, opacity=0)))

# 5 - savings curve: the line morphs from flat to growing, the cards tilt away --------------------
def curve(vals):
    return line_chart("curve", vals, 200, 380, 1520, 420, color="accent", width=7, vmin=1, vmax=12.9)


s5 = deck.slide(dur=2.0)
s5.add(backdrop(), brand,
       label("k5", "AFTER 12 MONTHS", 200, 230, color="accent", exit=point(960, 470)),
       text("t5", "Savings that build themselves.", 200, cap=270, size=54, font=DISP, color="text", exit=point(960, 470)),
       dict(curve([1, 1.4, 2.1, 2.6, 3.8, 4.4, 5.9, 6.6, 8.2, 9.1, 11.4, 12.9]), exit=fade()),
       text("v5", "CHF 6,480", right(1720, "CHF 6,480", DISP, 64), cap=880, size=64, font=DISP, color="text",
            exit=point(960, 470)),
       text("v5l", "saved without thinking about it", right(1720, "saved without thinking about it", BODY, 16), 1000,
            size=16, color="muted", exit=point(960, 470)))
s5.stagger("k5", "t5", "v5", dur=0.9)         # the rule cards drop and the line draws itself; then the numbers land
for e in s4.els:
    if e["id"].startswith(("rn", "rh", "rb")):
        e["exit"] = path(dy=900, opacity=0)

# before the curve: same curve flat on the previous slide (so it morphs up)
s4.add(dict(curve([1] * 12), opacity=0.0))

# 6 - pull back: everything shrinks into the app icon --------------------------------------------
deck.slide(dur=2.0).add(
    backdrop(), orb_glow(960, 470, 380, a=0.5),
    shape("icon", 860, 370, 200, 200, "accent", kind="round", radius=48, z=40, glow=(40, "accent", 0.45),
          enter=point(960, 470)),
    text("logo", "HALO", 0, cap=640, w=W, size=72, font=DISP, color="text", align="center", spacing=18),
    text("cta", "Available in spring. halo.example", 0, cap=800, w=W, size=18, font=BODY, color="muted", align="center"),
).stagger("logo", "cta", dur=0.9)

if __name__ == "__main__":
    build(deck, str(OUT / "halo.pptx"))
