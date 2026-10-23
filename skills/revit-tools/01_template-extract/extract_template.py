# =====================================================================
# EXTRACT REVIT TEMPLATE CONTENTS  (READ-ONLY: does NOT modify the model)
# Revit 2027 / Dynamo 3.6 / CPython 3
#
# Reads views, sheets, families & types, graphics styles, parameters,
# schedules and DWG export setups from the open document and writes them
# as JSON files into a NEW numbered folder under OUT_ROOT.
# No transaction is opened, so nothing in the model can change.
# Close the template WITHOUT saving afterwards.
# =====================================================================
import clr, os, json, datetime, traceback
clr.AddReference('RevitServices')
from RevitServices.Persistence import DocumentManager
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *

doc = DocumentManager.Instance.CurrentDBDocument

# ---- Output folder (Claude's revit-tools folder; a new NN_ subfolder each run) ----
OUT_ROOT = r"E:\AI\.claude\skills\revit-tools\01_template-extract"
os.makedirs(OUT_ROOT, exist_ok=True)
nums = [int(d[:2]) for d in os.listdir(OUT_ROOT) if d[:2].isdigit() and os.path.isdir(os.path.join(OUT_ROOT, d))]
OUT = None
out_dir = os.path.join(OUT_ROOT, "%02d_%s" % ((max(nums) + 1) if nums else 1, (doc.Title or "model").replace(".rte", "").replace(".rvt", "")))
os.makedirs(out_dir)

errors = []

# ---------- helpers ----------
def mm(v):
    """Revit internal feet -> millimetres (rounded)."""
    try:
        return round(UnitUtils.ConvertFromInternalUnits(v, UnitTypeId.Millimeters), 2)
    except Exception:
        return None

def nm(e):
    """Element name that also works for ElementType subclasses in CPython."""
    if e is None:
        return None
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
    return None

def eid(i):
    try:
        return i.Value
    except Exception:
        return None

def name_of_id(i):
    try:
        if i is None or i == ElementId.InvalidElementId:
            return None
        return nm(doc.GetElement(i))
    except Exception:
        return None

def pval(e, bip):
    """Read a built-in parameter as text (value string preferred)."""
    try:
        p = e.get_Parameter(bip)
        if p is None:
            return None
        if p.StorageType == StorageType.String:
            return p.AsString()
        if p.StorageType == StorageType.ElementId:
            return name_of_id(p.AsElementId())
        vs = p.AsValueString()
        if vs:
            return vs
        if p.StorageType == StorageType.Double:
            return p.AsDouble()
        return p.AsInteger()
    except Exception:
        return None

def color(c):
    try:
        if c is None or not c.IsValid:
            return None
        return [c.Red, c.Green, c.Blue]
    except Exception:
        return None

def collect(cls_or_cat, types=False):
    col = FilteredElementCollector(doc)
    if isinstance(cls_or_cat, BuiltInCategory):
        col = col.OfCategory(cls_or_cat)
    else:
        col = col.OfClass(cls_or_cat)
    return list(col.WhereElementIsElementType() if types else col)

def save(fname, data):
    with open(os.path.join(out_dir, fname), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, default=str)

def section(fname, fn):
    try:
        data = fn()
        save(fname, data)
        return len(data) if hasattr(data, "__len__") else 1
    except Exception:
        errors.append(fname + ": " + traceback.format_exc())
        return "ERROR"

def layers(ct):
    """Compound structure layers (walls/floors/roofs/ceilings)."""
    out = []
    try:
        cs = ct.GetCompoundStructure()
        if cs is None:
            return out
        for L in cs.GetLayers():
            out.append({"function": str(L.Function), "material": name_of_id(L.MaterialId), "width_mm": mm(L.Width)})
    except Exception:
        pass
    return out

