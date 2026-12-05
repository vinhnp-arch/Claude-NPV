# -*- coding: utf-8 -*-
"""Test model only: two lift shafts (typical + garbage) with one door opening each, on level 'Tầng 1'.
MODIFIES THE MODEL (one transaction). Agent run (CPython), dry run first.
Inputs (all mm): origin_x, origin_y, wall_t, shafts = [{"name", "w", "d", "opening_w", "opening_h"}].
Sizes from 02_sizes-from-dwg.md: wall 300, typical inside 2300, garbage inside 1700, opening 1200,
door top = FFL 50 + 2100. Shaft depth = width (Cần xác nhận lại: the DWG plan shows only the width clearly).
"""
from pyrevit.api import DB

MM = 1.0 / 304.8
inp = inputs if "inputs" in dir() else {}
OX = inp.get("origin_x", 50000.0)
OY = inp.get("origin_y", 0.0)
T = inp.get("wall_t", 300.0)
SHAFTS = inp.get("shafts", [
    {"name": "TM", "w": 2300.0, "d": 2300.0, "opening_w": 1200.0, "opening_h": 2150.0},
    {"name": "TMR", "w": 1700.0, "d": 1700.0, "opening_w": 1200.0, "opening_h": 2150.0},
])
LEVEL_NAME = inp.get("level", u"Tầng 1")
TOP_NAME = inp.get("top_level", u"Tầng 2")
TYPE_NAME = inp.get("wall_type", "WS_AC300")
SRC_TYPE = inp.get("src_wall_type", "WS_AC200")


def tname(e):
    p = e.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
    return p.AsString() if p else e.Name


levels = {}
for l in DB.FilteredElementCollector(doc).OfClass(DB.Level):
    levels[l.Name] = l
lvl = levels[LEVEL_NAME]
top = levels[TOP_NAME]
wtypes = {}
for wt in DB.FilteredElementCollector(doc).OfClass(DB.WallType):
    wtypes[tname(wt)] = wt

report = {"walls": [], "openings": []}
t = DB.Transaction(doc, "AV TM test shafts")
t.Start()
try:
    wt = wtypes.get(TYPE_NAME)
    if wt is None:
        wt = wtypes[SRC_TYPE].Duplicate(TYPE_NAME)
        cs = wt.GetCompoundStructure()
        layers = cs.GetLayers()
        core = None
        for i in range(layers.Count):
            if layers[i].Function == DB.MaterialFunctionAssignment.Structure:
                core = i
        if core is None:
            core = 0
        # set the structure layer so the total becomes T
        other = 0.0
        for i in range(layers.Count):
            if i != core:
                other += layers[i].Width
        cs.SetLayerWidth(core, T * MM - other)
        wt.SetCompoundStructure(cs)
        report["new_type"] = TYPE_NAME
    x = OX
    for s in SHAFTS:
        w, d = s["w"], s["d"]
        # wall centre lines: inside box (x .. x+w, OY .. OY+d) grown by T/2
        x0, y0 = x - T / 2.0, OY - T / 2.0
        x1, y1 = x + w + T / 2.0, OY + d + T / 2.0
        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        walls = []
        for i in range(4):
            a = pts[i]
            b = pts[(i + 1) % 4]
            ln = DB.Line.CreateBound(DB.XYZ(a[0] * MM, a[1] * MM, 0), DB.XYZ(b[0] * MM, b[1] * MM, 0))
            wl = DB.Wall.Create(doc, ln, wt.Id, lvl.Id, (top.Elevation - lvl.Elevation), 0.0, False, False)
            wl.get_Parameter(DB.BuiltInParameter.WALL_HEIGHT_TYPE).Set(top.Id)
            wl.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set("AV_TM_TEST " + s["name"])
            walls.append(wl)
            report["walls"].append(wl.Id.Value)
        # opening in the south wall (first wall), centred on the shaft
        cx = x + w / 2.0
        ow, oh = s["opening_w"], s["opening_h"]
        p1 = DB.XYZ((cx - ow / 2.0) * MM, y0 * MM, lvl.Elevation)
        p2 = DB.XYZ((cx + ow / 2.0) * MM, y0 * MM, lvl.Elevation + oh * MM)
        op = doc.Create.NewOpening(walls[0], p1, p2)
        report["openings"].append({"shaft": s["name"], "id": op.Id.Value, "centre_x_mm": cx, "face_y_mm": OY - T})
        x += w + T + 3000.0
    t.Commit()
except Exception as e:
    t.RollBack()
    report["error"] = str(e)
result = report
