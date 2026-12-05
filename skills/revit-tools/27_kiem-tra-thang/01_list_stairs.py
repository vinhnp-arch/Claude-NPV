# -*- coding: utf-8 -*-
"""
27 Kiểm tra thang · 01 Stair lister (READ-ONLY, never changes the model)

Lists every stair in the host model and in every loaded linked model:
name / mark, base / top level, height, risers, actual riser height and tread depth,
runs (width, style, risers), landings (size), railings hosted (type, top-rail height),
the room the stair sits in and the doors of that room (width, height, fire rating, swing).
Units: mm.

Run through the pyRevit agent (engine CPython), run_query:
    script = 'exec(open(r"E:\\AI\\.claude\\skills\\revit-tools\\27_kiem-tra-thang\\01_list_stairs.py", encoding="utf-8").read(), globals())'
    inputs = {"out_path": r"...\\stairs.json"}   # optional: also save the full data as JSON
             {"summary_only": true}              # optional: return only the short table
Gives `result` = {"time_s", "links", "stairs": [...], "warnings": [...]}.

Also usable as a library: 02_check_stairs.py exec's this file with inputs {"_as_lib": True}
and calls collect(doc).

API names were tried on FPT P5_A_Tong (Revit 2027) on 2026-11-27.
Things still `Cần xác nhận lại` are marked in the README.
"""
import json
import time

from pyrevit.api import DB

FT = 304.8  # Revit stores feet; 1 ft = 304.8 mm


def mm(v):
    if v is None:
        return None
    return round(v * FT, 1)


def _eid(e):
    try:
        return e.Id.Value          # Revit 2024+
    except Exception:
        return e.Id.IntegerValue


def _pstr(el, bip):
    """Text of a built-in parameter (display value for non-text), or None."""
    if el is None:
        return None
    try:
        p = el.get_Parameter(bip)
    except Exception:
        return None
    if p is None or not p.HasValue:
        return None
    try:
        if p.StorageType == DB.StorageType.String:
            return p.AsString()
        return p.AsValueString()
    except Exception:
        return None


def _pdouble(el, bip):
    if el is None:
        return None
    try:
        p = el.get_Parameter(bip)
    except Exception:
        return None
    if p is None or not p.HasValue or p.StorageType != DB.StorageType.Double:
        return None
    return p.AsDouble()


def _plookup_double(el, names):
    """First family parameter by name (e.g. office 'Rộng') that holds a length."""
    if el is None:
        return None, None
    for n in names:
        try:
            p = el.LookupParameter(n)
        except Exception:
            p = None
        if p is not None and p.HasValue and p.StorageType == DB.StorageType.Double:
            return n, p.AsDouble()
    return None, None


def _type_of(d, el):
    try:
        tid = el.GetTypeId()
        if tid is None or tid == DB.ElementId.InvalidElementId:
            return None
        return d.GetElement(tid)
    except Exception:
        return None


def _type_name(d, el):
    t = _type_of(d, el)
    if t is None:
        return None
    fam = _pstr(t, DB.BuiltInParameter.SYMBOL_FAMILY_NAME_PARAM) or ""
    nm = _pstr(t, DB.BuiltInParameter.SYMBOL_NAME_PARAM) or ""
    return (fam + " : " + nm) if fam else nm


def _level_name(d, lid):
    if lid is None or lid == DB.ElementId.InvalidElementId:
        return None
    lv = d.GetElement(lid)
    return lv.Name if lv is not None else None


def _loop_pts(loop):
    """CurveLoop -> list of [x_mm, y_mm] (tessellated, closed shape without the repeat)."""
    pts = []
    if loop is None:
        return pts
    for c in loop:
        try:
            tess = list(c.Tessellate())
        except Exception:
            tess = [c.GetEndPoint(0), c.GetEndPoint(1)]
        for p in tess[:-1]:
            pts.append([round(p.X * FT, 1), round(p.Y * FT, 1)])
    return pts


def _loop_z(loop):
    for c in loop:
        return c.GetEndPoint(0).Z
    return None