# ---------- 01 info ----------
def s_info():
    pi = doc.ProjectInformation
    params = {}
    for p in pi.Parameters:
        try:
            params[p.Definition.Name] = p.AsString() or p.AsValueString()
        except Exception:
            pass
    fo = doc.GetUnits().GetFormatOptions(SpecTypeId.Length)
    return {
        "title": doc.Title, "path": doc.PathName, "is_family": doc.IsFamilyDocument,
        "workshared": doc.IsWorkshared,
        "length_unit": fo.GetUnitTypeId().TypeId, "length_accuracy": fo.Accuracy,
        "phases": [p.Name for p in doc.Phases],
        "levels": [{"name": l.Name, "elevation_mm": mm(l.Elevation)} for l in collect(Level)],
        "project_information": params,
    }

# ---------- 02 views & view templates ----------
def s_views():
    out = []
    for v in collect(View):
        try:
            if v.ViewType in (ViewType.Internal, ViewType.ProjectBrowser, ViewType.SystemBrowser, ViewType.Undefined):
                continue
            d = {"name": v.Name, "type": str(v.ViewType), "is_template": v.IsTemplate,
                 "scale": (v.Scale if v.ViewType != ViewType.Schedule else None),
                 "detail_level": str(v.DetailLevel) if hasattr(v, "DetailLevel") else None,
                 "view_template": name_of_id(v.ViewTemplateId),
                 "discipline": pval(v, BuiltInParameter.VIEW_DISCIPLINE),
                 "phase": pval(v, BuiltInParameter.VIEW_PHASE)}
            try:
                d["filters"] = []
                for f in v.GetFilters():
                    d["filters"].append({"filter": name_of_id(f), "visible": v.GetFilterVisibility(f)})
            except Exception:
                pass
            out.append(d)
        except Exception:
            pass
    return out

# ---------- 03 sheets & title blocks ----------
def s_sheets():
    tbs = [{"family": s.FamilyName, "type": nm(s)} for s in collect(BuiltInCategory.OST_TitleBlocks, True)]
    sheets = []
    for sh in collect(ViewSheet):
        try:
            placed = [name_of_id(i) for i in sh.GetAllPlacedViews()]
            tb = [nm(doc.GetElement(i)) for i in FilteredElementCollector(doc, sh.Id).OfCategory(BuiltInCategory.OST_TitleBlocks).ToElementIds()]
            sheets.append({"number": sh.SheetNumber, "name": sh.Name, "is_placeholder": sh.IsPlaceholder,
                           "title_block": tb, "views": placed})
        except Exception:
            pass
    return {"title_block_types": tbs, "sheets": sheets}

# ---------- 04 browser organisation ----------
def s_browser():
    out = {"all": [nm(b) for b in collect(BrowserOrganization)]}
    try:
        out["current_views"] = nm(BrowserOrganization.GetCurrentBrowserOrganizationForViews(doc))
        out["current_sheets"] = nm(BrowserOrganization.GetCurrentBrowserOrganizationForSheets(doc))
        out["current_schedules"] = nm(BrowserOrganization.GetCurrentBrowserOrganizationForSchedules(doc))
    except Exception:
        pass
    return out

# ---------- 05 system families (walls, floors, roofs, ceilings) ----------
def s_system_types():
    out = {}
    for key, cls in (("walls", WallType), ("floors", FloorType), ("roofs", RoofType), ("ceilings", CeilingType)):
        rows = []
        for t in collect(cls):
            d = {"name": nm(t), "family": getattr(t, "FamilyName", None)}
            if key == "walls":
                try:
                    d["kind"] = str(t.Kind); d["width_mm"] = mm(t.Width)
                    d["function"] = pval(t, BuiltInParameter.FUNCTION_PARAM)
                except Exception:
                    pass
            d["layers"] = layers(t)
            d["total_mm"] = round(sum(l["width_mm"] or 0 for l in d["layers"]), 2) if d["layers"] else None
            rows.append(d)
        out[key] = rows
    return out

