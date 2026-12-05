# -*- coding: utf-8 -*-
"""skv_common.py - shared helpers for son ke vach in Revit (pyRevit agent, CPython 3). Read-only helpers.

Same ideas as 08_room-finishes\\finishes_common.py (norm, write_csv, numbered run folders), re-written here
because that module is bound to the 08 folder (imports room_rules, writes its runs there).
Units: Revit stores feet; every CSV the parking-arrows engine reads/writes is in model millimetres.
"""
import io, os, re, csv, math, fnmatch, unicodedata
from pyrevit.api import DB

FT = 304.8                 # mm per foot
MM = 1.0 / FT              # feet per mm
HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = r"E:\AI\.claude\skills\parking-arrows\tools"     # rules engine, called read-only
TAG = u"AV_SKV Ham %s"                                      # Comments tag on every placed element

# Revit detail-line styles for the "lines" input path (created in the copy by 02_place_markings if missing).
# Naming follows the observed AV.<Name> line-style pattern (itself Can xac nhan lai in 04_graphics\README.md).
STYLE_CL = u"AV.SKV Tim Đường"          # aisle centreline   (CAD: A-Line)
STYLE_EDGE = u"AV.SKV Biên Đường"       # aisle boundary     (CAD: A-line2)
STYLE_RAMP = u"AV.SKV Đường Dốc"        # ramp outline       (CAD: *RAMP*,*DOC*)
STYLE_CW = u"AV.SKV Vạch Qua Đường"     # crosswalk axis, one line from one boundary to the other


# ---------------------------------------------------------------- text / files
def norm(text):
    """lower-case, no accents (đ -> d), no spaces/punctuation"""
    if not text:
        return ""
    text = text.replace(u"đ", "d").replace(u"Đ", "D")
    text = unicodedata.normalize("NFD", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]", "", text.lower())


def match_any(name, patterns):
    """case-insensitive wildcard match against 'A,B,*C*' (full layer name)"""
    if not name or not patterns:
        return False
    n = name.lower()
    return any(fnmatch.fnmatchcase(n, p.strip().lower()) for p in patterns.split(",") if p.strip())


def new_run_folder(doc, step, root=None):
    """next NN_<model>_<step> folder under root (default: this folder). Never reuses one."""
    root = root or HERE
    nums = [int(d[:2]) for d in os.listdir(root) if re.match(r"^\d\d_", d) and os.path.isdir(os.path.join(root, d))]
    nn = (max(nums) + 1) if nums else 1
    model = re.sub(r'[\\/:*?"<>|\s]+', "-", doc.Title or "model").strip("-")
    folder = os.path.join(root, "%02d_%s_%s" % (nn, model, step))
    os.makedirs(folder)
    return folder


def write_csv(path, rows, fields, bom=False):
    """engine CSVs: plain UTF-8, no BOM (PowerShell Import-Csv and the LISP-era format); reports: bom=True"""
    with io.open(path, "w", encoding="utf-8-sig" if bom else "utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(fields)
        for r in rows:
            w.writerow([r.get(k, "") if isinstance(r, dict) else r[i] for i, k in enumerate(fields)])


def read_csv(path):
    if not os.path.exists(path):
        return []
    with io.open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write_text(path, lines):
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(u"\n".join(lines) + u"\n")


# ---------------------------------------------------------------- Revit lookups
def level_by_name(doc, name):
    for l in DB.FilteredElementCollector(doc).OfClass(DB.Level):
        if l.Name == name or norm(l.Name) == norm(name):
            return l
    return None


def type_name(elem_type):
    p = elem_type.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
    return p.AsString() if p else elem_type.Name


def comments(elem):
    p = elem.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
    return (p.AsString() or "") if p else ""


def tagged(doc, level, tag_prefix):
    """elements on `level` whose Comments start with tag_prefix (re-run guard)"""
    out = []
    for cat in (DB.BuiltInCategory.OST_Parking, DB.BuiltInCategory.OST_Floors):
        for e in DB.FilteredElementCollector(doc).OfCategory(cat).WhereElementIsNotElementType():
            if e.LevelId == level.Id and comments(e).startswith(tag_prefix):
                out.append(e.Id.Value)
    return out


def ensure_line_styles(doc):
    """Create the AV.SKV detail-line styles under Lines if missing. MODIFIES: call inside an open transaction.
    Colours only help to tell them apart on screen (not a standard): centreline ochre, boundary green, ramp blue,
    crosswalk magenta. Returns the names created."""
    made = []
    lines = doc.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Lines)
    have = set(norm(c.Name) for c in lines.SubCategories)
    for name, rgb in ((STYLE_CL, (187, 150, 2)), (STYLE_EDGE, (0, 160, 0)), (STYLE_RAMP, (0, 0, 255)), (STYLE_CW, (200, 0, 200))):
        if norm(name) in have:
            continue
        sc = doc.Settings.Categories.NewSubcategory(lines, name)
        sc.LineColor = DB.Color(rgb[0], rgb[1], rgb[2])
        sc.SetLineWeight(1, DB.GraphicsStyleType.Projection)
        made.append(name)
    return made


# ---------------------------------------------------------------- geometry (mm, 2D)
def xy(p):
    """XYZ (feet) -> (x, y) mm"""
    return (p.X * FT, p.Y * FT)


def bulge_of_arc(arc):
    """Revit Arc -> (a, b, bulge) in mm, bulge = tan(sweep/4), + = counter-clockwise a -> b (LISP PATHEXPORT)"""
    a, b = arc.GetEndPoint(0), arc.GetEndPoint(1)
    sweep = arc.GetEndParameter(1) - arc.GetEndParameter(0)
    bu = math.tan(abs(sweep) / 4.0)
    if arc.Normal.Z < 0:
        bu = -bu
    return xy(a), xy(b), bu


