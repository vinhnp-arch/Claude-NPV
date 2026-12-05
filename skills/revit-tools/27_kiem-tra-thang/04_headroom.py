# -*- coding: utf-8 -*-
"""
27 Kiểm tra thang · 04 Headroom / chiều cao thông thủy (READ-ONLY, never changes the model)

Rule: QCXDVN 05:2008/BXD 3.4.1.3 (p11) "Chiều cao thông thuỷ đối với các cầu thang và lối đi ít nhất là 2m",
measured as in Hình 3.2 (p12): over a flight VERTICALLY from the nosing line (đường mũi bậc) to the lowest point
above; over a landing (chiếu tới / chiếu nghỉ) from its top surface. User 2026-11-28: count structure + ceilings
(floors, beams, stairs, ceilings; MEP not counted); < 2000 = fail, 2000–2029 = warning.

Method (no view needed, nothing changes):
  1. Clear zone per element, in the stair's own document:
       run     : sloped slab from the nosing line + 50 mm up to + ZONE_H_MM, over the run footprint (50 mm in from
                 its edges). Nosing line = slope riser / tread through the highest points of the run (the nosings),
                 so "begins / ends with riser" and sketched runs need no special case.
       landing : box from the landing top + 50 mm up to + ZONE_H_MM over its footprint (50 mm in).
       floor   : box one run width deep in front of the first riser (run starts at the stair base) and beyond the
                 last riser (run ends at the stair top), at that floor height.
  2. The zone is moved into the host (link placement) and then into every loaded link placement; elements of the
     categories in CATS that touch it are found with a bounding-box + ElementIntersectsSolidFilter.
  3. Each touching element is cut with the zone (Boolean intersect); the clear height at each vertex of the cut is
     z − walking line. The lowest point of a cut is always at a vertex (planar faces; curved edges tessellated).
     A cut whose lowest point is < CLASH_MM above the walking line is an element standing IN the zone (wall beside,
     slab overlapping the stair end): reported as a clash note, not as headroom.
Result per zone: clear_mm (None = nothing within ZONE_H_MM), what (category / id / document), where.

Run alone (pyRevit agent, CPython, run_query): exec this file; result = summary. As a library: inputs {"_as_lib": True}
then call headroom(hostdoc).
"""
import math
import time

from pyrevit.api import DB
from System.Collections.Generic import List

FT = 304.8
REQ_MM = 2000.0          # QCXDVN 05:2008 3.4.1.3
WARN_MM = 2030.0         # user 2026-11-28: warning below 2030
ZONE_H_MM = 3000.0       # measure up to 3 m above the walking line (above that: "≥ 3000")
GAP_MM = 50.0            # zone starts 50 mm above the walking line and 50 mm in from the edges
CLASH_MM = 300.0         # a cut lower than this = element standing in the zone, not headroom
CATS = ["OST_Floors", "OST_StructuralFraming", "OST_StairsRuns", "OST_StairsLandings",
        "OST_Ceilings", "OST_Roofs", "OST_Walls"]


def _ft(v):
    return v / FT


def _mm(v):
    return None if v is None else round(v * FT, 1)


def _id(e):
    i = e.Id if hasattr(e, "Id") else e
    return i.Value if hasattr(i, "Value") else i.IntegerValue


def _solids(el, opt):
    out = []
    ge = el.get_Geometry(opt)
    if ge is None:
        return out
    stack = list(ge)
    while stack:
        g = stack.pop()
        tn = g.GetType().Name
        if tn == "Solid":
            if g.Volume > 1e-9:
                out.append(g)
        elif tn == "GeometryInstance":
            stack.extend(list(g.GetInstanceGeometry()))
    return out


def _pts(solid):
    pts = []
    for e in solid.Edges:
        for p in e.Tessellate():
            pts.append(p)
    return pts


def _loop_pts(loop):
    return [c.GetEndPoint(0) for c in loop]


def _inset(loop, d_ft):
    """CurveLoop moved d_ft inwards (sign picked by area)."""
    def area(lp):
        p = _loop_pts(lp)
        a = 0.0
        for i in range(len(p)):
            a += p[i - 1].X * p[i].Y - p[i].X * p[i - 1].Y
        return abs(a) / 2.0
    a0 = area(loop)
    best = None
    for sgn in (1.0, -1.0):
        try:
            lp = DB.CurveLoop.CreateViaOffset(loop, sgn * d_ft, DB.XYZ.BasisZ)
        except Exception:
            continue
        a = area(lp)
        if a < a0 and (best is None or a > best[0]):
            best = (a, lp)
    return best[1] if best else loop


