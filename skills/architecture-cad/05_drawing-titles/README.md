# 05 — Drawing titles ("Tên hình vẽ")

Two lines: **Vietnamese on top, English below**, UPPERCASE, Arial, layer `A-TEXT` (title text) / block on `A-SYMBOL`.
Title height 5.0 mm printed (see `../02_fonts/`).

| Type | Block (source DWG) | Format | Example |
|---|---|---|---|
| Main drawings: plans, elevations, sections | `Tên hình vẽ chính` | `<TÊN> - TL : 1/<scale>` / `<NAME>  SCALE : 1/<scale>` | `MẶT BẰNG TẦNG 1 - TL : 1/100` / `FLOORPLAN-1  SCALE : 1/100` |
| Detail drawings | `Tên hình vẽ chi tiết` | `CHI TIẾT <TÊN>  TL : 1/<scale>` / `<NAME> DETAIL  SCALE : 1/<scale>` | `CHI TIẾT THANG ST-1  TL : 1/50` / `STAIRCASE ST-2 DETAIL  SCALE : 1/50` |
| Section (MTEXT) | — | Name line, then scale line at 0.6× height | `MẶT CẮT 1-1` / `TL: 1/100` |
| Viewport titles with sheet ref | `Drawing Title - Metric`, `Drawing Title details1`, `TBV1` | Attributes VIEWNAME, VPSCALE, VIEWNUMBER, SHEETNUMBER | |

Sheet names and numbering are **not** part of this standard (user decision 2026-10-13).

Block DWG files (optional): copy them here from the company library if scripts should insert them.
