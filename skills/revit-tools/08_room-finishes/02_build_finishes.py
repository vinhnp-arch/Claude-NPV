# -*- coding: utf-8 -*-
"""
02_build_finishes.py: MODIFIES THE MODEL (one transaction "AV Room finishes").

For every placed room recognised with status "ok" (see 01_classify_rooms.py):
  1. creates the missing company AV_ ceiling types listed in room_rules.CEILING_TYPES
  2. creates a finish floor and a ceiling from the room boundary (wall finish face),
     using the floor / ceiling type, offset and height in room_rules.FINISH_RULES
  3. tags each new element's Comments: agent:roomfinish:floor:<roomId> / ...:ceiling:<roomId>

Safety:
  - Never deletes anything. Rooms that already have a tagged floor/ceiling are SKIPPED (re-run safe).
  - Rules still "[Chờ bổ sung]" -> that room type is skipped, nothing guessed.
  - Uncertain rooms are skipped unless inputs {"include_uncertain": true}.
  - Always dry-run first: run_modify(dry_run=true, inputs={"dry_run": true}).

Optional inputs:
  dry_run (bool)            only names the output folder "..._build-dryrun"
  include_uncertain (bool)  also build rooms whose status is not "ok"
  room_ids (list of int)    only these rooms

Output: 08_room-finishes/NN_<model>_build[-dryrun]/build.csv, summary.txt
"""
import os
from collections import Counter

from pyrevit.api import DB
from System.Collections.Generic import List

import room_rules as R
import finishes_common as C

inputs = globals().get("inputs") or {}
DRY = bool(inputs.get("dry_run"))
INCLUDE_UNCERTAIN = bool(inputs.get("include_uncertain"))
ONLY_IDS = set(int(i) for i in (inputs.get("room_ids") or []))
TAG = "agent:roomfinish:"


def mm(v):
    return DB.UnitUtils.ConvertToInternalUnits(float(v), DB.UnitTypeId.Millimeters)


def is_pending(v):
    return isinstance(v, str) and v.strip() == R.PENDING


def types_by_name(cls):
    return dict((C.type_name(t), t) for t in DB.FilteredElementCollector(doc).OfClass(cls))


def material_id(name):
    if not name:
        return DB.ElementId.InvalidElementId
    for m in DB.FilteredElementCollector(doc).OfClass(DB.Material):
        if m.Name == name:
            return m.Id
    raise ValueError(u"material not found: %s" % name)


def existing_tags():
    """Room ids that already have an agent floor / ceiling (so re-runs skip them)."""
    done = {"floor": set(), "ceiling": set()}
    for bic in (DB.BuiltInCategory.OST_Floors, DB.BuiltInCategory.OST_Ceilings):
        for e in DB.FilteredElementCollector(doc).OfCategory(bic).WhereElementIsNotElementType():
            c = C.param_str(e, DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS) or ""
            if c.startswith(TAG):
                parts = c[len(TAG):].split(":")
                if len(parts) == 2 and parts[0] in done:
                    try:
                        done[parts[0]].add(int(parts[1]))
                    except ValueError:
                        pass
    return done


def room_loops(room):
    """Closed CurveLoops of the room boundary at the wall finish face (outer + holes)."""
    opts = DB.SpatialElementBoundaryOptions()
    opts.SpatialElementBoundaryLocation = DB.SpatialElementBoundaryLocation.Finish
    loops = List[DB.CurveLoop]()
    for seg_list in room.GetBoundarySegments(opts) or []:
        loop = DB.CurveLoop()
        for seg in seg_list:
            loop.Append(seg.GetCurve())
        if loop.IsOpen():
            raise ValueError("boundary loop is open")
        loops.Add(loop)
    if loops.Count == 0:
        raise ValueError("no boundary")
    return loops


def create_ceiling_type(spec, ceiling_types):
    base = ceiling_types.get(R.CEILING_BASE_TYPE)
    if base is None:
        raise ValueError(u"base ceiling type not found: %s" % R.CEILING_BASE_TYPE)
    layers = List[DB.CompoundStructureLayer]()
    for lay in spec["layers"]:
        if is_pending(lay.get("thickness_mm")) or is_pending(lay.get("material")):
            raise ValueError(u"layer values still %s" % R.PENDING)
        func = getattr(DB.MaterialFunctionAssignment, lay.get("function", "Finish1"))
        layers.Add(DB.CompoundStructureLayer(mm(lay["thickness_mm"]), func, material_id(lay.get("material"))))
    new_type = base.Duplicate(spec["name"])
    new_type.SetCompoundStructure(DB.CompoundStructure.CreateSimpleCompoundStructure(layers))
    return new_type


# ---------------------------------------------------------------- 1. recognise rooms (read-only)
rooms, unplaced, orphans = C.classify(doc)
floor_types = types_by_name(DB.FloorType)
ceiling_types = types_by_name(DB.CeilingType)
done = existing_tags()

rows = []           # one row per room for build.csv
created = Counter()
new_ceiling_types = []

