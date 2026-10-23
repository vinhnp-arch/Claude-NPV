# -*- coding: utf-8 -*-
"""
Dan trang hoan thien  (finish-sheet layout) - shared logic
=========================================================
Used by:
  - the pyRevit button  AV Tools > Sheets > Dàn trang hoàn thiện  (IronPython 2.7)
  - agent runs through  revit-tools/10_dan-trang-hoan-thien/01_dan_trang_hoan_thien.py  (CPython 3)
so keep it Python 2/3 compatible (no f-strings).

run(doc, uidoc, inputs) takes ONE callout and, for every recipe row (3 or 4 views):
  1. duplicates the callout (with its tags/dimensions),
  2. names the copy  "<base name> - <suffix>",
  3. applies the row's view template, if one is given,
     otherwise sets the view to `scale` (so a template can be added later),
then places ALL copies on ONE new sheet in an even grid (2 x 2 for 4 views,
2 + 1 or one row for 3), centred in the title block's drawing area.

MODIFIES THE MODEL inside one transaction "Dan trang hoan thien" (creates views and
one sheet; never deletes or edits existing ones). Raises Exception with a plain
message when something is missing; nothing is changed in that case.

Ceiling rows (kind "ceiling", or a CeilingPlan template): a floor-plan callout can't
become a ceiling view, so a NEW callout with the same crop is made on the ceiling plan
of the same level (tags/dimensions are not copied).
"""
try:
    from pyrevit.api import DB
except ImportError:
    from pyrevit import DB

FT = 304.8  # mm per internal foot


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

# Sheet parameters the button lets you fill per sheet (text parameters in the P5 model,
# checked 2026-10-23: all sheets have them; STT was empty everywhere)
SHEET_PARAMS = [u"Lọc Giai Đoạn Hồ Sơ", u"Lọc Thư Mục Sheet", u"STT"]

DEFAULTS = {
    "callout_id": 0,          # callout view element id (used by the button); wins over "callout"
    "callout": "",            # callout view name; "" = selected callout, else the only callout on the active view
    "name_base": "",          # "" = use the callout's name
    "recipe": PRESET,         # rows as above; also accepts {"suffix":..,"template":..,"kind":..}
    "count": 0,               # 3 or 4 = use the first N recipe rows; 0 = all rows
    "scale": 50,              # 1:scale for views whose scale isn't set by a template; 0 = keep the callout's
    "sheet_number": "",       # required, must be new
    "sheet_name": "",         # "" = name_base
    "sheet_params": {},       # {parameter name: text value} set on the new sheet; "" values are skipped
    "titleblock": "FPT P5_Khung A1",
    # Drawing area inside the title block, mm, relative to the title block origin:
    # [left, bottom, right, top]. FPT P5_Khung A1: inner frame 40.6..825.1 x 16.1..576.3,
    # title panel starts at x = 735.2 (read from the family on 2026-10-23).
    "area_mm": [40.6, 16.1, 735.2, 576.3],
    "margin_mm": 10.0,        # clear space inside the drawing area
    "gap_mm": 15.0,           # space between views
    "title_mm": 12.0,         # room kept under each view for its viewport title
    "annot_mm": 10.0,         # minimum room kept around each crop region for tags / bubbles
    "viewport_type": "AV-Title No Line",   # "" = keep Revit's default viewport type
    "duplicate_mode": "detailing",         # detailing | dependent | plain
    "rcp_parent": "",         # ceiling plan to host ceiling callouts; "" = first ceiling plan of the level
}


def fail(msg):
    raise Exception(msg)


# ---------------------------------------------------------------------------
# Batch size / crash-risk limits (measured on P5, Revit 2027, 2026-10-23:
# 5 / 25 / 75 sheets x 4 views took 3.5-3.7 s per sheet, Revit memory grew only
# about 1-2 MB per sheet; free RAM on that PC was about 4 GB of 32 GB)
# ---------------------------------------------------------------------------
SEC_PER_SHEET = 3.7          # measured 3.5-3.7 s for 4 views; about 2 s of it is Revit drawing the views
                             # (Viewport.Create ~0.5 s each with 5 linked models) and can't be scripted away
SEC_PER_LEVEL_COPY = 0.5     # extra for a new callout on another level (estimate, Cần xác nhận lại)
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


