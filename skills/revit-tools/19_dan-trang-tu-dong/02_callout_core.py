# -*- coding: utf-8 -*-
"""
Dan trang tu dong - 02 callouts for lift cores and stairs  (agent wrapper)
=========================================================================
The Callout button (NPV_Tool > Views > Callout) had no agent entry point; this is it.
Logic: revit-tools/11_pyrevit/AV_Tools.extension/lib/av_callout_core.py (inputs: its DEFAULTS).

  find_only = True   READ-ONLY: the cores / stairs found on the parent plan's level, their boxes
                     and auto-names (find_items). Nothing is made.
  find_only = False  MODIFIES THE MODEL: makes the callouts (run), one undo step
                     "AV Callout lõi thang". Dry run first.

Run through the pyRevit agent, engine CPython:
  run_query(engine="cpython", script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
            inputs={"find_only": true, "parent_id": 123456, "kinds": ["core"]})
  run_modify(engine="cpython", dry_run=true, ..., inputs={"parent_id": 123456, "kinds": ["core"],
            "items": [<items picked from the find_only result>]})
Main inputs: parent_id (floor plan; 0 = active view), kinds ["core"] | ["stair"] | both,
margin_mm (300), view_type, scale (50), template, pattern_core, pattern_stair, items (None = all found).
"""
import sys

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)

import av_callout_core
try:                                   # always use the latest saved version of the module
    import importlib
    av_callout_core = importlib.reload(av_callout_core)
except Exception:
    av_callout_core = reload(av_callout_core)  # noqa: F821  (IronPython 2.7)


def _get_inputs():
    try:
        return dict(inputs or {})      # noqa: F821  (injected by the agent run)
    except NameError:
        return {}


def find(cfg):
    """READ-ONLY: what run() would make, so the agent can show it and pick items."""
    full = dict(av_callout_core.DEFAULTS)
    full.update(cfg)
    lang = full.get("lang") or "en"
    parent = av_callout_core.resolve_parent(doc, uidoc, full, lang)   # noqa: F821
    items, notes = av_callout_core.find_items(
        doc, parent, float(full.get("margin_mm") or 0), lang,         # noqa: F821
        {"pattern_core": full["pattern_core"], "pattern_stair": full["pattern_stair"]})
    kinds = full.get("kinds") or ["core", "stair"]
    keep = []
    for it in items:
        if it.get("kind") in kinds:
            keep.append(it)
    return {"parent": parent.Name, "parent_id": int(parent.Id.Value), "level": parent.GenLevel.Name,
            "items": keep, "notes": notes, "version": av_callout_core.VERSION, "mode": "find_only"}


def main():
    cfg = _get_inputs()
    if cfg.pop("find_only", False):
        return find(cfg)
    return av_callout_core.run(doc, uidoc, cfg)                       # noqa: F821


result = main()
