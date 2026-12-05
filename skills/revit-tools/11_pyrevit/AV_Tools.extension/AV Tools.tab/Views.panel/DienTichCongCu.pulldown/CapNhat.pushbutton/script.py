# -*- coding: utf-8 -*-
"""Cap nhat: redraws the open Dien tich can ho plan with the settings it was made with."""
from pyrevit import revit, forms, script

import av_dien_tich_can_ho as core
import av_dien_tich_cmd as cmd

doc = revit.doc
uidoc = revit.uidoc
L = cmd.lang()
TITLE = cmd.m(L, "title") + u" · " + (u"Cập nhật" if L == "vi" else u"Update")
view = cmd.tool_plan_or_exit(doc, L)
_o, ov = core.plan_settings(doc, view)

if not forms.alert(cmd.m(L, "upd_ask", view.Name, core.DEFAULTS["scheme"], cmd.m(L, "fixes", len(ov)) if ov else u""),
                   title=TITLE, yes=True, no=True):
    script.exit()

output = script.get_output()
try:
    with forms.ProgressBar(title=cmd.m(L, "busy"), indeterminate=True):
        rep = cmd.run_update(doc, uidoc, view)
except Exception as err:
    import traceback
    output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
    forms.alert(u"%s\n\n%s" % (cmd.m(L, "fail"), err), title=TITLE, exitscript=True)

cmd.print_report(output, rep, L, TITLE)
tot, hand = cmd.totals(rep)
made = rep.get("made") or {}
text = cmd.m(L, "upd_done", rep.get("view"), len(rep.get("apartments") or []), tot, made.get("kept", 0),
             made.get("areas", 0), made.get("lines", 0))
if hand > 0:
    text += u"\n" + cmd.m(L, "hand", rep.get("source_plan") or u"", hand, tot - hand)
text += u"\n\n" + cmd.m(L, "undo")
if rep.get("notes"):
    text += u"\n\n" + cmd.m(L, "notes", len(rep["notes"]))
forms.alert(text, title=TITLE)
