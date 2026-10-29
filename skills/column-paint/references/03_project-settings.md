# column-paint: settings per project (read only for these projects, or when a run fails)

## Hoàng Huy H2, `Column paint example.dwg` (training example)
- `-level` 1, 2, 3 · `-label` B1/B2/B3 · `-grid` `*A-axis`
- `-area` B2: `8881336,-5180847,9020437,-5103470`
- `-columns` `*S-Cot vach` (block `MB cot vach tang ham`)
- `-walls` `*$0$A-Wall,*$0$A-Material,*$0$A-line1,*$0$A-line2,*$0$A-Line,*$0$A-WALL HIDDEN,*$0$A-Vua trat`
- `-zones` A west / B east of grid X7 (x = 8950460)
- The user's own marks: paper-space blocks `VCD` (B1), `VCD a` (B2), `VCD (2)` (B3). Their triangle block is `A$C53132B3F`.

## CT5 Hầm 2, `CT5 Ham 2 test.dwg`
- `-level` 2 · `-label` B2 · `-grid` `*S-Truc` · `-zones` none (`Cần xác nhận lại`)
- `-area` `114000,-137000,244000,-60000`
- `-columns` `CT5_Luoi cot*$0$S-Wall` (block `CT5_Luoi cot Ham`). The perimeter wall is on the same layer and is treated as a wall (rule 5).
- `-walls` `A-Material,A-Wall*,A-Vua trat,*$1$A-Wall,*$1$A-Vua trat,*$0$A-Material,*$0$A-Wall,*Xref Tang de$0$A-line1,XR-5-RP*$0$A-line2`
- The lobby walls are `AEC_WALL` objects; `-EXPORTTOAUTOCAD` converts them.

## 150TH (`Desktop\for AI\150TH\`, one file per level; results in `150TH\01_son cot\`)
- `-area` `-45000,-80000,110000,8000`. The sheets show the left plan; a second copy at x + 200 000 is not used.
- `-columns` `Luoi cot ham N$0$S-Cot vach,Luoi cot tang khoi de$*$S-Wall 1,Luoi cot tang khoi de$*$S-Cot vach` (the last one holds the round columns). B3 uses `Luoi cot ham 2`, and `$0$` instead of `$1$`.
- `-walls` `*$0$A-Wall,*$0$A-Vua trat,<plan xref or core>$0$A-Material,BN-Duong doc$0$A-line2,BN-Duong doc$0$MB duong doc h*$0$A-line2`
  - **B3** adds `Xref-Mat bang ham B3$0$S-Cot vach,Xref-Mat bang ham B3$0$A-Column`, where the wastewater-tank (Bể XLNT) walls are drawn. Adding them removes only the 4 tank columns.
- B3 file: `Mat bang ham B3 new.dwg` (purged by the user). Its 469 nested ACA walls don't convert, so step 1b (below) runs.
- Results: B1 79 columns / 315 triangles · B2 76 / 304 · B3 79 / 316. No CHECK notes.
- **B2 v2 (2026-10-25, user):** the X4 and X6 columns on axis Y16 must be marked. A stray line on `Loi thang B2$0$A-Wall` and the motorbike-strip outline on `Xref-Mat bang ham B2$0$A-Material` touched them. Use `-force "600,-900;9775,-900"` → 78 columns / 310 triangles, saved as `01_son cot\07_…B2 - son cot v2.dwg`. Run on the 2026-10-20 source copy, because the B2 file has been restructured since.
- **v2 folder `04_son cot v2\` (2026-10-25):** the X8/Y11 column must count too (B1 and B2): add `25205,-20400` to `-force`. B1 80 columns / 317 triangles · B2 79 / 313.

## ACA walls that won't convert (step 1b of `run-column-paint.ps1`, automatic)
When `-EXPORTTOAUTOCAD` writes no file, the script:
1. finds the layers that hold `AEC_WALL`;
2. in a scratch copy, makes those layers magenta and all other layers grey;
3. plots the area with no plot style (Fit, Center, A0);
4. runs `aca-walls-from-pdf.py`, which turns the magenta strokes into walls (`--extra-walls`). It skips curves, isolated pieces, and pieces on big arcs (the fire-hose circles on `A_PC chay`). Accuracy: about 6 mm.

These did not help: AUDIT, WBLOCK, exploding the blocks, saving as format 2013. Exploding the walls hangs the console.

## Regression baselines (for checking a rule change)
- H2 B2: 89.7 % · CT5: every face matches the user's intended result (with `054` deleted).
- The scratchpad run folders are temporary. To re-score, re-export the user's files and use `-reference` or `diff-returned.py`.
