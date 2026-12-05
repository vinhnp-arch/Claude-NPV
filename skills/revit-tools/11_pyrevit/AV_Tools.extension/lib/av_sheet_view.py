# -*- coding: utf-8 -*-
"""
Quản lý Sheet & View - engine (no UI)
=====================================
v0.1 (2026-11-25, user: "a tool for managing sheets and views"; user choices: browse + problems, batch rename /
renumber, batch edit settings, duplicate sheets; unused views / empty sheets are LISTED ONLY, never deleted).

Phase A (this version) = READ-ONLY:
  scan(doc, opts)              -> {"sheets": [row], "views": [row], "counts": {...}, "timing_s": float}
  problems are put on each row ("problems": [code, ...]) by scan() via check_sheet() / check_view()
  export_csv(data, path, lang) -> writes a UTF-8 (BOM) CSV of the rows shown, returns the row count
Nothing in phase A changes the model.

Phase B (v0.2) = RENAME / RENUMBER (modifies, only from apply_rename):
  rename_text(text, rule)                -> new text (pure): drop "Copy n", find / replace, add before / after, CAPITALS
  plan_rename(data, mode, targets, rule) -> {"items": [{id, old, new, status, ...}], "counts"} (pure): collision
                                            check over the WHOLE model (sheet numbers unique; view names unique per
                                            view type), bad characters, ISO numbers per folder (av_naming)
  apply_rename(doc, plan, mode, field, dry) -> one Transaction (= one Ctrl+Z), two passes through temporary names so
                                            swaps work; any error -> everything rolled back; worksharing: items owned
                                            by someone else are skipped. Never saves / syncs.
Phases C-D (settings / duplicate) will add more plan_* / apply_*.

Rules:
  - Never reads View.Outline / GetBoxOutline (that makes Revit draw the views: 11-38 s per sheet, see 18_).
  - Company naming from av_naming (mirror of references/02_naming.md); covers / drawing lists (numbers without a
    letter prefix such as 0, 01, ..., +++) are listed but never flagged (02_naming N3).
  - Python 2/3 (button = IronPython 2.7, agent = CPython): no f-strings, no all(<generator>).
"""
import re
import time

try:
    from pyrevit.api import DB
except Exception:
    try:
        from pyrevit import DB
    except Exception:                      # plain Dynamo / tests without pyRevit
        DB = None

import av_naming as N

VERSION = "0.2"

SHEET_PARAMS = [u"Lọc Giai Đoạn Hồ Sơ", u"Lọc Thư Mục Sheet", u"STT"]   # same as av_dan_trang.SHEET_PARAMS
P_SET, P_FOLDER = SHEET_PARAMS[0], SHEET_PARAMS[1]

# view kinds (ViewType names) grouped for the window chips
KIND_GROUPS = [
    ("plan", ["FloorPlan", "AreaPlan", "EngineeringPlan"]),
    ("ceiling", ["CeilingPlan"]),
    ("section", ["Section"]),
    ("elevation", ["Elevation"]),
    ("detail", ["Detail"]),
    ("drafting", ["DraftingView"]),
    ("3d", ["ThreeD", "Walkthrough", "Rendering"]),
    ("legend", ["Legend"]),
    ("schedule", ["Schedule", "PanelSchedule", "ColumnSchedule"]),
]
SKIP_TYPES = set(["ProjectBrowser", "SystemBrowser", "Internal", "Undefined", "DrawingSheet", "Report",
                  "CostReport", "LoadsReport", "PresureLossReport", "SystemsAnalysisReport"])
# kinds that count for "not on any sheet" by default (3D, legends, schedules: option, off)
NOT_ON_SHEET_DEFAULT = ["plan", "ceiling", "section", "elevation", "detail", "drafting"]
# kinds that should have a view template once they are on a sheet
TEMPLATE_GROUPS = set(["plan", "ceiling", "section", "elevation", "detail"])

# Autodesk default template names (R3), same list as 06_qa-check/check_standard.py DEFAULT_PATTERNS
DEFAULT_PATTERNS = [
    "Generic", "Exterior -", "Interior -", "Basic Wall", "Foundation", "Retaining -",
    "Architectural ", "Structural ", "Site Plan", "Site Section", "Export to Civil",
    "Default", "Target (Project)",
]

SHEET_NUM_RE = re.compile(r"^([A-Z]+)\.(\d{2,3})\.(\d{2,3})$")
LETTER_START_RE = re.compile(r"^[A-Za-z]")

