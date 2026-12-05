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
    if rep.get("trace"):                        # 2026-11-13: an error between the steps (run_chain)
        output.print_md(u"**%s**\n```\n%s\n```" % (rep.get("stopped") or u"error", rep["trace"]))
    output.print_md(u"**Total:** %.1f min" % (rep.get("seconds", 0) / 60.0))


def draw_rectangle(state):
    """v2 Custom 'Draw rectangle': the user drags a box in the open plan (read only: nothing is made
    until Create). The box becomes a new-callout item on that plan. -> state (changed) or None."""
    from pyrevit import DB
    from Autodesk.Revit.UI.Selection import PickBoxStyle
    import av_callout_core as CC
    v = uidoc.ActiveView
    if not isinstance(v, DB.ViewPlan) or v.GenLevel is None:
        return None
    try:
        box = uidoc.Selection.PickBox(PickBoxStyle.Directional, u"Drag the callout rectangle")
    except Exception:
        return None                              # Esc
    ft = 304.8
    x0, x1 = sorted([box.Min.X * ft, box.Max.X * ft])
    y0, y1 = sorted([box.Min.Y * ft, box.Max.Y * ft])
    if x1 - x0 < 500 or y1 - y0 < 500:
        return None
    kind = "stair" if state.get("kind") == "stair" else "core"
    pat = CC.DEFAULTS["pattern_stair" if kind == "stair" else "pattern_core"]
    n = 1 + len([c for c in (state.get("_callouts") or [])])
    item = {"kind": kind, "box": [x0, y0, x1, y1], "parent_id": int(v.Id.Value) if hasattr(v.Id, "Value")
            else v.Id.IntegerValue, "name": CC.auto_name(pat, n, v.GenLevel.Name, v.GenLevel.Name)}
    state.update({"new_mode": True, "callout_id": 0, "items": [item], "item_idx": 0,
                  "parent_id": item["parent_id"], "lv_from": v.GenLevel.Name, "lv_to": v.GenLevel.Name})
    return state


def pick_callout(state):
    """v3 Custom 'Pick in view' (agreed sketch 2026-11-11): the user clicks a callout's boundary in the open plan
    (read only). The clicked boundary is matched to its callout view by name. -> state (changed) or None."""
    from pyrevit import DB
    from Autodesk.Revit.UI.Selection import ObjectType
    try:
        ref = uidoc.Selection.PickObject(ObjectType.Element, u"Click a callout")
    except Exception:
        return None                              # Esc
    el = doc.GetElement(ref.ElementId)
    if el is None:
        return None
    target = el if (isinstance(el, DB.View) and el.IsCallout) else None
    if target is None:
        for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
            if not v.IsTemplate and v.IsCallout and v.Name == el.Name:
                target = v
                break
    if target is None:
        return None
    vid = target.Id.Value if hasattr(target.Id, "Value") else target.Id.IntegerValue
    state.update({"callout_id": int(vid), "new_mode": False, "items": [], "item_idx": -1, "co_mode": "select"})
    if target.GenLevel is not None:
        state.update({"lv_from": target.GenLevel.Name, "lv_to": target.GenLevel.Name})
    return state


def main():
    from av_dan_trang_tu_dong_wizard import AutoWindow
    state = None
    setup = None
    while True:
        try:
            win = AutoWindow(doc, uidoc, remembered, setup=setup, state=state)
        except Exception as err:
            import traceback
            output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
            forms.alert(u"%s\n\n%s" % (m(remembered("lang", "en"), "win_fail"), err), title=TITLE)
            return
        win.ShowDialog()
        if win.choice not in ("draw", "pick"):
            break
        setup = (win.setup, win.kind_of)        # read the model once
        state = win.export_state()
        if win.choice == "pick":                # v3 "Pick in view": click a callout in the open plan
            got = pick_callout(state)
        else:
            state["_callouts"] = [c for c in win._callouts() if c.get("level") == state.get("lv_from")]
            got = draw_rectangle(state)
            state.pop("_callouts", None)
        if got is not None:
            state = got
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
