---
name: parking-arrows
description: Basement car-park markings (sơn kẻ vạch hầm) in one run per basement. Places direction arrows (S / L / R / LR / LS / RS / LRS), aisle boundary and centreline paint, and speed bumps into a copy of the user's DWG with a check PDF, using rules trained with the user (CT1, CT5, TH). Use for parking-aisle arrows ("mũi tên chỉ hướng / dẫn hướng"), aisle paint ("sơn tim đường", "sơn đường giao thông", "kẻ vạch"), speed bumps ("gờ giảm tốc"), crosswalks, markings for a tầng hầm / Hầm N, or "where would you put the arrows". Combine with architecture-cad.
---

# Basement markings: arrows, aisle paint, bumps

What one run gives, per basement, in a **copy** of the DWG:
- arrows grouped in block `mui ten ham N`;
- bumps grouped in block `go giam toc ham N`;
- stripes on `A-Paint`;
- the source traffic block moved to Defpoints;
- a check PDF and `report.md` (both for my own check; they stay in the scratchpad).

**Save tokens:**
- **Run** the files in `tools/`; don't read them. Open one only to change it (the constants are listed in `02_manual-workflows.md` §C).
- Read `references/03_project-settings.md` only for CT1, CT5 or TH.
- Read `02_manual-workflows.md` only for PDF-only jobs, a single step or the AutoCAD routines.
- Read `01_changelog.md` only when training.

## Ground rules
- Work on copies. Back up to `_backup/` before changing a file. Never touch `A:\`. Test **one file at a time** (never several without permission).
- When data is missing, write `[Chờ bổ sung]`, `Tài liệu không đề cập` or `Cần xác nhận lại`.
- **Keep rules simple; when unsure, place it** (user, 2026-10-19). Deliver, the user corrects, and I learn from the diff. Ask only when a correction shows no pattern, in one short question.
- Follow the office CAD standard (architecture-cad). Allowed exceptions: the colour-8 boundary stripes and the source block on Defpoints.

## 1. Ask first, in one message
| Ask | Parameter |
|---|---|
| Basement number | `-level` |
| Centreline layer / aisle boundary layer / the block holding both | `-clLayer` / `-edgeLayer` / `-trafficBlock` |
| Column grid block | `-columnBlock` |
| Ramp location, and **which end is on this level** if the ramp sits inside an aisle | `-rampLayers` or `-rampMouths "X,Y,DIR"` (+ optional `-noPaint` box) |
| One-way aisles (the user decides; never guess) | `-oneWay "x,y;..."` |
| Floor drain / manhole blocks | not wired yet (`Cần xác nhận lại`) |

Find these yourself:
- base point = grid X1/Y1 (automatic; use `-gridBlock` if needed);
- ramp layer = `A-Ramp*`;
- no-paint boxes are automatic: one per ramp outline, pieces under 3 m apart merged.

If you set a box by hand, take its length from the ramp **hatch** and its width as the aisle edges ±50 mm.

If the user doesn't know an item, carry on and mark it `Cần xác nhận lại`.

## 2. Run
```
powershell -NoProfile -ExecutionPolicy Bypass -File E:\AI\.claude\skills\parking-arrows\tools\run-basement.ps1 `
  -dwg "<user DWG>" -level 2 -outDir "<scratchpad>\<name>" -columnBlock "..." -rampLayers "*RAMP*,*DOC*"
```
- **Options:** `-skipArrows`, `-skipPaint`, `-skipBumps`, `-keepSource`, `-arrowLayer` (default `A-SYMBOL`, `Cần xác nhận lại`), `-bumpSkip "x,y;..."`, `-arrowSkip "x,y;..."` (arrow centres to leave out, 3 m), `-clRadius` (default 1500; 0 = keep the drawn turns), `-columnLayers`.
- **Adding a missing centreline yourself** (the user allowed it on 150TH B3): put LINEs/ARCs on `A-line1` in an extra block `<trafficBlock> fix` at 0,0 and use `-trafficBlock "<name>*"`. A stem must **stop short of the aisle it joins and meet it with R1500 arcs** like the user's own lines; a line that touches or crosses another makes no junction.
- **Rules for `-outDir`:** use a new folder every run (an open output DWG blocks a re-run). Each AutoCAD step has a 15-minute limit.
- **Several levels in one DWG:** one level at a time, each with its own `-outDir` and with:
  - `-area "x0,y0,x1,y1"`;
  - that level's `-trafficBlock`, `-gridBlock` and `-rampPattern`;
  - the same `-outName`.

  Chain them (the next `-dwg` is the previous output).
