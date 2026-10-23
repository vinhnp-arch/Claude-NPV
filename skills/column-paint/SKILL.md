---
name: column-paint
description: Basement column-paint plans (mặt bằng sơn cột, sơn tên cột tầng hầm, "SON COT" sheets). Places triangles at each paintable column face plus the column tag (B2A / 001) in a copy of the user's DWG, one block "son cot ham N" per level, with a check PDF. Use for "mũi tên / tam giác sơn cột", "ký hiệu vị trí sơn tên cột", "đánh số cột", "tên cột B1A 001". Combine with architecture-cad and parking-arrows.
---

# Column paint: triangles + tags

What one run gives, per level, in a **copy** of the DWG:
- one triangle per paintable column face;
- one tag per marked column (`KHU` = `B2A`, `SO` = `001`);
- everything in block `son cot ham N` on `A-SYMBOL`;
- `check.png`, a check PDF and `report.md`.

**Scope:** triangles and tags only.
- The user does the lobby/core marks (`G1`, `LOBBY`) and the paper-space sheet.
- Not yet done: corner guards (`v1`) and paint elevations.

**Save tokens:**
- **Run** the files in `tools/`; don't read them. Open one only to change it (the rule constants are at the top of `analyse.py`).
- Read `references/03_project-settings.md` only for a project listed there (H2, CT5, 150TH) or when the ACA walls fail.
- Read `01_changelog.md` and `02_training-log.md` only when training.
- Find layers with the helper tools (§1); don't write new scripts.

## Ground rules
- Work on copies. Back up to `_backup/` before changing a file. Never touch `A:\`. Test **one file at a time**.
- When data is missing, write `[Chờ bổ sung]`, `Tài liệu không đề cập` or `Cần xác nhận lại`.
- Keep rules simple; when unsure, place the mark. The user corrects the DWG, and I learn from the diff.
- Follow the office CAD standard (architecture-cad), except: tag text goes on `A-SYMBOL`, and the triangle fill is true colour 212,212,212.

## 1. Settings (find them yourself; ask once for anything you can't find)
| Parameter | What |
|---|---|
| `-level` | level number |
| `-area "x0,y0,x1,y1"` | model window of the level (from the layout viewport) |
| `-columns` | layer(s) of the column outlines (closed, sizes like 600 × 600; nested names `blk$0$layer` allowed). **Include the layer of the round columns (CIRCLEs).** |
| `-walls` | wall outlines and hatches, core walls, ramp edges, plaster `A-Vua trat`. **Not** the aisle edges or parking bays |
| `-grid` | grid axis layers (default `*S-Truc,*A-axis`) |
| `-zones "A:x0,y0,x1,y1;B:..."` | zones from the key plan; with none, use `Cần xác nhận lại` |
| `-label` / `-scale` | tag prefix (default `B<N>`) / scale (default 200) |

Finding the layers (`$py` = `%LOCALAPPDATA%\Programs\Python\Python312\python.exe`; run it without `-I`):
```
powershell -NoProfile -ExecutionPolicy Bypass -File <skill>\tools\prep-inventory.ps1 "<dwg>" "<scratch dir>"   # layouts + viewports, ACA→plain, model.dxf
$py <skill>\tools\inventory.py "<scratch dir>\model.dxf"           # layers per block, closed-outline sizes, extents
$py <skill>\tools\layerinfo.py "<dxf>" "<layer>" x0,y0,x1,y1       # what one layer holds in a window
```
- The run converts ACA `AEC_WALL`s itself (`-EXPORTTOAUTOCAD`). If that fails, step 1b plots the walls instead (automatic).
- **Checking a new wall layer:** run with and without it, and list the columns that lose their marks. A layer that also outlines ordinary columns would "touch" every one of them.
- To name the object at a spot, use `(ssget "_C" p1 p2)` in the core console.

## 2. Run
```
powershell -NoProfile -ExecutionPolicy Bypass -File E:\AI\.claude\skills\column-paint\tools\run-column-paint.ps1 `
  -dwg "<user DWG>" -level 2 -outDir "<scratchpad>\<name>-b2" -area "x0,y0,x1,y1" `
  -columns "..." -walls "..." -zones "A:...;B:..." -outName "<name>"
