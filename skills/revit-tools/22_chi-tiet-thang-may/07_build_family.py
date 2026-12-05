# -*- coding: utf-8 -*-
"""Agent wrapper: build / redraw the lift door surround families and place them on lift door walls.
MODIFIES THE MODEL: loads families + places instances (dry run first). Engine: CPython or IronPython.
Inputs:
  lifts: [{"lift": "TM" | "TMR", "sizes": {opening_w, door_w, ffl, door_h, top, wall_t} (mm, optional:
           defaults = the DWG sizes), "places": [{"wall_id": int, "centre": [x, y], "lobby": [x, y]} (mm)]}]
  skip_existing: true = don't place a second surround where one of the same family already sits (default true)
Logic in 11_pyrevit/AV_Tools.extension/lib/av_tm_family.py.
"""
import sys
import time

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)
import av_tm_family as tmf
try:
    reload(tmf)  # noqa: F821  (IronPython)
except NameError:
    import importlib
    importlib.reload(tmf)
from pyrevit.api import DB

MM = 1.0 / 304.8
inp = inputs if "inputs" in dir() else {}  # noqa: F821
LIFTS = inp.get("lifts", [])
SKIP = inp.get("skip_existing", True)
profiles = tmf.load_profiles()
t0 = time.time()
out = {"families": [], "placed": [], "skipped": [], "errors": []}


def eid(i):
    try:
        return DB.ElementId(int(i))
    except TypeError:
        from System import Int64
        return DB.ElementId(Int64(int(i)))


def ival(e):
    return e.Id.Value if hasattr(e.Id, "Value") else e.Id.IntegerValue


for row in LIFTS:
    lift = row["lift"]
    sizes = tmf.default_sizes(profiles[lift])
    sizes.update(row.get("sizes", {}))
    try:
        info = tmf.ensure_family(doc, app, lift, sizes, profiles)  # noqa: F821
        out["families"].append(info)
    except Exception as e:
        out["errors"].append("%s family: %s" % (lift, e))
        continue
    fam = tmf.find_family(doc, info["name"])
    sym = doc.GetElement(list(fam.GetFamilySymbolIds())[0])
    existing = []
    for fi in DB.FilteredElementCollector(doc).OfClass(DB.FamilyInstance):
        if fi.Symbol.Family.Id == fam.Id:
            existing.append(fi)
    t = DB.Transaction(doc, "AV TM place khuon cua")
    t.Start()
    try:
        for p in row.get("places", []):
            wall = doc.GetElement(eid(p["wall_id"]))
            c = DB.XYZ(p["centre"][0] * MM, p["centre"][1] * MM, 0.0)
            near = [fi for fi in existing if fi.Host is not None and fi.Host.Id == wall.Id and
                    abs(((fi.GetTransform().Origin.X - c.X) ** 2 + (fi.GetTransform().Origin.Y - c.Y) ** 2) ** 0.5) < 400 * MM]
            if SKIP and near:
                out["skipped"].append({"wall_id": p["wall_id"], "existing": ival(near[0])})
                continue
            lvl = doc.GetElement(wall.LevelId)
            off = wall.get_Parameter(DB.BuiltInParameter.WALL_BASE_OFFSET).AsDouble()
            lob = DB.XYZ(p["lobby"][0] * MM, p["lobby"][1] * MM, lvl.Elevation + 1.0)
            fi = tmf.place(doc, sym, wall, c, lob, lvl.Elevation + off, sizes)
            out["placed"].append({"lift": lift, "id": ival(fi), "wall_id": p["wall_id"]})
        t.Commit()
    except Exception as e:
        t.RollBack()
        out["errors"].append("%s place: %s" % (lift, e))
out["seconds"] = round(time.time() - t0, 1)
result = out
