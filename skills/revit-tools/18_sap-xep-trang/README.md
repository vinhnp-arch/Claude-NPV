# 18 — Sắp xếp trang (tidy sheet)

> **v0.1, 2026-11-05.** Button **NPV_Tool › Sheets › Sắp xếp trang** (needs a pyRevit Reload to appear; **not yet clicked by the user**).
> Logic: `11_pyrevit/AV_Tools.extension/lib/av_sap_xep_trang.py`. Window: `lib/av_sap_xep_trang_wizard.py`. Button: `AV Tools.tab/Sheets.panel/SapXepTrang.pushbutton/`. Agent entry: `01_sap_xep_trang.py`.

## The window (sketch OK'd by the user 2026-11-05; dragging boxes left out of v1: "leave it out if it cost too much")
1. **Sheets:** filter box. Chips: Active sheet, Untick all, Check ticked. Ticked sheets are listed first. Each row shows ✓ fits / ✕ N mm too wide or tall / not checked yet. The sheets selected in the Project Browser (else the open sheet) are ticked and checked when the window opens. Clicking a sheet name shows it on the right ("before", off-sheet views dashed). Next checks the ticked sheets (10–40 s each for sheets Revit hasn't drawn yet) and stops with a message when none fits.
2. **Layout:** chips Dashed cell lines / Far titles back under their view / Remove old dashed lines (N, off by default, never remembered on). Spacing Auto (10/15 → 5/10 → 0/6) or Fixed with margin and gap boxes (red when not a number from 0 to 100). Sheet picker. On the right: the "after" picture with the cell lines and the spacing used.
3. **Apply:** one line per ticked sheet (N moved · N lines · N titles put back, or "left as is: 27 mm too wide") and a total. The blue button says "Apply to N sheet(s)". It runs `run()` with a progress bar; Cancel undoes everything. Report in the output window and an alert.
- The window only reads. Plans are cached per sheet and options (a sheet that doesn't fit takes 0.9 s to plan on IronPython). Remembered: language, cell lines, far titles, Auto / Fixed, margin, gap.

## What it does
Takes a sheet that already has views, legends and schedules on it and **moves them into a tidy cell layout** inside the title block's drawing area. It also draws dashed `<Hidden>` lines between the cells.
- **Only moves things.** It creates nothing except the cell lines, and never changes a scale, a view or a viewport type.
- **Read-only by default** (`preview_only` True). With `preview_only` False it changes the model in one undo step ("AV Sap xep trang").
- Sheets that don't fit are **reported and left alone** (user choice 2026-11-05: "just report it"; no new sheet, no smaller scale). The report says how much is missing (`short_mm` = [width, height]) at the tightest spacing. Pinned items stay put. Text notes, images and clouds on the sheet are not moved, only counted.

## Layout rules
Source: the user's own sheet **A-07.10** (`C:\Users\vinhn\Desktop\for AI\Example tool\Chi tiet loi thang-CHI TIẾT THANG PCCC LÕI THANG LT03.pdf`, stair PCCC LT-03) + the user's answers 2026-11-05. Points the user hasn't confirmed: `Cần xác nhận lại`. (Tightened 2026-11-07: same rules, renumbered; the old numbers 7b–7f are in brackets.)

**A. Hard limits (never broken)**
1. **Inside the frame, strictly.** No viewport outline goes past the drawing area, not even by 2 mm (user: "No, keep it strict"). A sheet that doesn't fit is **reported** (`short_mm` = [width, height] at the tightest spacing) **and left as it is** (user: "just report it"). No new sheet, no smaller scale.
2. **Only moves.** Scales, views and viewport types never change. Pinned items stay put (the others go in the biggest free rectangle). Text notes, images and clouds are counted, not moved. The only things created are the cell lines.

**B. Where things go**
3. **Drawings in the main area, side items in ONE column by the title block** [7d] (user's before / after of ACD.04.02): location plan / keyplan on top, legends and schedules under it, column as wide as its widest item. When that doesn't fit (ACD.04.04, 3 plans), tall legends keep the column, the location plan stays on top of it or takes the **top-right cell** (at the top), and the other side items take cells.
4. **Cells come from straight cuts (guillotine)** (A-07.10: HẦM 3,2 + pit | HẦM 1, TẦNG 1 over TẦNG 2-4, 5-40, TUM). **Every cut is one dashed `<Hidden>` line** to the frame or to the cut it ends on. A view ≥ 40 mm lower than the tallest of its band (`empty_min_mm`, `Cần xác nhận lại`) gets an **empty cell with a diagonal** under it.
5. **Level order**, lowest first, reading order. A level's views share one row when it fits; that is a preference, not a lock [7c] (ACD.04.02: a 693 / 694 mm row left no room for the keyplan). Inside one level, the current order is kept (top first, then left).
6. **Spare room is shared out**: each view centred in its cell; views of one band share one title line (user OK on ACD.04.04).

**C. Titles**
7. **Every title in one standard place** [7b]: bottom-left under its view (LabelOffset 3, −(title height + 1) mm → ~4.5 mm under the view). Switch `std_titles`, on by default.
8. **Exceptions:** a title already tucked inside its outline and no bigger stays [7e]. A title **> 50 mm** from its view (`FAR_TITLE_MM`) always comes back under it, and the view comes onto the sheet [7]. When titles under the views don't fit, each title goes **tucked** into the empty bottom-left corner of its outline beside the bubbles [7f] (LabelOffset (margin − 3 − title width, 6) mm; it needs an annotation band ≥ title height + 4 mm).
9. Item size = viewport box + title outline (`GetLabelOutline`). With no title shown, a 12 mm band is assumed.

**D. Order of tries (stop at the first that fits)**
10. Titles under the views at 10 / 15 → 5 / 10 → 0 / 6 mm (margin / gap) → tucked titles at the same three → both again with views **out of level order** (last resort, user: "level order is the norm"). Passing `margin_mm` / `gap_mm` fixes the spacing to one step.

**E. Speed (2026-11-07)**
11. **A try that can't fit is dropped at once**: an item wider or taller than the area, or more item area than sheet area. The costly "most compact layout" search runs **once**, only to size the report of a sheet that doesn't fit.
12. **Identical tries are computed once**: tucked titles when nothing can be tucked, or out-of-order with fewer than 3 views, reuse the earlier result.
13. **Each sheet is read once.** What the window read is passed to Apply (`infos`), because the model can't change while the window is open. The first read of a sheet Revit hasn't drawn yet (11–38 s) is Revit drawing its views and can't be avoided.

**F. Lines**
14. Cell lines are tagged (extensible storage `AV_SheetLayout`, GUID in the lib), so a re-run replaces only its own. Old untagged `<Hidden>` lines are counted; `remove_old_lines` (off by default) deletes them.

## Inputs (agent / lib `run`)
`sheet_ids` | `sheet_numbers` (default: the active sheet), `preview_only` (True), `cell_lines` (True), `remove_old_lines` (False), `apply_anyway` (False: sheets that don't fit are skipped), `margin_mm`, `gap_mm`, `title_mm`, `empty_min_mm`.
Result per sheet: items + size, moves (dx, dy, new box), cells, spacing used, reordered, titles far, old lines, annotations not moved, timing.

## Speed (measured 2026-11-05, FPT P5_A_Tong, Revit 2027)
- A sheet Revit has **already drawn** in this session: read 0.01–0.2 s, plan 0.05–0.1 s (0.9 s for a sheet that doesn't fit, since every spacing is tried), apply 1–3.7 s.
- A sheet **not drawn yet** in this session: **11–38 s** the first time (Revit draws its views when the viewport sizes are read; whole-building elevations with links are the slowest). It can't be scripted away. Warn before multi-sheet runs.
- Avoided: a sheet-scoped collector before the viewports (11–13 s on undrawn sheets), doc-wide collectors grouped by owner (14 s on this model), `ElementOwnerViewFilter` per sheet (~0.9 s each).
- IronPython: the first run in a Revit session takes ~20 s (loading the large `av_dan_trang` module + reading the title block family), then as above.
- Packer, offline (CPython): 7 items < 0.01 s, 12 items 0.04 s; above 10 items only the level order is tried.
- **2026-11-07 speed-up (rules 11–13):** planning, offline CPython, 1,000 random sheets: **183 s → 9 s (×20)**, slowest sheet 3.1 s → 0.03 s, **0 layout differences** against the previous engine (same moves, lines, fit, spacing, title mode and shortfall). Script: scratchpad `offline_compare.py`. Apply no longer re-reads the sheets the window read. **Checked in Revit 2026-11-07** (IronPython, read-only, old backup vs new engine on the same reads): 13 P5 sheets (ACD.05.00–05.11, the lift sheets renumbered from ACD.04, and A.CD.00.05), **13 / 13 identical**. The 12 lift sheets all fit at 10 / 15 mm on the first try (plan ≤ 0.5 s both ways). **A.CD.00.05** (15 views, doesn't fit, short 7 mm in width): **43.1 s → 3.4 s**. Reading each lift sheet the first time: 15–33 s (Revit drawing the views, rule 13).

## Tests
**Offline** (scratchpad `test_pack_a0710.py`, `test_pack_cases.py`):
- A-07.10 sizes measured from the PDF give the same cell structure as the user's sheet (left column HẦM 3,2 + pit, empty cell under HẦM 1, bottom band of 3, keyplan + legend column). The pit sits above HẦM 3,2 because it is the lowest level (user: level order).
- 2 levels × 3 views → one row per level.
- 300 random sheets: 0 overlaps, 0 lost items in layouts that fit.

**P5_A_Tong** (saved first; read-only runs + dry runs, all rolled back):
- **ACD.04.04** dry run: 4 moved, 3 lines, every item within 1 mm of the plan, no overlaps, inside the frame. Change set: 3 lines added, 4 viewports + the sheet changed, nothing deleted.
- **ACD.04.05** dry run: the off-sheet location plan brought back with its title under it, within 0.5 mm, spacing 5 / 10.
- **ACD.04.01**: correctly "doesn't fit" (1:50 TƯỜNG XÂY is 399 × 284 mm; it already sticks out above the frame today), left alone.
- Read-only on 41 sheets: 18 can be tidied. The rest are full or have uncropped views (e.g. A-01.05 plan box 1543 mm tall, A-00.03 legends 701 mm wide on a 695 mm area).
- Same results on IronPython (button engine) and CPython.

**Real run (kept, user approved in Revit, 2026-11-05):** ACD.04.04 on P5_A_Tong: 4 moved, 3 tagged lines, every item within 0.4 mm of the plan, no overlaps, inside the frame. Apply 0.5 s. Undo step "Agent: Sap xep trang ACD.04.04". The keyplan's red mark stays right (it is inside the keyplan legend). Picture: `%APPDATA%\pyRevit\agent\captures\20261105-173353-2ae926 - Sheet - ACD-04-04 - …png`.

**Added view (user, 2026-11-05):** ACD.04.04 + `LÕI THANG 1 TẦNG 2 - TƯỜNG XÂY Copy 1` (346 × 258 mm at 1:50, placed off the sheet): doesn't fit, short 27 mm in width (needs 722 of 694 mm). Even with the other two titles moved under their views it would be 2 mm short (checked offline). Left alone, as agreed. ACD.04.01: short 55 mm in height.

**Window (IronPython, window built but never shown, handlers called from code, log on disk, active view checked unchanged):**
- Harness: 24 checks OK (preselected sheet checked at open, Next blocked when nothing fits, junk margin blocks Next, step bar back / forward, EN / VI, Apply returns only the fitting ticked sheets). Steps rendered to PNG: they match the sketch.
- Random actions: 300 + 1,500 + 4,000 (seeds 1–3), **0 bugs, 0 caught errors**, 29 Apply choices all with the right sheets; about 0.03–0.15 s per action.
- Button path (dry run, undone): window → `run()` with progress: ACD.04.04 1 moved, 3 lines replaced; ACD.04.05 4 moved + 1 title put back; Cancel on the first sheet → everything undone.

**User's first button run (2026-11-05), all of 04.ChiTietThangMay:** "not as good as the original one". Only 3 of 16 sheets were tidied; the rest were left alone (titles far under the views). Fixed with 7b + 7c. Dry run of all 16 (undone): **12 fit** (5 / 10 mm spacing, 0 / 6 on 04.02), every item within 0.8 mm of the plan, no overlaps, all titles at the standard place; apply 84 s for 11 sheets (~7.6 s each: keyplans parked off the sheet are redrawn). Still too big at 1:50: 04.00 (35 mm too tall), 04.01 (11 mm), 04.10 (70 mm), 04.11 (3 plans, 78 × 59 mm). Window retest: harness 26 checks + 3,000 random actions, 0 bugs.

**User's before / after of ACD.04.02 (2026-11-05):** side items in one column (7d) + tucked titles kept (7e). Dry run of all 16 (undone): 12 fit, ≤ 0.8 mm off, no overlaps; 04.02 now matches the user's hand layout (plans stacked, keyplan + legend in the column); 04.04 (3 plans) falls back to cells; 04.00 / 04.01 / 04.10 / 04.11 still too big at 1:50.

**Tucked titles (7f), 2026-11-05:** ACD.04 status 13 / 16 fit. ACD.04.01 fits with tucked titles + side column (dry run, 0.9 mm). Still not: 04.00 (2 mm too tall: two 278 mm plan outlines + 6 mm gap on a 560 mm area), 04.10 (38 mm), 04.11 (3 plans, 78 × 59 mm). Window harness 26 checks OK (test sheet changed to 04.10).

**Not done yet:** the user's next run of the button (after a pyRevit Reload); sheets with schedules or pinned items in Revit (logic only); the A-07.10 model itself (other project).

## Sheets that don't fit: suggestion + your pick (user 2026-11-10)
Usual cause: Dàn trang put too many views on the sheet. Instead of only "N mm short", a short sheet gets a **suggestion**, and you pick per sheet. Default = Skip = as before (rule 1 still holds: nothing goes past the frame).
- **Which views come off** (`split_views`): the fewest **drawings** (plans, sections, drafting, 3D) that make the rest fit. Tries: the last view in level order, then any single view (biggest first), then the last 2, 3, … (higher levels continue on the next sheet). Keyplan, legends and schedules never come off. When nothing works (e.g. A.CD.00.05: a 701 mm legend on a 694 mm frame), only Skip is offered.
- **Where they go** (`plan_target`): the **next sheet of the set** (number + 1, e.g. ACD.05.04 after 05.03) when they fit there with what is on it; both sheets are arranged. Else a **new sheet**: same title block type, same name, sheet and title-block parameters copied (19 on P5), numbered the next free number in the series for the last sheet of a set, else the source number + A, B, … (A.CD.11.02 → A.CD.11.02A, as P5's A.CD.00.07A). A next sheet takes views from one short sheet only per run.
- **Picks** (window step 3, under each short sheet; never remembered): **Move and arrange both** (only when the target fits) · **Arrange anyway** (the views that fit are tidied in the frame; the others are **parked in a column 20 mm right of the paper**, titles as they are, and listed. User choice 2026-11-10: "park beside the sheet". Never on the title block) · **Skip**. The picture on the right shows the short sheet as it will be.
- **How a view moves sheets:** Revit can't move a viewport to another sheet, so the old viewport is removed and the **same view** is placed on the target with the same viewport type, title offset and detail number (when free). **Views and sheets are never deleted.** Source and target change in one transaction ("AV Sap xep trang A -> B"), inside the run's single undo.
- **Inputs** (agent `01_sap_xep_trang.py` and lib `run`, all off by default): `suggest` (report only), `overflow` = `report` | `skip` | `move` | `anyway` for every short sheet, `overflow_by_sheet` = {sheet id: pick} (wins). The old `apply_anyway` (applies an oversize layout) is unchanged and not used by the window.
- **Dàn trang tự động:** chip "Ask me about sheets that don't fit" next to Sắp xếp trang, **off by default** (= left as is). On: one small question per short sheet in step 6 (Move and arrange both / Arrange anyway / Skip; closing it = Skip).
- **Speed cost:** none when off (the same code path; 300 random sheets give the same layouts as before). Working out the suggestion itself: about 3 ms per sheet. Reading the next sheet of the set the first time: **13–59 s** (Revit draws it; A.CD.11.02 → 17 s), 0 s if already read. Applying a move to a new sheet: about 66 s on A.CD.11.02 (sheet made + the section drawn on it) vs 5.6 s for Arrange anyway.
- **Tests:** offline `offline_overflow.py`: 14 checks + 184 random short sheets: the rest always inside the frame, no overlaps, about 3 ms each. P5 read-only: A.CD.02.08 / 02.11 / 08.05 / A_PC.0101 / A.CD.06.11 / A.CD.11.02 all short, suggestions sensible (02.08: even a new sheet is too small → only Arrange anyway / Skip). **Dry runs on A.CD.11.02 (11 mm short, model saved first, both rolled back):** Move → BỂ TỰ HOẠI_MẶT CẮT 1-1 on new A.CD.11.02A, 10 / 10 checks (inside the frame, no overlaps on both sheets, same views placed, no view or sheet deleted, same title block, parameters equal; the only deleted element is the old viewport). Arrange anyway → 5 / 5 (section parked right of the paper, rest inside the frame). Window harness (`harness_overflow.py`): 15 / 15, 0 errors; pictures `o_step3_*.png`. Not yet clicked by hand; the "next sheet has room" path is tested offline only (no such case on P5 today).

## Decided: the frame is strict (user 2026-11-05)
Viewport outlines never go past the frame line, not even by 2–3 mm. Asked about ACD.04.00, which is 2 mm short: the answer was "No, keep it strict". A sheet like that is reported and left as it is.

## Open points
- `Cần xác nhận lại`: the empty-cell threshold (40 mm); block legends placed in a cell of their own (Dàn trang guide §4); location plan centred across its cell.
- `[Chờ bổ sung]`: the model holding A-07.10, to measure the user's real gaps.
