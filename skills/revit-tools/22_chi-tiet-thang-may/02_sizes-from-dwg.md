# Sizes read from the DWG (Xref-Chi tiết chung thang máy, layout "CT Thang May CT1")

Source: `C:\Users\vinhn\Desktop\for AI\basse\Xref-Chi tiết chung thang máy.dwg`, read-only (scratchpad copy, core console).
Method: the 13 viewports of the layout give each view's scale and model window. The dimensions are measured on paper
× the viewport scale (`01_dwg-read/dims.json`). The line work is flattened from model space, nested blocks included
(`01_dwg-read/geom.txt`, plots `vpNN.png`, `contact.png`). All 11 detail plots match the PDF.
"Sourced" = a dimension in the DWG. "Cần xác nhận lại" = read from the line work or unclear meaning.

## Views on the sheet (viewport → what it is)
| VP | View | Scale |
|---|---|---|
| 11 | Typical lift elevation (CHI TIẾT MẶT ĐỨNG ĐIỂN HÌNH THANG MÁY) | 1:25 |
| 12 | Typical lift plan, section 1-1 | 1:25 |
| 10 | Typical lift section 2-2 | 1:25 |
| 7 | Door surround (khuôn cửa) elevation | **1:10** |
| 8 | Door surround section 1-1 (plan through the striped panel) | **1:10** |
| 9 | "CHI TIẾT": head section (panel, 35x35 boxes) | **1:10** |
| 6 | "CHI TIẾT 1": jamb plan (sloped inox cladding) | **1:10** |
| 0 | CTG: inox cladding at the wall corner | 1:5 |
| 5 | Garbage lift elevation | 1:25 |
| 1 | Garbage lift plan (labelled MẶT CẮT 2-2) | 1:25 |
| 4 | Garbage lift section 2-2 | 1:25 |
| 3 | Garbage lift CHI TIẾT 2 (head) | 1:5 |
| 2 | Garbage lift CHI TIẾT 1 (jamb) | 1:5 |

Note: the typical CHI TIẾT / CHI TIẾT 1 / door surround titles carry no scale on the sheet; their DWG viewports are
**1:10** (VP6, VP7, VP8, VP9). Only the garbage lift details say 1:5. `Cần xác nhận lại` which scale the tool uses.

## Typical lift / fire lift (sourced)
| Item | Value (mm) | From |
|---|---|---|
| Opening (lỗ mở thang máy) | 1200 | VP8, VP11 |
| Across the opening | 50 + 50 + 1000 + 50 + 50 | VP11 |
| Door height | 2100 | VP10, VP11 |
| FFL above SFL | 50 | VP10, VP11 |
| Striped panel band above the door | ≈ 500 (499.5) | VP11 |
| Ceiling height CH (from FFL) | 2650 | VP10, VP11 |
| Section 2-2: wall 300, frame projection 45; heights 50, 50, 2100, 150, 350, 2600 | | VP10 |
| Shaft (plan 1-1) | 300 + 2300 + 300 = 2900 | VP12 |
| Plan 1-1 along the door wall | 15 cladding, 800, 50, 50, 1000, 50, 50, 2030 | VP12 |
| Khuôn cửa elevation, across | 150 side, 100 + 500 + 500 + 100 = 1200 | VP7 |
| Khuôn cửa elevation, up | 45 + 410 + 45 (= 500 panel), 75, 100 | VP7 |
| Khuôn cửa section 1-1 | 45 + 10 + 1100 + 10 + 45; 20, 10, 20; depth 16, 40 | VP8 |
| Head detail (CHI TIẾT) | 335 deep = 19.7 + 35 + 210.3 + 35 + 35; up 5, 35, 5, 70, 35, 300, 5, 35, 5 | VP9 |
| Jamb detail (CHI TIẾT 1) | 335 = 15 + 305 + 15; up 100, 15, 35, 50, 15, 50 | VP6 |
| Corner cladding (CTG) | 30, 5, 15, 10; up 5, 15, 60, 15, 5, 100 | VP0 |

## Garbage lift (sourced)
| Item | Value (mm) | From |
|---|---|---|
| Across the opening | 25 + 120 + 910 + 120 + 25 = 1200 | VP5 |
| Door height | 2100 | VP4, VP5 |
| FFL / heights | 50, 50, 2100, 2450, 300 | VP5 |
| Shaft (plan) | 300 + 1700 + 300 = 2300 | VP1 |
| Plan along the door wall | 25, 1200, 125, 900, 125, 25 | VP1 |
| CHI TIẾT 2 (head) | 370 = 20 + 15 + 315 + 15 + 5; up 150, 5, 5, 300, 15, 15, 115, 15, 265, 15 | VP3 |
| CHI TIẾT 1 (jamb) | 305, 275, 15, 15; up 143, 25, 15, 125, 113, 15, 150 | VP2 |

## Material notes (from the layout texts)
1. Khung thép hộp mạ kẽm 35x35x1.0mm (typical) / 15x15x1.0mm (garbage)
2. Con kê gỗ tạo phẳng
3. V thép 15x15x2mm, cố định chân con kê gỗ, liên kết đinh tán
4. Hộp inox 20x20x0.7mm
5. Hộp inox 15x15x0.7mm
6. Hộp D75 dày 20mm biển tên thang, chữ inox đen font Arial cao 50
7. Ốp sọc inox xước cao mạ PVD màu sắc theo phê duyệt
8. Liên kết bằng keo, băng dính chuyên dụng
9. Vách thang BTCT

## Still open
- Stripe spacing of the striped panel: read from the line work of VP7 / VP8 when building the family (`Cần xác nhận lại`).
- Scale of the typical CHI TIẾT / CHI TIẾT 1 / door surround: 1:10 in the DWG, no scale on the sheet (`Cần xác nhận lại`).
- Name box text (e.g. "TM1"): `[Chờ bổ sung]`.
