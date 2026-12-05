# 10 — AutoDim: ceiling fixtures (v2, 2026-11-18)

Puts the chain dimensions on a ceiling / lighting plan automatically. For every room or shop bay and each direction:
- **Main chain:** wall face → every fixture row it can reach → wall face.
- **Secondary chain** (only when needed): for fixtures the main chain can't reach without crossing a WC, stair or wall. It is anchored to one wall or column and stops at the last fixture.

Fixtures counted: downlights, AC cassettes / fan coils, smoke detectors (báo cháy) and sprinklers (chữa cháy).

**Changes the drawing: only a COPY.** The runner copies the user's DWG into a new output folder and adds dims and error circles there. It also nudges fixtures by up to 2.5 mm (R9). The original is never opened for writing. Nothing is deleted. The only change to the user's own dims is R8: a hand dim spanning a missing detector or sprinkler is shortened to it, and a new dim continues the chain.

## How to use it (Claude runs it; headless, AutoCAD does not need to be open)
```
run-autodim.ps1 -dwg "<plan.dwg>" -outDir "<new empty folder>"
```
Output in `-outDir`:
- `<name> - autodim.dwg`: the copy with the dims and the error circles.
- `<name> - autodim - <layout>.pdf`: one per layout that got dims, plotted with the layout's own page setup.
- `errors.csv`: drawing errors (misaligned fixtures), with layout, position, fixture type and misalignment in mm.
- `fixes.csv`: fixtures nudged by R9 (position, move in x / y in mm, model space or inside a block).
- `check.png`: red/magenta main chains, green secondary chains, cyan stairs, blue tags, red circles for errors.
- `dims.csv`, `chains.json` and `report.md`.

**The walls must be in the drawing.** If no wall, column or glass face is found at all, the run **stops** before placing anything and lists the xrefs that didn't load, with their saved paths. `-allowNoWalls` goes on anyway, giving chains fixture to fixture with open ends.
- CT3 TMDV (2026-11-18): both floor-plan xrefs point to drive A:\, which Claude may not read.
- Fix: bind the xrefs into a copy (XREF → Bind → Insert), or copy the xref files out of A:\ yourself.

Rooms that already have dims are **skipped**, except that missing detectors and sprinklers are added into the existing chains (R8). `-ignoreExisting` dimensions everything from scratch.

## Where the dims go (user decisions 2026-11-17 / 18)
- **On the layout (paper space)**, not in the model. Each part of the model goes to the layout whose main (biggest) viewport shows it. CT2: tầng 1 → Layout1, tầng 2 → Layout2.
  - Model space is used only when the drawing has no layout viewport.
  - A bay that isn't shown in any viewport is not dimensioned, and is listed in the report.
- **Dim style:** the drawing's own style on its layouts if it already has dims there (follow the drawing). Otherwise **`A layout 1-<viewport scale>`**.
  - If that style is missing, AutoDim creates it from the office `A 1-<scale>`, with DIMSCALE 1 and DIMLFAC <scale>, so it measures real mm through the viewport.
  - The report says when a style was created.
- **Layer:** the drawing's own dim layer if it already has dims, otherwise **`A-Dimension`** (created with colour 8 if missing).
- **Text height: 1 mm printed by default.** It is an override on the tool's dims only, so the style isn't changed. `-textHeight 0` uses the style's own height.
  - The user confirmed 1 mm knowing the trade-off: about 4 pt type on A1, 0.5 mm on A3 half-size prints, half the office 2.0 mm.
  - Measured on CT2 (v1): numbers touching something were 46 at 1 mm, 152 at 1.5 mm and 277 at 2 mm.
- **Error circles:** on layer **`A-Symbol`** (the office layer for symbols, tags and callouts), 4 mm radius on paper, coloured **red** (colour 1 + true colour 255,0,0) so they print red in the PDF (user, 2026-11-18).
  - Some layouts plot with a CTB that prints colour 1 black (CT5: `InA1 - HGC - PCCC.ctb`), and CT5's own `A-Symbol` prints pale. A true colour still prints as itself.
  - This colour override is on the temporary markers only. Delete them once the drawing is corrected.

Override with `-space model|paper`, `-layout`, `-style`, `-layer`, `-scale`, `-textHeight <mm>`.