# problem code -> (level, EN short, VI short, EN long, VI long). level: bad (red) | warn (orange) | info (grey)
PROBLEMS = {
    # sheets
    "EMPTY": ("warn", u"empty", u"trống",
              u"No view or schedule on the sheet (listed only; delete it by hand if unused).",
              u"Sheet không có view hay bảng thống kê (chỉ liệt kê; xoá tay nếu không dùng)."),
    "PARAM_EMPTY": ("bad", u"folder empty", u"thiếu thư mục",
                    u"'Lọc Giai Đoạn Hồ Sơ' / 'Lọc Thư Mục Sheet' empty: the browser may hide the sheet.",
                    u"'Lọc Giai Đoạn Hồ Sơ' / 'Lọc Thư Mục Sheet' trống: trình duyệt có thể ẩn sheet."),
    "NUMBER": ("warn", u"number", u"số hiệu",
               u"Number is not <Prefix>.NN.NN with a prefix AC / AS / AF / AFF / ACD (02_naming N3).",
               u"Số hiệu không theo <Tiền tố>.NN.NN với tiền tố AC / AS / AF / AFF / ACD (02_naming N3)."),
    "FOLDER": ("warn", u"folder ≠ number", u"thư mục ≠ số",
               u"First NN of the number differs from the folder 'Lọc Thư Mục Sheet', or the folder is not in "
               u"the list of that stage (02_naming N6).",
               u"NN đầu của số hiệu khác thư mục 'Lọc Thư Mục Sheet', hoặc thư mục không có trong danh sách "
               u"của giai đoạn (02_naming N6)."),
    "SET": ("warn", u"drawing set", u"bộ hồ sơ",
            u"'Lọc Giai Đoạn Hồ Sơ' differs from the stage of the prefix (02_naming N6).",
            u"'Lọc Giai Đoạn Hồ Sơ' khác giai đoạn của tiền tố (02_naming N6)."),
    # info only (grey): multi-page sets share one name on purpose (P4: 96 sheets)
    "DUP_NAME": ("info", u"same name", u"trùng tên",
                 u"Another sheet has the same name (fine for a multi-page set).",
                 u"Có sheet khác cùng tên (bình thường với bộ nhiều trang)."),
    # views
    "NOT_ON_SHEET": ("warn", u"not on sheet", u"chưa lên sheet",
                     u"Not placed on any sheet (listed only; delete it by hand if unused).",
                     u"Chưa đặt lên sheet nào (chỉ liệt kê; xoá tay nếu không dùng)."),
    "NO_TEMPLATE": ("warn", u"no template", u"không template",
                    u"On a sheet without a view template.", u"Đã lên sheet nhưng không có view template."),
    "WRONG_TEMPLATE": ("warn", u"template ≠ folder", u"template ≠ thư mục",
                       u"The template is not one of the sheet folder's templates (02_naming N5). Location "
                       u"plans may use another one on purpose.",
                       u"Template không thuộc thư mục của sheet (02_naming N5). Mặt bằng vị trí có thể cố ý "
                       u"dùng template khác."),
    "DEFAULT_TEMPLATE": ("warn", u"Autodesk template", u"template Autodesk",
                         u"Uses an Autodesk default template (Revit standard R3).",
                         u"Dùng template mặc định của Autodesk (tiêu chuẩn Revit R3)."),
    # both
    "NAME": ("warn", u"name style", u"kiểu tên",
             u"Name not in capitals or without accents (02_naming N4 / N7).",
             u"Tên không viết hoa hoặc không dấu (02_naming N4 / N7)."),
    "COPY": ("warn", u"'Copy'", u"'Copy'",
             u"Revit's 'Copy n' is still in the name.", u"Tên còn chữ 'Copy n' của Revit."),
}
SHEET_CODES = ["PARAM_EMPTY", "EMPTY", "NUMBER", "FOLDER", "SET", "NAME", "COPY", "DUP_NAME"]
VIEW_CODES = ["NOT_ON_SHEET", "NO_TEMPLATE", "WRONG_TEMPLATE", "DEFAULT_TEMPLATE", "NAME", "COPY"]
ISO_CODES = set(["NUMBER", "FOLDER", "SET", "WRONG_TEMPLATE", "NAME"])     # off when "Follow ISO" is off

DEFAULT_OPTS = {
    "iso": True,                                  # company naming checks (02_naming)
    "not_on_sheet_kinds": NOT_ON_SHEET_DEFAULT,   # kind groups flagged when not on a sheet
    "name_only_on_sheets": True,                  # caps / accents only for views on sheets (working views free)
}


# ---------------------------------------------------------------------------------------------- small helpers
def _iid(eid):
    """Plain int of an ElementId (Revit 2024+ .Value, older .IntegerValue)."""
    try:
        return int(eid.Value)
    except Exception:
        return int(eid.IntegerValue)


