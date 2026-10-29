# -*- coding: utf-8 -*-
"""
Hoan thien phong  (room finishes on a plan view) - agent entry point
====================================================================
The logic lives in ONE shared module, also used by the pyRevit button
(AV Tools > Annotate > Hoàn thiện phòng):
    revit-tools/11_pyrevit/AV_Tools.extension/lib/av_room_finish.py
See that file for what it does and for all inputs (DEFAULTS).

inputs {"scan_only": true}  -> READ-ONLY: result = the scan (rooms, finish, label state).
otherwise                   -> MODIFIES THE MODEL (finishes + labels), dry run first:
  run_modify(engine="cpython", dry_run=true,
    script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
    inputs={"view_id": 123, "type": "FA_FF_M40-TL10_Wood_MauSang"})
Wall band only (skirting / low paint strip, v1.3), room_ids left empty:
    inputs={"view_id": 123, "band_ids": ["8025834"],
            "band": {"wall": True, "wall_type": "WA_F1_10", "height_mm": 100, "offset_mm": 0, "line": False}}
"""
import sys
import time

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)

import av_room_finish
try:                                   # always use the latest saved version of the module
    import importlib
    av_room_finish = importlib.reload(av_room_finish)
except Exception:
    av_room_finish = reload(av_room_finish)  # noqa: F821  (IronPython 2.7)

try:
    _inputs = inputs                   # injected by the agent run
except NameError:
    _inputs = {}

_t0 = time.time()
if _inputs.get("scan_only"):
    _v = doc.GetElement(av_room_finish.eid(_inputs["view_id"])) if _inputs.get("view_id") else doc.ActiveView
    _d = av_room_finish.DEFAULTS
    result = av_room_finish.scan(doc, _v, _inputs.get("lang") or "en",
                                 _inputs.get("type_prefix", _d["type_prefix"]),
                                 bool(_inputs.get("detect_spaces", _d["detect_spaces"])),
                                 float(_inputs.get("min_space_m2", _d["min_space_m2"])),
                                 [tuple(l) for l in (_inputs.get("split_lines") or [])],
                                 bool(_inputs.get("skip_shafts", _d["skip_shafts"])))
    for _r in result["rows"]:          # CurveLoops can't go back as JSON: keep a corner count
        _r["loops"] = len(_r.get("loops") or [])
        _r["outline"] = len(_r.get("outline") or [])
        _r["polys"] = len(_r.get("polys") or [])
else:
    result = av_room_finish.run(doc, uidoc, _inputs)
result["seconds"] = round(time.time() - _t0, 2)
