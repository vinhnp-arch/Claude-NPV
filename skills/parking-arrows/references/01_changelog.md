# parking-arrows: history and test results

This file holds the history moved out of `SKILL.md` on 2026-10-15, when the skill was compacted. The full text of the old `SKILL.md` is in `../_backup/`.

## Test results (what each rule was checked against)
| Test | Result |
|---|---|
| CT5 Hầm 2, PDF trace vs the user's corrected DWG (2026-10-14) | 57 of 64 pointers matched exactly. The other 7 were dead-end "out" arrows, which led to rule 2b. |
| CT5 Hầm 2, DWG run4 (hand-traced network) | 64 arrows, all on lane centres, 0 on columns, all in `mui ten ham 2` |
| CT5 Hầm 2, network from the DWG centreline (run5) | Same 11 nodes, 14 runs, 8 dead ends and ramp as the hand trace. All 64 types match; dead-end and ramp pairs moved 1.3–2.2 m (real geometry instead of the PDF trace). |
| CT1 Hầm 2 (run6) | 13 nodes, 17 runs, 1 dead end, in-aisle ramp R2 (west end on H2, user); 68 arrows |
| Paint CT1 / CT5 (run7 / run8, v1–v7) | v7: CT1 22 stripes with 9 of 41 straight sides at 5300; CT5 30 stripes with 16 of 58 at 5300. The only overlap over 15 mm is the accepted CT5 notch (about 25 mm). |
| Slanted aisles | CT5: 2 arrows turned to 6.5°; CT1: 8 arrows to about 3° |
| **One run per basement** (`run-basement.ps1`, 2026-10-15) | CT5: base found automatically (123770.5, −124751.1), 64 arrows, 30 stripes; identical to the step-by-step v7, about 20 s. CT1: 68 arrows, 23 stripes. The new column export (103 incl. wall-columns, previously 48) puts 16 of 41 sides at 5300 (v7: 9) and adds one 0.2 m cut at a wall-column on the right outer wall. |

## Lessons from building the tools (don't repeat these)
- **accoreconsole:**
  - pure AutoLISP only; ActiveX (`vla-*`) fails headless;
  - a `(command)` cancel inside a script stops the whole script;
  - set TILEMODE to 1 first, or entmake puts objects in paper space;
  - **a script must end with a newline**, or the last `_Y` is never entered and QUIT hangs forever.
- **PowerShell 5.1:**
  - variable names are case-insensitive (`$mX` is the same as `$mx`, `$L` the same as `$l`);
  - `$pid` is reserved;
  - a comma inside `@( )` needs brackets;
  - **a 1-item pipeline/sort unwraps a pair** (`@(a,b)` becomes `a`, `b`);
  - `@(f)` of a function that returns `, $list` wraps the list as one item (an empty list counts as 1).

  Use objects with named fields instead of pairs, and assign function results before counting.
- **Stripe/column overlap:** testing the two directions (along/across) separately over-reports slanted pieces next to long walls. Clip the column outline to the stripe rectangle (`ClipBox` in `paint.ps1`).
- **Ramp no-paint box:** a ramp xref's linework can be shorter than the real ramp (CT5: 2.5 m). Take the length from the ramp hatches.
- **Drawing reading:**
  - small fillet arcs can be under 3 m, so drop only small **closed** shapes as symbols;
  - T-junctions on long lines need the arc-end-touches-line join;
  - a closed outline needs its taper or run to wrap across the start point.
- **Skill loader:** never write the dollar-zero sequence in `SKILL.md`; it is replaced by the skill's argument.

