# 05 — Parameters, schedules, DWG export

Source: `11_parameters.json`, `12_schedules.json`, `13_dwg-export.json`.

## Project parameters (24)
| Name | Bound to | Type | Shared |
|---|---|---|---|
| Giai đoạn, Tên Hồ Sơ, Hạng Mục, Sheet Perfix, Client Address | Project Information | Text | Yes |
| TempLPar_ARUtils, tmpARUtils-Length | Project Information | Length | Yes (add-in helper params) |
| Hạng Mục, Phần 1–4, Tên Bộ Môn, Lọc Giai Đoạn Hồ Sơ, Lọc Thư Mục Sheet | Sheets | Text | Yes |
| STT Bản Vẽ | Sheets | Integer | No |
| Lọc View, Lọc View 1 | Views | Text | Yes (drive browser organisation) |
| Location, Floor comment, Wall comment, Celling comment | Rooms | Text | Yes (finish schedule) |
| Occupant | Rooms | Text | No |
| Số lượng | Parking (type) | Integer | No |

The shared parameter file (.txt) isn't in the template: `[Chờ bổ sung]` if scripts must add these parameters to other models.

## Schedules (6)
| Schedule | Category | Fields |
|---|---|---|
| DANH MỤC BẢN VẼ THIẾT KẾ BẢN VẼ THI CÔNG | Sheets | STT Bản Vẽ, Sheet Number, Sheet Name, Drawn By, Lọc Giai Đoạn Hồ Sơ, Lọc Thư Mục Sheet |
| DANH MỤC BẢN VẼ THIẾT KẾ CƠ SỞ / DANH MỤC BẢN VẼ PCCC | Sheets | STT Bản Vẽ, KÝ HIỆU BẢN VẼ, Sheet Name, Drawn By, Lọc… |
| THỐNG KÊ CỬA ĐI / THỐNG KÊ CỬA SỔ | Doors / Windows | Description, Type Mark, Width, Height, Count, Level |
| BẢNG CHỈ DẪN VẬT LIỆU HOÀN THIỆN | Rooms | Location, Number, Name, Floor/Base/Wall/Ceiling Finish + comments, Base Offset |

## DWG export (R4: keep AIA mapping)
| Setting | Value |
|---|---|
| Setup name | `AV-Export Cad` |
| Layer mapping | AIA (391 layers, 722 entries) |
| File version | AutoCAD 2007 |
| Merged views | Yes (no xrefs) |
| Shared coordinates | No |
| Colours | Index colours |
| Line scaling | Paper space |
| Text | Exact |

Main category → layer (colour): Walls → A-WALL (160, cut CUT-WALL 255), Doors → A-DOOR (163), Windows → A-GLAZ (163), Floors → A-FLOR (251), Columns → A-COT KIEN TRUC (251), Structural Columns → S-COLS (10), Stairs → S-STRS (160, cut NET CAT 10), Railings → A-FLOR-HRAL (163), Ceilings → A-CLNG (13), Furniture → I-FURN (144), Plumbing → P-SANR-FIXT (88), Dimensions → A-ANNO-DIMS (211), Text → G-ANNO-TEXT (50), Grids → S-GRID (1), Levels → A-FLOR-LEVL (51), Lines → A-DETL (90).
Full table: `01_template-extract/01_copy/13_dwg-export.json`.

Revit-exported DWGs are **exempt** from the 14-layer CAD rule (user decision 2026-10-21). They still print with `InA1 - HGC.ctb`, whose weights follow these AIA colours.
