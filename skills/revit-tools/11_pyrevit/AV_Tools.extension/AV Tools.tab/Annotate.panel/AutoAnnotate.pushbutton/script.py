# -*- coding: utf-8 -*-
"""Auto annotate: dimensions + door / window / wall tags on the plan views of a sheet (first preset
MẶT BẰNG TƯỜNG XÂY). Window: lib/av_auto_annotate_wizard.py; logic: lib/av_auto_annotate.py and
lib/av_autodim.py. Everything made in one undo step (Ctrl+Z). Never calls script.exit() after the
model was changed (pyRevit 7 rolls a command back on SystemExit: AutoDim 2026-10-24)."""
from pyrevit import revit, DB, forms, script

import av_auto_annotate as AA
from av_auto_annotate_wizard import AnnotateWindow

TITLE = u"Auto annotate"
doc = revit.doc
uidoc = revit.uidoc
output = script.get_output()
config = script.get_config()

MSG = {
    "en": {"win_fail": u"The window couldn't open; nothing was changed.",
           "fail": u"Nothing was changed.",
           "done": u"%d dimension string(s) and %d tag(s) added on %d view(s), %s s.",
           "none": u"Nothing was added (nothing changed).",
           "stopped": u"Stopped: everything was undone.",
           "notes": u"Details and skipped items: see the output window.",
           "undo": u"Ctrl+Z removes them all.",
           "progress": u"Auto annotate: view %d of %d"},
    "vi": {"win_fail": u"Không mở được cửa sổ; không có thay đổi nào.",
           "fail": u"Không có thay đổi nào.",
           "done": u"Đã thêm %d chuỗi kích thước và %d tag trên %d view, %s s.",
           "none": u"Không thêm được gì (không có thay đổi).",
           "stopped": u"Đã dừng: mọi thứ đã được hoàn tác.",
           "notes": u"Chi tiết và các mục bỏ qua: xem cửa sổ output.",
           "undo": u"Ctrl+Z để xoá tất cả.",
           "progress": u"Ghi chú tự động: view %d / %d"},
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


def main():
    try:
        try:
            icon = script.get_bundle_file("icon.png")
        except Exception:
            icon = None
        win = AnnotateWindow(doc, uidoc, remembered, icon)
    except Exception as err:
        import traceback
        output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
        forms.alert(u"%s\n\n%s" % (m(remembered("lang", "en"), "win_fail"), err), title=TITLE)
        return
    win.ShowDialog()
    if getattr(win, "presets_dirty", False):
        # the user's own presets are kept even when the window is closed with Cancel
        try:
            from av_auto_annotate_wizard import USER_CFG, dump_user_presets
            setattr(config, USER_CFG, dump_user_presets(win.user_presets))
            script.save_config()
        except Exception:
            import traceback
            output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
    if win.choice != "create" or not win.job:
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
    job = win.job
    ids = job["view_ids"]
    try:
        with forms.ProgressBar(title=m(lang, "progress", 0, len(ids)), cancellable=True) as pb:
            def progress(k, n, name):
                if pb.cancelled:
                    return False
                pb.title = m(lang, "progress", k + 1, n)
                pb.update_progress(k, max(n, 1))
                return True
            # per_view: each view's own items (its plan type), many sheets in one run (2026-11-05)
            rep = AA.run_views(doc, uidoc, job["inputs"], ids, progress, job.get("per_view"))
    except Exception as err:
        import traceback
        output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
        forms.alert(u"%s\n\n%s" % (m(lang, "fail"), err), title=TITLE)
        return
    # report
    output.print_md(u"## %s" % TITLE)
    for v in rep.get("views", []):
        output.print_md(u"### %s (1:%s)%s: %d dims, %d tags" % (
            v["view"], v.get("scale"), (u" [%s]" % v["preset"]) if v.get("preset") else u"", v["dims"], v["tags"]))
        for n in v.get("notes", []):
            output.print_md(u"- " + n)
        for n in v.get("dim_skipped", []):
            output.print_md(u"- " + n)
    for n in rep.get("skipped", []) + rep.get("notes", []):
        output.print_md(u"- " + n)
    if rep.get("stopped"):
        forms.alert(m(lang, "stopped"), title=TITLE)
        return
    if rep.get("dims") or rep.get("tags"):
        text = m(lang, "done", rep["dims"], rep["tags"], len(rep.get("views", [])), rep.get("seconds", u"?"))
        text += u"\n\n" + m(lang, "undo") + u"\n" + m(lang, "notes")
    else:
        text = m(lang, "none") + u"\n" + m(lang, "notes")
    forms.alert(text, title=TITLE)


main()
