# -*- coding: utf-8 -*-
"""04_plot_check.py - check picture of a son ke vach run (stands in for the CAD check PDF). Read-only.

Plain Python 3 + matplotlib (run with:  python 04_plot_check.py <run_dir> [cad_run_dir] [x0,y0,x1,y1];
not with -I: matplotlib is in the user site-packages).
Draws edges.csv (aisle lines), columns.csv and placed_geometry.json (written by 02_place_markings.py with
dump_geometry=true, also in a dry run): arrows blue, bumps yellow, boundary paint grey, centreline ochre,
crosswalks black. With a CAD run folder (parking-arrows run-basement.ps1 output) its arrow centres (red circles)
and bump inserts (magenta x) are drawn on top for comparison. Writes check-overview.png or check-zoom.png.
"""
import csv, json, os, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, PathPatch
from matplotlib.path import Path

R = sys.argv[1]
CADR = sys.argv[2] if len(sys.argv) > 2 and os.path.isdir(sys.argv[2]) else None
win = None
for a in sys.argv[2:]:
    if a.count(",") == 3:
        win = [float(v) for v in a.split(",")]
rows = lambda p: list(csv.DictReader(open(p, encoding="utf-8-sig"))) if os.path.exists(p) else []
exp = json.load(open(os.path.join(R, "export.json"), encoding="utf-8")) if os.path.exists(os.path.join(R, "export.json")) else {}

fig, ax = plt.subplots(figsize=(14, 11) if win else (22, 14), dpi=110)
for r in rows(os.path.join(R, "edges.csv")):
    ax.plot([float(r["ax"]), float(r["bx"])], [float(r["ay"]), float(r["by"])],
            color="#9ccf9c" if r["layer"] == exp.get("edge_layer", "A-line2") else "#dddddd", lw=0.6, zorder=1)
for r in rows(os.path.join(R, "columns.csv")):
    x0, y0, x1, y1 = [float(r[k]) for k in ("x0", "y0", "x1", "y1")]
    ax.add_patch(Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], closed=True, fc="#bbbbbb", ec="#666", lw=0.4, zorder=2))
COL = {"arrow": "#1f4e9c", "bump": "#e0a000", "paint-edge": "#555555", "paint-centre": "#bb9602",
       "paint-centre1": "#999999", "crosswalk": "#333333"}
gp = os.path.join(R, "placed_geometry.json")
if os.path.exists(gp):
    for g in json.load(open(gp)):
        verts, codes = [], []
        for p in g["polys"]:
            if len(p) >= 3:
                verts += [tuple(v) for v in p] + [tuple(p[0])]
                codes += [Path.MOVETO] + [Path.LINETO] * (len(p) - 1) + [Path.CLOSEPOLY]
        if verts:   # one compound path per element: inner loops are holes, as in the Revit floor
            ax.add_patch(PathPatch(Path(verts, codes), fc=COL.get(g["kind"], "red"), ec="none",
                                   zorder=4 if g["kind"] in ("arrow", "bump") else 3))
else:
    ax.text(0.5, 0.5, "placed_geometry.json missing - run 02 with dump_geometry=true", transform=ax.transAxes, ha="center")
ref = rows(os.path.join(R, "reference_arrows.csv"))      # 'group' source: the hand-placed arrows of the group
if ref:
    ax.scatter([float(r["x"]) for r in ref], [float(r["y"]) for r in ref], s=70 if win else 30, marker="o",
               facecolors="none", edgecolors="magenta", lw=0.9, zorder=5, label="hand-placed arrows (group)")
    ax.legend(loc="upper right")
if CADR:
    b = [float(v) for v in open(os.path.join(CADR, "base.txt")).read().strip().split(",")]
    ar = rows(os.path.join(CADR, "arrows.csv"))
    ax.scatter([float(r["X_mm"]) + b[0] for r in ar], [float(r["Y_mm"]) + b[1] for r in ar], s=60 if win else 25,
               facecolors="none", edgecolors="red", lw=0.8, zorder=5, label="CAD arrow centres")
    bu = rows(os.path.join(CADR, "bumps.csv"))
    ax.scatter([float(r["x"]) for r in bu], [float(r["y"]) for r in bu], s=30, marker="x", color="magenta", lw=0.8,
               zorder=5, label="CAD bump inserts")
    ax.legend(loc="upper right")
ax.set_aspect("equal")
if win:
    ax.set_xlim(win[0], win[2]); ax.set_ylim(win[1], win[3])
else:
    ax.autoscale_view()
ax.set_title(u"%s - %s (Ham %s): arrows blue, bumps yellow, paint grey/ochre, crosswalks black"
             % (exp.get("model", ""), exp.get("view", ""), exp.get("level_no", "")))
plt.tight_layout()
out = os.path.join(R, "check-zoom.png" if win else "check-overview.png")
plt.savefig(out)
print(out)
