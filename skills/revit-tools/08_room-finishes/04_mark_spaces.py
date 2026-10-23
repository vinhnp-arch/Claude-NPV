# -*- coding: utf-8 -*-
"""
04_mark_spaces.py: MODIFIES THE MODEL (one transaction), annotation only, no model geometry.

Reads the latest NN_<model>_spaces/spaces.json (from 03_detect_spaces.py) and, so the user can check
and correct the recognition, creates:
  - a NEW plan view "AV_Check Spaces - <level>" (duplicate of a plan of that level, without detailing,
    view template removed so the colours show). The user's own views are not touched.
  - one FILLED REGION per space (spaces smaller than MIN_SPACE_AREA_M2 are skipped),
    colour by detected type (per-element override in the check view only)
    Comments = "agent:space:<S-id>:<type>"   <- the user corrects the TYPE here (last part),
                                                and may edit the boundary (Edit Boundary)
  - one TEXT NOTE per space: "<S-id> <type>  <area> m2" (+ "?" when uncertain)

Never deletes. Running again creates a new check view "... (2)" instead of reusing one.
inputs (optional): spaces_json (path), source_view_id (plan view to duplicate)
"""
import os
import re
import json

from pyrevit.api import DB
from System.Collections.Generic import List

import finishes_common as C

inputs = globals().get("inputs") or {}

COLORS = {  # RGB per room type (check view only)
    "bedroom": (120, 170, 255), "wc": (90, 210, 210), "kitchen": (255, 170, 80),
    "dining": (255, 210, 90), "living": (140, 220, 120), "laundry": (190, 150, 230),
    "entry": (230, 160, 200), "living_dining_kitchen": (200, 230, 90),
    "living_dining": (170, 225, 100), "dining_kitchen": (255, 190, 90), "living_kitchen": (180, 220, 110),
    "unknown": (200, 200, 200),
}


def latest_spaces_json():
    root = C.out_root()
    cands = sorted(d for d in os.listdir(root) if re.match(r"^\d\d_.*_spaces$", d)
                   and os.path.isfile(os.path.join(root, d, "spaces.json")))
    if not cands:
        raise ValueError("no *_spaces/spaces.json found: run 03_detect_spaces.py first")
    return os.path.join(root, cands[-1], "spaces.json")


def unique_view_name(base):
    names = set(v.Name for v in DB.FilteredElementCollector(doc).OfClass(DB.View))
    if base not in names:
        return base
    n = 2
    while "%s (%d)" % (base, n) in names:
        n += 1
    return "%s (%d)" % (base, n)


def source_plan(level_id):
    vid = inputs.get("source_view_id")
    if vid:
        return doc.GetElement(DB.ElementId(int(vid)))
    av = doc.ActiveView
    if isinstance(av, DB.ViewPlan) and av.GenLevel and av.GenLevel.Id.Value == level_id and not av.IsTemplate:
        return av
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        if not v.IsTemplate and v.GenLevel and v.GenLevel.Id.Value == level_id \
                and v.ViewType == DB.ViewType.FloorPlan:
            return v
    raise ValueError("no floor plan found for the level")


def solid_fill_id():
    for fp in DB.FilteredElementCollector(doc).OfClass(DB.FillPatternElement):
        p = fp.GetFillPattern()
        if p.IsSolidFill and p.Target == DB.FillPatternTarget.Drafting:
            return fp.Id
    return DB.ElementId.InvalidElementId


def pick_type(cls, group=None):
    types = list(DB.FilteredElementCollector(doc).OfClass(cls))
    for t in types:
        if C.type_name(t).startswith("AV_"):
            return t.Id
    if group is not None:
        return doc.GetDefaultElementTypeId(group)
    return types[0].Id


def to_loops(loops_data, z):
    out = List[DB.CurveLoop]()
    for loop_data in loops_data:
        loop = DB.CurveLoop()
        for c in loop_data:
            p = [DB.XYZ(x, y, z) for x, y in c["p"]]
            if c["t"] == "arc":
                loop.Append(DB.Arc.Create(p[0], p[2], p[1]))
            else:
                loop.Append(DB.Line.CreateBound(p[0], p[1]))
        out.Add(loop)
    return out