## Rules
| # | Rule | Default / setting |
|---|---|---|
| R1 | Fixture = block on the fixture layers (top level), plus blocks found **by name at any depth**: detectors `ĐẦU BÁO*`, sprinklers `*Sprinkler*`, downlights nested in containers `AV-E-Den*`. The measured point is the **block insertion point**: the user snaps AC cassettes there. A fixture's outline uses only its **visible** parts, because a fan coil block holds 7 size variants and only one is on. | `-fixtures "AV-E-LT-*,AV-M-HVAC-THIET BI*,ARCHVN-AC THIET BI*"`, `-fixtureBlocks "ĐẦU BÁO*,DAU BAO*,*Sprinkler*,*Sprinker*,AV-E-Den*"` |
| R2 | Zone = room outline (`A-DoDienTich`). Without outlines (CT2), fixtures ≤ 2.5 m apart with no wall between them form one bay. | `-rooms` |
| R3 | **Rows:** fixtures closer than **100 mm** along the measured direction are **one point at their midpoint** (user, CT2 point 4). This holds even for offsets up to 100 mm: the user confirmed that CT5 tầng 2 detectors 75–112 mm beside the light rows are errors (2026-11-18). A spread above 5 mm is a **drawing error**: the odd fixture(s) are circled on the layout and listed in `errors.csv`. | analyser `--merge 100 --error-min 5` |
| R4 | **Line position**, ranked in the user's order. Candidates are the gaps between fixture rows (middle and quarter points) and 600 mm beside the outer rows, inside the room or bay. | |
|  | 1. **Both ends on a wall or column face.** An end on a stair's own enclosure doesn't count (point 3). A shopfront line counts only as a fallback (R5d). | |
|  | 2. **Crosses nothing:** stairs (found by their treads: 6+ equal lines 180–400 mm apart), ceiling tags and labels on the layout (`CT-05 / H+3350`), AC units and fan coils, small columns, or another dim line alongside (points 1, 3, 4). | |
|  | 3. **Reaches the most fixture rows.** Walls on the line split it, and the part with the most rows becomes the main chain (point 2). | |
|  | 4. **Reaches the room's main walls** (longest span) rather than stopping at a stair room or other enclosure (point 3). | |
|  | 5. Not running along a wall or façade line. | |
|  | 6. **Near the room's central gap**, in 1.5 m steps. | |
|  | 7. Not crossing a small fixture symbol, then nearest the centre. | |
|  | The numbers never move the line. | |
| R4d | **Numbers** are placed after all lines are fixed. Each takes the first free spot: centred above, centred below, then slid along the line up to 600 mm. Free means clear of fixtures, walls, columns, stairs, tags, every printed line (grid axes, `Defpoints` and hatches excepted), the dim lines and the numbers already placed. | `--text-height`, `--linework-skip` |
| R5 | Chain ends = the nearest wall, plaster, glass or room-outline face from the end rows, at most 6 m away. | `-edges` |
| R5b | Glass façade: end on the mullion's inside (room-side) face (user 2026-11-17). | |
| R5c | Next to a column within 300 mm of the line: end on the column's plaster face (user 2026-11-17). | `--column-near 300` |
| R5d | Shopfront fallback: with no wall within 6 m, end on the innermost glass, shop-door or slab-edge line. | `--facade` |
| R6b | **Secondary chain** for rows the main chain can't reach (point 2). It gets its own clear line, ranked like R4. It is anchored to the wall or column face on the **far side** (else the near side) and **stops at the last fixture**. | |
| R7 | Skip a room and direction already dimensioned (an existing chain shares at least 50 % of the points). | `-ignoreExisting` |
| R8 | Fill an existing chain with missing detectors / sprinklers: the user's dim is shortened (same object) and new dims continue on the user's line, layer and style. Lights the user left out stay out. | analyser `--no-fill` |
| R9 | **Snap fixtures to whole 5 mm** (user 2026-11-23: `899 \| 901` → `900 \| 900`). In each chain, fixtures are **moved** (at most 2.5 mm per axis) so every fixture-to-fixture dim ends in 0 or 5. **Wall-to-fixture end dims are rounded too** (user, 2026-11-23, after the CT2 examples): the 5 mm grid starts from the wall / column face. Where the bay's own size isn't on 5 mm (CT2: 5,058 mm), only one end can be round; the tool rounds the one needing the smaller moves. The cost of this: whole rows shift by up to 2.5 mm, and lights centred in a bay can end up off-centre (`687 \| 900 \| 900 \| 687` → `690 \| 900 \| 900 \| 685`). A merged R3 group moves as a whole, so its circled error stays. Moved fixtures are listed in `fixes.csv`. | analyser `--snap 5` (`0` = off) |
|  | Fixtures are found by insertion point, because handles change in Export to AutoCAD. A fixture in model space is moved with MOVE (attributes follow). One inside a container block (e.g. CT3 `tầng 2`, `den t1`) is moved inside the block definition. That is done only when the container is used **once**; otherwise, and for fixtures nested deeper, it stays put and isn't snapped. | |

