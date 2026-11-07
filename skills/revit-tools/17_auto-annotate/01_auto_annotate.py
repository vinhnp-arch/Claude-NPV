# -*- coding: utf-8 -*-
"""
Auto annotate - agent entry point
=================================
Logic: revit-tools/11_pyrevit/AV_Tools.extension/lib/av_auto_annotate.py (DEFAULTS = inputs),
dimensions through lib/av_autodim.py (modes exterior + grids + interior).

MODIFIES THE MODEL (dimensions + tags, one undo step "AV Auto annotate"). Run through the
pyRevit agent, engine CPython, DRY RUN FIRST, on a detached copy the user has just saved:
  run_modify(engine="cpython", dry_run=true, revit="<pid>",
    script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
    inputs={"sheet_id": 123456})                 # every TƯỜNG XÂY plan on the sheet
Which views:
  "view_ids": [id, ...]   these plans
  "sheet_id": id          the plan views on that sheet (preset filter applies)
  (neither)               the active view, or the plans on the active sheet
"""
import sys

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)

import av_autodim
import av_room_finish
import av_finish_legend
import av_auto_annotate
try:                                   # always use the latest saved version of the modules
    import importlib
    av_autodim = importlib.reload(av_autodim)
    av_room_finish = importlib.reload(av_room_finish)
    av_finish_legend = importlib.reload(av_finish_legend)
    av_auto_annotate = importlib.reload(av_auto_annotate)
except Exception:
    av_autodim = reload(av_autodim)               # noqa: F821  (IronPython 2.7)
    av_room_finish = reload(av_room_finish)       # noqa: F821
    av_finish_legend = reload(av_finish_legend)   # noqa: F821
    av_auto_annotate = reload(av_auto_annotate)   # noqa: F821

try:
    _inputs = dict(inputs)             # injected by the agent run
except NameError:
    _inputs = {}

_ids = _inputs.pop("view_ids", None)
_sheet = _inputs.pop("sheet_id", None)
if not _ids:
    if _sheet:
        _sh = doc.GetElement(av_autodim.eid(_sheet))
    else:
        _sh = doc.ActiveView if str(doc.ActiveView.ViewType) == "DrawingSheet" else None
    if _sh is not None:
        _ids = [av_autodim.iv(v.Id) for v, ok in
                av_auto_annotate.views_on_sheet(doc, _sh, _inputs.get("preset", "tuong_xay"))]
    else:
        _ids = [av_autodim.iv(doc.ActiveView.Id)]

result = av_auto_annotate.run_views(doc, uidoc, _inputs, _ids)
