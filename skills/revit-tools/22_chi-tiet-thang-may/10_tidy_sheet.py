# -*- coding: utf-8 -*-
"""Agent wrapper: tidy an existing CHI TIẾT CHUNG THANG MÁY sheet in place (hide grids / extra view marks in
its views, then the band layout of av_chi_tiet_thang_may.arrange). MODIFIES THE MODEL (dry run first).
Hiding only: nothing is deleted. Engine: CPython.
Inputs: sheet_id, bands: [{"label": "TM", "lift": "TM"}, {"label": "TMR", "lift": "TMR"}] top to bottom
        (views are matched by name '<label> - <title>'), titleblock area read like 09_make_sheet.
"""
import sys
import time

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)
import av_chi_tiet_thang_may as ctm
import av_dan_trang as adt
try:
    import importlib
    importlib.reload(ctm)
except Exception:
    pass
from pyrevit.api import DB

inp = inputs if "inputs" in dir() else {}  # noqa: F821
t0 = time.time()
out = {"errors": []}
sh = doc.GetElement(DB.ElementId(int(inp["sheet_id"])))
tb = None
for e in DB.FilteredElementCollector(doc, sh.Id).OfCategory(DB.BuiltInCategory.OST_TitleBlocks):
    tb = doc.GetElement(e.GetTypeId())
area = adt.titleblock_area(doc, tb)
vps = [doc.GetElement(i) for i in sh.GetAllViewports()]
bands, views = [], []
for b in inp["bands"]:
    pre = b["label"] + " - "
    row, vrow = [], []
    for vp in vps:
        v = doc.GetElement(vp.ViewId)
        if v.Name.startswith(pre):
            k = ctm.key_of(b["lift"], v.Name)
            if k:
                row.append((k, vp))
                vrow.append((k, v))
    bands.append(row)
    views.append(vrow)
out["matched"] = [len(r) for r in bands]
t = DB.Transaction(doc, "AV TM tidy sheet")
t.Start()
try:
    rep = {"overflow": [], "hidden_marks": 0, "extents_fixed": 0}
    import av_tm_family as tmf
    profiles = tmf.load_profiles()
    for b, vrow in zip(inp["bands"], views):
        if b.get("instance_id"):
            # same extents as make_views now uses (section inside the elevation crop)
            sizes = tmf.default_sizes(profiles[b["lift"]])
            sizes.update(b.get("sizes", {}))
            inst = doc.GetElement(DB.ElementId(int(b["instance_id"])))
            f = ctm._frame(inst, sizes)
            for k, v in vrow:
                if k == "side":
                    cb = v.CropBox
                    o = cb.Transform.Inverse.OfPoint(ctm._pt(f, 0, 0, 0))
                    cb.Min = DB.XYZ(cb.Min.X, o.Y - 100 * ctm.MM, cb.Min.Z)
                    cb.Max = DB.XYZ(cb.Max.X, o.Y + (sizes["top"] + ctm.SIDE_TOP_MM) * ctm.MM, cb.Max.Z)
                    v.CropBox = cb
                    rep["extents_fixed"] += 1
                elif k == "elev":
                    ow = sizes["opening_w"]
                    ctm._crop_to(v, [ctm._pt(f, -ow / 2.0 - 450, -150, 0),
                                     ctm._pt(f, ow / 2.0 + 450, sizes["top"] + ctm.ELEV_TOP_MM, 0)])
                    rep["extents_fixed"] += 1
    for vrow in views:
        ctm.prepare_views(doc, vrow, rep)
    doc.Regenerate()
    ctm.arrange(bands, area, rep, inp.get("gap", 12.0))
    out.update(rep)
    t.Commit()
except Exception:
    import traceback
    t.RollBack()
    out["errors"].append(traceback.format_exc())
out["seconds"] = round(time.time() - t0, 1)
result = out
