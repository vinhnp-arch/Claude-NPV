# -*- coding: utf-8 -*-
"""Setup check (v0.1, 2026-11-11, user: "for each different project, what are the steps in setting up the tool?").

READ-ONLY. Run once on a new model: lists what the dàn trang tools need and whether this model has it, so
setup takes minutes instead of trial runs (lesson of P5: a preset saved on P4 gave wrong templates, a 1:150
ceiling and a location plan instead of the keyplan).

run(doc) -> {"rows": [{"status": ok|warn|bad, "area", "what", "detail", "fix"}], "counts": {...}}
Areas: Model, Dàn trang preset "<name>", Keyplans, Auto annotate, Hoàn thiện phòng, Sheets.
IronPython 2.7 and CPython (agent) both.
"""
try:
    from pyrevit.api import DB
except Exception:
    from pyrevit import DB

VERSION = "0.1"

TX = {
    "en": {
        "model": u"Model", "keyplans": u"Keyplans", "annot": u"Auto annotate", "rf": u"Hoàn thiện phòng",
        "sheets": u"Sheets", "preset": u"Dàn trang preset \"%s\"",
        "central": u"This looks like a central / shared file. Work on a saved detached copy.",
        "copy_ok": u"Not a central file.",
        "no_presets": u"No Dàn trang preset saved yet.",
        "no_presets_fix": u"Open Dàn trang hoàn thiện, set views / templates / title block / keyplan, save a preset per kind (Thang máy, Thang bộ, Căn hộ).",
        "titleblock": u"Title block", "view_type": u"View type", "template": u"View template",
        "template_scale": u"Template locks another scale", "keyplan": u"Keyplan", "legend": u"Legend",
        "fix_titleblock": u"Pick this project's title block in the preset (Step 3).",
        "fix_view_type": u"Pick a view type that exists in this model (Step 1 view rows).",
        "fix_template": u"Pick this project's template for this row (e.g. the one your own sheets use).",
        "fix_tpl_scale": u"Pick a template at the sheet scale, or tick \"Copy templates at the sheet's scale\" (More).",
        "fix_tpl_scale_on": u"\"Copy templates at the sheet's scale\" is ticked: a copy at the sheet scale will be used.",
        "fix_keyplan": u"Make the keyplan with the Keyplan tool, then pick it in the preset (Location).",
        "fix_legend": u"Load / make this legend, or untick it in the preset.",
        "loc_plan": u"Location = location plan (a shrunk floor plan), but this model has keyplans.",
        "loc_plan_fix": u"Preset → Step 3 → Location → Keyplan, pick the keyplan, save.",
        "loc_off": u"No location view on the sheets.",
        "margin_off": u"No annotation margin: sheets may be too full once dims / tags are added.",
        "margin_fix": u"More → Annotation margin → use the measured value (42 mm at 1:50), then adjust.",
        "margin_ok": u"Annotation margin %g mm.",
        "kp_none": u"No keyplan made by the Keyplan tool in this model.",
        "kp_none_fix": u"Run Keyplan (Views panel) once per floor shape: basements, podium, typical, roof.",
        "kp_row": u"%s (level %s, %s)", "kp_notready": u"not finished",
        "dim_type": u"Dimension type \"%s\"", "dim_fix": u"Load / make it (Revit standard), or set another in Auto annotate.",
        "tag_cat": u"%s tag types", "tag_none_fix": u"Load a %s tag family, or those tags are skipped.",
        "tag_n": u"%d type(s), e.g. %s",
        "lomo": u"Opening tag family AV-Tag-Window-Lomo (door / window H1-H2)",
        "lomo_fix": u"Load AV-Tag-Window-Lomo, or door / window tags use another tag family.",
        "floor_types": u"Floor finish types (%s…)", "floor_fix": u"Make floor types named %s… or set the prefix in Hoàn thiện phòng.",
        "ceil_types": u"Ceiling types", "ceil_fix": u"Load ceiling types (e.g. Tran betong).",
        "keynote": u"Keynote tag \"… Finishes Floor / Ceiling\"",
        "keynote_fix": u"Load AV_Keynote Tag; without it labels use a plain tag (the chain builds without labels).",
        "std": u"Room standards (room → finish)", "std_none": u"none saved (types picked by the tool's own rule)",
        "std_fix": u"Optional: save room standards in Hoàn thiện phòng.",
        "param": u"Sheet parameter \"%s\"", "param_fix": u"Add this sheet parameter (shared / project), or the sheets can't be filed in the browser.",
        "n_found": u"%d found",
    },
    "vi": {
        "model": u"Mô hình", "keyplans": u"Keyplan", "annot": u"Auto annotate", "rf": u"Hoàn thiện phòng",
        "sheets": u"Sheet", "preset": u"Preset dàn trang \"%s\"",
        "central": u"Có vẻ là file central / dùng chung. Hãy làm trên bản sao detached đã lưu.",
        "copy_ok": u"Không phải file central.",
        "no_presets": u"Chưa lưu preset dàn trang nào.",
        "no_presets_fix": u"Mở Dàn trang hoàn thiện, chọn view / template / khung tên / keyplan, lưu preset cho từng loại (Thang máy, Thang bộ, Căn hộ).",
        "titleblock": u"Khung tên", "view_type": u"Loại view", "template": u"View template",
        "template_scale": u"Template khóa tỉ lệ khác", "keyplan": u"Keyplan", "legend": u"Legend",
        "fix_titleblock": u"Chọn khung tên của dự án này trong preset (Bước 3).",
        "fix_view_type": u"Chọn loại view có trong mô hình này (dòng view, Bước 1).",
        "fix_template": u"Chọn template của dự án này cho dòng này (vd. template sheet của bạn đang dùng).",
        "fix_tpl_scale": u"Chọn template đúng tỉ lệ sheet, hoặc tích \"Sao chép template theo tỉ lệ sheet\" (Thêm).",
        "fix_tpl_scale_on": u"Đã tích \"Sao chép template theo tỉ lệ sheet\": sẽ dùng bản sao đúng tỉ lệ.",
        "fix_keyplan": u"Tạo keyplan bằng công cụ Keyplan, rồi chọn trong preset (Vị trí).",
        "fix_legend": u"Nạp / tạo legend này, hoặc bỏ chọn trong preset.",
        "loc_plan": u"Vị trí = mặt bằng vị trí (mặt bằng thu nhỏ), nhưng mô hình đã có keyplan.",
        "loc_plan_fix": u"Preset → Bước 3 → Vị trí → Keyplan, chọn keyplan, lưu.",
        "loc_off": u"Sheet không có view vị trí.",
        "margin_off": u"Chưa có lề ghi chú: sheet có thể chật khi thêm kích thước / tag.",
        "margin_fix": u"Thêm → Lề ghi chú → dùng giá trị đo (42 mm ở 1:50), rồi chỉnh.",
        "margin_ok": u"Lề ghi chú %g mm.",
        "kp_none": u"Mô hình chưa có keyplan nào do công cụ Keyplan tạo.",
        "kp_none_fix": u"Chạy Keyplan (bảng Views) một lần cho mỗi dạng sàn: hầm, khối đế, tầng điển hình, mái.",
        "kp_row": u"%s (tầng %s, %s)", "kp_notready": u"chưa xong",
        "dim_type": u"Kiểu kích thước \"%s\"", "dim_fix": u"Nạp / tạo (tiêu chuẩn Revit), hoặc chọn kiểu khác trong Auto annotate.",
        "tag_cat": u"Kiểu tag %s", "tag_none_fix": u"Nạp family tag %s, nếu không các tag này bị bỏ qua.",
        "tag_n": u"%d kiểu, vd. %s",
        "lomo": u"Family tag lỗ mở AV-Tag-Window-Lomo (cửa / cửa sổ H1-H2)",
        "lomo_fix": u"Nạp AV-Tag-Window-Lomo, nếu không tag cửa dùng family khác.",
        "floor_types": u"Loại sàn hoàn thiện (%s…)", "floor_fix": u"Tạo loại sàn tên %s… hoặc đổi tiền tố trong Hoàn thiện phòng.",
        "ceil_types": u"Loại trần", "ceil_fix": u"Nạp loại trần (vd. Tran betong).",
        "keynote": u"Tag keynote \"… Finishes Floor / Ceiling\"",
        "keynote_fix": u"Nạp AV_Keynote Tag; nếu không, nhãn dùng tag thường (chuỗi dựng không nhãn).",
        "std": u"Tiêu chuẩn phòng (phòng → hoàn thiện)", "std_none": u"chưa lưu (công cụ tự chọn loại)",
        "std_fix": u"Tùy chọn: lưu tiêu chuẩn phòng trong Hoàn thiện phòng.",
        "param": u"Tham số sheet \"%s\"", "param_fix": u"Thêm tham số sheet này (shared / project), nếu không sheet không xếp được thư mục.",
        "n_found": u"tìm thấy %d",
    },
}


