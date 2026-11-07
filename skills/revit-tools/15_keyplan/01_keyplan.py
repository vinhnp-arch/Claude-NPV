# -*- coding: utf-8 -*-
"""
Keyplan (2D keyplans as Legend views) - agent entry point
=========================================================
The logic lives in ONE shared module, also used by the pyRevit button (planned):
    revit-tools/11_pyrevit/AV_Tools.extension/lib/av_keyplan.py
See that file for what it does and for all inputs (DEFAULTS, ROW_DEFAULTS).

preview_only=True  -> READ ONLY: returns the outlines and grids (mm) of every row.
otherwise          -> MODIFIES THE MODEL: new legend views with detail lines / texts.
Run through the pyRevit agent, engine CPython, dry run first:
  run_modify(engine="cpython", dry_run=true,
    script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
    inputs={"rows": [{"name": "KEYPLAN TẦNG CĂN HỘ", "source": "model", "level": "TẦNG 7"},
                     {"name": "KEYPLAN TẦNG HẦM", "source": "dwg", "dwg_path": r"C:\\...\\ham.dwg"}]})
"""
import sys

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)

import av_keyplan
try:                                   # always use the latest saved version of the module
    import importlib
    av_keyplan = importlib.reload(av_keyplan)
except Exception:
    av_keyplan = reload(av_keyplan)  # noqa: F821  (IronPython 2.7)

try:
    _inputs = inputs                   # injected by the agent run
except NameError:
    _inputs = {}

result = av_keyplan.run(doc, uidoc, _inputs)
