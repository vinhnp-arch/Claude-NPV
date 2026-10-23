# 04 — Graphics: text, dimensions, lines, patterns, filters

Source: `07_object-styles.json`, `08_patterns.json`, `09_annotation-types.json`, `10_filters.json`.

## Text types (R1 `AV_` prefix, R2 Arial width **0.80**, Revit only)
| Type | Size | Bold | Width | Status |
|---|---|---|---|---|
| AV_Arial_2 mm_Dot | 2.0 | No | 0.8 | ✓ |
| AV_Arial_2 mm_arrow | 2.0 | No | 0.8 | ✓ |
| AV_Text 2.2mm_Arial | 2.2 | No | 0.8 | ✓ |
| AV_Text 3mm_bold | 3.0 | Yes | 0.8 | ✓ |
| AV_Text 3.5mm_Arial | 3.5 | No | 0.8 | ✓ |
| AV_Text 3.5mm_Arial_Bold | 3.5 | Yes | 0.8 | ✓ |
| AV_Text 5mm_Arial | 5.0 | No | 0.8 | ✓ |
| AV_Text 5mm_Arial-bold | 5.0 | Yes | 0.8 | ✓ |

All 8 are Arial 0.8, colour black, transparent background: they meet R1 and R2.

## Dimension types
| Type | Style | Text | Width | Tick | Status |
|---|---|---|---|---|---|
| `AV_Dim 2.2mm_Cut dim 4mm` | Linear | Arial 2.2 | 0.8 | Diagonal 1mm | Company type ✓ |
| Slope | Spot slope | Arial 2.0 | 0.8 | Arrow 10mm fill | Width ✓; no `AV_` prefix |
| Arrow - 2.5mm Arial, Diagonal - 2.5mm Arial, Diameter - 2.5mm Arial | Radial / Angular / Diameter | Arial 2.5 | 1.0 | | ⚠ width → 0.80; no `AV_` prefix: `Cần xác nhận lại` |
| Target (Project), Horizontal | Spot elevation / coordinate | Arial 2.4 | 1.0 | | Autodesk defaults (R3) |
| Linear Dimension Style (×3), Diameter Dimension Style | | Arial 2.38 / 6.35 | 1.0 | Arrowhead | Autodesk defaults (R3) |

## Line styles
Company line styles use `AV.<Name>.W<weight>` (e.g. `AV.Nét Thấy.W1`, `AV.Nét Khuất.W1`, `AV.Nét Cắt.W3`, `AV.Trục Định Vị`, `AV.Chỉ Giới Đường Đỏ.W6`, `AV.Ranh Giới Đất Xây Dựng.W6`, `AV.Nét chống thấm`, `AV.Len Gỗ Chân Tường`).
Other / duplicate styles (NÉT MẢNH, KT-NetManh, NETMANH, 1 LW, 3 LW, NÉT ĐỨT, Chống Thấm, Khe Co Dãn Nhiệt) don't follow `AV`: `Cần xác nhận lại` whether they're allowed.

> R1 says `AV_` (underscore); line styles and line patterns use `AV.` (dot). Treat both as company prefixes: `Cần xác nhận lại`.

## Line weights
The Revit pen table (line weights per scale) can't be read through the API. `[Chờ bổ sung]`: export it from Manage → Additional Settings → Line Weights if needed.
Model object styles in the template: projection pen 1, cut pen 3 for walls, floors, roofs, columns, stairs, railings, generic models; doors, windows, furniture, plumbing and ceilings pen 1 / 1.

## Patterns
- Line patterns (41): company ones `AV.Trục Định Vị.W6/W1`, `AV.Chỉ Giới …W6`, `AV.Nét Khuất.W1`, `AV-Net Dut Callout`, `AV-Net Dut Section`; plus imported (IMPORT-CENTER, LAUD_…, ALP_…, IB_…).
- Fill patterns (78): company ones `AV_600x600`, `AV_600x1200`, `AV_300x600`, `AV_BTCT`, `AV_BT DA`, `AV_Cat`; many others imported.

## View filters (24)
Finish filters: SBT-Sàn Kết Cấu, SHT-WC, SHT-Logia, SHT-Chung, SHT-Gỗ Công Nghiệp, Vách Bê tông, Gạch ốp Chung, Vữa Trát #50 / #75, Len Chân Tường (chung / Gạch / Gỗ), Vữa Lót Rãnh thu nước, Dầm Cao 450, Interior.
Hide filters ending `-Not`: Trục + Level- Kiến Trúc-Not, Mặt cắt …-Not, Mặt đứng …-Not (control which section / elevation marks show in each view set).
