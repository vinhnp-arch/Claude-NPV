# -*- coding: utf-8 -*-
"""
Shared helpers for the room-finishes tool (CPython 3 engine of the pyRevit agent).
- room recognition from furniture (used by 01_classify_rooms.py and 02_build_finishes.py)
- output folder + CSV writing
Read-only: nothing here changes the model.
"""
import io
import os
import re
import csv
import unicodedata

from pyrevit.api import DB

import room_rules as R

SQFT_TO_M2 = 0.09290304

# Categories whose placed instances are used to recognise rooms
FURNITURE_CATEGORIES = [
    DB.BuiltInCategory.OST_Furniture,
    DB.BuiltInCategory.OST_PlumbingFixtures,
    DB.BuiltInCategory.OST_FurnitureSystems,
    DB.BuiltInCategory.OST_Casework,
    DB.BuiltInCategory.OST_SpecialityEquipment,
]


# ---------------------------------------------------------------- text helpers
def norm(text):
    """Lower-case, accents removed (đ -> d), spaces/punctuation removed: 'M_Bàn ăn 4' -> 'mbanan4'."""
    if not text:
        return ""
    text = text.replace(u"đ", "d").replace(u"Đ", "D")
    text = unicodedata.normalize("NFD", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]", "", text.lower())


def type_label(type_id):
    vn, en = R.ROOM_TYPES.get(type_id, (type_id, type_id))
    return u"%s (%s)" % (vn, en)


def param_str(element, bip):
    p = element.get_Parameter(bip)
    return p.AsString() if p else None


def type_name(element_type):
    p = element_type.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
    return p.AsString() if p else element_type.Name


# ---------------------------------------------------------------- output files
def out_root():
    """Outputs go next to room_rules.py (the 08_room-finishes folder)."""
    return os.path.dirname(os.path.abspath(R.__file__))


def new_run_folder(doc, step):
    """Create the next NN_<model>_<step> folder. Never reuses an existing one."""
    root = out_root()
    nums = [int(d[:2]) for d in os.listdir(root)
            if re.match(r"^\d\d_", d) and os.path.isdir(os.path.join(root, d))]
    nn = (max(nums) + 1) if nums else 1
    model = re.sub(r'[\\/:*?"<>|\s]+', "-", doc.Title or "model").strip("-")
    folder = os.path.join(root, "%02d_%s_%s" % (nn, model, step))
    os.makedirs(folder)
    return folder


def write_csv(path, rows, fields):
    # utf-8-sig so Excel shows Vietnamese correctly
    with io.open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow(row)


def write_text(path, lines):
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(u"\n".join(lines) + u"\n")


# ---------------------------------------------------------------- recognition
def last_phase(doc):
    phases = [p for p in doc.Phases]
    return phases[-1] if phases else None


def room_of(doc, inst, phase):
    """Room containing a family instance: Revit's own lookup, then its location point."""
    room = None
    try:
        room = inst.get_Room(phase) if phase else inst.Room
    except Exception:
        room = None
    if room is None:
        loc = inst.Location
        if isinstance(loc, DB.LocationPoint):
            pt = loc.Point + DB.XYZ(0, 0, 0.5)  # 0.5 ft up, so points on the floor still hit
            try:
                room = doc.GetRoomAtPoint(pt, phase) if phase else doc.GetRoomAtPoint(pt)
            except Exception:
                room = None
    return room


def match_signatures(family_name):
    """All (room type, weight) pairs a family name matches."""
    fam = norm(family_name)
    return [(rtype, w) for (kw, rtype, w) in R.SIGNATURES if norm(kw) in fam]


def decide(scores):
    """
    scores: {room type: total score}
    returns (type_id, status). status 'ok' = confident; anything else needs checking.
    """
    if not scores:
        return "unknown", "no furniture"
    present = set(t for t, s in scores.items() if s >= R.PRESENT_SCORE)
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    if not present:
        return ranked[0][0], u"weak evidence - Cần xác nhận lại"
    if len(present) == 1:
        return list(present)[0], "ok"
    # several types present: open-plan / combined room
    for members, result in R.COMBOS:
        if set(members) == present:
            return result, "ok"
    best = None
    for members, result in R.COMBOS:
        if set(members) <= present and (best is None or len(members) > len(best[0])):
            best = (set(members), result)
    if best:
        left = sorted(present - best[0])
        return best[1], u"also found %s - Cần xác nhận lại" % ", ".join(left)
    return ranked[0][0], u"mixed (%s) - Cần xác nhận lại" % ", ".join(sorted(present))


def classify(doc):
    """
    Read-only. Returns (rooms, unplaced, orphans)
      rooms:    list of dicts for placed rooms, with detected type and evidence
      unplaced: list of dicts for unplaced / unenclosed rooms (Area = 0)
      orphans:  furniture not inside any room
    """
    phase = last_phase(doc)

    rooms = {}
    unplaced = []
    for r in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
        lvl = doc.GetElement(r.LevelId) if r.LevelId and r.LevelId.Value > 0 else None
        info = {
            "room_id": r.Id.Value,
            "number": r.Number,
            "name": param_str(r, DB.BuiltInParameter.ROOM_NAME),
            "level": lvl.Name if lvl else "",
            "area_m2": round(r.Area * SQFT_TO_M2, 2),
            "scores": {},
            "evidence": [],
        }
        if r.Area <= 0 or r.Location is None:
            info["reason"] = "not placed" if r.Location is None else "not enclosed / redundant"
            unplaced.append(info)
        else:
            rooms[r.Id.Value] = info

    orphans = []
    for cat in FURNITURE_CATEGORIES:
        col = DB.FilteredElementCollector(doc).OfCategory(cat).WhereElementIsNotElementType()
        for inst in col:
            if not isinstance(inst, DB.FamilyInstance):
                continue
            fam = inst.Symbol.FamilyName
            hits = match_signatures(fam)
            if not hits:
                continue  # furniture that says nothing about the room type
            room = room_of(doc, inst, phase)
            if room is None or room.Id.Value not in rooms:
                orphans.append({"element_id": inst.Id.Value, "family": fam})
                continue
            info = rooms[room.Id.Value]
            info["evidence"].append(fam)
            for rtype, w in hits:
                info["scores"][rtype] = info["scores"].get(rtype, 0) + w

    out = []
    for info in rooms.values():
        t, status = decide(info["scores"])
        if status.startswith("weak"):
            for from_t, max_area, to_t in getattr(R, "SMALL_SPACE_RULES", []):
                if t == from_t and info["area_m2"] <= max_area:
                    t, status = to_t, "ok (small-space rule)"
                    break
        ranked = sorted(info["scores"].items(), key=lambda kv: -kv[1])
        info["type"] = t
        info["type_label"] = type_label(t)
        info["status"] = status
        info["score"] = ranked[0][1] if ranked else 0
        info["second"] = ("%s=%d" % ranked[1]) if len(ranked) > 1 else ""
        info["scores_txt"] = "; ".join("%s=%d" % kv for kv in ranked)
        info["evidence_txt"] = "; ".join(sorted(info["evidence"]))
        out.append(info)
    out.sort(key=lambda d: (d["level"], d["number"] or ""))
    return out, unplaced, orphans
