# -*- coding: utf-8 -*-
"""Chi tiết thang máy: the 2.5D lift door surround family (khuôn cửa thang máy).

A face-based Generic Model with NO solids: only symbolic lines on three planes, so it looks different in
plan, elevation and section 2-2 and shows nothing in 3D (test 2026-11-13, 22_chi-tiet-thang-may/04).
The lines come from the office DWG detail (22_chi-tiet-thang-may/06_profiles.json), stretched to the
sizes the user gives. To change a size, run again: the family is redrawn in place and reloaded.

Family coordinates (mm): X along the wall (+ = right when standing in the lobby facing the door,
0 = opening centre), Y up (0 = family origin = the top line of the surround, solid wall above the opening),
Z out of the wall into the lobby (0 = lobby face).
On a vertical wall face the family maps X -> along the wall, Y -> up, Z -> face normal (checked in Revit 2027).
Plane use: XY (z = 0) = elevation lines, XZ = plan lines, YZ = section 2-2 lines.

Python 2/3 (buttons run IronPython). Model changes only inside the caller's transactions, except
`ensure_family`, which loads the family (LoadFamily runs its own transaction: call it outside one).
"""
import json
import os

try:
    from pyrevit.api import DB
except ImportError:
    try:
        from pyrevit import DB
    except ImportError:          # offline tests of the pure-Python part
        DB = None

MM = 1.0 / 304.8
RFT = r"C:\ProgramData\Autodesk\RVT 2027\Family Templates\English\Metric Generic Model face based.rft"
PROFILES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..",
                        "22_chi-tiet-thang-may", "06_profiles.json")
FAMILY_PREFIX = "AV_TM_KhuonCua_"
SIZE_KEYS = ("opening_w", "door_w", "ffl", "door_h", "top", "wall_t")
# type parameters (information for schedules / tags; the lines are redrawn by the tool, not by these values)
PARAMS = (("AV_TM_Rong lo mo", "opening_w"), ("AV_TM_Rong cua", "door_w"), ("AV_TM_FFL", "ffl"),
          ("AV_TM_Cao cua", "door_h"), ("AV_TM_Cao dinh khuon", "top"), ("AV_TM_Day tuong", "wall_t"))


# ---------------------------------------------------------------- profiles (pure Python)
def load_profiles(path=None):
    with open(path or PROFILES, "rb") as f:
        return json.loads(f.read().decode("utf-8"))


def default_sizes(profile):
    """Suggested input sizes for a lift type (the DWG sizes, with the drawing-only values corrected)."""
    return dict(profile.get("defaults") or profile["sizes"])


def _pl(v, old, new):
    """Piecewise-linear map of v through knots old -> new; rigid shift beyond the end knots."""
    if v <= old[0]:
        return v - old[0] + new[0]
    if v >= old[-1]:
        return v - old[-1] + new[-1]
    for i in range(len(old) - 1):
        a, b = old[i], old[i + 1]
        if a <= v <= b:
            if b - a < 1e-9:
                return new[i]
            return new[i] + (v - a) * (new[i + 1] - new[i]) / (b - a)
    return v


def _knots(s, rx=0.0):
    """Stretch knots. rx > 0 keeps the outer rx mm inside the opening edge rigid (150TH plan: the 30 mm steel box on
    the lobby face, CT05; without it the 1460 -> 1300 squeeze made it 13 mm, user check 2026-11-16)."""
    o, d = s["opening_w"] / 2.0, s["door_w"] / 2.0
    xs = [-o, -o + rx, -d, d, o - rx, o] if rx else [-o, -d, d, o]
    return {"X": xs,
            "Y": [0.0, s["ffl"], s["ffl"] + s["door_h"], s["top"]],
            "Z": [-s["wall_t"], 0.0]}


def check_sizes(s):
    """Problems with a size row (list of texts, empty = OK)."""
    bad = []
    for k in SIZE_KEYS:
        if k not in s or s[k] is None:
            bad.append("missing %s" % k)
    if bad:
        return bad
    if s["door_w"] >= s["opening_w"]:
        bad.append("door_w must be smaller than opening_w")
    if s["ffl"] + s["door_h"] >= s["top"]:
        bad.append("ffl + door_h must be below top")
    if s["wall_t"] <= 0:
        bad.append("wall_t must be > 0")
    return bad