- **The centreline must be continuous through junctions.** Unjoined or jogging pieces make no junction: flag them and ask the user to join them.
- **Check before sending:**
  - `network-check.png`: every junction, corner, dead end and ramp is there;
  - the `CHECK` lines in `report.md`;
  - the PDF, including a close-up of each ramp.

  **Deliver the DWG only, no PDF** (user, 2026-10-22). Ask the user to correct the DWG and send it back.

## 3. Arrow rules
**Type**
1. A pointer shows **every move possible at the next junction** (T from the stem = LR; with straight too = LRS).
2. **Never point a turn into a dead end.** A dead-end zone (finger, notch, stub) gets an in arrow (S) and an out arrow.
   - **2b.** The out arrow is a turn pointer for the moves at the zone's mouth.
3. **Ramps:** one arrow in, and one arrow out (a turn pointer for the junction it reaches). **Never an arrow on the ramp** (user 2026-10-22): arrows inside a no-paint (ramp) box are dropped automatically; others the user removes go in `-arrowSkip`. The pair sits midway between the junction and the ramp mouth, ±1500 mm either side of the centreline. This works for ramp mouths facing **any** direction (N/S added 2026-10-23; before that only E/W, N/S was "CHECK BY HAND").
4. Two junctions **under 5 m apart**, joining from opposite sides, count as one crossroads (LRS).

**Position**
5. **Keep right**, one pointer per lane; the centreline is on each arrow's left.
6. Turn pointer centre about **8 m before** the middle of the crossing aisle. At corners: before the bend.
7. **Runs of 26 m or more:** a pair at each end, side by side. The arriving lane gets the turn pointer, the leaving lane gets S.
8. **Runs under 26 m:** one pair in the middle.
9. **Runs over 40 m:** also an S pair in the middle.
10. At least **10 m** between arrows in the same lane. A dead-end pair goes in the middle of the zone.
11. **Rule 14:** shift an arrow along its lane off columns, floor drains, manholes, crosswalks and bumps (up to 4 m, using the real block length). Bay entrances, crossings and doors don't count. Arrows never overlap.
12. **Rule 15:** the arrow **stem** sits on the lane centre line: a quarter of the aisle width in from the real edge. Turn heads stick out.
    - **15b.** On a slanted aisle, the arrow is parallel to the boundary.
13. **Rule 16:** never at the mouth of an opening; shift past it.
    - A long run's middle pair that can't shift is dropped.
    - A blocked short-run middle pair becomes end pairs about 5.5 m from each junction.

**Drawing:** one block per pointer, from `tools/arrow-blocks.dwg`:
- lengths: `S` 3000; `L`, `R`, `LR` 2677; `LS`, `SR`, `LSR` 4177 (`SR` = RS);
- base point at the middle of the stem foot, pointing +Y; rotation = travel − 90°.

## 4. Paint rules (detail "CHI TIẾT SƠN TIM ĐƯỜNG VÀ ĐƯỜNG GIAO THÔNG")
- **Layer** `A-Paint` (colour 42 / true colour 187,150,2).
  - Boundary: **200 mm** solid, colour 8.
  - Centreline: **150 mm** dashed 1800/1800 (`ROAD_1800_1800`), restarting at every bend; ByLayer yellow, white (7) on one-way aisles.
