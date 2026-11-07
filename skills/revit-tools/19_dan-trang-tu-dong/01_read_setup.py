# -*- coding: utf-8 -*-
"""
Dan trang tu dong - 01 read setup  (READ-ONLY)
=============================================
First call of the dan-trang agent. Reads everything the agent needs BEFORE it asks the user
anything, so the question message can offer real choices:
  * the model, the Dan trang presets (pyRevit config of the Dan trang button), the current one;
  * levels low -> high + the storey-height runs (TANG 4-19 ...);
  * callouts by kind (apt / lift / stair) with the sheets they are already on;
  * title blocks, keyplan legends, existing sheet numbers;
  * Hoan thien phong room standards and Auto annotate user presets (names only).

Nothing is changed. Run through the pyRevit agent, engine CPython:
  run_query(engine="cpython",
    script='exec(open(r"<this file>", encoding="utf-8").read(), globals())',
    inputs={"kind": "lift", "preset": ""})
Inputs (all optional):
  kind    "apt" | "lift" | "stair" | ""  (= every callout)
  preset  name of a Dan trang preset to show in full ("" = the current one)
  limit   max callouts returned (default 150)
"""
import sys
import json
import re

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)

import av_dan_trang_text
import av_dan_trang
try:                                   # always use the latest saved version of the modules
    import importlib
    av_dan_trang_text = importlib.reload(av_dan_trang_text)
    av_dan_trang = importlib.reload(av_dan_trang)
except Exception:
    av_dan_trang_text = reload(av_dan_trang_text)  # noqa: F821  (IronPython 2.7)
    av_dan_trang = reload(av_dan_trang)            # noqa: F821

from pyrevit import DB

VERSION = "0.1"
FT = 304.8

# Preset keys worth showing to the user / passing to 03_build_jobs (the rest is kept but not shown)
SHOW_KEYS = ["view_rows", "wz_ticks", "scale", "titleblock", "viewport_type", "crop_pattern",
             "host_floor", "host_ceiling", "loc_on", "loc_tpl", "legends", "schedules",
             "wz_iso", "wz_stage", "wz_folder", "wz_loc_kind", "wz_keyplan",
             "nm_on", "nm_mid", "nm_type", "nm_gap", "lv_mode", "lv_per_sheet", "val_gd", "val_tm"]


def _get_inputs():
    try:
        return dict(inputs or {})      # noqa: F821  (injected by the agent run)
    except NameError:
        return {}


def _maybe_json(v):
    """pyRevit config values may come back as JSON text."""
    if isinstance(v, (str, bytes)) or type(v).__name__ == "unicode":
        try:
            return json.loads(v)
        except Exception:
            return v
    return v


def read_section(name, keys):
    """{key: value} of a pyRevit config section (the buttons' memory); {} when missing."""
    out = {}
    try:
        from pyrevit.userconfig import user_config
        if not user_config.has_section(name):
            return out
        sec = user_config.get_section(name)
        for k in keys:
            try:
                v = sec.get_option(k, None)
            except Exception:
                v = None
            if v is not None:
                out[k] = _maybe_json(v)
    except Exception as e:
        out["_error"] = u"%s" % e
    return out


def kind_of(name):
    """apt / lift / stair / other from a callout name (office naming, Cần xác nhận lại on others)."""
    up = (name or u"").upper()
    if av_dan_trang.is_apartment(name):
        return "apt"
    if u"THANG BỘ" in up or u"THANG BO" in up or re.search(u"(?<![A-Z])ST\\d", up):
        return "stair"
    if (u"LÕI THANG" in up or u"LOI THANG" in up or u"THANG MÁY" in up or u"THANG MAY" in up
            or u"CỤM THANG" in up or re.search(u"(?<![A-Z])(LT|TM)\\d", up)):
        return "lift"
    return "other"