def _drawn(profile, kind):
    """The sizes the DWG drew one drawing to: the lift's sizes, the drawing's wall, and per-drawing overrides
    (style 150TH: the plan is drawn 1460 / 1000 / wall 400 while the elevation is 1300 / 1100 / 300)."""
    b = dict(profile["sizes"])
    b["wall_t"] = profile.get("drawn_wall_t", {}).get(kind, b["wall_t"])
    b.update(profile.get("drawn", {}).get(kind, {}))
    return b


def _expand(old, new, rigid):
    """Knots old -> new with `rigid` intervals [[a, b], ...] (drawn coords) kept at their size: inside each knot
    segment the rigid parts keep their length and only the free parts take the stretch. Used for the 150TH plan,
    where the 30x30 boxes and the 30 mm frame members must stay 30 x 30 (user's CT05, 2026-11-16: "hệ khung thép
    hộp is 30x30, in the model is drawn as rectangle")."""
    if not rigid:
        return old, new
    ko, kn = [old[0]], [new[0]]
    for i in range(len(old) - 1):
        a0, a1, b0, b1 = old[i], old[i + 1], new[i], new[i + 1]
        inside = sorted([r for r in rigid if a0 - 1e-6 <= r[0] and r[1] <= a1 + 1e-6], key=lambda r: r[0])
        rig = sum(r[1] - r[0] for r in inside)
        free_old, free_new = (a1 - a0) - rig, (b1 - b0) - rig
        s = free_new / free_old if free_old > 1e-6 and free_new > 0 else (b1 - b0) / max(a1 - a0, 1e-6)
        po, pn = a0, b0
        for r in inside:
            pn += (r[0] - po) * s
            if r[0] - po > 1e-6:
                ko.append(r[0]); kn.append(pn)
            pn += r[1] - r[0]
            ko.append(r[1]); kn.append(pn)
            po = r[1]
        if a1 - po > 1e-6:
            ko.append(a1); kn.append(b1)
        else:
            kn[-1] = b1            # a rigid part ends on the knot: the knot wins (free_new <= 0 cases)
    return ko, kn


def _axis_knots(profile, kind, sizes):
    """{axis: (old knots, new knots)} for one drawing, with its rigid parts."""
    dr = _drawn(profile, kind)
    rx = dr.get("rigid_x", 0.0)
    ko, kn = _knots(dr, rx), _knots(sizes, rx)
    rig = dr.get("rigid", {})
    return dict((ax, _expand(ko[ax], kn[ax], rig.get(ax))) for ax in ko)


def stretched(profile, sizes):
    """Profile of one lift type stretched to `sizes`. Returns {'elev'|'plan'|'side': [(u0,v0,u1,v1), ...]}
    in family coordinates with Y already shifted so the top line is y = 0."""
    axes = {"elev": ("X", "Y"), "plan": ("X", "Z"), "side": ("Z", "Y")}
    out = {}
    for kind, segs in profile["drawings"].items():
        k = _axis_knots(profile, kind, sizes)
        ko = dict((ax, v[0]) for ax, v in k.items())
        kn = dict((ax, v[1]) for ax, v in k.items())
        au, av = axes[kind]
        lst = []
        for s in segs:
            u0, v0, u1, v1 = s[0], s[1], s[2], s[3]
            u0, u1 = _pl(u0, ko[au], kn[au]), _pl(u1, ko[au], kn[au])
            v0, v1 = _pl(v0, ko[av], kn[av]), _pl(v1, ko[av], kn[av])
            if av == "Y":
                v0, v1 = v0 - sizes["top"], v1 - sizes["top"]
            if au == "Y":
                u0, u1 = u0 - sizes["top"], u1 - sizes["top"]
            lst.append((u0, v0, u1, v1))
        out[kind] = lst
    return out


# ---------------------------------------------------------------- steel boxes (nested family)
BOX_PREFIX = "AV_TM_ThepHop_"
RFT_GM = r"C:\ProgramData\Autodesk\RVT 2027\Family Templates\English\Metric Generic Model.rft"
BOX_PLANE = "AV_TM_BoxPlane"


def box_size(txt):
    """'30x60' -> (30.0, 60.0): W along the wall (X), D across it (Z)."""
    a, b = str(txt).lower().replace(" ", "").split("x")[:2]
    return float(a), float(b)


