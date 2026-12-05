# 24 — Quản lý Sheet & View (Sheet & View manager)

**v0.2, 2026-11-25.** Button **NPV_Tool → Sheets → Quản lý Sheet & View**. Read-only except *Rename /
renumber* (one transaction, one Ctrl+Z, only after the blue button in step 4).
User request: "a tool for managing sheets and views in Revit". User choices (2026-11-25): all four parts below in v1;
unused views / empty sheets are **listed only, never deleted** by the tool; a pyRevit button built to
`references/03_tool-ui-direction.md`. Plan: one phase at a time, each shown to the user before the next.

| Phase | Part | Status |
|---|---|---|
| A | Browse + find problems (list, filters, CSV, select in Revit) | **done** (v0.1) |
| B | Rename / renumber views and sheets (find / replace, add before / after, CAPITALS, drop "Copy n", tidy spaces, ISO sheet numbers) | **done** (v0.2), not yet clicked by the user |
| C | Edit settings of many views / sheets (view template, scale, sheet parameters, title block type) | to do |
| D | Duplicate sheets with their views (duplicate / with detailing / dependent) | to do |

## Files
| File | What |
|---|---|
| `11_pyrevit/AV_Tools.extension/lib/av_sheet_view.py` | Engine, no UI, Python 2/3: `scan`, `apply_checks`, `check_sheet`, `check_view`, `filter_rows`, `iso_share`, `csv_text` / `export_csv` |
| `11_pyrevit/AV_Tools.extension/lib/av_sheet_view_wizard.py` | Window (4 steps, EN / VI texts in `TXT`) |
| `11_pyrevit/AV_Tools.extension/AV Tools.tab/Sheets.panel/QuanLySheetView.pushbutton/` | Button (`script.py`, `bundle.yaml`, `icon.png`) |
| `01_sheet_view.py` | Agent wrapper (read-only): `run_query(engine="cpython", script='exec(open(r"<file>", encoding="utf-8").read(), globals())', inputs={"limit", "mode", "codes", "iso", "csv"})` |
| `02_rename.py` | Agent wrapper, phase B (**modifies** unless `dry`, default `dry: True`): `run_modify(dry_run=True, engine="cpython", …, inputs={"mode", "rule", "ids" or filters "codes" / "search" / "folder" / "groups" / "on_sheet", "limit", "dry"})` → plan counts, first items (problems first), apply result |

