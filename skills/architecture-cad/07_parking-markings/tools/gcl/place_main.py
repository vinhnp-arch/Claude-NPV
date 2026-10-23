"""Place mirrors on 254HQV B1-B5 from the user's main paths (2026-10-14), rules M1-M12.
Junctions are read from the user's arrows (level-local metres, level origin = 0,0; level n is shifted 189 m * (n-1) in X).
Kinds:
  corner(c, a1, a2)        M7: 1 mirror on the outer corner, facing into the bend (only <= ~100 deg bends are listed)
  tee(c, stem, through)    T rule: pair on the far side, +-3 m from the stem axis, facing back to the stem
  hub(c, [q1, q2])         crossroads / hub: mirrors on the given corner directions, facing the centre
Output: marks_all.csv (+ per level preview).
"""
import math, csv, sys
import plot2 as P

def U(x, y):
    n = math.hypot(x, y); return (x / n, y / n)
N, S, E, Wd = (0, 1), (0, -1), (1, 0), (-1, 0)
NE, NW, SE, SW = U(1, 1), U(-1, 1), U(1, -1), U(-1, -1)

J = {
 1: [("W1", "corner", (-39.5, 3.5), S, E, "left aisle / ramp (west end)"),
     ("W2", "corner", (-7.0, 3.5), Wd, S, "ramp (east end) / east aisle"),
     ("W4", "corner", (-39.5, -34.5), N, E, "left aisle / bottom aisle"),
     ("W3", "hub", (-6.0, -31.0), [SW, NE], None, "hub: west loop / ramp D (down) / middle aisle"),
     ("G1", "tee", (8.0, -28.5), N, E, "up-to-ground path turns north off the middle aisle"),
     ("G2", "corner", (7.0, 3.5), S, E, "up-to-ground path turns east to ramp B"),
     ("G3", "tee", (41.0, -28.5), Wd, N, "ramp C (from/to B2) meets middle aisle and the down path"),
     ("B1", "corner", (41.0, -38.0), Wd, N, "down path turns north to ramp C")],
 2: [("W1", "corner", (-40.0, 4.0), S, E, "left aisle / ramp (west end)"),
     ("W2", "corner", (-7.0, 4.0), Wd, S, "ramp (east end) / east aisle"),
     ("W4", "corner", (-40.0, -34.5), N, E, "left aisle / bottom aisle"),
     ("E1", "tee", (7.5, -38.0), U(-0.941, -0.338), U(-0.338, 0.941), "motorbike path leaves the car path (SW)"),
     ("E2", "corner", (5.6, 12.8), S, E, "car path NW corner"),
     ("E3", "tee", (39.5, 12.8), S, E, "ramp down (to B3) leaves the top aisle; motorbike path joins from the east"),
     ("E4", "corner", (10.7, -45.4), E, U(-0.338, 0.941), "ramp exit (westbound) bends north-west (M4: faces cars leaving the ramp)"),
     ("M1", "corner", (-15.1, -62.0), U(0.69, 0.72), U(0.73, -0.69), "motorbike path corner (west)"),
     ("M3", "corner", (49.0, -76.5), Wd, N, "motorbike path corner (south-east)")],
 3: [("W1", "corner", (-51.4, 3.7), S, E, "outer left lane / ramp (west end)"),
     ("W2", "corner", (-8.8, 2.5), Wd, S, "ramp (east end) / east aisle"),
     ("W4", "corner", (-51.4, -35.0), N, E, "outer left lane / bottom aisle"),
     ("W5", "tee", (-40.0, -35.0), N, E, "inner lane (has arrows) meets bottom aisle"),
     ("E1", "hub", (3.0, -29.5), [NW, SE], None, "hub: north path / cross aisle / diagonal / branch to ramp"),
     ("E2", "corner", (4.0, 5.0), S, E, "NW corner"),
     ("E3", "corner", (48.0, 5.0), Wd, S, "NE corner"),
     ("E4", "tee", (49.5, -28.3), Wd, N, "cross aisle meets east aisle"),
     ("E5", "tee", (51.0, -46.5), Wd, N, "ramp exit meets east aisle"),
     ("E6", "corner", (52.8, -75.5), Wd, N, "SE corner"),
     ("E8", "corner", (-22.3, -64.9), U(0.755, -0.655), U(0.61, 0.79), "west corner of the diagonal ring"),
     ("E9", "corner", (3.0, -45.5), N, E, "branch turns east onto the ramp (M4: faces cars leaving the ramp)")],
 4: [("W1", "corner", (-50.5, 4.5), S, E, "outer left lane / ramp (west end)"),
     ("W2", "corner", (-8.2, 3.5), Wd, S, "ramp (east end) / east aisle"),
     ("W4", "corner", (-51.3, -33.0), N, E, "outer left lane / bottom aisle"),
     ("W3", "corner", (-10.7, -33.3), N, Wd, "east aisle / bottom aisle (drawn square: check)"),
     ("W5", "tee", (-40.0, -33.0), N, E, "inner lane (has arrows) meets bottom aisle"),
     ("E2", "corner", (6.5, 13.6), S, E, "NW corner"),
     ("E3", "corner", (47.4, 12.5), Wd, S, "NE corner"),
     ("E5", "tee", (51.0, -45.4), Wd, N, "ramp exit meets east aisle"),
     ("E6", "corner", (51.5, -76.0), Wd, N, "SE corner"),
     ("E8", "corner", (-20.6, -64.9), U(0.755, -0.655), U(0.61, 0.79), "west corner of the diagonal ring")],
 5: [("W1", "tee", (-40.0, 3.5), E, N, "ramp meets the left aisle (aisle continues north)"),
     ("W2", "corner", (-6.4, 4.8), Wd, S, "ramp (east end) / east aisle"),
     ("W4", "corner", (-40.0, -34.5), N, E, "left aisle / bottom aisle"),
     ("E2", "corner", (7.3, 12.0), S, E, "NW corner"),
     ("E3", "corner", (48.0, 12.5), Wd, S, "NE corner"),
     ("E5", "tee", (50.5, -46.3), Wd, N, "ramp exit meets east aisle"),
     ("E6", "corner", (51.5, -76.0), Wd, N, "SE corner"),
     ("E8", "corner", (-21.7, -63.7), U(0.755, -0.655), U(0.61, 0.79), "west corner of the diagonal ring")],
}

