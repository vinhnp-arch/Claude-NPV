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

from av_dan_trang_text import T

FT = 304.8  # mm per internal foot

VERSION = "1.13"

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
    "viewport_type": "AV-Title No Line",   # "" = keep Revit's default viewport type
    "duplicate_mode": "detailing",         # detailing | dependent | plain
    "rcp_parent": "",         # ceiling plan to host ceiling callouts; "" = first ceiling plan of the level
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
    key = tb_type.Family.Id.Value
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
        area = None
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


def grid_rect(doc):
    """[x0, y0, x1, y1] (model feet) around all grid lines, or None."""
    xs, ys = [], []
    for g in DB.FilteredElementCollector(doc).OfClass(DB.Grid):
        try:
            c = g.Curve
        except Exception:
            continue
        for p in (c.GetEndPoint(0), c.GetEndPoint(1)):
            xs.append(p.X)
            ys.append(p.Y)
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


def grid_layout_mm(sizes, ext, L, B, R, T_, gap, title_h, annot, note=None):
    """Even grid for the views. Columns / rows are chosen with the minimum room `annot` around each
    crop, then per axis the room grows towards `ext` (bubble reach) as far as the area allows.
    Returns the sheet point (mm) for each crop region's centre. `note(key, *args, important=..)`
    receives remarks (optional; the preview passes none)."""
    def say(key, *args, **kw):
        if note is not None:
            note(key, *args, **kw)
    n = len(sizes)
    w0 = max(w for w, _ in sizes)
    h0 = max(h for _, h in sizes)
    cw = w0 + 2 * annot
    ch = h0 + 2 * annot + title_h
    W, H = R - L, T_ - B
    pick = None
    for cols in range(n, 0, -1):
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


def callout_name_for_level(callout, level):
    """'HẦM 3(1) - Callout 1' + level HẦM 2 -> 'HẦM 2(1) - Callout 1' (level name swapped),
    else '<callout name> - <level name>'."""
    old = callout.GenLevel.Name if callout.GenLevel is not None else u""
    if old and old in callout.Name:
        return callout.Name.replace(old, level.Name)
    return u"%s - %s" % (callout.Name, level.Name)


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


