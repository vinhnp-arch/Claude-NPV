# -*- coding: utf-8 -*-
"""
Dien tich can ho  (apartment Areas found from rooms + doors) - shared logic
==========================================================================
Used by:
  - agent runs through  revit-tools/16_dien-tich-can-ho/01_dien_tich_can_ho.py  (CPython 3)
  - the pyRevit button (later, after the window sketch is agreed)
so keep it Python 2/3 compatible (no f-strings).

What it does, for ONE level:
  1. Finds every space (rolled back): link types made Room Bounding and NewRooms2 fill the
     empty spaces with temporary rooms; existing rooms keep their names. Nothing stays.
  2. Groups the spaces into apartments (pure Python, `group()`):
       * corridor = a space with >= 2 entrance doors (P5: "cua khoa thong minh", DW05);
       * from any space, follow its doors to the next spaces, never into a corridor;
       * spaces split only by a Room Separation Line belong together (open kitchen ...),
         except spaces with their own way out (steel / fire door, or a door to a corridor):
         those are technical rooms / the core;
       * a group with an entrance door = one apartment.
  3. Outline per apartment = its rooms at the wall FINISH face, joined across the internal
     walls (grow by gap_mm, join, shrink back with square corners). Holes >= min_hole_m2
     (shafts) are kept.
     Measured on P5 TANG 7: the hand-drawn Rentable outline sits on the finish face (80 %).
  4. Builds (only when preview_only is False): a NEW area plan (scheme `scheme`) with Area
     Boundary Lines + one Area per apartment. Name / Number / Comments are copied from an
     old hand-drawn Area at the same spot (auto-found plan, `copy_from`), else numbered
     01, 02 ... in reading order. Optional detail: area tags, room name + m2 texts, room
     outlines as detail lines.

MODIFIES THE MODEL only in run(..., preview_only=False): one new area plan view and what
is drawn in it, inside one TransactionGroup "AV Dien tich can ho" (one Ctrl+Z). Never
changes existing views, rooms, areas or walls.
"""
import math
import time
import json
import unicodedata

try:
    from pyrevit.api import DB
except ImportError:
    try:
        from pyrevit import DB
    except ImportError:          # offline tests of the pure-Python parts
        DB = None

import av_keyplan as kp          # solid helpers: _prism, _band, union_all, solid_loops, ...

FT = 304.8
FT2 = 0.09290304
VERSION = "0.5"   # 0.4: names of spaces, doors, thin walls and finish floors from linked models too
#                   0.5: finishing from the colleague's Acvn.BDT (tags outside + leader, colours, legend,
#                        schedule, BDT_ parameters), its WC / glass rules as options, Update, pick-to-fix

DEFAULTS = {
    "level": u"",                 # level name or id; "" = level of the active view
    "phase": u"",                 # phase name; "" = last phase
    # Areas and their boundary lines belong to level + AREA SCHEME (not to a view), so the
    # tool works in its own scheme, never on top of hand-drawn ones. Revit's API cannot make
    # a scheme: the first run copies `scheme_from` and renames the copy.
    # one scheme per kind of area (the user uses 3; thong thuy first)
    "scheme": u"AV_DT THONG THUY",
    "source": u"floors",          # "floors": trace FA_FF_ finish floors (rooms as backup); "rooms": v0.2
    "floor_prefix": u"FA_FF",
    # room computation height used while finding spaces (rolled back): just above walls set
    # 35-50 mm up (P5), well below low walls / parapets (1200 mm split rooms apart: tested)
    "calc_height_mm": 100.0,
    "thin_band_mm": 400.0,        # next to glazing / cladding the floor edge wins up to this deep
    "scheme_from": u"Rentable",
    "copy_from": u"auto",         # "auto" | area plan name (any other scheme) | "" (= auto-number)
    "view_name": u"",             # "" = MẶT BẰNG DIỆN TÍCH THÔNG THỦY CĂN HỘ <LEVEL>
    "preview_only": False,        # True = read only: find + outline, report, change nothing
    "area_tags": True,            # area tag per apartment (default area tag type)
    "room_labels": False,         # text per room: name + m2 (unnamed spaces: m2 only)
    "room_lines": False,          # room outlines as detail lines
    "text_type": u"",             # text type name for room labels; "" = model default
    "line_style": u"<Thin Lines>",
    "gap_mm": 150.0,              # closes internal walls up to 2 x gap thick
    "min_hole_m2": 1.0,           # holes left by the joining kept only if this big
    "cut_shafts": True,           # cut out Shaft Openings (host + links) that overlap an apartment
    "shaft_wall_mm": 250.0,       # ... together with their walls, up to the faces of the rooms
    "shaft_open_mm": 110.0,       # stubs thinner than 2 x this reaching into nearby walls are dropped
    # THONG THUY (user 2026-10-29): finish face to finish face of the apartment's bounding walls;
    # internal partitions count; technical boxes with their walls and structural elements don't
    "logia_walls_out": True,      # wall between a logia and an indoor room = outer wall: left out
    "logia_thin_mm": 45.0,        # ... unless thinner than 2 x this (glazing stays in)
    "logia_names": [u"logia", u"lo gia", u"ban cong", u"balcon"],
    "bridge_mm": 100.0,           # width of the link through a logia door when the logia is cut off
    "bridge_into_mm": 60.0,       # the link reaches this far into each room (P4 logia ended 30 mm short of the wall)
    "bridge_all_doors": True,     # same link through any inside door when a structural wall splits the apartment (P4)
    "cut_structs": True,          # columns + structural walls (links, or host walls marked structural)
    "struct_finish_mm": 50.0,     # plaster around them, up to the room faces
    "struct_open_mm": 30.0,
    "entry_family": [u"khoa thong minh"],    # door family words (accents ignored) = entrance
    "entry_type": [u"dw05"],                 # door type name starts = entrance
    # other projects' entrances, tried in order ONLY when no door of the level matches the words
    # above (so P5 stays as it was): P4 = DW04_1000X2200 (user 2026-10-31)
    "entry_fallbacks": [{"name": u"P4", "entry_family": [], "entry_type": [u"dw04"]}],
    "corridor_min_entries": 2,
    "lang": "en",
    # ---- finishing, ported from the colleague's Acvn.BDT (user 2026-11-19): see av_dien_tich_hoan_thien
    "tag_outside": True,          # area tag outside the apartment, straight leader into it (like DO DT)
    "tag_type": u"",              # "" = the tag type most used on the hand plan, else M_Area Tag 2
    "tag_gap_mm": 8.0,            # paper mm: apartment edge -> tag box (measured on P5 T7 by Acvn.BDT)
    "tag_into_mm": 9.0,           # paper mm: leader end inside the apartment
    "colours": True,              # colour scheme on the plan (+ legend), pastel colours
    "colour_by": u"name",         # "name" (same type of apartment, same colour) | "number" (each its own)
    "colour_scheme": u"AV_DT THONG THUY",
    "legend": True,
    "schedule": True,             # area schedule of the scheme: STT / TẦNG / MÃ CĂN / TÊN / DIỆN TÍCH / TỔNG CỘNG
    "schedule_name": u"BẢNG THỐNG KÊ DIỆN TÍCH THÔNG THỦY",
    "bdt_params": True,           # BDT_DienTich / BDT_GhiChu / BDT_STT (same GUIDs as Acvn.BDT)
    # ---- Acvn.BDT measuring rules, OFF by default (user 2026-11-19: "as options, off")
    "wc_raw": False,              # WC: from the RAW wall face, minus wc_raw_mm (BDT CAD QC-03)
    "wc_raw_mm": 25.0,
    "wc_names": [u"wc", u"ve sinh", u"toilet"],
    "wc_fixtures": [u"xi", u"bet", u"toilet", u"bon cau", u"tieu", u"urinal", u"vach tam", u"vach kinh tam",
                    u"bon tam", u"shower", u"sen tam", u"bath"],
    "wc_fixtures_not": [u"logia", u"voi rua"],
    "glass_mullion": False,       # curtain walls: measured from the inner face of the mullions (QC-12)
    "glass_depth_mm": 400.0,      # ... a strip this deep from that face is added from the room
    # ---- pick-to-fix and Update
    "overrides": [],              # [{"pts": [[x, y] mm, ...]}]: these spaces form one apartment (later wins)
    "update": False,              # True: redraw the tool's existing plan of the level in place
}

TXT = {
    "no_level":      (u"Level not found: {0}", u"Không tìm thấy cao độ: {0}"),
    "no_scheme":     (u"Area scheme not found: {0}", u"Không tìm thấy area scheme: {0}"),
    "entry_used":    (u"No door matches the entrance words; used the {0} entrance ({1})",
                      u"Không có cửa khớp từ khóa cửa vào; dùng cửa vào của {0} ({1})"),
    "no_apts":       (u"No apartment found: no door matches the entrance words {0}",
                      u"Không tìm thấy căn hộ: không có cửa nào khớp từ khóa cửa vào {0}"),
    "two_entries":   (u"{0}: {1} entrance doors (dual key?)", u"{0}: {1} cửa vào (dual key?)"),
    "pieces":        (u"{0}: outline in {1} pieces, Area placed in the largest", u"{0}: đường bo {1} mảnh, Area đặt ở mảnh lớn nhất"),
    "outline_fail":  (u"{0}: outline failed ({1}), skipped", u"{0}: không dựng được đường bo ({1}), bỏ qua"),
    "area_fail":     (u"{0}: Area not enclosed, check the boundary", u"{0}: Area không khép kín, kiểm tra đường bo"),
    "rooms_left":    (u"{0} spaces belong to no apartment (corridor, core, technical)",
                      u"{0} không gian không thuộc căn hộ nào (hành lang, lõi, kỹ thuật)"),
    "copied":        (u"Codes copied from area plan: {0}", u"Mã căn lấy từ area plan: {0}"),
    "auto_num":      (u"{0} apartments numbered automatically", u"{0} căn đánh số tự động"),
    "no_text":       (u"No text type '{0}', model default used", u"Không có kiểu chữ '{0}', dùng kiểu mặc định"),
    "scheme_made":   (u"Area scheme '{0}' made (copy of '{1}')", u"Đã tạo area scheme '{0}' (bản sao '{1}')"),
    "no_floors":     (u"No finish floors '{0}…' on this level: rooms used instead",
                      u"Không có sàn hoàn thiện '{0}…' ở tầng này: dùng phòng thay thế"),
    "level_done":    (u"{0} already has Areas in scheme '{1}' (plans: {2}). Delete them or the plan first, "
                      u"or set another scheme.",
                      u"{0} đã có Area trong scheme '{1}' (mặt bằng: {2}). Xóa chúng hoặc mặt bằng trước, "
                      u"hoặc chọn scheme khác."),
    "no_plan":       (u"{0} has no plan in scheme '{1}' to update: make it first",
                      u"{0} chưa có mặt bằng trong scheme '{1}' để cập nhật: tạo trước"),
    "area_left":     (u"Area {0} no longer matches an apartment: kept (delete it with Delete if not needed)",
                      u"Area {0} không còn khớp căn nào: giữ lại (xoá bằng nút Xoá nếu không cần)"),
    "fixed":         (u"{0} apartment(s) set by Pick-to-fix", u"{0} căn theo Sửa căn (pick)"),
    "wc_rule":       (u"WC from the raw wall face − {0} mm: {1} room(s)", u"WC đo từ mặt thô − {0} mm: {1} phòng"),
    "glass_rule":    (u"Curtain walls from the inner mullion face: {0}", u"Vách kính đo từ mặt trong đố: {0}"),
}


def T(lang, key, *args):
    t = TXT.get(key, (key, key))
    s = t[1] if lang == "vi" else t[0]
    return s.format(*args) if args else s


def fail(msg):
    raise Exception(msg)


def plain(s):
    """Lower case, no accents (đ -> d)."""
    s = unicodedata.normalize("NFD", s or u"").replace(u"đ", u"d").replace(u"Đ", u"D")
    out = []
    for c in s:
        if unicodedata.category(c) != "Mn":
            out.append(c)
    return u"".join(out).lower()


# ===========================================================================
# 1. Pure Python: grouping (testable offline with the scan JSON)
# ===========================================================================
def is_entry(door, o):
    f = plain(door["fam"])
    t = plain(door["type"])
    for w in o["entry_family"]:
        if plain(w) in f:
            return True
    for w in o["entry_type"]:
        if t.startswith(plain(w)):
            return True
    return False


def is_steel(door):
    f = plain(door["fam"])
    t = plain(door["type"])
    last = t.split(u"_")[-1]
    return u"_st_" in f or last.startswith(u"ei")


