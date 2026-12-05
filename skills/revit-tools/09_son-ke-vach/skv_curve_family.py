# -*- coding: utf-8 -*-
"""skv_curve_family.py - corner stripe detail item 'AV_SKV_Vach tim cong', built in memory (the pyRevit agent blocks
Save/SaveAs; to keep an .rfa: load it into a project, Edit Family -> Save As, by hand).

One instance = one curved stripe (centreline corner, or an edge corner with Rong 200).
Instance parameters:  Ban kinh (radius of the stripe AXIS, default 1500)
                      Goc      (sweep angle, default 90 deg; works 2..179 deg)
                      Rong     (stripe width, default 150)
Formulas (do not edit): r1 = Ban kinh - Rong / 2, r2 = Ban kinh + Rong / 2, Nua rong = Rong / 2.
Insertion point = START of the curve on the stripe axis; the curve leaves the origin along +Y and turns towards +X
(clockwise seen from above), centre at (+Ban kinh, 0). A left-hand corner is placed from its other end.

How it holds together (tested 2026-11-19, Revit 2027): one filled region (start cap, inner arc, end cap, outer arc)
whose sketch is locked by
  - start cap on the Center (Front/Back) plane,
  - both arc centres on Center (Front/Back) + plane 'Tam' (dimension Ban kinh from Center (Left/Right)),
  - radial dims r1 / r2,
  - angular dim Goc between the two caps + end cap through the arc centre (keeps it radial),
  - dims Nua rong from Center (Left/Right) to both arc start points (stops a 180 deg flip around the centre).
Changing one value at a time always works. Changing radius AND angle by a lot in one go can be refused by Revit
("Can't draw Detail Filled Region", old shape kept) - set_shape() therefore sets width, radius, then the angle in
<= 30 deg steps.
Paint colour of the region type (187,150,2 like AV_SKV_Son tim) is a display default: Can xac nhan lai.
"""
import math
import random
from pyrevit.api import DB
from System.Collections.Generic import List

MM = 1.0 / 304.8
TEMPLATE = r"C:\ProgramData\Autodesk\RVT 2027\Family Templates\English\Metric Detail Item.rft"
CURVE_FAMILY = "AV_SKV_Vach tim cong"
REGION_TYPE = ("AV_SKV_Son tim", (187, 150, 2))
R0, G0, W0 = 1500.0, 90.0, 150.0
P_R, P_G, P_W = "Ban kinh", "Goc", "Rong"
_NS = "AVSKV.Curve_%d" % random.randint(0, 10 ** 9)  # pythonnet registers .NET types once per process


class _Quiet(DB.IFailuresPreprocessor):
    __namespace__ = _NS

    def PreprocessFailures(self, fa):
        for m in fa.GetFailureMessages():
            if m.GetSeverity() == DB.FailureSeverity.Warning:
                fa.DeleteWarning(m)
        return DB.FailureProcessingResult.Continue


def _quiet(t):
    fo = t.GetFailureHandlingOptions()
    fo.SetFailuresPreprocessor(_Quiet())
    t.SetFailureHandlingOptions(fo)


def _P(x, y):
    return DB.XYZ(x * MM, y * MM, 0)


def _on(r, deg, R=R0):
    """point at sweep `deg` on radius r, centre (R, 0), start at (R - r, 0)"""
    a = math.radians(deg)
    return _P(R - r * math.cos(a), r * math.sin(a))


def _region_type(fd):
    name, rgb = REGION_TYPE
    for t in DB.FilteredElementCollector(fd).OfClass(DB.FilledRegionType):
        if t.Name == name:
            return t
    base = list(DB.FilteredElementCollector(fd).OfClass(DB.FilledRegionType))[0]
    t = base.Duplicate(name)
    solid = [fp for fp in DB.FilteredElementCollector(fd).OfClass(DB.FillPatternElement)
             if fp.GetFillPattern().IsSolidFill][0]
    t.ForegroundPatternId = solid.Id
    t.ForegroundPatternColor = DB.Color(*rgb)
    t.BackgroundPatternId = DB.ElementId.InvalidElementId
    # (in a family a solid-fill region type is always masking - Revit refuses IsMasking = False)
    return t


