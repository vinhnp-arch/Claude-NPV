# parking-arrows: manual workflows and tool reference

Normally `tools/run-basement.ps1` does everything (see `SKILL.md`). Use this file when that doesn't fit:
- there is only a PDF;
- the user runs a routine in AutoCAD themselves;
- you need to rerun one step.

All PowerShell tools: `powershell -NoProfile -ExecutionPolicy Bypass -File tools/<tool>.ps1 ...`.
All LISP tools run headless with `accoreconsole.exe /i copy.dwg /s run.scr /l en-US`. **End every `.scr` with a newline.**

## A. From a plan PDF only (no DWG)
1. **Render** the sheet with `pdftoppm -r 150 -f <page> -l <page> -png plan.pdf page` (Poppler is installed). Read it in tiles of about 500 × 450 px of a 2000-px preview.
2. **Scale:** `mmPerPx` = a known grid dimension in mm ÷ its length in px. A0/A1 sheets at 1/200 come out around 84 mm/px.
3. **Trace the network** as JSON; examples are in `../tools/examples/`:
   - `nodes`: `{ "A": ["W","E","S"] }`, listing the **open** directions only (leave dead-end directions out);
   - `segments`: `[fromNode, toNode, ax, ay, bx, by]` along aisle centrelines, in preview px (y down);
   - `deadEnds`: `{x, y, dir (going in), mouthDirs, mouth:{x,y,w}}`;
   - `openings`: other openings, as `{x, y, w}`;
   - `ramps`: `{x, yIn, dirIn, yOut, node}` for an E/W ramp mouth, or `{xIn, yIn, xOut, yOut, dirIn, node}` for any direction (in arrow at xIn/yIn, out arrow at xOut/yOut; `build-network.ps1` writes this form since 2026-10-23);
   - `ref`: `{px, py, mmX, mmY}`, a point with known drawing coordinates, normally X1/Y1 = 0,0.
4. Run `place-arrows.ps1 -network net.json -pagePng page.png -outPng out.png -outCsv out.csv`.
5. Check the PNG: arrows inside the aisles, no turn into a dead end, end pairs not crowding a junction. Then show the user.

## B. Learning from a finished DWG
- `export-markings.lsp` → `ARROWDUMP` writes `arrows.csv` with the arrows already in a drawing.
- Sample drawings (CT2-3) built combined arrows by stacking two bound-xref blocks. Their names end in `1C` (straight, 3000 long, tip at local −X) and `RE` (straight-then-turn, head to local +Y: a right turn unmirrored, left when mirrored). Don't do that any more: one block per pointer.

## C. Tool reference (the order `run-basement.ps1` uses)
| Step | Tool | Main inputs | Output |
|---|---|---|---|
| base point | `export-grid.lsp` → `GRIDBASE` | `*GB-PATTERN*` (default `Truc*`, then `*Luoi*`) | `base.txt` (X1/Y1, model coordinates) |
| centreline | `export-centreline.lsp` → `CLEXPORT` | `*CL-LAYER*`, `*CL-PATTERN*`, `*CL-OUT*` | `centreline.csv` (arcs as 10° chords) |
| ramp hint | same, on the ramp layers | `*CL-LAYER* "*RAMP*,*DOC*"`, `*CL-OUT* "ramps.csv"` | `ramps.csv` |
| edges | `export-edges.lsp` → `EDGEEXPORT` | `*PE-PATTERN*` | `edges.csv` (all layers in the block) |
| paths | `export-paths.lsp` → `PATHEXPORT` | `*PX-LAYERS*`, `*PX-PATTERN*` | `paths.csv` (arcs kept as bulges) |
| columns | `export-columns.lsp` → `COLEXPORT` | `*CE-BLOCK*`, `*CE-LAYERS*` | `columns.csv` (boxes; short side < 3 m, long side < 10 m) |
| network | `build-network.ps1` | `-centreline -ramps -rampMouths -baseX -baseY -x0 -y1 -mmPerPx -width` | `network.json`, `nodes.csv`, `nodes-lines.csv` |
| check picture | `draw-network.ps1` | `-lines -edges -nodes -x0 -x1 -y0 -y1` | PNG |
| arrows | `place-arrows.ps1` | `-network -pagePng -outPng -outCsv` | arrow table (px and mm, type, block, rotation) |
| lane centre + slant | `snap-lanes.ps1` | `-arrows -edges -baseX -baseY -edgeLayer` | arrows moved sideways onto the lane centre, turned parallel to slanted edges |
| columns | `avoid-columns.ps1` | `-arrows -columns -baseX -baseY` | arrows shifted along the lane off columns |
| paint | `paint.ps1` | `-paths -columns -edgeLayer -clLayer -noPaint -oneWay -network -baseX -baseY [-roadMode straight\|local] [-edgeInset]` | `paint.csv` (polylines: piece, kind, x, y, bulge) |
| draw arrows | `place-arrows.lsp` → `PLACEARROWS` | `*PA-CSV* *PA-BASE* *PA-GROUP* *PA-LAYER* [*PA-LIB*]` | one block per pointer, grouped in `mui ten ham N` |
| draw paint | `place-paint.lsp` → `PAINTPLACE` | `*PP-CSV* [*PP-LAYER*]` | polylines on `A-Paint` (creates the layer and `ROAD_1800_1800` if missing) |
| hide source | `hide-source.lsp` → `HIDESOURCE` | `*HS-PATTERN*` | source block + its direct entities on Defpoints |

