# revit-tools: overview for a code review

Prepared 2026-11-13 for a second AI to review. The code and docs are in `02_ma-nguon.zip`, which sits next to this file.
Unless a line says otherwise, everything here comes from the files themselves: the READMEs, SKILL.md and the changelog.
Anything marked **Cần xác nhận lại** is uncertain and should be checked.

---

## 1. What this is

These are in-house Revit 2027 automation tools for an architecture office in Vietnam. The drawings are interior-finish sets:
lift cores, stairs, apartments and technical rooms. Plan and sheet names are in Vietnamese, e.g. "MẶT BẰNG TƯỜNG, SÀN" (wall + floor
plan) and "TRẦN" (ceiling).

| Item | Value |
|---|---|
| Revit | 2027 (2026 and 2021 also installed) |
| Runtime for buttons | pyRevit 7.0, **IronPython 2.7** (no f-strings; `json.dumps` needs `ensure_ascii=False` for Vietnamese text) |
| Runtime for Claude | pyRevit "agent host" (named pipe), IronPython 2.7 or CPython 3.12; `run_query` = read-only, `run_modify` with `dry_run` = rolled back |
| Older scripts | Dynamo 3.6 CPython 3 (folders 01, 06, 07, 08) |
| Units | Revit internal feet; all tool output in mm / m / m² (`FT = 304.8`) |
| Ribbon | tab **NPV_Tool** from `11_pyrevit/AV_Tools.extension` |
| Shared code | `11_pyrevit/AV_Tools.extension/lib/av_*.py` (about 45,000 lines) |

### House rules the code must follow (from SKILL.md and the user's rules)
- Work on **detached copies** only. Never save, sync with central or relinquish the original model.
- **Read-only by default.** Every change goes in one transaction or TransactionGroup, giving the user one Ctrl+Z per step, and is dry-run first.
- **Never delete the user's elements.** The only exception is replacing items the tool itself tagged (extensible storage `AV_Keyplan`, `AV_SheetLayout`).
- **Don't invent data.** Gaps are written as `[Chờ bổ sung]` (to be provided), `Tài liệu không đề cập` (source doesn't say) or `Cần xác nhận lại` (uncertain).
- Company items use the `AV_` prefix. Autodesk default types are flagged, never deleted.
- Windows: about 4 steps with Back / Next, chips and a live preview. Every handler is wrapped in `@safe`, which logs to `LAST_ERROR` and the status line.
  See `references/03_tool-ui-direction.md`.
- Never call `script.exit()` after a model change: pyRevit 7 rolls the command back on `SystemExit`.

---

## 2. Tool map

How the folders fit together. The numbers are folder numbers.

```
                      ┌──────────── 20 Setup check (read-only) ───────────┐
                      │                                                     │
Callout (core/stair/  │   13 Callout căn hộ (apartments)                    │
 technical rooms) ────┼──► 10 Dàn trang hoàn thiện (views + ONE sheet) ◄── 15 Keyplan (legend)
                      │          │
                      │          ▼
                      │   14 Hoàn thiện phòng (floor / ceiling finishes)
                      │          │
                      │          ▼
                      │   17 Auto annotate (dims via 12 AutoDim, tags, material legend)
                      │          │
                      │          ▼
                      │   18 Sắp xếp trang (re-layout sheet)
                      │
                      └──► 19 Dàn trang tự động = button + agent chaining all of the above
```

---

## 3. Each tool

Line counts are from 2026-11-13. "Button" means the pyRevit pushbutton in `AV Tools.tab/<panel>/<name>.pushbutton/script.py`.
"Agent" means the wrapper script Claude runs through the pyRevit agent.

### 01_template-extract
- `extract_template.py` (388 lines) is a read-only Dynamo extractor. It dumps a template's standards (types, text, dims, lines, templates) to JSON.
- The output folders `NN_<model>/` are run results, not code.

### 02_views-sheets, 03_families-types, 04_graphics, 05_data-export
- These are reference notes only: a README each, about 45 lines. They hold the company standard per topic and back `references/revit-standard.md`.

### 06_qa-check
- `check_standard.py` (Dynamo) and `check_standard_agent.py` (agent) are about 195 lines each.
- They are read-only checks of rules R1–R3: the `AV_` prefix, Arial width 0.80, and Autodesk defaults.
- Output: `report.csv`, `report.json` and `summary.txt` in `NN_<model>/`.

### 07_fixes
- `fix_text_width.py` (55 lines) sets AV_ text and dimension types to width 0.80.
- It modifies the model, so run it dry first.