def group(rooms, doors, o):
    """rooms: {key: {"name", "m2", "pt", "loops", "seps"}}; doors: [{"fam", "type", "a", "b"}].
    Returns {"apts": [{"rooms": [keys], "entries": [door ids]}], "corridors": [keys],
             "left": [keys]}."""
    cnt = {}
    for d in doors:
        if is_entry(d, o):
            for k in (d["a"], d["b"]):
                if k:
                    cnt[k] = cnt.get(k, 0) + 1
    corr = set()
    for k, v in cnt.items():
        if v >= o["corridor_min_entries"] and k in rooms:
            corr.add(k)
    adj = {}
    for k in rooms:
        adj[k] = set()
    for d in doors:
        a, b = d["a"], d["b"]
        if a and b and a != b and a in rooms and b in rooms and a not in corr and b not in corr:
            adj[a].add(b)
            adj[b].add(a)
    own_exit = set()
    for d in doors:
        if is_entry(d, o):
            continue
        a, b = d["a"], d["b"]
        for x, y in ((a, b), (b, a)):
            if x in rooms and (is_steel(d) or y is None or y in corr or y not in rooms):
                own_exit.add(x)
    by_sep = {}
    for k, v in rooms.items():
        for s in v.get("seps", []):
            by_sep.setdefault(s, []).append(k)
    for s, ks in by_sep.items():
        ks2 = []
        for k in ks:
            if k not in corr and k not in own_exit:
                ks2.append(k)
        for i in range(len(ks2)):
            for j in range(i + 1, len(ks2)):
                adj[ks2[i]].add(ks2[j])
                adj[ks2[j]].add(ks2[i])
    comp, comps = {}, []
    for k in sorted(rooms.keys()):
        if k in corr or k in comp:
            continue
        stack, cur = [k], []
        comp[k] = len(comps)
        while stack:
            u = stack.pop()
            cur.append(u)
            for v in adj[u]:
                if v not in comp:
                    comp[v] = len(comps)
                    stack.append(v)
        comps.append(cur)
    entries = {}
    for d in doors:
        if is_entry(d, o):
            for k in (d["a"], d["b"]):
                if k and k in comp:
                    entries.setdefault(comp[k], []).append(d["id"])
    apts, left = [], []
    for i, c in enumerate(comps):
        if i in entries:
            apts.append({"rooms": c, "entries": sorted(set(entries[i]), key=str)})
        else:
            left.extend(c)
    return {"apts": apts, "corridors": sorted(corr), "left": left}


def is_glass_door(d):
    f = plain(d["fam"])
    return u"_ag_" in f or f.startswith(u"d1_ag") or f.startswith(u"d2_ag") or f.startswith(u"d2ag")


def is_logia_name(s, o):
    """Logia / Lo gia / Ban cong / Balcony in a room name or a floor type name (accents ignored)."""
    n = plain(s)
    for w in o.get("logia_names", [u"logia", u"lo gia", u"ban cong", u"balcon"]):
        w = plain(w)
        if w and w in n:
            return True
    return False


def logia_keys(rooms, doors, o, floors=None):
    """Logia spaces (user 2026-10-29: by floor type or room name, no more guessing from doors):
    the room name says Logia / Ban cong / Balcony, or most of its finish floor is a floor type
    whose name says so (P5: FA_FF_..._Logia, _Logia 2; many P5 logias are unnamed rooms)."""
    # a room WITH finish floors is judged by its floors only: P5 room names are unreliable
    # (.06: its 25 m2 living area is named "Logia"); the name decides only without floors
    out = set()
    share = {}
    for f in floors or []:
        k = f.get("room")
        if not k:
            continue
        s = share.setdefault(k, [0.0, 0.0])
        s[1] += f["m2"]
        if is_logia_name(f["type"], o):
            s[0] += f["m2"]
    for k, r in rooms.items():
        lg, tot = share.get(k, (0.0, 0.0))
        if tot > 0:
            if lg >= 0.5 * tot:
                out.add(k)
        elif is_logia_name(r.get("name"), o):
            out.add(k)
    return out


# ---------------------------------------------------------------------------
# Thong thuy from FINISH FLOORS (user 2026-10-29): the hand plan "DO DT TANG DH" traces the
# FA_FF_ finish floors (98 % of its lines); hand area = the apartment's floors + its partitions
# ---------------------------------------------------------------------------
def _tname(t):
    """Type name. ElementType.Name throws in IronPython (pyRevit button), so read the
    parameter first (P4 test 2026-10-31: every finish floor was skipped)."""
    try:
        p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
        if p is not None and p.AsString():
            return p.AsString()
    except Exception:
        pass
    try:
        return DB.Element.Name.GetValue(t)
    except Exception:
        return t.Name


def finish_floors(doc, level, prefix=u"FA_FF", tol_mm=300.0):
    """Host floors whose type starts with `prefix` and whose top lies within tol_mm of the level
    -> [{"id", "type", "m2", "loops" (outer first, mm), "pt" (a point inside, mm)}]."""
    out = []
    z = level.Elevation
    srcs = [(doc, None, u"", None)]
    for li, ld, tr, ids in link_sources(doc, level):      # finishes in links too (P4)
        srcs.append((ld, tr, u"%d:" % iv(li.Id), ids))
    for d, tr, pre, ids in srcs:
        out.extend(_finish_floors_of(d, tr, pre, ids, z, prefix, tol_mm))
    return out


def _finish_floors_of(doc, tr, pre, ids, z, prefix, tol_mm):
    """finish_floors() for one document; tr = link -> host transform (None = open model);
    ids = link level ids allowed (links only); the floor id is 'link id:floor id' for links."""
    out = []
    for f in DB.FilteredElementCollector(doc).OfClass(DB.Floor):
        try:
            tn = _tname(f.FloorType)
            if not tn.startswith(prefix):
                continue
            bb = f.get_BoundingBox(None)
            if bb is None:
                continue
            if tr is None:
                if abs(bb.Max.Z - z) * FT > tol_mm:
                    continue
            elif iv(f.LevelId) not in ids or abs(tr.OfPoint(bb.Max).Z - z) * FT > tol_mm:
                continue
            refs = list(DB.HostObjectUtils.GetTopFaces(f))
            if not refs:
                continue
            face = f.GetGeometryObjectFromReference(refs[0])
            loops = []
            for cl in face.GetEdgesAsCurveLoops():
                pts = []
                for c in cl:
                    if tr is not None:
                        c = c.CreateTransformed(tr)
                    cp = kp._curve_pts(c)
                    pts.extend(cp[:-1])
                pts = clean(pts)
                if len(pts) >= 3:
                    loops.append(pts)
            if not loops:
                continue
            loops.sort(key=lambda p: -abs(kp.signed_area(p)))
            pt = None
            bbuv = face.GetBoundingBox()
            for k in range(0, 41):           # a point inside the face (centre first, then a scan)
                fu = 0.5 if k == 0 else (k / 41.0)
                for fv in (0.5, 0.25, 0.75):
                    uv = DB.UV(bbuv.Min.U + (bbuv.Max.U - bbuv.Min.U) * fu, bbuv.Min.V + (bbuv.Max.V - bbuv.Min.V) * fv)
                    if face.IsInside(uv):
                        p = face.Evaluate(uv)
                        if tr is not None:
                            p = tr.OfPoint(p)
                        pt = (p.X * FT, p.Y * FT)
                        break
                if pt:
                    break
            if pt is None:
                continue
            m2 = f.get_Parameter(DB.BuiltInParameter.HOST_AREA_COMPUTED).AsDouble() * FT2
            out.append({"id": (pre + str(iv(f.Id))) if pre else iv(f.Id), "type": tn, "m2": m2,
                        "loops": loops, "pt": pt})
        except Exception:
            continue
    return out


def floor_rooms(floors, rooms):
    """Sets f["room"] = key of the room holding the floor's point (None: in a wall = a sill,
    or outside every room)."""
    # room boxes first: a point-in-loop test only for rooms whose box holds the point
    # (P4 TẦNG 3 with links: 1509 floors x 748 spaces timed out in IronPython)
    boxes = []
    for k, r in rooms.items():
        xs = [p[0] for p in r["loops"][0]] if r["loops"] else [0.0]
        ys = [p[1] for p in r["loops"][0]] if r["loops"] else [0.0]
        boxes.append((min(xs), min(ys), max(xs), max(ys), k, r))
    for f in floors:
        f["room"] = None
        x, y = f["pt"]
        for (x0, y0, x1, y1, k, r) in boxes:
            if x < x0 or x > x1 or y < y0 or y > y1:
                continue
            if inside_loops(f["pt"], r["loops"]):
                f["room"] = k
                break


def door_sill(f, doors, max_m2=1.0):
    """The door whose opening holds this small floor (a granite sill), else None. Worked out
    once per floor and kept in f["_sill"] (apartment_pieces asks again for every apartment)."""
    if "_sill" in f:
        return f["_sill"]
    f["_sill"] = None
    if f["m2"] > max_m2:
        return None
    x, y = f["pt"]
    for d in doors:
        op = d.get("open")
        if not op:
            continue
        reach = op["w"] / 2.0 + op["t"] / 2.0 + 100.0
        if abs(op["pt"][0] - x) > reach or abs(op["pt"][1] - y) > reach:
            continue
        if inside_loops(f["pt"], [door_rect(op, 80.0)]):
            f["_sill"] = d
            return d
    return None


def room_minus_thin(loops, thin, depth):
    """Room loops minus a band `depth` mm deep along each thin-wall boundary piece (inside the
    room). Returns [loops] pieces (outer first); the room itself when there is nothing thin."""
    if not thin:
        return [loops]
    room_in = []
    for lp in loops:
        lp = clean(lp)
        if len(lp) >= 3:
            room_in.append(lp)
    if not room_in:
        return []
    room_in[0] = _ccw(room_in[0])
    for i in range(1, len(room_in)):
        room_in[i] = _cw(room_in[i])
    try:
        sol = _ext(room_in)
        for (a, b) in thin:
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            if L < MIN_EDGE:
                continue
            ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
            nx, ny = -uy, ux
            mid = ((a[0] + b[0]) / 2.0 + nx * 20.0, (a[1] + b[1]) / 2.0 + ny * 20.0)
            if not inside_loops(mid, room_in):          # the room lies on the other side
                nx, ny = -nx, -ny
            band = [(a[0] - nx * 5, a[1] - ny * 5), (b[0] - nx * 5, b[1] - ny * 5),
                    (b[0] + nx * depth, b[1] + ny * depth), (a[0] + nx * depth, a[1] + ny * depth)]
            try:
                cut = _ext([_ccw(band)], -1.0, 3.0)
                sol = DB.BooleanOperationsUtils.ExecuteBooleanOperation(sol, cut, DB.BooleanOperationsType.Difference)
            except Exception:
                pass
        o2, h2 = kp.classify_loops(solid_loops(sol), 0.05, 0.0, True)
        out = []
        for ot in o2:
            part = [clean(ot)]
            for hh in h2:
                if kp.point_in(hh[0], ot):
                    part.append(clean(hh))
            out.append(part)
        return out
    except Exception:
        return [loops]


def intersect_loops(loops, poly):
    """Region `loops` (outer first, mm) x polygon `poly` -> [loops] pieces (outer first)."""
    room_in = []
    for lp in loops:
        lp = clean(lp)
        if len(lp) >= 3:
            room_in.append(lp)
    if not room_in:
        return []
    room_in[0] = _ccw(room_in[0])
    for i in range(1, len(room_in)):
        room_in[i] = _cw(room_in[i])
    try:
        sol = DB.BooleanOperationsUtils.ExecuteBooleanOperation(
            _ext(room_in), _ext([_ccw(poly)], -1.0, 3.0), DB.BooleanOperationsType.Intersect)
        o2, h2 = kp.classify_loops(solid_loops(sol), 0.01, 0.0, True)
    except Exception:
        return []
    out = []
    for ot in o2:
        part = [clean(ot)]
        for hh in h2:
            if kp.point_in(hh[0], ot):
                part.append(clean(hh))
        out.append(part)
    return out


# ---------------------------------------------------------------------------
# Acvn.BDT measuring rules (options, off by default; user 2026-11-19)
# ---------------------------------------------------------------------------
def _fixture_points(doc, level, links):
    """[(name, (x, y) mm)] of the plumbing fixtures of the level, host + links."""
    out = []
    srcs = [(doc, None, None)]
    for li, ld, tr, ids in links:
        srcs.append((ld, tr, ids))
    for d, tr, ids in srcs:
        for e in DB.FilteredElementCollector(d).OfCategory(DB.BuiltInCategory.OST_PlumbingFixtures) \
                .WhereElementIsNotElementType():
            try:
                if tr is None and e.LevelId != level.Id:
                    continue
                if tr is not None and iv(e.LevelId) not in ids:
                    continue
                if e.Location is not None and hasattr(e.Location, "Point"):
                    p = e.Location.Point
                else:
                    bb = e.get_BoundingBox(None)
                    p = (bb.Min + bb.Max) * 0.5
                if tr is not None:
                    p = tr.OfPoint(p)
                nm = e.Symbol.FamilyName + u" " + _tname(e.Symbol)
                out.append((nm, _xy(p)))
            except Exception:
                continue
    return out


