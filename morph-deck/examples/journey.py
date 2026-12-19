"""JOURNEY - editorial travel story: a photo opens from a circle to full bleed, Ken Burns between
captions that roll, the photo shrinks into the first stop of a route the camera travels along, and the
film ends in a blob. Uses your own photo: replace PHOTO.
Run:  python examples/journey.py"""
import math
import random
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from morphkit import *  # noqa: E402

OUT = ROOT / "out"
OUT.mkdir(exist_ok=True)


def stand_in_photo(path):
    """A dusk mountain picture so the example runs offline. Use a real photo in your decks."""
    W_, H_ = 2400, 1600
    im = Image.new("RGB", (W_, H_))
    d = ImageDraw.Draw(im)
    for y in range(H_):
        t = y / H_
        d.line([(0, y), (W_, y)], fill=(int(240 - 120 * t), int(170 - 90 * t), int(120 - 30 * t)))
    sun = Image.new("L", (W_, H_), 0)
    ImageDraw.Draw(sun).ellipse([1500, 380, 1820, 700], fill=255)
    im = Image.composite(Image.new("RGB", (W_, H_), (255, 226, 180)), im, sun.filter(ImageFilter.GaussianBlur(6)))
    rnd = random.Random(3)
    for k, (base, col) in enumerate([(820, (150, 90, 90)), (980, (95, 60, 75)), (1150, (55, 38, 55)), (1320, (28, 22, 34))]):
        pts = [(0, H_)]
        for x in range(0, W_ + 40, 40):
            pts.append((x, base - 160 * math.sin(x / (260 + 90 * k) + k) - 70 * math.sin(x / 90 + k * 2) * rnd.random()))
        pts.append((W_, H_))
        ImageDraw.Draw(im).polygon(pts, fill=col)
    im.save(path, quality=92)
    return str(path)


deck = Deck("editorial", title="Seven Days in the Dolomites")
PHOTO = stand_in_photo(OUT / "dolomites.jpg")
D, B = "Instrument Serif", "Inter"

# 1 - calm start
deck.slide().add(shape("paper", 0, 0, W, H, "bg", z=0))

# 2 - the photo opens as a window in the paper, title in serif
deck.slide(dur=2.0).add(
    shape("paper", 0, 0, W, H, "bg", z=0),
    image("photo", PHOTO, 1120, 180, 720, 720, zoom=1.0, radius=360, enter=point(1480, 540)),
    label("kick", "A TRAVEL JOURNAL  ·  2026", 96, 380, color="accent"),
    text("t1", "Seven days\nin the **Dolomites**", 96, cap=440, size=84, font=D, ls=0.95, hl="accent"),
).stagger("kick", "t1", dur=0.9)

deck.beat(drop=("kick", "t1"), dur=0.6)            # the title clears before the photo opens up

# 3 - iris: the circle grows past the canvas corners (same id, stays a circle -> the outline never
#     twists; changing radius AND aspect together would), Ken Burns starts
IRIS = dict(x=W / 2 - 1150, y=H / 2 - 1150, w=2300, h=2300, radius=1150)      # diameter > canvas diagonal
deck.slide(dur=2.2).add(
    image("photo", PHOTO, **IRIS, zoom=1.0, focus=(0.6, 0.45), z=5),
    shape("shade", 0, 540, W, 540, None, gradient={"stops": [(0, "#141210", 0.0), (1, "#141210", 0.75)], "angle": 90}, z=6),
    text("t3", "Day one: the light arrives late.", 96, cap=880, size=56, font=D, color="#F1ECE3", z=20),
).stagger("t3", dur=0.9)

# 4 - Ken Burns continues; headline rolls to the next day (conveyor, no overlap)
enter, exit = roll(80)
s3 = deck.slides[-1]
for e in s3.els:
    if e["id"] == "t3":
        e["exit"] = exit
deck.slide(dur=1.6).add(
    image("photo", PHOTO, **IRIS, zoom=1.15, focus=(0.68, 0.42), z=5),
    shape("shade", 0, 540, W, 540, None, gradient={"stops": [(0, "#141210", 0.0), (1, "#141210", 0.75)], "angle": 90}, z=6),
    text("t4", "Day three: above the clouds.", 96, cap=880, size=56, font=D, color="#F1ECE3", z=20, enter=enter),
)

# 5..7 - the route: one wide world, the camera travels along it
STOPS = [("Cortina", 300), ("Tre Cime", 1500), ("Seceda", 2700), ("Bolzano", 3900)]
def world():
    els = [shape("paper", -2000, -2000, 9000, 5000, "bg", z=0),
           shape("route", 300, 538, 3600, 4, "text", z=8)]
    for i, (name, x) in enumerate(STOPS):
        els += [shape(f"dot{i}", x - 14, 526, 28, 28, "accent", kind="ellipse", z=9),
                text(f"stop{i}", name, x - 300, cap=600, w=600, size=48, font=D, align="center", z=10),
                label(f"day{i}", f"DAY {2 * i + 1}", x - 300, 470, w=600, align="center", color="accent")]
    return els

# the photo shrinks into the first stop of the route (continuity instead of a cross-fade)
for e in deck.slides[-1].els:
    if e["id"] == "photo":
        e["exit"] = point(960, 540)
    if e["id"] == "shade":
        e["exit"] = fade()                         # a scrim fades; shrinking it would smear a dark box
deck.slide(dur=2.0).add(*world()).camera(center=(300, 540), zoom=1.0)
deck.slide(dur=1.8).add(*world()).camera(center=(1500, 540), zoom=1.3)
deck.slide(dur=1.8).add(*world()).camera(center=(2700, 540), zoom=1.3)
deck.slide(dur=2.4).add(*world()).camera(center=(2100, 540), zoom=0.42)

# 8 - everything collapses into a blob that becomes the end card
deck.slide(dur=2.0).add(
    shape("paper", 0, 0, W, H, "bg", z=0),
    blob("end", 960, 470, 200, fill="accent", seed=4, enter=point(960, 470)),
    text("bye", "Ciao.", centered_x("Ciao.", D, 120), cap=760, size=120, font=D),
).stagger("bye", dur=0.9)

if __name__ == "__main__":
    build(deck, str(OUT / "journey.pptx"))