OBST = {"a-line", "a-line2", "a-line3", "vienngoai", "s-cot vach", "a-column", "dc", "a-wall"}
SEGS, COLS, CARS = [], [], []
for g in P.geo:
    if g[0] in "LP":
        ly = g[1].split("$0$")[-1].lower()
        if ly not in OBST: continue
        s = g[3] if g[0] == "L" else (g[5] if len(g) > 5 else "")
        Q = P.pts(s)
        if not Q: continue
        if g[0] == "P" and g[3] == "1" and len(Q) > 2:
            xs = [p[0] for p in Q]; ys = [p[1] for p in Q]
            if ly in ("s-cot vach", "a-column", "dc") and max(xs) - min(xs) <= 1200 and max(ys) - min(ys) <= 1200:
                COLS.append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(xs) - min(xs), max(ys) - min(ys)))
            Q = Q + [Q[0]]
        SEGS.extend(zip(Q, Q[1:]))
    elif g[0] == "I" and len(g) > 4 and (g[3].split("$0$")[-1] == "A$C1BD608E2" or "oto" in g[3].lower()):
        try: CARS.append(tuple(map(float, g[4].split()[:2])))
        except Exception: pass

def ray(x, y, dx, dy, maxd=14000):
    best = maxd
    for (ax, ay), (bx, by) in SEGS:
        if min(ax, bx) > x + maxd or max(ax, bx) < x - maxd or min(ay, by) > y + maxd or max(ay, by) < y - maxd: continue
        ex, ey = bx - ax, by - ay
        den = dx * ey - dy * ex
        if abs(den) < 1e-9: continue
        t = ((ax - x) * ey - (ay - y) * ex) / den
        u = ((ax - x) * dy - (ay - y) * dx) / den
        if 1 < t < best and -1e-6 <= u <= 1 + 1e-6: best = t
    return best