def wc_rooms(doc, level, rooms, o):
    """Acvn.BDT QC-03: WC rooms (name WC / Ve sinh / Toilet, or holding a toilet / shower ...
    fixture) measured from the RAW wall face (core boundary) minus wc_raw_mm.
    Returns {room key: [inset outer loop]} (mm)."""
    d = float(o.get("wc_raw_mm", 25.0))
    names = [plain(w) for w in o.get("wc_names") or []]
    yes = [plain(w) for w in o.get("wc_fixtures") or []]
    no = [plain(w) for w in o.get("wc_fixtures_not") or []]
    fx = []
    for nm, p in _fixture_points(doc, level, link_sources(doc, level)):
        n = plain(nm)
        ok = False
        for w in yes:
            if w and w in n:
                ok = True
        for w in no:
            if w and w in n:
                ok = False
        if ok:
            fx.append(p)
    out = {}
    for k, r in rooms.items():
        is_wc = False
        rn = plain(r.get("name"))
        for w in names:
            if w and w in rn:
                is_wc = True
        if not is_wc and r["loops"]:
            x0, y0, x1, y1 = kp.bbox(r["loops"][0])
            for p in fx:
                if x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and inside_loops(p, r["loops"]):
                    is_wc = True
                    break
        if not is_wc:
            continue
        core = r.get("core") or r["loops"]
        if not core:
            continue
        outer = _ccw(clean(max(core, key=lambda q: abs(kp.signed_area(q)))))
        inset = kp.offset_loop(outer, d)             # d > 0 shrinks a CCW loop
        if len(inset) >= 3 and 0 < kp.signed_area(inset) < kp.signed_area(outer):
            out[k] = [clean(inset)]
    return out


def _mullion_depths(d, w, p0, nrm):
    """Curtain wall w of document d: (depth to the +normal side, depth to the -normal side) of its
    mullions from the location line, feet (Acvn.BDT do_sau_do)."""
    lo, hi = 0.0, 0.0
    g = w.CurtainGrid
    if g is None:
        return 0.0, 0.0
    op = DB.Options()
    for mid in g.GetMullionIds():
        m = d.GetElement(mid)
        if m is None:
            continue
        try:
            for s in kp_solids(m.get_Geometry(op)):
                for e in s.Edges:
                    for p in e.Tessellate():
                        t = (p.X - p0.X) * nrm.X + (p.Y - p0.Y) * nrm.Y
                        lo, hi = min(lo, t), max(hi, t)
        except Exception:
            pass
    return hi, -lo


def kp_solids(geo, out=None):
    out = [] if out is None else out
    if geo is None:
        return out
    for g in geo:
        if isinstance(g, DB.Solid):
            if g.Volume > 1e-9:
                out.append(g)
        elif isinstance(g, DB.GeometryInstance):
            kp_solids(g.GetInstanceGeometry(), out)
    return out


def glass_bands(doc, level, depth_mm=400.0):
    """Acvn.BDT QC-12: for every curtain wall (host + links) crossing level + 1 m, a strip on each
    side from the inner face of its mullions, depth_mm deep (mm polygons). Rooms of Revit end on
    the curtain wall's location line, so room x strip = the area up to the mullion face."""
    out = []
    srcs = [(doc, None, level.Elevation + 1000.0 / FT)]
    for li, ld, tr, ids in link_sources(doc, level):
        srcs.append((ld, tr, tr.Inverse.OfPoint(DB.XYZ(0, 0, level.ProjectElevation + 1000.0 / FT)).Z))
    for d, tr, z in srcs:
        for w in DB.FilteredElementCollector(d).OfClass(DB.Wall).WhereElementIsNotElementType():
            try:
                if w.WallType is None or w.WallType.Kind != DB.WallKind.Curtain:
                    continue
                bb = w.get_BoundingBox(None)
                if bb is None or not (bb.Min.Z <= z <= bb.Max.Z):
                    continue
                c = w.Location.Curve
                if not isinstance(c, DB.Line):
                    continue
                p0, p1 = c.GetEndPoint(0), c.GetEndPoint(1)
                nrm = w.Orientation
                hi, lo = _mullion_depths(d, w, p0, nrm)
                if tr is not None:
                    p0, p1, nrm = tr.OfPoint(p0), tr.OfPoint(p1), tr.OfVector(nrm)
                a, b = _xy(p0), _xy(p1)
                n = (nrm.X, nrm.Y)
                for s0, s1 in ((hi * FT, hi * FT + depth_mm), (-lo * FT, -lo * FT - depth_mm)):
                    out.append([(a[0] + n[0] * s0, a[1] + n[1] * s0), (b[0] + n[0] * s0, b[1] + n[1] * s0),
                                (b[0] + n[0] * s1, b[1] + n[1] * s1), (a[0] + n[0] * s1, a[1] + n[1] * s1)])
            except Exception:
                continue
    return out


# ---------------------------------------------------------------------------
# Pick-to-fix: the spaces the user picked form one apartment (later picks win)
# ---------------------------------------------------------------------------
def space_at(rooms, pt):
    """Key of the space holding the point (mm), the smallest when several."""
    best = None
    for k, r in rooms.items():
        if not r["loops"]:
            continue
        x0, y0, x1, y1 = kp.bbox(r["loops"][0])
        if pt[0] < x0 or pt[0] > x1 or pt[1] < y0 or pt[1] > y1:
            continue
        if inside_loops(pt, r["loops"]) and (best is None or r["m2"] < rooms[best]["m2"]):
            best = k
    return best


def apply_overrides(apts, rooms, doors, overrides, o):
    """Each override {"pts": [[x, y] mm]} = the spaces under those points are ONE apartment; they
    leave the apartment the finder put them in. Later overrides win. Returns (apts, n fixed)."""
    claimed = {}
    groups = []
    for i in range(len(overrides) - 1, -1, -1):
        keys = []
        for p in overrides[i].get("pts") or []:
            k = space_at(rooms, (float(p[0]), float(p[1])))
            if k is not None and k not in claimed:
                claimed[k] = i
                keys.append(k)
        if keys:
            groups.append((i, keys))
    if not claimed:
        return apts, 0
    out = []
    for a in apts:
        rest = [k for k in a["rooms"] if k not in claimed]
        if rest:
            b = dict(a)
            b["rooms"] = rest
            out.append(b)
    groups.sort()
    for i, keys in groups:
        ks = set(keys)
        ent = []
        for d in doors:
            if is_entry(d, o) and (d["a"] in ks or d["b"] in ks):
                ent.append(d["id"])
        out.append({"rooms": keys, "entries": sorted(set(ent), key=str), "fixed": True})
    return out, len(groups)


def _floor_in(loops, boxes, pad=300.0):
    """A floor's loops without the separate regions that touch no room of the apartment
    (P4 TẦNG 3 apartment 23: one finish floor element also covers a ledge about 1 m outside the
    apartment, which came out as a piece of its own; its two regions are the same size, so
    either can come first). Holes of a kept region are kept; nothing touches -> all kept."""
    if len(loops) < 2:
        return loops
    outs = [lp for lp in loops if not [q for q in loops if q is not lp and kp.point_in(lp[0], q)]]
    keep = []
    for lp in outs:
        x0, y0, x1, y1 = kp.bbox(lp)
        for (a0, b0, a1, b1) in boxes:
            if x0 < a1 + pad and a0 - pad < x1 and y0 < b1 + pad and b0 - pad < y1:
                keep.append(lp)
                break
    if not keep:
        return loops
    out = []
    for lp in keep:
        out.append(lp)
        for h in loops:
            if h is not lp and h not in outs and kp.point_in(h[0], lp):
                out.append(h)
    return out


def apartment_pieces(apt, rooms, floors, doors, logias, o, wc=None, bands=None, use_floors=True):
    """Pieces of one apartment for the outline: its finish floors (by the room holding them),
    the sills of doors between two INDOOR rooms of the apartment, and, for a room whose
    floors cover less than half of it, the room itself (backup, reported).
    Acvn.BDT rules (options): wc = {room key: loops} WC rooms measured from the raw wall face
    minus wc_raw_mm (they replace that room's floors); bands = curtain wall strips from the
    inner mullion face (room x strip added). use_floors=False: whole rooms (source "rooms").
    Returns (pieces [[loops]], logia flags, rooms without floor [names], sills left out)."""
    members = set(apt["rooms"])
    wc = wc or {}
    pieces, flags, mine = [], [], []
    boxes = [kp.bbox(rooms[k]["loops"][0]) for k in apt["rooms"] if rooms[k]["loops"]]
    for f in floors if use_floors else []:
        k = f.get("room")
        if k in members and k not in wc:
            pieces.append(_floor_in(f["loops"], boxes))
            flags.append(is_logia_name(f["type"], o))      # the floor's own type decides
            mine.append(f)
    no_floor = []
    depth = float(o.get("thin_band_mm", 400.0))
    for k in apt["rooms"]:
        r = rooms[k]
        if k in wc:                          # Acvn.BDT: WC from the raw face - 25 mm
            pieces.append(wc[k])
            flags.append(False)
            continue
        if not use_floors:
            pieces.append(r["loops"])
            flags.append(k in logias)
        else:
            # covered = the room's point lies on one of the apartment's floors (one wood floor
            # often runs under several bedrooms) -> only reported when not covered
            covered = False
            for f in mine:
                if inside_loops(r["pt"], f["loops"]):
                    covered = True
                    break
            if not covered:
                no_floor.append(u"%s %.2f" % (r["name"] or u"-", r["m2"]))
            # user 2026-10-29: the ROOM fills the gaps where there is no floor (e.g. under kitchen
            # cabinets), but next to glazing / cladding (thin walls) the FLOOR edge wins: the room
            # minus a band along those thin walls; the floors put back what they cover
            for part in room_minus_thin(r["loops"], r.get("thin", []), depth):
                pieces.append(part)
                flags.append(k in logias)
        # Acvn.BDT: curtain walls measured from the inner face of the mullions
        if bands and r["loops"]:
            rb = kp.bbox(r["loops"][0])
            for band in bands:
                bb = kp.bbox(band)
                if bb[0] > rb[2] or rb[0] > bb[2] or bb[1] > rb[3] or rb[1] > bb[3]:
                    continue
                for part in intersect_loops(r["loops"], band):
                    pieces.append(part)
                    flags.append(k in logias)
    sills_out = 0
    for f in floors if use_floors else []:
        if f.get("room") is not None:
            continue
        d = door_sill(f, doors)
        if d is None or not (d["a"] in members or d["b"] in members):
            continue
        if d["a"] in members and d["b"] in members and d["a"] not in logias and d["b"] not in logias:
            pieces.append(f["loops"])        # sill between two indoor rooms: inside the apartment
            flags.append(False)
        else:
            sills_out += 1                   # entrance door, or the logia's outer wall
    return pieces, flags, no_floor, sills_out


def door_rect(op, extra=30.0, width=None):
    """Link through a door (mm): `width` along the wall (None = the door width) at the door's
    point, across the wall thickness + extra each side. A narrow link keeps the threshold
    out of the area (100 mm across a 150 wall = 0.015 m2) while making one region."""
    (x, y), (dx, dy), w, t = op["pt"], op["dir"], op["w"], op["t"]
    if width:
        w = min(w, width)
    nx, ny = -dy, dx
    a, b = w / 2.0, t / 2.0 + extra
    return [(x - dx * a - nx * b, y - dy * a - ny * b), (x + dx * a - nx * b, y + dy * a - ny * b),
            (x + dx * a + nx * b, y + dy * a + ny * b), (x - dx * a + nx * b, y - dy * a + ny * b)]


def _crossings(p, n, loops):
    """Parameters s where the line p + s n crosses the edges of the loops."""
    out = []
    for lp in loops:
        m = len(lp)
        for i in range(m):
            a, b = lp[i], lp[(i + 1) % m]
            ex, ey = b[0] - a[0], b[1] - a[1]
            den = n[0] * ey - n[1] * ex
            if abs(den) < 1e-9:
                continue
            s = ((a[0] - p[0]) * ey - (a[1] - p[1]) * ex) / den
            t = ((a[0] - p[0]) * n[1] - (a[1] - p[1]) * n[0]) / den
            if -1e-6 <= t <= 1 + 1e-6:
                out.append(s)
    return out


def bridge_between(op, loops_a, loops_b, width=100.0, max_gap=600.0, into=5.0):
    """Link through a door between rooms A and B: a strip `width` wide along the wall, across
    from A's face to B's face where they face each other on the line through the door point
    (the door family's point may sit off the wall, e.g. a folding door in a glass screen).
    None if the faces are not found within max_gap."""
    (x, y), (dx, dy) = op["pt"], op["dir"]
    nrm = (-dy, dx)
    sa = _crossings((x, y), nrm, loops_a)
    sb = _crossings((x, y), nrm, loops_b)
    best = None
    for u in sa:
        for v in sb:
            g = abs(u - v)
            if g <= max_gap and (best is None or g < best[0]):
                best = (g, u, v)
    if best is None:
        return None
    s0, s1 = min(best[1], best[2]) - into, max(best[1], best[2]) + into
    hw = width / 2.0
    pts = []
    for s, k in ((s0, -1), (s0, 1), (s1, 1), (s1, -1)):
        pts.append((x + nrm[0] * s + dx * hw * k, y + nrm[1] * s + dy * hw * k))
    return pts


def reading_order(apts, rooms, row_mm=6000.0):
    """Top to bottom, left to right, by the biggest room's point (rows of row_mm)."""
    def key(a):
        big = max(a["rooms"], key=lambda k: rooms[k]["m2"])
        x, y = rooms[big]["pt"]
        return (-int(round(y / row_mm)), x)
    return sorted(apts, key=key)


def inside_loops(pt, loops):
    x, y = pt
    c = False
    for poly in loops:
        n = len(poly)
        for i in range(n):
            x1, y1 = poly[i]
            x2, y2 = poly[(i + 1) % n]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / float(y2 - y1) + x1:
                c = not c
    return c


