# -*- coding: utf-8 -*-
"""
Dàn trang tự động - shared logic of the one-click chain (no UI)
==============================================================
The button Sheets -> Dàn trang tự động (sketch OK'd by the user 2026-11-06) chains the user's own tools
without Claude: callout (av_callout_core) -> keyplan (av_keyplan) -> Dàn trang sheets (av_dan_trang, jobs
from 19_dan-trang-tu-dong/03_build_jobs.py) -> title block ticks / author -> Hoàn thiện phòng (av_room_finish
scan + run, build only, no labels) -> Auto annotate (av_auto_annotate.run_views, items per plan type from the
Auto annotate window's PRESET_ITEMS + conv; material legend) -> Sắp xếp trang last (av_sap_xep_trang).

Nothing here copies those tools' logic: the 19_ helper scripts are exec'd as they are (read_setup, build_jobs,
find_views) and the libs are called through their own entry points.

READ-ONLY except run_chain(): one TransactionGroup per step (user 2026-11-06: "one undo per step"), named
"Dàn trang tự động - N <step>". A failing step is rolled back and the run stops there; earlier steps stay.
dry=True wraps everything in one more group that is rolled back at the end (tests).
IronPython 2.7 (button) and CPython (agent) both work: no f-strings, plain loops.
"""
import os
import io
import time
import json
import math

from pyrevit import DB

VERSION = "0.1"
FT = 304.8

_HERE = os.path.dirname(os.path.abspath(__file__))
# lib -> AV_Tools.extension -> 11_pyrevit -> revit-tools
HELPERS = os.path.normpath(os.path.join(_HERE, "..", "..", "..", "19_dan-trang-tu-dong"))
if not os.path.isdir(HELPERS):
    HELPERS = r"E:\AI\.claude\skills\revit-tools\19_dan-trang-tu-dong"

KIND_KEYS = ["lift", "stair", "apt"]
# Speed (s) measured on the first agent run, P5_A_Tong LT01 HẦM 3-1, 2026-11-06 (19 README). Real work only.
SEC = {"callout": 24.0, "keyplan": 53.0, "sheet": 45.0, "rf_scan": 27.0, "rf_build": 55.0,
       "annotate": 75.0, "tidy": 20.0, "find": 2.0}
# plan kind (19_/04_find_views kinds) -> Auto annotate preset key
ANNOT_KINDS = ["tuong_xay", "tran", "lat_san", "tuong_san"]   # tuong_san: MB TƯỜNG, SÀN (2026-11-11)
FLOOR_KINDS = ("lat_san", "tuong_san")                          # plans that get floor finishes
STEP_NAMES = {1: u"Callout", 2: u"Keyplan", 3: u"Dàn trang", 4: u"Hoàn thiện phòng",
              5: u"Auto annotate", 6: u"Sắp xếp trang"}


def eid(n):
    from System import Int64
    return DB.ElementId(Int64(int(n)))


def iv(e):
    try:
        return int(e.Value)
    except Exception:
        return int(e.IntegerValue)


# ---------------------------------------------------------------------------
# The 19_ helper scripts, exec'd unchanged
# ---------------------------------------------------------------------------
_SRC = {}


def _source(name):
    if name not in _SRC:
        path = os.path.join(HELPERS, name)
        with io.open(path, encoding="utf-8") as f:
            text = f.read()
        lines = text.split(u"\n")
        if lines and u"coding" in lines[0]:
            lines[0] = u"#"                     # a coding line in a unicode string is a SyntaxError
        _SRC[name] = (u"\n".join(lines), path)
    return _SRC[name]


def run_helper(name, doc, uidoc=None, inputs=None):
    """exec one 19_ helper with doc / uidoc / inputs; returns its namespace (result in ns["result"]).
    `reload` is a no-op here: the button imports the libs once (the helpers reload them for the agent)."""
    src, path = _source(name)
    ns = {"__name__": "av_dtd_helper", "__file__": path, "doc": doc, "uidoc": uidoc,
          "inputs": dict(inputs or {}), "reload": lambda m: m}
    code = compile(src, path, "exec")
    exec(code, ns)
    return ns


def read_setup(doc, kind=""):
    """19_/01_read_setup.py: presets, levels, callouts by kind, title blocks, keyplans. (result, ns)"""
    ns = run_helper("01_read_setup.py", doc, None, {"kind": kind, "limit": 400})
    return ns["result"], ns


def build_jobs(doc, cfg):
    """19_/03_build_jobs.py: {"jobs", "sheets", "notes", "ask", ...}."""
    return run_helper("03_build_jobs.py", doc, None, cfg)["result"]


def find_views(doc, sheet_ids):
    """19_/04_find_views.py: per sheet, the plan views with their kind."""
    return run_helper("04_find_views.py", doc, None, {"sheet_ids": list(sheet_ids)})["result"]


_FV = {}


def plan_kind_of_text(text):
    """tuong_xay / lat_san / tran / chi_tiet / vi_tri / other from a view-row suffix (04_find_views KINDS)."""
    if "ns" not in _FV:
        src, path = _source("04_find_views.py")
        ns = {"__name__": "av_dtd_kinds", "doc": None, "inputs": {}, "reload": lambda m: m}
        # only the definitions are needed: run up to main()
        head = src.split(u"\ndef main():")[0]
        exec(compile(head, path, "exec"), ns)
        _FV["ns"] = ns
    ns = _FV["ns"]
    pt = ns["plain"](text or u"")
    for key, words in ns["KINDS"]:
        for w in words:
            if ns["plain"](w) in pt:
                return key
    return "other"


# ---------------------------------------------------------------------------
# Presets (the Dàn trang button's memory) and the check against this model
# ---------------------------------------------------------------------------
def _maybe_json(v):
    if isinstance(v, (str, bytes)) or type(v).__name__ == "unicode":
        try:
            return json.loads(v)
        except Exception:
            return v
    return v


def presets():
    """({name: settings}, current name) of the Dàn trang button (pyRevit config, read-only)."""
    try:
        from pyrevit.userconfig import user_config
        if not user_config.has_section("DanTrangHoanThien_config"):
            return {}, u""
        sec = user_config.get_section("DanTrangHoanThien_config")
        ps = _maybe_json(sec.get_option("presets", {})) or {}
        cur = sec.get_option("preset_current", "") or u""
        return (ps if isinstance(ps, dict) else {}), cur
    except Exception:
        return {}, u""


def _preset_section():
    from pyrevit.userconfig import user_config
    return user_config, user_config.get_section("DanTrangHoanThien_config")


def _write_presets(allp):
    """Save the Dàn trang presets ({name: settings}) in the pyRevit config (the button's own store)."""
    uc, sec = _preset_section()
    sec.set_option("presets", allp)
    uc.save_changes()


def save_preset(name, data):
    """v3 window (2026-11-16): Update preset / Save as new / Save as preset."""
    allp = dict(presets()[0])
    allp[name] = data
    _write_presets(allp)


def delete_preset(name):
    """v3 window: Delete (the window asks twice). Only the named preset goes."""
    allp = dict(presets()[0])
    allp.pop(name, None)
    _write_presets(allp)


def rename_preset(old, new):
    allp = dict(presets()[0])
    if old in allp and new and new not in allp:
        allp[new] = allp.pop(old)
        _write_presets(allp)


def view_name_from(pattern, kind, callout, level):
    """'{kind} {callout} - {level}' -> 'TƯỜNG, SÀN LT01 - TẦNG HẦM 3' (v3 Advanced tab, user 2026-11-11)."""
    out = (pattern or u"").replace(u"{kind}", kind or u"").replace(u"{callout}", callout or u"")
    out = out.replace(u"{level}", level or u"")
    out = u"".join(u"-" if ch in u"\\:{}[]|;<>?`~" else ch for ch in out)
    return u" ".join(out.split())


