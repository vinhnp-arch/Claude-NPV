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
| `skv_barrier_family.py` | helper | — | Builds Parking family **`AV_SKV_Thanh chan D60`** (user's sketch 2026-11-25, plan only): 2 flanges 120 × 120 (outer edges 1200 apart) with 4 bolts D 8 (15 mm in, `Cần xác nhận lại`) as plan-only symbolic lines; bar 60 wide with round ends on the flange centres as 7 bands of 200 mm (yellow ends, grey middle) = 1 mm flat solids with yellow / grey materials (a model family can't hold filled regions), hidden in elevations / sections. Colours from the sketch (`Cần xác nhận lại`). `build(app)` → family doc in memory; `save(fd, path)` (Dynamo only, the agent blocks SaveAs). |
| `05_build_thanh_chan.dyn` | Dynamo 3.6 | builds + saves | One Python node: imports `skv_barrier_family`, builds the family and saves `C:\Users\vinhn\Desktop\for AI\Family\AV_SKV_Thanh chan D60.rfa` (never overwrites). Does not touch the open model. |
| `skv_fire_families.py` | helper | — | Fire-truck paint details (user's drawing 2026-11-25, 1/100), **stretchable** plan families, 1 mm yellow solids (`AV_SKV_Son phan quang vang`, 255,204,0 `Cần xác nhận lại`), plan only. **`AV_SKV_Bai do xe chua chay`** (Parking; origin = bottom-left corner; instance `Chieu dai` / `Chieu rong` with grips): corner Ls 1 m × 0.2 m locked to planes; one 0.5 m mark in the middle of each short side; long sides get as many 0.5 m marks as fit with every gap ≥ `Khoang cach toi thieu` (5 m, user: the only rule), spread evenly, max 20 per side; `Kiem tra` warns under 6 m wide. **`AV_SKV_Vach duong xe chua chay`** (line-based, category Parking, drawn along the road **centreline**): two rows of 1 m dashes / 2 m gaps from the start of the line, whole dashes only, max 50 per row (~148 m); `Chieu rong duong` = clear width between the inner edges of the rows, default 3.5 m (user: the minimum), `Kiem tra` warns under 3.5 m (or when both rows are off). Yes/No `Vach ben trai` / `Vach ben phai` switch each row off for one-row roads (left / right looking from the start to the end of the line; the row stays at the road edge, width still from the centreline). Every moving mark is the nested rectangle `AV_SKV_O son vang` (X0, Y0, Lx, Ly) driven by the parent's formulas. Sizes are type parameters (`Rong vach`, `Canh goc`, `Vach giua`, `Dai vach`, `Khoang ho`). `park_marks` / `road_marks` = the same rules in plain Python (test / pictures). Flex-tested in Revit 2027 in memory: 12 / 18 / 30 / 60 m parking and 1.2 / 10 / 25.5 m roads match the rules exactly. |
| `06_build_xe_chua_chay.dyn` | Dynamo 3.6 | builds + saves | One Python node: builds both fire-truck families and saves them to `C:\Users\vinhn\Desktop\for AI\Family\` (never overwrites). Does not touch the open model. |
| `07_build_vach_duong_nhe.dyn` | Dynamo 3.6 | builds + saves | **Light road family** (2026-11-26, user: "the family make revit lag alot"): `build_road_light` in `skv_fire_families.py` makes the same `AV_SKV_Vach duong xe chua chay` (same name, instance parameters and look) with ONE nested mark + a Revit array per row (count `So vach` follows `Length`; Revit 2027 family arrays may hold 0 / 1 member, the family editor shows 2 grey placeholders, the project the right count) instead of 100 marks + ~250 formulas. `Dai vach` 1000 / `Khoang ho` 2000 now fixed by formula (the array step can't follow a parameter). Saves to `...\Family\01_vach duong nhe\` (never overwrites); in Revit Load Family → "Overwrite the existing version", placed roads keep line, `Chieu rong duong`, `Vach ben trai / phai`. Measured on P4 (rolled back): width change 2.77 → 0.27 s, length change 0.06 → 0.15 s, place 0.22 → 0.52 s; family editor 0.81 → 0.29 s per change; 223 → 24 parameters; the 7 grouped roads in P4 took ~1.0 s per edit with the old family. 8 length / width / row cases match `road_marks` exactly. |
| `08_build_bai_do_nhe.dyn` | Dynamo 3.6 | builds + saves | **Light parking family** (2026-11-26, user: "Yes, parking too"): `build_park_light` makes the same `AV_SKV_Bai do xe chua chay` (same name, instance parameters and look) with ONE middle mark + a Revit array per long side instead of 40 always-present marks + `x01..x20` / `v01..v20`. Array count = `So vach giua`; the first two marks are locked to the planes `Vach giua dau` / `Vach giua thu hai` (labelled `x vach dau`, `Buoc vach giua` = `Khoang ho` + `Vach giua`), so the marks stay evenly spread and all size parameters still work. The nested mark's `Trai` plane is made a Left reference (own mark document). No 20-mark cap any more. (A dimension straight between the two array marks also works but Revit warns "constraints between geometry… unpredictable", so planes are used.) Saves to `...\Family\02_bai do nhe\` (never overwrites); Load Family → "Overwrite the existing version", placed areas keep spot, `Chieu dai`, `Chieu rong`. Measured on P4 (same run, rolled back): length change 0.96 → 0.33 s, width change 0.77 → 0.27 s, family editor 0.42 → 0.17 s, place 0.25 → 0.46 s, copy 0.02 s both; 64 → 26 parameters. 9 size cases (0 / 1 / 2 / 4 / 9 / 16 middle marks) match `park_marks` exactly. |
| `skv_sign_family.py` + `09_build_bien_bao.dyn` | helper + Dynamo 3.6 | builds + saves | **`AV_SKV_Bien bao`** (sign plan symbol, 2026-12-05, from the user's picture; user chose "Biển báo", 1000 × 200, circle Ø300 on the rectangle as in the picture). Parking family, plan only: 1000 × 200 rectangle filled yellow (1 mm flat solid in `AV_SKV_Son phan quang vang`, hidden in elevations / sections: the Parking template has no filled region type to copy) + Ø300 circle outline (symbolic line, subcategory `AV_SKV Bien bao`, yellow). Insertion point = circle centre = post, 700 mm from the top end of the rectangle (300 from the bottom); long side along Y, rotate in the project. Sizes fixed (user's choice). Saves to `...\Family\03_bien bao\` (never overwrites). Tested on P4 (rolled back): category Parking, plan shows the rectangle −100…100 × −300…700 and the full circle R150, place 0.13 s. Colour 255,204,0 `Cần xác nhận lại`. |
| `skv_curve_family.py` | helper | — | Builds detail item `AV_SKV_Vach tim cong` (one curved stripe; instance `Ban kinh`, `Goc`, `Rong`; insertion point = curve start, leaves along +Y, turns towards +X) and flex-tests it (`self_test`). Set values with `set_shape`-style steps: width, radius, then angle in ≤30° steps. Not yet loaded into any model, not yet used by `02`. |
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

## Test: 254HQV Hầm 5 (2026-11-19, `0.HQV_A_Site_B5-B1_Doicanensis`, view `MẶT BẰNG HẦM 5`)
- Input: the user drew the centreline (`A-Line`) and boundary (`A-line2`) in `new block.dwg`, imported INSIDE the parking family `AV_3D_PK_DoXeHam5`. `01` reads a DWG nested in a Parking / Generic Model family (`family_name` to pick one). The structural link is loaded from `A:\`, so it was not read (`use_links: false`); the 328 host walls are obstacles.
- First run: 10 nodes, 6 segments, 13 dead ends; arrows crashed. Causes:
  1. pieces 8–60 mm apart drifted apart in recentre (20 mm vertex grid). Fixed in `01` with `join_cl` (`skv_common.join_centreline`: weld < 60 mm, snap < 1 m, extend stems ≤ 6.5 m, never through a boundary). Hầm 5: 6 welded, 1 snapped, 0 extended; 10 loose ends are real aisle ends.
  2. gentle bends drawn with big-radius arcs leave 1.06–1.8 m between straight pieces (engine chain rule 1 m), and the SW curved corner's 6.8 m diagonal was taken for a chamfer. Fixed with opt-in engine options `run-engine.ps1 -chainGap 2000 -chainedNotChamfer` (build-network defaults unchanged).
  3. a 3.1 × 3.1 m closed square on `A-Line` is now skipped as a symbol (closed centreline outline < 6 m).
- Second run (`hqv\17_h5_net`): 10 nodes, 9 segments, 7 dead ends; 58 arrows, 21 bumps, 42 paint pieces. The east ring is right.
- The west part has TWO centrelines 2.75 / 3.3 m apart in one aisle. User 2026-11-19: **"two lanes, one aisle"**. New `lane_pairs` (default on, `skv_common.merge_lane_pairs`) replaces each pair by one centreline in the middle: 6 pairs, 14 lane-corner / merge-bend pieces dropped, 9 middle-line ends joined (the SW branch reaches the bottom aisle 7.7 m on, as a T). Paint for the middle lines gets R1500 fillets (`junction_fillets`).
- Third run (`hqv\22_h5_lanes`): 8 nodes, 7 segments, 6 dead ends; **48 arrows, 17 bumps, 38 paint pieces**. Nothing placed.
- Ramps (user: "the ramps are in model group 8 and AI_Duong doc ham AI-DOC-0001"), read from the groups' sloped slabs (read-only query): both have their Hầm 5 end (z −21 200) at the EAST end and climb west to Hầm 4 (−16 300). `Group 8`: x 2 440 997–2 470 697, y 683 524–690 424, two lanes with a median. `AI-DOC-0001`: x 2 493 147–2 527 147, y 635 074–641 074.
- Fourth run (`hqv\23_h5_ramps`): `run-engine.ps1 -level 5 -chainGap 2000 -chainedNotChamfer -rampMouths "2470697,686974,W;2527147,638074,W" -noPaint "2440897,683424,2470797,690524;2493047,634974,2527247,641174"` → 9 nodes, 8 segments, **2 ramps**, 4 dead ends; **52 arrows, 15 bumps, 39 paint pieces**. Nothing placed.
- User: the 4 dead ends stay dead ends (west vertical aisle leaving north, SW diagonal aisle, two east stubs at x ≈ 2 501 400).
- Dry run of run 23 showed `Group 8`'s no-paint box cut 7 m out of the west vertical aisle's paint: the ramp's HIGH end (at Hầm 4) lies over that aisle. Box trimmed to start at x 2 447 400 (east of the aisle edge) → run 24 (`hqv\24_h5_final`): 52 arrows, 15 bumps, 36 paint pieces; west centreline whole again.
- Dry run of run 24 (rolled back): 51 arrows (the 52nd has no type: the bottom-left corner of the west aisle has no way on except the dead-end aisle, so skipping it is right), 15 bumps, 25 edge floors, 89 centre floors (the east ring is one 302 m dashed piece touching itself at the ramp T, so it went in as one floor per dash = 79), group `son ke vach B5`. Lesson: a ramp's no-paint box must cover only where the ramp is ON this level, not where its far end passes over an aisle.
- The model is a workshared LOCAL file (`C:\Users\vinhn\Documents\0.HQV_A_Site_B5-B1_Doicanensis.rvt`), not detached. User 2026-11-19: "put them in a group on this local file".
- **KEPT** (approved in Revit): undo step `Agent: AV_SKV Ham 5: place son ke vach (group son ke vach B5)`. Group **`son ke vach B5`** (id 2131249) on Hầm 5: 51 arrows `AV_SKV_Mui ten`, 15 bumps `AV_SKV_Go giam toc`, 25 floors `AV_SKV_Vien 2mm`, 89 floors `AV_SKV_Tim 2mm`. Families, 4 `AV.SKV` line styles and the `AV_SKV_*` materials/floor types were loaded/created. Not saved, not synced (the user decides). Columns: host walls only, the structural link on `A:\` was not read.
- User 2026-11-19: "you drew it with floors? why not a simple filled region?" → "filled region for the border and center line, arrows and bump can stay as before". New `02` input **`paint_as: "region"`** (+ `paint_view`): paint as FILLED REGIONS (types `AV_SKV_Son vien` / `AV_SKV_Son tim` / `AV_SKV_Son tim 1 chieu`, solid fill, invisible boundary lines) in one plan view, put in a DETAIL group of the same name (model groups cannot hold view-specific elements); arrows / bumps stay in the model group. Default stays `floor`.
- **KEPT** (approved in Revit), one undo step `Agent: AV_SKV Ham 5: paint floors -> filled regions` (scratchpad one-off `hqv\25_swap_paint.py`: checks 114 floors + 66 families first; refuses if anything older than the placement would be deleted): ungrouped, deleted the 114 paint floors (2 749 ids with their sketches) and the old group type (2 808 ids = Revit's hidden copy), regrouped the 51 arrows + 15 bumps as model group **`son ke vach B5`** (id 2142733), drew 114 filled regions (25 edge, 89 centre) in `MẶT BẰNG HẦM 5` as detail group **`son ke vach B5`** (id 2145439). Not saved, not synced.
- User: "the arrows and borderline are on different groups bro". **KEPT** (approved in Revit), undo step `Agent: AV_SKV Ham 5: one group son ke vach B5 (+ attached detail group)` (scratchpad `hqv\26_one_group.py`): both groups ungrouped, old group types deleted (2 705 ids, Revit's hidden copies, all newer than the placement), then ONE `NewGroup` on all 180 elements → model group **`son ke vach B5`** (id 2153456, 51 arrows + 15 bumps) with **attached detail group `son ke vach B5`** (type 2153459, instance 2153458 in `MẶT BẰNG HẦM 5`, the 114 regions). `02` now does this itself in region mode. Not saved, not synced. Later: `01` could read ramp groups (sloped floors) itself and write `ramps.csv` + the mouths, instead of passing them by hand.
- 2026-11-20: the user undid all of the above (Revit restarted, nothing saved) to correct by hand, and found one region per dash bad: "what about repeating detail component?" + one corner component with a radius. The user built and loaded two detail families: **`AV_SKV_Vach tim`** (line-based; nested dash `Vach tim` 1800 × 150 in a linear array, instance `Numbers` from `Length`; first version 1800 dash / 3600 gap with `Length / 5400` that left line ends bare, user changed it to 1800 / 1800 filling to the end; under 2 m = no dash) and **`AV_SKV_Vach tim cong`** (point-based, origin = arc CENTRE, quarter arc from +Y counter-clockwise to −X, type `Ban kinh`, `r1/r2 = Ban kinh ∓ 75 mm`, sweep fixed 90°). The fully parametric version (`skv_curve_family.py`, any angle) was built and flex-tested by script but the user kept their own.
- New `02` input **`centre_as: "families"`**: centreline straights → `AV_SKV_Vach tim` along each straight; arcs within 0.5° of 90° → `AV_SKV_Vach tim cong` at the arc centre, rotated (type per radius made by duplicating: `R1500`, `R3000`; existing types never changed); other arcs → solid filled region + CHECK. Read the curve family's arcs from the edges of its flat face (a filled region in a family comes back as a Solid). Dry run check (scratchpad `hqv\28_replace_h5.py`): 12/12 corners on their curve (centre, radius, mid-angle within 1°).
- **KEPT** (approved in Revit), undo step `Agent: AV_SKV Hầm 5: re-place markings …`: model group **`son ke vach B5`** (id 2160812: 51 arrows, 15 bumps) + attached detail group `son ke vach B5` (type 2160815) in `MẶT BẰNG HẦM 5`: 25 edge regions, 32 `AV_SKV_Vach tim` (dash counts 0–14 by length), 12 `AV_SKV_Vach tim cong` (11 × `R1500`, 1 × `R3000`), 10 solid corner regions for the 15–47°, 87° and 133° bends. Not saved, not synced. The user's own test instances in plan `Hầm 5` were left alone.
- User: "youre free to edit the family". `AV_SKV_Vach tim cong.rfa` (backup `Desktop\for AI\Family\_backup\AV_SKV_Vach tim cong_20261120-102527.rfa`) got an instance angle **`Goc`** by script (scratchpad `hqv\29_goc_family.py`, run in the family's own document, which must be the ACTIVE document: the agent refuses changes to other open documents). Kept the user's locks (start cap + both arc centres on Center (Left/Right)), unlocked the one holding the end cap on Center (Front/Back) (a constraint cannot be deleted by API; `IsLocked = False` works), added: both centres on Center (Front/Back), angular dim `Goc` start cap → end cap, end cap through the centre, dims `r1` / `r2` from Center (Front/Back) to the arc start points (anti-flip). Flex test before keeping it: 13/13 single values, 38/38 stepped corners incl. 14.6 / 46.9 / 87.4 / 133.3°. **KEPT** (approved in Revit); the user saves the .rfa and reloads it. `02` with `centre_as: families` then places every corner as this family (it reads `Goc` from an instance in the model).
- User (screenshot of the R3000 corner): "can the bend only be 1800mm like the line? This instance is too long". New `skv_common.arc_dashes` + `02` input **`curve_dash`** (default `"1800,1800"`): a bend up to 1800 long stays one piece; a longer one gets `floor((L − 1800) / 3600) + 1` pieces of 1800, 1800 gaps, CENTRED on the bend. Hầm 5: every bend gives one piece (R1500 90° 2356 → 1800, R3000 90° 4712 → 1800 with ~1450 bare each end). **KEPT** (approved in Revit), undo step `AV_SKV Hầm 5: bends as 1800 dashes` (scratchpad `hqv\30_dash_bends.py`: reads each bend where it is NOW, i.e. user moves kept; the user had deleted the two 17.5° bend regions, left deleted; ungroup, replace 12 corner pieces + 8 bend regions by 20 `AV_SKV_Vach tim cong` pieces with `Goc`, regroup; refuses deleting anything older than the placement): model group **`son ke vach B5`** id 2183254 (51 arrows, 15 bumps) + attached detail group (type 2183257) in `MẶT BẰNG HẦM 5`. Check: all 20 pieces on their curves. Not saved, not synced.
- User: "some spot that i cant dim the centerline to the border, is it not paralell?" Measured: 10 of 32 centreline straights 0.03–0.72° off their border (CAD `A-Line` / `A-line2` not drawn parallel; the west lane-pair midlines average two directions; one diagonal aisle's two borders differ 0.13°), 8 more ≤ 0.001°. **KEPT** (approved in Revit), undo step `AV_SKV Hầm 5: centrelines parallel to the border` (scratchpad `hqv\31_parallel_cl.py`): 18 lines turned about their midpoint to be exactly parallel to the border edge closest in angle (ends ≤ 67 mm). The user's EQ dimension 2192896 on line 2160370 kept (0.1 mm move). The user had saved the model just before (save reminder answered with Save).
- New `02` input **`cl_parallel_deg`** (default 1.0): the same rule at placement time (`parallel_to_border`, border = straight `edge` segments of `paint.csv`). Offline on run 24: 19 of 32 straights turned, same angles.
- User (screenshot, a boundary stripe running into a column): "you cant read link to get column huh". The only columns are in the structural link `0.HQV_S_B5-B1.rvt`, which Revit loads from drive A:\ (off-limits), so runs 11–24 used `use_links: false` (host walls only). User: **"Read loaded link"**: one-time OK to read the link Revit already has in memory (nothing on A:\ opened or touched). Read-only check (scratchpad `hqv\32_link_columns.py`, exact overlaps by Revit booleans): 129 column footprints, 23 edge stripes over the 15 mm rule, 1 bump on a column; centrelines / bends / arrows clear.
- 2026-11-20 ~14:30 Revit crashed; the model reopened at its **09:17 save**: no markings, no AV_SKV families, the user's hand corrections lost. The two family files were saved 14:28–14:29 and are current. User: "can you rerun again?". Re-run from scratch with the link columns:
  - **`01` new input `col_strip_mm`** (default 20): a column / wall-column whose real footprint is not an upright rectangle is written as 20 mm x-strips following its outline (the 45° grid: an 800 column's box is 1131 mm, stripes stopped ~400 mm short of the face). Ham 5: 22 slanted columns → 1790 strips; `columns.csv` 4050 boxes.
  - Run **`hqv\34_h5_cols`** = run 24's options + link columns: 52 arrows (5 shifted off columns, was 3), 15 bumps, 48 paint pieces; road width 5300 on 42 of 57 straight sides (was 20) because of the columns; 1 CHECK stub (paint slid 55 mm, ~45 mm overlap left).
  - **`02` new input `curve_has_angle`** (`auto` default / true / false): right after loading the curve family there is no instance to read `Goc` from; `auto` then lists a CHECK instead of silently placing bends without the angle.
  - **KEPT** (approved in Revit), undo step `Agent: AV_SKV Ham 5: re-place markings (with link columns)` (scratchpad `hqv\35_place_h5.py`): loads the user's two families, `02` (regions, families, 1800 bends, parallel), then `hqv\33_cut_at_columns.py` cuts the 2 stripes still over 15 mm (the CHECK stub at column 1232533, an arc near 1232703) exactly at the column face. Model group **`son ke vach B5`** id 2218395 (51 arrows, 15 bumps) + attached detail group 2218397 in `MẶT BẰNG HẦM 5`: 37 edge regions, 32 `AV_SKV_Vach tim`, 22 `AV_SKV_Vach tim cong` (R1500 / R3000). After: every stripe ≤ 6.4 mm into a column. Still on a column: **bump 2207839 on column 1232475** (200 mm; the engine's bump rule does not look at columns), left for the user. 1 arrow skipped (empty type in `arrows.csv`, same as run 24). Not saved, not synced.
  - Learned (`33`): ungrouping + deleting the old group type also removes thousands of hidden group-type elements that no collector returns; the guard now checks only real (collectable) elements.
- User (screenshot, SW corner): "what happened here? why dont you continue the line?". Two causes (scratchpad `hqv\37_missing_border.py` compares runs, `hqv\38_wall_gap.py` measures to the true wall faces):
  - The CAD border `A-line2` lies exactly ON the face of the slanted link retaining walls (WS_AC_1000, 1164578 / 1277817 / 1277829 / 1282285 / 1282540; stripe centre 0 mm from the face). With link walls read, the engine's rule steps the road in to 5300 (stripe edge on the face), but `01` exported slanted walls as 250 mm slices whose boxes stuck out ~125 mm → ~10 m stretches cut away twice. **`01` now writes slanted / round walls AND columns as thin strips (`_strip_boxes`, input `strip_err_mm`, default 12 mm max overshoot, width 5–250 mm)**; duplicate-box key made exact (20 mm buckets merged thin strips). Ham 5: 24 377 boxes (was 4 050), engine ~9.5 min (was ~1–2).
  - Where the inner border bends, the joining arc is drawn on layer **0**, not `A-line2`. **New `01` input `bridge_edges`** (default true, cad source): a short open curve (< 6 m) on any other layer joining the free ends of two different boundary curves (each ≤ 5 mm) is read as boundary and listed as a CHECK note. Ham 5: 7 bridges (1064 mm arcs ×2, 1386, 776 ×2, 547, a 2500 mm island end).
  - Run **`hqv\41_h5_bridge`**: 52 arrows, 15 bumps, 33 paint pieces (22 boundary), road 5300 on 43 of 59 sides. **KEPT** (approved in Revit), undo step `Agent: AV_SKV Ham 5: replace markings (border along slanted walls)` (scratchpad `hqv\40_replace_h5.py`: refuses if the user changed the run-34 placement or if any real element older than it would go; removed run 34's 157 markings, placed run 41, exact-cut 2 stripes): model group **`son ke vach B5`** id 2251845 + attached detail group 2251847. After: border centre 99–100 mm from every slanted wall face (edge on the face), every stripe ≤ 6.4 mm into a column; bump 2241331 still on column 1232475. Not saved, not synced.

## Open items
- Paint and bump colours: materials use the CAD plot colours (8 = grey, 187/150/2 = ochre, 7 = white; bump yellow/black). `Cần xác nhận lại`.
- Real speed-bump height: `[Chờ bổ sung]` (family parameter `Chieu cao`, 2 mm for now).
- Arrow material colour (grey 128): `Cần xác nhận lại`.
- The line-style naming `AV.SKV …` follows the observed `AV.<Name>` pattern, which is itself `Cần xác nhận lại`.
- Floor drains / manholes are not wired (same as CAD): `[Chờ bổ sung]`.
- Ramps without ramp geometry in the input (as in a P5 `group`) need `-rampMouths "X,Y,DIR"`. Any direction works since 2026-10-23.
