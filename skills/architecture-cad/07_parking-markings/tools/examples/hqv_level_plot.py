"""Render one level with insert markers. Usage: lvl.py <level 1-5> out.png [dpi] [marks.csv]"""
import sys, collections, math, csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import plot2 as P

lv = int(sys.argv[1]); out = sys.argv[2]; dpi = int(sys.argv[3]) if len(sys.argv) > 3 else 70
marks = sys.argv[4] if len(sys.argv) > 4 else None
OX = (lv - 1) * 189000
x0, x1, y0, y1 = OX - 60000, OX + 70000, -90000, 20000
import os
if os.environ.get("WIN"): a,b,c,d = map(float, os.environ["WIN"].split(",")); x0, x1, y0, y1 = OX + a, OX + b, c, d
fig, ax = plt.subplots(figsize=(24, 24 * (y1 - y0) / (x1 - x0)))
for (c, lw), S in sorted(P.segments(x0, x1, y0, y1).items(), key=lambda k: k[0][1]):
    ax.add_collection(LineCollection(S, colors=c, linewidths=lw))
cat = collections.defaultdict(list)
for g in P.geo:
    if g[0] != "I" or len(g) < 5: continue
    try: x, y = map(float, g[4].split()[:2])
    except Exception: continue
    if not (x0 < x < x1 and y0 < y < y1): continue
    n = g[3].split("$0$")[-1]
    if n in ("1C", "RE") or n.endswith("$RE") or n.endswith("$1C"): pass
    elif n.lower().startswith("xm") or "XM" in n: cat["moto"].append((x, y))
    elif n == "A$C1BD608E2" or "oto" in n.lower() or "car" in n.lower(): cat["car"].append((x, y))
st = {"car": ("s", "#1f77b4", 5), "moto": (".", "#2ca02c", 3), "arrow": ("^", "#ff00ff", 6)}
for k, pts in cat.items():
    if pts:
        xs, ys = zip(*pts); m, c, s = st[k]
        ax.plot(xs, ys, m, color=c, ms=s, ls="none", label=f"{k} ({len(pts)})")
for line in open("arrows.csv", encoding="utf-8", errors="replace"):
    p = line.strip().split(",")
    if p[0] != "MIR": continue
    x, y, r, sx = float(p[3]), float(p[4]), float(p[5]), float(p[6])
    if not (x0 < x < x1 and y0 < y < y1): continue
    t = math.radians(r + (180 if sx > 0 else 0))
    kind = p[2].split("$0$")[-1]
    col = "#d62728" if kind == "RE" else "#1f3fbf"
    ax.annotate("", xy=(x + math.cos(t) * 3000, y + math.sin(t) * 3000), xytext=(x, y),
                arrowprops=dict(arrowstyle="-|>", color=col, lw=2.2, mutation_scale=14))
if marks:
    for r in csv.DictReader(open(marks, encoding="utf-8")):
        x, y, rot = float(r["x"]), float(r["y"]), float(r["rot"])
        if not (x0 < x < x1 and y0 < y < y1): continue
        th = math.radians(rot); dx, dy = math.sin(th), -math.cos(th)
        ax.plot(x, y, "o", color="m", ms=8)
        ax.annotate("", xy=(x + dx * 3500, y + dy * 3500), xytext=(x, y), arrowprops=dict(arrowstyle="->", color="m", lw=2))
        ax.text(x + 500, y + 500, r["id"], color="m", fontsize=9, weight="bold")
import numpy as np
ax.set_xticks(np.arange(x0, x1, float(os.environ.get("GRID","5000")))); ax.set_xticklabels([f"{(v-OX)/1000:.0f}" for v in np.arange(x0, x1, float(os.environ.get("GRID","5000")))], fontsize=7)
ax.set_yticks(np.arange(y0, y1, float(os.environ.get("GRID","5000")))); ax.tick_params(labelsize=7); ax.grid(True, lw=0.3, color="#99c")
ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect("equal"); ax.legend(loc="lower right")
ax.set_title(f"B{lv}  -  please draw the MAIN PATHS with arrows (blue/red arrows = existing direction arrows in the drawing)", fontsize=14)
fig.savefig(out, dpi=dpi, bbox_inches="tight"); print(out, {k: len(v) for k, v in cat.items()})