def eid(x):
    from System import Int64
    return DB.ElementId(Int64(int(x)))


def _str(x):
    return x if x is not None else u""


def _name(el):
    """Element name; type names via SYMBOL_NAME_PARAM (Element.Name gave '?' inside libs in IronPython)."""
    if el is None:
        return u""
    try:
        p = el.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
        if p is not None and p.AsString():
            return p.AsString()
    except Exception:
        pass
    try:
        return el.Name or u""
    except Exception:
        return u""


def kind_group(view_type_name):
    for g, names in KIND_GROUPS:
        if view_type_name in names:
            return g
    return "other"


def looks_default(name):
    n = name or u""
    up = n.upper()
    if up.startswith("AV_") or up.startswith("AV.") or up.startswith("AV-"):
        return False
    for p in DEFAULT_PATTERNS:
        if n.startswith(p) or p in n:
            return True
    return False


def parse_number(number):
    """'ACD.04.01' -> ('ACD', '04', '01'); anything else -> None."""
    m = SHEET_NUM_RE.match(number or u"")
    return (m.group(1), m.group(2), m.group(3)) if m else None


def is_cover_number(number):
    """Covers / drawing lists (0, 01, 02, 03, ..., +++): no letter at the start. Listed, never flagged (N3)."""
    return not LETTER_START_RE.match(number or u"")


COPY_RE = r"\bcopy\s*\d*\b"


def name_style_bad(name):
    """Caps / accents warning of av_naming, with Revit's 'Copy n' taken out first (that one is its own code)."""
    w = N.name_warnings(re.sub(COPY_RE, u"", name or u"", flags=re.I).strip())
    return "caps" in w or "accents" in w


def problem_text(code, lang="en", long=False):
    p = PROBLEMS.get(code)
    if p is None:
        return code
    k = (3 if long else 1) + (1 if lang == "vi" else 0)
    return p[k]


def problem_level(code):
    p = PROBLEMS.get(code)
    return p[0] if p else "warn"


def row_level(row):
    """'bad' | 'warn' | 'ok' for a row from its problems ('info' codes leave a row OK)."""
    lvl = "ok"
    for c in row.get("problems") or []:
        pl = problem_level(c)
        if pl == "bad":
            return "bad"
        if pl == "warn":
            lvl = "warn"
    return lvl


# ---------------------------------------------------------------------------------------------- checks (pure)
def check_sheet(row, opts, dup_names):
    """Problem codes of one sheet row (pure: the row holds everything)."""
    out = []
    iso = opts.get("iso", True)
    num = row["number"]
    cover = is_cover_number(num)
    params = row.get("params") or {}
    # browser folders: only when the model has those parameters
    if row.get("has_params") and (not params.get(P_SET) or not params.get(P_FOLDER)):
        out.append("PARAM_EMPTY")
    if not cover and row.get("n_views", 0) == 0 and row.get("n_schedules", 0) == 0 and row.get("n_other", 0) == 0 \
            and not row.get("placeholder"):
        out.append("EMPTY")
    if iso and not cover:
        parsed = parse_number(num)
        st = N.stage(parsed[0]) if parsed else None
        if parsed is None or st is None:
            out.append("NUMBER")
        else:
            folder = params.get(P_FOLDER) or u""
            if folder:
                folder = N.OLD_SPELLING.get(folder, folder)
                known = N.FOLDERS.get(parsed[0]) or []
                if N.folder_code(folder) != parsed[1] or (known and folder not in known):
                    out.append("FOLDER")
            dset = params.get(P_SET) or u""
            if st[2] and dset and dset != st[2]:
                out.append("SET")
    if iso and not cover and name_style_bad(row["name"]):
        out.append("NAME")
    if re.search(COPY_RE, row["name"] or u"", re.I):
        out.append("COPY")
    if dup_names.get(row["name"], 0) > 1 and not cover:
        out.append("DUP_NAME")
    return out


