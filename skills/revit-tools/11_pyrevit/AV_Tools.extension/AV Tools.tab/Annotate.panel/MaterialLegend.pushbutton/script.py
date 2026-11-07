# -*- coding: utf-8 -*-
"""Material legend: a window to pick the sheets (lib/av_finish_legend_window.py), then the material legend
(GHI CHÚ VLHT) of each sheet under its keyplan, or one overall legend of all of them (not placed).
Logic: lib/av_auto_annotate.py (legend_sheets) and lib/av_finish_legend.py (legend_overall).
One undo step per run (Ctrl+Z).
MODIFIES THE MODEL (only after Create): new legend view(s), a viewport per sheet for "One per sheet"; with
"Replace", the sheet's old legend view made by this tool is deleted after the new one is made.
Never calls script.exit() after the model was changed (pyRevit 7 rolls a command back on SystemExit)."""
from pyrevit import revit, DB, forms, script

import av_auto_annotate as AA
import av_finish_legend as FL

TITLE = u"Material legend"
doc = revit.doc
uidoc = revit.uidoc
output = script.get_output()
config = script.get_config()

MSG = {
    "en": {"win_fail": u"The window couldn't open; nothing was changed.",
           "fail": u"Nothing was changed.",
           "progress": u"Material legend: sheet %d of %d",
           "stopped": u"Stopped: everything was undone.",
           "done": u"%d legend(s) made: %s",
           "replaced": u"Replaced: %s",
           "overall_done": u"Overall legend made: %s (%d rows, from %d sheets).\n\nIt is in Project Browser > "
                           u"Legends, not on a sheet yet: drag it where you need it.",
           "none": u"No legend was made (nothing changed).",
           "undo": u"Ctrl+Z removes it all.",
           "notes": u"Details: see the output window.",
           "open_view": u"The legend '%s' is open: Revit can't replace the view you're in. Switch to another view "
                        u"(e.g. the sheet), then run again. Nothing was changed."},
    "vi": {"win_fail": u"Không mở được cửa sổ; không có thay đổi nào.",
           "fail": u"Không có thay đổi nào.",
           "progress": u"Bảng ghi chú vật liệu: sheet %d / %d",
           "stopped": u"Đã dừng: mọi thứ đã được hoàn tác.",
           "done": u"Đã tạo %d bảng: %s",
           "replaced": u"Đã thay thế: %s",
           "overall_done": u"Đã tạo bảng tổng hợp: %s (%d dòng, từ %d sheet).\n\nBảng nằm trong Project Browser > "
                           u"Legends, chưa đặt lên sheet: kéo vào sheet cần dùng.",
           "none": u"Không tạo được bảng nào (không có thay đổi).",
           "undo": u"Ctrl+Z để hoàn tác.",
           "notes": u"Chi tiết: xem cửa sổ output.",
           "open_view": u"Bảng '%s' đang mở: Revit không thay được view đang mở. Hãy chuyển sang view khác "
                        u"(ví dụ sheet) rồi chạy lại. Không có thay đổi nào."},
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
                out.append(AA.iv(el.Id))
    except Exception:
        pass
    if not out and isinstance(doc.ActiveView, DB.ViewSheet):
        out = [AA.iv(doc.ActiveView.Id)]
    return out


def report_rows(r):
    rows = []
    for w in r.get("walls") or []:
        rows.append(u"%s (%s)" % (w.get("desc") or u"[Chờ bổ sung]", u", ".join(w.get("materials") or [])))
    codes = r.get("codes") or {}
    for k in ("walls", "ceilings", "floors"):
        rows.extend(codes.get(k) or [])
    return rows


def print_legend(r, head):
    size = r.get("size_mm") or ["?", "?"]
    output.print_md(u"### %s: %d rows, %s x %s mm" % (head, r.get("rows", 0), size[0], size[1]))
    output.print_md(u"- " + u"; ".join(report_rows(r)))
    if r.get("missing"):
        output.print_md(u"- [Chờ bổ sung]: " + u", ".join(r["missing"]))


def run_overall(ids, lang):
    try:
        rep = FL.legend_overall(doc, ids)
    except Exception as err:
        import traceback
        output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
        forms.alert(u"%s\n\n%s" % (m(lang, "fail"), err), title=TITLE)
        return
    r = rep.get("legend") or {}
    output.print_md(u"## %s" % TITLE)
    if r.get("legend"):
        print_legend(r, r.get("name"))
        output.print_md(u"- Sheets: " + u", ".join(r.get("sheets") or []))
    for n in rep.get("skipped", []) + rep.get("notes", []):
        output.print_md(u"- " + n)
    if r.get("legend"):
        text = m(lang, "overall_done", r.get("name"), r.get("rows", 0), len(r.get("sheets") or []))
        text += u"\n\n" + m(lang, "undo") + u"\n" + m(lang, "notes")
    else:
        text = m(lang, "none") + u"\n" + m(lang, "notes")
    forms.alert(text, title=TITLE)


def open_old_legend(ids):
    """The name of an old legend about to be replaced that is the view open in Revit (Revit can't delete
    the active view: P5 A-04.02, 2026-11-06, 'ElementId cannot be deleted'), or None."""
    act = doc.ActiveView
    if act is None:
        return None
    for sid in ids:
        old = AA.existing_legend(doc, doc.GetElement(AA.AD.eid(sid)))
        if old is not None and AA.iv(old.Id) == AA.iv(act.Id):
            return old.Name
    return None


def run_per_sheet(ids, replace, lang):
    if replace:
        busy = open_old_legend(ids)
        if busy:
            forms.alert(m(lang, "open_view", busy), title=TITLE)
            return
    try:
        with forms.ProgressBar(title=m(lang, "progress", 0, len(ids)), cancellable=True) as pb:
            def progress(k, n, name):
                if pb.cancelled:
                    return False
                pb.title = m(lang, "progress", k + 1, n)
                pb.update_progress(k, max(n, 1))
                return True
            rep = AA.legend_sheets(doc, ids, replace=replace, progress=progress)
    except Exception as err:
        import traceback
        output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
        forms.alert(u"%s\n\n%s" % (m(lang, "fail"), err), title=TITLE)
        return
    if rep.get("stopped"):
        forms.alert(m(lang, "stopped"), title=TITLE)
        return
    made = [r for r in rep.get("legends", []) if r.get("legend")]
    output.print_md(u"## %s" % TITLE)
    for r in made:
        print_legend(r, r.get("sheet"))
    for n in rep.get("skipped", []) + rep.get("notes", []):
        output.print_md(u"- " + n)
    if made:
        text = m(lang, "done", len(made), u", ".join([r.get("sheet") for r in made]))
        if rep.get("replaced"):
            text += u"\n" + m(lang, "replaced", u", ".join(rep["replaced"]))
        text += u"\n\n" + m(lang, "undo") + u"\n" + m(lang, "notes")
    else:
        text = m(lang, "none") + u"\n" + m(lang, "notes")
    forms.alert(text, title=TITLE)


def main():
    from av_finish_legend_window import LegendWindow
    try:
        try:
            icon = script.get_bundle_file("icon.png")
        except Exception:
            icon = None
        win = LegendWindow(doc, uidoc, remembered, icon, preselect=preselected())
    except Exception as err:
        import traceback
        output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
        forms.alert(u"%s\n\n%s" % (m(remembered("lang", "en"), "win_fail"), err), title=TITLE)
        return
    win.ShowDialog()
    if win.choice != "create" or not win.sheet_ids:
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
    if win.mode == "overall":
        run_overall(win.sheet_ids, lang)
    else:
        run_per_sheet(win.sheet_ids, win.replace, lang)


main()
