"""Render geo.txt (from GEODUMP) with colours by source block. Usage: plot2.py x0 x1 y0 y1 out.png title [dpi] [marks.csv] [gridstep]"""
import sys, math, csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection

geo = [l.rstrip("\n").split("|") for l in open("geo.txt", encoding="utf-8", errors="replace")]

def pts(s):
    return [tuple(map(float, q.split())) for q in s.split(";") if q.strip()]

def style(ly, path):
    p = path.lower(); L = ly.lower()
    if "giao thong" in p: return ("#d4a000", 1.3)
    if "luoi cot" in p or "s-wall" in L: return ("#c00000", 1.2)
    if "xep xe" in p or p.startswith("oto") or "ke vach" in L: return ("#5a8fd6", 0.5)
    if "xr-1-rp" in p: return ("#1a9e3a", 0.8)
    if "a-line" in L or "a-wall" in L or "a_line" in L: return ("#222222", 0.7)
    return ("#c8c8c8", 0.3)

def segments(x0, x1, y0, y1):
    segs = {}
    for g in geo:
        if g[0] == "L":
            ch = [tuple(pts(g[3])[:2])]
        elif g[0] == "P":
            Q = pts(g[5]) if len(g) > 5 else []
            if g[3] == "1" and len(Q) > 2: Q = Q + [Q[0]]
            ch = list(zip(Q, Q[1:]))
        else:
            continue
        for a, b in ch:
            if not (min(a[0], b[0]) > x1 or max(a[0], b[0]) < x0 or min(a[1], b[1]) > y1 or max(a[1], b[1]) < y0):
                segs.setdefault(style(g[1], g[2]), []).append([a, b])
    return segs

def render(x0, x1, y0, y1, out, title, dpi=90, marks=None, grid=0):
    w = 24; h = w * (y1 - y0) / (x1 - x0)
    fig, ax = plt.subplots(figsize=(w, max(h, 3)))
    for (c, lw), S in sorted(segments(x0, x1, y0, y1).items(), key=lambda k: k[0][1]):
        ax.add_collection(LineCollection(S, colors=c, linewidths=lw))
    if marks:
        for r in csv.DictReader(open(marks, encoding="utf-8")):
            x, y, rot = float(r["x"]), float(r["y"]), float(r["rot"])
            th = math.radians(rot); dx, dy = math.sin(th), -math.cos(th)
            ax.plot(x, y, "o", color="m", ms=8)
            ax.annotate("", xy=(x + dx * 3500, y + dy * 3500), xytext=(x, y), arrowprops=dict(arrowstyle="->", color="m", lw=2))
            ax.text(x + 500, y + 500, r["id"], color="m", fontsize=9, weight="bold")
    if grid:
        import numpy as np
        ax.set_xticks(np.arange(math.floor(x0 / grid) * grid, x1, grid)); ax.set_yticks(np.arange(math.floor(y0 / grid) * grid, y1, grid))
        ax.grid(True, lw=0.3, color="#88c"); ax.tick_params(labelsize=7); plt.xticks(rotation=90)
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect("equal"); ax.set_title(title)
    fig.savefig(out, dpi=dpi, bbox_inches="tight"); plt.close(fig); print(out)

if __name__ == "__main__":
    a = sys.argv
    render(float(a[1]), float(a[2]), float(a[3]), float(a[4]), a[5], a[6],
           int(a[7]) if len(a) > 7 else 90, a[8] if len(a) > 8 and a[8] != "-" else None, float(a[9]) if len(a) > 9 else 0)