path = inputs.get("spaces_json") or latest_spaces_json()
with open(path, encoding="utf-8") as f:
    data = json.load(f)
level = doc.GetElement(DB.ElementId(int(data["level_id"])))
z = level.Elevation

made, failed, skipped_small = [], [], 0
tx = DB.Transaction(doc, "AV Check spaces")
tx.Start()
try:
    src = source_plan(level.Id.Value)
    view = doc.GetElement(src.Duplicate(DB.ViewDuplicateOption.Duplicate))
    view.Name = unique_view_name(u"AV_Check Spaces - %s" % level.Name)
    if view.ViewTemplateId != DB.ElementId.InvalidElementId:
        view.ViewTemplateId = DB.ElementId.InvalidElementId

    fr_type = pick_type(DB.FilledRegionType)
    txt_type = pick_type(DB.TextNoteType, DB.ElementTypeGroup.TextNoteType)
    solid = solid_fill_id()

    for s in data["spaces"]:
        if s.get("small"):
            skipped_small += 1
            continue
        try:
            note = ""
            try:
                fr = DB.FilledRegion.Create(doc, fr_type, view.Id, to_loops(s["loops"], z))
            except Exception:
                fr = None
                if len(s["loops"]) > 1:
                    # inner loops touching the outline (columns on the wall face): outer outline only
                    try:
                        fr = DB.FilledRegion.Create(doc, fr_type, view.Id, to_loops(s["loops"][:1], z))
                        failed.append([s["space_id"], "holes dropped (outer outline only)"])
                    except Exception:
                        fr = None
                if fr is None:
                    # outline touches itself (pinches through a narrow gap): 600x600 marker at the label
                    cx, cy = s["label_xy"] or s["loops"][0][0]["p"][0]
                    h = 300.0 / 304.8
                    sq = [[{"t": "line", "p": [[cx - h, cy - h], [cx + h, cy - h]]},
                           {"t": "line", "p": [[cx + h, cy - h], [cx + h, cy + h]]},
                           {"t": "line", "p": [[cx + h, cy + h], [cx - h, cy + h]]},
                           {"t": "line", "p": [[cx - h, cy + h], [cx - h, cy - h]]}]]
                    fr = DB.FilledRegion.Create(doc, fr_type, view.Id, to_loops(sq, z))
                    failed.append([s["space_id"], "outline self-touching: 600x600 MARKER only, check boundary"])
            fr.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(
                "agent:space:%s:%s" % (s["space_id"], s["type"]))
            ogs = DB.OverrideGraphicSettings()
            r, g, b = COLORS.get(s["type"], (200, 200, 200))
            col = DB.Color(r, g, b)
            if solid != DB.ElementId.InvalidElementId:
                ogs.SetSurfaceForegroundPatternId(solid)
            ogs.SetSurfaceForegroundPatternColor(col)
            ogs.SetSurfaceTransparency(40)
            view.SetElementOverrides(fr.Id, ogs)

            lx, ly = s["label_xy"] or s["loops"][0][0]["p"][0]
            flag = "" if s["status"] == "ok" else " ?"
            label = u"%s %s%s\n%.1f m2" % (s["space_id"], s["type"], flag, s["area_m2"])
            tn = DB.TextNote.Create(doc, view.Id, DB.XYZ(lx, ly, z), label, txt_type)
            made.append([s["space_id"], s["type"], fr.Id.Value, tn.Id.Value])
        except Exception as e:
            failed.append([s["space_id"], str(e)])
    tx.Commit()
except Exception:
    if tx.HasStarted() and not tx.HasEnded():
        tx.RollBack()
    raise

result = {
    "spaces_json": path,
    "check_view": view.Name, "check_view_id": view.Id.Value,
    "filled_regions": len(made), "skipped_small": skipped_small,
    "failed": failed,
}
