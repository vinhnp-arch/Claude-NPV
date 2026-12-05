# 15 Keyplan

Makes keyplans as **Legend views drawn with plain 2D lines** (outline + grid lines with names), read from the model or from a DWG file. Keeps files light: no imported DWG, no model view to redraw. One legend can go on many sheets, like the office's existing `KEY …` legends (which hold imported DWGs today).

- **Shared logic:** `11_pyrevit/AV_Tools.extension/lib/av_keyplan.py` (Py 2/3, no UI). All inputs: `DEFAULTS` / `ROW_DEFAULTS` there.
- **Agent wrapper:** `01_keyplan.py` (CPython engine). `preview_only: true` = read only.
- **Button:** NPV_Tool → Views → **Keyplan** (`11_pyrevit/.../Views.panel/Keyplan.pushbutton`), window `lib/av_keyplan_wizard.py` (WPF in code, built to `references/03_tool-ui-direction.md`):
  1. **Keyplans:** one card per keyplan (basement / ground / apartment suggested by `guess_rows`: first source with walls on a level below 0 / near 0 / above, else Off), on / off, legend name, **Model | DWG** chip. Model: this model or a loaded link (short file name) + level (with wall count). DWG: file + Browse, unit, **Read layers** (temporary import, rolled back) → layer chips for outline and grids, grid names (numbered / from model grids / none). Unloaded links listed. + Add (max 6), ✕ remove.
  2. **Look:** chips Grid lines, Inner voids, Bubbles (top-left / both / bottom-right / none); gap 600–1500 (default 1000), simplify 100–800 (300), scale (auto fit or 1:200 … 1:2000); folded "Line and text styles" (outline, grid, bubble, text type, fit size), open with an orange border when changed last time.
  3. **Create:** summary per keyplan (size, corners, grids, scale, or "not previewed, about N s"), "if a legend with this name exists": new one (2) / redraw it (stays on its sheets), time estimate.
  - Live panel: preview of the highlighted keyplan (outline + dashed grids), info + notes, fit warning; **Preview / Preview all** (cached by `row_signature`; Create reuses the cache).
  - Remembers language, rows and look (JSON strings in the pyRevit config, `ensure_ascii=False`).
- **Modifies the model** (unless `preview_only`): new legend views + detail lines, circles and text notes, one TransactionGroup `AV Keyplan` (one Ctrl+Z). Existing elements are never changed. `update: true` redraws an existing legend of that name: only items the tool drew are replaced (tagged with the extensible-storage schema `AV_Keyplan`, GUID in `SCHEMA_GUID`; detail lines have **no Comments parameter**), so the legend keeps its places on sheets and anything the user added in it.

## Rows (usually 3: basement, ground, apartment)
| Key | Meaning |
|---|---|
| `name` | Legend name. Default suggestions `KEYPLAN TẦNG HẦM` / `KEYPLAN TẦNG 1` / `KEYPLAN TẦNG CĂN HỘ` (office naming for keyplans: Cần xác nhận lại) |
| `source` | `model` or `dwg` |
| `link`, `level` | model: `""` = this model, else part of a loaded link's name; level name in that document |
| `dwg_path`, `outline_layers`, `grid_layers`, `dwg_unit` | dwg: file on disk; default outline layers `A-WALL`, `A-COLUMN`, grid layer `A-AXIS` (office CAD standard); unit `mm` |
| `grid_names` | dwg: `auto` (1, 2, 3 … left → right; A, B, C … bottom → top), `model` (named after model grids at the same place), `none`. DWG texts can't be read through the API (Cần xác nhận lại) |

