"""Find the aisle network of one basement level automatically (numpy only).
1. rasterise obstacles (aisle edge lines, walls, columns) at RES mm
2. flood-fill the drivable space from the existing direction arrows (they always sit in aisles)
3. thin it to a 1-px skeleton (Zhang-Suen) and read nodes: junctions (>=3 branches), ends, corners
Usage: net.py <level> -> net_L<n>.json + net_L<n>.png
"""
import sys, json, math, collections
import numpy as np
import plot2 as P

LV = int(sys.argv[1]); OX = (LV - 1) * 189000
X0, X1, Y0, Y1 = OX - 60000, OX + 70000, -90000, 20000
RES = 250.0
W, H = int((X1 - X0) / RES) + 1, int((Y1 - Y0) / RES) + 1

OBST = {"a-line", "a-line2", "a-line3", "vienngoai", "s-cot vach", "a-column", "dc", "a-wall"}
def is_obst(layer):
    return layer.split("$0$")[-1].lower() in OBST

def to_px(x, y):
    return int((x - X0) / RES), int((Y1 - y) / RES)

block = np.zeros((H, W), bool)
segs = []
for g in P.geo:
    if g[0] not in "LP" or not is_obst(g[1]): continue
    s = g[3] if g[0] == "L" else (g[5] if len(g) > 5 else "")
    Q = P.pts(s)
    if g[0] == "P" and g[3] == "1" and len(Q) > 2: Q = Q + [Q[0]]
    for a, b in zip(Q, Q[1:]):
        if max(a[0], b[0]) < X0 or min(a[0], b[0]) > X1 or max(a[1], b[1]) < Y0 or min(a[1], b[1]) > Y1: continue
        segs.append((a, b))
        n = max(2, int(math.hypot(b[0] - a[0], b[1] - a[1]) / (RES / 3)))
        t = np.linspace(0, 1, n)
        xs = ((a[0] + (b[0] - a[0]) * t - X0) / RES).astype(int); ys = ((Y1 - (a[1] + (b[1] - a[1]) * t)) / RES).astype(int)
        ok = (xs >= 0) & (xs < W) & (ys >= 0) & (ys < H)
        block[ys[ok], xs[ok]] = True
# close small gaps in outlines: dilate obstacles by 1 px (8-neighbour)
def dil(m):
    o = m.copy()
    o[1:, :] |= m[:-1, :]; o[:-1, :] |= m[1:, :]; o[:, 1:] |= m[:, :-1]; o[:, :-1] |= m[:, 1:]
    o[1:, 1:] |= m[:-1, :-1]; o[:-1, :-1] |= m[1:, 1:]; o[1:, :-1] |= m[:-1, 1:]; o[:-1, 1:] |= m[1:, :-1]
    return o
blockd = dil(block)

# seeds: existing arrows on this level
arrows = []
for line in open("arrows.csv", encoding="utf-8", errors="replace"):
    p = line.strip().split(",")
    if p[0] != "MIR": continue
    x, y, r, sx = float(p[3]), float(p[4]), float(p[5]), float(p[6])
    if X0 < x < X1 and Y0 < y < Y1:
        t = math.radians(r + (180 if sx > 0 else 0))
        arrows.append(dict(x=x, y=y, dx=math.cos(t), dy=math.sin(t), kind=p[2].split("$0$")[-1]))
free = np.zeros((H, W), bool)
dq = collections.deque()
for a in arrows:
    c, r = to_px(a["x"], a["y"])
    if 0 <= r < H and 0 <= c < W and not blockd[r, c] and not free[r, c]:
        free[r, c] = True; dq.append((r, c))
while dq:
    r, c = dq.popleft()
    for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        rr, cc = r + dr, c + dc
        if 0 <= rr < H and 0 <= cc < W and not free[rr, cc] and not blockd[rr, cc]:
            free[rr, cc] = True; dq.append((rr, cc))
leak = free[0, :].any() or free[-1, :].any() or free[:, 0].any() or free[:, -1].any()

# distance (chessboard, px) by repeated erosion
def ero(m):
    o = m.copy()
    o[1:, :] &= m[:-1, :]; o[:-1, :] &= m[1:, :]; o[:, 1:] &= m[:, :-1]; o[:, :-1] &= m[:, 1:]
    o[0, :] = o[-1, :] = False; o[:, 0] = o[:, -1] = False
    return o
dist = np.zeros((H, W), np.int16); m = free.copy(); k = 0
while m.any():
    k += 1; dist[m] = k; m = ero(m)

