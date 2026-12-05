# -*- coding: utf-8 -*-
"""
29 Dựng hình thang · 01 Read setup (READ-ONLY, never changes the model)

Lists what the stair builder (02_build_u_stair.py) needs from the open model, so the user can pick:
levels (elevation, storey height to the next level), stair types (family, type limits), railing types
(top-rail height), stairs already in the model, and for each storey the riser count / riser height the
builder would use under each step rule (QCXDVN 05:2008 Bảng 3.1: public riser ≤ 180, housing / TMDV ≤ 190).
Names are read from the model; nothing is assumed (the office has no Revit stair naming standard yet).

Run through the pyRevit agent (engine CPython), run_query:
    script = 'exec(open(r"E:\\AI\\.claude\\skills\\revit-tools\\29_dung-hinh-thang\\01_read_setup.py", encoding="utf-8").read(), globals())'
    inputs = {}
Gives `result` = {"levels", "storeys", "stair_types", "railing_types", "stairs", "warnings"}. Units: mm.
"""
import math
from pyrevit.api import DB

FT = 304.8
RULES = {"public": (180.0, 280.0), "housing": (190.0, 250.0)}   # (max riser, min tread), QCXDVN 05 Bảng 3.1


def _name(e):
    p = e.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
    if p is not None and p.HasValue:
        return p.AsString()
    return e.Name


def _family(e):
    p = e.get_Parameter(DB.BuiltInParameter.ALL_MODEL_FAMILY_NAME)
    return p.AsString() if p is not None and p.HasValue else ""


def _type_name(eid):
    if eid is None or eid == DB.ElementId.InvalidElementId:
        return None
    t = doc.GetElement(eid)
    return _name(t) if t is not None else None


out = {"levels": [], "storeys": [], "stair_types": [], "railing_types": [], "stairs": [], "warnings": []}

levels = []
for lv in DB.FilteredElementCollector(doc).OfClass(DB.Level):
    levels.append(lv)
levels.sort(key=lambda l: l.Elevation)
for lv in levels:
    out["levels"].append({"id": lv.Id.Value, "name": lv.Name, "elevation_mm": round(lv.Elevation * FT, 1)})
for i in range(len(levels) - 1):
    h = (levels[i + 1].Elevation - levels[i].Elevation) * FT
    row = {"from": levels[i].Name, "to": levels[i + 1].Name, "height_mm": round(h, 1)}
    for key in RULES:
        rmax = RULES[key][0]
        n = int(math.ceil(h / rmax - 1e-6))
        row[key] = "%d × %.2f" % (n, h / n)
    out["storeys"].append(row)

for t in DB.FilteredElementCollector(doc).OfClass(DB.Architecture.StairsType):
    out["stair_types"].append({
        "id": t.Id.Value, "family": _family(t), "name": _name(t),
        "max_riser_mm": round(t.MaxRiserHeight * FT, 1), "min_tread_mm": round(t.MinTreadDepth * FT, 1),
        "min_run_width_mm": round(t.MinRunWidth * FT, 1),
        "run_type": _type_name(t.RunType), "landing_type": _type_name(t.LandingType),
        "construction": str(t.ConstructionMethod)})

for t in DB.FilteredElementCollector(doc).OfClass(DB.Architecture.RailingType):
    out["railing_types"].append({"id": t.Id.Value, "name": _name(t), "top_rail_mm": round(t.TopRailHeight * FT, 1)})

for s in DB.FilteredElementCollector(doc).OfClass(DB.Architecture.Stairs):
    cm = s.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
    out["stairs"].append({"id": s.Id.Value, "type": _type_name(s.GetTypeId()), "risers": s.ActualRisersNumber,
                          "riser_mm": round(s.ActualRiserHeight * FT, 1), "tread_mm": round(s.ActualTreadDepth * FT, 1),
                          "height_mm": round(s.Height * FT, 1),
                          "comments": cm.AsString() if cm is not None and cm.HasValue else None})

if not out["stair_types"]:
    out["warnings"].append("No stair types in the model: load or make one first (Claude never invents a type).")
if not out["railing_types"]:
    out["warnings"].append("No railing types in the model: build the stair without railings or load a type.")
if doc.IsWorkshared:
    out["warnings"].append("Model is workshared: work on a detached copy only (never sync / relinquish).")

result = out