# ===========================================================================
# 2. Revit: scan (rolled back)
# ===========================================================================
eid = kp.eid
iv = kp.iv


def _xy(p):
    return (p.X * FT, p.Y * FT)


THIN_MM = 60.0                   # walls thinner than this = glazing / cladding (VK, tuong boc, M15)
THIN_SKIP = (u"WA_F",)           # ... but not finish walls (WA_F1_10 tiles): the room face is right there


def _loops_of(el, opt, doc=None, seps=None, sep_cat=None, thin=None):
    out = []
    for segs in el.GetBoundarySegments(opt) or []:
        pts = []
        for s in segs:
            if seps is not None or thin is not None:
                try:
                    e, ed = _seg_element(doc, s)
                    linked = ed is not doc
                    if e is not None:
                        if seps is not None and e.Category is not None and iv(e.Category.Id) == sep_cat:
                            # a separation line of a link: its own key ('link:id') so ids can't clash
                            seps.append((u"%d:%d" % (iv(s.ElementId), iv(e.Id))) if linked else iv(e.Id))
                        if thin is not None and isinstance(e, DB.Wall) and e.Width * FT < THIN_MM:
                            tn = _tname(e.WallType)
                            skip = False
                            for pre in THIN_SKIP:
                                if tn.startswith(pre):
                                    skip = True
                            if not skip:
                                c = s.GetCurve()
                                thin.append((_xy(c.GetEndPoint(0)), _xy(c.GetEndPoint(1))))
                except Exception:
                    pass
            tl = list(s.GetCurve().Tessellate())
            for q in tl[:-1]:
                pts.append(_xy(q))
        if len(pts) >= 3:
            out.append(pts)
    return out


LINK_LEVEL_TOL_MM = 300.0        # a linked level counts as this level when within this height


def link_sources(doc, level):
    """[(link instance, link document, transform link -> host, {link level ids})] for every
    loaded link that has a level at this level's height (P4: the open model is only the site;
    rooms, doors and floors are all in links)."""
    out = []
    try:
        lz = level.ProjectElevation
    except Exception:
        lz = level.Elevation
    for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        try:
            ld = li.GetLinkDocument()
            tr = li.GetTotalTransform()
        except Exception:
            continue
        if ld is None:
            continue
        ids = set()
        for lv in DB.FilteredElementCollector(ld).OfClass(DB.Level):
            try:
                if abs(lv.ProjectElevation + tr.Origin.Z - lz) * FT <= LINK_LEVEL_TOL_MM:
                    ids.add(iv(lv.Id))
            except Exception:
                continue
        if ids:
            out.append((li, ld, tr, ids))
    return out


def _seg_element(doc, s):
    """(element behind a boundary segment, its document): links followed."""
    e = doc.GetElement(s.ElementId)
    try:
        if iv(s.LinkElementId) >= 0 and isinstance(e, DB.RevitLinkInstance):
            ld = e.GetLinkDocument()
            if ld is not None:
                return ld.GetElement(s.LinkElementId), ld
    except Exception:
        pass
    return e, doc


def linked_room_name(links, pt_ft, z_ft):
    """Name of the room of a link at this host point (feet), or ''."""
    for li, ld, tr, ids in links:
        try:
            q = tr.Inverse.OfPoint(DB.XYZ(pt_ft[0], pt_ft[1], z_ft))
            rm = ld.GetRoomAtPoint(q)
        except Exception:
            rm = None
        if rm is not None:
            p = rm.get_Parameter(DB.BuiltInParameter.ROOM_NAME)
            nm = p.AsString() if p is not None else u""
            if nm:
                return nm
    return u""


def find_level(doc, want, active_view=None):
    if not want and active_view is not None:
        try:
            if active_view.GenLevel is not None:
                return active_view.GenLevel
        except Exception:
            pass
    for l in DB.FilteredElementCollector(doc).OfClass(DB.Level):
        if l.Name == want or str(iv(l.Id)) == str(want):
            return l
    return None


def find_phase(doc, want):
    ph = list(doc.Phases)
    for p in ph:
        if want and p.Name == want:
            return p
    return ph[-1]


def scan(doc, level, phase, calc_height_mm=100.0, want_core=False):
    """Rooms (existing + temporary) and doors of the level. Model untouched afterwards.
    want_core: also the loops at the raw wall face ("core", Acvn.BDT WC rule)."""
    sep_cat = iv(DB.ElementId(DB.BuiltInCategory.OST_RoomSeparationLines))
    existing = set()
    for r in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
        existing.add(iv(r.Id))
    rooms, doors = {}, []
    links = link_sources(doc, level)
    tx = DB.Transaction(doc, "TEMP AV dien tich (rolled back)")
    tx.Start()
    try:
        for lt in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkType):
            p = lt.get_Parameter(DB.BuiltInParameter.WALL_ATTR_ROOM_BOUNDING)
            if p is not None and not p.IsReadOnly and p.AsInteger() != 1:
                p.Set(1)
        # P5 TANG 7 has room computation height 0 mm while some walls start 35-50 mm up
        # (base offset): they don't bound rooms and a WC leaked into the corridor. Rooms are
        # found at calc_height_mm here (rolled back: the level keeps its own setting).
        try:
            ch = level.get_Parameter(DB.BuiltInParameter.LEVEL_ROOM_COMPUTATION_HEIGHT)
            if ch is not None and not ch.IsReadOnly and ch.AsDouble() * FT < calc_height_mm:
                ch.Set(calc_height_mm / FT)
        except Exception:
            pass
        doc.Regenerate()
        try:
            doc.Create.NewRooms2(level, phase)
        except Exception:
            pass
        doc.Regenerate()
        bo = DB.SpatialElementBoundaryOptions()
        bo.SpatialElementBoundaryLocation = DB.SpatialElementBoundaryLocation.Finish
        for r in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
            if r.LevelId != level.Id or r.Area <= 0 or r.Location is None:
                continue
            rp = r.get_Parameter(DB.BuiltInParameter.ROOM_PHASE)
            if rp is not None and rp.AsElementId() != phase.Id:
                continue
            seps, thin = [], []
            lps = _loops_of(r, bo, doc, seps, sep_cat, thin)
            if not lps:
                continue
            temp = iv(r.Id) not in existing
            name = u"" if temp else (r.get_Parameter(DB.BuiltInParameter.ROOM_NAME).AsString() or u"")
            if temp and links:            # a space of the open model: name of the linked room there
                lp_ = r.Location.Point
                name = linked_room_name(links, (lp_.X, lp_.Y), lp_.Z + 1.0)
            rooms[str(iv(r.Id))] = {"name": name, "temp": temp, "m2": r.Area * FT2,
                                    "pt": _xy(r.Location.Point), "loops": lps,
                                    "seps": sorted(set(seps), key=str), "thin": thin}
            if want_core:
                bc = DB.SpatialElementBoundaryOptions()
                bc.SpatialElementBoundaryLocation = DB.SpatialElementBoundaryLocation.CoreBoundary
                try:
                    rooms[str(iv(r.Id))]["core"] = _loops_of(r, bc)
                except Exception:
                    pass
        for d in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Doors).WhereElementIsNotElementType():
            if d.LevelId != level.Id:
                continue
            try:
                fr = d.get_FromRoom(phase)
                to = d.get_ToRoom(phase)
            except Exception:
                fr = to = None
            rec = {"id": iv(d.Id), "fam": d.Symbol.FamilyName, "type": d.Name,
                   "a": str(iv(fr.Id)) if fr else None, "b": str(iv(to.Id)) if to else None}
            try:                       # opening rectangle, to join a logia back through its door
                host = d.Host
                lc = host.Location.Curve
                dirv = lc.Direction if isinstance(lc, DB.Line) else lc.ComputeDerivatives(0.5, True).BasisX.Normalize()
                w = None
                for bip in (DB.BuiltInParameter.DOOR_WIDTH, DB.BuiltInParameter.FAMILY_WIDTH_PARAM):
                    for el in (d, d.Symbol):          # P5: the instance value is 0, the type has it
                        p = el.get_Parameter(bip)
                        if p is not None and p.AsDouble() > 0:
                            w = p.AsDouble()
                            break
                    if w:
                        break
                if d.Location is not None and hasattr(d.Location, "Point"):
                    pxy = _xy(d.Location.Point)
                else:                          # no insertion point (P5 3-leaf lobby door): box centre
                    bb = d.get_BoundingBox(None)
                    pxy = ((bb.Min.X + bb.Max.X) / 2.0 * FT, (bb.Min.Y + bb.Max.Y) / 2.0 * FT)
                    if not w:
                        w = abs((bb.Max.X - bb.Min.X) * dirv.X) + abs((bb.Max.Y - bb.Min.Y) * dirv.Y)
                if w:
                    rec["open"] = {"pt": pxy, "dir": (dirv.X, dirv.Y), "w": w * FT, "t": host.Width * FT}
            except Exception:
                pass
            doors.append(rec)
        doors.extend(_linked_doors(doc, links, level, phase))
    finally:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()
    return rooms, doors


def _door_width_ft(d):
    for bip in (DB.BuiltInParameter.DOOR_WIDTH, DB.BuiltInParameter.FAMILY_WIDTH_PARAM):
        for el in (d, d.Symbol):          # P5: the instance value is 0, the type has it
            p = el.get_Parameter(bip)
            if p is not None and p.AsDouble() > 0:
                return p.AsDouble()
    return None


def _linked_doors(doc, links, level, phase):
    """Doors of the links on this level, as scan() records. A linked door's own From / To
    rooms are the link's rooms, so its two sides are found among the OPEN model's rooms
    (the temporary ones of this scan): a point 300 mm past each wall face, 1 m above the level."""
    out = []
    z = level.ProjectElevation + 1000.0 / FT
    for li, ld, tr, ids in links:
        for d in DB.FilteredElementCollector(ld).OfCategory(DB.BuiltInCategory.OST_Doors).WhereElementIsNotElementType():
            try:
                if iv(d.LevelId) not in ids:
                    continue
                host = d.Host
                t = host.Width if host is not None and hasattr(host, "Width") else 200.0 / FT
                lc = host.Location.Curve
                dl = lc.Direction if isinstance(lc, DB.Line) else lc.ComputeDerivatives(0.5, True).BasisX.Normalize()
                dirv = tr.OfVector(dl)
                w = _door_width_ft(d)
                if d.Location is not None and hasattr(d.Location, "Point"):
                    pl = tr.OfPoint(d.Location.Point)
                else:
                    bb = d.get_BoundingBox(None)
                    pl = tr.OfPoint((bb.Min + bb.Max) * 0.5)
                    if not w:
                        w = abs((bb.Max.X - bb.Min.X) * dl.X) + abs((bb.Max.Y - bb.Min.Y) * dl.Y)
                nx, ny = -dirv.Y, dirv.X
                reach = t / 2.0 + 300.0 / FT
                side = []
                for sg in (1.0, -1.0):
                    q = DB.XYZ(pl.X + nx * reach * sg, pl.Y + ny * reach * sg, z)
                    try:
                        rm = doc.GetRoomAtPoint(q, phase)
                    except Exception:
                        rm = None
                    side.append(str(iv(rm.Id)) if rm is not None else None)
                rec = {"id": u"%d:%d" % (iv(li.Id), iv(d.Id)), "fam": d.Symbol.FamilyName, "type": d.Name,
                       "a": side[0], "b": side[1], "link": True}
                if w:
                    rec["open"] = {"pt": _xy(pl), "dir": (dirv.X, dirv.Y), "w": w * FT, "t": t * FT}
                out.append(rec)
            except Exception:
                continue
    return out


# ===========================================================================
# 3. Outline: rooms joined across internal walls (square closing)
# ===========================================================================
def _square(c, r):
    return kp._rect_prism(c[0] - r, c[1] - r, c[0] + r, c[1] + r)


def _ccw(pts):
    return pts if kp.signed_area(pts) > 0 else list(reversed(pts))


def _cw(pts):
    return pts if kp.signed_area(pts) < 0 else list(reversed(pts))


MIN_EDGE = 3.0      # mm; Revit refuses lines shorter than ~1.2 mm (ShortCurveTolerance)


def clean(pts, eps=MIN_EDGE):
    """Drop points closer than eps and points on a straight run (tessellation noise)."""
    p = kp.dedupe(pts, eps)
    changed = True
    while changed and len(p) > 3:
        changed = False
        for i in range(len(p)):
            if kp._dist_point_seg(p[i], p[i - 1], p[(i + 1) % len(p)]) < 0.5:
                p.pop(i)
                changed = True
                break
    return p


def _seg_x(a, b, c, d):
    """Point where segments a-b and c-d cross (inside both), else None."""
    r = (b[0] - a[0], b[1] - a[1])
    q = (d[0] - c[0], d[1] - c[1])
    den = r[0] * q[1] - r[1] * q[0]
    if abs(den) < 1e-9:
        return None
    t = ((c[0] - a[0]) * q[1] - (c[1] - a[1]) * q[0]) / den
    u = ((c[0] - a[0]) * r[1] - (c[1] - a[1]) * r[0]) / den
    if 1e-9 < t < 1 - 1e-9 and 1e-9 < u < 1 - 1e-9:
        return (a[0] + t * r[0], a[1] + t * r[1])
    return None


