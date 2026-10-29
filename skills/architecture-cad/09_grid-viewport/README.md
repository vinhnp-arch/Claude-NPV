# 09 — Grid bubbles at viewport edges (`TDV`)

Revit-style grid heads for AutoCAD sheets. The grid comes in as an **xref**; the viewport cuts it off, so the bubbles are lost. `TDV` puts a grid bubble (`TRUCDV`) with the grid name **just outside the viewport edge, in paper space**, on every grid line that leaves the viewport. The bubble always prints at the same size (grid name 3.0 mm), whatever the viewport scale.

**Changes the drawing: YES.** It only adds bubbles and short leader lines in paper space. The xref, the model and the viewports are not touched. One run = one UNDO step.

## How to use it
1. `APPLOAD` → `09_grid-viewport\grid-viewport.lsp` (or add it to the Startup Suite).
2. Open the **layout** tab with the viewports.
3. Type **`TDV`**. A dialog opens:
   - **Grid xref**: drop-down list of the xrefs in the drawing (unloaded ones are marked).
   - **Grid layer**: drop-down list of the layers in that xref that hold lines, with the number of lines, most first. The saved layer (default `A-AXIS`) is preselected.
   - **Pick a grid line <**: pick one grid line through a viewport instead; it sets both the xref and the layer.
   - Bubble block, sides, gap, text height, leader line.
4. Click **All viewports on this layout** or **Select viewports <**.
5. A message box shows the result: bubbles per viewport, grids without a name (`?`), old TDV bubbles replaced. If nothing was placed, it says why (block missing, xref not loaded, wrong layer, no grid line crossing the edges, and so on).

`-TDV` does the same on the command line (no dialog): type the xref name or number, `P` to pick, `S` for settings.

**After moving, resizing or rescaling a viewport, run `TDV` again.** It deletes only the bubbles it made itself for that viewport (tagged with xdata `AV_TDV` + viewport handle) and places new ones. Anything drawn by hand stays.

## What it needs
- Block **`TRUCDV`** defined in the sheet DWG (office symbol, `06_symbols`). Its size is read from the block itself: the scale is set so the first attribute prints at the chosen height, and the bubble is centred on its circle.
- **No bubble block in the file?** In the dialog, type a name in *Bubble block*, check the *New block shape* boxes and click **Create block**. `-TDV` asks *Create one? [Yes/No]*. The new block is the user's grid head (drawing sent 2026-10-26): **circle R16, four cross lines 10 long outside the circle (top, bottom, left, right), grid name 10 high** (attribute `GRID`, Arial, middle centre; the `Arial` style is created if missing). Everything is on layer 0, so it takes the colour of `A-SYMBOL`. Like any bubble block, it is scaled so the name prints at *Text height* (3.0 mm → circle R4.8 mm, lines 3 mm on paper). With the cross on all four sides, no rotation is needed. An existing block with that name is never replaced.
- Layers `A-SYMBOL` (bubbles) and `A-AXIS` (leader lines), unlocked. Run `OFFICE-LAYERS` if they are missing.
- The grid xref must be loaded and placed in model space. It may be nested: inside another xref, inside an ordinary block, or both (e.g. sheet > plan xref > block > grid xref), up to 8 levels. You can choose either the grid xref itself or the xref that holds it.
- In the xref: grid lines as `LINE` or straight polyline segments on the chosen layer. ACA column / layout grid objects are not read (the result box says so): use Export to AutoCAD on the grid drawing first. Each grid name is taken from the bubble (any attributed block, or a short text) sitting on the line's extension at one of its ends. Broken grid lines (several pieces on one line) count as one grid.