def check_view(row, opts, sheets_by_id):
    """Problem codes of one view row (pure)."""
    out = []
    iso = opts.get("iso", True)
    grp = row["group"]
    on = row.get("sheet_ids") or []
    system = (row["name"] or u"").startswith(u"{")          # {3D}, {Section ...}: Revit working views
    if not on and not system and grp in set(opts.get("not_on_sheet_kinds") or []) and not row.get("used_by_dependent"):
        out.append("NOT_ON_SHEET")
    if on and grp in TEMPLATE_GROUPS:
        if not row.get("template"):
            out.append("NO_TEMPLATE")
        else:
            if looks_default(row["template"]):
                out.append("DEFAULT_TEMPLATE")
            elif iso:
                s = sheets_by_id.get(on[0])
                parsed = parse_number(s["number"]) if s else None
                folder = ((s or {}).get("params") or {}).get(P_FOLDER) or u""
                if parsed and folder and N.stage(parsed[0]) and N.stage(parsed[0])[3] and N.folder_code(folder) \
                        and N.FOLDERS.get(parsed[0]) and not N.template_matches(row["template"], parsed[0], folder):
                    # folders without templates (ACD 23 / AF 08 "other") are skipped below
                    code = N.folder_code(folder)
                    if not (parsed[0] == "ACD" and code == "23") and not (parsed[0] in ("AF", "AFF") and code == "08"):
                        out.append("WRONG_TEMPLATE")
    if not system and (on or not opts.get("name_only_on_sheets", True)) and iso and name_style_bad(row["name"]):
        out.append("NAME")
    if not system and re.search(COPY_RE, row["name"] or u"", re.I):
        out.append("COPY")
    return out


def apply_checks(data, opts=None):
    """(Re)computes the problems of every row with `opts` (pure; the window calls it when the ISO switch or
    the kinds change, no model read)."""
    o = dict(DEFAULT_OPTS)
    o.update(opts or {})
    dup = {}
    for s in data["sheets"]:
        dup[s["name"]] = dup.get(s["name"], 0) + 1
    by_id = {}
    for s in data["sheets"]:
        by_id[s["id"]] = s
    counts = {}
    for s in data["sheets"]:
        s["problems"] = check_sheet(s, o, dup)
        for c in s["problems"]:
            counts["sheet:" + c] = counts.get("sheet:" + c, 0) + 1
    for v in data["views"]:
        v["problems"] = check_view(v, o, by_id)
        for c in v["problems"]:
            counts["view:" + c] = counts.get("view:" + c, 0) + 1
    data["counts"] = counts
    data["opts"] = o
    data["iso_share"] = iso_share(data["sheets"])
    return data


def iso_share(sheets):
    """(sheet numbers following <Prefix>.NN.NN with a known prefix, sheets that are not covers / lists).
    An older project (e.g. P4 'A.CD.0101') scores 0: the window then suggests switching the ISO checks off."""
    ok, total = 0, 0
    for s in sheets:
        if is_cover_number(s["number"]):
            continue
        total += 1
        p = parse_number(s["number"])
        if p and N.stage(p[0]):
            ok += 1
    return ok, total


# ---------------------------------------------------------------------------------------------- read (model)
def _sheet_param_values(sheet, has):
    vals = {}
    for pn in SHEET_PARAMS:
        p = sheet.LookupParameter(pn)
        if p is None:
            continue
        has[0] = True
        try:
            v = p.AsString() if p.StorageType == DB.StorageType.String else p.AsValueString()
        except Exception:
            v = None
        vals[pn] = v or u""
    return vals