def _at_z(loop, z):
    z0 = _loop_pts(loop)[0].Z
    return DB.CurveLoop.CreateViaTransform(loop, DB.Transform.CreateTranslation(DB.XYZ(0, 0, z - z0)))


def _prism(loop, z0, z1):
    ll = List[DB.CurveLoop]()
    ll.Add(_at_z(loop, z0))
    return DB.GeometryCreationUtilities.CreateExtrusionGeometry(ll, DB.XYZ.BasisZ, z1 - z0)


def _rect_loop(u, w, s0, s1, t0, t1, z):
    def P(s, t):
        return DB.XYZ(u.X * s + w.X * t, u.Y * s + w.Y * t, z)
    pts = [P(s0, t0), P(s1, t0), P(s1, t1), P(s0, t1)]
    lp = DB.CurveLoop()
    for i in range(4):
        lp.Append(DB.Line.CreateBound(pts[i], pts[(i + 1) % 4]))
    return lp


def _st(p, u, w):
    return p.X * u.X + p.Y * u.Y, p.X * w.X + p.Y * w.Y


# ---------------------------------------------------------------- zones of one stair (stair document coordinates)
def stair_zones(d, st, opt):
    zones = []
    notes = []
    gap = _ft(GAP_MM)
    H = _ft(ZONE_H_MM)
    base_z = None
    for rid in st.GetStairsRuns():
        run = d.GetElement(rid)
        try:
            path = list(run.GetStairsPath())
            fp = run.GetFootprintBoundary()
        except Exception as ex:
            notes.append("run %s: path / footprint not read (%s)" % (_id(rid), ex))
            continue
        p0 = path[0].GetEndPoint(0)
        p1 = path[-1].GetEndPoint(1)
        base_z = _loop_pts(fp)[0].Z
        u = DB.XYZ(p1.X - p0.X, p1.Y - p0.Y, 0)
        if u.GetLength() < 1e-6 or not run.ActualRisersNumber or not run.ActualTreadsNumber:
            notes.append("run %s: no direction / risers" % _id(rid))
            continue
        u = u.Normalize()
        w = DB.XYZ(-u.Y, u.X, 0)
        plen = sum(c.Length for c in path)
        R = run.Height / run.ActualRisersNumber
        T = plen / run.ActualTreadsNumber if str(run.StairsRunStyle) != "Straight" else st.ActualTreadDepth
        k = R / T
        sol = _solids(run, opt)
        if not sol:
            notes.append("run %s: no solid" % _id(rid))
            continue
        top = []
        for s_ in sol:
            for p in _pts(s_):
                s, t = _st(p, u, w)
                top.append(p.Z - k * s)
        c = max(top)                                    # nosing line: z = k*s + c
        fpp = _loop_pts(fp)
        ss = [_st(p, u, w)[0] for p in fpp]
        tt = [_st(p, u, w)[1] for p in fpp]
        smin, smax, tmin, tmax = min(ss), max(ss), min(tt), max(tt)
        curved = len(path) > 1 or path[0].GetType().Name != "Line"
        # sloped slab between nosing line + gap and + H, wide enough
        m = _ft(300.0)
        s0, s1, t0 = smin - m, smax + m, tmin - m
        prof = DB.CurveLoop()
        pp = []
        for s, h in ((s0, gap), (s1, gap), (s1, H), (s0, H)):
            pp.append(DB.XYZ(u.X * s + w.X * t0, u.Y * s + w.Y * t0, k * s + c + h))
        for i in range(4):
            prof.Append(DB.Line.CreateBound(pp[i], pp[(i + 1) % 4]))
        ll = List[DB.CurveLoop]()
        ll.Add(prof)
        zone = None
        try:
            slab = DB.GeometryCreationUtilities.CreateExtrusionGeometry(ll, w, (tmax - tmin) + 2 * m)
            zlo = min(k * s for s in ss) + c - _ft(100.0)
            zhi = max(k * s for s in ss) + c + H + _ft(100.0)
            prism = _prism(_inset(fp, gap), zlo, zhi)
            zone = DB.BooleanOperationsUtils.ExecuteBooleanOperation(prism, slab, DB.BooleanOperationsType.Intersect)
        except Exception as ex:
            notes.append("run %s: zone not built (%s)" % (_id(rid), ex))
        if zone is not None and zone.Volume > 1e-9:
            zones.append({"kind": "run", "elem": _id(rid), "solid": zone, "line": ("slope", u, k, c),
                          "tread_ft": T, "s0": smin, "curved": curved})
        W = tmax - tmin
        # floor landings (chiếu tới) in front of the first / beyond the last riser
        if abs(run.BaseElevation) < _ft(1.0):
            lp = _rect_loop(u, w, smin - W + gap, smin - gap, tmin + gap, tmax - gap, base_z)
            zones.append({"kind": "floor_bottom", "elem": _id(rid), "solid": _prism(lp, base_z + gap, base_z + H),
                          "line": ("flat", base_z)})
        if abs(run.TopElevation - st.Height) < _ft(1.0):
            zt = base_z + st.Height
            lp = _rect_loop(u, w, smax + gap, smax + W - gap, tmin + gap, tmax - gap, zt)
            zones.append({"kind": "floor_top", "elem": _id(rid), "solid": _prism(lp, zt + gap, zt + H),
                          "line": ("flat", zt)})
    for lid in st.GetStairsLandings():
        l = d.GetElement(lid)
        try:
            fp = l.GetFootprintBoundary()
        except Exception as ex:
            notes.append("landing %s: footprint not read (%s)" % (_id(lid), ex))
            continue
        sol = _solids(l, opt)
        if not sol:
            notes.append("landing %s: no solid" % _id(lid))
            continue
        top = max(p.Z for s_ in sol for p in _pts(s_))
        try:
            zones.append({"kind": "landing", "elem": _id(lid), "solid": _prism(_inset(fp, gap), top + gap, top + H),
                          "line": ("flat", top)})
        except Exception as ex:
            notes.append("landing %s: zone not built (%s)" % (_id(lid), ex))
    return zones, notes


