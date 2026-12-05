# 10 — Dàn trang hoàn thiện (finish-sheet layout)

> **Version 2.15, 2026-11-03** (2.13–2.14: 2026-11-02; 2.9–2.12: 2026-11-02; 2.8: 2026-11-01; 2.6–2.7: 2026-10-31; 2.3: 2026-10-30) (v1.0 released 2026-10-23, v1.1–v1.5 2026-10-24, v1.6–v1.10 2026-10-26, v1.12–v1.13 2026-10-28, v2.0–v2.1 2026-10-29, v2.2 2026-10-30).

## New 2026-11-17 (user request): trim grids to the border
- Job keys `trim_grids` (default False) and `grid_trim_mm` (None = `GRID_TRIM_MM` 15 mm on paper), both in
  `PRESET_KEYS`. In `make_recipe_views`, after template / scale / crop border: `trim_grids(doc, view, mm)` gives each
  straight grid of the host model that crosses the crop its own 2D extent in that view (both ends ViewSpecific,
  line clipped to the crop rectangle + mm × scale). Curved / multi-segment grids, grids outside the crop and grids
  Revit refuses (e.g. scope box) are left and listed (`n_grid_skip`); linked-model grids are not touched.
- UI: step-by-step window, More fold, tickbox under "Copy templates…"; table window, section 1 next to Crop border
  (`ck_trim`). Dàn trang tự động: `03_build_jobs.py` input `trim_grids` > preset.
- 15 mm: G19 ACD.04.03 (LÕI THANG 2 HẦM 2, 1:75) hand-trimmed X grids end 15.2 / 25.6 mm past the border; one view
  -> Cần xác nhận lại. Annotation crop of the G19 lift-core callouts = 25.4 mm, so bubbles at 15 mm stay inside.
- Test G19 2026-11-17 (practice run, rolled back), LÕI THANG 1 HẦM 1 with TC.05 / TC.06: 8 grids per plan, ends 25.6
  → 15.0 mm. Viewport size unchanged (208 × 416 mm): the annotation crop sets it, not the grids. Time: no change.

## Fix 2026-11-17 (user check, G19 ACD.04.00): ceiling plan border = floor plan border
- `make_ceiling_callout` made the RCP callout from `crop_rect_model(src)` only, so a shaped (notched) floor callout
  got a rectangular ceiling callout. Now `copy_crop_shape(src, v)` copies the floor callout's crop shape (loop moved
  to the ceiling view's height; drawn reversed if Revit refuses it). 'rect' = nothing to copy; 'failed' = the
  rectangle stays + note `n_rcp_shape`.
- Test G19 (practice run, rolled back): LÕI THANG 1 HẦM 1 (2) floor callout, 8 corners → new ceiling callout with
  the same 8 corners. Existing sheets are not changed.

## New 2026-11-17 (user request): keyplan as the location in the table (Multi sheet) window
- Section 3 (`ui.xaml` + `script.py`): under "Location plan", radio **Floor plan copy / Keyplan**. Keyplan shows:
  keyplan list (`core.list_keyplans`, ready ones first, "(redraw)" for old ones), **Make keyplan…** (the same
  `make_keyplan(owner)` the step-by-step window uses: the real Keyplan window, its own undo step), **Each sheet: its
  level's keyplan** (`keyplan_for(level)`: a ready, non-DWG keyplan whose Keyplan-tool level = the sheet's level, else
  one whose name holds the level name, else the one picked), mark Auto / Red filled area / Red outline / None
  (Auto = engine `"mark": "auto"`: fill for apartments, else outline), shape Real outline / Rectangle, Label, mark
  fill type and line style. Warnings as in the step-by-step window (no keyplan, old keyplan, DWG keyplan).
- Each job gets `location_kind "keyplan"`, `keyplan` (per sheet), `mark`, `mark_shape`, `mark_label`, `mark_fill`,
  `mark_line` (engine v2.1, unchanged). The location template is greyed out for a keyplan. A keyplan picked with
  none chosen stops Create with a message (`v_kp`).
- Remembered / preset keys: the step-by-step window's `wz_loc_kind`, `wz_keyplan`, `wz_mark_shape`, `wz_mark_label`,
  `wz_mark_fill`, `wz_mark_line`, plus new `wz_mark` and `kp_by_level` (`PRESET_KEYS`). Old presets: Floor plan copy
  as before.
- Test 2026-11-17, G19 (practice run, rolled back): Keyplan tool made a basement keyplan (level HẦM 2); a LÕI THANG 1
  HẦM 1 sheet built with it as the location: keyplan legend placed, mark "line, label" (8 lines + 1 text). The
  window itself (layout, buttons) was only checked by loading its layout file; not opened yet.

## New 2026-11-16 (user request "layout only"): floors with a different layout get their own plan
- Rule: the 2.12 height rule still comes first (`height_groups`). Inside each run of equal storey heights,
  `layout_groups` / `layout_plan` (lib `av_dan_trang.py`) cut the run where a level's layout in the callout's
  crop area differs from the level below. READ-ONLY.
- Layout = walls (centre line clipped to the crop), doors, windows, stairs, columns (arch + structural) and
  lifts (Casework / Specialty Equipment / Generic Models whose family name looks like a lift: "ThangMay", "lift",
  "elevator"), from the host model and every loaded link, in the band 1.0–1.4 m above the level. Same item =
  same kind + type, every coordinate within 50 mm (`LAYOUT_TOL_MM`).
- Rooms are left out: on P5 the linked typical floor carries overlapping rooms, so identical floors counted
  89–213 rooms. Walls already cover the room shapes.
- Where it is used: step-by-step window "Same levels by height" (reason shown under it), table window
  (reasons in the output), Dàn trang tự động `03_build_jobs.py` (`by_layout`, default True; notes give the
  reason and the time). If the check fails, the height rule alone is used and a note says so.
- Test 2026-11-16, P5_A_Tong, LÕI THANG 1 (callout 11024257), HẦM 3 → MÁI, read only:
  | | by height only | with layout check |
  |---|---|---|
  | plans | 13 (+ MÁI) | 14 (+ MÁI): TẦNG 19 and TẦNG 20 split |
  | reason | – | TẦNG 20: walls +17 -12, doors +2, stairs +1 -1 |
  | TẦNG 5–17 | one plan | one plan (124 walls, 16 doors, 2 windows, 4 lifts on every floor) |
  | time | – | ~1 s per level checked, 15 s for this core (IronPython and CPython the same) |
- Lift detection by family name is Cần xác nhận lại on other projects (P5: `AV_ThangMayCanHoop inox`, `AV_ThangMayRac`).
- 2026-11-17 (user): summary of the suggested levels, `core.suggest_text(plan, reasons, secs, n_levels, lang)`:
  `Scanned 26 levels (HẦM 3 → MÁI) in 15 s. Suggested plans: 14` + newline +
  `HẦM 3 · … · TẦNG 5 (= TẦNG 5-17) · … · TẦNG 20 (layout differs) · …` (texts `sg_head`, `sg_secs`, `sg_layout`;
  the time only from 1 s). Shown: Dàn trang tự động Preview (top, bold; per group in multi mode), step-by-step
  window under "Tick by level height" (replaces `wz_lv_height_info`, which stays as the fallback), table window
  output. `03_build_jobs.py` returns it as `"suggest": {"en", "vi"}` and as `notes[0]` (English, one line).
  "Scanned" = the levels in the range you picked, not the whole model.

## New 2026-11-11 (user request): annotation margin in the fit check
- Problem: the fit (auto levels per sheet, `levels_fit`; the grid / cell layout) counted the bare views (10 mm room,
  or the outline with grid bubbles); Auto annotate then adds dims + tags, the viewports grow, and Sắp xếp trang
  found the sheet "N mm short".
- Setting `annot_margin_mm` (mm on paper, every side of each **plan** view; sections / side items unchanged):
  job input and preset key (`PRESET_KEYS`). Step-by-step window: "More" → "Annotation margin (mm)" with a
  "Use measured 42" link; the table window and its preview use the preset / last value. Empty / missing =
  **off = the old behaviour**, plus the note `n_margin_off`.
- Where it counts: `levels_fit(..., margin=)` (with a margin it also tries levels side by side, as the cells do),
  new `group_fit` / `views_fit` / `grid_short_mm` / `margin_box`, `run()` cell sizes + best-fit scale + grid
  fallback, the wizard's `group_fits` (auto split), the preview boxes. Result: `run()` returns
  `"fit": {"margin_mm", "fits", "short_mm"}` and the notes `n_margin_fits` / `n_margin_short`.
- Dàn trang tự động (`19_…/03_build_jobs.py`, input `annot_margin_mm` > `overrides` > preset): "auto" puts fewer
  levels on a sheet; when one level's views don't fit even alone, they are split over more sheets (one sheet per
  level group × views share). Every planned sheet carries `fit`; the window shows "fits · margin 42 mm" /
  "N mm short · margin 42 mm" under it. The agent wrapper `01_dan_trang_hoan_thien.py` passes
  `inputs["annot_margin_mm"]` straight to `run()`.
- Measured (read-only, FPT P5_A_Tong, 2026-11-11), half of the larger of (left + right, bottom + top) of the
  view outline beyond the crop:

  | Source | Views | Value (mm) |
  |---|---|---|
  | Finished hand-annotated 1:50 finish views: A.CD.14.01–05, A.CD.13.04, A.CD.08.01–03 / 06 | 24 | 33.0–46.0, median 38.6, ~42 at 90 % |
  | Un-annotated Dàn trang views ACD.05.xx (grid bubbles only) | 6 | 38.3 every side |
  | Auto annotate output, LÕI THANG 1 HẦM 3–TẦNG 1 TƯỜNG XÂY (dry run) | 4 | 42.4 (L/R/B 38.3, T 46.5) |
  | Auto annotate output, KHU VỆ SINH NHÀ TRẺ T1 (dry run) | 3 | TƯỜNG XÂY / LÁT SÀN 50.9, TRẦN 38.3 |

  Suggested default `MEASURED_MARGIN_MM = 42` (lift core). WC-type views reached ~51: **Cần xác nhận lại**.
