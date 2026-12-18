"""Hero for the crack spread chart page (crack-spread-chart): words on the left,
the weekly 3-2-1 crack spread on the right. 1680x1080.

Follows PROCESS.md Step 2d, "Words on a chart hero" (model: SNAP_Poverty scripts/hero_viz.py).
The chart is drawn at hero scale, trimmed of its white margins and kept as
<slug>-hero-source.png, then placed 860px wide.

Run from the repo root: .venv/bin/python scripts/hero_crack-spread-chart.py
"""
import csv
import os
import sys
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
from matplotlib.ticker import FuncFormatter
from PIL import Image, ImageChops, ImageDraw, ImageFont

sys.path.insert(0, os.path.expanduser("~/.claude/d4tp-process"))
import d4tp_chart_style as d4  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
FONTS = Path.home() / ".claude/d4tp-process/fonts"
SLUG = "crack-spread-chart"
D = ROOT / "posts" / SLUG / "images"
D.mkdir(parents=True, exist_ok=True)
W, H = 1680, 1080
BLUE, TEXT, MUTED = "#0b5cab", "#15181c", "#555d67"

# --- The chart, drawn at twice its final size so it downsizes cleanly. ---
rows = list(csv.DictReader(open(ROOT / "output/crack_spread_data.csv")))
def series(col):
    pts = [(date.fromisoformat(r["date"]), float(r[col])) for r in rows if r[col]]
    return [p[0] for p in pts], [p[1] for p in pts]
ny_x, ny_y = series("crack_NY")
gc_x, gc_y = series("crack_GC")

d4.use()
import matplotlib.pyplot as plt  # noqa: E402
fig, ax = plt.subplots(figsize=(1720 / d4.DPI, 1300 / d4.DPI), dpi=d4.DPI, layout="constrained")
ax.plot(gc_x, gc_y, color=d4.SERIES[1], linewidth=1.9, zorder=2)   # light orange, 2.5px+ at final size
ax.plot(ny_x, ny_y, color=d4.SERIES[0], linewidth=1.5, zorder=3)   # D4TP blue
ax.set_ylim(0, 90)
ax.set_yticks(range(0, 91, 20))
ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"${v:.0f}"))
ax.set_xlim(date(1986, 1, 1), date(2027, 6, 30))
ax.xaxis.set_major_locator(mdates.YearLocator(10, month=1, day=1))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
ax.tick_params(labelsize=17)
# Direct labels instead of a legend, in each series' text color.
ax.text(date(1995, 1, 1), 15, "NY Harbor", color=d4.SERIES_TEXT[0], fontsize=19,
        fontweight="semibold", ha="center")
ax.text(date(2001, 6, 1), 45, "Gulf Coast", color=d4.SERIES_TEXT[1], fontsize=19,
        fontweight="semibold", ha="center")
ax.text(0, 1.0, "Dollars per barrel", transform=ax.transAxes, color=MUTED, fontsize=16,
        ha="left", va="bottom")
raw = D / f"{SLUG}-hero-chart-raw.png"
fig.savefig(raw, facecolor="white")
plt.close(fig)

# Trim the white margins and keep the trimmed copy as the hero source.
c = Image.open(raw).convert("RGB")
bbox = ImageChops.difference(c, Image.new("RGB", c.size, "white")).getbbox()
c = c.crop(bbox)
c.save(D / f"{SLUG}-hero-source.png")
raw.unlink()

# --- The hero. ---
img = Image.new("RGB", (W, H), "white")
d = ImageDraw.Draw(img)
f = lambda name, size: ImageFont.truetype(str(FONTS / name), size)

mw = 860
m = c.resize((mw, round(c.height * mw / c.width)), Image.LANCZOS)
img.paste(m, (W - mw - 130, (H - m.height) // 2))

KICKER = "INTERACTIVE CHART"
HEADLINE = ["The 3-2-1", "crack spread,", "the refining", "margin"]
SUBLINE = ["NY Harbor and Gulf Coast", "weekly, 1986 to 2026"]

block = 8 + 40 + 62 + 76 * len(HEADLINE) + 26 + 48 * len(SUBLINE)
x, y = 140, (H - block) // 2
d.rectangle([x, y, x + 64, y + 8], fill=BLUE); y += 8 + 40
d.text((x, y), KICKER, font=f("Inter-SemiBold.ttf", 30), fill=BLUE); y += 62
for line in HEADLINE:
    d.text((x, y), line, font=f("SchibstedGrotesk-Bold.ttf", 64), fill=TEXT); y += 76
y += 26
for line in SUBLINE:
    d.text((x, y), line, font=f("Inter-Regular.ttf", 36), fill=MUTED); y += 48
d.text((x, H - 110), "Data 4 The People", font=f("Inter-SemiBold.ttf", 28), fill=TEXT)

# Gap check: the widest word line must end 100px or more before the chart.
widest = max([f("SchibstedGrotesk-Bold.ttf", 64).getlength(t) for t in HEADLINE] +
             [f("Inter-Regular.ttf", 36).getlength(t) for t in SUBLINE])
gap = (W - mw - 130) - (x + widest)
assert gap >= 100, f"words come within {gap:.0f}px of the chart"

out = D / f"{SLUG}-hero-1680x1080.png"
img.save(out)
print("wrote", out, img.size, f"gap {gap:.0f}px, chart {m.size}")
