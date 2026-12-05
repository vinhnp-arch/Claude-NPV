# -*- coding: utf-8 -*-
"""
Dan trang tu dong - 04 find the views on the sheets  (READ-ONLY)
===============================================================
The Dan trang engine returns the views it made by NAME only. The next tools (Hoan thien phong,
Auto annotate) need ids and the kind of each view. This lists, per sheet, the placed plan views
with their id, plan kind (TƯỜNG XÂY / LÁT SÀN / TRẦN / other, from the end of the view name or its
template name) and view type, plus legends / schedules on the sheet.

Nothing is changed. Run through the pyRevit agent, engine CPython:
  run_query(engine="cpython", script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
            inputs={"sheet_numbers": ["ACD.04.07"]})
Inputs: sheet_numbers | sheet_ids; suffixes (default: the Dan trang view names) to recognise kinds.
"""
import sys
import unicodedata

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)

from pyrevit import DB

VERSION = "0.1"
# kind key -> words looked for (accents and case ignored), first match wins
# 2026-11-11: "tuong_san" = MB TƯỜNG, SÀN (walls + floors on one plan, Thang máy), tested first
KINDS = [("tuong_san", [u"TƯỜNG, SÀN", u"TƯỜNG SÀN"]), ("tran", [u"TRẦN"]), ("lat_san", [u"LÁT SÀN", u"HOÀN THIỆN SÀN"]),
         ("tuong_xay", [u"TƯỜNG XÂY"]), ("chi_tiet", [u"CHI TIẾT"]), ("vi_tri", [u"VỊ TRÍ"])]


def _get_inputs():
    try:
        return dict(inputs or {})      # noqa: F821  (injected by the agent run)
    except NameError:
        return {}


def plain(s):
    s = unicodedata.normalize("NFD", s or u"")
    out = []
    for ch in s:
        if unicodedata.category(ch) != "Mn":
            out.append(ch)
    return u"".join(out).replace(u"Đ", u"D").replace(u"đ", u"d").upper()


def kind_of(view):
    texts = [view.Name]
    try:
        if view.ViewTemplateId != DB.ElementId.InvalidElementId:
            texts.append(doc.GetElement(view.ViewTemplateId).Name)    # noqa: F821
    except Exception:
        pass
    for key, words in KINDS:
        for w in words:
            pw = plain(w)
            for t in texts:
                if pw in plain(t):
                    return key
    if view.ViewType == DB.ViewType.CeilingPlan:
        return "tran"
    return "other"


def main():
    cfg = _get_inputs()
    want_n = set(cfg.get("sheet_numbers") or [])
    want_i = set()
    for x in cfg.get("sheet_ids") or []:
        want_i.add(int(x))
    sheets = []
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):     # noqa: F821
        if s.SheetNumber in want_n or int(s.Id.Value) in want_i:
            sheets.append(s)
    sheets.sort(key=lambda s: s.SheetNumber)
    res = {"version": VERSION, "sheets": [], "notes": []}
    found = set()
    for s in sheets:
        found.add(s.SheetNumber)
        row = {"sheet_id": int(s.Id.Value), "number": s.SheetNumber, "name": s.Name,
               "views": [], "legends": [], "schedules": 0}
        for vid in s.GetAllPlacedViews():
            v = doc.GetElement(vid)                                         # noqa: F821
            if v is None:
                continue
            if v.ViewType == DB.ViewType.Legend:
                row["legends"].append(v.Name)
                continue
            if v.ViewType not in (DB.ViewType.FloorPlan, DB.ViewType.CeilingPlan, DB.ViewType.Section,
                                  DB.ViewType.Elevation, DB.ViewType.Detail):
                continue
            row["views"].append({"id": int(v.Id.Value), "name": v.Name, "kind": kind_of(v),
                                 "view_type": u"%s" % v.ViewType, "scale": v.Scale,
                                 "level": v.GenLevel.Name if getattr(v, "GenLevel", None) is not None else u""})
        n = 0
        for e in DB.FilteredElementCollector(doc, s.Id).OfClass(DB.ScheduleSheetInstance):  # noqa: F821
            n += 1
        row["schedules"] = n
        res["sheets"].append(row)
    for n in want_n:
        if n not in found:
            res["notes"].append(u"sheet %s not found" % n)
    return res


result = main()
