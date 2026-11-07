# -*- coding: utf-8 -*-
"""
Dan trang tu dong - 03 build the sheet jobs  (READ-ONLY)
=======================================================
Turns "this callout + these levels + this preset" into the list of jobs for the Dan trang engine
(10_dan-trang-hoan-thien/01_dan_trang_hoan_thien.py, one job = one sheet), the way the Dan trang
button does it (lib/av_dan_trang_wizard.py build_job / build_jobs / levels_job), using the engine's
own helpers: height_plan (levels sharing one plan: TANG 4-19), callout_name_for_level,
default_host_plan, levels_fit (levels per sheet), pattern_sheet_name / callout_code (names),
av_naming.next_sheet_number + gap_numbers (ISO numbers).

Nothing is changed. Run through the pyRevit agent, engine CPython:
  run_query(engine="cpython", script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
            inputs={"callout_id": 123456, "levels": ["HẦM 3", "TẦNG MÁI"], "preset": "Thang máy"})
Inputs:
  callout_id | callout   the base callout (its own level is always included)
  preset                 Dan trang preset name ("" = the button's current preset)
  levels                 level names or ids to include; two names = a range "from, to" when
                         range=True (default); [] = the callout's own level only
  range                  True: `levels` = [from, to] -> every level between them
  by_height              True (default): levels with the same storey height below AND above share one
                         plan (the Dan trang 2.12 rule); False = one plan per level
  per_sheet              "auto" (default: as many levels as fit, engine levels_fit) | N
  first_number           first sheet number when the preset doesn't follow the ISO numbering
  code, mid, plan_type   name parts override (sheet names by pattern)
  views                  view names to use from the preset's view rows (e.g. ["TƯỜNG XÂY", "TRẦN"]);
                         [] / missing = the rows ticked in the preset
  iso                    True / False: follow the ISO numbering or not (missing = the preset's choice);
                         False needs `first_number`
  sheet_params           {Lọc Giai Đoạn Hồ Sơ / Lọc Thư Mục Sheet / STT: value} over the preset's
  overrides              {job key: value} applied to every job (e.g. {"scale": 75})
Result: {"jobs": [job for 10_], "sheets": [summary per job], "notes": [...], "ask": [...]}.
"ask" lists what is missing (the agent asks the user); "jobs" is then empty.
"""
import sys
import json

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)

import av_dan_trang_text
import av_dan_trang
import av_naming
try:                                   # always use the latest saved version of the modules
    import importlib
    av_dan_trang_text = importlib.reload(av_dan_trang_text)
    av_dan_trang = importlib.reload(av_dan_trang)
    av_naming = importlib.reload(av_naming)
except Exception:
    av_dan_trang_text = reload(av_dan_trang_text)  # noqa: F821  (IronPython 2.7)
    av_dan_trang = reload(av_dan_trang)            # noqa: F821
    av_naming = reload(av_naming)                  # noqa: F821

from pyrevit import DB

VERSION = "0.1"
core = av_dan_trang
P_GD, P_TM, P_STT = core.SHEET_PARAMS
LOC_END = u" - %s" % core.DEFAULTS["location_suffix"]


def _get_inputs():
    try:
        return dict(inputs or {})      # noqa: F821  (injected by the agent run)
    except NameError:
        return {}


def _maybe_json(v):
    if isinstance(v, (str, bytes)) or type(v).__name__ == "unicode":
        try:
            return json.loads(v)
        except Exception:
            return v
    return v


def read_preset(name):
    """(preset name, {key: value}) from the Dan trang button's pyRevit config; ("", {}) if none."""
    try:
        from pyrevit.userconfig import user_config
        if not user_config.has_section("DanTrangHoanThien_config"):
            return "", {}
        sec = user_config.get_section("DanTrangHoanThien_config")
        presets = _maybe_json(sec.get_option("presets", {})) or {}
        cur = sec.get_option("preset_current", "") or ""
        pick = name or cur
        if isinstance(presets, dict) and pick in presets:
            return pick, dict(presets[pick] or {})
    except Exception:
        pass
    return "", {}


