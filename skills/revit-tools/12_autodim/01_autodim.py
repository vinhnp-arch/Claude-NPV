# -*- coding: utf-8 -*-
"""
AutoDim - agent entry point
===========================
The logic lives in ONE shared module, also used by the pyRevit button
(AV Tools > Annotate > AutoDim):
    revit-tools/11_pyrevit/AV_Tools.extension/lib/av_autodim.py
See that file for what it does and for all inputs (DEFAULTS).

MODIFIES THE MODEL (adds dimensions to the active plan view). Run through the
pyRevit agent, engine CPython, dry run first:
  run_modify(engine="cpython", dry_run=true,
    script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
    inputs={"modes": ["grids", "exterior"], "sides": ["B", "L"]})
"""
import sys

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)

import av_autodim
try:                                   # always use the latest saved version of the module
    import importlib
    av_autodim = importlib.reload(av_autodim)
except Exception:
    av_autodim = reload(av_autodim)    # noqa: F821  (IronPython 2.7)

try:
    _inputs = inputs                   # injected by the agent run
except NameError:
    _inputs = {}

# "view_ids": [id, id, ...] runs several plan views one after the other (same as the
# button's sheet / list choice); otherwise one view (view_id, else the active view).
if _inputs.get("view_ids"):
    _ids = _inputs["view_ids"]
    _cfg = dict(_inputs)
    _cfg.pop("view_ids", None)
    result = av_autodim.run_views(doc, uidoc, _cfg, _ids)
else:
    result = av_autodim.run(doc, uidoc, _inputs)
