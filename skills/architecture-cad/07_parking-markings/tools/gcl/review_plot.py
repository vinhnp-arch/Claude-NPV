import json, math, csv, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import plot2 as P

changes = json.load(open("changes.json"))
mine = list(csv.DictReader(open("marks_all.csv", encoding="utf-8")))
for lv in range(1, 6):
    OX = (lv - 1) * 189000
    x0, x1, y0, y1 = OX - 60000, OX + 70000, -90000, 20000
    fig, ax = plt.subplots(figsize=(22, 22 * (y1 - y0) / (x1 - x0)))
    for (c, lw), S in sorted(P.segments(x0, x1, y0, y1).items(), key=lambda k: k[0][1]):
        ax.add_collection(LineCollection(S, colors=c, linewidths=lw))
    def arr(x, y, r, col):
        t = math.radians(r); ax.annotate("", xy=(x + math.sin(t) * 3500, y - math.cos(t) * 3500), xytext=(x, y), arrowprops=dict(arrowstyle="->", color=col, lw=2))
    changed_ids = {c["id"] for c in changes if c["level"] == lv}
    for m in mine:
        if int(m["level"]) == lv and m["id"] not in changed_ids:
            x, y = float(m["x"]), float(m["y"]); ax.plot(x, y, "o", color="#aaa", ms=6); arr(x, y, float(m["rot"]), "#aaa")
    cl = [c for c in changes if c["level"] == lv]
    for n, c in enumerate(cl, 1):
        if c["kind"] == "deleted":
            x, y = c["fx"], c["fy"]; ax.plot(x, y, "x", color="red", ms=14, mew=3); arr(x, y, c["rot"], "red"); col = "red"
        elif c["kind"] == "moved":
            ax.annotate("", xy=(c["tx"], c["ty"]), xytext=(c["fx"], c["fy"]), arrowprops=dict(arrowstyle="-|>", color="orange", lw=2.5, ls="--"))
            x, y = c["tx"], c["ty"]; ax.plot(x, y, "o", color="orange", ms=9); arr(x, y, c["rot"], "orange"); col = "orange"
        else:
            x, y = c["tx"], c["ty"]; ax.plot(x, y, "o", color="green", ms=10); arr(x, y, c["rot"], "green"); col = "green"
        ax.text(x + 800, y + 800, str(n), color="white", fontsize=13, weight="bold", bbox=dict(fc=col, ec=col, boxstyle="circle"))
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
    ax.set_title(f"B{lv} - your changes: red X = deleted, orange = moved, green = added, grey = kept", fontsize=14)
    fig.savefig(f"chg_B{lv}.png", dpi=55, bbox_inches="tight"); plt.close(fig); print("B", lv, len(cl))
