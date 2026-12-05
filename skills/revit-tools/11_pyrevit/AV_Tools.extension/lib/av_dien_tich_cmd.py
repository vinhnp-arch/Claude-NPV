# -*- coding: utf-8 -*-
"""
Dien tich can ho - shared code of the small buttons in Views > "Area tools" (pulldown):
Update, Pick-to-fix, Delete, Export. EN / VI follows the language chosen last in the main
window (config section AV_DienTichCanHo). IronPython 2.7 (pyRevit buttons).
"""
from pyrevit import forms, script
from pyrevit.api import DB

import av_dien_tich_can_ho as core

SECTION = "AV_DienTichCanHo"

MSG = {
    "title": (u"Area tools", u"Công cụ diện tích"),
    "no_plan": (u"Open the area plan made by Diện tích căn hộ (scheme '%s') and run again.",
                u"Mở mặt bằng diện tích do Diện tích căn hộ tạo (scheme '%s') rồi chạy lại."),
    "upd_ask": (u"Recalculate every apartment of %s and redraw its boundary lines?\n\n"
                u"• Areas stay (number, name, tag, your edits); new apartments get an Area + tag.\n"
                u"• Every boundary line of this plan is redrawn (scheme '%s' only; hand-drawn plans are not touched).\n"
                u"• Settings: the ones used when the plan was made%s.\n\nOne Ctrl+Z undoes it.",
                u"Tính lại mọi căn của %s và vẽ lại đường bo?\n\n"
                u"• Area giữ nguyên (số, tên, tag, chỉnh sửa của bạn); căn mới được thêm Area + tag.\n"
                u"• Mọi đường Area Boundary của mặt bằng này được vẽ lại (chỉ scheme '%s'; mặt bằng vẽ tay không bị đụng).\n"
                u"• Cài đặt: như lúc tạo mặt bằng%s.\n\nCtrl+Z một lần để hoàn tác."),
    "fixes": (u", with %d pick fix(es)", u", kèm %d căn sửa bằng pick"),
    "busy": (u"Reading the level …", u"Đang đọc tầng …"),
    "fail": (u"Nothing was changed.", u"Không có thay đổi nào."),
    "upd_done": (u"%s updated: %d apartments, %.2f m².\n%d Area(s) kept, %d new, %d boundary lines redrawn.",
                 u"Đã cập nhật %s: %d căn, %.2f m².\nGiữ %d Area, thêm %d, vẽ lại %d đường bo."),
    "hand": (u"Hand plan %s: %.2f m² (difference %+.2f m²).", u"MB vẽ tay %s: %.2f m² (chênh %+.2f m²)."),
    "notes": (u"%d note(s): see the output window.", u"%d ghi chú: xem cửa sổ output."),
    "undo": (u"One Ctrl+Z undoes it.", u"Ctrl+Z một lần để hoàn tác."),
    "h_code": (u"Code", u"Mã căn"), "h_m2": (u"m²", u"m²"), "h_hand": (u"Hand m²", u"Vẽ tay m²"),
    "h_diff": (u"Δ m²", u"Chênh m²"), "h_rooms": (u"Rooms", u"Phòng"), "h_note": (u"", u""),
    "fixed": (u"pick fix", u"sửa pick"), "new": (u"new", u"mới"),
}


def lang():
    try:
        v = script.get_config(SECTION).get_option("lang", "en")
        return v if v in ("en", "vi") else "en"
    except Exception:
        return "en"


def save_lang(value):
    try:
        cfg = script.get_config(SECTION)
        cfg.lang = value
        script.save_config()
    except Exception:
        pass


def m(L, key, *args):
    t = MSG[key][1 if L == "vi" else 0]
    return t % args if args else t


def tool_plan_or_exit(doc, L):
    """The active view when it is an area plan of the tool's scheme, else alert + exit."""
    v = doc.ActiveView
    scheme = core.DEFAULTS["scheme"]
    ok = False
    try:
        ok = v.ViewType == DB.ViewType.AreaPlan and not v.IsTemplate and v.GenLevel is not None and \
            (v.AreaScheme.Name == scheme or core.is_tool_plan(v))
    except Exception:
        ok = False
    if not ok:
        forms.alert(m(L, "no_plan", scheme), title=m(L, "title"), exitscript=True)
    return v


def run_update(doc, uidoc, view, overrides=None):
    """Redraws the tool plan `view` with its stored settings (+ overrides)."""
    o, ov = core.plan_settings(doc, view)
    o["update"] = True
    o["preview_only"] = False
    o["lang"] = lang()
    o["overrides"] = ov if overrides is None else overrides
    return core.run(doc, uidoc, o)


def print_report(output, rep, L, title):
    apts = rep.get("apartments") or []
    rows = []
    for a in apts:
        tags = []
        if a.get("fixed"):
            tags.append(m(L, "fixed"))
        if a.get("new") and rep.get("update"):
            tags.append(m(L, "new"))
        rows.append([a.get("code") or a.get("number"), u"%.2f" % (a.get("m2") or 0.0),
                     u"%.2f" % a["hand_m2"] if a.get("hand_m2") is not None else u"-",
                     u"%+.2f" % a["diff_m2"] if a.get("diff_m2") is not None else u"-",
                     u"%d" % len(a.get("rooms") or []), u", ".join(tags)])
    output.print_md(u"## %s: %s" % (title, rep.get("view")))
    output.print_table(rows, columns=[m(L, "h_code"), m(L, "h_m2"), m(L, "h_hand"), m(L, "h_diff"),
                                      m(L, "h_rooms"), m(L, "h_note")])
    for n in rep.get("notes") or []:
        output.print_md(u"- " + n)


def totals(rep):
    tot = hand = 0.0
    for a in rep.get("apartments") or []:
        tot += a.get("m2") or 0.0
        hand += a.get("hand_m2") or 0.0
    return tot, hand
