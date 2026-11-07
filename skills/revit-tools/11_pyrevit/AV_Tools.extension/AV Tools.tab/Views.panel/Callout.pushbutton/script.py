# -*- coding: utf-8 -*-
"""Callout: lift cores, stairs (outside a core) and apartments on the open floor plan, one window.
Shared logic: lib/av_callout_core.py (cores, stairs) and lib/av_callout_can_ho.py (apartments);
window: lib/av_callout_wizard.py. Everything made in one undo step (Ctrl+Z)."""
from pyrevit import revit, DB, forms, script

import av_callout_core as core
import av_callout_can_ho as apt
from av_callout_wizard import CalloutWindow

TITLE = u"Callout"
doc = revit.doc
uidoc = revit.uidoc
output = script.get_output()
config = script.get_config()

MSG = {
    "en": {"win_fail": u"The window couldn't open; nothing was changed.",
           "fail": u"Nothing was changed.",
           "done": u"%d callout(s) made on '%s'.",
           "none": u"No callout was made (nothing changed).",
           "notes": u"%d note(s): see the output window.",
           "done_many": u"%d callout(s) made on %d plan(s).",
           "plans_made": u"%d new plan(s) made: %s",
           "undo": u"Ctrl+Z removes them all."},
    "vi": {"win_fail": u"Không mở được cửa sổ; không có thay đổi nào.",
           "fail": u"Không có thay đổi nào.",
           "done": u"Đã tạo %d callout trên '%s'.",
           "none": u"Không tạo được callout nào (không có thay đổi).",
           "notes": u"%d ghi chú: xem cửa sổ output.",
           "done_many": u"Đã tạo %d callout trên %d mặt bằng.",
           "plans_made": u"Đã tạo %d mặt bằng mới: %s",
           "undo": u"Ctrl+Z để xoá tất cả."},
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


try:
    try:
        icon = script.get_bundle_file("icon.png")
    except Exception:
        icon = None
    win = CalloutWindow(doc, uidoc, remembered, icon)
except Exception as err:
    import traceback
    output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
    forms.alert(u"%s\n\n%s" % (m(remembered("lang", "en"), "win_fail"), err), title=TITLE, exitscript=True)

win.ShowDialog()
if win.choice != "create" or not win.job:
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

job = win.job
made, notes, failed = [], [], []
plans_used, plans_made = set(), []
tg = DB.TransactionGroup(doc, u"AV Callout")       # one Ctrl+Z for apartments + cores + stairs
tg.Start()
try:
    if job.get("apartments"):
        ra = apt.run(doc, uidoc, job["apartments"])
        made += [r["view"] for r in ra.get("made", [])]
        failed += [u"%s: %s" % (r.get("area"), r.get("reason")) for r in ra.get("failed", [])]
        notes += ra.get("notes", [])
        for r in ra.get("made", []):
            notes += [u"%s: %s" % (r["view"], n) for n in r.get("notes", [])]
    if job.get("items"):
        rc = core.run(doc, uidoc, dict(job, apartments=None))
        made += [r["view"] for r in rc.get("made", [])]
        plans_used |= set([r.get("plan") for r in rc.get("made", []) if r.get("plan")])
        plans_made += rc.get("plans_made") or []
        failed += rc.get("failed", [])
        notes += rc.get("notes", [])
    if made:
        tg.Assimilate()
    else:
        tg.RollBack()
except Exception as err:
    if tg.HasStarted() and not tg.HasEnded():
        tg.RollBack()
    import traceback
    output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
    forms.alert(u"%s\n\n%s" % (m(LANG, "fail"), err), title=TITLE, exitscript=True)

if notes or failed:
    output.print_md(u"## %s" % TITLE)
    for n in failed + notes:
        output.print_md(u"- " + n)
parent = doc.GetElement(core.eid(job["parent_id"]))
if made and len(plans_used) > 1:                    # many levels (0.7+)
    text = m(LANG, "done_many", len(made), len(plans_used))
    if plans_made:
        text += u"\n" + m(LANG, "plans_made", len(plans_made), u", ".join(plans_made[:6]) +
                          (u" …" if len(plans_made) > 6 else u""))
    text += u"\n\n" + m(LANG, "undo")
elif made:
    text = m(LANG, "done", len(made), parent.Name if parent else u"?") + u"\n\n" + m(LANG, "undo")
else:
    text = m(LANG, "none")
if notes or failed:
    text += u"\n\n" + m(LANG, "notes", len(notes) + len(failed))
forms.alert(text, title=TITLE)
