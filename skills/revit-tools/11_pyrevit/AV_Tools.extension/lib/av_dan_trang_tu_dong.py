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
ANNOT_KINDS = ["tuong_xay", "tran", "lat_san"]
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
def annotate_items(kind, stairs=False):
    """run_views per-view settings for a plan kind, or None (stairs: no TRẦN, guide 04 §5)."""
    import av_auto_annotate_wizard as AW
    if kind not in AW.PRESET_ITEMS or (stairs and kind == "tran"):
        return None
    conv = AW.AnnotateWindow.__dict__["conv"]
    d = conv(None, set(AW.PRESET_ITEMS[kind]), ["B", "T", "L", "R"])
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
            if k in ("tran", "lat_san"):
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
        _chain(doc, uidoc, plan, progress, rep, lang)
    except Stop as e:
        rep["stopped"] = u"%s" % e
    finally:
        if outer is not None and outer.HasStarted() and not outer.HasEnded():
            outer.RollBack()
    rep["seconds"] = round(time.time() - t_all, 1)
    return rep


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
    if nc:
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
           "overrides": overrides, "sheet_params": dict(plan.get("sheet_params") or {})}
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
    for j in jobs:
        j["lang"] = lang
    rep["notes"].extend(jr.get("notes") or [])

    # 3 Dàn trang sheets (+ title block ticks / author)
    def s3(row, prog):
        cache = {}
        made = 0
        for k in range(len(jobs)):
            j = jobs[k]
            if not prog(k, len(jobs), j["sheet_number"]):
                raise Stop(u"cancelled")
            r = core.run(doc, uidoc, j, cache)
            sid = r.get("sheet_id")
            if sid:
                state["sheet_ids"].append(int(sid))
                made += 1
                rep["sheets"].append({"id": int(sid), "number": j["sheet_number"], "name": j["sheet_name"],
                                      "views": len(r.get("views_created") or []), "tidy": None})
            for x in r.get("important") or []:
                row["lines"].append(u"%s: %s" % (j["sheet_number"], x))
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
    if plan.get("rf_on") and (picks.get("ceiling") or picks.get("floor")):
        def s4(row, prog):
            import av_room_finish as RF
            todo = []
            for kind, mode in (("tran", "ceiling"), ("lat_san", "floor")):
                if not picks.get(mode):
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
                mine = [x for x in picks[mode] if int(x.get("level_id") or 0) == lv_id] or \
                    [x for x in picks[mode] if x.get("any_level")]
                hits = {}
                for key, pk in match_rows(mine, sc["rows"]).items():
                    for r in sc["rows"]:
                        if r["key"] == key and r.get("status") == "none":
                            hits[key] = pk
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
            for kind in ANNOT_KINDS:
                items = annotate_items(kind, plan.get("kind") == "stair")
                if items is None:
                    continue
                for v in by_kind.get(kind) or []:
                    per_view[int(v["id"])] = items
                    ids.append(int(v["id"]))
            if not ids:
                row["lines"].append(u"no TƯỜNG XÂY / TRẦN / LÁT SÀN view")
                return False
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
            changed = bool(r.get("dims") or r.get("tags") or r.get("lines"))
            # material legend for sheets without a LÁT SÀN view (there run_views makes it)
            leg = [sid for sid in state["sheet_ids"] if "lat_san" not in sheet_kinds.get(sid, set())]
            if leg:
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
            pre = SX.run(doc, uidoc, {"sheet_ids": list(state["sheet_ids"]), "preview_only": True})
            fit, left = [], []
            for k in range(len(pre.get("sheets") or [])):
                s = pre["sheets"][k]
                sid = state["sheet_ids"][k] if k < len(state["sheet_ids"]) else None
                if s.get("fits") and not s.get("skip"):
                    fit.append(sid)
                else:
                    left.append(s["sheet"])
                    sh = s.get("short_mm")
                    row["lines"].append(u"%s: left as is (%s)" % (s["sheet"], s.get("skip") or
                                                                 (u"%s mm short" % (sh,))))
            if not fit:
                return False
            # remove_old_lines: the untagged dashed cell lines on these sheets were drawn by step 3 of this run
            r = SX.run(doc, uidoc, {"sheet_ids": fit, "preview_only": False, "remove_old_lines": True,
                                    "progress": lambda i, n, name: prog(i, n, name)})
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
