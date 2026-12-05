# -*- coding: utf-8 -*-
"""Agent wrapper: views for each placed lift door surround (av_chi_tiet_thang_may.make_views).
MODIFIES THE MODEL: new callouts / section / elevation views (dry run first). Engine: CPython.
Inputs:
  doors: [{"instance_id": int, "lift": "TM" | "TMR", "label": "TM", "sizes": {...optional, defaults = DWG},
           "plan_id": optional floor plan id}]
  hide_ids: element ids to hide in the new views (e.g. old test families)
"""
import sys
import time

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)
import av_tm_family as tmf
import av_chi_tiet_thang_may as ctm
try:
    import importlib
    importlib.reload(tmf)
    importlib.reload(ctm)
except Exception:
    pass
from pyrevit.api import DB

inp = inputs if "inputs" in dir() else {}  # noqa: F821
profiles = tmf.load_profiles()
t0 = time.time()
out = {"views": [], "notes": [], "errors": []}
t = DB.Transaction(doc, "AV TM views")
t.Start()
try:
    for d in inp.get("doors", []):
        lift = d["lift"]
        sizes = tmf.default_sizes(profiles[lift])
        sizes.update(d.get("sizes", {}))
        inst = doc.GetElement(DB.ElementId(int(d["instance_id"])))
        opts = {"hide_ids": inp.get("hide_ids", [])}
        if d.get("plan_id"):
            opts["plan_id"] = int(d["plan_id"])
        vs = ctm.make_views(doc, inst, lift, sizes, d.get("label", lift), opts)
        for k, v in vs.items():
            if k == "notes":
                out["notes"].extend(v)
            else:
                out["views"].append({"door": d["instance_id"], "key": k, "id": ctm._iv(v.Id), "name": v.Name,
                                     "scale": v.Scale})
    t.Commit()
except Exception:
    import traceback
    t.RollBack()
    out["errors"].append(traceback.format_exc())
out["seconds"] = round(time.time() - t0, 1)
result = out
