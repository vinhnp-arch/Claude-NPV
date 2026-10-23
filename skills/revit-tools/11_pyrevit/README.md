# 11 — pyRevit extension (AV Tools tab)

This folder is a **pyRevit extension search path** (registered 2026-10-23 with the user's OK). pyRevit loads every `*.extension` folder in it.

```
11_pyrevit\
  AV_Tools.extension\
    lib\av_dan_trang.py                         shared logic (button + agent runs), Python 2/3
    AV Tools.tab\Sheets.panel\
      DanTrangHoanThien.pushbutton\             button "Dàn trang hoàn thiện"
        script.py  ui.xaml (the window)  bundle.yaml  icon.png
```

## Buttons
| Tab / panel | Button | What it does | Changes the model? |
|---|---|---|---|
| AV Tools / Sheets | Dàn trang hoàn thiện | **One window, many sheets.** Section 1: the views every sheet gets (name + optional template for each of 4 views, scale). Section 2: one row per new sheet, with callout, 3/4 views, sheet number, sheet name, Lọc Giai Đoạn Hồ Sơ, Lọc Thư Mục Sheet, STT. A purple **"All sheets"** row has "same for all" ticks (Views, Lọc GĐ, Lọc TM, STT) that copy the value to every row and lock the column. The Lọc lists offer the values already in the model and accept new ones. Buttons: **+ Add sheet**, **+ Add callouts on the active view**, **Number down from row 1** (sheet number and STT). **⧉ on a row = same callout on other levels:** pick levels (only levels with a floor plan are listed), and each gets a ⊕ row. That row makes a new callout with the same area on that level's floor plan (default: the parent plan's name with the level swapped, e.g. HẦM 3(1) → HẦM 2(1), else same template, else first by name; changeable in the row), then its views and its own sheet. Live warnings for duplicate or existing sheet numbers. A live size / time / free-memory line turns orange or red for risky batches and asks before running; a progress bar with Cancel runs during the batch; a safety stop undoes everything if free memory falls below 1 GB (limits from the stress test, see `10_dan-trang-hoan-thien/README.md`). Remembers the last choices. See `10_dan-trang-hoan-thien/README.md` | Yes: adds views + sheets, **all sheets in one undo step** (Ctrl+Z). If any row fails, nothing is made. Nothing changes until you click Create |

## Rules
- The button runs on pyRevit's **IronPython 2.7**, so `lib\` code stays Python 2/3 compatible (no f-strings).
- Agent runs (CPython) use the same `lib\av_dan_trang.py` through `10_dan-trang-hoan-thien\01_dan_trang_hoan_thien.py`. There is one copy of the logic: edit it in `lib\`.
- After editing a button or `lib\`, reload pyRevit (pyRevit tab → Reload, or the agent's reload).
- **Other PCs** (synced through GitHub): register this folder once in pyRevit → Settings → Custom Extension Directories, or run `pyrevit extensions paths add E:\AI\.claude\skills\revit-tools\11_pyrevit`.
- **To remove the tab:** take this folder out of pyRevit's extension directories and reload. The files stay on disk.