def scan(doc, opts=None):
    """READ-ONLY. All sheets and views of `doc` as plain rows, with their problems.
    sheet row: id, number, name, placeholder, titleblock, params {name: value}, has_params, n_views,
               n_schedules, view_ids, problems
    view row:  id, name, type (ViewType name), group, level, scale, template, template_id, sheet_ids,
               sheet_numbers, dependent_of, used_by_dependent, problems"""
    t0 = time.time()
    sheets, views = [], []
    by_sheet = {}
    # title blocks by sheet
    tbs = {}
    for tb in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_TitleBlocks) \
            .WhereElementIsNotElementType():
        try:
            sym = tb.Symbol
            lab = u"%s : %s" % (sym.FamilyName, _name(sym))
        except Exception:
            lab = u"?"
        tbs.setdefault(_iid(tb.OwnerViewId), []).append(lab)
    # sheets
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        try:
            has = [False]
            row = {"id": _iid(s.Id), "number": _str(s.SheetNumber), "name": _str(s.Name),
                   "placeholder": bool(s.IsPlaceholder), "titleblock": u", ".join(tbs.get(_iid(s.Id), [])),
                   "params": _sheet_param_values(s, has), "n_views": 0, "n_schedules": 0, "view_ids": []}
            row["has_params"] = has[0]
            sheets.append(row)
            by_sheet[row["id"]] = row
        except Exception:
            continue
    # what is placed where (viewports + schedules); no outlines read
    on_sheets = {}                    # view id -> [sheet id]
    for vp in DB.FilteredElementCollector(doc).OfClass(DB.Viewport):
        try:
            sid, vid = _iid(vp.SheetId), _iid(vp.ViewId)
        except Exception:
            continue
        on_sheets.setdefault(vid, []).append(sid)
        if sid in by_sheet:
            by_sheet[sid]["n_views"] += 1
            by_sheet[sid]["view_ids"].append(vid)
    for si in DB.FilteredElementCollector(doc).OfClass(DB.ScheduleSheetInstance):
        try:
            if si.IsTitleblockRevisionSchedule:
                continue
            sid, vid = _iid(si.OwnerViewId), _iid(si.ScheduleId)
        except Exception:
            continue
        on_sheets.setdefault(vid, []).append(sid)
        if sid in by_sheet:
            by_sheet[sid]["n_schedules"] += 1
            by_sheet[sid]["view_ids"].append(vid)
    # sheets without views / schedules: anything drawn straight on the sheet (text, lines, images, CAD)?
    # A sheet-scoped collector is cheap here (P4: 0.04 s per sheet) because there is no view to draw.
    tb_cat = int(DB.BuiltInCategory.OST_TitleBlocks)
    for row in sheets:
        row["n_other"] = 0
        if row["n_views"] or row["n_schedules"]:
            continue
        try:
            for el in DB.FilteredElementCollector(doc, eid(row["id"])).WhereElementIsNotElementType():
                cat = el.Category
                if cat is not None and _iid(cat.Id) == tb_cat:
                    continue
                row["n_other"] += 1
        except Exception:
            row["n_other"] = -1                 # unknown: never called empty
    # views
    tpl_names = {}
    dep_parent = {}
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        try:
            if v.IsTemplate:
                continue
            vt = v.ViewType.ToString()
            if vt in SKIP_TYPES:
                continue
            if isinstance(v, DB.ViewSchedule):
                try:
                    if v.IsTitleblockRevisionSchedule or v.IsInternalKeynoteSchedule:
                        continue
                except Exception:
                    pass
            vid = _iid(v.Id)
            tid = v.ViewTemplateId
            tname = u""
            tiid = None
            if tid is not None and tid != DB.ElementId.InvalidElementId:
                tiid = _iid(tid)
                if tiid not in tpl_names:
                    tpl_names[tiid] = _name(doc.GetElement(tid))
                tname = tpl_names[tiid]
            lvl = u""
            try:
                if v.GenLevel is not None:
                    lvl = v.GenLevel.Name
            except Exception:
                pass
            scale = None
            try:
                scale = None if kind_group(vt) == "schedule" else int(v.Scale)
            except Exception:
                scale = None
            dep = None
            try:
                pid = v.GetPrimaryViewId()
                if pid is not None and pid != DB.ElementId.InvalidElementId:
                    dep = _iid(pid)
                    dep_parent.setdefault(dep, []).append(vid)
            except Exception:
                pass
            sids = on_sheets.get(vid, [])
            views.append({"id": vid, "name": _str(v.Name), "type": vt, "group": kind_group(vt), "level": lvl,
                          "scale": scale, "template": tname, "template_id": tiid, "sheet_ids": list(sids),
                          "sheet_numbers": [by_sheet[x]["number"] for x in sids if x in by_sheet],
                          "dependent_of": dep, "used_by_dependent": False})
        except Exception:
            continue
    # a parent view is "used" when one of its dependent views is on a sheet
    by_view = {}
    for r in views:
        by_view[r["id"]] = r
    for pid, kids in dep_parent.items():
        par = by_view.get(pid)
        if par is None:
            continue
        for k in kids:
            if by_view.get(k) and by_view[k]["sheet_ids"]:
                par["used_by_dependent"] = True
                break
    sheets.sort(key=lambda r: natural_key(r["number"]))
    views.sort(key=lambda r: (r["group"], natural_key(r["name"])))
    data = {"version": VERSION, "doc": _str(doc.Title), "sheets": sheets, "views": views}
    apply_checks(data, opts)
    data["timing_s"] = round(time.time() - t0, 2)
    return data


def natural_key(s):
    parts = re.split(r"(\d+)", s or u"")
    out = []
    for p in parts:
        out.append((0, int(p), u"") if p.isdigit() else (1, 0, p.lower()))
    return out


