"""SATURN - poster style, a 3D hero and the Ferrari-grade choreography.
Run:  python examples/saturn.py   ->  out/saturn.pptx + out/saturn_preview/"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from morphkit import *  # noqa: E402

deck = Deck("poster", title="Saturn")
SAT = planet("saturn")
TITAN = planet("titan", name="3D model of Titan")
D = "Anton"
LOCK = "N°06  ·  SOLAR SYSTEM SERIES"
lock_c = label("lock", LOCK, centered_x(LOCK, "Poppins", 11, True, 4), 62, color="text", spacing=4)
lock_l = label("lock", LOCK, 96, 62, color="text", spacing=4)
OUT_L = off("left", fade=True)
TITLE_W = measure("SATURN", D, 300)


def title(**kw):
    return text("title", "SATURN", kw.pop("x"), cap=kw.pop("cap"), size=kw.pop("size"), font=D, color="accent", z=8, **kw)


# 0 - empty card, full bleed --------------------------------------------------------------------
deck.slide(notes="Click: Saturn drives in, the title rises behind it.").add(stage(full=True, gradient=None))

# 1 - title ---------------------------------------------------------------------------------------
deck.slide(dur=2.0).add(
    stage(), lock_c,
    title(x=960 - TITLE_W / 2, cap=230, size=300, enter=rise(760)),
    label("foot_l", "THE RINGED GIANT", 96, 994),
    label("foot_r", "A SHOWCASE IN NATIVE 3D MORPH", W - 68 - measure("A SHOWCASE IN NATIVE 3D MORPH", "Poppins", 11, True, False, 3), 994),
    model("saturn", SAT, 960, 700, 1300, rot=(12, 0, -8), enter=path(dx=-1950, drot=(0, 0, -40))),
).stagger("foot_", dur=0.8)       # footers follow once the title has landed

# 2 - hero pitches and grows, title to the corner, equaliser bars ---------------------------------
deck.slide(dur=1.9).add(
    stage(), lock_l,
    title(x=96, cap=150, size=112),
    label("kick2", "01  —  THE GAS GIANT", 96, 392, color="text", exit=OUT_L),
    text("body2", "The sixth planet from the Sun and the second-largest in the Solar System: a gas giant of hydrogen "
                  "and helium, wrapped in the brightest ring system of any planet.", 96, 436, w=500, size=16,
         color="muted", ls=1.35, exit=OUT_L),
    eq_bars("eq", 96, 1052, seed=4),
    model("saturn", SAT, 1580, 720, 1700, rot=(62, 0, -20)),
).stagger("kick2", "body2", "eq", dur=0.9)   # hero + title move first, the copy follows

# 3a - beat: copy clears to the left first (one click, two moves) --------------------------------
deck.slide(dur=0.7, auto=0).add(
    stage(), lock_l, title(x=96, cap=150, size=112),
    model("saturn", SAT, 1580, 720, 1700, rot=(62, 0, -20)),
)

# 3b - accent circle grows out of the hero, stats rise ---------------------------------------------
deck.slide(dur=1.7).add(
    stage(), lock_l, title(x=96, cap=150, size=112),
    text("st1", "0.69", 96, cap=440, size=110, font=D, color="text"),
    label("st1l", "G/CM³  ·  LESS DENSE THAN WATER", 96, 650, z=20),      # under the panel that wipes in next
    text("st2", "10H 33M", 96, cap=760, size=96, font=D, color="text"),
    label("st2l", "ONE DAY ON SATURN", 96, 970, z=20),
    shape("circle", 1520 - 520, 600 - 520, 1040, 1040, "accent", kind="ellipse", z=5,
          enter=point(1520, 600), exit=point(1520, 600)),
    model("saturn", SAT, 1520, 600, 1480, rot=(80, 30, 15)),
)

# 4 - colour panel wipes in carrying its copy; corner stripes; side view over the panel edge -------
PANEL_IN = path(dx=-910)
deck.slide(dur=1.7).add(
    stage(), lock_l,
    shape("panel", 28, 28, 880, 1024, "accent", z=25, enter=PANEL_IN, exit=PANEL_IN),
    text("title2", "THE RINGS", 96, cap=150, size=104, font=D, color="text", z=30, enter=PANEL_IN, exit=PANEL_IN),
    label("kick4", "02  —  ICE, NOT ROCK", 96, 380, color="text", z=30, enter=PANEL_IN, exit=PANEL_IN),
    text("body4", "Countless pieces of water ice, from dust grains to boulders the size of a house, spread into a disc "
                  "that is mostly only tens of metres thick.", 96, 424, w=600, size=16, color="text", ls=1.35, z=30,
         enter=PANEL_IN, exit=PANEL_IN),
    text("st4", "20×", 96, cap=700, size=150, font=D, color="text", z=30, enter=PANEL_IN, exit=PANEL_IN),
    label("st4l", "THE MAIN RINGS SPAN OVER 20 EARTHS", 96, 984, color="text", z=30, enter=PANEL_IN, exit=PANEL_IN),
    corner_stripes("sa", "tr"),
    model("saturn", SAT, 1400, 640, 1560, rot=(14, 0, 12), exit=fly_past(2500, -1450, 2.2, (6, 60, -37))),
)

# 5 - new subject rises with a colour block behind it; vertical name -----------------------------
deck.slide(dur=2.0).add(
    stage(), lock_l,
    shape("block", 880, 540, 560, 512, "accent", z=20, enter=path(dy=552), exit=path(dy=640)),
    vertical("vname", "TITAN", 756, size=130, font=D, color="accent"),
    label("kick5", "03  —  THE MOON WITH WEATHER", 96, 500, color="text", exit=OUT_L),
    text("body5", "Titan is Saturn's largest moon: bigger than the planet Mercury, and the only moon wrapped in a thick "
                  "atmosphere.", 96, 544, w=470, size=16, color="muted", ls=1.35, exit=OUT_L),
    text("side5", "Its orange haze is nitrogen, laced with methane.", 1480, 300, w=380, size=15, color="text", ls=1.35),
    corner_stripes("sb", "br"),
    model("titan", TITAN, 1160, 610, 690, rot=(10, 40, 0), enter=path(dy=1000, drot=(0, -120, 0))),
).stagger("kick5", "body5", "side5", dur=0.9)

# 6 - block grows (shape continuity), name travels into a strip and turns white ------------------
deck.beat(drop=("kick5", "body5"), dur=0.6)                    # the copy clears before the strip sweeps in
deck.slide(dur=1.7).add(
    stage(), label("lock", LOCK, 380, 62, color="text", spacing=4),   # lockup steps right of the strip
    shape("strip", 28, 28, 300, 1024, "accent", z=20, enter=path(dx=-330), exit=path(dy=1100)),
    shape("block", 760, 250, 680, 802, "accent", z=20, exit=path(dy=900)),
    vertical("vname", "TITAN", 178, 540, size=130, font=D, color="text"),
    text("side5", "Its orange haze is nitrogen, laced with methane.", 1480, 300, w=380, size=15, color="text", ls=1.35,
         exit=sink()),
    text("side6", "Below it: lakes and seas of liquid methane, the only stable surface liquid known beyond Earth.",
         1480, 452, w=380, size=15, color="muted", ls=1.35, exit=sink()),
    text("st6", "−179°C", 1480, cap=690, size=64, font=D, color="text", exit=sink()),
    label("st6l", "SURFACE TEMPERATURE", 1480, 812, spacing=2, exit=sink()),
    corner_stripes("sb", "br"),
    model("titan", TITAN, 1060, 600, 840, rot=(10, 140, 0), exit=path(dy=1150, drot=(0, 60, 0))),
    model("saturn2", SAT, -1000, 440, 1700, rot=(6, 0, -4), enter=path(dx=0)),
)

# 7a - beat: everything sinks -------------------------------------------------------------------
deck.slide(dur=0.8, auto=0).add(stage(), model("saturn2", SAT, -1000, 440, 1700, rot=(6, 0, -4)))

# 7b - knock-out panel rises: the letters are windows onto the card -------------------------------
KO_IN = path(dy=1015)
ko = knockout("ko", 70, 70, 1780, 940, "SATURN", font=D, size=290, radius=44, text_dy=-118, enter=KO_IN)
foot = [label("ko_l", "THE JEWEL OF THE SOLAR SYSTEM", 150, 900, color="text", z=65, enter=KO_IN),
        text("ko_c", "N°06", centered_x("N°06", D, 40), cap=880, size=40, font=D, color="text", z=65, enter=KO_IN),
        label("ko_r", "SATURN  ·  TITAN  ·  THE RINGS",
              1770 - measure("SATURN  ·  TITAN  ·  THE RINGS", "Poppins", 11, True, False, 3), 900, color="text", z=65,
              enter=KO_IN)]
deck.slide(dur=1.3, auto=0.4).add(stage(), ko, foot, model("saturn2", SAT, -1000, 440, 1700, rot=(6, 0, -4)))

# 8 - Saturn drives behind the letters -----------------------------------------------------------
deck.slide(dur=3.6).add(stage(), ko, foot, model("saturn2", SAT, 2950, 440, 1700, rot=(-20, 0, 10)))

if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "out" / "saturn.pptx"
    build(deck, str(out))
