# -*- coding: utf-8 -*-
"""
03_detect_spaces.py: READ-ONLY in effect. Nothing is kept in the model.

Finds every enclosed space on a level WITHOUT needing Room elements:
  - inside a transaction, Revit places temporary rooms in every empty enclosed
    circuit (Document.Create.NewRooms2), the same way "Place Rooms Automatically" does
  - each space (temporary or existing room) is recognised from its furniture (finishes_common.classify)
  - outlines (finish face) + label point are saved, then the transaction is ROLLED BACK
Output: 08_room-finishes/NN_<model>_spaces/spaces.json, spaces.csv, summary.txt
spaces.json feeds 04_mark_spaces.py (filled regions to check) and later the build.

inputs (optional): level (name; default = level of the active plan view)
"""
import os
import json
from collections import Counter

from pyrevit.api import DB

import finishes_common as C

inputs = globals().get("inputs") or {}


def pick_level():
    name = inputs.get("level")
    for lv in DB.FilteredElementCollector(doc).OfClass(DB.Level):
        if name and lv.Name == name:
            return lv
    if not name and isinstance(doc.ActiveView, DB.ViewPlan) and doc.ActiveView.GenLevel:
        return doc.ActiveView.GenLevel
    raise ValueError(u"level not found: %s (open a plan view or pass inputs.level)" % name)


def xy(p):
    return [round(p.X, 6), round(p.Y, 6)]


def curve_data(c):
    """Line -> {'t':'line','p':[a,b]}; Arc -> {'t':'arc','p':[a,mid,b]}; other -> polyline."""
    if isinstance(c, DB.Line):
        return [{"t": "line", "p": [xy(c.GetEndPoint(0)), xy(c.GetEndPoint(1))]}]
    if isinstance(c, DB.Arc):
        return [{"t": "arc", "p": [xy(c.GetEndPoint(0)), xy(c.Evaluate(0.5, True)), xy(c.GetEndPoint(1))]}]
    pts = list(c.Tessellate())
    return [{"t": "line", "p": [xy(a), xy(b)]} for a, b in zip(pts[:-1], pts[1:])]


level = pick_level()
phase = C.last_phase(doc)
opts = DB.SpatialElementBoundaryOptions()
opts.SpatialElementBoundaryLocation = DB.SpatialElementBoundaryLocation.Finish

existing = set(r.Id.Value for r in DB.FilteredElementCollector(doc)
               .OfCategory(DB.BuiltInCategory.OST_Rooms).WhereElementIsNotElementType())

spaces = []
temp_count = 0
tx = DB.Transaction(doc, "TEMP detect spaces (rolled back)")
tx.Start()
try:
    try:
        doc.Create.NewRooms2(level, phase)
    except Exception as e:
        print("NewRooms2: %s" % e)
    doc.Regenerate()
    rooms, unplaced, orphans = C.classify(doc)
    for info in rooms:
        if info["level"] != level.Name:
            continue
        room = doc.GetElement(DB.ElementId(info["room_id"]))
        loops = []
        for seg_list in room.GetBoundarySegments(opts) or []:
            loop = []
            for seg in seg_list:
                loop.extend(curve_data(seg.GetCurve()))
            loops.append(loop)
        pt = room.Location.Point if room.Location else None
        is_room = info["room_id"] in existing
        spaces.append({
            "room_number": info["number"] if is_room else "",
            "room_name": info["name"] if is_room else "",
            "has_room": is_room,
            "area_m2": info["area_m2"],
            "type": info["type"], "type_label": info["type_label"], "status": info["status"],
            "scores_txt": info["scores_txt"], "evidence_txt": info["evidence_txt"],
            "label_xy": xy(pt) if pt else None,
            "loops": loops,
        })
finally:
    tx.RollBack()  # temporary rooms are discarded: the model is unchanged

# stable ids: top-to-bottom, left-to-right
spaces.sort(key=lambda s: (-(s["label_xy"] or [0, 0])[1], (s["label_xy"] or [0, 0])[0]))
MIN_AREA = float(inputs.get("min_area_m2", getattr(C.R, "MIN_SPACE_AREA_M2", 1.0)))
for i, s in enumerate(spaces, 1):
    s["space_id"] = "S%02d" % i
    s["small"] = s["area_m2"] < MIN_AREA  # wall gaps / shafts: kept in the data, not marked
    if s["small"]:
        s["status"] = u"too small (< %.2f m2), ignored" % MIN_AREA
temp_count = len([s for s in spaces if not s["has_room"]])

folder = C.new_run_folder(doc, "spaces")
with open(os.path.join(folder, "spaces.json"), "w", encoding="utf-8") as f:
    json.dump({"model": doc.Title, "level": level.Name, "level_id": level.Id.Value,
               "phase": phase.Name if phase else None, "spaces": spaces}, f, ensure_ascii=False, indent=1)
C.write_csv(os.path.join(folder, "spaces.csv"), spaces,
            ["space_id", "has_room", "room_number", "room_name", "area_m2", "type", "type_label",
             "status", "scores_txt", "evidence_txt"])
by_type = Counter(s["type_label"] for s in spaces)
C.write_text(os.path.join(folder, "summary.txt"),
             [u"Spaces on %s: %d (%d without a Room element)" % (level.Name, len(spaces), temp_count), u""]
             + [u"  %-40s %d" % kv for kv in sorted(by_type.items())] + [u""]
             + [u"  %s %s %.2f m2 -> %s | %s | %s" % (s["space_id"], s["room_number"] or "(no room)", s["area_m2"],
                                                     s["type_label"], s["status"], s["evidence_txt"]) for s in spaces])

result = {
    "output_folder": folder, "level": level.Name,
    "spaces": len(spaces), "spaces_without_room": temp_count,
    "by_type": dict(by_type),
    "list": [[s["space_id"], s["room_number"], s["area_m2"], s["type"], s["status"]] for s in spaces],
}
