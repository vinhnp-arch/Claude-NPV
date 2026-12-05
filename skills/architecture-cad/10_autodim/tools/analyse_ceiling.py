"""AutoDim - ceiling fixtures (v2, 2026-11-18). Read-only analysis of a model-space DXF (+ the layouts' paper space).

For every room / bay and each direction it builds chain dimensions
    MAIN chain      : wall/column face -> every fixture row it can reach -> wall/column face
    SECONDARY chains: fixtures the main chain cannot reach without crossing a wall / WC / stair:
                      anchored to ONE wall or column face, stopping at the last fixture
and writes dims.csv (dimension segments + error circles, already in paper space of the right layout),
chains.json, errors.csv and check.png.

Rules (user's corrections on CT1 2026-11-17 and CT2 2026-11-18; see ../README.md):
  R1  fixtures   = blocks on the fixture layers (top level) + blocks found by NAME at any depth (--fixture-blocks:
                   detectors, sprinklers, nested downlights); point = block insertion point
  R2  zones      = room outlines (A-DoDienTich); without outlines: fixtures <= 2.5 m apart with no wall between (R2b)
  R3  rows       = fixture centres along the measured axis; fixtures closer than --merge (100 mm) are ONE point at
                   their MIDPOINT (user: a near-aligned pair is a drawing error, the midpoint wins); a spread above
                   --error-min (5 mm) is reported and the odd fixture(s) circled on the layout (A-Symbol)
  R4  line       = candidates in the gaps between fixture rows (mid-gap, quarter-gap, 600 mm beside the outer
                   rows). Ranked, in the user's order:
                     1. both ends on a wall / column / edge face (facade line only as fallback, R5d)
                     2. crosses nothing: stairs (found by their treads), ceiling tags (read from the layouts),
                        small columns, nor runs along another dim line
                     3. reaches the most fixture rows (walls on the line split it; the part with most rows wins)
                     4. does not cross fixture outlines nor run along a wall / facade line
                     5. closest to the room's fixture centre
                   texts never move the line (R4d is done afterwards)
  R4d texts      = each text takes the first free spot: centred above, centred below, slid along the line up to
                   600 mm; free = clear of fixtures, walls, columns, stairs, tags, every printed line and the dims
  R5  ends       = nearest wall / plaster / glass / room-outline face from the end rows (<= 6 m); R5c column face
                   within 300 mm of the line (plaster face); R5d shopfront fallback (glass, doors, slab edge)
  R6b secondary  = rows the main chain cannot reach get a secondary chain on their own clear line: anchored to the
                   wall/column face on the far side (else the near side), ends at the last fixture
  R7  skip       = a zone + direction already dimensioned (existing dims share >= 50 % of the points) is skipped
  R8  fill       = detectors / sprinklers missing from a user's chain are added into it (paper space only)
"""
import argparse, bisect, collections, csv, fnmatch, json, logging, math, os, sys
import numpy as np
import ezdxf
from ezdxf import bbox
logging.getLogger("ezdxf").setLevel(logging.ERROR)