### 08_room-finishes (older pipeline, superseded by 14)
- It recognises the room type from the furniture (`room_rules.py`) and builds finish floors and ceilings.
- Scripts: `01_classify_rooms` → `02_build_finishes` → `03_detect_spaces` → `04_mark_spaces` → `05_apply_corrections`. They share `finishes_common.py`.
- About 1,200 lines in total. Agent, CPython.

### 09_son-ke-vach: basement markings in Revit
- What it does: basement car-park markings (arrows, aisle paint, speed bumps, crosswalk bars), one level at a time.
- Steps:
  1. `01_export_geometry.py` (635 lines) reads the aisles from a linked DWG or from `AV.SKV` detail lines.
  2. `run-engine.ps1` runs the shared **parking-arrows** engine, which lives in another skill and is used unchanged.
  3. `02_place_markings.py` (482 lines) places the `AV_SKV_*` families and 2 mm paint floors.
  4. `03_check_view.py` and `04_plot_check.py` make a check view and a check picture.
- Supporting files: `skv_common.py` (474) and `skv_families.py` (263). The README (188 lines) is the guide.

### 10_dan-trang-hoan-thien: "Dàn trang hoàn thiện" (finish sheet maker), core of the chain
- **Lib:** `lib/av_dan_trang.py` (3,628 lines, VERSION "2.15", now with v2.16 additions). Texts are in `av_dan_trang_text.py` (822, EN/VI).
- **Window:** `av_dan_trang_wizard.py` (3,471). Preview: `av_dan_trang_preview.py` (644). Drawn sections: `av_dan_trang_draw.py` (1,180).
- **Button:** Sheets → Dàn trang hoàn thiện. **Agent:** `10_.../01_dan_trang_hoan_thien.py`.
- **What `run(doc, uidoc, inputs, cache)` does:**
  - It takes a callout and makes its "recipe" views: suffix, template, plan/ceiling, view type.
  - Ceiling rows get a new ceiling callout.
  - It places all views on **one new sheet** in a cell layout (v2.13), inside the title block's drawing area. The drawing area is read from the title block family's lines.
- **Options:**
  - **Location:** a location plan, or a keyplan legend with a "you are here" mark.
  - **Legends and schedules:** any number.
  - **Several levels on one sheet:** `levels` entries (typical floors, "TẦNG 4-19").
  - **Template copy:** `tpl_scale_copy` copies a scale-locking template at the sheet scale.
  - **Annotation margin:** `annot_margin_mm`.
  - **Drawn sections / elevations:** `extra_views`.
  - **Same-level rooms (v2.15, 2026-11-13):** `same_level` lets different callouts on the **same** level each take a row (technical rooms). The keyplan then marks every row's callout.
  - **Angled rooms (v2.16, 2026-11-13):** `square_angled` (default on) handles a callout whose crop *shape* is drawn at an angle. The sheet views are turned (crop element rotated, then the model-space crop shape set again) so the room sits square. The callout itself is never changed. The functions are `angled_turn` and `turn_view_square`.
- Docs: README (412), `03_CHECKLIST_kiem-tra-tay.md` (manual checklist), `04_huong-dan-dan-trang.md` (user guide).
- `02_export/` is an **old v1.1 export copy**. It is not used and is left out of the zip.

### Callout (lift cores, stairs, technical rooms)
- **Lib:** `lib/av_callout_core.py` (3,070). **Window:** `av_callout_wizard.py` (1,062). **Button:** Views → Callout. **Agent:** `19_.../02_callout_core.py`.
- It reads walls, stairs, lifts, rooms and doors from the host and its links, then proposes one callout per core or stair.
- `find_items_levels` tracks them across levels. A layout change between levels starts a new group.
- **Technical rooms (0.14–0.16)** are found by room name: fan, pump, electrical, oil, generator and others.
  - They are grouped by function.
  - The shaft next to fan, pump, oil-tank and generator rooms is taken in.
  - Rooms drawn at an angle get a **diagonal crop shape**, but the view is not turned.
  - These rules were learnt from the user's corrections on the G19 and P5 projects.
- `run()` makes the callouts.

### 13_callout-can-ho: apartment callouts
- **Lib:** `lib/av_callout_can_ho.py` (1,108). **Button:** Views → Callout căn hộ. **Agent:** `01_callout_can_ho.py`.
- It makes one callout per Area of a Rentable area plan. The boundary is simplified, only growing outward.
- Names come from the Comments parameter, e.g. `CĂN HỘ P5-04.01 ĐIỂN HÌNH TẦNG 4-18`.

