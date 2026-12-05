# -*- coding: utf-8 -*-
"""skv_fire_families.py - stretchable plan families for the fire-truck paint details (user's drawing 2026-11-25:
"CHI TIET VACH SON HAI BEN DUONG CHO XE CHUA CHAY NOI BO" + "CHI TIET VACH SON BAI DO XE CHUA CHAY", 1/100;
user: "can this be model smartly? Like a rectang and it autocreate?").

Two families, plan only (1 mm flat solids, yellow material, hidden in elevations / sections, as AV_SKV_Mui ten):
  AV_SKV_Bai do xe chua chay      Parking, placed like a rectangle (origin = bottom-left corner, grips on the right /
                                  top side). Chieu dai / Chieu rong instance parameters.
      corners  = L marks, legs 1 m (Canh goc), 0.2 m wide (Rong vach; user: 0.2 m)
      short sides = one 0.5 m mark in the middle (as the drawing)
      long sides  = 0.5 m marks, as many as fit with every gap >= 5 m (Khoang cach toi thieu; user: "only rule for
                    middle mark is the minimum distance"), spread evenly; up to N_MID per side
      Kiem tra    = "OK" or a warning when the width is under 6 m (drawing: >= 6 m)
  AV_SKV_Vach duong xe chua chay  line-based (drawn along the road CENTRELINE), two rows of 1 m dashes / 2 m gaps,
                                  starting at the start of the line (user), whole dashes only; Chieu rong duong =
                                  clear width between the inner edges of the two rows, default 3.5 m (user: "3.5m is
                                  the minimum width of the road"); Kiem tra warns under 3.5 m. Up to N_DASH per row.
                                  Vach ben trai / Vach ben phai (Yes/No, instance; user 2026-11-25: "option for 1 rows
                                  only") switch each row off; left / right = looking from the start to the end of the
                                  line. With one row the width still counts from the centreline (the row stays at the
                                  road edge).
Every mark that moves is a nested family AV_SKV_O son vang (rectangle; instance parameters X0, Y0 = bottom-left
corner, Lx, Ly) whose parameters are driven by formulas of the parent, so nothing has to be re-run: stretch the
family and the marks follow. The corner L marks are drawn in the parking family itself, locked to its planes.
Colour yellow 255,204,0 ("Son phan quang mau vang"): exact colour Can xac nhan lai.
Used by the agent test (in memory) and by 06_build_xe_chua_chay.dyn (Dynamo saves the .rfa files: the pyRevit
agent blocks Save / SaveAs). Works in IronPython 2.7 and CPython 3.
2026-11-26: build_road_light = the same road family built light (one mark + a Revit array per row; user: "the
family make revit lag alot"), saved by 07_build_vach_duong_nhe.dyn into a new folder, to load over the old one.
2026-11-26: build_park_light = the parking family built light the same way (one mark + an array per long side,
spacing locked to two labelled planes), saved by 08_build_bai_do_nhe.dyn.
"""
try:
    from pyrevit.api import DB
except Exception:
    import clr
    clr.AddReference("RevitAPI")
    from Autodesk.Revit import DB

MM = 1.0 / 304.8
TDIR = r"C:\ProgramData\Autodesk\RVT 2027\Family Templates\English"
T_MARK = TDIR + r"\Metric Generic Model.rft"
T_PARK = TDIR + r"\Metric Parking.rft"
T_ROAD = TDIR + r"\Metric Generic Model line based.rft"
MARK_FAMILY = u"AV_SKV_O son vang"
PARK_FAMILY = u"AV_SKV_Bai do xe chua chay"
ROAD_FAMILY = u"AV_SKV_Vach duong xe chua chay"
MATERIAL = u"AV_SKV_Son phan quang vang"
YELLOW = (255, 204, 0)          # Can xac nhan lai
THICK = 1.0                     # mm, flat solids (plan symbol only)
BASE = 20000.0                  # nested mark: base planes 20 m from its origin, so X0 / Y0 may go down to -20 m

# rules from the drawing (mm) + user's answers 2026-11-25
MARK_W = 200.0                  # Rong vach (road dashes 0.2 m on the drawing; user: same for the parking marks)
CORNER = 1000.0                 # Canh goc
MID = 500.0                     # Vach giua
GAP_MIN = 5000.0                # Khoang cach toi thieu (drawing ">= 5m")
PARK_L = 18000.0                # default length (drawing: "theo thiet ke"; 18 m = 1+5+0.5+5+0.5+5+1, 2 middle marks)
PARK_W = 6000.0                 # default + minimum width (drawing ">= 6m")
DASH = 1000.0
DASH_GAP = 2000.0
ROAD_W = 3500.0                 # default + minimum clear width (user)
N_MID = 20                      # middle marks per long side (enough up to ~117 m)
N_DASH = 50                     # dashes per row (enough up to ~148 m; longer roads = a second piece)


