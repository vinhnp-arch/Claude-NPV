# 13 — Callout căn hộ (apartment callouts from a Rentable area plan)

> **Version 1.1, 2026-10-24.** Tested with dry runs on FPT P5_A_L4-L18 (TẦNG 7: 24 apartments; TẦNG 3: 18; TẦNG 7 Comb T4: 48 areas, 24 off the building) and with the button script driven from code. v1.0 was clicked by the user (callouts off the building, fixed in 1.1); v1.1 not clicked yet.

**Button:** pyRevit tab **NPV_Tool → Views → Callout căn hộ**.
**Logic:** one shared module, `../11_pyrevit/AV_Tools.extension/lib/av_callout_can_ho.py` (Python 2/3). `01_callout_can_ho.py` here is the agent entry point (pyRevit agent, CPython or IronPython) and only calls that module.
**Modifies the model:** it adds callout views on the chosen floor plan. It never edits or deletes existing views or areas. Everything happens in one TransactionGroup "AV Callout căn hộ" (one Ctrl+Z).

## What it does
For every ticked apartment (Area) visible in the chosen area plan, it:
1. **Reads the rentable boundary.** It takes the outer loop; inner loops such as shafts are ignored, and arcs are tessellated.
2. **Simplifies it to fewer corners, only growing outward**, so the whole apartment always stays inside:
   - Slanted edges are squared off through their outer corner.
   - **Steps** (a short edge between two parallel edges) are removed by pushing the inner side out.
   - **Notches** (a narrow inward U, e.g. a wall slot or column bite) are filled.
   - **Bumps** (a narrow outward U) are kept, because removing them would cut the apartment. Shallow bumps disappear anyway: their short sides are steps.
   - It always removes the shortest edge first, as long as it is shorter than the **tolerance** (default 600 mm). If the outline still has more than **max corners** (default 10), the tolerance grows ×1.5, up to 2000 mm.
   - Finally, edges are snapped exactly horizontal or vertical. This removes the sub-mm wobble of area boundaries; without it, Revit warned "Line in Sketch is slightly off axis".
   - Safety check: the result must contain every point of the original boundary and must not cross itself. Otherwise the crop is the bounding rectangle, and the report says why.