def batch_risk(n_sheets, n_views, n_level_copies=0):
    """('ok' | 'warn' | 'high', minutes, [plain-language reasons]) for a planned batch."""
    minutes = (n_sheets * SEC_PER_SHEET + n_level_copies * SEC_PER_LEVEL_COPY) / 60.0
    reasons = []
    level = "ok"
    if n_sheets > TESTED_SHEETS or n_views > TESTED_VIEWS:
        level = "high"
        reasons.append(u"%d sheets / %d views is more than the largest batch tested (%d sheets / %d views). "
                       u"Split it into smaller batches." % (n_sheets, n_views, TESTED_SHEETS, TESTED_VIEWS))
    elif n_sheets > SOFT_SHEETS:
        level = "warn"
        reasons.append(u"Long run: Revit will be busy for about %.0f min. Don't close Revit while it works."
                       % max(1, round(minutes)))
    free = free_ram_gb()
    if free is not None:
        need = n_sheets * MB_PER_SHEET / 1024.0
        if free - need < MIN_FREE_GB_STOP:
            level = "high"
            reasons.append(u"Only %.1f GB of memory is free on this PC. Close other programs or models first, "
                           u"or make fewer sheets." % free)
        elif free < MIN_FREE_GB_WARN:
            if level == "ok":
                level = "warn"
            reasons.append(u"Only %.1f GB of memory is free on this PC. Opening many new sheets afterwards may "
                           u"make Revit slow or unstable; save your work first." % free)
    return level, minutes, reasons