def box_places(profile, sizes):
    """[(size text, kind, (x, y, z) family coords mm, Y from the origin)] for the steel boxes of a style: the anchor
    edge mapped like the lines, size from the inputs (sizes[slot['size']], default from the DWG). Plan boxes on both
    jambs (X = W, Z = D); section boxes once (seen turned: Z = D, Y = W). Empty for styles without boxes."""
    out = []
    for kind, slots in profile.get("boxes", {}).items():
        au, av = {"plan": ("X", "Z"), "side": ("Z", "Y")}[kind]
        for sl in slots:
            txt = sizes.get(sl["size"]) or profile.get("defaults", {}).get(sl["size"], "30x30")
            w, d = box_size(txt)
            ul, vl = (w, d) if kind == "plan" else (d, w)       # box length along the drawing's u / v axes
            u0, u1, v0, v1 = sl["rect"]
            an_u, an_v = sl["anchor"]
            for sx in ((1, -1) if kind == "plan" else (1,)):
                a, b = sorted((sx * u0, sx * u1))
                if an_u == "c":
                    cu = map_value(profile, sizes, kind, au, (a + b) / 2.0)
                elif (an_u == "max") == (sx > 0):    # "max" = the outer edge (mirrored on the left jamb)
                    cu = map_value(profile, sizes, kind, au, b) - ul / 2.0
                else:
                    cu = map_value(profile, sizes, kind, au, a) + ul / 2.0
                if an_v == "c":
                    cv = map_value(profile, sizes, kind, av, (v0 + v1) / 2.0)
                elif an_v == "min":
                    cv = map_value(profile, sizes, kind, av, v0) + vl / 2.0
                else:
                    cv = map_value(profile, sizes, kind, av, v1) - vl / 2.0
                if kind == "plan":
                    xyz = (cu, 0.0, cv)
                else:
                    xyz = (0.0, cv - sizes["top"], cu)
                out.append(("%gx%g" % (w, d), kind, xyz))
    return out


def _box_family(app, fd, txt, loader):
    """Family AV_TM_ThepHop_<W>x<D> in family doc `fd`: rectangle W x D centred on its origin + both diagonals,
    symbolic lines on its level plane, work-plane based (placed on the surround's plan plane). Built and loaded
    once per size; call OUTSIDE fd's transaction. Returns the family."""
    name = BOX_PREFIX + txt
    fam = find_family(fd, name)
    if fam is not None:
        return fam
    w, d = box_size(txt)
    bd = app.NewFamilyDocument(RFT_GM)
    try:
        t = DB.Transaction(bd, "AV TM thep hop")
        t.Start()
        f = bd.OwnerFamily
        for bip, val in ((DB.BuiltInParameter.FAMILY_WORK_PLANE_BASED, 1),
                         (DB.BuiltInParameter.FAMILY_ALWAYS_VERTICAL, 0)):
            p = f.get_Parameter(bip)
            if p is not None and not p.IsReadOnly:
                p.Set(val)
        sp = DB.SketchPlane.Create(bd, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ.Zero))
        a, b = w / 2.0 * MM, d / 2.0 * MM
        pts = [DB.XYZ(-a, -b, 0), DB.XYZ(a, -b, 0), DB.XYZ(a, b, 0), DB.XYZ(-a, b, 0)]
        for i in range(4):
            bd.FamilyCreate.NewSymbolicCurve(DB.Line.CreateBound(pts[i], pts[(i + 1) % 4]), sp)
        bd.FamilyCreate.NewSymbolicCurve(DB.Line.CreateBound(pts[0], pts[2]), sp)
        bd.FamilyCreate.NewSymbolicCurve(DB.Line.CreateBound(pts[1], pts[3]), sp)
        fm = bd.FamilyManager
        if fm.CurrentType is None:
            fm.NewType(txt)
        for pname, val in (("AV_TM_Rong", w), ("AV_TM_Sau", d)):
            prm = fm.get_Parameter(pname) or fm.AddParameter(pname, DB.GroupTypeId.Data, DB.SpecTypeId.Length, False)
            fm.Set(prm, val * MM)
        t.Commit()
        fam = bd.LoadFamily(fd, loader)
    finally:
        bd.Close(False)
    t = DB.Transaction(fd, "AV TM rename thep hop")
    t.Start()
    fam.Name = name
    t.Commit()
    return fam