## Changelog
| Date | Change |
|---|---|
| 2026-10-13 | Created as a standalone skill from the `architecture-cad/07_parking-markings` training: rules 1–14, tools, two example networks (CT1 Hầm 3, CT5 Hầm 2). Added mm and block-rotation output. |
| 2026-10-14 | `place-arrows.lsp` (`PLACEARROWS`) inserts the arrows into a DWG copy. |
| 2026-10-14 | First DWG run on CT5 Hầm 2: base point from the grid bubbles; `avoid-columns.ps1` (rule 14). |
| 2026-10-14 | User corrections: rule 15 (lane centre), rule 16 (never at an opening), rule 2b (dead-end out = turn pointer), one block per pointer from `arrows.dwg`, group block `mui ten ham N`. |
| 2026-10-14 | Rule 15 made exact: `export-edges.lsp`, `snap-lanes.ps1`; block library saved as `tools/arrow-blocks.dwg` (user approved). |
| 2026-10-14 | "Ask first, every project" list. Network from the DWG centreline: `export-centreline.lsp`, `build-network.ps1`. Moves snapped to N/S/E/W. |
| 2026-10-14 | CT1 Hầm 2: `-rampMouths` for a ramp inside an aisle, diagonal chamfer corners, T-joins on long lines, boundary gaps in `snap-lanes.ps1`, general `export-columns.lsp`. |
| 2026-10-15 | Paint stripes: `export-paths.lsp`, `paint.ps1`, `place-paint.lsp`; layer `A-Paint`. |
| 2026-10-15 | Column overlap up to 15 mm is fine. No paint on ramps (`-noPaint`). Dashes restart at each vertex. One-way aisles are white, and the user chooses them (`-oneWay`). |
| 2026-10-15 | Exact column cuts; symbols filtered; ramp box from hatches; wall-columns kept in `export-columns.lsp`. |
| 2026-10-15 | Stub rule: slide a stub sideways (same width, paint only); if nothing clears it, use the best compromise and keep it connected (user). `hide-source.lsp` (`HIDESOURCE`): source block to Defpoints, ramp triangles left visible (user). |
| 2026-10-15 | Road 5500 between stripe centres, 5300 where a column is in the way. User's final choice: **keep straight sides straight** (each side all 5500 or all 5300, changes only on corner arcs). |
| 2026-10-15 | `A-PAINT` added to the office standard (14 layers). Rule 15b: arrows parallel to a slanted boundary. Rule 4 (< 5 m = one crossroads) confirmed. |
| 2026-10-15 | **One run per basement:** `run-basement.ps1` (+ `export-grid.lsp`, `draw-network.ps1`). `SKILL.md` compacted; history moved to this file, manual and PDF workflows to `02_manual-workflows.md`. |
| 2026-10-16 | Pedestrian crossings: `place-crossing.lsp` (`CROSSWALK`). The user picks the two boundary points; the tool draws 100 × 1000 bars every 250 mm, boundary to boundary, as one block on `A-Paint`, colour 8. Tested on a CT5 copy: 23 bars across a 5500 aisle. Sample CT2-3 has 2 duplicated crossing arrays (noted only). |
| 2026-10-16 | Crossings changed to an **associative array of `crosswalk bar`**, so tools can recognise them (user). Added `export-crosswalks.lsp` (`CWEXPORT`). Lessons: `ARRAYRECT` in LISP asks rows before columns, and "COL n d" took d as the total length; the array holds an anonymous item block that holds the bar. CT5 copy test: 3 crossings (0°, reversed, 45°) read back with exact ends, span 5500, 23 bars. |
| 2026-10-16 | **Speed bumps:** `place-speedbump.lsp` (`SPEEDBUMP`), `_cwx-arrays` in `export-crosswalks.lsp`, `go giam toc` saved from the sample as `tools/speedbump-block.dwg`. Rule from the sample `Vi tri go giam toc`: one bump per lane, upstream side, edge 2500 from the crossing centre line. Test on `CT5 Ham 2 test.dwg` (user's 10 crosswalks): 20 bumps, all on the correct keep-right side. |
| 2026-10-16 | User: A-Symbol and 2000 clear confirmed; bump centred on the lane; **never in a turn, place it before the turn, 4 m clear**. `place-bumps.ps1` (network-based, pass-through lines split into two legs, junctions dropped by the network rebuilt from the straight-piece end, dead-end stubs skipped); `SPEEDBUMP` table mode `*SB-CSV*`; wired into `run-basement.ps1` (`-skipBumps`). CT5 full run: 23 bumps, 7 moved before a turn, 0 CHECK. Lesson: `$host` is a reserved PowerShell variable. |
| 2026-10-16 | User corrections on the CT5 close-ups: a before-turn bump goes only on the **right-turn leg** (A, D). **Crosswalks and bumps come before arrows**; only clashing arrows move. `run-basement.ps1`: bumps before arrows, `obstacles.csv` = columns + crosswalk bars + bumps, arrow shift up to 4 m (2 stub out-arrows needed 3.3 m). CT5: 20 bumps (4 before a turn), 15 arrows shifted, 0 stuck. Open: A "move back" (bump just past the stub mouth) and C (bump deleted by the user, reason not known). |
| 2026-10-16 | User's screenshot "middle" showed the bumps were off-centre by about 270 mm: the module insert points (286..2533) were not the real geometry. ZOOM E on `speedbump-block.dwg` gives 0..2273 × 0..340, now used everywhere. All bumps grouped in `go giam toc ham N` (user, to correct and send back). Lessons: a comment added mid-line commented out `$NODE_R`; PowerShell can't write into `_backup/` (use Edit); an open output DWG blocks the re-run (use a new folder). |
| 2026-10-16 | User resized `go giam toc` to **1600 × 390** in `sb4\CT5 Ham 2 test - markings.dwg`. WBLOCKed to `tools/speedbump-block-v2.dwg`; constants (MID 800, DEPTH 390, LEN 1600) in `place-bumps.ps1`, `place-speedbump.lsp`, `run-basement.ps1`. CT5 re-run (`sb6`): 20 bumps centred in their lanes. |
| 2026-10-19 | Learned from the user's corrected CT5 file (28 bumps): bumps before junctions/corners on arriving lanes (not only at crosswalks); one exit bump per dead-end stub (user: "yes"); no crosswalk bump right after a junction or inside a stub; "not too close" (user) = 10 m same lane / 5.5 m any. `place-bumps.ps1` rewritten (A0 stub exits from the stub lines, because the network dissolves stub junctions; A approaches; B crosswalks; C spacing). Matches 27/28 of the user's bumps; 12 extra on arriving lanes the user left out, asked which to keep. Scratchpad helpers: `diff-markings.ps1`, `score-bumps.ps1`. |
| 2026-10-19 | User reviewed the 12 extras: kept 6, deleted 6. A 7 m minimum spacing explained 2 of the deletions but broke a 5.6 m pair the user kept, so spacing stays 5.5 m. Added `-bumpSkip` to `place-bumps.ps1` / `run-basement.ps1`. **CT5 Hầm 2 skip list:** `221164,-79177;209164,-130725;213789,-123350;162130,-131100;165169,-99173;166755,-103860;131898,-86552`. Result (`sb13`): 33 bumps, all matching the user's choice. Open: why those approaches get no bump. |
| 2026-10-19 | User's reasons: #7 "too close to the previous turn", #12 "redundant", #8/#9 "too close to the ramp, which already has a bump". **Rule D:** no junction bump within 15 m of a ramp mouth (`-rampClear`). #7 and #12 can't be measured yet and stay in the skip list. **CT5 skip list now:** `221164,-79177;162130,-131100;165169,-99173;166755,-103860;131898,-86552`. Same 33 bumps. |
| 2026-10-20 | User on the TH result: (1) arrows on top of bumps: `avoid-columns.ps1` assumed every arrow was 3000 long, so the 4177 combined arrows hit bumps (16 on B3). Now it uses each arrow's `lenMM`: 0 overlaps on all levels. (2) **Centreline always centred between the boundaries** (the user left some off-centre on purpose): new `tools/recentre.ps1` (samples every 4 m, median; one vertex map for the whole file so LINE + ARC objects stay joined; T-joins follow the line), run in `run-basement.ps1` on `centreline.csv` and `paths.csv`. TH: B3 10/16, B2 11/16, B1 3/8 straight pieces moved (up to 0.87 m). First version moved lines but not arcs and broke the network; fixed. Output `th3\01_delivery`. |
| 2026-10-20 | **TH test** (`Chi tiet son ke vach TH.dwg`, 3 levels in one DWG). New: `-area` (+ `*GB-AREA*` in `export-grid.lsp`), `-outName` for chaining, automatic ramp no-paint boxes (merged pieces), bumps without crosswalks. Fix: `place-arrows.ps1` `$findClear` got `-1` as the STRING "-1" ("-1"*4 = "-1-1-1-1"). Results: B3 85 arrows / 49 stripes / 39 bumps; B2 84 / 44 / 38 (2 ramps); B1 (car loop only, rest motorbike) 8 / 8 / 5, network broken because the centreline is 4 unjoined pieces with a 3 m jog at the middle junction. B2's block is `Giao thong H2`, not `Son ke vach H2`; no `A-Ramp doc` layer, ramps taken from `*A-line2*` in `B<N>-Duong doc`. |
| 2026-10-19 | User: keep the rules simple and place even when unsure; the user corrects and sends the file back. Added to SKILL.md section 5 (working rule). The "previous turn" question is dropped. |
| 2026-10-21 | Token optimisation (user's request). No rule or tool changed. SKILL.md is now compact, with a "save tokens" section: run the tools without reading them, and read the references only when needed. Per-project values (CT1, CT5 incl. `-bumpSkip`, TH) moved to the new `references/03_project-settings.md`. Crosswalk and bump tool details, the old block size and the CT5 bump measurements moved to `02_manual-workflows.md` §D. Bumps got their own section (§5). |
| 2026-10-21 | **254HQV B1** (user approved the tool change). `build-network.ps1` step 4a: a `-rampMouths` point now also matches (1) a **dead-end run** (the centreline ends free inside the ramp): the dead end becomes a ramp at its node and the move is given back; (2) a run **already cut** by the other mouth of the same ramp (ramp open at both ends on this level, e.g. 254HQV top-left ramp: west end down to B2, east end up to ground): the far node gets the ramp. Runs between two junctions behave as before. Regression: CT1 Ham 2 (`one-ct1b` centreline) gives identical JSON to the old version (13 nodes, 17 segments, 1 dead end, 1 ramp). 254HQV B1: 4 ramps, 0 dead ends. Notes: `GT H1` had no centreline (`A-Line` = edges, `A-line2` = old lane lines), so the centreline was built by hand as midlines in a copy block `GT H1 CL` (layer `CL-MID`); the "offset halves" of the top run came from 1 m dummy bends in that input, not from the tool; "N07 not joined" is only the plotted virtual corner of a chamfer (not a bug). Backup `tools/_backup/build-network_20261021-104110.ps1`. |
| 2026-10-21 | **Arrow size bug** (user: "arrows too small"). In a drawing flagged imperial (`MEASUREMENT 0`, e.g. 254HQV) loading blocks from a library DWG shrank them 25.4× (S 118 mm instead of 3000). Fix: `MEASUREMENT` set to 1 while loading, then restored, in `place-arrows.lsp` (`_pa-loadlib`), `place-speedbump.lsp` (`_sb-loadlib`) and column-paint `place-column-paint.lsp` (`_cp-loadblk`). Tested on a copy of 254HQV B1: S 450×3000, L/R 750×2677, LSR 1350×4177, same as `arrow-blocks.dwg`. Backups in each `tools/_backup/` (`*_20261021-1051*`). |
| 2026-10-22 | 150TH corrections (user's B1/B2 in `02_son ke vach`): **rule A1** bumps at a T only on the lane inside the turn (`place-bumps.ps1`); bump distance stays 6 m; **no arrows on ramps** (no-paint box filter + `-arrowSkip` in `run-basement.ps1`); **centreline turns = R1500 fillets** (new `fillet-centre.py`, `-clRadius`). B2 re-run vs the user's file: 24/34 bumps and 63/83 arrows identical, rest within 1–2 m around the new connector. Lesson: a helper centreline must meet the aisle with fillet arcs, a touching/crossing line makes no node. |
| 2026-10-22 | User: deliver the DWG only, no PDF. The check PDF and `report.md` stay in the scratchpad for my own check (SKILL.md §2). |
| 2026-10-15 | User: keep wall-columns as columns (103 on CT1 is fine). User: test only one file at a time, never several without permission (added to `SKILL.md` and `CLAUDE.md`). |
