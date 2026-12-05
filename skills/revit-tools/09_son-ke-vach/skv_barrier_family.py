# -*- coding: utf-8 -*-
"""skv_barrier_family.py - plan symbol of the steel guard bar 'SAT D=60MM' between two flanges 'Mat bich 120X120MM',
bolts 'Bat oc D=8mm' (user's sketch, 2026-11-25: "can you make a parking family that look like this?"; user: "i only
need the 2d plan view", separate family, not loaded into a model).

Family: Parking category (Metric Parking.rft), level-based, plan symbol only: flange outlines + bolts = symbolic
lines (plan only); bar bands = 1 mm flat solids with yellow / grey materials (a model family cannot hold filled
regions), hidden in elevations / sections (still a 1 mm sliver in 3D).
  origin   = middle of the bar; X along the bar, Y across
  flanges  = 120 x 120 outlines, outer edges 1200 apart (the sketch's 1200 dimension runs edge to edge), centres +-540
  bolts    = 4 circles D 8 per flange, 15 mm in from the flange edges (position read off the sketch: Can xac nhan lai)
  bar      = 60 wide, round ends (R 30) centred on the flange centres; drawn OVER the flanges (inner flange edge hidden
             under the bar, as in the sketch)
  bands    = alternating yellow / grey, 200 mm, grey band in the middle, yellow at both ends (7 bands, as the sketch);
             colours from the sketch (yellow 255,204,0 / grey 128,128,128): real paint colours Can xac nhan lai
Used by the agent test (in memory) and by 05_build_thanh_chan.dyn (Dynamo saves the .rfa: the pyRevit agent blocks
every Save / SaveAs). Works in IronPython 2.7 and CPython 3.
"""
import math

try:
    from pyrevit.api import DB
except Exception:
    import clr
    clr.AddReference("RevitAPI")
    from Autodesk.Revit import DB

MM = 1.0 / 304.8
TEMPLATE = r"C:\ProgramData\Autodesk\RVT 2027\Family Templates\English\Metric Parking.rft"
FAMILY = u"AV_SKV_Thanh chan D60"          # name = file name when saved (Can xac nhan lai)
TYPE = u"1200"
LENGTH = 1200.0                            # flange outer edge to outer edge
FLANGE = 120.0
BOLT_D = 8.0
BOLT_IN = 15.0                             # bolt centre from the flange edges (Can xac nhan lai)
BAR_W = 60.0
BAND = 200.0
YELLOW = (255, 204, 0)
GREY = (128, 128, 128)
MATERIALS = ((u"AV_SKV_Thanh chan vang", YELLOW), (u"AV_SKV_Thanh chan xam", GREY))
THICK = 1.0                                # mm, flat band solids (plan symbol only)


