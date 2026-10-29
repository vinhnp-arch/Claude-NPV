# Company naming rules: files, view templates, views, sheets

**Source:** template `MaDuAn_ARC_PhanKhu_Tang_.rte` (extract `../01_template-extract/02_MaDuAn_ARC_PhanKhu_Tang_/`, 2026-10-29) + the user's sheet-numbering chart (2026-10-29).
**Status:** live document. The user will send more updates. Change a rule only when the user says so, and log it in the table at the bottom.
Gaps: `[Chờ bổ sung]`, `Tài liệu không đề cập`, `Cần xác nhận lại`.

## N1. File name
`MaDuAn_ARC_PhanKhu_Tang_` = project code _ discipline (`ARC` = architecture) _ zone _ level.
Other discipline codes, and how to write a zone or level that is "all" or empty: `[Chờ bổ sung]`.

## N2. Drawing-set prefix (by stage)
| Prefix | Stage |
|---|---|
| `AC` | PAKT (concept / phương án kiến trúc) |
| `AS` | TKCS (thiết kế cơ sở) |
| `AF` | Thẩm tra PCCC giai đoạn TKCS |
| `AFF` | Thẩm duyệt PCCC |
| `ACD` | TKBVTC (thiết kế bản vẽ thi công) |

## N3. Sheet number
`<Prefix>.<NN>.<NN>`, for example `ACD.07.01`.
- First `NN` = item code (số ký hiệu hạng mục), 2 digits, starting at `00` (see N6).
- Second `NN` = sheet number within the item (số thứ tự), counting from `00` as the chart says (user 2026-10-29).
- **2 or 3 digits (user 2026-10-29):** 2 digits (`.00`–`.99`). Use 3 digits only when an item has more than 100 sheets. That mostly happens in `ACD`, which is why the chart draws `ACD.NN.NNN`.
- Sheet names follow the template (N4).
- **Covers and drawing lists keep the template's numbers (user 2026-10-29: "keep it as is"), but they're prone to change:** `0` BÌA TỔNG, `01` BÌA LÓT, `02` BÌA BỘ MÔN, `03` DANH MỤC BẢN VẼ, `...` DANH MỤC BẢN VẼ TKCS, `+++` DANH MỤC TDPCCC.
  - Don't enforce them: QA may list them but must not flag them as wrong.
  - Tools must not hard-code them; read them from the model.
  - Ask the user before relying on them.

## N4. Sheet name
UPPERCASE Vietnamese **with accents**, e.g. `MẶT BẰNG LÁT SÀN`, `CHI TIẾT THANG BỘ` (template samples).

## N5. View template name
`<Prefix>.<NN>[.<n>]_<TenKhongDau>`, for example `ACD.05_MatBangChiTietThangBo` or `ACD.11.3_MatBangHoanThienSanCanHo`.
- `<NN>` = item code (N6); `.<n>` = sub-item (no leading zero, `.0` = general detail).
- The name has no accents and uses CamelCase. It starts with the drawing type (`MatBang`, `MatDung`, `MatCat`, `ChiTiet`).
- The template has `ACD` and `AF` view templates only. Work with these for now (user 2026-10-29): `AF` templates also serve `AFF` sheets. `AC` and `AS` templates may come later `[Chờ bổ sung]`.

## N6. Item codes = sheet folders (số ký hiệu hạng mục)
**The item code comes from the sheet folder, not from the sheet name (user 2026-10-29).**
- Sheet names in the template are placeholders.
- Each sheet's folder is held in the sheet parameter `Lọc Thư Mục Sheet`, written as `NN. TenKhongDau`.
- The first `NN` of the sheet number equals the folder's `NN`.
- The drawing set is held in `Lọc Giai Đoạn Hồ Sơ`. Values in the template: `02_HoSoThietKeBanVeThiCong` (ACD sheets) and `01_HoSoThietKeCoSo` (AFF sheets).
- Codes differ slightly per stage (user 2026-10-29), so use the table for the sheet's prefix.

