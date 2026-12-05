# -*- coding: utf-8 -*-
"""Setup check - agent script (READ-ONLY). Run once on a new project's model.

Lists what the dàn trang tools need (presets, templates, title block, keyplans, Auto annotate types, finish
types, sheet parameters) and whether this model has it. Changes nothing.

  run_query(engine="cpython", script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
            inputs={"lang": "en" | "vi", "only_problems": False})
Result: {"counts": {"ok", "warn", "bad"}, "rows": [{"status", "area", "what", "detail", "fix"}]}
"""
import sys

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)

import importlib
import av_setup_check as SC
importlib.reload(SC)


def _get_inputs():
    try:
        return dict(inputs or {})      # noqa: F821  (injected by the agent run)
    except NameError:
        return {}


cfg = _get_inputs()
res = SC.run(doc, cfg.get("lang") or "en")      # noqa: F821
if cfg.get("only_problems"):
    keep = []
    for r in res["rows"]:
        if r["status"] != "ok":
            keep.append(r)
    res["rows"] = keep
result = res
