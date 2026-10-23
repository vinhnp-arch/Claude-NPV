"""Mirror placement from existing turn arrows (rules M1-M12, 01_convex-mirrors.md).
Junction = turn arrow (RE) position + 8 m ahead (+1.5 m to the centreline), clustered.
Arms are measured in the traced drivable space (free_L<n>.npy from net.py).
Usage: place_hqv.py <level>  -> marks_L<n>.csv
"""
import sys, json, math, csv, collections
import numpy as np
import plot2 as P

LV = int(sys.argv[1]); OX = (LV - 1) * 189000
X0, X1, Y0, Y1 = OX - 60000, OX + 70000, -90000, 20000
RES = 250.0
free = np.load(f"free_L{LV}.npy"); H, W = free.shape
net = json.load(open(f"net_L{LV}.json"))
arrows = net["arrows"]

def isfree(x, y):
    c = int((x - X0) / RES); r = int((Y1 - y) / RES)
    return 0 <= r < H and 0 <= c < W and free[r, c]
def run(x, y, dx, dy, maxd=30000):
    d = 0.0
    while d < maxd and isfree(x + dx * d, y + dy * d): d += RES / 2
    return d

# obstacle segments + small columns
OBST = {"a-line", "a-line2", "a-line3", "vienngoai", "s-cot vach", "a-column", "dc", "a-wall"}
segs, cols = [], []
for g in P.geo:
    if g[0] not in "LP": continue
    ly = g[1].split("$0$")[-1].lower()
    if ly not in OBST: continue
    s = g[3] if g[0] == "L" else (g[5] if len(g) > 5 else "")
    Q = P.pts(s)
    if not Q or not any(X0 < x < X1 and Y0 < y < Y1 for x, y in Q): continue
    if g[0] == "P" and g[3] == "1" and len(Q) > 2:
        xs = [p[0] for p in Q]; ys = [p[1] for p in Q]
        if ly in ("s-cot vach", "a-column", "dc") and max(xs) - min(xs) <= 1200 and max(ys) - min(ys) <= 1200:
            cols.append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(xs) - min(xs), max(ys) - min(ys)))
        Q = Q + [Q[0]]
    segs += list(zip(Q, Q[1:]))
cars = []
for g in P.geo:
    if g[0] == "I" and len(g) > 4 and (g[3].split("$0$")[-1] == "A$C1BD608E2" or "oto" in g[3].lower()):
        try:
            x, y = map(float, g[4].split()[:2])
            if X0 < x < X1 and Y0 < y < Y1: cars.append((x, y))
        except Exception: pass

def ray(x, y, dx, dy, maxd=12000):
    best = maxd
    for (ax, ay), (bx, by) in segs:
        ex, ey = bx - ax, by - ay
        den = dx * ey - dy * ex
        if abs(den) < 1e-9: continue
        t = ((ax - x) * ey - (ay - y) * ex) / den
        u = ((ax - x) * dy - (ay - y) * dx) / den
        if 1 < t < best and -1e-6 <= u <= 1 + 1e-6: best = t
    return best
def edge_pt(x, y, dx, dy):
    d = ray(x, y, dx, dy)
    return (x + dx * (d - 300), y + dy * (d - 300), d)
def unit(v):
    n = math.hypot(*v); return (v[0] / n, v[1] / n) if n > 1e-9 else (0.0, 0.0)
def rot_for(f): return round(math.degrees(math.atan2(f[0], -f[1]))) % 360

# ---- junctions from turn arrows -------------------------------------------------------
est = []
for a in arrows:
    if a["kind"] != "RE": continue
    lx, ly = -a["dy"], a["dx"]                      # left normal (centreline is on the arrow's left)
    est.append([a["x"] + a["dx"] * 8000 + lx * 1500, a["y"] + a["dy"] * 8000 + ly * 1500, (a["dx"], a["dy"])])
clusters = []
for e in est:
    for c in clusters:
        if math.hypot(c["x"] - e[0], c["y"] - e[1]) < 9000:
            c["pts"].append(e); n = len(c["pts"])
            c["x"] = sum(p[0] for p in c["pts"]) / n; c["y"] = sum(p[1] for p in c["pts"]) / n
            break
    else:
        clusters.append(dict(x=e[0], y=e[1], pts=[e]))

def snap_free(x, y):
    """move a junction estimate to the middle of the drivable space nearby"""
    best = None
    for dx in range(-12, 13):
        for dy in range(-12, 13):
            px, py = x + dx * 500, y + dy * 500
            if not isfree(px, py): continue
            # clearance = min run in 4 directions
            cl = min(run(px, py, 1, 0, 8000), run(px, py, -1, 0, 8000), run(px, py, 0, 1, 8000), run(px, py, 0, -1, 8000))
            score = cl - 0.15 * math.hypot(dx * 500, dy * 500)
            if best is None or score > best[0]: best = (score, px, py)
    return (best[1], best[2]) if best else (x, y)