def T(lang, key, *a):
    s = TX.get(lang, TX["en"]).get(key) or TX["en"].get(key, key)
    return s % a if a else s


def _row(rows, status, area, what, detail=u"", fix=u""):
    rows.append({"status": status, "area": area, "what": what, "detail": detail, "fix": fix if status != "ok" else u""})


def _type_names(doc, cat):
    out = []
    try:
        for t in DB.FilteredElementCollector(doc).OfCategory(cat).WhereElementIsElementType():
            fam = getattr(t, "FamilyName", u"") or u""
            nm = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
            nm = nm.AsString() if nm is not None else u""
            out.append(u"%s : %s" % (fam, nm) if fam else nm)
    except Exception:
        pass
    return out


def check_model(doc, lang, rows):
    area = T(lang, "model")
    central = False
    try:
        central = doc.IsWorkshared and doc.GetWorksharingCentralModelPath() is not None and not doc.IsDetached
    except Exception:
        central = False
    _row(rows, "warn" if central else "ok", area, doc.Title, T(lang, "central") if central else T(lang, "copy_ok"))


def check_presets(doc, lang, rows, keyplan_names):
    import av_dan_trang as core
    import av_dan_trang_tu_dong as DT
    ps, cur = DT.presets()
    if not ps:
        _row(rows, "bad", T(lang, "sheets"), T(lang, "no_presets"), u"", T(lang, "no_presets_fix"))
        return
    fixes = {"titleblock": "fix_titleblock", "view_type": "fix_view_type", "template": "fix_template",
             "template_scale": "fix_tpl_scale", "keyplan": "fix_keyplan", "legend": "fix_legend"}
    names = sorted(ps.keys())
    if cur in names:                                   # the current preset first
        names.remove(cur)
        names.insert(0, cur)
    for name in names:
        p = ps[name] or {}
        area = T(lang, "preset", name)
        recipe = DT.recipe_rows(p)
        for st, what, detail in DT.check_preset(doc, p, recipe, keyplans=keyplan_names):
            fix = T(lang, fixes.get(what, "fix_template"))
            if what == "template_scale" and p.get("tpl_scale_copy"):
                st, fix = "ok", T(lang, "fix_tpl_scale_on")
                detail = detail + u" · " + fix
            _row(rows, st, area, T(lang, what), detail, fix)
        # location view
        if not p.get("loc_on"):
            _row(rows, "warn", area, T(lang, "keyplan"), T(lang, "loc_off"), T(lang, "loc_plan_fix"))
        elif p.get("wz_loc_kind") != "keyplan":
            st = "warn" if keyplan_names else "ok"
            _row(rows, st, area, T(lang, "keyplan"), T(lang, "loc_plan"), T(lang, "loc_plan_fix"))
        # annotation margin
        m = core.margin_value(p.get("annot_margin_mm"))
        if m is None:
            _row(rows, "warn", area, u"Annotation margin", T(lang, "margin_off"), T(lang, "margin_fix"))
        else:
            _row(rows, "ok", area, u"Annotation margin", T(lang, "margin_ok", m))


