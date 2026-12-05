# -*- coding: utf-8 -*-
"""Quản lý Sheet & View - agent script for phase B (rename / renumber). MODIFIES the model unless dry.

Plans the rename of the chosen rows with lib/av_sheet_view.py (collisions checked over the whole model), then
applies it in ONE transaction (two passes through temporary names; any error -> everything rolled back).
Run it with run_modify(dry_run=True) first; dry=True (the default) also rolls back inside the script.

  run_modify(engine="cpython", dry_run=True,
             script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
             inputs={"mode": "views" | "sheets", "rule": {...see av_sheet_view.empty_rule()...},
                     "ids": [..] (else filters below), "codes": [], "search": u"", "folder": None,
                     "groups": [], "on_sheet": None, "limit": 40, "dry": True})
Result: {"plan": {"counts", "n_change", "field", "iso", "items": [first `limit`, problems first]},
         "apply": {"changed", "planned", "skipped", "error", "dry", "timing_s"}, "timing_s"}
"""
import sys
import time

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)

try:
    import importlib
    import av_naming
    import av_sheet_view as SV
    importlib.reload(av_naming)
    importlib.reload(SV)
except Exception:                       # IronPython: reload is a builtin
    import av_naming
    import av_sheet_view as SV
    reload(av_naming)                   # noqa: F821
    reload(SV)                          # noqa: F821


def _get_inputs():
    try:
        return dict(inputs or {})      # noqa: F821  (injected by the agent run)
    except NameError:
        return {}


t0 = time.time()
cfg = _get_inputs()
mode = cfg.get("mode") or "views"
data = SV.scan(doc, {"iso": cfg.get("iso", True)})       # noqa: F821
if cfg.get("ids"):
    want = set([int(x) for x in cfg["ids"]])
    targets = [r for r in data[mode] if r["id"] in want]
else:
    targets = SV.filter_rows(data, mode, codes=cfg.get("codes") or [], search=cfg.get("search") or u"",
                             groups=cfg.get("groups") or None, folder=cfg.get("folder"),
                             on_sheet=cfg.get("on_sheet"), prefixes=cfg.get("prefixes") or None)
plan = SV.plan_rename(data, mode, targets, cfg.get("rule") or {})
rank = dict((st, k) for k, st in enumerate(["conflict", "bad_char", "empty", "no_folder", "owned", "change",
                                            "same", "cover", "system"]))
items = sorted(plan["items"], key=lambda it: rank.get(it["status"], 99))
limit = int(cfg.get("limit", 40))
res = SV.apply_rename(doc, plan, dry=bool(cfg.get("dry", True)))      # noqa: F821
result = {"version": SV.VERSION, "doc": data["doc"], "mode": mode, "n_targets": len(targets),
          "scan_s": data["timing_s"],
          "plan": {"counts": plan["counts"], "n_change": plan["n_change"], "field": plan["field"],
                   "iso": plan["iso"],
                   "items": [{"id": it["id"], "old": it["old"], "new": it["new"], "status": it["status"],
                              "with": it["with"]} for it in items[:limit]]},
          "apply": res, "timing_s": round(time.time() - t0, 2)}