def main():
    cfg = _get_inputs()
    want_kind = cfg.get("kind") or ""
    limit = int(cfg.get("limit") or 150)
    res = {"version": VERSION, "notes": []}

    # --- model
    res["model"] = {"title": doc.Title, "path": doc.PathName, "workshared": doc.IsWorkshared,
                    "modified": doc.IsModified}

    # --- Dàn trang presets
    dt = read_section("DanTrangHoanThien_config", ["presets", "preset_current", "lang"] + SHOW_KEYS)
    presets = dt.get("presets") or {}
    if not isinstance(presets, dict):
        presets = {}
        res["notes"].append("Dan trang presets could not be read (not a dict).")
    names = sorted(presets.keys())
    pick = cfg.get("preset") or dt.get("preset_current") or ""
    shown = {}
    if pick in presets:
        src = presets[pick] or {}
        for k in SHOW_KEYS:
            if k in src:
                shown[k] = src[k]
    res["presets"] = {"names": names, "current": dt.get("preset_current") or "", "shown": pick,
                      "settings": shown, "lang": dt.get("lang") or ""}
    if not names:
        res["notes"].append("No Dan trang preset saved yet: the agent asks for views / scale / title block.")

    # --- levels + storey-height runs
    levels = sorted(DB.FilteredElementCollector(doc).OfClass(DB.Level), key=lambda l: l.ProjectElevation)
    lv_rows = []
    for l in levels:
        lv_rows.append({"id": int(l.Id.Value), "name": l.Name, "elev_mm": int(round(l.ProjectElevation * FT))})
    runs = []
    for g in av_dan_trang.height_groups(levels):
        runs.append({"label": av_dan_trang.group_label(g), "first": g[0].Name, "last": g[-1].Name, "n": len(g)})
    res["levels"] = lv_rows
    res["height_runs"] = runs

    # --- callouts by kind, with the sheets they are already on
    placed = av_dan_trang.placed_view_sheets(doc)
    sfx = []
    for r in (shown.get("view_rows") or av_dan_trang.PRESET):
        if r and r[0]:
            sfx.append(r[0])
    calls, counts = [], {"apt": 0, "lift": 0, "stair": 0, "other": 0}
    for v in av_dan_trang.list_callouts(doc):
        try:
            if v.ViewType not in (DB.ViewType.FloorPlan, DB.ViewType.CeilingPlan):
                continue
            k = kind_of(v.Name)
            counts[k] += 1
            if want_kind and k != want_kind:
                continue
            if len(calls) >= limit:
                continue
            parent = doc.GetElement(v.GetCalloutParentId())
            calls.append({"id": int(v.Id.Value), "name": v.Name, "kind": k,
                          "view_type": "ceiling" if v.ViewType == DB.ViewType.CeilingPlan else "plan",
                          "level": v.GenLevel.Name if v.GenLevel is not None else "",
                          "parent": parent.Name if parent is not None else "",
                          "code": av_dan_trang.callout_code(v.Name),
                          "on_sheets": av_dan_trang.done_sheets(placed, v.Name, sfx)})
        except Exception as e:
            res["notes"].append(u"callout %s: %s" % (v.Id.Value, e))
    res["callouts"] = calls
    res["callout_counts"] = counts
    if want_kind and counts.get(want_kind, 0) > limit:
        res["notes"].append("Only the first %d callouts are listed (raise 'limit')." % limit)

    # --- title blocks, keyplans, sheets
    tbs = []
    for label, t in av_dan_trang.list_titleblocks(doc):
        tbs.append(label)
    res["titleblocks"] = tbs
    kps = []
    try:
        for n, info in av_dan_trang.list_keyplans(doc):
            kps.append({"name": n, "ready": bool(info.get("ready")), "level": info.get("level") or ""})
    except Exception as e:
        res["notes"].append(u"keyplans: %s" % e)
    res["keyplans"] = kps
    nums = []
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        nums.append(s.SheetNumber)
    nums.sort()
    res["sheet_numbers"] = nums

    # --- other tools' memory (names only)
    rf = read_section("RoomFinish_config", ["room_standards"])
    std = rf.get("room_standards")
    std_names = []
    if isinstance(std, list):
        for s in std:
            if isinstance(s, dict) and s.get("name"):
                std_names.append(s["name"])
    elif isinstance(std, dict):
        std_names = sorted(std.keys())
    res["room_standards"] = std_names
    aa = read_section("AutoAnnotate_config", ["aa_user_presets"])
    aap = aa.get("aa_user_presets")
    res["annotate_presets"] = sorted(aap.keys()) if isinstance(aap, dict) else []
    return res


result = main()
