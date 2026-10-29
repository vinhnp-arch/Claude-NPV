# -*- coding: utf-8 -*-
# AutoDim - compare the tool's strings with the user's hand-made strings in a view.
# Runs AutoDim (inside a dry run), then for every tool string finds the user's string
# on the same side (same direction, nearest line) and compares reference POSITIONS
# (absolute, from each segment's origin and value). Grids are left out when
# inputs["ignore_grids"] is true. Returns per side: extra (tool only) / missing (user only).
# Agent: run_modify(dry_run=true, engine="cpython",
#   inputs={"view_id": .., "user_dim_ids": [...], "modes": [...], "sides": [...], "ignore_grids": true})
import sys
from pyrevit.api import DB

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)
import importlib
import av_autodim as A
A = importlib.reload(A)

FT = 304.8
TOL = 2.0          # mm
view = doc.GetElement(DB.ElementId(int(inputs["view_id"])))
r_, u_ = view.RightDirection, view.UpDirection
ign = bool(inputs.get("ignore_grids", True))


def label(r):
    el = doc.GetElement(r.ElementId)
    s = r.ConvertToStableRepresentation(doc)
    if isinstance(el, DB.RevitLinkInstance):
        lel = el.GetLinkDocument().GetElement(r.LinkedElementId)
        cat = lel.Category.Name if lel is not None and lel.Category else "?"
        return "L-%s %s" % (cat, r.LinkedElementId.Value), cat
    cat = el.Category.Name if el is not None and el.Category else "?"
    return "%s %s" % (cat, el.Id.Value), cat


def positions(d):
    """[(position mm along the string, label)] of every reference, absolute."""
    a = d.Curve.Direction
    refs = [d.References.get_Item(i) for i in range(d.References.Size)]
    pts = []
    if d.Segments.Size:
        segs = list(d.Segments)
        for i, sg in enumerate(segs):
            c = sg.Origin.DotProduct(a) * FT
            v = sg.Value * FT
            if i == 0:
                pts.append(c - v / 2)
            pts.append(c + v / 2)
    else:
        c = d.Origin.DotProduct(a) * FT
        v = d.Value * FT
        pts = [c - v / 2, c + v / 2]
    out = []
    for p, r in zip(pts, refs):
        lab, cat = label(r)
        if ign and cat == "Grids":
            continue
        out.append((round(p), lab))
    return a, out


def side_of(d):
    a = d.Curve.Direction
    o = d.Curve.Origin
    if abs(a.DotProduct(r_)) > 0.99:
        return "H", o.DotProduct(u_) * FT
    return "V", o.DotProduct(r_) * FT


user = [doc.GetElement(DB.ElementId(int(i))) for i in inputs["user_dim_ids"]]
rep = A.run(doc, uidoc, {"modes": inputs.get("modes", ["grids", "exterior"]),
                          "sides": inputs.get("sides", ["B", "L", "T", "R"]),
                          "view_id": inputs["view_id"], "skip_existing": False})
res = {"warnings": rep["warnings"], "skipped": rep["skipped"], "sides": []}
for c in rep["created"]:
    d = doc.GetElement(DB.ElementId(int(c["id"])))
    ax, line = side_of(d)
    cands = [u for u in user if side_of(u)[0] == ax and len(list(u.Segments)) > 0] if "sum" not in c["tag"] else \
            [u for u in user if side_of(u)[0] == ax and u.Segments.Size == 0]
    if not cands:
        res["sides"].append({"tag": c["tag"], "note": "no user string"})
        continue
    u = min(cands, key=lambda x: abs(side_of(x)[1] - line))
    _, tp = positions(d)
    _, up = positions(u)
    extra = [x for x in tp if not any(abs(x[0] - y[0]) <= TOL for y in up)]
    missing = [y for y in up if not any(abs(x[0] - y[0]) <= TOL for x in tp)]
    res["sides"].append({"tag": c["tag"], "user_dim": u.Id.Value,
                         "line_tool_vs_user_mm": [round(line), round(side_of(u)[1])],
                         "tool_mm": c["mm"], "match": len(tp) - len(extra), "of_user": len(up),
                         "extra": extra, "missing": missing})
result = res