def _h(line, p):
    if line[0] == "flat":
        return p.Z - line[1]
    _, u, k, c = line
    return p.Z - (k * (p.X * u.X + p.Y * u.Y) + c)


# ---------------------------------------------------------------- measure
def _sources(hostdoc):
    """(doc, transform host<-doc, instance name or None, key) for the host and every loaded link placement."""
    out = [(hostdoc, DB.Transform.Identity, None, "HOST")]
    for li in DB.FilteredElementCollector(hostdoc).OfClass(DB.RevitLinkInstance):
        ld = li.GetLinkDocument()
        if ld is None:
            continue
        out.append((ld, li.GetTotalTransform(), li.Name, _id(li)))
    return out


def _outline(solid):
    bb = solid.GetBoundingBox()
    tf = bb.Transform
    xs, ys, zs = [], [], []
    for x in (bb.Min.X, bb.Max.X):
        for y in (bb.Min.Y, bb.Max.Y):
            for z in (bb.Min.Z, bb.Max.Z):
                q = tf.OfPoint(DB.XYZ(x, y, z))
                xs.append(q.X)
                ys.append(q.Y)
                zs.append(q.Z)
    return DB.Outline(DB.XYZ(min(xs), min(ys), min(zs)), DB.XYZ(max(xs), max(ys), max(zs)))


def measure_zone(zone_host, line, Tp_inv, sources, own_key, own_ids, opt, catf):
    """Lowest clear height in one zone (zone in host coordinates; line in the stair document)."""
    best = None
    clashes = []
    errors = []
    for d, Ts, iname, key in sources:
        try:
            zs = DB.SolidUtils.CreateTransformed(zone_host, Ts.Inverse)
            bbf = DB.BoundingBoxIntersectsFilter(_outline(zs))
            col = (DB.FilteredElementCollector(d).WherePasses(bbf)
                   .WherePasses(catf[0]).WhereElementIsNotElementType().WherePasses(DB.ElementIntersectsSolidFilter(zs)))
            cands = list(col)
            # runs / landings: the solid filter only finds the whole Stairs element (TEST PROJECT 2026-11-28),
            # so take them by bounding box and cut their solids directly
            cands += list(DB.FilteredElementCollector(d).WherePasses(bbf).WherePasses(catf[1]).WhereElementIsNotElementType())
        except Exception as ex:
            errors.append("%s: %s" % (iname or "host", ex))
            continue
        M = Tp_inv.Multiply(Ts)          # source document -> stair document
        for el in cands:
            if key == own_key and _id(el) in own_ids:
                continue
            lo = None
            for s_ in _solids(el, opt):
                try:
                    cut = DB.BooleanOperationsUtils.ExecuteBooleanOperation(s_, zs, DB.BooleanOperationsType.Intersect)
                except Exception as ex:
                    errors.append("%s %s: cut failed (%s)" % (el.Category.Name if el.Category else "?", _id(el), ex))
                    continue
                if cut is None or cut.Volume < 1e-9:
                    continue
                for p in _pts(cut):
                    q = M.OfPoint(p)
                    h = _h(line, q)
                    if lo is None or h < lo[0]:
                        lo = (h, Ts.OfPoint(p))
            if lo is None:
                continue
            info = {"category": el.Category.Name if el.Category else "?", "id": _id(el),
                    "doc": "HOST" if iname is None else d.Title, "link_instance": iname,
                    "type": (d.GetElement(el.GetTypeId()).get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString()
                             if el.GetTypeId() != DB.ElementId.InvalidElementId and d.GetElement(el.GetTypeId()) else None),
                    "clear_mm": _mm(lo[0]), "at_mm": [round(lo[1].X * FT), round(lo[1].Y * FT), round(lo[1].Z * FT)]}
            if lo[0] * FT < CLASH_MM:
                clashes.append(info)
            elif best is None or lo[0] < best[0]:
                best = (lo[0], info)
    return best, clashes, errors


