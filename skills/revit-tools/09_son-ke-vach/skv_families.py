# -*- coding: utf-8 -*-
"""skv_families.py - build the son ke vach families in memory from the CAD block dumps and load them into a project.

Why in memory: the pyRevit agent blocks every Save/SaveAs, so .rfa files cannot be written from an agent run.
The families are rebuilt from data\\01_arrow-blocks.txt / data\\02_speedbump-block.txt (BLKDUMP output of
parking-arrows\\tools\\arrow-blocks.dwg and speedbump-block-v2.dwg, see 00_dump_blocks.lsp) whenever a project
does not have them yet. To keep an .rfa: Edit Family in Revit -> Save As (by hand).

Families (Parking category, level-based, 2 mm extrusions -> visible in plan and 3D):
  AV_SKV_Mui ten      types S, L, R, LR, LS, RS, LRS; Yes/No type params Hien_<type> switch the shapes.
                      Origin = arrow CENTRE, pointing +Y (the CAD blocks have the stem foot at 0,0).
  AV_SKV_Go giam toc  type 1600x390: 8 modules 200 x 390 from the CAD block, alternating materials.
                      Origin = bump CENTRE, local X across the lane (CAD block: corner 0,0).
Thickness 2 mm (type params Chieu day / Chieu cao). Real bump height: [Cho bo sung].
Material colours are display defaults only: Can xac nhan lai.
"""
import math, os
from pyrevit.api import DB

MM = 1.0 / 304.8
TEMPLATE = r"C:\ProgramData\Autodesk\RVT 2027\Family Templates\English\Metric Parking.rft"
ARROW_FAMILY = "AV_SKV_Mui ten"
BUMP_FAMILY = "AV_SKV_Go giam toc"
BUMP_TYPE = "1600x390"
# (Revit type name, CAD block name). CAD "SR" / "LSR" are named RS / LRS in Revit (same as the engine's type column).
ARROW_TYPES = [("S", "S"), ("L", "L"), ("R", "R"), ("LR", "LR"), ("LS", "LS"), ("RS", "SR"), ("LRS", "LSR")]
ARROW_LEN = {"S": 3000.0, "L": 2677.0, "R": 2677.0, "LR": 2677.0, "LS": 4176.8313, "SR": 4176.8313, "LSR": 4176.8313}
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")


