# -*- coding: utf-8 -*-
"""
Dan trang hoan thien  (finish-sheet layout) - shared logic
=========================================================
Used by:
  - the pyRevit button  AV Tools > Sheets > Dàn trang hoàn thiện  (IronPython 2.7)
  - agent runs through  revit-tools/10_dan-trang-hoan-thien/01_dan_trang_hoan_thien.py  (CPython 3)
so keep it Python 2/3 compatible (no f-strings). User-facing texts (EN / VI) are in
av_dan_trang_text.py.

run(doc, uidoc, inputs, cache=None) takes ONE callout and, for the first `count` recipe rows
([name, template, kind "plan" | "ceiling", view type]):
  1. duplicates the callout (with its tags/dimensions); ceiling rows become a NEW callout
     with the same crop on the level's ceiling plan (a floor plan callout can't be a
     ceiling view; tags/dimensions are not copied),
  2. names the copy "<base name> - <name>", sets its view type, then its template, or
     `scale` when there is none (a template can be added later),
  3. optionally gives the crop border a line pattern (seen on the sheet),
then makes ONE new sheet (chosen title block, sheet parameters) with the copies in an even
grid, or at the positions of a saved layout, plus an optional side column: location plan
(copy of the callout's plan, callout marked with a red dashed box + label), legends,
schedules.

MODIFIES THE MODEL inside one transaction "Dan trang hoan thien" (creates views and one
sheet; never deletes or edits existing ones). Raises Exception with a plain message when
something is missing; nothing is changed in that case. `cache` (a dict the caller keeps for
one batch) saves repeating the lookups that don't change between sheets.
"""
try:
    from pyrevit.api import DB
except ImportError:
    from pyrevit import DB

import math
import re

from av_dan_trang_text import T

FT = 304.8  # mm per internal foot

VERSION = "2.15"

# ---------------------------------------------------------------------------
# Default recipe: one row per view -> [suffix, view template name, kind]
#   template ""  = no template (view set to `scale`; add your template later)
#   kind "plan" | "ceiling"  ("" = take it from the template, else plan)
# `count` picks the first 3 or 4 rows.
# ---------------------------------------------------------------------------
PRESET = [
    [u"TƯỜNG XÂY", "", "plan"],
    [u"LÁT SÀN",   "", "plan"],
    [u"TRẦN",      "", "ceiling"],
    [u"CHI TIẾT",  "", "plan"],      # 4th view: suffix to confirm (Cần xác nhận lại)
]

SHEET_NAME_PREFIX = u"CHI TIẾT HOÀN THIỆN"   # button's default sheet name = prefix + level name

# Sheet parameters the button lets you fill per sheet (text parameters in the P5 models,
# checked 2026-10-23: all sheets have them; STT was empty everywhere)
SHEET_PARAMS = [u"Lọc Giai Đoạn Hồ Sơ", u"Lọc Thư Mục Sheet", u"STT"]

# Drawing area of FPT P5_Khung A1 (inner frame, left of the title panel), read from the family
# 2026-10-23. Used only when a title block's own area can't be found.
DEFAULT_AREA = [40.6, 16.1, 735.2, 576.3]

SOLID = "<solid>"             # crop_pattern value for a solid line

DEFAULTS = {
    "lang": "en",             # "en" | "vi": language of notes and errors
    "callout_id": 0,          # callout view element id (used by the button); wins over "callout"
    "callout": "",            # callout view name; "" = selected callout, else the only callout on the active view
    "name_base": "",          # "" = use the callout's name
    "recipe": PRESET,         # rows as above; also accepts {"suffix":..,"template":..,"kind":..}
    "count": 0,               # N = use the first N recipe rows (button: 1 … number of rows); 0 = all rows
    "scale": 50,              # 1:scale for views whose scale isn't set by a template; 0 = keep the callout's
    "sheet_number": "",       # required, must be new
    "sheet_name": "",         # "" = name_base
    "sheet_params": {},       # {parameter name: text value} set on the new sheet; "" values are skipped
    "titleblock_id": 0,       # title block TYPE element id (used by the button); wins over "titleblock"
    "titleblock": "FPT P5_Khung A1",   # family name, type name or "Family : Type"
    # Drawing area inside the title block, mm, relative to the title block origin:
    # [left, bottom, right, top]. None = read it from the title block family (titleblock_area).
    "area_mm": None,
    "crop_pattern": "",       # "" = leave crop borders as they are; SOLID; or a line pattern name
    "margin_mm": 10.0,        # clear space inside the drawing area
    "gap_mm": 15.0,           # space between views
    "title_mm": 12.0,         # room kept under each view for its viewport title
    "annot_mm": 10.0,         # minimum room kept around each crop region for tags / bubbles
    # 2026-11-11 annotation margin: paper mm kept on EVERY side of each plan view's crop for the dims +
    # tags Auto annotate adds later (the view's box = crop + 2 x margin, or its outline when bigger).
    # None = off: the fit counts the bare views as before (+ a note). Measured default: MEASURED_MARGIN_MM.
    "annot_margin_mm": None,
    "viewport_type": "AV-Title No Line",   # "" = keep Revit's default viewport type
    "duplicate_mode": "detailing",         # detailing | dependent | plain
    "rcp_parent": "",         # ceiling plan to host ceiling callouts; "" = first ceiling plan of the level
    # v2.7 host plans (user 2026-10-31): "existing" = a plan the level already has (one is MADE when the
    # level has none, instead of skipping the view); "new" = the tool's own plan per level, named
    # "<plan name with the level swapped>" + HOST_SUFFIX, made once and reused on later runs
    "host_floor": "existing",   # new callouts copied to another level (level rows)
    "host_ceiling": "existing", # ceiling views (a new callout on a ceiling plan)
    # Side column at the right of the drawing area (v1.3), top to bottom:
    # location plan, legend, schedule. The views use the rest of the area.
    "location": False,        # True = add a location plan: a copy of the callout's parent plan with
                              # the callout area drawn as a red dashed rectangle + a leader label
    "location_template": "",  # view template for the location plan; "" = none (scale fitted to the column)
    "location_view_type": "", # floor plan view type for the location plan; "" = same as the plan it copies
    "location_suffix": u"VỊ TRÍ",   # location plan view name = "<base name> - <suffix>"
    "location_label": "",     # label text; "" = the callout's name
    "location_text_type": "", # text note type for the label; "" = the model's default text type
    "legend": "",             # legend view name; "" = none (a legend can go on many sheets)
    "schedule": "",           # schedule name; "" = none (a schedule can go on many sheets)
    "column_mm": 150.0,       # minimum column width; grows to the widest legend / schedule
    "location_max_h": 0.4,    # location plan: at most this share of the drawing area's height
    "check_position": False,  # True = re-read every viewport's centre after placing (tests; +0.35 s per view)
    "legends": [],            # more legends (names), under the location plan; "legend" is added first
    "schedules": [],          # more schedules (names), at the bottom of the column; "schedule" first
    # Saved layout from the preview window (v1.6), the same for every sheet; None = automatic.
    # {"views": [[x, y] crop centre per recipe row, or None], "side": {"loc" | "legend:i" | "sched:i": [x, y] box centre}}
    # in mm from the drawing area's lower-left corner. Items without a position use the automatic layout.
    "layout": None,
    # Sections / elevations drawn for THIS sheet in the drawing window (v1.12, optional; None = none).
    # {"items": [...], "section_type": name, "elevation_type": name, "section_template": name,
    #  "elevation_template": name, "scale": int (0 = the sheet's scale)}
    # item: {"kind": "section", "name": "1-1", "p1": [x, y], "p2": [x, y], "depth_mm": d}  (model mm;
    #        looks to the LEFT of p1 -> p2) or
    #       {"kind": "elevation", "names": {"N": "A", ...}, "p": [x, y], "dirs": ["N", "E", "S", "W"],
    #        "depth_mm": d (0 = to the callout's crop edge)}
    # plus on both: "view_type" ("" = section_type / elevation_type above, v1.12 per view),
    # "bottom_level" ("" = the callout's level), "bottom_mm", "top_level" ("" = the
    # level above), "top_mm". They go in a band under the plan views on the same sheet.
    "extra_views": None,
    # 2026-11-11 (user): a view template that locks a different scale -> warn (always); with this on, use a
    # copy of the template at the sheet's scale ("<name> 1/50", reused next time). Original never changed.
    "tpl_scale_copy": False,
    # v2.4, several levels: True = the drawn sections / elevations are made on EVERY level of the
    # sheet (same cut; bottom / top follow each level), placed at the end of that level's row.
    "extra_per_level": False,
    # v2.4: put the sections / elevations on their own sheet instead: {"sheet_number", "sheet_name"}
    # (same title block and sheet parameters, one row per level). None = on the plan sheet.
    "extra_sheet": None,
    # Existing sheet (v2.1): sheet element id; 0 = make a new sheet. The views already on it stay
    # where they are; the new ones go in its biggest free space (overlaps are warned about, not
    # refused). Its number, name, title block and parameters are never changed (sheet_number,
    # sheet_name, sheet_params, titleblock are ignored). Side items it already has are skipped.
    "sheet_id": 0,
    # Location: "plan" = a copy of the callout's plan (above); "keyplan" = a legend made by the
    # Keyplan tool, with a "you are here" mark drawn on the sheet over it (v2.1)
    "location_kind": "plan",
    "keyplan": "",            # keyplan legend name
    "mark": "auto",           # auto (fill for apartments 'CĂN HỘ …', else line) | fill | line | none
    "mark_shape": "outline",  # outline (the callout's real crop shape) | rect
    "mark_label": True,       # apartment code / callout name next to the mark
    "mark_fill": "",          # filled region type name; "" = first by list_fill_types
    "mark_line": "",          # line style name; "" = first by list_line_styles
    # v2.15 (user 2026-11-13, technical rooms): `levels` entries may be different callouts on the SAME
    # level (one row per room); the keyplan then marks every row's callout with its own label
    "same_level": False,
    # v2.16 (user 2026-11-13): sheet views of an angled callout (diagonal crop, view not turned) are turned so
    # the room sits square on the sheet; the callout itself is never changed
    "square_angled": True,
    # 2026-11-17 (user): grids cut just past the crop border in each plan view (that view only; GRID_TRIM_MM)
    "trim_grids": False,
    "grid_trim_mm": None,     # None = GRID_TRIM_MM (15 mm on paper, Cần xác nhận lại)
}

# Name parts of the views drawn in the drawing window (office convention from the hand-made P5 views:
# "<callout>_MẶT CẮT 1-1"; the elevation word is Cần xác nhận lại)
SECTION_WORD = u"MẶT CẮT"
ELEVATION_WORD = u"MẶT ĐỨNG"
EXTRA_SEP = u"_"
DEFAULT_BOTTOM_MM = -300.0    # from the hand-made P5 sections: level -100…-400 mm (Cần xác nhận lại)
DEFAULT_TOP_MM = 300.0        # level above +50…+200 mm (Cần xác nhận lại)
SEC_PER_EXTRA = 0.9           # per section / elevation view; measured 2026-10-28 on L4-L18: 5 sheets x
                              # (2 plans + 2 sections + 4 elevations) = 8.2-9.2 s per sheet, +36 MB in all
# plan direction of an elevation (where it LOOKS) -> unit vector
DIRS = {"N": (0.0, 1.0), "E": (1.0, 0.0), "S": (0.0, -1.0), "W": (-1.0, 0.0)}

# v2.3: remembered keys a named preset keeps (the window's setup; never sheet number, callout, STT,
# levels or an existing sheet). Both windows read these keys.
PRESET_KEYS = ["view_rows", "wz_ticks", "count", "scale", "titleblock", "crop_pattern", "viewport_type",
               "loc_on", "loc_tpl", "loc_vt", "loc_txt", "legend", "schedule", "legends", "schedules", "layout",
               "extra_settings", "same_views", "same_gd", "same_tm", "val_gd", "val_tm", "wz_mode",
               "wz_iso", "wz_stage", "wz_folder", "wz_loc_kind", "wz_keyplan", "wz_mark_shape", "wz_mark_label",
               "wz_mark_fill", "wz_mark_line", "wz_split", "wz_extra_place"]     # v2.4: split / sections place
# v2.6: the Callout window's settings kept with a preset ("Make callouts…" in step 2), stored in this
# button's config as "co_" + the Callout window's own key (its "scale" / "view_type" would clash)
CALLOUT_KEYS = ["cw_margin", "cw_auto", "cw_pat_core", "cw_pat_stair", "cw_vtype", "cw_scale", "cw_tpl",
                "offset_mm", "view_type", "scale"]
PRESET_KEYS += ["co_" + k for k in CALLOUT_KEYS]
PRESET_KEYS += ["host_floor", "host_ceiling"]      # v2.7
PRESET_KEYS += ["nm_on", "nm_mid", "nm_gap"]        # v2.9: sheet names by pattern, number gap
PRESET_KEYS += ["lv_mode", "lv_per_sheet"]          # v2.10: "Same levels for all…" mode
PRESET_KEYS += ["nm_type"]                          # v2.13: plan-type words of the name ("" = from the views)
PRESET_KEYS += ["wz_mark", "kp_by_level"]           # 2026-11-17: table window keyplan mark style, keyplan per level
PRESET_KEYS += ["trim_grids", "grid_trim_mm"]       # 2026-11-17: grids cut just past the border
PRESET_KEYS += ["annot_margin_mm"]                  # 2026-11-11: annotation margin (mm on paper, None = off)
PRESET_KEYS += ["tpl_scale_copy"]                   # 2026-11-11: copy scale-locking templates at the sheet scale
# 2026-11-11 measured on FPT P5_A_Tong (read-only): 24 finished, hand-annotated 1:50 finish views
# (A.CD.14.01-05, A.CD.13.04, A.CD.08.01-03/06), view outline vs crop: half of the larger of
# (left + right, bottom + top) per view = 33.0-46.0 mm, median 38.6, 90th percentile ~42. Grid bubbles
# alone (un-annotated ACD.05 views) reach 38.3 mm on every side. Auto annotate's own output (dry runs,
# rolled back): LÕI THANG 1 TƯỜNG XÂY x4 = 42.4 (L/R/B 38.3, T 46.5); WC NHÀ TRẺ T1 TƯỜNG XÂY / LÁT SÀN
# = 50.9 (B 52.9, T 48.8), TRẦN = 38.3. Default 42 = the lift-core value; WC-type views can need ~51:
# Cần xác nhận lại.
MEASURED_MARGIN_MM = 42.0
CELL_SCALES = [20, 25, 30, 40, 50, 75, 100]         # v2.13 best-fit scales (user OK 2026-11-02)
CELL_LINE_STYLE = u"<Hidden>"                       # v2.13 cell lines (user 2026-11-02)
SIDE_RESERVE_MM = 120.0   # v2.10 table auto split: width kept for the side column when it is on (Cần xác nhận lại)
# v2.9 plan-type words of the sheet name, from the view kinds on the sheet (CT1 PDF "07.Chi tiet loi
# thang": "MẶT BẰNG TƯỜNG, SÀN" / "MẶT BẰNG TRẦN"; both on one sheet: Cần xác nhận lại)
NAME_PLAN = u"MẶT BẰNG TƯỜNG, SÀN"
NAME_CEILING = u"MẶT BẰNG TRẦN"
NAME_BOTH = u"MẶT BẰNG TƯỜNG, SÀN, TRẦN"
NAME_MID_DEFAULT = u"CỤM THANG"
HOST_SUFFIX = u" - CALLOUT"   # name end of a host plan made with "new" (Cần xác nhận lại)
# v2.6: Simple preset -> the Callout window's kinds
SIMPLE_CALLOUT_KINDS = {"apt": ["apt"], "lift": ["core"], "stair": ["stair"]}

LOCATION_SCALES = [100, 150, 200, 250, 300, 400, 500, 600, 750, 1000, 1250, 1500, 2000, 2500, 5000]


def fail(msg):
    raise Exception(msg)


# ---------------------------------------------------------------------------
# Batch size / crash-risk limits (measured on P5, Revit 2027, 2026-10-23:
# 5 / 25 / 75 sheets x 4 views took 3.5-3.7 s per sheet, Revit memory grew only
# about 1-2 MB per sheet; free RAM on that PC was about 4 GB of 32 GB)
# ---------------------------------------------------------------------------
SEC_PER_SHEET = 6.0          # v1.5: 6.1 s for 4 views on FPT P5_A_L4-L18 (8 s before dropping the position
                             # re-check); 3.5-3.7 s on B3-B1 in v1.0. Most of it is Revit drawing the views
                             # (Viewport.Create ~0.5 s each with 5 linked models) and can't be scripted away
SEC_PER_LEVEL_COPY = 0.5     # extra for a new callout on another level (estimate, Cần xác nhận lại)
SEC_PER_LOCATION = 9.0       # extra for a location plan (v1.3; measured 6-9 s per sheet on FPT P5_A_L4-L18,
                             # where a sheet without it took 7.5-8 s: Revit draws the whole floor + links)
MB_PER_SHEET = 5.0           # measured about 1-2 MB; kept on the safe side
SOFT_SHEETS = 25             # above this: "long run" warning
TESTED_SHEETS = 75           # largest batch tested
TESTED_VIEWS = 300           # largest number of views tested in one run
MIN_FREE_GB_WARN = 3.0       # warn before running when free RAM is below this
MIN_FREE_GB_STOP = 1.0       # stop + undo everything during a run when free RAM falls below this


_computer_info = []          # cached Microsoft.VisualBasic ComputerInfo (loading it is the slow part)


def free_ram_gb():
    """Free physical memory of the PC in GB (None if it can't be read)."""
    try:
        if not _computer_info:
            import clr
            clr.AddReference("Microsoft.VisualBasic")
            from Microsoft.VisualBasic.Devices import ComputerInfo
            _computer_info.append(ComputerInfo())
        return _computer_info[0].AvailablePhysicalMemory / (1024.0 ** 3)
    except Exception:
        return None


def batch_risk(n_sheets, n_views, n_level_copies=0, lang="en", n_locations=0, n_extra=0):
    """('ok' | 'warn' | 'high', minutes, [plain-language reasons]) for a planned batch.
    n_extra = drawn sections / elevation views (v1.12)."""
    minutes = (n_sheets * SEC_PER_SHEET + n_level_copies * SEC_PER_LEVEL_COPY
               + n_locations * SEC_PER_LOCATION + n_extra * SEC_PER_EXTRA) / 60.0
    reasons = []
    level = "ok"
    if n_sheets > TESTED_SHEETS or n_views > TESTED_VIEWS:
        level = "high"
        reasons.append(T(lang, "r_tested", n_sheets, n_views, TESTED_SHEETS, TESTED_VIEWS))
    elif n_sheets > SOFT_SHEETS or minutes > SOFT_SHEETS * SEC_PER_SHEET / 60.0:
        level = "warn"
        reasons.append(T(lang, "r_long", max(1, int(round(minutes)))))
    free = free_ram_gb()
    if free is not None:
        need = n_sheets * MB_PER_SHEET / 1024.0
        if free - need < MIN_FREE_GB_STOP:
            level = "high"
            reasons.append(T(lang, "r_mem_high", free))
        elif free < MIN_FREE_GB_WARN:
            if level == "ok":
                level = "warn"
            reasons.append(T(lang, "r_mem_warn", free))
    return level, minutes, reasons


# ---------------------------------------------------------------------------
# Revit warnings during a run: swallow them (so no pop-up stops a batch) and report them.
# Only on IronPython (the button); on CPython (agent runs) .NET interface classes can only
# be registered once per Revit session, so warnings are left to Revit there.
# ---------------------------------------------------------------------------
_swallower_cls = []


def _warning_swallower(collected):
    import sys
    if sys.platform != "cli":
        return None
    if not _swallower_cls:
        class _Swallow(DB.IFailuresPreprocessor):
            def __init__(self, sink):
                self.sink = sink

            def PreprocessFailures(self, fa):
                for f in fa.GetFailureMessages():
                    if f.GetSeverity() == DB.FailureSeverity.Warning:
                        try:
                            self.sink.append(f.GetDescriptionText())
                        except Exception:
                            pass
                        fa.DeleteWarning(f)
                return DB.FailureProcessingResult.Continue
        _swallower_cls.append(_Swallow)
    return _swallower_cls[0](collected)


def owned_by_other(doc, element_id):
    """Name of the user who has borrowed this element in a workshared model, else None."""
    if not doc.IsWorkshared:
        return None
    try:
        st = DB.WorksharingUtils.GetCheckoutStatus(doc, element_id)
        if st == DB.CheckoutStatus.OwnedByOtherUser:
            info = DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, element_id)
            return info.Owner or u"another user"
    except Exception:
        return None
    return None


# ---------------------------------------------------------------------------
# Helpers the button also uses (read-only)
# ---------------------------------------------------------------------------
def eid(x):
    """ElementId from a plain int (works on IronPython and CPython)."""
    from System import Int64
    return DB.ElementId(Int64(int(x)))


def all_views(doc):
    return [v for v in DB.FilteredElementCollector(doc).OfClass(DB.View) if not v.IsTemplate]


def list_callouts(doc):
    """All callout views in the model (not templates), sorted by name."""
    out = [v for v in all_views(doc) if v.IsCallout]
    out.sort(key=lambda v: v.Name)
    return out


def callout_from_context(doc, uidoc):
    """Callout from the selection (the view, or its marker in the parent plan), else the
    active view if it is a callout, else the only callout on the active view. None if unclear."""
    views = all_views(doc)
    for i in uidoc.Selection.GetElementIds():
        e = doc.GetElement(i)
        if isinstance(e, DB.View) and e.IsCallout:
            return e
        try:
            n = e.Name           # the callout marker in the parent view carries the view's name
        except Exception:
            n = None
        if n:
            m = [v for v in views if v.IsCallout and v.Name == n]
            if m:
                return m[0]
    av = doc.ActiveView
    if av is not None and av.IsCallout:
        return av
    kids = [v for v in views if v.IsCallout and av is not None and v.GetCalloutParentId() == av.Id]
    if len(kids) == 1:
        return kids[0]
    return None


def _tag_cell_line(line):
    """2026-11-13 review (no-delete rule): a cell line this tool draws on a sheet is tagged with the
    AV_SheetLayout schema (the one Sắp xếp trang uses for its own lines), so a later Sắp xếp trang replaces
    exactly these lines and never has to guess from the line style, which a user's line can share.
    Never fails the sheet: an untagged line is only left where it is. -> True when tagged."""
    try:
        import av_sap_xep_trang as _sx
        return bool(_sx._tag(line))
    except Exception:
        return False


def sheet_number_exists(doc, number):
    return any(s.SheetNumber == number for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet))


def sheet_param_values(doc, name):
    """Distinct non-empty values a sheet parameter already has in the model (sorted)."""
    vals = set()
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        p = s.LookupParameter(name)
        if p is not None and p.StorageType == DB.StorageType.String:
            v = p.AsString()
            if v:
                vals.add(v)
    return sorted(vals)


# ---------------------------------------------------------------------------
# Title blocks
# ---------------------------------------------------------------------------
def titleblock_label(t):
    return u"%s : %s" % (t.FamilyName, t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString())


def list_titleblocks(doc):
    """[(label 'Family : Type', title block type)] sorted by label."""
    out = []
    for t in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_TitleBlocks).WhereElementIsElementType():
        out.append((titleblock_label(t), t))
    out.sort(key=lambda x: x[0])
    return out


def find_titleblock(doc, cfg):
    """Title block type from cfg: titleblock_id, else a family name, type name or 'Family : Type'."""
    if cfg.get("titleblock_id"):
        t = doc.GetElement(eid(cfg["titleblock_id"]))
        if t is not None:
            return t
    want = cfg.get("titleblock") or u""
    for label, t in list_titleblocks(doc):
        tname = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString()
        if want in (label, t.FamilyName, tname):
            return t
    return None


_area_cache = {}


