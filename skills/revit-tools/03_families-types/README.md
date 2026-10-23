# 03 — Families, types, materials

Source: `05_system-types.json`, `06_families.json`, `14_materials.json`.

## Wall types
| Type | Build-up (outside → inside) | Total |
|---|---|---|
| `WA_M15-B100` / `WA_M15-B100-M15` | 15 plaster + 100 brick (+ 15 plaster) | 115 / 130 |
| `WA_M15-B150` / `WA_M15-B150-M15` | 15 plaster + 150 brick (+ 15 plaster) | 165 / 180 |
| `WA_M15-B200` / `WA_M15-B200-M15` | 15 plaster + 200 brick (+ 15 plaster) | 215 / 230 |
| `WS_AC200` | 200 reinforced concrete | 200 |
| `WA_TL10_Ceramic300x600_MauSang` | Ceramic tile finish | 15 |
| `WA_NS20_Granite300x600_MauSang` | Granite finish | 15 |
| `WA_Glass_VachKinhDoNoi` | Curtain wall (glass partition) | — |
| **Non-standard (R3):** Exterior - Brick on Mtl. Stud, Exterior - Brick Over Block w Metal Stud, Exterior - Block on Mtl. Stud | | |

## Floor types
| Type | Build-up | Total |
|---|---|---|
| `FA_FF_M40-TL10_Ceramic600x600_MauSang` | 20 ceramic + 30 screed | 50 |
| `FA_FF_M40-TL10_Ceramic300x600_MauSang` / `_ChongTron` (anti-slip) | 20 ceramic + 30 screed | 50 |
| `FA_FF_M30-NS20_Granite600x600_MauNau` | 20 granite + 30 screed | 50 |
| `FA_FF_M40-TL10_Wood_MauSang` | 20 engineered wood + 30 screed | 50 |
| `FA_FS_AC200_BeTongCotThep` | 200 reinforced concrete slab | 200 |
| `FA_FS_CS200_BeTongDa` | 200 lean concrete | 200 |
| **Non-standard (R3):** Generic 150mm, 150mm Foundation Slab | | |

> ⚠ The type names say M40/M30 + TL10/NS20, but the layers are 20 + 30 = 50 mm. Name vs build-up: `Cần xác nhận lại`.

## Roofs / ceilings
Roofs: Generic - 400mm, Sloped Glazing. Ceilings: Generic, 600 x 1200mm Grid, Generic - 300mm. All are Autodesk defaults (R3); company types `[Chờ bổ sung]`.

## Loadable families (95 types)
| Category | Company families |
|---|---|
| Doors | CuaChongChay_1Canh (800x2200, 1200x2200), CuaChongChay_2Canh (1600x2200), CuaGoCongNghiep (900x2200), CuaGoCongNghiep_WC (770x2200), CuaNhomKinh_2CanhMoLua (2400x2700), CuaNhom_1Canh_MoQuay (900x2200) |
| Windows | CuaNhomKinh_* (900x2300, 1800x2300, 2400x2300, 1800x1300) |
| Furniture / kitchen | BanAn, BanHoc, GiuongNgu, SofaThang, TuAo, TuGiay, Bep*, TuLanh*, ChauRuaDoi |
| Plumbing | Lavabo, Shower, VachTamKinh_*, PheuThuSan, MayGiat, LoGiay… |
| Annotation | AV_Door Tag, AV_Funiture Tag, Room_Tag, AV_Grid Head - Circle, Level (SFL / SFL+FFL), AV_Spot Elevation, AV_View Title, AV_Section Tail_Filled, CatLopCauTao_2d, MuiTen_2d, Slope Arow |
| Title blocks | KhungTen_A1, BiaTong, BiaKi, BiaBoMon, BiaDanhMucBanVe |

Family / type names follow `<Name>_<Variant>` and `WxH` sizes (observed, not a rule).

## Materials (R1: company materials start with `AV_`)
Company: AV_GachXay, AV_VuaTratTuong, AV_BeTongCotThep, AV_BeTongDa, AV_Glass, AV_Aluminum, AV_KhungXingfa_Ghi, AV_GoCongNghiep_Cua, AV_SanGoCongNghiep, AV_Ceramic_*, AV_FloorFinish_*, AV_Granite_*, AV_Ceiling_600x1200, AV_LenDa_WC, AV_MatGuong, AV_VatLieu* …
Non-company materials (Autodesk defaults, Render Material …, Dynamo): list in QA, don't remove.
