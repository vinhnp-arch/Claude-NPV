# 09_son-ke-vach — Sơn kẻ vạch hầm in Revit (phase 1: arrows + aisle paint + speed bumps + crosswalk bars)

This tool is the Revit version of the CAD skill `parking-arrows`. Only its two ends are new:

- **reading** the aisles out of Revit, replacing the AutoCAD LISP exporters;
- **placing** Revit elements, replacing the LISP placers.

The **rules engine is the same one**. It runs in place, read-only, from `E:\AI\.claude\skills\parking-arrows\tools\`, so all the trained rules (arrow types, positions, bumps, paint widths, R1500 fillets) live there and in `parking-arrows\SKILL.md`. When that skill is improved, Revit gets the improvement too.

Phase 2 (column paint, `column-paint`) and phase 3 (convex mirrors, `guong-cau-loi-placing`) are `[Chờ bổ sung]`.

## Files
| File | Runs in | Model | Job |
|---|---|---|---|
| `00_build_families.py` | pyRevit agent, `run_modify`, CPython | **modifies** (dry run first) | Setup. Loads families `AV_SKV_Mui ten` (types S L R LR LS RS LRS) and `AV_SKV_Go giam toc` (1600x390). Creates the line styles `AV.SKV Tim Đường`, `AV.SKV Biên Đường`, `AV.SKV Đường Dốc`, `AV.SKV Vạch Qua Đường`. Optional `demo_level` places one of each. |
| `01_export_geometry.py` | agent, `run_query`, CPython | read-only | For one plan view / level, writes the engine CSVs into a new run folder `NN_<model>_ham<N>\`. Sources: `cad`, `lines`, `group`. |
| `run-engine.ps1` | PowerShell 5.1 | none | Runs the parking-arrows engine on those CSVs. Writes `arrows.csv`, `bumps.csv`, `paint.csv`, `network-check.png`, `arrows-preview.png`, `report.md`. |
| `02_place_markings.py` | agent, `run_modify`, CPython | **modifies** (dry run first) | Places everything in **one transaction** `AV_SKV Ham N`. Writes `placed.csv`. With `dump_geometry=true` it also writes `placed_geometry.json`, in a dry run too. |
| `04_plot_check.py` | `python` (not `-I`) | none | `check-overview.png` / `check-zoom.png` from `placed_geometry.json`. Optionally adds a CAD run's arrows and bumps on top for comparison. |
| `03_check_view.py` | agent, `run_modify` | adds 1 view | `AV_SKV kiem tra Ham N` view, cropped to the markings. Then use `capture_view`. |
| `skv_common.py`, `skv_families.py` | helpers | — | Units, CSV, line styles, geometry. Families built in memory from `data\`. |
| `00_dump_blocks.lsp` | accoreconsole, once | read-only | BLKDUMP. Wrote `data\01_arrow-blocks.txt` and `data\02_speedbump-block.txt` from scratchpad copies of the CAD blocks. |

`families\` is empty. It was meant for `.rfa` files, but the pyRevit agent blocks every Save/SaveAs, so the families are built in memory and loaded straight into the model copy. To keep an `.rfa`: in Revit, Edit Family → Save As (by hand).

## Inputs: two ways to give the aisles (`01` input `source`)
1. **`cad`: a DWG linked or imported in the plan view**, with the same layers as the CAD skill: centreline `A-Line`, boundary `A-line2`, ramps `*RAMP*,*DOC*`, crosswalk bars `A-Paint,0`.
   - Revit flattens DWG blocks and loses block names. Because of that:
     - crosswalks are found from their geometry: ≥ 5 parallel bars of 0.9–1.1 m, centres ≤ 320 mm apart;
     - small closed outlines on the aisle layers, and whatever lies inside them, are skipped as symbols. "Small" means under 3 m, or narrower than 2 m and shorter than 6 m (drains, equipment boxes). The CAD skill never saw these because it read only inside `giao thong*`.
   - Best practice: link a DWG that holds only the traffic block, or use `import_name` / `area`.
   - `col_layers "*S-WALL*,*COLUMN*,*COT*"` also reads the columns from the DWG.
2. **`lines`: Revit detail lines drawn in the plan view** with the 4 `AV.SKV` styles (run `00` first to create them). Draw:
   - the centreline;
   - the boundary;
   - the ramp outline;
   - one line per crosswalk, from boundary to boundary. Bars = floor(L/250)+1, centred, like the CAD `CROSSWALK` command.
3. **`group`: a Revit model group of hand-made markings**, like P5 `H3_SonVach` / `H2_SonVach`. The default name is `H<N>_SonVach*`, ignoring accents and spaces. If several groups match, the selected one is used; otherwise the tool stops and lists their ids (`group=<id>`).
   - **Centreline**: the line-based families `AV_Vach-Son*` (dashed lines). They stop short of every corner and junction, so each free end is extended to the nearest crossing line within 6.5 m (`skv_common.extend_lines`).
     - The network uses these joined lines.
     - The centreline **paint** gets R1500 fillets built at every node (`junction_fillets`): one arc at an L, two at a T (the through line stays whole), four at a crossroads (the "star"). The engine's fillet step then works as with CAD drawings.
     - The nested `SonVachTron` star groups are counted but not used.
   - **Boundary**: floors `*KeVach*`. Their sketch is the *outline* of the stripes, so the stripe centre is rebuilt (`band_centres`):
     - parallel sides one band apart are paired;
     - corner fillets are paired, concentric or not;
     - small corner gaps are closed.
     The band width is detected from the sketch (P5 = **100 mm**) or set with `band_mm`.
   - The group's own arrows go to `reference_arrows.csv`. `04_plot_check.py` draws them as magenta circles for comparison.
4. `auto` (default) = `cad` if a visible DWG has curves on the centreline layer, else `lines`. `group` is never picked automatically. `export.json` records which one was used.

**Columns** come from Revit: host and linked Structural Columns and Columns, plus short **structural** walls (< 3 × 10 m, as COLEXPORT). They count when they span level + 0.1…1.5 m. `revit_columns=false` switches this off.

**Base point** = intersection of grids `X1` and `Y1`, else 0,0. It is only an offset for the arrow table; everything is placed in absolute model coordinates.

## Per-level workflow (one level at a time, on a detached copy; never save / sync)
1. Ask in one message: level/view, source, ramp mouths (`-rampMouths`), one-way aisles (`-oneWay`), known skips.
2. `00` (dry run, then keep) if the model has no `AV_SKV` families or line styles yet.
3. `01` (query) with `run_dir` → read `export.json` (counts, notes).
4. `run-engine.ps1 -runDir <folder> -level N [-rampMouths …] [-noPaint …] [-oneWay …] [-bumpSkip …] [-arrowSkip …]`. Check `network-check.png` and the CHECK lines in `report.md`.
5. `02` **dry run** with `dump_geometry=true` → `04_plot_check.py` → show the user the counts and the picture.
6. `02` **modify** only after the user's OK. One undo step: `Agent: …`.
7. `03` + `capture_view`, then report.

The pyRevit agent policy must be **Ask** (not `auto`) before step 6.

## What gets placed
Every element's Comments = `AV_SKV Ham N | <run folder>`.

| Item | Revit element |
|---|---|
| Arrows | `AV_SKV_Mui ten` (Parking, level-based). Type = `type` column. Origin = arrow centre, pointing +Y. Rotation = `rotDeg`. |
| Speed bumps | `AV_SKV_Go giam toc`. Centre = CAD insert + R(rot)·(800,195). Rotation = `rot`. |
| Boundary paint (`edge`) | Floor `AV_SKV_Vien 2mm`, 200 wide, solid, mitred joints. Closed island stripes become a ring floor (outer + inner loop). |
| Centreline (`centre` / `centre1`) | Floor `AV_SKV_Tim 2mm` / `AV_SKV_Tim 1 chieu 2mm`, 150 wide. Dashes 1800/1800 restart at every vertex; a segment < 3600 is continuous (AutoCAD `PLINEGEN` off). |
| Crosswalk bars | Floor `AV_SKV_Vien 2mm`. Bars 100 × 1000, one floor per crosswalk. |

All paint floors are 2 mm thick at +2 mm, non-structural, the same as P5 `1- KeVach_2mm`.

**Paint outline** is built in 2D:
- arcs are split into chords of ≤ 5° (about 1.4 mm off at R1500);
- the chain is offset ±w/2;
- no Revit booleans are used (thin 2 mm solids made the unions drop strips).

**Floor counts:**
- A piece whose stripe turns back on itself in a cusp (the R1500 "star" at a crossroads) is split there, and its parts alternate between 2 floors.
- Otherwise each paint piece is 1 floor.
- Fallbacks (one floor per dash chain, then per segment) are reported as CHECK; nothing is dropped silently.

**Warnings dismissed by `02`**, and only these, both counted in the result:
- "Line in Sketch is slightly off axis" (slanted CAD geometry);
- "floors overlap", only when every floor involved is tagged `AV_SKV Ham N` (bars over stripes, as in CAD).

**Model group (user 2026-10-23):** everything `02` places goes into one model group named `son ke vach B<N>` (input `group_name`; `""` = no group). If a model group type of that name already exists, `02` stops before placing anything.

**Re-runs:** if the level already has `AV_SKV Ham N` elements, `02` stops (like the CAD "block already exists"). It never deletes anything. Removing an older run needs the user's explicit OK each time (the one-off 2026-10-23 replace used a scratchpad wrapper: delete the old run's tagged elements and run `02` inside one TransactionGroup = one undo step).

## Test record
**2026-10-22, CT5 Hầm 2**: `CT5 Ham 2 test.dwg`, scratchpad copy, linked into a temporary view of the P5 detached copy, dry runs only. Baseline: CAD `run-basement.ps1`, same options, today's engine.

| Check | Revit vs CAD |
|---|---|
| Network | identical: 11 nodes / 14 segments / 8 dead ends / 1 ramp |
| Arrows | 64 / 64: 61 within 50 mm, 3 within 1 m with the same type |
| Bumps | 33 vs 34: 32 identical, 1 moved 1.6 m, 1 missing |
| Paint | 30 / 30 pieces: boundary 959.6 vs 960.7 m, centreline 617.6 vs 620.7 m |
| Crosswalks | 10 / 10 identical |
| Columns | 104 / 104 |
| Placement (dry run) | 64 arrows, 33 bumps, 8 + 24 paint floors, 10 crosswalk floors, 0 CHECK |

The small differences come from arcs. The CAD edge exporter reads a polyline arc as one straight chord, while Revit gives the real arc, so the re-centring moves some lines up to about 60 mm.

The `lines` path (the same aisles drawn as `AV.SKV` detail lines) gave the same CSV counts, 64/64 arrows and 33/33 bumps within 50 mm.

**2026-10-23, P5, `group` source**: `FPT P5_A_B3-B1_detached_Doicanensis.rvt`, dry runs only.

| Level | Group | Network | Tool | Hand-placed | Placement |
|---|---|---|---|---|---|
| HẦM 3 | `H3_SonVach` | 9 nodes / 11 segments / 2 dead ends | 42 arrows, 14 bumps, 15 paint pieces (14 R1500 fillets) | 44 arrows | 0 CHECK |
| HẦM 2 | `H2_SonVach` (id 8664357) | 10 / 12 / 2 | 44 arrows, 15 bumps, 15 paint pieces | 46 arrows | not yet run |

HẦM 3 against the hand-placed arrows: 41/44 have a tool arrow within 6 m (34 the same kind), 31 within 3 m (25 the same kind), and 1 tool arrow has no hand arrow near it.

**Ramp rerun, HẦM 3** (user confirmed the east side is the ramp). Mouth and direction come from the model:
- ramp slab floor 7715615, x 81 147–88 147, y 158 981–178 981, z −11 500 → −7 950;
- texts "DỐC LÊN HẦM 2" / "DỐC XUỐNG HẦM 3" in view "CHI TIẾT MẶT BẰNG ĐƯỜNG DỐC D1-H3".

Run with `-rampMouths "84697,158981,N" -noPaint "81047,158881,88247,179081"`:

| | Result |
|---|---|
| Network | 9 nodes / 11 segments / 1 dead end + the ramp |
| Output | 40 arrows, 12 bumps (2 dropped within 15 m of the ramp), 15 paint pieces |
| Placement | 0 CHECK |
| vs 44 hand arrows | 39 within 6 m (33 the same kind), 31 within 3 m, 1 extra |

Ramp in/out arrows: missing in this first run, because the engine handled only E/W ramp mouths. **Fixed 2026-10-23** (parking-arrows engine extended to N/S, regression unchanged). Rerun:
- 42 arrows, including ramp in **S** at (86 289, 155 980) heading N in the east lane and ramp out **RS** at (82 672, 155 980) heading S in the west lane;
- 12 bumps, 0 CHECK;
- vs the 44 hand arrows: 40 within 6 m (34 the same kind), 31 within 3 m, 2 extra.

The tool puts the ramp pair before the ramp (CAD rule: never on a ramp). The user's own two ramp arrows sit on the ramp slab (y 161–164 m): `Cần xác nhận lại` which is wanted.

Known gaps in this test:
- (fixed by the ramp rerun above) The east side read as a dead end before `-rampMouths` was given.
- This copy has no loaded links, so there are no columns: no column shifts and no 5300 narrowing.
- The group's own `1- KeVach_2mm` floor overlaps the new paint. Revit shows that warning, and the tool leaves it visible because that floor is not one of the tool's elements.

**2026-10-23, first KEPT run (P5 HẦM 3, run `18_p5_h3_ramp_ns`).** The agent policy was set to Ask, and the user approved the prompt in Revit. One undo step `Agent: AV_SKV Ham 3 markings (son ke vach)`. The model copy was **not saved**.

| Created | Count / names |
|---|---|
| Families | `AV_SKV_Mui ten`, `AV_SKV_Go giam toc` |
| Line styles | 4 `AV.SKV` styles |
| Floor types | `AV_SKV_*` |
| Instances | 42 arrows, 12 bumps, 15 paint floors |
| CHECK | 0 |
| Warnings left | 6 "floors overlap", against the group's own `1- KeVach_2mm` floor (id 8875288) |

Notes:
- `03_check_view.py`: the user **declined** the new view at the approval prompt (discarded).
- The capture was instead taken from the existing plan `.HẦM 3` (id 9296345), a read-only capture. Saved under `%APPDATA%\pyRevit\agent\captures\`.
- Plan `HẦM 3(1)` **hides the Parking category**, so arrows and bumps don't show there; only the paint floors do. Also hidden in: `MẶT BẰNG DT HẦM 3`, `CHI TIẾT MẶT BẰNG ĐƯỜNG DỐC D1-H3`, `HẦM 3(1) Copy 1`, `HẦM 3 Copy 3`, `HẦM 3 Copy 1 Copy 1_pc Copy 1`.
- The new arrows show light grey (material `AV_SKV_Son mui ten` = grey 128): `Cần xác nhận lại`.
- The hand-made `H3_SonVach` group was left untouched, so old and new markings now overlap. Hiding or removing the old group is the user's decision.
- The user then pointed out that a boundary stripe touched a column: this copy had no loaded links, so there were no columns.

**2026-10-23, run `19_p5_h3_cols` KEPT, replacing run 18** (user reloaded the structural link `FPT P5_S_B3-B1`; user OK to delete run 18 "this one instance").
- Export: 84 columns, all from `FPT P5_S_B3-B1` (`FPT P5_S_L1,2,3`: 0 on this level).
- Engine: 9 of 20 straight sides at 5300 because of columns; boundary cut 3×, centreline 1×; 5 arrows shifted off columns. 42 arrows, 12 bumps, 17 paint pieces, 0 CHECK.
- Stripes vs columns (placed geometry): no stripe crosses a column; 1 corner nick of 190 mm² (island corner at col 26117,180781, inside the 15 mm tolerance); island stripes run flush along column faces.
- One undo step `AV_SKV Ham 3: replace run 18 by run 19 (son ke vach B3)`: deleted the 69 run-18 elements (54 Parking + 15 floors), placed 71 (42 arrows, 12 bumps, 17 floors), grouped as model group **`son ke vach B3`** (id 10441511, level HẦM 3). Model copy not saved.
- Warnings left: 5 "floors overlap" against the hand group's `1- KeVach_2mm` floor 8875288 (in group `H3_SonVach`), and "group changed outside group edit mode" (harmless, Revit raises it while the new group's floors finish regenerating).
- User: "the borderline is still overlap with the wall". Measured (solid intersection of the 17 paint floors with every host / linked wall and column): 16 wall overlaps, almost all **exactly 50 mm deep** along wall-faced sides (`WA_M15-TCS180*` island walls, `WS_RC600` east wall), 1 × 339 mm at the NW slanted wall. Cause: the aisles there are ~5600 wall to wall and walls were not obstacles, so the 5500 rule put the 200 stripe 50 mm into the wall.

**2026-10-23, walls as obstacles (run `20_p5_h3_walls`, dry run).** `01` now also exports every wall at the level (host + links, not only short structural walls) as footprint boxes on layer `WALL` / `LINK:WALL` (input `revit_walls`, default true; footprint = the wall solid's bottom face, slanted walls in 250 mm slices). The engine treats them like columns (no engine change).
- 153 walls → 872 boxes (+ 84 linked columns, 38 linked wall boxes).
- Road width: 14 of 20 straight sides at 5300 (was 9); boundary cuts 4× (was 3); boundary length 605.0 m (was 605.2), so no stripe was cut away along a wall.
- Measured again: **0 wall overlaps**; wall-faced stripes now sit about 50 mm off the wall face. Only the 176 mm² column corner nick is left (inside the 15 mm tolerance).
- **KEPT** (user OK, approved in Revit): one undo step `AV_SKV Ham 3: replace run 19 by run 20 (son ke vach B3)`. Deleted the run-19 group type (instance + 71 elements + Revit's hidden group-definition copy) and, with the user's OK, a dimension (id 10444638) in `HẦM 3(1)` that measured the run-19 markings. Placed 71 (42 arrows, 12 bumps, 17 floors) as model group **`son ke vach B3`** (id 10455635). Verified: 0 elements of runs 18/19 left, 0 wall overlaps in the model. Model copy not saved.
- Note: deleting a model group type removes about twice its member count of ids, because Revit keeps a hidden copy of the group definition; check the deleted ids against the run's id range before committing (one-off scratchpad wrapper `21_replace_group.py`).

## Open items
- Paint and bump colours: materials use the CAD plot colours (8 = grey, 187/150/2 = ochre, 7 = white; bump yellow/black). `Cần xác nhận lại`.
- Real speed-bump height: `[Chờ bổ sung]` (family parameter `Chieu cao`, 2 mm for now).
- Arrow material colour (grey 128): `Cần xác nhận lại`.
- The line-style naming `AV.SKV …` follows the observed `AV.<Name>` pattern, which is itself `Cần xác nhận lại`.
- Floor drains / manholes are not wired (same as CAD): `[Chờ bổ sung]`.
- Ramps without ramp geometry in the input (as in a P5 `group`) need `-rampMouths "X,Y,DIR"`. Any direction works since 2026-10-23.
