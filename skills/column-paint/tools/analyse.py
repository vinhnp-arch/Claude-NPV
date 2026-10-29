"""
analyse.py - decide WHERE the column-paint triangles and tags go (skill column-paint).
Read-only: reads a DXF copy of the user's drawing, writes CSV/PNG/JSON into --out. Never touches the DWG.

Rules (trained on the user's example "Column paint example.dwg", sheets SON COT B1/B2/B3, 2026-10-20):
  R1  One triangle per column face, centred on the face, pointing at it, tip TIP_GAP mm off the face.
  R2  No triangle on a face that has wall geometry within BLOCK_MM of it (face against a wall, room or ramp).
  R3  No triangles at all on a column set in a wall line (a wall runs out of two opposite faces).
  R4  No triangle on a face that looks into a room: the point PROBE_MM out of the face must lie in a big open
      area (>= MIN_PARK_M2). Areas are found from the wall layers, door gaps up to 2*CLOSE_MM are closed first.
  R5  Tag box at the column's upper right: box left = column right + TAG_DX, box top = column top + TAG_DY.
      If that spot is taken (other column, triangle, tag or wall) try upper-left, lower-right, lower-left.
  R6  Numbering: suggested order (user: "different every project, suggest the most logical one first"):
      per zone, grid rows from top to bottom, snake (row 1 left->right, row 2 right->left ...).
All sizes are model mm at 1:200 and scale with --scale.

Usage:
  python analyse.py --dxf work.dxf --area x0,y0,x1,y1 --level B2 --out <dir>
                    [--columns "*S-Cot vach*"] [--walls "..."] [--blockers "..."] [--zones "A:x0,y0,x1,y1;B:..."]
                    [--scale 200] [--reference ref.json]
"""
import argparse, collections, fnmatch, json, logging, math, os, sys
import numpy as np
import ezdxf
logging.getLogger("ezdxf").setLevel(logging.ERROR)   # "copy process ignored DIMASSOC ..." warnings are harmless here

# ---------------- constants (trained values, 1:200) ----------------
TRI_W, TRI_D = 466.0, 404.0      # triangle block size (example: 300x260 block at 1.554)
TIP_GAP = 240.0                  # tip -> face (example median 236-243)
BLOCK_MM = 400.0                 # R2 probe depth
RUN_NEAR, RUN_FAR = 100.0, 400.0 # R3: a wall line touching the face (<=100) and running on (>=400)
TOUCH_MM = 50.0                  # R3b: wall (not plaster) within this distance of the column -> column not marked (0 = off)
PROBE_MM = 500.0                 # R4 probe distance
CLOSE_MM = 1000.0                # R4 closes gaps up to 2.0 m (doors, lobby openings). Was 700 (1.4 m); 1000 from
                                 # 2026-10-20 ("columns indoors don't need numbering", 150TH B1 lobby): CT5 97.3 -> 99.3 %, H2 B2 89.7 % unchanged
MIN_PARK_M2 = 300.0              # R4 smallest open area that counts as car park
CELL = 100.0                     # R4 raster cell
PARK_FRACTION = 0.10             # R4: an open area must also be >= 10 % of the largest open area to count as car park
COLS_CLOSE_ROOMS = True          # R4: column outlines also close rooms (wall pieces + door gaps)
TAG_W, TAG_H = 1152.0, 1258.0    # tag box (example 5.76 x 6.29 mm at 1:200)
TAG_DX, TAG_DY = 750.0, 330.0    # R5 (example medians 740-750 / 315-330)
COL_MIN_AREA = 4e4               # ignore outlines smaller than 200x200
COL_MAX_SHORT, COL_MAX_LONG = 3000.0, 5000.0   # bigger outlines = cores / walls (not columns yet)
ROW_TOL = 2500.0                 # R6: a gap bigger than this between column centres (Y) starts a new row
GRID_SNAP = 2500.0               # R6: a column belongs to the nearest horizontal grid axis within this distance
DEF_GRID = "*S-Truc,*A-axis"     # grid axis layers (CT5: Truc tang HAM - CT5$0$S-Truc, H2: XR luoi cot tang ham$0$A-axis)