# Zhang-Suen thinning (vectorised)
def thin(img):
    img = img.copy().astype(np.uint8)
    while True:
        changed = False
        for step in (0, 1):
            p = np.pad(img, 1)
            P2, P3, P4, P5 = p[:-2, 1:-1], p[:-2, 2:], p[1:-1, 2:], p[2:, 2:]
            P6, P7, P8, P9 = p[2:, 1:-1], p[2:, :-2], p[1:-1, :-2], p[:-2, :-2]
            nb = [P2, P3, P4, P5, P6, P7, P8, P9]
            B = sum(n.astype(np.int16) for n in nb)
            A = sum(((nb[i] == 0) & (nb[(i + 1) % 8] == 1)).astype(np.int16) for i in range(8))
            if step == 0: c1 = (P2 * P4 * P6 == 0) & (P4 * P6 * P8 == 0)
            else: c1 = (P2 * P4 * P8 == 0) & (P2 * P6 * P8 == 0)
            rm = (img == 1) & (B >= 2) & (B <= 6) & (A == 1) & c1
            if rm.any(): img[rm] = 0; changed = True
        if not changed: return img.astype(bool)
sk = thin(free)

# graph: degree of skeleton pixels
def nbcount(m):
    p = np.pad(m.astype(np.int8), 1)
    return sum(p[1 + dr:H + 1 + dr, 1 + dc:W + 1 + dc] for dr in (-1, 0, 1) for dc in (-1, 0, 1) if (dr, dc) != (0, 0))
deg = nbcount(sk) * sk
# prune spurs shorter than PRUNE px, a few rounds
PRUNE = int(4500 / RES)
for _ in range(3):
    ends = list(zip(*np.where((deg == 1))))
    for r, c in ends:
        path = [(r, c)]; pr, pc = r, c; prev = None
        while len(path) <= PRUNE:
            nbrs = [(pr + dr, pc + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1) if (dr or dc)
                    and 0 <= pr + dr < H and 0 <= pc + dc < W and sk[pr + dr, pc + dc] and (pr + dr, pc + dc) not in path]
            if len(nbrs) != 1: break
            pr, pc = nbrs[0]; path.append((pr, pc))
            if deg[pr, pc] >= 3: break
        if len(path) <= PRUNE and deg[path[-1]] >= 3:
            for q in path[:-1]: sk[q] = False
    deg = nbcount(sk) * sk

def to_mm(r, c): return X0 + (c + 0.5) * RES, Y1 - (r + 0.5) * RES
# junction clusters
J = []
seen = np.zeros_like(sk)
for r, c in zip(*np.where(deg >= 3)):
    if seen[r, c]: continue
    comp = [(r, c)]; seen[r, c] = True; i = 0
    while i < len(comp):
        a, b = comp[i]; i += 1
        for dr in (-2, -1, 0, 1, 2):
            for dc in (-2, -1, 0, 1, 2):
                rr, cc = a + dr, b + dc
                if 0 <= rr < H and 0 <= cc < W and deg[rr, cc] >= 3 and not seen[rr, cc]:
                    seen[rr, cc] = True; comp.append((rr, cc))
    rr = sum(p[0] for p in comp) / len(comp); cc = sum(p[1] for p in comp) / len(comp)
    x, y = to_mm(rr, cc)
    J.append(dict(x=round(x), y=round(y), half=float(dist[int(rr), int(cc)]) * RES))
ends = [dict(x=round(to_mm(r, c)[0]), y=round(to_mm(r, c)[1])) for r, c in zip(*np.where(deg == 1))]
json.dump(dict(level=LV, OX=OX, junctions=J, ends=ends, arrows=arrows, leak=bool(leak)), open(f"net_L{LV}.json", "w"))
np.save(f"sk_L{LV}.npy", sk); np.save(f"free_L{LV}.npy", free)

# picture
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(22, 22 * H / W))
img = np.ones((H, W, 3)); img[free] = (0.85, 0.93, 1.0); img[block] = (0.3, 0.3, 0.3); img[sk] = (1.0, 0.55, 0.0)
ax.imshow(img, extent=(X0 - OX, X1 - OX, Y0, Y1))
for i, j in enumerate(J):
    ax.plot(j["x"] - OX, j["y"], "o", color="red", ms=7); ax.text(j["x"] - OX + 400, j["y"] + 400, str(i), color="red", fontsize=9, weight="bold")
for a in arrows:
    ax.annotate("", xy=(a["x"] - OX + a["dx"] * 2500, a["y"] + a["dy"] * 2500), xytext=(a["x"] - OX, a["y"]),
                arrowprops=dict(arrowstyle="-|>", color="blue" if a["kind"] == "1C" else "purple", lw=1.8))
ax.set_title(f"B{LV}: drivable space (blue), skeleton (orange), junction candidates (red). leak={leak}")
fig.savefig(f"net_L{LV}.png", dpi=60, bbox_inches="tight")
print(f"B{LV}: free={free.sum()*RES*RES/1e6:.0f} m2, junctions={len(J)}, ends={len(ends)}, arrows={len(arrows)}, leak={leak}")
