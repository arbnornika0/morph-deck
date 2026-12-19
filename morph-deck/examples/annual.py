"""NORD ANNUAL REPORT - Swiss data story: bars that grow out of the baseline and re-sort, a bar that becomes
the next slide, a rolling mechanical counter, a morphing line, a progress ring, tiles collapsing into the logo.
Run:  python examples/annual.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from morphkit import *  # noqa: E402

deck = Deck("swiss", title="NORD Annual Report 2026")
D, B = "Inter Display", "Inter"
MONTHS = "JFMAMJJASOND"
REV = [3.1, 3.4, 3.3, 3.9, 4.2, 4.1, 4.6, 4.4, 5.0, 5.3, 5.6, 6.4]
SUBS = [12, 14, 15, 15, 18, 21, 22, 22, 25, 29, 31, 37]
CH = dict(x=760, y=300, w=1000, h=520)


def header(n, title_txt, kick):
    return [label(f"k{n}", kick, 96, 230, color="accent", size=12, exit=off("left", fade=True)),
            text(f"h{n}", title_txt, 96, cap=280, w=560, size=44, font=D, color="text", ls=1.05,
                 enter=rise(60), exit=off("left", fade=True))]


def chart(values, hi=None, prefix="bar"):
    els = bars(prefix, values, CH["x"], CH["y"], CH["w"], CH["h"], color="text", gap=0.45, vmax=7,
               labels=list(MONTHS), font=B)
    if hi is not None:
        els[2 * hi]["fill"] = "accent"
    return els


mark = shape("mark", 96, 96, 56, 56, "accent", z=40, enter=point(124, 124))
brand = label("brand", "NORD  ·  ANNUAL REPORT 2026", 176, 116, color="text", size=12, spacing=3)
rule = shape("rule", 96, 1000, 1728, 3, "text", z=5, enter=path(w=0), exit=path(w=0))

# 0 - empty paper ---------------------------------------------------------------------------------
deck.slide(notes="Click: the mark lands, the year rises.").add(shape("paper", 0, 0, W, H, "bg", z=0))

# 1 - the year ------------------------------------------------------------------------------------
deck.slide(dur=1.9).add(
    shape("paper", 0, 0, W, H, "bg", z=0), mark, brand, rule,
    text("year", "2026", 84, cap=470, size=330, font=D, bold=True, color="text", spacing=-8, enter=rise(300)),
    text("intro", "Twelve months\nin numbers.", 1480, cap=330, size=28, font=D, color="muted", ls=1.1,
         enter=rise(40), exit=off("right", fade=True)),
)

# 2 - year moves up, revenue bars grow out of the baseline ----------------------------------------
deck.slide(dur=1.9).add(
    shape("paper", 0, 0, W, H, "bg", z=0), mark, brand, rule,
    text("year", "2026", 96, cap=820, size=120, font=D, bold=True, color="text", spacing=-3),
    *header(2, "Revenue grew in every quarter.", "01  —  REVENUE, CHF M"),
    *chart(REV),
).stagger("k2", "h2", "bar", dur=1.4)          # the year settles first, then the chart grows

# 3 - the same bars re-sort into the subscriber curve, December turns red -------------------------
deck.slide(dur=1.8).add(
    shape("paper", 0, 0, W, H, "bg", z=0), mark, brand, rule,
    text("year", "2026", 96, cap=820, size=120, font=D, bold=True, color="text", spacing=-3),
    *header(3, "Subscribers tripled.", "02  —  SUBSCRIBERS, THOUSANDS"),
    *chart([v / 37 * 6.6 for v in SUBS], hi=11),
).stagger("k3", "h3", dur=0.8)                  # old headline clears while the bars re-sort; new one follows

# 4 - December's bar becomes the slide ------------------------------------------------------------
s4 = deck.slide(dur=1.8)
s4.add(shape("paper", 0, 0, W, H, "bg", z=0), mark, brand,
       shape("bar11", 1060, 0, 860, H, "accent", z=14, exit=off("right")),
       label("k4", "03  —  DECEMBER", 1140, 230, color="ink", z=30, exit=off("right")),
       text("t4", "Our best month ever: +6,000 subscribers in 31 days.", 1140, cap=280, w=640, size=44, font=D,
            color="ink", ls=1.05, z=30, exit=off("right")),
       text("q4", "“The year-end campaign did what a whole year of ads could not.”", 1140, 690, w=560, size=22,
            font=B, color="ink", ls=1.4, z=30, exit=off("right")),
       text("q4a", "— Lea Brun, Head of Growth", 1140, 900, size=14, font=B, color="ink", bold=True, z=30,
            exit=off("right")))
s4.stagger("k4", "t4", "q4", dur=0.9)
# all other bars sink into the baseline; labels go with them
for e in deck.slides[3].els:
    if e["id"].startswith("bar") and e["id"] != "bar11" and e["kind"] == "shape":
        e["exit"] = point(e["x"] + e["w"] / 2, CH["y"] + CH["h"])

# 5 - rolling counter (mask = paper colour) ---------------------------------------------------------
deck.slide(dur=1.8).add(
    shape("paper", 0, 0, W, H, "bg", z=0), mark, brand, rule,
    label("k5", "04  —  SUBSCRIBERS AT YEAR END", 96, 230, color="accent"),
    *odometer("od", "12,840", 96, 420, size=220, font=D, color="text", bg="bg"),
    text("t5", "people pay for NORD today.", 96, cap=820, size=40, font=D, color="text"),
)
# 6 - the counter rolls on (one click) ------------------------------------------------------------
deck.slide(dur=2.4).add(
    shape("paper", 0, 0, W, H, "bg", z=0), mark, brand, rule,
    label("k5", "04  —  SUBSCRIBERS AT YEAR END", 96, 230, color="accent", exit=off("left")),
    *odometer("od", "37,215", 96, 420, size=220, font=D, color="accent", bg="bg"),
    text("t5", "people pay for NORD today.", 96, cap=820, size=40, font=D, color="text"),
)

# 7 - the counter lifts out first (beat), then the churn line draws itself and the ring fills -----
deck.beat(drop=("od", "t5", "k5"), dur=0.8,
          add=[dict(line_chart("churn", [0] * 12, 760, 330, 640, 420, color="accent", width=6, vmin=0, vmax=5),
                    opacity=0.0)])
s7 = deck.slide(dur=1.9)
s7.add(shape("paper", 0, 0, W, H, "bg", z=0), mark, brand, rule,
       *header(7, "Fewer people leave. Most stay for years.", "05  —  MONTHLY CHURN, %"),
       line_chart("churn", [4.1, 3.8, 3.9, 3.2, 3.0, 2.7, 2.6, 2.2, 2.0, 1.9, 1.6, 1.4], 760, 330, 640, 420,
                  color="accent", width=6, vmin=0, vmax=5),
       *ring_progress("ring", 1620, 540, 150, 0.86, color="text", track="muted", n=44),
       text("rv", "86%", 1620 - measure("86%", D, 56, True) / 2, cap=520, size=56, font=D, bold=True, color="text"),
       text("rl", "still subscribed\nafter 12 months", 1500, 760, w=240, size=14, color="muted", align="center"))

# 8 - everything collapses into the mark ------------------------------------------------------------
s8 = deck.slide(dur=2.0)
s8.add(shape("paper", 0, 0, W, H, "bg", z=0),
       shape("mark", 860, 340, 200, 200, "accent", z=40),
       text("bye", "NORD", centered_x("NORD", D, 64, True, 12), cap=640, size=64, font=D, bold=True, color="text",
            spacing=12),
       text("bye2", "Annual Report 2026  ·  nord.example", centered_x("Annual Report 2026  ·  nord.example", B, 16),
            cap=760, size=16, font=B, color="muted"))
for e in s7.els:
    if e["id"] not in ("paper", "mark"):
        e["exit"] = fade() if e["id"] == "churn" else point(960, 440)
s8.stagger("bye", dur=0.9)

if __name__ == "__main__":
    build(deck, str(ROOT / "out" / "annual.pptx"))