def titleblock_area(doc, tb_type):
    """Drawing area [left, bottom, right, top] in mm (title block coordinates), read from the
    lines of the title block family: the innermost full-height / full-width frame lines; a
    full-height line inside the frame (the title panel) ends the area on that side.
    Opens the family in memory (about 1 s, cached per family). Must be called OUTSIDE a
    transaction. None when no frame is found."""
    # 2026-11-13 review: keyed per model too (the same family id in another open project is another family)
    try:
        key = (doc.PathName or doc.Title, tb_type.Family.Id.Value)
    except Exception:
        key = (u"", tb_type.Family.Id.Value)
    if key in _area_cache:
        return _area_cache[key]
    area = None
    try:
        fdoc = doc.EditFamily(tb_type.Family)
        try:
            hs, vs = [], []
            for ce in DB.FilteredElementCollector(fdoc).OfClass(DB.CurveElement):
                c = ce.GeometryCurve
                if not isinstance(c, DB.Line) or c.Length * FT < 80:
                    continue
                a, b = c.GetEndPoint(0), c.GetEndPoint(1)
                if abs(a.Y - b.Y) < 1e-6:
                    hs.append((a.Y * FT, abs(b.X - a.X) * FT))
                elif abs(a.X - b.X) < 1e-6:
                    vs.append((a.X * FT, abs(b.Y - a.Y) * FT))
        finally:
            fdoc.Close(False)
        if hs and vs:
            vmax = max(l for _, l in vs)
            hmax = max(l for _, l in hs)
            vx = [x for x, l in vs if l >= 0.8 * vmax]
            hy = [y for y, l in hs if l >= 0.8 * hmax]
            midx = (min(vx) + max(vx)) / 2.0
            midy = (min(hy) + max(hy)) / 2.0
            left = [x for x in vx if x < midx]
            right = [x for x in vx if x > midx]
            bottom = [y for y in hy if y < midy]
            top = [y for y in hy if y > midy]
            if left and right and bottom and top:
                cand = [max(left), max(bottom), min(right), min(top)]
                if cand[2] - cand[0] > 100 and cand[3] - cand[1] > 100:
                    area = [round(v, 1) for v in cand]
    except Exception:
        return None         # the family could not be read now (e.g. inside a transaction): not cached, read again
    _area_cache[key] = area
    return area


# ---------------------------------------------------------------------------
# Line patterns and crop borders
# ---------------------------------------------------------------------------
def list_line_patterns(doc):
    """Line pattern names: the model's own first, then imported (IMPORT-...) ones, each sorted."""
    own, imported = [], []
    for lp in DB.FilteredElementCollector(doc).OfClass(DB.LinePatternElement):
        (imported if lp.Name.startswith(u"IMPORT-") else own).append(lp.Name)
    return sorted(own) + sorted(imported)


def line_pattern_id(doc, name):
    """ElementId of a line pattern by name; SOLID gives the solid pattern; None if not found."""
    if name == SOLID:
        return DB.LinePatternElement.GetSolidPatternId()
    for lp in DB.FilteredElementCollector(doc).OfClass(DB.LinePatternElement):
        if lp.Name == name:
            return lp.Id
    return None


def crop_element_id(doc, view):
    """The element that draws a view's crop border: it shares the view's ID parameter
    (for a callout it is also the callout boundary on the parent plan; an override set
    in `view` only changes how `view` draws it)."""
    pid = DB.ElementId(DB.BuiltInParameter.ID_PARAM)
    flt = DB.ElementParameterFilter(DB.ParameterFilterRuleFactory.CreateEqualsRule(pid, view.Id))
    for i in DB.FilteredElementCollector(doc).WherePasses(flt).ToElementIds():
        if i != view.Id:
            return i
    return None


ANGLE_MIN_DEG = 1.0      # a crop shape at least this far off square is "angled" (Callout tool 0.16 TECH_ANGLE_MIN)


def _view_angle(view):
    tr = view.CropBox.Transform
    return math.degrees(math.atan2(tr.BasisX.Y, tr.BasisX.X))


ANGLE_MERGE_DEG = 0.5    # edge directions closer than this count as one direction


def dominant_angle(edges):
    """Pure maths: edges [(direction in degrees mod 90, length)] -> the direction (0 <= a < 90) carrying the
    most length; None when empty. 2026-11-13 review: directions within ANGLE_MERGE_DEG are one group, also
    across the 90 -> 0 wrap (89.96 and 0.02 are the same direction); they used to be split by rounding to
    0.1 degree, which could let a minor direction win. A group's angle is that of its longest edge."""
    groups = []                                 # [angle of the longest edge, its length, total length]
    for ang, ln in edges:
        ang = ang % 90.0
        hit = None
        for g in groups:
            d = abs(g[0] - ang)
            if min(d, 90.0 - d) < ANGLE_MERGE_DEG:
                hit = g
                break
        if hit is None:
            groups.append([ang, ln, ln])
        else:
            hit[2] += ln
            if ln > hit[1]:
                hit[0], hit[1] = ang, ln
    best = None
    for g in groups:
        if best is None or g[2] > best[2]:
            best = g
    return None if best is None else best[0]


def angled_turn(view):
    """v2.16 (user 2026-11-13): a callout whose crop SHAPE is drawn at an angle (Callout tool: P5 HẦM 1 west wing
    12°) but whose view is not turned -> (angle of the view's x axis in degrees, crop loop in model space) that
    puts the shape square on the sheet, the long side across (as the user's own A.CD.29.01 views, turned 78°).
    None when the crop is a plain rectangle or the view is already square to it."""
    try:
        m = view.GetCropRegionShapeManager()
        if not m.ShapeSet:
            return None
        loops = m.GetCropShape()
    except Exception:
        return None
    if loops is None or loops.Count == 0:
        return None
    loop = loops[0]
    pts, edges = [], []
    for c in loop:
        a, b = c.GetEndPoint(0), c.GetEndPoint(1)
        pts.append(a)
        d = b - a
        ln = d.GetLength()
        if ln < 1e-6:
            continue
        edges.append((math.degrees(math.atan2(d.Y, d.X)) % 90.0, ln))
    dom = dominant_angle(edges)
    if dom is None:
        return None
    cur = _view_angle(view) % 90.0
    off = min(abs(dom - cur), 90.0 - abs(dom - cur))
    if off < ANGLE_MIN_DEG:
        return None                             # already square to its shape
    best = None
    for phi in (dom, dom - 90.0):
        r = math.radians(phi)
        ux, uy = math.cos(r), math.sin(r)
        xs = [p.X * ux + p.Y * uy for p in pts]
        ys = [-p.X * uy + p.Y * ux for p in pts]
        wide = (max(xs) - min(xs)) >= (max(ys) - min(ys))
        key = (0 if wide else 1, abs(phi))
        if best is None or key < best[0]:
            best = (key, phi)
    return best[1], loop


def copy_crop_shape(src, dst):
    """2026-11-17 (user, G19 ACD.04.00): give plan view `dst` the crop SHAPE of plan view `src` (same area of the
    model; the loop is moved to `dst`'s height). Inside the caller's transaction.
    -> 'rect' (src is a plain rectangle: nothing to do) | 'done' | 'failed' (dst keeps its rectangle)."""
    try:
        sm = src.GetCropRegionShapeManager()
        if not sm.ShapeSet:
            return "rect"
        loops = sm.GetCropShape()
        if loops is None or loops.Count == 0:
            return "rect"
        loop = loops[0]
        dm = dst.GetCropRegionShapeManager()
        if not dm.CanHaveShape:
            return "failed"
        first = None
        for c in loop:
            first = c.GetEndPoint(0)
            break
        dz = 0.0
        try:
            dz = dst.Origin.Z - first.Z
        except Exception:
            pass
        if abs(dz) > 1e-9:
            loop = DB.CurveLoop.CreateViaTransform(loop, DB.Transform.CreateTranslation(DB.XYZ(0, 0, dz)))
        try:
            dm.SetCropShape(loop)
        except Exception:
            # a ceiling plan looks up: the same loop drawn the other way round
            rev = DB.CurveLoop()
            cs = [c for c in loop]
            for c in reversed(cs):
                rev.Append(c.CreateReversed())
            dm.SetCropShape(rev)
        return "done"
    except Exception:
        return "failed"


# 2026-11-17 (user): grid ends this far past the crop border, mm on paper. Measured on G19 ACD.04.03 (LÕI THANG 2
# HẦM 2, 1:75, trimmed by hand): 15.2 mm on one side, 25.6 on the other; one view only -> Cần xác nhận lại.
# The views' annotation crop is 25.4 mm (G19), so a bubble at 15 mm stays inside it.
GRID_TRIM_MM = 15.0


def trim_grids(doc, view, gap_mm=None):
    """2026-11-17 (user): grids crossing `view`'s crop get their own length in THIS view only (2D extents), both
    ends `gap_mm` (paper) past the crop rectangle; the model grid and other views are not changed. Straight grids
    of this model only; curved / multi-segment grids, grids outside the crop and grids Revit won't change (scope
    box) are left as they are. Inside the caller's transaction (crop and scale already final).
    -> {"trimmed": n, "skipped": [(grid name, why)]}."""
    gap_mm = GRID_TRIM_MM if gap_mm is None else float(gap_mm)
    out = {"trimmed": 0, "skipped": []}
    if not view.CropBoxActive:
        out["skipped"].append((u"*", u"no crop"))
        return out
    cb = view.CropBox
    tf = cb.Transform
    inv = tf.Inverse
    g = gap_mm * float(view.Scale) / FT                      # paper mm -> model feet
    r = [cb.Min.X - g, cb.Min.Y - g, cb.Max.X + g, cb.Max.Y + g]
    for grid in DB.FilteredElementCollector(doc, view.Id).OfClass(DB.Grid):
        try:
            if grid.IsCurved:
                out["skipped"].append((grid.Name, u"curved"))
                continue
            cs = list(grid.GetCurvesInView(DB.DatumExtentType.ViewSpecific, view))
            if len(cs) != 1 or not isinstance(cs[0], DB.Line):
                out["skipped"].append((grid.Name, u"several segments"))
                continue
            a, b = inv.OfPoint(cs[0].GetEndPoint(0)), inv.OfPoint(cs[0].GetEndPoint(1))
            s = _clip_seg(a.X, a.Y, b.X, b.Y, r)
            if s is None or abs(s[2] - s[0]) + abs(s[3] - s[1]) < 1e-6:
                continue                                    # outside this view's area: leave it
            p0 = tf.OfPoint(DB.XYZ(s[0], s[1], a.Z))
            p1 = tf.OfPoint(DB.XYZ(s[2], s[3], b.Z))
            for end in (DB.DatumEnds.End0, DB.DatumEnds.End1):
                grid.SetDatumExtentType(end, view, DB.DatumExtentType.ViewSpecific)
            grid.SetCurveInView(DB.DatumExtentType.ViewSpecific, view, DB.Line.CreateBound(p0, p1))
            out["trimmed"] += 1
        except Exception as e:
            out["skipped"].append((grid.Name, u"%s" % e))
    return out


def turn_view_square(doc, view, phi, loop):
    """Turn `view` so its x axis is at `phi` degrees, keeping its crop on the same area of the model (`loop`,
    model space). Inside the caller's transaction. -> True when done.
    2026-11-13 review: all or nothing. The turn runs in a SubTransaction; when the crop shape can't be set
    again or the view doesn't end at `phi`, it is rolled back, so the view stays as it was (unturned, its own
    crop) instead of half turned with the wrong crop. An error is raised again after the rollback."""
    cid = crop_element_id(doc, view)
    if cid is None:
        return False
    st = DB.SubTransaction(doc)
    st.Start()
    ok = False
    try:
        bb = view.CropBox
        c = bb.Transform.OfPoint((bb.Min + bb.Max) * 0.5)
        ax = DB.Line.CreateBound(c, c + DB.XYZ.BasisZ)
        DB.ElementTransformUtils.RotateElement(doc, cid, ax, math.radians(phi - _view_angle(view)))
        doc.Regenerate()
        view.GetCropRegionShapeManager().SetCropShape(loop)
        doc.Regenerate()
        ok = abs(((_view_angle(view) - phi) + 180.0) % 360.0 - 180.0) < 0.5
    finally:
        try:
            if st.HasStarted() and not st.HasEnded():
                if ok:
                    st.Commit()
                else:
                    st.RollBack()
        except Exception:
            ok = False
    return ok


# ---------------------------------------------------------------------------
# Viewport types
# ---------------------------------------------------------------------------
def _viewport_types(doc):
    for t in DB.FilteredElementCollector(doc).OfClass(DB.ElementType):
        if t.FamilyName == "Viewport":
            yield t


def type_name(t):
    p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
    return p.AsString() if p is not None else u""


def list_viewport_types(doc):
    """Names of the model's viewport types, sorted."""
    return sorted(set(type_name(t) for t in _viewport_types(doc)))


def viewport_type_by_name(doc, name):
    """The viewport type called `name`, or None."""
    for t in _viewport_types(doc):
        if type_name(t) == name:
            return t
    return None


# ---------------------------------------------------------------------------
# Side column: location plan, legend, schedule (v1.3; same on every sheet)
# ---------------------------------------------------------------------------
def list_legends(doc):
    """Names of the model's legend views, sorted."""
    names = []
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        if not v.IsTemplate and v.ViewType == DB.ViewType.Legend:
            names.append(v.Name)
    return sorted(names)


def legend_by_name(doc, name):
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        if not v.IsTemplate and v.ViewType == DB.ViewType.Legend and v.Name == name:
            return v
    return None


def _schedules(doc):
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule):
        if s.IsTemplate or s.IsTitleblockRevisionSchedule:
            continue
        try:
            if s.IsInternalKeynoteSchedule:
                continue
        except Exception:
            pass
        yield s


def list_schedules(doc):
    """Names of the schedules that can go on a sheet (no revision / keynote schedules), sorted."""
    return sorted(s.Name for s in _schedules(doc))


def schedule_by_name(doc, name):
    for s in _schedules(doc):
        if s.Name == name:
            return s
    return None


def list_text_types(doc):
    """Names of the model's text note types, sorted."""
    return sorted(set(type_name(t) for t in DB.FilteredElementCollector(doc).OfClass(DB.TextNoteType)))


def text_type_by_name(doc, name):
    for t in DB.FilteredElementCollector(doc).OfClass(DB.TextNoteType):
        if type_name(t) == name:
            return t
    return None


def placed_view_sheets(doc):
    """{view name: [sheet numbers it is placed on]} for every view on a sheet (read-only, once
    per window). Used to spot callouts that already have their Dàn trang sheet."""
    out = {}
    for vp in DB.FilteredElementCollector(doc).OfClass(DB.Viewport):
        v = doc.GetElement(vp.ViewId)
        sh = doc.GetElement(vp.SheetId)
        if v is None or sh is None:
            continue
        out.setdefault(v.Name, []).append(sh.SheetNumber)
    return out


def done_sheets(placed, callout_name, suffixes=None):
    """Sheet numbers holding views this tool made from that callout earlier, sorted: views named
    '<callout name> - <suffix>' (or '… (2)'), suffix = one of the window's view names or the location
    plan's 'VỊ TRÍ'. Without `suffixes`, any '<callout name> - …' counts. `placed` = placed_view_sheets."""
    pre = callout_name + u" - "
    want = None
    if suffixes:
        want = set(s for s in suffixes if s)
        want.add(DEFAULTS["location_suffix"])
    found = set()
    for name, numbers in placed.items():
        if not name.startswith(pre):
            continue
        if want is not None:
            rest = re.sub(r" \(\d+\)$", u"", name[len(pre):])
            if rest not in want:
                continue
        for n in numbers:
            found.add(n)
    return sorted(found)


def template_map(doc):
    """{name: view template}."""
    out = {}
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        if v.IsTemplate:
            out[v.Name] = v
    return out


def crop_rect_model(view):
    """(lower-left, upper-right) XYZ at z = 0 of a view's crop box in model coordinates."""
    bb = view.CropBox
    a, b = bb.Transform.OfPoint(bb.Min), bb.Transform.OfPoint(bb.Max)
    return DB.XYZ(min(a.X, b.X), min(a.Y, b.Y), 0), DB.XYZ(max(a.X, b.X), max(a.Y, b.Y), 0)


def _view_family(kind):
    return DB.ViewFamily.CeilingPlan if kind == "ceiling" else DB.ViewFamily.FloorPlan


def list_view_family_types(doc, kind):
    """Names of the floor plan ("plan") or ceiling plan ("ceiling") view types, sorted."""
    fam = _view_family(kind)
    return sorted(set(type_name(t) for t in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType)
                      if t.ViewFamily == fam))


def view_family_type(doc, kind, name):
    fam = _view_family(kind)
    for t in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType):
        if t.ViewFamily == fam and type_name(t) == name:
            return t
    return None


def legend_size_mm(view):
    """(w, h) of a legend on paper, mm (View.Outline: Revit draws the legend, small)."""
    try:
        o = view.Outline
        return ((o.Max.U - o.Min.U) * FT, (o.Max.V - o.Min.V) * FT)
    except Exception:
        return None


def schedule_size_mm(sched):
    """(w, h) of a schedule on paper, mm, read from its table (no sheet needed). Approximate:
    the real size is measured on the sheet during the run."""
    try:
        td = sched.GetTableData()
        w = h = 0.0
        for st in (DB.SectionType.Header, DB.SectionType.Body):
            sd = td.GetSectionData(st)
            if sd is None:
                continue
            w = max(w, sum(sd.GetColumnWidth(c) for c in range(sd.NumberOfColumns)))
            h += sum(sd.GetRowHeight(r) for r in range(sd.NumberOfRows))
        return (w * FT, h * FT) if w > 0 and h > 0 else None
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Existing sheet (v2.1): the new views go in the free space of a sheet already made
# ---------------------------------------------------------------------------
def list_sheets(doc):
    """Sheets that can take views (no placeholders), sorted by number."""
    out = [s for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet) if not s.IsPlaceholder]
    out.sort(key=lambda s: s.SheetNumber)
    return out


def sheet_titleblock(doc, sheet):
    """(title block TYPE, (x, y) mm of its origin on the sheet) of `sheet`; (None, (0, 0)) if it has none."""
    for tb in DB.FilteredElementCollector(doc, sheet.Id).OfCategory(
            DB.BuiltInCategory.OST_TitleBlocks).WhereElementIsNotElementType():
        p = tb.Location.Point if tb.Location is not None else None
        return doc.GetElement(tb.GetTypeId()), ((p.X * FT, p.Y * FT) if p is not None else (0.0, 0.0))
    return None, (0.0, 0.0)


def keyplan_info(doc, view):
    """Keyplan tool data of a legend (None = not a keyplan). See av_keyplan.keyplan_info."""
    try:
        import av_keyplan
        return av_keyplan.keyplan_info(doc, view)
    except Exception:
        return None


def is_location_name(name):
    return (name or u"").strip().upper().endswith(DEFAULTS["location_suffix"].upper())


def sheet_contents(doc, sheet, title_h=None):
    """READ-ONLY. What is on `sheet` already: {"boxes": [(name, kind, [x0, y0, x1, y1] mm on the sheet,
    viewport title band included)], "legend" / "schedule" / "location": bool, "scales": [int]}.
    kind: view | loc (location plan copy or keyplan legend) | legend | sched."""
    th = float(DEFAULTS["title_mm"] if title_h is None else title_h)
    out = {"boxes": [], "legend": False, "schedule": False, "location": False, "scales": []}
    for vid in sheet.GetAllViewports():
        vp = doc.GetElement(vid)
        v = doc.GetElement(vp.ViewId) if vp is not None else None
        if v is None:
            continue
        o = vp.GetBoxOutline()
        box = [o.MinimumPoint.X * FT, o.MinimumPoint.Y * FT - th, o.MaximumPoint.X * FT, o.MaximumPoint.Y * FT]
        if v.ViewType == DB.ViewType.Legend:
            kind = "loc" if keyplan_info(doc, v) is not None else "legend"
        elif is_location_name(v.Name):
            kind = "loc"
        else:
            kind = "view"
            try:
                out["scales"].append(int(v.Scale))
            except Exception:
                pass
        if kind == "loc":
            out["location"] = True
        elif kind == "legend":
            out["legend"] = True
        out["boxes"].append((v.Name, kind, box))
    for si in DB.FilteredElementCollector(doc, sheet.Id).OfClass(DB.ScheduleSheetInstance):
        try:
            if si.IsTitleblockRevisionSchedule:
                continue
            b = si.get_BoundingBox(sheet)
            out["boxes"].append((si.Name, "sched", [b.Min.X * FT, b.Min.Y * FT, b.Max.X * FT, b.Max.Y * FT]))
            out["schedule"] = True
        except Exception:
            pass
    return out


def _sfx_base(name, sfx):
    """'<base> - <sfx>' or '<base> - <sfx> (2)' -> base, else None."""
    import re
    m = re.match(u"^(.*) - " + re.escape(sfx) + u"( \\(\\d+\\))?$", name, re.UNICODE)
    return m.group(1) if m else None


def fixup_candidates(doc, suffixes):
    """v2.8 READ-ONLY: sheets (sorted by number) holding at least one view named '<callout> - <view
    name>' for a view name of section 1, i.e. sheets this tool made with that setup."""
    sfx = [s for s in suffixes if s]
    out = []
    for sh in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        if sh.IsPlaceholder:
            continue
        hit = False
        for vid in sh.GetAllPlacedViews():
            v = doc.GetElement(vid)
            if v is None:
                continue
            for s in sfx:
                if _sfx_base(v.Name, s):
                    hit = True
                    break
            if hit:
                break
        if hit:
            out.append(sh)
    out.sort(key=lambda s: s.SheetNumber)
    return out


def fixup_scan(doc, sheet, recipe, view_names=None):
    """v2.8 READ-ONLY. The sheet's views grouped by callout ('<base> - <view name>' with the view names
    of `recipe` rows [name, template, kind, view type]) and what each group misses:
    [{"base", "have": [names], "missing": [recipe rows], "elsewhere": [names already made but not on this
    sheet: left alone], "source_id": callout to copy or None, "scale": the group's own scale}]."""
    sfx = sorted(set([r[0] for r in recipe if r[0]]), key=len, reverse=True)
    groups, order = {}, []
    for vid in sheet.GetAllPlacedViews():
        v = doc.GetElement(vid)
        if v is None or not isinstance(v, DB.ViewPlan):
            continue
        for s in sfx:
            base = _sfx_base(v.Name, s)
            if base:
                if base not in groups:
                    groups[base] = {"have": [], "views": []}
                    order.append(base)
                groups[base]["have"].append(s)
                groups[base]["views"].append(v)
                break
    if not groups:
        return []
    if view_names is None:
        view_names = set(x.Name for x in DB.FilteredElementCollector(doc).OfClass(DB.View))
    callouts = {}
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        if v.IsCallout and not v.IsTemplate and v.Name in groups:
            callouts[v.Name] = v
    out = []
    for base in order:
        g = groups[base]
        missing, elsewhere = [], []
        for r in recipe:
            if not r[0] or r[0] in g["have"]:
                continue
            if (base + u" - " + r[0]) in view_names:
                elsewhere.append(r[0])
            else:
                missing.append(r)
        src = callouts.get(base)
        if src is None:                     # no original callout: copy a plan view of the group
            for v in g["views"]:
                if v.IsCallout and v.ViewType == DB.ViewType.FloorPlan:
                    src = v
                    break
        scales = {}
        for v in g["views"]:
            scales[int(v.Scale)] = scales.get(int(v.Scale), 0) + 1
        scale = max(scales, key=lambda k: scales[k]) if scales else 0
        lv = {}
        for v in g["views"]:
            if v.GenLevel is not None:
                lv[v.GenLevel.Name] = v.GenLevel.Elevation
        out.append({"base": base, "have": list(g["have"]), "missing": missing, "elsewhere": elsewhere,
                    "source_id": int(src.Id.Value) if src is not None else None, "scale": scale,
                    "levels": sorted(lv.keys(), key=lambda n: lv[n])})       # v2.9
    return out