def _oriented_size(pts):
    """Long × short side of a plan shape, measured along its longest edge (mm)."""
    import math
    n = len(pts)
    if n < 3:
        return None, None
    best = None
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if best is None or L > best[0]:
            best = (L, (b[0] - a[0]) / (L or 1), (b[1] - a[1]) / (L or 1))
    ux, uy = best[1], best[2]
    vx, vy = -uy, ux
    us = []
    vs = []
    for p in pts:
        us.append(p[0] * ux + p[1] * uy)
        vs.append(p[0] * vx + p[1] * vy)
    a = max(us) - min(us)
    b = max(vs) - min(vs)
    return round(max(a, b), 0), round(min(a, b), 0)


def _bbox_mid(el):
    try:
        bb = el.get_BoundingBox(None)
    except Exception:
        bb = None
    if bb is None:
        return None
    return DB.XYZ((bb.Min.X + bb.Max.X) / 2.0, (bb.Min.Y + bb.Max.Y) / 2.0, (bb.Min.Z + bb.Max.Z) / 2.0), bb


def _room_info(room):
    if room is None:
        return None
    return {
        "id": _eid(room),
        "name": _pstr(room, DB.BuiltInParameter.ROOM_NAME),
        "number": _pstr(room, DB.BuiltInParameter.ROOM_NUMBER),
        "level": _level_name(room.Document, room.LevelId),
        "area_m2": round(room.Area * 0.09290304, 2) if room.Area else 0.0,
    }


def _rooms_at(d, el, base_z):
    """Rooms that contain the middle of the element (tried at mid-height, then base + 1 m)."""
    found = []
    mid = _bbox_mid(el)
    if mid is None:
        return found
    p, bb = mid
    tries = [p, DB.XYZ(p.X, p.Y, (base_z if base_z is not None else bb.Min.Z) + 1000.0 / FT),
             DB.XYZ(p.X, p.Y, bb.Max.Z + 300.0 / FT)]
    for q in tries:
        try:
            r = d.GetRoomAtPoint(q)
        except Exception:
            r = None
        if r is not None:
            found.append(r)
            break
    return found


# Doors whose point is this close (plan) to the stair runs + landings are listed. P5: the stair doors
# stand behind the floor landing, 2.0-3.8 m from the flights, and apartment doors can be nearer, so a
# door only counts as a stair-door CANDIDATE when it has a fire rating (user to confirm per stair).
DOOR_SEARCH_MM = 4500.0
STAIR_DOOR_BAND_MM = 500.0


def _door_index(d):
    """List of (x_mm, y_mm, z_ft, door dict) for every door of the document, built once."""
    idx = []
    doors = DB.FilteredElementCollector(d).OfCategory(DB.BuiltInCategory.OST_Doors).WhereElementIsNotElementType()
    for dr in doors:
        if not isinstance(dr, DB.FamilyInstance):
            continue
        loc = dr.Location
        if not isinstance(loc, DB.LocationPoint):
            continue
        p = loc.Point
        try:
            fr = dr.FromRoom
        except Exception:
            fr = None
        try:
            to = dr.ToRoom
        except Exception:
            to = None
        idx.append((p.X * FT, p.Y * FT, p.Z, _door_info(d, dr, fr, to)))
    return idx


def _pt_seg(px, py, ax, ay, bx, by):
    import math
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _pt_in_poly(px, py, pts):
    inside = False
    n = len(pts)
    j = n - 1
    for i in range(n):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-9) + xi):
            inside = not inside
        j = i
    return inside


def dist_to_polys(px, py, polys):
    """Plan distance (mm) from a point to the nearest of several polygons (0 inside)."""
    best = None
    for pts in polys:
        if len(pts) < 3:
            continue
        if _pt_in_poly(px, py, pts):
            return 0.0
        n = len(pts)
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            dd = _pt_seg(px, py, a[0], a[1], b[0], b[1])
            if best is None or dd < best:
                best = dd
    return best


def poly_area(pts):
    s = 0.0
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        s += a[0] * b[1] - b[0] * a[1]
    return abs(s) / 2.0


