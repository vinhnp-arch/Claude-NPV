# -*- coding: utf-8 -*-
"""
29 Dựng hình thang · 04 Move a stair this tool made (CHANGES THE MODEL – dry run first)

Moves ONE stair (with its runs, landings and railings) by a plan vector, e.g. to pull a stair back inside the walls of
its shaft. Only stairs whose Comments equal the tool tag (default "29_dung-hinh-thang") are moved, so stairs drawn by
people are never touched. Nothing is deleted; the active view is not changed; nothing is saved. One run = one undo step.

Run through the pyRevit agent (engine CPython):
    script = 'exec(open(r"E:\\AI\\.claude\\skills\\revit-tools\\29_dung-hinh-thang\\04_move_stair.py", encoding="utf-8").read(), globals())'
    run_modify dry_run=true first, then the real run after the user's OK.
inputs:
    stair_id      element id (required)
    move_mm       [dx, dy] in mm, project internal coordinates (required)
    tag           default "29_dung-hinh-thang"
Gives `result` = {"ok", "moved", "before", "after", "railings", "clashes", "warnings", "time_s"}.
"""
import time
from pyrevit.api import DB

FT = 304.8
T0 = time.time()
inp = globals().get("inputs") or {}
res = {"ok": False, "railings": [], "clashes": [], "warnings": []}


def _box(e):
    b = e.get_BoundingBox(None)
    if b is None:
        return None
    return [round(b.Min.X * FT), round(b.Min.Y * FT), round(b.Min.Z * FT), round(b.Max.X * FT), round(b.Max.Y * FT), round(b.Max.Z * FT)]


t = None
try:
    tag = inp.get("tag") or "29_dung-hinh-thang"
    st = doc.GetElement(DB.ElementId(int(inp["stair_id"])))
    if st is None or not isinstance(st, DB.Architecture.Stairs):
        raise ValueError("stair_id %s is not a stair" % inp.get("stair_id"))
    cm = st.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
    if cm is None or not cm.HasValue or cm.AsString() != tag:
        raise ValueError("Stair %s was not made by this tool (Comments != '%s'): not moved" % (st.Id.Value, tag))
    dx, dy = float(inp["move_mm"][0]), float(inp["move_mm"][1])
    vec = DB.XYZ(dx / FT, dy / FT, 0.0)

    rails = set()
    for rid in st.GetAssociatedRailings():
        rails.add(rid.Value)
    parts = set([st.Id.Value])
    for rid in st.GetStairsRuns():
        parts.add(rid.Value)
    for rid in st.GetStairsLandings():
        parts.add(rid.Value)
    for ra in DB.FilteredElementCollector(doc).OfClass(DB.Architecture.Railing):
        if ra.HostId.Value in parts:
            rails.add(ra.Id.Value)
    res["before"] = _box(st)
    rb = {}
    for r in rails:
        rb[r] = _box(doc.GetElement(DB.ElementId(r)))

    t = DB.Transaction(doc, "AV 29 move stair")
    t.Start()
    DB.ElementTransformUtils.MoveElement(doc, st.Id, vec)
    doc.Regenerate()
    # hosted railings normally follow the stair; move any that did not
    for r in sorted(rails):
        e = doc.GetElement(DB.ElementId(r))
        a = _box(e)
        moved = a is not None and rb[r] is not None and abs((a[1] - rb[r][1]) - dy) < 2 and abs((a[0] - rb[r][0]) - dx) < 2
        if not moved:
            DB.ElementTransformUtils.MoveElement(doc, e.Id, vec)
            doc.Regenerate()
            a = _box(e)
        res["railings"].append({"id": r, "followed_stair": moved, "box": a})
    t.Commit()

    res["after"] = _box(st)
    # anything (not this stair, its railings or the stair it stands on) now inside the moved stair's box
    b = st.get_BoundingBox(None)
    ol = DB.Outline(DB.XYZ(b.Min.X, b.Min.Y, b.Min.Z + 50 / FT), DB.XYZ(b.Max.X, b.Max.Y, b.Max.Z - 50 / FT))
    skip = set(parts) | rails
    for did in st.GetDependentElements(None):
        skip.add(did.Value)
    for r in rails:
        for did in doc.GetElement(DB.ElementId(r)).GetDependentElements(None):
            skip.add(did.Value)
    for e in DB.FilteredElementCollector(doc).WherePasses(DB.BoundingBoxIntersectsFilter(ol)).WhereElementIsNotElementType():
        c = e.Category
        if c is None or c.CategoryType != DB.CategoryType.Model or e.ViewSpecific or e.Id.Value in skip:
            continue
        if c.Id.Value == int(DB.BuiltInCategory.OST_Cameras):
            continue
        # box test only: walls along the shaft edges show up here even when the stair sits against their faces
        res["clashes"].append({"id": e.Id.Value, "category": c.Name, "name": e.Name})
    res["moved"] = {"stair": st.Id.Value, "by_mm": [dx, dy], "railings": len(rails)}
    res["ok"] = True
except Exception as ex:
    res["error"] = "%s: %s" % (type(ex).__name__, ex)
finally:
    try:
        if t is not None and t.GetStatus() == DB.TransactionStatus.Started:
            t.RollBack()
    except Exception:
        pass
res["time_s"] = round(time.time() - T0, 2)
result = res