def untangle(pts, max_iter=20):
    """A loop that crosses itself (P4 TẦNG 3 apartment 68: a room outline making a 15 mm sliver
    where it meets a linked wall; Revit then refuses the whole apartment) is cut at the crossing
    and the bigger part kept, until it is simple."""
    p = list(pts)
    for _ in range(max_iter):
        n = len(p)
        hit = None
        for i in range(n):
            a, b = p[i], p[(i + 1) % n]
            for j in range(i + 2, n):
                if i == 0 and j == n - 1:
                    continue
                x = _seg_x(a, b, p[j], p[(j + 1) % n])
                if x is not None:
                    hit = (i, j, x)
                    break
            if hit:
                break
        if hit is None:
            return p
        i, j, x = hit
        part_a = [x] + p[i + 1:j + 1]
        part_b = [x] + p[j + 1:] + p[:i + 1]
        p = part_a if abs(kp.signed_area(part_a)) >= abs(kp.signed_area(part_b)) else part_b
        p = clean(p)
        if len(p) < 3:
            return p
    return p


def _grow_room(loops, g, bands=False):
    """Room (outer + holes) grown by g mm, square corners -> prisms.
    bands=True skips the quick offset and builds room + edge bands + corner squares."""
    outer = _ccw(untangle(clean(loops[0])))
    holes = []
    for h in loops[1:]:
        h = _cw(untangle(clean(h)))
        if len(h) < 3:
            continue
        gh = clean(kp.offset_loop(h, -g))
        if len(gh) >= 3 and kp.is_simple(gh) and kp.signed_area(gh) < 0 and abs(kp.signed_area(gh)) > 1e4:
            holes.append(gh)          # still a hole after growing (big column / shaft)
    go = clean(kp.offset_loop(outer, -g))
    if not bands and len(go) >= 3 and kp.is_simple(go) and kp.signed_area(go) > kp.signed_area(outer):
        loops2 = [kp._loop_from_pts(go)]
        for h in holes:
            if kp.point_in(h[0], go):
                loops2.append(kp._loop_from_pts(h))
        try:
            return [kp._prism(loops2)]
        except Exception:
            pass
    # fallback: the room itself + bands along every edge + squares at every corner
    out = [kp._prism([kp._loop_from_pts(outer)])]
    n = len(outer)
    for i in range(n):
        a, b = outer[i], outer[(i + 1) % n]
        if math.hypot(b[0] - a[0], b[1] - a[1]) < MIN_EDGE:
            continue
        ln = DB.Line.CreateBound(DB.XYZ(a[0] / FT, a[1] / FT, 0), DB.XYZ(b[0] / FT, b[1] / FT, 0))
        out.append(kp._band(ln, 2 * g / FT))
        out.append(_square(a, g))
    return out


def _ext(loops_pts, z0=0.0, h=1.0):
    """Prism from point loops (mm) [outer, holes...], from z0 (ft) up h (ft)."""
    cl = []
    for lp in loops_pts:
        cl.append(kp._loop_from_pts(lp))
    s = DB.GeometryCreationUtilities.CreateExtrusionGeometry(_cl_list(cl), DB.XYZ.BasisZ, h)
    if z0:
        s = DB.SolidUtils.CreateTransformed(s, DB.Transform.CreateTranslation(DB.XYZ(0, 0, z0)))
    return s


def _shrink_solid(region, loops, g, z0=0.0, h=1.0):
    """The solid `region` (its bottom-face loops = `loops`) shrunk by g with square corner
    cutters. Cutting the solid itself avoids rebuilding it from loops that touch themselves
    (Revit: "Curve loops do not satisfy the input requirements"). Cutters span z0 .. z0+h."""
    cut = []
    for lp in loops:
        n = len(lp)
        for i in range(n):
            a, b = lp[i], lp[(i + 1) % n]
            if math.hypot(b[0] - a[0], b[1] - a[1]) < MIN_EDGE:
                continue
            ln = DB.Line.CreateBound(DB.XYZ(a[0] / FT, a[1] / FT, 0), DB.XYZ(b[0] / FT, b[1] / FT, 0))
            band = DB.CurveLoop.CreateViaThicken(ln, 2 * g / FT, DB.XYZ.BasisZ)
            s = DB.GeometryCreationUtilities.CreateExtrusionGeometry(_cl_list([band]), DB.XYZ.BasisZ, h)
            if z0:
                s = DB.SolidUtils.CreateTransformed(s, DB.Transform.CreateTranslation(DB.XYZ(0, 0, z0)))
            cut.append(s)
            cut.append(_ext([[(a[0] - g, a[1] - g), (a[0] + g, a[1] - g), (a[0] + g, a[1] + g), (a[0] - g, a[1] + g)]], z0, h))
    cutters, _f = kp.union_all(cut)
    res = DB.BooleanOperationsUtils.ExecuteBooleanOperation(region, cutters[0], DB.BooleanOperationsType.Difference)
    for extra in cutters[1:]:
        try:
            res = DB.BooleanOperationsUtils.ExecuteBooleanOperation(res, extra, DB.BooleanOperationsType.Difference)
        except Exception:
            pass
    return res


def _shrink(region, loops, g):
    return solid_loops(_shrink_solid(region, loops, g))


def merge_face_loops(loops, q=0.5):
    """Revit booleans may split the bottom face of a prism into several faces; read as is,
    each face looks like a separate piece. An edge shared by two faces appears twice, in
    opposite directions: cancel those and chain what is left (the real outline + holes)."""
    def key(p):
        return (int(round(p[0] / q)), int(round(p[1] / q)))
    cnt = {}
    pts_of = {}
    for lp in loops:
        n = len(lp)
        for i in range(n):
            a, b = lp[i], lp[(i + 1) % n]
            ka, kb = key(a), key(b)
            if ka == kb:
                continue
            pts_of[ka], pts_of[kb] = a, b
            rev = (kb, ka)
            if cnt.get(rev, 0) > 0:
                cnt[rev] -= 1
            else:
                cnt[(ka, kb)] = cnt.get((ka, kb), 0) + 1
    nxt = {}
    for (ka, kb), c in cnt.items():
        for _ in range(c):
            nxt.setdefault(ka, []).append(kb)
    out = []
    while nxt:
        start = next(iter(nxt))
        loop = [start]
        cur = start
        while True:
            lst = nxt.get(cur)
            if not lst:
                break
            nb = lst.pop()
            if not lst:
                del nxt[cur]
            if nb == start:
                break
            loop.append(nb)
            cur = nb
            if len(loop) > 100000:
                break
        if len(loop) >= 3:
            out.append([pts_of[k] for k in loop])
    return out


def solid_loops(sol):
    """Outline loops (mm, outer + holes) of a flat prism, split bottom faces merged."""
    return merge_face_loops(kp.solid_loops([sol]))


def _union(a, b):
    if a is None:
        return b
    return DB.BooleanOperationsUtils.ExecuteBooleanOperation(a, b, DB.BooleanOperationsType.Union)


def _join_rooms(room_loops, g):
    """Grown rooms joined one by one. A room that will not join (edges that touch exactly
    confuse Revit's booleans) is grown again a hair bigger / smaller and retried.
    Returns [joined solid, rooms that never joined ...]."""
    acc = None
    failed = []
    for i, loops in enumerate(room_loops):
        trial = acc
        try:
            for p in _grow_room(loops, g):
                trial = _union(trial, p)
            acc = trial
        except Exception:
            failed.append(i)
    rest = []
    for i in failed:
        done = False
        for f, bands in ((1.004, False), (0.996, False), (1.0, True), (1.004, True), (0.996, True)):
            trial = acc
            try:
                for p in _grow_room(room_loops[i], g * f, bands):
                    trial = _union(trial, p)
                acc = trial
                done = True
                break
            except Exception:
                continue
        if not done:
            rest.extend(_grow_room(room_loops[i], g))
    return ([acc] if acc is not None else []) + rest


def _close(room_loops, g, min_hole_m2):
    solids = _join_rooms(room_loops, g)
    loops = []
    err = u""
    for sol in solids:
        sl = []
        for lp in solid_loops(sol):
            lp = clean(lp)
            if len(lp) >= 3:
                sl.append(lp)
        done = None
        # booleans sometimes fail on near-touching edges: retry with cutters from cleaner loops
        for eps, gg in ((MIN_EDGE, g), (10.0, g * 0.997), (25.0, g * 1.003)):
            try:
                cl = []
                for lp in sl:
                    lp2 = clean(lp, eps)
                    if len(lp2) >= 3:
                        cl.append(lp2)
                done = _shrink(sol, cl, gg)
                break
            except Exception as e:
                err = u"%s" % e
                continue
        if done is None:
            raise Exception(u"shrink failed: " + err.split(u"\n")[0])
        loops.extend(done)
    o2, h2 = kp.classify_loops(loops, 0.5, min_hole_m2, True)
    out_o, out_h = [], []
    for p in o2:
        out_o.append(clean(kp.simplify_closed(p, 2.0)))
    for p in h2:
        out_h.append(clean(kp.simplify_closed(p, 2.0)))
    out_o.sort(key=lambda p: -abs(kp.signed_area(p)))
    return out_o, out_h


def outline(room_loops, g, min_hole_m2, shafts=None, shaft_wall=250.0, logia=None, structs=None,
            bridges=None, o=None):
    """THONG THUY outline of one apartment (finish face to finish face of its bounding walls).
    room_loops: [loops of one room] for every room; logia: [bool] per room.
      1. all rooms joined across the internal walls (internal partitions count);
      2. cut out, each never into a room and cleaned of thin stubs ('opening'):
         - the walls between a logia and an indoor room (they are the building's outer wall;
           walls thinner than 2 x logia_thin_mm, e.g. glazing, stay),
         - shaft openings with their enclosure walls (shaft grown by shaft_wall),
         - structural elements: columns and structural link walls (+ struct_finish_mm);
      3. a piece left on its own (a logia behind its wall) is joined back through the door
         opening between them (bridges: [rect loop], each with the 2 room keys).
    Returns (outers CCW, holes CW, gap used, counts dict) in mm, biggest outer first.
    An apartment that stays in pieces before the cuts (a wall thicker than 2 x gap) is
    retried with a bigger gap, up to 2.5 x."""
    o = o or DEFAULTS
    best = None
    snapped = snap_loops(room_loops, 5.0)
    # rooms whose edges nearly touch confuse Revit's booleans ("geometric inaccuracies"):
    # corners snapped to a 5 mm grid fixed both P5 cases; then a bigger gap for thick walls
    for rl, f in ((room_loops, 1.0), (snapped, 1.0), (snapped, 1.7), (snapped, 2.5)):
        oo, h = _close(rl, g * f, min_hole_m2)
        if best is None or len(oo) < len(best[0]):
            best = (oo, h, g * f)
        if len(oo) <= 1:
            break
    outers, holes, gg = best
    counts = {"logia_walls": 0, "shafts": 0, "structs": 0, "bridges": 0}
    rooms_tall = _room_prisms(room_loops)
    cutters = []           # (kind, tall solid)
    # a. walls between logia and indoor rooms
    if logia and True in logia and False in logia:
        try:
            lg = [room_loops[i] for i in range(len(room_loops)) if logia[i]]
            ig = [room_loops[i] for i in range(len(room_loops)) if not logia[i]]
            a_l = _join_rooms(lg, gg)
            a_i = _join_rooms(ig, gg)
            if a_l and a_i:
                inter = DB.BooleanOperationsUtils.ExecuteBooleanOperation(
                    _retall(a_l[0]), _retall(a_i[0]), DB.BooleanOperationsType.Intersect)
                for c in _clean_cutter(inter, rooms_tall, float(o.get("logia_thin_mm", 45.0))):
                    cutters.append(("logia_walls", c))
        except Exception:
            pass
    # b. shafts with their enclosure
    for s in shafts or []:
        for ot in outers:
            if _bb_overlap(ot, s, pad=-shaft_wall):
                try:
                    grown = clean(kp.offset_loop(_ccw(clean(s)), -shaft_wall))
                    if len(grown) < 3 or not kp.is_simple(grown):
                        x0, y0, x1, y1 = kp.bbox(s)
                        grown = [(x0 - shaft_wall, y0 - shaft_wall), (x1 + shaft_wall, y0 - shaft_wall),
                                 (x1 + shaft_wall, y1 + shaft_wall), (x0 - shaft_wall, y1 + shaft_wall)]
                    for c in _clean_cutter(_ext([grown], -1.0, 3.0), rooms_tall, float(o.get("shaft_open_mm", 110.0))):
                        cutters.append(("shafts", c))
                except Exception:
                    pass
                break
    # c. columns + structural walls
    fin = float(o.get("struct_finish_mm", 50.0))
    for s in structs or []:
        for ot in outers:
            if _bb_overlap(ot, s, pad=-fin):
                try:
                    grown = clean(kp.offset_loop(_ccw(clean(s)), -fin))
                    if len(grown) < 3 or not kp.is_simple(grown):
                        grown = _ccw(clean(s))
                    for c in _clean_cutter(_ext([grown], -1.0, 3.0), rooms_tall, float(o.get("struct_open_mm", 30.0))):
                        cutters.append(("structs", c))
                except Exception:
                    pass
                break
    if cutters or bridges:
        outers, holes = _apply(outers, holes, cutters, bridges or [], counts)
    return outers, holes, gg, counts


