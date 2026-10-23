"""CT5 H2 mirror placement, rules M1-M8 (01_convex-mirrors.md). Facing of A$C74BD2207 = (sin r, -cos r).
Main path + travel directions drawn by the user 2026-10-14."""
import math, csv, json
import plot2 as P

# ---- geometry from the drawing -------------------------------------------------------------
edges = []   # aisle edge segments (A-line2 in the aisle block)
for g in P.geo:
    if g[0] == "P" and g[2].lower().startswith("giao thong") and g[1] == "A-line2":
        Q = P.pts(g[5]); Q = Q + [Q[0]] if g[3] == "1" else Q
        edges += list(zip(Q, Q[1:]))
cols = []
for g in P.geo:
    if g[0] == "P" and "luoi cot" in g[2].lower():
        Q = P.pts(g[5]); xs = [p[0] for p in Q]; ys = [p[1] for p in Q]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        if w < 12000 and h < 12000:
            cols.append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, w, h))
bays = []
for g in P.geo:
    if g[0] == "P" and g[3] == "1" and g[2].lower().startswith("a$c1a90c183"):
        Q = P.pts(g[5]); xs = [p[0] for p in Q]; ys = [p[1] for p in Q]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        if 1800 < min(w, h) < 3200 and 4000 < max(w, h) < 6500:
            bays.append((min(xs), max(xs), min(ys), max(ys)))

def ray(x, y, dx, dy, maxd=9000):
    """distance from (x,y) along (dx,dy) to the first aisle edge"""
    best = maxd
    for (ax, ay), (bx, by) in edges:
        ex, ey = bx - ax, by - ay
        den = dx * ey - dy * ex
        if abs(den) < 1e-9: continue
        t = ((ax - x) * ey - (ay - y) * ex) / den
        u = ((ax - x) * dy - (ay - y) * dx) / den
        if 1 < t < best and -1e-6 <= u <= 1 + 1e-6: best = t
    return best

def rot_for(fx, fy): return round(math.degrees(math.atan2(fx, -fy))) % 360

def on_bay(x, y, r):
    th = math.radians(r); fx, fy = math.sin(th), -math.cos(th)
    return any(b[0] + 50 < px < b[1] - 50 and b[2] + 50 < py < b[3] - 50
               for px, py in ((x, y), (x + fx * 700, y + fy * 700)) for b in bays)

out = []
def add(mid, jid, x, y, fx, fy, why):
    out.append([mid, jid, x, y, rot_for(fx, fy), why])

def tee(jid, cx, cy, d, why):
    """T rule: pair on far edge opposite the stem, +-3 m from stem axis, facing back to the stem."""
    t = (-d[1], d[0])
    for s, suf in ((-1, "a"), (1, "b")):
        px, py = cx + s * t[0] * 3000, cy + s * t[1] * 3000
        e = ray(px, py, -d[0], -d[1])
        add(jid + suf, jid, px - d[0] * e, py - d[1] * e, d[0] - s * t[0], d[1] - s * t[1], why)

def corner_pt(cx, cy, sx, sy):
    """island/edge corner in quadrant (sx,sy) of a junction: edge offsets measured just outside the crossing"""
    ex = ray(cx, cy + sy * 6000, sx, 0); ey = ray(cx + sx * 6000, cy, 0, sy)
    return cx + sx * ex, cy + sy * ey

def cross(jid, cx, cy, key, why):
    """M2: key corner = sum of main travel directions (far side for oncoming main traffic); pair = key + opposite."""
    for (sx, sy), suf in ((key, "a"), ((-key[0], -key[1]), "b")):
        x, y = corner_pt(cx, cy, sx, sy)
        add(jid + suf, jid, x, y, -sx, -sy, why + (" (key corner for main traffic)" if suf == "a" else " (opposite corner)"))

def corner(jid, cx, cy, ox, oy, why):
    """M7: one mirror on the outer corner, ~0.9 m in on the diagonal, facing into the bend."""
    # cast from inside the bend outward along the diagonal: hits the square corner or the chamfer/round of the outer edge
    s2 = math.sqrt(0.5); dx, dy = ox * s2, oy * s2
    sx0, sy0 = cx - ox * 3000, cy - oy * 3000
    d = ray(sx0, sy0, dx, dy, 15000)
    add(jid, jid, sx0 + dx * (d - 300), sy0 + dy * (d - 300), -ox, -oy, why)

# ---- junctions (centreline coordinates, mm) ----------------------------------------------------
tee("J3", 166500, -80600, (0, -1), "T: middle aisle x166.5 (main) leaves top aisle")
tee("J7", 234700, -80600, (-1, 0), "T: top aisle meets right aisle")
tee("J8", 130500, -105200, (1, 0), "T: middle cross aisle leaves west aisle")
tee("J15", 168100, -129700, (0, 1), "T: middle aisle x168.1 meets bottom aisle")
cross("J6", 215200, -80600, (-1, 1), "Crossroads top aisle / ramp aisle / finger")
cross("J10", 167300, -107500, (1, -1), "Crossroads middle aisle / cross aisle")
cross("J12", 215200, -109900, (1, 1), "Crossroads cross aisle / ramp aisle")
for jid, x in (("J2", 152500), ("J4", 173100), ("J5", 192200)):
    tee(jid, x, -80600, (0, 1), "Dead-end finger north of top aisle (kept per M1: unsure -> keep both)")
tee("J9", 166500, -92700, (-1, 0), "Dead-end notch west of middle aisle (kept per M1)")
tee("J11", 183400, -109900, (0, 1), "Dead-end notch north of cross aisle (kept per M1)")
corner("C1", 130500, -80600, -1, 1, "Corner 90 deg top-left (M7)")
corner("C13", 234700, -109900, 1, -1, "Corner 90 deg cross aisle -> right aisle (M7)")
corner("C14", 129600, -130100, -1, -1, "Corner 90 deg bottom-left (M7)")
corner("C16", 215200, -129300, 1, -1, "Corner 90 deg ramp -> ramp aisle; also covers ramp exit (M4/M8: no separate ramp mirrors)")

# ---- M3: columns, bays -------------------------------------------------------------------------
rows = []
for mid, jid, x, y, r, why in out:
    note = []
    best = None
    for cx, cy, w, h in cols:
        px = min(max(x, cx - w / 2), cx + w / 2); py = min(max(y, cy - h / 2), cy + h / 2)
        d = math.hypot(px - x, py - y)
        if d < 2000 and (best is None or d < best[0]): best = (d, px, py, (cx, cy, w, h))
    if best:
        d, x, y, c = best
        if c[2] <= 1000 and c[3] <= 1000:
            th = math.radians(r)
            x = c[0] + math.copysign(c[2] / 2, math.sin(th)); y = c[1] + math.copysign(c[3] / 2, -math.cos(th))
        note.append("on column" if d < 1 else f"moved {d/1000:.1f} m onto column/wall")
    else:
        note.append("no column within 2 m: on aisle edge")
    if on_bay(x, y, r):
        done = False
        for step in range(250, 3001, 250):
            for sx, sy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if not done and not on_bay(x + sx * step, y + sy * step, r):
                    x, y = x + sx * step, y + sy * step; done = True; note.append(f"shifted {step/1000:.2f} m off a bay")
        if not done: note.append("CHECK: on a parking bay")
    rows.append(dict(id=mid, junction=jid, x=round(x), y=round(y), rot=r, why=why, note="; ".join(note)))

with open("marks.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print(len(edges), "edges,", len(cols), "columns,", len(bays), "bays,", len(rows), "mirrors")
for r in rows: print(r["id"], r["x"], r["y"], r["rot"], "|", r["note"])

