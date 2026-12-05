# -*- coding: utf-8 -*-
"""Quản lý Sheet & View: a four-step window (lib/av_sheet_view_wizard.py) over every sheet and view of the model
with its problems (lib/av_sheet_view.py).
The list can be saved as CSV (from the window) or the rows selected in Revit after the window closes (no change).
v0.2: "Rename / renumber" - the window returns a plan (before / after, collisions already checked) and this script
applies it with av_sheet_view.apply_rename: ONE transaction = one Ctrl+Z, all or nothing, never saves / syncs.
The tool never deletes anything (user choice 2026-11-25).
Never calls script.exit() (pyRevit 7 rolls a command back on SystemExit)."""
from pyrevit import revit, DB, forms, script

TITLE = u"Quản lý Sheet & View"
doc = revit.doc
uidoc = revit.uidoc
output = script.get_output()
config = script.get_config()

MSG = {
    "en": {"win_fail": u"The window couldn't open; nothing was changed.",
           "selected": u"%d sheet(s) / view(s) selected in Revit. Nothing was changed.",
           "sel_fail": u"Could not select them: %s",
           "renamed": u"Renamed %d. One Ctrl+Z ('AV Đổi tên sheet / view') undoes it. Nothing was saved.",
           "owned": u"Left as they are, borrowed by another user: %d (%s).",
           "rn_fail": u"Nothing was changed (all rolled back):\n%s"},
    "vi": {"win_fail": u"Không mở được cửa sổ; không có thay đổi nào.",
           "selected": u"Đã chọn %d sheet / view trong Revit. Không thay đổi gì.",
           "sel_fail": u"Không chọn được: %s",
           "renamed": u"Đã đổi %d. Một Ctrl+Z ('AV Đổi tên sheet / view') hoàn tác. Chưa lưu gì.",
           "owned": u"Giữ nguyên vì người khác đang mượn: %d (%s).",
           "rn_fail": u"Không thay đổi gì (đã hoàn tác toàn bộ):\n%s"},
}


def do_rename(plan, lang):
    """Applies the window's plan (MODIFIES the model: one transaction, all or nothing)."""
    import av_sheet_view as SV
    try:
        res = SV.apply_rename(doc, plan, dry=False)
    except Exception as err:
        forms.alert(m(lang, "rn_fail", err), title=TITLE)
        return
    if res.get("error"):
        forms.alert(m(lang, "rn_fail", res["error"]), title=TITLE)
        return
    msg = m(lang, "renamed", res["changed"])
    if res.get("skipped"):
        who = u", ".join(sorted(set([s.get("by") or u"?" for s in res["skipped"]])))
        msg += u"\n" + m(lang, "owned", len(res["skipped"]), who)
    forms.alert(msg, title=TITLE)


def m(lang, key, *args):
    t = (MSG.get(lang) or MSG["en"])[key]
    return t % args if args else t


def remembered(key, default):
    try:
        val = config.get_option(key, default)
        return default if val is None else val
    except Exception:
        return default


def select_in_revit(ids):
    """Selects the elements (sheets / views show highlighted in the Project Browser). Not a model change."""
    from System.Collections.Generic import List
    from System import Int64
    lst = List[DB.ElementId]()
    for i in ids:
        lst.Add(DB.ElementId(Int64(int(i))))
    uidoc.Selection.SetElementIds(lst)
    return lst.Count


def main():
    from av_sheet_view_wizard import SheetViewWindow
    try:
        try:
            icon = script.get_bundle_file("icon.png")
        except Exception:
            icon = None
        win = SheetViewWindow(doc, remembered, icon)
    except Exception as err:
        import traceback
        output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
        forms.alert(u"%s\n\n%s" % (m(remembered("lang", "en"), "win_fail"), err), title=TITLE)
        return
    win.ShowDialog()
    for k, v in (win.remember or {}).items():
        try:
            setattr(config, k, v)
        except Exception:
            pass
    try:
        script.save_config()
    except Exception:
        pass
    lang = win.lang
    if win.choice == "rename" and win.plan:
        do_rename(win.plan, lang)
        return
    if win.choice == "select" and win.ids:
        try:
            n = select_in_revit(win.ids)
            forms.alert(m(lang, "selected", n), title=TITLE)
        except Exception as err:
            forms.alert(m(lang, "sel_fail", err), title=TITLE)


main()