def rot_for(f): return round(math.degrees(math.atan2(f[0], -f[1]))) % 360

rows = []
levels = [int(a) for a in sys.argv[1:]] or [1, 2, 3, 4, 5]
for lv in levels:
    OX = (lv - 1) * 189000
    for jid, kind, c, a, b, why in J[lv]:
        cx, cy = OX + c[0] * 1000, c[1] * 1000
        cand = []   # (x, y, facing, start-ray-distance)
        if kind == "corner":
            o = U(-(a[0] + b[0]), -(a[1] + b[1]))
            d = ray(cx, cy, *o)
            cand.append((cx + o[0] * (d - 300), cy + o[1] * (d - 300), (-o[0], -o[1]), d, "M7 corner: outer corner, facing into the bend"))
        elif kind == "tee":
            s, t = a, b
            for k in (-1, 1):
                px, py = cx + t[0] * k * 3000, cy + t[1] * k * 3000
                d = ray(px, py, -s[0], -s[1])
                f = U(s[0] - k * t[0], s[1] - k * t[1])
                cand.append((px - s[0] * (d - 300), py - s[1] * (d - 300), f, d, "T: far side, 3 m off the side-path axis, facing back to it"))
        elif kind == "hub":
            for q in a:
                d = ray(cx, cy, *q)
                cand.append((cx + q[0] * (d - 300), cy + q[1] * (d - 300), (-q[0], -q[1]), d, "Hub: corner facing the centre (ramp traffic: keep both, M11)"))
        for i, (x, y, f, d, rule) in enumerate(cand):
            note = []
            if d >= 13900: note.append("CHECK: no edge found within 14 m")
            best = None
            for (qx, qy, w, h) in COLS:
                px = min(max(x, qx - w / 2), qx + w / 2); py = min(max(y, qy - h / 2), qy + h / 2)
                dd = math.hypot(px - x, py - y)
                if dd <= 1000 and (best is None or dd < best[0]): best = (dd, qx, qy, w, h)
            if best:
                _, qx, qy, w, h = best
                if abs(f[0]) > 0.2: x = qx + math.copysign(w / 2, f[0])
                if abs(f[1]) > 0.2: y = qy + math.copysign(h / 2, f[1])
                note.append("on column (M12)")
            else:
                note.append("on aisle edge")
            if any(math.hypot(x - a2, y - b2) < 1300 for a2, b2 in CARS): note.append("CHECK: next to a parked car")
            # M10: what the mirror sees, 45 deg either side of its facing
            v1 = (f[0] * 0.7071 - f[1] * 0.7071, f[0] * 0.7071 + f[1] * 0.7071); v2 = (f[0] * 0.7071 + f[1] * 0.7071, -f[0] * 0.7071 + f[1] * 0.7071)
            s1, s2 = ray(x + f[0] * 400, y + f[1] * 400, *v1, 20000), ray(x + f[0] * 400, y + f[1] * 400, *v2, 20000)
            if max(s1, s2) < 5000: note.append(f"CHECK M10: view only {max(s1, s2)/1000:.1f} m")
            rows.append(dict(id=f"B{lv}-{jid}{'ab'[i] if len(cand) > 1 else ''}", level=lv, junction=jid, kind=kind,
                             x=round(x), y=round(y), lx=round((x - OX) / 1000, 1), ly=round(y / 1000, 1), rot=rot_for(f), why=why, rule=rule, note="; ".join(note)))
with open("marks_all.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
for lv in levels:
    rr = [r for r in rows if r["level"] == lv]
    print(f"B{lv}: {len(rr)} mirrors")
    for r in rr: print(f"   {r['id']:9s} ({r['lx']:6.1f},{r['ly']:6.1f}) rot {r['rot']:3d}  {r['note']}")
