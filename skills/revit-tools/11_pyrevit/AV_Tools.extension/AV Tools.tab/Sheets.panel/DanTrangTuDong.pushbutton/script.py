# -*- coding: utf-8 -*-
"""Dàn trang tự động: a four-step window (lib/av_dan_trang_tu_dong_wizard.py), then the whole finish-sheet
chain run by lib/av_dan_trang_tu_dong.run_chain without Claude: callout -> keyplan -> Dàn trang sheets (+ title
block ticks / author) -> Hoàn thiện phòng (build only) -> Auto annotate (+ material legend) -> Sắp xếp trang.
MODIFIES THE MODEL (only after Create): one undo step per chain step. A failing step is undone and the run
stops there; the earlier steps stay. Never deletes the user's elements (Sắp xếp trang only replaces the
dashed cell lines that this run's Dàn trang step drew on its own new sheets).
Never calls script.exit() after the model was changed (pyRevit 7 rolls a command back on SystemExit)."""
from pyrevit import revit, forms, script

import av_dan_trang_tu_dong as DT

TITLE = u"Dàn trang tự động"
doc = revit.doc
uidoc = revit.uidoc
output = script.get_output()
config = script.get_config()

MSG = {
    "en": {"win_fail": u"The window couldn't open; nothing was changed.",
           "progress": u"Dàn trang tự động: %s (%d / %d)",
           "stopped": u"Stopped at '%s'. That step was undone; the steps before it are kept.",
           "done": u"Done: %d sheet(s) in %.1f min.", "notes": u"Details: see the output window.",
           "undo": u"One Ctrl+Z per step."},
    "vi": {"win_fail": u"Không mở được cửa sổ; không có thay đổi nào.",
           "progress": u"Dàn trang tự động: %s (%d / %d)",
           "stopped": u"Dừng ở '%s'. Bước đó đã được hoàn tác; các bước trước được giữ.",
           "done": u"Xong: %d sheet trong %.1f phút.", "notes": u"Chi tiết: xem cửa sổ output.",
           "undo": u"Mỗi bước một lần Ctrl+Z."},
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


def report(rep, lang):
    output.print_md(u"## %s%s" % (TITLE, u" (dry run, undone)" if rep.get("dry") else u""))
    output.print_md(u"**Callout:** %s" % (rep.get("callout") or u"-"))
    for s in rep.get("sheets") or []:
        output.print_md(u"- **%s** %s: %d view(s)%s" % (s["number"], s["name"], s["views"],
                                                       u", tidied" if s.get("tidy") else u""))
    output.print_md(u"### Steps")
    for st in rep.get("steps") or []:
        output.print_md(u"**%d %s**: %s, %.0f s" % (st["no"], st["step"], u"OK" if st["ok"] else u"stopped",
                                                    st["seconds"]))
        for line in st.get("lines") or []:
            output.print_md(u"    %s" % line)
        if st.get("trace"):
            output.print_md(u"```\n%s\n```" % st["trace"])
    for n in rep.get("notes") or []:
        output.print_md(u"- %s" % n)
    output.print_md(u"**Total:** %.1f min" % (rep.get("seconds", 0) / 60.0))


def main():
    from av_dan_trang_tu_dong_wizard import AutoWindow
    try:
        win = AutoWindow(doc, uidoc, remembered)
    except Exception as err:
        import traceback
        output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
        forms.alert(u"%s\n\n%s" % (m(remembered("lang", "en"), "win_fail"), err), title=TITLE)
        return
    win.ShowDialog()
    if win.choice != "create" or not win.plan:
        return
    lang = win.lang
    for k, v in win.remember.items():
        try:
            setattr(config, k, v)
        except Exception:
            pass
    try:
        script.save_config()
    except Exception:
        pass
    rep = None
    with forms.ProgressBar(title=TITLE, cancellable=True) as pb:
        def progress(no, name, i, n, item):
            if pb.cancelled:
                return False
            pb.title = m(lang, "progress", u"%d %s · %s" % (no, name, item), i + 1, max(n, 1))
            pb.update_progress((no - 1) * 10 + float(i) * 10 / max(n, 1), 60)
            return True
        rep = DT.run_chain(doc, uidoc, win.plan, progress)
    report(rep, lang)
    if rep.get("stopped"):
        last = rep["steps"][-1]["step"] if rep.get("steps") else u"-"
        forms.alert(u"%s\n%s\n\n%s" % (m(lang, "stopped", last), rep["stopped"], m(lang, "notes")), title=TITLE)
    else:
        forms.alert(u"%s\n%s\n%s" % (m(lang, "done", len(rep.get("sheets") or []), rep.get("seconds", 0) / 60.0),
                                     m(lang, "undo"), m(lang, "notes")), title=TITLE)


main()