ap = argparse.ArgumentParser()
ap.add_argument("--dxf", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--fixtures", default="AV-E-LT-*,AV-M-HVAC-THIET BI*,ARCHVN-AC THIET BI*", help="fixture layers (wildcards, comma list)")
ap.add_argument("--fixture-blocks", default="ĐẦU BÁO*,DAU BAO*,*Sprinkler*,*Sprinker*,AV-E-Den*",
                help="fixture block names found at any depth (wildcards, comma list; '' = off)")
ap.add_argument("--rooms", default="A-DoDienTich", help="room outline layer(s)")
ap.add_argument("--edges", default="A-Wall,A-WALL*,A-Vua trat,Kinh,S-Wall,S-Cot*,A-Column,A-DoDienTich",
                help="layers whose faces end a chain (last part of xref names, wildcards)")
ap.add_argument("--columns", default="S-Wall,S-Cot*,S-Column*,A-Column", help="column outline layers (closed polylines)")
ap.add_argument("--no-column-face", action="store_true", help="turn R5c off")
ap.add_argument("--column-near", type=float, default=300.0, help="R5c: max distance dimension line -> column (mm)")
ap.add_argument("--finish", default="A-Vua trat", help="R5c: plaster / finish layers around columns")
ap.add_argument("--facade", default="玻璃层,Kinh,A-Door,A-line1,A-Glass*,*Curtain*",
                help="R5d: shopfront / glass layers used only when no wall face is found")
ap.add_argument("--walls", default="A-Wall,A-WALL*,S-Wall,S-Cot*,A-Column", help="layers that split a line (R4.3)")
ap.add_argument("--small-column", type=float, default=1200.0, help="column outlines up to this size may be crossed (counted)")
ap.add_argument("--vps", default="", help="viewports 'Layout|pcx,pcy,vcx,vcy,scale,paperW,paperH;...' (dims go to the layout showing them)")
ap.add_argument("--vp", default="", help="(old) one viewport 'pcx,pcy,vcx,vcy,scale'")
ap.add_argument("--layout-dxf", default="", help="paper space of the layouts 'Layout=path;...' (tags etc. = obstacles)")
ap.add_argument("--existing", default="", help="layout dims dump (DIM|...|layout|handle) for skip/compare/fill")
ap.add_argument("--ignore-existing", action="store_true", help="dimension every zone even if already dimensioned")
ap.add_argument("--area", default="", help="optional model window x0,y0,x1,y1")
ap.add_argument("--merge", type=float, default=100.0, help="R3: fixtures closer than this are one point (midpoint)")
ap.add_argument("--error-min", type=float, default=5.0, help="R3: a merged spread above this is a drawing error (circled)")
ap.add_argument("--point", choices=["insert", "centre"], default="insert")
ap.add_argument("--single-row-off", type=float, default=600.0)
ap.add_argument("--ray", type=float, default=6000.0)
ap.add_argument("--text-height", type=float, default=1.0, help="printed dimension text height in mm (user default 1.0)")
ap.add_argument("--scale", type=float, default=0, help="drawing scale when there is no viewport (default 100)")
ap.add_argument("--linework-skip", default="*truc*,*axis*,defpoints,*hatch*,a-dim*,*dimension*",
                help="R4d: layers texts may sit on (grid axes, non-plotting, hatch, dims)")
ap.add_argument("--no-fill", action="store_true", help="R8 off")
ap.add_argument("--allow-no-walls", action="store_true",
                help="go on when no wall face is found at all (default: stop, the plan xref is probably not loaded)")
ap.add_argument("--snap", type=float, default=5.0,
                help="R9: move fixtures (max half a step) so fixture-to-fixture dims are multiples of this (mm); 0 = off")
ap.add_argument("--debug-zone", default="", help="print the line candidates of these zones (comma list)")
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
pats = lambda s: [p.strip().lower() for p in s.split(",") if p.strip()]
FIXB = pats(a.fixture_blocks)
FIX, ROOMS, EDGES, WALLS, COLS, FINISH = pats(a.fixtures), pats(a.rooms), pats(a.edges), pats(a.walls), pats(a.columns), pats(a.finish)
FACADE = pats(a.facade); LWSKIP = pats(a.linework_skip)
def short(layer): return layer.split("$0$")[-1].split("|")[-1]
def match(layer, pl): l = short(layer).lower(); return any(fnmatch.fnmatchcase(l, p) for p in pl)
def lmatch(name, pl): return any(fnmatch.fnmatchcase(name.lower(), p) for p in pl)
AREA = list(map(float, a.area.split(","))) if a.area else None
def in_area(x, y): return AREA is None or (AREA[0] <= x <= AREA[2] and AREA[1] <= y <= AREA[3])

# ---------- viewports: which layout shows which part of the model ----------
VPS = []
for part in [p for p in a.vps.split(";") if p.strip()]:
    name, nums = part.rsplit("|", 1)
    pcx, pcy, vcx, vcy, S, pw, ph = map(float, nums.split(","))
    VPS.append(dict(name=name, pcx=pcx, pcy=pcy, vcx=vcx, vcy=vcy, S=S,
                    win=(vcx - pw * S / 2, vcy - ph * S / 2, vcx + pw * S / 2, vcy + ph * S / 2)))
if not VPS and a.vp:
    pcx, pcy, vcx, vcy, S = map(float, a.vp.split(","))
    VPS.append(dict(name="", pcx=pcx, pcy=pcy, vcx=vcx, vcy=vcy, S=S, win=(-1e12, -1e12, 1e12, 1e12)))
def vp_of(x, y):
    for i, v in enumerate(VPS):
        w = v["win"]
        if w[0] <= x <= w[2] and w[1] <= y <= w[3]: return i
    return None
def to_paper(i, x, y):
    if i is None: return x, y
    v = VPS[i]; return (x - v["vcx"]) / v["S"] + v["pcx"], (y - v["vcy"]) / v["S"] + v["pcy"]
def to_model(i, x, y):
    v = VPS[i]; return v["vcx"] + (x - v["pcx"]) * v["S"], v["vcy"] + (y - v["pcy"]) * v["S"]
def sc_of(i): return VPS[i]["S"] if i is not None else (a.scale or 100.0)

doc = ezdxf.readfile(a.dxf); msp = doc.modelspace()

# ---------- R1 fixtures ----------
def visible_parts(e):
    """block content without the parts switched off (dynamic blocks keep every variant, e.g. the 7 sizes of a
    fan coil, but only one is visible)"""
    return [k for k in e.virtual_entities() if not k.dxf.get("invisible", 0)]
fixtures = []
CONTAINER = 4000.0   # a block on a fixture layer bigger than 4 m a side holds fixtures, it isn't one
                     # (CT5 tầng 2: the whole lighting layout, 105 x 53 m, is one block on the light layer)
REFS = collections.Counter(e.dxf.name for blk in doc.blocks for e in blk if e.dxftype() == "INSERT")   # all spaces + blocks
def src_of(e, parent):
    """R9: where AutoCAD finds this fixture to move it. Handles do not survive Export to AutoCAD + DXFOUT, so
    fixtures are found by insertion point: in model space ('top'), or inside the definition of a container
    block inserted in model space ('nested', one level only). Deeper nesting: None = not movable."""
    if parent is None:
        return dict(kind="top", px=e.dxf.insert.x, py=e.dxf.insert.y)
    s = getattr(e, "source_of_copy", None)
    if parent != "deep" and s is not None and s.dxftype() == "INSERT" and REFS[parent.dxf.name] == 1:   # a shared block: no
        return dict(kind="nested", cx=parent.dxf.insert.x, cy=parent.dxf.insert.y, bx=s.dxf.insert.x, by=s.dxf.insert.y,
                    rot=parent.dxf.get("rotation", 0.0), xs=parent.dxf.get("xscale", 1.0), ys=parent.dxf.get("yscale", 1.0))
    return None
def fixture_from(e, parent=None):
    """fixture dict for a block on a fixture layer; None if empty / outside the area; 'container' if too big"""
    try: b = bbox.extents(visible_parts(e))
    except Exception: return None
    if not b.has_data: return None
    if b.size.x > CONTAINER or b.size.y > CONTAINER: return "container"
    if not in_area(b.center.x, b.center.y): return None
    px, py = (e.dxf.insert.x, e.dxf.insert.y) if a.point == "insert" else (b.center.x, b.center.y)
    return dict(x=px, y=py, layer=short(e.dxf.layer), ext=(b.extmin.x, b.extmin.y, b.extmax.x, b.extmax.y), src=src_of(e, parent))
CONTAINERS = set()   # handles of container blocks: walk() looks inside them instead
for e in msp.query("INSERT"):
    if not match(e.dxf.layer, FIX): continue
    f = fixture_from(e)
    if f == "container": CONTAINERS.add(e.dxf.handle)
    elif f: fixtures.append(f)
if CONTAINERS: print("ANALYSE: %d block(s) on fixture layers bigger than 4 m treated as containers (fixtures inside counted)" % len(CONTAINERS))

def eff_name(ins):
    """Block name as the user sees it (dynamic blocks are stored as anonymous *U.. copies)."""
    try:
        for code, val in doc.blocks.get(ins.dxf.name).block_record.get_xdata("AcDbBlockRepBTag"):
            if code == 1005:
                rec = doc.entitydb.get(val)
                if rec: return rec.dxf.name
    except Exception:
        pass
    return ins.dxf.name
def fixture_block(ins):
    n = eff_name(ins).split("$0$")[-1].lower()
    return bool(FIXB) and any(fnmatch.fnmatchcase(n, p) for p in FIXB)

# ---------- geometry: faces, printed lines, column outlines, stair candidates ----------
COLBOX = []
VS, HS = [], []   # (u, lo, hi, layer)   VS: x = u, spans y lo..hi ; HS: y = u, spans x lo..hi
LW = []; LWG = collections.defaultdict(list); CELL = 1000.0
STAIRC = []       # axis-parallel printed lines 500..3000 long: (orient, u, lo, hi) -> treads
def lw_add(x0, y0, x1, y1):
    if abs(x1 - x0) + abs(y1 - y0) < 5: return
    i = len(LW); LW.append((x0, y0, x1, y1))
    for gx in range(int(min(x0, x1) // CELL), int(max(x0, x1) // CELL) + 1):
        for gy in range(int(min(y0, y1) // CELL), int(max(y0, y1) // CELL) + 1):
            LWG[(gx, gy)].append(i)
def lw_local(horiz, u0, u1, w0, w1):
    x0, x1, y0, y1 = (u0, u1, w0, w1) if horiz else (w0, w1, u0, u1)
    ids = set()
    for gx in range(int(x0 // CELL), int(x1 // CELL) + 1):
        for gy in range(int(y0 // CELL), int(y1 // CELL) + 1):
            ids.update(LWG.get((gx, gy), ()))
    if not ids: return np.zeros((0, 4))
    arr = np.array([LW[i] for i in ids], dtype=float)
    return arr if horiz else arr[:, [1, 0, 3, 2]]
def seg_hit(arr, r):
    """does any segment (u0, w0, u1, w1) cross the rectangle r = (u0, w0, u1, w1)?"""
    if len(arr) == 0: return False
    a0, b0, a1, b1 = arr[:, 0], arr[:, 1], arr[:, 2], arr[:, 3]
    m = (np.maximum(a0, a1) >= r[0]) & (np.minimum(a0, a1) <= r[2]) & (np.maximum(b0, b1) >= r[1]) & (np.minimum(b0, b1) <= r[3])
    if not m.any(): return False
    a0, b0, a1, b1 = a0[m], b0[m], a1[m], b1[m]
    da, db = a1 - a0, b1 - b0
    sd = np.stack([da * (cw - b0) - db * (cu - a0) for cu, cw in ((r[0], r[1]), (r[0], r[3]), (r[2], r[1]), (r[2], r[3]))])
    return bool(((sd.min(0) <= 0) & (sd.max(0) >= 0)).any())
def rect_hit(arr, r):
    if len(arr) == 0: return False
    return bool(((arr[:, 2] >= r[0]) & (arr[:, 0] <= r[2]) & (arr[:, 3] >= r[1]) & (arr[:, 1] <= r[3])).any())

def add_seg(x0, y0, x1, y1, layer):
    printed = not match(layer, LWSKIP)
    if printed: lw_add(x0, y0, x1, y1)
    dx, dy = abs(x1 - x0), abs(y1 - y0)
    if printed:
        if dy >= 500 and dy <= 3000 and dx <= 1: STAIRC.append(("V", (x0 + x1) / 2, min(y0, y1), max(y0, y1)))
        elif dx >= 500 and dx <= 3000 and dy <= 1: STAIRC.append(("H", (y0 + y1) / 2, min(x0, x1), max(x0, x1)))
    if not (match(layer, EDGES) or match(layer, WALLS) or match(layer, FACADE)): return
    if dy > 20 and dx <= max(0.5, dy * 0.0087): VS.append(((x0 + x1) / 2, min(y0, y1), max(y0, y1), short(layer)))   # 0.5 deg
    elif dx > 20 and dy <= max(0.5, dx * 0.0087): HS.append(((y0 + y1) / 2, min(x0, x1), max(x0, x1), short(layer)))
def walk(ents, depth, inside=False, parent=None):
    """inside = within a container block on a fixture layer: blocks on fixture layers in there are fixtures too.
    parent = the model-space block these entities come from (depth 1), "deep" below that (R9 can't move those)"""
    sub = lambda e: e if depth == 0 else "deep"   # parent for the next level down
    for e in ents:
        t = e.dxftype()
        try:
            if t == "INSERT":
                if fixture_block(e):                      # R1: detectors / sprinklers / nested downlights
                    if in_area(e.dxf.insert.x, e.dxf.insert.y):
                        try:
                            bb = bbox.extents(visible_parts(e)); ext = (bb.extmin.x, bb.extmin.y, bb.extmax.x, bb.extmax.y)
                        except Exception:
                            ext = None
                        fixtures.append(dict(x=e.dxf.insert.x, y=e.dxf.insert.y, layer=eff_name(e).split("$0$")[-1], named=True, ext=ext,
                                             src=src_of(e, parent)))
                elif match(e.dxf.layer, FIX):
                    if depth == 0 and e.dxf.handle in CONTAINERS: walk(e.virtual_entities(), depth + 1, True, sub(e))
                    elif inside and depth < 8:
                        f = fixture_from(e, parent)
                        if f == "container": walk(e.virtual_entities(), depth + 1, True, sub(e))
                        elif f: fixtures.append(f)
                elif depth < 8: walk(e.virtual_entities(), depth + 1, inside, sub(e))
            elif t == "LINE": add_seg(e.dxf.start.x, e.dxf.start.y, e.dxf.end.x, e.dxf.end.y, e.dxf.layer)
            elif t in ("LWPOLYLINE", "POLYLINE"):
                if e.is_closed and match(e.dxf.layer, COLS):
                    q = list(e.vertices_in_wcs()) if t == "LWPOLYLINE" else [v.dxf.location for v in e.vertices]
                    xs = [v[0] for v in q]; ys = [v[1] for v in q]
                    if max(xs) - min(xs) > 50 and max(ys) - min(ys) > 50: COLBOX.append((min(xs), min(ys), max(xs), max(ys)))
                for s in e.virtual_entities():
                    if s.dxftype() == "LINE": add_seg(s.dxf.start.x, s.dxf.start.y, s.dxf.end.x, s.dxf.end.y, e.dxf.layer)
        except Exception:
            pass
walk(msp, 0)
VS.sort(); HS.sort(); VK = [s[0] for s in VS]; HK = [s[0] for s in HS]
_seen = set(); _fx = []
for f in fixtures:
    k = (round(f["x"]), round(f["y"]))
    if k not in _seen: _seen.add(k); _fx.append(f)
fixtures = _fx
print("ANALYSE: fixtures %d (%s)" % (len(fixtures), ", ".join("%s %d" % kv for kv in collections.Counter(f["layer"] for f in fixtures).items())))
# a closed outline on a column layer bigger than 4 m a side is not a column (CT5: a 122 x 69 m outline on a
# column layer covered the whole plan and blocked every text)
_big = [b for b in COLBOX if b[2] - b[0] > 4000 or b[3] - b[1] > 4000]
COLBOX = sorted(set(tuple(round(v, 1) for v in b) for b in COLBOX if b not in _big))
if _big: print("ANALYSE: %d outlines on column layers ignored (larger than 4 m - not columns)" % len(_big))
SMALLCOL = [b for b in COLBOX if b[2] - b[0] <= a.small_column and b[3] - b[1] <= a.small_column]
print("ANALYSE: edge faces %d vertical, %d horizontal; column outlines %d (small %d)" % (len(VS), len(HS), len(COLBOX), len(SMALLCOL)))
# no wall at all = the plan background is missing (CT3: both floor-plan xrefs pointed at drive A:\ and did not load).
# Chains would run fixture to fixture with open ends, so stop before anything is written.
_unloaded = [(b.name, b.block.dxf.get("xref_path", "")) for b in doc.blocks
             if b.block.dxf.flags & 4 and not len(b)]
for _n, _p in _unloaded: print("ANALYSE: WARNING xref not loaded: %s  (saved path: %s)" % (_n, _p))
if not VS and not HS and not a.allow_no_walls:
    print("ANALYSE: STOP - no wall / column / glass faces found on the edge layers, so no chain could end on a wall.")
    if _unloaded:
        print("ANALYSE: STOP - the walls are probably in the xref(s) above. Bind them into a copy of the drawing "
              "(XREF > Bind > Insert) or put the xref files next to the drawing, then run again.")
    print("ANALYSE: STOP - use --allow-no-walls to dimension fixture to fixture anyway.")
    sys.exit(2)

# ---------- obstacles for the dimension line: stairs (treads) + things drawn on the layouts ----------
OBOX = []         # (x0, y0, x1, y1, kind)
def detect_stairs():
    out = []
    for orient in ("V", "H"):
        groups = collections.defaultdict(list)
        for o, u, lo, hi in STAIRC:
            if o == orient: groups[(round(lo / 50), round(hi / 50))].append((u, lo, hi))
        for key, L in groups.items():
            us = sorted(set(round(x[0]) for x in L))
            if len(us) < 6: continue
            lo = min(x[1] for x in L); hi = max(x[2] for x in L)
            run = [us[0]]
            def flush(run):
                if len(run) < 6: return
                gaps = [b - a_ for a_, b in zip(run, run[1:])]
                med = sorted(gaps)[len(gaps) // 2]
                if 180 <= med <= 400 and all(abs(g - med) <= 40 for g in gaps):
                    out.append((run[0], lo, run[-1], hi) if orient == "V" else (lo, run[0], hi, run[-1]))
            for u in us[1:]:
                d = u - run[-1]
                if d < 5: continue
                if 150 <= d <= 420: run.append(u)
                else: flush(run); run = [u]
            flush(run)
    merged = []
    for b in sorted(out):
        for i, m in enumerate(merged):
            if b[0] <= m[2] + 50 and b[2] >= m[0] - 50 and b[1] <= m[3] + 50 and b[3] >= m[1] - 50:
                merged[i] = (min(m[0], b[0]), min(m[1], b[1]), max(m[2], b[2]), max(m[3], b[3])); break
        else: merged.append(b)
    return merged
for b in detect_stairs(): OBOX.append(b + ("stair",))
n_stair = len(OBOX)
# layouts: tags (small blocks / texts) become boxes, other printed lines join the line-work
LDXF = dict(p.split("=", 1) for p in a.layout_dxf.split(";") if "=" in p)
n_tag = 0
for i, v in enumerate(VPS):
    path = LDXF.get(v["name"])
    if not path or not os.path.exists(path): continue
    try: pdoc = ezdxf.readfile(path)
    except Exception as ex:
        print("ANALYSE: layout %s not read: %s" % (v["name"], ex)); continue
    pw = ((v["win"][0] - v["vcx"]) / v["S"] + v["pcx"], (v["win"][1] - v["vcy"]) / v["S"] + v["pcy"],
          (v["win"][2] - v["vcx"]) / v["S"] + v["pcx"], (v["win"][3] - v["vcy"]) / v["S"] + v["pcy"])
    def inside(b): return b.extmax.x >= pw[0] and b.extmin.x <= pw[2] and b.extmax.y >= pw[1] and b.extmin.y <= pw[3]
    def segs_of(ents, depth=0):
        for e in ents:
            try:
                t = e.dxftype()
                if t == "INSERT" and depth < 6: segs_of(e.virtual_entities(), depth + 1)
                elif t == "LINE" and not match(e.dxf.layer, LWSKIP):
                    p0 = to_model(i, e.dxf.start.x, e.dxf.start.y); p1 = to_model(i, e.dxf.end.x, e.dxf.end.y); lw_add(*p0, *p1)
                elif t in ("LWPOLYLINE", "POLYLINE") and not match(e.dxf.layer, LWSKIP):
                    for s in e.virtual_entities():
                        if s.dxftype() == "LINE":
                            p0 = to_model(i, s.dxf.start.x, s.dxf.start.y); p1 = to_model(i, s.dxf.end.x, s.dxf.end.y); lw_add(*p0, *p1)
            except Exception:
                pass
    for e in pdoc.paperspace():
        t = e.dxftype()
        if t == "VIEWPORT": continue
        try: b = bbox.extents([e])
        except Exception: continue
        if not b.has_data or not inside(b): continue
        if t in ("INSERT", "TEXT", "MTEXT") and b.size.x <= 25 and b.size.y <= 25:      # a tag / label (<= 25 mm on paper)
            boxes = [b]
            if t == "INSERT":
                for at in e.attribs:
                    try: boxes.append(bbox.extents([at]))
                    except Exception: pass
            x0 = min(q.extmin.x for q in boxes if q.has_data); y0 = min(q.extmin.y for q in boxes if q.has_data)
            x1 = max(q.extmax.x for q in boxes if q.has_data); y1 = max(q.extmax.y for q in boxes if q.has_data)
            m0 = to_model(i, x0, y0); m1 = to_model(i, x1, y1)
            OBOX.append((m0[0], m0[1], m1[0], m1[1], "tag")); n_tag += 1
        else:
            segs_of([e])
print("ANALYSE: obstacles for the dim line: %d stairs (by treads), %d tags / labels from the layouts" % (n_stair, n_tag))

# ---------- R2 zones ----------
def pip(pt, poly):
    x, y = pt; inside = False; j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]; xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi: inside = not inside
        j = i
    return inside
def parea(poly): return abs(sum(poly[i][0] * poly[i - 1][1] - poly[i - 1][0] * poly[i][1] for i in range(len(poly)))) / 2
rooms = []
for p in msp.query("LWPOLYLINE"):
    if not match(p.dxf.layer, ROOMS): continue
    pts = [(v[0], v[1]) for v in p.vertices_in_wcs()]
    if len(pts) < 3: continue
    ar = parea(pts) / 1e6
    if 1.0 <= ar <= 2000.0: rooms.append(dict(poly=pts, area=ar))
rooms.sort(key=lambda r: r["area"])
zones = collections.defaultdict(list); loose = []
for f in fixtures:
    for i, r in enumerate(rooms):
        if pip((f["x"], f["y"]), r["poly"]): zones[("R", i)].append(f); break
    else: loose.append(f)
grp = list(range(len(loose)))
def find(i):
    while grp[i] != i: grp[i] = grp[grp[i]]; i = grp[i]
    return i
def wall_between(p, q):
    """True when a wall face (--walls layers) crosses the straight line p-q (R2b)."""
    for arr, keys, a_, b_ in ((VS, VK, 0, 1), (HS, HK, 1, 0)):
        lo, hi = sorted((p[a_], q[a_]))
        i = bisect.bisect_left(keys, lo + 1)
        while i < len(arr) and arr[i][0] < hi - 1:
            s_ = arr[i]; i += 1
            if not lmatch(s_[3], WALLS): continue
            t = (s_[0] - p[a_]) / (q[a_] - p[a_])
            c = p[b_] + t * (q[b_] - p[b_])
            if s_[1] - 1 <= c <= s_[2] + 1: return True
    return False
order = sorted(range(len(loose)), key=lambda i: loose[i]["x"])
for ii, i in enumerate(order):
    for j in order[ii + 1:]:
        if loose[j]["x"] - loose[i]["x"] > 2500: break
        P, Q = (loose[i]["x"], loose[i]["y"]), (loose[j]["x"], loose[j]["y"])
        if math.hypot(P[0] - Q[0], P[1] - Q[1]) <= 2500 and find(i) != find(j) and not wall_between(P, Q):
            grp[find(i)] = find(j)
for i, f in enumerate(loose): zones[("L", find(i))].append(f)
print("ANALYSE: zones %d (rooms with fixtures %d, loose groups %d)" % (len(zones), sum(1 for k in zones if k[0] == "R"), sum(1 for k in zones if k[0] == "L")))

# ---------- R3 rows: merge near-aligned fixtures at their midpoint, report the drawing errors ----------
ERRORS = {}       # (round x, round y) -> dict
def rows_of(fl, horiz):
    """[(u, [fixtures])] with u = midpoint of fixtures closer than --merge along the measured axis"""
    key = (lambda f: f["x"]) if horiz else (lambda f: f["y"])
    srt = sorted(fl, key=key); groups = []
    for f in srt:
        if groups and key(f) - key(groups[-1][-1]) <= a.merge: groups[-1].append(f)
        else: groups.append([f])
    out = []
    for g in groups:
        vals = [key(f) for f in g]; lo, hi = min(vals), max(vals); mid = (lo + hi) / 2
        if hi - lo > a.error_min:
            med = sorted(vals)[len(vals) // 2]
            odd = [f for f in g if abs(key(f) - med) > a.error_min / 2] or g
            if len(set(round(v) for v in vals)) == 2 and len(g) == 2: odd = g
            for f in odd:
                ERRORS.setdefault((round(f["x"]), round(f["y"])), dict(x=f["x"], y=f["y"], name=f["layer"],
                                  dir="H" if horiz else "V", spread=round(hi - lo, 1), n=len(g)))
        out.append((mid, g))
    return out
def cluster(vals, tol):
    out = []
    for v in sorted(vals):
        if out and v - out[-1][-1] <= tol: out[-1].append(v)
        else: out.append([v])
    return [(min(c) + max(c)) / 2 for c in out]

# ---------- faces along a line ----------
def faces_on_line(horiz, w, lo, hi, pl=None):
    arr, keys = (VS, VK) if horiz else (HS, HK)
    i = bisect.bisect_left(keys, lo); out = []
    while i < len(arr) and arr[i][0] <= hi:
        s = arr[i]
        if s[1] - 1 <= w <= s[2] + 1 and (pl is None or lmatch(s[3], pl)): out.append(s)
        i += 1
    return out
def ray(horiz, w, u, direction, limit=None):
    lo, hi = (u - a.ray, u - 1) if direction < 0 else (u + 1, u + a.ray)
    if limit is not None:
        lo, hi = (max(lo, limit - 1), hi) if direction < 0 else (lo, min(hi, limit + 1))
    allc = faces_on_line(horiz, w, lo, hi)
    c = [s_ for s_ in allc if lmatch(s_[3], EDGES) or lmatch(s_[3], WALLS)]
    kind = "wall"
    if not c: c = [s_ for s_ in allc if lmatch(s_[3], FACADE)]; kind = "facade"          # R5d
    if not c: return None
    s = max(c, key=lambda s: s[0]) if direction < 0 else min(c, key=lambda s: s[0])
    return s[0], s[3], kind
def in_small_col(x, y):
    return any(b[0] - 5 <= x <= b[2] + 5 and b[1] - 5 <= y <= b[3] + 5 for b in SMALLCOL)
def splits_on_line(horiz, w, lo, hi):
    """wall faces (not small columns) along the line: they split it into parts (R4.3)"""
    out = []
    for s_ in faces_on_line(horiz, w, lo, hi, WALLS):
        x, y = (s_[0], w) if horiz else (w, s_[0])
        if not in_small_col(x, y): out.append(s_[0])
    return sorted(out)

# R5c: a column attached to the end wall and sticking out into the room -> end on its (plaster) face
def column_end(horiz, side, u_face, u_fix, wl, wrange):
    best = None
    for x0, y0, x1, y1 in COLBOX:
        u0, u1, w0, w1 = (x0, x1, y0, y1) if horiz else (y0, y1, x0, x1)
        if w1 < wrange[0] or w0 > wrange[1]: continue
        if side < 0: ok = u0 <= u_face + 5 and u1 > u_face + 5 and u1 < u_fix - 50; face = u1
        else: ok = u1 >= u_face - 5 and u0 < u_face - 5 and u0 > u_fix + 50; face = u0
        if not ok: continue
        dist = 0 if w0 <= wl <= w1 else min(abs(wl - w0), abs(wl - w1))
        if dist > a.column_near: continue
        if best is None or dist < best[0]: best = (dist, face, (w0, w1))
    if best:
        arr = VS if horiz else HS
        lo, hi = (best[1], best[1] + 30) if side < 0 else (best[1] - 30, best[1])
        fin = [s_[0] for s_ in arr if lo + 1 <= s_[0] <= hi and s_[1] <= best[2][1] and s_[2] >= best[2][0] and lmatch(s_[3], FINISH)]
        if fin: best = (best[0], max(fin) if side < 0 else min(fin), best[2])
    return best

# ---------- scoring helpers ----------
MARGIN = 30.0
FOOT = [f["ext"] if f.get("ext") else (f["x"] - 80, f["y"] - 80, f["x"] + 80, f["y"] + 80) for f in fixtures]
PLACED = []       # dimension lines already chosen: (horiz, w, u0, u1)
def uw(box, horiz):
    x0, y0, x1, y1 = box[:4]
    return (x0, x1, y0, y1) if horiz else (y0, y1, x0, x1)
def line_cost(horiz, w, u0, u1, band):
    """(crossings, fixture/along-wall overlaps) for a dimension line at w from u0 to u1"""
    cross = 0
    for b in OBOX:
        bu0, bu1, bw0, bw1 = uw(b, horiz)
        if bu1 >= u0 and bu0 <= u1 and bw1 + MARGIN > w - band and bw0 - MARGIN < w + band: cross += 1
    for b in SMALLCOL:
        bu0, bu1, bw0, bw1 = uw(b, horiz)
        if bu1 >= u0 and bu0 <= u1 and bw1 > w - band and bw0 < w + band: cross += 1
    for h2, w2, a0, a1 in PLACED:
        if h2 == horiz and abs(w2 - w) < 4 * band and min(a1, u1) - max(a0, u0) > 300: cross += 1
    over_fx = 0
    for b in FOOT:
        bu0, bu1, bw0, bw1 = uw(b, horiz)
        if bu1 >= u0 and bu0 <= u1 and bw1 + MARGIN > w - band and bw0 - MARGIN < w + band:
            # a large ceiling unit (AC / fan coil >= 500 x 500) is an obstacle like a stair; small symbols only a touch
            if b[2] - b[0] >= 500 and b[3] - b[1] >= 500: cross += 1
            else: over_fx += 1
    over_wall = 0
    arr, keys = (HS, HK) if horiz else (VS, VK)
    i = bisect.bisect_left(keys, w - band)
    while i < len(arr) and arr[i][0] <= w + band:
        f = arr[i]; i += 1
        if min(f[2], u1) - max(f[1], u0) > 300: over_wall += 1
    return cross, over_fx, over_wall

def candidates(ws, cw):
    c = set()
    if len(ws) >= 2:
        for w0, w1 in zip(ws, ws[1:]):
            for q in (0.5, 0.25, 0.75): c.add(round(w0 + (w1 - w0) * q, 1))
    c.add(round(ws[0] - a.single_row_off, 1)); c.add(round(ws[-1] + a.single_row_off, 1))
    return sorted(c, key=lambda w: abs(w - cw))

def place_chain(horiz, rows, fl_w, cw, room, zone_rows_all, anchor_side=0):
    """Choose a line for 'rows' (list of u). anchor_side 0 = main chain (faces at both ends),
    -1/+1 = secondary chain anchored on that side, ending at the last fixture on the other side.
    Returns dict(line, pts, covered, note, kind, cost) or None."""
    ws = cluster(fl_w, a.merge)
    u_lo, u_hi = rows[0], rows[-1]
    best = None
    for w in candidates(ws, cw):
        # stay inside the room / bay
        mid_u = (u_lo + u_hi) / 2
        if room and not pip(((mid_u, w) if horiz else (w, mid_u)), room): continue
        if not room and not (ws[0] <= w <= ws[-1]):
            row = min(ws, key=lambda r: abs(r - w))
            if any(wall_between(((uu, w) if horiz else (w, uu)), ((uu, row) if horiz else (row, uu))) for uu in (u_lo, mid_u, u_hi)):
                continue
        # walls on this line split it: keep the part reaching the most rows
        cuts = splits_on_line(horiz, w, u_lo - a.ray, u_hi + a.ray)
        parts = collections.defaultdict(list)
        for u in rows: parts[bisect.bisect_left(cuts, u)].append(u)
        k = max(parts, key=lambda k_: (len(parts[k_]), -abs(sum(parts[k_]) / len(parts[k_]) - mid_u)))
        cov = parts[k]
        lim_lo = cuts[k - 1] if k > 0 else None
        lim_hi = cuts[k] if k < len(cuts) else None
        missing = 0; note = []
        if anchor_side == 0:
            r0 = ray(horiz, w, cov[0], -1, lim_lo); r1 = ray(horiz, w, cov[-1], 1, lim_hi)
            missing = (r0 is None) + (r1 is None)
            e0 = r0[0] if r0 else None; e1 = r1[0] if r1 else None
        else:
            r_out = ray(horiz, w, cov[0] if anchor_side < 0 else cov[-1], anchor_side, lim_lo if anchor_side < 0 else lim_hi)
            r_in = None
            if r_out is None:
                r_in = ray(horiz, w, cov[-1] if anchor_side < 0 else cov[0], -anchor_side, lim_hi if anchor_side < 0 else lim_lo)
            missing = 1 if (r_out is None and r_in is None) else 0
            e0 = e1 = None
            if anchor_side < 0: e0 = r_out[0] if r_out else None; e1 = r_in[0] if r_in else None
            else: e1 = r_out[0] if r_out else None; e0 = r_in[0] if r_in else None
        # an end on a stair's own enclosure is not a room wall (user, CT2 point 3): counts as a bad end
        for e_ in (e0, e1):
            if e_ is not None:
                ex, ey = (e_, w) if horiz else (w, e_)
                if any(b[4] == "stair" and b[0] - 50 <= ex <= b[2] + 50 and b[1] - 50 <= ey <= b[3] + 50 for b in OBOX):
                    missing += 1
        span0 = e0 if e0 is not None else cov[0]; span1 = e1 if e1 is not None else cov[-1]
        sc = SCZ
        cross, over_fx, over_wall = line_cost(horiz, w, span0, span1, 0.8 * sc)
        # user order: ends on walls -> crosses nothing -> most rows -> reaches the room's main walls (longest span)
        #             -> clear of fixtures -> nearest the centre -> not along a wall line
        key = (missing, cross, -len(cov), -round((span1 - span0) / 500), over_wall,
               int(abs(w - cw) // 1500), over_fx, round(abs(w - cw) / 100))
        over = over_fx + over_wall
        if DEBUGZ: print("DEBUG %s %s side%d w=%.0f key=%s span=%.0f..%.0f" % (DEBUGZ, "H" if horiz else "V", anchor_side, w, key, span0, span1))
        if best is None or key < best[0]:
            best = (key, dict(line=w, e0=e0, e1=e1, covered=cov, cost=(missing, cross, over)))
    if best is None: return None
    return best[1]

# ---------- text layout (R4d) ----------
def text_layout(horiz, w, pts, fx, walls, lw, dyn, sc):
    sgn = 1 if horiz else -1                     # vertical dims: "above" = left (-x)
    gap, tup = 0.6 * sc, (a.text_height + 0.6 + 0.3) * sc
    band = {sd: sorted((w + sd * sgn * gap, w + sd * sgn * tup)) for sd in (1, -1)}
    out = []; last = {1: -1e18, -1: -1e18}
    for ua, ub in zip(pts, pts[1:]):
        half = (len("%d" % round(abs(ub - ua))) * 0.675 * a.text_height + 0.6) / 2 * sc
        mid = (ua + ub) / 2
        def hit(sd, t0, t1):
            b0, b1 = band[sd]
            if any(w1_ + MARGIN > b0 and w0_ - MARGIN < b1 and u1_ + MARGIN > t0 and u0_ - MARGIN < t1
                   for u0_, u1_, w0_, w1_ in fx + walls): return True
            r = (t0, b0, t1, b1)
            return seg_hit(lw, r) or rect_hit(dyn, r)
        pick = None
        for sh in [0] + [d * k for k in range(1, 7) for d in (100, -100)]:
            t0, t1 = mid + sh - half, mid + sh + half
            for sd in (1, -1):
                if t0 >= last[sd] and not hit(sd, t0, t1): pick = (t0, t1, sd, 0, sh) + tuple(band[sd]); break
            if pick: break
        if not pick:
            t0, t1 = mid - half, mid + half
            sd = 1 if t0 >= last[1] else (-1 if t0 >= last[-1] else 1)
            pick = (t0, t1, sd, 1, 0) + tuple(band[sd])
        last[pick[2]] = pick[1] + 0.3 * sc
        out.append(pick)
    return out
def near_boxes(horiz, lo_u, hi_u, wmin, wmax):
    fx, wl_ = [], []
    for boxes, out in ((FOOT, fx), ([b[:4] for b in OBOX] + COLBOX, wl_)):
        for b in boxes:
            u0, u1, w0, w1 = uw(b, horiz)
            if u1 >= lo_u - 700 and u0 <= hi_u + 700 and w1 >= wmin - 1000 and w0 <= wmax + 1000: out.append((u0, u1, w0, w1))
    return fx, wl_
DYN = []
def dyn_local(horiz, u0, u1, w0, w1):
    out = []
    for x0, y0, x1, y1 in DYN:
        r = (x0, y0, x1, y1) if horiz else (y0, x0, y1, x1)
        if r[2] >= u0 and r[0] <= u1 and r[3] >= w0 and r[1] <= w1: out.append(r)
    return np.array(out, dtype=float) if out else np.zeros((0, 4))

# ---------- R9 snap: fixture spacings to whole multiples of --snap (user 2026-11-23: 899 | 901 -> 900 | 900) ----------
def snap_rows(cov, umap, ends=()):
    """offsets for the rows of one chain so that every dim is a multiple of a.snap, with the smallest moves.
    The grid phase comes from the chain's wall / column faces ('ends', user 2026-11-23: wall-to-fixture dims round
    too). When the faces are not a whole number of steps apart (bay 5,058 mm) only one end can be round: the one
    needing the smaller moves. Without faces: each row's own phase is tried. A row holding a fixture AutoCAD can't
    move (nested too deep / shared block) keeps its place and fixes the grid. Rows move as a whole: a circled R3
    error keeps its spread."""
    step = a.snap
    movable = [all(f.get("src") for f in umap[u]) for u in cov]
    fixed = [u for u, m in zip(cov, movable) if not m]
    best = None
    for ph in sorted(set(round(u % step, 3) for u in (fixed or list(ends) or cov))):
        d = [(ph + step * round((u - ph) / step) - u) if m else 0.0 for u, m in zip(cov, movable)]
        cost = (round(sum(abs(x) for x in d), 3), max(abs(x) for x in d))
        if best is None or cost < best[0]: best = (cost, d)
    return best[1]

# ---------- chains ----------
chains = []; skipped = []; unplaced = 0
for zk, fl in zones.items():
    zname = "%s%d" % zk
    room = rooms[zk[1]]["poly"] if zk[0] == "R" else None
    cx = sum(f["x"] for f in fl) / len(fl); cy = sum(f["y"] for f in fl) / len(fl)
    vpi = vp_of(cx, cy) if VPS else None
    if VPS and vpi is None:
        skipped.append(dict(zone=zname, why="not shown in any layout viewport")); continue
    SCZ = sc_of(vpi)
    DEBUGZ = zname if zname in a.debug_zone.split(",") else ""
    for horiz in (True, False):
        rws = rows_of(fl, horiz)
        rows = [u for u, _ in rws]
        fl_w = [f["y"] if horiz else f["x"] for f in fl]
        cw = sum(fl_w) / len(fl_w)
        if room:
            wv = [p[1] if horiz else p[0] for p in room]; wrange = (min(wv), max(wv))
        else:
            wrange = (min(fl_w) - 1500, max(fl_w) + 1500)
        main = place_chain(horiz, rows, fl_w, cw, room, rows, 0)
        if not main: skipped.append(dict(zone=zname, dir="H" if horiz else "V", why="no line inside the room")); continue
        todo = [("main", main, 0)]
        left = [u for u in rows if u not in main["covered"]]
        for side, grp_rows in ((-1, [u for u in left if u < main["covered"][0]]), (1, [u for u in left if u > main["covered"][-1]])):
            if not grp_rows: continue
            sub_f = [f for u, g in rws if u in grp_rows for f in g]
            sub_w = [f["y"] if horiz else f["x"] for f in sub_f]
            sec = place_chain(horiz, grp_rows, sub_w, sum(sub_w) / len(sub_w), room, rows, side)
            if sec:
                todo.append(("secondary", sec, side))
                unplaced += len([u for u in grp_rows if u not in sec["covered"]])
            else: unplaced += len(grp_rows)
        for kind, ch, side in todo:
            wl = ch["line"]; cov = ch["covered"]; note = [] if kind == "main" else ["secondary chain (anchored %s)" % ("start" if side < 0 else "end")]
            e0, e1 = ch["e0"], ch["e1"]
            if kind == "main":
                if e0 is None: note.append("no face before first fixture")
                elif not a.no_column_face:
                    c = column_end(horiz, -1, e0, cov[0], wl, wrange)
                    if c is not None: e0 = c[1]; note.append("start on column face")
                if e1 is None: note.append("no face after last fixture")
                elif not a.no_column_face:
                    c = column_end(horiz, 1, e1, cov[-1], wl, wrange)
                    if c is not None: e1 = c[1]; note.append("end on column face")
            if ch["cost"][1]: note.append("line crosses %d stair/tag/column/dim (no clear position)" % ch["cost"][1])
            ends = [e for e in (e0, e1) if e is not None]
            if a.snap > 0 and (len(cov) > 1 or ends):
                umap = dict(rws); mk = "mx" if horiz else "my"
                dl = snap_rows(cov, umap, ends)
                for u, d in zip(cov, dl):
                    if abs(d) > 0.05:
                        for f in umap[u]: f[mk] = f.get(mk, 0.0) + d
                cov = [u + d for u, d in zip(cov, dl)]
            seq = ([e0] if e0 is not None else []) + list(cov) + ([e1] if e1 is not None else [])
            seq = cluster(seq, 1.0) if len(seq) > 1 else seq
            if len(seq) < 2: skipped.append(dict(zone=zname, dir="H" if horiz else "V", why="one point only")); continue
            chains.append(dict(zone=zname, dir="H" if horiz else "V", kind=kind, line=wl, pts=seq, note=note, vp=vpi, sc=SCZ, cost=ch["cost"],
                               nfix=len(cov), named_u=[f["x"] if horiz else f["y"] for f in fl if f.get("named")]))
            PLACED.append((horiz, wl, seq[0], seq[-1]))
            if horiz: lw_add(seq[0], wl, seq[-1], wl)
            else: lw_add(wl, seq[0], wl, seq[-1])

# ---------- texts (R4d), now that every dimension line is known ----------
text_clash = 0
for c in chains:
    horiz, wl, seq, sc = c["dir"] == "H", c["line"], c["pts"], c["sc"]
    fx_, wl_ = near_boxes(horiz, seq[0], seq[-1], wl - 3000, wl + 3000)
    lw_ = lw_local(horiz, seq[0] - 1500, seq[-1] + 1500, wl - 3000, wl + 3000)
    dy_ = dyn_local(horiz, seq[0] - 1500, seq[-1] + 1500, wl - 3000, wl + 3000)
    c["tl"] = text_layout(horiz, wl, seq, fx_, wl_, lw_, dy_, sc)
    text_clash += sum(t[3] for t in c["tl"])
    for t0, t1, sd, cl, sh, b0, b1 in c["tl"]:
        DYN.append((t0, b0, t1, b1) if horiz else (b0, t0, b1, t1))

# ---------- existing dims (R7 skip, compare, R8 fill) ----------
existing = []
vp_by_name = {v["name"]: i for i, v in enumerate(VPS)}
if a.existing and VPS and os.path.exists(a.existing) and os.path.getsize(a.existing) > 0:
    groups = collections.defaultdict(list)
    for l in open(a.existing, encoding="latin-1"):
        if not l.startswith("DIM|"): continue
        q = l.rstrip("\n").split("|")
        lay = q[10] if len(q) > 10 else ""
        vi = vp_by_name.get(lay, 0 if len(VPS) == 1 else None)
        if vi is None: continue
        rA = tuple(map(float, q[1].split(","))); rB = tuple(map(float, q[2].split(","))); rL = tuple(map(float, q[3].split(",")))
        A = to_model(vi, *rA); B = to_model(vi, *rB); L = to_model(vi, *rL)
        h = abs(float(q[6] or 0)) < 0.1
        uA, uB = (A[0], B[0]) if h else (A[1], B[1])
        seg = dict(u0=min(uA, uB), u1=max(uA, uB), uA=uA, uB=uB, rA=rA, rB=rB, rL=rL, style=q[7], layer=q[9],
                   handle=q[11] if len(q) > 11 else "", vp=vi)
        groups[("H" if h else "V", round(L[1] if h else L[0]), vi)].append(seg)
    for (d, w, vi), L in groups.items():
        L.sort(key=lambda g: g["u0"]); cur = [L[0]["u0"], L[0]["u1"]]; segs = [L[0]]
        for g in L[1:]:
            if abs(g["u0"] - cur[-1]) < 2: cur.append(g["u1"]); segs.append(g)
            else: existing.append(dict(dir=d, line=w, pts=cur, segs=segs, vp=vi)); cur = [g["u0"], g["u1"]]; segs = [g]
        existing.append(dict(dir=d, line=w, pts=cur, segs=segs, vp=vi))
    print("ANALYSE: existing chains %d" % len(existing))
def overlap(c, e):
    if c["dir"] != e["dir"]: return 0, 0
    lo, hi = min(c["pts"]) - 50, max(c["pts"]) + 50
    if not (lo <= max(e["pts"]) and min(e["pts"]) <= hi): return 0, 0
    if abs(c["line"] - e["line"]) > 20000: return 0, 0
    hit_c = sum(1 for u in c["pts"] if any(abs(u - v) <= 5 for v in e["pts"]))
    hit_e = sum(1 for v in e["pts"] if any(abs(u - v) <= 5 for u in c["pts"]))
    return hit_c, hit_e
tp = fp = 0
for c in chains:
    best = max(existing, key=lambda e: overlap(c, e)[0], default=None)
    hc, he = overlap(c, best) if best else (0, 0)
    c["match"] = hc / len(c["pts"]); c["hand"] = best["pts"] if best and hc else None; c["_e"] = best if best and hc else None
    c["skip"] = (not a.ignore_existing) and c["match"] >= 0.5
    tp += hc; fp += len(c["pts"]) - hc
if existing:
    hand_pts = sum(len(e["pts"]) for e in existing); hand_hit = 0
    for e in existing:
        best = max(chains, key=lambda c: overlap(c, e)[1], default=None)
        hand_hit += overlap(best, e)[1] if best else 0
    print("COMPARE: tool points matching a hand point %d/%d (%.1f %%); hand points found by the tool %d/%d (%.1f %%)" %
          (tp, tp + fp, 100.0 * tp / max(1, tp + fp), hand_hit, hand_pts, 100.0 * hand_hit / max(1, hand_pts)))

# ---------- dims.csv (paper space of the right layout) ----------
rows_out = []
def lay_name(vi): return VPS[vi]["name"] if vi is not None else "Model"
filled = 0; fill_rooms = set(); fills = {}
for k, c in enumerate(chains):
    if not (c["skip"] and c["_e"] and VPS and not a.no_fill): continue
    e = c["_e"]; H = c["dir"] == "H"
    miss = [u for u in c["pts"][1:-1] if not any(abs(u - v) <= 5 for v in e["pts"]) and min(e["pts"]) + 5 < u < max(e["pts"]) - 5
            and any(abs(u - v) <= a.merge for v in c["named_u"])]
    for g in e["segs"]:
        ms = [u for u in miss if g["u0"] + 5 < u < g["u1"] - 5]
        if not ms or not g["handle"]: continue
        slot = fills.setdefault(g["handle"], dict(g=g, H=H, k=k, zone=c["zone"], dir=c["dir"], pts=[]))
        slot["pts"] += [u for u in ms if not any(abs(u - v) <= a.merge for v in slot["pts"])]
for hd, slot in fills.items():
    g, H, k = slot["g"], slot["H"], slot["k"]; vi = g["vp"]; v = VPS[vi]
    conv = (lambda u: (u - v["vcx"]) / v["S"] + v["pcx"]) if H else (lambda u: (u - v["vcy"]) / v["S"] + v["pcy"])
    ms = sorted(slot["pts"])
    far_is_A = abs(g["uA"] - g["u1"]) < abs(g["uB"] - g["u1"])
    code, raw = (13, g["rA"]) if far_is_A else (14, g["rB"])
    perp = raw[1] if H else raw[0]; lperp = g["rL"][1] if H else g["rL"][0]
    P = (lambda u, pp: (conv(u), pp)) if H else (lambda u, pp: (pp, conv(u)))
    mv = P(ms[0], perp)
    rows_out.append([k, slot["zone"], slot["dir"], round(mv[0], 4), round(mv[1], 4), "", "", "", "", 0 if H else 90,
                     round(ms[0] - g["u0"], 1), "move", hd, code, g["layer"], g["style"], "", "", lay_name(vi)])
    for u0, u1 in zip(ms, ms[1:] + [g["u1"]]):
        p1, p2, pl = P(u0, perp), P(u1, perp), P((u0 + u1) / 2, lperp)
        rows_out.append([k, slot["zone"], slot["dir"], *[round(v_, 4) for v_ in (*p1, *p2, *pl)], 0 if H else 90,
                         round(u1 - u0, 1), "new", "", "", g["layer"], g["style"], "", "", lay_name(vi)])
    filled += len(ms); fill_rooms.add(slot["zone"])
for k, c in enumerate(chains):
    if c["skip"]: continue
    vi, sc = c["vp"], c["sc"]
    tp_ = lambda x, y: to_paper(vi, x, y)
    above, below = (0.6 + a.text_height / 2) * sc, (0.6 + a.text_height / 2 + 0.3) * sc
    for (u0, u1), (_, _, side, _, sh, _, _) in zip(zip(c["pts"], c["pts"][1:]), c["tl"]):
        off = above if side > 0 else -below
        if c["dir"] == "H":
            p1, p2, pl, ang = (u0, c["line"]), (u1, c["line"]), ((u0 + u1) / 2, c["line"]), 0
            tpos = ((u0 + u1) / 2 + sh, c["line"] + off)
        else:
            p1, p2, pl, ang = (c["line"], u0), (c["line"], u1), (c["line"], (u0 + u1) / 2), 90
            tpos = (c["line"] - off, (u0 + u1) / 2 + sh)
        tx = [round(v_, 4) for v_ in tp_(*tpos)] if (side < 0 or sh) else ["", ""]
        rows_out.append([k, c["zone"], c["dir"], *map(lambda v_: round(v_, 4), (*tp_(*p1), *tp_(*p2), *tp_(*pl))), ang,
                         round(abs(u1 - u0), 1), "new", "", "", "", "", *tx, lay_name(vi)])
# R3 drawing errors: one circle per odd fixture, on the layout showing it
err_rows = []
for (rx, ry), e in sorted(ERRORS.items()):
    vi = vp_of(e["x"], e["y"]) if VPS else None
    if VPS and vi is None: continue
    sc = sc_of(vi); px, py = to_paper(vi, e["x"], e["y"])
    rad = 4.0 if VPS else 4.0 * sc
    rows_out.append(["", "", "", round(px, 4), round(py, 4), "", "", round(rad, 4), "", "", e["spread"], "circle", "", "", "", "", "", "", lay_name(vi)])
    err_rows.append([lay_name(vi), round(e["x"]), round(e["y"]), e["name"], e["dir"], e["spread"], e["n"]])
# R9 fixture moves (op "fix", model space, first in the file):
#   top    x1,y1 = insertion point now, x2,y2 = new insertion point
#   nested x1,y1 / x2,y2 = the same inside the container's definition, xl,yl = container insertion point
fix_rows = []; fix_list = []; n_unmovable = 0
for f in fixtures:
    mx, my = f.get("mx", 0.0), f.get("my", 0.0)
    if abs(mx) <= 0.05 and abs(my) <= 0.05: continue
    s = f.get("src")
    if not s: n_unmovable += 1; continue
    if s["kind"] == "top":
        fix_rows.append(["", "", "", round(s["px"], 4), round(s["py"], 4), round(s["px"] + mx, 4), round(s["py"] + my, 4),
                         "", "", "", round(math.hypot(mx, my), 2), "fix", "", "top", "", "", "", "", "Model"])
    else:
        r = math.radians(-s["rot"]); c_, s_ = math.cos(r), math.sin(r)
        bdx, bdy = (mx * c_ - my * s_) / s["xs"], (mx * s_ + my * c_) / s["ys"]
        fix_rows.append(["", "", "", round(s["bx"], 4), round(s["by"], 4), round(s["bx"] + bdx, 4), round(s["by"] + bdy, 4),
                         round(s["cx"], 4), round(s["cy"], 4), "", round(math.hypot(mx, my), 2), "fix", "", "nested", "", "", "", "", "Model"])
    vi = vp_of(f["x"], f["y"]) if VPS else None
    fix_list.append([lay_name(vi), round(f["x"], 1), round(f["y"], 1), f["layer"], round(mx, 2), round(my, 2), s["kind"]])
rows_out = fix_rows + rows_out
with open(os.path.join(a.out, "fixes.csv"), "w", newline="", encoding="utf-8-sig") as fh:
    w = csv.writer(fh); w.writerow(["layout", "x", "y", "fixture", "move_x_mm", "move_y_mm", "where"]); w.writerows(fix_list)
if a.snap > 0:
    mm = max((math.hypot(r_[4], r_[5]) for r_ in fix_list), default=0)
    print("ANALYSE: R9 snap to %g mm: %d fixtures moved (largest move %.1f mm)%s" %
          (a.snap, len(fix_list), mm, (", %d could not be moved (nested too deep) - CHECK" % n_unmovable) if n_unmovable else ""))
with open(os.path.join(a.out, "dims.csv"), "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["chain", "zone", "dir", "x1", "y1", "x2", "y2", "xl", "yl", "angle", "model_mm", "op", "handle", "code", "layer", "style", "tx", "ty", "layout"])
    w.writerows(rows_out)
with open(os.path.join(a.out, "errors.csv"), "w", newline="", encoding="utf-8-sig") as fh:
    w = csv.writer(fh); w.writerow(["layout", "x", "y", "fixture", "direction", "misalignment_mm", "fixtures_in_group"]); w.writerows(err_rows)
for c in chains: c.pop("_e", None); c.pop("tl", None)
json.dump(dict(chains=chains, skipped=skipped, existing=existing, obstacles=OBOX), open(os.path.join(a.out, "chains.json"), "w"), indent=1, default=str)

n_main = sum(1 for c in chains if c["kind"] == "main"); n_sec = len(chains) - n_main
print("ANALYSE: chains %d (main %d, secondary %d; skipped as already dimensioned %d), dimension segments %d" %
      (len(chains), n_main, n_sec, sum(1 for c in chains if c["skip"]), sum(1 for r in rows_out if r[11] == "new")))
print("ANALYSE: line check: %d of %d lines cross a stair/tag/column/dim (no clear position), %d touch a fixture or run along a wall, %d have an open end" %
      (sum(1 for c in chains if c["cost"][1]), len(chains), sum(1 for c in chains if c["cost"][2]),
       sum(1 for c in chains if c["kind"] == "main" and c["cost"][0])))
print("ANALYSE: texts: %d of %d still on something" % (text_clash, sum(len(c["pts"]) - 1 for c in chains)))
print("ANALYSE: drawing errors: %d fixtures misaligned by more than %.0f mm (merged at the midpoint, circled)" % (len(err_rows), a.error_min))
if unplaced: print("ANALYSE: CHECK %d fixture rows could not get a chain" % unplaced)
if filled: print("ANALYSE: fill %d missing fixture points into existing chains in %d rooms (R8)" % (filled, len(fill_rooms)))
for c in chains:
    bad = [n for n in c["note"] if n.startswith("no face") or "crosses" in n]
    if bad: print("ANALYSE: CHECK %s %s %s: %s" % (c["zone"], c["dir"], c["kind"], "; ".join(bad)))
for s in skipped:
    if s.get("why") == "not shown in any layout viewport": print("ANALYSE: CHECK zone %s is not shown in any layout viewport - not dimensioned" % s["zone"])

# ---------- check.png ----------
try:
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, Circle
    fig, ax = plt.subplots(figsize=(24, 18))
    for s in VS: ax.plot([s[0], s[0]], [s[1], s[2]], color="0.75", lw=0.3)
    for s in HS: ax.plot([s[1], s[2]], [s[0], s[0]], color="0.75", lw=0.3)
    for b in OBOX:
        ax.add_patch(Rectangle((b[0], b[1]), b[2] - b[0], b[3] - b[1], fill=False, ec="c" if b[4] == "stair" else "b", lw=0.8))
    ax.scatter([f["x"] for f in fixtures], [f["y"] for f in fixtures], s=4, c="orange")
    for e in ERRORS.values(): ax.add_patch(Circle((e["x"], e["y"]), 600, fill=False, ec="r", lw=1.2))
    for c in chains:
        col = "0.6" if c["skip"] else (("r" if c["dir"] == "H" else "m") if c["kind"] == "main" else "g")
        if c["dir"] == "H": ax.plot([c["pts"][0], c["pts"][-1]], [c["line"]] * 2, color=col, lw=0.8)
        else: ax.plot([c["line"]] * 2, [c["pts"][0], c["pts"][-1]], color=col, lw=0.8)
    ax.set_aspect("equal"); ax.set_title("AutoDim - red/magenta main chains, green secondary, cyan stairs, blue tags, red circles drawing errors")
    plt.tight_layout(); plt.savefig(os.path.join(a.out, "check.png"), dpi=90)
except Exception as ex:
    print("ANALYSE: check.png not drawn:", ex)
