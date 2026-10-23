# -*- coding: utf-8 -*-
"""03_check_view.py - make a check plan view of a placed son ke vach level, for capture_view / the user's review.

pyRevit agent: run_modify, engine=cpython, workspace = this folder. MODIFIES THE MODEL (adds one plan view only;
annotation-free). Run after 02_place_markings.py was KEPT (not a dry run).
  - duplicates the plan view the run was exported from (export.json view_id) as 'AV_SKV kiem tra Ham N'
    (a free name: ' (2)', ' (3)' ... added, nothing renamed or replaced), no view template
  - crop box around everything tagged 'AV_SKV Ham N' on the level, + 5 m
Then: capture_view(view='<name>') -> PNG (the agent saves it under %APPDATA%\\pyRevit\\agent\\captures).

inputs: run_dir (required)
"""
import importlib, json, os
from pyrevit.api import DB
import skv_common as C
importlib.reload(C)

I = inputs if isinstance(inputs, dict) else {}
RUN = I["run_dir"]
exp = json.load(open(os.path.join(RUN, "export.json"), encoding="utf-8"))
N = str(exp["level_no"])
level = C.level_by_name(doc, exp["level"])
src = doc.GetElement(DB.ElementId(int(exp["view_id"])))
ids = C.tagged(doc, level, C.TAG % N)
if not ids:
    raise Exception("nothing tagged '%s' on %s - run 02_place_markings.py (not a dry run) first" % (C.TAG % N, level.Name))

names = set(v.Name for v in DB.FilteredElementCollector(doc).OfClass(DB.View))
base = u"AV_SKV kiem tra Ham %s" % N
name, k = base, 2
while name in names:
    name = u"%s (%d)" % (base, k); k += 1

xs, ys = [], []
for i in ids:
    bb = doc.GetElement(DB.ElementId(i)).get_BoundingBox(None)
    if bb:
        xs += [bb.Min.X, bb.Max.X]; ys += [bb.Min.Y, bb.Max.Y]

t = DB.Transaction(doc, u"AV_SKV check view Ham %s" % N)
t.Start()
vid = src.Duplicate(DB.ViewDuplicateOption.Duplicate)
v = doc.GetElement(vid)
v.Name = name
if v.ViewTemplateId != DB.ElementId.InvalidElementId:
    v.ViewTemplateId = DB.ElementId.InvalidElementId
m = 5000.0 * C.MM
cb = v.CropBox
inv = cb.Transform.Inverse          # crop box is in the view's own frame (rotated views)
pts = []                         # plain loops: nested comprehensions lose their inner variable in this runtime
for x_ in (min(xs) - m, max(xs) + m):
    for y_ in (min(ys) - m, max(ys) + m):
        pts.append(inv.OfPoint(DB.XYZ(x_, y_, 0)))
cb.Min = DB.XYZ(min(p.X for p in pts), min(p.Y for p in pts), cb.Min.Z)
cb.Max = DB.XYZ(max(p.X for p in pts), max(p.Y for p in pts), cb.Max.Z)
v.CropBox = cb
v.CropBoxActive = True
v.CropBoxVisible = False
t.Commit()
result = {"view": name, "view_id": vid.Value, "tagged_elements": len(ids),
          "next": "capture_view(view='%s')" % name}
