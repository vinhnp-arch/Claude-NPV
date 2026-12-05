# -*- coding: utf-8 -*-
"""Sua can (pick): the spaces the user clicks become one apartment; the plan is redrawn.
The picked spaces light up (filled regions inside a TransactionGroup rolled back at the end:
nothing stays, no Undo step). The fix is stored on the plan (Update keeps it)."""
from pyrevit import revit, forms, script
from Autodesk.Revit.Exceptions import OperationCanceledException

import av_dien_tich_can_ho as core
import av_dien_tich_hoan_thien as ht
import av_dien_tich_cmd as cmd

doc = revit.doc
uidoc = revit.uidoc
L = cmd.lang()
TITLE = cmd.m(L, "title") + u" · " + (u"Sửa căn" if L == "vi" else u"Pick-to-fix")
T = {
    "pick": (u"Pick inside the spaces of ONE apartment: %d picked%s. Click again to drop one, Esc = done.",
             u"Pick vào các không gian của MỘT căn: đã chọn %d%s. Pick lại để bỏ, Esc = xong."),
    "none": (u"No space there (wall, outside the level?).", u"Không có không gian ở đó (tường, ngoài tầng?)."),
    "mode_pick": (u"Pick the spaces of one apartment", u"Pick các không gian của một căn"),
    "mode_clear": (u"Remove all pick fixes of this plan (%d)", u"Bỏ mọi lần sửa pick của mặt bằng này (%d)"),
    "ask": (u"Make these %d space(s) one apartment and redraw %s?\n%s\n\nOne Ctrl+Z undoes it.",
            u"Gộp %d không gian này thành một căn và vẽ lại %s?\n%s\n\nCtrl+Z một lần để hoàn tác."),
    "ask_clear": (u"Remove the %d pick fix(es) and redraw %s with the automatic apartments?",
                  u"Bỏ %d lần sửa pick và vẽ lại %s theo căn tự động?"),
    "done": (u"%s redrawn: %d apartments, %.2f m².", u"Đã vẽ lại %s: %d căn, %.2f m²."),
}


def t(key, *args):
    s = T[key][1 if L == "vi" else 0]
    return s % args if args else s


view = cmd.tool_plan_or_exit(doc, L)
o, overrides = core.plan_settings(doc, view)
o["lang"] = L

clear = False
if overrides:
    ch = forms.CommandSwitchWindow.show([t("mode_pick"), t("mode_clear", len(overrides))], message=TITLE)
    if not ch:
        script.exit()
    if ch != t("mode_pick"):
        if not forms.alert(t("ask_clear", len(overrides), view.Name), title=TITLE, yes=True, no=True):
            script.exit()
        clear = True

# every space of the level (rolled back scan), to light up what is picked
rooms = {}
if not clear:
    with forms.ProgressBar(title=cmd.m(L, "busy"), indeterminate=True):
        rooms = core.spaces(doc, view.GenLevel.Name, o)

picked = []
hl = ht.Highlighter(doc, view) if not clear else None
try:
    while not clear:
        names = [rooms[k]["name"] or (u"%.1f m²" % rooms[k]["m2"]) for k in picked[-4:]]
        try:
            uidoc.RefreshActiveView()
        except Exception:
            pass
        try:
            p = uidoc.Selection.PickPoint(t("pick", len(picked), (u" (" + u", ".join(names) + u")") if names else u""))
        except OperationCanceledException:
            break
        k = core.space_at(rooms, (p.X * core.FT, p.Y * core.FT))
        if k is None:                 # a wall / outside: ignore the click
            continue
        if k in picked:
            picked.remove(k)
            hl.off(k)
        else:
            picked.append(k)
            hl.on(k, rooms[k]["loops"])
finally:
    if hl is not None:
        hl.done()

if clear:
    overrides = []
else:
    if not picked:
        script.exit()
    lst = u"\n".join([u"  • " + (rooms[k]["name"] or u"-") + (u"  %.2f m²" % rooms[k]["m2"]) for k in picked][:15])
    if not forms.alert(t("ask", len(picked), view.Name, lst), title=TITLE, yes=True, no=True):
        script.exit()
    overrides.append({"pts": [[rooms[k]["pt"][0], rooms[k]["pt"][1]] for k in picked]})

# below: the model changes -> the script must end normally (no script.exit after a commit)
output = script.get_output()
try:
    with forms.ProgressBar(title=cmd.m(L, "busy"), indeterminate=True):
        rep = cmd.run_update(doc, uidoc, view, overrides)
except Exception as err:
    import traceback
    output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
    forms.alert(u"%s\n\n%s" % (cmd.m(L, "fail"), err), title=TITLE, exitscript=True)

cmd.print_report(output, rep, L, TITLE)
tot, _h = cmd.totals(rep)
text = t("done", rep.get("view"), len(rep.get("apartments") or []), tot) + u"\n\n" + cmd.m(L, "undo")
if rep.get("notes"):
    text += u"\n\n" + cmd.m(L, "notes", len(rep["notes"]))
forms.alert(text, title=TITLE)
