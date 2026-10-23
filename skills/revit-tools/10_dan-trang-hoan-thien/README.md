# 10 — Dàn trang hoàn thiện (finish-sheet layout)

> **Version 1.0, 2026-10-23: released.** Tested end to end (the full button script in 17 scenarios, user hand checks, a stress test to 75 sheets). Before changing it, re-run the test harness described in "Testing" below.

## Testing (how v1.0 was verified)
- Agent dry runs (`run_modify dry_run=true`) of the **whole button script**: exec `script.py` as a unicode string, patching `ShowDialog` → a driver function, and `forms.alert` / `SelectFromList` / `ProgressBar` / `script.exit` / `print_md` / `uidoc.ActiveView` / `save_config` → fakes. Drive the window from code (set `SelectedIndex`, `Text`, call `create_click`).
- Scenarios: 1 sheet; level copies + 3 views + template; validation; failure midway (rolls back, 0 leftovers); Cancel in the window; duplicate numbers; 3 / 30 / 80 sheets warnings; progress Cancel; memory safety stop.
- Test runs keep pyRevit config **in memory** under their own section ("Agent: <title>_config"), not the button's `DanTrangHoanThien_config`; earlier choices can carry over between scenarios in one run, so set every option a scenario depends on.

**Button:** pyRevit tab **AV Tools → Sheets → Dàn trang hoàn thiện**. One window makes **many sheets at once** (one row per callout/sheet) and sets each sheet's Lọc Giai Đoạn Hồ Sơ, Lọc Thư Mục Sheet and STT, with "same for all" ticks. See `../11_pyrevit/README.md`.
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
| `viewport_type` | `AV-Title No Line` | "" = Revit default |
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
