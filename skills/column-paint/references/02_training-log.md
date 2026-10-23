# column-paint: training log

## Example 1: Hoàng Huy H2, `Column paint example.dwg` (2026-10-20)

**Source:** `C:\Users\vinhn\Desktop\for AI\Column paint example.dwg` (read from a scratchpad copy; the original was not changed).

### What the user's drawing contains
| Item | Value (Observed) |
|---|---|
| Sheets | `SON COT B1`, `SON COT B2`, `SON COT B3`. Main viewport 1:200, key plan 1:500, details at 1:20 |
| Where the marks are | **Paper space**, in one block per sheet: `VCD` (B1), `VCD a` (B2), `VCD (2)` (B3). B1 also has loose off-sheet copies |
| Triangle | Block `A$C53132B3F`: tip at 0,0, base 300 × 260, scale 0.00777 in paper (= 466 × 404 model mm). Solid hatch, true colour 212,212,212. Insert on layer `A-Column` |
| Tag | MTEXT `{\W0.8;B2A\P001}`, 2.0 mm, style `Text 2` (archivina.shx). Box (LWPOLYLINE + WIPEOUT) 5.76 × 6.29 mm, layer `S-Text` |
| Corner guard | Block `v1` (inner block `op goc cot`) at the column corners. Not in scope yet |
| Columns (model) | Bound xref block `MB cot vach tang ham`, layer `S-Cot vach`, nested in `Tang ham` |
| Walls (model) | Bound xref `Xref Tang ham$0$…` layers `A-Wall`, `A-Material`, `A-line1`, `A-line2`, `A-Line`, `A-WALL HIDDEN`. Thin walls (e.g. the X7 wall) are drawn only with `A-Vua trat` (plaster). Ramps: `MB duong doc h1/h2/h3` |
| Zones | A / B split at grid X7 (x = 8950460), as in the key plan |

### Measured values (all three levels)
| Measure | B1 | B2 | B3 |
|---|---|---|---|
| Triangles / tags | 198 / 65 | 223 / 68 | 220 / 67 |
| Tip → face, median (quartiles) | 236 (202–303) | 243 (208–318) | 243 (207–318) |
| Tip off the face middle, median | −1 | 0 | 0 |
| Tag box left − column right / box bottom − column top, median | 740 / −950 | 750 / −930 | 745 / −915 |

### How the face rules were found (B2)
- A face is never marked when wall linework (`A-Wall`, `A-Material`, `A-line1/2`, ramp lines) is within 400 mm: 0 of 207 marked faces have it.
- Walls alone left about 100 extra faces. They were whole columns inside rooms, or set into the X7 wall.
- Adding the open-area test (rule 4) and the wall-line test (rule 3) gave B2 89 %, B3 89 %, B1 81 %.
- **B1 is lower** because the ramp linework there is dense (the ramp to ground). The user marked some columns we take as "in a wall line" or "in a room".

### v1 result vs the user (faces on columns only; cores not counted)
| Level | Both marked | Extra (ours only) | Missing (user only) | Agreement |
|---|---|---|---|---|
| B1 | 138 | 35 | 30 | 81.3 % |
| B2 | 185 | 33 | 4 | 89.4 % |
| B3 | 184 | 37 | 2 | 88.8 % |

**Extras with no visible pattern yet** (to ask or learn from the user's corrections): stub walls and columns around the G1 lobby (2.2 × 0.6, 0.5 × 4.4), some columns on the ramp side, the round column in B2's south row.

### User's numbering on H2 (for reference)
B2A: 001–006 down grid X6, then 007–016 going west through the middle rows, then 017–024 up the west side, then 025–029 east along the top row. B2B: 001–006 along the top row from east to west, then the middle rows. The numbering has no simple grid rule, so Claude suggests the snake order (rule 9).

## Example 2: CT5 Hầm 2, `CT5 Ham 2 test.dwg` (2026-10-20)

**Run:** `run2` (81 columns, 302 triangles). **User's correction:** the user edited `CT5 Ham 2 test - son cot.dwg` inside the block `son cot ham 2`. They deleted 14 whole columns (tag + all triangles): "deleted some places that didn't need numbering". They removed no single faces, added nothing, and didn't renumber.

| Removed | Size | Nearest wall | Where |
|---|---|---|---|
| 016, 019, 036, 037, 039, 050, 035 | 300–350 × 2000–3500 | 0 mm | Sảnh TM lobby wall pieces |
| 065, 067 | 350–450 × 2500–2800 | 0 mm | wall pieces at the fan rooms (P. Quạt cấp / thải) |
| 059, 081 | 600 × 700 | 0 mm | columns set in fan-room walls |
| 030 | 1950 × 2000 | 0 mm | wall corner at the east core |
| 031 | 300 × 1150 | 15 mm (plaster only) | inside the east core |
| 079 | 350 × 1000 | 675 mm | inside the bottom-left fan room (room not detected) |

**Kept:** all 67 others stand ≥ 760 mm from any wall, except `054` (touches the KHO wall at one end, kept).

**Rule learned (3b):** a column touching a wall gets no marks. Scores:
- CT5: 91.5 % → **97.3 %**. Still different: 079 and 031 (marked), 054 (dropped).
- H2: B1 81.3 → 80.2 %, B2 89.4 → 89.7 %, B3 88.8 → 88.5 %.
- Tested and rejected: also counting a plaster line running away from any face as touching. No gain on CT5, and H2 B2 fell to 88.8 %.

**Resolved 2026-10-21:**
- `054` was a miss: the user meant to delete it ("054 is a fault"; shown a close-up of 054 vs 050). Touching a wall at one end also means no marks.
- 079's fan room and 031 are now skipped by the 2.0 m opening rule (rule 4).
- Against the user's intended result, CT5 now agrees on **every face**.