# ---------------------------------------------------------------- pure rules (also used by the check picture / test)
def park_marks(L, W, T=MARK_W, C=CORNER, M=MID, S=GAP_MIN):
    """-> list of rectangles (x0, y0, x1, y1) in mm, origin bottom-left; same rule as the family formulas"""
    if L < 2 * C + 2 * S + M:
        n = 0
    else:
        n = min(N_MID, int((L - 2 * C - S) // (M + S)))
    g = (L - 2 * C - n * M) / (n + 1.0)
    out = []
    for (cx, sx) in ((0.0, 1), (L, -1)):
        for (cy, sy) in ((0.0, 1), (W, -1)):
            xa, xb = sorted((cx, cx + sx * C))
            ya, yb = sorted((cy, cy + sy * T))
            out.append((xa, ya, xb, yb))                        # leg along x
            xa, xb = sorted((cx, cx + sx * T))
            ya, yb = sorted((cy, cy + sy * C))
            out.append((xa, ya, xb, yb))                        # leg along y
    for k in range(1, n + 1):
        x = C + k * g + (k - 1) * M
        out.append((x, 0.0, x + M, T))
        out.append((x, W - T, x + M, W))
    for x in (0.0, L - T):
        out.append((x, W / 2.0 - M / 2.0, x + T, W / 2.0 + M / 2.0))
    return {"n": n, "gap": g, "rects": out}


def road_marks(length, W, T=MARK_W, D=DASH, G=DASH_GAP, left=True, right=True):
    out = []
    k = 0
    while k < N_DASH and k * (D + G) + D <= length + 1e-6:
        x = k * (D + G)
        if left:
            out.append((x, W / 2.0, x + D, W / 2.0 + T))
        if right:
            out.append((x, -W / 2.0 - T, x + D, -W / 2.0))
        k += 1
    return {"dashes_per_row": k, "rects": out}


# ---------------------------------------------------------------- Revit helpers
def _xyz(x, y):
    return DB.XYZ(x * MM, y * MM, 0.0)


def _plan_view(fd):
    for v in DB.FilteredElementCollector(fd).OfClass(DB.ViewPlan):
        if not v.IsTemplate and v.ViewType == DB.ViewType.FloorPlan:
            return v
    raise Exception("no floor plan view in the family template")


def _named_plane(fd, name):
    for p in DB.FilteredElementCollector(fd).OfClass(DB.ReferencePlane):
        if p.Name == name:
            return p
    raise Exception("reference plane %s not found in the template" % name)


def _level(fd):
    for x in DB.FilteredElementCollector(fd).OfClass(DB.Level):
        return x
    raise Exception("no level in the family template")


class _Planes(object):
    """reference planes by axis + position (mm) so faces can be locked to the plane at their position"""

    def __init__(self, fd, view):
        self.fd, self.view = fd, view
        self.x, self.y = {}, {}

    def add(self, axis, v, name=None, plane=None):
        if plane is None:
            if axis == "x":         # plane x = v (normal X)
                plane = self.fd.FamilyCreate.NewReferencePlane(_xyz(v, 3000.0), _xyz(v, -3000.0), DB.XYZ.BasisZ, self.view)
            else:
                plane = self.fd.FamilyCreate.NewReferencePlane(_xyz(-3000.0, v), _xyz(3000.0, v), DB.XYZ.BasisZ, self.view)
            if name:
                plane.Name = name
        (self.x if axis == "x" else self.y)[round(v, 3)] = plane
        return plane

    def get(self, axis, v):
        d = self.x if axis == "x" else self.y
        for k, p in d.items():
            if abs(k - v) < 0.5:
                return p
        return None

    def dim(self, axis, planes, at, label=None, lock=False, equal=False):
        """dimension across planes of one axis; at = position (mm) of the dimension line on the other axis"""
        self.fd.Regenerate()            # new planes have no geometric reference until regenerated
        ra = DB.ReferenceArray()
        pos = []
        for p in planes:
            ra.Append(p.GetReference())
            pos.append((p.BubbleEnd.X if axis == "x" else p.BubbleEnd.Y) / MM)
        a, b = min(pos), max(pos)
        if axis == "x":
            ln = DB.Line.CreateBound(_xyz(a, at), _xyz(b, at))
        else:
            ln = DB.Line.CreateBound(_xyz(at, a), _xyz(at, b))
        d = self.fd.FamilyCreate.NewDimension(self.view, ln, ra)
        if label is not None:
            d.FamilyLabel = label
        if lock:
            d.IsLocked = True
        if equal:
            d.AreSegmentsEqual = True
        return d


def _material(fd):
    solid = DB.ElementId.InvalidElementId
    for fp in DB.FilteredElementCollector(fd).OfClass(DB.FillPatternElement):
        p = fp.GetFillPattern()
        if p.IsSolidFill and p.Target == DB.FillPatternTarget.Drafting:
            solid = fp.Id
            break
    mid = None
    for m in DB.FilteredElementCollector(fd).OfClass(DB.Material):
        if m.Name == MATERIAL:
            mid = m.Id
    if mid is None:
        mid = DB.Material.Create(fd, MATERIAL)
    m = fd.GetElement(mid)
    c = DB.Color(YELLOW[0], YELLOW[1], YELLOW[2])
    m.Color = c
    m.SurfaceForegroundPatternId = solid
    m.SurfaceForegroundPatternColor = c
    m.CutForegroundPatternId = solid
    m.CutForegroundPatternColor = c
    return mid


def _extrude(fd, sp, pts, mat):
    """closed polygon (mm) -> 1 mm extrusion, plan only"""
    arr = DB.CurveArray()
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        arr.Append(DB.Line.CreateBound(_xyz(a[0], a[1]), _xyz(b[0], b[1])))
    caa = DB.CurveArrArray()
    caa.Append(arr)
    ext = fd.FamilyCreate.NewExtrusion(True, caa, sp, THICK * MM)
    ext.get_Parameter(DB.BuiltInParameter.MATERIAL_ID_PARAM).Set(mat)
    vis = DB.FamilyElementVisibility(DB.FamilyElementVisibilityType.Model)
    vis.IsShownInFrontBack = False
    vis.IsShownInLeftRight = False
    ext.SetVisibility(vis)
    return ext


def _lock_sides(fd, view, ext, planes):
    """lock every vertical side face of the extrusion to the reference plane at its position -> count locked"""
    fd.Regenerate()
    opt = DB.Options()
    opt.ComputeReferences = True
    opt.IncludeNonVisibleObjects = True
    n = 0
    for g in ext.get_Geometry(opt):
        if not isinstance(g, DB.Solid):
            continue
        for f in g.Faces:
            if not isinstance(f, DB.PlanarFace):
                continue
            nv, o = f.FaceNormal, f.Origin
            if abs(abs(nv.X) - 1.0) < 1e-6:
                p = planes.get("x", o.X / MM)
            elif abs(abs(nv.Y) - 1.0) < 1e-6:
                p = planes.get("y", o.Y / MM)
            else:
                continue
            if p is None:
                raise Exception("no plane for a face at %s" % o)
            fd.FamilyCreate.NewAlignment(view, p.GetReference(), f.Reference)
            n += 1
    return n


def _param(fm, name, spec, instance, group=None, value=None, formula=None):
    p = fm.AddParameter(name, group or DB.GroupTypeId.Data, spec, instance)
    if value is not None:
        fm.Set(p, value)
    if formula is not None:
        fm.SetFormula(p, formula)
    return p


def _start(fd, title):
    t = DB.Transaction(fd, title)
    t.Start()
    return t


def _finish(fd, t, ok):
    if ok:
        if t.Commit() != DB.TransactionStatus.Committed:
            raise Exception("Revit rolled the family back")
    elif t.HasStarted() and not t.HasEnded():
        t.RollBack()


# ---------------------------------------------------------------- nested mark: rectangle driven by X0, Y0, Lx, Ly
def build_mark(app):
    fd = app.NewFamilyDocument(T_MARK)
    t = _start(fd, "AV_SKV o son")
    ok = False
    try:
        fm = fd.FamilyManager
        if fm.CurrentType is None:
            fm.NewType(u"Vach")
        view = _plan_view(fd)
        L_ = DB.SpecTypeId.Length
        pB = _param(fm, u"Goc", L_, False, value=BASE * MM)
        pX = _param(fm, u"X0", L_, True, DB.GroupTypeId.Geometry, 0.0)
        pY = _param(fm, u"Y0", L_, True, DB.GroupTypeId.Geometry, 0.0)
        pLx = _param(fm, u"Lx", L_, True, DB.GroupTypeId.Geometry, DASH * MM)
        pLy = _param(fm, u"Ly", L_, True, DB.GroupTypeId.Geometry, MARK_W * MM)
        paX = _param(fm, u"aX", L_, True, value=BASE * MM)
        paY = _param(fm, u"aY", L_, True, value=BASE * MM)
        P = _Planes(fd, view)
        cx = _named_plane(fd, "Center (Left/Right)")
        cy = _named_plane(fd, "Center (Front/Back)")
        bx = P.add("x", -BASE, u"Goc X")
        by = P.add("y", -BASE, u"Goc Y")
        pl = P.add("x", 0.0, u"Trai")
        pr = P.add("x", DASH, u"Phai")
        pb = P.add("y", 0.0, u"Duoi")
        pt = P.add("y", MARK_W, u"Tren")
        P.dim("x", [bx, cx], -600.0, label=pB)
        P.dim("y", [by, cy], -600.0, label=pB)
        P.dim("x", [bx, pl], -900.0, label=paX)
        P.dim("y", [by, pb], -900.0, label=paY)
        P.dim("x", [pl, pr], 600.0, label=pLx)
        P.dim("y", [pb, pt], 1300.0, label=pLy)
        fm.SetFormula(paX, u"X0 + Goc")
        fm.SetFormula(paY, u"Y0 + Goc")
        sp = DB.SketchPlane.Create(fd, _level(fd).Id)
        ext = _extrude(fd, sp, [(0, 0), (DASH, 0), (DASH, MARK_W), (0, MARK_W)], _material(fd))
        locks = _lock_sides(fd, view, ext, P)
        ok = True
    finally:
        try:
            _finish(fd, t, ok)
        except Exception:
            ok = False
            raise
        finally:
            if not ok:
                fd.Close(False)
    return fd, {"locked_faces": locks}


def _load_mark(fd, fam):
    """fam = mark_fd.LoadFamily(fd), done BEFORE the parent's transaction (Revit refuses it inside one)"""
    sym = fd.GetElement(list(fam.GetFamilySymbolIds())[0])
    if not sym.IsActive:
        sym.Activate()
    return sym


def _place_mark(fd, sym, fm, level, assoc, consts, vis=None):
    """nested mark at the origin; assoc = {nested param: parent FamilyParameter}, consts = {nested param: mm}"""
    inst = fd.FamilyCreate.NewFamilyInstance(DB.XYZ.Zero, sym, level, DB.Structure.StructuralType.NonStructural)
    for name, v in consts.items():
        inst.LookupParameter(name).Set(v * MM)
    for name, fp in assoc.items():
        fm.AssociateElementParameterToFamilyParameter(inst.LookupParameter(name), fp)
    if vis is not None:
        fm.AssociateElementParameterToFamilyParameter(inst.get_Parameter(DB.BuiltInParameter.IS_VISIBLE_PARAM), vis)
    return inst


# ---------------------------------------------------------------- parking area
def build_park(app, mark_fd):
    fd = app.NewFamilyDocument(T_PARK)
    try:
        mark_fam = mark_fd.LoadFamily(fd)            # nested mark, outside any transaction
    except Exception:
        fd.Close(False)
        raise
    t = _start(fd, "AV_SKV bai do xe chua chay")
    ok = False
    rep = {}
    try:
        fm = fd.FamilyManager
        if fm.CurrentType is None:
            fm.NewType(u"Bai do xe chua chay")
        view = _plan_view(fd)
        lvl = _level(fd)
        L_, G_ = DB.SpecTypeId.Length, DB.GroupTypeId
        pL = _param(fm, u"Chieu dai", L_, True, G_.Geometry, PARK_L * MM)
        pW = _param(fm, u"Chieu rong", L_, True, G_.Geometry, PARK_W * MM)
        pT = _param(fm, u"Rong vach", L_, False, G_.Constraints, MARK_W * MM)
        pC = _param(fm, u"Canh goc", L_, False, G_.Constraints, CORNER * MM)
        pM = _param(fm, u"Vach giua", L_, False, G_.Constraints, MID * MM)
        pS = _param(fm, u"Khoang cach toi thieu", L_, False, G_.Constraints, GAP_MIN * MM)
        pWmin = _param(fm, u"Rong toi thieu", L_, False, G_.Constraints, PARK_W * MM)
        # planes: x 0 / T / C / L-C / L-T / L, y the same with W
        P = _Planes(fd, view)
        cx = P.add("x", 0.0, plane=_named_plane(fd, "Center (Left/Right)"))
        cy = P.add("y", 0.0, plane=_named_plane(fd, "Center (Front/Back)"))
        L, W, T, C = PARK_L, PARK_W, MARK_W, CORNER
        xr = P.add("x", L, u"Phai")
        yt = P.add("y", W, u"Tren")
        x1, x2 = P.add("x", T, u"Vach trai"), P.add("x", C, u"Goc trai")
        x3, x4 = P.add("x", L - C, u"Goc phai"), P.add("x", L - T, u"Vach phai")
        y1, y2 = P.add("y", T, u"Vach duoi"), P.add("y", C, u"Goc duoi")
        y3, y4 = P.add("y", W - C, u"Goc tren"), P.add("y", W - T, u"Vach tren")
        P.dim("x", [cx, xr], -1500.0, label=pL)
        P.dim("y", [cy, yt], -1500.0, label=pW)
        P.dim("x", [cx, x1], -600.0, label=pT)
        P.dim("x", [cx, x2], -1000.0, label=pC)
        P.dim("x", [x3, xr], -1000.0, label=pC)
        P.dim("x", [x4, xr], -600.0, label=pT)
        P.dim("y", [cy, y1], -600.0, label=pT)
        P.dim("y", [cy, y2], -1000.0, label=pC)
        P.dim("y", [y3, yt], -1000.0, label=pC)
        P.dim("y", [y4, yt], -600.0, label=pT)
        # rules as formulas (instance: they follow Chieu dai / Chieu rong)
        I_ = DB.SpecTypeId.Int.Integer
        need = u"2 * Canh goc + 2 * Khoang cach toi thieu + Vach giua"
        cap = u"2 * Canh goc + Khoang cach toi thieu + %d * (Vach giua + Khoang cach toi thieu)" % N_MID
        n_f = (u"if(Chieu dai < %s, 0, if(Chieu dai < %s, rounddown((Chieu dai - 2 * Canh goc - Khoang cach toi thieu)"
               u" / (Vach giua + Khoang cach toi thieu)), %d))" % (need, cap, N_MID))
        pn = _param(fm, u"So vach giua", I_, True, value=2)
        fm.SetFormula(pn, n_f)
        pg = _param(fm, u"Khoang ho", L_, True, value=5000.0 * MM,
                    formula=u"(Chieu dai - 2 * Canh goc - So vach giua * Vach giua) / (So vach giua + 1)")
        pyt = _param(fm, u"y vach tren", L_, True, value=(W - T) * MM, formula=u"Chieu rong - Rong vach")
        pxr = _param(fm, u"x vach phai", L_, True, value=(L - T) * MM, formula=u"Chieu dai - Rong vach")
        pym = _param(fm, u"y vach giua", L_, True, value=(W - MID) / 2.0 * MM, formula=u"Chieu rong / 2 - Vach giua / 2")
        pchk = _param(fm, u"Kiem tra", DB.SpecTypeId.String.Text, True, G_.IdentityData)
        fm.SetFormula(pchk, u'if(Chieu rong < Rong toi thieu, "CHUA DAT: rong < 6 m", "OK")')
        xs, vs = [], []
        for k in range(1, N_MID + 1):
            xs.append(_param(fm, u"x%02d" % k, L_, True, value=(C + k * 5000.0 + (k - 1) * MID) * MM,
                             formula=u"Canh goc + %d * Khoang ho + %d * Vach giua" % (k, k - 1)))
            vs.append(_param(fm, u"v%02d" % k, DB.SpecTypeId.Boolean.YesNo, True, value=1 if k <= 2 else 0,
                             formula=u"So vach giua > %d" % (k - 1)))
        # corner L marks, locked to the planes
        mat = _material(fd)
        sp = DB.SketchPlane.Create(fd, lvl.Id)
        locks = 0
        for (ax, sx) in ((0.0, 1), (L, -1)):
            for (ay, sy) in ((0.0, 1), (W, -1)):
                pts = [(ax, ay), (ax + sx * C, ay), (ax + sx * C, ay + sy * T), (ax + sx * T, ay + sy * T),
                       (ax + sx * T, ay + sy * C), (ax, ay + sy * C)]
                if sx * sy < 0:
                    pts.reverse()
                locks += _lock_sides(fd, view, _extrude(fd, sp, pts, mat), P)
        # middle marks = nested rectangles driven by the formulas
        sym = _load_mark(fd, mark_fam)
        nested = 0
        for k in range(N_MID):
            _place_mark(fd, sym, fm, lvl, {u"X0": xs[k], u"Lx": pM, u"Ly": pT}, {u"Y0": 0.0}, vs[k])
            _place_mark(fd, sym, fm, lvl, {u"X0": xs[k], u"Y0": pyt, u"Lx": pM, u"Ly": pT}, {}, vs[k])
            nested += 2
        _place_mark(fd, sym, fm, lvl, {u"Y0": pym, u"Lx": pT, u"Ly": pM}, {u"X0": 0.0})
        _place_mark(fd, sym, fm, lvl, {u"X0": pxr, u"Y0": pym, u"Lx": pT, u"Ly": pM}, {})
        nested += 2
        rep = {"corner_faces_locked": locks, "nested_marks": nested}
        ok = True
    finally:
        try:
            _finish(fd, t, ok)
        except Exception:
            ok = False
            raise
        finally:
            if not ok:
                fd.Close(False)
    return fd, rep


# ---------------------------------------------------------------- parking area, LIGHT version (2026-11-26)
def _set_left_reference(mark_fd):
    """nested mark: plane Trai becomes a 'Left' reference, so the parent can lock it to its own planes"""
    t = _start(mark_fd, "Trai = Left reference")
    try:
        for p in DB.FilteredElementCollector(mark_fd).OfClass(DB.ReferencePlane):
            if p.Name == u"Trai":
                p.get_Parameter(DB.BuiltInParameter.ELEM_REFERENCE_NAME).Set(int(DB.FamilyInstanceReferenceType.Left))
        t.Commit()
    except Exception:
        t.RollBack()
        raise


def _ref_left(fd, el):
    """reference of the nested mark's Trai plane; array copies come as groups holding the mark"""
    if isinstance(el, DB.Group):
        for mid in el.GetMemberIds():
            m = fd.GetElement(mid)
            if isinstance(m, DB.FamilyInstance):
                el = m
                break
    r = el.GetReferenceByName(u"Trai")
    if r is None:
        raise Exception("nested mark has no Trai reference")
    return r


def build_park_light(app, mark_fd):
    """Same family name, parameters and look as build_park, built light (user 2026-11-26: "the family make revit
    lag alot", "Yes, parking too"). Per long side ONE nested mark + a Revit array: count = So vach giua, the first
    two marks locked to the planes Vach giua dau / Vach giua thu hai (labelled x vach dau, Buoc vach giua =
    Khoang ho + Vach giua), so the marks stay evenly spread. Replaces the 40 always-present marks + x01..x20 /
    v01..v20. No 20-mark cap any more. Uses its own nested mark document (plane Trai set to a Left reference).
    Measured 2026-11-26 (P4, same run, rolled back): length change 0.96 s -> 0.33 s, width change 0.77 s ->
    0.27 s, family editor 0.42 s -> 0.17 s, place 0.25 s -> 0.46 s, copy 0.02 s both; 64 -> 26 parameters.
    9 size cases (0, 1, 2, 4, 9, 16 middle marks) give exactly park_marks."""
    _set_left_reference(mark_fd)
    fd = app.NewFamilyDocument(T_PARK)
    try:
        mark_fam = mark_fd.LoadFamily(fd)            # nested mark, outside any transaction
    except Exception:
        fd.Close(False)
        raise
    t = _start(fd, "AV_SKV bai do xe chua chay (nhe)")
    ok = False
    rep = {}
    try:
        fm = fd.FamilyManager
        if fm.CurrentType is None:
            fm.NewType(u"Bai do xe chua chay")
        view = _plan_view(fd)
        lvl = _level(fd)
        L_, G_ = DB.SpecTypeId.Length, DB.GroupTypeId
        pL = _param(fm, u"Chieu dai", L_, True, G_.Geometry, PARK_L * MM)
        pW = _param(fm, u"Chieu rong", L_, True, G_.Geometry, PARK_W * MM)
        pT = _param(fm, u"Rong vach", L_, False, G_.Constraints, MARK_W * MM)
        pC = _param(fm, u"Canh goc", L_, False, G_.Constraints, CORNER * MM)
        pM = _param(fm, u"Vach giua", L_, False, G_.Constraints, MID * MM)
        _param(fm, u"Khoang cach toi thieu", L_, False, G_.Constraints, GAP_MIN * MM)
        _param(fm, u"Rong toi thieu", L_, False, G_.Constraints, PARK_W * MM)
        # planes: x 0 / T / C / L-C / L-T / L, y the same with W (as build_park)
        P = _Planes(fd, view)
        cx = P.add("x", 0.0, plane=_named_plane(fd, "Center (Left/Right)"))
        cy = P.add("y", 0.0, plane=_named_plane(fd, "Center (Front/Back)"))
        L, W, T, C = PARK_L, PARK_W, MARK_W, CORNER
        g0 = (L - 2 * C - 2 * MID) / 3.0             # default 18 m: 2 middle marks, gaps 5 m
        xr = P.add("x", L, u"Phai")
        yt = P.add("y", W, u"Tren")
        x1, x2 = P.add("x", T, u"Vach trai"), P.add("x", C, u"Goc trai")
        x3, x4 = P.add("x", L - C, u"Goc phai"), P.add("x", L - T, u"Vach phai")
        y1, y2 = P.add("y", T, u"Vach duoi"), P.add("y", C, u"Goc duoi")
        y3, y4 = P.add("y", W - C, u"Goc tren"), P.add("y", W - T, u"Vach tren")
        P.dim("x", [cx, xr], -1500.0, label=pL)
        P.dim("y", [cy, yt], -1500.0, label=pW)
        P.dim("x", [cx, x1], -600.0, label=pT)
        P.dim("x", [cx, x2], -1000.0, label=pC)
        P.dim("x", [x3, xr], -1000.0, label=pC)
        P.dim("x", [x4, xr], -600.0, label=pT)
        P.dim("y", [cy, y1], -600.0, label=pT)
        P.dim("y", [cy, y2], -1000.0, label=pC)
        P.dim("y", [y3, yt], -1000.0, label=pC)
        P.dim("y", [y4, yt], -600.0, label=pT)
        # rules as formulas (instance: they follow Chieu dai / Chieu rong)
        need = u"2 * Canh goc + 2 * Khoang cach toi thieu + Vach giua"
        pn = _param(fm, u"So vach giua", DB.SpecTypeId.Int.Integer, True, value=2)
        fm.SetFormula(pn, u"if(Chieu dai < %s, 0, rounddown((Chieu dai - 2 * Canh goc - Khoang cach toi thieu)"
                          u" / (Vach giua + Khoang cach toi thieu)))" % need)
        _param(fm, u"Khoang ho", L_, True, value=g0 * MM,
               formula=u"(Chieu dai - 2 * Canh goc - So vach giua * Vach giua) / (So vach giua + 1)")
        pstep = _param(fm, u"Buoc vach giua", L_, True, value=(g0 + MID) * MM, formula=u"Khoang ho + Vach giua")
        px1 = _param(fm, u"x vach dau", L_, True, value=(C + g0) * MM, formula=u"Canh goc + Khoang ho")
        pyt = _param(fm, u"y vach tren", L_, True, value=(W - T) * MM, formula=u"Chieu rong - Rong vach")
        pxr = _param(fm, u"x vach phai", L_, True, value=(L - T) * MM, formula=u"Chieu dai - Rong vach")
        pym = _param(fm, u"y vach giua", L_, True, value=(W - MID) / 2.0 * MM, formula=u"Chieu rong / 2 - Vach giua / 2")
        pchk = _param(fm, u"Kiem tra", DB.SpecTypeId.String.Text, True, G_.IdentityData)
        fm.SetFormula(pchk, u'if(Chieu rong < Rong toi thieu, "CHUA DAT: rong < 6 m", "OK")')
        # corner L marks, locked to the planes
        mat = _material(fd)
        sp = DB.SketchPlane.Create(fd, lvl.Id)
        locks = 0
        for (ax, sx) in ((0.0, 1), (L, -1)):
            for (ay, sy) in ((0.0, 1), (W, -1)):
                pts = [(ax, ay), (ax + sx * C, ay), (ax + sx * C, ay + sy * T), (ax + sx * T, ay + sy * T),
                       (ax + sx * T, ay + sy * C), (ax, ay + sy * C)]
                if sx * sy < 0:
                    pts.reverse()
                locks += _lock_sides(fd, view, _extrude(fd, sp, pts, mat), P)
        sym = _load_mark(fd, mark_fam)
        # short sides: one mark each
        _place_mark(fd, sym, fm, lvl, {u"Y0": pym, u"Lx": pT, u"Ly": pM}, {u"X0": 0.0})
        _place_mark(fd, sym, fm, lvl, {u"X0": pxr, u"Y0": pym, u"Lx": pT, u"Ly": pM}, {})
        # long sides: one mark + array, first two marks locked to the planes Vach giua dau / thu hai
        pa = P.add("x", C + g0, u"Vach giua dau")
        pb = P.add("x", C + g0 + g0 + MID, u"Vach giua thu hai")
        P.dim("x", [cx, pa], -2000.0, label=px1)
        P.dim("x", [pa, pb], -2500.0, label=pstep)
        step = _xyz(g0 + MID, 0.0)
        for assoc, consts in (({u"Lx": pM, u"Ly": pT}, {u"X0": 0.0, u"Y0": 0.0}),
                              ({u"Y0": pyt, u"Lx": pM, u"Ly": pT}, {u"X0": 0.0})):
            inst = _place_mark(fd, sym, fm, lvl, assoc, consts)
            fd.Regenerate()
            DB.ElementTransformUtils.MoveElement(fd, inst.Id, _xyz(C + g0, 0.0))     # onto plane Vach giua dau
            fd.Regenerate()
            arr = DB.LinearArray.Create(fd, view, inst.Id, 2, step, DB.ArrayAnchorMember.Second)
            fd.Regenerate()
            first = fd.GetElement(list(arr.GetOriginalMemberIds())[0])
            second = fd.GetElement(list(arr.GetCopiedMemberIds())[0])
            fd.FamilyCreate.NewAlignment(view, pa.GetReference(), _ref_left(fd, first))
            fd.FamilyCreate.NewAlignment(view, pb.GetReference(), _ref_left(fd, second))
            arr.Label = pn
        rep = {"corner_faces_locked": locks, "arrays": 2, "parameters": fm.Parameters.Size}
        ok = True
    finally:
        try:
            _finish(fd, t, ok)
        except Exception:
            ok = False
            raise
        finally:
            if not ok:
                fd.Close(False)
    return fd, rep


# ---------------------------------------------------------------- fire road (line-based, along the centreline)
def build_road(app, mark_fd):
    fd = app.NewFamilyDocument(T_ROAD)
    try:
        mark_fam = mark_fd.LoadFamily(fd)            # nested mark, outside any transaction
    except Exception:
        fd.Close(False)
        raise
    t = _start(fd, "AV_SKV vach duong xe chua chay")
    ok = False
    rep = {}
    try:
        try:
            fd.OwnerFamily.FamilyCategory = fd.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Parking)
            rep["category"] = "Parking"
        except Exception as e:
            rep["category"] = "Generic Models (Parking not allowed: %s)" % e
        fm = fd.FamilyManager
        if fm.CurrentType is None:
            fm.NewType(u"Duong xe chua chay")
        view = _plan_view(fd)
        lvl = _level(fd)
        L_, G_ = DB.SpecTypeId.Length, DB.GroupTypeId
        pLen = fm.get_Parameter(u"Length")
        pW = _param(fm, u"Chieu rong duong", L_, True, G_.Geometry, ROAD_W * MM)
        pT = _param(fm, u"Rong vach", L_, False, G_.Constraints, MARK_W * MM)
        pD = _param(fm, u"Dai vach", L_, False, G_.Constraints, DASH * MM)
        pG = _param(fm, u"Khoang ho", L_, False, G_.Constraints, DASH_GAP * MM)
        _param(fm, u"Rong toi thieu", L_, False, G_.Constraints, ROAD_W * MM)
        py1 = _param(fm, u"y hang 1", L_, True, value=ROAD_W / 2.0 * MM, formula=u"Chieu rong duong / 2")
        py2 = _param(fm, u"y hang 2", L_, True, value=-(ROAD_W / 2.0 + MARK_W) * MM,
                     formula=u"-Chieu rong duong / 2 - Rong vach")
        YN = DB.SpecTypeId.Boolean.YesNo
        _param(fm, u"Vach ben trai", YN, True, G_.Graphics, 1)     # row 1 (+Y), left looking start -> end
        _param(fm, u"Vach ben phai", YN, True, G_.Graphics, 1)     # row 2 (-Y)
        pchk = _param(fm, u"Kiem tra", DB.SpecTypeId.String.Text, True, G_.IdentityData)
        fm.SetFormula(pchk, u'if(and(not(Vach ben trai), not(Vach ben phai)), "KHONG CO VACH: ca hai hang dang tat",'
                            u' if(Chieu rong duong < Rong toi thieu, "CHUA DAT: rong < 3.5 m", "OK"))')
        # width grip: two planes W apart, kept equal about the centreline
        P = _Planes(fd, view)
        cy = _named_plane(fd, "Center (Front/Back)")
        ya = P.add("y", ROAD_W / 2.0, u"Mep duong trai")
        yb = P.add("y", -ROAD_W / 2.0, u"Mep duong phai")
        try:
            P.dim("y", [yb, ya], -800.0, label=pW)
            P.dim("y", [yb, cy, ya], -400.0, equal=True)
            rep["width_grip"] = True
        except Exception as e:
            rep["width_grip"] = "no grip: %s" % e
        xs, vs, va, vb = [], [], [], []
        length0 = 1200.0
        for k in range(1, N_DASH + 1):
            xs.append(_param(fm, u"x%02d" % k, L_, True, value=(k - 1) * (DASH + DASH_GAP) * MM,
                             formula=u"%d * (Dai vach + Khoang ho)" % (k - 1)))
            vs.append(_param(fm, u"v%02d" % k, DB.SpecTypeId.Boolean.YesNo, True,
                             value=1 if (k - 1) * (DASH + DASH_GAP) + DASH <= length0 else 0,
                             formula=u"not(Length < x%02d + Dai vach)" % k))
            va.append(_param(fm, u"a%02d" % k, YN, True, value=1 if (k - 1) * (DASH + DASH_GAP) + DASH <= length0 else 0,
                             formula=u"and(Vach ben trai, v%02d)" % k))
            vb.append(_param(fm, u"b%02d" % k, YN, True, value=1 if (k - 1) * (DASH + DASH_GAP) + DASH <= length0 else 0,
                             formula=u"and(Vach ben phai, v%02d)" % k))
        sym = _load_mark(fd, mark_fam)
        for k in range(N_DASH):
            _place_mark(fd, sym, fm, lvl, {u"X0": xs[k], u"Y0": py1, u"Lx": pD, u"Ly": pT}, {}, va[k])
            _place_mark(fd, sym, fm, lvl, {u"X0": xs[k], u"Y0": py2, u"Lx": pD, u"Ly": pT}, {}, vb[k])
        rep["nested_marks"] = 2 * N_DASH
        rep["length_param"] = pLen is not None
        ok = True
    finally:
        try:
            _finish(fd, t, ok)
        except Exception:
            ok = False
            raise
        finally:
            if not ok:
                fd.Close(False)
    return fd, rep


# ---------------------------------------------------------------- fire road, LIGHT version (2026-11-26)
def build_road_light(app, mark_fd):
    """Same family name, parameters and look as build_road, built light (user 2026-11-26: "the family make revit
    lag alot"). Per row ONE nested mark + a Revit array whose count (So vach) follows Length, instead of 100 marks
    with the unused ones hidden + ~250 formulas. Revit 2027 family arrays may hold 0 or 1 members (the family
    editor still shows 2 grey placeholders; the project shows the right count). Dai vach 1000 / Khoang ho 2000
    are fixed by formula: the array step cannot follow a parameter.
    Measured 2026-11-26 (P4, rolled back): width change 2.77 s -> 0.27 s, length change 0.06 s -> 0.15 s,
    place 0.22 s -> 0.52 s; family editor 0.81 s -> 0.29 s per change; 223 -> 24 parameters."""
    fd = app.NewFamilyDocument(T_ROAD)
    try:
        mark_fam = mark_fd.LoadFamily(fd)            # nested mark, outside any transaction
    except Exception:
        fd.Close(False)
        raise
    t = _start(fd, "AV_SKV vach duong xe chua chay (nhe)")
    ok = False
    rep = {}
    try:
        try:
            fd.OwnerFamily.FamilyCategory = fd.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Parking)
            rep["category"] = "Parking"
        except Exception as e:
            rep["category"] = "Generic Models (Parking not allowed: %s)" % e
        fm = fd.FamilyManager
        if fm.CurrentType is None:
            fm.NewType(u"Duong xe chua chay")
        view = _plan_view(fd)
        lvl = _level(fd)
        L_, G_ = DB.SpecTypeId.Length, DB.GroupTypeId
        YN = DB.SpecTypeId.Boolean.YesNo
        pW = _param(fm, u"Chieu rong duong", L_, True, G_.Geometry, ROAD_W * MM)
        pT = _param(fm, u"Rong vach", L_, False, G_.Constraints, MARK_W * MM)
        pD = _param(fm, u"Dai vach", L_, False, G_.Constraints, DASH * MM, formula=u"%d" % DASH)
        _param(fm, u"Khoang ho", L_, False, G_.Constraints, DASH_GAP * MM, formula=u"%d" % DASH_GAP)
        _param(fm, u"Rong toi thieu", L_, False, G_.Constraints, ROAD_W * MM)
        py1 = _param(fm, u"y hang 1", L_, True, value=ROAD_W / 2.0 * MM, formula=u"Chieu rong duong / 2")
        py2 = _param(fm, u"y hang 2", L_, True, value=-(ROAD_W / 2.0 + MARK_W) * MM,
                     formula=u"-Chieu rong duong / 2 - Rong vach")
        pa = _param(fm, u"Vach ben trai", YN, True, G_.Graphics, 1)     # row 1 (+Y), left looking start -> end
        pb = _param(fm, u"Vach ben phai", YN, True, G_.Graphics, 1)     # row 2 (-Y)
        pchk = _param(fm, u"Kiem tra", DB.SpecTypeId.String.Text, True, G_.IdentityData)
        fm.SetFormula(pchk, u'if(and(not(Vach ben trai), not(Vach ben phai)), "KHONG CO VACH: ca hai hang dang tat",'
                            u' if(Chieu rong duong < Rong toi thieu, "CHUA DAT: rong < 3.5 m", "OK"))')
        pn = _param(fm, u"So vach", DB.SpecTypeId.Int.Integer, True, G_.Data, 1)
        fm.SetFormula(pn, u"if(Length < Dai vach, 0, rounddown((Length - Dai vach) / (Dai vach + Khoang ho)) + 1)")
        P = _Planes(fd, view)
        cy = _named_plane(fd, "Center (Front/Back)")
        ya = P.add("y", ROAD_W / 2.0, u"Mep duong trai")
        yb = P.add("y", -ROAD_W / 2.0, u"Mep duong phai")
        try:
            P.dim("y", [yb, ya], -800.0, label=pW)
            P.dim("y", [yb, cy, ya], -400.0, equal=True)
            rep["width_grip"] = True
        except Exception as e:
            rep["width_grip"] = "no grip: %s" % e
        sym = _load_mark(fd, mark_fam)
        step = DB.XYZ((DASH + DASH_GAP) * MM, 0.0, 0.0)
        for py, pv in ((py1, pa), (py2, pb)):
            inst = _place_mark(fd, sym, fm, lvl, {u"Y0": py, u"Lx": pD, u"Ly": pT}, {u"X0": 0.0}, pv)
            fd.Regenerate()
            arr = DB.LinearArray.Create(fd, view, inst.Id, 1, step, DB.ArrayAnchorMember.Second)
            arr.Label = pn
        rep["arrays"] = 2
        rep["parameters"] = fm.Parameters.Size
        ok = True
    finally:
        try:
            _finish(fd, t, ok)
        except Exception:
            ok = False
            raise
        finally:
            if not ok:
                fd.Close(False)
    return fd, rep


def save(fd, path, overwrite=False):
    """Dynamo only (the pyRevit agent blocks SaveAs)"""
    o = DB.SaveAsOptions()
    o.OverwriteExistingFile = bool(overwrite)
    fd.SaveAs(path, o)