def geometry():
    """pure data (mm): flange outlines, bolt circles, bar bands -> also used to draw the check picture"""
    fc = LENGTH / 2.0 - FLANGE / 2.0                       # flange centre 540
    h, r = FLANGE / 2.0, BAR_W / 2.0
    flanges = []
    for s in (-1.0, 1.0):
        cx = s * fc
        xo, xi = cx + s * h, cx - s * h                    # outer / inner edge x
        # inner edge split around the bar (hidden under it)
        flanges.append([((xi, h), (xo, h)), ((xo, h), (xo, -h)), ((xo, -h), (xi, -h)),
                        ((xi, -h), (xi, -r)), ((xi, r), (xi, h))])
    bolts = []
    for s in (-1.0, 1.0):
        cx = s * fc
        for bx in (cx - h + BOLT_IN, cx + h - BOLT_IN):
            for by in (-h + BOLT_IN, h - BOLT_IN):
                bolts.append((bx, by, BOLT_D / 2.0))
    # bands: middle band grey, centred; edges at +-100, +-300, +-500 ...; last band runs into the round end
    edges = []
    x = BAND / 2.0
    while x < fc - 1e-6:
        edges.append(x)
        x += BAND
    cuts = sorted([-e for e in edges] + edges)
    xs = [-fc] + cuts + [fc]
    bands = []
    n = len(xs) - 1
    for i in range(n):
        colour = "grey" if (i - n // 2) % 2 == 0 else "yellow"
        bands.append({"x0": xs[i], "x1": xs[i + 1], "colour": colour, "cap_left": i == 0, "cap_right": i == n - 1})
    return {"flanges": flanges, "bolts": bolts, "bands": bands, "bar_r": r, "flange_c": fc}


def _xyz(p):
    return DB.XYZ(p[0] * MM, p[1] * MM, 0.0)


def _band_loop(b, r):
    """one band as a closed CurveLoop (round end where the band is the first / last)"""
    x0, x1 = b["x0"], b["x1"]
    cl = DB.CurveLoop()
    pts = []
    cl.Append(DB.Line.CreateBound(_xyz((x0, -r)), _xyz((x1, -r))))
    if b["cap_right"]:
        cl.Append(DB.Arc.Create(_xyz((x1, -r)), _xyz((x1, r)), _xyz((x1 + r, 0.0))))
    else:
        cl.Append(DB.Line.CreateBound(_xyz((x1, -r)), _xyz((x1, r))))
    cl.Append(DB.Line.CreateBound(_xyz((x1, r)), _xyz((x0, r))))
    if b["cap_left"]:
        cl.Append(DB.Arc.Create(_xyz((x0, r)), _xyz((x0, -r)), _xyz((x0 - r, 0.0))))
    else:
        cl.Append(DB.Line.CreateBound(_xyz((x0, r)), _xyz((x0, -r))))
    return cl


def _solid_fill(fd):
    for fp in DB.FilteredElementCollector(fd).OfClass(DB.FillPatternElement):
        p = fp.GetFillPattern()
        if p.IsSolidFill and p.Target == DB.FillPatternTarget.Drafting:
            return fp.Id
    return DB.ElementId.InvalidElementId


def _materials(fd):
    """yellow / grey materials whose SURFACE pattern is a solid fill of the colour (what a plan view shows)"""
    solid = _solid_fill(fd)
    out = {}
    for name, rgb in MATERIALS:
        mid = None
        for m in DB.FilteredElementCollector(fd).OfClass(DB.Material):
            if m.Name == name:
                mid = m.Id
        if mid is None:
            mid = DB.Material.Create(fd, name)
        m = fd.GetElement(mid)
        c = DB.Color(rgb[0], rgb[1], rgb[2])
        m.Color = c
        m.SurfaceForegroundPatternId = solid
        m.SurfaceForegroundPatternColor = c
        m.CutForegroundPatternId = solid
        m.CutForegroundPatternColor = c
        out["yellow" if rgb == YELLOW else "grey"] = mid
    return out


def build(app, template=None):
    """new family document in memory with the plan symbol. -> (family doc, report). Caller saves / closes it.
    A model family (Parking) cannot hold filled regions (Revit: "The document is a 3d model family"), so the bar
    bands are 1 mm flat extrusions with yellow / grey materials (as AV_SKV_Mui ten / Go giam toc), hidden in
    elevations / sections; flanges and bolts are symbolic lines (plan only)."""
    fd = app.NewFamilyDocument(template or TEMPLATE)
    if fd is None:
        raise Exception("family template not found: %s" % (template or TEMPLATE))
    g = geometry()
    rep = {"lines": 0, "bands": 0}
    t = DB.Transaction(fd, "AV_SKV thanh chan D60")
    t.Start()
    try:
        fm = fd.FamilyManager
        if fm.CurrentType is None:
            fm.NewType(TYPE)
        lvl = None
        for x in DB.FilteredElementCollector(fd).OfClass(DB.Level):
            lvl = x
            break
        sp = DB.SketchPlane.Create(fd, lvl.Id)
        # flange outlines + bolts: symbolic lines (plan only)
        for fl in g["flanges"]:
            for a, b in fl:
                fd.FamilyCreate.NewSymbolicCurve(DB.Line.CreateBound(_xyz(a), _xyz(b)), sp)
                rep["lines"] += 1
        for bx, by, br in g["bolts"]:
            c = _xyz((bx, by))
            for a0, a1 in ((0.0, math.pi), (math.pi, 2.0 * math.pi)):
                fd.FamilyCreate.NewSymbolicCurve(DB.Arc.Create(c, br * MM, a0, a1, DB.XYZ.BasisX, DB.XYZ.BasisY), sp)
                rep["lines"] += 1
        # bar bands: 1 mm extrusions, plan view only (not in elevations / sections)
        mats = _materials(fd)
        vis = DB.FamilyElementVisibility(DB.FamilyElementVisibilityType.Model)
        vis.IsShownInFrontBack = False
        vis.IsShownInLeftRight = False
        for b in g["bands"]:
            arr = DB.CurveArray()
            for cv in _band_loop(b, g["bar_r"]):
                arr.Append(cv)
            caa = DB.CurveArrArray()
            caa.Append(arr)
            ext = fd.FamilyCreate.NewExtrusion(True, caa, sp, THICK * MM)
            ext.get_Parameter(DB.BuiltInParameter.MATERIAL_ID_PARAM).Set(mats[b["colour"]])
            ext.SetVisibility(vis)
            rep["bands"] += 1
        if t.Commit() != DB.TransactionStatus.Committed:
            raise Exception("Revit rolled the family drawing back")
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        fd.Close(False)
        raise
    rep["band_list"] = ["%s %d..%d" % (b["colour"], b["x0"], b["x1"]) for b in g["bands"]]
    return fd, rep


def save(fd, path, overwrite=False):
    """Dynamo / button only (the pyRevit agent blocks SaveAs)"""
    o = DB.SaveAsOptions()
    o.OverwriteExistingFile = bool(overwrite)
    fd.SaveAs(path, o)