**`PLACEARROWS` run interactively by the user:**
1. `APPLOAD` `place-arrows.lsp`, then type `PLACEARROWS`.
2. Pick the CSV.
3. Pick the X1/Y1 grid intersection.
4. Type the basement number.

It only adds objects, runs as one UNDO step, and stops if `mui ten ham N` already exists.

**Arrow table columns:** `x, y` (preview px), `dx, dy`, `type`, `why` (which rule), `travelDeg`, `block`, `rotDeg` (= travel − 90), `lenMM`, `X_mm, Y_mm` (arrow **centre** relative to X1/Y1). After snapping, also `aisleW_mm`, `lateral_mm`, `snap`.

**Constants** (change them when the user changes a number):
- `place-arrows.ps1`: `BEFORE_MM` 8000, `SHORT_M` 26, `MIDLEN_M` 40, `GAP_M` 10, `SHORTEND_MM` 5500.
- `build-network.ps1`: `STAGGER_MM` 5000, `NODE_REACH_MM` 6500, `CHAMFER_MM` 12000.
- `paint.ps1`: `COL_TOL` 15, `STUB_STEP` 5, `TAPER_MM` 1000.
- Bump size (MID 800, DEPTH 390, LEN 1600) in `place-bumps.ps1`, `place-speedbump.lsp`, `run-basement.ps1`.

## D. Crosswalks and speed bumps: tool details (moved from SKILL.md 2026-10-21)
- **Crosswalks:**
  - **Purpose:** connect island to island, so every parking area has a walking path to an escape stair or lift core.
  - **Size:** 5000 wide → 21 bars; 5500 → 23.
  - **Drawing one:** `CROSSWALK` asks for a point on one boundary, then Perpendicular to the other.
  - **Headless:** use `*CW-PAIRS*`. AutoCAD 2027 `ARRAYRECT` from LISP asks for **rows first**, so the array is built along +Y and then rotated.
  - **`CWEXPORT`** writes `crosswalks.csv`: both boundary ends, the middle, the span and the bar count, plus loose (exploded) bars. It looks one level down, because the array holds an item block that holds the bar.
  - The user's test files come with crosswalks already placed (since 2026-10-16).
- **Bumps in the one run:** `run-basement.ps1` exports the crosswalks → `place-bumps.ps1` (rules A0, A, B, C → `bumps.csv`) → `SPEEDBUMP` with `*SB-CSV*`. All bumps go into one block, `go giam toc ham N`, at the grid base.
- **Bump block:**
  - Measure a block with ZOOM E, not from its module insert points. The insert points misled us once by about 270 mm.
  - The old sample size (2273 × 340) is in `tools/speedbump-block.dwg`.
- **Manual bumps (no turn rule):** load `export-crosswalks.lsp` + `place-speedbump.lsp`, then run `SPEEDBUMP`. It places bumps for every crosswalk array, is safe to re-run, and flags lanes narrower than the bump.
- **Bump rules from the user's CT5 file:**
  - The junction distance in the user's file was 5.1–8.8 m.
  - Near the ramp, bumps at 5.7 m and 11.8 m were deleted and one at 18.7 m was kept.
  - "Too close to the previous turn" has no distance yet: CT5 #7 at 13.6 m was deleted, but five bumps at 13.5–13.9 m were kept.
- **Learning from a finished DWG** (section B) works for bumps too: compare the user's `go giam toc` inserts with `bumps.csv`.