def check_keyplans(doc, lang, rows):
    import av_dan_trang as core
    area = T(lang, "keyplans")
    names = []
    try:
        kps = core.list_keyplans(doc)
    except Exception:
        kps = []
    if not kps:
        _row(rows, "bad", area, T(lang, "kp_none"), u"", T(lang, "kp_none_fix"))
        return names
    for name, info in kps:
        names.append(name)
        ready = bool((info or {}).get("ready"))
        _row(rows, "ok" if ready else "warn", area, name,
             T(lang, "kp_row", name, (info or {}).get("level") or u"?",
               (info or {}).get("link") or (info or {}).get("source") or u"model") if ready else T(lang, "kp_notready"),
             T(lang, "kp_none_fix"))
    return names


def check_annotate(doc, lang, rows):
    import av_auto_annotate as AA
    area = T(lang, "annot")
    dt = AA.DEFAULTS.get("dim_type") or u""
    have = False
    for d in DB.FilteredElementCollector(doc).OfClass(DB.DimensionType):
        try:
            if d.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString() == dt:
                have = True
                break
        except Exception:
            pass
    _row(rows, "ok" if have else "bad", area, T(lang, "dim_type", dt), u"", T(lang, "dim_fix"))
    cats = [("Door", "OST_DoorTags", "bad"), ("Window", "OST_WindowTags", "warn"),
            ("Wall / keynote", "OST_KeynoteTags", "bad"), ("Ceiling", "OST_CeilingTags", "bad"),
            ("Floor", "OST_FloorTags", "warn"), ("Spot elevation", "OST_SpotElevSymbols", "warn")]
    for label, cname, miss in cats:
        bic = getattr(DB.BuiltInCategory, cname, None)
        ns = _type_names(doc, bic) if bic is not None else []
        if cname == "OST_SpotElevSymbols" and not ns:
            try:
                ns = [t.Name for t in DB.FilteredElementCollector(doc).OfClass(DB.SpotDimensionType)]
            except Exception:
                ns = []
        _row(rows, "ok" if ns else miss, area, T(lang, "tag_cat", label),
             T(lang, "tag_n", len(ns), ns[0]) if ns else u"0", T(lang, "tag_none_fix", label))
    lomo = False
    for n in _type_names(doc, DB.BuiltInCategory.OST_WindowTags) + _type_names(doc, DB.BuiltInCategory.OST_DoorTags):
        if u"lomo" in n.lower():
            lomo = True
            break
    _row(rows, "ok" if lomo else "warn", area, T(lang, "lomo"), u"", T(lang, "lomo_fix"))