- Tests (dry runs, rolled back, active view unchanged): LÕI THANG 1 HẦM 3–1 (+ own TẦNG 1), preset Thang máy,
  title block override "FPT P5_Khung A1 - TKCS" (the preset's P4 frame is not in this model): no margin → 2 sheets,
  Sắp xếp trang 0 × 28 mm short on both; margin 42 → 4 sheets, all fit (best-fit scale picked 1:40).
  One-level 4-view job (KHU VỆ SINH NHÀ TRẺ T1 as an apartment stand-in: the model has no apartment callout): 1 sheet, fits.
- Speed: the check is arithmetic only, no measurable change per sheet (LT01: 10.5–14.7 s per sheet with the
  margin vs 18.3 s without, warm). More sheets when the margin splits: about 10–15 s each in Dàn trang, plus
  Sắp xếp trang time per sheet.
- In cell mode the old grid's "Views don't fit on one sheet" note is now quiet (the cells give the real verdict).

## New in 2.15 (user 2026-11-03): the section drawing window reaches the stair door
- User: "can the preview window go to the door of the stair shaft?" (P5 shaft-only stair callouts from Callout engine 0.3 stop at the stair, the door is outside the crop).
- `read_plan` widens what it reads and shows (`plan["view"]`) to every door **at least 1.2 m wide** (`DOOR_MIN_W_MM`, stair / lobby doors: P5 `D2_ST_OP_TB` / `D2A_ST_OP_TB` 1.42 m; apartment doors 0.8–1.0 m) whose **insertion point** lies within **4 m** of the crop (`DOOR_NEAR_MM`; P5 ST02 TẦNG 7: 3.5 m), plus 1.5 m round it (`DOOR_PAD_MM`). The point, not the box: a P5 smart-lock door family's box is 13.4 m long. Thresholds `Cần xác nhận lại`.
- The callout's own crop is unchanged and drawn as a **blue dashed** rectangle; "depth to the crop edge" is still measured to the crop (`self.crop`).
- Checked (dry runs, rolled back) on P5 TẦNG 7 ST01 / ST02 and TẦNG 1 ST01–ST04: e.g. ST02 T7 view 4.1 → 9.8 m tall, door shown; no errors. Not clicked for real yet.

## New in 2.14 (user 2026-11-02): more in the section drawing window
- User: the preview "doesn't show much"; chose the lighter option (draw more from the model, no picture export).
- `av_dan_trang_draw.read_plan` adds, host + links, clipped to the crop: stair runs + landings (outlines), tread lines (straight runs: every tread depth across the run outline, none on landings; runs with a bent walk line = a U run sketched with its landing: outline only), the walk line with an arrow, railings (path), floor sketches (outline + openings) within level ± 400 mm. Stairs / railings read from level − 200 mm to + 2400 mm (`Cần xác nhận lại` on other models). One failing link never stops the drawing.
- P4 links report `ActualRunWidth` = 0: tread width is taken from the run outline.
- Test (P4, read-only, the canvas rendered to PNG): ST01-T3 and ST01-T1 callouts show both flights with treads, landing, railing, arrows, floor edges; ~25 s to read both (links). Not tested: a real click.

## Fix 2.13.2 (user 2026-11-02): cell lines stopped short of the frame
- The lines ended at the 10 mm margin inside the drawing area. `core.extend_to_frame`: an end on the outside of the cells runs on to the frame (area edge); with a legend column, the views' lines end on the column line and the column's lines start on it. Same on the sections sheet.
- Test (P4, dry run, ACD.05.01 remake): verticals y 576 → 16 mm (frame top / bottom), horizontals from x 41 (frame left) to the column line 522, column line to x 735 (frame right).

## Fix 2.13.1 (user 2026-11-02): ACD.11.01 ran off the sheet
- Cause: 6 plans + 5 sections were all packed as cells in 2 columns (sheet height ~1140 mm); the step-by-step check "plans + sections fit?" still used the old grid / stack model, so the sections were not moved to their own sheet.
- `core.run` (cell layout): if plans + sections don't fit, the sections go to their **own sheet** (next free number after the sheet's, avoiding the run's other numbers `batch_numbers`; no digits → `<number>-MC`; name `MẶT BẰNG` → `MẶT CẮT`, else `… - MẶT CẮT`), note "No room for the N section(s)…".
- The sections sheet is laid out in cells too (dashed lines), no longer the old stack.
- Step-by-step `group_fits` uses `core.cell_pack` (same model as the run).
- Test (P4, dry run): 6 ST01 plans + keyplan + legend + a drawn section per run of levels (4 sections) → plan sheet 2 × 3 inside the frame, sections sheet `…-MC  … - MẶT CẮT` 2 × 2 inside the frame, no overlaps. The old ACD.11.01 itself is unchanged (made before the fix): redo it, or move its sections by hand.

## New in 2.13 (user OK 2026-11-02): cell layout (guide `04_huong-dan-dan-trang.md`)
- Used on **new sheets without a saved preview layout** (`cfg["cells"]`, default on); a saved layout and "Fix existing sheets…" work as before.
- `core.cell_pack`: shelf rows (a level's views kept in one row), rows low → high top-down, cells sized to the view outline (bubbles included) + title band; spare height shared by the rows; columns line up from row to row when there is no top-right cell; a short row ends with an empty cell; 1.5 % slack.
- `core.cell_lines` + `CELL_LINE_STYLE = "<Hidden>"` (user): detail lines on the sheet between cells and rows, a diagonal in an empty cell.
- Side items: location plan / keyplan = top-right cell; legends by `classify_legend` (tall → column by the title block under the location plan, wide → top strip, block → a cell; thresholds `Cần xác nhận lại`); schedules = cells.
- Best-fit scale: `CELL_SCALES` 1:20 … 1:100, the most detailed at which everything fits, never smaller than the preset's scale (bubble size kept on paper); a template that sets the scale wins. Note "Scale set to 1:N for the best fit".
- Sections: cells beside the plans; step-by-step "next to the plans" moves them to their own sheet when plans + sections don't fit (`sec_no_room`).
- Names: **Plan type** box (preset key `nm_type`, e.g. `MẶT BẰNG` for stairs; empty = from the views); a two-level run is labelled `HẦM 3 + HẦM 2`.
- The old grid notes (bubbles reach, rows per level …) are not printed with the cell layout.
- Test (P4, saved, dry run): remake of ACD.05.01 (ST01 TẦNG 1, 2, 3, 4-19, 20, TUM + keyplan + lift-stop legend) → 2 × 3 cells at 1:50, keyplan top right, the tall legend in the column under it, `<Hidden>` lines aligned (x = 283 mm in every row), all within the frame, ~80 s. First try failed by 4 mm and had unaligned lines: fixed.
- Not done: overflow to another sheet inside one run (Levels per sheet / Auto does it before the run, the run warns); `TẦNG 5A-21; 24-30` (merging non-adjacent runs needs a rule).
- Tightened (user 2026-11-02): with a tall legend the tool first tries a column only as wide as the legend (location plan in the top-right cell of the views); it keeps that only when everything fits, else the location plan sits on top of a column as wide as itself. ACD.05.01 remake: the narrow column didn't fit (the first row then holds one plan, 4 rows, 718 mm high), so the wide column stays; 4 plans + keyplan + legend would use the narrow column (checked with the packer).

## New in 2.12 (user rule 2026-11-02): levels by storey height
- **Rule (user):** a level needs its own plan when the storey height **below or above** it differs; consecutive levels with the same height below **and** above share one plan. User answers: (1) yes, that rule; (2) the shared plan sits on the lowest level of the run, named e.g. `TẦNG 4-19`; (3) mezzanines (TẦNG 1A, 2A) count as levels and get their own drawing; (4) no tolerance: heights compared to the mm.
- Core: `height_groups(levels)`, `group_label(group)` (`TẦNG 4-19`, else `first-last`), `height_plan(levels, own)` (a run holding the callout's own level is drawn on that level). All levels of the model count (no "building story" filter).
- **Step 2:** button **Tick by level height** + a line "By level height: 12 plans for 27 levels (TẦNG 4-19)". All / None / range clear it.
- **Multi sheet window:** button **Same levels by height**, same as *Same levels for all…* (both modes, levels per sheet) with the levels of the rule instead of a pick list.
- The new callout of a run is named `<callout> - TẦNG 4-19` (job key `level_labels` {level id: label}, `callout_name_for_level(..., label)`); sheet names count the run with its first and last level (`… TẦNG 4- TẦNG 19`, or a range such as `TẦNG 2- TẦNG 20` when several levels share the sheet).
- P4 result: HẦM 3, HẦM 2, HẦM 1, TẦNG 1, 1A, 2, 2A, 3, **TẦNG 4-19**, 20, TUM, MÁI = 12 plans for 27 levels.
- Tests (P4, saved): step-by-step read-only (12 ticks, label map, Auto split 3 sheets, None clears); Multi sheet window dry run: one sheet per level → 12 rows (`… TẦNG 4- TẦNG 19` on the typical row); together Auto → 3 sheets made (`HẦM 3- TẦNG 1A`, `TẦNG 2- TẦNG 20`, `TẦNG TUM- TẦNG MÁI`), 24 views, plans made for 1A / 2A, callout `… - TẦNG 4-19`, one undo group. **It took 10 min 33 s (estimate 24 s)** and free memory fell to ~5 GB: the time estimate is badly off for multi-level sheets (open point). Not tested: a real click.

## New in 2.11 (user request 2026-11-02): one level list in step 2
- Before: the own level, levels with a callout of the matching name and last time's levels on top, all others folded under "N more levels"; each part sorted on its own (HẦM 3 under TẦNG 19) and levels ticked in the fold stayed hidden there.
- Now: **every level in one list, lowest first** (HẦM 3 → TẦNG MÁI), scrolling inside a fixed height (360 px); the callout's own level ticked and locked; last time's levels only pre-ticked in place (levels already on a sheet still start unticked); a level with a callout of the matching name shows it in its box as before.
- Quick buttons above the list: **All**, **None**, **From [ ] to [ ] → Tick only these** (the range + the own level; the rest unticked). One refresh per click.
- "Same levels for all…" (2.10) already used one lowest-first list (pyRevit's pick list); unchanged.
- Test (P4, read-only, window driven from code): 27 levels in one list, no fold; last-time TẦNG 7 / 17 ticked in place; All = 27, None = own level only, TẦNG 4 → TẦNG 8 = own + 5 levels, split Auto 5 + 1. Not tested: a real click.

## New in 2.10 (user request 2026-11-02): the same levels for every callout
- **Same levels for all…** (Multi sheet window, new row under the table buttons): pick levels once (every level; "(no floor plan: a new plan is made)" where needed) and every callout row gets them. Next to it, **Levels:** (user: "leave option for both"):
  - *one sheet per level*: a level row per level, as ⧉ does (copy on that level's plan, or a new plan per the 2.7 floor choice); levels a row already has and the callout's own level are skipped.
  - *all levels of a callout on one sheet*: the callout's own level + the picked ones, low to high, on one sheet (core.run `levels`, as the step-by-step several-levels mode), cut by **Levels per sheet**: *Auto* = as many as fit (`core.levels_fit`: plan views only, sections not counted, `SIDE_RESERVE_MM` = 120 mm kept for the side column when it is on: `Cần xác nhận lại`) or a fixed 1–12. The row shows `[TẦNG 3- TẦNG 6]`; the extra sheets of one callout follow it in level order. ⧉ is off on such a row.
- Names: with the 2.9 pattern each sheet is named from its own levels (`… ST01 TẦNG 3- TẦNG 4`); without it, prefix + `TẦNG 3-6`. Numbers: Number down / ISO / gap as usual. Presets keep `lv_mode`, `lv_per_sheet`.
- Rows that already have levels are not changed again (pick the levels before; remove the extra rows to redo).
- Tests (P4_A_Site_detached, saved, dry run, whole button driven from code): ST01-T3 + ST02-T3, levels TẦNG 4-6 → one per level: 8 rows; together Auto: ST01 4 levels on 1 sheet, ST02 3 + 1 (it is larger); together 2 per sheet: 4 sheets made (T3-T4 / T5-T6 each, 16 views, plans made where missing), one undo group. Not tested: a real click. The time estimate is still far too low for grouped sheets (27 s estimated, 3 min 25 s real).

## New in 2.9 (user request 2026-11-02): sheet names by pattern, numbers with gaps
- Source: the user's CT1 PDF `07.Chi tiet loi thang.pdf` (22 sheets A.07.0A–A.07.19, e.g. A.07.01 "MẶT BẰNG TƯỜNG, SÀN CỤM THANG LT1 HẦM 3- HẦM 1"). User's choice: walls and ceiling **stay on one sheet**.
- **Name sheets by pattern** (tick; Multi sheet window under the ISO row, step-by-step window step 3 under the name): `{plan type} {middle text} {code} {first level}- {last level}`.
  - Plan type from the kinds of the views on the sheet: floor plans → `MẶT BẰNG TƯỜNG, SÀN`, ceiling → `MẶT BẰNG TRẦN`, both → `MẶT BẰNG TƯỜNG, SÀN, TRẦN` (the combined wording is not in the PDF: `Cần xác nhận lại`; constants `NAME_PLAN / NAME_CEILING / NAME_BOTH` in `lib/av_dan_trang.py`).
  - Middle text: typed once (default `CỤM THANG`; `THANG BỘ` for stairs …), kept by presets.
  - Code: read from the callout name (2–5 capitals + 1–3 digits: `ST07-T4-T19 …` → ST07, `TM1`, `PCCC5`; `LÕI THANG 1 TẦNG 7` → none, type it). Multi sheet window: a small code box before each sheet name; step-by-step: a Code box. A typed code is kept until another callout is picked.
  - Levels: one level → its name (`TẦNG TUM`); several → first and last in height order, written `HẦM 3- HẦM 1` (one style, the PDF mixes three).
  - Multi sheet window: a name you type yourself is kept. Step-by-step: the name box is filled and locked while the tick is on (untick to type your own). Several sheets split by levels: each sheet gets its own levels. A sections sheet: plan name + ` - ` + section word (`Cần xác nhận lại`). Off = the old naming.
- **Leave free after each sheet** (N): sheet numbers left free for hand-made sheets (elevations, sections), e.g. N=2 → 01, 04, 07. Used by *Number down*, the step-by-step sheet list and ISO numbering; numbers already used are skipped, never reused.
- Presets keep `nm_on`, `nm_mid`, `nm_gap`.
- **Fix existing sheets…** with the pattern on: after scanning, it also offers to rename the picked sheets, showing `old → new` first; No keeps the names. Renaming only, or together with adding views, all in one Ctrl+Z (`core.rename_sheet`). Only the sheet name changes.
- Tests (P4_A_Site_detached, saved, all dry runs / read-only): pattern function examples (LT1 basements, LT2 TẦNG TUM), codes from 40 callout names, numbers with gap 2 skipping a used one; Multi sheet window driven from code (auto name, typed code, typed name kept, middle text change, Number down 01/04/07, tick off → old name); Fix existing on ACD.04.00 → 3 TRẦN views added + renamed to `MẶT BẰNG TƯỜNG, SÀN, TRẦN CỤM THANG ST07 TẦNG 4- TẦNG 6`, one undo group; step-by-step one sheet and several levels (2 sheets, gap 1 → 01/03). Not tested: a real click.

## New in 2.8 (user request 2026-11-01): fix existing sheets
- **Fix existing sheets…** (Multi sheet window, next to *+ Add callouts on the active view*): lists the sheets that hold views named `<callout> - <view name>` for the view names of section 1 (`core.fixup_candidates`), you tick some, it shows per sheet and callout what is missing ("ACD.04.00  … ST07-T4-T19 - TẦNG 5: + TRẦN", `core.fixup_scan`) and asks once; then adds **only those views** through the existing-sheet path of v2.1 (`sheet_id` + `callout_id` + only the missing recipe rows + `name_base`): **views already placed stay where they are** (user's choice), the new ones go into the free space (placed anyway, with a warning, when they don't fit); sheet number, name and Lọc fields untouched; ceiling views use the 2.7 host-plan choice; the scale is the group's own. A view that already exists but isn't on that sheet is left alone (listed). One Ctrl+Z; closing message "Added N views to M existing sheets" + time.
- Several levels on one sheet: each level's views are a group of their own (base = that level's callout).
- Test (P4_A_Site_detached, saved, dry run, whole button driven from code): ACD.04.00 (ST07, TẦNG 4-6, only TƯỜNG XÂY) → 3 groups → 3 TRẦN views added to the same sheet (one per level), nothing else changed, ~40 s per group; the free area was too small → warning as agreed. Not tested: a real click.
- Found the same day: the 53 lift sheets made on 2026-10-31 are not in `FPT P4_A_Site_detached.rvt` (last saved 31 Oct 17:37; no `LÕI THANG …` views): they are in the TKBVTC model the user mentioned (`Cần xác nhận lại`).

## New in 2.7 (user request 2026-10-31): plans to hold new callouts
User report: 53 lift sheets made in ChiTietThangMay (TKBVTC); views of levels **without a ceiling plan** got no ceiling view (it is made as a new callout on the level's ceiling plan, and was skipped with "no ceiling plan found"). Copying a callout to a level **without a floor plan** was not possible either.
- **Two choices** (step 3 More fold; Multi sheet section 1; kept by presets, `host_floor` / `host_ceiling`): *Plan for callouts on other levels* and *Plan for ceiling callouts*:
  - **Existing plan of the level (made if none)**: as before (the plan you pick / the first ceiling plan of the level); when the level has none, the tool **makes** one instead of skipping.
  - **New plan for callouts**: every level gets its own plan to hold the callouts, so the working plans stay clean.
- A plan the tool makes copies the **view type and template** of the plan it is based on (floor: the callout's own parent plan; ceiling: the ceiling plan of the nearest level) and is named after it with the level swapped (`TẦNG 7(1)` → `TẦNG 9(1)`; no such plan: `TRẦN <level>` / `<level>`), **+ " - CALLOUT"** for *New* (`HOST_SUFFIX`, `Cần xác nhận lại`). A plan of that name, kind and level is **reused** on later runs. A ceiling plan may share a floor plan's name (P4 "TẦNG 7" is both), so it isn't renamed. Every plan made is listed in the closing report.
- Step 2 level rows: a **"new copy on a new plan"** choice for every other level (levels without a floor plan were greyed out before); the floor choice moves the picks. Multi sheet ⧉: every level is offered, "(new plan)" in the plan list (`job["level_id"]`, `core.NewHost`).
- A callout copied on the **same** level is still a duplicate of the callout (same parent plan): the floor choice is about other levels only.
- Name fix (same day): the level is swapped only when it stands on its own in the name; a plan for several floors ("TẦNG 4,7,10,13,16") gave "TẦNG 3,7,10,13,16" on TẦNG 3, now "TRẦN TẦNG 3" (and "TẦNG 1" inside "TẦNG 12A" is left alone).
- **Time report** (user request 2026-10-31): after a run the closing message says how long it took ("Time: 2 min 35 s (1 min 17 s per sheet; estimated 12 s)") and the output window gets a table: total, per sheet, slowest sheet, the estimate shown before the run, sheets / views. A run that stops says after how long. First measure, P4 (26 links), 2 lift sheets with 4 views each + a new ceiling plan, dry run: **77 s per sheet against the 6 s estimate** (`SEC_PER_SHEET`, measured on P5): the estimate is far too low for P4; to be re-measured on real runs (`Cần xác nhận lại`).
- Tests (P4_A_Site_detached, saved, dry runs, rolled back): TẦNG 2 core callout, ceiling *Existing* → ceiling plan "TẦNG 2" made, TRẦN view on it; TẦNG 7, ceiling *New* → "TẦNG 7 - CALLOUT" made and used; TẦNG 7 copied to TẦNG 9 with *New* → floor plan "TẦNG 9 - CALLOUT" (parent's template) holds the new callout; window harness: both windows build, step 2 offers the new-plan choice (TẦNG 1A / 2A, no floor plan: now picked instead of greyed), job carries `level_id`; 0 caught errors. Not tested: a real click.

## New in 2.6 (user request 2026-10-31): run the Callout tool from Dàn trang
- **Make callouts…** in step 2 (under the callout list) opens the real **Callout** window (`make_callouts` in the button script, like *Make keyplan…*). Its kinds follow the Simple preset in use: **Căn hộ** → apartments, **Thang máy** → lift cores, **Thang bộ** → stairs (`core.SIMPLE_CALLOUT_KINDS`; another preset or none → the Callout button's own choice). The callouts are made as their **own Ctrl+Z step** ("AV Callout"), apart from the sheets; Cancel there changes nothing.
- **One callout made** → picked in step 2. **Several** → the wizard closes with `choice = "batch"` (its setup saved, `settings_now()`), and the **Multi sheet** window opens with **one row = one sheet per new callout**, in name order, every sheet with the same setup (views, templates, scale, title block, side column, Lọc, ISO). Sheet name = `CHI TIẾT HOÀN THIỆN <callout name>` (the usual "prefix + level" would give all of them the same name; `Cần xác nhận lại`). With *Follow ISO settings* on, numbers follow once a folder is picked.
- **Presets keep the Callout settings**: margin, auto-name, name patterns, view type, scale, template, apartment offset / view type / scale, stored as `co_*` keys of this button (`core.CALLOUT_KEYS`, added to `PRESET_KEYS`); they also go back to the Callout button's own memory.
- A callout made with a **Detail** view type isn't in the step 2 list (it only shows floor / ceiling plans): the status line says so.
- Test (P4_A_Site_detached, saved, dry run, whole button script driven from code, windows never shown, log on disk): preset "Thang máy" → the Callout window opened with **cores only** (the Callout button's own memory had all three kinds) and the preset's 300 mm margin; TẦNG 3 → **6 core callouts** → Multi sheet window with **6 rows** LÕI THANG 1…6 TẦNG 3, ISO on; nothing created there; 0 caught errors; active view unchanged. Not tested: a real click, the one-callout path, Cancel in the Callout window.
- **2.6.1 (user 2026-10-31): a Simple card without its preset makes it.** Click → the preset (same name as the card) is saved from the current setup, the window opens on step 2 with the line "Setting up preset …"; on the first **Create** or **Make callouts…** the window's setup is saved into it again (`wz_setup_preset`, `setup_preset()`, `finish_setup()`), so the card shows ✓ next time. Test (dry run, config with no preset): card text "No preset … Click to set it up now" → preset "Thang máy" made → step 2 with the setup line, cores only in the Callout window → scale changed to 75 before Make callouts… → the preset holds 34 keys, scale 75, views; flag cleared; 0 errors.
- Note: the **Simple screen** (step 1: Căn hộ / Thang máy / Thang bộ cards that load the preset of the same name, `wz_ui`) was already in the window (file changed 2026-10-31 09:18) but not written up here; its version notes (2.4 / 2.5) are `Cần xác nhận lại`.

## Linked models (2026-10-31)
- **Drawing window** (`av_dan_trang_draw.read_plan`): doors / windows of links (boxes moved into the open model's coordinates), room names of links on the link level at the callout level's height, grids of links (one line per name, open model first; P5's two structure links both carry the grids). Before: only walls and columns came from links.
- **Location plan grid frame** (`av_dan_trang.grid_rect`): when the open model has no grids, the grids of the loaded links are used.
- P4 TẦNG 3, lift callout `TM2_ MẶT BẰNG THANG MÁY CĂN HỘ TẦNG 3-20`: 43 walls, 4 openings, 6 room names (EL6–EL11), 3 grids; 4.9 s (14 links read).
- Tested 2026-10-31 on FPT P4_A_Site_detached (the open model is only the site; every floor, apartment and structure model is a link, 26 link instances), TẦNG 3, dry runs / previews only, IronPython (button engine). A linked level counts as the open model's level when within **300 mm** in height (`LINK_LEVEL_TOL_MM`, `Cần xác nhận lại`).

## New in 2.3 (user request 2026-10-30, picked from Claude's suggestions 1-5)
- **Callouts that already have their sheet** (both windows): `core.placed_view_sheets(doc)` (every placed view → its sheet numbers, read once per window) + `core.done_sheets(placed, callout, suffixes)`: a callout is done when views named `<callout> - <view name>` (or `… (2)`; view names from section 1, plus `VỊ TRÍ`) sit on a sheet. Callout lists show "✓ on A.CD.…"; the table window's status line names the rows, **+ Add callouts on the active view** skips done ones (and says how many), **Create** asks once before making them again; the wizard shows it in the status line (step 2) and as a ⚠ in the step 4 summary. Matching by prefix only was too loose ("Loi thang 1" also caught the views of callouts "Loi thang 1 - HẦM 2 …"): fixed by checking the view names. On L4-L18: 8 of 354 callouts are done.
- **Presets** (both windows, header): **Preset** box + **Save as…** + **Delete**. `PresetStore` in the button script (config `presets` = {name: {key: value}}, `preset_current`); a preset keeps only `core.PRESET_KEYS` (views + ticks, templates, view types, count, scale, title block, crop line, viewport type, location plan / keyplan / mark settings, legends, schedules, layout, sections / elevations settings, same-for-all ticks, Lọc values, ISO switch / stage / folder), never sheet number, callout, levels, existing sheet or STT. Picking one writes its keys to the config and reopens the window (`choice = "reload"` / `reload`, handled by the window loop in `show_wizard`). Both windows have `settings_now()`; the wizard's remembered values are now `settings_now()` + the sheet's own choices.
- **Follow ISO settings in the table window** (section 2, same remembered keys as the wizard `wz_iso` / `wz_stage` / `wz_folder`): stage (usable stages only) + folder (suggested from the first row's callout name); when on, every row's number = the next free `<stage>.<NN>.<NN>` in row order (locked, follows moves / sorting / new rows), Lọc Giai Đoạn / Lọc Thư Mục the same for all (locked), Number down off; Create needs a folder. Template filtering by folder is only in the wizard.
- **Hand check list:** `03_CHECKLIST_kiem-tra-tay.md` (step 1, table look, done callouts, presets, ISO, preview drag, results on paper).
- **Colleague package:** `02_export/05_AV_Tools_DanTrangHoanThien_v2.3.zip` + `06_HUONG-DAN-CAI-DAT_INSTALL_v2.3.txt` (see below).
- Speed: done-check reads the viewports once when a window opens (instant on L4-L18); presets and ISO cost nothing at run time.
- Tests (saved model, read-only, stand-in config so the user's presets were never written, logs to file, active view checked unchanged, 0 caught errors): done-check counts / marks / row status / Create → No → nothing / add-active; ISO numbering ACD.11.00–02, locks on and off, after a move; preset save / list / keys / delete → No / wizard pick → reload; window rendered. Not yet: the hand checks in the checklist.

## New in 2.2 (user request 2026-10-30): step 1 blocks, Multi sheet window restyled
- **Step 1** of the step-by-step window: two blocks at the same level. **Single sheet** (with its two options underneath: One level / Several levels on one sheet) and **Multi sheet** (many sheets at once). Picking an option selects Single sheet; selecting Multi sheet greys the options and turns the blue button into **Open table window >** (Next and the step bar both open the table window). Remembered as `wz_batch` (saved by the script also on the table path); coming back from the table window opens on Single sheet.
- **Multi sheet (table) window** restyled to `references/03_tool-ui-direction.md` D3, controls and their names unchanged: white header with icon + "Dàn trang hoàn thiện · Multi sheet" + language combo (was two radio buttons: `cb_lang`), white rounded cards on a light grey page (`gb_sec1-3` are now card titles), "All sheets" row light blue (purple means schedule), white bottom bar with estimate / status, plain Cancel, one blue Create, and a **< Step by step** link (`back_wizard_click`) that reopens the step-by-step window (`show_wizard` loops). Window 1340 px wide.
- Tests (saved model, read-only, logged to file, active view checked unchanged): step 1 rendered in both states and in Vietnamese; option click, Multi sheet click, Single sheet click, Next with Multi sheet → `choice = "classic"`, remembered `wz_batch` restored; table window built, rendered EN / VI, icon shown, back link sets `back_wizard`; 0 caught errors. Not yet: a real click-through in Revit.

## New in 2.1 (user request 2026-10-29): existing sheets, keyplan as location, red mark
Sketched and agreed in chat first (mockup of step 3).
- **New sheet / Existing sheet** at the top of step 3. Existing: searchable sheet list (with Follow ISO on, the sheets of the chosen stage + folder first). What is already on it stays where it is (grey in the live panel and layout preview, can't be dragged); the new views and side column go in the **biggest free space** (`free_rect_mm`). Number, name, title block, parameters are never changed (rows hidden, "from the sheet · not changed"). Scale starts at the one most used by its views (editable). If the new views don't fit, **Create still runs** and the overlaps are named in the closing message (user's choice). Side items the sheet already has (location plan / keyplan, legend, schedule) are **greyed out with the reason** and skipped by the engine too.
- **Location: Floor plan copy | Keyplan.** Keyplan = a legend made by the **Keyplan** tool (list: ready keyplans of the callout's level first; old ones marked "(redraw)"). **Make keyplan…** opens the real Keyplan window (its own remembered choices, pyRevit section `Keyplan_config`); the keyplan is its own Ctrl+Z, then picked automatically.
- **Mark** (where this callout is): Red filled area (default for callouts named `CĂN HỘ …`) / Red outline (default otherwise) / None; Shape real outline / rectangle; Label (apartment code, e.g. `P5-04.01`, else the callout name). Fill type and line style in **More**, listed from the model, **really red ones first (by colour, not name** — "chỉ giới đường đỏ" is a planning boundary).
  - **Revit allows no filled region on a sheet** (checked 2026-10-29), so a filled mark gets **its own copy of the keyplan legend** for that sheet (`<keyplan> - <code>`, fill + label inside; user's choice). Copies are tagged (`copy_of`) and left out of the keyplan lists. Redrawing the original keyplan doesn't update copies.
  - Outline marks are drawn **on the sheet** over the shared keyplan (detail lines + text, red). A legend viewport has no transform in the API; the position comes from: box centre = legend outline centre, paper = model mm ÷ legend scale, minus the keyplan's saved origin (Keyplan v0.2).
  - Keyplans drawn before Keyplan v0.2 have no saved origin: "redraw it once"; DWG keyplans: no automatic mark (may not line up).
- **Live panel:** status as lines, not sentences (user): a line key under the sheet (┄ grey = already there, ━ blue / red / green / orange, ■ / □ mark, words on hover), ✓ / ✕ badge on the picture, two small bars (fit, keyplan mark; green / orange / red, words on hover); overlapping boxes drawn red.
- **Arial** in every NPV_Tool window (user).
- **Tests (FPT P5_A_L4-L18, dry runs, rolled back):**
  - Helpers (read only): sheet `A.CD.07.150` (3 views at 1:35) → free space 675 × 341 mm above them; free-space cases (empty, full, two blocks) correct.
  - Engine: keyplan `KEYPLAN TEST T7` (TẦNG 7, apartments) made → origin saved; callout `CĂN HỘ P5-04.01 …` placed on `A.CD.07.150`: existing views untouched, new plan in the free space, keyplan in the side column at 1:600. **Outline mark** 17.2 × 15.8 mm = the callout at 1:600 exactly, and Keyplan's own label "01" of that apartment falls inside it. **Filled mark** → copy `KEYPLAN TEST T7 - P5-04.01` with `AV_Hatch fill Đỏ` + label, placed instead; keyplan list still shows only the original.
  - Button path (window driven in code, Create): same result; closing message "Placed 2 views on the existing sheet …".
  - Regression: v2.0 harness (ISO, 3 levels, sections): unchanged, 0 caught.
  - Random actions with the new controls (sheet mode, sheet pick, location kind, keyplan, mark, shape, label, fill, line): 600 + 5,000, **0 bugs, 0 caught**, 4 complete jobs checked.
- **Test incident (2026-10-29):** Revit closed 3 times while the window was being built in a harness. Cause: in `build_panel` a loop variable `b` reused the name of the panel's own Border, so the panel was put inside its own status bar (a loop in the visual tree; WPF dies with no message). Fixed, rule added to `references/03_tool-ui-direction.md` D1. The first crash happened on an **unsaved** model; a keyplan legend made after the last save was lost. Harnesses now log each method to a file on disk.
- Not covered: real mouse use; **Make keyplan…** opening the real Keyplan window (needs a click in Revit); the XAML windows' Arial change (checked as text only).

## New in 2.0 (user request 2026-10-29): stable redesign of the step-by-step window
Designed with the user in chat sketches first; the direction is saved for all tools in `references/03_tool-ui-direction.md`. Engine (`av_dan_trang.run`) unchanged; only the window (`lib/av_dan_trang_wizard.py`) was rebuilt.
- **4 steps** (was 5): 1 Presentation (two large choice cards; link to the table window) → 2 Callout and levels → 3 Sheet → 4 Create. **Step bar** at the top: ✓ on done steps; click to jump back, or forward through every step's check.
- **Step 2:** views are **chips** (click on / off); names, types and templates are folded under *Names and templates*. Several levels: the likely levels (own, those with a callout named like this one, those ticked last time) in the list, **the rest folded** under "N more levels".
- **Step 3 (Sheet):** number, name (default: the callout name in capitals), title block · scale. **Sections and elevations are an option of this step** and **edited in place**: one row per view (kind, name, bottom level + mm, top level + mm, ✕ delete; elevation directions share the first row's limits); *Draw* / *Draw more …* opens the drawing window only for new ones. Bad mm turns the box red and blocks Next; top below bottom is reported with the row's name. **Side column** and **More** (viewport, crop border, Lọc GĐ / TM, STT) are **folded; open only when used last time**, saying so in orange.
- **Follow ISO settings** (switch on step 3, remembered): stage chips (`AC` / `AS` greyed: folders `[Chờ bổ sung]`), folder list per stage with a **suggestion from the callout name** (`Cần xác nhận lại` keywords: THANG MÁY / SẢNH THANG → 04, THANG BỘ → 05, CĂN HỘ → 11, VỆ SINH / WC → 12), always changeable. Locks: sheet number `<stage>.<NN>.<next free>` (from 00, 2 digits, 3 past 99), `Lọc Giai Đoạn Hồ Sơ`, `Lọc Thư Mục Sheet`. Templates of that stage are listed first (the folder's own first of all), not filtered out: a finishing sheet uses templates of other folders too (08 / 09 / 10). Name warnings only (capitals, accents, `Copy`), never for section / elevation names (drafter's choice). Rules from `lib/av_naming.py`, a mirror of `references/02_naming.md`.
- **Live sheet panel** (right, steps 2–4): the drawing area with every box (blue views, red sections / elevations, green location, orange legend, purple schedule), counts (levels, views, sections / elevations, new callouts), fit status (✓ green / ✕ red with what overlaps) and *Arrange layout …*. It uses the layout preview's measuring (shared lookups: `PreviewWindow(..., cache=)`), so it says what the preview would say.
- **Tests (FPT P5_A_L4-L18, dry runs, each checked to undo cleanly):**
  - Several levels (TẦNG 7 + new TẦNG 8 / 19) + 1 section + elevation (one direction deleted in place, section renamed A-A, limits changed): 1 sheet, 7 views. One level: 1 sheet, 5 views. ISO: folder 11 suggested from "CĂN HỘ", 04 picked → `ACD.04.00`, both Lọc filled and locked, AC ignored, 2 name warnings. Vietnamese, table window, Cancel: OK.
  - Wrong inputs, each stopped with its own message: one level only, no view, sections ticked but none drawn, section without a name, mm not a number, top below bottom, bad scale, no number, existing number, no name.
  - Random actions: 600 + 20,000 across every control (chips, folds, ISO, stages, folders, inline rows, drawing, preview, language, step bar, Create): 0 bugs. Two errors caught by the safety net were fixed: the live panel with a filter that hides every callout (level list of the previous callout); *Draw more* while a row's mm wasn't a number (now asks to fix it first).
- **Test incident (2026-10-29):** the first harness run let the button switch Revit to the new sheet; closing that view during the agent's undo broke the undo (the test sheet stayed in the model), and the later agent delete crashed Revit. The user removed the leftovers. Harness now blocks the view switch (asserted). Rules added to `03_tool-ui-direction.md` D1.
- Not covered: real mouse use; "group typical floors" from the sketch (not built); the template model (`MaDuAn_ARC_PhanKhu_Tang_`) for the ISO template order (checked in code only).

## New in 1.13 (user request 2026-10-28): step-by-step window + several levels on one sheet
- **The button now opens a step-by-step window** (`lib/av_dan_trang_wizard.py`, WPF in code), one sheet at a time (user's choice: stability first, speed later). Back / Next keep everything; each step checks its own input before Next; Create re-checks steps 2–4.
  1. **Presentation:** one level, or several levels on one sheet. A button opens the earlier **table window** (many sheets at once), unchanged.
  2. **Callout and views:** filter + callout list (plan / ceiling callouts); up to 6 view rows (tick, name, type, template; view type kept from the last run). Several levels: one line per level (low → high) with its callout: *this callout* / *existing: …* (an existing callout on that level; one named like this callout with the level swapped is picked first) / *new copy on: <plan>* (same crop; plans named `… - VỊ TRÍ` made by this tool are offered last). Levels without a floor plan are greyed out.
  3. **Sections / elevations (optional):** tick + Draw … (the v1.12 drawing window). Several levels: drawn on the lowest level's callout; set Top to the highest level to cut through all.
  4. **Sheet and layout:** number, name (default: the callout's name), title block, scale, viewport type, crop border, Lọc GĐ / Lọc TM / STT, location plan + template, one legend, one schedule, Preview / arrange layout …. A layout arranged before the views / levels / side column changed is dropped (automatic layout again) and you are told.
  5. **Check and create:** summary + **fit check** (the preview's measuring: "No overlaps" in green, or what overlaps / is outside in red with what to change).
- **Shared module:** input `levels` = `[{"callout_id"} | {"copy_from_id", "host_plan_id"}]`, low → high; every entry gets the recipe views, all on one sheet in the even grid (same crop size → the levels line up). Views named `<that level's callout> - <suffix>`. The first level's callout is used for the location plan and the drawn sections / elevations. The same level twice is refused (`e_level_twice`). Saved layout keys: level index × recipe rows + row. Single-level jobs are unchanged.
- Preview: `preview_views()` hook (one box per level × view, labelled `<level> · <view>`); saved layouts keep as many view slots as boxes.
- Every handler of the new window is wrapped (`safe`, `LAST_ERROR`), as in the drawing window.
- **Tests (FPT P5_A_L4-L18, dry runs, rolled back):**
  - *Engine:* 3 levels (TẦNG 7 own callout, TẦNG 8 / 19 new copies) × 2 views → 4 views placed in a grid (TRẦN skipped on TẦNG 8 / 19: no ceiling plan there, reported); one level unchanged; same level twice refused, 0 leftovers; + a section TẦNG 7 → TẦNG 20 +300 (882 mm at 1:50, correctly reported as too tall).
  - *Button harness* (full `script.py`, window driven from code): several levels with a section → 1 sheet, 5 views; one level; Vietnamese; table window opens; Cancel; 11 wrong inputs each stopped at the right step with its message; changed views drop the saved layout.
  - *Fit check:* 4 levels × 2 views at 1:50 → red (outside the area); 1:100 → green; 2 levels at 1:50 → green.
  - *Random actions:* 12,000 + 7,500 actions across all steps (incl. junk numbers, language switch, preview, drawing, Create): 0 bugs. Two errors caught by the safety net (no crash) were fixed: preview with no view ticked; summary with a level ticked that has no plan.
  - *Table window regression:* same result as v1.12 (7 views, sections / elevations placed).
- Not covered: real mouse use; existing callouts on other levels with a different crop size (they line up by crop centre only); several levels with a location plan (uses the first level's plan). The preview's sizes stay approximate: a hand-arranged layout can still be reported as overlapping after the run (grid bubbles larger than assumed).

## New in 1.12 (user request 2026-10-28): sections / elevations per sheet (e.g. lift lobbies)
- **Optional, per sheet, off by default.** New column "Sect./elev." in the sheet table: a tick + ✎. The first tick opens the **drawing window**; ✎ reopens it (shows "✎ n" = items drawn). Rows without the tick work exactly as before. Ticked with nothing drawn → Create is blocked with a message.
- **Drawing window** (`lib/av_dan_trang_draw.py`, WPF in code): a line drawing of the row's callout read from the model at 1.2 m above its level (walls from location line + width, columns, doors / windows, room names, grids; host + links; 0.4 s for a P5 apartment callout). Tools: **Section** (2 clicks, Shift = horizontal / vertical, ⇄ flips; looks to the LEFT of start → end, ▲ marks the looking side, faint box = depth) and **Elevation** (1 click, then tick ↑ → ↓ ←; letters A, B, C … in item order). Per item: name (sections, default 1-1, 2-2 …), depth (0 = to the callout's crop edge), **bottom = level + mm, top = level + mm** ("(callout's level)" / "(level above)" or any level; default −300 / +300 from the hand-made P5 sections, `Cần xác nhận lại`), or one set for all ("Same limits for all", off by default). For all drawn views of the sheet: section type (default `MatCatThangMay`), elevation type, templates (defaults `2.4 Mặt Cắt Chi tiết Thang Máy` / `2.4 Mặt Đứng Chi Tiết Thang Máy`), scale (0 = the sheet's). Settings remembered (`extra_settings`). Select tool + Delete / ✕ removes items; Escape / right click cancels a line.
- **Shared module:** input `extra_views` (format in `DEFAULTS`); `make_extras` inside `run`: `make_section` (`ViewSection.CreateSection`) and `make_elevations` (`ElevationMarker` on the callout, one view per direction), `extra_limits` (levels → heights), `set_vertical_extent` (crop across / up + far clip, "clip without line" when it was off). Names `<base>_MẶT CẮT 1-1`, `<base>_MẶT ĐỨNG A` (`SECTION_WORD`, `ELEVATION_WORD`; elevation word `Cần xác nhận lại`). On the sheet they get their own **band under the plan views** (`extra_band_mm`: fewest rows that fit), plans fill the rest; a band over 60 % of the area is reported. Template-set scales are reported for them too.
- **Limits are computed from the levels when the views are made.** Revit can't tie a section's crop to a level, so moving a level later doesn't move them.
- **Revit facts measured (2026-10-28, L4-L18, dry runs):** a section box built with BasisX = −d, BasisZ = (−d) × up = look and Z 0…depth looks along `look`, cuts on the drawn line and is not mirrored (the "obvious" BasisX = d box looks the other way). Elevation marker slots: 0 = W, 1 = N, 2 = E, 3 = S (`ELEV_INDEX`; every elevation is checked against the drawn direction, `n_extra_dir`). All section AND elevation templates report ViewType Elevation, so both template lists show all of them.
- **Layout preview shows them (user request 2026-10-28, after the first hand test "it worked"):** for the sheet you preview, every drawn view is a **red box** at its paper size (`extra_boxes()` in `av_dan_trang_preview.py`: section = drawn length × (top − bottom), elevation = the callout's crop across that direction × (top − bottom); scale = the chosen template's, else the drawing window's, else the sheet's). They start in the run's band under the plans and can be dragged like the others; "Save layout" stores them as `"extra:k"` in `layout["side"]` (k = the order the run makes them: items in order, an elevation's directions ↑ → ↓ ← as ticked). The run uses a saved position for each one (`n_extra_saved`); without saved positions it keeps the automatic band. The positions are the same for every sheet (by order), like the rest of the saved layout, and the run's overlap / outside check covers them. Test (dry run, harness): preview items 3 plans + 4 red boxes (section 92 × 38 mm at 1:100, elevations 205 × 77 mm at 1:50); 1-1 dragged to (120, 70) → placed at crop centre (161, 86) on the sheet = area corner + (120, 70) ✓; the others at their saved spots ✓.
- **View type per drawn view (user request 2026-10-28):** each item in the drawing window has a "View type" box: "(as set above)" = the section / elevation type set for all drawn views of the sheet, or any section type (for a section) / elevation type (for an elevation) of the model. Saved as the item's `view_type`; the run uses it, else the sheet-wide type; a name that no longer exists falls back to the first type of that kind and is reported (`n_extra_vtype_nf`). Test (dry run): 1-1 set to `Section - Chi Tiet Can Ho` → made with it; 2-2 on "(as set above)" → `MatCatThangMay`; elevations → `Building Elevation`. P5 L4-L18 has only ONE elevation type (`Building Elevation`, no interior elevation type): add one in Revit to choose it here.
- **Stability pass (user request 2026-10-28, "not confident in the stability"):**
  - *Hardening:* every drawn item is made inside its own `SubTransaction`, committed only when the whole item worked; any failure (even after the view or the elevation marker exists) rolls that item back completely, the others go on, the reason is reported. View names are cleaned (`clean_view_name`: `\ : { } [ ] | ; < > ? `` ~` → `-`). Elevations with no direction and unknown kinds are refused with a reason. All remaining window handlers are wrapped: drawing window `redraw` / `refresh` (16 handlers wrapped in all) and the layout preview (drag start / move / release, sheet switch, Automatic, Save, Cancel: 7). The time estimate now counts the drawn views (`SEC_PER_EXTRA` = 0.9 s, measured; `batch_risk(..., n_extra)`).
  - *Bad input (dry run, 10 drawn items on one sheet):* 9 views expected, 9 made; Revit gained exactly +3 sections, +6 elevations, +2 markers (= what is on the sheet, no leftovers); rejected with a plain reason: line < 300 mm, top not above bottom, unknown level, no direction, unknown kind; unknown view type falls back with a note; name `A:B{1}|<x>` → `A-B-1---x-`; elevation 100 m outside the crop and a 100 m deep section made without trouble.
  - *Failure halfway through an elevation* (forced on its 2nd direction): 0 elevation views and 0 markers left, sheet still made, reported.
  - *Level-copy row (⧉ TẦNG 8):* section runs TẦNG 8 −300 → TẦNG 9 +300 ✓.
  - *Random-action test of the drawing window* (`test_draw_monkey.py`, scratchpad): 600 + 2000 + 2000 random actions (tools, clicks in and outside the callout, Shift, flip, select, delete, directions, junk in depth / limit boxes, types, rename with forbidden characters, same-limits, clear, read result): **0 bugs, 0 errors even caught by the safety net**; the result reopens identically (16 and 35 items).
  - *Batch (one undo step, like the button):* 5 sheets on 5 callouts × (2 plans + 2 sections + 4 elevations) = 30 drawn views: all placed, +10 sections / +20 elevations / +5 markers (no leftovers), 8.2–9.2 s per sheet, Revit memory +36 MB.
  - *Regression:* button harness draw / preview / cancel / error scenarios ✅.
  - *Not covered by tests:* real mouse drags and key presses by hand (the tests call the same handlers directly); much larger batches than 5 sheets with drawn views; other models.
- **Crash (2026-10-28) and fix:** the first click on the tick closed Revit. Cause: `DoubleCollection([4, 2])` (a Python list) throws in IronPython ("Could not cast System.Double in System.Int32"), and an error inside a WPF handler of a window Revit is showing takes Revit down. Fixed with `_dc()` (adds the numbers one by one), and **every handler of the new part is wrapped**: drawing window handlers via `@safe` (error shown in red in its status line, traceback in `LAST_ERROR`), the row's tick / ✎ via `draw_extra_safe` / `extra_failed` (message, option switched off, traceback in the output window). Same pattern as the layout-preview fix of 2026-10-27.
- **Tests (dry runs, L4-L18, callout `CĂN HỘ P5-04.01 …_MẶT BẰNG NỘI THẤT`):** ✅ window builds and reads the plan (49 walls, 3 columns, 12 doors / windows, 4 rooms, 4 grids); ✅ 4 sections drawn N / S / W / E: each looks the drawn way, cut on the line, far side right (2000 mm depth kept), not mirrored; ✅ elevations A–D look N / E / S / W; ✅ limits TẦNG 7 −300 → TẦNG 8 +300; ✅ templates applied, 1:100 template scale reported; ✅ whole button driven from code: tick → draw 1 section + 1 elevation (3 directions) → "✎ 2", estimate 7 views → Create → 1 sheet with 3 plans + 4 drawn views; a forced handler error is caught; ✅ Cancel in the drawing window → tick off, nothing kept; ✅ forced error while reading the plan → message, tick off, model unchanged. **Not yet clicked by the user after the fix**; the band layout was only tried on a full apartment callout (too big for one A1 sheet with 7 views, reported), not yet on a real lift lobby callout.

## New in 1.11 (user request 2026-10-26): cleanup / optimization
- **Batch cache:** `run(doc, uidoc, inputs, cache=None)`; the button passes one dict for the whole run. Cached: view templates (`template_map`), title block, viewport type, crop line pattern, label text type, view types, legends, schedules, legend outlines, grid extent, dash pattern, and the location plan's fitted scale (key: crop size, crop on/off, template, column space; later sheets start there and still verify). Not cached: existing views / sheet numbers (they change during a batch). Agent runs without `cache` work as before.
- Helpers instead of copies: `set_view_type` (views + location plan), `crop_rect_model` (3 places), window `view_count(row)` (create, estimate, preview). Module notes rewritten for the current tool. No dead code was found (AST scan); files are about the same length.
- Measured (dry run, L4-L18, 3-sheet batches with location plan + legend + schedule, alternating): from the 2nd sheet on **7.4–7.6 s with the cache vs 8.0–8.1 s without (≈ −0.5 s, −7 %)**; lookups 0.13 → 0.07 s, location fit 1.14 → 0.68 s. The first sheet of a run is unchanged.
- Regression suite (validation, duplicates, fail halfway, Cancel, 30 / 80 sheets, progress Cancel, memory stop, side column + sorted rows) all OK.

## New in 1.10 (user request 2026-10-26): location plan view type
- Section 3: **View type** box for the location plan ("(same as its plan)" or a floor plan type, e.g. `MBvitrimc`); input `location_view_type`; set with `ChangeTypeId` right after the copy, before its template; a missing / refused type is reported. Remembered (`loc_vt`). No speed cost.
- Test (dry run, L4-L18): location plan made as `MBvitrimc` with template MatBangKeyPlan; EN / VI labels.

## New in 1.9 (user request 2026-10-26): resizable window
- The main window can be resized (min 700 × 420) and opens no taller / wider than the screen's work area. Everything above the bottom bar is in a ScrollViewer (`sv_main`); the bottom bar (estimate, status, Create / Cancel) is docked and always visible. The sheet list keeps its own 330 px scroll area.
- The preview canvas shrinks to fit the screen (`self.cw`: at most 1000 px, screen width − 60, (screen height − 230) × sheet aspect; at least 400).
- Test (rendered, nothing created): 31 sheet rows, 5 views, 4 legends + 4 schedules in a 1272 × 640 window → content 1019 px scrolls in a 532 px area, Create / Cancel visible, scrolled to the end shows section 3; on the 1920 × 1032 screen the preview canvas is 986 × 801.

## New in 1.8 (user request 2026-10-26): view type per view
- Each section 1 row has a **View type** box: "(same as the callout)" or one of the model's floor plan types (e.g. `Floor Plan_Chi Tiet Can Ho`, `Floor Plan_Working H`) / ceiling plan types (e.g. `Mat Bang Tran Can Ho`), following the row's plan type. Set with `ChangeTypeId` right after the copy is made, before the template; a missing / refused type is reported and the callout's type kept.
- Recipe rows are now [name, template, kind, view type] (dict key `view_type`); core helpers `list_view_family_types`, `view_family_type`.
- **Fixed (v1.7 bug):** the remembered view rows were read back in the wrong order (template ↔ type), so a saved template could be lost on the next start. Now saved and read in the recipe order; checked with a save → reopen round trip.
- Window 1230 → 1300 px; "Name" header shortened.
- Speed: changing the type costs nothing noticeable.
- Test (dry run, L4-L18): row 1 `Floor Plan_Chi Tiet Can Ho`, row 3 ceiling `Mat Bang Tran logia  can ho` → views made with those types; ceiling rows list only ceiling types; settings come back after reopening.

## New in 1.7 (user request 2026-10-26): any number of views, each with its plan type
- Section 1 rows are built in code (`ViewRow`): **#, plan type (Floor plan / Ceiling plan), name, view template (that type's templates), ✕**, and **+ Add view** (1 to 9 rows, `MAX_VIEWS`). Changing a row's type swaps its template list (a template is kept if the other type has it).
- Section 2 "Views" (per sheet and in the purple row) offers 1 … number of rows; each sheet gets the first N views. A new row is given to every sheet by default.
- Remembered as `view_rows` [[name, kind, template], …]; first start after updating reads the old `sfx1-4` / `tpl1-4` (row 3 = ceiling).
- Core unchanged: the recipe already took any number of rows with a kind ("plan" / "ceiling"); ceiling rows are new callouts on the level's ceiling plan, as before.
- Speed (rule from 2026-10-24): each extra view ≈ 1–1.5 s per sheet; space is the limit (about 4 views at 1:50 fill an A1; the run says when they don't fit and the preview shows it).
- Tests (dry run, L4-L18): 5 rows (3 ceiling) → sheet 1 with 5 views (2 floor + 3 ceiling plans, as chosen), sheet 2 with 2 views; "don't fit" note for 5 views at 1:50; add / remove / type swap / EN-VI; preview labels ceiling views; window rendered to an image.
- Not covered: a source callout that is itself on a ceiling plan with a row set to Floor plan (the copy stays a ceiling plan, as before). Cần xác nhận lại if needed. Tested end to end (the full button script in 17 + 13 scenarios, user hand checks, a stress test to 75 sheets). Before changing it, re-run the test harness described in "Testing" below.

## New in 1.6 (user request 2026-10-26): layout preview, drag to place, several legends / schedules
- **Preview / arrange layout…** (section 3) opens `lib/av_dan_trang_preview.py`: the title block's drawing area with one box per item of a sheet (views blue = crop + 10 mm + title band, location plan green, legends orange, schedules purple). Pick which sheet row to preview. **Drag** boxes (5 mm steps); overlaps and boxes outside the area turn red and are listed. **Save layout** = the same positions for every sheet; **Automatic layout** = back to the grid + side column, which adapts to each sheet. The main window says which one is in use. Read-only: sizes come from crop regions / scale, legend outlines and schedule tables (estimates checked on L4-L18: schedule C1 15 × 69 mm vs 19 × 63 mm real; legend 62 × 171 vs 69 × 178 incl. title).
- **More legends / schedules:** + next to the Legend and Schedule boxes adds another row (✕ removes it). Legends stack under the location plan, schedules from the bottom up. The same one chosen twice is placed once.
- Core: shared module functions `grid_layout_mm`, `side_layout_mm`, `column_width`, `location_model_rect`, `pick_location_scale`, `legend_size_mm`, `schedule_size_mm` (the preview and the run use the same maths). Inputs `legends`, `schedules` (lists; `legend` / `schedule` still work) and `layout` = {"views": [[x, y] crop centre per recipe row], "side": {"loc" / "legend:i" / "sched:i": [x, y] box centre}} in mm from the area's lower-left corner; items without a position use the automatic layout. With a saved layout, every sheet is checked with the real sizes: overlaps and items outside the area go to the closing message (`n_overlap`, `n_outside`).
- Window 1170 → 1230 px wide (the ▼ button was cut off).
- Speed (rule from 2026-10-24): preview opens in about 1 s; a saved layout costs nothing at run time; each extra legend / schedule ≈ 0.3–1 s per sheet.
- Tests (dry runs, L4-L18): window + preview built and rendered to an image; drag onto another view → overlap shown; save / reopen / Automatic layout; saved positions applied exactly (side items and view crop centres on the saved points, 0 nudged); a crowded layout → overlap + outside warnings; regression suite (validation, duplicates, fail halfway, Cancel, 30 / 80 sheets, progress Cancel, memory stop, 3 sheets with side column + 2 schedules after ▲ / Sort) all OK.
- Agent note: inside `run()`, `sum(<generator>)` / `all(<generator>)` raised "Sequence contains no elements" under IronPython; replaced by plain loops.
- Not checked by hand yet: dragging with the mouse in the real window (the test moved boxes from code).

## New in 1.5 (user request 2026-10-24): optimization
Profile of one sheet, 4 views, FPT P5_A_L4-L18 (dry runs): placing the 4 viewports 4.1 s (Revit drawing them; can't be scripted away), reading the 4 view outlines 1.5 s (needed for the layout), **re-reading every viewport's centre after placing 1.5 s**, the rest under 1 s.
- The re-check is gone (option `check_position`, off by default): `GetBoxCenter` makes Revit draw each view again, and it never moved a viewport in any test since v1.0. Checked with it on for 4 views, 3 views, side column and an other-level row: 0 moved. **One sheet: 8.2 s → 6.1 s (−25 %); with side column 14.4 s → 12.2 s.** Nothing else changes for the user.
- Finer timing marks in `timing_s` (view outlines, fit location, create view / side viewports, regenerate 3).
- Time estimate: `SEC_PER_SHEET` 3.7 → 6.0 s (measured on L4-L18), `SEC_PER_LOCATION` 9 s (with a heavy template; about 3 s with `AV_MatBangViTri`).
- Regression suite (window harness, dry run): validation, duplicate numbers, a row failing halfway (all undone), Cancel, 30 / 80-sheet warnings OK. Memory on the PC was down to 0.6–1.7 GB after a day of test runs, so the memory stop fired (correctly, nothing changed) and the side column + sorted rows scenario could not finish: **re-run after restarting Revit** (`02_regression_v14.py` idea: side column on, 3 rows, ▲, Sort, Number down, Create). Cần xác nhận lại.

## New in 1.4 (user request 2026-10-24): row order
- **▲ ▼ on every row** move it one place (its sheet number moves with it; click "Number down" afterwards to renumber).
- **Sort by callout (1, 2 … 10)** button: rows sorted by callout name with numbers compared as numbers (`natural_key`); a ⊕ level row stays right after its source callout, lowest level first; rows without a callout go last.
- The callout lists (and "+ Add callouts on the active view") now use the same order, so CĂN HỘ 2 comes before CĂN HỘ 10.
- Tested in the window (L4-L18 copy): moves, no-op at top / bottom, sort, EN / VI texts.

## New in 1.3 (user request 2026-10-24): side column
Window section 3, the same on every sheet. A column at the right of the drawing area (against the title panel), top to bottom: **location plan**, **legend**, **schedule**; the views' grid uses the rest of the area.
- **Location plan** (tick + view template + label text type): a plain copy (no detailing) of the plan the callout sits on (for "other level" rows: the new host plan), named `<callout> - VỊ TRÍ`. On it: the callout's crop as a red dashed rectangle (4 detail lines, element overrides: red + `Dash` pattern) and a text with a leader naming the callout (text towards the middle of the plan, red). Template "(none)" removes any template so the scale can be fitted.
  - Scale: the smallest of 1:100 … 1:5000 at which it fits the column width and at most 40 % of the area height (`location_max_h`), checked on the drawn outline. A template that sets the scale wins (noted).
  - If the plan has no crop, or a crop over 1.5 × the grid extent (seen: `HẦM 3 ComB`, 2.1 × 1.6 km), the copy is cropped to the grid lines + 3 % (crop border hidden).
- **Legend / schedule**: any legend view and any schedule (not revision / keynote schedules); Revit allows both on many sheets. Column width = 150 mm (`column_mm`) or the widest legend / schedule. The schedule sits at the bottom of the column; if it reaches the item above, the closing message says so.
- Same viewport type as the views for the location plan and the legend.
- Speed (dry runs on FPT P5_A_L4-L18): a sheet took 7.5–8 s without the side column, 14–17 s with it; most of the extra is Revit drawing the whole-floor location plan with its links (a template that hides links should be faster, Cần xác nhận lại). `SEC_PER_LOCATION` = 9 s is added to the time estimate, and the "long run" warning now also fires on time, not only on sheet count.
- Tests (dry runs, L4-L18, callout `CĂN HỘ P5-04.01 ĐIỂN HÌNH TẦNG 4-18 (2)`): location (template MatBangKeyPlan) + legend `Ghi chú MB chính` + schedule `C1` → location 1:750 at the top right (149 × 136 mm), legend below, schedule at the bottom, 4 views left; Vietnamese run with location only; other-level row on `HẦM 3 ComB` (recropped, 1:750); a tall schedule (`DIỆN TÍCH CĂN HỘ`, 467 mm) correctly reported as overlapping; unknown schedule name blocked in the window.
- Not checked yet: how it looks on paper (text size / leader shape at 1:750) — please check one sheet by hand.
- **Faster location plans (measured 2026-10-24, dry runs, L4-L18):** with MatBangKeyPlan the location plan added about +20 s per sheet; with a light template (same settings + Revit Links hidden + Coarse detail) about +9–11 s, same 1:750 scale. (Revit was slow that day: 28 s per sheet without a location plan, 8 s earlier; compare the rows, not the seconds.) Created in the working copy with the user's OK: view template **`AV_MatBangViTri`** = copy of MatBangKeyPlan, links hidden, Coarse. Pick it as the location template. Check once that nothing needed comes from a link (Cần xác nhận lại).

## New in 1.2 (user request 2026-10-24)
- **Viewport type picker** (section 1, under the crop border): one viewport type for every view the run places. Lists the model's viewport types (`list_viewport_types()`); "(Revit default)" = leave Revit's default type (`viewport_type` = ""). Starts on the last choice, else `AV-Title No Line` if the model has it. Dry run on FPT P5_A_L4-L18 (callout `AAA`): "No Title" → all 4 viewports "No Title"; "(Revit default)" → all 3 "Viewport 1" (the model's default); EN / VI switch keeps the choice.
- Not checked yet: types that show a title line (e.g. "Title w Line") with the grid layout; titles may sit close to the view below. `Cần xác nhận lại` on a real sheet.

## New in 1.1 (user request 2026-10-24)
- **English / Tiếng Việt switch** at the top of the window (remembered). All texts of the window, warnings, progress bar, closing message and output notes switch. Texts live in `lib/av_dan_trang_text.py` (`T(lang, key)`); `check_texts()` makes sure both languages take the same fill-ins.
- **Title block picker** (section 2). The drawing area is read from the title block family itself: the innermost full-height / full-width frame lines, with a full-height line inside the frame (the title panel) ending the area. Tested on FPT P5_Khung A1 (TKTC) and FPT P4_Khung A1 (40.6–735.2 × 16.1–576.3 mm), KeoDai (−306.4–735.2 mm) and khung ten A3 (22.4–413.7 × 5.6–288.7 mm). If none is found, the FPT P5 A1 area is used and the window and closing message say so (`Cần xác nhận lại`). This also fixes models where the family is called `FPT P5_Khung A1 TKTC` (L4-L18), which the old name match missed.
- **Crop border on sheet**: one line pattern for all new views ("(no change)", Solid, or any pattern of the model, imported `IMPORT-…` ones last; you can type to search). Set as an element override of the view's crop border element (found through the shared ID parameter), so only that view's drawing changes; it works with and without a view template.
- **Templates Revit adds by itself are removed when you chose "(none)"** (seen on new TRẦN callouts in L4-L18: the ceiling plan's default '4.4 Mặt Bằng Trần' forced 1:100). A template the copy inherits from your own callout is kept, as in v1.0. Both cases are reported.
- The closing message's "Please check" list now comes from the notes themselves (`important`), so it works in both languages.

## Package for colleagues (`02_export/`)
- `01_AV_Tools_DanTrangHoanThien_v1.1.zip`: `AV_Tools.extension` with **only** this tool (button + `lib/av_dan_trang.py` + `lib/av_dan_trang_text.py`; no AutoDim, backups or `__pycache__`) + the install note. Built 2026-10-24; the trimmed copy was checked to load and build its window on its own.
- `02_HUONG-DAN-CAI-DAT_INSTALL.txt`: the same install note (VI + EN): Revit 2024+, pyRevit; copy the folder to `%APPDATA%\pyRevit\Extensions`, pyRevit → Reload.
- After changing the tool, build a new numbered zip (don't overwrite this one).
- **`03_AV_Tools_DanTrangHoanThien_v1.6.zip`** (2026-10-26, 49 KB): the same layout plus `lib/av_dan_trang_preview.py`; 7 tool files + the install note, hashes checked against the source; the packaged copy was loaded on its own (window + preview built, version 1.6). **`04_HUONG-DAN-CAI-DAT_INSTALL_v1.6.txt`**: the v1.6 note (VI + EN): install / update over 1.1 ("Replace"), the three sections, the layout preview, the light location template tip, other projects, remove. Button tooltip (`bundle.yaml`) updated to v1.6.
- The folder `01_AV_Tools_DanTrangHoanThien_v1.1\` in `02_export` (an unzipped copy, not made by Claude) was left as it is.
- **`05_AV_Tools_DanTrangHoanThien_v2.3.zip`** (2026-10-30, 168 KB): tab `bundle.yaml` (title NPV_Tool), the button (bundle.yaml, icon.png, script.py, ui.xaml) and the 9 modules it imports (found by following the imports): `av_dan_trang`, `_text`, `_preview`, `_draw`, `_wizard`, `av_naming`, `av_keyplan`, `av_keyplan_wizard`, `av_callout_can_ho`; + the install note. Hashes checked against the source, no secrets found, the packaged copy loaded on its own (table window, wizard, Keyplan module, version 2.3). **`06_HUONG-DAN-CAI-DAT_INSTALL_v2.3.txt`**: the v2.3 note (VI + EN; tab NPV_Tool; Single / Multi sheet, presets, done callouts, speed tip, other projects, remove).

## Testing (how v1.0 was verified)
- Agent dry runs (`run_modify dry_run=true`) of the **whole button script**: exec `script.py` as a unicode string, patching `ShowDialog` → a driver function, and `forms.alert` / `SelectFromList` / `ProgressBar` / `script.exit` / `print_md` / `uidoc.ActiveView` / `save_config` → fakes. Drive the window from code (set `SelectedIndex`, `Text`, call `create_click`).
- Scenarios: 1 sheet; level copies + 3 views + template; validation; failure midway (rolls back, 0 leftovers); Cancel in the window; duplicate numbers; 3 / 30 / 80 sheets warnings; progress Cancel; memory safety stop.
- Test runs keep pyRevit config **in memory** under their own section ("Agent: <title>_config"), not the button's `DanTrangHoanThien_config`; earlier choices can carry over between scenarios in one run, so set every option a scenario depends on.

**Button:** pyRevit tab **NPV_Tool → Sheets → Dàn trang hoàn thiện** (tab called "AV Tools" before 2026-10-27; the colleague zips in `02_export` still show that old name). One window makes **many sheets at once** (one row per callout/sheet) and sets each sheet's Lọc Giai Đoạn Hồ Sơ, Lọc Thư Mục Sheet and STT, with "same for all" ticks. See `../11_pyrevit/README.md`.
Shared-module inputs added for this: `sheet_params` (`{name: text}` set on the new sheet) and `callout_id`. The parameter names are in `SHEET_PARAMS`.
**Same callout on other levels:** inputs `copy_from_id` + `host_plan_id` make a NEW callout first (same crop, type, scale and template as the original; named with the level swapped, e.g. `HẦM 2(1) - Callout 1`) on that floor plan, then run as usual. Tags/dimensions of the original are not copied (they belong to the other level). On levels without a ceiling plan (P5: everything above the basements) the TRẦN view is skipped with a note. Levels without any floor plan can't be used; the tool doesn't create plans.
**Logic:** one shared module, `../11_pyrevit/AV_Tools.extension/lib/av_dan_trang.py` (Python 2/3). `01_dan_trang_hoan_thien.py` here is the agent entry point (pyRevit agent, **CPython** engine) and only calls that module.
**Modifies the model:** creates views and ONE new sheet. It never deletes or edits existing views or sheets, and leaves the original callout untouched.

## What it does
For one callout, for each recipe row (3 or 4 views, picked with `count`):
1. Duplicates the callout **with detailing** (tags and dimensions come along).
2. Names it `<callout name> - <suffix>`. If the name is taken it adds " (2)" and reports it.
3. Applies the row's view template, if one is given. Otherwise it sets the view to `scale` (default 1:50) so you can assign your own template later.
   - **Ceiling rows** (kind `ceiling`, or a CeilingPlan template): a floor-plan callout can't become a ceiling view, so the script makes a new callout with the same crop on the ceiling plan of the same level. Tags and dimensions are not copied.
4. Creates one sheet and places all views in an **even grid centred in the drawing area**: 2 × 2 for 4 views; 2 + 1, or one row if they fit, for 3 views.
   - The layout is based on the **crop regions**, not on grid bubbles or section heads. Adding or changing a template later therefore doesn't move the drawings.
   - Room around each crop starts at `annot_mm`, then grows toward the real bubble reach wherever the sheet has space.

## Default recipe (`PRESET` in `lib/av_dan_trang.py`)
| # | Suffix | Template | Kind |
|---|---|---|---|
| 1 | TƯỜNG XÂY | none (add later) | plan |
| 2 | LÁT SÀN | none | plan |
| 3 | TRẦN | none | ceiling |
| 4 | CHI TIẾT (`Cần xác nhận lại`) | none | plan |

`count: 3` uses rows 1–3, `count: 4` all four. Pass your own `recipe` to name templates directly, e.g. `[["TƯỜNG XÂY", "AV_…", "plan"], …]`.

## Inputs (`inputs` dict)
| Key | Default | Notes |
|---|---|---|
| `sheet_number` | **required** | Must be a new number |
| `sheet_name` | callout name | |
| `count` | 0 (all rows) | 3 or 4 |
| `recipe` | `PRESET` | rows `[suffix, template or "", kind]`; kind `plan` / `ceiling` / "" (from template) |
| `scale` | 50 | For views whose scale isn't set by a template; 0 = keep the callout's |
| `callout` | "" | "" = selected callout, else the only callout on the active view. **Pass it by name** if you're not on the parent plan |
| `name_base` | callout name | First part of the new view names |
| `titleblock` | `FPT P5_Khung A1` | Family name, or `Family : Type` |
| `area_mm` | `[40.6, 16.1, 735.2, 576.3]` | Drawing area of FPT P5_Khung A1 (inner frame, left of the title panel), read from the family 2026-10-23. Other title blocks: `[Chờ bổ sung]` |
| `margin_mm` / `gap_mm` / `title_mm` / `annot_mm` | 10 / 15 / 12 / 10 | Margin, gap between views, title band, minimum room around each crop |
| `viewport_type` | `AV-Title No Line` | "" = Revit default; the button's picker sends the chosen type (v1.2) |
| `duplicate_mode` | `detailing` | `detailing`, `dependent`, `plain` |
| `rcp_parent` | "" | Ceiling plan to host ceiling callouts |

## Run
Dry run first, then the real run (agent policy "Ask" shows an approval in Revit):
```
run_modify(engine="cpython", dry_run=true,
  script='exec(open(r"E:\AI\.claude\skills\revit-tools\10_dan-trang-hoan-thien\01_dan_trang_hoan_thien.py", encoding="utf-8").read(), globals())',
  inputs={"callout": "...", "count": 4, "sheet_number": "...", "sheet_name": "..."})
```

## Batch size and crash-risk limits (stress test 2026-10-23)
Measured on P5 (Revit 2027, a PC with 32 GB RAM, about 4 GB free, Revit already about 6 GB), dry runs, 4 views per sheet:

| Batch | Time | Per sheet | Revit memory | Free RAM |
|---|---|---|---|---|
| 5 sheets / 20 views | 18 s | 3.5 s | +33 MB | steady |
| 25 sheets / 100 views | 88 s | 3.5 s | +14 MB | steady |
| 75 sheets / 300 views | 4.4 min | 3.5–3.7 s | +90 MB | steady |

Making views and sheets is light (about 1–2 MB per sheet). The real risks are low free RAM before you start (opening the new sheets later costs much more), very long frozen runs, and going past the tested size. Limits live in the shared module (`SEC_PER_SHEET`, `SOFT_SHEETS` = 25, `TESTED_SHEETS` = 75, `TESTED_VIEWS` = 300, `MIN_FREE_GB_WARN` = 3, `MIN_FREE_GB_STOP` = 1; `batch_risk()`):
- **In the window:** a live line "N sheets, M views, about X min, free memory" in grey (ok), orange (long run, or under 3 GB free) or red (beyond 75 sheets / 300 views, or memory would run out).
- **Before running:** orange or red asks "Continue anyway?" (No = nothing changes).
- **While running:** a progress bar with **Cancel** (undoes everything), plus a safety stop that undoes everything if free RAM falls below 1 GB.
- Not tested: more than 75 sheets in one run, and the cost of opening many new sheets afterwards. The level-copy time (`SEC_PER_LEVEL_COPY`) is an estimate (`Cần xác nhận lại`).

## Known behaviour
- A duplicated callout also shows its own callout bubble on the parent plan (Revit behaviour). Hide it in the parent view if you don't want it.
- Grid bubbles and section heads sit outside the crop, at a fixed distance on paper (P5 callout: about 46 mm at the sides, 38 mm top/bottom). Without a template that hides them, stacked views are tight: bubbles can reach past the frame, and viewport titles hang below the bubbles. The script reports this.
- Fit on A1 (FPT P5_Khung A1, area about 674 × 540 mm) for an ~12 × 11 m callout: 4 views fit at **1:50**, but not at 1:25 (one view at 1:25 is about 471 × 455 mm crop).
- Annotation crop offsets didn't change the measured view size in tests, so the layout ignores them.

## Test log
| Date | Model | Result |
|---|---|---|
| 2026-10-23 | FPT P5_A_B3-B1 (detached copy), `HẦM 3(1) - Callout 1`, recipe 15.1 / 15.2 / 15.3 (test only) | v1 (multi-sheet) dry run OK: 3 views, 3 sheets. Rolled back |
| 2026-10-23 | Same, 15.1 / 15.2 / 15.3 | v1 kept: sheets A.CD.2301, -2, -3. **User undid it in Revit** |
| 2026-10-23 | Same, v2 (one sheet), `count` 3 and 4, no templates, 1:50 | Dry runs OK: 2 × 2 grid (4 views) and 2 + 1 (3 views) |
| 2026-10-23 | Same, v2, `count` 4, sheet A.CD.2301 "CHI TIẾT HOÀN THIỆN HẦM 3" | **Kept** (approved in Revit): 4 views at 1:50 in a 2 × 2 grid, room 46 mm (sides) / 11 mm (top/bottom). X-grid bubbles still show until templates are added |
| 2026-10-23 | Logic moved to the shared `lib/av_dan_trang.py`; pyRevit button added | Dry runs: CPython 3 views OK; IronPython 4 views OK (the agent couldn't report back Vietnamese text on IronPython, which doesn't affect the button). Button loaded on the AV Tools tab. User clicked it: worked |
| 2026-10-23 | Button v2: one window (`ui.xaml`) instead of step-by-step prompts; input `callout_id` added | Window tested without showing it (IronPython): 18 callouts, templates listed, row 4 greys out for 3 views, warning for an existing sheet number, Create → 4 views (dry run, rolled back). User clicked it: worked, asked for many sheets |
| 2026-10-23 | Button v3: many sheets per run + sheet parameters + "same for all" | Window tested without showing it (IronPython): Number down A.CD.2401 → 2402 and STT 01 → 02; locked Lọc columns copied the shared value. Create → 2 sheets × 4 views in one transaction group, with all 3 parameters set (dry run, rolled back). User: worked |
| 2026-10-23 | Same callout on other levels (⧉ / ⊕ rows) | Shared module: HẦM 3(1) - Callout 1 → HẦM 2(1) and MẶT BẰNG HẦM 1(1) (default plans picked right), 4 views each, TRẦN on each level's ceiling plan. Window (IronPython, picker faked): 7 levels offered (17 without a floor plan left out), 2 ⊕ rows, Number down 2501 → 2503, no duplicates on a second ⧉. Create → 3 sheets × 4 views in about 12 s (dry run, rolled back). **Not yet clicked by the user** |
| 2026-10-23 | **Reliability pass**: the whole button script run with the window driven from code (pop-ups, picker and output captured), 6 scenarios | ✅ 1 sheet; ✅ HẦM 3 + ⊕ HẦM 2 + ⊕ TẦNG 1, 3 views, 1:25 template (3 sheets / 8 views, TRẦN skipped on TẦNG 1); ✅ missing number blocked per row; ✅ row 2 fails mid-batch → "Nothing was changed", 0 leftovers; ✅ Cancel; ✅ duplicate numbers blocked, row remove, last row kept. **Fixed:** (1) "scale comes from template" was never reported (checked before the regenerate); (2) important warnings (TRẦN skipped, don't fit, template scale, parameter not set) now also appear in the closing message, not only in the output window. Agent path (CPython) re-checked |
| 2026-10-23 | User hand checks (⧉ picker on top, same-for-all lock, sheet layout, one Ctrl+Z) | ✅ all passed (user) |
| 2026-10-23 | Stress test + crash-risk warnings | 5 / 25 / 75 sheets (see table above), no instability. Warning tests with the full button script (fake progress bar): ✅ 3 sheets grey and no pop-up; ✅ 30 sheets orange "long run", No → 0 made; ✅ 80 sheets red "beyond tested", No → 0 made; ✅ Cancel after 2 of 4 → nothing left; ✅ memory safety stop → nothing left; ✅ low-memory warning, Yes → runs |
| 2026-10-23 | **v1.0 optimization (safety and smoothness)** | Profile per sheet (4 views): reading the model 0.07 s, duplicate 0.1 s, `View.Outline` 0.65 s, `Viewport.Create` 0.5 s × 4 (Revit drawing the views with 5 links, can't be scripted away). Changes: each view measured once (cached); one regenerate for all viewports, then a check that nudges only views more than 0.1 mm off (landed within 0.4 mm, 0 nudges); Revit warnings collected instead of popping up mid-batch (IronPython / button only); worksharing check on the plan for a new callout; `finally` always rolls the batch back on any error; window caches sheet numbers and the memory reader (no model reads per keystroke); window errors shown as a message. Speed unchanged (about 3.5 s per sheet). Full suite (11 scenarios) + CPython agent path ✅ |
| 2026-10-23 | User hand checks of the warnings / progress bar | ✅ (user: "it work") |
| 2026-10-24 | **v1.1** on FPT P5_A_L4-L18 (callout `AAA`, dry runs) | ✅ texts EN/VI match; ✅ EN + `FPT P5_Khung A1 TKTC` + Dash: area found, 4 crop borders Dash; ✅ VI + khung ten A3 + Solid, 3 views, EN↔VI switch keeps selections, VI progress bar and closing message; ✅ unknown typed pattern blocked; ✅ VI + ⧉ level copy; ✅ Solid / Dash read back on the crop elements, all views 1:50 after removing Revit's automatic TRẦN template; regression ✅ validation, failure midway, Cancel, duplicates, 2 sheets, 30 / 80 warnings, progress Cancel, memory stop; ✅ CPython agent path (title block + area found). **Not yet clicked by the user; the dashed crop border on a printed sheet still needs a visual check** |