# ---------- dump parsing ----------
def _rows(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return [l.rstrip("\n").split("|") for l in f if l.strip()]


def _pt(s):
    a = s.split()
    return (float(a[0]), float(a[1]))


def _chain(edges, tol=0.5):
    """unordered hatch-boundary edges -> one closed point loop"""
    edges = list(edges)
    loop = [edges[0][0], edges[0][1]]
    edges.pop(0)
    while edges:
        last = loop[-1]
        hit = None
        for i, (a, b) in enumerate(edges):
            if math.hypot(a[0] - last[0], a[1] - last[1]) < tol:
                hit = (i, b); break
            if math.hypot(b[0] - last[0], b[1] - last[1]) < tol:
                hit = (i, a); break
        if hit is None:
            break
        edges.pop(hit[0])
        loop.append(hit[1])
    if math.hypot(loop[0][0] - loop[-1][0], loop[0][1] - loop[-1][1]) < tol:
        loop.pop()
    clean = []
    for p in loop:
        if not clean or math.hypot(p[0] - clean[-1][0], p[1] - clean[-1][1]) > 0.5:
            clean.append(p)
    return clean


def arrow_outlines(path=None):
    """block -> outline points (CAD block coordinates, stem foot at 0,0, pointing +Y). Uses the hatch edges."""
    edges = {}
    for r in _rows(path or os.path.join(DATA, "01_arrow-blocks.txt")):
        if r[0] == "E" and r[2] == "A-Symbol":
            a, b = r[3].split(";")
            edges.setdefault(r[1], []).append((_pt(a), _pt(b)))
    return {blk: _chain(e) for blk, e in edges.items()}


def bump_modules(path=None):
    """-> [(x0, y0, x1, y1, kind)] in CAD block coordinates; kind 0/1 = the two module blocks"""
    rows = _rows(path or os.path.join(DATA, "02_speedbump-block.txt"))
    pts = {}
    for r in rows:
        if r[0] == "E":
            pts.setdefault(r[1], []).extend([_pt(p) for p in r[3].split(";")])
    kinds, mods = {}, []
    for r in rows:
        if r[0] == "I" and r[1] == "*Model_Space":
            x, y = _pt(r[4])
            ps = pts[r[3]]
            w = max(p[0] for p in ps) - min(p[0] for p in ps)
            h = max(p[1] for p in ps) - min(p[1] for p in ps)
            mods.append((x, y, x + w, y + h, kinds.setdefault(r[3], len(kinds))))
    mods.sort()
    return mods


# ---------- family building ----------
def _solid_fill(fd):
    for fp in DB.FilteredElementCollector(fd).OfClass(DB.FillPatternElement):
        p = fp.GetFillPattern()
        if p.IsSolidFill and p.Target == DB.FillPatternTarget.Drafting:
            return fp.Id
    return DB.ElementId.InvalidElementId


def _material(fd, name, rgb):
    mat = fd.GetElement(DB.Material.Create(fd, name))
    c = DB.Color(rgb[0], rgb[1], rgb[2])
    sf = _solid_fill(fd)
    mat.Color = c
    mat.SurfaceForegroundPatternId = sf
    mat.SurfaceForegroundPatternColor = c
    mat.CutForegroundPatternId = sf
    mat.CutForegroundPatternColor = c
    return mat.Id


def _profile(points, dx, dy):
    arr = DB.CurveArray()
    n = len(points)
    for i in range(n):
        a, b = points[i], points[(i + 1) % n]
        arr.Append(DB.Line.CreateBound(DB.XYZ((a[0] + dx) * MM, (a[1] + dy) * MM, 0),
                                       DB.XYZ((b[0] + dx) * MM, (b[1] + dy) * MM, 0)))
    caa = DB.CurveArrArray()
    caa.Append(arr)
    return caa


def _plane(fd):
    lvl = list(DB.FilteredElementCollector(fd).OfClass(DB.Level))[0]
    return DB.SketchPlane.Create(fd, lvl.Id)


def _param(fm, name, group, spec):
    return fm.get_Parameter(name) or fm.AddParameter(name, group, spec, False)


def _assoc(fm, elem, bip, fparam):
    fm.AssociateElementParameterToFamilyParameter(elem.get_Parameter(bip), fparam)


def _new_doc(app):
    fd = app.NewFamilyDocument(TEMPLATE)
    if fd is None:
        raise Exception("family template not found: " + TEMPLATE)
    return fd


def build_arrow_doc(app, outlines=None):
    outlines = outlines or arrow_outlines()
    missing = [b for _, b in ARROW_TYPES if b not in outlines]
    if missing:
        raise Exception("arrow blocks missing in the dump: %s" % missing)
    fd = _new_doc(app)
    fm = fd.FamilyManager
    t = DB.Transaction(fd, ARROW_FAMILY)
    t.Start()
    sp = _plane(fd)
    thick = _param(fm, "Chieu day", DB.GroupTypeId.Geometry, DB.SpecTypeId.Length)
    matp = _param(fm, "Vat lieu", DB.GroupTypeId.Materials, DB.SpecTypeId.Reference.Material)
    lenp = _param(fm, "Chieu dai mui ten", DB.GroupTypeId.Data, DB.SpecTypeId.Length)
    mat = _material(fd, "AV_SKV_Son mui ten", (128, 128, 128))
    vis = {}
    for rtype, blk in ARROW_TYPES:
        ex = fd.FamilyCreate.NewExtrusion(True, _profile(outlines[blk], 0.0, -ARROW_LEN[blk] / 2.0), sp, 2.0 * MM)
        vp = _param(fm, "Hien_" + rtype, DB.GroupTypeId.Graphics, DB.SpecTypeId.Boolean.YesNo)
        _assoc(fm, ex, DB.BuiltInParameter.IS_VISIBLE_PARAM, vp)
        _assoc(fm, ex, DB.BuiltInParameter.MATERIAL_ID_PARAM, matp)
        _assoc(fm, ex, DB.BuiltInParameter.EXTRUSION_END_PARAM, thick)
        vis[rtype] = vp
    for rtype, blk in ARROW_TYPES:
        fm.CurrentType = fm.NewType(rtype)
        fm.Set(thick, 2.0 * MM)
        fm.Set(matp, mat)
        fm.Set(lenp, ARROW_LEN[blk] * MM)
        for k, vp in vis.items():
            fm.Set(vp, 1 if k == rtype else 0)
    t.Commit()
    return fd


def build_bump_doc(app, mods=None):
    mods = mods or bump_modules()
    fd = _new_doc(app)
    fm = fd.FamilyManager
    t = DB.Transaction(fd, BUMP_FAMILY)
    t.Start()
    sp = _plane(fd)
    x0 = min(m[0] for m in mods); x1 = max(m[2] for m in mods)
    y0 = min(m[1] for m in mods); y1 = max(m[3] for m in mods)
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    hp = _param(fm, "Chieu cao", DB.GroupTypeId.Geometry, DB.SpecTypeId.Length)
    m1 = _param(fm, "Vat lieu 1", DB.GroupTypeId.Materials, DB.SpecTypeId.Reference.Material)
    m2 = _param(fm, "Vat lieu 2", DB.GroupTypeId.Materials, DB.SpecTypeId.Reference.Material)
    lp = _param(fm, "Chieu dai", DB.GroupTypeId.Data, DB.SpecTypeId.Length)
    wp = _param(fm, "Chieu rong", DB.GroupTypeId.Data, DB.SpecTypeId.Length)
    mat1 = _material(fd, "AV_SKV_Go giam toc 1", (255, 200, 0))
    mat2 = _material(fd, "AV_SKV_Go giam toc 2", (40, 40, 40))
    for i, (a, b, c, d, k) in enumerate(mods):
        ex = fd.FamilyCreate.NewExtrusion(True, _profile([(a, b), (c, b), (c, d), (a, d)], -cx, -cy), sp, 2.0 * MM)
        _assoc(fm, ex, DB.BuiltInParameter.MATERIAL_ID_PARAM, m1 if i % 2 == 0 else m2)
        _assoc(fm, ex, DB.BuiltInParameter.EXTRUSION_END_PARAM, hp)
    fm.CurrentType = fm.NewType(BUMP_TYPE)
    fm.Set(hp, 2.0 * MM)
    fm.Set(m1, mat1)
    fm.Set(m2, mat2)
    fm.Set(lp, (x1 - x0) * MM)
    fm.Set(wp, (y1 - y0) * MM)
    t.Commit()
    return fd


# ---------- project side ----------
def find_family(doc, name):
    for f in DB.FilteredElementCollector(doc).OfClass(DB.Family):
        if f.Name == name:
            return f
    return None


def symbols(doc, family_name):
    """type name -> FamilySymbol"""
    f = find_family(doc, family_name)
    if f is None:
        return {}
    out = {}
    for sid in f.GetFamilySymbolIds():
        s = doc.GetElement(sid)
        out[s.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString()] = s
    return out


def _loader():
    try:
        from pyrevit.revit.db.create import FamilyLoaderOptionsHandler
        return FamilyLoaderOptionsHandler()
    except Exception:
        return None


def ensure_families(doc, app):
    """Load the two families into `doc` if missing. Must run OUTSIDE an open project transaction
    (LoadFamily opens its own). Returns {'loaded': [...], 'existing': [...]}. Never reloads/overwrites an
    existing family of the same name (the user may have edited it)."""
    done = {"loaded": [], "existing": []}
    for name, builder in ((ARROW_FAMILY, build_arrow_doc), (BUMP_FAMILY, build_bump_doc)):
        if find_family(doc, name) is not None:
            done["existing"].append(name)
            continue
        fd = builder(app)
        try:
            # the family takes the name of its document title; rename by saving is blocked, so set it on load
            fam = fd.LoadFamily(doc, _loader()) if _loader() else fd.LoadFamily(doc)
            t = DB.Transaction(doc, "AV_SKV rename family")
            t.Start()
            fam.Name = name
            t.Commit()
            done["loaded"].append(name)
        finally:
            fd.Close(False)
    return done