def build_curve_doc(app):
    """-> (family document, info). Raises if any lock could not be made (the half-built family is closed)."""
    fd = app.NewFamilyDocument(TEMPLATE)
    if fd is None:
        raise Exception("family template not found: " + TEMPLATE)
    t = None
    try:
        view = [v for v in DB.FilteredElementCollector(fd).OfClass(DB.ViewPlan) if not v.IsTemplate][0]
        fm = fd.FamilyManager
        planes = {p.Name: p for p in DB.FilteredElementCollector(fd).OfClass(DB.ReferencePlane)}
        pv, ph = planes["Center (Left/Right)"], planes["Center (Front/Back)"]
        fc = fd.FamilyCreate

        t = DB.Transaction(fd, "AV_SKV curve: parameters, plane, region")
        t.Start()
        if fm.CurrentType is None:
            fm.CurrentType = fm.NewType("Mac dinh")
        geo = DB.GroupTypeId.Geometry
        pR = fm.AddParameter(P_R, geo, DB.SpecTypeId.Length, True)
        pG = fm.AddParameter(P_G, geo, DB.SpecTypeId.Angle, True)
        pW = fm.AddParameter(P_W, geo, DB.SpecTypeId.Length, True)
        p1 = fm.AddParameter("r1", geo, DB.SpecTypeId.Length, True)
        p2 = fm.AddParameter("r2", geo, DB.SpecTypeId.Length, True)
        pH = fm.AddParameter("Nua rong", geo, DB.SpecTypeId.Length, True)
        fm.Set(pR, R0 * MM); fm.Set(pG, math.radians(G0)); fm.Set(pW, W0 * MM)
        fm.SetFormula(p1, "%s - %s / 2" % (P_R, P_W))
        fm.SetFormula(p2, "%s + %s / 2" % (P_R, P_W))
        fm.SetFormula(pH, "%s / 2" % P_W)
        tam = fc.NewReferencePlane(_P(R0, 2000), _P(R0, -2000), DB.XYZ(0, 0, 1), view)
        tam.Name = "Tam"
        fd.Regenerate()
        ra = DB.ReferenceArray(); ra.Append(pv.GetReference()); ra.Append(tam.GetReference())
        fc.NewDimension(view, DB.Line.CreateBound(_P(0, -600), _P(R0, -600)), ra).FamilyLabel = pR
        r1, r2 = R0 - W0 / 2, R0 + W0 / 2
        loop = DB.CurveLoop()
        loop.Append(DB.Line.CreateBound(_on(r2, 0), _on(r1, 0)))
        loop.Append(DB.Arc.Create(_on(r1, 0), _on(r1, G0), _on(r1, G0 / 2)))
        loop.Append(DB.Line.CreateBound(_on(r1, G0), _on(r2, G0)))
        loop.Append(DB.Arc.Create(_on(r2, G0), _on(r2, 0), _on(r2, G0 / 2)))
        loops = List[DB.CurveLoop]()
        loops.Add(loop)
        fr = DB.FilledRegion.Create(fd, _region_type(fd).Id, view.Id, loops)
        t.Commit()

        sk = fd.GetElement(list(fr.GetDependentElements(DB.ElementClassFilter(DB.Sketch)))[0])
        t = DB.Transaction(fd, "AV_SKV curve: locks")
        t.Start()
        curves = [c for c in (fd.GetElement(i) for i in sk.GetAllElements()) if isinstance(c, DB.CurveElement)]
        lines = [c for c in curves if isinstance(c.GeometryCurve, DB.Line)]
        arcs = [c for c in curves if isinstance(c.GeometryCurve, DB.Arc)]
        if len(lines) != 2 or len(arcs) != 2:
            raise Exception("unexpected sketch: %d lines, %d arcs" % (len(lines), len(arcs)))
        flat = lambda c: all(abs(c.GeometryCurve.GetEndPoint(i).Y) < 1e-6 for i in (0, 1))
        L0 = [c for c in lines if flat(c)][0]
        L1 = [c for c in lines if c.Id != L0.Id][0]
        A1 = min(arcs, key=lambda c: c.GeometryCurve.Radius)
        A2 = max(arcs, key=lambda c: c.GeometryCurve.Radius)

        def ref(c):
            return c.GeometryCurve.Reference

        def start(a):
            g = a.GeometryCurve
            i = 0 if abs(g.GetEndPoint(0).Y) < 1e-6 else 1
            return g.GetEndPointReference(i), g.GetEndPoint(i).X

        made = []
        made.append(fc.NewAlignment(view, ph.GetReference(), ref(L0)))
        for a, par in ((A1, p1), (A2, p2)):
            cm = a.LookupParameter("Center Mark Visible")
            if cm is not None:
                cm.Set(1)
            made.append(fc.NewAlignment(view, ph.GetReference(), a.CenterPointReference))
            made.append(fc.NewAlignment(view, tam.GetReference(), a.CenterPointReference))
            g = a.GeometryCurve
            d = fc.NewRadialDimension(view, ref(a), g.Evaluate(0.5, True))
            d.FamilyLabel = par
            made.append(d)
        arc = DB.Arc.Create(_P(R0, 0), 600 * MM, math.radians(180 - G0), math.radians(180), DB.XYZ.BasisX, DB.XYZ.BasisY)
        d = fc.NewAngularDimension(view, arc, ref(L0), ref(L1))
        d.FamilyLabel = pG
        made.append(d)
        made.append(fc.NewAlignment(view, ref(L1), A1.CenterPointReference))
        for a, y in ((A1, -800), (A2, -900)):
            r, x = start(a)
            ra = DB.ReferenceArray(); ra.Append(pv.GetReference()); ra.Append(r)
            d = fc.NewDimension(view, DB.Line.CreateBound(_P(0, y), DB.XYZ(x, y * MM, 0)), ra)
            d.FamilyLabel = pH
            made.append(d)
        if any(m is None for m in made):
            raise Exception("a lock could not be made")
        _quiet(t)
        if t.Commit() != DB.TransactionStatus.Committed:
            raise Exception("locks were rolled back")
        return fd, {"region_id": fr.Id.Value, "locks": len(made)}
    except Exception:
        try:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
        except Exception:
            pass
        fd.Close(False)
        raise


