# -*- coding: utf-8 -*-
"""skv_sign_family.py - plan symbol family AV_SKV_Bien bao (sign), user 2026-12-05: "create a parking family of
this for me, a rectang filled with a circle beneath it" (picture from the user's drawing; user picked Bien bao,
1000 x 200, circle D300, circle on the rectangle as in the picture).

  Parking family, plan only, very light (one flat solid + one line):
    rectangle 1000 x 200 filled yellow = 1 mm flat solid in material AV_SKV_Son phan quang vang, hidden in
    elevations / sections (the Parking template has no filled region type to copy)
    circle D300 outline, subcategory AV_SKV Bien bao (yellow), centre = insertion point = where the post stands,
    700 mm from the top end of the rectangle (300 mm from the bottom end), as the user's picture.
  Long side along the family's Y axis; rotate it in the project to face the way you need.
  Colour yellow 255,204,0 as the other AV_SKV marks (Can xac nhan lai). Sizes fixed (user's choice).
Used by the agent test (in memory) and by 09_build_bien_bao.dyn (Dynamo saves the .rfa: the pyRevit agent blocks
Save / SaveAs). Works in IronPython 2.7 and CPython 3.
"""
import math
import skv_fire_families as F

DB = F.DB
MM = F.MM
SIGN_FAMILY = u"AV_SKV_Bien bao"
SUBCAT = u"AV_SKV Bien bao"
SIGN_L = 1000.0                 # rectangle length (user)
SIGN_W = 200.0                  # rectangle width (user)
CIRCLE_D = 300.0                # circle diameter (user)
CIRCLE_FROM_TOP = 700.0         # circle centre from the top end (user, as the picture)


def sign_shapes(L=SIGN_L, W=SIGN_W, D=CIRCLE_D, top=CIRCLE_FROM_TOP):
    """-> rectangle (x0, y0, x1, y1) and circle (cx, cy, r) in mm, origin = circle centre"""
    return {"rect": (-W / 2.0, top - L, W / 2.0, top), "circle": (0.0, 0.0, D / 2.0)}


def _subcategory(fd):
    cats = fd.Settings.Categories
    parent = fd.OwnerFamily.FamilyCategory
    for c in parent.SubCategories:
        if c.Name == SUBCAT:
            sub = c
            break
    else:
        sub = cats.NewSubcategory(parent, SUBCAT)
    sub.LineColor = DB.Color(F.YELLOW[0], F.YELLOW[1], F.YELLOW[2])
    sub.SetLineWeight(1, DB.GraphicsStyleType.Projection)
    return sub.GetGraphicsStyle(DB.GraphicsStyleType.Projection)


def build_sign(app):
    fd = app.NewFamilyDocument(F.T_PARK)
    t = F._start(fd, "AV_SKV bien bao")
    ok = False
    rep = {}
    try:
        fm = fd.FamilyManager
        if fm.CurrentType is None:
            fm.NewType(u"Bien bao")
        view = F._plan_view(fd)
        s = sign_shapes()
        x0, y0, x1, y1 = s["rect"]
        # the Parking template has no filled region type to copy, so the rectangle is a 1 mm flat solid in the
        # AV_SKV yellow material, plan only (same as the other AV_SKV marks)
        sp0 = DB.SketchPlane.Create(fd, F._level(fd).Id)
        F._extrude(fd, sp0, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], F._material(fd))
        cx, cy, r = s["circle"]
        plane = DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, F._xyz(cx, cy))
        arc = DB.Arc.Create(plane, r * MM, 0.0, 2.0 * math.pi)
        sk = DB.SketchPlane.Create(fd, plane)
        circ = fd.FamilyCreate.NewSymbolicCurve(arc, sk)
        circ.Subcategory = _subcategory(fd)
        rep["rect_mm"] = [round(v) for v in s["rect"]]
        rep["circle_mm"] = [round(v) for v in s["circle"]]
        ok = True
    finally:
        try:
            F._finish(fd, t, ok)
        except Exception:
            ok = False
            raise
        finally:
            if not ok:
                fd.Close(False)
    return fd, rep
