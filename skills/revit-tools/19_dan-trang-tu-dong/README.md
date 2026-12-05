# 19 — Dàn trang tự động (one request → finished finish-sheet set)

> **v0.1, 2026-11-05.** Driven by the Claude agent **`dan-trang`** (`E:\AI\.claude\agents\dan-trang.md`), not a button.
> The agent asks once what to dàn trang, then chains the existing tools through the pyRevit agent.
> **Not yet run in Revit** (`Cần xác nhận lại` on everything below until the first real run).

## The chain (user's order, 2026-11-05)
| # | Step | Tool (unchanged) | Feeds the next step with |
|---|---|---|---|
| 0 | Read the setup (read-only) | `19_/01_read_setup.py` | presets, levels + height runs, callouts per kind, title blocks, keyplans, sheet numbers |
| 1a | Callouts if missing | `19_/02_callout_core.py` (core / stair), `13_callout-can-ho/01_callout_can_ho.py` (apartments) | `made[].view_id` → base callout |
| 1b | Sheet jobs (read-only) | `19_/03_build_jobs.py` | `jobs[]` (one per sheet), numbers, names |
| 1c | Keyplan if the preset uses one and none is ready | `15_keyplan/01_keyplan.py` | legend name → job `keyplan` |
| 1d | **Dàn trang** (one run per sheet) | `10_dan-trang-hoan-thien/01_dan_trang_hoan_thien.py` | `sheet_id` per sheet |
| 2 | **Room finishes** (floors / ceilings / skirting, no labels) | `14_hoan-thien-phong/01_room_finish.py` per LÁT SÀN / TRẦN view | — |
| 3 | **Dims + tags + material legend** | `17_auto-annotate/01_auto_annotate.py` per sheet × plan type | — |
| 4 | **QA check** (read-only) | `06_qa-check/check_standard_agent.py` | report folder |
| 5 | **Sắp xếp trang** (last: the dims make the viewports bigger) | `18_sap-xep-trang/01_sap_xep_trang.py` | fits / `short_mm` per sheet |

Not in the chain: **Diện tích căn hộ** (`16_`), taken out by the user on 2026-11-05. Its thông thủy area plan is not placed on the sheets and no later step reads it, so it only added time (~6 min per preview on P4). Run it on its own when needed.

Between steps: `19_/04_find_views.py` (read-only) turns sheet numbers into view ids + plan kind (`tuong_xay` / `lat_san` / `tuong_san` / `tran` / `chi_tiet` / `vi_tri` / `other`), because the Dàn trang engine returns view names only.

## Helper scripts (all CPython agent scripts; run with `exec(open(r"<file>", encoding="utf-8").read(), globals())`)
- `01_read_setup.py` (read-only). Inputs: `kind` apt / lift / stair / "", `preset`, `limit`. Callout kind is read from the name (`CĂN HỘ …` = apt; `THANG BỘ` / `ST01` = stair; `LÕI THANG` / `THANG MÁY` / `CỤM THANG` / `LT1` / `TM1` = lift; `Cần xác nhận lại` on other naming).
- `02_callout_core.py`. `find_only: true` = read-only list of cores / stairs on the parent plan's level; otherwise makes them (dry run first). Inputs = `av_callout_core.DEFAULTS` (`parent_id`, `kinds`, `margin_mm`, `scale`, `items` …).
- `03_build_jobs.py` (read-only). Inputs: `callout_id`, `preset`, `levels` ([from, to] range), `by_height` (True), `per_sheet` (auto / N), `first_number`, `code`, `mid`, `plan_type`, `views` (view names from the preset rows), `iso` (False = own numbers), `sheet_params`, `overrides` (e.g. `titleblock`, `keyplan`, `recipe`). Returns `jobs`, `sheets` (summary), `notes`, `ask` (what is missing → ask the user).
  - Same rules as the Dàn trang button: one plan per storey-height run (`height_groups`, label `TẦNG 4-19`), existing callouts named `callout_name_for_level` reused, else a copy on `default_host_plan` (or a new plan when the preset says "new"), levels per sheet by `levels_fit` (an estimate: the dry run is the real check), names by `pattern_sheet_name`, ISO numbers by `av_naming.next_sheet_number` + `gap_numbers`.
  - Sections / elevations (drawn by hand in the Dàn trang window) are not made.