def extra_limits(doc, level, item):
    """(bottom z, top z) in feet (project coordinates) for a drawn item:
    bottom = bottom_level ("" = the callout's level) + bottom_mm,
    top = top_level ("" = the level above the callout's, else the callout's level + 3.5 m) + top_mm.
    Raises with a plain message when a level is missing or top <= bottom."""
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
        t_lv = level_above(doc, level)
        t_z = t_lv.ProjectElevation if t_lv is not None else level.ProjectElevation + 3500.0 / FT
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

    def note(key, *args, **kw):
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

    def make_ceiling_callout(src):
        parent = ceiling_parent(src)
        if parent is None:
            return None, T(lang, "n_no_rcp", src.GenLevel.Name if src.GenLevel else "?")
        p1, p2 = crop_rect_model(src)
        v = DB.ViewSection.CreateCallout(doc, parent.Id, parent.GetTypeId(), p1, p2)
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

    def grid_layout(sizes, ext, L, B, R, T_, gap, title_h, annot):
        return grid_layout_mm(sizes, ext, L, B, R, T_, gap, title_h, annot, note)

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

    def sched_bbox_mm(inst, sheet):
        b = inst.get_BoundingBox(sheet)
        return [b.Min.X * FT, b.Min.Y * FT, b.Max.X * FT, b.Max.Y * FT]

    def make_extras(ev, src, base, taken):
        """Sections / elevations drawn in the drawing window, for this sheet's callout `src`.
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
                z0, z1 = extra_limits(doc, level, item)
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

    def copy_parts(copy_id, host_id):
        """(callout to copy, plan to hold the copy), checked; stops with a message otherwise."""
        cf = doc.GetElement(eid(copy_id))
        if cf is None or not isinstance(cf, DB.View) or not cf.IsCallout:
            err("e_copy_nf", copy_id)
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
                cf, h = copy_parts(lv_in["copy_from_id"], lv_in.get("host_plan_id"))
                s_ = None
                lvl = h.GenLevel
            else:
                s_ = doc.GetElement(eid(lv_in.get("callout_id") or 0))
                if s_ is None or not isinstance(s_, DB.View) or not s_.IsCallout:
                    err("e_callout_id", lv_in.get("callout_id"))
                cf = h = None
                lvl = s_.GenLevel
            key = lvl.Id.Value if lvl is not None else None
            if key is not None and key in seen_lv:
                err("e_level_twice", lvl.Name)
            seen_lv.add(key)
            sources.append((s_, cf, h))
        src, copy_from, host = sources[0]
    elif cfg.get("copy_from_id"):
        # "same callout on another level": a new callout with the same crop is made on host_plan
        copy_from, host = copy_parts(cfg["copy_from_id"], cfg.get("host_plan_id"))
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
    loc_tpl = None
    text_type = None
    if want_loc:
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

    if sheet_number_exists(doc, cfg["sheet_number"]):
        err("e_sheet_exists", cfg["sheet_number"])

    taken_names = set(v.Name for v in views)
    if not sources:
        sources = [(src, copy_from, host)]
    new_names = []      # name of each new callout (None for an existing one)
    for s_, cf, h in sources:
        new_names.append(unique_name(callout_name_for_level(cf, h.GenLevel), taken_names)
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
    title_h = float(cfg["title_mm"])
    annot = float(cfg["annot_mm"])

    def make_recipe_views(src, base, k0):
        """The recipe's views of one callout (inside the transaction): copy -> name -> view type ->
        template / scale -> crop border. Returns ([(view, template name)], [layout key k0 + row])."""
        made, keys = [], []
        for ri, (suffix, tname, kind, vtname) in enumerate(recipe):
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
            if tpl is not None:
                if v.IsValidViewTemplate(tpl.Id):
                    v.ViewTemplateId = tpl.Id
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
        ev = cfg.get("extra_views") or None
        if ev and ev.get("items"):
            extras = make_extras(ev, src, base, taken_names)
            mark("sections/elevations")

        # the sheet (made before the layout so a schedule can be measured on it)
        sh = DB.ViewSheet.Create(doc, tb_type.Id)
        sh.SheetNumber = cfg["sheet_number"]
        sh.Name = cfg["sheet_name"] or base
        for pname, pval in (cfg.get("sheet_params") or {}).items():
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
            for group, want in ((new_views, scale), (extras, e_want)):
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
        side = loc is not None or bool(legends) or bool(sched_insts)
        col_w = 0.0
        lg_ol, sb, loc_ol = {}, {}, None
        if side:
            for i, lv in legends:
                lg_ol[i] = cached(("lg_ol", lv.Id.Value), lambda: outline_mm(lv))   # legends don't change
            for i, s, inst in sched_insts:
                sb[i] = sched_bbox_mm(inst, sh)
            col_w = column_width(cfg.get("column_mm"), [o[2] - o[0] for o in lg_ol.values()] +
                                 [b[2] - b[0] for b in sb.values()])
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
        if extras:
            e_crops = [crop_paper_mm(v) for v, _ in extras]
            e_sizes = [(c[2] - c[0], c[3] - c[1]) for c in e_crops]
            e_ext = [0.0, 0.0]
            for (v, _), cr in zip(extras, e_crops):
                ol = outline_mm(v)
                e_ext[0] = max(e_ext[0], cr[0] - ol[0], ol[2] - cr[2])
                e_ext[1] = max(e_ext[1], cr[1] - ol[1], ol[3] - cr[3])
            # positions saved in the layout preview ("extra:k", k = order made), else the band
            e_saved = [saved("extra:%d" % k) for k in range(len(extras))]
            all_saved = True
            for p in e_saved:                  # plain loop: all(<generator>) fails in IronPython here
                if p is None:
                    all_saved = False
            if all_saved:
                e_slots = e_saved
                note("n_extra_saved")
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
        else:
            slots = grid_layout(sizes, ext, L, Bv, Rv, T_, gap, title_h, annot)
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
            if loc is not None and loc_ol:
                tops.append(("loc", loc_ol[2] - loc_ol[0], loc_ol[3] - loc_ol[1]))
            for i, lv in legends:
                o = lg_ol[i]
                tops.append(("legend:%d" % i, o[2] - o[0], o[3] - o[1]))
            bottoms = [("sched:%d" % i, sb[i][2] - sb[i][0], sb[i][3] - sb[i][1]) for i, s, inst in sched_insts]
            auto_pos, over = side_layout_mm(R, B, T_, col_w, gap, title_h, tops, bottoms)
            if over > 0.5 and not layout:
                note("n_column_full", int(over), important=True)
            size_of = dict((k, (w, h)) for k, w, h in tops + bottoms)

            def where(key):
                p = saved(key) or auto_pos[key]
                return ox + p[0], oy + p[1]

            items = [("loc", loc)] + [("legend:%d" % i, lv) for i, lv in legends]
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
            mark("create side column")

        if layout:
            # a saved layout is the same for every sheet, but callouts differ in size: check
            # with the real sizes that nothing overlaps or leaves the drawing area
            hits = []
            for a_i in range(len(boxes)):
                for b_i in range(a_i + 1, len(boxes)):
                    p, q = boxes[a_i][1], boxes[b_i][1]
                    if min(p[2], q[2]) - max(p[0], q[0]) > 1.0 and min(p[3], q[3]) - max(p[1], q[1]) > 1.0:
                        hits.append(u"%s ↔ %s" % (boxes[a_i][0], boxes[b_i][0]))
            if hits:
                note("n_overlap", u"; ".join(hits[:4]) + (u" …" if len(hits) > 4 else u""), important=True)
            fr = [ox + area[0], oy + area[1], ox + area[2], oy + area[3]]
            out_of = [n for n, q in boxes if q[0] < fr[0] - 1 or q[1] < fr[1] - 1 or q[2] > fr[2] + 1 or q[3] > fr[3] + 1]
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
        "titleblock": titleblock_label(tb_type),
        "area_mm": area,
        "views_created": created,
        "notes": log,
        "important": important,
        "timing_s": timing,
    }