# ---------- 06 loadable families & types ----------
def s_families():
    rows = []
    for s in collect(FamilySymbol):
        try:
            cat = s.Category.Name if s.Category else None
            w = pval(s, BuiltInParameter.DOOR_WIDTH) or pval(s, BuiltInParameter.WINDOW_WIDTH) or pval(s, BuiltInParameter.FAMILY_WIDTH_PARAM)
            h = pval(s, BuiltInParameter.DOOR_HEIGHT) or pval(s, BuiltInParameter.WINDOW_HEIGHT) or pval(s, BuiltInParameter.FAMILY_HEIGHT_PARAM)
            rows.append({"category": cat, "family": s.FamilyName, "type": nm(s), "width": w, "height": h})
        except Exception:
            pass
    rows.sort(key=lambda r: ((r["category"] or ""), (r["family"] or ""), (r["type"] or "")))
    return rows

# ---------- 07 object styles & line styles ----------
def s_object_styles():
    rows = []
    for c in doc.Settings.Categories:
        try:
            def one(cat, parent):
                rows.append({"category": parent or cat.Name, "subcategory": cat.Name if parent else None,
                             "type": str(cat.CategoryType),
                             "lw_projection": cat.GetLineWeight(GraphicsStyleType.Projection),
                             "lw_cut": cat.GetLineWeight(GraphicsStyleType.Cut),
                             "color": color(cat.LineColor),
                             "pattern_projection": name_of_id(cat.GetLinePatternId(GraphicsStyleType.Projection)),
                             "material": nm(cat.Material) if cat.Material else None})
            one(c, None)
            for sc in c.SubCategories:
                one(sc, c.Name)
        except Exception:
            pass
    return rows

# ---------- 08 line patterns & fill patterns ----------
def s_patterns():
    lps = []
    for lp in collect(LinePatternElement):
        try:
            segs = [[str(s.Type), mm(s.Length)] for s in lp.GetLinePattern().GetSegments()]
            lps.append({"name": lp.Name, "segments_mm": segs})
        except Exception:
            lps.append({"name": nm(lp)})
    fps = []
    for fp in collect(FillPatternElement):
        try:
            p = fp.GetFillPattern()
            fps.append({"name": fp.Name, "target": str(p.Target), "solid": p.IsSolidFill})
        except Exception:
            fps.append({"name": nm(fp)})
    return {"line_patterns": lps, "fill_patterns": fps}

# ---------- 09 text, dimension, tag & arrowhead styles ----------
def s_annotation():
    texts = []
    for t in collect(TextNoteType):
        texts.append({"name": nm(t), "font": pval(t, BuiltInParameter.TEXT_FONT),
                      "size": pval(t, BuiltInParameter.TEXT_SIZE),
                      "width_factor": pval(t, BuiltInParameter.TEXT_WIDTH_SCALE),
                      "bold": pval(t, BuiltInParameter.TEXT_STYLE_BOLD),
                      "color": pval(t, BuiltInParameter.LINE_COLOR),
                      "line_weight": pval(t, BuiltInParameter.LINE_PEN),
                      "background": pval(t, BuiltInParameter.TEXT_BACKGROUND)})
    dims = []
    for d in collect(DimensionType):
        try:
            if not nm(d):
                continue
            dims.append({"name": nm(d), "style": str(d.StyleType), "font": pval(d, BuiltInParameter.TEXT_FONT),
                         "text_size": pval(d, BuiltInParameter.TEXT_SIZE),
                         "width_factor": pval(d, BuiltInParameter.TEXT_WIDTH_SCALE),
                         "tick_mark": pval(d, BuiltInParameter.DIM_LEADER_ARROWHEAD),
                         "line_weight": pval(d, BuiltInParameter.LINE_PEN),
                         "color": pval(d, BuiltInParameter.LINE_COLOR)})
        except Exception:
            pass
    return {"text_types": texts, "dimension_types": dims}

# ---------- 10 filters ----------
def s_filters():
    out = []
    for f in collect(ParameterFilterElement):
        try:
            cats = [Category.GetCategory(doc, i).Name for i in f.GetCategories() if Category.GetCategory(doc, i)]
            out.append({"name": f.Name, "categories": cats})
        except Exception:
            out.append({"name": nm(f)})
    return out