## More detail (user request 2026-10-29)
Per keyplan card, chips under **More detail** (model source):
- **Apartments:** each Area of the chosen area plan on that level (default: the plan with the fewest placed areas, since P5's 48-area plans hold a copy 96 m away). Areas whose centre is outside the building outline are left out and reported. Outline = the area boundary (simplified 100 mm), style `apt_style` (`A-line2`). Label at the area's point: **Number** = tail of the Comments code (`P5-(04-18).03` → `03`, else the area Number), Code, Name or none.
- **Lifts & stairs:** lift shafts = plan box of every family whose name holds THANGMAY / LIFT / ELEVATOR (spaces, `_`, `-` and accents ignored) on or passing the level, drawn as box + X (`lift_cross`); stairs = convex hull of runs + landings (`GetFootprintBoundary`; box if that fails). Style `core_style` (`A-line1`).
- **Lobbies:** the floor left after the apartments (outline minus apartments grown by 50 mm), then **Around lifts & stairs** (default) = only the part within `lobby_reach_mm` (3000) of a lift / stair box, or **Whole common area** (corridors and façade strips included). Pieces ≥ 3 m² that hold a lift or stair are kept. Drawn as a **filled region** (`lobby_fill`, any type in the model; default none) or as an outline (`lobby_style`). Needs the apartments' area plan and at least one lift or stair.
- DWG source: **Detail from** layer chips (after Read layers): those layers' lines drawn as they are (`detail_style`).
- Tried and dropped: lobbies by "shrink 1.2 m then grow back" (removes corridors) made blobs that spilled into apartments; the reach box is clipped to the common area, so it can't.

## How the outline is made
1. **Pieces:** model = walls of the level (location line thickened by wall width + 2 × gap, stretched past both ends), floors ≥ 1 m² (outer edge grown by gap), columns (box + gap); links mapped by their transform. DWG = every segment of the outline layers thickened to 2 × gap. The DWG is imported into a temporary drafting view (only those layers) and the import is **rolled back** after reading: nothing stays in the model.
2. **Join:** balanced-tree solid union (`BooleanOperationsUtils`); pieces that won't join are left out and reported.
3. **Shrink back by gap** (closes gaps narrower than about 2 × gap): solid erosion = the shape minus bands of 2 × gap along every edge and small octagons at every corner, with 3 retries. A plain edge offset was tried first: it crossed itself once edges were shorter than 2 × gap and left the outline gap mm too big.
4. **Keep** outer outlines ≥ `min_part_m2`; inner voids only with `voids: true` (off by default: on P5 the lift core showed up as a void) and when the level has floors (DWG: never, rooms would look like voids).
5. **Simplify:** Douglas-Peucker, `tol_mm` 300.
6. **Grids:** host + loaded links (one per name; grids up to 1.5 m outside the outline count), extended `grid_ext_mm` (paper) past the outline; bubble (circle, `bubble_mm` on paper) + name at the top / left end (`bubbles`).
7. **Legend:** copy of the emptiest existing legend (the API can't make a blank one; a project without any legend gets a message), copied items cleared (never elements without a category: deleting one deleted the legend in a test), renamed, scale = `scale` or the smallest of 1:100 … 1:5000 that fits `fit_w_mm` × `fit_h_mm` (150 × 120). Geometry centred on the legend origin.

Styles: outline `A-line1` (as in the existing KEY legends), grids `AV.Nét Trục Định Vị.W1`, text `AV_Text 2.5mm_Arial 0.8` (R2 width 0.80); a missing style / type falls back and is reported.

## v0.2 (2026-10-29): the legend remembers where its drawing sits
- After drawing, the legend VIEW gets the same `AV_Keyplan` entity with `tag` = JSON `{"origin": [x, y] model mm drawn at the legend's (0, 0), "source", "link", "level", "v", "copy_of"}` (`set_origin`). `keyplan_info(doc, view)` reads it (read only, never makes the schema): `None` = not a keyplan, `{"ready": False}` = drawn before v0.2 (redraw once), else ready.
- Used by **Dàn trang hoàn thiện v2.1** to put a "you are here" mark over the keyplan on a sheet, and to make per-sheet copies with a filled mark (`copy_of` = original name; copies are left out of keyplan lists).
- Window font: Arial (user 2026-10-29).
- Checked: entity write / read in IronPython and CPython; dry run made `KEYPLAN TEST T7` with origin (48632.5, 160681.8) mm, ready.

## Test log
**2026-10-29, FPT P5_A_L4-L18, TẦNG 7** (typical apartment floor; 1,193 walls, 164 finish floors ≥ 1 m², no structural slabs in this file):
- Preview (read only): 1 outline, 65.0 × 55.9 m, 79 corners, **3.2 s** (union 2.2 s), auto scale 1:600, 20 grids (X1–X10, Y1–Y10). Shape checked against `SƠ ĐỒ VỊ TRÍ CĂN HỘ P5-04.01 …` (H shape, neck and wings match).
- Gap: 600 mm left a notch at a corridor end; 1,000 mm closes it (now the default); 1,500 mm adds bumps. With the solid erosion the left edge sits at the same place for 600 / 1,000 / 1,500 (x ≈ 16,118 mm).
- Dry run (rolled back): legend `KEYPLAN TẦNG CĂN HỘ` 1:600, 79 outline lines (`A-line1`), 20 grid lines, 20 bubbles + names; 145 elements added (incl. Revit's own view parts and one unplaced Viewport element that every new view gets), **0 modified, 0 deleted**, 4.8 s.

**2026-10-29, button + window (IronPython, same model):**
- Harness (window built in code, never shown, rendered to PNG per step; active view checked unchanged): step 1 suggested only the apartment row (TẦNG 7; this file has nothing else, the L1-L3 link is unloaded and listed); preview 65.0 × 55.9 m, 79 corners, 20 grids, 1:600; steps 2 / 3, EN ↔ VI switch on step 3; a DWG row with a missing file blocks Next; 0 caught errors.
- Random-action test (24 action types, never shown, previews left out): 6 runs, **27,000 actions, 0 caught, 0 uncaught**, 52 valid Creates.
- Create path exactly as the button does it (dry run, rolled back): legend made in 1.8 s with the cached preview (139 items); **update** first replaced the texts but kept the lines (258 items, bug: detail lines have no Comments) → fixed with the extensible-storage tag: now 139 → 139 tool items, a user's own line in the legend kept, same legend id; a third run without update made `… (2)`. 0 modified / 0 deleted existing elements.
- Link source: `FPT P5_S_L4-18` TẦNG 4 (18 core walls) lands inside the host outline (transform OK); an unloaded link gives "not loaded; load it in Manage Links first".
- pyRevit reloaded: NPV_Tool → Views shows Callout căn hộ + **Keyplan**.
- Not yet tested: **DWG source** (needs a user DWG), a basement / ground model, the button clicked by the user.

**2026-10-29, more detail (TẦNG 7):**
- Preview (CPython): 24 apartments labelled 01–24 + 12A from area plan `TẦNG 7` (Rentable, 24), 9 lift shafts, 2 stairs, 2 lobbies (one per core); details +0.4 s (3.5 s in all). Checked on a plot against the plan.
- Bug found: the area plan was looked up by name only and picked the **floor plan** also called `TẦNG 7` → 0 apartments; now area plans only.
- Dry run (IronPython, as the button): legend with 645 detail lines, 20 arcs, 44 texts (20 grid + 24 apartment), 2 filled regions (`AV_Hatch Xám`), all 711 tagged; redraw → 711 again, same legend; 0 modified. **11.4 s under IronPython** (3.5 s CPython; the solid joins are slower there).
- Harness with all three chips on: 0 caught; random-action test with the new controls (detail chips, lobby mode, fill, reach, area plan): 3 × 5,000 actions, 0 caught, 0 uncaught.

**2026-10-29, cleaner outlines (user: "too many lines, the outer shapes janky"):** Douglas-Peucker cut jogs into diagonals. Now `squarify()`: main direction found (length-weighted, any rotation); if ≥ 85 % of the edges follow it, jogs / notches shallower than `square_tol_mm` (outline 1200, apartments `apt_square_tol_mm` 800) are filled outward (the `av_callout_can_ho` simplifier), then `shave_bumps()` cuts stubs / fins narrower than half that. Other shapes keep Douglas-Peucker. P5 TẦNG 7: outline 79 → 20 corners, apartments 645 → 142 corners in all; size unchanged 65.0 × 55.9 m. Trade-off: the stepped façade of the middle wing becomes one straight wall (up to ~1.2 m outside the apartments); lower `square_tol_mm` to keep such steps. Setting `square: false` = old behaviour.

**2026-11-06, all linked files + basement detail (user: basement keyplan was one bare shape, no inner walls):** model test on `FPT P5_A_Tong` (federated: A + S per zone, P5_A_L4-L18 linked 15× stacked).
- Source **All linked models** (`link: "*"`, default for new rows): every loaded file whose level sits within 300 mm (host height) of the chosen level; `levels_all()` merges levels by height, names from this model, and skips link levels with no walls / floors (else the 15 stacked tower links add phantom "TẦNG 1"s). HẦM 3 reads `P5_A_B3-B1` + `P5_S_B3-B1` (180 walls, 32 slabs, 84 columns); the outline is still 80.4 × 67.9 m: the basement really fills the site.
- New chips: **Inner walls** (centre lines of walls ≥ 60 mm, collinear pieces from A and S merged, gaps kept, walls on the outline skipped; style `wall_style` `A-Wall`), **Ramps** (Ramp elements + sloped floors ≥ 15 m² rising ≥ 1.5 m with the low end within 1.5 m of the level; P5 car ramps are floors on the level they rise TO), **Columns** (boxes, duplicates dropped; `column_style` `A-Column`). **Outline of** level chips: dashed outline (`overlay_style` `AV.Nét Khuất.W1`) of other levels from all files; basement rows suggest TẦNG 1 + lifts & stairs.
- HẦM 3: 145 wall lines, 83 columns, 1 ramp (105 m², right side), 7 lifts, 3 stairs; preview 5.5 s without other-level outlines. Dry run (IronPython, as the button) with TẦNG 1 outline: 658 items, all tagged, 0 modified, **45.7 s** (the TẦNG 1 outline, site paving included, is most of it; `Cần xác nhận lại` whether to speed it up).
- Window: step 1 rendered with the basement preview; 2 × 3,000 random actions incl. the new chips, other-level outlines, all-files source: 0 caught, 0 uncaught.

**2026-11-13, v0.3 sheet marks + one line per grid (user):** grids closer than one bubble width on paper (5 mm x scale) and parallel are drawn once; the first (host) keeps its name, the others are listed in the notes. G19 at 1:600: 35 grids -> 15 (note: real grids under ~3 m apart also merge at that scale; `Cần xác nhận lại` if that is wanted). Button on a sheet -> 'Mark this sheet's callouts': red box (pen weight 8) per plan / callout viewport over the keyplan legend on the same sheet, label on a leader, floor + ceiling views of one room share one box; re-run replaces the tagged marks. Needs a keyplan made by v0.2+ from the model (DWG keyplans are skipped with a note). G19 ZZ.10.03: dry run 2 rooms -> 8 lines + 2 texts, rolled back.

**2026-11-13, walls through the level (user: G19 HẦM 1 keyplan 'not really correct', no outer edge):** walls were taken only by base level; G19 S retaining walls (35) and 6 host walls start at HẦM 2. `_wall_on()`: based on the level OR the bounding box crosses the cut height (level + 1200 mm, `CUT_MM`), used by the outline and inner walls. G19 HẦM 1 preview (all links): outline 71.3 x 48.3 m (4 corners), 115 wall lines, 54 columns, 8 lifts, 2 stairs, 2 ramps (left strip, `Cần xác nhận lại`), 4.2 s.

**2026-11-13, v0.4 source 'Plan view' (user: 'the keyplan should look like this, minimum detail, I've edited VG of a view'; no stair fills):** Revit's 2D CustomExporter returns every line the view draws (host + links, VG and crop respected, dash patterns already split into pieces, fills / pattern lines off, annotations off). No file is written. `merge_segments` cleans and joins them; they are drawn as detail lines (`detail_style`), then the model grids are added (thinned). G19 view 'HẦM 1 Copy 2': 5,809 raw -> 2,218 lines, 71.3 x 48.3 m, read 4 s; legend dry run 2,269 items, 11 s, rolled back. Sheet marks work (the legend stores its model origin as before).

**2026-11-13, many sheets + 'marks disappear right after' (user):** could not reproduce through the agent (commit 'Committed', no failure messages; the sheet is owned by the current user). Now every mark run: failure preprocessor writes Revit's messages to the notes and dismisses warnings, the commit status is checked (`mk_not_saved`), and the new ids are counted after the commit (`mk_gone`) - the next report names the cause. `mark_sheets(doc, sheets)`: one transaction, SubTransaction per sheet, a failing sheet is skipped and listed. Button on a sheet / with sheets selected in the Project Browser: this sheet | N selected sheets | pick sheets (`forms.select_sheets`) | window. G19 ZZ.10.01-05 dry run: 5 / 5 sheets, 8 boxes, 0 Revit messages, re-run replaced 10 + 5 items.

**2026-11-13, cause of 'marks disappear after the OK window':** the button ended with `script.exit()` after marking; pyRevit reports that as a cancelled command and Revit undoes the command's transactions. The mark branch now just ends (flag `MARKED`), the window part lives in `open_window()`. Rule for every NPV_Tool button: never call `script.exit()` / `exitscript=True` after the model was changed.
