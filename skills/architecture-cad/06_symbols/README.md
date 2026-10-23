# 06 — Symbols & blocks ("Ký hiệu")

All symbol blocks are inserted on layer **`A-SYMBOL`**. Text inside them follows `../02_fonts/` (Arial).
Block names below are as they exist in `CAD STANDARD.dwg`.

| Symbol (VN / EN) | Block name | Attributes (example value) |
|---|---|---|
| Tên bản vẽ / Drawing title | `Drawing Title - Metric` | VPSCALE, VIEWNAME, # |
| Tên bản vẽ chi tiết / Drawing title details | `Drawing Title details1` | VIEWNAME, SHEETNUMBER, VPSCALE, VIEWNUMBER |
| Ký hiệu trích chi tiết / Details extract | `Note 01` | VIEW-NUMBER, SHEETNUMBER |
| Trích chi tiết cùng bản vẽ | `Trích Chi Tiết Cùng Bản Vẽ` | KÝ_HIỆU |
| Vết cắt đơn / Section callout | `Section Callout - Metric` | VIEWNUMBER, SHEETNUMBER |
| Vết cắt kép / Section callout double | `Section Callout Double- Metric` | VIEWNUMBER(-B), SHEETNUMBER(-B) |
| Cắt zic-zắc | `cat zichzac` | VIEWNUMBER, SHEETNUMBER |
| Hướng chỉ mặt đứng / Elevation indicator | `Elev MD` | VIEW-NUMBER, SHEET-NUMBER |
| Ký hiệu vết trích cấu tạo sàn / Slab section | `Slab section` | FN (R3, FWT) |
| Ký hiệu cửa, sàn, trần, phòng, vách, thiết bị, đồ đạc | `TAG1` | SYMBOL (D10) |
| Cốt cao độ / Level | `tagcotcaodo` | SFL, FFL (`FFL +0.050`) |
| Chênh cốt / Level difference | `chenh cot` | (`+0.000`) |
| Hướng chỉ độ dốc / Slope | `Slope` | SLOP, DODOC (`I=1%`) |
| Ký hiệu / số hiệu trục / Grid bubble | `TRUCDV` | 1 |
| Trục kích thước (tag) | `_TagSlot - Metric` | TAGNUMBER |
| Trục đối xứng / Symmetry axis | `KH truc doi xung` | none |
| Tâm lát / Tile setting-out centre | `tam lat` | none |
| Cắt nội thất / Interior section | `KH-cat noi that` | 1–4, XXX |
| Ghi chú lớp vật liệu trên mặt cắt | `lopvl` | A, KT |
| Tag trần / Ceiling tag | `TAG TRAN` | CL (CT-05), PT, H (A+2650) |
| Tag đồ đạc / Furniture tag | `TAGDADUNG` | TAG (FF-01) |
| Tag nội thất + số bản vẽ | `TAG2` | name furniture, drawing number |
| Chi tiết + tỷ lệ | `TBV1` | KH, #, VIEWNAME, VPSCALE |

## Do not reuse
- `设计行-半挂式台盆`: downloaded block with a WeChat advert in its description.

Block DWG files (optional): copy them here from the company library (not from drive A: directly) if scripts should insert them.