def chords(curve, max_deg=10.0):
    """any curve -> list of (x, y) mm points; arcs split into chords of at most max_deg (LISP CLEXPORT ~10 deg)"""
    if isinstance(curve, DB.Line):
        return [xy(curve.GetEndPoint(0)), xy(curve.GetEndPoint(1))]
    if isinstance(curve, DB.Arc):
        if not curve.IsBound:
            n = 36
            c, r = curve.Center, curve.Radius
            return [(c.X * FT + r * FT * math.cos(2 * math.pi * i / n), c.Y * FT + r * FT * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]
        p0, p1 = curve.GetEndParameter(0), curve.GetEndParameter(1)
        n = max(1, int(math.ceil(abs(math.degrees(p1 - p0)) / max_deg - 1e-9)))
        return [xy(curve.Evaluate(p0 + (p1 - p0) * i / n, False)) for i in range(n + 1)]
    try:
        return [xy(p) for p in curve.Tessellate()]
    except Exception:
        return []


def arc_from_bulge(a, b, bulge):
    """(a, b) mm + bulge -> (centre, radius, start angle, end angle) with the arc running CCW from start to end"""
    th = 4.0 * math.atan(abs(bulge))
    d = math.hypot(b[0] - a[0], b[1] - a[1])
    r = d / (2.0 * math.sin(th / 2.0))
    mx, my = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
    ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
    s = 1.0 if bulge > 0 else -1.0
    h = r * math.cos(th / 2.0)
    cx, cy = mx - s * uy * h, my + s * ux * h
    return (cx, cy), r


def seg_point(a, b, bulge, t):
    """point at fraction t (0..1) along a straight or bulged segment (mm)"""
    if abs(bulge) < 1e-9:
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    (cx, cy), r = arc_from_bulge(a, b, bulge)
    a0 = math.atan2(a[1] - cy, a[0] - cx)
    th = 4.0 * math.atan(bulge)               # signed sweep
    ang = a0 + th * t
    return (cx + r * math.cos(ang), cy + r * math.sin(ang))


def arc_angles(arc):
    """Revit Arc -> (centre mm, radius mm, t0, t1) running counter-clockwise from t0 to t1 (radians, t1 > t0)"""
    c = xy(arc.Center); r = arc.Radius * FT
    p0, p1 = xy(arc.GetEndPoint(0)), xy(arc.GetEndPoint(1))
    if arc.Normal.Z < 0:
        p0, p1 = p1, p0
    t0 = math.atan2(p0[1] - c[1], p0[0] - c[0]); t1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
    while t1 <= t0 + 1e-9:
        t1 += 2 * math.pi
    return c, r, t0, t1


def extend_lines(lines, reach=6500.0, min_angle_deg=30.0):
    """Hand-made centrelines (P5: dashed 'AV_Vach-Son_Net-Dut01' lines) stop short of corners and junctions, where
    separate paint 'stars' are drawn. The engine needs a JOINED centreline (the CAD A-Line runs through), so every
    free end is extended to the nearest crossing with another line (angle > min_angle) that lies ahead of it within
    `reach` (build-network NODE_REACH_MM 6500) and on / within `reach` of the other line.
    lines: [(a, b)] mm -> [(a', b')], plus the list of extensions made (for the report)."""
    L = [[tuple(a), tuple(b)] for a, b in lines]
    made = []
    cosmin = math.cos(math.radians(90 - min_angle_deg))     # |sin(angle)| must exceed sin(min_angle)
    for i in range(len(L)):
        for e in (0, 1):
            a, b = L[i][0], L[i][1]
            p, q = (b, a) if e == 1 else (a, b)               # p = this end, direction out of the line = p - q
            li = math.hypot(p[0] - q[0], p[1] - q[1])
            if li < 1:
                continue
            u = ((p[0] - q[0]) / li, (p[1] - q[1]) / li)
            best = None
            for j in range(len(L)):
                if j == i:
                    continue
                c, d = L[j]
                lj = math.hypot(d[0] - c[0], d[1] - c[1])
                if lj < 1:
                    continue
                v = ((d[0] - c[0]) / lj, (d[1] - c[1]) / lj)
                den = u[0] * v[1] - u[1] * v[0]
                if abs(den) < math.sin(math.radians(min_angle_deg)):
                    continue
                t = ((c[0] - p[0]) * v[1] - (c[1] - p[1]) * v[0]) / den      # along u from p
                s = ((c[0] - p[0]) * u[1] - (c[1] - p[1]) * u[0]) / den      # along v from c
                if -1.0 <= t <= reach and -reach <= s <= lj + reach:
                    if best is None or t < best[0]:
                        best = (t, (p[0] + u[0] * t, p[1] + u[1] * t))
            if best is not None and best[0] > 1.0:
                L[i][1 if e == 1 else 0] = best[1]
                made.append((round(p[0]), round(p[1]), round(best[0])))
    return [(tuple(a), tuple(b)) for a, b in L], made


def _seg_hit(p, q, c, d):
    """True if segments p-q and c-d cross (mm, strict interior allowance 1 mm)"""
    def cr(o, a, b): return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    d1, d2, d3, d4 = cr(c, d, p), cr(c, d, q), cr(p, q, c), cr(p, q, d)
    return ((d1 > 1 and d2 < -1) or (d1 < -1 and d2 > 1)) and ((d3 > 1 and d4 < -1) or (d3 < -1 and d4 > 1))


def join_centreline(chains, barriers=(), snap=1000.0, reach=6500.0, min_angle_deg=30.0, touch=20.0, weld=60.0):
    """A centreline drawn as separate LINE / ARC / polyline objects that do not quite meet (254HQV Ham 5 family DWG,
    2026-11-19: 36 loose ends, gaps 8 mm - 7.7 m) -> the same objects, joined, so build-network finds the junctions
    and recentre moves neighbouring pieces together (it keys vertices on a 20 mm grid).
      chains   [[(a, b, bulge), ...], ...]  one list per drawn object, pieces in order (mm)
      barriers [(a, b)] boundary pieces (chords): an extension never crosses one (no joining through an aisle edge)
    Only LOOSE ends are touched (an end within `touch` of another object's end or body is already joined):
      1. snap  : a loose end within `snap` of another object's end -> the two ends meet (a straight piece's end is
                 moved onto the arc's end; two straight / two arc ends meet halfway); else within `snap` of another
                 object's straight piece -> the end is moved onto it (T join)
      2. extend: a loose end of a straight piece runs on along its direction to the first crossing with another
                 object's straight piece (angle > min_angle) within `reach` (build-network NODE_REACH_MM 6500), the
                 crossing lying on that piece or within `reach` of its ends (extend_lines), not through a barrier
    -> (chains, report) ; report = {"snapped": [...], "extended": [...], "loose": [(x, y)]}"""
    CH = [[[tuple(a), tuple(b), bu] for a, b, bu in ch] for ch in chains]
    def d2(p, q): return math.hypot(p[0] - q[0], p[1] - q[1])
    def end_pt(i, e):
        return CH[i][0][0] if e == 0 else CH[i][-1][1]
    def set_end(i, e, p):
        if e == 0:
            CH[i][0][0] = tuple(p)
        else:
            CH[i][-1][1] = tuple(p)
    def end_piece(i, e):
        return CH[i][0] if e == 0 else CH[i][-1]
    def straight(i, e):
        return abs(end_piece(i, e)[2]) < 1e-9
    def out_dir(i, e):                                  # unit direction leaving the object at this end (straight)
        a, b, _ = end_piece(i, e)
        p, q = (a, b) if e == 0 else (b, a)
        l = d2(p, q)
        return ((p[0] - q[0]) / l, (p[1] - q[1]) / l) if l > 1e-6 else None
    def proj(p, a, b):                                  # (distance, foot, t) of p onto segment a-b
        l2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
        if l2 < 1e-9:
            return d2(p, a), a, 0.0
        t = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / l2
        tc = max(0.0, min(1.0, t))
        f = (a[0] + (b[0] - a[0]) * tc, a[1] + (b[1] - a[1]) * tc)
        return d2(p, f), f, t
    def body_dist(p, j):                                # nearest distance from p to object j (arcs by chords)
        best = 1e18
        for a, b, bu in CH[j]:
            if abs(bu) < 1e-9:
                best = min(best, proj(p, a, b)[0])
            else:
                pts = [seg_point(a, b, bu, k / 8.0) for k in range(9)]
                for k in range(8):
                    best = min(best, proj(p, pts[k], pts[k + 1])[0])
        return best
    def loose(i, e):
        p = end_pt(i, e)
        for j in range(len(CH)):
            if j == i:
                if len(CH[i]) > 1 or d2(CH[i][0][0], CH[i][-1][1]) < touch:
                    if d2(end_pt(i, 1 - e), p) < touch:
                        return False                    # closed object
                continue
            if body_dist(p, j) < touch:
                return False
        return True
    rep = {"welded": 0, "snapped": [], "extended": [], "loose": []}
    # ---- 0. weld: ends that already touch (within `weld`) are made EXACTLY equal / exactly on the straight piece
    #         they touch; recentre keys vertices on a 20 mm grid, so 8 mm apart across a grid line came apart (Ham 5)
    for i in range(len(CH)):
        for e in (0, 1):
            p = end_pt(i, e)
            done = False
            for j in range(len(CH)):
                if j == i:
                    continue
                for f in (0, 1):
                    q = end_pt(j, f)
                    if 1e-6 < d2(p, q) <= weld:
                        if straight(i, e) or not straight(j, f):
                            set_end(i, e, q)
                        else:
                            set_end(j, f, p)
                        rep["welded"] += 1; done = True
                        break
                    if d2(p, q) <= 1e-6:
                        done = True
                        break
                if done:
                    break
            if done or not straight(i, e):
                continue
            for j in range(len(CH)):
                if j == i:
                    continue
                for a, b, bu in CH[j]:
                    if abs(bu) > 1e-9:
                        continue
                    dd, foot, t = proj(p, a, b)
                    if 0.0 < t < 1.0 and 1e-6 < dd <= weld:
                        set_end(i, e, foot); rep["welded"] += 1; done = True
                        break
                if done:
                    break
    # ---- 1. snap
    for i in range(len(CH)):
        for e in (0, 1):
            if not loose(i, e):
                continue
            p = end_pt(i, e)
            best = None                                 # (dist, kind, j, f, target)
            for j in range(len(CH)):
                if j == i:
                    continue
                for f in (0, 1):
                    dd = d2(p, end_pt(j, f))
                    if dd <= snap and (best is None or dd < best[0]):
                        best = (dd, "end", j, f, end_pt(j, f))
            if best is None:
                for j in range(len(CH)):
                    if j == i:
                        continue
                    for a, b, bu in CH[j]:
                        if abs(bu) > 1e-9:
                            continue
                        dd, foot, t = proj(p, a, b)
                        if 0.0 < t < 1.0 and dd <= snap and (best is None or dd < best[0]):
                            best = (dd, "body", j, None, foot)
            if best is None:
                continue
            dd, kind, j, f, tgt = best
            if kind == "end":
                si, sj = straight(i, e), straight(j, f)
                if si and not sj:
                    set_end(i, e, tgt)
                elif sj and not si:
                    set_end(j, f, p)
                else:
                    m = ((p[0] + tgt[0]) / 2.0, (p[1] + tgt[1]) / 2.0)
                    set_end(i, e, m); set_end(j, f, m)
            else:
                set_end(i, e, tgt)
            rep["snapped"].append((round(p[0]), round(p[1]), round(dd), kind))
    # ---- 2. extend
    sin_min = math.sin(math.radians(min_angle_deg))
    for i in range(len(CH)):
        for e in (0, 1):
            if not loose(i, e) or not straight(i, e):
                continue
            u = out_dir(i, e)
            if u is None:
                continue
            p = end_pt(i, e)
            best = None
            for j in range(len(CH)):
                if j == i:
                    continue
                for a, b, bu in CH[j]:
                    if abs(bu) > 1e-9:
                        continue
                    lj = d2(a, b)
                    if lj < 1:
                        continue
                    v = ((b[0] - a[0]) / lj, (b[1] - a[1]) / lj)
                    den = u[0] * v[1] - u[1] * v[0]
                    if abs(den) < sin_min:
                        continue
                    t = ((a[0] - p[0]) * v[1] - (a[1] - p[1]) * v[0]) / den
                    s = ((a[0] - p[0]) * u[1] - (a[1] - p[1]) * u[0]) / den
                    if 1.0 < t <= reach and -reach <= s <= lj + reach and (best is None or t < best[0]):
                        best = (t, (p[0] + u[0] * t, p[1] + u[1] * t))
            if best is None:
                continue
            t, X = best
            if any(_seg_hit(p, X, c, d) for c, d in barriers):
                continue
            set_end(i, e, X)
            rep["extended"].append((round(p[0]), round(p[1]), round(t)))
    for i in range(len(CH)):
        for e in (0, 1):
            if loose(i, e):
                p = end_pt(i, e)
                rep["loose"].append((round(p[0]), round(p[1])))
    return [[(a, b, bu) for a, b, bu in ch] for ch in CH], rep


def merge_lane_pairs(chains, barriers=(), lo=1500.0, hi=4000.0, reach=12000.0, min_len=3000.0, leftover=15000.0,
                     touch=20.0):
    """Two-lane aisles drawn with one centreline PER LANE (254HQV Ham 5 west, user 2026-11-19: "two lanes, one aisle")
    -> one centreline down the middle of the aisle, which is what the engine expects (it offsets the lanes itself).
      pair     two straight pieces of different objects, parallel (< 2 deg), lo..hi apart, overlapping >= half the
               shorter one, with no boundary (barrier) between them -> replaced by ONE midline over both their spans
      leftover the pieces that joined the lanes (lane corner arcs, S-bends where the lanes merge): an object that
               touched a replaced piece and now sits in a group of pieces shorter than `leftover` in total is dropped
      join     a midline end that touches nothing runs on to the first crossing straight piece within `reach`
               (merged lanes leave longer gaps than drawn stems), never through a barrier
    chains as in join_centreline -> (chains, midlines [(a, b)], report)"""
    def d2(p, q): return math.hypot(p[0] - q[0], p[1] - q[1])
    S = []                                             # straight pieces: (chain, piece, a, b, len, u)
    for ci, ch in enumerate(chains):
        for pi, (a, b, bu) in enumerate(ch):
            l = d2(a, b)
            if abs(bu) < 1e-9 and l >= min_len:
                S.append((ci, pi, a, b, l, ((b[0] - a[0]) / l, (b[1] - a[1]) / l)))
    sin2 = math.sin(math.radians(2.0))
    cands = []
    for x in range(len(S)):
        ci, pi, a, b, l, u = S[x]
        n = (-u[1], u[0])
        for y in range(x + 1, len(S)):
            cj, pj, c, d, lj, v = S[y]
            if cj == ci or abs(u[0] * v[1] - u[1] * v[0]) > sin2:
                continue
            mq = ((c[0] + d[0]) / 2.0, (c[1] + d[1]) / 2.0)
            off = (mq[0] - a[0]) * n[0] + (mq[1] - a[1]) * n[1]
            if not (lo <= abs(off) <= hi):
                continue
            t0 = sorted(((c[0] - a[0]) * u[0] + (c[1] - a[1]) * u[1], (d[0] - a[0]) * u[0] + (d[1] - a[1]) * u[1]))
            ov = min(l, t0[1]) - max(0.0, t0[0])
            if ov < 0.5 * min(l, lj):
                continue
            tm = (max(0.0, t0[0]) + min(l, t0[1])) / 2.0
            p0 = (a[0] + u[0] * tm, a[1] + u[1] * tm)
            p1 = (p0[0] + n[0] * off, p0[1] + n[1] * off)
            if any(_seg_hit(p0, p1, e, f) for e, f in barriers):
                continue
            cands.append((abs(off), x, y, off, t0))
    cands.sort()
    used, mids, removed, rep = set(), [], set(), {"pairs": [], "dropped": 0, "joined": []}
    for _, x, y, off, t0 in cands:
        if x in used or y in used:
            continue
        used.update((x, y))
        ci, pi, a, b, l, u = S[x]
        n = (-u[1], u[0])
        o = (a[0] + n[0] * off / 2.0, a[1] + n[1] * off / 2.0)
        lo_t, hi_t = min(0.0, t0[0]), max(l, t0[1])
        mids.append([(o[0] + u[0] * lo_t, o[1] + u[1] * lo_t), (o[0] + u[0] * hi_t, o[1] + u[1] * hi_t)])
        removed.update(((ci, pi), (S[y][0], S[y][1])))
        rep["pairs"].append((round((a[0] + b[0]) / 2.0), round((a[1] + b[1]) / 2.0), round(abs(off))))
    # pass 2 - the turn (user 2026-11-20, 254HQV Ham 5 west T, sketch: "this junction should go like this"): where two
    # paired lanes turn TOGETHER, the short straight bits between their corner arcs (the throat, here 2253 and 132 mm)
    # are paired too, so the middle line bends with the aisle and meets the crossing aisle square on, instead of
    # running straight on into it. Pieces >= 100 mm, within near_mm of a pass-1 lane end, parallel, lo..hi apart,
    # overlapping or at most gap_mm apart along their direction, no boundary between them.
    near_mm, gap_mm = 4000.0, 1500.0
    lane_ends = [p for ci, pi in removed for p in (chains[ci][pi][0], chains[ci][pi][1])]
    S2 = []
    for ci, ch in enumerate(chains):
        for pi, (a, b, bu) in enumerate(ch):
            l = d2(a, b)
            if (ci, pi) in removed or abs(bu) > 1e-9 or l < 100.0 or l >= min_len:
                continue
            if min(d2(e, q) for e in (a, b) for q in lane_ends) > near_mm:
                continue
            S2.append((ci, pi, a, b, l, ((b[0] - a[0]) / l, (b[1] - a[1]) / l)))
    c2 = []
    for x in range(len(S2)):
        ci, pi, a, b, l, u = S2[x]
        n = (-u[1], u[0])
        for y in range(x + 1, len(S2)):
            cj, pj, c, d, lj, v = S2[y]
            if (cj, pj) == (ci, pi) or abs(u[0] * v[1] - u[1] * v[0]) > sin2:
                continue
            mq = ((c[0] + d[0]) / 2.0, (c[1] + d[1]) / 2.0)
            off = (mq[0] - a[0]) * n[0] + (mq[1] - a[1]) * n[1]
            if not (lo <= abs(off) <= hi):
                continue
            t0 = sorted(((c[0] - a[0]) * u[0] + (c[1] - a[1]) * u[1], (d[0] - a[0]) * u[0] + (d[1] - a[1]) * u[1]))
            gap = max(t0[0] - l, -t0[1], 0.0)
            if gap > gap_mm:
                continue
            tm = min(max((max(0.0, t0[0]) + min(l, t0[1])) / 2.0, 0.0), l)
            p0 = (a[0] + u[0] * tm, a[1] + u[1] * tm)
            p1 = (p0[0] + n[0] * off, p0[1] + n[1] * off)
            if any(_seg_hit(p0, p1, e, f) for e, f in barriers):
                continue
            c2.append((abs(off), x, y, off, t0))
    c2.sort()
    used2 = set()
    rep.setdefault("turns", [])
    for _, x, y, off, t0 in c2:
        if x in used2 or y in used2:
            continue
        used2.update((x, y))
        ci, pi, a, b, l, u = S2[x]
        n = (-u[1], u[0])
        o = (a[0] + n[0] * off / 2.0, a[1] + n[1] * off / 2.0)
        lo_t, hi_t = min(0.0, t0[0]), max(l, t0[1])
        mids.append([(o[0] + u[0] * lo_t, o[1] + u[1] * lo_t), (o[0] + u[0] * hi_t, o[1] + u[1] * hi_t)])
        removed.update(((ci, pi), (S2[y][0], S2[y][1])))
        rep["turns"].append((round(o[0] + u[0] * (lo_t + hi_t) / 2.0), round(o[1] + u[1] * (lo_t + hi_t) / 2.0), round(abs(off))))
    if not mids:
        return chains, [], rep
    # the rest of each object, split where pieces were removed; note which runs touched a removed piece
    runs = []                                          # (pieces, touched_removed)
    for ci, ch in enumerate(chains):
        cur, touched = [], False
        for pi, pc in enumerate(ch):
            if (ci, pi) in removed:
                if cur:
                    runs.append((cur, True))
                cur, touched = [], True
            else:
                cur.append(pc)
        if cur:
            runs.append((cur, touched))
    removed_pcs = [chains[ci][pi] for ci, pi in removed]
    def ends(pcs): return (pcs[0][0], pcs[-1][1])
    # groups of runs connected end-to-end (or end on body, straight pieces)
    def touches(p, pcs):
        for a, b, bu in pcs:
            if d2(p, a) < touch or d2(p, b) < touch:
                return True
            if abs(bu) < 1e-9:
                l2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
                if l2 > 0:
                    t = ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / l2
                    if 0 < t < 1 and d2(p, (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)) < touch:
                        return True
        return False
    # a whole object that ENDS on a removed piece (its end, or on the body of a removed straight: 254HQV Ham 5, the
    # upper lane's corner arc started 250 mm inside the paired throat line) touched it too
    for k in range(len(runs)):
        pcs, t = runs[k]
        if not t and any(touches(e, removed_pcs) for e in ends(pcs)):
            runs[k] = (pcs, True)
    par = list(range(len(runs)))
    def fd(i):
        while par[i] != i:
            par[i] = par[par[i]]; i = par[i]
        return i
    for i in range(len(runs)):
        for j in range(i + 1, len(runs)):
            if any(touches(e, runs[j][0]) for e in ends(runs[i][0])) or any(touches(e, runs[i][0]) for e in ends(runs[j][0])):
                par[fd(i)] = fd(j)
    glen, gtouch = {}, {}
    for i, (pcs, t) in enumerate(runs):
        g = fd(i)
        glen[g] = glen.get(g, 0.0) + sum(d2(a, b) for a, b, _ in pcs)
        gtouch[g] = gtouch.get(g, False) or t
    kept = []
    for i, (pcs, t) in enumerate(runs):
        g = fd(i)
        if gtouch[g] and glen[g] < leftover:
            rep["dropped"] += 1
            continue
        kept.append(pcs)
    # join the midlines: loose ends run on to the first crossing straight piece (other midlines included)
    sin_min = math.sin(math.radians(30.0))
    targets = [(m[0], m[1]) for m in mids] + [(a, b) for pcs in kept for a, b, bu in pcs if abs(bu) < 1e-9]
    for k, m in enumerate(mids):
        for e in (0, 1):
            p, q = m[e], m[1 - e]
            others = [mm for kk, mm in enumerate(mids) if kk != k]
            if any(d2(p, mm[0]) < touch or d2(p, mm[1]) < touch for mm in others) or any(touches(p, pcs) for pcs in kept):
                continue
            l = d2(p, q)
            u = ((p[0] - q[0]) / l, (p[1] - q[1]) / l)
            best = None
            for ti, (a, b) in enumerate(targets):
                if ti == k:
                    continue
                lj = d2(a, b)
                if lj < 1:
                    continue
                v = ((b[0] - a[0]) / lj, (b[1] - a[1]) / lj)
                den = u[0] * v[1] - u[1] * v[0]
                if abs(den) < sin_min:
                    continue
                t = ((a[0] - p[0]) * v[1] - (a[1] - p[1]) * v[0]) / den
                s = ((a[0] - p[0]) * u[1] - (a[1] - p[1]) * u[0]) / den
                if -touch <= t <= reach and -reach <= s <= lj + reach and (best is None or t < best[0]):
                    best = (t, (p[0] + u[0] * t, p[1] + u[1] * t))
            if best is None or any(_seg_hit(p, best[1], c, d) for c, d in barriers):
                continue
            m[e] = best[1]
            rep["joined"].append((round(p[0]), round(p[1]), round(best[0])))
    mids_t = [(tuple(m[0]), tuple(m[1])) for m in mids]
    return kept + [[(a, b, 0.0)] for a, b in mids_t], mids_t, rep


def junction_fillets(lines, R=1500.0, max_arm_deg=120.0):
    """Joined straight centrelines (extend_lines) -> centreline PAINT pieces the way the CAD drawings / P5 hand
    layouts draw them, so the engine's fillet step (which only re-rounds turns already drawn as arcs) works:
      L corner   : both lines trimmed back, one R arc
      T junction : the stem trimmed, two R arcs to the through line, the through line stays whole
      crossroads : both lines broken at the node, four R arcs (the 'star')
    Arcs only between neighbouring arms less than max_arm_deg apart. lines: [(a, b)] mm -> [(a, b, bulge)]"""
    L = [[tuple(a), tuple(b)] for a, b in lines]
    def sub(p, q): return (p[0] - q[0], p[1] - q[1])
    def ln(v): return math.hypot(v[0], v[1])
    def unit(v):
        l = ln(v); return (v[0] / l, v[1] / l)
    # nodes: intersections of line pairs that lie on both segments
    nodes = []
    for i in range(len(L)):
        for j in range(i + 1, len(L)):
            (p, q), (c, d) = L[i], L[j]
            u, v = sub(q, p), sub(d, c)
            den = u[0] * v[1] - u[1] * v[0]
            if abs(den) < 1e-6 * ln(u) * ln(v):
                continue
            t = ((c[0] - p[0]) * v[1] - (c[1] - p[1]) * v[0]) / den
            s = ((c[0] - p[0]) * u[1] - (c[1] - p[1]) * u[0]) / den
            li, lj = ln(u), ln(v)
            if -1.0 / li <= t <= 1 + 1.0 / li and -1.0 / lj <= s <= 1 + 1.0 / lj:
                X = (p[0] + u[0] * t, p[1] + u[1] * t)
                for n in nodes:
                    if ln(sub(n["x"], X)) < 5:
                        n["lines"].update((i, j)); break
                else:
                    nodes.append({"x": X, "lines": set((i, j))})
    cuts = {i: [] for i in range(len(L))}             # per line: (param of a removed stretch start, end) along a->b
    arcs = []
    for n in nodes:
        X = n["x"]
        arms = []                                      # (angle, unit dir, line index, at_end)
        for i in n["lines"]:
            a, b = L[i]
            for end, other in ((a, b), (b, a)):
                if ln(sub(other, X)) > 1.0:
                    at_end = ln(sub(end, X)) < 1.0
                    if at_end or ln(sub(a, X)) > 1.0 and ln(sub(b, X)) > 1.0:
                        uu = unit(sub(other, X))
                        if not any(abs(uu[0] - w[1][0]) < 1e-6 and abs(uu[1] - w[1][1]) < 1e-6 for w in arms):
                            arms.append((math.atan2(uu[1], uu[0]), uu, i, at_end))
        arms.sort()
        cross_node = len(arms) >= 4
        trim = {}
        for k in range(len(arms)):
            a1, a2 = arms[k], arms[(k + 1) % len(arms)]
            phi = (a2[0] - a1[0]) % (2 * math.pi)
            # a plain corner (2 arms) is always rounded, however gentle (254HQV Ham 5 west: the diagonal aisle bends
            # 43 deg into its throat = arms 137 deg apart); max_arm_deg only limits junction stars
            lim = 175.0 if len(arms) == 2 else max_arm_deg
            if len(arms) < 2 or phi < math.radians(20) or phi > math.radians(lim):
                continue
            T = R / math.tan(phi / 2.0)
            P1 = (X[0] + a1[1][0] * T, X[1] + a1[1][1] * T); P2 = (X[0] + a2[1][0] * T, X[1] + a2[1][1] * T)
            sweep = math.pi - phi                      # arc turns by the deflection; P1 -> P2 is counter-clockwise
            arcs.append((P1, P2, -math.tan(sweep / 4.0)))
            for arm in (a1, a2):
                trim[(arm[2], round(arm[0], 6))] = max(trim.get((arm[2], round(arm[0], 6)), 0.0), T)
        for arm in arms:
            T = trim.get((arm[2], round(arm[0], 6)))
            if T is None:
                continue
            i = arm[2]
            a, b = L[i]
            if arm[3] or cross_node:                   # line ends here, or crossroads: remove the stretch X..X+T
                Lt = ln(sub(b, a))
                tx = ((X[0] - a[0]) * (b[0] - a[0]) + (X[1] - a[1]) * (b[1] - a[1])) / (Lt * Lt)
                dirn = 1.0 if (arm[1][0] * (b[0] - a[0]) + arm[1][1] * (b[1] - a[1])) > 0 else -1.0
                t2 = tx + dirn * T / Lt
                cuts[i].append((min(tx, t2), max(tx, t2)))
    out = []
    for i, (a, b) in enumerate(L):
        keep = [(0.0, 1.0)]
        for c0, c1 in cuts[i]:
            nk = []
            for k0, k1 in keep:
                if c1 <= k0 or c0 >= k1:
                    nk.append((k0, k1)); continue
                if c0 > k0:
                    nk.append((k0, c0))
                if c1 < k1:
                    nk.append((c1, k1))
            keep = nk
        for k0, k1 in keep:
            p = (a[0] + (b[0] - a[0]) * k0, a[1] + (b[1] - a[1]) * k0)
            q = (a[0] + (b[0] - a[0]) * k1, a[1] + (b[1] - a[1]) * k1)
            if ln(sub(q, p)) > 1.0:
                out.append((p, q, 0.0))
    return out + arcs


def detect_band(lines, lo=50.0, hi=300.0):
    """stripe width = the most common distance (10 mm bins) between parallel, overlapping lines, lo..hi mm
    (P5 '1- KeVach_2mm' sketches: 100 mm). lines: ('L', a, b)"""
    from collections import Counter
    hist = Counter()
    for i in range(len(lines)):
        a, b = lines[i][1], lines[i][2]
        li = math.hypot(b[0] - a[0], b[1] - a[1]); di = ((b[0] - a[0]) / li, (b[1] - a[1]) / li)
        for j in range(i + 1, len(lines)):
            c, d = lines[j][1], lines[j][2]
            lj = math.hypot(d[0] - c[0], d[1] - c[1]); dj = ((d[0] - c[0]) / lj, (d[1] - c[1]) / lj)
            if abs(di[0] * dj[1] - di[1] * dj[0]) > 0.02:
                continue
            o = abs(di[0] * (c[1] - a[1]) - di[1] * (c[0] - a[0]))
            if lo <= o <= hi:
                hist[int(round(o / 10.0)) * 10] += 1
    return float(hist.most_common(1)[0][0]) if hist else 200.0


def band_centres(segs, band=None, tol=60.0, join=350.0):
    """Outline of painted stripes (e.g. the sketch of P5's '1- KeVach_2mm' floor: both sides of every 200 mm band)
    -> the band CENTRE lines = the aisle boundary the CAD engine expects (it centres its own stripe on it).
    segs: ('L', a, b) | ('A', centre, r, t0, t1)  (mm; arcs counter-clockwise t0 < t1)
    Pairs parallel lines band +- tol apart and concentric arcs whose radii differ by band +- tol, keeps the middle
    over the overlapping stretch, then closes the small gaps at corners (lines extended to meet, else a bridge).
    -> [(a, b, bulge)]"""
    out = []                                            # ('L', p, q) / ('A', c, r, t0, t1)
    L = [s for s in segs if s[0] == "L" and math.hypot(s[2][0] - s[1][0], s[2][1] - s[1][1]) > 20]
    A = [s for s in segs if s[0] == "A"]
    if not band:
        band = detect_band(L)
        tol = min(tol, band * 0.3)
    for i in range(len(L)):
        a, b = L[i][1], L[i][2]
        li = math.hypot(b[0] - a[0], b[1] - a[1]); di = ((b[0] - a[0]) / li, (b[1] - a[1]) / li)
        for j in range(i + 1, len(L)):
            c, d = L[j][1], L[j][2]
            lj = math.hypot(d[0] - c[0], d[1] - c[1]); dj = ((d[0] - c[0]) / lj, (d[1] - c[1]) / lj)
            if abs(di[0] * dj[1] - di[1] * dj[0]) > 0.02:
                continue
            o1 = di[0] * (c[1] - a[1]) - di[1] * (c[0] - a[0])
            o2 = di[0] * (d[1] - a[1]) - di[1] * (d[0] - a[0])
            if abs(o1 - o2) > 20 or not (band - tol <= abs(o1) <= band + tol):
                continue
            s1 = (c[0] - a[0]) * di[0] + (c[1] - a[1]) * di[1]
            s2 = (d[0] - a[0]) * di[0] + (d[1] - a[1]) * di[1]
            lo, hi = max(0.0, min(s1, s2)), min(li, max(s1, s2))
            if hi - lo < 50:
                continue
            h = (o1 + o2) / 4.0                         # half the offset, towards the partner (left normal = (-dy, dx))
            n = (-di[1], di[0])
            out.append(("L", (a[0] + di[0] * lo + n[0] * h, a[1] + di[1] * lo + n[1] * h),
                             (a[0] + di[0] * hi + n[0] * h, a[1] + di[1] * hi + n[1] * h)))
    def apt(c, r, t):
        return (c[0] + r * math.cos(t), c[1] + r * math.sin(t))
    def dist(p, q):
        return math.hypot(p[0] - q[0], p[1] - q[1])
    def circle3(p, q, s):
        """circle through 3 points -> (centre, r) or None"""
        ax_, ay_ = p; bx_, by_ = q; cx_, cy_ = s
        d = 2 * (ax_ * (by_ - cy_) + bx_ * (cy_ - ay_) + cx_ * (ay_ - by_))
        if abs(d) < 1e-9:
            return None
        ux = ((ax_ ** 2 + ay_ ** 2) * (by_ - cy_) + (bx_ ** 2 + by_ ** 2) * (cy_ - ay_) + (cx_ ** 2 + cy_ ** 2) * (ay_ - by_)) / d
        uy = ((ax_ ** 2 + ay_ ** 2) * (cx_ - bx_) + (bx_ ** 2 + by_ ** 2) * (ax_ - cx_) + (cx_ ** 2 + cy_ ** 2) * (bx_ - ax_)) / d
        return (ux, uy), math.hypot(ax_ - ux, ay_ - uy)
    used_arc = set()
    for i in range(len(A)):
        ci, ri, a0, a1 = A[i][1], A[i][2], A[i][3], A[i][4]
        for j in range(i + 1, len(A)):
            cj, rj, b0, b1 = A[j][1], A[j][2], A[j][3], A[j][4]
            if math.hypot(ci[0] - cj[0], ci[1] - cj[1]) <= 20 and band - tol <= abs(ri - rj) <= band + tol:
                for k in (-1, 0, 1):                    # concentric: overlap of the two angle ranges (mod 2 pi)
                    lo, hi = max(a0, b0 + 2 * math.pi * k), min(a1, b1 + 2 * math.pi * k)
                    if hi - lo > 1e-3:
                        out.append(("A", ci, (ri + rj) / 2.0, lo, hi)); used_arc.update((i, j))
                continue
            # not concentric (each side of a rounded corner filleted on its own, as in P5): pair when both ends
            # and the middles are a band apart; the centre arc goes through the three midpoints
            pi0, pi1, pim = apt(ci, ri, a0), apt(ci, ri, a1), apt(ci, ri, (a0 + a1) / 2)
            pj0, pj1, pjm = apt(cj, rj, b0), apt(cj, rj, b1), apt(cj, rj, (b0 + b1) / 2)
            ok = lambda dd: band - tol * 1.5 <= dd <= band + tol * 1.5
            if not (ok(dist(pim, pjm)) and ok(dist(pi0, pj0)) and ok(dist(pi1, pj1))):
                continue
            m0 = ((pi0[0] + pj0[0]) / 2, (pi0[1] + pj0[1]) / 2); m1 = ((pi1[0] + pj1[0]) / 2, (pi1[1] + pj1[1]) / 2)
            mm = ((pim[0] + pjm[0]) / 2, (pim[1] + pjm[1]) / 2)
            cr = circle3(m0, mm, m1)
            if cr is None:
                out.append(("L", m0, m1)); continue
            cc, rr = cr
            t0 = math.atan2(m0[1] - cc[1], m0[0] - cc[0]); t1 = math.atan2(m1[1] - cc[1], m1[0] - cc[0])
            while t1 <= t0:
                t1 += 2 * math.pi
            out.append(("A", cc, rr, t0, t1)); used_arc.update((i, j))
    # --- endpoints and gap closing
    def ends(p):
        if p[0] == "L":
            return [p[1], p[2]]
        c, r, t0, t1 = p[1], p[2], p[3], p[4]
        return [(c[0] + r * math.cos(t0), c[1] + r * math.sin(t0)), (c[0] + r * math.cos(t1), c[1] + r * math.sin(t1))]
    pieces = [list(p) for p in out]
    n0 = len(pieces)
    def close(e1, e2):
        return math.hypot(e1[0] - e2[0], e1[1] - e2[1])
    for i in range(n0):
        for ei in (0, 1):
            pi = pieces[i]
            e1 = ends(pi)[ei]
            # already touching something?
            if any(close(e1, e) < 2.0 for j, pj in enumerate(pieces) if j != i for e in ends(pj)):
                continue
            best = None
            for j, pj in enumerate(pieces):
                if j == i:
                    continue
                for ej, e2 in enumerate(ends(pj)):
                    dd = close(e1, e2)
                    if dd < join and (best is None or dd < best[0]):
                        best = (dd, j, ej, e2)
            if best is None:
                continue
            dd, j, ej, e2 = best
            pj = pieces[j]
            if pi[0] == "L" and pj[0] == "L":
                p, q = pi[1], pi[2]; u, v = pj[1], pj[2]
                d1 = (q[0] - p[0], q[1] - p[1]); d2 = (v[0] - u[0], v[1] - u[1])
                den = d1[0] * d2[1] - d1[1] * d2[0]
                if abs(den) > 1e-6 * math.hypot(*d1) * math.hypot(*d2):
                    t = ((u[0] - p[0]) * d2[1] - (u[1] - p[1]) * d2[0]) / den
                    X = (p[0] + d1[0] * t, p[1] + d1[1] * t)
                    if close(X, e1) < join and close(X, e2) < join:
                        pi[1 + ei] = X; pj[1 + ej] = X
                        continue
            pieces.append(["L", e1, e2])          # bridge; in the list so its far end counts as touching
    res = []
    for p in pieces:
        if p[0] == "L":
            if close(p[1], p[2]) > 1.0:
                res.append((tuple(p[1]), tuple(p[2]), 0.0))
        else:
            c, r, t0, t1 = p[1], p[2], p[3], p[4]
            res.append(((c[0] + r * math.cos(t0), c[1] + r * math.sin(t0)), (c[0] + r * math.cos(t1), c[1] + r * math.sin(t1)),
                        math.tan((t1 - t0) / 4.0)))
    return res


def seg_length(a, b, bulge):
    d = math.hypot(b[0] - a[0], b[1] - a[1])
    if abs(bulge) < 1e-9:
        return d
    th = 4.0 * math.atan(abs(bulge))
    return th * d / (2.0 * math.sin(th / 2.0))


def arc_dashes(R, start_deg, sweep_deg, dash=1800.0, gap=1800.0):
    """dashes along a counter-clockwise arc (radius R mm, from start_deg over sweep_deg) -> [(start_deg, sweep_deg)].
    User 2026-11-20 (254HQV Ham 5): "can the bend only be 1800mm like the line?" - same rhythm as the straight
    family AV_SKV_Vach tim (1800 dash / 1800 gap). An arc up to one dash long stays ONE piece; longer arcs get
    floor((L - dash) / (dash + gap)) + 1 full dashes, CENTRED on the arc (equal bare ends, the corner looks the same
    from both straights)."""
    L = R * math.radians(sweep_deg)
    if L <= dash + 1.0:
        return [(start_deg, sweep_deg)]
    n = int((L - dash) // (dash + gap)) + 1
    off = (L - (n * dash + (n - 1) * gap)) / 2.0
    return [(start_deg + math.degrees((off + k * (dash + gap)) / R), math.degrees(dash / R)) for k in range(n)]