def rename_sheet_views(doc, sheet_ids, pattern, suffixes):
    """Rename the plan views on the sheets this run made: '<callout> - <kind>' -> pattern. Inside the caller's
    step (own transaction). -> views renamed."""
    taken = set(v.Name for v in DB.FilteredElementCollector(doc).OfClass(DB.View))
    n = 0
    t = DB.Transaction(doc, u"View names")
    t.Start()
    try:
        for sid in sheet_ids:
            sh = doc.GetElement(eid(sid))
            if sh is None:
                continue
            for vpid in sh.GetAllViewports():
                v = doc.GetElement(doc.GetElement(vpid).ViewId)
                if not isinstance(v, DB.ViewPlan) or v.IsTemplate:
                    continue
                name = v.Name
                base = name
                k = name.rfind(u" (")
                if k > 0 and name.endswith(u")"):
                    base = name[:k]             # '... - TRẦN (2)'
                kind = None
                for suf in suffixes:
                    if base.endswith(u" - " + suf):
                        kind = suf
                        co = base[:-len(u" - " + suf)]
                        break
                if kind is None:
                    continue
                lvl = v.GenLevel.Name if v.GenLevel is not None else u""
                new = view_name_from(pattern, kind, co, lvl)
                if not new or new == name:
                    continue
                cand, i = new, 2
                while cand in taken:
                    cand = u"%s (%d)" % (new, i)
                    i += 1
                taken.discard(name)
                v.Name = cand
                taken.add(cand)
                n += 1
        t.Commit()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    return n


def recipe_rows(p, all_rows=False):
    """Ticked (all_rows: every) view rows of a preset: [[suffix, template, kind, view type], ...]."""
    import av_dan_trang as core
    rows = p.get("view_rows") or core.PRESET
    ticks = p.get("wz_ticks") or []
    out = []
    for i in range(len(rows)):
        r = list(rows[i])
        if not all_rows and i < len(ticks) and not ticks[i]:
            continue
        while len(r) < 4:
            r.append(u"")
        if r[0]:
            out.append(r[:4])
    return out


def _templates(doc):
    out = {}
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        if v.IsTemplate:
            out[v.Name] = v
    return out


# plan kind -> words looked for in the model's template names (office names TC.04.MatBangTuongXay,
# TC.05.MatBangHoanThienSan, TC.06.MatBangHoanThienTran; seen on G19 and P5)
TPL_WORDS = {"tuong_san": ["hoanthiensan"], "lat_san": ["hoanthiensan"], "tran": ["hoanthientran"],
             "tuong_xay": ["tuongxay"]}


def _squash(text):
    import unicodedata
    t = u"%s" % (text or u"")
    t = t.replace(u"Đ", u"D").replace(u"đ", u"d")
    t = u"".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")
    return u"".join(c for c in t.lower() if c.isalnum())


def suggest_template(names, suffix):
    """A model template for a plan row that has none (G19 2026-11-11: the THANG MÁY preset had no templates,
    so the plans showed every section / grid / reference plane and spilled off the sheet). '' = none found.
    Office 'TC.' names first."""
    words = TPL_WORDS.get(plan_kind_of_text(suffix)) or []
    hits = []
    for n in names or []:
        sq = _squash(n)
        for w in words:
            if w in sq:
                hits.append(n)
                break
    hits.sort(key=lambda n: (0 if _squash(n).startswith(u"tc") else 1, n))
    return hits[0] if hits else u""


def _legend_names(doc):
    out = set()
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        if not v.IsTemplate and v.ViewType == DB.ViewType.Legend:
            out.add(v.Name)
    return out


def check_preset(doc, p, recipe, scale=None, keyplans=None):
    """[(status, what, detail)] status ok / warn / bad: does this preset's setup exist in this model?
    (first agent run, P5: the Thang máy preset was saved on P4 - title block, view types, 1:150 ceiling
    template and keyplan did not suit)."""
    import av_dan_trang as core
    out = []
    tb = p.get("titleblock") or core.DEFAULTS["titleblock"]
    out.append(("ok" if core.find_titleblock(doc, {"titleblock": tb}) is not None else "bad", "titleblock", tb))
    tpls = _templates(doc)
    sc = int(scale or p.get("scale") or core.DEFAULTS["scale"])
    for r in recipe:
        if r[3]:
            kind = "ceiling" if r[2] == "ceiling" else "plan"
            ok = core.view_family_type(doc, kind, r[3]) is not None
            out.append(("ok" if ok else "bad", "view_type", u"%s: %s" % (r[0], r[3])))
        if not r[1] and r[2] in ("plan", "ceiling"):
            # no template: every section, grid and reference plane shows (G19 2026-11-11)
            out.append(("warn", "template_none", r[0]))
        if r[1]:
            t = tpls.get(r[1])
            if t is None:
                out.append(("bad", "template", u"%s: %s" % (r[0], r[1])))
            else:
                try:
                    tsc = int(t.Scale)
                except Exception:
                    tsc = 0
                if tsc and tsc != sc and _controls_scale(t):
                    out.append(("warn", "template_scale", u"%s: %s (1:%d, sheet 1:%d)" % (r[0], r[1], tsc, sc)))
                else:
                    out.append(("ok", "template", u"%s: %s" % (r[0], r[1])))
    if p.get("loc_on") and p.get("wz_loc_kind") == "keyplan":
        kp = p.get("wz_keyplan") or u""
        names = keyplans if keyplans is not None else [n for n, i in core.list_keyplans(doc)]
        out.append(("ok" if kp and kp in names else "bad", "keyplan", kp or u"-"))
    have = _legend_names(doc)
    for lg in p.get("legends") or []:
        out.append(("ok" if lg in have else "bad", "legend", lg))
    return out


def _controls_scale(tpl):
    try:
        bad = tpl.GetNonControlledTemplateParameterIds()
        for x in bad:
            if iv(x) == iv(DB.ElementId(DB.BuiltInParameter.VIEW_SCALE_PULLDOWN_METRIC)):
                return False
        return True
    except Exception:
        return True


def offer_from_sheets(doc, kind, kind_of):
    """What the user's own sheets of this kind use: {"titleblock": label, "rows": {plan kind: (template,
    view type)}, "sheets": [numbers]} or None. kind_of = 01_read_setup's name rule."""
    import av_dan_trang as core
    tb_count, rows, sheets = {}, {}, []
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        try:
            if s.IsPlaceholder:
                continue
            hit = False
            for vid in s.GetAllPlacedViews():
                v = doc.GetElement(vid)
                if v is None or v.ViewType not in (DB.ViewType.FloorPlan, DB.ViewType.CeilingPlan):
                    continue
                if kind_of(v.Name) != kind:
                    continue
                hit = True
                pk = plan_kind_of_text(v.Name)
                tname = u""
                if v.ViewTemplateId != DB.ElementId.InvalidElementId:
                    tv = doc.GetElement(v.ViewTemplateId)
                    tname = tv.Name if tv is not None else u""
                vt = doc.GetElement(v.GetTypeId())
                vtn = vt.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString() if vt is not None else u""
                c = rows.setdefault(pk, {})
                c[(tname, vtn)] = c.get((tname, vtn), 0) + 1
            if hit:
                sheets.append(s.SheetNumber)
                for tbi in DB.FilteredElementCollector(doc, s.Id).OfCategory(
                        DB.BuiltInCategory.OST_TitleBlocks).WhereElementIsNotElementType():
                    lab = core.titleblock_label(doc.GetElement(tbi.GetTypeId()))
                    tb_count[lab] = tb_count.get(lab, 0) + 1
        except Exception:
            continue
    if not sheets:
        return None
    best_tb = u""
    n = -1
    for k, c in tb_count.items():
        if c > n:
            best_tb, n = k, c
    best_rows = {}
    for pk, c in rows.items():
        b, n = None, -1
        for k, cnt in c.items():
            if cnt > n:
                b, n = k, cnt
        best_rows[pk] = b
    sheets.sort()
    return {"titleblock": best_tb, "rows": best_rows, "sheets": sheets}


def apply_offer(recipe, offer):
    """Recipe rows with the templates / view types of the user's sheets (by plan kind)."""
    out = []
    for r in recipe:
        r = list(r)
        hit = (offer.get("rows") or {}).get(plan_kind_of_text(r[0]))
        if hit:
            if hit[0]:
                r[1] = hit[0]
            if hit[1]:
                r[3] = hit[1]
        out.append(r)
    return out