def free_rect_mm(L, B, R, T_, occupied, gap):
    """Biggest empty rectangle inside [L, B, R, T_] that keeps `gap` from every occupied box
    ([x0, y0, x1, y1], same frame). None when nothing is free."""
    occ = []
    for b in occupied:
        x0, y0, x1, y1 = b[0] - gap, b[1] - gap, b[2] + gap, b[3] + gap
        if x1 <= L or x0 >= R or y1 <= B or y0 >= T_:
            continue
        occ.append((x0, y0, x1, y1))
    if not occ:
        return (L, B, R, T_)
    xs = sorted(set([L, R] + [min(max(o[0], L), R) for o in occ] + [min(max(o[2], L), R) for o in occ]))
    ys = sorted(set([B, T_] + [min(max(o[1], B), T_) for o in occ] + [min(max(o[3], B), T_) for o in occ]))
    best, best_a = None, 0.0
    e = 1e-6
    for i, x0 in enumerate(xs):
        for x1 in xs[i + 1:]:
            col = [o for o in occ if o[0] < x1 - e and o[2] > x0 + e]
            for j, y0 in enumerate(ys):
                for y1 in ys[j + 1:]:
                    hit = False
                    for o in col:
                        if o[1] < y1 - e and o[3] > y0 + e:
                            hit = True
                            break
                    if hit:
                        break               # a taller rectangle hits the same box
                    a = (x1 - x0) * (y1 - y0)
                    if a > best_a:
                        best, best_a = (x0, y0, x1, y1), a
    return best


# ---------------------------------------------------------------------------
# "You are here" mark over a keyplan legend (v2.1), drawn on the SHEET (the legend is shared)
# ---------------------------------------------------------------------------
MARK_RED = (255, 0, 0)


def is_apartment(name):
    u = (name or u"").strip().upper()
    return u.startswith(u"CĂN HỘ") or u.startswith(u"CAN HO")


def mark_label_for(name):
    """Apartment code for apartments ('CĂN HỘ P5-04.01 ĐIỂN HÌNH …' -> 'P5-04.01'), else the name."""
    if is_apartment(name):
        parts = (name or u"").split()
        if len(parts) >= 3:
            return parts[2]
    return name or u""


def _is_red(c):
    try:
        return c.IsValid and c.Red >= 200 and c.Green <= 80 and c.Blue <= 80
    except Exception:
        return False


def _red_rank(name, red_colour, solid=False):
    """Really red (by colour) first, AV_ before others, then solid; names only break ties.
    Names alone mislead: 'chỉ giới đường đỏ' is a planning boundary, not a red line (2026-10-29)."""
    n = (name or u"").lower()
    av = n.startswith(u"av_") or n.startswith(u"av-") or n.startswith(u"av.")
    return (0 if red_colour else 1, 0 if solid else 1, 0 if av else 1, n)


def list_fill_types(doc):
    rows = {}
    for t in DB.FilteredElementCollector(doc).OfClass(DB.FilledRegionType):
        n = type_name(t)
        if not n:
            continue
        solid = False
        try:
            pat = doc.GetElement(t.ForegroundPatternId)
            solid = pat is not None and pat.GetFillPattern().IsSolidFill
        except Exception:
            pass
        rows[n] = _red_rank(n, _is_red(t.ForegroundPatternColor), solid)
    return sorted(rows.keys(), key=lambda n: rows[n])


def fill_type_by_name(doc, name):
    for t in DB.FilteredElementCollector(doc).OfClass(DB.FilledRegionType):
        if type_name(t) == name:
            return t
    return None


def list_line_styles(doc):
    cat = doc.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Lines)
    rows = {}
    for sc in cat.SubCategories:
        n = sc.Name
        if n and not n.startswith(u"<"):
            rows[n] = _red_rank(n, _is_red(sc.LineColor))
    return sorted(rows.keys(), key=lambda n: rows[n])


def line_style_by_name(doc, name):
    cat = doc.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Lines)
    for sc in cat.SubCategories:
        if sc.Name == name:
            return sc.GetGraphicsStyle(DB.GraphicsStyleType.Projection)
    return None


def list_keyplans(doc):
    """[(legend name, info)] of the legends made by the Keyplan tool (see av_keyplan.keyplan_info)."""
    out = []
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        if v.ViewType == DB.ViewType.Legend and not v.IsTemplate:
            i = keyplan_info(doc, v)
            if i is not None and not i.get("copy_of"):      # per-sheet copies (filled mark) left out
                out.append((v.Name, i))
    out.sort(key=lambda x: x[0])
    return out


KEYPLAN_WORDS = (u"KEYPLAN", u"KEY PLAN", u"KEY-PLAN", u"ĐỊNH VỊ", u"DINH VI", u"VỊ TRÍ", u"VI TRI")


def looks_like_keyplan(name):
    """2026-11-17: a legend named like a keyplan (KEYPLAN / KEY PLAN / ĐỊNH VỊ / VỊ TRÍ)."""
    up = (name or u"").upper()
    return any([w in up for w in KEYPLAN_WORDS])


def premade_keyplans(doc, exclude=None):
    """2026-11-17 (user: "there's no option for premade keyplan legend"): the model's legends that were NOT made by
    the Keyplan tool, keyplan-like names first, then the rest A-Z. Left out: names in `exclude` (the Keyplan
    tool's) and Auto annotate's per-sheet material legends ('GHI CHÚ - <sheet>'). Placed as they are; the mark
    over the callout needs a Keyplan-tool keyplan."""
    ex = set(exclude or [])
    names = [n for n in list_legends(doc) if n not in ex and not n.upper().startswith(u"GHI CHÚ - ")]
    return sorted(names, key=lambda n: (0 if looks_like_keyplan(n) else 1, n))


def keyplan_for_level(keyplans, level_name, pick=None, others=None):
    """2026-11-17 'Each sheet: its level's keyplan' (the table window's rule, shared with Dàn trang tự động):
    a ready keyplan made for that level (the Keyplan tool's level, else the level name inside the legend name),
    else `pick`. keyplans = list_keyplans(doc). `others` (2026-11-17, Dàn trang tự động): names of premade legends,
    tried last by the level name in a keyplan-like name (e.g. 'KEYPLAN HẦM 2')."""
    import re
    want = u" ".join((level_name or u"").upper().split())
    if not want:
        return pick
    pat = u"(^|[^0-9A-Z])%s($|[^0-9A-Z])" % re.escape(want)
    by_name = None
    for n, i in keyplans or []:
        if not i.get("ready") or i.get("source") == "dwg":
            continue
        if u" ".join((i.get("level") or u"").upper().split()) == want:
            return n
        if by_name is None and re.search(pat, n.upper(), re.UNICODE):
            by_name = n
    if by_name is None:
        for n in others or []:
            if looks_like_keyplan(n) and re.search(pat, n.upper(), re.UNICODE):
                by_name = n
                break
    return by_name or pick


def callout_outline_ft(callout, rect=False):
    """Plan outline (model XYZ, feet) of a callout's crop: its real shape, or the rectangle."""
    pts = []
    if not rect:
        try:
            loops = callout.GetCropRegionShapeManager().GetCropShape()
            if loops is not None and loops.Count > 0:
                for c in loops[0]:
                    pts.append(c.GetEndPoint(0))
        except Exception:
            pts = []
    if len(pts) < 3:
        bb = callout.CropBox
        t = bb.Transform
        pts = [t.OfPoint(DB.XYZ(x, y, bb.Min.Z)) for x, y in
               ((bb.Min.X, bb.Min.Y), (bb.Max.X, bb.Min.Y), (bb.Max.X, bb.Max.Y), (bb.Min.X, bb.Max.Y))]
    return pts


def keyplan_to_sheet(legend, info, box_cx, box_cy):
    """Function model XYZ -> sheet XYZ for a keyplan legend whose viewport box centre is at
    (box_cx, box_cy) mm. A legend viewport has no transform in the API (checked 2026-10-29), but its
    box is centred on the legend's outline, and the legend shows model mm / scale on paper."""
    s = float(legend.Scale)
    o = legend.Outline
    ucx, ucy = (o.Min.U + o.Max.U) / 2.0 * FT, (o.Min.V + o.Max.V) / 2.0 * FT
    gx, gy = info["origin"]

    def f(p):
        lx, ly = (p.X * FT - gx) / s, (p.Y * FT - gy) / s
        return DB.XYZ((box_cx + lx - ucx) / FT, (box_cy + ly - ucy) / FT, 0)
    return f


def draw_mark(doc, sheet, pts, style, fill_type, line_style, label, text_type, paper_k=1.0):
    """The mark in view `sheet` (a sheet, or a keyplan legend copy for a fill; pts in that view's
    coordinates). style: fill | line. paper_k = the view's scale (label gap 2 mm on paper).
    Returns a list of what was drawn."""
    from System.Collections.Generic import List
    done = []
    ogs = DB.OverrideGraphicSettings()
    ogs.SetProjectionLineColor(DB.Color(*MARK_RED))
    loop = DB.CurveLoop()
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        if a.DistanceTo(b) > 1e-4:
            loop.Append(DB.Line.CreateBound(a, b))
    filled = False
    if style == "fill" and fill_type is not None:
        loops = List[DB.CurveLoop]()
        loops.Add(loop)
        try:
            fr = DB.FilledRegion.Create(doc, fill_type.Id, sheet.Id, loops)
            filled = True
            if line_style is not None:
                try:
                    fr.SetLineStyleId(line_style.Id)
                except Exception:
                    pass
            done.append("fill")
        except Exception:
            # Revit refuses filled regions on sheets ("can't be created in this document or view",
            # checked 2026-10-29): the outline is drawn instead
            done.append("outline (no fill on sheets)")
    if not filled:
        for c in loop:
            dc = doc.Create.NewDetailCurve(sheet, c)
            if line_style is not None:
                dc.LineStyle = line_style
            else:
                sheet.SetElementOverrides(dc.Id, ogs)
        done.append("line")
    if label:
        xs = [p.X for p in pts]
        ys = [p.Y for p in pts]
        opts = DB.TextNoteOptions(text_type.Id)
        opts.HorizontalAlignment = DB.HorizontalTextAlignment.Left
        tn = DB.TextNote.Create(doc, sheet.Id, DB.XYZ(max(xs) + 2.0 * paper_k / FT, max(ys), 0), label, opts)
        sheet.SetElementOverrides(tn.Id, ogs)
        done.append("label")
    return done


def grid_rect(doc):
    """[x0, y0, x1, y1] (model feet) around all grid lines of the open model; when it has none
    (P4: the open model is only the site), around the grids of the loaded links. None if none."""
    xs, ys = [], []
    for g in DB.FilteredElementCollector(doc).OfClass(DB.Grid):
        try:
            c = g.Curve
        except Exception:
            continue
        for p in (c.GetEndPoint(0), c.GetEndPoint(1)):
            xs.append(p.X)
            ys.append(p.Y)
    if not xs:
        for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
            try:
                ld = li.GetLinkDocument()
                tr = li.GetTotalTransform()
            except Exception:
                continue
            if ld is None:
                continue
            for g in DB.FilteredElementCollector(ld).OfClass(DB.Grid):
                try:
                    c = g.Curve
                except Exception:
                    continue
                for p in (c.GetEndPoint(0), c.GetEndPoint(1)):
                    q = tr.OfPoint(p)
                    xs.append(q.X)
                    ys.append(q.Y)
    return [min(xs), min(ys), max(xs), max(ys)] if xs else None


def location_model_rect(doc, plan, callout, grids=False):
    """What a location plan of `plan` shows, in model feet [x0, y0, x1, y1], and whether the copy
    must be re-cropped: when the plan has no crop, or a crop over 1.5 x the grid extent (seen:
    HẦM 3 ComB, 2.1 x 1.6 km), it is cropped to the grid lines + 3 % and the callout.
    `grids`: grid_rect(doc) if the caller already has it (False = read it here)."""
    g = grid_rect(doc) if grids is False else grids
    cb = plan.CropBox
    recrop = not plan.CropBoxActive
    if g is not None and not recrop:
        big = 1.5 * max(g[2] - g[0], g[3] - g[1])
        recrop = (cb.Max.X - cb.Min.X) > big or (cb.Max.Y - cb.Min.Y) > big
    if recrop and g is not None:
        p1, p2 = crop_rect_model(callout)
        xs, ys = [g[0], g[2], p1.X, p2.X], [g[1], g[3], p1.Y, p2.Y]
        m = 0.03 * max(max(xs) - min(xs), max(ys) - min(ys))
        return [min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m], True
    if not plan.CropBoxActive:
        return None, False
    p1, p2 = crop_rect_model(plan)
    return [p1.X, p1.Y, p2.X, p2.Y], False


def pick_location_scale(model_w_mm, model_h_mm, col_w, max_h, ex_w=0.0, ex_h=0.0):
    """Smallest scale of LOCATION_SCALES at which the plan fits col_w x max_h mm (index)."""
    for k, s in enumerate(LOCATION_SCALES):
        if model_w_mm / s + ex_w <= col_w and model_h_mm / s + ex_h <= max_h:
            return k
    return len(LOCATION_SCALES) - 1


def level_range_text(names):
    """['TẦNG 1', 'TẦNG 2', 'TẦNG 3'] -> 'TẦNG 1-3'; ['TẦNG 1', 'TẦNG 4', 'TẦNG 5'] -> 'TẦNG 1, 4-5';
    names that don't share a word + number stay a plain list: 'HẦM 1, TẦNG 1'."""
    parts = []
    for n in names:
        m = re.match(r"^(.*?)(\d+)\s*$", n or u"")
        parts.append((m.group(1), int(m.group(2))) if m else (None, n))
    pre = parts[0][0] if parts else None
    if not parts or pre is None or any_differs([p[0] for p in parts], pre):
        return u", ".join(names)
    nums = [p[1] for p in parts]
    runs, start, prev = [], nums[0], nums[0]
    for x in nums[1:] + [None]:
        if x is not None and x == prev + 1:
            prev = x
            continue
        runs.append(u"%d" % start if start == prev else u"%d-%d" % (start, prev))
        if x is not None:
            start = prev = x
    return pre + u", ".join(runs)


def plan_type_text(kinds):
    """v2.9: view kinds on the sheet -> 'MẶT BẰNG TƯỜNG, SÀN' / 'MẶT BẰNG TRẦN' / both."""
    ks = set([k or "plan" for k in kinds])
    if "plan" in ks and "ceiling" in ks:
        return NAME_BOTH
    if "ceiling" in ks:
        return NAME_CEILING
    return NAME_PLAN if ks else u""


def level_span_text(names):
    """v2.9 (names in elevation order): ['HẦM 3', 'HẦM 2', 'HẦM 1'] -> 'HẦM 3- HẦM 1'; one -> itself."""
    out = []
    for n in names:
        n = (n or u"").strip()
        if n and n not in out:
            out.append(n)
    if not out:
        return u""
    if len(out) == 1:
        return out[0]
    return u"%s- %s" % (out[0], out[-1])


def callout_code(name):
    """v2.9: the core / stair code in a callout name: 'ST07-T4-T19 …' -> 'ST07', '… TM1' -> 'TM1',
    'LÕI THANG 1 TẦNG 7' -> '' (typed by hand then). 2-5 capital letters + 1-3 digits (Cần xác nhận lại)."""
    m = re.search(u"(?<![0-9A-Za-z])([A-Z]{2,5}[0-9]{1,3}[A-Z]?)(?![0-9A-Za-z])", (name or u"").upper())
    return m.group(1) if m else u""


def pattern_sheet_name(mid, code, kinds, level_names, ptype=None):
    """v2.9: '{plan type} {middle text} {code} {levels}', empty parts left out, e.g.
    'MẶT BẰNG TƯỜNG, SÀN, TRẦN CỤM THANG LT1 HẦM 3- HẦM 1'. v2.13: `ptype` = the preset's own plan-type
    words ('MẶT BẰNG' for stairs), '' / None = from the view kinds."""
    pt = (ptype or u"").strip() or plan_type_text(kinds)
    parts = [pt, (mid or u"").strip(), (code or u"").strip(), level_span_text(level_names)]
    return u" ".join([p for p in parts if p])


# ---------------------------------------------------------------------------
# 2026-11-11 (user, P5 ACD.11.01: TRẦN came out 1:100 next to TƯỜNG XÂY 1:50): same scale for every plan
# ---------------------------------------------------------------------------
_SCALE_PIDS = ("VIEW_SCALE_PULLDOWN_METRIC", "VIEW_SCALE_PULLDOWN_IMPERIAL", "VIEW_SCALE")


def template_locks_scale(tpl):
    """True when the view template controls the view scale (its scale box is ticked)."""
    try:
        free = set([x.IntegerValue if hasattr(x, "IntegerValue") else x.Value
                    for x in tpl.GetNonControlledTemplateParameterIds()])
    except Exception:
        return True
    for n in _SCALE_PIDS:
        bip = getattr(DB.BuiltInParameter, n, None)
        if bip is not None and int(bip) in free:
            return False
    return True


def scaled_template_name(name, scale):
    """'CD.08_MatBangTran_PhongKyThuat_1/75' -> '..._1/50'; other names get ' 1/50' added."""
    if re.search(u"1/\\d+\\s*$", name or u""):
        return re.sub(u"1/\\d+\\s*$", u"1/%d" % scale, name)
    return u"%s 1/%d" % (name, scale)


def template_at_scale(doc, tpl, scale, cache):
    """A copy of `tpl` whose scale is `scale` (inside an open transaction). Reuses a template of that
    name. Returns (template, new?). The original template is never changed."""
    name = scaled_template_name(tpl.Name, scale)
    if name in cache:
        return cache[name], False
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        if v.IsTemplate and v.Name == name and v.ViewType == tpl.ViewType:
            cache[name] = v
            return v, False
    # a template can't be View.Duplicate'd: copy it document-to-document (same document)
    from System.Collections.Generic import List
    ids = List[DB.ElementId]()
    ids.Add(tpl.Id)
    new_ids = DB.ElementTransformUtils.CopyElements(doc, ids, doc, DB.Transform.Identity, DB.CopyPasteOptions())
    cp = doc.GetElement(list(new_ids)[0])
    cp.Name = name
    cp.Scale = scale
    cache[name] = cp
    return cp, True


def margin_value(margin):
    """2026-11-11: the annotation margin as a number (mm on paper), or None when it is off / not set."""
    if margin is None or margin == u"":
        return None
    try:
        m = float(margin)
    except (TypeError, ValueError):
        return None
    return m if m > 0 else None


def margin_box(crop_w, crop_h, out_w, out_h, margin):
    """(w, h) of a plan view's box on paper: its outline (crop + bubbles), grown to crop + 2 x margin
    when the margin is bigger (dims / tags come later). margin None = the outline as it is."""
    m = margin_value(margin)
    if m is None:
        return out_w, out_h
    return max(out_w, crop_w + 2.0 * m), max(out_h, crop_h + 2.0 * m)