def _box_plane(fd, kind="plan"):
    """Reference plane hosting the nested boxes: plan = family XZ (normal Y), side = family YZ (normal X)."""
    name = BOX_PLANE if kind == "plan" else BOX_PLANE + "_Side"
    for rp in DB.FilteredElementCollector(fd).OfClass(DB.ReferencePlane):
        if rp.Name == name:
            return rp
    views = [v for v in DB.FilteredElementCollector(fd).OfClass(DB.ViewPlan) if not v.IsTemplate]
    if kind == "plan":
        a, b = DB.XYZ(-1000 * MM, 0, 0), DB.XYZ(1000 * MM, 0, 0)
    else:
        a, b = DB.XYZ(0, -1000 * MM, 0), DB.XYZ(0, 1000 * MM, 0)
    rp = fd.FamilyCreate.NewReferencePlane(a, b, DB.XYZ.BasisZ, views[0])
    rp.Name = name
    return rp


def clear_boxes(fd):
    ids = [fi.Id for fi in DB.FilteredElementCollector(fd).OfClass(DB.FamilyInstance)
           if fi.Symbol.Family.Name.startswith(BOX_PREFIX)]
    for i in ids:
        fd.Delete(i)
    return len(ids)


def place_boxes(fd, places, fams):
    """Nested box instances on the plan plane (inside fd's open transaction). places from box_places."""
    if not places:
        return 0
    planes = dict((k, _box_plane(fd, k)) for k in set(p[1] for p in places))
    fd.Regenerate()
    n = 0
    for txt, kind, xyz in places:
        sym = fd.GetElement(list(fams[txt].GetFamilySymbolIds())[0])
        if not sym.IsActive:
            sym.Activate()
            fd.Regenerate()
        # the box's own X (its W) runs along family X in plan, along family Y (up) in a section
        ref_dir = DB.XYZ.BasisX if kind == "plan" else DB.XYZ.BasisY
        fd.FamilyCreate.NewFamilyInstance(planes[kind].GetReference(), DB.XYZ(*[v * MM for v in xyz]), ref_dir, sym)
        n += 1
    return n