# ---------------------------------------------------------------------------
# Helpers the button also uses (read-only)
# ---------------------------------------------------------------------------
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
# Same callout on another level (helpers, read-only)
# ---------------------------------------------------------------------------
def eid(x):
    """ElementId from a plain int (works on IronPython and CPython)."""
    from System import Int64
    return DB.ElementId(Int64(int(x)))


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
# Main entry
# ---------------------------------------------------------------------------
def run(doc, uidoc, inputs=None):
    """Make the views and the sheet. inputs: see DEFAULTS (sheet_number required).
    Returns {"source_callout", "sheet", "views_created": [...], "notes": [...]}."""
    import time as _time
    _t0 = _time.time()
    timing = []     # (phase, seconds) to find slow steps

    def mark(phase):
        timing.append((phase, round(_time.time() - _t0, 3)))

    cfg = dict(DEFAULTS)
    cfg.update(inputs or {})
    log = []        # warnings / notes for the user
    created = []    # one row per new view

    def unique_name(name, taken):
        n, k = name, 2
        while n in taken:
            n = u"%s (%d)" % (name, k)
            k += 1
        if n != name:
            log.append(u"Name '%s' already used, used '%s'." % (name, n))
        taken.add(n)
        return n

    def parse_recipe(raw):
        rows = []
        for r in raw or []:
            if isinstance(r, dict):
                rows.append((r.get("suffix", ""), r.get("template", "") or "", r.get("kind", "") or ""))
            else:
                r = list(r) + ["", ""]
                rows.append((r[0], r[1] or "", r[2] or ""))
        n = int(cfg["count"] or 0)
        if n:
            if n > len(rows):
                fail("count = %d but the recipe has only %d rows." % (n, len(rows)))
            rows = rows[:n]
        if not rows:
            fail("Recipe is empty: give a list of [suffix, view template name, kind].")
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
            return None, u"no ceiling plan found for level %s" % (src.GenLevel.Name if src.GenLevel else "?")
        bb = src.CropBox
        t = bb.Transform
        a, b = t.OfPoint(bb.Min), t.OfPoint(bb.Max)
        p1 = DB.XYZ(min(a.X, b.X), min(a.Y, b.Y), 0)
        p2 = DB.XYZ(max(a.X, b.X), max(a.Y, b.Y), 0)
        v = DB.ViewSection.CreateCallout(doc, parent.Id, parent.GetTypeId(), p1, p2)
        log.append(u"Ceiling view made as a new callout on '%s' (tags/dimensions not copied)." % parent.Name)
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

    def grid_layout(sizes, ext, L, B, R, T, gap, title_h, annot):
        # Even grid; columns/rows chosen with the minimum room `annot` around each crop,
        # then per axis the room grows towards `ext` (bubble reach) as far as the sheet allows.
        # Returns the sheet point (mm) for each crop region's centre.
        n = len(sizes)
        w0 = max(w for w, _ in sizes)
        h0 = max(h for _, h in sizes)
        cw = w0 + 2 * annot
        ch = h0 + 2 * annot + title_h
        W, H = R - L, T - B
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
            log.append("Views don't fit on one sheet: grid %d x %d mm vs drawing area %d x %d mm. "
                       "Use a smaller scale or crop." % (gw, gh, W, H))
        cols, rows = pick
        ax_fit = ((W - (cols - 1) * gap) / float(cols) - w0) / 2.0
        ay_fit = ((H - (rows - 1) * gap) / float(rows) - h0 - title_h) / 2.0
        ax = max(annot, min(ext[0], ax_fit))
        ay = max(annot, min(ext[1], ay_fit))
        cw, ch = w0 + 2 * ax, h0 + 2 * ay + title_h
        gw, gh = cols * cw + (cols - 1) * gap, rows * ch + (rows - 1) * gap
        if ext[0] > ax + gap / 2.0:
            log.append("Side bubbles/heads reach %d mm outside the crops; only %d mm + gap fits, "
                       "so side-by-side views may touch until your template hides them." % (ext[0], ax))
        if ext[1] > ay + gap / 2.0:
            log.append("Top/bottom bubbles/heads reach %d mm outside the crops; only %d mm + gap fits, "
                       "so stacked views may touch until your template hides them." % (ext[1], ay))
        x0 = L + (W - gw) / 2.0
        y0 = T - max(0.0, (H - gh) / 2.0)
        out = []
        for i in range(n):
            r, c = i // cols, i % cols
            cx = x0 + c * (cw + gap) + cw / 2.0                   # cell centre (x)
            cy = y0 - r * (ch + gap) - (ch - title_h) / 2.0       # centre of the part above the title band
            out.append((cx, cy))
        log.append("Layout: %d column(s) x %d row(s), room around each crop %d mm (sides) / %d mm (top-bottom)."
                   % (cols, rows, ax, ay))
        return out

    # -----------------------------------------------------------------------
    # Lookups (read-only) before the transaction
    # -----------------------------------------------------------------------
    views = all_views(doc)
    copy_from = host = None
    if cfg.get("copy_from_id"):
        # "same callout on another level": a new callout with the same crop is made on host_plan
        copy_from = doc.GetElement(eid(cfg["copy_from_id"]))
        if copy_from is None or not isinstance(copy_from, DB.View) or not copy_from.IsCallout:
            fail("Callout id %s (to copy) not found." % cfg["copy_from_id"])
        host = doc.GetElement(eid(cfg["host_plan_id"])) if cfg.get("host_plan_id") else None
        if host is None or not isinstance(host, DB.ViewPlan) or host.ViewType != DB.ViewType.FloorPlan:
            fail("Pick the floor plan that will hold the new callout.")
        who = owned_by_other(doc, host.Id)
        if who:
            fail(u"Plan '%s' is being edited by %s (worksharing). Ask them to sync / relinquish, "
                 u"or pick another plan." % (host.Name, who))
        src = None
    elif cfg.get("callout_id"):
        src = doc.GetElement(eid(cfg["callout_id"]))
        if src is None or not isinstance(src, DB.View) or not src.IsCallout:
            fail("Callout id %s not found." % cfg["callout_id"])
    elif cfg["callout"]:
        m = [v for v in views if v.Name == cfg["callout"]]
        if not m:
            fail(u"Callout not found: %s" % cfg["callout"])
        src = m[0]
    else:
        src = callout_from_context(doc, uidoc)
        if src is None:
            fail("Select the callout, open it, or give its name.")
    recipe = parse_recipe(cfg["recipe"])
    if not cfg["sheet_number"]:
        fail("Give a sheet number for the new sheet.")

    templates = {}
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        if v.IsTemplate:
            templates[v.Name] = v
    missing = [t for _, t, _ in recipe if t and t not in templates]
    if missing:
        fail(u"View templates not found: %s" % u", ".join(missing))

    tb_type = None
    for t in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_TitleBlocks).WhereElementIsElementType():
        tname = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString()
        if t.FamilyName == cfg["titleblock"] or u"%s : %s" % (t.FamilyName, tname) == cfg["titleblock"]:
            tb_type = t
            break
    if tb_type is None:
        fail(u"Title block not found: %s" % cfg["titleblock"])

    vp_type = None
    if cfg["viewport_type"]:
        for t in DB.FilteredElementCollector(doc).OfClass(DB.ElementType):
            if t.FamilyName == "Viewport" and t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString() == cfg["viewport_type"]:
                vp_type = t
                break
        if vp_type is None:
            log.append(u"Viewport type '%s' not found, kept the default." % cfg["viewport_type"])

    if sheet_number_exists(doc, cfg["sheet_number"]):
        fail(u"Sheet %s already exists. Give a new sheet number." % cfg["sheet_number"])

    taken_names = set(v.Name for v in views)
    if copy_from is not None:
        new_callout_name = unique_name(callout_name_for_level(copy_from, host.GenLevel), taken_names)
        base = cfg["name_base"] or new_callout_name
    else:
        base = cfg["name_base"] or src.Name
    mode = {"detailing": DB.ViewDuplicateOption.WithDetailing,
            "dependent": DB.ViewDuplicateOption.AsDependent,
            "plain": DB.ViewDuplicateOption.Duplicate}[cfg["duplicate_mode"]]
    scale = int(cfg["scale"] or 0)

    L, B, R, T = [float(x) for x in cfg["area_mm"]]
    mg = float(cfg["margin_mm"])
    L, B, R, T = L + mg, B + mg, R - mg, T - mg
    gap = float(cfg["gap_mm"])
    title_h = float(cfg["title_mm"])
    annot = float(cfg["annot_mm"])

    # -----------------------------------------------------------------------
    # One transaction: duplicate -> name -> template/scale -> sheet -> place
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
        if copy_from is not None:
            # new callout on the other level's plan: same crop rectangle, type, scale, template
            bb = copy_from.CropBox
            t = bb.Transform
            a, b = t.OfPoint(bb.Min), t.OfPoint(bb.Max)
            p1 = DB.XYZ(min(a.X, b.X), min(a.Y, b.Y), 0)
            p2 = DB.XYZ(max(a.X, b.X), max(a.Y, b.Y), 0)
            src = DB.ViewSection.CreateCallout(doc, host.Id, copy_from.GetTypeId(), p1, p2)
            src.Name = new_callout_name
            try:
                src.Scale = copy_from.Scale
            except Exception:
                pass
            if copy_from.ViewTemplateId != DB.ElementId.InvalidElementId and src.IsValidViewTemplate(copy_from.ViewTemplateId):
                src.ViewTemplateId = copy_from.ViewTemplateId
            doc.Regenerate()
            log.append(u"New callout '%s' made on plan '%s' (same area as '%s'; its tags/dimensions are not copied)."
                       % (src.Name, host.Name, copy_from.Name))

        new_views = []
        for suffix, tname, kind in recipe:
            tpl = templates.get(tname) if tname else None
            if not kind:
                kind = "ceiling" if (tpl is not None and tpl.ViewType == DB.ViewType.CeilingPlan) else "plan"
            name = unique_name(u"%s - %s" % (base, suffix), taken_names)
            if kind == "ceiling" and src.ViewType != DB.ViewType.CeilingPlan:
                v, err = make_ceiling_callout(src)
                if v is None:
                    log.append(u"Skipped '%s': %s." % (suffix, err))
                    continue
            else:
                if not src.CanViewBeDuplicated(mode):
                    log.append(u"Skipped '%s': this callout can't be duplicated that way." % suffix)
                    continue
                v = doc.GetElement(src.Duplicate(mode))
            v.Name = name
            if tpl is not None:
                if v.IsValidViewTemplate(tpl.Id):
                    v.ViewTemplateId = tpl.Id
                else:
                    log.append(u"'%s': template '%s' doesn't fit this view type, view kept without template." % (name, tname))
                    tpl = None
            if scale:
                try:
                    v.Scale = scale
                except Exception:
                    pass                       # scale is controlled by the template
            new_views.append((v, tname or "(none - add later)"))

        if not new_views:
            fail("No views were made (see notes): %s" % u" / ".join(log))
        mark("duplicate+template")

        doc.Regenerate()   # so scale/crop are applied before measuring
        mark("regenerate 1")

        # a template that controls scale wins over `scale`; only visible after the regenerate
        if scale:
            for v, tname in new_views:
                if v.Scale != scale:
                    log.append(u"'%s': scale 1:%d comes from template '%s' (not 1:%d)." % (v.Name, v.Scale, tname, scale))

        # layout: all views on one sheet, even grid on the crop regions
        crops = [crop_paper_mm(v) for v, _ in new_views]
        sizes = [(c[2] - c[0], c[3] - c[1]) for c in crops]
        ext = [0.0, 0.0]                               # how far bubbles/heads reach outside the crops
        for (v, _), cr in zip(new_views, crops):
            ol = outline_mm(v)
            ext[0] = max(ext[0], cr[0] - ol[0], ol[2] - cr[2])
            ext[1] = max(ext[1], cr[1] - ol[1], ol[3] - cr[3])
        slots = grid_layout(sizes, ext, L, B, R, T, gap, title_h, annot)

        # the sheet
        sh = DB.ViewSheet.Create(doc, tb_type.Id)
        sh.SheetNumber = cfg["sheet_number"]
        sh.Name = cfg["sheet_name"] or base
        for pname, pval in (cfg.get("sheet_params") or {}).items():
            if pval is None or pval == "":
                continue
            p = sh.LookupParameter(pname)
            if p is None:
                log.append(u"Sheet parameter '%s' not found, not set." % pname)
            elif p.IsReadOnly:
                log.append(u"Sheet parameter '%s' is read-only, not set." % pname)
            elif p.StorageType == DB.StorageType.String:
                p.Set(pval)
            else:
                try:
                    p.SetValueString(pval)
                except Exception:
                    log.append(u"Sheet parameter '%s' couldn't take '%s'." % (pname, pval))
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
        # Speed: create all viewports first, regenerate ONCE, then nudge only the ones that
        # landed more than 0.1 mm off (a regenerate per viewport cost about 0.6 s each).
        placed = []
        for (v, tname), (sx, sy), cr in zip(new_views, slots, crops):
            if not DB.Viewport.CanAddViewToSheet(doc, sh.Id, v.Id):
                log.append(u"'%s' can't be placed on a sheet (already placed?)." % v.Name)
                continue
            ol = outline_mm(v)
            off_x = (cr[0] + cr[2]) / 2.0 - (ol[0] + ol[2]) / 2.0
            off_y = (cr[1] + cr[3]) / 2.0 - (ol[1] + ol[3]) / 2.0
            bx, by = ox + sx - off_x, oy + sy - off_y   # box centre on the sheet (mm)
            vp = DB.Viewport.Create(doc, sh.Id, v.Id, DB.XYZ(bx / FT, by / FT, 0))
            if vp_type is not None:
                vp.ChangeTypeId(vp_type.Id)
            placed.append((vp, bx, by))
        doc.Regenerate()
        nudged = 0
        for vp, bx, by in placed:
            c = vp.GetBoxCenter()
            if abs(c.X * FT - bx) > 0.1 or abs(c.Y * FT - by) > 0.1:
                vp.SetBoxCenter(DB.XYZ(bx / FT, by / FT, 0))
                nudged += 1
        timing.append(("nudged", nudged))
        for (v, tname), (sx, sy), cr in zip(new_views, slots, crops):
            if not any(p[0].ViewId == v.Id for p in placed):
                continue
            created.append({
                "view": v.Name,
                "template": tname,
                "scale": "1:%d" % v.Scale,
                "crop_centre_mm": [int(round(sx)), int(round(sy))],
                "crop_size_mm": [int(round(cr[2] - cr[0])), int(round(cr[3] - cr[1]))],
            })
        mark("place viewports")

        tx.Commit()
        mark("commit")
        for w in sorted(set(revit_warnings)):
            log.append(u"Revit warning (not shown as a pop-up): %s" % w)
    except Exception:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()
        raise

    return {
        "source_callout": src.Name,
        "sheet": u"%s  %s" % (cfg["sheet_number"], cfg["sheet_name"] or base),
        "sheet_id": int(sh.Id.Value),
        "views_created": created,
        "notes": log,
        "timing_s": timing,
    }