DIRS = [(math.cos(math.radians(a)), math.sin(math.radians(a))) for a in range(0, 360, 45)]
out = []; report = []
for k, c in enumerate(clusters):
    jid = f"B{LV}-J{k+1}"
    cx, cy = snap_free(c["x"], c["y"])
    runs = [run(cx, cy, d[0], d[1]) for d in DIRS]
    arms = []
    for i, d in enumerate(DIRS):
        if runs[i] < 7000: continue
        if i % 2 == 1 and (runs[i - 1] >= 7000 or runs[(i + 1) % 8] >= 7000): continue   # diagonal only if it is the only way
        arms.append(d)
    # arm is "main" if an existing arrow lies along it (within 3.5 m of the arm line, 0-25 m out)
    def main_arm(d):
        for a in arrows:
            vx, vy = a["x"] - cx, a["y"] - cy
            along = vx * d[0] + vy * d[1]; off = abs(vx * d[1] - vy * d[0])
            if 0 < along < 25000 and off < 3500: return True
        return False
    info = [(d, main_arm(d)) for d in arms]
    arriving = [p[2] for p in c["pts"]]
    sv = (sum(v[0] for v in arriving), sum(v[1] for v in arriving))
    opp = lambda d1, d2: d1[0] * d2[0] + d1[1] * d2[1] < -0.9
    kind = {2: "corner", 3: "T", 4: "cross"}.get(len(arms), f"{len(arms)}-arm")
    placed = []
    if len(arms) == 2 and not opp(arms[0], arms[1]):
        cdir = unit((-(arms[0][0] + arms[1][0]), -(arms[0][1] + arms[1][1])))
        x, y, d = edge_pt(cx, cy, *cdir)
        placed.append((x, y, (-cdir[0], -cdir[1]), "M7 corner: outer corner, facing into the bend"))
    elif len(arms) == 3:
        stem = [d for d in arms if not any(opp(d, e) for e in arms if e is not d)]
        if stem:
            s = stem[0]; t = (-s[1], s[0])
            stem_main = dict(info)[s] if s in dict(info) else True
            sides = (-1, 1)
            if not stem_main:
                # M11/M12: dead-end stem -> 1 mirror, on the downstream side of the through traffic
                tv = sv[0] * t[0] + sv[1] * t[1]
                sides = (1,) if tv > 0 else (-1,) if tv < 0 else (-1, 1)
            for kk in sides:
                x, y, d = edge_pt(cx + t[0] * kk * 3000, cy + t[1] * kk * 3000, -s[0], -s[1])
                placed.append((x, y, unit((s[0] - kk * t[0], s[1] - kk * t[1])), "T: far side, 3 m off the side-aisle axis" + ("" if stem_main else " (dead-end stem: 1 mirror, M11)")))
        else:
            kind = "3-arm-odd"
    elif len(arms) == 4:
        quads = [unit((arms[i][0] + arms[(i + 1) % 4][0], arms[i][1] + arms[(i + 1) % 4][1])) for i in range(4)]
        key = max(quads, key=lambda q: q[0] * sv[0] + q[1] * sv[1])
        sel = [key]
        if all(m for _, m in info): sel.append((-key[0], -key[1]))   # M11: hub keeps both
        for q in sel:
            x, y, d = edge_pt(cx, cy, *q)
            placed.append((x, y, (-q[0], -q[1]), "Crossroads: " + ("key corner (ahead of arriving main traffic)" if q is key else "opposite corner (all arms busy)")))
    # M12 column snap, cars, M10 sight check
    for (x, y, f, why) in placed:
        note = []
        best = None
        for (qx, qy, w, h) in cols:
            px = min(max(x, qx - w / 2), qx + w / 2); py = min(max(y, qy - h / 2), qy + h / 2)
            dd = math.hypot(px - x, py - y)
            if dd <= 1000 and (best is None or dd < best[0]): best = (dd, qx, qy, w, h)
        if best:
            _, qx, qy, w, h = best
            x, y = qx + math.copysign(w / 2, f[0]) if abs(f[0]) > 0.2 else x, qy + math.copysign(h / 2, f[1]) if abs(f[1]) > 0.2 else y
            note.append("on column (M12)")
        else:
            note.append("on aisle edge")
        if any(math.hypot(x - cx2, y - cy2) < 1300 for cx2, cy2 in cars): note.append("CHECK: next to a parked car")
        a1 = unit((f[0] * 0.7071 - f[1] * 0.7071, f[0] * 0.7071 + f[1] * 0.7071)); a2 = unit((f[0] * 0.7071 + f[1] * 0.7071, -f[0] * 0.7071 + f[1] * 0.7071))
        sx0, sy0 = x + f[0] * 600, y + f[1] * 600
        s1, s2 = run(sx0, sy0, *a1, 15000), run(sx0, sy0, *a2, 15000)
        if max(s1, s2) < 5000:
            report.append(f"{jid}: dropped one mirror, view only {max(s1, s2)/1000:.1f} m (M10, looks at walls)"); continue
        out.append(dict(id=f"{jid}{chr(97 + len([o for o in out if o['junction'] == jid]))}", junction=jid, level=LV,
                        x=round(x), y=round(y), rot=rot_for(f), kind=kind, why=why, note="; ".join(note)))
    report.append(f"{jid}: {kind} at ({(cx-OX)/1000:.1f}, {cy/1000:.1f}) m, arms={len(arms)} main={[m for _, m in info]}, mirrors={len([o for o in out if o['junction']==jid])}")

with open(f"marks_L{LV}.csv", "w", newline="", encoding="utf-8") as fh:
    if out:
        w = csv.DictWriter(fh, fieldnames=list(out[0].keys())); w.writeheader(); w.writerows(out)
    else:
        fh.write("id,junction,level,x,y,rot,kind,why,note\n")
print(f"B{LV}: {len(clusters)} junctions from {len(est)} turn arrows, {len(out)} mirrors, {len(cols)} columns, {len(cars)} cars")
for r in report: print("  " + r)
