# -*- coding: utf-8 -*-
"""Risk test (test model only): a face-based Generic Model with NO solids, only symbolic lines on 3 planes,
placed on the lobby face of the test shaft wall + a section, an elevation and a plan callout through it.
MODIFIES THE MODEL. Agent run (CPython), dry run first.
Family planes (family coords, mm). Expected mapping on a vertical wall face (Cần xác nhận lại, this test checks it):
  A  XY plane z=0 (the host face)  -> project ELEVATION   (opening 1200 x 2100 + panel 500)
  B  plane normal Y at y=1000      -> project PLAN        (jamb U shapes, 45 out of the wall)
  C  plane normal X at x=0         -> project SECTION 2-2 (head L, 45 out of the wall)
Inputs: opening_id (the test opening), wall_id, ffl_mm (50).
"""
from pyrevit.api import DB

MM = 1.0 / 304.8
RFT = r"C:\ProgramData\Autodesk\RVT 2027\Family Templates\English\Metric Generic Model face based.rft"
FAM = "AV_TM_TEST_2D"
inp = inputs if "inputs" in dir() else {}
WALL_ID = int(inp.get("wall_id", 1025386))
CX = float(inp.get("centre_x_mm", 51150.0))
FFL = float(inp.get("ffl_mm", 50.0))
CH = float(inp.get("ch_mm", 2650.0))  # family origin = opening centre on the ceiling line (FFL + CH): solid wall there
P = lambda x, y, z=0.0: DB.XYZ(x * MM, y * MM, z * MM)
Q = lambda x, y, z=0.0: DB.XYZ(x * MM, (y - CH) * MM, z * MM)  # family coords with FFL at y = -CH
out = {}


def poly(fd, sp, pts):
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        fd.FamilyCreate.NewSymbolicCurve(DB.Line.CreateBound(a, b), sp)


def build(app):
    fd = app.NewFamilyDocument(RFT)
    t = DB.Transaction(fd, "build")
    t.Start()
    spA = DB.SketchPlane.Create(fd, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, P(0, 0, 0)))
    spB = DB.SketchPlane.Create(fd, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisY, Q(0, 1000, 0)))
    spC = DB.SketchPlane.Create(fd, DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisX, P(0, 0, 0)))
    # A: elevation look
    poly(fd, spA, [Q(-600, 0), Q(600, 0), Q(600, 2100), Q(-600, 2100), Q(-600, 0)])
    poly(fd, spA, [Q(-600, 2100), Q(-600, 2600), Q(600, 2600), Q(600, 2100)])
    poly(fd, spA, [Q(-500, 0), Q(-500, 2100)])  # marker: one inner line on the left only
    # B: plan look (two U shapes at the jambs)
    for s in (-1, 1):
        x0, x1 = s * 650.0, s * 550.0
        poly(fd, spB, [Q(x0, 1000, 0), Q(x0, 1000, 45), Q(x1, 1000, 45), Q(x1, 1000, 0)])
    # C: side look (head L)
    poly(fd, spC, [Q(0, 2100, 0), Q(0, 2100, 45), Q(0, 2650, 45), Q(0, 2650, 0)])
    t.Commit()
    return fd


def set_fine(v):
    try:
        v.DetailLevel = DB.ViewDetailLevel.Fine
    except Exception:
        out.setdefault("detail_locked", []).append(v.Name)


def lobby_face(wall):
    for side in (DB.ShellLayerType.Exterior, DB.ShellLayerType.Interior):
        for r in DB.HostObjectUtils.GetSideFaces(wall, side):
            f = wall.GetGeometryObjectFromReference(r)
            n = f.FaceNormal
            if n.Y < -0.9:
                return r, f
    return None, None


fd = build(app)
try:
    from pyrevit.revit.db.create import FamilyLoaderOptionsHandler
    fam = fd.LoadFamily(doc, FamilyLoaderOptionsHandler())
finally:
    fd.Close(False)

wall = doc.GetElement(DB.ElementId(WALL_ID))
lvl = doc.GetElement(wall.LevelId)
t = DB.Transaction(doc, "AV TM 2D family test")
t.Start()
try:
    fam.Name = FAM
    sym = doc.GetElement(list(fam.GetFamilySymbolIds())[0])
    sym.Activate()
    doc.Regenerate()
    ref, face = lobby_face(wall)
    y_face = face.Origin.Y / MM
    loc = P(CX, y_face, lvl.Elevation / MM + FFL + CH)
    inst = doc.Create.NewFamilyInstance(ref, loc, DB.XYZ.BasisX, sym)
    doc.Regenerate()
    tr = inst.GetTransform()
    out["inst"] = inst.Id.Value
    out["face_y_mm"] = round(y_face, 1)
    out["fam_axes"] = {"X": [round(v, 3) for v in (tr.BasisX.X, tr.BasisX.Y, tr.BasisX.Z)],
                       "Y": [round(v, 3) for v in (tr.BasisY.X, tr.BasisY.Y, tr.BasisY.Z)],
                       "Z": [round(v, 3) for v in (tr.BasisZ.X, tr.BasisZ.Y, tr.BasisZ.Z)],
                       "O": [round(v / MM, 1) for v in (tr.Origin.X, tr.Origin.Y, tr.Origin.Z)]}

    vfts = {}
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType):
        vfts[v.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString()] = v
    z0 = lvl.Elevation / MM
    # section 2-2: cut plane through the opening centre, looking +X
    bb = DB.BoundingBoxXYZ()
    tf = DB.Transform.Identity
    tf.Origin = P(CX, y_face, z0)
    tf.BasisX = DB.XYZ(0, 1, 0)
    tf.BasisY = DB.XYZ(0, 0, 1)
    tf.BasisZ = DB.XYZ(1, 0, 0)
    bb.Transform = tf
    bb.Min = P(-1500, -400, -300)
    bb.Max = P(1500, 3600, 300)
    sec = DB.ViewSection.CreateSection(doc, vfts[u"6.2 MatCatThangMay"].Id, bb)
    sec.Name = "AV_TM_TEST MC 2-2"
    sec.Scale = 25
    set_fine(sec)
    out["section"] = sec.Id.Value
    # elevation from the lobby, looking north
    plan = None
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        if not v.IsTemplate and v.GenLevel and v.GenLevel.Id == lvl.Id and v.ViewType == DB.ViewType.FloorPlan:
            plan = v
            break
    mk = DB.ElevationMarker.CreateElevationMarker(doc, vfts[u"2.4.1 Mặt Đứng Chi Tiết Thang Máy"].Id, P(CX, y_face - 2500, z0), 25)
    el = mk.CreateElevation(doc, plan.Id, 1)
    el.Name = "AV_TM_TEST MD"
    set_fine(el)
    out["elevation"] = el.Id.Value
    out["plan_parent"] = plan.Name
    # plan callout around the door
    co = DB.ViewSection.CreateCallout(doc, plan.Id, vfts[u"6.1 MatBangThangMay"].Id,
                                      P(CX - 1800, y_face - 1200, z0), P(CX + 1800, y_face + 2900, z0))
    co.Name = "AV_TM_TEST MB 1-1"
    set_fine(co)
    out["callout"] = co.Id.Value
    for v in (sec, el, co):
        out["tpl_" + v.Name] = v.ViewTemplateId.Value
    t.Commit()
except Exception as e:
    t.RollBack()
    import traceback
    out["error"] = traceback.format_exc()
result = out