### 14_hoan-thien-phong: room finishes
- **Lib:** `lib/av_room_finish.py` (3,970). **Button:** Annotate → Hoàn thiện phòng. **Agent:** `01_room_finish.py`.
- It finds rooms, and spaces without a Room from the walls (link walls counted while it runs), then builds finish floors and ceilings per room standard.
- Labels were taken out of the button on 2026-11-03. The label code is still in the lib.
- Key functions: `scan`, `run`, `finish_types`, `model_defaults`, `model_values`, `fit_height`.

### 15_keyplan
- **Lib:** `lib/av_keyplan.py` (2,495). **Window:** `av_keyplan_wizard.py` (1,464). **Button:** Views → Keyplan. **Agent:** `01_keyplan.py`.
- It makes keyplans as Legend views of 2D lines, from a model level, a link or a DWG.
- Gaps are closed by grow → join → erode, then simplified with Douglas-Peucker.
- Needs at least one existing legend view to copy, because the API can't create the first legend.

### 16_dien-tich-can-ho: apartment net area (thông thủy)
- **Lib:** `lib/av_dien_tich_can_ho.py` (2,101). **Window:** `av_dien_tich_wizard.py` (876). **Button:** Views → Diện tích căn hộ. **Agent:** `01_dien_tich_can_ho.py`.
- It builds Areas in its own scheme, `AV_DT THONG THUY`, from rooms, doors and finish floors.
- It is slow: about 6 minutes on P4.

### 12_autodim
- **Lib:** `lib/av_autodim.py` (3,875). **Button:** Annotate → AutoDim. **Agent:** `01_autodim.py`. Probes are in `00_api_probe.py`, `02_read_dims.py` and `03_compare.py`.
- It places dimensions in plan views: grids, exterior walls and openings, interior chains and rooms, in the host and in links.
- It works along `view.RightDirection` / `UpDirection`.

### 17_auto-annotate (+ Material legend)
- **Lib:** `lib/av_auto_annotate.py` (2,635). **Window:** `av_auto_annotate_wizard.py` (1,489). **Button:** Annotate → Auto annotate.
- **Material legend:** `av_finish_legend.py` (1,692), window `av_finish_legend_window.py` (533), button Annotate → Material legend.
- It runs dims (through AutoDim) and door, window, wall, floor and ceiling tags on a sheet's plans.
- **Presets:** `PRESET_ITEMS` per plan kind: `tuong_xay` (masonry), `tran` (ceiling), `lat_san` (floor tiling), `tuong_san` (wall + floor).
- **Entry point:** `run_views(doc, uidoc, cfg, view_ids, progress, per_view)`.
- README (651 lines) is the most detailed doc.

### 18_sap-xep-trang: sheet re-layout
- **Lib:** `lib/av_sap_xep_trang.py` (1,597). **Window:** `av_sap_xep_trang_wizard.py` (1,198). **Button:** Sheets → Sắp xếp trang. **Agent:** `01_sap_xep_trang.py`.
- It moves what is already on a sheet into a guillotine cell layout learnt from the user's sheet A-07.10.
- It never changes scales, leaves pinned items alone, and reports sheets that don't fit. It is read-only by default (`preview_only`).

### 19_dan-trang-tu-dong: "Dàn trang tự động" (the big button / chain)
- **Lib:** `lib/av_dan_trang_tu_dong.py` (1,052). **Window:** `av_dan_trang_tu_dong_wizard.py` (2,088). **Button:** Sheets → Dàn trang tự động.
- **Agent helpers:**
  - `01_read_setup.py`, `02_callout_core.py`, `04_find_views.py`: read-only.
  - `03_build_jobs.py` (438): preset + callout + levels → sheet jobs, read-only.
  - `05_test_button.py`: test harness.
- The Claude agent `dan-trang` is in `E:\AI\.claude\agents\dan-trang.md`. It is outside this skill folder and **not in the zip**.
- **Chain** (`run_chain` → `_chain` per group): 1 callout(s) → 2 keyplan → 3 Dàn trang sheets → 4 room finishes → 5 Auto annotate + material legend → 6 Sắp xếp trang.
  - Each step is a TransactionGroup, so the user gets one Ctrl+Z per step.
  - A failing step is rolled back and the chain stops.
- **Window v2 (2026-11-11):**
  - **Preset or Custom.**
  - **Preset:** kinds Thang máy (lift), Thang bộ (stair) and **Phòng kỹ thuật** (technical rooms, 2026-11-13). The levels are scanned by the Callout tool's `find_items_levels`. Existing callouts at the same spot are reused.
  - **Custom:** one level (the open plan). Pick a callout or draw a rectangle. Its own settings, no preset.
