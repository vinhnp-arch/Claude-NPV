"""Mirror placement for CT1 H2 test (rules M1-M5 in 01_convex-mirrors.md).
Facing of block A$C74BD2207: (sin r, -cos r) for rotation r.
Writes marks.csv: id,x,y,rot,junction,note
"""
import json, math, csv
import plot2 as P

cols = json.load(open("cols.json"))
# parking bays: closed polylines from the bay blocks, size of a car bay
bays = []
for g in P.geo:
    if g[0] == "P" and g[3] == "1" and ("xep xe" in g[2].lower() or g[2].lower().startswith("oto")):
        Q = P.pts(g[5]); xs = [p[0] for p in Q]; ys = [p[1] for p in Q]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        if 1800 < min(w, h) < 3200 and 4000 < max(w, h) < 6500:
            bays.append((min(xs), max(xs), min(ys), max(ys)))

def rot_for(fx, fy):
    """rotation (deg) so that the mirror faces (fx, fy)"""
    return round(math.degrees(math.atan2(fx, -fy))) % 360

def on_bay(x, y, r):
    th = math.radians(r); fx, fy = math.sin(th), -math.cos(th)
    for px, py in ((x, y), (x + fx * 700, y + fy * 700)):
        for b in bays:
            if b[0] + 50 < px < b[1] - 50 and b[2] + 50 < py < b[3] - 50:
                return True
    return False

def snap(x, y, r, maxd=3500):
    """M3: move onto the nearest column face within maxd (column face toward the facing direction)."""
    th = math.radians(r); fx, fy = math.sin(th), -math.cos(th)
    best = None
    for cx, cy, w, h in cols:
        # point on column outline nearest to (x, y)
        px = min(max(x, cx - w / 2), cx + w / 2); py = min(max(y, cy - h / 2), cy + h / 2)
        d = math.hypot(px - x, py - y)
        if d < maxd and (best is None or d < best[0]):
            best = (d, px, py, (cx, cy, w, h))
    return best

# (id, junction, x, y, facing vector, description)
# T rule (Observed): pair on the far side of the through aisle, +-3 m from the stem axis, facing back toward the stem.
E = 2750  # half aisle width (centreline to edge), measured 2750 on this plan
cands = []
def tee(jid, cx, cy, d, t, far_edge_pt_fn, label):
    for s in (-1, 1):
        x, y = far_edge_pt_fn(s)
        f = (d[0] - s * t[0], d[1] - s * t[1])
        cands.append([f"{jid}{'a' if s < 0 else 'b'}", jid, x, y, rot_for(*f), label])

# right perimeter edge x at a given y (diagonal line -51509,-247270 -> -48484,-194445)
def right_edge(y):
    if y > -187450: return -50947
    if y > -194445: return -50832 + (y + 188027) / (-193119 + 188027) * (-48709 + 50832)
    return -48484 + (y + 194445) / (-247270 + 194445) * (-51509 + 48484)

tee("J1", -103307, -176934, (0, -1), (1, 0), lambda s: (-103307 + s * 3000, -174184), "T: spine meets top perimeter")
tee("J2", -136607, -190731, (1, 0), (0, 1), lambda s: (-139357, -190731 + s * 3000), "T: west arm meets left perimeter")
tee("J4", -53697, -191931, (-1, 0), (0, 1), lambda s: (right_edge(-191931 + s * 3000), -191931 + s * 3000), "T: ramp aisle meets right perimeter")
tee("J5", -103307, -203726, (1, 0), (0, 1), lambda s: (-106057, -203726 + s * 3000), "T: aisle y-203.7 meets spine")
tee("J6", -53697, -203726, (-1, 0), (0, 1), lambda s: (right_edge(-203726 + s * 3000), -203726 + s * 3000), "T: aisle y-203.7 meets right perimeter")
tee("J7", -103307, -215141, (1, 0), (0, 1), lambda s: (-106057, -215141 + s * 3000), "T: aisle y-215.1 meets spine")
tee("J8", -86502, -215141, (0, -1), (1, 0), lambda s: (-86502 + s * 3000, -212391), "T: aisle x-86.5 meets aisle y-215.1")
tee("J9", -103307, -245489, (0, 1), (1, 0), lambda s: (-103307 + s * 3000, -248239), "T: spine meets bottom perimeter")
tee("J10", -86502, -245489, (0, 1), (1, 0), lambda s: (-86502 + s * 3000, -248239), "T: aisle x-86.5 meets bottom perimeter")
# J3 crossroads (spine x -103.3 / west arm y -190.7 / ramp aisle y -191.9). M2: main route = traffic from the ramp,
# so the pair serves it like a T: on the far (west) side, at the two island corners, facing back east.
cands.append(["J3a", "J3", -106057, -194981, rot_for(1, 1), "Crossroads at ramp aisle: SW corner (main route = ramp traffic)"])
cands.append(["J3b", "J3", -106057, -187981, rot_for(1, -1), "Crossroads at ramp aisle: NW corner (main route = ramp traffic)"])
# M4 ramp mouths: facing the cars leaving the ramp. West exit = north lane heading west; east exit = south lane heading east.
cands.append(["R1a", "Ramp W", -98757, -187331, rot_for(1, -1), "Ramp west mouth, faces cars leaving westward"])
cands.append(["R1b", "Ramp W", -98757, -195731, rot_for(1, 1), "Ramp west mouth, faces cars leaving westward"])
cands.append(["R2a", "Ramp E", -59102, -187331, rot_for(-1, -1), "Ramp east mouth, faces cars leaving eastward"])
cands.append(["R2b", "Ramp E", -58847, -197026, rot_for(-1, 1), "Ramp east mouth, faces cars leaving eastward"])

rows = []
for cid, jid, x, y, r, lab in cands:
    note = []
    sn = snap(x, y, r)
    if sn:
        d, px, py, c = sn
        if d > 1:
            note.append(f"moved {d/1000:.1f} m onto column/wall at ({c[0]/1000:.1f},{c[1]/1000:.1f})")
        else:
            note.append("on column")
        x, y = px, py
        if c[2] <= 1000 and c[3] <= 1000:
            # small column: mount on the column corner that points the way the mirror faces (as in the sample drawing)
            th = math.radians(r)
            x = c[0] + math.copysign(c[2] / 2, math.sin(th)); y = c[1] + math.copysign(c[3] / 2, -math.cos(th))
    else:
        note.append("no column within 3.5 m: placed on aisle edge")
    if on_bay(x, y, r):
        # M3: slide along the edge up to 3 m to get off the bay
        moved = False
        th = math.radians(r)
        for step in range(250, 3001, 250):
            for sgn in (1, -1):
                for ax in ((1, 0), (0, 1)):
                    nx, ny = x + sgn * step * ax[0], y + sgn * step * ax[1]
                    if not on_bay(nx, ny, r) and not moved:
                        note.append(f"shifted {step/1000:.2f} m off a parking bay"); x, y = nx, ny; moved = True
        if not moved:
            note.append("CHECK: sits on a parking bay")
    rows.append(dict(id=cid, junction=jid, x=round(x), y=round(y), rot=r, why=lab, note="; ".join(note)))

with open("marks.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
print(len(bays), "bays;", len(rows), "mirrors")
for r in rows: print(r)