- `04_find_views.py` (read-only). Inputs: `sheet_numbers` | `sheet_ids`.
- `05_test_button.py` (read-only, **IronPython**, `run_query`): harness + random actions for the button window (see "Button" below). Inputs: `callout`, `from`, `to`, `views`, `keyplan`, `iso`, `first_number`, `code`, `gd`, `tm`, `per_sheet`, `n`, `seed`, `log`, `plan_out`.

## Auto annotate items per plan type (from `lib/av_auto_annotate_wizard.py` `PRESET_ITEMS` + `conv`)
| `preset` | `dims` | `tags` | `grids` | `steps` |
|---|---|---|---|---|
| `tuong_xay` | exterior, interior, wall_openings, free_doors | doors, windows, walls | True | True |
| `tran` | exterior, ceiling_edges, lights | ceilings | True | True |
| `lat_san` | exterior | floors, spots, skirting, legend | True | False |
| `tuong_san` | exterior, interior, wall_openings, free_doors | doors, windows, walls, floors, spots, skirting, legend | True | True (`Cần xác nhận lại`) |

`tuong_san` (2026-11-11, user): MB **TƯỜNG, SÀN**, walls + floors on one plan, the Thang máy plan in place of TƯỜNG XÂY + LÁT SÀN. Found by the view suffix "TƯỜNG, SÀN" (or "TƯỜNG SÀN"); it gets floor finishes in Hoàn thiện phòng, both wall and floor items in Auto annotate, and counts as both a wall and a floor plan for the material legend. Thang máy sheets: TƯỜNG, SÀN + TRẦN.

Pass `sheet_id` + `preset` + these four keys. Thang bộ: no `tran` (stairs have no ceiling plan, guide 04 §5).

