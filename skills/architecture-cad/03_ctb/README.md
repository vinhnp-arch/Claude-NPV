# 03 — CTB plot style

| Item | Value |
|---|---|
| File | `InA1 - HGC.ctb` (copied from the user's Desktop, 2026-10-13) |
| Type | Colour-dependent plot style table (255 pens) |
| Output colour | **Object colour** for every pen, so it prints in colour (intended, user decision 2026-10-13) |
| Status | **Official**: its pen weights are the company plot weights |
| Linetype / adaptive | Use object linetype; adaptive ON |
| Scale lineweights | OFF (scale factor 1.0) |
| Full pen list | [`ctb-pens.csv`](ctb-pens.csv) |

## Pen weights (printed, mm)

| ACI colour | Weight | Screen | Used by layer (office table) |
|---|---|---|---|
| 1 | 0.25 | 100% | A-COLUMN |
| 2 | 0.05 | 100% | A-TEXT |
| 3 | 0.25 | 100% | A-SYMBOL |
| 4 | 0.30 | 100% | A-LINE1 |
| 5 | 0.09 | 100% | A-LINE2 |
| 6 | 0.30 | 100% | A-DOOR |
| 7 | 0.25 | 100% | A-WALL |
| 8 | 0.15 | 100% | A-DIM, A-MATERIAL, A-MATERIALS |
| 9 | 0.00 (thinnest the device can print) | 100% | A-HIDDEN |
| 251 | 0.09 | **50%** (half-tone) | A-AXIS |
| 40, 90, 124, 134, 154 | 0.05 | 100% | none |
| all other colours (incl. 148 = A-INTERIOR) | 0.09 | 100% | |

These weights are the standard. The lineweight column in the source DWG's written layer table ("Đặt nét in khổ A2, A1, A0") is outdated. Every pen has a fixed weight, so object/layer lineweights are ignored when plotting with this CTB.

## How to use
- Copy the `.ctb` into AutoCAD's `Plot Styles` folder (`STYLESMANAGER` opens it), then pick it in Page Setup.
- Despite the name "InA1", this CTB is used for **all sheet sizes** (A0, A1, A2, A3…), confirmed by the user 2026-10-13.
