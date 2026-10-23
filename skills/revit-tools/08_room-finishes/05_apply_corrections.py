# -*- coding: utf-8 -*-
"""
05_apply_corrections.py: MODIFIES THE MODEL (one transaction), check view annotation only.

Reads the user's corrections in the check view "AV_Check Spaces - <level>" and applies them:
  1. USER LABELS: any text note inside a filled region that is not an agent label ("S12 wc | ...")
     is read as the user's room type ("logia", "wc", "bedroom", "living" + "dinning" -> living_dining ...).
     User labels always win and are never edited.
  2. THE REST: spaces the user didn't label get room_rules.SMALL_SPACE_RULES
     (e.g. small weak "living" -> logia).
  3. Filled regions the user drew without Comments get the next S-id.
  4. Every region's Comments = agent:space:<S-id>:<type>; it's re-coloured; the agent label is updated.
User boundaries are kept as drawn. Nothing is deleted.

inputs: view_id (check view; default = newest view named "AV_Check Spaces*"),
        spaces_json (default = newest *_spaces/spaces.json)
Output: 08_room-finishes/NN_<model>_corrections/corrections.csv
"""
import os
import re
import json

from pyrevit.api import DB

import room_rules as R
import finishes_common as C

inputs = globals().get("inputs") or {}

COLORS = {
    "bedroom": (120, 170, 255), "wc": (90, 210, 210), "kitchen": (255, 170, 80),
    "dining": (255, 210, 90), "living": (140, 220, 120), "laundry": (190, 150, 230),
    "entry": (230, 160, 200), "logia": (250, 140, 140), "changing": (255, 120, 180),
    "living_dining_kitchen": (200, 230, 90), "living_dining": (170, 225, 100),
    "dining_kitchen": (255, 190, 90), "living_kitchen": (180, 220, 110),
    "unknown": (200, 200, 200), "skip": (120, 120, 120),
}

# user label keyword (normalised, "contains") -> type id. Checked in this order.
LABEL_MAP = [
    ("logia", "logia"), ("loggia", "logia"), ("bancong", "logia"), ("balcon", "logia"),
    ("giatphoi", "laundry"), ("laundry", "laundry"),
    ("changing", "changing"), ("thaydo", "changing"),
    ("skip", "skip"), ("boqua", "skip"),
    ("bedroom", "bedroom"), ("phongngu", "bedroom"),
    ("wc", "wc"), ("toilet", "wc"), ("vesinh", "wc"), ("bath", "wc"),
    ("kitchen", "kitchen"), ("bep", "kitchen"),
    ("dinning", "dining"), ("dining", "dining"), ("phongan", "dining"),
    ("living", "living"), ("khach", "living"),
    ("entry", "entry"), ("sanh", "entry"), ("corridor", "skip"), ("hanhlang", "skip"),
]
AGENT_LABEL = re.compile(r"^S\d+ ")


def label_type(text):
    t = C.norm(text)
    for kw, typ in LABEL_MAP:
        if kw in t:
            return typ
    return None


def combine(types):
    types = set(types)
    if len(types) == 1:
        return list(types)[0]
    for members, res in R.COMBOS:
        if set(members) == types:
            return res
    return None


def inside(pt, loops):
    x, y = pt
    c = False
    for poly in loops:
        n = len(poly)
        for i in range(n):
            x1, y1 = poly[i]
            x2, y2 = poly[(i + 1) % n]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1:
                c = not c
    return c


def newest(pattern, fname):
    root = C.out_root()
    c = sorted(d for d in os.listdir(root) if re.match(pattern, d) and os.path.isfile(os.path.join(root, d, fname)))
    return os.path.join(root, c[-1], fname)


# ---------------------------------------------------------------- read
spaces = json.load(open(inputs.get("spaces_json") or newest(r"^\d\d_.*_spaces$", "spaces.json"), encoding="utf-8"))
gen = dict((s["space_id"], s) for s in spaces["spaces"])
if inputs.get("view_id"):
    view = doc.GetElement(DB.ElementId(int(inputs["view_id"])))
else:
    views = [v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan) if v.Name.startswith("AV_Check Spaces")]
    view = sorted(views, key=lambda v: v.Id.Value)[-1]

regions = []
for fr in DB.FilteredElementCollector(doc, view.Id).OfClass(DB.FilledRegion):
    loops = [[(c.GetEndPoint(0).X, c.GetEndPoint(0).Y) for c in lp] for lp in fr.GetBoundaries()]
    ap = fr.get_Parameter(DB.BuiltInParameter.HOST_AREA_COMPUTED)
    cm = C.param_str(fr, DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS) or ""
    parts = cm.split(":")
    sid = parts[2] if cm.startswith("agent:space:") and len(parts) >= 4 else None
    regions.append({"fr": fr, "loops": loops, "area": round(ap.AsDouble() * C.SQFT_TO_M2, 2) if ap else 0,
                    "sid": sid, "old_type": parts[3] if sid else "", "user": [], "agent_label": None})