def find_callout(cfg):
    if cfg.get("callout_id"):
        v = doc.GetElement(core.eid(cfg["callout_id"]))          # noqa: F821
        if isinstance(v, DB.View) and v.IsCallout:
            return v
    want = cfg.get("callout") or u""
    if want:
        for v in core.list_callouts(doc):                          # noqa: F821
            if v.Name == want:
                return v
    return None


def pick_levels(cfg, own, all_levels):
    """Levels the user asked for (low -> high), own level always in."""
    asked = cfg.get("levels") or []
    by = {}
    for l in all_levels:
        by[l.Name] = l
        by[u"%d" % int(l.Id.Value)] = l
    found, missing = [], []
    for a in asked:
        l = by.get(u"%s" % a)
        if l is None:
            missing.append(u"%s" % a)
        else:
            found.append(l)
    if cfg.get("range", True) and len(found) == 2:
        lo = min(found[0].ProjectElevation, found[1].ProjectElevation)
        hi = max(found[0].ProjectElevation, found[1].ProjectElevation)
        found = []
        for l in all_levels:
            if lo - 1e-6 <= l.ProjectElevation <= hi + 1e-6:
                found.append(l)
    keep = {}
    for l in found + [own]:
        keep[l.Id.Value] = l
    out = sorted(keep.values(), key=lambda l: l.ProjectElevation)
    return out, missing


def plan_reps(cfg, own, chosen, all_levels):
    """[(level drawn, [first, last] of its run or [], label)] for the chosen levels."""
    if not cfg.get("by_height", True):
        out = []
        for l in chosen:
            out.append((l, [], u""))
        return out
    ids = set()
    for l in chosen:
        ids.add(l.Id.Value)
    out = []
    for g in core.height_groups(all_levels):
        hit = False
        for l in g:
            if l.Id.Value in ids:
                hit = True
        if not hit:
            continue
        rep = g[0]
        for l in g:
            if l.Id.Value == own.Id.Value:
                rep = l
        if rep.Id.Value not in ids:          # run only partly asked for: draw on its lowest asked level
            for l in g:
                if l.Id.Value in ids:
                    rep = l
                    break
        span = [g[0], g[-1]] if len(g) > 1 else []
        out.append((rep, span, core.group_label(g) if len(g) > 1 else u""))
    return out


def level_entry(co, lv, label, callouts_by_level, host_floor):
    """One engine `levels` entry for level `lv` + a plain description (what the run will do)."""
    if co.GenLevel is not None and lv.Id.Value == co.GenLevel.Id.Value:
        return {"callout_id": int(co.Id.Value)}, u"own callout"
    wants = [core.callout_name_for_level(co, lv)]
    if label:
        wants.insert(0, core.callout_name_for_level(co, lv, label))
    for v in callouts_by_level.get(lv.Id.Value, []):
        if v.Name in wants:
            return {"callout_id": int(v.Id.Value)}, u"existing callout '%s'" % v.Name
    if host_floor == "new":
        return ({"copy_from_id": int(co.Id.Value), "host_plan_id": 0, "level_id": int(lv.Id.Value)},
                u"new callout on a new plan")
    plans = []
    for p in core.floor_plans_on_level(doc, lv):                  # noqa: F821
        if not p.Name.endswith(LOC_END):
            plans.append(p)
    best = core.default_host_plan(doc, co, plans) if plans else None   # noqa: F821
    if best is None:
        return ({"copy_from_id": int(co.Id.Value), "host_plan_id": 0, "level_id": int(lv.Id.Value)},
                u"new callout on a new plan (level has no floor plan)")
    return ({"copy_from_id": int(co.Id.Value), "host_plan_id": int(best.Id.Value)},
            u"new callout on '%s'" % best.Name)


def recipe_of(p, views=None):
    """Recipe rows: the preset's ticked rows, or the rows named in `views` (in the preset's order)."""
    rows = p.get("view_rows") or core.PRESET
    ticks = p.get("wz_ticks") or []
    out = []
    for i in range(len(rows)):
        r = list(rows[i])
        if views:
            if r[0] not in views:
                continue
        elif i < len(ticks) and not ticks[i]:
            continue
        while len(r) < 4:
            r.append(u"")
        if r[0]:
            out.append(r[:4])
    return out