# ---------------------------------------------------------------------------------------------- filters (pure)
def filter_rows(data, mode, codes=None, search=u"", groups=None, prefixes=None, folder=None, on_sheet=None,
                only_problems=False):
    """Rows of `mode` ('sheets' | 'views') passing the window filters. codes: problem codes, a row passes when it
    has any of them (empty = no problem filter)."""
    q = (search or u"").strip().lower()
    want = set(codes or [])
    out = []
    for r in data[mode]:
        if only_problems and not r.get("problems"):
            continue
        if want:
            hit = False
            for c in r.get("problems") or []:
                if c in want:
                    hit = True
                    break
            if not hit:
                continue
        if mode == "sheets":
            if prefixes:
                p = parse_number(r["number"])
                pre = p[0] if p else (u"" if is_cover_number(r["number"]) else u"?")
                if pre not in prefixes:
                    continue
            if folder and (r.get("params") or {}).get(P_FOLDER, u"") != folder:
                continue
            text = u"%s %s %s" % (r["number"], r["name"], (r.get("params") or {}).get(P_FOLDER, u""))
        else:
            if groups and r["group"] not in groups:
                continue
            if on_sheet is True and not r["sheet_ids"]:
                continue
            if on_sheet is False and r["sheet_ids"]:
                continue
            text = u"%s %s %s %s" % (r["name"], r["level"], r["template"], u" ".join(r["sheet_numbers"]))
        if q and q not in text.lower():
            continue
        out.append(r)
    return out


def code_counts(rows):
    out = {}
    for r in rows:
        for c in r.get("problems") or []:
            out[c] = out.get(c, 0) + 1
    return out


# ---------------------------------------------------------------------------------------------- export
def _csv_cell(v):
    s = u"%s" % ("" if v is None else v)
    if u'"' in s or u"," in s or u"\n" in s or u";" in s:
        s = u'"' + s.replace(u'"', u'""') + u'"'
    return s


def csv_text(rows, mode, lang="en"):
    """CSV text of `rows` (one line per row; problems as plain words)."""
    vi = lang == "vi"
    if mode == "sheets":
        head = [u"Số hiệu" if vi else u"Number", u"Tên" if vi else u"Name", u"Khung tên" if vi else u"Title block",
                P_SET, P_FOLDER, u"Số view" if vi else u"Views", u"Số bảng" if vi else u"Schedules",
                u"Mức" if vi else u"Level", u"Vấn đề" if vi else u"Problems", u"Id"]
    else:
        head = [u"Tên view" if vi else u"View name", u"Loại" if vi else u"Type", u"Tầng" if vi else u"Level",
                u"Tỉ lệ" if vi else u"Scale", u"Template", u"Sheet", u"Mức" if vi else u"Level",
                u"Vấn đề" if vi else u"Problems", u"Id"]
    lines = [u",".join([_csv_cell(h) for h in head])]
    for r in rows:
        probs = u"; ".join([problem_text(c, lang, True) for c in r.get("problems") or []])
        lvl = row_level(r)
        if mode == "sheets":
            pr = r.get("params") or {}
            cells = [r["number"], r["name"], r.get("titleblock"), pr.get(P_SET, u""), pr.get(P_FOLDER, u""),
                     r.get("n_views", 0), r.get("n_schedules", 0), lvl, probs, r["id"]]
        else:
            cells = [r["name"], r["type"], r["level"], (u"1:%d" % r["scale"]) if r.get("scale") else u"",
                     r["template"], u" ".join(r["sheet_numbers"]), lvl, probs, r["id"]]
        lines.append(u",".join([_csv_cell(c) for c in cells]))
    return u"\r\n".join(lines) + u"\r\n"


def export_csv(rows, mode, path, lang="en"):
    """Writes the CSV (UTF-8 with BOM so Excel shows Vietnamese) at `path`, chosen by the user. -> rows written.
    Opened, written and closed in one go (IronPython io.open + flush once left an empty file)."""
    import io
    text = csv_text(rows, mode, lang)
    f = io.open(path, "w", encoding="utf-8-sig", newline=u"")
    try:
        f.write(text)
    finally:
        f.close()
    return len(rows)


# ============================================================================================== phase B: rename
# Characters Revit refuses in view names and sheet numbers.
BAD_CHARS = u"\\:{}[]|;<>?`~"
RN_FIELDS = ("name", "number")                    # sheets: name or number; views: name only
ISO_PREFIXES = ["ACD", "AF", "AFF"]               # stages with known folders (av_naming.stage_usable)

# status -> (level, EN, VI). level: ok = will change, info = left as it is, bad = can't change (shown red)
RN_STATUS = {
    "change": ("ok", u"will change", u"sẽ đổi"),
    "same": ("info", u"no change", u"không đổi"),
    "conflict": ("bad", u"already used", u"bị trùng"),
    "bad_char": ("bad", u"character Revit refuses (\\ : { } [ ] | ; < > ? ` ~)",
                 u"ký tự Revit không nhận (\\ : { } [ ] | ; < > ? ` ~)"),
    "empty": ("bad", u"empty", u"rỗng"),
    "system": ("info", u"Revit working view, left as it is", u"view tạm của Revit, giữ nguyên"),
    "cover": ("info", u"cover / list, left as it is", u"bìa / danh mục, giữ nguyên"),
    "no_folder": ("bad", u"no 'Lọc Thư Mục Sheet' (NN. …)", u"thiếu 'Lọc Thư Mục Sheet' (NN. …)"),
    "owned": ("bad", u"borrowed by another user", u"người khác đang mượn"),
}
# Removing Revit's "Copy n": the number goes with it even when "_h" follows ("HẦM 3 Copy 1_h" -> "HẦM 3_h", P4),
# never a word that only starts with copy ("COPYRIGHT").
DROP_COPY_RE = r"\s*\bcopy(?:\s*\d+)?(?![^\W_])"
RN_ORDER = ["change", "conflict", "bad_char", "empty", "no_folder", "owned", "same", "cover", "system"]


