# -*- coding: utf-8 -*-
"""Grid heads (Đầu trục) - agent script.

Shows / hides / toggles grid bubbles in ONE view (lib/av_grid_heads.py). MODIFIES the model when `commit` is
true (only bubble visibility in that view, one transaction); use run_modify(dry_run=True) for tests.

  run_modify(engine="cpython", dry_run=True, title="Grid heads",
             script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
             inputs={"view_id": 123 (default: active view), "ids": [grid ids] or None (all in view),
                     "sides": ["top", "left"], "action": "show" | "hide" | "toggle", "commit": True,
                     "read_back": True})
  Read-only look (run_query): inputs {"scan_only": True}.
Result: {"view", "counts", "changes", "changed", "skipped", "rows" (scan_only), "after" (read_back), "timing_s"}
"""
import sys
import time

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)

try:
    import importlib
    import av_grid_heads as GH
    importlib.reload(GH)
except Exception:                       # IronPython: reload is a builtin
    import av_grid_heads as GH
    reload(GH)                          # noqa: F821


def _get_inputs():
    try:
        return dict(inputs or {})      # noqa: F821  (injected by the agent run)
    except NameError:
        return {}


cfg = _get_inputs()
t0 = time.time()
view = doc.ActiveView                  # noqa: F821
if cfg.get("view_id"):
    view = doc.GetElement(GH.eid(cfg["view_id"]))    # noqa: F821
ok, why = GH.view_ok(view)
if not ok:
    result = {"error": why}
elif cfg.get("scan_only"):
    data = GH.scan(doc, view)          # noqa: F821
    rows = []
    for r in data["rows"]:
        rows.append({"id": r["id"], "name": r["name"], "sides": list(r["sides"]), "on": list(r["on"]),
                     "can": list(r["can"]), "pinned": r["pinned"]})
    result = {"view": view.Name, "rows": rows, "skipped": data["skipped"],
              "timing_s": round(time.time() - t0, 3)}
else:
    out = GH.run(doc, view, cfg.get("ids"), cfg.get("sides") or list(GH.SIDES),   # noqa: F821
                 cfg.get("action") or "toggle", commit=bool(cfg.get("commit", True)))
    out["timing_s"] = round(time.time() - t0, 3)
    if cfg.get("read_back"):
        after = []
        for r in GH.scan(doc, view)["rows"]:     # noqa: F821
            after.append([r["name"], list(r["sides"]), list(r["on"])])
        out["after"] = after
    result = out
