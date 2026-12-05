# -*- coding: utf-8 -*-
"""Keyplan: keyplans as legends with plain 2D lines (outline + grid lines with names), read from a
level of this model / a loaded link, or from a DWG file (read only, nothing of it stays).
English / Tiếng Việt. One Ctrl+Z undoes the run."""
from pyrevit import revit, forms, script

import av_keyplan as core

TITLE = u"Keyplan"
doc = revit.doc
uidoc = revit.uidoc
output = script.get_output()
config = script.get_config()

MSG = {
    "en": {"win_fail": u"The window couldn't open; nothing was changed.",
           "fail": u"Nothing was changed.",
           "done": u"%d keyplan legend(s) made: %s",
           "none": u"No keyplan was made (nothing changed).",
           "notes": u"%d note(s): see the output window.",
           "undo": u"Ctrl+Z removes them all. Drag the legends onto your sheets from the Project Browser (Legends)."},
    "vi": {"win_fail": u"Không mở được cửa sổ; không có thay đổi nào.",
           "fail": u"Không có thay đổi nào.",
           "done": u"Đã tạo %d legend keyplan: %s",
           "none": u"Không tạo được keyplan nào (không có thay đổi).",
           "notes": u"%d ghi chú: xem cửa sổ output.",
           "undo": u"Ctrl+Z để xoá tất cả. Kéo legend từ Project Browser (Legends) vào sheet."},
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


from av_keyplan_wizard import KeyplanWindow     # noqa: E402
from Autodesk.Revit import DB                    # noqa: E402

MK = {
    "en": {"ask": u"Mark callouts on keyplans, or make keyplans?",
           "this": u"Mark this sheet (%s)", "sel": u"Mark the %d selected sheets",
           "pick": u"Pick sheets to mark…", "win": u"Open the Keyplan window",
           "pick_title": u"Sheets to mark (each needs a keyplan legend on it)",
           "done": u"%d of %d sheet(s) marked, %d callout box(es).", "undo": u"Ctrl+Z removes all the marks.",
           "skip": u"Skipped:"},
    "vi": {"ask": u"Đánh dấu callout lên keyplan, hay tạo keyplan?",
           "this": u"Đánh dấu sheet này (%s)", "sel": u"Đánh dấu %d sheet đang chọn",
           "pick": u"Chọn sheet để đánh dấu…", "win": u"Mở cửa sổ Keyplan",
           "pick_title": u"Sheet cần đánh dấu (mỗi sheet cần có legend keyplan)",
           "done": u"Đã đánh dấu %d / %d sheet, %d khung callout.", "undo": u"Ctrl+Z để xoá tất cả ký hiệu.",
           "skip": u"Bỏ qua:"},
}

# v0.3 / v0.4: mark where each callout is on the sheet's keyplan - this sheet, the sheets selected
# in the Project Browser, or sheets picked from a list (user 2026-11-13)
av = doc.ActiveView
sel_sheets = []
try:
    for i in uidoc.Selection.GetElementIds():
        e = doc.GetElement(i)
        if isinstance(e, DB.ViewSheet):
            sel_sheets.append(e)
except Exception:
    pass
if isinstance(av, DB.ViewSheet) or sel_sheets:
    L0 = remembered("lang", "en")
    mk = MK.get(L0) or MK["en"]
    opts = []
    if isinstance(av, DB.ViewSheet):
        opts.append(mk["this"] % av.SheetNumber)
    if len(sel_sheets) > 1 or (sel_sheets and not isinstance(av, DB.ViewSheet)):
        opts.append(mk["sel"] % len(sel_sheets))
    opts += [mk["pick"], mk["win"]]
    pick = forms.CommandSwitchWindow.show(opts, message=mk["ask"])
    if not pick:
        script.exit()
    if pick != mk["win"]:
        if isinstance(av, DB.ViewSheet) and pick == mk["this"] % av.SheetNumber:
            todo = [av]
        elif pick == mk["pick"]:
            todo = forms.select_sheets(title=mk["pick_title"], use_selection=True) or []
            if not todo:
                script.exit()
        else:
            todo = sel_sheets
        try:
            res = core.mark_sheets(doc, todo, {"lang": L0})
        except Exception as err:
            import traceback
            output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
            forms.alert(u"%s\n\n%s" % (m(L0, "fail"), err), title=TITLE, exitscript=True)
        ok = [s for s in res["sheets"] if not s["error"]]
        bad = [s for s in res["sheets"] if s["error"]]
        text = mk["done"] % (len(ok), len(res["sheets"]), sum([s["marked"] for s in ok])) + u"\n\n" + mk["undo"]
        if bad or res["notes"]:
            output.print_md(u"## %s" % TITLE)
            for s in res["sheets"]:
                output.print_md(u"- **%s %s**: %s" % (s["number"], s["name"],
                                                      s["error"] or (u"%d box(es)" % s["marked"])))
            for n in res["notes"]:
                output.print_md(u"- " + n)
        if bad:
            text += u"\n\n" + mk["skip"] + u"\n" + u"\n".join([u"• %s: %s" % (s["number"], s["error"]) for s in bad[:8]])
        if res["notes"]:
            text += u"\n\n" + m(L0, "notes", len(res["notes"]))
        forms.alert(text, title=TITLE)
        # NO script.exit() here: pyRevit reports an exit as 'cancelled' and Revit then undoes the
        # marks (user 2026-11-13: "it still disappear after this window"). Just end the script.
        MARKED = True

try:
    MARKED
except NameError:
    MARKED = False


def open_window():
  try:
      try:
          icon = script.get_bundle_file("icon.png")
      except Exception:
          icon = None
      win = KeyplanWindow(doc, uidoc, remembered, icon)
  except Exception as err:
      import traceback
      output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
      forms.alert(u"%s\n\n%s" % (m(remembered("lang", "en"), "win_fail"), err), title=TITLE, exitscript=True)

  win.ShowDialog()
  if win.choice != "create" or not win.inputs:
      return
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

  try:
      res = core.run(doc, uidoc, win.inputs, cache=win.cache)
  except Exception as err:
      import traceback
      output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
      forms.alert(u"%s\n\n%s" % (m(LANG, "fail"), err), title=TITLE, exitscript=True)

  made = [r for r in res.get("rows", []) if r.get("ok")]
  notes = res.get("notes") or []
  if notes or len(made) < len(res.get("rows", [])):
      output.print_md(u"## %s" % TITLE)
      for r in res.get("rows", []):
          if r.get("ok"):
              output.print_md(u"- **%s**: 1:%d, %d lines, %d grids (%s s)" % (
                  r.get("legend"), r.get("scale"), r.get("lines", 0), r.get("grid_lines", 0), r.get("total_s")))
          else:
              output.print_md(u"- **%s**: %s" % (r.get("name"), r.get("error")))
      for n in notes:
          output.print_md(u"- " + n)
  if made:
      text = m(LANG, "done", len(made), u", ".join([r.get("legend") for r in made])) + u"\n\n" + m(LANG, "undo")
  else:
      text = m(LANG, "none")
  if notes:
      text += u"\n\n" + m(LANG, "notes", len(notes))
  forms.alert(text, title=TITLE)


if not MARKED:
    open_window()
