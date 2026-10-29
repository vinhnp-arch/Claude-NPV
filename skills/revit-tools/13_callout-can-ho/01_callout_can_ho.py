# -*- coding: utf-8 -*-
"""
Callout can ho  (apartment callouts from a Rentable area plan) - agent entry point
=================================================================================
The logic lives in ONE shared module, also used by the pyRevit button
(AV Tools > Views > Callout căn hộ):
    revit-tools/11_pyrevit/AV_Tools.extension/lib/av_callout_can_ho.py
See that file for what it does and for all inputs (DEFAULTS).

MODIFIES THE MODEL (adds callout views on the parent floor plan). Run through the
pyRevit agent, engine CPython, dry run first:
  run_modify(engine="cpython", dry_run=true,
    script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
    inputs={"area_plan": "TẦNG 7", "parent": "MẶT BẰNG ĐỊNH VỊ CĂN HỘ TẦNG 4-18", "offset_mm": 0})
"""
import sys

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)

import av_callout_can_ho
try:                                   # always use the latest saved version of the module
    import importlib
    av_callout_can_ho = importlib.reload(av_callout_can_ho)
except Exception:
    av_callout_can_ho = reload(av_callout_can_ho)  # noqa: F821  (IronPython 2.7)

try:
    _inputs = inputs                   # injected by the agent run
except NameError:
    _inputs = {}

result = av_callout_can_ho.run(doc, uidoc, _inputs)