# ---------- 11 project & shared parameters ----------
def s_parameters():
    out = []
    it = doc.ParameterBindings.ForwardIterator()
    while it.MoveNext():
        try:
            d = it.Key; b = it.Current
            cats = [c.Name for c in b.Categories]
            shared = False
            try:
                spe = doc.GetElement(d.Id) if hasattr(d, "Id") else None
                shared = isinstance(spe, SharedParameterElement)
            except Exception:
                pass
            out.append({"name": d.Name, "binding": "instance" if isinstance(b, InstanceBinding) else "type",
                        "data_type": d.GetDataType().TypeId, "group": d.GetGroupTypeId().TypeId,
                        "shared": shared, "categories": sorted(cats)})
        except Exception:
            pass
    return out

# ---------- 12 schedules ----------
def s_schedules():
    out = []
    for vs in collect(ViewSchedule):
        try:
            if vs.IsTemplate or vs.IsTitleblockRevisionSchedule:
                continue
            df = vs.Definition
            fields = [df.GetField(i).GetName() for i in range(df.GetFieldCount())]
            out.append({"name": vs.Name, "category": name_of_id(df.CategoryId) or (Category.GetCategory(doc, df.CategoryId).Name if Category.GetCategory(doc, df.CategoryId) else None), "fields": fields})
        except Exception:
            pass
    return out

# ---------- 13 DWG export setups ----------
def s_dwg_export():
    out = []
    for s in collect(ExportDWGSettings):
        try:
            o = s.GetDWGExportOptions()
            d = {"setup": s.Name, "layer_mapping": o.LayerMapping, "file_version": str(o.FileVersion),
                 "shared_coords": o.SharedCoords, "merged_views": o.MergedViews,
                 "export_of_solids": str(o.ExportOfSolids), "colors": str(o.Colors),
                 "line_scaling": str(o.LineScaling), "text_treatment": str(o.TextTreatment)}
            layers_out = []
            try:
                tbl = o.GetExportLayerTable()
                for kv in tbl:
                    k = kv.Key; v = kv.Value
                    layers_out.append({"category": k.CategoryName, "subcategory": k.SubCategoryName,
                                       "special": str(k.SpecialType), "layer": v.LayerName,
                                       "color": v.ColorNumber, "cut_layer": v.CutLayerName,
                                       "cut_color": v.CutColorNumber})
            except Exception:
                errors.append("layer table " + s.Name + ": " + traceback.format_exc())
            d["layers"] = layers_out
            out.append(d)
        except Exception:
            errors.append("dwg setup: " + traceback.format_exc())
    return out

# ---------- 14 materials ----------
def s_materials():
    return sorted([nm(m) for m in collect(Material) if nm(m)])

# ---------- run all (read-only) ----------
counts = {}
for fname, fn in (("01_info.json", s_info), ("02_views.json", s_views), ("03_sheets.json", s_sheets),
                  ("04_browser.json", s_browser), ("05_system-types.json", s_system_types),
                  ("06_families.json", s_families), ("07_object-styles.json", s_object_styles),
                  ("08_patterns.json", s_patterns), ("09_annotation-types.json", s_annotation),
                  ("10_filters.json", s_filters), ("11_parameters.json", s_parameters),
                  ("12_schedules.json", s_schedules), ("13_dwg-export.json", s_dwg_export),
                  ("14_materials.json", s_materials)):
    counts[fname] = section(fname, fn)

save("00_run-log.json", {"time": datetime.datetime.now().isoformat(), "revit": doc.Application.VersionNumber,
                         "counts": counts, "errors": errors})

OUT = ["Read-only extract finished. Nothing in the model was changed.",
       "Folder: " + out_dir,
       "Counts: " + json.dumps(counts),
       "Errors: %d (see 00_run-log.json)" % len(errors)]