# ---------------------------------------------------------------- dimension chains (from the DWG dimensions)
# Positions in DWG family coordinates (mm, Y from SFL), read from the layout's dimensions (02_sizes-from-dwg.md,
# dims_model.py). Each chain: (view key, axis, positions, side, level). axis = the axis the chain measures along;
# side = where the dimension line goes ('min' / 'max' of the drawing on the other axis); level 1 = detail chain,
# 2 = overall chain further out. A named reference plane is made in the family at each position (stretched to the
# user's sizes like the lines), so the project can dimension the 2D-only family.
DIM_CHAINS = {
    "TM": [
        ("elev", "X", [-600, -550, -500, 500, 550, 600], "min", 1),        # VP11 50 50 1000 50 50
        ("elev", "X", [-600, 600], "min", 2),                              # 1200 = lỗ mở
        ("elev", "Y", [0, 50, 2150, 2650], "min", 1),                      # 50 2100 500
        ("elev", "Y", [0, 2650], "min", 2),                                # 2650 SFL -> CH
        ("plan", "X", [-600, -550, -500, 500, 550, 600], "max", 1),        # VP12 along the door
        ("plan", "X", [-600, 600], "max", 2),
        ("side", "Y", [0, 50, 2150, 2300, 2650], "min", 1),                # VP10 50 2100 150 350
        ("side", "Y", [0, 2650], "min", 2),
        ("side", "Z", [-300, 0, 45], "min", 1),                            # wall 300 + 45
        ("d_elev", "X", [-600, -500, 0, 500, 600], "min", 1),              # VP7 100 500 500 100
        ("d_elev", "X", [-600, 600], "min", 2),
        ("d_elev", "Y", [2150, 2195, 2605, 2650], "max", 1),               # 45 410 45
        ("d_elev", "Y", [2150, 2650], "max", 2),                           # 500
        ("d_side", "Z", [-300, -280.3, -245.3, -35, 0, 35], "min", 1),     # VP9 19.7 35 210.3 35 35
        ("d_side", "Z", [-300, 35], "min", 2),                             # 335
        ("d_side", "Y", [2150, 2155, 2190, 2195, 2265, 2300, 2603.9, 2608.9, 2643.9, 2648.9], "max", 1),
        ("d_plan", "Z", [-299.7, -284.7, 20.2, 35.2], "min", 1),           # VP6 15 305 15
        ("d_plan", "Z", [-299.7, 35.2], "min", 2),                         # 335
        ("d_plan", "X", [500, 551.8, 600], "max", 1),                      # 51.8 48.2
        ("d_plan", "X", [505.9, 520.9, 585, 600], "min", 1),               # 15 64.1 15
    ],
    "TMR": [
        ("elev", "X", [-600, -575, -455, 455, 575, 600], "min", 1),        # VP5 25 120 910 120 25
        ("elev", "X", [-600, 600], "min", 2),
        ("elev", "Y", [0, 50, 2150, 2450], "min", 1),                      # 50 2100 300
        ("elev", "Y", [0, 2450], "min", 2),
        ("plan", "X", [-600, -575, -450, 450, 575, 600], "max", 1),        # VP1 25 125 900 125 25
        ("plan", "X", [-600, 600], "max", 2),
        ("side", "Y", [0, 50, 2150, 2450], "min", 1),                      # VP4 50 2100 300
        ("d_side", "Z", [-340, -320, -305, 10, 25, 30], "min", 1),         # VP3 20 15 315 15 5 (drawn wall 340)
        ("d_side", "Z", [-340, 30], "min", 2),                             # 370
        ("d_side", "Y", [2150, 2155, 2170, 2285, 2300], "min", 1),         # 5 15 115 15 (150)
        ("d_side", "Y", [2150, 2155, 2170, 2435, 2450], "max", 1),         # 5 15 265 15 (300)
        ("d_plan", "Z", [-280, -265, 10, 25], "min", 1),                   # VP2 15 275 15
        ("d_plan", "Z", [-280, 25], "min", 2),                             # 305
        ("d_plan", "X", [-600, -585, -472, -457], "min", 1),               # 15 113 15 (143)
        ("d_plan", "X", [-600, -575, -450], "max", 1),                     # 25 125 (150)
    ],
    # style 150TH (A-07.00, 14_dwg-read-150TH, scratch dimchains.py): chains only on the right / top as in the DWG
    "150TH": [
        ("plan_walls", "X", [-700, 700], "max", 1),                        # VP3 700 | 1400 | ...: cladding frame
        ("d_plan", "X", [700, 730], "max", 1),                             # CT05 30 (mirrored: right jamb)
        ("d_plan", "Z", [0, 30, 50], "max", 1),                            # CT05 30 20
        ("d_plan", "Z", [-400, 0, 50], "max", 2),                          # CT05 400 (theo chiều dày tường) 50
        ("d_plan", "Z", [0, 60], "min", 1, {"edge": -54.0}),               # CT05 60, line between notes and box
        ("elev", "Y", [0, 50, 2150, 2550], "max", 1),                      # VP5 50 2100 400
        ("elev", "Y", [0, 2550], "max", 2),                                # 2550 SFL -> CH
        ("side", "Y", [0, 50, 2150, 2300], "max", 1),                      # VP4 50 2100 150
        ("side", "Y", [0, 2300], "max", 2),                                # 2300 SFL -> lintel
    ],
    "150TH_T1": [
        ("plan_walls", "X", [-700, 700], "max", 1),
        ("d_plan", "X", [700, 730], "max", 1),
        ("d_plan", "Z", [0, 30, 50], "max", 1),
        ("d_plan", "Z", [-400, 0, 50], "max", 2),
        ("d_plan", "Z", [0, 60], "min", 1, {"edge": -54.0}),
        ("elev", "X", [-650, 650], "max", 1),                              # VP7 1300
        ("elev", "Y", [0, 50, 2150, 2350, 3550], "max", 1),                # 50 2100 200 1200
        ("elev", "Y", [0, 3550], "max", 2),                                # 3550
        ("side", "Y", [0, 50, 2150, 2300], "max", 1),                      # VP6 50 2100 150
        ("side", "Y", [0, 2300], "max", 2),
        # CHI TIẾT 07 (VP10): 34 41 50 x 23 41 34 (the DWG writes the edge strips as 340 / 410: Cần xác nhận lại)
        ("d_elev", "X", [-650, -616, -575] + [-525 + 50 * i for i in range(22)] + [575, 616, 650], "max", 1),
        ("d_elev", "X", [-650, 650], "max", 2),
        ("d_elev", "Y", [2350, 2390, 2410, 2490, 2510, 2590, 2610, 2690, 2710, 2785, 2815, 2885, 2915, 2985, 3015,
                         3075, 3125, 3175, 3225, 3275, 3325, 3375, 3425, 3475, 3525, 3550], "min", 1),
        ("d_elev", "Y", [2350, 3550], "min", 2),                           # 1200
        # CHI TIẾT 08 (VP11)
        ("d_side", "Y", [2155, 2185, 2318, 2348], "max", 1),               # 30 133 30
        ("d_side", "Y", [2150, 2353.3], "max", 2),                         # 203.2
        ("d_side", "Y", [2150, 2300], "min", 1),                           # 150
        ("d_side", "Z", [0, 40, 60], "max", 1),                            # 40 20
        ("d_side", "Z", [0, 60], "max", 2),                                # 60
        ("d_side", "Z", [0, 60], "min", 1),                                # 60
    ],
}
KIND_OF = {"elev": "elev", "plan": "plan", "side": "side", "d_elev": "elev", "d_side": "side", "d_plan": "plan",
           "plan_walls": "plan"}     # plan_walls: planes for the plan's wall chain (av_tm_annotate.add_wall_dims)
