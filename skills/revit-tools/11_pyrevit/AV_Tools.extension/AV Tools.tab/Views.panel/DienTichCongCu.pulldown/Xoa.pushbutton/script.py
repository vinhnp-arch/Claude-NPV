# -*- coding: utf-8 -*-
"""Xoa can: deletes apartments (Area + tag + their own boundary lines) from the open tool plan."""
from pyrevit import revit, forms, script
from pyrevit.api import DB
from Autodesk.Revit.Exceptions import OperationCanceledException
from System.Collections.Generic import List

import av_dien_tich_hoan_thien as ht
import av_dien_tich_cmd as cmd

doc = revit.doc
uidoc = revit.uidoc
L = cmd.lang()
TITLE = cmd.m(L, "title") + u" · " + (u"Xoá căn" if L == "vi" else u"Delete")
T = {
    "pick": (u"Pick inside the apartments to delete: %d chosen. Click again to drop one, Esc = done.",
             u"Pick vào các căn cần xoá: đã chọn %d. Pick lại để bỏ, Esc = xong."),
    "ask": (u"Delete %d apartment(s) from %s?\n%s\n\nThe Area, its tag and its boundary lines go (lines shared with "
            u"another Area stay). One Ctrl+Z undoes it.",
            u"Xoá %d căn khỏi %s?\n%s\n\nXoá Area, tag và đường bo của căn (đường dùng chung với Area khác được giữ). "
            u"Ctrl+Z một lần để hoàn tác."),
    "done": (u"Deleted %d Area(s) and %d boundary line(s).", u"Đã xoá %d Area và %d đường bo."),
}


def t(key, *args):
    s = T[key][1 if L == "vi" else 0]
    return s % args if args else s


view = cmd.tool_plan_or_exit(doc, L)
mine = ht.scheme_areas(doc, view.AreaScheme.Id, view.GenLevel.Id)
ids = set([ht.iv(a.Id) for a in mine])

# selected Areas / area tags first
chosen = {}
for i in uidoc.Selection.GetElementIds():
    e = doc.GetElement(i)
    a = None
    if isinstance(e, DB.Area):
        a = e
    elif isinstance(e, DB.AreaTag):
        try:
            a = e.Area
        except Exception:
            a = None
    if a is not None and ht.iv(a.Id) in ids:
        chosen[ht.iv(a.Id)] = a

if not chosen:
    while True:
        try:
            uidoc.Selection.SetElementIds(List[DB.ElementId]([a.Id for a in chosen.values()]))
            uidoc.RefreshActiveView()
        except Exception:
            pass
        try:
            p = uidoc.Selection.PickPoint(t("pick", len(chosen)))
        except OperationCanceledException:
            break
        a = ht.area_at(mine, (p.X, p.Y))
        if a is None:
            continue
        k = ht.iv(a.Id)
        if k in chosen:
            del chosen[k]
        else:
            chosen[k] = a
    try:
        uidoc.Selection.SetElementIds(List[DB.ElementId]())
    except Exception:
        pass

if not chosen:
    script.exit()
areas = list(chosen.values())
lst = u"\n".join([u"  • " + ht.code_of(a) + (u"  %.2f m²" % (a.Area * ht.FT2)) for a in areas][:15])
if not forms.alert(t("ask", len(areas), view.Name, lst), title=TITLE, yes=True, no=True):
    script.exit()

with revit.Transaction(u"AV Xoá căn"):
    n_lines, n_areas = ht.delete_apartments(doc, view, areas)
    try:
        ht.number_stt(doc, view.AreaScheme.Id)
    except Exception:
        pass
forms.alert(t("done", n_areas, n_lines), title=TITLE)
