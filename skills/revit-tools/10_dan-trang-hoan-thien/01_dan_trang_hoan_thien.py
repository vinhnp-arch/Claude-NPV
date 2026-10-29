# -*- coding: utf-8 -*-
"""
Dan trang hoan thien  (finish-sheet layout) - agent entry point
==============================================================
The logic lives in ONE shared module, also used by the pyRevit button
(AV Tools > Sheets > Dàn trang hoàn thiện):
    revit-tools/11_pyrevit/AV_Tools.extension/lib/av_dan_trang.py
See that file for what it does and for all inputs (DEFAULTS / PRESET).

MODIFIES THE MODEL (creates views and one sheet). Run through the pyRevit agent,
engine CPython, dry run first:
  run_modify(engine="cpython", dry_run=true,
    script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
    inputs={"callout": "...", "count": 4, "sheet_number": "...", "sheet_name": "..."})
"""
import sys

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)

import av_dan_trang_text
import av_dan_trang
try:                                   # always use the latest saved version of the modules
    import importlib
    av_dan_trang_text = importlib.reload(av_dan_trang_text)
    av_dan_trang = importlib.reload(av_dan_trang)
except Exception:
    av_dan_trang_text = reload(av_dan_trang_text)  # noqa: F821  (IronPython 2.7)
    av_dan_trang = reload(av_dan_trang)            # noqa: F821

try:
    _inputs = inputs                   # injected by the agent run
except NameError:
    _inputs = {}

result = av_dan_trang.run(doc, uidoc, _inputs)
