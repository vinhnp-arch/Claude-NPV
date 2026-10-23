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
| `01_export_geometry.py` | agent, `run_query`, CPython | read-only | For one plan view / level, writes the engine CSVs into a new run folder `NN_<model>_ham<N>\`. |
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
3. `auto` (default) = `cad` if a visible DWG has curves on the centreline layer, else `lines`. `export.json` records which one was used.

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

**Re-runs:** if the level already has `AV_SKV Ham N` elements, `02` stops (like the CAD "block already exists"). It never deletes anything.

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

**Not yet tested:** a kept (non-dry) run and the check view picture on a real model; P5 itself, which has no aisle lines or traffic DWG in the model yet.

## Open items
- Paint and bump colours: materials use the CAD plot colours (8 = grey, 187/150/2 = ochre, 7 = white; bump yellow/black). `Cần xác nhận lại`.
- Real speed-bump height: `[Chờ bổ sung]` (family parameter `Chieu cao`, 2 mm for now).
- Arrow material colour (grey 128): `Cần xác nhận lại`.
- The line-style naming `AV.SKV …` follows the observed `AV.<Name>` pattern, which is itself `Cần xác nhận lại`.
- Floor drains / manholes are not wired (same as CAD): `[Chờ bổ sung]`.
- N/S ramp mouths need `-rampMouths` (engine limitation, same as CAD).
