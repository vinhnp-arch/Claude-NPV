# =====================================================================
# FIX R2: set width factor 0.80 (Revit standard) on company (AV_) text & dimension types
# MODIFIES THE MODEL (one transaction = one undo step "AV fix text width")
# pyRevit agent: run --mode=dry_run first, then --mode=modify
# IronPython 2.7 / CPython compatible (no f-strings)
#
# Only types whose name starts with AV_ are changed (company types).
# Non-company types (e.g. "Slope", "Linear Dimension Style") are listed, not touched.
# Font, size and everything else stay as they are.
# =====================================================================
from pyrevit.api import DB

TARGET = 0.8   # Revit standard width factor (user, 2026-10-21)
changed, skipped, already = [], [], []

def type_name(t):
    p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
    return p.AsString() if p else ""

def collect():
    items = []
    for t in DB.FilteredElementCollector(doc).OfClass(DB.TextNoteType):
        items.append(("Text type", t))
    for t in DB.FilteredElementCollector(doc).OfClass(DB.DimensionType):
        items.append(("Dimension type", t))
    return items

tx = DB.Transaction(doc, "AV fix text width")
tx.Start()
try:
    for kind, t in collect():
        n = type_name(t)
        if not n:
            continue
        p = t.get_Parameter(DB.BuiltInParameter.TEXT_WIDTH_SCALE)
        if p is None or p.IsReadOnly:
            continue
        w = p.AsDouble()
        if abs(w - TARGET) < 1e-6:
            if n.upper().startswith("AV_"):
                already.append(n)
            continue
        if not n.upper().startswith("AV_"):
            skipped.append({"kind": kind, "name": n, "width": round(w, 2), "reason": "not a company (AV_) type"})
            continue
        p.Set(TARGET)
        changed.append({"kind": kind, "name": n, "from": round(w, 2), "to": TARGET, "id": t.Id.Value if hasattr(t.Id, "Value") else t.Id.IntegerValue})
    tx.Commit()
except Exception as e:
    if tx.HasStarted() and not tx.HasEnded():
        tx.RollBack()
    raise

result = {"changed": changed, "skipped_not_company": skipped, "already_ok": already,
          "summary": "%d changed, %d skipped (not AV_), %d already %.2f" % (len(changed), len(skipped), len(already), TARGET)}
