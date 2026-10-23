# parking-arrows: settings per project (read only for these projects)

## CT1 Hầm 2/3 (Berjaya – Handico 12)
- `-level` 2 · `-clLayer` `A-Line` · `-edgeLayer` `A-line2` · `-trafficBlock` `giao thong*`
- `-columnBlock` `CT1_Luoi cot Ham`. Its 103 wall-columns are kept as columns (user, 2026-10-15).
- The ramp sits inside an aisle, so use `-rampMouths "-90262,-191949,E"`.
- PDF-only network example: `tools/examples/ct1-ham3.json`.

## CT5 Hầm 2 (`CT5 Ham 2 test.dwg`)
- `-level` 2 · `-clLayer` `A-Line` · `-edgeLayer` `A-line2` · `-trafficBlock` `giao thong*`
- `-columnBlock` `CT5_Luoi cot Ham` · `-rampLayers "*RAMP*,*DOC*"` · `-noPaint "189100,-132900,203600,-125800"`
- Crosswalks are already placed in the test file.
- `-bumpSkip` with the user's deletions (rule D covers the 2 near the ramp):
  `221164,-79177;162130,-131100;165169,-99173;166755,-103860;131898,-86552`
- Result: 33 bumps, all matching the user's choice. Network example: `tools/examples/ct5-ham2.json`.

## TH (`Chi tiet son ke vach TH.dwg`, 3 levels in one DWG)
- Run one level at a time, chained (the next `-dwg` is the previous output), with `-area` per level and the same `-outName`. The `-area` values were not recorded (`[Chờ bổ sung]`); find them from the layout viewports.
- Traffic blocks: `Son ke vach H<N>`, except B2, which uses `Giao thong H2`.
- There is no `A-Ramp doc` layer. Ramps come from `*A-line2*` in the block `B<N>-Duong doc` (`-rampPattern`).
- B1 is a car loop only (the rest is for motorbikes). Its centreline is 4 unjoined pieces with a 3 m jog, so the network breaks. Ask the user to join it.
- Results: B3 85 arrows / 49 stripes / 39 bumps · B2 84 / 44 / 38 (2 ramps) · B1 8 / 8 / 5.
- Delivered in `th3\01_delivery`.

## 150TH (`Desktop\for AI\150TH\`, one file per level; results `02_son ke vach\` (v1), `03_son ke vach v2\`)
- Traffic blocks `GT H1/H2/H3`: boundary on `A-Line` (`-edgeLayer`), middle line on `A-line1` (`-clLayer`). B3 had no middle line: copied from B2 into block `GT H3 cl`, plus 2 lines (south stub, east pocket).
- B1: `-columnBlock "Luoi cot ham 1"` · `-gridBlock "Luoi truc tang ham"` · `-rampLayers "B1-Duong doc*A-Line" -rampPattern "B1-Duong doc"`.
- B2: `Luoi cot ham 2` · `Luoi truc tang ham` · `B2-Duong doc`. B3: `Luoi cot ham 2` · `Luoi truc ham` · `B3-Duong doc`.
- B2/B3: the north–south connector at x ≈ 17 531 and its south stub are aisles (user added them on B2): block `GT Hx fix` with 2 stems + 6 R1500 arcs (see SKILL §2). `-arrowSkip "92278,-57670;92327,-61181"` (ramp lead-in at N18).
- **B1 is one-way** except N02 → N04 → B2 ramp: in from the top-left ramp, round to the ramp up to tầng 1 (user's arrows). Re-runs: keep the user's arrows and bumps and only replace the paint. Its S-bend (x ≈ 54 400, y ≈ −32 300) has overlapping arcs, so the T at N02 is not seen (`Cần xác nhận lại`).
- v2 results: B1 user's arrows/bumps + new paint · B2 82 arrows / 34 bumps / 44 stripes · B3 83 / 35 / 49.
