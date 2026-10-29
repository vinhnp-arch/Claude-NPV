# -*- coding: utf-8 -*-
# AutoDim — API probe (READ-ONLY). Run with the pyRevit agent, mode query, engine cpython.
# Finds which references Revit 2027 gives us for: grids (host + links), walls
# (finish / core / centre), doors & windows, and how existing dimensions in the
# model reference walls (stable representations) so we can rebuild core-face refs.
from pyrevit.api import DB

view = doc.ActiveView
out = {"view": view.Name, "type": str(view.ViewType), "scale": view.Scale}

def sr(ref, d=doc):
    try:
        return ref.ConvertToStableRepresentation(d)
    except Exception as e:
        return "ERR %s" % e

# --- grids in host and links ---
out["host_grids"] = DB.FilteredElementCollector(doc).OfClass(DB.Grid).GetElementCount()
out["host_grids_in_view"] = DB.FilteredElementCollector(doc, view.Id).OfClass(DB.Grid).GetElementCount()
links = []
for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
    ld = li.GetLinkDocument()
    if ld is None:
        links.append({"name": li.Name, "loaded": False})
        continue
    links.append({"name": li.Name, "loaded": True,
                  "grids": DB.FilteredElementCollector(ld).OfClass(DB.Grid).GetElementCount(),
                  "walls": DB.FilteredElementCollector(ld).OfClass(DB.Wall).GetElementCount()})
out["links"] = links

# --- walls visible in the view ---
walls = list(DB.FilteredElementCollector(doc, view.Id).OfClass(DB.Wall))
funcs = {}
for w in walls:
    try:
        f = str(w.WallType.Function)
    except Exception:
        f = "?"
    funcs[f] = funcs.get(f, 0) + 1
out["walls_in_view"] = len(walls)
out["wall_functions"] = funcs

# sample one straight, layered wall
sample = None
for w in walls:
    cs = w.WallType.GetCompoundStructure() if w.WallType else None
    if cs and cs.LayerCount > 1 and isinstance(w.Location.Curve, DB.Line):
        sample = w
        break
if sample:
    s = {"id": sample.Id.Value, "type": sample.WallType.Name, "uid": sample.UniqueId}
    cs = sample.WallType.GetCompoundStructure()
    s["layers"] = [(cs.GetLayerFunction(i).ToString(), round(cs.GetLayerWidth(i) * 304.8, 1)) for i in range(cs.LayerCount)]
    s["core"] = (cs.GetFirstCoreLayerIndex(), cs.GetLastCoreLayerIndex())
    s["ext_faces"] = [sr(r) for r in DB.HostObjectUtils.GetSideFaces(sample, DB.ShellLayerType.Exterior)]
    s["int_faces"] = [sr(r) for r in DB.HostObjectUtils.GetSideFaces(sample, DB.ShellLayerType.Interior)]
    opt = DB.Options()
    opt.ComputeReferences = True
    opt.IncludeNonVisibleObjects = True
    opt.View = view
    geo = []
    for g in sample.get_Geometry(opt):
        if isinstance(g, DB.Solid):
            for f in g.Faces:
                if isinstance(f, DB.PlanarFace) and f.Reference is not None:
                    n = f.FaceNormal
                    geo.append({"n": [round(n.X, 2), round(n.Y, 2), round(n.Z, 2)], "sr": sr(f.Reference)})
        elif isinstance(g, DB.Curve) and g.Reference is not None:
            geo.append({"curve": g.GetType().Name, "sr": sr(g.Reference)})
        else:
            geo.append({"other": g.GetType().Name})
    s["geometry"] = geo
    out["sample_wall"] = s

# --- existing dimensions that reference walls: learn the stable-rep patterns ---
pats = []
for d in DB.FilteredElementCollector(doc).OfClass(DB.Dimension):
    if len(pats) >= 40:
        break
    try:
        refs = d.References
    except Exception:
        continue
    for i in range(refs.Size):
        r = refs.get_Item(i)
        el = doc.GetElement(r.ElementId)
        if isinstance(el, DB.Wall):
            pats.append({"dim": d.Id.Value, "wall": el.Id.Value, "sr": sr(r)})
out["existing_wall_dim_refs"] = pats

# --- doors / windows ---
fis = list(DB.FilteredElementCollector(doc, view.Id).OfCategory(DB.BuiltInCategory.OST_Doors).WhereElementIsNotElementType())[:3]
fis += list(DB.FilteredElementCollector(doc, view.Id).OfCategory(DB.BuiltInCategory.OST_Windows).WhereElementIsNotElementType())[:3]
fi_out = []
for fi in fis:
    row = {"id": fi.Id.Value, "fam": fi.Symbol.FamilyName}
    for t in ("Left", "Right", "CenterLeftRight", "Front", "Back", "CenterFrontBack"):
        row[t] = fi.GetReferences(getattr(DB.FamilyInstanceReferenceType, t)).Count
    fi_out.append(row)
out["openings"] = fi_out

# --- linear dimension types ---
names = []
for dt in DB.FilteredElementCollector(doc).OfClass(DB.DimensionType):
    try:
        if dt.StyleType == DB.DimensionStyleType.Linear:
            names.append(dt.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString())
    except Exception:
        pass
out["linear_dim_types"] = names

result = out