# ---------------------------------------------------------------------------
# Title block: Yes/No ticks (signatures) and text parameters
# ---------------------------------------------------------------------------
def _is_yesno(p):
    try:
        return p.Definition.GetDataType() == DB.SpecTypeId.Boolean.YesNo
    except Exception:
        try:
            return u"%s" % p.Definition.ParameterType == "YesNo"
        except Exception:
            return False


def titleblock_params(doc, tb_label):
    """(yes/no names, text names) of the instance parameters of title blocks of this type in the model
    (read from a placed one; none placed -> ([], []))."""
    import av_dan_trang as core
    yes, txt = [], []
    for tbi in DB.FilteredElementCollector(doc).OfCategory(
            DB.BuiltInCategory.OST_TitleBlocks).WhereElementIsNotElementType():
        try:
            t = doc.GetElement(tbi.GetTypeId())
            if t is None or core.titleblock_label(t) != tb_label:
                continue
            for p in tbi.Parameters:
                if p.IsReadOnly:
                    continue
                name = p.Definition.Name
                if _is_yesno(p):
                    if name not in yes:
                        yes.append(name)
                elif p.StorageType == DB.StorageType.String:
                    if name not in txt:
                        txt.append(name)
            break
        except Exception:
            continue
    return yes, sorted(txt)


def set_titleblock(doc, sheet_ids, ticks, all_yes, texts):
    """On the new sheets: Yes/No params in all_yes set to ticked (1) / not (0); text params from texts
    ({name: value}, "" skipped). Inside the caller's transaction. Returns n values set."""
    n = 0
    for sid in sheet_ids:
        s = doc.GetElement(eid(sid))
        if s is None:
            continue
        for tbi in DB.FilteredElementCollector(doc, s.Id).OfCategory(
                DB.BuiltInCategory.OST_TitleBlocks).WhereElementIsNotElementType():
            for name in all_yes:
                p = tbi.LookupParameter(name)
                if p is not None and not p.IsReadOnly:
                    p.Set(1 if name in ticks else 0)
                    n += 1
            for name, val in (texts or {}).items():
                if not val:
                    continue
                p = tbi.LookupParameter(name) or s.LookupParameter(name)
                if p is not None and not p.IsReadOnly and p.StorageType == DB.StorageType.String:
                    p.Set(val)
                    n += 1
    return n


# ---------------------------------------------------------------------------
# Room finishes: window scan (existing callouts) and matching to the new views
# ---------------------------------------------------------------------------
def finish_choices(doc, mode):
    """(type names, default type, {type: default height/offset mm}) for floor / ceiling finishes,
    read from the model (av_room_finish: finish_types + model_defaults)."""
    import av_room_finish as RF
    names = []
    for t in RF.finish_types(doc, mode, RF.DEFAULTS["type_prefix"]):
        names.append(RF.nfc(RF.type_name(t)))
    names.sort()
    mdef = RF.model_defaults(doc, mode)
    counts = RF.model_values(doc, mode)
    best, n = u"", -1
    for name in names:
        c = 0
        for v, k in (counts.get(name) or {}).items():
            c += k
        if c > n:
            best, n = name, c
    return names, best, mdef


def default_height(doc, level, mode, tname, mdef, mvals=None):
    """Height (ceiling) / offset (floor) mm for a type: the model's most used value, a ceiling never above
    its storey (av_room_finish.fit_height). None = no value known."""
    import av_room_finish as RF
    off = mdef.get(tname)
    if off is None or mode != "ceiling":
        return off
    storey = RF.storey_height_mm(doc, level)
    if mvals is None:
        mvals = RF.model_values(doc, "ceiling")
    off2, how = RF.fit_height(tname, float(off), mvals, storey)
    return off2


def scan_view(doc, view, lang="en"):
    """av_room_finish.scan with the tool's defaults (rolled-back space search inside)."""
    import av_room_finish as RF
    d = RF.DEFAULTS
    return RF.scan(doc, view, lang, d["type_prefix"], bool(d["detect_spaces"]), float(d["min_space_m2"]),
                   None, bool(d.get("skip_shafts", True)))


def _inside(pt, outline):
    """Point (x, y) in polygon [(x, y)] (ray casting)."""
    if not outline or len(outline) < 3:
        return False
    x, y = pt
    inside = False
    n = len(outline)
    j = n - 1
    for i in range(n):
        xi, yi = outline[i][0], outline[i][1]
        xj, yj = outline[j][0], outline[j][1]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-9) + xi):
            inside = not inside
        j = i
    return inside


def match_rows(picks, rows, tol_ft=2.0, size_ratio=1.6):
    """{row key: pick} for the rows of a new view's scan (ALL rows: the caller skips finished ones after):
    a pick (window row: x, y, area_m2) matches the SMALLEST row whose outline holds the pick's point, else
    the nearest centre within tol_ft (rooms of other levels matched by position, as the agent did on P5
    HẦM 2). A row much bigger than the pick is refused (dry run 2026-11-06: a core room already finished
    matched the 4231 m2 basement space around it)."""
    out = {}
    for pk in picks:
        hit = None
        for r in rows:
            if _inside((pk["x"], pk["y"]), r.get("outline") or []):
                if hit is None or (r.get("area_m2") or 0) < (hit.get("area_m2") or 0):
                    hit = r
        if hit is None:
            best = None
            for r in rows:
                d = ((r["x"] - pk["x"]) ** 2 + (r["y"] - pk["y"]) ** 2) ** 0.5
                if d <= tol_ft and (best is None or d < best[0]):
                    best = (d, r)
            if best is not None:
                hit = best[1]
        if hit is not None and pk.get("area_m2"):
            if (hit.get("area_m2") or 0) > float(pk["area_m2"]) * size_ratio + 1.0:
                hit = None
        if hit is not None and hit["key"] not in out:
            out[hit["key"]] = pk
    return out


# ---------------------------------------------------------------------------
# Auto annotate items per plan kind (the Auto annotate window's own table + conv)
# ---------------------------------------------------------------------------
def annotate_items(kind, stairs=False, items=None, legend=True):
    """run_views per-view settings for a plan kind, or None (stairs: no TRẦN, guide 04 §5).
    v3 (2026-11-16): `items` = the window's own picks for this kind (Advanced tab), else Auto annotate's table;
    legend False = no material legend (the step chip on Settings)."""
    import av_auto_annotate_wizard as AW
    if kind not in AW.PRESET_ITEMS or (stairs and kind == "tran"):
        return None
    on = set(items if items is not None else AW.PRESET_ITEMS[kind])
    if not legend:
        on.discard("t_legend")
    elif "t_legend" in AW.PRESET_ITEMS[kind]:
        on.add("t_legend")                      # the legend follows the step chip, not the item list
    conv = AW.AnnotateWindow.__dict__["conv"]
    d = conv(None, on, ["B", "T", "L", "R"])
    d["preset"] = kind
    return d


# ---------------------------------------------------------------------------
# Estimate
# ---------------------------------------------------------------------------
def estimate_s(plan):
    """Seconds of Revit work for a plan (numbers of the first agent run; Cần xác nhận lại)."""
    n_sheets = len(plan.get("jobs") or []) or int(plan.get("n_sheets_guess") or 0)
    n_views = 0
    for j in plan.get("jobs") or []:
        n_views += len(j.get("recipe") or []) * len(j.get("levels") or [])
    n_rf = 0
    n_annot = 0
    for j in plan.get("jobs") or []:
        for r in j.get("recipe") or []:
            k = plan_kind_of_text(r[0])
            if k == "tran" or k in FLOOR_KINDS:
                n_rf += len(j.get("levels") or [])
            if k in ANNOT_KINDS and not (plan.get("kind") == "stair" and k == "tran"):
                n_annot += len(j.get("levels") or [])
    s = 0.0
    if plan.get("new_callout"):
        s += SEC["callout"]
    if (plan.get("keyplan_new") or {}).get("name"):
        s += SEC["keyplan"]
    s += SEC["sheet"] * n_sheets
    if plan.get("rf_on"):
        s += (SEC["rf_scan"] + SEC["rf_build"]) * n_rf
    if plan.get("annot_on", True):
        s += SEC["annotate"] * n_annot
    if plan.get("tidy_on", True):
        s += SEC["tidy"] * n_sheets
    return s, n_views


