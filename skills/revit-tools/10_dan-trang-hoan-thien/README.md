# 10 — Dàn trang hoàn thiện (finish-sheet layout)

> **Version 1.13, 2026-10-28** (v1.0 released 2026-10-23, v1.1–v1.5 2026-10-24, v1.6–v1.10 2026-10-26, v1.12–v1.13 2026-10-28).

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
