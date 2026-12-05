# -*- coding: utf-8 -*-
"""Quản lý Sheet & View - agent script (READ-ONLY in v0.1).

Lists every sheet and view of the open model with its problems (lib/av_sheet_view.py). Changes nothing.

  run_query(engine="cpython", script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
            inputs={"lang": "en", "iso": True, "limit": 40, "mode": "both" | "sheets" | "views",
                    "codes": [], "csv": r"<scratchpad>\\list.csv"})
Result: {"timing_s", "n_sheets", "n_views", "counts", "sheets": [first `limit` rows with problems],
         "views": [...], "csv_rows"}
"""
import sys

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


cfg = _get_inputs()
opts = {"iso": cfg.get("iso", True)}
if cfg.get("not_on_sheet_kinds"):
    opts["not_on_sheet_kinds"] = cfg["not_on_sheet_kinds"]
data = SV.scan(doc, opts)             # noqa: F821
limit = int(cfg.get("limit", 40))
mode = cfg.get("mode") or "both"
codes = cfg.get("codes") or []
out = {"version": SV.VERSION, "doc": data["doc"], "timing_s": data["timing_s"],
       "n_sheets": len(data["sheets"]), "n_views": len(data["views"]), "counts": data["counts"]}
for m in ("sheets", "views"):
    if mode not in ("both", m):
        continue
    rows = SV.filter_rows(data, m, codes=codes, only_problems=True)
    keep = []
    for r in rows[:limit]:
        if m == "sheets":
            keep.append({"id": r["id"], "number": r["number"], "name": r["name"],
                         "folder": (r.get("params") or {}).get(SV.P_FOLDER, u""),
                         "n_views": r["n_views"], "problems": r["problems"]})
        else:
            keep.append({"id": r["id"], "name": r["name"], "type": r["type"], "template": r["template"],
                         "sheets": r["sheet_numbers"], "problems": r["problems"]})
    out[m] = keep
    out[m + "_with_problems"] = len(rows)
    if cfg.get("csv"):
        path = cfg["csv"]
        if mode == "both":
            path = path.replace(u".csv", u"_%s.csv" % m)
        out[m + "_csv_rows"] = SV.export_csv(SV.filter_rows(data, m), m, path, cfg.get("lang") or "en")
result = out
