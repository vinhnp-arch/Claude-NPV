# -*- coding: utf-8 -*-
"""00_build_families.py - SETUP: load the son ke vach families (AV_SKV_Mui ten, AV_SKV_Go giam toc) into the open
project and create the AV.SKV detail-line styles (for drawing the aisle input in Revit).

pyRevit agent, engine=cpython, workspace = this folder. MODIFIES THE MODEL (2 families + 4 line styles) -> dry_run first.
The families are built in memory from data\\*.txt (see skv_families.py); existing families of the same name are
left untouched. 02_place_markings.py calls the same ensure_families(), so running this alone is optional
(useful to look at the families before a placement).

inputs (optional):
  demo_level : level name -> also places one of each arrow type + 1 bump in a row at the internal origin
               of that level, tagged Comments 'AV_SKV demo' (for a visual check only).
"""
import importlib
from pyrevit.api import DB
import skv_families as F
import skv_common as C
importlib.reload(F)
importlib.reload(C)

res = F.ensure_families(doc, app)
# the AV.SKV detail-line styles, so the user can draw centreline / boundary / ramp / crosswalk in Revit
t0 = DB.Transaction(doc, "AV_SKV line styles")
t0.Start()
res["line_styles_created"] = C.ensure_line_styles(doc)
t0.Commit()
arrows = F.symbols(doc, F.ARROW_FAMILY)
bumps = F.symbols(doc, F.BUMP_FAMILY)
res["arrow_types"] = sorted(arrows.keys())
res["bump_types"] = sorted(bumps.keys())

lvl_name = inputs.get("demo_level") if isinstance(inputs, dict) else None
if lvl_name:
    lvl = [l for l in DB.FilteredElementCollector(doc).OfClass(DB.Level) if l.Name == lvl_name][0]
    t = DB.Transaction(doc, "AV_SKV demo")
    t.Start()
    ids = []
    x = 0.0
    for name, _ in F.ARROW_TYPES + [("BUMP", None)]:
        sym = bumps[F.BUMP_TYPE] if name == "BUMP" else arrows[name]
        if not sym.IsActive:
            sym.Activate(); doc.Regenerate()
        inst = doc.Create.NewFamilyInstance(DB.XYZ(x * F.MM, 0, 0), sym, lvl, DB.Structure.StructuralType.NonStructural)
        inst.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set("AV_SKV demo")
        ids.append(inst.Id.Value)
        x += 2500.0
    t.Commit()
    res["demo_ids"] = ids
result = res