- **Every centreline turn is one fillet of R1500** (user 2026-10-22), corners and T mouths alike (`fillet-centre.py`, run by `run-basement.ps1`). Jogs between parallel lines (S-bends) and turns with no straight on one side stay as drawn and are listed as `CHECK`.
- **Centreline always midway between the boundaries.** `recentre.ps1` moves the exported and the painted centreline there first; LINE and ARC pieces move together.
- **Road width** **5500** between stripe centres (stripe centred on the boundary). Where a column is in the way, **5300**.
  - Each straight side is all 5500 or all 5300; changes happen only on the corner arcs.
  - A blocked arc pulls its neighbouring sides to 5300. This also applies to the perimeter (`Cần xác nhận lại`).
- **Columns** include wall-columns: closed outlines with the short side under 3 m and the long side under 10 m.
  - An overlap up to 15 mm is fine.
  - Beyond that, the stripe stops at the column face and carries on past it.
- **Dead-end stubs:** if a column cuts a stub, slide the whole stub's paint sideways by the smallest shift that clears it. If nothing clears it, keep the stub connected and flag it `CHECK`.
- **No paint on ramps.** After painting, the source block goes to Defpoints; the ramp direction triangles stay printed.
- **Pedestrian crossings:** **the user places them.** Tool `place-crossing.lsp` → `CROSSWALK`:
  - bars 100 × 1000 every 250 mm, edge to edge;
  - an associative array of the block `crosswalk bar` (the block name is the tag; never rename it), on `A-Paint`, colour 8.

  `export-crosswalks.lsp` → `CWEXPORT` finds them.

## 5. Speed bumps (`gờ giảm tốc`; matched the user's CT5 file)
- Block `go giam toc`, **1600 × 390**, from `tools/speedbump-block-v2.dwg`. Redefine an old-size block first. It sits on `A-Symbol`, **centred on the lane**.
- **A. Junctions and corners:** a bump on each arriving lane, centre **6 m** from the junction centre (user kept 6 m, 2026-10-22). Exceptions:
  - **A1. T junction: only the lane on the inside of the turn** (user 2026-10-22): a through-road lane gets a bump only when it is on the stem's side; the stem lane always gets one. Crossroads and corners: every arriving lane.
  - none within **15 m of a ramp mouth** (`$rampClear` in `place-bumps.ps1`);
  - the user's per-project deletions (`-bumpSkip`; anything within 3 m is left out).
- **A0. Dead-end stub:** one bump in the lane coming out, about 2.4 m inside the stub. None if a crosswalk is on that spot.
- **B. Crosswalks:** one bump per lane, on the side its traffic comes from. The bump edge is 2500 mm from the crossing centre line. None for a lane that left a junction under 8 m before the crossing.
- **C. Spacing:**
  - never on a crosswalk;
  - ≥ 10 m between bumps in the same lane, and ≥ 5.5 m between any two (except the two lanes of one crosswalk or junction);
  - priority when they clash: crosswalk bumps, then stub exits, then junction bumps.
- Bumps and crosswalks come before arrows (rule 14). Bumps are made even without crosswalks.

## 6. Training and open items
- **When the user corrects something:**
  1. ask why, briefly (a numbered-circle image works best);
  2. update the rule here;
  3. add a row to `references/01_changelog.md`;
  4. change the tool constants.
- **Open (`Cần xác nhận lại`):**
  - arrow layer;
  - floor drain / manhole blocks;
  - the straight-side rule on the perimeter;
  - the bump distance before junctions;
  - "too close to the previous turn".
- **Not trained yet:**
  - mirrors (skill `guong-cau-loi-placing`);
  - automatic crossing positions;
  - railings;
  - motorbike-only aisles;
  - arrows for one-way aisles. Example to learn from: the user's 150TH B1 (`03_son ke vach v2\01_…B1…dwg`): both lanes point the travel way, an S pair after the ramp and a turn pair (R/R, L/L, LS/LS) before each junction.
