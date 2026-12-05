# -*- coding: utf-8 -*-
"""Dien tich can ho (beta): one Area per apartment (thong thuy) on a NEW area plan in the tool's
own scheme, found from the rooms, doors and finish floors of a level. Hand-drawn plans are never
changed. English / Tieng Viet. One Ctrl+Z undoes the run."""
from pyrevit import revit, forms, script

import av_dien_tich_can_ho as core

TITLE = u"Diện tích căn hộ (beta)"
doc = revit.doc
uidoc = revit.uidoc
output = script.get_output()
config = script.get_config()

MSG = {
    "en": {"win_fail": u"The window couldn't open; nothing was changed.",
           "fail": u"Nothing was changed.",
           "done": u"Area plan made: %s\n%d apartments, %.2f m² in total.",
           "hand": u"Hand plan %s: %.2f m² (difference %+.2f m²).",
           "notes": u"%d note(s): see the output window.",
           "undo": u"Ctrl+Z removes it all. Your hand-drawn plans were not changed.",
           "fin": u"%d tag(s) placed. Schedule: %s.",
           "tools": u"Later changes: Views → Area tools (Update, Pick-to-fix, Delete, Export).",
           "h_code": u"Code", "h_m2": u"m²", "h_hand": u"Hand m²", "h_diff": u"Δ m²", "h_rooms": u"Rooms"},
    "vi": {"win_fail": u"Không mở được cửa sổ; không có thay đổi nào.",
           "fail": u"Không có thay đổi nào.",
           "done": u"Đã tạo mặt bằng diện tích: %s\n%d căn hộ, tổng %.2f m².",
           "hand": u"MB vẽ tay %s: %.2f m² (chênh %+.2f m²).",
           "notes": u"%d ghi chú: xem cửa sổ output.",
           "undo": u"Ctrl+Z để xoá tất cả. Các mặt bằng vẽ tay không bị thay đổi.",
           "fin": u"Đã đặt %d tag. Bảng thống kê: %s.",
           "tools": u"Sửa sau này: Views → Công cụ diện tích (Cập nhật, Sửa căn, Xoá căn, Xuất bảng).",
           "h_code": u"Mã căn", "h_m2": u"m²", "h_hand": u"Vẽ tay m²", "h_diff": u"Chênh m²", "h_rooms": u"Phòng"},
}


def m(lang, key, *args):
    t = (MSG.get(lang) or MSG["en"])[key]
    return t % args if args else t


def remembered(key, default):
    try:
        val = config.get_option(key, default)
        return default if val is None else val
    except Exception:
        return default


from av_dien_tich_wizard import DienTichWindow     # noqa: E402

try:
    try:
        icon = script.get_bundle_file("icon.png")
    except Exception:
        icon = None
    win = DienTichWindow(doc, uidoc, remembered, icon)
except Exception as err:
    import traceback
    output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
    forms.alert(u"%s\n\n%s" % (m(remembered("lang", "en"), "win_fail"), err), title=TITLE, exitscript=True)

win.ShowDialog()
if win.choice != "create" or not win.inputs:
    script.exit()
LANG = win.lang
for k, v in win.remember.items():
    try:
        setattr(config, k, v)
    except Exception:
        pass
try:
    script.save_config()
except Exception:
    pass
try:
    import av_dien_tich_cmd
    av_dien_tich_cmd.save_lang(LANG)        # the small Area tools follow this language
except Exception:
    pass

try:
    res = core.run(doc, uidoc, win.inputs)
except Exception as err:
    import traceback
    output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
    forms.alert(u"%s\n\n%s" % (m(LANG, "fail"), err), title=TITLE, exitscript=True)

apts = res.get("apartments") or []
tot = 0.0
hand = 0.0
rows = []
for a in apts:
    tot += a.get("m2") or 0.0
    hand += a.get("hand_m2") or 0.0
    rows.append([a.get("code") or a.get("number"), u"%.2f" % (a.get("m2") or 0.0),
                 u"%.2f" % a["hand_m2"] if a.get("hand_m2") is not None else u"-",
                 u"%+.2f" % a["diff_m2"] if a.get("diff_m2") is not None else u"-",
                 u"%d" % len(a.get("rooms") or [])])
output.print_md(u"## %s: %s" % (TITLE, res.get("view")))
output.print_table(rows, columns=[m(LANG, "h_code"), m(LANG, "h_m2"), m(LANG, "h_hand"), m(LANG, "h_diff"),
                                  m(LANG, "h_rooms")])
notes = res.get("notes") or []
for n in notes:
    output.print_md(u"- " + n)

text = m(LANG, "done", res.get("view"), len(apts), tot)
if hand > 0:
    text += u"\n" + m(LANG, "hand", res.get("source_plan") or u"", hand, tot - hand)
fin = res.get("finish") or {}
text += u"\n" + m(LANG, "fin", fin.get("tags", 0), fin.get("schedule") or u"-")
text += u"\n\n" + m(LANG, "undo") + u"\n" + m(LANG, "tools")
if notes:
    text += u"\n\n" + m(LANG, "notes", len(notes))
forms.alert(text, title=TITLE)
