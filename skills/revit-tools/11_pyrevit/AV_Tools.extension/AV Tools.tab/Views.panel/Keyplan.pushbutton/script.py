# -*- coding: utf-8 -*-
"""Keyplan: keyplans as legends with plain 2D lines (outline + grid lines with names), read from a
level of this model / a loaded link, or from a DWG file (read only, nothing of it stays).
English / Tiếng Việt. One Ctrl+Z undoes the run."""
from pyrevit import revit, forms, script

import av_keyplan as core

TITLE = u"Keyplan"
doc = revit.doc
uidoc = revit.uidoc
output = script.get_output()
config = script.get_config()

MSG = {
    "en": {"win_fail": u"The window couldn't open; nothing was changed.",
           "fail": u"Nothing was changed.",
           "done": u"%d keyplan legend(s) made: %s",
           "none": u"No keyplan was made (nothing changed).",
           "notes": u"%d note(s): see the output window.",
           "undo": u"Ctrl+Z removes them all. Drag the legends onto your sheets from the Project Browser (Legends)."},
    "vi": {"win_fail": u"Không mở được cửa sổ; không có thay đổi nào.",
           "fail": u"Không có thay đổi nào.",
           "done": u"Đã tạo %d legend keyplan: %s",
           "none": u"Không tạo được keyplan nào (không có thay đổi).",
           "notes": u"%d ghi chú: xem cửa sổ output.",
           "undo": u"Ctrl+Z để xoá tất cả. Kéo legend từ Project Browser (Legends) vào sheet."},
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


from av_keyplan_wizard import KeyplanWindow     # noqa: E402

try:
    try:
        icon = script.get_bundle_file("icon.png")
    except Exception:
        icon = None
    win = KeyplanWindow(doc, uidoc, remembered, icon)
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
    res = core.run(doc, uidoc, win.inputs, cache=win.cache)
except Exception as err:
    import traceback
    output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
    forms.alert(u"%s\n\n%s" % (m(LANG, "fail"), err), title=TITLE, exitscript=True)

made = [r for r in res.get("rows", []) if r.get("ok")]
notes = res.get("notes") or []
if notes or len(made) < len(res.get("rows", [])):
    output.print_md(u"## %s" % TITLE)
    for r in res.get("rows", []):
        if r.get("ok"):
            output.print_md(u"- **%s**: 1:%d, %d lines, %d grids (%s s)" % (
                r.get("legend"), r.get("scale"), r.get("lines", 0), r.get("grid_lines", 0), r.get("total_s")))
        else:
            output.print_md(u"- **%s**: %s" % (r.get("name"), r.get("error")))
    for n in notes:
        output.print_md(u"- " + n)
if made:
    text = m(LANG, "done", len(made), u", ".join([r.get("legend") for r in made])) + u"\n\n" + m(LANG, "undo")
else:
    text = m(LANG, "none")
if notes:
    text += u"\n\n" + m(LANG, "notes", len(notes))
forms.alert(text, title=TITLE)