# ---------------------------------------------------------------------------
# The chain (MODIFIES THE MODEL)
# ---------------------------------------------------------------------------
class Stop(Exception):
    pass


def run_chain(doc, uidoc, plan, progress=None, dry=False):
    """plan (from the window):
      lang, kind (lift / stair / apt), callout_id | new_callout {parent_id, item}, levels [from, to],
      preset, views [suffixes], per_sheet, iso, first_number, overrides {titleblock, recipe, keyplan, ...},
      sheet_params, keyplan_new {name, link, level} | None,
      tb_ticks [names], tb_yes [all yes/no names], tb_texts {name: value},
      rf_on, rf_picks {"ceiling"|"floor": [{x, y, type, height, level_id}]},
      annot_on, tidy_on.
    progress(step_no, step_name, i, n, item) -> False cancels the current step (it is undone, run stops).
    Returns the report dict (steps with time, sheets, counts, notes, stopped)."""
    lang = plan.get("lang") or "en"
    rep = {"version": VERSION, "steps": [], "sheets": [], "notes": [], "stopped": None, "dry": bool(dry),
           "callout": u"", "seconds": 0.0}
    t_all = time.time()
    outer = None
    if dry:
        outer = DB.TransactionGroup(doc, u"Dàn trang tự động (dry run)")
        outer.Start()
    try:
        if plan.get("groups"):
            _chain_groups(doc, uidoc, plan, progress, rep, lang)
        else:
            _chain(doc, uidoc, plan, progress, rep, lang)
    except Stop as e:
        rep["stopped"] = u"%s" % e
    except Exception as e:
        # 2026-11-13 review: an error BETWEEN the steps (build_jobs, room_jobs, find_views) used to escape
        # without the report, although the earlier steps were already kept. Now it stops the run like a
        # failing step and the report says what was made before it.
        import traceback
        rep["stopped"] = u"error between the steps: %s" % e
        rep["trace"] = traceback.format_exc()
    finally:
        if outer is not None and outer.HasStarted() and not outer.HasEnded():
            outer.RollBack()
    rep["seconds"] = round(time.time() - t_all, 1)
    return rep


def next_number(num):
    """'ACD.11.07' -> 'ACD.11.08' (last run of digits + 1, width kept); no digits -> num + '-2'."""
    import re
    m = re.search(r"(\d+)(?!.*\d)", num or u"")
    if not m:
        return (num or u"") + u"-2"
    d = m.group(1)
    return num[:m.start(1)] + (u"%0" + u"%dd" % len(d)) % (int(d) + 1) + num[m.end(1):]


ROOM_SHEET_NAME = u"PHÒNG KỸ THUẬT %s"      # sheet name of the technical-room sheets (user sketch 2026-11-13)
ROOM_ANNOT_MM = 40.0                          # margin per side when the preset has none: G19 room sheets
                                              # 2026-11-13 measured ~35-40 mm (outline vs crop), P5 hand sheets 42
ROOM_SIDE_MM = 170.0                          # width kept for the keyplan / legend column (estimate; the trial
                                              # run in run_room_sheets is the real check)


def room_name_base(p):
    """Sheet name words for Phòng kỹ thuật from the preset's own naming (nm_type + nm_mid, e.g. 'CHI TIẾT CỤM
    PHÒNG KỸ THUẬT' in the preset made from the user's A.CD.29.01, 2026-11-13); the level is added after."""
    p = p or {}
    if p.get("nm_on") and (p.get("nm_type") or p.get("nm_mid")):
        return u" ".join([x for x in (p.get("nm_type"), p.get("nm_mid")) if x])
    return (ROOM_SHEET_NAME % u"").strip()


def room_jobs(doc, j0, callout_ids, level_name, name_base=None):
    """Phòng kỹ thuật (user 2026-11-13): the rooms of one level -> sheets. One row per room (its plans side by
    side, Dàn trang v2.15 same_level); rows fill a sheet from the biggest room down, the next sheet starts when
    the next row would not fit the title block's drawing height (estimate from the crop at the sheet scale +
    view title + annotation margin; the sheet maker's own fit check is the real one). j0 = the job 03_build_jobs
    made for the first room (preset settings). -> (jobs, notes)."""
    import av_dan_trang as core
    notes = []
    tb = core.find_titleblock(doc, j0)
    area = core.titleblock_area(doc, tb) if tb is not None else None
    area = area or core.DEFAULT_AREA
    H, W = area[3] - area[1], area[2] - area[0]
    sc = float(j0.get("scale") or core.DEFAULTS["scale"])
    # the scale the views will really get: a template that locks its own scale wins over the sheet scale unless it
    # is copied at the sheet scale (G19 2026-11-13: preset 1:100 but TC.04A locks 1:50 -> 4 rooms on one sheet)
    if not j0.get("tpl_scale_copy"):
        try:
            tmap = core.template_map(doc)
            locked = []
            for r in core.parse_recipe(j0.get("recipe") or []):
                t = tmap.get(r[1]) if r[1] else None
                if t is not None and core.template_locks_scale(t) and int(t.Scale) > 0:
                    locked.append(int(t.Scale))
            if locked:
                sc = float(min(locked))         # the biggest drawing decides
        except Exception:
            pass
    am = j0.get("annot_margin_mm")
    am = float(am) if am else ROOM_ANNOT_MM
    if j0.get("location") or j0.get("legends") or j0.get("legend") or j0.get("schedules") or j0.get("schedule"):
        W -= ROOM_SIDE_MM                       # side column of keyplan / legends / schedules
    title = float(j0.get("title_mm") or core.DEFAULTS["title_mm"])
    gap = float(j0.get("gap_mm") or core.DEFAULTS["gap_mm"])
    n_cols = max(1, len(j0.get("recipe") or []) or 2)
    square = bool(j0.get("square_angled", True))
    sizes = []
    names = {}
    seen = set()
    for cid in callout_ids:
        v = doc.GetElement(eid(cid))
        if v is None or int(cid) in seen:
            continue
        seen.add(int(cid))
        w, h, turned = room_size_mm(core, v, sc, square)
        sizes.append((cid, w, h))
        names[cid] = v.Name + (u" (turned square)" if turned else u"")
    sheets, est = pack_rooms(sizes, W, H, n_cols, am, title, gap)
    for cid, w, h in sizes:
        rw, rh, n_rows = est[cid]
        if rh > H or rw > W:
            notes.append(u"%s: about %d x %d mm at 1:%d, bigger than the drawing area %d x %d mm"
                         % (names[cid], int(rw), int(rh), int(sc), int(W), int(H)))
        elif n_rows > 1:
            notes.append(u"%s: its %d plans don't fit side by side (%d mm wide), counted as %d rows"
                         % (names[cid], n_cols, int(W), n_rows))
    jobs = []
    num = j0.get("sheet_number") or u""
    for k in range(len(sheets)):
        j = dict(j0)
        for key in ("callout_id", "copy_from_id", "host_plan_id", "level_id", "callout"):
            j.pop(key, None)
        j["levels"] = [{"callout_id": int(c)} for c in sheets[k]]
        j["same_level"] = True
        if k:
            num = next_number(num)
            while core.sheet_number_exists(doc, num):
                num = next_number(num)
        j["sheet_number"] = num
        nm = (u"%s %s" % (name_base, level_name)) if name_base else (ROOM_SHEET_NAME % level_name)
        j["sheet_name"] = nm if len(sheets) == 1 else u"%s (%d/%d)" % (nm, k + 1, len(sheets))
        jobs.append(j)
    notes.append(u"%s: %d room(s) on %d sheet(s)" % (level_name, len(sizes), len(sheets)))
    return jobs, notes


def _grid_notes(r):
    """2026-11-17: the sheet maker's 'Trim grids to the border' notes (EN / VI), for the step's report lines."""
    out = []
    for x in r.get("notes") or []:
        if u"grids cut" in x or u"grids left as" in x or u"trục cách đường bao" in x or u"trục giữ nguyên" in x:
            out.append(x)
    return out