3. **Offset**: 0 / 50 / 100 / 150 / 200 mm, outward (user request). Other values are refused.
4. **Makes the callout** on the chosen floor plan (`ViewSection.CreateCallout` on the outline's box), then sets the crop shape (`SetCropShape`, after `IsCropRegionShapeValid`). If Revit refuses the shape, the crop stays a rectangle and this is reported.
5. **Sets** the name, the view type (default `Floor Plan_Chi Tiet Can Ho`), the scale (default 1:65, like the hand-made views) and an optional view template (default none).

Sheets: use **Dàn trang hoàn thiện** afterwards ("+ Add callouts on the active view" on the parent plan).

## Names (fixed office format, from the hand-made P5 views; `Cần xác nhận lại`)
| Comments of the area | Callout name |
|---|---|
| `P5-(04-18).01` | `CĂN HỘ P5-04.01 ĐIỂN HÌNH TẦNG 4-18` |
| `CH-04` (no floor range) | `CĂN HỘ CH-04 <level name>`, e.g. `CĂN HỘ CH-04 TẦNG 3` |
| empty | `CĂN HỘ <Number> <Name> <level name>` (unticked by default) |

- A name that is already taken gets ` (2)`, ` (3)`, … and a note.
- The format is in `callout_name()`.

## Inputs (`inputs` dict, see `DEFAULTS` in the lib)
| Key | Default | Notes |
|---|---|---|
| `area_plan` / `area_plan_id` | active view | Must be an area plan |
| `parent` / `parent_id` | suggested | Floor plan on the same level. Suggestion: the plan that already hosts most `…Can Ho` callouts, else a name with `ĐỊNH VỊ CĂN HỘ`, else the first by name |
| `area_ids` | [] | [] = every placed area with a code in Comments |
| `view_type` | `Floor Plan_Chi Tiet Can Ho` | Falls back to the first floor plan type (noted) |
| `scale` | 65 | 0 = keep the type's |
| `template` | "" | Floor plan template name |
| `tol_mm` / `max_corners` / `max_tol_mm` | 600 / 10 / 2000 | Simplification |
| `offset_mm` | 0 | 0, 50, 100, 150 or 200 |
| `lang` | en | en / vi for notes and errors |

## Run (agent)
```
run_modify(engine="cpython", dry_run=true,
  script='exec(open(r"E:\AI\.claude\skills\revit-tools\13_callout-can-ho\01_callout_can_ho.py", encoding="utf-8").read(), globals())',
  inputs={"area_plan": "TẦNG 7", "offset_mm": 0})
```

## Tuning (TẦNG 7 vs the 21 hand-made `CĂN HỘ P5-04.xx … NỘI THẤT` crops)
| Tolerance / max corners | Same corners as hand | Fewer | More |
|---|---|---|---|
| **600 / 10 (default)** | **16** | 0 | 5 |
| 600 / 6 | 17 | 3 | 1 |
| 800 / 10 | 15 | 3 | 3 |
| 1000 / 10 | 13 | 7 | 1 |
| 1500 / 10 | 11 | 10 | 0 |

- The default never ends up with fewer corners than the hand crop, so it never fills more than you would by hand. Where it has more corners (.03, .07, .10, .12, .21), it keeps real steps of about 1 m.
- The hand crops sit about 200–500 mm outside the boundary on each side, so offset 200 is the nearest choice.
- Check picture (scratchpad, not kept): blue = boundary, red = callout outline; every apartment is fully covered.

## Test log
| Date | Model | Result |
|---|---|---|
| 2026-10-24 | Offline (plain Python): box with notch + step, L with jog, deep bump, chamfer, clockwise with jitter, offsets 0 / 200 | ✅ All contained. Notch / step / chamfer → 4 corners, L → 6, deep bump kept (8). Offset grows each side by exactly 200 mm. Names OK for range codes, `CH-` codes, no code; unique names ` (2)`, ` (3)` |
| 2026-10-24 | FPT P5_A_L4-L18, area plan TẦNG 7, CPython dry run, offset 0 | ✅ 24 callouts on `MẶT BẰNG ĐỊNH VỊ CĂN HỘ TẦNG 4-18` (parent suggested correctly): 15 shaped, 9 rectangles. Corners in Revit = computed, 1:65, all real callouts. 3 "slightly off axis" warnings, **fixed** with axis snapping |
| 2026-10-24 | Same, offset 200 | ✅ 24 made, no warnings, every crop exactly 200 mm out on all 4 sides (one side 199) and containing the whole boundary |
| 2026-10-24 | IronPython lib run: TẦNG 3 (offset 100, VI), rerun, errors | ✅ TẦNG 3: 18 made (`CĂN HỘ CH-01 TẦNG 3` …), parent `MB T3` (first by name; no apartment callouts there). Rerun → ` (2)` names + note. An area of another plan → skipped "not in this area plan". Offset 75, unknown plan, parent on another level → clear errors, nothing made |
| 2026-10-24 | Button harness (whole `script.py`, window driven from code, IronPython) | ✅ Opens on the active area plan (TẦNG 3 So lieu, 18/18 ticked); EN ↔ VI; switch to TẦNG 7 → right parent, 24 ticked; None → Create blocked; bad tolerance blocked; offset 200 → 24 made, closing message "15 shaped, 9 rectangles"; output report. Cancel → nothing changed. Button loaded on AV Tools → Views after reload |
| 2026-10-24 | **User click** on a 48-area plan, parent `Mặt bằng tầng 4-18 Copy 3` | ❌ 48 callouts: 24 right, 24 (` (2)`) 96 m north of the building over empty space → fixed in v1.1 (see above) |
| 2026-10-24 | v1.1 dry runs: `TẦNG 7 Comb T4` (CPython) + button harness (IronPython) | ✅ 24 made, all inside Y 132–188 m; 24 skipped "away from the building". Flags: TẦNG 7 24 on / 0 off; DO DT TANG ĐH 24 / 24; TẦNG 3 So lieu all unknown (walls in a link) → still ticked. Window: 24 of 48 ticked, the copies labelled and unticked, status line explains |

## Apartments away from the building (v1.1, 2026-10-24)
User report after the first real click: "the callout shape is ok, but it's nowhere near the actual apartment".
- **Cause:** the P5 area plans `TẦNG 7 Comb T4 / Comb T5-18 / Comb T4 Tu PCCC / DO DT TANG ĐH / … END` hold 48 areas: the 24 real apartments (Y 130–190 m, where all 1193 walls of the level are) **plus a copy of the same 24 drawn 96 m north** (Y 230–290 m, empty). v1.0 made a callout for both, so half of them showed nothing. The plain `TẦNG 7` area plan has only the 24 real ones.
- **Fix:** `on_building()` counts host-model walls inside each apartment's box at its level (0.5–1.5 m above the level). With fewer than 3 walls, the apartment is "away from the building". Such apartments are unticked in the window, labelled `[away from the building, no walls]`, and skipped by default with a reason. If you tick one yourself, it is still made, with a note.
- If the host model has no walls at that level (walls only in a link, e.g. TẦNG 3 here), the check can't tell. Those apartments behave as before (ticked).
- Areas have no bounding box in Revit (`get_BoundingBox(None)` = None), so the check uses the boundary outline.
- **The v1.0 callouts you made by clicking** (pairs `CĂN HỘ …` + `CĂN HỘ … (2)` on `Mặt bằng tầng 4-18 Copy 3`) are still in the model; undo that run (Ctrl+Z) or remove them yourself. The tool never deletes views.

## Known behaviour / open points
- Areas belong to a level + scheme. Several area plans on one level (e.g. `TẦNG 7 Comb …`) can show more areas (48 on TẦNG 7): the tool uses the areas **visible in the chosen plan**.
- New callouts show their bubble on the parent plan (Revit behaviour).
- Not checked yet: how a view template with "crop" settings interacts with the shaped crop. `Cần xác nhận lại`.