def rn_text(status, lang="en"):
    s = RN_STATUS.get(status)
    return (s[2] if lang == "vi" else s[1]) if s else status


def rn_level(status):
    s = RN_STATUS.get(status)
    return s[0] if s else "bad"


def empty_rule():
    return {"field": "name", "find": u"", "replace": u"", "match_case": False, "before": u"", "after": u"",
            "upper": False, "drop_copy": False, "tidy": False, "iso": u""}


def rule_active(rule):
    """True when the rule would change anything at all."""
    r = rule or {}
    return bool(r.get("find") or r.get("before") or r.get("after") or r.get("upper") or r.get("drop_copy")
                or r.get("tidy") or r.get("iso"))


def rename_text(text, rule):
    """New text from `rule` (pure). Order: drop 'Copy n' -> find / replace -> add before / after -> CAPITALS ->
    tidy spaces. Find is plain text (no wildcards); 'match_case' off = any case."""
    s = text or u""
    r = rule or {}
    tidy = bool(r.get("tidy"))
    if r.get("drop_copy"):
        s = re.sub(DROP_COPY_RE, u"", s, flags=re.I | re.U)
        tidy = True
    find = r.get("find") or u""
    if find:
        rep = r.get("replace") or u""
        if r.get("match_case"):
            s = s.replace(find, rep)
        else:
            s = re.sub(re.escape(find), lambda _m: rep, s, flags=re.I)     # lambda: no '\1' tricks in rep
    s = (r.get("before") or u"") + s + (r.get("after") or u"")
    if r.get("upper"):
        s = s.upper()
    if tidy:
        s = re.sub(u"[ \t]{2,}", u" ", s).strip()
    return s


def _rn_label(row, mode):
    if mode == "sheets":
        return u"%s  %s" % (row["number"], row["name"])
    return u"%s (%s)" % (row["name"], row["type"])


def _folder_of(row):
    f = (row.get("params") or {}).get(P_FOLDER, u"") or u""
    return N.OLD_SPELLING.get(f, f)


def plan_rename(data, mode, targets, rule):
    """Before / after of every target row (pure, no model read). Collisions are checked against the WHOLE model:
    sheet numbers unique; view names unique per view type (case ignored: Cần xác nhận lại whether Revit ignores
    case too; treating 'A' and 'a' as the same is the safe side). A row that would clash keeps its old value and is
    marked 'conflict' (repeated until nothing clashes, so swaps inside the targets are fine).
    rule["iso"] = 'ACD' | 'AF' | 'AFF' (sheet numbers only): each target gets <prefix>.<NN of its folder>.<next free>,
    in the targets' current number order; numbers of the targets themselves count as free."""
    r = dict(empty_rule())
    r.update(rule or {})
    field = r.get("field") if (mode == "sheets" and r.get("field") in RN_FIELDS) else "name"
    iso = r.get("iso") or u""
    if not (mode == "sheets" and field == "number"):
        iso = u""
    tids = set([t["id"] for t in targets])
    order = list(targets)
    if iso:
        order.sort(key=lambda x: natural_key(x["number"]))
    items = []
    taken = []                     # ISO: numbers held by rows that keep theirs
    if iso:
        for row in data["sheets"]:
            if row["id"] not in tids or is_cover_number(row["number"]) or not N.folder_code(_folder_of(row)):
                taken.append(row["number"])
    for row in order:
        old = row[field] or u""
        it = {"id": row["id"], "old": old, "new": old, "status": "change", "type": row.get("type", u""),
              "label": _rn_label(row, mode), "with": u""}
        if mode == "views" and (row["name"] or u"").startswith(u"{"):
            it["status"] = "system"
        elif iso:
            folder = _folder_of(row)
            if is_cover_number(old):
                it["status"] = "cover"
            elif not N.folder_code(folder):
                it["status"] = "no_folder"
            else:
                it["new"] = N.next_sheet_number(taken, iso, folder)
                taken.append(it["new"])
        else:
            it["new"] = rename_text(old, r)
        if it["status"] == "change":
            if not it["new"].strip():
                it["status"] = "empty"
            elif it["new"] != old and [c for c in it["new"] if c in BAD_CHARS]:
                it["status"] = "bad_char"
            elif it["new"] == old:
                it["status"] = "same"
        items.append(it)
    # collisions over the whole model
    if mode == "views" or field == "number":
        final = {}
        key_of = {}
        label_of = {}
        for row in data[mode]:
            final[row["id"]] = row[field] or u""
            key_of[row["id"]] = row.get("type", u"") if mode == "views" else u""
            label_of[row["id"]] = _rn_label(row, mode)
        for it in items:
            if it["status"] == "change":
                final[it["id"]] = it["new"]
        for _guard in range(len(items) + 2):
            owners = {}
            for rid, val in final.items():
                owners.setdefault((key_of[rid], val.lower()), []).append(rid)
            moved = False
            for it in items:
                if it["status"] != "change":
                    continue
                who = owners.get((key_of[it["id"]], it["new"].lower())) or []
                if len(who) > 1:
                    it["status"] = "conflict"
                    others = [label_of[x] for x in who if x != it["id"]]
                    it["with"] = others[0] if others else u""
                    final[it["id"]] = it["old"]
                    moved = True
            if not moved:
                break
    counts = {}
    for it in items:
        counts[it["status"]] = counts.get(it["status"], 0) + 1
    return {"mode": mode, "field": field, "iso": iso, "items": items, "counts": counts,
            "n_change": counts.get("change", 0)}