def _retall(sol):
    """A z 0..1 prism -> the same outline z -1 .. 2 (for cutting)."""
    loops = solid_loops(sol)
    o2, h2 = kp.classify_loops(loops, 0.0, 0.0, True)
    out = None
    for ot in o2:
        mine = [ot]
        for hh in h2:
            if kp.point_in(hh[0], ot):
                mine.append(hh)
        try:
            out = _union(out, _ext([clean(p) for p in mine], -1.0, 3.0))
        except Exception:
            pass
    return out


def _clean_cutter(tall, rooms_tall, r):
    """Cutter (tall solid) minus the rooms, then 'opened' by r: parts thinner than 2 r (the
    stubs that reach into the walls around a shaft, or a thin glass partition) go.
    Returns [tall solids]."""
    if tall is None:
        return []
    bb = tall.GetBoundingBox()
    tb = (bb.Min.X * FT + bb.Transform.Origin.X * FT, bb.Min.Y * FT + bb.Transform.Origin.Y * FT,
          bb.Max.X * FT + bb.Transform.Origin.X * FT, bb.Max.Y * FT + bb.Transform.Origin.Y * FT)
    for rb, rp in rooms_tall:
        if rb[0] < tb[2] and tb[0] < rb[2] and rb[1] < tb[3] and tb[1] < rb[3]:
            try:
                tall = DB.BooleanOperationsUtils.ExecuteBooleanOperation(tall, rp, DB.BooleanOperationsType.Difference)
            except Exception:
                pass
    if tall.Volume <= 1e-9:
        return []
    if r <= 0:
        return [tall]
    loops = []
    for lp in solid_loops(tall):
        lp = clean(lp)
        if len(lp) >= 3:
            loops.append(lp)
    try:
        er = _shrink_solid(tall, loops, r, -1.5, 4.0)
    except Exception:
        return [tall]
    if er.Volume <= 1e-9:
        return []
    o2, h2 = kp.classify_loops(solid_loops(er), 0.0, 0.0, True)
    out = []
    for ot in o2:
        mine = [ot]
        for hh in h2:
            if kp.point_in(hh[0], ot):
                mine.append(hh)
        try:
            acc = None
            for p in _grow_room(mine, r):
                acc = _union(acc, p)
            if acc is not None:
                out.append(_retall(acc))
        except Exception:
            continue
    return [c for c in out if c is not None]


def _n_vol(sol):
    try:
        n = 0
        for v in DB.SolidUtils.SplitVolumes(sol):
            if v.Volume > 0.5e6 / (FT * FT):          # pieces over 0.5 m2 (1 ft high)
                n += 1
        return max(n, 1)
    except Exception:
        return 1


def _apply(outers, holes, cutters, bridges, counts):
    """Apartment outline minus the cutters; pieces joined back through the bridges."""
    res_loops = []
    for ot in outers:
        mine = [clean(ot)]
        for hh in holes:
            if kp.point_in(hh[0], ot):
                mine.append(clean(hh))
        try:
            sol = _ext(mine)
        except Exception:
            res_loops.extend(mine)
            continue
        for kind, c in cutters:
            try:
                trial = DB.BooleanOperationsUtils.ExecuteBooleanOperation(sol, c, DB.BooleanOperationsType.Difference)
                if trial.Volume > 0.5 * sol.Volume and trial.Volume < sol.Volume - 1e-9:   # never half an apartment
                    sol = trial
                    counts[kind] += 1
            except Exception:
                pass
        # pieces left on their own (a logia behind its wall): add only the door links that
        # actually join pieces, one at a time, never one that leaves the count unchanged
        n_vol = _n_vol(sol)
        for br in bridges:
            if n_vol <= 1:
                break
            try:
                trial = _union(sol, _ext([_ccw(br)]))
                nv = _n_vol(trial)
                if nv < n_vol:
                    sol, n_vol = trial, nv
                    counts["bridges"] += 1
            except Exception:
                pass
        res_loops.extend(solid_loops(sol))
    o2, h2 = kp.classify_loops(res_loops, 0.5, 0.0, True)
    out_o, out_h = [], []
    for p in o2:
        out_o.append(clean(p))
    for p in h2:
        if abs(kp.signed_area(p)) > 2e4:            # > 0.02 m2
            out_h.append(clean(p))
    out_o.sort(key=lambda p: -abs(kp.signed_area(p)))
    return out_o, out_h


def snap_loops(room_loops, q):
    out = []
    for loops in room_loops:
        rl = []
        for lp in loops:
            pts = []
            for p in lp:
                pts.append((round(p[0] / q) * q, round(p[1] / q) * q))
            pts = clean(pts)
            if len(pts) >= 3:
                rl.append(pts)
        if rl:
            out.append(rl)
    return out


def _bb_overlap(a, b, pad=1.0):
    ax0, ay0, ax1, ay1 = kp.bbox(a)
    bx0, by0, bx1, by1 = kp.bbox(b)
    return ax0 < bx1 - pad and bx0 < ax1 - pad and ay0 < by1 - pad and by0 < ay1 - pad


def _room_prisms(room_loops):
    """Rooms as tall prisms (z -2 .. 3 ft) with their 2D box, to carve out of shaft cutters."""
    out = []
    for loops in room_loops:
        try:
            outer = _ccw(clean(loops[0]))
            sol = DB.GeometryCreationUtilities.CreateExtrusionGeometry(
                _cl_list([kp._loop_from_pts(outer)]), DB.XYZ.BasisZ, 5.0)
            sol = DB.SolidUtils.CreateTransformed(sol, DB.Transform.CreateTranslation(DB.XYZ(0, 0, -2.0)))
            out.append((kp.bbox(outer), sol))
        except Exception:
            pass
    return out


def _cl_list(loops):
    from System.Collections.Generic import List
    lst = List[DB.CurveLoop]()
    for cl in loops:
        lst.Add(cl)
    return lst


def _chain(curves_pts, tol=5.0):
    """Line pieces [(a, b)] in mm -> closed loops (by matching end points)."""
    segs = list(curves_pts)
    loops = []
    while segs:
        a, b = segs.pop(0)
        loop = [a, b]
        grown = True
        while grown and math.hypot(loop[-1][0] - loop[0][0], loop[-1][1] - loop[0][1]) > tol:
            grown = False
            for i in range(len(segs)):
                p, q = segs[i]
                if math.hypot(p[0] - loop[-1][0], p[1] - loop[-1][1]) <= tol:
                    loop.append(q)
                elif math.hypot(q[0] - loop[-1][0], q[1] - loop[-1][1]) <= tol:
                    loop.append(p)
                else:
                    continue
                segs.pop(i)
                grown = True
                break
        if len(loop) >= 4:
            loops.append(loop[:-1])
    return loops