PLANE_PREFIX = "AV_TM_"


def plane_name(axis, base):
    return "%s%s_%s" % (PLANE_PREFIX, axis, ("%.1f" % base).replace("-", "m"))


def map_value(profile, sizes, kind, axis, v):
    """DWG family coordinate -> the user's sizes (same stretch as the lines). Y stays measured from SFL."""
    ko, kn = _axis_knots(profile, kind, sizes)[axis]
    return _pl(v, ko, kn)


def plane_list(profile, sizes, lift):
    """{name: (axis, value mm)} of the reference planes for one lift type (value: stretched; Y from the origin)."""
    out = {}
    for ch in DIM_CHAINS.get(lift, []):
        view, axis, pos = ch[0], ch[1], ch[2]
        kind = KIND_OF[view]
        for p in pos:
            name = plane_name(axis, p)
            if name in out:
                continue
            v = map_value(profile, sizes, kind, axis, p)
            if axis == "Y":
                v -= sizes["top"]
            out[name] = (axis, v)
    return out


def ensure_planes(fd, planes):
    """Create / move the named reference planes in family doc `fd` (inside a transaction). Existing planes are
    moved, never deleted, so project dimensions on them survive a redraw. Returns counts."""
    views = [v for v in DB.FilteredElementCollector(fd).OfClass(DB.View) if not v.IsTemplate]
    plan = [v for v in views if isinstance(v, DB.ViewPlan)][0]
    front = [v for v in views if isinstance(v, DB.ViewSection)]
    front = front[0] if front else plan
    have = {}
    for rp in DB.FilteredElementCollector(fd).OfClass(DB.ReferencePlane):
        if rp.Name.startswith(PLANE_PREFIX):
            have[rp.Name] = rp
    n = {"created": 0, "moved": 0, "strong_failed": 0}
    L = 3000.0
    for name, (axis, v) in planes.items():
        if axis == "X":
            a, b, cut, view = DB.XYZ(v * MM, -L * MM, 0), DB.XYZ(v * MM, 500 * MM, 0), DB.XYZ.BasisZ, front
        elif axis == "Y":
            a, b, cut, view = DB.XYZ(-1000 * MM, v * MM, 0), DB.XYZ(1000 * MM, v * MM, 0), DB.XYZ.BasisZ, front
        else:
            a, b, cut, view = DB.XYZ(-1000 * MM, 0, v * MM), DB.XYZ(1000 * MM, 0, v * MM), DB.XYZ.BasisY, plan
        rp = have.get(name)
        if rp is None:
            rp = fd.FamilyCreate.NewReferencePlane(a, b, cut, view)
            rp.Name = name
            n["created"] += 1
        else:
            d = rp.GetPlane().Origin
            cur = {"X": d.X, "Y": d.Y, "Z": d.Z}[axis] / MM
            if abs(cur - v) > 0.01:
                delta = {"X": DB.XYZ((v - cur) * MM, 0, 0), "Y": DB.XYZ(0, (v - cur) * MM, 0),
                         "Z": DB.XYZ(0, 0, (v - cur) * MM)}[axis]
                DB.ElementTransformUtils.MoveElement(fd, rp.Id, delta)
                n["moved"] += 1
        try:
            p = rp.get_Parameter(DB.BuiltInParameter.ELEM_REFERENCE_NAME)
            if p and p.AsInteger() != 13:
                p.Set(13)          # Strong Reference: the project can dimension it
        except Exception:
            n["strong_failed"] += 1
    return n