def _door_info(d, dr, fr, to):
    t = _type_of(d, dr)
    w = _pdouble(dr, DB.BuiltInParameter.DOOR_WIDTH) or _pdouble(t, DB.BuiltInParameter.DOOR_WIDTH) \
        or _pdouble(dr, DB.BuiltInParameter.FAMILY_WIDTH_PARAM) or _pdouble(t, DB.BuiltInParameter.FAMILY_WIDTH_PARAM)
    h = _pdouble(dr, DB.BuiltInParameter.DOOR_HEIGHT) or _pdouble(t, DB.BuiltInParameter.DOOR_HEIGHT) \
        or _pdouble(dr, DB.BuiltInParameter.FAMILY_HEIGHT_PARAM) or _pdouble(t, DB.BuiltInParameter.FAMILY_HEIGHT_PARAM)
    rw = _pdouble(dr, DB.BuiltInParameter.FAMILY_ROUGH_WIDTH_PARAM) or _pdouble(t, DB.BuiltInParameter.FAMILY_ROUGH_WIDTH_PARAM)
    rh = _pdouble(dr, DB.BuiltInParameter.FAMILY_ROUGH_HEIGHT_PARAM) or _pdouble(t, DB.BuiltInParameter.FAMILY_ROUGH_HEIGHT_PARAM)
    fire = _pstr(dr, DB.BuiltInParameter.DOOR_FIRE_RATING) or _pstr(t, DB.BuiltInParameter.DOOR_FIRE_RATING)
    try:
        hand_fl = dr.HandFlipped
        face_fl = dr.FacingFlipped
    except Exception:
        hand_fl = face_fl = None
    return {
        "id": _eid(dr),
        "type": _type_name(d, dr),
        "mark": _pstr(dr, DB.BuiltInParameter.ALL_MODEL_MARK),
        "level": _level_name(d, dr.LevelId),
        "width_mm": mm(w),
        "height_mm": mm(h),
        "rough_width_mm": mm(rw),
        "rough_height_mm": mm(rh),
        "fire_rating": fire,
        "from_room": _pstr(fr, DB.BuiltInParameter.ROOM_NAME) if fr else None,
        "from_room_id": _eid(fr) if fr else None,
        "from_room_m2": round(fr.Area * 0.09290304, 2) if fr else None,
        "to_room": _pstr(to, DB.BuiltInParameter.ROOM_NAME) if to else None,
        "to_room_id": _eid(to) if to else None,
        "to_room_m2": round(to.Area * 0.09290304, 2) if to else None,
        # Revit puts ToRoom on the side the door faces (usually the swing side): `Cần xác nhận lại`
        "swing_into_room": _pstr(to, DB.BuiltInParameter.ROOM_NAME) if to else None,
        "hand_flipped": hand_fl,
        "facing_flipped": face_fl,
    }


def _railing_info(d, rid):
    r = d.GetElement(rid)
    if r is None:
        return None
    t = _type_of(d, r)
    top = None
    try:
        top = t.TopRailHeight
    except Exception:
        top = None
    host = None
    try:
        hid = r.HostId
        if hid is not None and hid != DB.ElementId.InvalidElementId:
            host = hid.Value if hasattr(hid, "Value") else hid.IntegerValue
    except Exception:
        pass
    return {"id": _eid(r), "type": _type_name(d, r), "top_rail_height_mm": mm(top), "host_id": host}


def _host_levels(hostdoc):
    out = []
    for lv in DB.FilteredElementCollector(hostdoc).OfClass(DB.Level):
        out.append((lv.ProjectElevation, lv.Name))
    out.sort()
    return out


def _nearest_level(levels, z):
    if z is None or not levels:
        return None
    best = None
    for e, n in levels:
        dz = abs(e - z)
        if best is None or dz < best[0]:
            best = (dz, n)
    if best[0] * FT <= 50:
        return best[1]
    return "%s %+d mm" % (best[1], int(round((z - [e for e, n in levels if n == best[1]][0]) * FT)))


def _minutes(txt):
    """'EI60' -> 60, 'EIW30' -> 30; 0 if no number."""
    num = ""
    for ch in (txt or ""):
        if ch.isdigit():
            num += ch
        elif num:
            break
    return int(num) if num else 0