def struct_loops(doc, level):
    """Columns (structural + architectural) and STRUCTURAL walls (walls of linked models,
    or host walls marked structural) on this level -> [loop mm]. Host architectural walls
    (e.g. WA_RC150_BTCT partitions) are not included."""
    z = level.Elevation + 500.0 / FT
    docs = [(doc, None)]
    for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        ld = li.GetLinkDocument()
        if ld is not None:
            docs.append((ld, li.GetTotalTransform()))
    out = []
    for d, tf in docs:
        for bic in (DB.BuiltInCategory.OST_StructuralColumns, DB.BuiltInCategory.OST_Columns):
            for c in DB.FilteredElementCollector(d).OfCategory(bic).WhereElementIsNotElementType():
                try:
                    bb = c.get_BoundingBox(None)
                    if bb is None:
                        continue
                    pts = []
                    for x in (bb.Min.X, bb.Max.X):
                        for y in (bb.Min.Y, bb.Max.Y):
                            p = DB.XYZ(x, y, bb.Min.Z)
                            q = DB.XYZ(x, y, bb.Max.Z)
                            if tf is not None:
                                p, q = tf.OfPoint(p), tf.OfPoint(q)
                            pts.append((p.X * FT, p.Y * FT))
                            zl, zh = min(p.Z, q.Z), max(p.Z, q.Z)
                    if not (zl <= z <= zh):
                        continue
                    x0, y0, x1, y1 = kp.bbox(pts)
                    out.append([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
                except Exception:
                    continue
        for w in DB.FilteredElementCollector(d).OfClass(DB.Wall):
            try:
                if tf is None:
                    p = w.get_Parameter(DB.BuiltInParameter.WALL_STRUCTURAL_SIGNIFICANT)
                    if p is None or p.AsInteger() != 1:
                        continue
                bb = w.get_BoundingBox(None)
                if bb is None:
                    continue
                z0, z1 = bb.Min.Z, bb.Max.Z
                if tf is not None:
                    z0, z1 = tf.OfPoint(bb.Min).Z, tf.OfPoint(bb.Max).Z
                if not (min(z0, z1) <= z <= max(z0, z1)):
                    continue
                lc = w.Location
                if not isinstance(lc, DB.LocationCurve) or not isinstance(lc.Curve, DB.Line):
                    continue
                c = lc.Curve if tf is None else lc.Curve.CreateTransformed(tf)
                a, b = c.GetEndPoint(0), c.GetEndPoint(1)
                a, b = (a.X * FT, a.Y * FT), (b.X * FT, b.Y * FT)
                L = math.hypot(b[0] - a[0], b[1] - a[1])
                if L < 50:
                    continue
                ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
                h = w.Width * FT / 2.0
                out.append([(a[0] - uy * h, a[1] + ux * h), (b[0] - uy * h, b[1] + ux * h),
                            (b[0] + uy * h, b[1] - ux * h), (a[0] + uy * h, a[1] - ux * h)])
            except Exception:
                continue
    return out


def shaft_loops(doc, level):
    """Shaft openings (host + loaded links) that cut through this level -> [loop mm]."""
    z = level.Elevation + 500.0 / FT           # half a metre above the floor
    docs = [(doc, None)]
    for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        ld = li.GetLinkDocument()
        if ld is not None:
            docs.append((ld, li.GetTotalTransform()))
    out = []
    for d, tf in docs:
        for op in DB.FilteredElementCollector(d).OfCategory(DB.BuiltInCategory.OST_ShaftOpening).WhereElementIsNotElementType():
            try:
                bb = op.get_BoundingBox(None)
                if bb is None:
                    continue
                z0, z1 = bb.Min.Z, bb.Max.Z
                if tf is not None:
                    z0, z1 = tf.OfPoint(bb.Min).Z, tf.OfPoint(bb.Max).Z
                if not (min(z0, z1) <= z <= max(z0, z1)):
                    continue
                pieces = []
                for c in op.BoundaryCurves:
                    pts = kp._curve_pts(c, tf)
                    for i in range(len(pts) - 1):
                        pieces.append((pts[i], pts[i + 1]))
                for lp in _chain(pieces):
                    lp = clean(lp)
                    if len(lp) >= 3 and abs(kp.signed_area(lp)) > 1e4:     # > 0.01 m2
                        out.append(lp)
            except Exception:
                continue
    return out


# ===========================================================================
# 4. Codes from an old hand-drawn plan
# ===========================================================================
def _p(e, bip):
    p = e.get_Parameter(bip)
    return (p.AsString() or u"") if p is not None else u""


def area_plans(doc, level, scheme=None, other_than=None):
    """Area plans of the level: of `scheme`, or of any non-gross scheme but `other_than`."""
    out = []
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        try:
            if v.IsTemplate or v.ViewType != DB.ViewType.AreaPlan:
                continue
            if v.GenLevel is None or v.GenLevel.Id != level.Id:
                continue
            s = v.AreaScheme
            if scheme is not None and s.Id != scheme.Id:
                continue
            if other_than is not None and (s.Id == other_than.Id or s.IsGrossBuildingArea):
                continue
        except Exception:
            continue
        out.append(v)
    return out


def get_scheme(doc, name, copy_from, lang, notes, create):
    """The tool's scheme by name; made by copying `copy_from` when missing (create=True).
    Returns (scheme or None, made)."""
    src = None
    for s in DB.FilteredElementCollector(doc).OfClass(DB.AreaScheme):
        if s.Name == name:
            return s, False
        if s.Name == copy_from:
            src = s
    if not create:
        return None, False
    if src is None:
        fail(T(lang, "no_scheme", copy_from))
    ids = DB.ElementTransformUtils.CopyElement(doc, src.Id, DB.XYZ(0, 0, 0))
    for i in ids:
        e = doc.GetElement(i)
        if isinstance(e, DB.AreaScheme):
            e.Name = name
            notes.append(T(lang, "scheme_made", name, copy_from))
            return e, True
    fail(T(lang, "no_scheme", name))


def level_done(doc, level, scheme_name):
    """Names of the area plans of this level in scheme `scheme_name` when the level already has
    Areas in it (a new run would stop), else []."""
    sch = None
    for s in DB.FilteredElementCollector(doc).OfClass(DB.AreaScheme):
        if s.Name == scheme_name:
            sch = s
    if sch is None:
        return []
    has = False
    for a in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Areas):
        try:
            if a.AreaScheme.Id == sch.Id and a.LevelId == level.Id:
                has = True
                break
        except Exception:
            pass
    if not has:
        return []
    names = []
    for v in area_plans(doc, level, sch):
        names.append(v.Name)
    return names or [u"?"]


def levels_list(doc):
    """[(name, elevation mm)] low -> high, for the window."""
    out = []
    for l in DB.FilteredElementCollector(doc).OfClass(DB.Level):
        out.append((l.Name, l.Elevation * FT))
    out.sort(key=lambda t: t[1])
    return out


def source_plan_names(doc, level_name, scheme_name):
    """Area plans of the level in other (non-gross) schemes, most Areas first: where the
    apartment codes can be copied from."""
    level = find_level(doc, level_name)
    if level is None:
        return []
    tool = None
    for s in DB.FilteredElementCollector(doc).OfClass(DB.AreaScheme):
        if s.Name == scheme_name:
            tool = s
    rows = []
    for v in area_plans(doc, level, None, tool):
        if tool is None:
            try:
                if v.AreaScheme.IsGrossBuildingArea:
                    continue
            except Exception:
                continue
        n = DB.FilteredElementCollector(doc, v.Id).OfCategory(DB.BuiltInCategory.OST_Areas).GetElementCount()
        rows.append((v.Name, n))
    rows.sort(key=lambda t: (-t[1], t[0]))
    return rows


def plan_areas(doc, plan):
    out = []
    for a in DB.FilteredElementCollector(doc, plan.Id).OfCategory(DB.BuiltInCategory.OST_Areas):
        if a.Area <= 0:
            continue
        out.append({"id": iv(a.Id), "name": _p(a, DB.BuiltInParameter.ROOM_NAME), "number": a.Number or u"",
                    "comments": _p(a, DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS),
                    "m2": a.Area * FT2, "loops": _loops_of(a, DB.SpatialElementBoundaryOptions())})
    return out


def pick_source(doc, level, tool_scheme, apts, rooms, want):
    """Among the level's area plans of the OTHER schemes (hand-drawn), the plan whose areas
    hold the most apartments (ties: fewer areas). Returns (plan, areas)."""
    if not want:
        return None, []
    best = None
    for v in area_plans(doc, level, None, tool_scheme):
        if want != "auto" and v.Name != want:
            continue
        ars = plan_areas(doc, v)
        hit = 0
        for a in apts:
            big = max(a["rooms"], key=lambda k: rooms[k]["m2"])
            for ar in ars:
                if inside_loops(rooms[big]["pt"], ar["loops"]):
                    hit += 1
                    break
        score = (hit, -len(ars))
        if hit and (best is None or score > best[0]):
            best = (score, v, ars)
    if best is None:
        return None, []
    return best[1], best[2]


# ===========================================================================
# 5. Build
# ===========================================================================
SCHEMA_GUID = "3b9e0c27-6a4f-4d1e-9f52-1c7a8e2d4b60"
_schema_cache = []


def _schema():
    if _schema_cache and _schema_cache[0].IsValidObject:
        return _schema_cache[0]
    from System import Guid, String
    from Autodesk.Revit.DB.ExtensibleStorage import Schema, SchemaBuilder, AccessLevel
    g = Guid(SCHEMA_GUID)
    s = Schema.Lookup(g)
    if s is None:
        sb = SchemaBuilder(g)
        sb.SetReadAccessLevel(AccessLevel.Public)
        sb.SetWriteAccessLevel(AccessLevel.Public)
        sb.SetSchemaName("AV_DienTichCanHo")
        sb.SetDocumentation("Area plans made by the NPV_Tool Dien tich can ho tool")
        sb.AddSimpleField("tag", String)
        s = sb.Finish()
    del _schema_cache[:]
    _schema_cache.append(s)
    return s


def _mark(e, data):
    try:
        from System import String
        from Autodesk.Revit.DB.ExtensibleStorage import Entity
        ent = Entity(_schema())
        ent.Set[String]("tag", json.dumps(data, ensure_ascii=False))   # IronPython: ascii mode fails on Vietnamese
        e.SetEntity(ent)
        return True
    except Exception:
        try:
            from Autodesk.Revit.DB.ExtensibleStorage import Entity
            e.SetEntity(Entity(_schema()))
            return True
        except Exception:
            return False


def is_tool_plan(v):
    try:
        return v.GetEntity(_schema()).IsValid()
    except Exception:
        return False


def read_mark(e):
    """The JSON stored on a tool plan ({} when none / older plan without data)."""
    try:
        from System import String
        ent = e.GetEntity(_schema())
        if ent is None or not ent.IsValid():
            return {}
        s = ent.Get[String]("tag")
        return json.loads(s) if s else {}
    except Exception:
        return {}


# inputs kept on the plan, so Update / Pick-to-fix redo it with the same settings
MARK_SKIP = ("level", "view_name", "preview_only", "update", "debug_geo", "overrides")


def mark_inputs(o):
    out = {}
    for k, v in o.items():
        if k in MARK_SKIP or k not in DEFAULTS:
            continue
        out[k] = v
    return out


def tool_plan(doc, level, scheme):
    """The tool's area plan of this level in `scheme` (a marked one first), else None."""
    if scheme is None:
        return None
    vs = area_plans(doc, level, scheme)
    for v in vs:
        if is_tool_plan(v):
            return v
    return vs[0] if vs else None


def plan_settings(doc, view):
    """(inputs, overrides) stored on a tool plan: what Update / Pick-to-fix start from."""
    m = read_mark(view)
    o = dict(m.get("inputs") or {})
    try:
        o["level"] = view.GenLevel.Name
    except Exception:
        pass
    return o, list(m.get("overrides") or [])


def spaces(doc, level_name, o=None):
    """Every space of the level with its loops (mm), for Pick-to-fix (rolled back scan)."""
    o2 = dict(DEFAULTS)
    o2.update(o or {})
    level = find_level(doc, level_name)
    if level is None:
        fail(T(o2.get("lang", "en"), "no_level", level_name))
    rooms, _doors = scan(doc, level, find_phase(doc, o2.get("phase")), float(o2.get("calc_height_mm", 100.0)))
    return rooms


def _unique_view_name(doc, name):
    names = set()
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        try:
            names.add(v.Name)
        except Exception:
            pass
    if name not in names:
        return name
    i = 2
    while (u"%s - %d" % (name, i)) in names:
        i += 1
    return u"%s - %d" % (name, i)


def _text_type(doc, name, lang, notes):
    if name:
        for t in DB.FilteredElementCollector(doc).OfClass(DB.TextNoteType):
            if kp.ename(t) == name:
                return t.Id
        notes.append(T(lang, "no_text", name))
    return doc.GetDefaultElementTypeId(DB.ElementTypeGroup.TextNoteType)


def _line_style(doc, name):
    if not name:
        return None
    cat = doc.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Lines)
    for sc in cat.SubCategories:
        if sc.Name == name:
            return sc.GetGraphicsStyle(DB.GraphicsStyleType.Projection)
    return None


def _xyz(p, z):
    return DB.XYZ(p[0] / FT, p[1] / FT, z)