### N6a. ACD (TKBVTC): folders in the template (they match the `ACD` view templates)
| Folder (`Lọc Thư Mục Sheet`) | Folder (`Lọc Thư Mục Sheet`) |
|---|---|
| `00. PhanChung` | `12. ChiTietVeSinhChung` |
| `01. MatBang` | `13. ChiTietBeBoiLocker` |
| `02. MatDung` | `14. ChiTietLanCanLouver` |
| `03. MatCat` | `15. ChiTietTamCapDuongDoc` |
| `04. ChiTietThangMay` | `16. ChiTietMaiSanh` |
| `05. ChiTietThangBo` | `17. ChiTietPhongKyThuat` |
| `06. ChiTietDuongDoc` | `18. ChiTietChongChayLan` |
| `07. ChiTietCua` | `19. ChiTietChongTham` |
| `08. MatBangTuongXay` | `20. ChiTietChongMoi` |
| `09. MatBangHoanThienSan` | `21. ChiTietSonKeVach` |
| `10. MatBangHoanThienTran` | `22. ChiTietSanVuonCanhQuan` |
| `11. ChiTietCanHo` | `23. ChiTietKhac` (other; no view template) |

Spelling fixed (user 2026-10-29), also in the template (checked: ACD.11.01, ACD.17.01, ACD.17.02). Older projects may still have `11. ChiTietCanhHo` / `17. ChiTietpPhongKyThuat`, so tools accept both when reading and write the correct one.

### N6b. AF / AFF (PCCC): folders on the `AFF` sheets
`00. PhanChung`, `01. MatBang`, `02. MatDung`, `03. MatCat`, `04. ChiTietThangMay`, `05. ChiTietThangBo`, `06. ChiTietDuongDoc`, `07. ChiTietCua`, `08. ChiTietKhac`.
Note: in this set, "other" is `08`; in ACD it is `23`. The `AF` view templates group `01` = tổng thể + mặt bằng and `02` = định vị + mặt đứng, while the AFF sheets put tổng thể / định vị in `00`. Keep both as they are (user 2026-10-29).
AFF sheets belong to the drawing set `01_HoSoThietKeCoSo` (TKCS); this is intended (user 2026-10-29).

`AC` (PAKT) and `AS` (TKCS) folders: `[Chờ bổ sung]`.

### Cover and list folders (prone to change, see N3)
`0. BÌA` (sheets `0`–`03`), `HỒ SƠ TKCS` (`...`), `HỒ SƠ TDPCCC` (`+++`).

## N7. View name
UPPERCASE Vietnamese with accents: `<DRAWING TYPE> <CONTENT> <PLACE / LEVEL / CODE>`. For example:
- `MẶT BẰNG ĐỊNH VỊ CỬA TẦNG 1`
- `MẶT BẰNG LÁT SÀN CĂN HỘ CH01`
- `CẮT A-A THANG ST01`
- `WC01- MẶT ĐỨNG DIỆN TƯỜNG A`

These come from the template's sample views. The exact word order and codes (CH, ST, WC, TC, D…) are `Cần xác nhận lại`. Never leave Revit's `Copy 1` in a name.

## Known issues in the template (reported 2026-10-29; the user decides, Claude doesn't fix)
- About 25 views are still named `… Copy 1`.
- Spelling: `MatBanBang` (×4), `MatBangMatBang` (×7), `ACD.16.1 MatBang…` (a space instead of `_`).
- Missing accents: sheets `CHI TIẾT THANG BO / THANG MAY / DUONG DOC`. Parameters: `Celling comment`, `Sheet Perfix`.
- Two sheets, `ACD.00.02` and `ACD.00.03`, are both named `CHI TIẾT HOÀN THIỆN`.
- Wrong template: `MẶT BẰNG TRẦN LOGIA` uses a logia section template; `CẮT TAM CẤP TC01 Copy 1` uses a pool template.

## Changelog
| Date | Change |
|---|---|
| 2026-10-29 | Created from `MaDuAn_ARC_PhanKhu_Tang_.rte` + the user's sheet-numbering chart (AC / AS / AF / AFF / ACD). |
| 2026-10-29 | Covers / drawing lists: keep the template's numbers for now; likely to change, so never enforce or hard-code them. |
| 2026-10-29 | User answers: sequence 2 digits (3 only past 99 sheets); count from `00` (chart), names as in the template; item codes differ per stage (N6 split into AF/AFF and ACD); work with the existing ACD / AF templates for now. |
| 2026-10-29 | Item codes now come from the sheet folder (`Lọc Thư Mục Sheet`); sheet names are placeholders. ACD folders match the view templates, so the earlier 08/13/17/18/21 conflict is resolved. |
| 2026-10-29 | Folder spelling fixed: `11. ChiTietCanHo`, `17. ChiTietPhongKyThuat` (template still old; accept both). AF 01/02 vs AFF 00 kept as is. AFF in the TKCS set is intended. |
| 2026-10-29 | User fixed the two folder names in the template; checked read-only. |
