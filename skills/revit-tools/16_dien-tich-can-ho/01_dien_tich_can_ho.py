# -*- coding: utf-8 -*-
"""
Dien tich can ho  (apartment Areas from rooms + doors) - agent entry point
=========================================================================
The logic lives in ONE shared module (also for the pyRevit button, later):
    revit-tools/11_pyrevit/AV_Tools.extension/lib/av_dien_tich_can_ho.py
See that file for what it does and for all inputs (DEFAULTS).

MODIFIES THE MODEL unless preview_only=True (adds ONE new area plan with boundary lines,
Areas, tags and texts). Run through the pyRevit agent, engine CPython, dry run first:
  run_modify(engine="cpython", dry_run=true,
    script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
    inputs={"level": "TẦNG 7", "preview_only": True})
"""
import sys

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)

import av_keyplan
import av_dien_tich_hoan_thien         # finishing (tags, colours, schedule), from Acvn.BDT (v0.5)
import av_dien_tich_can_ho
try:                                   # always use the latest saved version of the modules
    import importlib
    av_keyplan = importlib.reload(av_keyplan)
    av_dien_tich_hoan_thien = importlib.reload(av_dien_tich_hoan_thien)
    av_dien_tich_can_ho = importlib.reload(av_dien_tich_can_ho)
except Exception:
    av_keyplan = reload(av_keyplan)                    # noqa: F821  (IronPython 2.7)
    av_dien_tich_hoan_thien = reload(av_dien_tich_hoan_thien)  # noqa: F821
    av_dien_tich_can_ho = reload(av_dien_tich_can_ho)  # noqa: F821

try:
    _inputs = inputs                   # injected by the agent run
except NameError:
    _inputs = {}

result = av_dien_tich_can_ho.run(doc, uidoc, _inputs)