def square_up(pts, max_deg=0.5, max_dev=5.0):
    """Edges within max_deg of horizontal / vertical (and at most max_dev mm off) are made
    exact (both ends get the same y / x), else Revit warns 'Area separation line is slightly
    off axis'. Moving a shared corner along an edge keeps a square neighbour square."""
    p = [list(q) for q in pts]
    n = len(p)
    tan = math.tan(math.radians(max_deg))
    for i in range(n):
        a, b = p[i], p[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        if 0 < abs(dy) <= min(max_dev, abs(dx) * tan):
            y = (a[1] + b[1]) / 2.0
            a[1] = b[1] = y
        elif 0 < abs(dx) <= min(max_dev, abs(dy) * tan):
            x = (a[0] + b[0]) / 2.0
            a[0] = b[0] = x
    return [tuple(q) for q in p]


def code_tail(comments):
    """'P5-(04-18).03' -> '03' (the part after the last dot), else ''."""
    c = (comments or u"").strip()
    if u"." in c:
        t = c.rsplit(u".", 1)[1].strip()
        if t and len(t) <= 6:
            return t
    return u""


def _in_outline(a, pt):
    """pt (mm) inside one of the apartment's outer loops and in none of its holes."""
    for ot in a.get("outers") or []:
        if inside_loops(pt, [ot]):
            for h in a.get("holes") or []:
                if inside_loops(pt, [h]):
                    return False
            return True
    return False


def _match_area(pool, a):
    """Update: the old Area of this apartment: same code (Comments), else same Number when the
    apartment has no code, else the old Area whose point lies in the new outline."""
    if a.get("comments"):
        for ar in pool:
            if _p(ar, DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS) == a["comments"]:
                return ar
    else:
        for ar in pool:
            if (ar.Number or u"") == a["number"]:
                return ar
    for ar in pool:
        if _in_outline(a, _xy(ar.Location.Point)):
            return ar
    return None


def _curves(pts, z):
    out = []
    pts = clean(square_up(pts))
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        if math.hypot(b[0] - a[0], b[1] - a[1]) < 1.0:
            continue
        out.append(DB.Line.CreateBound(_xyz(a, z), _xyz(b, z)))
    return out


def fmt_m2(v):
    return u"%.2f m²" % v


def run(doc, uidoc=None, inputs=None):
    t0 = time.time()
    o = dict(DEFAULTS)
    o.update(inputs or {})
    lang = o.get("lang", "en")
    notes = []
    av = uidoc.ActiveView if uidoc is not None else None
    level = find_level(doc, o["level"], av)
    if level is None:
        fail(T(lang, "no_level", o["level"]))
    phase = find_phase(doc, o["phase"])
    scheme, _made = get_scheme(doc, o["scheme"], o["scheme_from"], lang, notes, False)   # made at build

    # 1-2. find + group
    rooms, doors = scan(doc, level, phase, float(o.get("calc_height_mm", 1200.0)), bool(o.get("wc_raw")))
    t_scan = time.time() - t0
    if not [d for d in doors if is_entry(d, o)]:
        # no entrance door with this model's words: another project's entrance (P4 DW04)
        for fb in o.get("entry_fallbacks") or []:
            o2 = dict(o, entry_family=list(fb.get("entry_family") or []), entry_type=list(fb.get("entry_type") or []))
            if [d for d in doors if is_entry(d, o2)]:
                o = o2
                notes.append(T(lang, "entry_used", fb.get("name") or u"?",
                               u", ".join(o["entry_family"] + o["entry_type"])))
                break
    gr = group(rooms, doors, o)
    apts = gr["apts"]
    if o.get("overrides"):                   # Pick-to-fix
        apts, n_fix = apply_overrides(apts, rooms, doors, o["overrides"], o)
        if n_fix:
            notes.append(T(lang, "fixed", n_fix))
    apts = reading_order(apts, rooms)
    if not apts:
        fail(T(lang, "no_apts", u", ".join(o["entry_family"] + o["entry_type"])))
    if gr["left"]:
        notes.append(T(lang, "rooms_left", len(gr["left"])))

    # codes from an old hand-drawn plan (any other scheme)
    src, src_areas = pick_source(doc, level, scheme, apts, rooms, o["copy_from"])
    if src is not None:
        notes.append(T(lang, "copied", src.Name))
    n_auto = 0
    for i, a in enumerate(apts):
        big = max(a["rooms"], key=lambda k: rooms[k]["m2"])
        a["pt"] = rooms[big]["pt"]
        a["src"] = None
        for ar in src_areas:
            if inside_loops(a["pt"], ar["loops"]):
                a["src"] = ar
                break
        if a["src"] is not None:
            a["number"], a["name"], a["comments"] = a["src"]["number"], a["src"]["name"], a["src"]["comments"]
        else:
            a["number"], a["name"], a["comments"] = u"%02d" % (i + 1), u"CĂN HỘ", u""
            n_auto += 1
        a["label"] = a["comments"] or a["number"]
        if len(a["entries"]) > 1:
            notes.append(T(lang, "two_entries", a["label"], len(a["entries"])))
    # Area numbers must be unique in a scheme + level: P5 hand Areas all have Number "CH",
    # so a repeated number becomes the tail of the code ('P5-(04-18).03' -> '03')
    seen = {}
    for a in apts:
        seen[a["number"]] = seen.get(a["number"], 0) + 1
    used = set()
    for a in apts:
        num = a["number"]
        if seen.get(num, 0) > 1:
            num = code_tail(a["comments"]) or num
        base, k = num, 2
        while num in used:
            num = u"%s-%d" % (base, k)
            k += 1
        used.add(num)
        a["number"] = num
    if n_auto:
        notes.append(T(lang, "auto_num", n_auto))

    # 3. outlines (geometry only, no transaction needed)
    t1 = time.time()
    shafts = shaft_loops(doc, level) if o.get("cut_shafts", True) else []
    structs = struct_loops(doc, level) if o.get("cut_structs", True) else []
    use_floors = o.get("source", "floors") == "floors"
    floors = finish_floors(doc, level, o.get("floor_prefix", u"FA_FF")) if use_floors else []
    if use_floors:
        floor_rooms(floors, rooms)
        if not floors:
            notes.append(T(lang, "no_floors", o.get("floor_prefix", u"FA_FF")))
    if floors and shafts:
        # a slab opening with the finish floor laid over it is not a technical box (DO DT keeps
        # those spots, e.g. pipe sleeves inside rooms): cut only openings no floor covers
        kept = []
        for s in shafts:
            x0, y0, x1, y1 = kp.bbox(s)
            c = ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
            covered = False
            for f in floors:
                if inside_loops(c, f["loops"]):
                    covered = True
                    break
            if not covered:
                kept.append(s)
        shafts = kept
    logias = logia_keys(rooms, doors, o, floors) if o.get("logia_walls_out", True) else set()
    # Acvn.BDT rules (options, off by default)
    wcs = {}
    if o.get("wc_raw"):
        try:
            wcs = wc_rooms(doc, level, rooms, o)
        except Exception as e:
            notes.append(u"WC rule: %s" % e)
        n_wc = 0
        for a in apts:
            for k in a["rooms"]:
                if k in wcs:
                    n_wc += 1
        notes.append(T(lang, "wc_rule", int(float(o.get("wc_raw_mm", 25.0))), n_wc))
    bands = []
    if o.get("glass_mullion"):
        try:
            bands = glass_bands(doc, level, float(o.get("glass_depth_mm", 400.0)))
        except Exception as e:
            notes.append(u"glass rule: %s" % e)
        notes.append(T(lang, "glass_rule", len(bands) // 2))
    for a in apts:
        try:
            members = set(a["rooms"])
            flags = [k in logias for k in a["rooms"]]
            pieces = [rooms[k]["loops"] for k in a["rooms"]]
            a["no_floor"], a["sills_out"], a["n_floors"] = [], 0, 0
            if floors or wcs or bands:
                pieces, flags, a["no_floor"], a["sills_out"] = apartment_pieces(
                    a, rooms, floors, doors, logias, o, wcs, bands, bool(floors))
                a["n_floors"] = len(pieces) - len(a["no_floor"])
                if not o.get("logia_walls_out", True):
                    flags = [False] * len(flags)
            # door links: logia doors first, then any door between two rooms of the apartment
            # (P4: concrete walls of the structure link between bedrooms and the living room are
            # left out as structure and split the apartment; joined back through their door the
            # same way as a logia). Only links that actually join pieces are used (_apply).
            bridges, others = [], []
            for d in doors:
                if d.get("open") and d["a"] in members and d["b"] in members and d["a"] != d["b"]:
                    lg = (d["a"] in logias) != (d["b"] in logias)
                    if not lg and not o.get("bridge_all_doors", True):
                        continue
                    br = bridge_between(d["open"], rooms[d["a"]]["loops"], rooms[d["b"]]["loops"],
                                        float(o.get("bridge_mm", 100.0)), into=float(o.get("bridge_into_mm", 60.0)))
                    if br is not None:
                        (bridges if lg else others).append(br)
            bridges = bridges + others
            outers, holes, gap_used, cnt = outline(pieces, float(o["gap_mm"]),
                                                   float(o["min_hole_m2"]), shafts, float(o["shaft_wall_mm"]),
                                                   flags, structs, bridges, o)
            a["outers"], a["holes"], a["gap"], a["shafts_cut"] = outers, holes, gap_used, cnt.get("shafts", 0)
            a["cuts"] = cnt
            a["logias"] = [rooms[k]["name"] or (u"%.2f" % rooms[k]["m2"]) for k in a["rooms"] if k in logias]
            tot = 0.0                      # plain loops: IronPython sum(<generator>) traps
            for p in outers:
                tot += abs(kp.signed_area(p))
            for p in holes:
                tot -= abs(kp.signed_area(p))
            a["calc_m2"] = tot / 1e6
            if len(outers) > 1:
                notes.append(T(lang, "pieces", a["label"], len(outers)))
        except Exception as e:
            a["outers"], a["holes"], a["calc_m2"] = [], [], 0.0
            notes.append(T(lang, "outline_fail", a["label"], u"%s" % e))
    t_outline = time.time() - t1

    report = {"version": VERSION, "level": level.Name, "phase": phase.Name, "scheme": o["scheme"],
              "source_plan": src.Name if src is not None else u"", "apartments": [], "notes": notes,
              "corridors": [rooms[k]["name"] or u"?" for k in gr["corridors"]],
              "spaces": len(rooms), "spaces_left": len(gr["left"])}
    report["level_done"] = level_done(doc, level, o["scheme"])     # the window warns before Create

    view_name = u""
    made = {"areas": 0, "kept": 0, "lines": 0, "lines_removed": 0, "tags": 0, "texts": 0, "room_lines": 0}
    fin = {}
    if not o["preview_only"]:
        import av_dien_tich_hoan_thien as ht
        z = level.Elevation
        upd = bool(o.get("update"))
        tg = DB.TransactionGroup(doc, "AV Dien tich can ho")
        tg.Start()
        try:
            tx = DB.Transaction(doc, "AV Dien tich can ho")
            tx.Start()
            scheme, _made = get_scheme(doc, o["scheme"], o["scheme_from"], lang, notes, True)
            old_areas = []
            if upd:
                # Update: the tool's own plan of this level is redrawn in place. Every boundary line
                # of the tool's scheme on this level is the tool's (hand plans are other schemes).
                view = tool_plan(doc, level, scheme)
                if view is None:
                    fail(T(lang, "no_plan", level.Name, o["scheme"]))
                view_name = view.Name
                from System.Collections.Generic import List
                ids = List[DB.ElementId]()
                for e in ht.lines_in_view(doc, view):
                    ids.Add(e.Id)
                made["lines_removed"] = ids.Count
                if ids.Count:
                    doc.Delete(ids)
                for a0 in ht.scheme_areas(doc, scheme.Id, level.Id, placed=False):
                    if a0.Location is not None:
                        old_areas.append(a0)
            else:
                old = []                    # this level already done in the tool's scheme: report, never delete
                for v in area_plans(doc, level, scheme):
                    old.append(v.Name)
                for a0 in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Areas):
                    try:
                        if a0.AreaScheme.Id == scheme.Id and a0.LevelId == level.Id:
                            fail(T(lang, "level_done", level.Name, o["scheme"], u", ".join(old)))
                    except AttributeError:
                        pass
                view = DB.ViewPlan.CreateAreaPlan(doc, scheme.Id, level.Id)
                view_name = _unique_view_name(doc, o["view_name"] or (u"MẶT BẰNG DIỆN TÍCH THÔNG THỦY CĂN HỘ " + level.Name.upper()))
                view.Name = view_name
                if src is not None:
                    try:
                        if src.ViewTemplateId != DB.ElementId.InvalidElementId:
                            view.ViewTemplateId = src.ViewTemplateId
                        else:
                            view.Scale = src.Scale
                    except Exception:
                        pass
            # settings + Pick-to-fix kept on the plan: Update / Pick-to-fix redo it the same way
            _mark(view, {"tool": "dien_tich_can_ho", "version": VERSION, "level": level.Name,
                         "inputs": mark_inputs(o), "overrides": o.get("overrides") or []})
            sp = DB.SketchPlane.Create(doc, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ(0, 0, z)))
            for a in apts:
                for lp in a["outers"] + a["holes"]:
                    for c in _curves(lp, z):
                        doc.Create.NewAreaBoundaryLine(sp, c, view)
                        made["lines"] += 1
            doc.Regenerate()
            ttype = _text_type(doc, o["text_type"], lang, notes) if (o["room_labels"] and not upd) else None
            lstyle = _line_style(doc, o["line_style"]) if (o["room_lines"] and not upd) else None
            pool = list(old_areas)
            for a in apts:
                a["area_id"] = None
                a["new"] = False
                if not a["outers"]:
                    continue
                pt = a["pt"]
                ar = _match_area(pool, a) if pool else None
                if ar is not None:          # Update: the Area stays (number, tag, user edits)
                    pool.remove(ar)
                    made["kept"] += 1
                    lp0 = ar.Location.Point
                    if not _in_outline(a, _xy(lp0)):
                        ar.Location.Move(DB.XYZ(pt[0] / FT - lp0.X, pt[1] / FT - lp0.Y, 0))
                else:
                    ar = doc.Create.NewArea(view, DB.UV(pt[0] / FT, pt[1] / FT))
                    a["new"] = True
                    made["areas"] += 1
                a["area_id"] = iv(ar.Id)
                for bip, val in ((DB.BuiltInParameter.ROOM_NAME, a["name"]),
                                 (DB.BuiltInParameter.ROOM_NUMBER, a["number"]),
                                 (DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS, a["comments"])):
                    p = ar.get_Parameter(bip)
                    if p is not None and not p.IsReadOnly and val and p.AsString() != val:
                        p.Set(val)
                if upd:
                    continue
                for k in a["rooms"]:
                    r = rooms[k]
                    if o["room_labels"]:
                        txt = (r["name"] + u"\n" if r["name"] else u"") + fmt_m2(r["m2"])
                        rp = r["pt"]
                        if k == max(a["rooms"], key=lambda kk: rooms[kk]["m2"]) and o["area_tags"] \
                                and not o.get("tag_outside", True):
                            rp = (rp[0], rp[1] - 1200.0)        # keep clear of the area tag
                        try:
                            DB.TextNote.Create(doc, view.Id, _xyz(rp, z), txt, ttype)
                            made["texts"] += 1
                        except Exception:
                            pass
                    if o["room_lines"]:
                        for lp in r["loops"]:
                            for c in _curves(lp, z):
                                try:
                                    dl = doc.Create.NewDetailCurve(view, c)
                                    if lstyle is not None:
                                        dl.LineStyle = lstyle
                                    made["room_lines"] += 1
                                except Exception:
                                    pass
            for ar in pool:
                notes.append(T(lang, "area_left", (_p(ar, DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
                                                    or ar.Number or iv(ar.Id))))
            tx.Commit()
            # finishing (Acvn.BDT): BDT_ values, tags, colours + legend, STT, schedule
            tx2 = DB.Transaction(doc, "AV Dien tich can ho - finishing")
            tx2.Start()
            by_id = {}
            els = []
            for a in apts:
                if a.get("area_id"):
                    by_id[a["area_id"]] = a
                    e = doc.GetElement(eid(a["area_id"]))
                    if e is not None:
                        els.append(e)

            def note_of(ar):
                a = by_id.get(iv(ar.Id)) or {}
                s = u"AV %s v%s | %d phòng | %d sàn" % (o["scheme"], VERSION, len(a.get("rooms") or []),
                                                     a.get("n_floors", 0))
                if a.get("fixed"):
                    s += u" | sửa căn (pick)"
                return s
            fin = ht.finish(doc, view, els, o, notes, src, note_of)
            made["tags"] = fin.get("tags", 0)
            tx2.Commit()
            tg.Assimilate()
        except Exception:
            if tg.HasStarted() and not tg.HasEnded():
                tg.RollBack()
            raise

    for a in apts:
        m2 = a["calc_m2"]
        if a.get("area_id"):
            ar = doc.GetElement(eid(a["area_id"]))
            if ar is not None:
                m2 = ar.Area * FT2
                if m2 <= 0:
                    notes.append(T(lang, "area_fail", a["label"]))
        rr = []
        rsum = 0.0
        for k in sorted(a["rooms"], key=lambda kk: -rooms[kk]["m2"]):
            rr.append([rooms[k]["name"] or u"-", round(rooms[k]["m2"], 2)])
            rsum += rooms[k]["m2"]
        report["apartments"].append({
            "code": a["label"], "number": a["number"], "name": a["name"],
            "m2": round(m2, 2), "hand_m2": round(a["src"]["m2"], 2) if a["src"] else None,
            "diff_m2": round(m2 - a["src"]["m2"], 2) if a["src"] else None,
            "rooms_m2": round(rsum, 2),
            "pieces": len(a["outers"]), "holes": len(a["holes"]), "gap_mm": round(a.get("gap", 0)),
            "shafts_cut": a.get("shafts_cut", 0), "cuts": a.get("cuts", {}), "logias": a.get("logias", []),
            "floors_used": a.get("n_floors", 0), "rooms_without_floor": a.get("no_floor", []),
            "sills_left_out": a.get("sills_out", 0), "fixed": bool(a.get("fixed")),
            "area_id": a.get("area_id"), "new": bool(a.get("new")),
            "entries": a["entries"], "rooms": rr})
        if o.get("debug_geo"):
            report["apartments"][-1]["geo"] = {
                "outers": a["outers"], "holes": a["holes"],
                "hand": a["src"]["loops"] if a["src"] else [],
                "rooms": [rooms[k]["loops"] for k in a["rooms"]]}
    if o.get("debug_geo"):
        lf = []
        for k in gr["left"]:
            r = rooms[k]
            dd = []
            for d in doors:
                if d["a"] == k or d["b"] == k:
                    dd.append([d["fam"], d["type"]])
            lf.append({"key": k, "name": r["name"], "m2": round(r["m2"], 2), "pt": r["pt"],
                       "loops": r["loops"], "doors": dd, "seps": r["seps"]})
        report["left_geo"] = lf
    report["view"] = view_name
    report["made"] = made
    report["finish"] = fin
    report["update"] = bool(o.get("update"))
    report["sec"] = {"scan": round(t_scan, 1), "outline": round(t_outline, 1), "total": round(time.time() - t0, 1)}
    return report
