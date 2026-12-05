# -*- coding: utf-8 -*-
"""Sắp xếp trang: a three-step window (lib/av_sap_xep_trang_wizard.py) to pick sheets and check the layout,
then the tidy layout applied by lib/av_sap_xep_trang.run (one undo step).
MODIFIES THE MODEL (only after Apply): moves viewports / schedules of the ticked sheets that fit, puts far
titles back under their view, draws tagged <Hidden> cell lines (replacing the tool's own earlier ones), and
deletes old untagged <Hidden> lines only when "Remove old dashed lines" is on. Never changes scales.
Never calls script.exit() after the model was changed (pyRevit 7 rolls a command back on SystemExit)."""
from pyrevit import revit, DB, forms, script

import av_sap_xep_trang as SX

TITLE = u"Sắp xếp trang"
doc = revit.doc
uidoc = revit.uidoc
output = script.get_output()
config = script.get_config()

MSG = {
    "en": {"win_fail": u"The window couldn't open; nothing was changed.",
           "fail": u"Nothing was changed.",
           "progress": u"Sắp xếp trang: sheet %d of %d",
           "stopped": u"Stopped: everything was undone.",
           "done": u"Tidied %d sheet(s): %s",
           "left": u"Left as they are: %s",
           "none": u"No sheet was changed.",
           "undo": u"Ctrl+Z undoes it all.",
           "notes": u"Details: see the output window."},
    "vi": {"win_fail": u"Không mở được cửa sổ; không có thay đổi nào.",
           "fail": u"Không có thay đổi nào.",
           "progress": u"Sắp xếp trang: sheet %d / %d",
           "stopped": u"Đã dừng: mọi thứ đã được hoàn tác.",
           "done": u"Đã sắp xếp %d sheet: %s",
           "left": u"Giữ nguyên: %s",
           "none": u"Không sheet nào thay đổi.",
           "undo": u"Ctrl+Z để hoàn tác.",
           "notes": u"Chi tiết: xem cửa sổ output."},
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


def preselected():
    """Sheets selected in the Project Browser, else the open sheet: ticked when the window opens."""
    out = []
    try:
        for eid in uidoc.Selection.GetElementIds():
            el = doc.GetElement(eid)
            if isinstance(el, DB.ViewSheet):
                out.append(int(el.Id.Value))
    except Exception:
        pass
    if not out and isinstance(doc.ActiveView, DB.ViewSheet):
        out = [int(doc.ActiveView.Id.Value)]
    return out


def report(res, lang):
    output.print_md(u"## %s" % TITLE)
    done, left = [], []
    for a in res.get("applied") or []:
        if a.get("applied"):
            done.append(a["sheet"])
            line = u"- **%s**: %d moved, %d line(s)" % (a["sheet"], a.get("moved", 0), a.get("lines_drawn", 0))
            if a.get("titles_fixed"):
                line += u", %d title(s) put back" % a["titles_fixed"]
            if a.get("lines_removed"):
                line += u", %d old line(s) removed" % a["lines_removed"]
            if a.get("overflow") == "move":
                line += u"; moved to %s%s: %s" % (a.get("to"), u" (new sheet)" if a.get("new_sheet") else u"",
                                                   u", ".join(a.get("moved_off") or []))
                done.append(a.get("to"))
            elif a.get("overflow") == "anyway":
                line += u"; too big, parked right of the sheet: %s" % u", ".join(a.get("parked") or [])
            output.print_md(line)
        elif a.get("why") == "arranged_with":
            output.print_md(u"- %s: arranged together with %s" % (a["sheet"], a.get("source")))
        else:
            left.append(a["sheet"])
            output.print_md(u"- %s: left as is (%s)%s" % (a["sheet"], a.get("why", u""),
                                                            u"; suggestion: " + a["suggestion"] if a.get("suggestion") else u""))
    for s in res.get("sheets") or []:
        num = s["sheet"].split(u"  ")[0]
        if s.get("others_not_moved"):
            output.print_md(u"- %s: not moved: %s" % (num, u", ".join(
                [u"%d %s" % (v, k) for k, v in s["others_not_moved"].items()])))
    t = res.get("timing_s") or {}
    output.print_md(u"- Time: read %.1f s, apply %.1f s" % (t.get("read_plan", 0), t.get("apply", 0)))
    if done:
        text = m(lang, "done", len(done), u", ".join(done))
        if left:
            text += u"\n" + m(lang, "left", u", ".join(left))
        text += u"\n\n" + m(lang, "undo") + u"\n" + m(lang, "notes")
    else:
        text = m(lang, "none") + u"\n" + m(lang, "notes")
    forms.alert(text, title=TITLE)


def main():
    from av_sap_xep_trang_wizard import TidyWindow
    try:
        try:
            icon = script.get_bundle_file("icon.png")
        except Exception:
            icon = None
        active = int(doc.ActiveView.Id.Value) if isinstance(doc.ActiveView, DB.ViewSheet) else None
        win = TidyWindow(doc, remembered, icon, preselect=preselected(), active_id=active)
    except Exception as err:
        import traceback
        output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
        forms.alert(u"%s\n\n%s" % (m(remembered("lang", "en"), "win_fail"), err), title=TITLE)
        return
    win.ShowDialog()
    if win.choice != "apply" or not win.sheet_ids:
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
    inputs = dict(win.inputs)
    inputs["sheet_ids"] = list(win.sheet_ids)
    inputs["preview_only"] = False
    inputs["infos"] = dict(win.infos)           # sheets already read by the window are not read again
    try:
        with forms.ProgressBar(title=m(lang, "progress", 0, len(win.sheet_ids)), cancellable=True) as pb:
            def progress(k, n, name):
                if pb.cancelled:
                    return False
                pb.title = m(lang, "progress", k + 1, n)
                pb.update_progress(k, max(n, 1))
                return True
            inputs["progress"] = progress
            res = SX.run(doc, uidoc, inputs)
    except Exception as err:
        import traceback
        output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
        forms.alert(u"%s\n\n%s" % (m(lang, "fail"), err), title=TITLE)
        return
    if res.get("stopped"):
        forms.alert(m(lang, "stopped"), title=TITLE)
        return
    report(res, lang)


main()
