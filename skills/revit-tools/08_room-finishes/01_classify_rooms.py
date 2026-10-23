# -*- coding: utf-8 -*-
"""
01_classify_rooms.py: READ-ONLY. Does not change the model.

Recognises each placed room's type from the furniture / fixtures inside it
(rules in room_rules.py) and writes a report to a new folder:
    08_room-finishes/NN_<model>_classify/classify.csv, unplaced.csv, orphans.csv, summary.txt

Run through the pyRevit agent (CPython engine, Vietnamese names need it):
    run_query(engine="cpython", workspace=<this folder>,
              script='exec(open(r"<this folder>\\01_classify_rooms.py", encoding="utf-8").read())')
"""
import os
from collections import Counter

import finishes_common as C

rooms, unplaced, orphans = C.classify(doc)

# ---- write the report
folder = C.new_run_folder(doc, "classify")
C.write_csv(os.path.join(folder, "classify.csv"), rooms,
            ["room_id", "level", "number", "name", "area_m2", "type", "type_label",
             "status", "score", "second", "scores_txt", "evidence_txt"])
C.write_csv(os.path.join(folder, "unplaced.csv"), unplaced,
            ["room_id", "level", "number", "name", "reason"])
C.write_csv(os.path.join(folder, "orphans.csv"), orphans, ["element_id", "family"])

by_type = Counter(r["type_label"] for r in rooms)
to_check = [r for r in rooms if r["status"] != "ok"]
lines = [
    u"Room recognition: %s" % doc.Title,
    u"Placed rooms: %d | unplaced/unenclosed (skipped): %d | furniture outside rooms: %d"
    % (len(rooms), len(unplaced), len(orphans)),
    u"",
    u"Detected types:",
] + [u"  %-40s %d" % (k, v) for k, v in sorted(by_type.items())] + [
    u"",
    u"Rooms to check (%d):" % len(to_check),
] + [u"  %s %s [%s] -> %s | %s | %s" % (r["number"], r["name"], r["level"], r["type_label"],
                                       r["status"], r["evidence_txt"]) for r in to_check]
C.write_text(os.path.join(folder, "summary.txt"), lines)

result = {
    "output_folder": folder,
    "placed_rooms": len(rooms),
    "unplaced_rooms": len(unplaced),
    "furniture_outside_rooms": len(orphans),
    "by_type": dict(by_type),
    "to_check": len(to_check),
    "rooms": [{"number": r["number"], "name": r["name"], "level": r["level"], "area_m2": r["area_m2"],
               "type": r["type"], "status": r["status"], "evidence": r["evidence_txt"]} for r in rooms[:60]],
}