def check_finishes(doc, lang, rows):
    import av_room_finish as RF
    area = T(lang, "rf")
    pre = RF.DEFAULTS.get("type_prefix") or u"FA_FF"
    pres = [x.strip() for x in pre.replace(u";", u",").split(u",") if x.strip()]
    fl = []
    for t in DB.FilteredElementCollector(doc).OfClass(DB.FloorType):
        try:
            nm = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString() or u""
        except Exception:
            nm = u""
        for p in pres:
            if nm.upper().startswith(p.upper()):
                fl.append(nm)
                break
    _row(rows, "ok" if fl else "warn", area, T(lang, "floor_types", pre),
         T(lang, "n_found", len(fl)) + (u" (%s)" % u", ".join(fl[:3]) if fl else u""), T(lang, "floor_fix", pre))
    cl = _type_names(doc, DB.BuiltInCategory.OST_Ceilings)
    _row(rows, "ok" if cl else "bad", area, T(lang, "ceil_types"),
         T(lang, "n_found", len(cl)) + (u" (%s)" % u", ".join(cl[:3]) if cl else u""), T(lang, "ceil_fix"))
    kn = False
    for n in _type_names(doc, DB.BuiltInCategory.OST_KeynoteTags):
        if u"finishes" in n.lower():
            kn = True
            break
    _row(rows, "ok" if kn else "warn", area, T(lang, "keynote"), u"", T(lang, "keynote_fix"))
    std = None
    try:
        from pyrevit.userconfig import user_config
        for sec_name in ("RoomFinish_config", "HoanThienPhong_config"):
            if user_config.has_section(sec_name):
                v = user_config.get_section(sec_name).get_option("room_standards", None)
                if isinstance(v, (str, type(u""))):
                    try:
                        import json
                        v = json.loads(v)
                    except Exception:
                        pass
                if v:
                    std = v
                    break
    except Exception:
        std = None
    _row(rows, "ok" if std else "warn", area, T(lang, "std"), u"" if std else T(lang, "std_none"), T(lang, "std_fix"))


def check_sheet_params(doc, lang, rows):
    import av_dan_trang as core
    area = T(lang, "sheets")
    sheet = None
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        sheet = s
        break
    for pname in list(core.SHEET_PARAMS)[:2]:
        ok = sheet is not None and sheet.LookupParameter(pname) is not None
        _row(rows, "ok" if ok else "warn", area, T(lang, "param", pname), u"", T(lang, "param_fix"))


def run(doc, lang="en"):
    rows = []
    for fn in (check_model,):
        fn(doc, lang, rows)
    kp_names = []
    try:
        kp_names = check_keyplans(doc, lang, rows) or []
    except Exception as ex:
        _row(rows, "warn", T(lang, "keyplans"), u"check failed", u"%s" % ex)
    for fn in (check_presets,):
        try:
            fn(doc, lang, rows, kp_names)
        except Exception as ex:
            _row(rows, "warn", T(lang, "sheets"), u"preset check failed", u"%s" % ex)
    for fn in (check_annotate, check_finishes, check_sheet_params):
        try:
            fn(doc, lang, rows)
        except Exception as ex:
            _row(rows, "warn", fn.__name__, u"check failed", u"%s" % ex)
    counts = {"ok": 0, "warn": 0, "bad": 0}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    return {"version": VERSION, "rows": rows, "counts": counts}