def grid_short_mm(sizes, L, B, R, T_, gap, title_h, room, cols):
    """2026-11-11: how far `sizes` in `cols` columns (room `room` around each crop) overflow the area,
    mm (0.0 = fits). The larger of the width and height overflow."""
    n = len(sizes)
    if not n or cols < 1:
        return 0.0
    w0 = max([w for w, _ in sizes])
    h0 = max([h for _, h in sizes])
    cw = w0 + 2 * room
    ch = h0 + 2 * room + title_h
    rows = -(-n // cols)
    over = max(cols * cw + (cols - 1) * gap - (R - L), rows * ch + (rows - 1) * gap - (T_ - B))
    return round(max(0.0, over), 1)


def _fit_frame(callout, scale, area, side, margin):
    """Shared by levels_fit / views_fit / group_fit: (L, B, R, T_, gap, title_h, room, (w, h) crop)."""
    a = area or DEFAULT_AREA
    d = DEFAULTS
    mg, gap = float(d["margin_mm"]), float(d["gap_mm"])
    title_h, annot = float(d["title_mm"]), float(d["annot_mm"])
    m = margin_value(margin)
    room = max(annot, m) if m is not None else annot
    L, B, R, T_ = mg, mg, a[2] - a[0] - mg, a[3] - a[1] - mg
    if side:
        R -= SIDE_RESERVE_MM + gap
    cb = callout.CropBox
    w, h = (cb.Max.X - cb.Min.X) * FT / float(scale or 50), (cb.Max.Y - cb.Min.Y) * FT / float(scale or 50)
    return L, B, R, T_, gap, title_h, room, (w, h)


def levels_fit(callout, n_views, scale, area, side=False, most=50, margin=None):
    """v2.10: most levels of `callout` (n_views plan views each, one row per level) that fit the drawing
    area at `scale` (plans only; sections and the exact side column are not counted). At least 1.
    2026-11-11 `margin`: annotation margin (mm on paper) kept around each view; None = 10 mm as before."""
    L, B, R, T_, gap, title_h, room, wh = _fit_frame(callout, scale, area, side, margin)
    n_views = max(1, int(n_views or 1))
    k = 1
    for n in range(1, most + 1):
        # 2026-11-11 (with a margin only; no margin = the v2.10 estimate unchanged): levels may also sit
        # side by side in a row (the cell layout keeps a level's views together and fills rows left to
        # right), so try 1 .. n levels per row
        ok = False
        for j in range(1, (n if margin_value(margin) is not None else 1) + 1):
            if grid_fits([wh] * (n * n_views), L, B, R, T_, gap, title_h, room, n_views * j):
                ok = True
                break
        if ok:
            k = n
        else:
            break
    return k


def group_fit(callout, n_levels, n_views, scale, area, side=False, margin=None):
    """2026-11-11: (fits, short_mm) of one sheet with `n_levels` levels x `n_views` views of `callout`
    (one row per level; one level: the best number of columns), margin as in levels_fit."""
    L, B, R, T_, gap, title_h, room, wh = _fit_frame(callout, scale, area, side, margin)
    n_views = max(1, int(n_views or 1))
    n_levels = max(1, int(n_levels or 1))
    if n_levels > 1:
        best = None
        for j in range(1, (n_levels if margin_value(margin) is not None else 1) + 1):   # side by side
            s = grid_short_mm([wh] * (n_levels * n_views), L, B, R, T_, gap, title_h, room, n_views * j)
            if best is None or s < best:
                best = s
        return best <= 0.0, best
    best = None
    for cols in range(1, n_views + 1):
        s = grid_short_mm([wh] * n_views, L, B, R, T_, gap, title_h, room, cols)
        if best is None or s < best:
            best = s
    return best <= 0.0, best


PAPER_SCALES = [50, 75, 100, 150, 200]     # 2026-11-17 scales the paper-fit suggestion may offer (finish plans;
                                          # Cần xác nhận lại: the company standard may allow fewer)
PAPER_LOW_PCT = 25.0                      # suggest only when the plans cover less than this (estimate)


def paper_used(callout, n_levels, n_views, scale, area, side=False):
    """2026-11-17 (user, G19 ACD.04: 'a lot of empty spaces'): % of the drawing area covered by the plans' crops
    (n_levels x n_views views of `callout` at `scale`; titles, dims and the side column not counted)."""
    L, B, R, T_, gap, title_h, room, wh = _fit_frame(callout, scale, area, side, None)
    full = max(1.0, (R - L) * (T_ - B))
    return round(100.0 * max(1, n_levels) * max(1, n_views) * wh[0] * wh[1] / full, 1)


def paper_scale(callout, n_levels, n_views, scale, area, side=False, margin=None, scales=None):
    """2026-11-17: the biggest drawing (smallest scale number below `scale`, from PAPER_SCALES) at which the same
    sheet (n_levels x n_views) still fits with the annotation margin, or None."""
    best = None
    for s in sorted(scales or PAPER_SCALES, reverse=True):
        if s >= int(scale or 0):
            continue
        if group_fit(callout, n_levels, n_views, s, area, side, margin)[0]:
            best = s
        else:
            break
    return best


def views_fit(callout, n_views, scale, area, side=False, margin=None):
    """2026-11-11: most views of ONE level that fit one sheet (any number of columns). At least 1."""
    k = 1
    for n in range(1, max(1, int(n_views or 1)) + 1):
        if group_fit(callout, 1, n, scale, area, side, margin)[0]:
            k = n
        else:
            break
    return k


def gap_numbers(first, count, gap, taken=None):
    """v2.9: `count` sheet numbers from `first`, leaving `gap` numbers free after each one; numbers in
    `taken` are skipped (never reused). [] when `first` has no digits."""
    try:
        gap = max(0, int(gap or 0))
    except (TypeError, ValueError):
        gap = 0
    if not first or bump_number(first, 0) is None:
        return []
    taken = set(taken or [])
    out, k = [], 0
    while len(out) < count and k < 10000:
        n = bump_number(first, k)
        if n in taken:
            k += 1
            continue
        out.append(n)
        k += 1 + gap
    return out


def rename_sheet(doc, sheet_id, new_name, lang="en"):
    """v2.9 "Fix existing sheets…" with renaming: only the sheet name changes (own transaction inside
    the caller's TransactionGroup). Returns a result like core.run's."""
    sh = doc.GetElement(eid(sheet_id))
    old = sh.Name
    t = DB.Transaction(doc, u"AV rename sheet")
    t.Start()
    try:
        sh.Name = new_name
        t.Commit()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    return {"sheet": u"%s  %s" % (sh.SheetNumber, sh.Name), "sheet_id": int(sh.Id.Value),
            "views_created": [], "notes": [T(lang, "n_renamed", old, new_name)], "important": [],
            "existing_sheet": True, "renamed": True}


def cell_pack(groups, W, H, gap, tr=None):
    """v2.13 cell layout (guide 04 §1). `groups` = [[(key, w, h)], …] in reading order (a group = the
    views of one level, kept in one row when it fits); `tr` = (key, w, h) for the top-right cell
    (location plan). Rows are filled left to right, top down; each row is as tall as its tallest
    item, spare height is shared by the rows, spare width by the row's cells (or becomes an empty
    cell). Frame: (0, 0) top-left, y down, W x H. Returns {"fits", "cells": [(key or None, x0, y0,
    x1, y1)], "rows": [(y0, y1)], "need": (w, h)}."""
    rows, cur, curw = [], [], 0.0
    tr_w = (tr[1] + gap) if tr else 0.0

    def lim():
        return W - tr_w if not rows else W

    units = []
    for g in groups:
        gw = 0.0
        for i, it in enumerate(g):
            gw += it[1] + (gap if i else 0.0)
        if gw > W - tr_w:
            for it in g:
                units.append([it])
        else:
            units.append(list(g))
    for u in units:
        uw = 0.0
        for i, it in enumerate(u):
            uw += it[1] + (gap if i else 0.0)
        if cur and curw + gap + uw > lim():
            rows.append(cur)
            cur, curw = [], 0.0
        curw = (curw + gap + uw) if cur else uw
        cur.extend(u)
    if cur or not rows:
        rows.append(cur)
    heights, widths = [], []
    for i, r in enumerate(rows):
        h = 0.0
        w = 0.0
        for j, it in enumerate(r):
            h = max(h, it[2])
            w += it[1] + (gap if j else 0.0)
        if i == 0 and tr:
            h = max(h, tr[2])
            w += tr_w
        heights.append(h)
        widths.append(w)
    total_h = sum(heights) + gap * (len(rows) - 1)
    need_w = max(widths) if widths else 0.0
    fits = total_h <= H * 1.015 + 0.5 and need_w <= W * 1.015 + 0.5      # 1.5 % slack (margin is inside)
    # columns line up from row to row (no top-right cell): one width per column
    k_ = max([len(r) for r in rows]) if rows else 0
    colw = None
    if not tr and k_ > 1:
        colw = []
        for j in range(k_):
            colw.append(max([r[j][1] for r in rows if len(r) > j]))
        if sum(colw) + gap * (k_ - 1) > W + 0.5:
            colw = None
        else:
            sh_ = (W - sum(colw) - gap * (k_ - 1)) / float(k_)
            colw = [c + sh_ for c in colw]
    extra = max(0.0, H - total_h) / float(len(rows))
    cells, row_y = [], []
    y = 0.0
    for i, r in enumerate(rows):
        rh = heights[i] + extra
        avail = W - (tr_w if (i == 0 and tr) else 0.0)
        used = 0.0
        for j, it in enumerate(r):
            used += it[1] + (gap if j else 0.0)
        left = avail - used
        min_w = min([it[1] for it in r]) if r else 0.0
        empty = r and (left - gap) >= 0.6 * min_w
        share = 0.0 if (empty or not r) else max(0.0, left) / float(len(r))
        x = 0.0
        if colw is not None:                # aligned columns; a short row ends with an empty cell
            for j, it in enumerate(r):
                cells.append((it[0], x, y, x + colw[j], y + rh))
                x += colw[j] + gap
            if r and len(r) < k_:
                cells.append((None, x, y, avail, y + rh))
            empty = False
        else:
            for it in r:
                cw = it[1] + share
                cells.append((it[0], x, y, x + cw, y + rh))
                x += cw + gap
        if empty:
            cells.append((None, x, y, avail, y + rh))
        elif not r:
            cells.append((None, 0.0, y, avail, y + rh))
        if i == 0 and tr:
            cells.append((tr[0], W - tr[1] - (0.0 if not r else 0.0), y, W, y + rh))
        row_y.append((y, y + rh))
        y += rh + gap
    return {"fits": fits, "cells": cells, "rows": row_y, "need": (need_w, total_h)}


def cell_lines(cells, rows, W, gap, x0=0.0):
    """v2.13: dashed separator lines [(x1, y1, x2, y2)] (same frame as cell_pack): one between the
    cells of a row, one between rows across the width, and a diagonal in each empty cell."""
    out = []
    for i, (ya, yb) in enumerate(rows):
        if i < len(rows) - 1:
            yl = yb + gap / 2.0
            out.append((x0, yl, x0 + W, yl))
        rc = sorted([c for c in cells if abs(c[2] - ya) < 0.01], key=lambda c: c[1])
        for c in rc[:-1]:
            xl = c[3] + gap / 2.0
            out.append((xl, ya - (gap / 2.0 if i else 0.0), xl, yb + (gap / 2.0 if i < len(rows) - 1 else 0.0)))
        for c in rc:
            if c[0] is None and (c[3] - c[1]) > 10.0:
                out.append((c[1], c[4], c[3], c[2]))
    return out


def extend_to_frame(segs, W, H, mg, col_x=None, gap=0.0):
    """v2.13.2 (user: "your lines are not going all the way"): a line end on the outside of the cell
    area (x = 0 / W, y = 0 / H) runs on by the margin `mg` to the drawing frame; with a legend column at
    `col_x`, lines of the views area end on the column line, the column's own lines start on it."""
    out = []
    for s in segs:
        x1, y1, x2, y2 = s
        horiz = abs(y1 - y2) < 0.01
        vert = abs(x1 - x2) < 0.01
        if vert or horiz:
            pts = []
            for x, y in ((x1, y1), (x2, y2)):
                if vert:
                    if y <= 0.5:
                        y = -mg
                    elif y >= H - 0.5:
                        y = H + mg
                if horiz:
                    if x <= 0.5:
                        x = -mg
                    elif x >= W - 0.5:
                        x = W + mg
                    elif col_x is not None and (abs(x - col_x) < 0.5 or abs(x - col_x - gap) < 0.5):
                        x = col_x + gap / 2.0
                pts.append((x, y))
            out.append((pts[0][0], pts[0][1], pts[1][0], pts[1][1]))
        else:
            out.append(s)
    return out


def classify_legend(w, h, H):
    """v2.13 (guide 04 §4): 'tall' -> column by the title block, 'wide' -> strip at the top,
    'block' -> a cell. Thresholds are Claude's reading of the PDFs (Cần xác nhận lại)."""
    if h > 1.3 * w and h > 0.45 * H:
        return "tall"
    if w > 1.8 * h:
        return "wide"
    return "block"


def line_style_gs(doc, name):
    """GraphicsStyle of the line style `name` (e.g. '<Hidden>'), None if not found."""
    cat = doc.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Lines)
    for sc in cat.SubCategories:
        if sc.Name == name:
            return sc.GetGraphicsStyle(DB.GraphicsStyleType.Projection)
    return None


def any_differs(values, ref):
    for v in values:
        if v != ref:
            return True
    return False


def bump_number(s, k):
    """'A.CD.2301', 2 -> 'A.CD.2303' (last group of digits, same width); None if no digits."""
    m = re.search(r"(\d+)(?!.*\d)", s or u"")
    if not m:
        return None
    d = m.group(1)
    return s[:m.start(1)] + str(int(d) + k).zfill(len(d)) + s[m.end(1):]


def grid_fits(sizes, L, B, R, T_, gap, title_h, annot, cols):
    """True when `sizes` fit the area in `cols` columns (minimum room `annot` around each crop)."""
    n = len(sizes)
    if not n or cols < 1:
        return True
    w0 = max([w for w, _ in sizes])
    h0 = max([h for _, h in sizes])
    cw = w0 + 2 * annot
    ch = h0 + 2 * annot + title_h
    rows = -(-n // cols)
    return cols * cw + (cols - 1) * gap <= (R - L) and rows * ch + (rows - 1) * gap <= (T_ - B)


def grid_layout_mm(sizes, ext, L, B, R, T_, gap, title_h, annot, note=None, cols_hint=None):
    """Even grid for the views. Columns / rows are chosen with the minimum room `annot` around each
    crop, then per axis the room grows towards `ext` (bubble reach) as far as the area allows.
    Returns the sheet point (mm) for each crop region's centre. `note(key, *args, important=..)`
    receives remarks (optional; the preview passes none). `cols_hint` (v2.4): use that many columns
    when they fit (one row per level), else the usual search."""
    def say(key, *args, **kw):
        if note is not None:
            note(key, *args, **kw)
    n = len(sizes)
    w0 = max([w for w, _ in sizes])
    h0 = max([h for _, h in sizes])
    cw = w0 + 2 * annot
    ch = h0 + 2 * annot + title_h
    W, H = R - L, T_ - B
    pick = None
    if cols_hint and 1 <= cols_hint <= n:
        rows = -(-n // cols_hint)
        if cols_hint * cw + (cols_hint - 1) * gap <= W and rows * ch + (rows - 1) * gap <= H:
            pick = (cols_hint, rows)
    for cols in range(n, 0, -1):
        if pick is not None:
            break
        rows = -(-n // cols)
        gw, gh = cols * cw + (cols - 1) * gap, rows * ch + (rows - 1) * gap
        if gw <= W and gh <= H:
            pick = (cols, rows)
            break
    if pick is None:                                   # nothing fits: square-ish grid, report
        cols = 1
        while cols * cols < n:
            cols += 1
        rows = -(-n // cols)
        gw, gh = cols * cw + (cols - 1) * gap, rows * ch + (rows - 1) * gap
        pick = (cols, rows)
        say("n_dont_fit", gw, gh, W, H, important=True)
    cols, rows = pick
    ax_fit = ((W - (cols - 1) * gap) / float(cols) - w0) / 2.0
    ay_fit = ((H - (rows - 1) * gap) / float(rows) - h0 - title_h) / 2.0
    ax = max(annot, min(ext[0], ax_fit))
    ay = max(annot, min(ext[1], ay_fit))
    cw, ch = w0 + 2 * ax, h0 + 2 * ay + title_h
    gw, gh = cols * cw + (cols - 1) * gap, rows * ch + (rows - 1) * gap
    if ext[0] > ax + gap / 2.0:
        say("n_side", ext[0], ax)
    if ext[1] > ay + gap / 2.0:
        say("n_topbottom", ext[1], ay)
    x0 = L + (W - gw) / 2.0
    y0 = T_ - max(0.0, (H - gh) / 2.0)
    out = []
    for i in range(n):
        r, c = i // cols, i % cols
        cx = x0 + c * (cw + gap) + cw / 2.0                   # cell centre (x)
        cy = y0 - r * (ch + gap) - (ch - title_h) / 2.0       # centre of the part above the title band
        out.append((cx, cy))
    say("n_layout", cols, rows, ax, ay)
    return out


def extra_band_mm(sizes, W, gap, title_h, annot):
    """Height of the band for the sections / elevations: the fewest rows in which their cells
    (crop + room + title band) fit across W."""
    n = len(sizes)
    if not n:
        return 0.0
    cw = max(w for w, _ in sizes) + 2 * annot
    ch = max(h for _, h in sizes) + 2 * annot + title_h
    for rows in range(1, n + 1):
        cols = -(-n // rows)
        if cols * cw + (cols - 1) * gap <= W:
            return rows * ch + (rows - 1) * gap
    return n * ch + (n - 1) * gap


def stack_layout_mm(sizes, runs, L, B, R, T_, gap, title_h, annot):
    """v2.4: sections / elevations made per run of levels, stacked like one section with view
    breaks: column c = the c-th view of each run, rows = runs (lowest run at the bottom, tight).
    The block sits at the right edge R (its own sheet: centred between L and R by the caller).
    sizes[k] = (w, h) of view k, runs[k] = its run index. Returns (slots, block_w, block_h),
    slots[k] = the sheet point (mm) for the crop centre of view k."""
    n = len(sizes)
    if not n:
        return [], 0.0, 0.0
    n_runs = max(runs) + 1
    col_of = []
    seen = [0] * n_runs
    for k in range(n):
        col_of.append(seen[runs[k]])
        seen[runs[k]] += 1
    n_cols = max(seen)
    col_w = [0.0] * n_cols
    row_h = [0.0] * n_runs
    for k in range(n):
        w, h = sizes[k]
        col_w[col_of[k]] = max(col_w[col_of[k]], w + 2 * annot)
        row_h[runs[k]] = max(row_h[runs[k]], h + 2 * annot + title_h)
    block_w = 0.0
    for w in col_w:
        block_w += w
    block_w += gap * (n_cols - 1)
    block_h = 0.0
    for h in row_h:
        block_h += h
    block_h += annot * (n_runs - 1)                 # tight: a small break between the runs
    x_left = [R - block_w]
    for c in range(1, n_cols):
        x_left.append(x_left[c - 1] + col_w[c - 1] + gap)
    y_bot = [B]
    for r in range(1, n_runs):
        y_bot.append(y_bot[r - 1] + row_h[r - 1] + annot)
    slots = []
    for k in range(n):
        c, r = col_of[k], runs[k]
        cx = x_left[c] + col_w[c] / 2.0
        cy = y_bot[r] + title_h + (row_h[r] - title_h) / 2.0
        slots.append((cx, cy))
    return slots, block_w, block_h


def level_runs(doc, levels):
    """Indexes of `levels` (low to high) cut into runs of levels next to each other in the
    model's level list: [[0, 1, 2], [3], [4, 5]]."""
    order = [lv.Id.Value for lv in levels_by_height(doc)]
    runs = []
    last = None
    for i, lv in enumerate(levels):
        pos = order.index(lv.Id.Value) if lv.Id.Value in order else None
        if runs and pos is not None and last is not None and pos == last + 1:
            runs[-1].append(i)
        else:
            runs.append([i])
        last = pos
    return runs


def column_width(min_w, widths):
    return max([float(min_w or 0.0)] + [w for w in widths if w])


def side_layout_mm(R, B, T_, col_w, gap, title_h, tops, bottoms):
    """Side column at the right edge R. `tops` = [(key, w, h)] stacked down from T_ (each with a
    title band under it): location plan, then legends. `bottoms` = [(key, w, h)] stacked up from B,
    the last one lowest: schedules. Returns ({key: (cx, cy) box centre}, overlap mm (> 0 = too full))."""
    cx = R - col_w / 2.0
    out = {}
    y = T_
    for key, w, h in tops:
        out[key] = (cx, y - h / 2.0)
        y -= h + title_h + gap
    free_top = y + gap                                 # lowest edge of the top stack (with title)
    yb = B
    for key, w, h in reversed(bottoms):
        out[key] = (cx, yb + h / 2.0)
        yb += h + gap
    free_bottom = yb - gap if bottoms else B
    return out, (free_bottom + (gap if bottoms and tops else 0.0)) - free_top


def dash_pattern_id(doc):
    """A dashed line pattern for the callout mark: 'Dash' if the model has it, else the first
    pattern with 'dash' in its name, else solid."""
    found = []
    for lp in DB.FilteredElementCollector(doc).OfClass(DB.LinePatternElement):
        n = lp.Name
        if n.lower() == u"dash":
            return lp.Id
        if u"dash" in n.lower() and not n.startswith(u"IMPORT-"):
            found.append((n, lp.Id))
    if found:
        return sorted(found, key=lambda x: x[0])[0][1]
    return DB.LinePatternElement.GetSolidPatternId()


# ---------------------------------------------------------------------------
# Same callout on another level (helpers, read-only)
# ---------------------------------------------------------------------------
def floor_plans_on_level(doc, level):
    """Floor plans (not callouts, not dependents, not templates) of a level, sorted by name."""
    out = []
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        if v.IsTemplate or v.IsCallout or v.ViewType != DB.ViewType.FloorPlan:
            continue
        if v.GenLevel is None or v.GenLevel.Id != level.Id:
            continue
        if v.GetPrimaryViewId() != DB.ElementId.InvalidElementId:
            continue
        out.append(v)
    out.sort(key=lambda v: v.Name)
    return out


def other_levels(doc, callout):
    """[(level, [floor plans])] for every level except the callout's own one, low to high.
    Levels without any floor plan come with an empty list."""
    own = callout.GenLevel.Id if callout.GenLevel is not None else None
    out = []
    for lv in sorted(DB.FilteredElementCollector(doc).OfClass(DB.Level), key=lambda l: l.Elevation):
        if lv.Id == own:
            continue
        out.append((lv, floor_plans_on_level(doc, lv)))
    return out


class NewHost(object):
    """v2.7: a host plan that doesn't exist yet (made inside the transaction); only its level is known."""

    def __init__(self, level):
        self.GenLevel = level
        self.Name = level.Name
        self.Id = None


def host_plan_name(like, level, kind, new):
    """Name of a host plan the tool makes on `level`: `like`'s name with its level swapped
    (TẦNG 7(1) -> TẦNG 9(1)); else TRẦN <level> (ceiling) / <level> (floor); + HOST_SUFFIX for "new"."""
    base = None
    if like is not None and like.GenLevel is not None:
        n = like.Name
        if n.endswith(HOST_SUFFIX):
            n = n[:-len(HOST_SUFFIX)]
        old = like.GenLevel.Name
        i = n.find(old)
        after = n[i + len(old):i + len(old) + 1] if i >= 0 else u""
        # swap only a level name standing on its own: not "TẦNG 4,7,10,13,16" (a plan for several
        # floors: the copy on TẦNG 3 came out "TẦNG 3,7,10,13,16") or "TẦNG 1" inside "TẦNG 12A"
        if i >= 0 and (after == u"" or after in u" (-_)"):
            base = n.replace(old, level.Name, 1)
    if not base:
        base = (u"TRẦN %s" % level.Name) if kind == "ceiling" else level.Name
    return base + HOST_SUFFIX if new else base


def nearest_plan(doc, level, kind):
    """The plan of this kind (not a template / callout / tool host plan) on the level nearest in
    height to `level` (any level), or None: the model for a host plan made on `level`."""
    vt = DB.ViewType.CeilingPlan if kind == "ceiling" else DB.ViewType.FloorPlan
    best, bd = None, None
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        try:
            if v.IsTemplate or v.IsCallout or v.ViewType != vt or v.GenLevel is None:
                continue
            if v.Name.endswith(HOST_SUFFIX):
                continue
            d = abs(v.GenLevel.ProjectElevation - level.ProjectElevation)
        except Exception:
            continue
        if bd is None or d < bd or (d == bd and v.Name < best.Name):
            best, bd = v, d
    return best


def default_host_plan(doc, callout, plans):
    """Best plan of another level to host the copy of `callout`:
    1. same name as the callout's parent plan with the level name swapped (HẦM 3(1) -> HẦM 2(1)),
    2. same view template as the parent plan, 3. the first plan by name."""
    if not plans:
        return None
    parent = doc.GetElement(callout.GetCalloutParentId())
    old = callout.GenLevel.Name if callout.GenLevel is not None else u""
    if parent is not None and old and old in parent.Name:
        for p in plans:
            if p.Name == parent.Name.replace(old, p.GenLevel.Name):
                return p
    if parent is not None and parent.ViewTemplateId != DB.ElementId.InvalidElementId:
        for p in plans:
            if p.ViewTemplateId == parent.ViewTemplateId:
                return p
    return plans[0]


def callout_name_for_level(callout, level, label=None):
    """'HẦM 3(1) - Callout 1' + level HẦM 2 -> 'HẦM 2(1) - Callout 1' (level name swapped),
    else '<callout name> - <level name>'. v2.12: `label` ('TẦNG 4-19', a typical group) in place of
    the level name."""
    new = label or level.Name
    old = callout.GenLevel.Name if callout.GenLevel is not None else u""
    if old and old in callout.Name:
        return callout.Name.replace(old, new)
    return u"%s - %s" % (callout.Name, new)


def height_groups(levels):
    """v2.12: levels (low to high) cut into runs that share one plan: same storey height below AND
    above (to the mm; the lowest / highest level has none on that side). [[level, ...], ...]."""
    lv = sorted(levels, key=lambda l: l.ProjectElevation)
    sig = []
    for i, l in enumerate(lv):
        below = int(round((l.ProjectElevation - lv[i - 1].ProjectElevation) * FT)) if i > 0 else None
        above = int(round((lv[i + 1].ProjectElevation - l.ProjectElevation) * FT)) if i < len(lv) - 1 else None
        sig.append((below, above))
    out = []
    for i, l in enumerate(lv):
        if out and sig[i] == sig[i - 1]:
            out[-1].append(l)
        else:
            out.append([l])
    return out


def group_label(group):
    """v2.12: ['TẦNG 4', …, 'TẦNG 19'] -> 'TẦNG 4-19'; different words -> 'HẦM 1-TẦNG 1'; one -> its name."""
    if not group:
        return u""
    a, b = group[0].Name, group[-1].Name
    if len(group) == 1 or a == b:
        return a
    if len(group) == 2:                     # v2.13 (guide 04 §7): two identical floors "HẦM 3 + HẦM 2"
        return u"%s + %s" % (b, a)
    ma = re.match(u"^(.*?)(\\d+\\w*)\\s*$", a, re.UNICODE)
    mb = re.match(u"^(.*?)(\\d+\\w*)\\s*$", b, re.UNICODE)
    if ma and mb and ma.group(1) == mb.group(1):
        return u"%s%s-%s" % (ma.group(1), ma.group(2), mb.group(2))
    return u"%s-%s" % (a, b)


def height_plan(levels, own=None):
    """v2.12: the levels to tick by the height rule + for each the run it stands for:
    [(level, [first, last] of its run or [], label)]. The run holding `own` (the callout's level)
    is drawn on `own`; any other run on its lowest level."""
    out = []
    for g in height_groups(levels):
        rep = g[0]
        if own is not None:
            for l in g:
                if l.Id == own.Id:
                    rep = l
        span = [g[0], g[-1]] if len(g) > 1 else []
        out.append((rep, span, group_label(g) if len(g) > 1 else u""))
    return out


# ---------------------------------------------------------------------------
# 2026-11-16 layout check (user: "layout only"): inside a run of equal storey heights, a level whose
# layout in the callout area differs gets its own plan. Layout = walls, doors, windows, stairs,
# columns, lifts (rooms left out, see below), in the host model AND the loaded links, cut at plan height. READ-ONLY.
# ---------------------------------------------------------------------------
# 2026-11-16 P5 test (LÕI THANG 1, HẦM 3 -> MÁI):
#  - rooms LEFT OUT: the linked typical floor carries overlapping rooms, so identical floors counted 89-213
#    rooms and every floor looked different; rooms follow the walls, so walls already cover them.
#  - lifts on P5 are Casework families "AV_ThangMayCanHoop inox" / "AV_ThangMayRac" (not Specialty
#    Equipment): "lifts" = Casework / Specialty Equipment / Generic Models whose family name looks like a lift.
LAYOUT_CATS = [("walls", "OST_Walls"), ("doors", "OST_Doors"), ("windows", "OST_Windows"),
               ("stairs", "OST_Stairs"), ("columns", "OST_Columns"),
               ("columns", "OST_StructuralColumns"),
               ("lifts", "OST_Casework"), ("lifts", "OST_SpecialityEquipment"), ("lifts", "OST_GenericModel")]
LIFT_WORDS = (u"thangmay", u"thang may", u"thang_may", u"thang máy", u"thangmáy", u"lift", u"elevator")
LAYOUT_CUT_MM = (1000.0, 1400.0)    # the band above each level that counts as "on this level" (plan cut ~1.2 m)
LAYOUT_TOL_MM = 50.0                # two items are the same when every coordinate is within this
LAYOUT_ROOM_BASE_MM = 600.0         # a room belongs to a level when its bottom is within this of the level


def _cat_int(cat):
    """A category's id as an int (Revit 2024+: .Value; older: .IntegerValue)."""
    i = cat.Id
    v = getattr(i, "Value", None)
    return int(v if v is not None else i.IntegerValue)


def _clip_seg(x1, y1, x2, y2, r):
    """Liang-Barsky: the part of segment (x1, y1)-(x2, y2) inside rectangle r = [x0, y0, x1, y1], or None."""
    dx, dy = x2 - x1, y2 - y1
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x1 - r[0]), (dx, r[2] - x1), (-dy, y1 - r[1]), (dy, r[3] - y1)):
        if abs(p) < 1e-12:
            if q < 0:
                return None
            continue
        t = q / p
        if p < 0:
            if t > t1:
                return None
            t0 = max(t0, t)
        else:
            if t < t0:
                return None
            t1 = min(t1, t)
    return (x1 + t0 * dx, y1 + t0 * dy, x1 + t1 * dx, y1 + t1 * dy)


def _layout_docs(doc):
    """[(name, document, transform to host)] = the host model + every loaded link."""
    out = [(u"host", doc, DB.Transform.Identity)]
    for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        try:
            ld = li.GetLinkDocument()
        except Exception:
            ld = None
        if ld is not None:
            out.append((ld.Title, ld, li.GetTotalTransform()))
    return out


def _crop_rect_mm(callout):
    """The callout's crop on plan, model mm [x0, y0, x1, y1]."""
    cb = callout.CropBox
    xs, ys = [], []
    for x, y in ((cb.Min.X, cb.Min.Y), (cb.Max.X, cb.Max.Y), (cb.Min.X, cb.Max.Y), (cb.Max.X, cb.Min.Y)):
        p = cb.Transform.OfPoint(DB.XYZ(x, y, 0))
        xs.append(p.X * FT)
        ys.append(p.Y * FT)
    return [min(xs), min(ys), max(xs), max(ys)]


def layout_items(doc, rect, z_ft, docs=None):
    """READ-ONLY. The layout items of one level inside `rect` (model mm): [(kind, type name, key)],
    key = clipped wall ends (x1, y1, x2, y2, sorted) | point (x, y) | footprint (x0, y0, x1, y1), mm."""
    docs = docs if docs is not None else _layout_docs(doc)
    items = []
    lo, hi = z_ft + LAYOUT_CUT_MM[0] / FT, z_ft + LAYOUT_CUT_MM[1] / FT
    # 2026-11-16 (P5 test): one collector per model for all categories (was one per category: ~5 s a level)
    kinds, cats = {}, []
    for kind, bic_name in LAYOUT_CATS:
        bic = getattr(DB.BuiltInCategory, bic_name, None)
        if bic is not None:
            kinds[int(bic)] = kind
            cats.append(bic)
    from System.Collections.Generic import List as _List
    cat_list = _List[DB.BuiltInCategory]()      # filled one by one: CPython (pythonnet) refuses a python list here
    for c in cats:
        cat_list.Add(c)
    mcf = DB.ElementMulticategoryFilter(cat_list)
    for name, d, tr in docs:
        inv = tr.Inverse
        ps = []
        for x, y in ((rect[0], rect[1]), (rect[2], rect[1]), (rect[0], rect[3]), (rect[2], rect[3])):
            for zz in (lo, hi):
                ps.append(inv.OfPoint(DB.XYZ(x / FT, y / FT, zz)))
        mn = DB.XYZ(min([p.X for p in ps]), min([p.Y for p in ps]), min([p.Z for p in ps]))
        mx = DB.XYZ(max([p.X for p in ps]), max([p.Y for p in ps]), max([p.Z for p in ps]))
        flt = DB.BoundingBoxIntersectsFilter(DB.Outline(mn, mx))
        for e in DB.FilteredElementCollector(d).WherePasses(mcf).WhereElementIsNotElementType().WherePasses(flt):
            if e.Category is None:
                continue
            kind = kinds.get(_cat_int(e.Category))
            if kind is None:
                continue
            if kind == "lifts":
                try:
                    fam = (e.Symbol.FamilyName or u"").lower()
                except Exception:
                    fam = u""
                hit = False
                for w in LIFT_WORDS:
                    if w in fam:
                        hit = True
                        break
                if not hit:
                    continue
            if True:
                try:
                    t = d.GetElement(e.GetTypeId())
                    tname = type_name(t) if t is not None else u""
                except Exception:
                    tname = u""
                key = None
                loc = getattr(e, "Location", None)
                if kind == "walls" and isinstance(loc, DB.LocationCurve):
                    c = loc.Curve
                    a, b = tr.OfPoint(c.GetEndPoint(0)), tr.OfPoint(c.GetEndPoint(1))
                    s = _clip_seg(a.X * FT, a.Y * FT, b.X * FT, b.Y * FT, rect)
                    if s is None:
                        continue
                    p1, p2 = sorted([(s[0], s[1]), (s[2], s[3])])
                    key = (p1[0], p1[1], p2[0], p2[1])
                elif kind in ("rooms", "stairs") or not isinstance(loc, DB.LocationPoint):
                    bb = e.get_BoundingBox(None)
                    if bb is None:
                        continue
                    if kind == "rooms":
                        # 2026-11-16 (P5 test): a room counts only on the level it starts on; tall rooms
                        # from the floor below reached the cut band and made every floor look different
                        base = tr.OfPoint(bb.Min).Z
                        if abs(base - z_ft) * FT > LAYOUT_ROOM_BASE_MM:
                            continue
                    xs, ys = [], []
                    for x, y in ((bb.Min.X, bb.Min.Y), (bb.Max.X, bb.Max.Y), (bb.Min.X, bb.Max.Y), (bb.Max.X, bb.Min.Y)):
                        p = tr.OfPoint(DB.XYZ(x, y, bb.Min.Z))
                        xs.append(p.X * FT)
                        ys.append(p.Y * FT)
                    key = (max(min(xs), rect[0]), max(min(ys), rect[1]), min(max(xs), rect[2]), min(max(ys), rect[3]))
                    if key[0] >= key[2] or key[1] >= key[3]:
                        continue
                    if kind == "rooms":
                        tname = u""
                else:
                    p = tr.OfPoint(loc.Point)
                    if not (rect[0] <= p.X * FT <= rect[2] and rect[1] <= p.Y * FT <= rect[3]):
                        continue
                    key = (p.X * FT, p.Y * FT)
                items.append((kind, tname, key))
    return items


def layout_diff(a, b, tol=None):
    """{kind: [only in a, only in b]} between two layout_items lists (same kind + type, every coordinate
    within `tol` mm = the same item); {} = the same layout."""
    tol = LAYOUT_TOL_MM if tol is None else tol
    left = list(b)
    out = {}
    for it in a:
        hit = -1
        for j in range(len(left)):
            o = left[j]
            if o[0] != it[0] or o[1] != it[1] or len(o[2]) != len(it[2]):
                continue
            same = True
            for u, v in zip(o[2], it[2]):
                if abs(u - v) > tol:
                    same = False
                    break
            if same:
                hit = j
                break
        if hit >= 0:
            left.pop(hit)
        else:
            out.setdefault(it[0], [0, 0])[0] += 1
    for o in left:
        out.setdefault(o[0], [0, 0])[1] += 1
    return out


def layout_diff_text(diff):
    """{'walls': [2, 1]} -> 'walls +1 -2' (vs the level below: + = new here, - = gone here)."""
    parts = []
    for kind in ("walls", "doors", "windows", "rooms", "stairs", "columns", "lifts"):
        if kind in diff:
            gone, new = diff[kind]
            bits = []
            if new:
                bits.append(u"+%d" % new)
            if gone:
                bits.append(u"-%d" % gone)
            parts.append(u"%s %s" % (kind, u" ".join(bits)))
    return u", ".join(parts)


def layout_groups(doc, callout, levels, only_ids=None, progress=None):
    """READ-ONLY. height_groups(levels) with each run cut where the layout in `callout`'s area changes
    from one level to the next. `only_ids`: level ids that matter (runs not touching them are kept as
    they are, unread). Returns (groups, reasons {level id: 'walls +1 -2'}, seconds)."""
    import time as _t
    t0 = _t.time()
    rect = _crop_rect_mm(callout)
    docs = _layout_docs(doc)
    groups, reasons = [], {}
    runs = height_groups(levels)
    todo = 0
    for g in runs:
        if len(g) > 1:
            todo += len(g)
    k = 0
    for g in runs:
        touch = only_ids is None
        if not touch:
            for l in g:
                if l.Id.Value in only_ids:
                    touch = True
                    break
        if len(g) < 2 or not touch:
            groups.append(list(g))
            continue
        cur = [g[0]]
        prev = layout_items(doc, rect, g[0].ProjectElevation, docs)
        for l in g[1:]:
            k += 1
            if progress is not None:
                progress(k, todo, l.Name)
            items = layout_items(doc, rect, l.ProjectElevation, docs)
            diff = layout_diff(prev, items)
            if diff:
                groups.append(cur)
                cur = [l]
                reasons[l.Id.Value] = layout_diff_text(diff)
            else:
                cur.append(l)
            prev = items
        groups.append(cur)
    return groups, reasons, round(_t.time() - t0, 1)


def suggest_text(plan, reasons=None, secs=None, n_levels=None, lang="en"):
    """2026-11-17 (user): the levels the tool suggests drawing, as one summary:
    'Scanned 26 levels (HẦM 3 → MÁI) in 15 s. Suggested plans: 14' + newline +
    'HẦM 3 · … · TẦNG 5 (= TẦNG 5-17) · … · TẦNG 20 (layout differs) · …'.
    plan = [(level drawn, [first, last] or [], label)] (height_plan / layout_plan / 03 plan_reps);
    reasons = {level id: 'walls +1'} (layout_groups); a run split off by layout starts at its first level."""
    reasons = reasons or {}
    if not plan:
        return u""
    ends, parts = [], []
    for rep, span, lab in plan:
        ends.append(rep)
        ends.extend(span or [])
        bits = []
        if lab:
            bits.append(u"= %s" % lab)
        first = span[0] if span else rep
        if first.Id.Value in reasons:
            bits.append(T(lang, "sg_layout"))
        parts.append(rep.Name + (u" (%s)" % u", ".join(bits) if bits else u""))
    ends.sort(key=lambda l: l.ProjectElevation)
    head = T(lang, "sg_head", n_levels or len(plan), ends[0].Name, ends[-1].Name,
             T(lang, "sg_secs", secs) if secs and secs >= 1 else u"", len(plan))   # "in 0 s" said nothing
    return head + u"\n" + u" · ".join(parts)


def layout_plan(doc, callout, levels, own=None):
    """Like height_plan, with the runs also cut by layout: ([(level, span, label)], reasons, seconds)."""
    groups, reasons, secs = layout_groups(doc, callout, levels)
    out = []
    for g in groups:
        rep = g[0]
        if own is not None:
            for l in g:
                if l.Id == own.Id:
                    rep = l
        span = [g[0], g[-1]] if len(g) > 1 else []
        out.append((rep, span, group_label(g) if len(g) > 1 else u""))
    return out, reasons, secs


# ---------------------------------------------------------------------------
# Sections / elevations drawn in the drawing window (v1.12)
# ---------------------------------------------------------------------------
# Elevation marker slot -> where that elevation LOOKS (checked on P5 L4-L18, Revit 2027; Cần xác nhận lại
# on other versions: make_elevations() checks every view it makes against the wanted direction)
ELEV_INDEX = {"W": 0, "N": 1, "E": 2, "S": 3}


BAD_NAME_CHARS = u"\\:{}[]|;<>?`~"      # Revit refuses these in view names


def clean_view_name(name):
    """A view name Revit accepts: the forbidden characters become '-', spaces trimmed."""
    out = u"".join(u"-" if ch in BAD_NAME_CHARS else ch for ch in (name or u""))
    return out.strip() or u"-"


def levels_by_height(doc):
    """All levels, low to high."""
    return sorted(DB.FilteredElementCollector(doc).OfClass(DB.Level), key=lambda l: l.ProjectElevation)


def level_above(doc, level):
    """The next level up (None at the top)."""
    for lv in levels_by_height(doc):
        if lv.ProjectElevation > level.ProjectElevation + 1e-6:
            return lv
    return None


def level_by_name(doc, name):
    for lv in DB.FilteredElementCollector(doc).OfClass(DB.Level):
        if lv.Name == name:
            return lv
    return None


def extra_limits(doc, level, item, top_from=None):
    """(bottom z, top z) in feet (project coordinates) for a drawn item:
    bottom = bottom_level ("" = the callout's level) + bottom_mm,
    top = top_level ("" = the level above the callout's, else the callout's level + 3.5 m) + top_mm.
    v2.4 `top_from`: a run of levels -> "the level above" is the one above the run's highest level.
    Raises with a plain message when a level is missing or top <= bottom."""
    if top_from is not None:
        level_top = top_from
    else:
        level_top = level
    b_name = item.get("bottom_level") or u""
    t_name = item.get("top_level") or u""
    b_lv = level_by_name(doc, b_name) if b_name else level
    if b_lv is None:
        fail(u"level '%s' not found" % b_name)
    if t_name:
        t_lv = level_by_name(doc, t_name)
        if t_lv is None:
            fail(u"level '%s' not found" % t_name)
        t_z = t_lv.ProjectElevation
    else:
        t_lv = level_above(doc, level_top)
        t_z = t_lv.ProjectElevation if t_lv is not None else level_top.ProjectElevation + 3500.0 / FT
    z0 = b_lv.ProjectElevation + float(item.get("bottom_mm", DEFAULT_BOTTOM_MM)) / FT
    z1 = t_z + float(item.get("top_mm", DEFAULT_TOP_MM)) / FT
    if z1 <= z0 + 100.0 / FT:
        fail(u"top is not above bottom")
    return z0, z1


def list_section_types(doc):
    return sorted(type_name(t) for t in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType)
                  if t.ViewFamily == DB.ViewFamily.Section)


def list_elevation_types(doc):
    return sorted(type_name(t) for t in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType)
                  if t.ViewFamily == DB.ViewFamily.Elevation)


def vft_by_name(doc, family, name):
    """View type of `family` called `name`; the first of that family when name is '' or unknown."""
    first = None
    for t in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType):
        if t.ViewFamily != family:
            continue
        if type_name(t) == name:
            return t
        if first is None:
            first = t
    return first