regions.sort(key=lambda r: r["area"])  # a label belongs to the smallest region around it

for tn in DB.FilteredElementCollector(doc, view.Id).OfClass(DB.TextNote):
    txt = tn.Text.strip()
    p = (tn.Coord.X, tn.Coord.Y)
    for r in regions:
        if inside(p, r["loops"]):
            if AGENT_LABEL.match(txt):
                r["agent_label"] = tn
            elif txt:
                r["user"].append(txt)
            break

next_n = max([int(s[1:]) for s in gen] + [int(r["sid"][1:]) for r in regions if r["sid"]] + [0]) + 1
solid = [fp.Id for fp in DB.FilteredElementCollector(doc).OfClass(DB.FillPatternElement)
         if fp.GetFillPattern().IsSolidFill and fp.GetFillPattern().Target == DB.FillPatternTarget.Drafting]
txt_type = doc.GetDefaultElementTypeId(DB.ElementTypeGroup.TextNoteType)

# ---------------------------------------------------------------- apply
rows = []
tx = DB.Transaction(doc, "AV Apply space corrections")
tx.Start()
try:
    for r in sorted(regions, key=lambda r: (r["sid"] is None, r["sid"] or "")):
        g = gen.get(r["sid"]) if r["sid"] else None
        status = g["status"] if g else ""
        new_type, source = r["old_type"] or "unknown", "unchanged"
        user_types = [t for t in (label_type(u) for u in r["user"]) if t]
        if user_types:
            combo = combine(user_types)
            if combo:
                new_type, source, status = combo, "user label", "ok (user)"
            else:
                source = u"user labels not understood together: %s - Cần xác nhận lại" % ", ".join(r["user"])
        elif r["user"]:
            source = u"user label not understood: %s - Cần xác nhận lại" % ", ".join(r["user"])
        elif g and status.startswith("weak"):
            for from_t, max_area, to_t in getattr(R, "SMALL_SPACE_RULES", []):
                if r["old_type"] == from_t and r["area"] <= max_area:
                    new_type, source, status = to_t, "rule (learned from user)", "ok (rule)"
                    break
        if not r["sid"]:
            r["sid"] = "S%02d" % next_n
            next_n += 1
            if source == "unchanged":
                source, status = "new region, no label - Cần xác nhận lại", "check"
        r["fr"].get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(
            "agent:space:%s:%s" % (r["sid"], new_type))

        ogs = DB.OverrideGraphicSettings()
        if solid:
            ogs.SetSurfaceForegroundPatternId(solid[0])
        cr, cg, cb = COLORS.get(new_type, (200, 200, 200))
        ogs.SetSurfaceForegroundPatternColor(DB.Color(cr, cg, cb))
        ogs.SetSurfaceTransparency(40)
        view.SetElementOverrides(r["fr"].Id, ogs)

        flag = "" if status.startswith("ok") else " ?"
        label = u"%s %s%s\n%.1f m2" % (r["sid"], new_type, flag, r["area"])
        if r["agent_label"] is not None:
            if r["agent_label"].Text.strip() != label.strip():
                r["agent_label"].Text = label
        elif not r["user"]:
            # no label at all (e.g. user-drawn region): add one at the region's first corner
            x, y = r["loops"][0][0]
            DB.TextNote.Create(doc, view.Id, DB.XYZ(x, y, 0), label, txt_type)

        rows.append({"space_id": r["sid"], "region_id": r["fr"].Id.Value, "area_m2": r["area"],
                     "old_type": r["old_type"], "new_type": new_type, "source": source,
                     "user_labels": " / ".join(r["user"])})
    tx.Commit()
except Exception:
    if tx.HasStarted() and not tx.HasEnded():
        tx.RollBack()
    raise

folder = C.new_run_folder(doc, "corrections")
C.write_csv(os.path.join(folder, "corrections.csv"), rows,
            ["space_id", "region_id", "area_m2", "old_type", "new_type", "source", "user_labels"])
changed = [x for x in rows if x["old_type"] != x["new_type"] or x["source"] != "unchanged"]
result = {"view": view.Name, "output_folder": folder, "regions": len(rows),
          "changed": [[x["space_id"], x["old_type"], x["new_type"], x["source"], x["area_m2"]] for x in changed]}