# ---------------------------------------------------------------- family document
def _xyz(kind, u, v):
    if kind == "elev":
        return DB.XYZ(u * MM, v * MM, 0.0)
    if kind == "plan":
        return DB.XYZ(u * MM, 0.0, v * MM)
    return DB.XYZ(0.0, v * MM, u * MM)          # side: u = Z, v = Y


def _planes(fd):
    return {"elev": DB.SketchPlane.Create(fd, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ.Zero)),
            "plan": DB.SketchPlane.Create(fd, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisY, DB.XYZ.Zero)),
            "side": DB.SketchPlane.Create(fd, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisX, DB.XYZ.Zero))}


_FIXED = []          # Revit messages handled by the family transaction's preprocessor (reported in the counts)


def _preprocess(fa):
    """Family transaction: warnings (lines overlap) are noted and dropped; an error Revit can fix itself is fixed
    with Revit's own resolution. Case: "Can't keep elements joined" on squeezed corners of the plan's steel boxes
    (150TH_T1, door 900, 2026-11-16) -> Revit unjoins those two lines; nothing is deleted."""
    res = DB.FailureProcessingResult.Continue
    for f in fa.GetFailureMessages():
        try:
            txt = f.GetDescriptionText()
        except Exception:
            txt = "?"
        if f.GetSeverity() == DB.FailureSeverity.Warning:
            _FIXED.append("warning: " + txt)
            fa.DeleteWarning(f)
        elif f.HasResolutions():
            _FIXED.append("fixed by Revit: " + txt)
            fa.ResolveFailure(f)
            res = DB.FailureProcessingResult.ProceedWithCommit
    return res


def _guard():
    """IFailuresPreprocessor class, registered once per Revit session (pythonnet can't register it twice)."""
    import sys
    cls = getattr(sys, "_av_tm_family_guard", None)
    if cls is not None:
        return cls
    try:
        if sys.platform == "cli":
            class _Guard(DB.IFailuresPreprocessor):
                def PreprocessFailures(self, fa):
                    return _preprocess(fa)
        else:
            class _Guard(DB.IFailuresPreprocessor):
                __namespace__ = "AVTMFamilyGuard"

                def PreprocessFailures(self, fa):
                    return sys.modules["av_tm_family"]._preprocess(fa)
        sys._av_tm_family_guard = _Guard
        return _Guard
    except Exception:
        return None


def draw(fd, drawings, short_mm=0.9):
    """Draw the stretched lines into family doc `fd` (inside an open transaction). Returns counts."""
    sps = _planes(fd)
    n = {"elev": 0, "plan": 0, "side": 0, "skipped": 0}
    for kind, segs in drawings.items():
        for (u0, v0, u1, v1) in segs:
            if ((u1 - u0) ** 2 + (v1 - v0) ** 2) ** 0.5 < short_mm:
                n["skipped"] += 1
                continue
            try:
                fd.FamilyCreate.NewSymbolicCurve(DB.Line.CreateBound(_xyz(kind, u0, v0), _xyz(kind, u1, v1)), sps[kind])
                n[kind] += 1
            except Exception:
                n["skipped"] += 1
    return n


def clear(fd):
    ids = [c.Id for c in DB.FilteredElementCollector(fd).OfClass(DB.CurveElement)
           if isinstance(c, DB.SymbolicCurve)]
    for i in ids:
        fd.Delete(i)
    return len(ids)


def set_params(fd, sizes, lift):
    fm = fd.FamilyManager
    if fm.CurrentType is None:
        fm.NewType(lift)
    for name, key in PARAMS:
        p = fm.get_Parameter(name)
        if p is None:
            p = fm.AddParameter(name, DB.GroupTypeId.Data, DB.SpecTypeId.Length, False)
        fm.Set(p, float(sizes[key]) * MM)


def find_family(doc, name):
    for f in DB.FilteredElementCollector(doc).OfClass(DB.Family):
        if f.Name == name:
            return f
    return None


def _loader():
    from pyrevit.revit.db.create import FamilyLoaderOptionsHandler
    return FamilyLoaderOptionsHandler()


