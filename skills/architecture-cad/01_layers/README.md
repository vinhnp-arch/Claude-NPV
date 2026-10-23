# 01 — Layers

Source: written table "Đặt tên các lớp theo cấu kiện và các nét vẽ kỹ thuật (Layer)" in `CAD STANDARD.dwg`.
**Only these layers are allowed** (plus `0` and `Defpoints`). Any other layer is a QA error.

**Printed weight = CTB pen weight** (`InA1 - HGC.ctb`, user decision 2026-10-13). The lineweight column in the source DWG's written table is **outdated**. It's kept below for reference only.

| Layer | Use | Linetype | Colour (ACI) | **Plot weight (mm), standard** | Old table value (outdated) |
|---|---|---|---|---|---|
| `A-COLUMN` | Columns | Continuous | 1 | **0.25** | 0.35 |
| `A-WALL` | Walls | Continuous | 7 | **0.25** | 0.35 |
| `A-LINE1` | Main / heavy lines | Continuous | 4 | **0.30** | 0.20 |
| `A-SYMBOL` | Symbols, tags, callouts | Continuous | 3 | **0.25** | 0.13 |
| `A-LINE2` | Secondary lines | Continuous | 5 | **0.09** | 0.13 |
| `A-TEXT` | All text | Continuous | 2 | **0.05** | 0.09 |
| `A-DIM` | Dimensions | Continuous | 8 | **0.15** | 0.09 |
| `A-HIDDEN` | Hidden / overhead lines | DASHED | 9 | **0.00** (thinnest) | 0.09 |
| `A-DOOR` | Doors | Continuous | 6 | **0.30** | 0.05 |
| `A-MATERIAL` | Material hatches | Continuous | 8 | **0.15** | 0.05 |
| `A-MATERIALS` | Material hatches (2) | Continuous | 8 | **0.15** | 0.05 |
| `A-AXIS` | Grid / axis lines | CENTER | 251 | **0.09**, 50% screen | 0.05 |
| `A-INTERIOR` | Interior / furniture | Continuous | 148 | **0.09** | 0.05 |
| `A-PAINT` | Floor paint: basement aisle stripes (sơn kẻ vạch) | Continuous | 42 (true colour 187,150,2) | **0.09** (stripe width comes from the polyline width) | (added 2026-10-15) |

`A-PAINT` was added by the user on 2026-10-15 (14th layer). Its colour matches the paint layer `0-ke vach 2` of the sample `CT2-3 - Chi tiet son ke vach.dwg`. The tools are in skill `parking-arrows` (`paint.ps1`, `place-paint.lsp`).
**Allowed exception:** boundary stripes carry an object colour of 8 (grey), copied from the sample, while centreline stripes stay ByLayer. Don't report these as errors.

Printing is in colour (each object prints in its own colour).

## Rules
- Objects: colour, linetype and lineweight = **ByLayer**. Colour drives the printed weight through the CTB, so never override colour per object.
- Layer `0` is for block definitions only; nothing is drawn on `Defpoints`.
- Layer names are written as above (AutoCAD ignores case, so `A-Wall` = `A-WALL`).

## Script — `create-layers.lsp`
Command **`OFFICE-LAYERS`**: creates any missing standard layers and loads CENTER / DASHED from `acadiso.lin`.
- **Never changes existing layers.** It lists the ones whose colour or linetype differ from the standard so you can decide.
- New layers get the CTB weight as their layer lineweight, so the screen display (LWDISPLAY) matches the print.
- Whole run = one UNDO step.