def list_vertical_templates(doc):
    """Names of the templates a section or an elevation can use, sorted, as (for sections,
    for elevations). Revit files section AND elevation templates under one kind (P5: every one,
    '2.4 Mặt Cắt Chi tiết Thang Máy' included, reports ViewType Elevation), so both lists are the
    same; a template that doesn't suit the view is reported when the run applies it."""
    names = []
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        if v.IsTemplate and v.ViewType in (DB.ViewType.Section, DB.ViewType.Elevation, DB.ViewType.Detail):
            names.append(v.Name)
    names = sorted(set(names))
    return list(names), list(names)


def crop_corners_ft(view):
    """The 4 plan corners (x, y) of a plan view's crop box, model feet."""
    bb = view.CropBox
    t = bb.Transform
    out = []
    for x, y in ((bb.Min.X, bb.Min.Y), (bb.Max.X, bb.Min.Y), (bb.Max.X, bb.Max.Y), (bb.Min.X, bb.Max.Y)):
        p = t.OfPoint(DB.XYZ(x, y, bb.Min.Z))
        out.append((p.X, p.Y))
    return out


def depth_to_edge_ft(px, py, dx, dy, corners):
    """How far the crop reaches from (px, py) in direction (dx, dy) (feet, at least 0.5 m)."""
    d = max((cx - px) * dx + (cy - py) * dy for cx, cy in corners)
    return max(d, 500.0 / FT)


def set_vertical_extent(view, xs_model, z0, z1, depth_ft=None):
    """Crop a section / elevation: across = the model points `xs_model` [(x, y)] projected on the
    view's horizontal axis, up = z0 … z1 (feet), and the far clip `depth_ft` (None = keep)."""
    bb = view.CropBox
    t = bb.Transform
    inv = t.Inverse
    lx = [inv.OfPoint(DB.XYZ(x, y, z0)).X for x, y in xs_model]
    ly0 = inv.OfPoint(DB.XYZ(xs_model[0][0], xs_model[0][1], z0)).Y
    ly1 = inv.OfPoint(DB.XYZ(xs_model[0][0], xs_model[0][1], z1)).Y
    nb = DB.BoundingBoxXYZ()
    nb.Transform = t
    nb.Min = DB.XYZ(min(lx), min(ly0, ly1), bb.Min.Z)
    nb.Max = DB.XYZ(max(lx), max(ly0, ly1), bb.Max.Z)
    view.CropBox = nb
    view.CropBoxActive = True
    view.CropBoxVisible = True
    if depth_ft is not None:
        p = view.get_Parameter(DB.BuiltInParameter.VIEWER_BOUND_OFFSET_FAR)
        if p is not None and not p.IsReadOnly:
            p.Set(depth_ft)
        c = view.get_Parameter(DB.BuiltInParameter.VIEWER_BOUND_FAR_CLIPPING)
        if c is not None and not c.IsReadOnly and c.AsInteger() == 0:
            c.Set(2)          # 2 = clip without line (0 = no clip would ignore the depth)


def make_section(doc, vtype, item, z0, z1, corners):
    """A section along p1 -> p2 (model mm), looking to the LEFT of that direction, from z0 to z1,
    as deep as depth_mm (0 = to the callout's crop edge)."""
    x1, y1 = [float(v) / FT for v in item["p1"]]
    x2, y2 = [float(v) / FT for v in item["p2"]]
    a = DB.XYZ(x1, y1, 0)
    b = DB.XYZ(x2, y2, 0)
    w = (b - a).GetLength()
    if w < 300.0 / FT:
        fail(u"section line shorter than 300 mm")
    d = (b - a).Normalize()
    up = DB.XYZ.BasisZ
    look = up.CrossProduct(d)                 # left of p1 -> p2
    mid = (a + b) * 0.5
    depth = float(item.get("depth_mm") or 0) / FT or depth_to_edge_ft(mid.X, mid.Y, look.X, look.Y, corners)
    # Box convention measured on Revit 2027 (2026-10-28, probe of 3 boxes): with BasisX = -d,
    # BasisZ = (-d) x up = `look` and Z from 0 to depth, the view looks along `look`, cuts at
    # the drawn line and clips at `depth`; its right-hand side is the viewer's right (not mirrored).
    tr = DB.Transform.Identity
    tr.Origin = DB.XYZ(mid.X, mid.Y, 0)
    tr.BasisX = d.Negate()
    tr.BasisY = up
    tr.BasisZ = d.Negate().CrossProduct(up)   # = look
    box = DB.BoundingBoxXYZ()
    box.Transform = tr
    box.Min = DB.XYZ(-w / 2.0, z0, 0)
    box.Max = DB.XYZ(w / 2.0, z1, depth)
    v = DB.ViewSection.CreateSection(doc, vtype.Id, box)
    return v, (look.X, look.Y)


def make_elevations(doc, vtype, plan, item, z0, z1, corners, scale):
    """One elevation marker at item['p'] (model mm) on `plan`, one view per direction in
    item['dirs'] ('N' up the plan, 'E', 'S', 'W'). Across = the callout's crop, depth = depth_mm or
    to the crop edge. Returns [(dir, view, ok)] where ok = the view really looks that way."""
    px, py = [float(v) / FT for v in item["p"]]
    z = plan.GenLevel.ProjectElevation if plan.GenLevel is not None else z0
    mk = DB.ElevationMarker.CreateElevationMarker(doc, vtype.Id, DB.XYZ(px, py, z), int(scale or 50))
    out = []
    for key in item.get("dirs") or []:
        if key not in DIRS or not mk.IsAvailableIndex(ELEV_INDEX[key]):
            continue
        v = mk.CreateElevation(doc, plan.Id, ELEV_INDEX[key])
        dx, dy = DIRS[key]
        vd = v.ViewDirection                  # towards the viewer
        ok = abs(-vd.X - dx) < 1e-3 and abs(-vd.Y - dy) < 1e-3
        depth = float(item.get("depth_mm") or 0) / FT or depth_to_edge_ft(px, py, dx, dy, corners)
        set_vertical_extent(v, corners, z0, z1, depth)
        out.append((key, v, ok))
    return out


