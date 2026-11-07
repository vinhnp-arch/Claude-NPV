# 12 — AutoDim (automatic dimensions in a plan view)

Button **NPV_Tool → Annotate → AutoDim** (Revit 2027, pyRevit IronPython).
**Modifies the model:** adds linear dimensions to the **chosen plan views** (the open plan, or several views, see below). The whole run is one undo step (Ctrl+Z). It never edits or deletes existing elements.

## Linked models: room mode (2026-10-31)
- Room mode without selected rooms now also takes the **rooms of the visible linked models** on the view's level (`_linked_rooms`); a linked room whose point lies inside a room of the open model is left out (no double strings). Grids, walls, columns and openings already came from links.
- P4: the open model has 52 rooms of its own, none in the lift callout `TM2_ … TẦNG 3-20`; the L3 link has 6 there. Dry run: 3 room widths made, the others "already dimensioned" or "no bounding wall on one side" (lift shafts).
- Tested 2026-10-31 on FPT P4_A_Site_detached (the open model is only the site; every floor, apartment and structure model is a link, 26 link instances), TẦNG 3, dry runs / previews only, IronPython (button engine). A linked level counts as the open model's level when within **300 mm** in height (`LINK_LEVEL_TOL_MM`, `Cần xác nhận lại`).

## Which views (section 1 of the window, added 2026-10-24)
| Choice | Views dimensioned | When it's available |
|---|---|---|
| **This view** | the open plan | the open view is a floor / ceiling / structural / area plan |
| **Selected viewports on the sheet** | the plan views of the viewports selected on the open sheet; **all** its viewports when none is selected | the open view is a sheet with at least one plan view on it |
| **From a list** (button *Choose…*) | ticked **sheets** (= all their plan views) and / or single **plan views** (two groups in pyRevit's list, with search). The ticked views are remembered for this model | always (also from a section, 3D view…) |

- Several views: each view uses **its own scale and crop**; offsets stay in paper mm. Same settings for all.
- **Only Grids, Outer walls + openings and Rooms** run on several views (Rooms = every room on each view's level). *Interior walls along a line* and *Selected elements* need clicks in the open view, so they only work with **This view** (greyed out otherwise; their ticks are kept).
- Legends, drafting views, sections… on the sheet are skipped and listed. A view that fails is listed and the others go on.
- Progress bar; **Cancel = undo everything**. More than 20 views → "Continue?" first. One Ctrl+Z removes the whole batch.
- Output window: one block per view (strings, skipped, notes), then *Views not dimensioned*.
- Engine: `views_on_sheet()`, `view_choices()`, `run_views(doc, uidoc, inputs, view_ids, progress)` (wraps `run()` per view with `view_id`; `use_selection` off for views that aren't the open one). Agent: pass `"view_ids": [...]` to `01_autodim.py`.

| File | What it is |
|---|---|
| `../11_pyrevit/AV_Tools.extension/lib/av_autodim.py` | All the logic (one copy, Python 2/3). Inputs = `DEFAULTS` |
| `../11_pyrevit/.../Annotate.panel/AutoDim.pushbutton/` | Button: `script.py`, `ui.xaml` (window), `bundle.yaml`, `icon.png` |
| `00_api_probe.py` | Read-only probe of the references Revit gives (run once per new Revit version) |
| `01_autodim.py` | Agent wrapper (CPython): same lib, `inputs` dict, dry run first |
| `02_read_dims.py` | Read-only: lists every dimension string in a view with what each reference points at (to learn from the user's hand corrections) |
| `03_compare.py` | Dry run: runs AutoDim and compares its strings with the user's strings by reference position (extra / missing per side) |

## What it dimensions (tick any combination)
| Mode | Result |
|---|---|
| **Grids** (alone) | Each chosen side: chain through every grid across that side (inside the crop) + sum string (first ↔ last grid) |
| **Outer walls + openings** | Each chosen side: **row 1** = one string with the outer walls, the walls and columns they meet, door **and** window openings, and the grids if Grids is ticked; **row 2** = the sum of row 1 (first ↔ last reference). Rules below, learnt from the user's corrections |
| **Interior walls along a line** | You pick 2 points; every wall the line crosses (and every grid, option) goes into one chain on that line |
| **Rooms** | Width + depth through each room's centre, between the two bounding walls. Selected rooms, else every enclosed room on the view's level (inside the crop, if on) |
| **Selected elements** | Grids, walls, columns (centre references), doors / windows (frame faces, else left / right) in your selection (+ linked elements if ticked); you pick 2 points for the line |

**Language / Ngôn ngữ** (top right of the window): English or Tiếng Việt. It switches the whole window live, plus the Revit prompts (pick points / elements), the messages and the report (string names such as "Dưới hàng 1 tường + lỗ cửa + trục", "phòng … rộng / sâu", skipped items, notes). Remembered between clicks. Revit's own warning texts stay in Revit's language. Texts: `TXT` in the button's `script.py`; report translation: `tr()` / `tr_tag()` in the lib (input `lang`: `en` | `vi`).

Settings in the window (remembered between clicks): sides (B / T / L / R), dimension type (AV_ types listed first, default `AV_Dim 2.2mm_Cut dim 4mm`), walls measured to **core faces** (default) / finish faces / centreline, **merge closer than (mm)** (default 20), row 1 offset and row spacing in **paper mm** (defaults **5 / 5**, from the user's corrections; offsets remembered from v1/v2 are reset once), include linked models, door / window openings, grid sum, line also crosses grids, skip strings already dimensioned.

## How it decides (outer walls mode)
- **Axes** = the view's right / up directions. Walls and grids not parallel within 0.5° are skipped (angled / curved façades: not dimensioned yet). References must be **exactly** square to the string (≈ 0.01°, what Revit accepts); others are left out with a note naming the wall.
- **Crop region:** when it's on (callouts), only what lies inside it counts, and the rows go **outside the crop edge** (row 1 at 5 mm, row 2 at 10 mm), as the user moved them.
- **Outer elements = "first seen"**: looking in from the view edge every 50 mm, the first wall **or column** met. Walls parallel to the side and columns seen over ≥ 150 mm count. Concrete walls and columns in the structure link count too. In a tie the wall running along the side wins.
- **Finish-only walls are ignored everywhere:** wall types with no structure / substrate / insulation layer (P5: `WA_F1_10_Op …` 10 mm granite cladding, `WA_M20` plaster). They are never dimensioned and never block the view.
- **Row 1 references:**
  - an outer wall's **own end faces**, only at ends that are visible from the edge (a wall continuing flush counts as visible);
  - core faces of walls meeting an outer wall **at a visible end** (corner / butt);
  - core faces of walls landing on an outer wall mid-span (T) **only if that wall is itself seen** (e.g. walls crossing the crop edge);
  - core faces of walls running into a **seen column**, and the column's faces, but **not** column faces beyond the outermost wall face;
  - **door / window openings** in outer walls, only where that wall is the one seen from this side (no peeking through gaps);
  - grids (if ticked). One grid per name: P5's two structure links both have an "X7", 1.2 m apart; the host wins, else the link with the most grids.
- **Openings = masonry opening:** the outermost of the frame's faces inside the wall and the family's Left / Right / named reference planes (limited to frame half width + 50 mm). P5: `DF01_1450X2200` → 1450 (frame faces; its reference planes stop at 1420), `VKCC 01_1600X2200` → 1600 (reference planes "4" / "5"), `DS1_1000X2200` → 980 (planes "4" / "5").
- **No finish pieces:** references closer than **20 mm** merge (grid → opening → wall core → column → wall end/finish wins).
- **Row ends:** if a structure line (core face of any wall across the row) lies within 20 mm **outside** the first / last reference, the row ends on it (P5: the bottom row starts on the C350 line, 15 mm outside the masonry).
- **Safety:** each string is its own small transaction inside one undo group; if Revit refuses a string ("references no longer parallel", "invalid reference") it is retried without the column / reference-plane references, else skipped and reported. Nothing else is affected.

## Revit API facts it relies on (probed on P5, Revit 2027, 2026-10-23)
- Wall layer references: stable representation `<wall>:-9999:<k>`: **k = 0 wall centreline, 2 core face (exterior side), 3 core face (interior side), 4 core centre**. Checked on symmetric (15/180/15) and asymmetric (15/180) walls, flipped and not. Works for linked walls (`<link ref of the wall>:-9999:<k>`).
- Finish faces: `HostObjectUtils.GetSideFaces`.
- Linked grids: `Reference(grid).CreateLinkReference(link)` alone is refused ("Invalid number of references"); its stable representation **+ `":0:LINEAR"`** works.
- Family faces (door / window frames): `get_Geometry` → `GeometryInstance.GetSymbolGeometry()`; reference = `"<instance UniqueId>:0:INSTANCE:" + <symbol face stable rep>` (what a hand-made dimension uses). Faces of the element's **own** geometry (cut structural columns: `…:<id>:21:SURFACE`) must be used as they are; wrapping them as INSTANCE references makes Revit refuse the dimension on commit.
- Family reference planes: `GetReferences(WeakReference)` + `GetReferenceName()` give the plane names ("4", "5"…); positions are measured with a throw-away dimension (sub-transaction or rolled-back transaction).
- Door location point ≠ opening centre (310 mm off on `D2A_ST_OP_TB`).
- `NewDimension` sorts the references along the line by itself.
- Errors on commit can be caught per transaction with an `IFailuresPreprocessor` returning `ProceedWithRollBack`. On CPython the class needs `__namespace__` and is kept on `sys` (pythonnet registers it once per Revit session).

## Agent runs (dry run first)
```
run_modify(engine="cpython", dry_run=true,
  script='exec(open(r"E:\AI\.claude\skills\revit-tools\12_autodim\01_autodim.py", encoding="utf-8").read(), globals())',
  inputs={"modes": ["grids", "exterior"], "sides": ["B", "L", "T", "R"], "view_id": 9278942})
```
`view_id` dimensions another plan instead of the active view; `view_ids` (list) dimensions several plans one after the other (`run_views`). Line / selected modes need `line_ft` = `[[x, y], [x, y]]` in internal feet; `selected` = `[[element id, link instance id or 0], ...]`; `room_ids` optional.
To learn from a user's corrections: `02_read_dims.py` (run_query, `view_id`), then `03_compare.py` (run_modify dry run, `view_id`, `user_dim_ids`, `ignore_grids`).

## Tests (P5 detached copy, dry runs, 2026-10-23)
| Test | Result |
|---|---|
| HẦM 3 Copy 3 (1:100), no crop, grids + exterior + line + rooms | 15 strings; walls a fraction of a degree off square (5100745, 5100749) left out with a note; open car park room skipped |
| Selected (4 grids + 3 walls) | 10 references; a grid running along the line is skipped with a note |
| **v3 vs the user's hand corrections** on `VIEW Test A - MẶT BẰNG HẦM 1 - TƯỜNG XÂY` (callout, 1:50), grids left out of the comparison (they're hidden in that view) | **Top: 12/12 identical**, sum 15 200 ✓. **Right: identical** (180 \| 405 \| 1800 \| 600 \| 1850 \| 300 \| 460 \| 180 \| 1935 \| 180 \| 1800 \| 180 \| 365; the column face at Y2 is merged with the grid), sum 10 235 ✓. **Left: 7/10**, sum 10 525 ✓. **Bottom: 14/18**; sum ends on grid X8 (15 200) because grids stay in. Row lines within 0–40 mm of the user's (right side: user 13 mm further out) |
| Remaining differences (`Cần xác nhận lại` with the user) | Bottom: the user also dims the lift-core wall line 3260264 (not on the façade); the two DS1 shaft doors: user dims only their inner faces (370 between them), the tool both openings (980 each); the bottom VKCC door: user 1585 (planes "3" + "4"), tool 1600 ("4" + "5", like the top door). Left: wall 9388125 face merged into grid Y2 (15 mm); T-wall 5752641 (top-left, hidden behind the C350) not taken |
| IronPython 2.7 button harness on the same view | Same 8 strings as CPython |
| Vietnamese (button harness, language switched in the window) | All window texts, wall options, summary, report names, skipped list, notes and the closing message in Vietnamese; dimensions identical to English. 31 report / error messages checked offline: all translated |

| **Several views** (2026-10-24, FPT P5_A_L4-L18 copy, sheet `TEST1`, dry runs, IronPython button harness) | Sheet, none selected → its 4 plans (3 floor + 1 ceiling, 1:50, crop on): 17 strings each, 68 in all, nothing failed; Line ticked but ignored. 2 viewports passed as selection → those 2 views only. List: 62 sheets / 413 plans; sheet TEST1 + one area plan → 5 views, 303 strings (the uncropped area plan alone: 235 strings with Rooms, about 2 min). Cancel after 2 views → stopped, rolled back. Line mode in a batch → refused (VI message). Vietnamese window, alert and report checked. **This view** path not re-run in the harness (the open view was a sheet); its code is unchanged apart from the start-up check |
| **Dims vanished after a real click** (user, 2026-10-24, selected viewports on TEST1) | The closing message said strings were added, then all of them disappeared and none were in the model. Cause: the batch path ended with `script.exit()` after success; **pyRevit 7's runtime treats `SystemExit` as a failed command and rolls the whole command back** (its runtime has an error-rollback transaction group). The harness had `script.exit` patched, so tests missed it. Fix: no `script.exit()` after a successful run (both paths are functions that simply end); exits stay only where nothing is kept (cancel, errors, window closed). Harness after the fix (real progress bar): run ends normally, dims kept. Rule for every AV button: **never call `script.exit()` / `exitscript=True` after the model was changed** |
| **Re-run skip fixed** (2026-10-24, same sheet, dry runs, CPython + IronPython) | Before: a second run added the outer-wall rows again (7 strings per view). Cause: Revit stores some references in another form than the tool builds them: into a linked model `…:RVTLINK/<link type uid>:<id>…` vs `…:RVTLINK:<id>…`, and a host element's own reference (grids) `<uid>:0:SURFACE` vs `<uid>`. `ref_key()` now brings both sides to one form. After: 1st run 68 strings, 2nd run **0** (14 "already dimensioned" per view) |

Not tested by a click yet: the 2-point pick, picking linked elements, and the *Choose…* list / progress bar on screen (the agent can't click; the harness drives them from code).

## Not in v1
Sections / elevations, angled or curved walls, tags.