def run_room_sheets(doc, uidoc, jobs, row, prog, rep, state):
    """Phòng kỹ thuật sheets with a real fit check (user 2026-11-13: "the tool just add everything on the page
    at once"). `jobs` = room_jobs' estimate (rooms per sheet). Each sheet is made inside its own TransactionGroup;
    when the sheet maker reports a layout that doesn't fit (overlap / outside the frame / cells full) and the
    sheet has more than one room, it is undone and tried again with one room fewer (that room moves on to the
    next sheet). Names get (k/n) at the end. Runs inside the caller's step. -> sheets made."""
    import re
    import av_dan_trang as core
    if not jobs:
        return 0
    j0 = jobs[0]
    sizes = [len(j.get("levels") or []) for j in jobs]
    pending = [int(e["callout_id"]) for j in jobs for e in (j.get("levels") or [])]
    base_name = re.sub(u" \\(\\d+/\\d+\\)$", u"", j0.get("sheet_name") or u"")
    made = []                                       # [(sheet id, number)]
    k = 0
    while pending:
        n = min(sizes[k] if k < len(sizes) else len(pending), len(pending))
        if made:
            num = next_number(made[-1][1])
            while core.sheet_number_exists(doc, num):
                num = next_number(num)
        else:
            num = j0["sheet_number"]
        while True:
            j = dict(j0)
            j["levels"] = [{"callout_id": c} for c in pending[:n]]
            j["sheet_number"] = num
            j["sheet_name"] = base_name
            if not prog(len(made), len(made) + 1, u"%s (%d room(s))" % (num, n)):
                raise Stop(u"cancelled")
            tg = DB.TransactionGroup(doc, u"Dàn trang %s" % num)
            tg.Start()
            try:
                r = core.run(doc, uidoc, j, {})
            except Exception:
                if tg.HasStarted() and not tg.HasEnded():
                    tg.RollBack()
                raise
            if r.get("layout_problems") and n > 1:
                tg.RollBack()
                row["lines"].append(u"%s: %d rooms didn't fit, tried again with %d" % (num, n, n - 1))
                n -= 1
                continue
            tg.Assimilate()
            break
        sid = r.get("sheet_id")
        if sid:
            state["sheet_ids"].append(int(sid))
            state.setdefault("new_sheet_ids", []).append(int(sid))
            made.append((int(sid), num))
            rep["sheets"].append({"id": int(sid), "number": num, "name": base_name,
                                  "views": len(r.get("views_created") or []), "tidy": None})
        for x in r.get("important") or []:
            row["lines"].append(u"%s: %s" % (num, x))
        for x in _grid_notes(r):
            row["lines"].append(u"%s: %s" % (num, x))
        pending = pending[n:]
        k += 1
    if len(made) > 1:                               # (1/n) names once n is known
        t = DB.Transaction(doc, u"Sheet names")
        t.Start()
        try:
            for i in range(len(made)):
                nm = u"%s (%d/%d)" % (base_name, i + 1, len(made))
                doc.GetElement(eid(made[i][0])).Name = nm
                for s in rep["sheets"]:
                    if s["id"] == made[i][0]:
                        s["name"] = nm
            t.Commit()
        except Exception:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
            raise
    return len(made)


def room_size_mm(core, v, sc, square=True):
    """Crop size (w, h) in mm on paper at 1:sc of a room callout AS DÀN TRANG WILL PLACE IT, + turned flag.
    2026-11-13 review: Dàn trang v2.16 turns an angled room square, long side across, so its size on the
    sheet is the crop shape measured along the turned axes, not the callout's own (unturned) crop box."""
    turn = None
    if square:
        try:
            turn = core.angled_turn(v)
        except Exception:
            turn = None
    if turn is not None:
        r = math.radians(turn[0])
        ux, uy = math.cos(r), math.sin(r)
        xs, ys = [], []
        for c in turn[1]:
            for p in (c.GetEndPoint(0), c.GetEndPoint(1)):
                xs.append(p.X * ux + p.Y * uy)
                ys.append(-p.X * uy + p.Y * ux)
        if xs:
            return (max(xs) - min(xs)) * FT / sc, (max(ys) - min(ys)) * FT / sc, True
    cb = v.CropBox
    return (cb.Max.X - cb.Min.X) * FT / sc, (cb.Max.Y - cb.Min.Y) * FT / sc, False


