# =====================================================================
# CHECK MODEL AGAINST THE COMPANY REVIT STANDARD  (READ-ONLY)
# Revit 2027 / pyRevit agent (engine=cpython). Same checks as check_standard.py
#
# Rules checked (revit-tools/references/revit-standard.md):
#   R1  company items use the AV_ prefix (text, dimension, tag/annotation types, materials)
#   R2  text & dimension text = Arial, width factor 0.80 (Revit only; AutoCAD uses 1.00)
#   R3  leftover Autodesk default types are listed (never deleted)
# Writes report.csv + report.json + summary.txt into a NEW numbered folder.
# No transaction is opened: nothing in the model can change.
# =====================================================================
import clr, os, json, csv, datetime, traceback
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *
# 2026-11-06: when this file is exec'd by the agent's CPython engine the star import above does not bring
# in every name (NameError: BuiltInCategory, P5 run); copy them in by hand.
import Autodesk.Revit.DB as _RDB
for _k in dir(_RDB):
    if not _k.startswith("_") and _k not in globals():
        globals()[_k] = getattr(_RDB, _k)

# doc is injected by the pyRevit agent host

OUT_ROOT = r"E:\AI\.claude\skills\revit-tools\06_qa-check"
os.makedirs(OUT_ROOT, exist_ok=True)
nums = [int(d[:2]) for d in os.listdir(OUT_ROOT) if d[:2].isdigit() and os.path.isdir(os.path.join(OUT_ROOT, d))]
model = (doc.Title or "model").replace(".rvt", "").replace(".rte", "")
out_dir = os.path.join(OUT_ROOT, "%02d_%s" % ((max(nums) + 1) if nums else 1, model))
os.makedirs(out_dir)

rows, errors = [], []

# ---- Names that indicate an Autodesk default type (R3). Edit as needed. ----
DEFAULT_PATTERNS = [
    "Generic", "Exterior -", "Interior -", "Basic Wall", "Foundation", "Retaining -",
    "Linear Dimension Style", "Diameter Dimension Style", "Radial Dimension Style", "Angular Dimension Style",
    "Architectural ", "Structural ", "Site Plan", "Site Section", "Export to Civil",
    "Sloped Glazing", "Grid", "Render Material", "Default", "Target (Project)",
]
# Template types named with AV_ are company items even if they contain these words.

def nm(e):
    try:
        return e.Name
    except Exception:
        pass
    for bip in (BuiltInParameter.SYMBOL_NAME_PARAM, BuiltInParameter.ALL_MODEL_TYPE_NAME):
        try:
            p = e.get_Parameter(bip)
            if p and p.AsString():
                return p.AsString()
        except Exception:
            pass
    return ""

def pnum(e, bip):
    try:
        p = e.get_Parameter(bip)
        return p.AsDouble() if p else None
    except Exception:
        return None

def pstr(e, bip):
    try:
        p = e.get_Parameter(bip)
        return p.AsString() if p else None
    except Exception:
        return None

def is_company(name):
    return name.upper().startswith("AV_") or name.upper().startswith("AV.") or name.upper().startswith("AV-")

def looks_default(name):
    if is_company(name):
        return False
    return any(name.startswith(p) or p in name for p in DEFAULT_PATTERNS)

# ---- count how many instances use each type (to show what's actually used) ----
used = {}
try:
    for e in FilteredElementCollector(doc).WhereElementIsNotElementType():
        try:
            t = e.GetTypeId()
            if t and t != ElementId.InvalidElementId:
                used[t.Value] = used.get(t.Value, 0) + 1
        except Exception:
            pass
except Exception:
    errors.append("usage count: " + traceback.format_exc())

def add(rule, category, name, problem, fix, elem=None):
    rows.append({"rule": rule, "category": category, "name": name, "problem": problem, "fix": fix,
                 "used_by": used.get(elem.Id.Value, 0) if elem is not None else "",
                 "element_id": elem.Id.Value if elem is not None else ""})

def check(label, fn):
    try:
        fn()
    except Exception:
        errors.append(label + ": " + traceback.format_exc())

# ---- R2 + R1: text types ----
def c_text():
    for t in FilteredElementCollector(doc).OfClass(TextNoteType):
        n = nm(t)
        font = pstr(t, BuiltInParameter.TEXT_FONT) or ""
        w = pnum(t, BuiltInParameter.TEXT_WIDTH_SCALE)
        if font.lower() != "arial":
            add("R2", "Text type", n, "Font is '%s'" % font, "Set font to Arial", t)
        if w is not None and abs(w - 0.8) > 1e-6:
            add("R2", "Text type", n, "Width factor %.2f" % w, "Set width factor to 0.80", t)
        if not is_company(n):
            add("R1", "Text type", n, "No AV_ prefix", "Rename with AV_ prefix (or remove if unused)", t)