- **Window behaviour:**
  - A plan row with no view template **blocks the step until the user picks one**.
  - Room finishes are scanned automatically.
  - Phòng kỹ thuật rows are packed per level by `room_jobs`: biggest room first, height estimate, "(1/n)" sheet names, `same_level`.

### 20_setup-check
- **Lib:** `lib/av_setup_check.py` (305). **Button:** Sheets → Setup check. **Agent:** `01_setup_check.py`.
- It is read-only. It lists what the dàn trang tools need (presets, templates, keyplans, tag types, finish types, sheet parameters), marks each OK / to check / missing, and gives a fix for each problem.

### Shared small modules
- `av_naming.py` (122): sheet numbering, `next_sheet_number`, `gap_numbers`.

### references/
- `revit-standard.md`: rules R1–R5.
- `02_naming.md`: naming and ISO sheet numbering.
- `03_tool-ui-direction.md`: window design rules.
- `01_changelog.md`: dated plain-language log of every change. It is the best history of why things are the way they are.

---

## 4. Known issues and open points (from this session's tests, 2026-11-11 to 13)

1. **Fit estimate for technical rooms** (`room_jobs`) uses crop size + title + annotation margin (20 mm when the preset has none, **Cần xác nhận lại**). Very wide rooms still overlapped on 2 of 4 sheets on G19.
2. **Location plan of the THANG MÁY preset** (1:750) lands outside the drawing area. The preset also has the Autodesk "A1 metric" title block and no view templates. These are preset data problems, not code.
3. **Material legend** placed by Auto annotate *after* the layout can land outside the frame (P5 ZZ.TEST.01 / 02).
4. **Turned angled plans:** a ceiling template that shows grids makes the turned ceiling viewport much bigger, because the grids run at an angle and their bubbles go out to the corners.
5. **Ceiling height for auto finishes:** when the model has no ceiling with a known height, nothing is built unless the user types one (by design: no invented data).
6. **IronPython pitfalls already hit:**
   - non-ASCII text in `json.dumps` and in agent results (`ensure_ascii=False`, `repr(...).encode("ascii","backslashreplace")`);
   - `DB.ElementId(int)` is ambiguous in IronPython, so use the `eid()` helper;
   - in CPython agent runs, list comprehensions at the top level lose module globals, so use plain loops.
7. **Same-level guard:** `e_level_twice` is still enforced unless `same_level`. Checked on G19: lift sheets unchanged.
8. **Stray file** `lib/av_dan_trang_tu_dong_wizard.py.new` (an accidental copy). It is not loaded by pyRevit and is left out of the zip. The user decides whether to delete it.
9. **Untested in real use:** the Phòng kỹ thuật kind has only been tried in practice runs. The Advanced tab (per-plan tag types, name patterns) is not built.

---

## 5. What I'd like the reviewer to check

- **Transactions and rollback:** every model change is inside a Transaction / TransactionGroup, and failures roll back cleanly (`_step` in `av_dan_trang_tu_dong.py`, `run` in `av_dan_trang.py`).
- **No deletes** of user elements anywhere. Search for `doc.Delete`.
- **IronPython 2.7 compatibility** of everything under `lib/` (buttons): no f-strings, unicode handling, `json` with non-ASCII.
- **Unit conversions** (feet ↔ mm) and angle maths in `angled_turn` / `turn_view_square`.
- **The cell layout and fit logic** (`cell_pack`, `cell_plan` in `av_dan_trang.py`) and the new `room_jobs` packing.
- **Wizard state:** `STATE_KEYS` / `export_state` round trip, and caching keys (`_check_key`, `jobs_key`) that may go stale.
- **Duplicated logic** that could drift: `03_build_jobs.py` copies the preset → job mapping from the Dàn trang button.
- **Performance:** repeated FilteredElementCollector scans, and `titleblock_area` (opens the family) being called inside loops.

---

## 6. Zip contents (`02_ma-nguon.zip`)

**Included:**
- `SKILL.md` and `references/*.md`;
- every numbered folder's `*.md`, `*.py`, `*.lsp` and `*.ps1`;
- the whole `11_pyrevit/AV_Tools.extension` (`lib/` + every pushbutton `script.py` and `bundle.yaml`).

**Left out:**
- `_backup/`, `__pycache__/` and the stray `.new` file;
- the old `10_.../02_export/`;
- run-output folders named after models (`NN_<model>/`, e.g. `01_FPT P5_A_Tong`);
- `09_son-ke-vach/data` and `families` (binary or test data).

Note for the user: the code comments mention project names (FPT P5, G19, P4, SAPA hotel) and some room and level names from those models. There are no drawings, models or personal data in the zip. Check that you are fine sharing those project names.