def headroom(hostdoc, only_stairs=None):
    t0 = time.time()
    opt = DB.Options()
    opt.DetailLevel = DB.ViewDetailLevel.Fine
    cats = List[DB.BuiltInCategory]()
    scats = List[DB.BuiltInCategory]()
    for c in CATS:
        (scats if c in ("OST_StairsRuns", "OST_StairsLandings") else cats).Add(getattr(DB.BuiltInCategory, c))
    catf = (DB.ElementMulticategoryFilter(cats), DB.ElementMulticategoryFilter(scats))
    sources = _sources(hostdoc)
    # stair documents with their placements (same order as 01_list_stairs: host, then link documents)
    docs = [(hostdoc, "HOST", [(DB.Transform.Identity, None, "HOST")])]
    seen = {}
    for d, Ts, iname, key in sources[1:]:
        k = d.PathName or d.Title
        if k not in seen:
            seen[k] = (d, d.Title, [])
            docs.append(seen[k])
        seen[k][2].append((Ts, iname, key))
    out = []
    notes = []
    nz = 0
    for d, title, places in docs:
        for st in DB.FilteredElementCollector(d).OfClass(DB.Architecture.Stairs):
            sid = _id(st)
            if only_stairs and sid not in only_stairs:
                continue
            zones, zn = stair_zones(d, st, opt)
            for n in zn:
                notes.append("%s stair %s: %s" % (title, sid, n))
            own_ids = set([sid] + [_id(r) for r in st.GetStairsRuns()] + [_id(l) for l in st.GetStairsLandings()])
            for Tp, iname, key in places:
                Tp_inv = Tp.Inverse
                for z in zones:
                    nz += 1
                    zh = DB.SolidUtils.CreateTransformed(z["solid"], Tp)
                    best, clashes, errors = measure_zone(zh, z["line"], Tp_inv, sources, key, set([z["elem"]]), opt, catf)
                    rec = {"stair_id": sid, "doc": title, "link_instance": iname, "kind": z["kind"], "elem": z["elem"],
                           "clear_mm": best[1]["clear_mm"] if best else None, "by": best[1] if best else None,
                           "clashes": clashes, "errors": errors}
                    if best and z["kind"] == "run":
                        # nearest nosing under the lowest point (1 = first nosing from the bottom of the run)
                        p = Tp_inv.OfPoint(DB.XYZ(best[1]["at_mm"][0] / FT, best[1]["at_mm"][1] / FT, best[1]["at_mm"][2] / FT))
                        u = z["line"][1]
                        s = p.X * u.X + p.Y * u.Y
                        rec["step"] = int(round(max(0.0, s - z["s0"]) / z["tread_ft"])) + 1
                    if z.get("curved"):
                        rec["curved"] = True
                    out.append(rec)
    return {"time_s": round(time.time() - t0, 2), "zones": nz, "records": out, "notes": notes,
            "settings": {"req_mm": REQ_MM, "warn_mm": WARN_MM, "zone_h_mm": ZONE_H_MM, "gap_mm": GAP_MM,
                         "clash_mm": CLASH_MM, "categories": CATS}}


_inp = globals().get("inputs")
if "doc" in globals() and not (isinstance(_inp, dict) and _inp.get("_as_lib")):
    result = headroom(doc, (_inp or {}).get("stairs"))