DEF_COLUMNS = "*S-Cot vach"
DEF_WALLS = ("*$0$A-Wall,*$0$A-Material,*$0$A-line1,*$0$A-line2,*$0$A-Line,*$0$A-WALL HIDDEN,*$0$A-Vua trat")
DEF_BLOCKERS_EXCLUDE = "*Vua trat"   # plaster lines ring every column, so they only count for R3/R4


def pats(s):
    return [p.strip().lower() for p in s.split(",") if p.strip()]


def match(layer, plist):
    l = layer.lower()
    return any(fnmatch.fnmatchcase(l, p) for p in plist)


# ---------------- 1. read geometry ----------------
def read_geometry(path, area, colpats, wallpats, gridpats=None, gridys=None):
    """Columns (closed outlines), wall segments, and (optional) Y of horizontal grid axes into gridys."""
    doc = ezdxf.readfile(path)
    x0, y0, x1, y1 = area
    cols, segs = [], []
    gridpats = gridpats or []

    def in_area(xs, ys):
        return not (max(xs) < x0 or min(xs) > x1 or max(ys) < y0 or min(ys) > y1)

    def add_seg(a, b, lay):
        if in_area((a[0], b[0]), (a[1], b[1])):
            segs.append((a[0], a[1], b[0], b[1], lay))

    def walk(ents, depth):
        for e in ents:
            t = e.dxftype()
            try:
                if t == "INSERT":
                    if depth < 8:
                        walk(e.virtual_entities(), depth + 1)
                    continue
                lay = e.dxf.layer
                if gridys is not None and t == "LINE" and gridpats and match(lay, gridpats):
                    s_, e_ = e.dxf.start, e.dxf.end
                    if abs(s_.y - e_.y) < 1 and abs(s_.x - e_.x) > 10000 and y0 <= s_.y <= y1:
                        gridys.append(s_.y)          # horizontal grid axis
                    continue
                isc, isw = match(lay, colpats), match(lay, wallpats)
                if not (isc or isw):
                    continue
                if t == "LWPOLYLINE":
                    pts = [(p[0], p[1]) for p in e.vertices_in_wcs()]
                    closed = e.closed or (len(pts) > 3 and math.dist(pts[0], pts[-1]) < 1)
                elif t == "POLYLINE":
                    pts = [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
                    closed = e.is_closed
                elif t in ("CIRCLE", "ARC"):
                    pts = [(p.x, p.y) for p in e.flattening(30)]
                    closed = t == "CIRCLE"
                elif t == "LINE":
                    pts = [(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]
                    closed = False
                else:
                    continue
                if len(pts) < 2:
                    continue
                if isw:
                    ring = pts + ([pts[0]] if closed else [])
                    for i in range(len(ring) - 1):
                        add_seg(ring[i], ring[i + 1], lay)
                if isc and closed and len(pts) >= 3:
                    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
                    if in_area(xs, ys):
                        cols.append({"layer": lay, "pts": pts, "circle": t == "CIRCLE"})
            except Exception:
                pass

    walk(doc.modelspace(), 0)
    return cols, segs


def column_boxes(cols, segs=None):
    """Column bounding boxes. Outlines on the column layer that are too big to be columns (perimeter wall,
    cores, long walls) are added to segs as walls (CT5: perimeter wall drawn on S-Wall, 2026-10-20)."""
    out = []
    for c in cols:
        xs = [p[0] for p in c["pts"]]; ys = [p[1] for p in c["pts"]]
        b = (min(xs), min(ys), max(xs), max(ys))
        w, h = b[2] - b[0], b[3] - b[1]
        if min(w, h) > COL_MAX_SHORT or max(w, h) > COL_MAX_LONG:
            if segs is not None:
                ring = c["pts"] + [c["pts"][0]]
                for i in range(len(ring) - 1):
                    segs.append((ring[i][0], ring[i][1], ring[i + 1][0], ring[i + 1][1], c["layer"] + " (big outline)"))
            continue
        if w * h < COL_MIN_AREA:
            continue
        if any(abs(b[0] - o["b"][0]) < 2 and abs(b[1] - o["b"][1]) < 2 and abs(b[2] - o["b"][2]) < 2 and abs(b[3] - o["b"][3]) < 2 for o in out):
            continue   # same outline twice (nested copies)
        out.append({"b": b, "circle": c["circle"], "layer": c["layer"]})
    # drop outlines inside another (e.g. plaster ring + column)
    keep = []
    for o in out:
        b = o["b"]
        if any(p is not o and p["b"][0] <= b[0] + 1 and p["b"][1] <= b[1] + 1 and p["b"][2] >= b[2] - 1 and p["b"][3] >= b[3] - 1
               and (p["b"][2] - p["b"][0]) * (p["b"][3] - p["b"][1]) > (b[2] - b[0]) * (b[3] - b[1]) + 1 for p in out):
            continue
        keep.append(o)
    return keep


# ---------------- spatial hash for segments ----------------
class SegIndex:
    def __init__(self, segs, size=2000.0):
        self.s, self.size, self.g = segs, size, collections.defaultdict(list)
        for i, (ax, ay, bx, by, _) in enumerate(segs):
            for gx in range(int(min(ax, bx) // size), int(max(ax, bx) // size) + 1):
                for gy in range(int(min(ay, by) // size), int(max(ay, by) // size) + 1):
                    self.g[(gx, gy)].append(i)

    def query(self, box):
        x0, y0, x1, y1 = box; seen = set()
        for gx in range(int(x0 // self.size), int(x1 // self.size) + 1):
            for gy in range(int(y0 // self.size), int(y1 // self.size) + 1):
                for i in self.g.get((gx, gy), ()):
                    if i not in seen:
                        seen.add(i)
                        if clip(self.s[i], box):
                            yield self.s[i], clip(self.s[i], box)


def clip(s, box):
    """Liang-Barsky: clipped (ax, ay, bx, by) of segment s inside box, or None."""
    x0, y0, x1, y1 = box
    ax, ay, bx, by = s[0], s[1], s[2], s[3]
    dx, dy = bx - ax, by - ay
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
        if p == 0:
            if q < 0:
                return None
        else:
            r = q / p
            if p < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
    if t0 > t1:
        return None
    return (ax + t0 * dx, ay + t0 * dy, ax + t1 * dx, ay + t1 * dy)


# ---------------- 2. car-park area raster (R4) ----------------
def park_mask(segs, area, close_mm):
    x0, y0, x1, y1 = area
    nx, ny = int((x1 - x0) / CELL) + 1, int((y1 - y0) / CELL) + 1
    wall = np.zeros((ny, nx), bool)
    for ax, ay, bx, by, _ in segs:
        n = int(max(abs(bx - ax), abs(by - ay)) / (CELL / 2)) + 1
        t = np.linspace(0, 1, n + 1)
        ix = ((ax + (bx - ax) * t - x0) / CELL).astype(int); iy = ((ay + (by - ay) * t - y0) / CELL).astype(int)
        ok = (ix >= 0) & (ix < nx) & (iy >= 0) & (iy < ny)
        wall[iy[ok], ix[ok]] = True
    dil = wall.copy()
    for _ in range(int(close_mm / CELL)):
        d2 = dil.copy()
        d2[1:, :] |= dil[:-1, :]; d2[:-1, :] |= dil[1:, :]; d2[:, 1:] |= dil[:, :-1]; d2[:, :-1] |= dil[:, 1:]
        dil = d2
    lab = np.zeros((ny, nx), np.int32); sizes = {}; cur = 0
    free = ~dil
    for sy in range(ny):
        for sx in np.nonzero(free[sy] & (lab[sy] == 0))[0]:
            if lab[sy, sx]:
                continue
            cur += 1; q = collections.deque([(sy, sx)]); lab[sy, sx] = cur; n = 0
            while q:
                y, x = q.popleft(); n += 1
                for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                    if 0 <= yy < ny and 0 <= xx < nx and free[yy, xx] and not lab[yy, xx]:
                        lab[yy, xx] = cur; q.append((yy, xx))
            sizes[cur] = n
    q = collections.deque(zip(*np.nonzero(lab)))   # grow back into the closing band, never through a real wall
    while q:
        y, x = q.popleft()
        for yy, xx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= yy < ny and 0 <= xx < nx and not wall[yy, xx] and not lab[yy, xx]:
                lab[yy, xx] = lab[y, x]; q.append((yy, xx))
    # an open area is car park if it is >= MIN_PARK_M2 AND >= PARK_FRACTION of the largest one
    # (150TH B3, 2026-10-20: a ~400 m2 wastewater-tank room passed the plain 300 m2 test)
    biggest = max(sizes.values()) if sizes else 0
    parks = [r for r, n in sizes.items() if n * CELL * CELL / 1e6 >= MIN_PARK_M2 and n >= PARK_FRACTION * biggest]
    return np.isin(lab, parks), wall, {r: round(sizes[r] * CELL * CELL / 1e6) for r in parks}


# ---------------- 3. faces ----------------
FACES = {  # name: (direction the triangle points, outward normal)
    "E": (180.0, (1, 0)), "W": (0.0, (-1, 0)), "N": (270.0, (0, 1)), "S": (90.0, (0, -1))}


def face_geom(b, f):
    """Face midpoint, half width of the probe strip (middle 50% of the face), axis."""
    w, h = b[2] - b[0], b[3] - b[1]
    mx, my = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    if f == "E": return (b[2], my), h / 4
    if f == "W": return (b[0], my), h / 4
    if f == "N": return (mx, b[3]), w / 4
    return (mx, b[1]), w / 4


def strip(b, f, d0, d1):
    (px, py), hw = face_geom(b, f)
    nx, ny = FACES[f][1]
    if nx:
        xa, xb = sorted((px + nx * d0, px + nx * d1)); return (xa, py - hw, xb, py + hw)
    ya, yb = sorted((py + ny * d0, py + ny * d1)); return (px - hw, ya, px + hw, yb)


def dist_from_face(b, f, x, y):
    if f == "E": return x - b[2]
    if f == "W": return b[0] - x
    if f == "N": return y - b[3]
    return b[1] - y


def analyse(a):
    area = [float(v) for v in a.area.split(",")]
    k = a.scale / 200.0
    colpats, wallpats = pats(a.columns), pats(a.walls)
    blockpats = pats(a.blockers) if a.blockers else None
    excl = pats(DEF_BLOCKERS_EXCLUDE)
    print("ANALYSE: reading", a.dxf, flush=True)
    gridys = []
    raw, segs = read_geometry(a.dxf, area, colpats, wallpats, pats(a.grid), gridys)
    gridys = sorted(set(round(y / 100) * 100 for y in gridys))   # merge copies of the same axis
    print("ANALYSE: %d horizontal grid axes" % len(gridys), flush=True)
    # extra walls from a CSV (x0,y0,x1,y1,kind): ACA walls read back from a colour-coded PDF plot when
    # -EXPORTTOAUTOCAD fails (150TH B3, 2026-10-20; tool: aca-walls-from-pdf.py)
    if a.extra_walls:
        import csv as _csv
        n0 = len(segs)
        for r in _csv.DictReader(open(a.extra_walls)):
            if r.get("kind", "wall") == "wall":
                segs.append((float(r["x0"]), float(r["y0"]), float(r["x1"]), float(r["y1"]), "ACA wall (from PDF)"))
        print("ANALYSE: %d extra wall segments from %s" % (len(segs) - n0, os.path.basename(a.extra_walls)), flush=True)
    cols = column_boxes(raw, segs)
    blk = [s for s in segs if (match(s[4], blockpats) if blockpats else not match(s[4], excl))]
    print("ANALYSE: %d column outlines -> %d columns, %d wall segments (%d blockers)" % (len(raw), len(cols), len(segs), len(blk)), flush=True)
    iw, ib = SegIndex(segs), SegIndex(blk)
    # rooms: column / wall-piece outlines are obstacles too (CT5 lobby "Sanh TM" is closed by wall pieces drawn
    # on the column layer, 2026-10-20)
    colsegs = []
    if COLS_CLOSE_ROOMS:
        for c in cols:
            b = c["b"]
            for p, q in (((b[0], b[1]), (b[2], b[1])), ((b[2], b[1]), (b[2], b[3])), ((b[2], b[3]), (b[0], b[3])), ((b[0], b[3]), (b[0], b[1]))):
                colsegs.append((p[0], p[1], q[0], q[1], "column outline"))
    park, wallras, parts = park_mask(segs + colsegs, area, a.close_mm)
    print("ANALYSE: open areas counted as car park (m2):", parts, flush=True)

    tris, notes = [], []
    for ci, c in enumerate(cols):
        b = c["b"]
        runs = set()
        for f in FACES:
            for s, cs in iw.query(strip(b, f, 0, 1000)):
                d = sorted((dist_from_face(b, f, cs[0], cs[1]), dist_from_face(b, f, cs[2], cs[3])))
                if d[0] <= RUN_NEAR and d[1] >= RUN_FAR:
                    runs.add(f); break
        c["inwall"] = {"E", "W"} <= runs or {"N", "S"} <= runs
        # R3b (user's CT5 corrections, 2026-10-20): a column that TOUCHES a wall is not marked at all
        c["touch"] = a.touch_mm > 0 and (any(True for _ in ib.query((b[0] - a.touch_mm, b[1] - a.touch_mm, b[2] + a.touch_mm, b[3] + a.touch_mm)))
                                         or (a.touch_run and bool(runs)))   # variant: a wall (plaster too) runs away from any face
        # user's per-project list (--force "x,y;..."): columns the user wants marked although a drawing quirk touches them
        if any(b[0] - 50 <= fx <= b[2] + 50 and b[1] - 50 <= fy <= b[3] + 50 for fx, fy in FORCE):
            c["inwall"] = False; c["touch"] = 0; c["forced"] = True
        c["faces"] = []
        if c["inwall"] or c["touch"]:
            continue
        for f, (ang, (nx, ny)) in FACES.items():
            forced = c.get("forced", False)                                # user's -force columns: all 4 faces (user 2026-10-25)
            if not forced and any(True for _ in ib.query(strip(b, f, 0, BLOCK_MM))):
                continue                                                   # R2
            (px, py), _ = face_geom(b, f)
            qx, qy = px + nx * PROBE_MM, py + ny * PROBE_MM
            ix, iy = int((qx - area[0]) / CELL), int((qy - area[1]) / CELL)
            if not forced and not (0 <= iy < park.shape[0] and 0 <= ix < park.shape[1] and park[iy, ix]):
                continue                                                   # R4
            tip = (px + nx * TIP_GAP * k, py + ny * TIP_GAP * k)
            tris.append({"col": ci, "face": f, "x": tip[0], "y": tip[1], "ang": ang})
            c["faces"].append(f)

    # ---- R6 numbering ----
    zones = []
    if a.zones:
        for z in a.zones.split(";"):
            n, bx = z.split(":"); zones.append((n.strip(), [float(v) for v in bx.split(",")]))
    def zone_of(c):
        cx, cy = (c["b"][0] + c["b"][2]) / 2, (c["b"][1] + c["b"][3]) / 2
        for n, bx in zones:
            if bx[0] <= cx <= bx[2] and bx[1] <= cy <= bx[3]:
                return n
        return "" if not zones else "?"
    marked = [c for c in cols if c["faces"]]
    byzone = collections.defaultdict(list)
    for c in marked:
        c["zone"] = zone_of(c); byzone[c["zone"]].append(c)
    for zn in sorted(byzone):
        # rows follow the horizontal GRID AXES when there are any: each column takes the Y of the nearest axis
        # (within GRID_SNAP); otherwise rows are clusters of column centres (a gap > ROW_TOL starts a new row)
        def rowkey(c):
            y = (c["b"][1] + c["b"][3]) / 2
            if gridys:
                g = min(gridys, key=lambda v: abs(v - y))
                if abs(g - y) <= GRID_SNAP:
                    return g, True
            return y, False
        cs = sorted(byzone[zn], key=lambda c: -rowkey(c)[0])
        rows, cur = [], []
        for c in cs:
            if cur:
                (yp, sp), (yc, sc) = rowkey(cur[-1]), rowkey(c)
                if yp - yc > (1.0 if (sp and sc) else ROW_TOL):   # on axes: every axis is its own row
                    rows.append(cur); cur = []
            cur.append(c)
        if cur: rows.append(cur)
        n = 0
        for ri, r in enumerate(rows):
            r.sort(key=lambda c: (c["b"][0] + c["b"][2]) / 2, reverse=bool(ri % 2))
            for c in r:
                n += 1; c["num"] = "%03d" % n

    # ---- R5 tags ----
    TW, TH, DX, DY = TAG_W * k, TAG_H * k, TAG_DX * k, TAG_DY * k
    obstacles = [c["b"] for c in cols]
    for t in tris:
        obstacles.append((t["x"] - TRI_D * k, t["y"] - TRI_D * k, t["x"] + TRI_D * k, t["y"] + TRI_D * k))
    def free(bx):
        for o in obstacles:
            if not (bx[2] <= o[0] or bx[0] >= o[2] or bx[3] <= o[1] or bx[1] >= o[3]):
                return False
        return not any(True for _ in iw.query(bx))
    tags = []
    for c in marked:
        b = c["b"]
        cands = [("UR", (b[2] + DX, b[3] + DY)), ("UL", (b[0] - DX - TW, b[3] + DY)),
                 ("LR", (b[2] + DX, b[1] - DY + TH)), ("LL", (b[0] - DX - TW, b[1] - DY + TH))]
        pick = None
        for nm, (lx, ty) in cands:
            if free((lx, ty - TH, lx + TW, ty)):
                pick = (nm, lx, ty); break
        if not pick:
            pick = ("UR", cands[0][1][0], cands[0][1][1]); notes.append("CHECK tag %s%s %s: no free corner, put upper-right" % (a.level, c["zone"], c["num"]))
        obstacles.append((pick[1], pick[2] - TH, pick[1] + TW, pick[2]))
        tags.append({"x": pick[1], "y": pick[2], "khu": a.level + c["zone"], "so": c["num"], "corner": pick[0],
                     "col": [round(v) for v in b]})

    # ---- outputs ----
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "marks.csv"), "w", encoding="utf-8") as f:
        f.write("kind,x,y,rot,khu,so\n")
        for t in tris:   # block points +Y at rotation 0 -> rotation = pointing direction - 90
            f.write("TRI,%.1f,%.1f,%.2f,,\n" % (t["x"], t["y"], (t["ang"] - 90) % 360))
        for t in tags:
            f.write("TAG,%.1f,%.1f,0,%s,%s\n" % (t["x"], t["y"], t["khu"], t["so"]))
    summary = {"columns": len(cols), "marked_columns": len(marked), "in_wall_line": sum(1 for c in cols if c["inwall"]),
               "touching_wall": sum(1 for c in cols if c["touch"] and not c["inwall"]),
               "no_face": sum(1 for c in cols if not c["faces"] and not c["inwall"] and not c["touch"]), "triangles": len(tris),
               "tags": len(tags), "faces_per_column": dict(collections.Counter(len(c["faces"]) for c in cols)),
               "tag_corners": dict(collections.Counter(t["corner"] for t in tags)), "notes": notes,
               "base": [math.floor(area[0] / 1000) * 1000, math.floor(area[1] / 1000) * 1000]}
    json.dump({"summary": summary, "cols": [{"b": c["b"], "faces": c["faces"], "inwall": c["inwall"], "touch": c["touch"], "tag": (c.get("zone", "") + c.get("num", ""))} for c in cols],
               "tris": tris, "tags": tags}, open(os.path.join(a.out, "analysis.json"), "w"))
    for k_, v in summary.items():
        print("ANALYSE: %s = %s" % (k_, v))
    plot(a, area, cols, segs, tris, tags, TW, TH)
    if a.reference:
        compare(a.reference, cols, tris)


def plot(a, area, cols, segs, tris, tags, TW, TH):
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Polygon
    fig, ax = plt.subplots(figsize=(34, 20))
    for s in segs:
        ax.plot((s[0], s[2]), (s[1], s[3]), color="0.75", lw=0.3)
    for c in cols:
        b = c["b"]
        ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fill=False,
                               ec="red" if c["faces"] else ("orange" if c["inwall"] else "0.4"), lw=0.8))
    for t in tris:
        a_ = math.radians(t["ang"]); ux, uy = math.cos(a_), math.sin(a_); px, py = -uy, ux
        bx, by = t["x"] - ux * TRI_D, t["y"] - uy * TRI_D
        ax.add_patch(Polygon([(t["x"], t["y"]), (bx + px * TRI_W / 2, by + py * TRI_W / 2), (bx - px * TRI_W / 2, by - py * TRI_W / 2)], color="k"))
    for t in tags:
        ax.add_patch(Rectangle((t["x"], t["y"] - TH), TW, TH, fill=False, ec="blue", lw=0.6))
        ax.text(t["x"] + TW / 2, t["y"] - TH / 2, t["khu"] + "\n" + t["so"], ha="center", va="center", fontsize=5, color="blue")
    ax.set_aspect("equal"); ax.set_xlim(area[0], area[2]); ax.set_ylim(area[1], area[3]); ax.axis("off")
    ax.set_title("column-paint check: red = marked column, orange = set in a wall line, grey = no face to the car park", fontsize=14)
    plt.savefig(os.path.join(a.out, "check.png"), dpi=70, bbox_inches="tight")


def compare(ref_path, cols, tris):
    """Training aid: compare our faces with the user's triangles (ref JSON: {"tri": [[tipx, tipy, backx, backy], ...]})."""
    ref = json.load(open(ref_path))["tri"]
    def faces_of(tl):
        out = set()
        for x, y, ang in tl:
            best = None
            for ci, c in enumerate(cols):
                b = c["b"]
                d = math.hypot(max(b[0] - x, 0, x - b[2]), max(b[1] - y, 0, y - b[3]))
                if d < 700 and (best is None or d < best[0]):
                    best = (d, ci)
            if best:
                f = min(FACES, key=lambda f: abs(((FACES[f][0] - ang + 180) % 360) - 180))
                out.add((best[1], f))
        return out
    user = faces_of([(t[0], t[1], math.degrees(math.atan2(t[1] - t[3], t[0] - t[2])) % 360) for t in ref])
    ours = {(t["col"], t["face"]) for t in tris}
    allf = len(cols) * 4
    both = len(user & ours); extra = len(ours - user); miss = len(user - ours)
    print("COMPARE: faces %d | both marked %d | extra (ours only) %d | missing (user only) %d | agreement %.1f%%"
          % (allf, both, extra, miss, 100.0 * (allf - extra - miss) / allf))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dxf", required=True); ap.add_argument("--area", required=True)
    ap.add_argument("--level", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--columns", default=DEF_COLUMNS); ap.add_argument("--walls", default=DEF_WALLS)
    ap.add_argument("--blockers", default=""); ap.add_argument("--zones", default="")
    ap.add_argument("--scale", type=float, default=200.0); ap.add_argument("--reference", default="")
    ap.add_argument("--grid", default=DEF_GRID)
    ap.add_argument("--touch-mm", dest="touch_mm", type=float, default=TOUCH_MM)
    ap.add_argument("--touch-run", dest="touch_run", type=int, default=0)
    ap.add_argument("--close-mm", dest="close_mm", type=float, default=CLOSE_MM)
    ap.add_argument("--extra-walls", dest="extra_walls", default="")
    ap.add_argument("--force", default="")   # "x,y;..." columns to mark despite rules 3/3b (user 2026-10-25, 150TH B2)
    _a = ap.parse_args()
    FORCE = [tuple(float(v) for v in p.split(",")) for p in _a.force.split(";") if "," in p]
    analyse(_a)