# ---------------------------------------------------------------------------
# Main entry
# ---------------------------------------------------------------------------
def run(doc, uidoc, inputs=None, cache=None):
    """Make the views and the sheet. inputs: see DEFAULTS (sheet_number required).
    cache: a dict kept by the caller for one batch (lookups that don't change between sheets).
    Returns {"source_callout", "sheet", "sheet_id", "views_created": [...], "notes": [...],
    "important": [...] (notes worth showing right away), "timing_s": [...]}."""
    cache = {} if cache is None else cache

    def cached(key, make):
        if key not in cache:
            cache[key] = make()
        return cache[key]

    import time as _time
    _t0 = _time.time()
    timing = []     # (phase, seconds) to find slow steps

    def mark(phase):
        timing.append((phase, round(_time.time() - _t0, 3)))

    cfg = dict(DEFAULTS)
    cfg.update(inputs or {})
    lang = cfg.get("lang") or "en"
    log = []        # all notes for the user
    important = []  # the ones to show in the closing message
    created = []    # one row per new view

    quiet = set()           # v2.13: notes of the old grid layout, not printed when cells are used

    layout_bad = []     # v2.16: the layout did not fit (overlap / outside / cells full), for callers that retry

    def note(key, *args, **kw):
        if key in ("n_overlap", "n_outside", "n_cells_full"):
            layout_bad.append(key)
        if key in quiet:
            return
        text = T(lang, key, *args)
        log.append(text)
        if kw.get("important"):
            important.append(text)

    def err(key, *args):
        fail(T(lang, key, *args))

    def set_view_type(v, name):
        """Give view v the floor / ceiling plan view type `name` (before its template)."""
        if not name:
            return
        kind = "ceiling" if v.ViewType == DB.ViewType.CeilingPlan else "plan"
        vt = cached(("vtype", kind, name), lambda: view_family_type(doc, kind, name))
        if vt is None:
            note("n_vtype_nf", v.Name, name, important=True)
        elif v.GetTypeId() != vt.Id:
            try:
                v.ChangeTypeId(vt.Id)
            except Exception:
                note("n_vtype_bad", v.Name, name, important=True)

    def unique_name(name, taken):
        n, k = name, 2
        while n in taken:
            n = u"%s (%d)" % (name, k)
            k += 1
        if n != name:
            note("n_name_used", name, n)
        taken.add(n)
        return n

    def parse_recipe(raw):
        rows = []
        for r in raw or []:
            if isinstance(r, dict):
                rows.append((r.get("suffix", ""), r.get("template", "") or "", r.get("kind", "") or "",
                             r.get("view_type", "") or ""))
            else:
                r = list(r) + ["", "", ""]
                rows.append((r[0], r[1] or "", r[2] or "", r[3] or ""))
        n = int(cfg["count"] or 0)
        if n:
            if n > len(rows):
                err("e_count", n, len(rows))
            rows = rows[:n]
        if not rows:
            err("e_recipe")
        return rows

    def ceiling_parent(src):
        plans = [v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan)
                 if not v.IsTemplate and v.ViewType == DB.ViewType.CeilingPlan and not v.IsCallout]
        if cfg["rcp_parent"]:
            m = [v for v in plans if v.Name == cfg["rcp_parent"]]
            return m[0] if m else None
        lvl = src.GenLevel
        m = [v for v in plans if v.GenLevel is not None and lvl is not None and v.GenLevel.Id == lvl.Id]
        m.sort(key=lambda v: v.Name)
        return m[0] if m else None

    def host_plan(kind, level, like):
        """v2.7: the tool's host plan of `kind` on `level` (inside the transaction): reused when a plan
        of that name, kind and level exists, else made from `like` (its view type and template)."""
        new = (cfg.get("host_ceiling") if kind == "ceiling" else cfg.get("host_floor")) == "new"
        name = host_plan_name(like, level, kind, new)
        vt = DB.ViewType.CeilingPlan if kind == "ceiling" else DB.ViewType.FloorPlan
        for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
            try:
                if not v.IsTemplate and not v.IsCallout and v.ViewType == vt and v.Name == name and \
                        v.GenLevel is not None and v.GenLevel.Id == level.Id:
                    return v
            except Exception:
                continue
        fam = DB.ViewFamily.CeilingPlan if kind == "ceiling" else DB.ViewFamily.FloorPlan
        tid = like.GetTypeId() if like is not None else None
        if tid is None:
            for t in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType):
                if t.ViewFamily == fam:
                    tid = t.Id
                    break
        if tid is None:
            return None
        v = DB.ViewPlan.Create(doc, tid, level.Id)
        try:
            v.Name = name               # a ceiling plan may share a floor plan's name ("TẦNG 7" is both)
        except Exception:
            v.Name = unique_name(name, taken_names)
        taken_names.add(v.Name)
        if like is not None and like.ViewTemplateId != DB.ElementId.InvalidElementId:
            try:
                if v.IsValidViewTemplate(like.ViewTemplateId):
                    v.ViewTemplateId = like.ViewTemplateId
            except Exception:
                pass
        doc.Regenerate()
        note("n_host_made", T(lang, "k_ceiling" if kind == "ceiling" else "k_floor"), v.Name, level.Name,
             important=True)
        hosts_made.append(v.Name)
        return v

    hosts_made = []

    def make_ceiling_callout(src):
        lvl = src.GenLevel
        if cfg.get("host_ceiling") == "new" and lvl is not None:
            parent = host_plan("ceiling", lvl, nearest_plan(doc, lvl, "ceiling"))
        else:
            parent = ceiling_parent(src)
            if parent is None and lvl is not None and not cfg["rcp_parent"]:
                parent = host_plan("ceiling", lvl, nearest_plan(doc, lvl, "ceiling"))   # v2.7: none yet
        if parent is None:
            return None, T(lang, "n_no_rcp", src.GenLevel.Name if src.GenLevel else "?")
        p1, p2 = crop_rect_model(src)
        v = DB.ViewSection.CreateCallout(doc, parent.Id, parent.GetTypeId(), p1, p2)
        # 2026-11-17 (user, G19 ACD.04.00): the ceiling plan takes the floor plan's real border, not only its
        # rectangle (a notched lift-core callout showed an extra corner on the ceiling plan)
        doc.Regenerate()
        if copy_crop_shape(src, v) == "failed":
            note("n_rcp_shape", src.Name, important=True)
        note("n_rcp_made", parent.Name)
        return v, None

    def crop_paper_mm(view):
        # Crop region on paper (mm) in the same frame as view.Outline (view coords / scale).
        # Bubbles / section heads outside the crop are NOT included, so the layout
        # doesn't move when a template later hides or shows them.
        bb = view.CropBox
        s = float(view.Scale)
        return [bb.Min.X * FT / s, bb.Min.Y * FT / s, bb.Max.X * FT / s, bb.Max.Y * FT / s]

    outline_cache = {}

    def outline_mm(view):
        # View.Outline makes Revit draw the view (about 0.16 s each), so read it once per view
        key = view.Id.Value
        if key not in outline_cache:
            o = view.Outline
            outline_cache[key] = [o.Min.U * FT, o.Min.V * FT, o.Max.U * FT, o.Max.V * FT]
        return outline_cache[key]

    def grid_layout(sizes, ext, L, B, R, T_, gap, title_h, annot, cols_hint=None):
        return grid_layout_mm(sizes, ext, L, B, R, T_, gap, title_h, annot, note, cols_hint)

    # --- side column helpers (location plan / schedule) ---------------------
    def fresh_outline_mm(view):
        o = view.Outline
        return [o.Min.U * FT, o.Min.V * FT, o.Max.U * FT, o.Max.V * FT]

    def make_location(src, parent, base, taken):
        """A plain copy of the callout's parent plan (no detailing: the parent's other callouts
        and tags don't come along), named '<base> - VỊ TRÍ', with the chosen template or none."""
        if parent is None:
            parent = doc.GetElement(src.GetCalloutParentId())
        if parent is None or not isinstance(parent, DB.View) or not parent.CanViewBeDuplicated(DB.ViewDuplicateOption.Duplicate):
            note("n_loc_parent", src.Name, important=True)
            return None
        v = doc.GetElement(parent.Duplicate(DB.ViewDuplicateOption.Duplicate))
        v.Name = unique_name(u"%s - %s" % (base, cfg["location_suffix"]), taken)
        set_view_type(v, cfg.get("location_view_type"))      # e.g. "MBvitrimc"
        if loc_tpl is not None:
            if v.IsValidViewTemplate(loc_tpl.Id):
                v.ViewTemplateId = loc_tpl.Id
            else:
                note("n_tpl_bad", v.Name, loc_tpl.Name, important=True)
                v.ViewTemplateId = DB.ElementId.InvalidElementId
        else:
            v.ViewTemplateId = DB.ElementId.InvalidElementId    # "(none)": scale is fitted below
        # A plan without a crop shows the whole model (links, far-off markers), and some plans
        # carry a huge crop: then the copy is cropped to the grid lines (+3 %) and the callout,
        # with the crop border hidden (location_model_rect).
        rect, recrop = location_model_rect(doc, v, src, cached("grids", lambda: grid_rect(doc)))
        if recrop and rect is not None:
            bb = v.CropBox
            inv = bb.Transform.Inverse
            pa = inv.OfPoint(DB.XYZ(rect[0], rect[1], 0))
            pb = inv.OfPoint(DB.XYZ(rect[2], rect[3], 0))
            nb = DB.BoundingBoxXYZ()
            nb.Transform = bb.Transform
            nb.Min = DB.XYZ(min(pa.X, pb.X), min(pa.Y, pb.Y), bb.Min.Z)
            nb.Max = DB.XYZ(max(pa.X, pb.X), max(pa.Y, pb.Y), bb.Max.Z)
            v.CropBox = nb
            v.CropBoxActive = True
            v.CropBoxVisible = False
            note("n_loc_crop", v.Name)
        return v

    def fit_location(v, col_w, max_h):
        """Smallest scale from LOCATION_SCALES at which the plan fits col_w x max_h mm on paper.
        A template that sets the scale wins (reported). The scale found is remembered in the
        batch cache for plans of the same size / template / space, so the next sheets of the
        same floor start there and skip one full drawing of the plan."""
        bb = v.CropBox
        key = ("loc_scale", round(bb.Max.X - bb.Min.X, 1), round(bb.Max.Y - bb.Min.Y, 1),
               v.CropBoxActive, v.ViewTemplateId.Value, int(col_w), int(max_h))
        k = cache.get(key)
        if k is None:
            s1 = float(v.Scale)
            ol = fresh_outline_mm(v)
            ow, oh = ol[2] - ol[0], ol[3] - ol[1]
            if v.CropBoxActive:
                mw, mh = (bb.Max.X - bb.Min.X) * FT, (bb.Max.Y - bb.Min.Y) * FT   # model mm
                ex_w, ex_h = max(0.0, ow - mw / s1), max(0.0, oh - mh / s1)     # bubbles etc. (paper)
            else:
                mw, mh, ex_w, ex_h = ow * s1, oh * s1, 0.0, 0.0
            k = pick_location_scale(mw, mh, col_w, max_h, ex_w, ex_h)
        fits = False
        while True:
            s = LOCATION_SCALES[k]
            try:
                v.Scale = s
            except Exception:
                pass
            doc.Regenerate()
            if v.Scale != s:                                  # the template sets the scale
                tpl = doc.GetElement(v.ViewTemplateId)
                note("n_loc_tpl_scale", v.Name, v.Scale, tpl.Name if tpl is not None else u"?", important=True)
                o = fresh_outline_mm(v)
                fits = o[2] - o[0] <= col_w + 0.5 and o[3] - o[1] <= max_h + 0.5
                break
            o = fresh_outline_mm(v)
            fits = o[2] - o[0] <= col_w + 0.5 and o[3] - o[1] <= max_h + 0.5
            if fits or k >= len(LOCATION_SCALES) - 1:
                break
            k += 1
        cache[key] = k
        if not fits:
            note("n_loc_big", v.Name, v.Scale, int(col_w), int(max_h), important=True)
        note("n_loc_made", v.Name, v.Scale)
        return o          # reused for placing (drawing a whole-floor plan again costs seconds)

    def mark_callout(v, callout, label):
        """Red dashed rectangle on the callout's crop + a text with a leader, in view v."""
        s = float(v.Scale)
        bb = callout.CropBox
        t = bb.Transform
        z = v.GenLevel.Elevation if v.GenLevel is not None else 0.0
        pts = []
        for x, y in ((bb.Min.X, bb.Min.Y), (bb.Max.X, bb.Min.Y), (bb.Max.X, bb.Max.Y), (bb.Min.X, bb.Max.Y)):
            p = t.OfPoint(DB.XYZ(x, y, bb.Min.Z))
            pts.append(DB.XYZ(p.X, p.Y, z))
        ogs = DB.OverrideGraphicSettings()
        ogs.SetProjectionLineColor(DB.Color(255, 0, 0))
        ogs_line = DB.OverrideGraphicSettings()
        ogs_line.SetProjectionLineColor(DB.Color(255, 0, 0))
        ogs_line.SetProjectionLinePatternId(cached("dash", lambda: dash_pattern_id(doc)))
        for i in range(4):
            dc = doc.Create.NewDetailCurve(v, DB.Line.CreateBound(pts[i], pts[(i + 1) % 4]))
            v.SetElementOverrides(dc.Id, ogs_line)
        # label: towards the middle of the location plan so it stays inside its crop
        xs, ys = [p.X for p in pts], [p.Y for p in pts]
        rx, ry = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
        if v.CropBoxActive:
            cb = v.CropBox
            cc = cb.Transform.OfPoint(DB.XYZ((cb.Min.X + cb.Max.X) / 2.0, (cb.Min.Y + cb.Max.Y) / 2.0, 0))
            cx, cy = cc.X, cc.Y
        else:
            cx, cy = rx + 1.0, ry + 1.0
        sx = 1.0 if cx >= rx else -1.0
        sy = 1.0 if cy >= ry else -1.0
        attach = DB.XYZ(rx + sx * 0.25 * (max(xs) - min(xs)), max(ys) if sy > 0 else min(ys), z)
        k = s / FT                                   # paper mm -> model feet
        pos = DB.XYZ(attach.X + sx * 20.0 * k, attach.Y + sy * 15.0 * k + (4.0 * k if sy > 0 else 0.0), z)
        opts = DB.TextNoteOptions(text_type.Id)
        opts.HorizontalAlignment = DB.HorizontalTextAlignment.Left if sx > 0 else DB.HorizontalTextAlignment.Right
        tn = DB.TextNote.Create(doc, v.Id, pos, label, opts)
        ld = tn.AddLeader(DB.TextNoteLeaderTypes.TNLT_STRAIGHT_L if sx > 0 else DB.TextNoteLeaderTypes.TNLT_STRAIGHT_R)
        ld.End = attach
        v.SetElementOverrides(tn.Id, ogs)

    def mark_plan():
        """(style, fill type, line style, label) for the keyplan mark, or None (no mark: noted why)."""
        style = cfg.get("mark") or "auto"
        if style == "auto":
            style = "fill" if is_apartment(src.Name) else "line"
        if style == "none":
            return None
        if kp_info is None or not kp_info.get("ready"):
            note("n_kp_old", kp_view.Name, important=True)
            return None
        if kp_info.get("source") == "dwg":
            note("n_kp_dwg", kp_view.Name, important=True)
            return None
        fill_t = None
        if style == "fill":
            names = list_fill_types(doc)
            want = cfg.get("mark_fill") or (names[0] if names else u"")
            fill_t = fill_type_by_name(doc, want) if want else None
            if fill_t is None:
                note("n_mark_fill_nf", want or u"?", important=True)
                style = "line"
        line_s = None
        lnames = list_line_styles(doc)
        lwant = cfg.get("mark_line") or (lnames[0] if lnames else u"")
        if lwant:
            line_s = line_style_by_name(doc, lwant)
            if line_s is None:
                note("n_mark_line_nf", lwant, important=True)
        lab = mark_label_for(src.Name) if cfg.get("mark_label", True) else u""
        return style, fill_t, line_s, lab

    def mark_targets(lab):
        """[(callout, label)] to mark on the keyplan: the sheet's callout; with same_level (v2.15, technical
        rooms: user 2026-11-13) every row's callout, each with its own label."""
        if cfg.get("same_level") and len(level_srcs) > 1:
            out = []
            for t in level_srcs:
                out.append((t, mark_label_for(t.Name) if cfg.get("mark_label", True) else u""))
            return out
        return [(src, lab)]

    def keyplan_copy_with_fill(plan):
        """Filled mark (v2.1): Revit allows no filled region on a sheet, so this sheet gets its own copy
        of the keyplan legend with the area filled inside it (user 2026-10-29). Returns the copy."""
        style, fill_t, line_s, lab = plan
        nv = doc.GetElement(kp_view.Duplicate(DB.ViewDuplicateOption.WithDetailing))
        nv.Name = unique_name(u"%s - %s" % (kp_view.Name, mark_label_for(src.Name)), taken_names)
        gx, gy = kp_info["origin"]
        done = []
        for t, lab_t in mark_targets(lab):
            pts = [DB.XYZ((p.X * FT - gx) / FT, (p.Y * FT - gy) / FT, 0)
                   for p in callout_outline_ft(t, rect=(cfg.get("mark_shape") == "rect"))]
            done.extend(draw_mark(doc, nv, pts, "fill", fill_t, line_s, lab_t, text_type,
                                  paper_k=float(nv.Scale)))
        try:
            import av_keyplan
            av_keyplan.set_origin(nv, (gx, gy), {"source": kp_info.get("source"), "link": kp_info.get("link"),
                                                 "level": kp_info.get("level")}, copy_of=kp_view.Name)
        except Exception:
            pass
        note("n_mark_copy", nv.Name, u", ".join(done))
        return nv

    def put_keyplan_mark(place, plan):
        """Outline mark on the SHEET over the shared keyplan legend placed with its box centre at `place`."""
        style, fill_t, line_s, lab = plan
        try:
            f = keyplan_to_sheet(kp_view, kp_info, place[0], place[1])
            st = DB.SubTransaction(doc)
            st.Start()
            try:
                done = []
                for t, lab_t in mark_targets(lab):
                    pts = [f(p) for p in callout_outline_ft(t, rect=(cfg.get("mark_shape") == "rect"))]
                    done.extend(draw_mark(doc, sh, pts, "line", None, line_s, lab_t, text_type))
                st.Commit()
            except Exception:
                st.RollBack()
                raise
            note("n_mark_done", kp_view.Name, u", ".join(done))
        except Exception as e:
            note("n_mark_fail", kp_view.Name, u"%s" % e, important=True)

    def sched_bbox_mm(inst, sheet):
        b = inst.get_BoundingBox(sheet)
        return [b.Min.X * FT, b.Min.Y * FT, b.Max.X * FT, b.Max.Y * FT]

    def make_extras(ev, src, base, taken, top_from=None):
        """Sections / elevations drawn in the drawing window, for this sheet's callout `src`.
        v2.4 `top_from`: the highest level of a run (the cut goes up to the level above it).
        A drawn item that can't be made is reported and skipped; the others go on."""
        level = src.GenLevel
        corners = crop_corners_ft(src)
        e_scale = int(ev.get("scale") or 0) or scale
        out = []

        def view_type(family, item_name, sheet_name):
            """The drawn view's own type, else the type set for all drawn views of the sheet."""
            want = item_name or sheet_name or u""
            t = cached(("vft", int(family), want), lambda: vft_by_name(doc, family, want))
            if t is not None and want and type_name(t) != want:
                note("n_extra_vtype_nf", want, type_name(t), important=True)
            return t

        def finish(v, label, tname, made):
            v.Name = unique_name(clean_view_name(u"%s%s%s" % (base, EXTRA_SEP, label)), taken)
            tpl = templates.get(tname) if tname else None
            if tpl is not None:
                if v.IsValidViewTemplate(tpl.Id):
                    v.ViewTemplateId = tpl.Id
                else:
                    note("n_tpl_bad", v.Name, tname, important=True)
                    tpl = None
            if tpl is None and v.ViewTemplateId != DB.ElementId.InvalidElementId:
                v.ViewTemplateId = DB.ElementId.InvalidElementId    # "(none)": the scale below applies
            if e_scale:
                try:
                    v.Scale = e_scale
                except Exception:
                    pass
            made.append((v, tname or "(none - add later)"))

        for item in ev.get("items") or []:
            kind = item.get("kind")
            word = T(lang, "dw_sec" if kind == "section" else "dw_elev")
            # each drawn item in its own sub-transaction: if anything in it fails (after a view or
            # an elevation marker already exists), ALL of that item is undone, nothing is left over
            st = DB.SubTransaction(doc)
            st.Start()
            made = []
            try:
                if level is None:
                    fail(u"the callout has no level")
                if kind not in ("section", "elevation"):
                    fail(u"unknown kind '%s'" % kind)
                z0, z1 = extra_limits(doc, level, item, top_from)
                if kind == "section":
                    s_type = view_type(DB.ViewFamily.Section, item.get("view_type"), ev.get("section_type"))
                    if s_type is None:
                        fail(u"no section view type in the model")
                    v, _ = make_section(doc, s_type, item, z0, z1, corners)
                    finish(v, u"%s %s" % (SECTION_WORD, item.get("name") or u"?"), ev.get("section_template") or u"", made)
                else:
                    e_type = view_type(DB.ViewFamily.Elevation, item.get("view_type"), ev.get("elevation_type"))
                    if e_type is None:
                        fail(u"no elevation view type in the model")
                    if not item.get("dirs"):
                        fail(u"no direction ticked")
                    names = item.get("names") or {}
                    for key, v, ok in make_elevations(doc, e_type, src, item, z0, z1, corners, e_scale):
                        if not ok:
                            note("n_extra_dir", key, important=True)
                        finish(v, u"%s %s" % (ELEVATION_WORD, names.get(key) or key),
                               ev.get("elevation_template") or u"", made)
                st.Commit()
                out.extend(made)
                note("n_extra_item", word, int(round(z0 * FT)), int(round(z1 * FT)))
            except Exception as e:
                if st.HasStarted() and not st.HasEnded():
                    st.RollBack()
                note("n_extra_fail", word, item.get("name") or u"", u"%s" % e, important=True)
        if not out:
            note("n_extra_none", important=True)
        return out

    # -----------------------------------------------------------------------
    # Lookups (read-only) before the transaction
    # -----------------------------------------------------------------------
    views = all_views(doc)
    copy_from = host = None

    def copy_parts(copy_id, host_id, level_id=None):
        """(callout to copy, plan to hold the copy), checked; stops with a message otherwise.
        v2.7: no host_id but a level_id -> NewHost(level): the plan is made in the transaction."""
        cf = doc.GetElement(eid(copy_id))
        if cf is None or not isinstance(cf, DB.View) or not cf.IsCallout:
            err("e_copy_nf", copy_id)
        if not host_id and level_id:
            lv = doc.GetElement(eid(level_id))
            if lv is None or not isinstance(lv, DB.Level):
                err("e_host")
            return cf, NewHost(lv)
        h = doc.GetElement(eid(host_id)) if host_id else None
        if h is None or not isinstance(h, DB.ViewPlan) or h.ViewType != DB.ViewType.FloorPlan:
            err("e_host")
        who = owned_by_other(doc, h.Id)
        if who:
            err("e_owned", h.Name, who)
        return cf, h

    # several levels on one sheet (v1.13): "levels" = one entry per level, low to high:
    # {"callout_id": id} (an existing callout) or {"copy_from_id": id, "host_plan_id": id}
    # (a new callout with the same crop on that level's plan). Every entry gets the recipe views.
    multi = list(cfg.get("levels") or [])
    sources = []        # [(callout or None, callout to copy or None, host plan or None)]
    if multi:
        seen_lv = set()
        for lv_in in multi:
            if lv_in.get("copy_from_id"):
                cf, h = copy_parts(lv_in["copy_from_id"], lv_in.get("host_plan_id"), lv_in.get("level_id"))
                s_ = None
                lvl = h.GenLevel
            else:
                s_ = doc.GetElement(eid(lv_in.get("callout_id") or 0))
                if s_ is None or not isinstance(s_, DB.View) or not s_.IsCallout:
                    err("e_callout_id", lv_in.get("callout_id"))
                cf = h = None
                lvl = s_.GenLevel
            key = lvl.Id.Value if lvl is not None else None
            if key is not None and key in seen_lv and not cfg.get("same_level"):
                err("e_level_twice", lvl.Name)
            seen_lv.add(key)
            sources.append((s_, cf, h))
        src, copy_from, host = sources[0]
    elif cfg.get("copy_from_id"):
        # "same callout on another level": a new callout with the same crop is made on host_plan
        copy_from, host = copy_parts(cfg["copy_from_id"], cfg.get("host_plan_id"), cfg.get("level_id"))
        src = None
    elif cfg.get("callout_id"):
        src = doc.GetElement(eid(cfg["callout_id"]))
        if src is None or not isinstance(src, DB.View) or not src.IsCallout:
            err("e_callout_id", cfg["callout_id"])
    elif cfg["callout"]:
        m = [v for v in views if v.Name == cfg["callout"]]
        if not m:
            err("e_callout_name", cfg["callout"])
        src = m[0]
    else:
        src = callout_from_context(doc, uidoc)
        if src is None:
            err("e_select")
    recipe = parse_recipe(cfg["recipe"])
    ex_sheet = None         # existing sheet (v2.1)
    ex_tb_origin = (0.0, 0.0)
    if cfg.get("sheet_id"):
        ex_sheet = doc.GetElement(eid(cfg["sheet_id"]))
        if not isinstance(ex_sheet, DB.ViewSheet) or ex_sheet.IsPlaceholder:
            err("e_sheet_gone", cfg["sheet_id"])
        ex_tb, ex_tb_origin = sheet_titleblock(doc, ex_sheet)
        if ex_tb is None:
            err("e_sheet_no_tb", ex_sheet.SheetNumber)
        cfg["titleblock_id"] = int(ex_tb.Id.Value)
        cfg["sheet_number"] = ex_sheet.SheetNumber
        cfg["sheet_name"] = ex_sheet.Name
    if not cfg["sheet_number"]:
        err("e_sheet_number")

    # lookups that don't change between the sheets of a batch go through `cached`
    templates = cached("templates", lambda: template_map(doc))
    missing = [row[1] for row in recipe if row[1] and row[1] not in templates]
    if missing:
        err("e_tpl", u", ".join(missing))

    tb_type = cached(("tb", cfg.get("titleblock_id"), cfg.get("titleblock")), lambda: find_titleblock(doc, cfg))
    if tb_type is None:
        err("e_tb", cfg.get("titleblock") or cfg.get("titleblock_id"))
    area = cfg.get("area_mm")
    if not area:
        area = titleblock_area(doc, tb_type)       # outside the transaction (opens the family)
    if not area:
        area = DEFAULT_AREA
        note("n_area_default", titleblock_label(tb_type), important=True)

    vp_type = None
    if cfg["viewport_type"]:
        vp_type = cached(("vp", cfg["viewport_type"]), lambda: viewport_type_by_name(doc, cfg["viewport_type"]))
        if vp_type is None:
            note("n_vp_type", cfg["viewport_type"], important=True)

    pattern_id = None
    if cfg.get("crop_pattern"):
        pattern_id = cached(("pat", cfg["crop_pattern"]), lambda: line_pattern_id(doc, cfg["crop_pattern"]))
        if pattern_id is None:
            note("n_pattern_nf", cfg["crop_pattern"], important=True)

    # side column (location plan / legend / schedule), same on every sheet
    want_loc = bool(cfg.get("location"))
    ex = None
    if ex_sheet is not None:
        ex = sheet_contents(doc, ex_sheet, cfg["title_mm"])
        note("n_existing_sheet", ex_sheet.SheetNumber, ex_sheet.Name, len(ex["boxes"]))
        if want_loc and ex["location"]:
            note("n_skip_on_sheet", T(lang, "loc_on"), important=True)
            want_loc = False
        if ex["legend"] and (cfg.get("legend") or cfg.get("legends")):
            note("n_skip_on_sheet", T(lang, "legend").rstrip(u":"), important=True)
            cfg["legend"], cfg["legends"] = "", []
        if ex["schedule"] and (cfg.get("schedule") or cfg.get("schedules")):
            note("n_skip_on_sheet", T(lang, "schedule").rstrip(u":"), important=True)
            cfg["schedule"], cfg["schedules"] = "", []
    kp_view, kp_info = None, None       # keyplan legend as the location (v2.1)
    if want_loc and cfg.get("location_kind") == "keyplan":
        want_loc = False                # no plan copy
        kp_view = legend_by_name(doc, cfg.get("keyplan") or u"")
        if kp_view is None:
            note("n_kp_nf", cfg.get("keyplan") or u"?", important=True)
        else:
            kp_info = keyplan_info(doc, kp_view)
    loc_tpl = None
    text_type = None
    if want_loc or kp_view is not None:
        if cfg.get("location_template"):
            loc_tpl = templates.get(cfg["location_template"])
            if loc_tpl is None:
                err("e_tpl", cfg["location_template"])
        if cfg.get("location_text_type"):
            text_type = cached(("txt", cfg["location_text_type"]),
                               lambda: text_type_by_name(doc, cfg["location_text_type"]))
            if text_type is None:
                note("n_text_type_nf", cfg["location_text_type"], important=True)
        if text_type is None:
            text_type = doc.GetElement(doc.GetDefaultElementTypeId(DB.ElementTypeGroup.TextNoteType))
    def name_list(single, many):
        out = list(cfg.get(many) or [])
        if cfg.get(single) and cfg[single] not in out:
            out.insert(0, cfg[single])
        return [n for n in out if n]
    # legends / schedules keep their list position (it is their key in a saved layout)
    legends = []        # [(index, legend view)]
    for i, n in enumerate(name_list("legend", "legends")):
        lv = cached(("legend", n), lambda: legend_by_name(doc, n))
        if lv is None:
            note("n_legend_nf", n, important=True)
        else:
            legends.append((i, lv))
    schedules = []      # [(index, schedule)]
    for i, n in enumerate(name_list("schedule", "schedules")):
        sv = cached(("sched", n), lambda: schedule_by_name(doc, n))
        if sv is None:
            note("n_sched_nf", n, important=True)
        else:
            schedules.append((i, sv))
    layout = cfg.get("layout") or None      # saved positions (mm from the area's lower-left corner)

    if ex_sheet is None and sheet_number_exists(doc, cfg["sheet_number"]):
        err("e_sheet_exists", cfg["sheet_number"])
    # v2.4: sections / elevations on their own sheet (new sheets only)
    x_sheet = cfg.get("extra_sheet") or None
    if x_sheet:
        if ex_sheet is not None:
            err("e_xsheet_existing")
        if not x_sheet.get("sheet_number"):
            err("e_sheet_number")
        if x_sheet["sheet_number"] == cfg["sheet_number"] or sheet_number_exists(doc, x_sheet["sheet_number"]):
            err("e_sheet_exists", x_sheet["sheet_number"])

    taken_names = set(v.Name for v in views)
    if not sources:
        sources = [(src, copy_from, host)]
    new_names = []      # name of each new callout (None for an existing one)
    for s_, cf, h in sources:
        lab_ = (cfg.get("level_labels") or {}).get(u"%d" % int(h.GenLevel.Id.Value)) \
            if (cf is not None and h.GenLevel is not None) else None        # v2.12 'TẦNG 4-19'
        new_names.append(unique_name(callout_name_for_level(cf, h.GenLevel, lab_), taken_names)
                         if cf is not None else None)
    if copy_from is not None:
        new_callout_name = new_names[0]
        base = cfg["name_base"] or new_callout_name
    else:
        base = cfg["name_base"] or src.Name
    mode = {"detailing": DB.ViewDuplicateOption.WithDetailing,
            "dependent": DB.ViewDuplicateOption.AsDependent,
            "plain": DB.ViewDuplicateOption.Duplicate}[cfg["duplicate_mode"]]
    scale = int(cfg["scale"] or 0)

    L, B, R, T_ = [float(x) for x in area]
    mg = float(cfg["margin_mm"])
    L, B, R, T_ = L + mg, B + mg, R - mg, T_ - mg
    gap = float(cfg["gap_mm"])
    ex_boxes = []           # (name, [x0, y0, x1, y1] mm on the sheet) already on an existing sheet
    if ex is not None:
        ex_boxes = [(n, b) for n, k, b in ex["boxes"]]
        ox0, oy0 = ex_tb_origin
        occ = [[b[0] - ox0, b[1] - oy0, b[2] - ox0, b[3] - oy0] for n, b in ex_boxes]
        fr = free_rect_mm(L, B, R, T_, occ, gap)
        if fr is None or (fr[2] - fr[0]) < 40.0 or (fr[3] - fr[1]) < 40.0:
            note("n_sheet_full", important=True)
        else:
            L, B, R, T_ = fr
            note("n_free_area", int(R - L), int(T_ - B))
    title_h = float(cfg["title_mm"])
    annot = float(cfg["annot_mm"])
    # 2026-11-11 annotation margin around each PLAN view (sections / side items keep their outline)
    a_margin = margin_value(cfg.get("annot_margin_mm"))
    annot_v = max(annot, a_margin) if a_margin is not None else annot
    fit_info = {"margin_mm": a_margin, "fits": None, "short_mm": None}
    tpl_copies = {}      # 2026-11-11: name -> template copy at the sheet's scale (tpl_scale_copy)

    def make_recipe_views(src, base, k0):
        """The recipe's views of one callout (inside the transaction): copy -> name -> view type ->
        template / scale -> crop border. Returns ([(view, template name)], [layout key k0 + row])."""
        made, keys = [], []
        # v2.16: an angled callout (diagonal crop shape, view not turned) -> its sheet views are turned square
        turn = angled_turn(src) if cfg.get("square_angled", True) else None
        for ri, (suffix, tname, kind, vtname) in enumerate(recipe):   # tpl_copies: run-wide, below
            tpl = templates.get(tname) if tname else None
            if not kind:
                kind = "ceiling" if (tpl is not None and tpl.ViewType == DB.ViewType.CeilingPlan) else "plan"
            name = unique_name(u"%s - %s" % (base, suffix), taken_names)
            if kind == "ceiling" and src.ViewType != DB.ViewType.CeilingPlan:
                v, why = make_ceiling_callout(src)
                if v is None:
                    note("n_skipped", suffix, why, important=True)
                    continue
            else:
                if not src.CanViewBeDuplicated(mode):
                    note("n_skipped", suffix, T(lang, "n_cant_dup"), important=True)
                    continue
                v = doc.GetElement(src.Duplicate(mode))
            v.Name = name
            set_view_type(v, vtname)        # e.g. "Floor Plan_Chi Tiet Can Ho"
            if turn is not None:
                try:
                    ok_ = turn_view_square(doc, v, turn[0], turn[1])
                except Exception as ex:
                    ok_ = False
                    log.append(u"%s: %s" % (name, ex))
                if ok_:
                    note("n_turned", name, int(round(turn[0])))
                else:
                    note("n_turn_fail", name, important=True)
            if tpl is not None:
                if v.IsValidViewTemplate(tpl.Id):
                    use = tpl
                    if (scale and cfg.get("tpl_scale_copy") and int(tpl.Scale) != int(scale)
                            and template_locks_scale(tpl)):
                        try:
                            use, new_ = template_at_scale(doc, tpl, int(scale), tpl_copies)
                            note("n_tpl_copy", name, tpl.Name, tpl.Scale, use.Name, int(scale),
                                 T(lang, "n_tpl_copy_new" if new_ else "n_tpl_copy_old"))
                        except Exception as ex:
                            use = tpl
                            note("n_tpl_copy_bad", name, tpl.Name, ex, tpl.Scale, important=True)
                    v.ViewTemplateId = use.Id
                else:
                    note("n_tpl_bad", name, tname, important=True)
                    tpl = None
            if (tpl is None and v.ViewTemplateId != DB.ElementId.InvalidElementId
                    and v.ViewTemplateId != src.ViewTemplateId):
                # "no template" chosen, but Revit gave the new view its type's default template
                # (seen on new ceiling callouts); remove it so `scale` applies. A template the
                # copy inherited from the source callout itself is kept (as in v1.0).
                auto = doc.GetElement(v.ViewTemplateId)
                v.ViewTemplateId = DB.ElementId.InvalidElementId
                note("n_auto_tpl", name, auto.Name if auto is not None else u"?")
            if scale:
                try:
                    v.Scale = scale
                except Exception:
                    pass                       # scale is controlled by the template
            if pattern_id is not None:
                # crop border line pattern, as seen in this view (and so on the sheet)
                try:
                    cid = crop_element_id(doc, v)
                    if cid is None:
                        raise Exception("no crop element")
                    ogs = v.GetElementOverrides(cid)
                    ogs.SetProjectionLinePatternId(pattern_id)
                    v.SetElementOverrides(cid, ogs)
                except Exception:
                    note("n_crop_fail", name, important=True)
            if cfg.get("trim_grids"):              # 2026-11-17 (user): grids cut just past the border, this view only
                try:
                    doc.Regenerate()
                    tg = trim_grids(doc, v, cfg.get("grid_trim_mm"))
                    if tg["trimmed"]:
                        note("n_grid_trim", name, tg["trimmed"],
                             GRID_TRIM_MM if cfg.get("grid_trim_mm") is None else float(cfg["grid_trim_mm"]))
                    if tg["skipped"]:
                        note("n_grid_skip", name, u", ".join([u"%s (%s)" % x for x in tg["skipped"]][:6]))
                except Exception as ex:
                    note("n_grid_skip", name, u"%s" % ex, important=True)
            made.append((v, tname or "(none - add later)"))
            keys.append(k0 + ri)
        return made, keys

    # -----------------------------------------------------------------------
    # One transaction: duplicate -> name -> template/scale -> crop border -> sheet -> place
    # -----------------------------------------------------------------------
    mark("lookups")
    tx = DB.Transaction(doc, "Dan trang hoan thien")
    revit_warnings = []
    swallower = _warning_swallower(revit_warnings)
    if swallower is not None:
        fho = tx.GetFailureHandlingOptions()
        fho.SetFailuresPreprocessor(swallower)
        tx.SetFailureHandlingOptions(fho)
    tx.Start()
    try:
        def copy_callout(cf, h, new_name):
            # new callout on the other level's plan: same crop rectangle, type, scale, template
            if isinstance(h, NewHost):      # v2.7: the level's host plan is made now
                h2 = host_plan("plan", h.GenLevel, doc.GetElement(cf.GetCalloutParentId()))
                if h2 is None:
                    err("e_host")
                h = h2
            p1, p2 = crop_rect_model(cf)
            v_ = DB.ViewSection.CreateCallout(doc, h.Id, cf.GetTypeId(), p1, p2)
            v_.Name = new_name
            try:
                v_.Scale = cf.Scale
            except Exception:
                pass
            if cf.ViewTemplateId != DB.ElementId.InvalidElementId and v_.IsValidViewTemplate(cf.ViewTemplateId):
                v_.ViewTemplateId = cf.ViewTemplateId
            doc.Regenerate()
            note("n_new_callout", v_.Name, h.Name, cf.Name)
            return v_

        new_views = []
        view_idx = []       # key of each new view in a saved layout: level index * recipe rows + recipe row
        n_rec = len(recipe)
        level_srcs = []     # the callout of every level, in order
        for li, (s0, cf, h) in enumerate(sources):
            level_srcs.append(copy_callout(cf, h, new_names[li]) if cf is not None else s0)
            if li == 0 and isinstance(host, NewHost):
                host = doc.GetElement(level_srcs[0].GetCalloutParentId())    # the plan just made
        src = level_srcs[0]     # first (lowest) level: location plan and drawn sections use it
        for li, lsrc in enumerate(level_srcs):
            vbase = base if len(level_srcs) == 1 else lsrc.Name
            new_views_l, view_idx_l = make_recipe_views(lsrc, vbase, li * n_rec)
            new_views.extend(new_views_l)
            view_idx.extend(view_idx_l)

        if not new_views:
            err("e_no_views", u" / ".join(log))

        loc = None
        if want_loc:
            loc = make_location(src, host if copy_from is not None else None, base, taken_names)
        mark("duplicate+template")

        # sections / elevations drawn for this sheet (optional)
        extras = []         # [(view, template name)]
        extra_lv = []       # run index of each extra (v2.4; 0 = the one run / one level)
        ev = cfg.get("extra_views") or None
        stacked = False     # v2.4: one cut per run of levels, stacked like view breaks
        if ev and ev.get("items"):
            if cfg.get("extra_per_level") and len(level_srcs) > 1:
                # v2.4: levels next to each other -> ONE continuous cut from the run's lowest level
                # to the level above its highest; a gap in the levels starts a new run (a script
                # can't hide bands of a section: tested 2026-10-30, Revit joins the pieces back)
                runs = cfg.get("extra_runs") or level_runs(doc, [ls.GenLevel for ls in level_srcs])
                for ri, run in enumerate(runs):
                    lo, hi = level_srcs[run[0]], level_srcs[run[-1]]
                    # name: the callout's name with its level swapped for the run ("… - TẦNG 1-3"),
                    # else the run added at the end (a callout named without its level)
                    rng = level_range_text([level_srcs[i].GenLevel.Name for i in run])
                    lo_name = lo.GenLevel.Name
                    rbase = lo.Name.replace(lo_name, rng) if lo_name and lo_name in lo.Name \
                        else u"%s - %s" % (lo.Name, rng)
                    ex_r = make_extras(ev, lo, rbase, taken_names, hi.GenLevel)
                    extras.extend(ex_r)
                    extra_lv.extend([ri] * len(ex_r))
                stacked = True
            else:
                extras = make_extras(ev, src, base, taken_names)
                extra_lv = [0] * len(extras)
            mark("sections/elevations")
        # v2.4: on their own sheet -> kept apart, placed after the plan sheet
        sheet_extras, sheet_extra_lv = [], []
        if x_sheet and extras:
            sheet_extras, sheet_extra_lv = extras, extra_lv
            extras, extra_lv = [], []

        # the sheet (made before the layout so a schedule can be measured on it)
        if ex_sheet is not None:
            sh = ex_sheet                   # number, name, title block, parameters untouched
        else:
            sh = DB.ViewSheet.Create(doc, tb_type.Id)
            sh.SheetNumber = cfg["sheet_number"]
            sh.Name = cfg["sheet_name"] or base
        for pname, pval in ((cfg.get("sheet_params") or {}) if ex_sheet is None else {}).items():
            if pval is None or pval == "":
                continue
            p = sh.LookupParameter(pname)
            if p is None:
                note("n_param_nf", pname, important=True)
            elif p.IsReadOnly:
                note("n_param_ro", pname, important=True)
            elif p.StorageType == DB.StorageType.String:
                p.Set(pval)
            else:
                try:
                    p.SetValueString(pval)
                except Exception:
                    note("n_param_bad", pname, pval, important=True)
        sched_insts = []    # [(list index, schedule, instance)], measured on the sheet below
        for i, s in schedules:
            sched_insts.append((i, s, DB.ScheduleSheetInstance.Create(doc, sh.Id, s.Id, DB.XYZ(0, 0, 0))))

        doc.Regenerate()   # so scale/crop are applied before measuring
        mark("regenerate 1")

        # a template that controls scale wins over `scale`; only visible after the regenerate
        if scale:
            e_want = int((cfg.get("extra_views") or {}).get("scale") or 0) or scale
            for group, want in ((new_views, scale), (extras + sheet_extras, e_want)):
                for v, tname in group:
                    if v.Scale != want:
                        real = doc.GetElement(v.ViewTemplateId) if v.ViewTemplateId != DB.ElementId.InvalidElementId else None
                        note("n_scale_tpl", v.Name, v.Scale, real.Name if real is not None else tname, want, important=True)

        # saved layout (from the preview window): positions in mm from the drawing area's
        # lower-left corner; items without a saved position use the automatic layout
        AL, AB = float(area[0]), float(area[1])

        def saved(key):
            p = ((layout or {}).get("side") or {}).get(key)
            return (AL + float(p[0]), AB + float(p[1])) if p else None

        # side column at the right: location plan, legends (top down), schedules (bottom up)
        Rv = R
        side = loc is not None or kp_view is not None or bool(legends) or bool(sched_insts)
        col_w = 0.0
        lg_ol, sb, loc_ol = {}, {}, None
        kp_plan, kp_on_sheet = None, kp_view     # keyplan mark plan; legend placed (the copy for a fill)
        if side:
            for i, lv in legends:
                lg_ol[i] = cached(("lg_ol", lv.Id.Value), lambda: outline_mm(lv))   # legends don't change
            if kp_view is not None:
                kp_plan = mark_plan()
                if kp_plan is not None and kp_plan[0] == "fill":
                    st = DB.SubTransaction(doc)
                    st.Start()
                    try:
                        kp_on_sheet = keyplan_copy_with_fill(kp_plan)
                        st.Commit()
                        doc.Regenerate()
                    except Exception as e:
                        st.RollBack()
                        note("n_mark_fail", kp_view.Name, u"%s" % e, important=True)
                        kp_plan = (u"line",) + tuple(kp_plan[1:])     # outline on the sheet instead
                loc_ol = outline_mm(kp_on_sheet)
                col_w = max(col_w, loc_ol[2] - loc_ol[0])
            for i, s, inst in sched_insts:
                sb[i] = sched_bbox_mm(inst, sh)
            col_w = column_width(cfg.get("column_mm"), [o[2] - o[0] for o in lg_ol.values()] +
                                 [b[2] - b[0] for b in sb.values()] + ([col_w] if col_w else []))
            if not layout:
                if col_w > 0.45 * (R - L):
                    note("n_col_wide", int(col_w), int(R - L), important=True)
                Rv = R - col_w - gap
            if loc is not None:
                used = 0.0          # plain loops: IronPython's sum() over an empty dict view fails
                for o in list(lg_ol.values()):
                    used += o[3] - o[1] + title_h + gap
                for b in list(sb.values()):
                    used += b[3] - b[1] + gap
                room = min((T_ - B) * float(cfg.get("location_max_h", 0.4)), (T_ - B) - used - title_h)
                loc_ol = fit_location(loc, col_w, max(40.0, room))
                mark("fit location")
                try:
                    mark_callout(loc, src, cfg.get("location_label") or src.Name)
                except Exception as e:
                    note("n_loc_mark_fail", loc.Name, u"%s" % e, important=True)
            mark("side column")

        # views: saved positions, else an even grid on the crop regions
        # v2.13 cell layout (guide 04): new sheet, no saved layout -> cells, best-fit scale
        cells_on = bool(cfg.get("cells", True)) and not layout and ex_sheet is None
        if cells_on:
            quiet.update(["n_side", "n_topbottom", "n_layout", "n_rows_levels", "n_stacked", "n_stack_tall",
                          "n_stack_wide", "n_extra_band", "n_col_wide", "n_column_full", "n_fit",
                          "n_dont_fit"])    # 2026-11-11: the old grid's verdict; the cells give the real one
        Wc, Hc = R - L, T_ - B
        side_items = []          # (key, w, h, kind) of the location plan / legends / schedules
        if cells_on and side:
            if (loc is not None or kp_view is not None) and loc_ol:
                side_items.append(("loc", loc_ol[2] - loc_ol[0], loc_ol[3] - loc_ol[1] + title_h, "loc"))
            for i, lv in legends:
                o = lg_ol[i]
                side_items.append(("legend:%d" % i, o[2] - o[0], o[3] - o[1] + title_h,
                                   classify_legend(o[2] - o[0], o[3] - o[1], Hc)))
            for i, s, inst in sched_insts:
                side_items.append(("sched:%d" % i, sb[i][2] - sb[i][0], sb[i][3] - sb[i][1], "block"))

        def cell_plan(v_sizes, e_sizes_):
            """Pack views (v_sizes per new view, e_sizes_ per section beside them) + side items."""
            col = [it for it in side_items if it[3] == "tall"]
            loc_it = [it for it in side_items if it[3] == "loc"]
            if not (col and loc_it):
                return cell_variant(v_sizes, e_sizes_, col, loc_it, [])
            # v2.13 (user "tighten it"): try a column only as wide as the tall legends (location plan in
            # the top-right cell of the views) first; keep it only if everything fits, else the location
            # plan goes on top of the column (column as wide as the location plan); else the smaller overflow
            narrow = cell_variant(v_sizes, e_sizes_, col, loc_it, [])
            if narrow["fits"]:
                return narrow
            wide_ = cell_variant(v_sizes, e_sizes_, col, loc_it, loc_it)
            if wide_["fits"]:
                return wide_
            return narrow if narrow["need"][1] <= wide_["need"][1] else wide_

        def cell_variant(v_sizes, e_sizes_, col, loc_it, col_top):
            col_w = 0.0
            if col:
                col_w = max([it[1] for it in col + col_top])
            Wv = Wc - (col_w + gap if col else 0.0)
            groups, by_lv = [], {}
            for k, key in enumerate(view_idx):
                li = key // max(1, n_rec)
                if li not in by_lv:
                    by_lv[li] = []
                    groups.append(by_lv[li])
                by_lv[li].append((("v", k), v_sizes[k][0], v_sizes[k][1]))
            for k, sz in enumerate(e_sizes_):
                groups.append([(("e", k), sz[0], sz[1])])
            wide = [[(it[0], it[1], it[2])] for it in side_items if it[3] == "wide"]
            block = [[(it[0], it[1], it[2])] for it in side_items if it[3] == "block"]
            tr = None
            if loc_it and not col_top:
                tr = (loc_it[0][0], loc_it[0][1], loc_it[0][2])
            res = cell_pack(wide + groups + block, Wv, Hc, gap, tr)
            res["col"] = []
            if col:
                y = 0.0
                for it in col_top + col:
                    res["col"].append((it[0], Wv + gap, y, Wc, y + it[2]))
                    y += it[2] + gap
                res["col_x"] = Wv
                if y - gap > Hc + 0.5:
                    res["fits"] = False
            res["Wv"] = Wv
            return res

        def view_cell_size(v, plan=False):
            ol = outline_mm(v)
            w_, h_ = ol[2] - ol[0], ol[3] - ol[1]
            if plan and a_margin is not None:
                # 2026-11-11: room for the dims / tags added later (crop + 2 x margin when bigger)
                cr_ = crop_paper_mm(v)
                w_, h_ = margin_box(cr_[2] - cr_[0], cr_[3] - cr_[1], w_, h_, a_margin)
            return (w_, h_ + title_h)

        if cells_on and extras and not x_sheet:
            # v2.13.1 (guide 04 §5): sections that make the sheet overflow go to their own sheet
            test_ = cell_plan([view_cell_size(v, True) for v, _ in new_views], [view_cell_size(v) for v, _ in extras])
            if not test_["fits"]:
                taken_ = set(cfg.get("batch_numbers") or []) | set([cfg["sheet_number"]])
                num_, k_ = None, 1
                while k_ < 500:
                    c_ = bump_number(cfg["sheet_number"], k_)
                    if c_ is None:
                        break
                    if c_ not in taken_ and not sheet_number_exists(doc, c_):
                        num_ = c_
                        break
                    k_ += 1
                if num_ is None:
                    num_ = cfg["sheet_number"] + u"-MC"
                nm_ = cfg["sheet_name"] or base
                nm_ = nm_.replace(u"MẶT BẰNG", u"MẶT CẮT", 1) if u"MẶT BẰNG" in nm_ else \
                    u"%s - %s" % (nm_, SECTION_WORD)
                x_sheet = {"sheet_number": num_, "sheet_name": nm_}
                sheet_extras, sheet_extra_lv = extras, extra_lv
                extras, extra_lv = [], []
                note("n_sec_moved", len(sheet_extras), num_, important=True)
        if cells_on and scale and new_views:
            # best fit (guide 04 §6): the most detailed standard scale at which everything fits,
            # never smaller than the preset's scale; bubbles / tags keep their paper size
            cur_s = {}
            meas = []
            for v, _ in new_views:
                cr = crop_paper_mm(v)
                ol = outline_mm(v)
                s0 = float(v.Scale)
                meas.append(((cr[2] - cr[0]) * s0, (cr[3] - cr[1]) * s0,
                             (ol[2] - ol[0]) - (cr[2] - cr[0]), (ol[3] - ol[1]) - (cr[3] - cr[1])))
                cur_s[v.Id.Value] = v.Scale
            e_fixed = [view_cell_size(v) for v, _ in extras]
            pick = None
            for s_ in sorted([x for x in CELL_SCALES if x <= scale]):
                vs = []
                for mw, mh, ew, eh in meas:
                    w_, h_ = margin_box(mw / s_, mh / s_, mw / s_ + ew, mh / s_ + eh, a_margin)
                    vs.append((w_, h_ + title_h))
                if cell_plan(vs, e_fixed)["fits"]:
                    pick = s_
                    break
            if pick is not None and pick != scale:
                changed = 0
                for v, _ in new_views:
                    try:
                        v.Scale = pick
                        changed += 1
                    except Exception:
                        pass            # the template sets the scale
                    outline_cache.pop(v.Id.Value, None)
                doc.Regenerate()
                note("n_scale_fit", pick, scale, changed)
            elif pick is None:
                note("n_cells_scale_none", scale)
        crops = [crop_paper_mm(v) for v, _ in new_views]
        sizes = [(c[2] - c[0], c[3] - c[1]) for c in crops]
        ext = [0.0, 0.0]                               # how far bubbles/heads reach outside the crops
        for (v, _), cr in zip(new_views, crops):
            ol = outline_mm(v)
            ext[0] = max(ext[0], cr[0] - ol[0], ol[2] - cr[2])
            ext[1] = max(ext[1], cr[1] - ol[1], ol[3] - cr[3])
        mark("view outlines")
        lay_views = (layout or {}).get("views") or []
        have_all = bool(layout)
        for ri in view_idx:                 # plain loop: all(<generator>) fails here in IronPython
            if ri >= len(lay_views) or not lay_views[ri]:
                have_all = False
        # sections / elevations: their own band under the plan views (same width as the views' area)
        Bv = B
        e_slots, e_crops = [], []
        # v2.4, several levels without a saved layout: one row per level, lowest level at the
        # bottom, its views in recipe order; sections per run of levels stacked at the right
        n_lv = len(level_srcs)
        rows_mode = n_lv > 1 and not have_all and n_rec > 0
        Rp = Rv                                         # right edge of the plan views
        if extras:
            e_crops = [crop_paper_mm(v) for v, _ in extras]
            e_sizes = [(c[2] - c[0], c[3] - c[1]) for c in e_crops]
            e_ext = [0.0, 0.0]
            for (v, _), cr in zip(extras, e_crops):
                ol = outline_mm(v)
                e_ext[0] = max(e_ext[0], cr[0] - ol[0], ol[2] - cr[2])
                e_ext[1] = max(e_ext[1], cr[1] - ol[1], ol[3] - cr[3])
        if extras:
            # positions saved in the layout preview ("extra:k", k = order made), else automatic
            e_saved = [saved("extra:%d" % k) for k in range(len(extras))]
            all_saved = True
            for p in e_saved:                  # plain loop: all(<generator>) fails in IronPython here
                if p is None:
                    all_saved = False
            if all_saved:
                e_slots = e_saved
                note("n_extra_saved")
            elif stacked:
                # one column per drawn view, runs stacked tight (lowest at the bottom), at the right
                e_slots, blk_w, blk_h = stack_layout_mm(e_sizes, extra_lv, L, B, Rv, T_, gap, title_h, annot)
                if blk_h > T_ - B + 0.5:
                    note("n_stack_tall", int(blk_h), int(T_ - B), important=True)
                Rp = Rv - blk_w - gap
                if Rp - L < 0.25 * (Rv - L):
                    note("n_stack_wide", int(blk_w), important=True)
                note("n_stacked", max(extra_lv) + 1)
            else:
                band = extra_band_mm(e_sizes, Rv - L, gap, title_h, annot)
                if band > 0.6 * (T_ - B):
                    note("n_extra_band", int(band), int(T_ - B), important=True)
                auto = grid_layout(e_sizes, e_ext, L, B, Rv, B + band, gap, title_h, annot)
                e_slots = [p if p is not None else a for p, a in zip(e_saved, auto)]
                Bv = B + band + gap
        if have_all:
            slots = [(AL + float(lay_views[ri][0]), AB + float(lay_views[ri][1])) for ri in view_idx]
            note("n_layout_saved")
        elif rows_mode:
            # cells: row r = level n_lv-1-r (highest level on top); missing views keep their cell
            n_cols = n_rec
            w_max = max([s_[0] for s_ in sizes] + [10.0])
            h_max = max([s_[1] for s_ in sizes] + [10.0])
            cell_sizes = [(w_max, h_max)] * (n_lv * n_cols)
            cell_of_view = []
            for k, key in enumerate(view_idx):
                li, ri = key // n_rec, key % n_rec
                c_ = (n_lv - 1 - li) * n_cols + ri
                cell_of_view.append(c_)
                cell_sizes[c_] = sizes[k]
            all_slots = grid_layout(cell_sizes, ext, L, Bv, Rp, T_, gap, title_h, annot_v, n_cols)
            slots = [all_slots[c_] for c_ in cell_of_view]
            note("n_rows_levels", n_lv, n_cols)
        else:
            slots = grid_layout(sizes, ext, L, Bv, Rp, T_, gap, title_h, annot_v)
        # 2026-11-11: fit of the plan views with the annotation margin (grid layout; the cell layout
        # below replaces it with its own result)
        fit_info = {"margin_mm": a_margin, "fits": None, "short_mm": None}
        if sizes and not have_all:
            g_sizes = cell_sizes if rows_mode else sizes
            g_cols = [n_cols] if rows_mode else range(1, len(sizes) + 1)
            best_ = None
            for c_ in g_cols:
                s_ = grid_short_mm(g_sizes, L, Bv, Rp, T_, gap, title_h, annot_v, c_)
                if best_ is None or s_ < best_:
                    best_ = s_
            fit_info["short_mm"] = best_
            fit_info["fits"] = best_ <= 0.0
        cell_res, cell_pos = None, {}
        if cells_on:
            # v2.13: replaces the automatic grid / rows / sections band above
            plan_ = cell_plan([view_cell_size(v, True) for v, _ in new_views], [view_cell_size(v) for v, _ in extras])
            cell_res = plan_
            for key, x0, y0, x1, y1 in plan_["cells"] + plan_["col"]:
                if key is None:
                    continue
                if key[0] in ("v", "e"):
                    v = (new_views if key[0] == "v" else extras)[key[1]][0]
                    cr = crop_paper_mm(v)
                    ol = outline_mm(v)
                    w, h = ol[2] - ol[0], ol[3] - ol[1]
                else:
                    w, h = 0.0, [it[2] for it in side_items if it[0] == key][0] - title_h
                top = y0 + max(0.0, (y1 - y0) - (h + title_h)) / 2.0
                ocx, ocy = L + (x0 + x1) / 2.0, T_ - (top + h / 2.0)
                if key[0] in ("v", "e"):
                    cell_pos[key] = (ocx + (cr[0] + cr[2]) / 2.0 - (ol[0] + ol[2]) / 2.0,
                                     ocy + (cr[1] + cr[3]) / 2.0 - (ol[1] + ol[3]) / 2.0)
                else:
                    cell_pos[key] = (ocx, ocy)
            slots = [cell_pos.get(("v", k), slots[k] if k < len(slots) else (L, T_)) for k in range(len(new_views))]
            e_slots = [cell_pos.get(("e", k), (L, B)) for k in range(len(extras))]
            if not plan_["fits"]:
                note("n_cells_full", int(plan_["need"][0]), int(plan_["need"][1]), int(Wc), int(Hc), important=True)
            note("n_cells", len(plan_["rows"]), len([c for c in plan_["cells"] if c[0] is not None]))
            # 2026-11-11: the fit with the annotation margin (what Sắp xếp trang will see after Auto annotate)
            short_ = max(0.0, plan_["need"][0] - plan_.get("Wv", Wc), plan_["need"][1] - Hc)
            fit_info["short_mm"] = round(short_, 1)
            fit_info["fits"] = bool(plan_["fits"])
        if a_margin is None:
            note("n_margin_off", MEASURED_MARGIN_MM)
        elif fit_info.get("fits") is False:
            note("n_margin_short", a_margin, int(round(fit_info["short_mm"])), important=True)
        else:
            note("n_margin_fits", a_margin)
        mark("layout+sheet")
        doc.Regenerate()
        mark("regenerate 2")

        ox, oy = 0.0, 0.0                              # title block origin on the sheet (normally 0,0)
        for tb in DB.FilteredElementCollector(doc, sh.Id).OfCategory(DB.BuiltInCategory.OST_TitleBlocks).WhereElementIsNotElementType():
            p = tb.Location.Point
            ox, oy = p.X * FT, p.Y * FT
            break

        # place each viewport so its CROP centre lands on the slot point; the viewport box is
        # centred on the view outline (crop + bubbles/heads), so shift by that offset.
        placed = []
        boxes = []          # (name, [x0, y0, x1, y1] on the sheet incl. the title band) for the overlap check
        for (v, tname), (sx, sy), cr in zip(new_views + extras, list(slots) + list(e_slots), crops + e_crops):
            if not DB.Viewport.CanAddViewToSheet(doc, sh.Id, v.Id):
                note("n_cant_place", v.Name, important=True)
                continue
            ol = outline_mm(v)
            off_x = (cr[0] + cr[2]) / 2.0 - (ol[0] + ol[2]) / 2.0
            off_y = (cr[1] + cr[3]) / 2.0 - (ol[1] + ol[3]) / 2.0
            bx, by = ox + sx - off_x, oy + sy - off_y   # box centre on the sheet (mm)
            vp = DB.Viewport.Create(doc, sh.Id, v.Id, DB.XYZ(bx / FT, by / FT, 0))
            if vp_type is not None:
                vp.ChangeTypeId(vp_type.Id)
            placed.append((vp, bx, by))
            w, h = ol[2] - ol[0], ol[3] - ol[1]
            boxes.append((v.Name, [bx - w / 2.0, by - h / 2.0 - title_h, bx + w / 2.0, by + h / 2.0]))
        mark("create view viewports")

        side_rows = []
        if side:
            tops = []
            if (loc is not None or kp_view is not None) and loc_ol:
                tops.append(("loc", loc_ol[2] - loc_ol[0], loc_ol[3] - loc_ol[1]))
            for i, lv in legends:
                o = lg_ol[i]
                tops.append(("legend:%d" % i, o[2] - o[0], o[3] - o[1]))
            bottoms = [("sched:%d" % i, sb[i][2] - sb[i][0], sb[i][3] - sb[i][1]) for i, s, inst in sched_insts]
            auto_pos, over = side_layout_mm(R, B, T_, col_w, gap, title_h, tops, bottoms)
            for k_, p_ in cell_pos.items():      # v2.13: side items from the cell layout
                if not isinstance(k_, tuple):
                    auto_pos[k_] = p_
                    over = 0.0
            if over > 0.5 and not layout:
                note("n_column_full", int(over), important=True)
            size_of = dict((k, (w, h)) for k, w, h in tops + bottoms)

            def where(key):
                p = saved(key) or auto_pos[key]
                return ox + p[0], oy + p[1]

            items = [("loc", loc if loc is not None else kp_on_sheet)] + [("legend:%d" % i, lv) for i, lv in legends]
            kp_place = None
            for key, sv in items:
                if sv is None or key not in auto_pos:
                    continue
                if not DB.Viewport.CanAddViewToSheet(doc, sh.Id, sv.Id):
                    note("n_cant_place", sv.Name, important=True)
                    continue
                cx, cy = where(key)
                vp = DB.Viewport.Create(doc, sh.Id, sv.Id, DB.XYZ(cx / FT, cy / FT, 0))
                if vp_type is not None:
                    vp.ChangeTypeId(vp_type.Id)
                placed.append((vp, cx, cy))
                if key == "loc" and kp_view is not None:
                    kp_place = (cx, cy)
                w, h = size_of[key]
                boxes.append((sv.Name, [cx - w / 2.0, cy - h / 2.0 - title_h, cx + w / 2.0, cy + h / 2.0]))
                side_rows.append({"view": sv.Name, "template": (doc.GetElement(sv.ViewTemplateId).Name
                                  if sv.ViewTemplateId != DB.ElementId.InvalidElementId else u"(none)"),
                                  "scale": "1:%d" % sv.Scale if sv.ViewType != DB.ViewType.Legend else u"-"})
            for i, s, inst in sched_insts:
                key = "sched:%d" % i
                cx, cy = where(key)
                b = sb[i]
                dx, dy = cx - (b[0] + b[2]) / 2.0, cy - (b[1] + b[3]) / 2.0
                p = inst.Point
                inst.Point = DB.XYZ(p.X + dx / FT, p.Y + dy / FT, 0)
                w, h = size_of[key]
                boxes.append((s.Name, [cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0]))
                side_rows.append({"view": s.Name, "template": u"-", "scale": u"-"})
            if kp_place is not None and kp_plan is not None and kp_plan[0] == "line":
                put_keyplan_mark(kp_place, kp_plan)
            mark("create side column")

        # v2.13: dashed <Hidden> lines between the cells, a diagonal in an empty cell
        if cell_res is not None:
            gs_ = line_style_gs(doc, CELL_LINE_STYLE)
            if gs_ is None:
                note("n_cell_style_nf", CELL_LINE_STYLE, important=True)
            segs = cell_lines(cell_res["cells"], cell_res["rows"], cell_res["Wv"], gap)
            if cell_res.get("col"):
                xc = cell_res["col_x"] + gap / 2.0
                segs.append((xc, 0.0, xc, Hc))
                for key, x0, y0, x1, y1 in cell_res["col"][:-1]:
                    segs.append((x0, y1 + gap / 2.0, x1, y1 + gap / 2.0))
            segs = extend_to_frame(segs, Wc, Hc, mg, cell_res.get("col_x") if cell_res.get("col") else None, gap)
            n_ln = 0
            for x1_, y1_, x2_, y2_ in segs:
                p1 = DB.XYZ((ox + L + x1_) / FT, (oy + T_ - y1_) / FT, 0)
                p2 = DB.XYZ((ox + L + x2_) / FT, (oy + T_ - y2_) / FT, 0)
                if p1.DistanceTo(p2) < 0.01:
                    continue
                try:
                    dc = doc.Create.NewDetailCurve(sh, DB.Line.CreateBound(p1, p2))
                    if gs_ is not None:
                        dc.LineStyle = gs_
                    _tag_cell_line(dc)
                    n_ln += 1
                except Exception:
                    pass
            mark("cell lines")

        # v2.4: the sections / elevations on their own sheet (same title block and parameters),
        # one row per level (lowest at the bottom), in the same transaction as the plan sheet
        x_sheet_made = None
        if x_sheet and sheet_extras:
            sh2 = DB.ViewSheet.Create(doc, tb_type.Id)
            sh2.SheetNumber = x_sheet["sheet_number"]
            sh2.Name = x_sheet.get("sheet_name") or (u"%s - %s" % (base, SECTION_WORD))
            for pname, pval in (cfg.get("sheet_params") or {}).items():
                p = sh2.LookupParameter(pname) if pval not in (None, "") else None
                if p is not None and not p.IsReadOnly and p.StorageType == DB.StorageType.String:
                    p.Set(pval)
            doc.Regenerate()
            ox2, oy2 = 0.0, 0.0
            for tb2 in DB.FilteredElementCollector(doc, sh2.Id).OfCategory(DB.BuiltInCategory.OST_TitleBlocks).WhereElementIsNotElementType():
                p = tb2.Location.Point
                ox2, oy2 = p.X * FT, p.Y * FT
                break
            x_crops = [crop_paper_mm(v) for v, _ in sheet_extras]
            x_sizes = [(c[2] - c[0], c[3] - c[1]) for c in x_crops]
            x_cells = None
            if cells_on:
                # v2.13.1: the sections sheet in cells too (one section per cell, lowest level first)
                x_items = []
                for k, (v, _) in enumerate(sheet_extras):
                    ol = outline_mm(v)
                    x_items.append([(("x", k), ol[2] - ol[0], ol[3] - ol[1] + title_h)])
                x_cells = cell_pack(x_items, R - L, T_ - B, gap)
                if not x_cells["fits"]:
                    note("n_cells_full", int(x_cells["need"][0]), int(x_cells["need"][1]), int(R - L), int(T_ - B),
                         important=True)
                x_all = [(L, T_)] * len(sheet_extras)
                for key, c0, c1, c2, c3 in x_cells["cells"]:
                    if key is None:
                        continue
                    k = key[1]
                    v = sheet_extras[k][0]
                    cr, ol = x_crops[k], outline_mm(v)
                    h = ol[3] - ol[1]
                    top = c1 + max(0.0, (c3 - c1) - (h + title_h)) / 2.0
                    ocx, ocy = L + (c0 + c2) / 2.0, T_ - (top + h / 2.0)
                    x_all[k] = (ocx + (cr[0] + cr[2]) / 2.0 - (ol[0] + ol[2]) / 2.0,
                                ocy + (cr[1] + cr[3]) / 2.0 - (ol[1] + ol[3]) / 2.0)
            else:
                # runs stacked tight like view breaks (lowest at the bottom), the block centred
                dummy, xb_w, xb_h = stack_layout_mm(x_sizes, sheet_extra_lv, L, B, R, T_, gap, title_h, annot)
                x_R = R - max(0.0, (R - L - xb_w) / 2.0)
                x_B = B + max(0.0, (T_ - B - xb_h) / 2.0)
                x_all, xb_w, xb_h = stack_layout_mm(x_sizes, sheet_extra_lv, L, x_B, x_R, T_, gap, title_h, annot)
                if xb_h > T_ - B + 0.5 or xb_w > R - L + 0.5:
                    note("n_stack_tall", int(xb_h), int(T_ - B), important=True)
            if x_cells is not None:
                gs2 = line_style_gs(doc, CELL_LINE_STYLE)
                for xa_, ya_, xb_, yb_ in extend_to_frame(cell_lines(x_cells["cells"], x_cells["rows"], R - L, gap),
                                                          R - L, T_ - B, mg):
                    p1 = DB.XYZ((ox2 + L + xa_) / FT, (oy2 + T_ - ya_) / FT, 0)
                    p2 = DB.XYZ((ox2 + L + xb_) / FT, (oy2 + T_ - yb_) / FT, 0)
                    if p1.DistanceTo(p2) < 0.01:
                        continue
                    try:
                        dc2 = doc.Create.NewDetailCurve(sh2, DB.Line.CreateBound(p1, p2))
                        if gs2 is not None:
                            dc2.LineStyle = gs2
                        _tag_cell_line(dc2)
                    except Exception:
                        pass
            for k, ((v, tname), cr) in enumerate(zip(sheet_extras, x_crops)):
                if not DB.Viewport.CanAddViewToSheet(doc, sh2.Id, v.Id):
                    note("n_cant_place", v.Name, important=True)
                    continue
                sx, sy = x_all[k]
                ol = outline_mm(v)
                bx = ox2 + sx - ((cr[0] + cr[2]) / 2.0 - (ol[0] + ol[2]) / 2.0)
                by = oy2 + sy - ((cr[1] + cr[3]) / 2.0 - (ol[1] + ol[3]) / 2.0)
                vp = DB.Viewport.Create(doc, sh2.Id, v.Id, DB.XYZ(bx / FT, by / FT, 0))
                if vp_type is not None:
                    vp.ChangeTypeId(vp_type.Id)
                created.append({"view": v.Name, "template": tname, "scale": "1:%d" % v.Scale,
                                "crop_centre_mm": [int(round(sx)), int(round(sy))],
                                "crop_size_mm": [int(round(cr[2] - cr[0])), int(round(cr[3] - cr[1]))]})
            x_sheet_made = (int(sh2.Id.Value), u"%s  %s" % (sh2.SheetNumber, sh2.Name))
            note("n_xsheet_made", sh2.SheetNumber, len(sheet_extras))
            mark("sections sheet")

        if layout or ex_sheet is not None:
            # a saved layout is the same for every sheet, but callouts differ in size: check
            # with the real sizes that nothing overlaps or leaves the drawing area. On an
            # existing sheet the views already there count too (warned about, never moved).
            hits = []
            n_new = len(boxes)
            boxes = boxes + ex_boxes
            for a_i in range(n_new):
                for b_i in range(a_i + 1, len(boxes)):
                    p, q = boxes[a_i][1], boxes[b_i][1]
                    if min(p[2], q[2]) - max(p[0], q[0]) > 1.0 and min(p[3], q[3]) - max(p[1], q[1]) > 1.0:
                        hits.append(u"%s ↔ %s" % (boxes[a_i][0], boxes[b_i][0]))
            if hits:
                note("n_overlap", u"; ".join(hits[:4]) + (u" …" if len(hits) > 4 else u""), important=True)
            fr = [ox + area[0], oy + area[1], ox + area[2], oy + area[3]]
            out_of = [n for n, q in boxes[:n_new] if q[0] < fr[0] - 1 or q[1] < fr[1] - 1 or q[2] > fr[2] + 1 or q[3] > fr[3] + 1]
            if out_of:
                note("n_outside", u"; ".join(out_of[:4]), important=True)
        doc.Regenerate()
        mark("regenerate 3")
        # Viewport.Create puts the box centre exactly on the given point (never off in any test
        # since v1.0). Reading GetBoxCenter makes Revit draw every view again (about 0.35 s each),
        # so the check only runs when asked (check_position, used by the tests).
        nudged = 0
        if cfg.get("check_position"):
            for vp, bx, by in placed:
                c = vp.GetBoxCenter()
                if abs(c.X * FT - bx) > 0.1 or abs(c.Y * FT - by) > 0.1:
                    vp.SetBoxCenter(DB.XYZ(bx / FT, by / FT, 0))
                    nudged += 1
            timing.append(("nudged", nudged))
        placed_ids = set(p[0].ViewId.Value for p in placed)
        for (v, tname), (sx, sy), cr in zip(new_views + extras, list(slots) + list(e_slots), crops + e_crops):
            if v.Id.Value not in placed_ids:
                continue
            created.append({
                "view": v.Name,
                "template": tname,
                "scale": "1:%d" % v.Scale,
                "crop_centre_mm": [int(round(sx)), int(round(sy))],
                "crop_size_mm": [int(round(cr[2] - cr[0])), int(round(cr[3] - cr[1]))],
            })
        created.extend(side_rows)
        mark("place viewports")

        tx.Commit()
        mark("commit")
        for w in sorted(set(revit_warnings)):
            note("n_revit_warn", w, important=True)
    except Exception:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()
        raise

    return {
        "source_callout": src.Name,
        "sheet": u"%s  %s" % (cfg["sheet_number"], cfg["sheet_name"] or base),
        "sheet_id": int(sh.Id.Value),
        "existing_sheet": ex_sheet is not None,
        "extra_sheet": x_sheet_made,        # v2.4: (id, "number  name") of the sections sheet, or None
        "fit": fit_info,                    # 2026-11-11: {"margin_mm", "fits", "short_mm"} with the margin
        "titleblock": titleblock_label(tb_type),
        "area_mm": area,
        "views_created": created,
        "notes": log,
        "important": important,
        "timing_s": timing,
        "layout_problems": layout_bad,      # v2.16
    }
