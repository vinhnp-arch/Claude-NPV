# -*- coding: utf-8 -*-
# AutoDim - read the dimensions in a view (READ-ONLY): for each string, its direction,
# line position, segment values and, for every reference (in order along the string),
# what it points at (category, element id, type name, face kind).
# Used to compare the tool's result with the user's hand corrections.
# Agent: run_query(engine="cpython", inputs={"view_id": ..., "dim_ids": [optional]})
from pyrevit.api import DB

FT = 304.8
view = doc.GetElement(DB.ElementId(int(inputs["view_id"])))
only = set(int(i) for i in inputs.get("dim_ids", []))
r_, u_ = view.RightDirection, view.UpDirection


def kind_of(s):
    if ":-9999:" in s:
        k = s.rsplit(":", 1)[1]
        return {"0": "wall centre", "2": "core ext", "3": "core int", "4": "core centre"}.get(k, "layer " + k)
    if ":INSTANCE:" in s:
        return "family face"
    if s.endswith(":LINEAR") or s.count(":") == 0:
        return "grid/line"
    if s.endswith(":SURFACE"):
        return "face " + s.rsplit(":", 2)[1]
    return s[-20:]


def tname_of(d, el):
    try:
        if isinstance(el, DB.Grid):
            return el.Name
        return d.GetElement(el.GetTypeId()).get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString()
    except Exception:
        return ""


def describe(r):
    s = r.ConvertToStableRepresentation(doc)
    el = doc.GetElement(r.ElementId)
    if isinstance(el, DB.RevitLinkInstance):
        ld = el.GetLinkDocument()
        lel = ld.GetElement(r.LinkedElementId) if ld else None
        cat = lel.Category.Name if lel is not None and lel.Category else "?"
        return ["LINK " + cat, r.LinkedElementId.Value, tname_of(ld, lel), kind_of(s)]
    cat = el.Category.Name if el is not None and el.Category else "?"
    return [cat, el.Id.Value, tname_of(doc, el), kind_of(s)]


out = []
for d in DB.FilteredElementCollector(doc, view.Id).OfClass(DB.Dimension):
    if only and d.Id.Value not in only:
        continue
    try:
        line = d.Curve
        a = line.Direction
    except Exception:
        continue
    axis = "H" if abs(a.DotProduct(r_)) > 0.99 else ("V" if abs(a.DotProduct(u_)) > 0.99 else "angled")
    o = line.Origin
    vals = [round(sg.Value * FT) for sg in d.Segments] if d.Segments.Size else [round(d.Value * FT)]
    refs = [describe(d.References.get_Item(i)) for i in range(d.References.Size)]
    out.append({"id": d.Id.Value, "axis": axis,
                "line_mm": [round(o.DotProduct(r_) * FT), round(o.DotProduct(u_) * FT)],
                "vals": vals, "refs": refs})
result = out
