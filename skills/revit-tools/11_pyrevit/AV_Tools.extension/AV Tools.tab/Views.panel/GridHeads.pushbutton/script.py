# -*- coding: utf-8 -*-
"""Grid heads (Đầu trục): turn grid heads (bubbles) on / off in the ACTIVE view.
v0.2 (user: v0.1 UI confusing -> "Click the picture"): the window (lib/av_grid_heads_wizard.py) shows the view's
grids; click a head to turn it on / off, drag a box to pick grids, quick buttons (Show all / Hide all /
Top + Left only / Bottom + Right only / Reset) work on the picked grids, else all. Grids selected in Revit start
picked. Apply = ONE transaction "NPV - Grid heads" (one Ctrl+Z); only bubble visibility in this view changes
(lib/av_grid_heads.py).
Shift+click: repeats the last quick button at once, no window (on the grids selected in Revit, else all grids
in the view); with no quick button used yet it opens the window.
Never calls script.exit() after a commit (pyRevit 7 rolls a command back on SystemExit)."""
from pyrevit import revit, DB, forms, script, EXEC_PARAMS

import av_grid_heads as GH

TITLE = u"Grid heads"
doc = revit.doc
uidoc = revit.uidoc
config = script.get_config()

MSG = {
    "en": {"no_view": u"Open a plan, section or elevation first.",
           "template": u"This is a view template: open a real view.",
           "view_type": u"Grid heads can be set in plans, sections and elevations only. Open one of them.",
           "no_grids": u"No grid of this model is shown in this view (grids of linked models can't be changed).",
           "nothing": u"Nothing to change: '%s' is already how the heads look.",
           "skipped": u"Changed %d head(s). Left as they are: %d\n%s",
           "fail": u"Nothing was changed (rolled back):\n%s", "win_fail": u"The window couldn't open: %s",
           "sheet_none": u"No plan, section or elevation with grids is placed on this sheet.",
           "sheet_pick": u"Grid heads: which view on this sheet?"},
    "vi": {"no_view": u"Hãy mở một mặt bằng, mặt cắt hoặc mặt đứng trước.",
           "template": u"Đây là view template: hãy mở một view thật.",
           "view_type": u"Chỉ đổi đầu trục được trên mặt bằng, mặt cắt, mặt đứng. Hãy mở một view như vậy.",
           "no_grids": u"View này không hiện trục nào của mô hình (trục của file link không đổi được).",
           "nothing": u"Không có gì để đổi: các đầu trục đã đúng như '%s'.",
           "skipped": u"Đã đổi %d đầu trục. Giữ nguyên: %d\n%s",
           "fail": u"Không thay đổi gì (đã hoàn tác):\n%s", "win_fail": u"Không mở được cửa sổ: %s",
           "sheet_none": u"Sheet này không có mặt bằng, mặt cắt hoặc mặt đứng nào hiện trục.",
           "sheet_pick": u"Đầu trục: view nào trên sheet này?"},
}


def remembered(key, default):
    try:
        val = config.get_option(key, default)
        return default if val is None else val
    except Exception:
        return default


LANG = remembered("lang", "en") if remembered("lang", "en") in MSG else "en"


def m(key, *args):
    txt = MSG[LANG][key]
    return txt % args if args else txt


def selected_grid_ids(rows):
    known = set([r["id"] for r in rows])
    out = []
    for i in uidoc.Selection.GetElementIds():
        v = GH.id_value(i)
        if v in known:
            out.append(v)
    return out


def save_state(state):
    try:
        config.lang = state["lang"]
        config.last_preset = state["last_preset"] or u""
        script.save_config()
    except Exception:
        pass


def do_apply(view, changes):
    """MODIFIES the model: bubble visibility in `view`, one transaction."""
    try:
        res = GH.apply(doc, view, changes)
    except Exception as err:
        forms.alert(m("fail", err), title=TITLE)
        return
    if res["skipped"]:
        lines = u"\n".join([u"%s: %s" % (s[0], s[1]) for s in res["skipped"][:15]])
        forms.alert(m("skipped", res["changed"], len(res["skipped"]), lines), title=TITLE)


def quick(view, data, name):
    """Shift+click: the last quick button, no window."""
    ids = selected_grid_ids(data["rows"])
    targets = GH.preset(data["rows"], GH.targets_now(data["rows"]), ids or None, name)
    changes = GH.changes_from(data["rows"], targets)
    if not changes:
        import av_grid_heads_wizard as W
        forms.alert(m("nothing", W.TXT[LANG].get(name, name)), title=TITLE)
        return
    do_apply(view, changes)


def pick_view(view):
    """A sheet is open: the selected viewport's view, the only plan with grids on it, or ask which one."""
    if not isinstance(view, DB.ViewSheet):
        return view
    views = GH.grid_views_on_sheet(doc, view, uidoc.Selection.GetElementIds())
    if not views:
        forms.alert(m("sheet_none"), title=TITLE)
        return None
    if len(views) == 1:
        return views[0]
    names = [v.Name for v in views]
    choice = forms.SelectFromList.show(names, title=m("sheet_pick"), multiselect=False)
    if not choice:
        return None
    return views[names.index(choice)]


def main():
    view = pick_view(doc.ActiveView)
    if view is None:
        return
    ok, why = GH.view_ok(view)
    if not ok:
        forms.alert(m(why), title=TITLE)
        return
    data = GH.scan(doc, view)
    if not data["rows"]:
        forms.alert(m("no_grids"), title=TITLE)
        return
    last = remembered("last_preset", u"")
    if EXEC_PARAMS.config_mode and last in GH.PRESETS:
        quick(view, data, last)
        return

    from av_grid_heads_wizard import GridHeadsWindow
    try:
        icon = script.get_bundle_file("icon.png")
    except Exception:
        icon = None
    state = {"lang": LANG, "last_preset": last, "ids": selected_grid_ids(data["rows"])}
    try:
        win = GridHeadsWindow(data, state, icon)
    except Exception as err:
        import traceback
        script.get_output().print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
        forms.alert(m("win_fail", err), title=TITLE)
        return
    win.ShowDialog()
    save_state(win.state)
    if win.choice == "apply" and win.changes:
        do_apply(view, win.changes)


main()