def iso_numbers(p, co, n, gap, existing):
    """ISO numbers when the preset follows them: (numbers, prefix, folder, Lọc Giai Đoạn) or None."""
    if not p.get("wz_iso"):
        return None
    prefix = p.get("wz_stage") or u""
    st = av_naming.stage(prefix)
    if st is None:                          # the preset may keep the stage name
        for s in av_naming.STAGES:
            if s[1] == prefix:
                st = s
    if st is None:
        return None
    folder = p.get("wz_folder") or av_naming.suggest_folder(st[0], co.Name)
    if not folder:
        return None
    first = av_naming.next_sheet_number(existing, st[0], folder)
    if not first:
        return None
    return core.gap_numbers(first, n, gap, taken=existing), st[0], folder, st[2]


def main():
    cfg = _get_inputs()
    res = {"version": VERSION, "jobs": [], "sheets": [], "notes": [], "ask": []}
    co = find_callout(cfg)
    if co is None:
        res["ask"].append("callout: which callout (id or exact name)?")
        return res
    if co.GenLevel is None:
        res["ask"].append(u"callout '%s' has no level" % co.Name)
        return res
    pname, p = read_preset(cfg.get("preset") or "")
    res["preset"] = pname
    if not pname:
        res["notes"].append("No Dan trang preset found: engine defaults used (views TƯỜNG XÂY / LÁT SÀN / "
                            "TRẦN / CHI TIẾT, 1:50, FPT P5_Khung A1). Cần xác nhận lại.")
    all_levels = sorted(DB.FilteredElementCollector(doc).OfClass(DB.Level), key=lambda l: l.ProjectElevation)  # noqa: F821
    chosen, missing = pick_levels(cfg, co.GenLevel, all_levels)
    if missing:
        res["ask"].append(u"levels not found: %s" % u", ".join(missing))
        return res
    reps = plan_reps(cfg, co.GenLevel, chosen, all_levels)

    # callouts of the same view type per level (to reuse the ones already made)
    by_level = {}
    for v in core.list_callouts(doc):                              # noqa: F821
        if v.ViewType == co.ViewType and v.GenLevel is not None and v.Id != co.Id:
            by_level.setdefault(v.GenLevel.Id.Value, []).append(v)

    recipe = recipe_of(p, cfg.get("views") or [])
    if cfg.get("views"):
        got = []
        for r in recipe:
            got.append(r[0])
        for v in cfg["views"]:
            if v not in got:
                res["ask"].append(u"view '%s' is not in the preset's view rows" % v)
        if res["ask"]:
            return res
    kinds = []
    for r in recipe:
        kinds.append(r[2] or "plan")
    scale = int(p.get("scale") or core.DEFAULTS["scale"])
    host_floor = p.get("host_floor") or "existing"
    loc_on = bool(p.get("loc_on"))

    base = {"lang": "vi", "count": 0, "recipe": recipe, "scale": scale,
            "titleblock": p.get("titleblock") or core.DEFAULTS["titleblock"],
            "crop_pattern": p.get("crop_pattern") or u"",
            "viewport_type": p.get("viewport_type") if p.get("viewport_type") is not None
            else core.DEFAULTS["viewport_type"],
            "host_floor": host_floor, "host_ceiling": p.get("host_ceiling") or "existing",
            "location": loc_on, "location_template": p.get("loc_tpl") or u"",
            "legends": list(p.get("legends") or []), "schedules": list(p.get("schedules") or [])}
    if isinstance(p.get("layout"), dict):
        base["layout"] = p["layout"]
    if loc_on and p.get("wz_loc_kind") == "keyplan":
        base.update({"location_kind": "keyplan", "keyplan": p.get("wz_keyplan") or u"", "mark": "auto",
                     "mark_shape": p.get("wz_mark_shape") or "outline",
                     "mark_label": bool(p.get("wz_mark_label", True)),
                     "mark_fill": p.get("wz_mark_fill") or u"", "mark_line": p.get("wz_mark_line") or u""})
        if not base["keyplan"]:
            res["ask"].append("keyplan: the preset uses a keyplan but none is named (make one with 15_keyplan?)")
    if p.get("extra_settings"):
        res["notes"].append("Sections / elevations are drawn by hand in the Dan trang window; not made here.")
    base.update(cfg.get("overrides") or {})

    # levels per sheet
    per = cfg.get("per_sheet") or p.get("lv_per_sheet") or "auto"
    if u"%s" % per == "auto":
        area = None
        try:
            tb = core.find_titleblock(doc, base)                    # noqa: F821
            if tb is not None:
                area = core.titleblock_area(doc, tb)                # noqa: F821
        except Exception as e:
            res["notes"].append(u"Title block area not read (%s): default A1 area used." % e)
        k = core.levels_fit(co, max(1, len(recipe)), scale, area, side=loc_on)
        res["notes"].append("Levels per sheet: %d (estimate; the dry run of each sheet is the real check)." % k)
    else:
        try:
            k = max(1, int(per))
        except (TypeError, ValueError):
            k = 1
    groups = []
    for i in range(0, len(reps), k):
        groups.append(reps[i:i + k])

    # numbers
    existing = []
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):  # noqa: F821
        existing.append(s.SheetNumber)
    gap = int(p.get("nm_gap") or 0)
    pi = dict(p)
    if cfg.get("iso") is not None:
        pi["wz_iso"] = bool(cfg["iso"])
    iso = iso_numbers(pi, co, len(groups), gap, existing)
    params = {P_GD: p.get("val_gd") or u"", P_TM: p.get("val_tm") or u""}
    if iso is not None:
        numbers, prefix, folder, gd = iso
        params = {P_GD: gd, P_TM: folder}
        res["numbering"] = {"iso": True, "prefix": prefix, "folder": folder, "gap": gap}
    elif cfg.get("first_number"):
        numbers = core.gap_numbers(cfg["first_number"], len(groups), gap, taken=existing)
        res["numbering"] = {"iso": False, "first": cfg["first_number"], "gap": gap}
        if not numbers:
            res["ask"].append(u"first_number '%s' has no digits to count on" % cfg["first_number"])
            return res
    else:
        res["ask"].append("first_number: the preset has no ISO numbering; which sheet number to start from?")
        return res
    for k, v in (cfg.get("sheet_params") or {}).items():
        params[k] = v

    code = cfg.get("code") if cfg.get("code") is not None else core.callout_code(co.Name)
    mid = cfg.get("mid") if cfg.get("mid") is not None else (p.get("nm_mid") or core.NAME_MID_DEFAULT)
    ptype = cfg.get("plan_type") if cfg.get("plan_type") is not None else (p.get("nm_type") or u"")
    nm_on = bool(p.get("nm_on", True))
    if nm_on and not code:
        res["notes"].append(u"No code in the callout name '%s' (e.g. LT1 / ST02): pass `code`. Cần xác nhận lại."
                            % co.Name)

    for gi in range(len(groups)):
        grp = groups[gi]
        entries, labels, desc, lv_names = [], {}, [], []
        for rep, span, label in grp:
            e, d = level_entry(co, rep, label, by_level, host_floor)
            entries.append(e)
            if label:
                labels[u"%d" % int(rep.Id.Value)] = label
            desc.append(u"%s%s: %s" % (rep.Name, (u" (%s)" % label) if label else u"", d))
            if span:
                lv_names.append(span[0].Name)
                lv_names.append(span[1].Name)
            else:
                lv_names.append(rep.Name)
        if nm_on:
            name = core.pattern_sheet_name(mid, code, kinds, lv_names, ptype)
        else:
            name = u"%s %s" % (core.SHEET_NAME_PREFIX, co.Name)
            if len(groups) > 1:
                name += u" " + core.level_span_text(lv_names)
        job = dict(base)
        job.update({"levels": entries, "level_labels": labels, "sheet_number": numbers[gi],
                    "sheet_name": name, "batch_numbers": list(numbers),
                    "sheet_params": dict(params)})
        res["jobs"].append(job)
        res["sheets"].append({"number": numbers[gi], "name": name, "levels": desc,
                              "views": len(recipe) * len(entries)})
    res["callout"] = co.Name
    res["recipe"] = recipe
    return res


result = main()