tx = DB.Transaction(doc, "AV Room finishes")
tx.Start()
try:
    # ------------------------------------------------------------ 2. company ceiling types
    for spec in R.CEILING_TYPES:
        name = spec.get("name")
        if not name or is_pending(name) or name in ceiling_types:
            continue
        try:
            ceiling_types[name] = create_ceiling_type(spec, ceiling_types)
            new_ceiling_types.append(name)
        except Exception as e:
            rows.append({"room_id": "", "number": "", "name": name, "level": "", "type": "ceiling type",
                         "result": u"NOT created: %s" % e})

    # ------------------------------------------------------------ 3. floors + ceilings per room
    for info in rooms:
        rid = info["room_id"]
        if ONLY_IDS and rid not in ONLY_IDS:
            continue
        row = dict((k, info[k]) for k in ("room_id", "number", "name", "level", "area_m2", "type", "status"))
        row["type_label"] = info["type_label"]
        notes = []

        if info["status"] != "ok" and not INCLUDE_UNCERTAIN:
            row["result"] = u"skipped: uncertain type (%s)" % info["status"]
            rows.append(row)
            continue
        rule = R.FINISH_RULES.get(info["type"])
        if rule is None:
            row["result"] = u"skipped: no rule for type '%s'" % info["type"]
            rows.append(row)
            continue

        room = doc.GetElement(DB.ElementId(rid))
        try:
            loops = room_loops(room)
        except Exception as e:
            row["result"] = u"skipped: %s" % e
            rows.append(row)
            continue

        # floor
        ft = rule.get("floor_type")
        if ft is None:
            notes.append("floor: not required")
        elif is_pending(ft) or is_pending(rule.get("floor_offset_mm")):
            notes.append(u"floor: rule %s" % R.PENDING)
        elif rid in done["floor"]:
            notes.append("floor: already exists (skipped)")
        elif ft not in floor_types:
            notes.append(u"floor: type not found '%s'" % ft)
        else:
            try:
                fl = DB.Floor.Create(doc, loops, floor_types[ft].Id, room.LevelId)
                fl.get_Parameter(DB.BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM).Set(mm(rule["floor_offset_mm"] or 0))
                fl.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set("%sfloor:%d" % (TAG, rid))
                row["floor_id"] = fl.Id.Value
                created["floor"] += 1
                notes.append(u"floor: %s" % ft)
            except Exception as e:
                notes.append(u"floor: FAILED %s" % e)

        # ceiling
        ct = rule.get("ceiling_type")
        if ct is None:
            notes.append("ceiling: not required")
        elif is_pending(ct) or is_pending(rule.get("ceiling_height_mm")):
            notes.append(u"ceiling: rule %s" % R.PENDING)
        elif rid in done["ceiling"]:
            notes.append("ceiling: already exists (skipped)")
        elif ct not in ceiling_types:
            notes.append(u"ceiling: type not found '%s'" % ct)
        else:
            try:
                ce = DB.Ceiling.Create(doc, loops, ceiling_types[ct].Id, room.LevelId)
                ce.get_Parameter(DB.BuiltInParameter.CEILING_HEIGHTABOVELEVEL_PARAM).Set(mm(rule["ceiling_height_mm"]))
                ce.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set("%sceiling:%d" % (TAG, rid))
                row["ceiling_id"] = ce.Id.Value
                created["ceiling"] += 1
                notes.append(u"ceiling: %s @ %s mm" % (ct, rule["ceiling_height_mm"]))
            except Exception as e:
                notes.append(u"ceiling: FAILED %s" % e)

        row["result"] = " | ".join(notes)
        rows.append(row)

    # ------------------------------------------------------------ 4. read back areas
    doc.Regenerate()
    for row in rows:
        for key, col in (("floor_id", "floor_area_m2"), ("ceiling_id", "ceiling_area_m2")):
            if row.get(key):
                el = doc.GetElement(DB.ElementId(row[key]))
                p = el.get_Parameter(DB.BuiltInParameter.HOST_AREA_COMPUTED) if el else None
                row[col] = round(p.AsDouble() * C.SQFT_TO_M2, 2) if p else ""
        if row.get("floor_area_m2") and row.get("area_m2"):
            diff = abs(row["floor_area_m2"] - row["area_m2"]) / row["area_m2"]
            row["area_check"] = "ok" if diff <= 0.01 else u"differs %.1f%% - Cần xác nhận lại" % (diff * 100)

    tx.Commit()
except Exception:
    if tx.HasStarted() and not tx.HasEnded():
        tx.RollBack()
    raise

# ---------------------------------------------------------------- 5. report
folder = C.new_run_folder(doc, "build-dryrun" if DRY else "build")
C.write_csv(os.path.join(folder, "build.csv"), rows,
            ["room_id", "level", "number", "name", "area_m2", "type", "type_label", "status",
             "floor_id", "floor_area_m2", "area_check", "ceiling_id", "ceiling_area_m2", "result"])
skipped = [r for r in rows if not r.get("floor_id") and not r.get("ceiling_id")]
lines = [
    u"Room finishes %s: %s" % ("DRY RUN (rolled back)" if DRY else "BUILD", doc.Title),
    u"Floors created: %d | ceilings created: %d | new AV_ ceiling types: %s"
    % (created["floor"], created["ceiling"], ", ".join(new_ceiling_types) or "none"),
    u"Rooms without anything built: %d | unplaced rooms (ignored): %d" % (len(skipped), len(unplaced)),
    u"",
] + [u"  %s %s [%s] %s -> %s" % (r.get("number"), r.get("name"), r.get("level"),
                                 r.get("type_label", r.get("type")), r.get("result")) for r in rows]
C.write_text(os.path.join(folder, "summary.txt"), lines)

result = {
    "dry_run_label": DRY,
    "output_folder": folder,
    "floors_created": created["floor"],
    "ceilings_created": created["ceiling"],
    "new_ceiling_types": new_ceiling_types,
    "rooms_nothing_built": len(skipped),
    "rows": [{"number": r.get("number"), "type": r.get("type"), "result": r.get("result"),
              "area_check": r.get("area_check")} for r in rows[:60]],
}