def _owned_by_other(doc, element_id):
    """Name of the user who borrowed this element in a workshared model, else None (same as av_dan_trang)."""
    if not doc.IsWorkshared:
        return None
    try:
        if DB.WorksharingUtils.GetCheckoutStatus(doc, element_id) == DB.CheckoutStatus.OwnedByOtherUser:
            info = DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, element_id)
            return info.Owner or u"another user"
    except Exception:
        return None
    return None


def apply_rename(doc, plan, dry=False):
    """MODIFIES the model (unless dry): the 'change' items of `plan` in ONE transaction (= one Ctrl+Z).
    Pass 1 gives every item a temporary value, pass 2 the new one, so swaps (A<->B) and chains work.
    Items borrowed by another user (workshared) are skipped and reported. Any error -> the whole transaction is
    rolled back and nothing changes (the error names the item). dry=True: same work, then rolled back.
    Never saves, syncs or relinquishes. -> {"changed", "planned", "skipped": [...], "error", "dry", "timing_s"}"""
    t0 = time.time()
    field = plan.get("field") or "name"
    todo = [it for it in plan.get("items") or [] if it["status"] == "change"]
    res = {"changed": 0, "planned": len(todo), "skipped": [], "error": None, "dry": bool(dry), "field": field,
           "mode": plan.get("mode")}
    keep = []
    for it in todo:
        who = _owned_by_other(doc, eid(it["id"]))
        if who:
            res["skipped"].append({"id": it["id"], "old": it["old"], "new": it["new"], "status": "owned",
                                   "by": who})
        else:
            keep.append(it)
    todo = keep
    if not todo:
        res["timing_s"] = round(time.time() - t0, 2)
        return res

    def getv(el):
        return el.SheetNumber if field == "number" else el.Name

    def setv(el, val):
        if field == "number":
            el.SheetNumber = val
        else:
            el.Name = val

    stamp = u"%d" % int(time.time() * 1000 % 100000000)
    t = DB.Transaction(doc, u"AV Đổi tên sheet / view")
    t.Start()
    try:
        pairs = []
        for it in todo:
            el = doc.GetElement(eid(it["id"]))
            if el is None:
                raise Exception(u"%s: not found in the model any more" % it["old"])
            if (getv(el) or u"") != it["old"]:
                raise Exception(u"%s: changed since the list was read (now '%s')" % (it["old"], getv(el)))
            pairs.append((el, it))
        for el, it in pairs:                                # pass 1: temporary values
            setv(el, u"AVTMP-%s-%d" % (stamp, it["id"]))
        for el, it in pairs:                                # pass 2: the new values
            try:
                setv(el, it["new"])
            except Exception as err:
                raise Exception(u"'%s' -> '%s': %s" % (it["old"], it["new"], err))
        if dry:
            t.RollBack()
        else:
            st = t.Commit()
            if st != DB.TransactionStatus.Committed:
                raise Exception(u"Revit did not accept the change (%s)" % st)
        res["changed"] = len(pairs)
    except Exception as err:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        res["error"] = u"%s" % err
        res["changed"] = 0
    res["timing_s"] = round(time.time() - t0, 2)
    return res
