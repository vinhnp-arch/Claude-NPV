# 11 — pyRevit extension (NPV_Tool tab)

This folder is a **pyRevit extension search path** (registered 2026-10-23 with the user's OK). pyRevit loads every `*.extension` folder in it.

**Tab name:** the ribbon tab shows **NPV_Tool** (user request 2026-10-27), set by `title:` in `AV Tools.tab\bundle.yaml`. The folders keep their old `AV_Tools` / `AV Tools` names on purpose, so the button settings saved in pyRevit and the code paths don't change. To rename the tab again, edit only that `title:` line and reload pyRevit.

```
11_pyrevit\
  AV_Tools.extension\
    lib\av_dan_trang.py                         shared logic (button + agent runs), Python 2/3
    lib\av_dan_trang_text.py                    its English / Vietnamese texts
    lib\av_dan_trang_preview.py                 its layout preview window (drag boxes, v1.6)
    lib\av_autodim.py                           AutoDim logic (button + agent runs), Python 2/3
    lib\av_callout_can_ho.py                    Callout căn hộ logic (button + agent runs), Python 2/3
    lib\av_room_finish.py                       Hoàn thiện phòng logic (button + agent runs), Python 2/3
    AV Tools.tab\bundle.yaml                    title: NPV_Tool (the name shown on the ribbon)
    AV Tools.tab\Sheets.panel\
      DanTrangHoanThien.pushbutton\             button "Dàn trang hoàn thiện"
        script.py  ui.xaml (the window)  bundle.yaml  icon.png
    AV Tools.tab\Annotate.panel\
      AutoDim.pushbutton\                       button "AutoDim"
        script.py  ui.xaml  bundle.yaml  icon.png
      RoomFinish.pushbutton\                    button "Hoàn thiện phòng"
        script.py  ui.xaml  bundle.yaml  icon.png
    AV Tools.tab\Views.panel\
      CalloutCanHo.pushbutton\                  button "Callout căn hộ"
        script.py  ui.xaml  bundle.yaml  icon.png
```

## Buttons
| Tab / panel | Button | What it does | Changes the model? |
|---|---|---|---|
| NPV_Tool / Sheets | Dàn trang hoàn thiện | **v1.13: opens a step-by-step window first** (one sheet at a time: 1 presentation (one level / several levels on one sheet), 2 callout + views (+ levels, each with its own / an existing / a new-copy callout), 3 optional sections / elevations, 4 sheet + layout, 5 summary + fit check). Step 1 has a button to the table window below for many sheets at once. **Table window: one window, many sheets** (v1.1: English / Tiếng Việt switch, title block picker with the drawing area read from the title block, one line pattern for the crop border of all new views; v1.2: one viewport type for all placed views; v1.3: section 3, a side column on every sheet with a location plan (callout marked by a red dashed box + label, chosen template), a legend and a schedule). Section 1: the views every sheet gets (name + optional template for each of 4 views, scale, crop border pattern, viewport type). Section 2: one row per new sheet, with callout, 3/4 views, sheet number, sheet name, Lọc Giai Đoạn Hồ Sơ, Lọc Thư Mục Sheet, STT. A purple **"All sheets"** row has "same for all" ticks (Views, Lọc GĐ, Lọc TM, STT) that copy the value to every row and lock the column. The Lọc lists offer the values already in the model and accept new ones. Buttons: **+ Add sheet**, **+ Add callouts on the active view**, **Number down from row 1** (sheet number and STT). **⧉ on a row = same callout on other levels:** pick levels (only levels with a floor plan are listed), and each gets a ⊕ row. That row makes a new callout with the same area on that level's floor plan (default: the parent plan's name with the level swapped, e.g. HẦM 3(1) → HẦM 2(1), else same template, else first by name; changeable in the row), then its views and its own sheet. Live warnings for duplicate or existing sheet numbers. A live size / time / free-memory line turns orange or red for risky batches and asks before running; a progress bar with Cancel runs during the batch; a safety stop undoes everything if free memory falls below 1 GB (limits from the stress test, see `10_dan-trang-hoan-thien/README.md`). Remembers the last choices. See `10_dan-trang-hoan-thien/README.md` | Yes: adds views + sheets, **all sheets in one undo step** (Ctrl+Z). If any row fails, nothing is made. Nothing changes until you click Create |
| NPV_Tool / Annotate | AutoDim | Dimensions the **active plan view** (inside the crop region): grids (chain + sum per side), outer walls seen from the view edge with door / window frames and grids (row 1) + their sum (row 2), finish-only walls ignored, no pieces under 20 mm, interior walls along 2 picked points, room width + depth, or the selected elements. Host + linked models. Walls to core faces (default), finish faces or centreline; AV_ dimension types first; English / Tiếng Việt switch; offsets in paper mm; remembers the last choices; a report lists what was skipped and why. See `12_autodim/README.md` | Yes: adds dimensions to the active view only, **one undo step** (Ctrl+Z). Nothing changes until you click Create (and pick points, for line / selected) |
| NPV_Tool / Annotate | Hoàn thiện phòng | On the **active plan view**: floor plan → finish floors (`FA_FF_…`), ceiling plan → ceilings. v1.1: also lists **spaces without a Room** (S01, S02…, found from the walls, linked walls included, nothing kept) on a numbered map, and warns about rooms that leak through walls that are only in a link. v1.2: draw split lines on the map (✏; only used while it runs, remembered per view) and set which floor types count as finishes ("Finish types start with", guessed per model). Every room in the view is listed with its finish now: "✓ labelled" (left alone), "has … : will be labelled", or "no finish: will be built + labelled" with a type list and an offset / height box (filled with the value most used for that type in the model). "Type for all" + Apply, the type is remembered by room name, All / None / Selected in model, "Only label". Labels = element keynotes (`Keynote Number - Finishes Floor / Ceiling`, leader on/off, offset in paper mm), made by copying a hand-placed keynote because the API can't set Key Source. English / Tiếng Việt; remembers the last choices. See `14_hoan-thien-phong/README.md` | Yes: adds finishes + labels in the active view only, **one undo step** (Ctrl+Z). Nothing changes until you click Create |
| NPV_Tool / Views | Callout căn hộ | One callout per apartment (Area) of a Rentable area plan, drawn on a floor plan of the same level (suggested: the plan that already hosts apartment callouts). The crop is the rentable boundary simplified to fewer corners, only growing outward (tolerance mm, max corners), plus an offset of 0 / 50 / 100 / 150 / 200 mm. View type, scale (default 1:65) and optional template. Tick list of apartments (All / None / Selected in model) with the name each callout will get (`CĂN HỘ P5-04.01 ĐIỂN HÌNH TẦNG 4-18`); names already taken show in orange and get ` (2)`. English / Tiếng Việt; remembers the last choices. See `13_callout-can-ho/README.md` | Yes: adds callout views only, **one undo step** (Ctrl+Z). Nothing changes until you click Create |

## Rules
- The button runs on pyRevit's **IronPython 2.7**, so `lib\` code stays Python 2/3 compatible (no f-strings).
- Agent runs (CPython) use the same `lib\av_dan_trang.py` through `10_dan-trang-hoan-thien\01_dan_trang_hoan_thien.py`. There is one copy of the logic: edit it in `lib\`.
- After editing a button or `lib\`, reload pyRevit (pyRevit tab → Reload, or the agent's reload).
- **Other PCs** (synced through GitHub): register this folder once in pyRevit → Settings → Custom Extension Directories, or run `pyrevit extensions paths add E:\AI\.claude\skills\revit-tools\11_pyrevit`.
- **To remove the tab:** take this folder out of pyRevit's extension directories and reload. The files stay on disk.
