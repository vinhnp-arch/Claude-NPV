# -*- coding: utf-8 -*-
"""File status - agent script (READ-ONLY). Reports the open model's file / worksharing state, what makes it
large or slow, warnings, links and a project summary, each graded with advice. Changes nothing.

  run_query(engine="cpython", script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
            inputs={"lang": "en" | "vi", "deep": False, "disk": True, "only_problems": False})
deep = True adds the geometry weight of the heaviest families (slower).
disk = False skips reading the .rvt on disk (size, saved-in version, last saved).
Result: {"counts", "top", "rows", "summary", "timings"}  (rows without OK / info when only_problems)
"""
import sys

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)

import importlib
import av_file_status as FS
importlib.reload(FS)


def _get_inputs():
    try:
        return dict(inputs or {})      # noqa: F821  (injected by the agent run)
    except NameError:
        return {}


cfg = _get_inputs()
res = FS.run(doc, cfg.get("lang") or "en", bool(cfg.get("deep")), cfg.get("disk", True) is not False,  # noqa: F821
             sizes=bool(cfg.get("sizes")), measure=cfg.get("measure", True) is not False)
if cfg.get("only_problems"):
    keep = []
    for r in res["rows"]:
        if r["status"] in ("warn", "bad"):
            keep.append(r)
    res["rows"] = keep
result = res