def _rail_index(d):
    out = []
    for r in DB.FilteredElementCollector(d).OfClass(DB.Architecture.Railing):
        bb = r.get_BoundingBox(None)
        if bb is None:
            continue
        ri = _railing_info(d, r.Id)
        if ri:
            out.append((bb, ri))
    return out


def _stair_record(d, st, door_idx, rail_idx):
    rec = {"id": _eid(st)}
    rec["type"] = _type_name(d, st)
    rec["mark"] = _pstr(st, DB.BuiltInParameter.ALL_MODEL_MARK)
    rec["comments"] = _pstr(st, DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
    base_lid = st.get_Parameter(DB.BuiltInParameter.STAIRS_BASE_LEVEL_PARAM)
    top_lid = st.get_Parameter(DB.BuiltInParameter.STAIRS_TOP_LEVEL_PARAM)
    rec["base_level"] = _level_name(d, base_lid.AsElementId()) if base_lid else None
    rec["top_level"] = _level_name(d, top_lid.AsElementId()) if top_lid else None
    rec["base_offset_mm"] = mm(_pdouble(st, DB.BuiltInParameter.STAIRS_BASE_OFFSET))
    rec["top_offset_mm"] = mm(_pdouble(st, DB.BuiltInParameter.STAIRS_TOP_OFFSET))
    rec["base_elev_mm"] = mm(st.BaseElevation)
    rec["top_elev_mm"] = mm(st.TopElevation)
    rec["height_mm"] = mm(st.Height)
    rec["risers"] = st.ActualRisersNumber
    rec["treads"] = st.ActualTreadsNumber
    rec["riser_mm"] = round(st.ActualRiserHeight * FT, 2)
    rec["tread_mm"] = round(st.ActualTreadDepth * FT, 2)
    rec["multistorey"] = (st.MultistoryStairsId is not None and st.MultistoryStairsId != DB.ElementId.InvalidElementId)
    rec["stories"] = st.NumberOfStories
    by_comp = True
    try:
        by_comp = DB.Architecture.Stairs.IsByComponent(d, st.Id)
    except Exception:
        pass
    rec["by_component"] = by_comp

    runs = []
    rooms = {}
    for rid in st.GetStairsRuns():
        r = d.GetElement(rid)
        if r is None:
            continue
        path = None
        try:
            path = r.GetStairsPath()
        except Exception:
            pass
        p_start = p_end = None
        p_len = 0.0
        if path is not None:
            cs = list(path)
            if cs:
                a = cs[0].GetEndPoint(0)
                b = cs[-1].GetEndPoint(1)
                p_start = [round(a.X * FT, 1), round(a.Y * FT, 1)]
                p_end = [round(b.X * FT, 1), round(b.Y * FT, 1)]
            for c in cs:
                p_len += c.Length * FT
        foot = None
        try:
            foot = r.GetFootprintBoundary()
        except Exception:
            pass
        fpts = _loop_pts(foot)
        # sketched runs report ActualRunWidth = 0: estimate width = footprint area / path length
        w_est = None
        if p_len > 0 and len(fpts) >= 3:
            w_est = round(poly_area(fpts) / p_len, 0)
        run_rec = {
            "id": _eid(r),
            "width_mm": mm(r.ActualRunWidth),
            "style": str(r.StairsRunStyle),
            "risers": r.ActualRisersNumber,
            "treads": r.ActualTreadsNumber,
            "base_rel_mm": mm(r.BaseElevation),
            "top_rel_mm": mm(r.TopElevation),
            "height_mm": mm(r.Height),
            "path_start": p_start,
            "path_end": p_end,
            "path_len_mm": round(p_len, 0),
            "width_est_mm": w_est,
            "footprint": fpts,
        }
        if r.ActualTreadsNumber and p_len > 0:
            run_rec["tread_est_mm"] = round(p_len / r.ActualTreadsNumber, 1)
        # per-run tread / riser can differ from the stair (sketched runs)
        if r.ActualRisersNumber:
            run_rec["riser_mm"] = round(r.Height * FT / r.ActualRisersNumber, 2)
        runs.append(run_rec)
        for rm in _rooms_at(d, r, st.BaseElevation):
            rooms[_eid(rm)] = rm
    rec["runs"] = runs

    lands = []
    for lid in st.GetStairsLandings():
        l = d.GetElement(lid)
        if l is None:
            continue
        foot = None
        try:
            foot = l.GetFootprintBoundary()
        except Exception:
            pass
        pts = _loop_pts(foot)
        a, b = _oriented_size(pts)
        lands.append({
            "id": _eid(l),
            "length_mm": a,
            "width_mm": b,
            "base_rel_mm": mm(l.BaseElevation),
            "thickness_mm": mm(l.Thickness),
            "automatic": l.IsAutomaticLanding,
            "footprint": pts,
        })
        for rm in _rooms_at(d, l, st.BaseElevation):
            rooms[_eid(rm)] = rm
    rec["landings"] = lands

    rails = []
    seen = set()
    try:
        for rid in st.GetAssociatedRailings():
            ri = _railing_info(d, rid)
            if ri:
                rails.append(ri)
                seen.add(ri["id"])
    except Exception:
        pass
    rec["railings"] = rails

    # railings whose host is the stair / one of its runs or landings also count as hosted
    # (P5: GetAssociatedRailings() misses some of them)
    own = set([rec["id"]])
    for r in runs:
        own.add(r["id"])
    for rid in st.GetStairsLandings():
        own.add(rid.Value if hasattr(rid, "Value") else rid.IntegerValue)
    for rbb, ri in rail_idx:
        if ri["id"] not in seen and ri["host_id"] in own:
            rails.append(ri)
            seen.add(ri["id"])

    # railings standing on / beside the stair but not hosted by it
    sbb = st.get_BoundingBox(None)
    near = []
    if sbb is not None:
        pad = 300.0 / FT
        for rbb, ri in rail_idx:
            if ri["id"] in seen:
                continue
            if rbb.Max.X < sbb.Min.X - pad or rbb.Min.X > sbb.Max.X + pad:
                continue
            if rbb.Max.Y < sbb.Min.Y - pad or rbb.Min.Y > sbb.Max.Y + pad:
                continue
            if rbb.Max.Z < sbb.Min.Z or rbb.Min.Z > sbb.Max.Z + 1500.0 / FT:
                continue
            near.append(ri)
    rec["railings_nearby"] = near

    # room(s) Revit finds around the stair, as modelled (P5: stair rooms not modelled, rooms leak)
    rec["rooms"] = []
    for rid, rm in rooms.items():
        rec["rooms"].append(_room_info(rm))

    # doors near the stair outline, on a height between stair base - 300 and top + 300
    polys = []
    for r in runs:
        polys.append(r["footprint"])
    for l in lands:
        polys.append(l["footprint"])
    z0 = st.BaseElevation - 300.0 / FT
    z1 = st.TopElevation + 300.0 / FT
    doors = []
    for x, y, z, info in door_idx:
        if z < z0 or z > z1:
            continue
        dd = dist_to_polys(x, y, polys)
        if dd is None or dd > DOOR_SEARCH_MM:
            continue
        di = dict(info)
        di["dist_mm"] = round(dd, 0)
        di["candidate"] = bool(di.get("fire_rating"))
        di["at"] = "base" if abs(z - st.BaseElevation) * FT <= 600 else ("top" if abs(z - st.TopElevation) * FT <= 600 else "between")
        doors.append(di)
    doors.sort(key=lambda q: q["dist_mm"])
    # stair door pick (trained on P5, `Cần xác nhận lại` per project): on each level of the stair
    # (base / top / between), the nearest fire-rated door, plus any fire-rated door within 500 mm of it
    # that is rated at least as high (P5 ST06: an EI30 apartment door 20 mm behind the EI60 stair door)
    nearest = {}
    for dd in doors:
        if dd["candidate"] and dd["at"] not in nearest:
            nearest[dd["at"]] = (dd["dist_mm"], _minutes(dd["fire_rating"]))
    for dd in doors:
        nd = nearest.get(dd["at"])
        dd["stair_door"] = bool(dd["candidate"] and nd is not None and dd["dist_mm"] <= nd[0] + STAIR_DOOR_BAND_MM
                                and _minutes(dd["fire_rating"]) >= nd[1])
    rec["doors"] = doors
    return rec


def collect(hostdoc):
    t0 = time.time()
    warnings = []
    levels = _host_levels(hostdoc)
    sources = [(None, hostdoc)]
    instances = {}
    links = []
    for li in DB.FilteredElementCollector(hostdoc).OfClass(DB.RevitLinkInstance):
        ld = li.GetLinkDocument()
        nm = li.Name
        if ld is None:
            links.append({"instance": nm, "loaded": False})
            continue
        key = ld.PathName or ld.Title
        if key not in instances:
            instances[key] = []
            sources.append((key, ld))
        instances[key].append(li)
        links.append({"instance": nm, "loaded": True, "doc": ld.Title})

    stairs = []
    for key, d in sources:
        coll = list(DB.FilteredElementCollector(d).OfClass(DB.Architecture.Stairs))
        if not coll:
            continue
        t1 = time.time()
        door_idx = _door_index(d)
        rail_idx = _rail_index(d)
        insts = instances.get(key, [None])
        for st in coll:
            try:
                rec = _stair_record(d, st, door_idx, rail_idx)
            except Exception as ex:
                warnings.append("stair %s in %s: %s" % (_eid(st), d.Title, ex))
                continue
            rec["source"] = "HOST" if key is None else d.Title
            # where each copy of the link puts this stair in the host
            mid = _bbox_mid(st)
            sbb = mid[1] if mid else None
            placed = []
            for li in insts:
                tf = None
                if li is None:
                    z0 = st.BaseElevation
                    z1 = st.TopElevation
                    lname = None
                else:
                    tf = li.GetTotalTransform()
                    x = mid[0].X if mid else 0.0
                    y = mid[0].Y if mid else 0.0
                    # BaseElevation is relative to the link's elevation base: use the base level's
                    # ProjectElevation + base offset instead, then move by the link transform.
                    bl = st.get_Parameter(DB.BuiltInParameter.STAIRS_BASE_LEVEL_PARAM)
                    blv = d.GetElement(bl.AsElementId()) if bl else None
                    zb = (blv.ProjectElevation if blv else 0.0) + (_pdouble(st, DB.BuiltInParameter.STAIRS_BASE_OFFSET) or 0.0)
                    z0 = tf.OfPoint(DB.XYZ(x, y, zb)).Z
                    z1 = z0 + st.Height
                    lname = li.Name
                # plan box of this copy in host coordinates (mm), to group stairs into shafts
                hb = None
                if sbb is not None:
                    xs = []
                    ys = []
                    for cx in (sbb.Min.X, sbb.Max.X):
                        for cy in (sbb.Min.Y, sbb.Max.Y):
                            q = DB.XYZ(cx, cy, 0.0)
                            if tf is not None:
                                q = tf.OfPoint(q)
                            xs.append(q.X * FT)
                            ys.append(q.Y * FT)
                    hb = [round(min(xs)), round(min(ys)), round(max(xs)), round(max(ys))]
                placed.append({"link_instance": lname,
                               "host_base_level": _nearest_level(levels, z0),
                               "host_top_level": _nearest_level(levels, z1),
                               "host_z0_mm": round(z0 * FT), "host_z1_mm": round(z1 * FT),
                               "host_box": hb})
            rec["placed"] = placed
            stairs.append(rec)
        warnings.append("%s: %d stairs read in %.1f s" % (d.Title, len(coll), time.time() - t1))
    shafts = group_shafts(stairs)
    name_shafts(hostdoc, shafts, warnings)
    return {"time_s": round(time.time() - t0, 2), "host": hostdoc.Title, "links": links,
            "stairs": stairs, "shafts": shafts, "warnings": warnings}


def _overlap(a, b):
    ix = min(a[2], b[2]) - max(a[0], b[0])
    iy = min(a[3], b[3]) - max(a[1], b[1])
    if ix <= 0 or iy <= 0:
        return 0.0
    aa = (a[2] - a[0]) * (a[3] - a[1])
    ab = (b[2] - b[0]) * (b[3] - b[1])
    return ix * iy / float(min(aa, ab) or 1)


def group_shafts(stairs):
    """Stack the storey stairs (every placed copy) into vertical shafts by plan overlap (≥ 30 %).
    Shaft names S01, S02 … are made here (from west to east, then south to north) only to talk about
    them; the office stair marks (ST1 …) are not in the model (Mark empty on P5)."""
    items = []
    for s in stairs:
        for p in s["placed"]:
            if p["host_box"]:
                items.append((s, p))
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if _overlap(items[i][1]["host_box"], items[j][1]["host_box"]) >= 0.3:
                parent[find(i)] = find(j)
    groups = {}
    for i in range(len(items)):
        groups.setdefault(find(i), []).append(items[i])
    out = []
    for g in groups.values():
        g.sort(key=lambda it: it[1]["host_z0_mm"])
        box = [min(it[1]["host_box"][0] for it in g), min(it[1]["host_box"][1] for it in g),
               max(it[1]["host_box"][2] for it in g), max(it[1]["host_box"][3] for it in g)]
        members = []
        overl = []
        for k, (s, p) in enumerate(g):
            members.append({"stair_id": s["id"], "source": s["source"], "link_instance": p["link_instance"],
                            "base": p["host_base_level"], "top": p["host_top_level"],
                            "z0_mm": p["host_z0_mm"], "z1_mm": p["host_z1_mm"]})
            if k and p["host_z0_mm"] < g[k - 1][1]["host_z1_mm"] - 100:
                overl.append("%s / %s overlap in height" % (g[k - 1][0]["id"], s["id"]))
        out.append({"box": box, "members": members, "from": members[0]["base"], "to": members[-1]["top"],
                    "height_overlaps": overl})
    out.sort(key=lambda sh: (round(sh["box"][0] / 5000.0), sh["box"][1]))
    for i, sh in enumerate(out):
        sh["name"] = "X%02d" % (i + 1)   # X = no office name found (see name_shafts)
        sh["office_name"] = None
    return out


# Office stair names come from the host's stair plan views, e.g. "ST01_MẶT BẰNG THANG BỘ HẦM 3_PC"
# (P5, sheets "CHI TIẾT THANG BỘ STxx"). Code = text before the first "_". `Cần xác nhận lại` per project.
import re as _re
VIEW_NAME_CODE = _re.compile(r"^(STH?\d+[A-Z]?)_", _re.I)
NAME_MIN_COVER = 0.6     # share of the shaft's plan box that a view crop must cover
NAME_LEVEL_TOL_MM = 600  # view level may sit this far below / above the shaft's height range


def name_shafts(hostdoc, shafts, warnings):
    crops = []
    for v in DB.FilteredElementCollector(hostdoc).OfClass(DB.ViewPlan):
        if v.IsTemplate:
            continue
        m = VIEW_NAME_CODE.match(v.Name or "")
        if not m:
            continue
        try:
            lv = v.GenLevel
            cb = v.CropBox
        except Exception:
            continue
        if lv is None or cb is None:
            continue
        t = cb.Transform
        p0 = t.OfPoint(cb.Min)
        p1 = t.OfPoint(cb.Max)
        box = [min(p0.X, p1.X) * FT, min(p0.Y, p1.Y) * FT, max(p0.X, p1.X) * FT, max(p0.Y, p1.Y) * FT]
        crops.append((m.group(1).upper(), lv.ProjectElevation * FT, box, v.Name))
    if not crops:
        warnings.append("No stair plan views named like 'ST01_...': shafts keep X-labels")
        return
    for sh in shafts:
        z0 = sh["members"][0]["z0_mm"] - NAME_LEVEL_TOL_MM
        z1 = sh["members"][-1]["z1_mm"] + NAME_LEVEL_TOL_MM
        b = sh["box"]
        area = float((b[2] - b[0]) * (b[3] - b[1])) or 1.0
        best = {}
        for code, ez, cbx, vname in crops:
            if ez < z0 or ez > z1:
                continue
            ix = min(b[2], cbx[2]) - max(b[0], cbx[0])
            iy = min(b[3], cbx[3]) - max(b[1], cbx[1])
            if ix <= 0 or iy <= 0:
                continue
            cover = ix * iy / area
            if cover > best.get(code, (0, None))[0]:
                best[code] = (cover, vname)
        pick = None
        for code, (cover, vname) in best.items():
            if cover >= NAME_MIN_COVER and (pick is None or cover > pick[1]):
                pick = (code, cover, vname)
        if pick:
            sh["office_name"] = pick[0]
            sh["name_from_view"] = pick[2]
            sh["name"] = pick[0]
    seen = {}
    for sh in shafts:
        if sh["office_name"]:
            seen.setdefault(sh["office_name"], []).append(sh)
    for code, lst in seen.items():
        if len(lst) > 1:
            warnings.append("Office name %s matched %d shafts: %s" % (code, len(lst), ", ".join("X-box %s" % s["box"] for s in lst)))


def summary_rows(data):
    rows = []
    for s in data["stairs"]:
        widths = []
        styles = []
        for r in s["runs"]:
            widths.append(r["width_mm"] if r["width_mm"] else "~%s" % r.get("width_est_mm"))
            if r["style"] not in styles:
                styles.append(r["style"])
        rails = []
        for r in s["railings"]:
            t = "%s (%s)" % (r["type"], r["top_rail_height_mm"])
            if t not in rails:
                rails.append(t)
        lands = []
        for l in s["landings"]:
            lands.append("%sx%s" % (l["length_mm"], l["width_mm"]))
        rooms = []
        for r in s["rooms"]:
            rooms.append("%s %s" % (r["name"], r["level"]))
        doors = []
        n_other = 0
        for dd in s["doors"]:
            if not dd.get("stair_door"):
                n_other += 1
                continue
            doors.append("%s %s %sx%s %s d=%s %s|%s" % (dd["at"], dd["mark"] or dd["id"], dd["width_mm"], dd["height_mm"],
                                                     dd["fire_rating"] or "-", dd["dist_mm"], dd["from_room"], dd["to_room"]))
        near = []
        for r in s.get("railings_nearby", []):
            t = "%s (%s)" % (r["type"], r["top_rail_height_mm"])
            if t not in near:
                near.append(t)
        lv = []
        for p in s["placed"]:
            lv.append("%s→%s" % (p["host_base_level"], p["host_top_level"]))
        rows.append({
            "source": s["source"], "id": s["id"], "mark": s["mark"], "type": s["type"],
            "levels_link": "%s→%s" % (s["base_level"], s["top_level"]),
            "levels_host": lv,
            "height": s["height_mm"], "risers": s["risers"], "riser": s["riser_mm"], "tread": s["tread_mm"],
            "run_widths": widths, "styles": styles, "landings": lands, "railings": rails,
            "railings_nearby": near, "rooms": rooms, "doors": doors, "other_doors_near": n_other,
        })
    return rows


def shaft_rows(data):
    rows = []
    for sh in data.get("shafts", []):
        seq = []
        for m in sh["members"]:
            seq.append("%s→%s [%s %s]" % (m["base"], m["top"], m["source"].replace("FPT P5_A_", ""), m["stair_id"]))
        rows.append({"shaft": sh["name"], "box_mm": sh["box"], "from": sh["from"], "to": sh["to"],
                     "n": len(sh["members"]), "stairs": seq, "height_overlaps": sh["height_overlaps"]})
    return rows


_inp = globals().get("inputs") or {}
if not _inp.get("_as_lib"):
    _data = collect(doc)
    _out = _inp.get("out_path")
    if _out:
        import os
        _dir = os.path.dirname(_out)
        if _dir and not os.path.isdir(_dir):
            os.makedirs(_dir)
        with open(_out, "w", encoding="utf-8") as f:
            json.dump(_data, f, ensure_ascii=False, indent=1)
    if _inp.get("summary_only"):
        _unl = []
        for _l in _data["links"]:
            if not _l["loaded"]:
                _unl.append(_l["instance"])
        result = {"time_s": _data["time_s"], "shafts": shaft_rows(_data), "rows": summary_rows(_data),
                  "warnings": _data["warnings"], "links_unloaded": _unl}
        if _inp.get("shafts_only"):
            result.pop("rows")
    else:
        result = _data