Faces count only if they are horizontal or vertical within 0.5°. Rotated or curved layouts are not dimensioned.

## Results
**CT2 Mặt bằng trần TMDV new (2026-11-18, v2)**, 2 floors, 1,428 fixtures, 72 bays:
- The four rooms the user corrected now come out where the red lines were drawn:
  - Point 1: the line keeps off the stair.
  - Point 2: one clear line beside the WC, top wall → shopfront.
  - Point 3: the line between the two stairs, main wall → main wall.
  - Point 4: the lines through the central gaps; the 22 mm sprinkler/detector pair merged as `911 | 889` and circled.
- 143 chains (142 main, 1 secondary) and 1,093 dims, on Layout1 (565) and Layout2 (528), style `A layout 1-200` (already in the file), layer `A-Dimension`, 1 mm text.
- 3 lines still cross something: fixtures that sit over a stair. 44 of 1,093 numbers still touch something.
- 34 misaligned fixtures circled.

**CT3 Mặt bằng trần TMDV (2026-11-18)**, run after the user bound the two floor-plan xrefs; 2 floors, 1,499 fixtures, 75 bays:
- 152 chains (150 main, 2 secondary) and 1,089 dims, on Layout1 (541) and Layout2 (548), style `A layout 1-200`, layer `A-Dimension`, 1 mm text.
- 6 misaligned fixtures circled (1 on Layout1, 5 on Layout2).
- 8 lines still cross a stair: the stair-hall downlights that sit between two stair flights (Layout1 `L259`–`L261`, `L279`; Layout2 `L50`).
- 73 of 1,089 numbers still touch something.
- The bound file brings in other floors and sections outside the viewports. Their stairs are found too, but they don't affect anything.

**CT1 Tầng 1** (hand dims as answer key): v2 matches 84.3 % of the tool's points to a hand point and finds 92.9 % of the hand points (v1: 87.8 % / 95.4 %).
- The drop comes from the new wall-split rule: 9 secondary chains where the CT1 hand dims ran straight across.
- No drawing errors found in CT1.

## Files
| File | What it does |
|---|---|
| `tools/run-autodim.ps1` | Runs everything: copy → Export to AutoCAD → model DXF → layout probe → paper-space DXF per layout → analyse → place → PDFs → report |
| `tools/analyse_ceiling.py` | Read-only: fixtures, bays, faces, stairs, tags, rows and errors → chains, numbers, circles (`dims.csv`, `errors.csv`). `--debug-zone L883` prints how one bay's line candidates rank. |
| `tools/place-dims.lsp` | `ADPLACE`: draws the `new` rows as `DIMLINEAR` on the row's layout, shortens dims in `move` rows (R8), draws `circle` rows; one UNDO step; restores the user's settings |

## Lessons (core console)
- **`DIMLAYER` beats the current layer.** CT1 has `DIMLAYER = A-Dim`. `ADPLACE` sets it to the target layer and restores it afterwards.
- `(command)` can't be wrapped in `vl-catch-all-apply`. Count successes by checking that `entlast` changed.
- A DIMENSION's end points can be moved with `entmod` (codes 13/14) + `entupd`. The value updates by itself.
- Paper space can be exported per layout: `CTAB` + `PSPACE` + `DXFOUT` of the layout's objects except viewports.
- **Dynamic blocks keep every variant.** Hidden parts have the `invisible` flag, so outlines are measured from visible parts only.
- **Each layout's own sheet viewport is skipped.** It shows paper space itself (view centre = its centre, 1:1). Its ID isn't always 1 on layouts that aren't current, and its size follows the zoom the layout was saved with. CT2 / CT3 Layout2 were saved zoomed out, so it became the "biggest viewport" and tầng 2 got no dims (fixed 2026-11-18).
- **A block on a fixture layer bigger than 4 m a side is a container, not a fixture.** The tool looks inside it, and blocks on fixture layers in there count as fixtures. On CT5 tầng 2 the whole lighting layout is one 105 × 53 m block on the light layer: its outline blocked every line and number.
- The layout PDF uses the layout's own page setup: `-PLOT` `N` `<layout>` `""` `DWG To PDF.pc3` `<file>` `N` `Y`. CT2 Layout2's setup centres the plot.

## Open items
- Fixtures sitting over a stair (CT2 `L210`, `L422`) can't get a line that avoids the stair. They are listed as CHECK in the run log.
- If a drawing's room outline isn't on the mullion's inside face, add the mullion layer to `-edges`. The name differs per project: on CT1 it is `4` in the glass-wall xref.
- Next scope (user, when ready): exterior / grid dims, as in Revit AutoDim (`revit-tools/12_autodim`).
