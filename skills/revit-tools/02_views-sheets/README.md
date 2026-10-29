# 02 — Views, sheets, browser

> **2026-10-29: naming replaced.** The current template is `MaDuAn_ARC_PhanKhu_Tang_.rte`. For view templates, views, sheet names and numbering, follow [`../references/02_naming.md`](../references/02_naming.md) (82 templates `ACD.NN_…` / `AF.NN_…`; sheets `ACD.NN.NN`; sheet browser `KienTruc`). The tables below describe the **old** `TEMP.KIEN TRUC.rte` and are kept for history. Units, levels, phases, title blocks and parameters are unchanged.

Source: `01_template-extract/01_copy/02_views.json`, `03_sheets.json`, `04_browser.json`.

## Project setup in the template
| Item | Value |
|---|---|
| Units | Millimetres, accuracy 1 |
| Levels | Tầng 1 (±0), Tầng 2 (+3300), Tầng 3 (+6600), Hầm (−7100) |
| Phases | Existing, New Construction |
| Worksharing | Not enabled in the template |
| Project info params | Giai đoạn (TKBVTC), Tên Hồ Sơ, Hạng Mục (KIẾN TRÚC), Client Name/Address, Project Name/Number… |

## View templates (127)
Company templates are grouped by drawing set (observed pattern, not a rule):

| Group | Examples (scale) |
|---|---|
| 0.x Site | 0.1 MatBangTongThe (1:200), 0.2 MatBangDinhVi (1:200) |
| 1.x Main drawings | 1.1 MatBangChinh (1:100), 1.2 MatBangChinh_Pccc, 1.3 MatDung, 1.4 MatCat (1:100) |
| 2.x Ceiling / floor finish / waterproofing | 2.1 MatBangTran, 2.2 MatBangLatsan, 2.3 MatBangChongTham, 2.4 MatBangChongMoi |
| 3.x Stone cladding | 3.1 MatBangOpDa, 3.2 MatDungOpDa, 3.3 MatCatOpDa |
| 4.x Paint / colour | 4.1 MatDungSonMau, 4.2 ChiTietSonMau |
| 5.x–7.x Stairs, lifts, ramps | 5.1 MatBangThangBo (1:25), 6.1 MatBangThangMay, 7.1 MatBangDuongDoc |
| 8.x Apartments | 8.1 MatBangDinhViTuongXayCanHo (1:50), 8.2 LatSan, 8.3 Tran |
| 9.x WC / kitchen | 9.1 MatBangTuongXayWc (1:25) … 9.6 ChiTietBep |
| 10.x–16.x Doors, railings, steps, garden, guardhouse, ancillary, canopy | 10.1 MatBangDinhViCua … 16.4 ChiTietMaiSanh |

Also present: older duplicates with spaces / Vietnamese names (e.g. `1.1 Mặt Bằng`, `4.1 Chi tiết MBTX…`) and Autodesk defaults (`Architectural Plan`, `Structural Section`…). The defaults are non-standard (R3).

## Sheets & title blocks
| Item | Value |
|---|---|
| Title blocks | `KhungTen_A1` (drawing sheets), `BiaTong`, `BiaKi`, `BiaBoMon`, `BiaDanhMucBanVe` (covers / lists). Type `KienTruc` |
| Sample sheets | 55: A-0.100 GHI CHÚ CHUNG … A-9.600 CHI TIẾT MÁI SẢNH; separate sets for TKCS and PCCC |
| Sheet numbering | Observed `A-x.xxx`. **Not a rule** |
| Drawing sets | TKBVTC, TKCS, PCCC (via `Lọc Giai Đoạn Hồ Sơ` parameter) |

## Browser organisation
| For | Current scheme | Others |
|---|---|---|
| Views | `View_KienTruc` | Phase, Discipline, Type/Discipline, not on sheets |
| Sheets | `KienTruc_TKBVTC` | `KienTruc_TKCS`, `KienTruc_PCCC`, Sheet Prefix, Issue Date, Drawn By |
| Schedules | `all` | |