## Safety (from SKILL.md / the tools' READMEs)
- Saved, detached copy only; never save / sync / relinquish. One model, one Revit version open (else pass the pid).
- Every model step: dry run → report → (check mode) picture → real run. One undo step per tool run. `modified_count` should be 0.
- CPython engine (IronPython results can't carry Vietnamese / m²). Plain loops at the top level of snippets.
- `revit_busy` (a tool window or "Project Not Saved Recently" dialog) → ask the user to close it. Never switch the active view in a run. A failed rollback → stop, ask for a Revit restart.
- Restart Revit after ~30–50 agent runs or < 4 GB free RAM.

## Speed (estimates, to replace with measured times)
| Step | Known numbers |
|---|---|
| Dàn trang | 6–8 s per simple sheet on P5; **77 s per sheet on P4** (26 links); multi-level sheets up to 10 min |
| Hoàn thiện phòng | scan 0.3 s median per view; build 1–3 s per view (P5) |
| Auto annotate | ~16 s per view (P5 HẦM 1, spaces off) |
| Sắp xếp trang | 11–38 s per sheet Revit hasn't drawn yet, then ~1–4 s |
| Whole chain, one core over many levels | rough guess 20–40 min on P4, `Cần xác nhận lại` |

**Measured, first run (P5_A_Tong, LT01 HẦM 3–1, 3 sheets, 2026-11-06):** callouts 24 s · keyplan 53 s · Dàn trang 19 s per sheet dry, ~45 s per sheet real · Hoàn thiện phòng scan 27 s per view, build ~50–60 s per view · Auto annotate ~1–1.5 min per view (8–9.5 min for 6 views) · QA 8 s · Sắp xếp trang 1 min for 3 sheets. Whole chain with dry runs and the user's approvals: about 1 h 40 min (fixes included). Report: `01_FPT P5_A_Tong\report.md`.
A dry run before each step about doubles that step's time.

## Runs
Each run's report goes to a new `NN_<model>\report.md` in this folder (never overwritten).

## Button: Sheets → Dàn trang tự động (v0.1, 2026-11-06)
The same chain inside Revit, no Claude, no tokens. Sketch OK'd by the user 2026-11-06; one undo step per chain step (user choice).
- Window `11_pyrevit/.../lib/av_dan_trang_tu_dong_wizard.py` (IronPython, WPF in code, every handler `@safe`):
  1 kind (Thang máy / Thang bộ / Căn hộ), callout (or a new core / stair callout found on a plan; Căn hộ: existing callouts only), levels from–to, view chips (all preset rows, ticked as the preset);
  2 preset + check against the model (title block, view types, templates incl. a template forcing another scale, keyplan, legends; red blocks Next), chip "use the ones of my sheets" (title block + template / view type per plan kind from the user's sheets of the same kind), keyplan (as preset / none / an existing one / make new from host or a link), numbers and names (ISO on/off, first number, Lọc Giai Đoạn / Lọc Thư Mục with the model's values, code, levels per sheet), title block Yes/No ticks (all off until picked, user 2026-11-06) + author (pick the text parameter; nothing guessed);
  3 room finishes: "Find spaces" scans the existing callouts per level (`av_room_finish.scan`, rolled back), list + numbered map, tick + type + height (default = model's most used, capped at the storey). Spaces bigger than the callout crop start unticked;
  4 summary, time estimate, chips Auto annotate / Sắp xếp trang, QA greyed out.
- Chain `lib/av_dan_trang_tu_dong.py` `run_chain(doc, uidoc, plan, progress, dry)`: exec's `01_` / `03_` / `04_` unchanged; steps 1 callout (`av_callout_core.run`), 2 keyplan (`av_keyplan.run`), 3 Dàn trang per job (`av_dan_trang.run`) + title block values, 4 Hoàn thiện phòng (`scan` + `run(..., scan_result)`, `label: False`; ticked spaces matched to the new views by position: smallest space holding the point, never one much bigger than the ticked one), 5 Auto annotate (`run_views`, items from `PRESET_ITEMS` + `conv`; `legend_sheets` for sheets without a LÁT SÀN view), 6 Sắp xếp trang (preview, then the sheets that fit, `remove_old_lines` only on this run's new sheets).
- Not in the button: QA check (needs CPython). `Cần xác nhận lại`: rooms of levels without a callout yet are matched only at Create.

### Test log (P5_A_Tong saved copy, 2026-11-06)
- Harness `05_test_button.py` (IronPython agent query, window never shown, active view checked): scenario LT01 HẦM 3–1 + 400 + 300 random actions, **0 bugs, 0 caught errors**. Fixed on the way: element id overload, Next past step 4, keyplans re-read on every refresh, only ticked preset views offered.
- Dry runs (`run_modify` dry_run, everything undone), plan made by the window: callout LÕI THANG 1 HẦM 3 (2), TƯỜNG XÂY + TRẦN, own numbers A-04.04–06, code LT01, `02. HoSoTKCS` / `04. ChiTietThangMay`, keyplan KEYPLAN TẦNG HẦM, 1 level per sheet. **Result = the agent run's:** 3 sheets `MẶT BẰNG TƯỜNG, SÀN, TRẦN CỤM THANG LT01 HẦM 3/2/1` with the user's templates (CD.08.MBCTTMay_1/75, CD.08_MatBangTran_PhongKyThuat_1/75), keyplan, PCCC legend; 84–86 dims, door + ceiling tags, 3 material legends; all 3 sheets tidied; nothing deleted. Ceilings: 3 (the agent's 10 ceilings are already in the model, so those rooms were skipped). Dry run 1–2 also built a ceiling over the 4231 m² basement space around the core: fixed (default untick + matching rule), dry run 3 clean.
- Times (dry run 3, under the agent's line tracer, so slower than a click): Dàn trang 158 s (3 sheets), Hoàn thiện phòng 159 s (3 views), Auto annotate 508 s (6 views, ~85 s each), Sắp xếp trang 25 s; **total 14.7 min** (dry run 1: 8.7 min). Agent run: ~20 min of Revit work + ~1 h 20 min of approvals and questions.
- Every dry run modified 154 existing elements: 146 Path of Travel lines, group type `H2.DuongThoatNan1`, the keynote tracker (Revit recalculates escape paths when rooms / ceilings change). `Cần xác nhận lại` which step causes it; undone with the run.
- Not yet clicked by the user; not yet run for real.

## Button v2 (2026-11-11, UX agreed in chat)
Window steps: **1 Start** (Preset | Custom chips, kind, preset + check; Custom's first preset row = tool defaults) → **2 Where** → 3 Sheet (old step 2, preset combo moved to 1, only non-OK check rows) → 4 Room finishes (unchanged) → **5 Preview**.
- **Preset (Thang máy / Thang bộ):** levels from–to + "Find on these levels" = `av_callout_core.find_items_levels` (read only). One row per core / stair and level group (a layout change = new group = own sheets, user 2026-11-11), tick to keep. An existing callout of that kind on the group's lowest level overlapping ≥ `TRACK_SHARE` is reused (`reuse_id`), else a new callout at Create.
- **Custom has no preset** (user 2026-11-11): step 1 shows its own title block + plan rows (TƯỜNG, SÀN / TƯỜNG XÂY / LÁT SÀN / TRẦN: tick + view template), remembered as `c_tb` / `c_rows`. Sent as `no_preset: true` + `overrides` {titleblock, recipe, location / keyplan}; `03_build_jobs` then reads no preset at all. Keyplan: none / existing / new (mark = callout outline). No ISO numbering without a preset: type the first number. Every callout of the level is offered, also names without lift / stair words (`HẦM 1(1) - Callout 1`, G19).
- **Custom:** the open plan's level only; pick a callout of that level or **Draw rectangle** (window closes with `choice="draw"`, `script.py` runs `PickBox`, makes a new-callout item, reopens the window from `export_state()` without re-reading the model).
- Plan gets `groups: [{name, levels, callout_id | new_callout}]`; `run_chain` → `_chain_groups`: one `_chain` per group, a new keyplan only once, own numbers carry on with `next_number` (ISO numbers find the next free one by themselves). Preview numbers groups in sequence the same way.
- Test (P5_A_Tong, 2026-11-11): window harness (never shown) Preset THANG MÁY, HẦM 3–1: find 9.4 s, 6 groups (TM1 / TM2 × 3 basements, split by small wall / door differences), all reusing the user's callouts; steps 1–5 no error; Custom page lists the 6 callouts of the open level. Window opens in ~42 s (setup read, as v0.1). Dry run of 2 groups (sheets only): ACD.04.00 + ACD.04.01 in 102 s, rolled back.
- Found: preset `THANG MÁY` has title block `A1 metric : A1 metric`, not in P5 (Setup check should flag it: `Cần xác nhận lại` why it showed OK).
- Not yet: Advanced tab (per plan: tag types, name pattern, template / scale; room finishes "if it exists"), legends + schedules list, keyplan mark style, Save as preset, Draw rectangle tried by the user.

## Button v3 (2026-11-16, rebuilt to the agreed sketches)
User: "what happened to the visual we agreed on" → "rebuild, improve anything possible". The window now follows the three
chat sketches of 2026-11-11 (`dan_trang_custom_window_sketch`, `dan_trang_preset_window_sketch`, `dan_trang_advanced_tab_sketch`).
- **Steps:** 1 Start → 2 Settings (tabs Settings | Advanced) → 3 Preview → 4 Run (= Create). Back / Next keep everything.
- **1 Start:** Preset | Custom, kind (Preset: Thang máy / Thang bộ / Phòng kỹ thuật; Custom: + Căn hộ), preset + **Rename / Delete**
  (Delete asks twice), one-line setup check ("N items not in this model, pick them on Settings").
- **2 Settings:**
  1 What and where (Preset: levels + Find + the found groups; Custom: Select callout + **Pick in view** (window closes with
  `choice="pick"`, `script.py` `pick_callout` = `PickObject`, matched to the callout view by name) | Draw my own);
  missing view types / legends with a pick list each;
  2 Plans on the sheet = table tick · kind · view template · **scale column** (the template's own scale shown with "!" when it
  locks another scale) + **Copy templates at the sheet's scale** tick;
  3 Sheet = title block (red when the preset's isn't in the model) + **sheet scale**, keyplan (existing / new + name + from),
  sheet number (ISO chip or own), sheet name (Phòng kỹ thuật) or code in the name, **legends multi-pick**, **margin (mm)**
  (Custom default 42 = the user's P5 sheets), title block ticks, author;
  4 Steps after the sheet = chips Room finishes · Dims + tags · **Material legend** · Sắp xếp trang (+ ask when short).
  Buttons **Update preset** (asks twice) / **Save as new** (Preset) or **Save as preset** (Custom); "N changed from the preset".
- **Advanced tab:** per plan its **view type** and **Auto annotate items** (chips; the window's picks go to the run per plan kind);
  **Naming**: view-name pattern with blocks `{kind} {callout} {level}` + live example (empty = the tool's own names).
- **3 Preview:** groups, sheets (number, name, fit), the steps that will run, time estimate, notes; **Room finishes** in a folded box
  (the old step 4 inside it).
- Lib (`av_dan_trang_tu_dong.py`): `save_preset` / `delete_preset` / `rename_preset` (pyRevit config, the Dàn trang button's own
  store), `view_name_from`, `rename_sheet_views` (after the sheets, same step), `annotate_items(kind, stairs, items, legend)`;
  `run_chain` reads `legend_on`, `annot_items`, `name_pattern`, `room_name`.
- **Tests (TEST PROJECT, 2026-11-16, read only unless said):** harness of all 5 mode/kind combinations × 3 steps × both tabs,
  0 errors; 584 random clicks on Settings / Preview, 0 errors, active view unchanged; Preview drawn for Thang máy and Phòng kỹ
  thuật; practice run (undone) with a name pattern, picked annotate items and the legend chip off: views renamed
  "TƯỜNG, SÀN 150TH-T1 - … - Tầng 1", 8 dims, no material legend. Preset save / rename / delete not clicked in tests (they
  write your settings): **not yet tried**. Not yet clicked by the user.

### Fix 2026-11-17: double dims ("Only auto dims", user)
- Seen on P5 PHÒNG QUẠT THẢI 01 HẦM 2 - TƯỜNG, SÀN: 19 dims = 11 copied + 8 from Auto annotate. Dàn trang copies the callout
  *with detailing*; the room tool picked the user's older finish view (11 hand dims) as the source, so its dims came
  along and Auto annotate added a second set.
- Now: the chain notes which views exist before step 3. In step 5 (Dims + tags), the linear dims of the **new** views are
  removed before Auto annotate runs (found by owner view, so dims outside the crop go too). Spot elevations stay (Auto
  annotate skips spots already there). Views that existed before the run are never touched. Only when the Dims + tags
  step is on; off = the copied dims stay as before.
- Test (G19, undone): copy of TẦNG 3 Copy 1 → 11 copied dims → 0 → 7 from Auto annotate; the source kept its 11.
- Sheets made before the fix (P5 ZZ.TEST, G19 ZZ.10) still have both sets.

### Fixes 2026-11-17, user's G19 re-run of Thang máy HẦM 2-1 (ACD.04.00-03)
1. **Keyplan not used**: in Preset mode a picked keyplan only sent its name; the preset's location (a floor-plan copy)
   stayed, so the sheets got 'VỊ TRÍ' plans at 1:750. Now a picked / new keyplan sends location = keyplan + the
   preset's mark style.
2. **No material legend**: the legends 'GHI CHÚ - ACD.04.0x' of the earlier, deleted sheets were still in the model,
   and the legend maker skips a sheet whose legend name exists. Now a legend of that name placed on NO sheet is
   renamed '… (not on a sheet)' (kept, never deleted) and a new one is made (`av_finish_legend.set_aside_unplaced`,
   used by `make_legend` and `av_auto_annotate.legend_sheets`). One on a sheet is still left alone.
3. **No floor / ceiling tags**: G19 has NO floor, ceiling or material tag family (only a room tag); Auto annotate says
   "No floor tag type in the model". Model gap: load the tag families. Preview now warns in orange when the Dims + tags
   step is on and the floor / ceiling tag family is missing (`missing_tag_types`).
4. **No grouping of HẦM 2 + HẦM 1**: the callout tool starts a group per layout change, each group made its own
   sheets. Now `_merge_groups` (multi mode, not Phòng kỹ thuật, levels per sheet ≠ 1) makes the new callouts first
   (step 1), then joins one-level groups of the same core on neighbouring levels (names differing only by the level,
   in any order of the list); each level keeps its own callout and plans (`by_height` / `by_layout` off for the
   joined group) and the sheet maker fits as many levels per sheet as it can.
   Not yet: Preview still lists the sheets per group (the joining happens at Create).
- Test (G19, undone), 4 one-level groups given mixed order, KEYPLAN HẦM 1, all steps: 2 sheets instead of 4, each =
  4 plans (HẦM 2 + HẦM 1) + KEYPLAN HẦM 1 + GHI CHÚ legend; floors built; no floor / ceiling tags (no family).
  Lõi 2's plans came out 1:100, lõi 1's 1:150 (sheet maker's own choice, Cần xác nhận lại).

### Premade keyplan legends (2026-11-17, user: "there's no option for premade keyplan legend")
- The Keyplan list on Settings showed only legends made by the Keyplan tool. Now it lists them first, then the model's
  other legends (`av_dan_trang.premade_keyplans`: keyplan-like names first - KEYPLAN / KEY PLAN / ĐỊNH VỊ / VỊ TRÍ -
  then A-Z; Auto annotate's 'GHI CHÚ - <sheet>' copies left out), labelled "(your legend, no mark)": they are placed as
  they are, the mark over the callout needs a Keyplan-tool keyplan.
- Custom / Phòng kỹ thuật preselect only a Keyplan-tool keyplan or a keyplan-like name (never any legend), else "make new".
- 'Each sheet: its level's keyplan' also matches premade keyplan-like legends by the level in their name, last.
- Test (G19, undone; the model had no callouts, so a 10 x 10 m test callout on HẦM 1): list = KEYPLAN HẦM 1 (tool),
  Legend 1 (premade); a sheet with each: 2 plans + the keyplan placed.

### Caught up with Dàn trang hoàn thiện's 2026-11-17 changes
- **Trim grids to the border** (`trim_grids`): new tick on Settings under Copy templates; starts from the preset (off
  when it has none), sent as an override, kept by Update preset / Save as new. The sheet maker's "N grids cut 15 mm
  past the border" lines now show in step 3's report.
- **Each sheet: its level's keyplan** (`kp_by_level`): `03_build_jobs` gives each sheet the keyplan made for its own
  (lowest) level, by the Keyplan tool's level or the level name in the legend name, else the picked one (shared rule
  `av_dan_trang.keyplan_for_level`, same as the table window). Tick under the keyplan row (shown when a keyplan is
  used), on unless the preset says no. On G19 the ACD.04 HẦM 2 sheets had KEYPLAN HẦM 1.
- Already in: suggested levels at the top of Preview; the ceiling plan taking the floor plan's real border (inside the
  sheet maker); the table window's keyplan mark choice (`wz_mark`, read by `03_build_jobs`).
- Tests (G19, undone): rule with sample names (HẦM 2 → KEYPLAN HẦM 2; TẦNG 1 doesn't take TẦNG 12; no match → the
  picked one); G19 has no Keyplan-tool legends, so every sheet kept the picked one there. Window: both ticks, overrides,
  preset data. Chain lõi 1 HẦM 1 with trim on: 8 grids cut in each plan; with finishes + dims + tidy: 1 sheet, 10
  finishes, 35 dims, tidied.

### Fix 2026-11-17: room finishes missing (user: lifts HẦM 2 - HẦM 1 on G19, "doesn't auto add the finish floor")
- Seen on ACD.04.00-03: no floor built except 2 rooms on lõi 2 HẦM 1. Cause: step 4 built ONLY the window's picks,
  and the window scans one existing callout per level before Create. The HẦM 2 callouts were made at Create (no
  scan, no picks) and on HẦM 1 only one of the two cores was scanned (picks are kept per level).
- Now step 4 starts every TƯỜNG, SÀN / LÁT SÀN / TRẦN view from the automatic choice (as Phòng kỹ thuật): every room
  with no finish, not bigger than the crop, most-used type with a known height (else the typed height). The window's
  picks then change it: their type / height, and rooms ticked off (sent as "on": False) are left out.
- Test (G19, undone): lõi 1 HẦM 1, no picks, TC.05 / TC.06 → 5 floors + 5 ceilings; 2 lift shafts and 1 tiny gap left out.
- Still open: the window's Room finishes box shows one core per level (scan cached per level) and nothing for
  callouts made at Create; those get the automatic choice.

### Paper fit on Preview (2026-11-17, user: G19 ACD.04.00-03 "a lot of empty spaces")
- Measured: ACD.04.00-03 (A1 metric, 1:150, one level per sheet) - the plans cover ~4-6 % of the drawing area.
- `03_build_jobs` now gives every sheet `fit.used_pct` (plan crops / drawing area, at the scale the plans really get:
  a template that locks its scale wins unless copied at the sheet scale). When every sheet is under
  `PAPER_LOW_PCT` (25 %), it looks for the biggest drawing from `PAPER_SCALES` (1:50 / 75 / 100 / 150 / 200) at which
  every sheet still fits with the annotation margin (the preset's, else the 42 mm measured on P5) -> `paper`
  {scale, suggest_scale, used_pct, used_after, needs_tpl_copy} + a note.
- Window, Preview: each sheet's fit line ends "paper used N %"; under the list an orange line + **Use 1/xx**. The button
  sets the sheet scale (+ ticks Copy templates when a template locks its own scale) and works the sheets out again;
  nothing is made until Create. Multi (several callout groups): offered only when every group has a suggestion, at
  the largest number suggested (suits them all). Not for Phòng kỹ thuật (its sheets are decided at Create).
- Why before Create, not after: the scale is set when the views are made (step 3), dims and tags are placed for it
  (step 5), and Sắp xếp trang never changes scales or merges sheets.
- Test (G19, read only) with the ACD.04 settings (1:150, A1 metric, margin 42): Lõi thang 1 HẦM 1-2 8 % -> **1/75**
  (32 %, still one level per sheet); Lõi thang 2 9.5 % -> **1/100** (21 %, both levels on one sheet). With the Thang
  máy preset (1:50) nothing is offered (42-71 % used). Window: line, button (scale 75 + Copy templates), EN / VI.
- `Cần xác nhận lại`: the scales the company standard allows for finish plans; the 25 % threshold.
- Not covered: putting levels from different callout groups on one sheet (each group makes its own sheets; ACD.04
  had H1 / H2 on separate sheets this way).

## Open points
- `Cần xác nhận lại`: kind-from-name words; sheet names when the preset has no name pattern (`CHI TIẾT HOÀN THIỆN <callout>`); keyplan made per level vs one per building; which room standards apply to stairs / lobbies.