# ---------- checks ----------
def region_shape(fr):
    out = []
    for cl in fr.GetBoundaries():
        for c in cl:
            if isinstance(c, DB.Arc):
                out.append(("arc", c.Radius / MM, c.Center.X / MM, c.Center.Y / MM, math.degrees(c.Length / c.Radius)))
            else:
                a, b = c.GetEndPoint(0), c.GetEndPoint(1)
                out.append(("line", a.X / MM, a.Y / MM, b.X / MM, b.Y / MM))
    return out


def shape_errors(R, G, W, shape, tol=0.6):
    """[] when the region is the stripe it should be (family coordinates, mm)"""
    bad = []
    a = math.radians(G)
    arcs = sorted([g for g in shape if g[0] == "arc"], key=lambda g: g[1])
    if len(arcs) != 2:
        return ["%d arcs" % len(arcs)]
    for g, r in zip(arcs, (R - W / 2, R + W / 2)):
        if abs(g[1] - r) > tol or abs(g[2] - R) > tol or abs(g[3]) > tol or abs(g[4] - G) > 0.05:
            bad.append(("arc", [round(v, 1) for v in g[1:]]))
    same = lambda p, q: abs(p[0] - q[0]) < tol and abs(p[1] - q[1]) < tol
    got = [[(g[1], g[2]), (g[3], g[4])] for g in shape if g[0] == "line"]
    want = [[(-W / 2, 0.0), (W / 2, 0.0)],
            [(R - r * math.cos(a), r * math.sin(a)) for r in (R - W / 2, R + W / 2)]]
    for w in want:
        if not any((same(w[0], g[0]) and same(w[1], g[1])) or (same(w[0], g[1]) and same(w[1], g[0])) for g in got):
            bad.append(("cap", [(round(p[0], 1), round(p[1], 1)) for p in w]))
    return bad


def self_test(fd, region_id, n_random=40, seed=27):
    """Flex the family: single-value edits from the default, then random corners set the stepped way.
    Leaves the family at the default shape. -> {'single': [..], 'stepped': {...}}"""
    fm = fd.FamilyManager
    par = {k: fm.get_Parameter(n) for k, n in (("R", P_R), ("G", P_G), ("W", P_W))}
    fr = fd.GetElement(DB.ElementId(region_id))
    state = {"R": R0, "G": G0, "W": W0}

    def step(k, v):
        t = DB.Transaction(fd, "flex " + k)
        t.Start()
        _quiet(t)
        fm.Set(par[k], math.radians(v) if k == "G" else v * MM)
        if t.Commit() == DB.TransactionStatus.Committed:
            state[k] = v
            return True
        return False

    def stepped(R, G, W):
        step("W", W)
        step("R", R)
        g = state["G"]
        while abs(G - g) > 1e-9:
            g += max(-30.0, min(30.0, G - g))
            if not step("G", g):
                break

    def ok(R, G, W):
        return state == {"R": R, "G": G, "W": W} and not shape_errors(R, G, W, region_shape(fr))

    single = []
    for k, vals in (("G", [5, 15, 43, 87, 133, 170, 179]), ("R", [500, 1000, 3000, 6000, 12000]), ("W", [100, 200, 300])):
        for v in vals:
            stepped(R0, G0, W0)
            step(k, v)
            single.append([k, v, ok(state["R"], state["G"], state["W"]) and state[k] == v])
    rnd = random.Random(seed)
    seq = [(1500, 90, 150), (3000, 90, 150), (1500, 43, 150), (1500, 133, 150), (2000, 15, 200), (1500, 87, 150),
           (1500, 170, 150), (5000, 5, 150), (800, 179, 200), (12000, 3, 150)]
    seq += [(rnd.choice([1000, 1500, 2000, 3000, 4500, 6000, 9000]), rnd.randint(2, 178), rnd.choice([150, 200]))
            for _ in range(n_random)]
    fails = []
    for R, G, W in seq:
        stepped(R, G, W)
        if not ok(R, G, W):
            fails.append([R, G, W])
    stepped(R0, G0, W0)
    return {"single_pass": sum(1 for s in single if s[2]), "single_total": len(single),
            "single_fail": [s[:2] for s in single if not s[2]],
            "stepped_pass": len(seq) - len(fails), "stepped_total": len(seq), "stepped_fail": fails,
            "back_to_default": ok(R0, G0, W0)}
