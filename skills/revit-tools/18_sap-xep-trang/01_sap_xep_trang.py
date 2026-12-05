# -*- coding: utf-8 -*-
"""
Sap xep trang  (tidy sheet) - agent entry point
==============================================
The logic lives in ONE shared module, also used by the pyRevit button (Sheets > Sắp xếp trang,
not built yet):
    revit-tools/11_pyrevit/AV_Tools.extension/lib/av_sap_xep_trang.py
See that file for the layout rules and inputs (run()).

READ-ONLY by default (preview_only = True). With preview_only = False it MOVES the viewports /
schedules of the sheet(s) and draws tagged <Hidden> cell lines, in one undo step. Run through the
pyRevit agent, engine CPython (results carry Vietnamese names):
  run_query(engine="cpython",
    script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
    inputs={"sheet_numbers": ["..."]})
  run_modify(engine="cpython", dry_run=true, ..., inputs={"sheet_numbers": [...], "preview_only": false})

Sheets that don't fit (2026-11-10), all OFF by default (= report and leave them, as before):
  "suggest": true                 -> each short sheet's report gets "suggestion" (views to take off, where to)
  "overflow": "move" | "anyway"   -> for every short sheet: move the suggested views off and arrange both
                                     sheets | arrange what fits and park the rest right of the paper
  "overflow_by_sheet": {id: ...}  -> the same per sheet (wins over "overflow")
Views and sheets are never deleted; a moved view's old viewport is replaced by one on the target sheet.
"""
import sys

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)

import av_dan_trang_text
import av_dan_trang
import av_sap_xep_trang
try:                                   # always use the latest saved version of the modules
    import importlib
    av_dan_trang_text = importlib.reload(av_dan_trang_text)
    av_dan_trang = importlib.reload(av_dan_trang)
    av_sap_xep_trang = importlib.reload(av_sap_xep_trang)
except Exception:
    av_dan_trang_text = reload(av_dan_trang_text)  # noqa: F821  (IronPython 2.7)
    av_dan_trang = reload(av_dan_trang)            # noqa: F821
    av_sap_xep_trang = reload(av_sap_xep_trang)    # noqa: F821

try:
    _inputs = inputs                   # injected by the agent run
except NameError:
    _inputs = {}
_inputs = dict(_inputs or {})
for _k, _d in (("suggest", False), ("overflow", "report")):   # new inputs off by default
    _inputs.setdefault(_k, _d)

result = av_sap_xep_trang.run(doc, uidoc, _inputs)
