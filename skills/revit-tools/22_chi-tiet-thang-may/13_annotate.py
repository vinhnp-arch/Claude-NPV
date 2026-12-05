# -*- coding: utf-8 -*-
"""Agent wrapper: annotate the lift door views + note list on the sheet (av_tm_annotate).
MODIFIES THE MODEL (dry run first): redraws the families with their dimension reference planes (planes are moved,
never deleted), then one transaction: dimensions, level marks, numbered notes, sheet re-layout, note list.
Engine: CPython.
Inputs: sheet_id, bands: [{"label": "TM", "lift": "TM", "instance_id": int, "sizes": {...optional}}] top to bottom,
        ch: ceiling height above SFL for the CH marks (default 2650, the DWG text), legend_w (mm, default 95)
"""
import sys
import time

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)
import av_tm_family as tmf
import av_chi_tiet_thang_may as ctm
import av_tm_annotate as tma
import av_dan_trang as adt
try:
    import importlib
    importlib.reload(tmf)
    importlib.reload(ctm)
    importlib.reload(tma)
except Exception:
    pass
from pyrevit.api import DB

inp = inputs if "inputs" in dir() else {}  # noqa: F821
t0 = time.time()
out = {"errors": [], "families": []}
profiles = tmf.load_profiles()
notes = tma.load_notes()
LW = float(inp.get("legend_w", 90.0))
TITLE_ROOM_MM = 18.0       # view title (5 mm name + scale line) + air, measured on the sheet 2026-11-16

# 1. families with reference planes (LoadFamily runs its own transaction: outside ours)
sizes_of = {}
for b in inp["bands"]:
    s = tmf.default_sizes(profiles[b["lift"]])
    s.update(b.get("sizes", {}))
    s["ch"] = float(inp.get("ch", 2650.0))
    sizes_of[b["label"]] = s
    if b["lift"] not in [f["name"][-len(b["lift"]):] for f in out["families"]]:
        try:
            out["families"].append(tmf.ensure_family(doc, app, b["lift"], s, profiles))  # noqa: F821
        except Exception as e:
            out["errors"].append("%s family: %s" % (b["lift"], e))

sh = doc.GetElement(DB.ElementId(int(inp["sheet_id"])))
tb = None
for e in DB.FilteredElementCollector(doc, sh.Id).OfCategory(DB.BuiltInCategory.OST_TitleBlocks):
    tb = doc.GetElement(e.GetTypeId())
area = adt.titleblock_area(doc, tb)

t = DB.Transaction(doc, "AV TM annotate")
t.Start()
try:
    rep = {"overflow": [], "hidden_marks": 0}
    vps = [doc.GetElement(i) for i in sh.GetAllViewports()]
    bands_vps, counts = [], []
    for b in inp["bands"]:
        pre = b["label"] + " - "
        row, views = [], {}
        for vp in vps:
            v = doc.GetElement(vp.ViewId)
            if v.Name.startswith(pre):
                k = ctm.key_of(b["lift"], v.Name)
                if k:
                    row.append((k, vp))
                    views[k] = v
        inst = doc.GetElement(DB.ElementId(int(b["instance_id"])))
        ctm.crop_main(views, ctm._frame(inst, sizes_of[b["label"]]), sizes_of[b["label"]])
        # margins first, then the annotation (level marks widen their side of the annotation crop)
        ctm.prepare_views(doc, list(views.items()), rep)
        if inp.get("clear_first", True):
            rep["cleared"] = rep.get("cleared", 0) + tma.clear_annotation(doc, views)
        c = tma.annotate_door(doc, inst, b["lift"], views, sizes_of[b["label"]], rep, notes, profiles)
        counts.append({b["label"]: c})
        bands_vps.append(row)
    doc.Regenerate()
    ctm.arrange(bands_vps, area, rep, float(inp.get("gap", 12.0)), mains_top=True)   # gap: paper mm between views
    if inp.get("clear_first", True):
        rep["cleared_sheet"] = tma.clear_sheet_legend(doc, sh)
    doc.Regenerate()
    base, box = tma.text_types(doc, rep)
    for b, rect, row in zip(inp["bands"], rep["bands"], bands_vps):
        need_h = tma.legend_height(notes, b["lift"])
        # note list under a main view (main views are top-aligned): the widest one with room below its title
        spot, best = None, None
        for k, vp in row:
            if k not in ("elev", "plan", "side"):
                continue
            bx = ctm._box_mm(vp)
            under = bx[1] - TITLE_ROOM_MM          # below the view's title (name + scale line)
            free = under - (rect[1] + 4.0)
            w = bx[2] - bx[0]
            if free >= need_h and w >= LW - 25.0 and (best is None or w > best):
                spot, best = (bx[0], under), w
        if spot is None:
            spot = (rect[2] - LW, rect[1] + need_h + 4.0)
            rep["overflow"].append("%s note list: no free space, put at the band's bottom right" % b["label"])
        tma.add_legend(doc, sh, b["lift"], notes, spot[0], spot[1], base, box, LW - 8.0)
        rep.setdefault("legend_at", []).append([round(spot[0]), round(spot[1])])
    out["counts"] = counts
    out.update(rep)
    t.Commit()
except Exception:
    import traceback
    t.RollBack()
    out["errors"].append(traceback.format_exc())
for lift in ("TM", "TMR"):
    if notes.get(lift, {}).get("legend_check"):
        out.setdefault("check", []).append("%s note list: %s" % (lift, notes[lift]["legend_check"]))
out["seconds"] = round(time.time() - t0, 1)
result = out