def pack_rooms(sizes, W, H, n_cols, am, title, gap):
    """Pure maths (no Revit): sizes [(id, crop w, crop h)] mm on paper -> (sheets [[id, ...]], est {id: (row
    width, height taken, rows)}). One room = n_cols plans; when they don't fit side by side in W the sheet maker
    (av_dan_trang.cell_pack) stacks them, so the room takes several rows: counted here (2026-11-13 review, the
    wide G19 rooms that overlapped). Sheets are filled first-fit from the tallest room down: a room goes on
    the first sheet that still has the height, a new sheet only when none has. Estimate only: the location
    plan / keyplan cell and legends are not counted, the sheet maker's own fit check is the real one."""
    est, order = {}, []
    for cid, w, h in sizes:
        cw = w + 2 * am
        per_row = int((W + gap) // (cw + gap)) if cw + gap > 0 else n_cols
        per_row = max(1, min(n_cols, per_row))
        n_rows = int(math.ceil(n_cols / float(per_row)))
        rh = n_rows * (h + title + 2 * am + gap)
        rw = per_row * cw + (per_row - 1) * gap
        est[cid] = (rw, rh, n_rows)
        order.append((rh, cid))
    order.sort(key=lambda r: -r[0])
    sheets, used = [], []
    for rh, cid in order:
        k = -1
        for i in range(len(sheets)):
            if used[i] + rh <= H:
                k = i
                break
        if k < 0:
            sheets.append([])
            used.append(0.0)
            k = len(sheets) - 1
        sheets[k].append(cid)
        used[k] += rh
    return sheets, est


def missing_tag_types(doc, modes):
    """2026-11-17 (user, G19: "there's no floor or ceiling finishing tagging"): the finish tag categories with no
    tag type loaded in the model, of 'floor' / 'ceiling' in `modes` (Auto annotate skips those tags then)."""
    out = []
    for md, bic in (("floor", DB.BuiltInCategory.OST_FloorTags), ("ceiling", DB.BuiltInCategory.OST_CeilingTags)):
        if md in modes and DB.FilteredElementCollector(doc).OfClass(DB.FamilySymbol).OfCategory(bic).GetElementCount() == 0:
            out.append(md)
    return out


def _merge_groups(doc, uidoc, groups, plan, progress, rep, lang):
    """2026-11-17 (user, G19 lifts HẦM 2-1: "I don't see the tool grouping the sheets of lõi thang 2 hầm 2 with hầm 1
    when it can"): the callout tool starts a new group when the layout changes between levels, and every group
    made its own sheets. Now the new callouts are made first (step 1, one undo), then neighbouring ONE-level groups
    of the same core (callout names differing only by the level, e.g. 'LÕI THANG 2 HẦM 2' / 'LÕI THANG 2 HẦM 1')
    become one group over those levels; each level keeps its own callout (found by name) and its own plans, and
    the sheet maker puts as many levels on a sheet as fit (levels per sheet: auto)."""
    import av_dan_trang as core
    todo = [g for g in groups if not g.get("callout_id") and g.get("new_callout")]
    if todo:
        def s1g(row, prog):
            import av_callout_core as CC
            for k in range(len(todo)):
                g = todo[k]
                nc = g["new_callout"]
                if not prog(k, len(todo), g.get("name") or u"callout"):
                    raise Stop(u"cancelled")
                r = CC.run(doc, uidoc, {"lang": lang, "parent_id": nc["parent_id"], "kinds": [nc["item"]["kind"]],
                                        "items": [nc["item"]]})
                if not r.get("made"):
                    raise Exception(u"%s: %s" % (g.get("name"), u"; ".join(r.get("failed") or []) or u"no callout made"))
                g["callout_id"] = int(r["made"][0]["view_id"])
                g.pop("new_callout", None)
                row["lines"].append(u"%s" % r["made"][0]["view"])
            return True
        _step(doc, rep, 1, s1g, progress)
    lv_all = sorted(DB.FilteredElementCollector(doc).OfClass(DB.Level), key=lambda l: l.ProjectElevation)
    pos = dict((l.Name, i) for i, l in enumerate(lv_all))
    out = []
    for g in groups:
        lv = g.get("levels") or []
        co = doc.GetElement(eid(g["callout_id"])) if g.get("callout_id") else None
        one = co is not None and co.GenLevel is not None and len(lv) == 2 and lv[0] == lv[1] and lv[0] in pos
        joined = False
        for prev in (out if one else []):      # any earlier group (the list may go core by core or level by level)
            if prev.get("_co") is None:
                continue
            p_lv = prev["levels"]
            near = abs(pos[lv[0]] - pos[p_lv[1]]) == 1 and \
                (pos[p_lv[1]] - pos[p_lv[0]]) * (pos[lv[0]] - pos[p_lv[1]]) >= 0     # next level, same direction
            if near and core.callout_name_for_level(prev["_co"], co.GenLevel) == co.Name:
                prev["levels"] = [p_lv[0], lv[0]]
                prev["merged"] = True
                prev["name"] = u"%s + %s" % (prev.get("name") or u"", lv[0])
                joined = True
                break
        if joined:
            continue
        e = dict(g)
        e["_co"] = co if one else None
        out.append(e)
    n_merged = len(groups) - len(out)
    for e in out:
        e.pop("_co", None)
    if n_merged:
        rep["notes"].append(u"%d callout group(s) joined with the same core on the next level: their levels share "
                            u"sheets when they fit" % n_merged)
    return out


def _chain_groups(doc, uidoc, plan, progress, rep, lang):
    """v2 (user 2026-11-11, Preset mode): one chain per callout group (core / stair and its levels from the
    callout tool; a layout change between levels = another group = its own sheets). A new keyplan is made by
    the first group only; own sheet numbers continue after the previous group's last sheet."""
    names = []
    first_number = plan.get("first_number")
    kp_name = None
    groups = list(plan["groups"])
    if not [g for g in groups if g.get("rooms")] and len(groups) > 1 and u"%s" % (plan.get("per_sheet") or "auto") != "1":
        groups = _merge_groups(doc, uidoc, groups, plan, progress, rep, lang)
    for g in groups:
        sub = dict(plan)
        sub.pop("groups", None)
        sub.pop("callout_id", None)
        sub.pop("new_callout", None)
        sub["levels"] = list(g["levels"])
        if g.get("merged"):
            sub["by_height"] = False            # each level keeps its own callout and plans
        if g.get("rooms"):                      # Phòng kỹ thuật: one level, its rooms (2026-11-13)
            sub["rooms"] = g["rooms"]
        elif g.get("callout_id"):
            sub["callout_id"] = g["callout_id"]
        else:
            sub["new_callout"] = g["new_callout"]
        if kp_name:
            sub.pop("keyplan_new", None)
            ov = dict(sub.get("overrides") or {})
            ov["keyplan"] = kp_name
            sub["overrides"] = ov
        if first_number and not sub.get("iso"):
            sub["first_number"] = first_number
        part = {"steps": [], "sheets": [], "notes": [], "callout": u""}
        try:
            _chain(doc, uidoc, sub, progress, part, lang)
        finally:
            for st in part["steps"]:
                st["step"] = u"%s · %s" % (g.get("name") or u"?", st["step"])
            rep["steps"].extend(part["steps"])
            rep["sheets"].extend(part["sheets"])
            rep["notes"].extend(part["notes"])
            if part["callout"]:
                names.append(part["callout"])
            rep["callout"] = u", ".join(names)
        if (sub.get("keyplan_new") or {}).get("name"):
            kp_name = sub["keyplan_new"]["name"]
        if part["sheets"] and first_number:
            first_number = next_number(part["sheets"][-1]["number"])


def _step(doc, rep, no, fn, progress):
    """Run fn() inside its own TransactionGroup (one undo step). Failing / cancelled -> rolled back, Stop."""
    name = STEP_NAMES[no]
    t0 = time.time()
    tg = DB.TransactionGroup(doc, u"Dàn trang tự động - %d %s" % (no, name))
    tg.Start()
    row = {"no": no, "step": name, "ok": False, "seconds": 0.0, "lines": []}
    rep["steps"].append(row)

    def prog(i, n, item):
        if progress is None:
            return True
        return progress(no, name, i, n, item) is not False

    try:
        changed = fn(row, prog)
        if changed:
            tg.Assimilate()
        else:
            tg.RollBack()
        row["ok"] = True
    except Stop as e:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        row["lines"].append(u"%s" % e)
        row["seconds"] = round(time.time() - t0, 1)
        raise
    except Exception as e:
        import traceback
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        row["lines"].append(u"%s" % e)
        row["trace"] = traceback.format_exc()
        row["seconds"] = round(time.time() - t0, 1)
        raise Stop(u"%s: %s" % (name, e))
    row["seconds"] = round(time.time() - t0, 1)


def _chain(doc, uidoc, plan, progress, rep, lang):
    import av_dan_trang as core
    state = {"callout_id": plan.get("callout_id") or 0, "sheet_ids": [], "jobs": None}

    # 1 callout (only when a new one was asked for)
    nc = plan.get("new_callout")
    rooms = plan.get("rooms") or []          # Phòng kỹ thuật (user 2026-11-13): many callouts on one level
    if rooms:
        state["room_ids"] = [int(r["callout_id"]) for r in rooms if r.get("callout_id")]
        todo = [r["new_callout"] for r in rooms if not r.get("callout_id") and r.get("new_callout")]
        if todo:
            def s1r(row, prog):
                import av_callout_core as CC
                for k in range(len(todo)):
                    it = todo[k]
                    if not prog(k, len(todo), it["item"].get("name") or u"room"):
                        raise Stop(u"cancelled")
                    r = CC.run(doc, uidoc, {"lang": lang, "parent_id": it["parent_id"], "kinds": ["room"],
                                            "items": [it["item"]]})
                    if not r.get("made"):
                        row["lines"].append(u"%s: %s" % (it["item"].get("name"),
                                                         u"; ".join(r.get("failed") or []) or u"not made"))
                        continue
                    state["room_ids"].append(int(r["made"][0]["view_id"]))
                    row["lines"].append(u"%s" % r["made"][0]["view"])
                return True
            _step(doc, rep, 1, s1r, progress)
        if not state["room_ids"]:
            raise Stop(u"no room callout")
        state["callout_id"] = state["room_ids"][0]
    if nc and not rooms:
        def s1(row, prog):
            import av_callout_core as CC
            if not prog(0, 1, u"callout"):
                raise Stop(u"cancelled")
            r = CC.run(doc, uidoc, {"lang": lang, "parent_id": nc["parent_id"], "kinds": [nc["item"]["kind"]],
                                    "items": [nc["item"]]})
            if not r.get("made"):
                raise Exception(u"; ".join(r.get("failed") or []) or u"no callout made")
            state["callout_id"] = r["made"][0]["view_id"]
            row["lines"].append(u"%s" % r["made"][0]["view"])
            for x in r.get("notes") or []:
                row["lines"].append(x)
            return True
        _step(doc, rep, 1, s1, progress)

    co = doc.GetElement(eid(state["callout_id"])) if state["callout_id"] else None
    if co is None:
        raise Stop(u"no callout")
    rep["callout"] = co.Name

    # 2 keyplan (only when a new one was asked for)
    kn = plan.get("keyplan_new")
    overrides = dict(plan.get("overrides") or {})
    if kn and kn.get("name"):
        def s2(row, prog):
            import av_keyplan as KP
            if not prog(0, 1, kn["name"]):
                raise Stop(u"cancelled")
            r = KP.run(doc, uidoc, {"lang": lang, "rows": [{"name": kn["name"], "source": "model",
                                                             "link": kn.get("link") or u"",
                                                             "level": kn.get("level") or u""}]})
            for x in r.get("notes") or []:
                row["lines"].append(x)
            if not r.get("made"):
                errs = [x.get("error") for x in (r.get("rows") or []) if x.get("error")]
                raise Exception(u"keyplan not made %s" % u"; ".join(errs))
            row["lines"].append(kn["name"])
            return True
        _step(doc, rep, 2, s2, progress)
        overrides["keyplan"] = kn["name"]

    # jobs (read-only; 19_/03_build_jobs)
    cfg = {"callout_id": iv(co.Id), "preset": plan.get("preset") or u"", "levels": list(plan.get("levels") or []),
           "per_sheet": plan.get("per_sheet") or "auto", "views": list(plan.get("views") or []),
           "overrides": overrides, "sheet_params": dict(plan.get("sheet_params") or {}),
           "no_preset": bool(plan.get("no_preset"))}           # v2 Custom: window's own settings only
    if plan.get("by_height") is not None:       # 2026-11-17 joined groups: one plan per level
        cfg["by_height"] = bool(plan["by_height"])
        cfg["by_layout"] = bool(plan["by_height"])
    if plan.get("iso") is not None:
        cfg["iso"] = bool(plan["iso"])
    if plan.get("first_number"):
        cfg["first_number"] = plan["first_number"]
    if plan.get("code"):
        cfg["code"] = plan["code"]
    jr = build_jobs(doc, cfg)
    if jr.get("ask"):
        raise Stop(u"; ".join(jr["ask"]))
    jobs = jr["jobs"]
    if rooms and jobs:
        jobs, rnotes = room_jobs(doc, jobs[0], state["room_ids"], (plan.get("levels") or [u""])[0],
                                 plan.get("room_name"))
        rep["notes"].extend(rnotes)
    for j in jobs:
        j["lang"] = lang
    rep["notes"].extend(jr.get("notes") or [])

    # 3 Dàn trang sheets (+ title block ticks / author)
    n_rep0, n_ids0 = len(rep["sheets"]), len(state["sheet_ids"])
    state["new_sheet_ids"] = []          # sheets this run created (not ones that existed before it)
    # 2026-11-17 (user: "Only auto dims"): the views that exist before this run. Dàn trang copies a callout
    # WITH its detailing, so a hand-dimensioned source brought its dims along and Auto annotate added a
    # second set on top (P5 PHÒNG QUẠT THẢI 01: 11 + 8 dims). Step 5 drops the copied dims of NEW views only.
    state["views_before"] = set(int(i.Value) if hasattr(i, "Value") else int(i.IntegerValue)
                                for i in DB.FilteredElementCollector(doc).OfClass(DB.View).ToElementIds())

    def s3(row, prog):
        try:
            return s3_make(row, prog)
        except Exception:
            # 2026-11-13 review: the step is rolled back by _step, so its sheets are gone: take them out of
            # the report too (it used to list sheets that no longer exist)
            n_gone = len(rep["sheets"]) - n_rep0
            del rep["sheets"][n_rep0:]
            del state["sheet_ids"][n_ids0:]
            del state["new_sheet_ids"][:]
            if n_gone:
                row["lines"].append(u"%d sheet(s) made before the stop were undone with the step" % n_gone)
            raise

    def s3_make(row, prog):
        cache = {}
        made = 0
        if rooms:
            made = run_room_sheets(doc, uidoc, jobs, row, prog, rep, state)
        for k in range(0 if not rooms else len(jobs), len(jobs)):
            j = jobs[k]
            if not prog(k, len(jobs), j["sheet_number"]):
                raise Stop(u"cancelled")
            r = core.run(doc, uidoc, j, cache)
            sid = r.get("sheet_id")
            if sid:
                state["sheet_ids"].append(int(sid))
                if not r.get("existing_sheet"):
                    state["new_sheet_ids"].append(int(sid))
                made += 1
                rep["sheets"].append({"id": int(sid), "number": j["sheet_number"], "name": j["sheet_name"],
                                      "views": len(r.get("views_created") or []), "tidy": None})
            for x in r.get("important") or []:
                row["lines"].append(u"%s: %s" % (j["sheet_number"], x))
            for x in _grid_notes(r):
                row["lines"].append(u"%s: %s" % (j["sheet_number"], x))
        if made and plan.get("name_pattern"):  # v3: the Advanced tab's view-name pattern
            n_ren = rename_sheet_views(doc, state["sheet_ids"], plan["name_pattern"], list(plan.get("views") or []))
            row["lines"].append(u"%d view(s) renamed by '%s'" % (n_ren, plan["name_pattern"]))
        if made and (plan.get("tb_yes") or plan.get("tb_texts")):
            t = DB.Transaction(doc, u"Title block")
            t.Start()
            try:
                n = set_titleblock(doc, state["sheet_ids"], set(plan.get("tb_ticks") or []),
                                   plan.get("tb_yes") or [], plan.get("tb_texts") or {})
                t.Commit()
                row["lines"].append(u"title block: %d value(s)" % n)
            except Exception:
                if t.HasStarted() and not t.HasEnded():
                    t.RollBack()
                raise
        row["lines"].insert(0, u"%d sheet(s)" % made)
        return made > 0
    _step(doc, rep, 3, s3, progress)
    if not state["sheet_ids"]:
        raise Stop(u"no sheet made")

    views = find_views(doc, state["sheet_ids"])
    by_kind = {}
    sheet_kinds = {}
    for s in views.get("sheets") or []:
        ks = set()
        for v in s["views"]:
            by_kind.setdefault(v["kind"], []).append(v)
            ks.add(v["kind"])
        sheet_kinds[s["sheet_id"]] = ks

    # 4 Hoàn thiện phòng (build only, no labels)
    picks = plan.get("rf_picks") or {}
    # 2026-11-17 (user, G19 lifts HẦM 2-1: "it doesn't auto add the finish floor"): every view starts from the
    # automatic choice (as Phòng kỹ thuật always did) and the window's picks only change it (type / height, or a
    # room ticked off). Before, only picks were built, and the window scans ONE existing callout per level before
    # Create: callouts made at Create (HẦM 2) and the second core on a level (lõi 1 HẦM 1) got nothing.
    if plan.get("rf_on"):
        def s4(row, prog):
            import av_room_finish as RF
            todo = []
            for kind, mode in (("tran", "ceiling"), ("lat_san", "floor"), ("tuong_san", "floor")):
                if kind == "tran" and plan.get("kind") == "stair":
                    continue
                for v in by_kind.get(kind) or []:
                    todo.append((v, mode))
            built = 0
            for k in range(len(todo)):
                v, mode = todo[k]
                if not prog(k, len(todo), v["name"]):
                    raise Stop(u"cancelled")
                view = doc.GetElement(eid(v["id"]))
                if RF.mode_of(view) != mode:
                    row["lines"].append(u"%s: not a %s plan, skipped" % (v["name"], mode))
                    continue
                sc = scan_view(doc, view, lang)
                lv_id = iv(view.GenLevel.Id) if view.GenLevel is not None else 0
                hits = {}
                if True:
                    # automatic: every unfinished room of the view not bigger than its crop (window default:
                    # the open basement around a room is never built), default type and height
                    names, best, mdef = finish_choices(doc, mode)
                    # the most used type that has a known height / offset (G19 2026-11-13: the most used
                    # ceiling '600 x 1200mm Grid' had none, so no ceiling could be built)
                    tname, h_ = u"", None
                    for nm in [best] + [x for x in names if x != best]:
                        if not nm:
                            continue
                        h_ = default_height(doc, view.GenLevel, mode, nm, mdef)
                        if h_ is not None:
                            tname = nm
                            break
                    if not tname:
                        typed = (plan.get("rf_auto_h") or {}).get(mode)      # the window's own field
                        if typed is not None and best:
                            tname, h_ = best, float(typed)
                        else:
                            row["lines"].append(u"%s: no %s type with a known height, only your picks are "
                                                u"built (type a height on the Room finishes step)" % (v["name"], mode))
                    if tname:
                        crop = view.CropBox
                        crop_m2 = abs((crop.Max.X - crop.Min.X) * (crop.Max.Y - crop.Min.Y)) * (FT / 1000.0) ** 2
                        for r in sc["rows"]:
                            if r.get("status") != "none" or (r.get("area_m2") or 0) > crop_m2:
                                continue
                            hits[r["key"]] = {"type": tname, "height": h_}
                # the window's picks for this level change the automatic choice: their type / height, or left out
                # when ticked off (rooms of other levels matched by position, as before)
                if picks.get(mode):
                    mine = [x for x in picks[mode] if int(x.get("level_id") or 0) == lv_id] or \
                        [x for x in picks[mode] if x.get("any_level")]
                    for key, pk in match_rows(mine, sc["rows"]).items():
                        for r in sc["rows"]:
                            if r["key"] == key and r.get("status") == "none":
                                if pk.get("on", True) and pk.get("type"):
                                    hits[key] = pk
                                else:
                                    hits.pop(key, None)
                if not hits:
                    row["lines"].append(u"%s: nothing to build" % v["name"])
                    continue
                types, offs = {}, {}
                for key, pk in hits.items():
                    types[key] = pk["type"]
                    if pk.get("height") is not None:
                        offs[key] = pk["height"]
                try:
                    r = RF.run(doc, uidoc, {"lang": lang, "view_id": v["id"], "room_ids": list(hits.keys()),
                                            "types": types, "offsets": offs, "create": True, "label": False},
                               sc)
                except Exception as e:
                    row["lines"].append(u"%s: %s" % (v["name"], e))
                    continue
                built += int(r.get("built") or 0)
                row["lines"].append(u"%s: %d built" % (v["name"], int(r.get("built") or 0)))
                for s in r.get("skipped") or []:
                    row["lines"].append(u"  %s: %s" % (s.get("room"), s.get("reason")))
                for x in r.get("notes") or []:
                    row["lines"].append(u"  %s" % x)
            row["lines"].insert(0, u"%d finish(es) built" % built)
            return built > 0
        _step(doc, rep, 4, s4, progress)

    # 5 Auto annotate (per plan kind) + material legend
    if plan.get("annot_on", True):
        def s5(row, prog):
            import av_auto_annotate as AA
            per_view, ids = {}, []
            legend_on = plan.get("legend_on", True)
            for kind in ANNOT_KINDS:
                # v3: the window's per-plan items (Advanced tab) and the Material legend step chip
                items = annotate_items(kind, plan.get("kind") == "stair",
                                       (plan.get("annot_items") or {}).get(kind), legend_on)
                if items is None:
                    continue
                for v in by_kind.get(kind) or []:
                    per_view[int(v["id"])] = items
                    ids.append(int(v["id"]))
            if not ids:
                row["lines"].append(u"no TƯỜNG XÂY / TRẦN / LÁT SÀN view")
                return False
            # 2026-11-17 "Only auto dims": the dims a NEW view copied from its source callout go, so the
            # view gets one set (Auto annotate's). Views that existed before this run are never touched;
            # spot elevations stay (Auto annotate skips spots that are already there).
            before = state.get("views_before")
            drop = []
            if before is not None:
                for vid in sorted(set(ids)):
                    if vid in before:
                        continue
                    # by owner view (a view collector would miss dims outside the crop)
                    drop.extend(d.Id for d in DB.FilteredElementCollector(doc).OfClass(DB.Dimension)
                                .WherePasses(DB.ElementOwnerViewFilter(eid(vid)))
                                if not isinstance(d, DB.SpotDimension))
            n_drop = 0
            if drop:
                t = DB.Transaction(doc, u"Dàn trang tự động - copied dims")
                t.Start()
                for x in drop:
                    try:
                        doc.Delete(x)
                        n_drop += 1
                    except Exception:
                        pass
                t.Commit()
            if n_drop:
                row["lines"].append(u"%d dim(s) copied from the source callout replaced by Auto annotate's"
                                    % n_drop)
            r = AA.run_views(doc, uidoc, {"lang": lang}, ids,
                             progress=lambda i, n, name: prog(i, n, name), per_view=per_view)
            if r.get("stopped"):
                raise Stop(r["stopped"])
            row["lines"].append(u"%d dimension(s), %d tag(s)" % (r.get("dims", 0), r.get("tags", 0)))
            for v in r.get("views") or []:
                line = u"%s: %d dims, %d tags (%.0f s)" % (v["view"], v.get("dims", 0), v.get("tags", 0),
                                                           v.get("seconds", 0))
                row["lines"].append(line)
                for x in v.get("notes") or []:
                    row["lines"].append(u"  %s" % x)
            for x in (r.get("skipped") or []) + (r.get("notes") or []):
                row["lines"].append(u"  %s" % x)
            changed = bool(r.get("dims") or r.get("tags") or r.get("lines") or n_drop)
            # material legend for sheets without a LÁT SÀN view (there run_views makes it)
            leg = [sid for sid in state["sheet_ids"]
                   if not (set(FLOOR_KINDS) & sheet_kinds.get(sid, set()))]   # their t_legend makes it
            if leg and legend_on:
                lr = AA.legend_sheets(doc, leg, replace=False, lang=lang)
                n = len(lr.get("legends") or [])
                row["lines"].append(u"%d material legend(s)" % n)
                for x in (lr.get("skipped") or []) + (lr.get("notes") or []):
                    row["lines"].append(u"  %s" % x)
                changed = changed or n > 0
            return changed
        _step(doc, rep, 5, s5, progress)

    # 6 Sắp xếp trang (last: the dims make the viewports bigger)
    if plan.get("tidy_on", True):
        def s6(row, prog):
            import av_sap_xep_trang as SX
            # 2026-11-10 "tidy_ask" (off by default): a short sheet gets a suggestion and one question
            # (Move and arrange both / Arrange anyway / Skip); off = left as is, as before
            ask = bool(plan.get("tidy_ask", False))
            pre = SX.run(doc, uidoc, {"sheet_ids": list(state["sheet_ids"]), "preview_only": True, "suggest": ask})
            picks = {}

            def sid_of(k, s):
                # 2026-11-13 review: each preview row carries its own sheet id (was paired by position)
                if s.get("sheet_id"):
                    return int(s["sheet_id"])
                return state["sheet_ids"][k] if k < len(state["sheet_ids"]) else None

            if ask:
                import av_sap_xep_trang_wizard as SXW
                shorts = []
                for k in range(len(pre.get("sheets") or [])):
                    s = pre["sheets"][k]
                    if not s.get("fits") and not s.get("skip") and s.get("suggestion") and sid_of(k, s):
                        shorts.append((sid_of(k, s), s["sheet"], s["suggestion"]))
                if shorts:
                    picks = SXW.ask_overflow(shorts, plan.get("lang") or "en")
            fit, left = [], []
            for k in range(len(pre.get("sheets") or [])):
                s = pre["sheets"][k]
                sid = sid_of(k, s)
                if sid is not None and ((s.get("fits") and not s.get("skip")) or sid in picks):
                    fit.append(sid)
                else:
                    left.append(s["sheet"])
                    sh = s.get("short_mm")
                    row["lines"].append(u"%s: left as is (%s)" % (s["sheet"], s.get("skip") or
                                                                 (u"%s mm short" % (sh,))))
            if not fit:
                return False
            # 2026-11-13 review (no-delete rule): untagged dashed <Hidden> lines are removed ONLY on the sheets
            # step 3 of this run created (there they are Dàn trang's own cell lines). A sheet that existed
            # before the run, or a next sheet that receives views, keeps every untagged line: it may be the
            # user's. Dàn trang now tags its cell lines (AV_SheetLayout), so those go either way.
            r = SX.run(doc, uidoc, {"sheet_ids": fit, "preview_only": False, "remove_old_lines": False,
                                    "remove_old_lines_ids": list(state.get("new_sheet_ids") or []),
                                    "overflow_by_sheet": picks,
                                    "progress": lambda i, n, name: prog(i, n, name)})
            for a in r.get("applied") or []:
                if a.get("overflow") == "move":
                    row["lines"].append(u"%s: %s -> %s%s" % (a["sheet"], u", ".join(a.get("moved_off") or []),
                                                             a.get("to"), u" (new sheet)" if a.get("new_sheet") else u""))
                elif a.get("overflow") == "anyway":
                    row["lines"].append(u"%s: parked beside the sheet: %s" % (a["sheet"],
                                                                             u", ".join(a.get("parked") or [])))
            if r.get("stopped"):
                raise Stop(r["stopped"])
            n = 0
            for a in r.get("applied") or []:
                if a.get("applied"):
                    n += 1
                    for s in rep["sheets"]:
                        if a["sheet"] == s["number"]:
                            s["tidy"] = True
            row["lines"].insert(0, u"%d sheet(s) tidied" % n)
            return n > 0
        _step(doc, rep, 6, s6, progress)