def ensure_family(doc, app, lift, sizes, profiles=None):
    """Create or redraw family AV_TM_KhuonCua_<lift> in `doc` for `sizes`. Call OUTSIDE a project transaction.
    Returns dict(name, family_id, created, counts). The existing family is edited in place (same name),
    so placed instances keep their position."""
    bad = check_sizes(sizes)
    if bad:
        raise ValueError("; ".join(bad))
    profiles = profiles or load_profiles()
    if lift not in profiles:
        raise ValueError("no profile for lift type %s (have %s)" % (lift, ", ".join(sorted(profiles))))
    drawings = stretched(profiles[lift], sizes)
    name = FAMILY_PREFIX + lift
    fam = find_family(doc, name)
    created = fam is None
    if not created:
        # never edit / close a family the user has open in the Family Editor (EditFamily would hand us that doc)
        for d in app.Documents:
            if d.IsFamilyDocument and d.Title.split(".")[0] == name:
                raise RuntimeError("close the Family Editor window of %s first (it is open in Revit)" % name)
    fd = app.NewFamilyDocument(RFT) if created else doc.EditFamily(fam)
    t = None
    try:
        # nested steel boxes: one small family per size, loaded into the surround before its transaction
        places = box_places(profiles[lift], sizes)
        loader = _loader()
        fams = dict((txt, _box_family(app, fd, txt, loader)) for txt in sorted(set(p[0] for p in places)))
        t = DB.Transaction(fd, "AV TM khuon cua")
        t.Start()
        del _FIXED[:]
        g = _guard()
        if g is not None:
            fo = t.GetFailureHandlingOptions()
            fo.SetFailuresPreprocessor(g())
            t.SetFailureHandlingOptions(fo)
        removed = 0 if created else clear(fd)
        boxes_removed = 0 if created else clear_boxes(fd)
        counts = draw(fd, drawings)
        counts["boxes"] = place_boxes(fd, places, fams)
        counts["boxes_removed"] = boxes_removed
        counts["planes"] = ensure_planes(fd, plane_list(profiles[lift], sizes, lift))
        set_params(fd, sizes, lift)
        t.Commit()
        counts["removed"] = removed
        counts["revit"] = list(_FIXED)
        loaded = fd.LoadFamily(doc, loader)
    finally:
        if t is not None and t.GetStatus() == DB.TransactionStatus.Started:
            t.RollBack()
        fd.Close(False)
    if created:
        t = DB.Transaction(doc, "AV TM rename family")
        t.Start()
        loaded.Name = name
        t.Commit()
    fam = find_family(doc, name)
    return {"name": name, "family_id": fam.Id.Value if hasattr(fam.Id, "Value") else fam.Id.IntegerValue,
            "created": created, "counts": counts}


# ---------------------------------------------------------------- placing
def lobby_face(wall, lobby_pt):
    """(Reference, PlanarFace) of the wall side face that looks towards lobby_pt (XYZ)."""
    best = None
    for side in (DB.ShellLayerType.Exterior, DB.ShellLayerType.Interior):
        for r in DB.HostObjectUtils.GetSideFaces(wall, side):
            f = wall.GetGeometryObjectFromReference(r)
            if not isinstance(f, DB.PlanarFace):
                continue
            d = (lobby_pt - f.Origin).DotProduct(f.FaceNormal)
            if d > 0 and (best is None or d < best[0]):
                best = (d, r, f)
    return (best[1], best[2]) if best else (None, None)


def place(doc, symbol, wall, centre_pt, lobby_pt, sfl_z, sizes):
    """Place one surround on `wall` (inside an open transaction). centre_pt = any point on the opening's
    centre line (plan), lobby_pt = a point in the lobby, sfl_z = SFL height (feet). Returns the instance."""
    ref, face = lobby_face(wall, lobby_pt)
    if ref is None:
        raise ValueError("no wall face towards the lobby point")
    n = face.FaceNormal
    o = face.Origin
    # project the centre onto the face plane, at the top line height
    c = DB.XYZ(centre_pt.X, centre_pt.Y, 0.0)
    c = c - n.Multiply((c - DB.XYZ(o.X, o.Y, 0.0)).DotProduct(DB.XYZ(n.X, n.Y, 0.0)))
    loc = DB.XYZ(c.X, c.Y, sfl_z + sizes["top"] * MM)
    right = DB.XYZ(-n.Y, n.X, 0.0)               # family +X: right-hand side seen from the lobby
    if not symbol.IsActive:
        symbol.Activate()
        doc.Regenerate()
    return doc.Create.NewFamilyInstance(ref, loc, right, symbol)
