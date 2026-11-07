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

Between steps: `19_/04_find_views.py` (read-only) turns sheet numbers into view ids + plan kind (`tuong_xay` / `lat_san` / `tran` / `chi_tiet` / `vi_tri` / `other`), because the Dàn trang engine returns view names only.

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

## Open points
- `Cần xác nhận lại`: kind-from-name words; sheet names when the preset has no name pattern (`CHI TIẾT HOÀN THIỆN <callout>`); keyplan made per level vs one per building; which room standards apply to stairs / lobbies.