## Settings (in the dialog, or `-TDV` → `S`; saved in the drawing)
| Setting | Default | Meaning |
|---|---|---|
| Layer | `*A-AXIS*` | Grid-line layer(s) inside the xref, wildcards ok (xref layers look like `XREFNAME\|A-AXIS`) |
| Block | `TRUCDV` | Bubble block |
| Sides | `TBLR` | Sides that get bubbles: T top, B bottom, L left, R right. The side is judged from the grid's direction, so a mostly horizontal grid counts as L/R |
| Rotation T / B / L / R | 0 / 0 / 0 / 0 | Bubble block rotation in degrees on each side (dialog: the box under each side). For a `TRUCDV` whose stub line points up: Top 180, Bottom 0, Left 270, Right 90 makes every stub point at the viewport. The grid name always stays upright |
| Gap (distance edge → grid head) | 5 | Paper mm between the viewport edge and the grid head. Type it, or click **Pick <** (dialog) / answer with two points (`-TDV` → `S` → `Gap`) to measure it on the sheet. The bubble is pushed out so that the part of the block nearest the viewport (circle or stub line) ends exactly where the leader ends: the line is continuous from the grid to the bubble |
| Leader | Y | Short `A-AXIS` line from the edge to the bubble |
| Height | 3.0 | Printed grid-name height, mm (standard: grid names 3.0) |

## What it does and doesn't do
- Twisted viewports, any scale, and clipped viewports (polyline or circle outline) are supported. A viewport that is not a plan view (3D, elevation) is skipped.
- A grid whose end lies **inside** the viewport gets no bubble at that end: the xref's own bubble is already visible there.
- Grid layers that are frozen, off, or frozen in that viewport are skipped.
- Rotation is per side, not per grid. On a grid that is skewed on the paper (not horizontal or vertical), the stub keeps the side's rotation, so it meets the leader end but not exactly along the grid line.
- Bubbles of grids that lie very close together can overlap. Move them by hand, but a later `TDV` run on that viewport puts them back.
- Bubbles are not linked live to the viewport. Re-run `TDV` after changes.
- Skipped (not handled): MINSERT grids and arc / curved grids.

## Tests (2026-10-26, AutoCAD 2027 core console, scratchpad copies only)
Synthetic grid xref (A–F, 1–5, diagonal X, text-labelled G, a grid in two pieces), placed rotated 15°, and a layout with a 1:100 viewport, a 1:200 viewport twisted to the grid, an L-shaped clipped 1:150 viewport and the template viewport.
- All 13 grids found and named. 42 bubbles placed, each on its grid line outside the edge (checked on the PDF plot). The full-grid template viewport got none (correct).
- Re-run after rescaling a viewport and setting Sides = `TL`, Gap = 3: old bubbles replaced (none left behind), the hand-drawn object kept, settings saved in the drawing.
- v2 (same day, after the user reported "doesn't do anything"): dialog with drop-down lists, a result message box, and a clear message on every path that used to end silently. Bug fixed: an xref whose file can't be found counted as "loaded" (0 lines, confusing message); it now reports "not loaded". Re-tested headless: missing xref → "not loaded"; present → 42 bubbles; wrong layer → list of the xref's layers with lines.
- v3 (same day; the user ran v2 on a real sheet, it worked): rotation per side, and the line now runs on into the bubble. Tested headless with a stub-style `TRUCDV` and rotation 180/0/270/90: 42 bubbles, every stub points at its viewport and meets the leader end; names upright (checked on the PDF plot).
- v4 (same day; user: does not work when the grid xref is inside another xref): reproduced with the grid xref inside a block inside the plan xref ("not placed in model space"). The search only went through xrefs; it now also goes through ordinary blocks. Re-tested: direct xref 42 bubbles; sheet > plan > grid 44; sheet > plan > block > grid 39 (by the grid name or the plan name), all on their grid lines on the plot.
- v5 (same day; user wants an option to make the bubble block when the file has none): Create block (dialog button / `-TDV` prompt). Tested headless on a sheet without `TRUCDV`: block created (circle 8, stub 4.5), 42 bubbles placed with rotation 180/0/270/90, stubs connected; a second create with the same name left the block unchanged.
- v6 (same day; user: pick the distance from the viewport, auto block should look like their drawing): Create block now makes circle R16 + 4 cross lines 10 + name 10 high; distance can be picked on screen. Tested headless on a sheet without `TRUCDV`: block definition exactly R16 / lines 10 / text 10; 42 bubbles; on the plot the line tip sits 7.8 mm from the edge with Gap = 8 (line thickness), circle R ≈ 4.7 mm (expected 4.8).
- Not yet tested: the dialog itself (it can't open in the core console) and the `Pick` option in full AutoCAD, and a real office sheet with the real `TRUCDV`. **Cần xác nhận lại** on the first real project.