## Window
1. **Scope**: Sheets (n) | Views (n); **Follow ISO settings** (company naming checks); how many sheet numbers follow `<Prefix>.NN.NN` (orange hint to switch ISO off when most don't, e.g. an older project); for views, also count 3D / legends / schedules as "not on a sheet".
2. **List**: filter box; problem chips with counts (multi-pick), *Only problems*; sheets: prefix chips (covers / lists, other numbering) + folder list; views: kind chips + On a sheet / Not on a sheet. Tick rows; each row shows its problems as short coloured lines (words on hover); click a name → details on the right.
3. **Action**: Save list (CSV) | Select in Revit | **Rename / renumber**. Edit settings / Duplicate sheets shown greyed ("next version"). Applies to the ticked rows, or every row shown when none is ticked.
   Rename panel: *Change* Sheet name | Sheet number (views: View name); Find / Replace with (plain text, *Match case* off = any case), Add before / Add after, chips CAPITALS / Drop 'Copy n' / Tidy spaces; for sheet numbers *ISO numbers* Off | ACD | AF | AFF (text rules hidden). Live preview: counts per status, then lines `old → new`, red ones first (reason on hover).
4. **Done**: summary (OK / to check / problems) + the blue button: *Save list…* (Save dialog, window stays open), *Select N in Revit* (window closes, the rows are selected so you can delete unused views by hand) or *Rename N* (orange "This changes the model", first 12 changes listed; the window closes and the button applies the plan, then a message with the count).

## Rename / renumber rules (phase B)
- Rule order: drop "Copy n" → find / replace → add before / after → CAPITALS → tidy spaces. "Copy n" goes with its number even when `_h` follows (P4 `HẦM 3 Copy 1_h` → `HẦM 3_h`); a word that only starts with "copy" stays.
- **ISO numbers**: each sheet gets `<prefix>.<NN of its 'Lọc Thư Mục Sheet'>.<next free>` (`av_naming.next_sheet_number`, counting from 00), in the order of the current numbers; numbers of the ticked sheets count as free; covers / lists left as they are; no folder → red.
- Checked over the **whole model** before anything changes: sheet numbers unique; view names unique per view type (a floor plan and a ceiling plan may share a name); case ignored (`Cần xác nhận lại` whether Revit ignores case too; this is the safe side); characters Revit refuses `\ : { } [ ] | ; < > ? \` ~`; empty names; `{…}` working views left as they are. A clashing row keeps its name and shows red ("already used", who on hover); the rest still go.
- Apply: **one transaction "AV Đổi tên sheet / view" = one Ctrl+Z**; pass 1 gives every row a temporary value, pass 2 the new one, so swaps and chains work; any Revit error → everything rolled back and the message names the row. Workshared: rows borrowed by another user are left out and named. Never saves, syncs or relinquishes.
- Speed (P4, IronPython): preview of all 1,243 views 0.37 s, all 213 sheets with ISO 0.45 s → the preview is redrawn 0.3 s after the last key and kept between clicks; applying 213 sheet numbers 0.27 s.
Live panel: totals of sheets / views as green / orange / red bars, and the clicked row's details and problems.

## Problems found
| Code | Sheets / views | Level | Rule |
|---|---|---|---|
| PARAM_EMPTY | sheet | red | `Lọc Giai Đoạn Hồ Sơ` or `Lọc Thư Mục Sheet` empty (browser may hide the sheet, seen in 22_) |
| EMPTY | sheet | orange | no viewport, no schedule and nothing drawn on the sheet but the title block (a sheet-scoped collector only for sheets without viewports: 0.04 s each) |
| NUMBER | sheet | orange, ISO | not `<Prefix>.NN.NN` with prefix AC / AS / AF / AFF / ACD (02_naming N3) |
| FOLDER | sheet | orange, ISO | first NN ≠ folder code, or folder not in that stage's list (old spellings accepted) |
| SET | sheet | orange, ISO | `Lọc Giai Đoạn Hồ Sơ` ≠ the prefix's drawing set |
| NAME | both | orange, ISO | not capitals / no accents (`av_naming.name_warnings`, "Copy n" taken out first); views only when on a sheet |
| COPY | both | orange | Revit's `Copy n` left in the name |
| DUP_NAME | sheet | grey (info) | another sheet has the same name; fine for multi-page sets (P4: 96 sheets), so it never makes a row orange |
| NOT_ON_SHEET | view | orange | plan / ceiling / section / elevation / detail / drafting (+ 3D, legends, schedules if ticked) on no sheet; `{…}` working views skipped; a parent whose dependent view is on a sheet counts as used |
| NO_TEMPLATE | view | orange | on a sheet, plan / ceiling / section / elevation / detail, no view template |
| DEFAULT_TEMPLATE | view | orange | template name looks like an Autodesk default (list from 06_qa-check) |
| WRONG_TEMPLATE | view | orange, ISO | template not of the sheet folder (`av_naming.template_matches`); folders without templates (ACD 23, AF 08) skipped. Location plans may use another template on purpose: `Cần xác nhận lại` |

Covers / drawing lists (numbers that don't start with a letter: `0`, `01`, `…`, `+++`) are listed but never flagged (02_naming N3).

## Rules kept
- Read-only except Rename (one transaction, after the blue button). No `View.Outline` / `GetBoxOutline` (would make Revit draw views). The window never changes the model; the button sets the selection or applies the rename plan after the window closes.
- Never deletes anything (user choice). Never `script.exit()`.
- Every WPF handler wrapped (`safe`), no `DoubleCollection([..])`, no f-strings, no loop variable named like a window part.

## Test log
| Date | Model | Test | Result |
|---|---|---|---|
| 2026-11-25 | offline (CPython, fake rows) | checks, ISO off, filters, CSV (VI, BOM) | 0 fails |
| 2026-11-25 | FPT P4_A_B3-B1 (local copy, user saved first) | agent scan, CPython | 213 sheets, 1,243 views in 0.5 s (1.3 s with the empty-sheet check); 29 empty sheets, 293 views not on a sheet, 9 on a sheet without template, 39 "Copy"; P4 numbering `A.CD.0101` → 0 / 213 follow ISO (hint shown) |
| 2026-11-25 | same | button harness, IronPython: 2 scenarios (EN export of the 29 empty sheets = 30 CSV lines; VI views, plans not on a sheet + search, select) + 1,880 random actions (2 runs, seeds 1 and 7) | 0 errors, 0 fails; ~0.25 s per click in IronPython (mostly "show all" lists) |
| 2026-11-25 | offline (CPython, fake rows) | phase B: rename rules, collisions per type, ISO numbers, covers / no folder, bad characters, P4 "Copy" names | 38 checks, 0 fails (phase A tests still 0 fails) |
| 2026-11-25 | FPT P4_A_B3-B1 (local copy, Revit 2027 pid 8412) | `run_modify(dry_run=True)`: drop "Copy n" on the 39 COPY views | 14 renamed + rolled back in 0.25 s, 25 held back as "already used" (e.g. `HẦM 1 Copy 2` → `HẦM 1`). Found + fixed: `HẦM 3 Copy 1_h` gave `HẦM 31_h` |
| 2026-11-25 | same | dry run: ISO ACD numbers on all 213 sheets; swap of two sheet numbers; a clash Revit refuses | 213 renumbered in 0.27 s; swap OK; clash → "Sheet number is already in use", nothing changed |
| 2026-11-25 | same | button harness phase B (IronPython, dry): EN views drop "Copy" through the real text boxes → plan applied (dry); VI sheets ISO AF on 12 ticked + name rules; 2,487 random actions (seeds 1, 7); phase A harness again (500, seed 3) | 0 errors, 0 fails. Fixed after the pictures: an old red warning stayed, long "already used by" squeezed the names, step-4 lines clipped accents; typing preview 0.48 s per key → redrawn after a 0.3 s pause |
| — | — | real click by the user | **not yet clicked by the user** (A or B) |