```
- **Output:** `<name> - son cot.dwg`, `<name> - son cot ham N.pdf`, `check.png`, `analysis.json`, `marks.csv`, `report.md`. The `-outDir` must be a new folder.
- **Several levels in one DWG:** one run per level. Chain them (the next `-dwg` is the previous output), each with its own `-outDir` and the same `-outName`.
- **Before sending:** look at `check.png`, the `CHECK` notes and the PDF. Send the DWG and the PDF, and ask the user to correct the DWG and send it back.
- **Finished results** go in a numbered `NN_son cot\` folder next to the user's drawings, with files `01_`, `02_` …. Never overwrite the user's drawings or an earlier result.

## 3. Rules (constant names in `analyse.py`)
**Faces**
1. One triangle per column face that can be seen from the car park.
2. Wall, room or ramp linework within 400 mm of the middle half of a face → no triangle on that face. Plaster doesn't count. (`BLOCK_MM`)
3. A wall runs ≥ 400 mm out of two **opposite** faces (the column sits in a wall line) → no marks.
   - **3b.** A column **touching** a wall (≤ 50 mm, not plaster), **even at one end** → no triangles and no tag. (`TOUCH_MM`; confirmed on CT5)
4. **Columns indoors aren't numbered.** A face is marked only if the point 500 mm out from it is in the car park. Car park = an open area ≥ 300 m² **and** ≥ 10 % of the largest open area.
   - Open areas are bounded by the walls **and** the column outlines.
   - Openings up to 2.0 m are closed first.
   - A column with no marked face gets no tag. (`PROBE_MM`, `MIN_PARK_M2`, `PARK_FRACTION`, `CLOSE_MM`=1000)
5. A column is an outline up to 3 × 5 m. Bigger outlines on the column layer count as walls. **Round columns** get 4 triangles (N, S, E, W) and a tag, the same as rectangular ones.

**Drawing** (sizes at 1:200; they scale with `-scale`)

6. **Triangle** `son cot tam giac`, 466 × 404. Its tip is the base point and points +Y. It sits centred on the face, with the tip 240 mm from the face.
7. **Tag** `son cot ten`: box 1152 × 1258, base point at the top-left. Attributes `KHU` and `SO` in Arial 400.
   - Default place is upper right: box left edge = column right + 750, box top = column top + 330.
   - If that place is taken, try upper-left, then lower-right, then lower-left.
   - If all four are taken, it goes upper-right and is flagged `CHECK`.

**Numbering**

8. Default (it's `Cần xác nhận lại` for every project):
   - per zone, follow the horizontal grid axes from top to bottom;
   - each column joins the nearest axis within 2.5 m; with no axes, rows are clusters of column centres;
   - snake order (row 1 left → right, row 2 right → left …), starting at `001`.

## 4. Blocks (`blocks/`; the user may edit them)
- `01_son-cot-tam-giac.dwg` → `son cot tam giac`: tip at 0,0 pointing +Y. Outline on layer 0, SOLID fill 212,212,212.
- `02_son-cot-ten.dwg` → `son cot ten`: box top-left at 0,0, wipeout + box, attributes `KHU` and `SO` (Arial, middle-centre).
- When editing a block, keep the base point and the attribute tags. A block already in the drawing takes priority over the library one.

## 5. Training
- **When the user corrects something:**
  1. ask why, briefly;
  2. update the rule in §3;
  3. add a row to `references/01_changelog.md`;
  4. change the constants in `analyse.py`;
  5. check the baselines in `03_project-settings.md`.
- **For a returned DWG:**
  1. export a model-only DXF;
  2. run `$py <skill>\tools\diff-returned.py <edited.dxf> <run>\analysis.json`, which lists the columns and faces the user removed or added and any renumbering;
  3. or score it with `-reference <json>`.
- **Open (`Cần xác nhận lại`):**
  - the numbering rule;
  - whether tags should avoid the traffic arrows;
  - rooms with openings wider than 2.0 m (test with `--close-mm`);
  - H2 columns near the G1 lobby or the ramp that were skipped for no clear reason.