# ---- R2 + R1 + R3: dimension types ----
def c_dims():
    for d in FilteredElementCollector(doc).OfClass(DimensionType):
        n = nm(d)
        if not n:
            continue
        font = pstr(d, BuiltInParameter.TEXT_FONT) or ""
        w = pnum(d, BuiltInParameter.TEXT_WIDTH_SCALE)
        if font and font.lower() != "arial":
            add("R2", "Dimension type", n, "Font is '%s'" % font, "Set text font to Arial", d)
        if w is not None and abs(w - 0.8) > 1e-6:
            add("R2", "Dimension type", n, "Width factor %.2f" % w, "Set width factor to 0.80", d)
        if looks_default(n):
            add("R3", "Dimension type", n, "Autodesk default type", "Review: replace with an AV_ type", d)
        elif not is_company(n):
            add("R1", "Dimension type", n, "No AV_ prefix", "Rename with AV_ prefix", d)

# ---- R1: annotation family types (tags, heads, view titles, spot symbols) ----
ANNO_CATS = [BuiltInCategory.OST_DoorTags, BuiltInCategory.OST_WindowTags, BuiltInCategory.OST_RoomTags,
             BuiltInCategory.OST_FurnitureTags, BuiltInCategory.OST_FloorTags, BuiltInCategory.OST_GenericAnnotation,
             BuiltInCategory.OST_GridHeads, BuiltInCategory.OST_LevelHeads, BuiltInCategory.OST_ViewportLabel,
             BuiltInCategory.OST_SpotElevSymbols, BuiltInCategory.OST_SectionHeads, BuiltInCategory.OST_CalloutHeads,
             BuiltInCategory.OST_StairsLandingTags, BuiltInCategory.OST_MultiCategoryTags]
def c_anno():
    for bic in ANNO_CATS:
        try:
            for s in FilteredElementCollector(doc).OfCategory(bic).WhereElementIsElementType():
                n = nm(s); fam = getattr(s, "FamilyName", "") or ""
                if not (is_company(n) or is_company(fam)):
                    add("R1", "Annotation (%s)" % (s.Category.Name if s.Category else bic), fam + " : " + n,
                        "No AV_ prefix (family or type)", "Rename type/family with AV_ prefix", s)
        except Exception:
            pass

# ---- R1 + R3: materials ----
def c_materials():
    for m in FilteredElementCollector(doc).OfClass(Material):
        n = nm(m)
        if is_company(n):
            continue
        if looks_default(n) or n.startswith("Phase -") or n.startswith("Dynamo"):
            add("R3", "Material", n, "Autodesk / system default material", "Review (keep if used by Revit)", m)
        else:
            add("R1", "Material", n, "No AV_ prefix", "Rename with AV_ prefix or replace with an AV_ material", m)

# ---- R3: system family types & view templates ----
def c_defaults():
    for label, cls in (("Wall type", WallType), ("Floor type", FloorType), ("Roof type", RoofType), ("Ceiling type", CeilingType)):
        for t in FilteredElementCollector(doc).OfClass(cls):
            n = nm(t)
            if looks_default(n):
                add("R3", label, n, "Autodesk default type", "Review: replace with a company type", t)
    for v in FilteredElementCollector(doc).OfClass(View):
        try:
            if v.IsTemplate and looks_default(v.Name):
                add("R3", "View template", v.Name, "Autodesk default view template", "Review: use a company template", v)
        except Exception:
            pass

for label, fn in (("text", c_text), ("dims", c_dims), ("annotation", c_anno),
                  ("materials", c_materials), ("defaults", c_defaults)):
    check(label, fn)

# ---- write report ----
rows.sort(key=lambda r: (r["rule"], r["category"], r["name"]))
with open(os.path.join(out_dir, "report.csv"), "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["rule", "category", "name", "problem", "fix", "used_by", "element_id"])
    w.writeheader(); w.writerows(rows)
counts = {}
for r in rows:
    counts[r["rule"]] = counts.get(r["rule"], 0) + 1
with open(os.path.join(out_dir, "report.json"), "w", encoding="utf-8") as f:
    json.dump({"model": doc.Title, "path": doc.PathName, "time": datetime.datetime.now().isoformat(),
               "revit": doc.Application.VersionNumber, "counts": counts, "errors": errors, "rows": rows},
              f, ensure_ascii=False, indent=1)
with open(os.path.join(out_dir, "summary.txt"), "w", encoding="utf-8") as f:
    f.write("Model: %s\nIssues: %d  %s\nErrors: %d\n" % (doc.Title, len(rows), json.dumps(counts), len(errors)))

OUT = ["Read-only check finished. Nothing in the model was changed.",
       "Folder: " + out_dir,
       "Issues: %d %s" % (len(rows), json.dumps(counts)),
       "Errors: %d" % len(errors)]

result = {'folder': out_dir, 'issues': len(rows), 'counts': counts, 'errors': errors}
