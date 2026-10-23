# Company Revit Standard: index

**Source:** company template `TEMP.KIEN TRUC.rte` (Revit 2021 format, build 20200220), extracted read-only in Revit 2027 on 2026-10-21.
Raw data: `../01_template-extract/01_copy/*.json`.
If a value isn't documented, don't invent one. Use `[Chờ bổ sung]`, `Tài liệu không đề cập` or `Cần xác nhận lại`.

## Rules (confirmed by the user, 2026-10-21)

| # | Rule |
|---|---|
| R1 | **Company items use the `AV_` prefix:** materials, text types, dimension types, tags and other annotation types created by the company |
| R2 | **Text and dimension text: Arial, width factor 0.80** (Revit only, user 2026-10-21; AutoCAD stays 1.00). The template's `AV_` types at 0.8 are standard |
| R3 | **Leftover Autodesk default types are non-standard.** QA lists them; the user decides whether to remove them (Claude never deletes) |
| R4 | **DWG export keeps the AIA layer mapping** (setup `AV-Export Cad`). Revit-exported DWGs are exempt from the 14-layer CAD rule |
| R5 | Template is the starting point for all architectural projects (Revit 2027; the 2021 template is upgraded per project) |

## Where everything is

| Topic | Folder |
|---|---|
| Views, view templates, sheets, title blocks, browser | [`../02_views-sheets/`](../02_views-sheets/README.md) |
| Wall / floor / roof / ceiling types, families, materials | [`../03_families-types/`](../03_families-types/README.md) |
| Text, dimensions, line styles, patterns, filters | [`../04_graphics/`](../04_graphics/README.md) |
| Parameters, schedules, DWG export | [`../05_data-export/`](../05_data-export/README.md) |

## Observed but NOT rules (user did not confirm; don't enforce)
- Wall / floor type codes: `WA_M15-B150-M15`, `WS_AC200`, `FA_FF_…`, `FA_FS_…`
- View template numbering `N.N Name` by drawing set
- Sheet numbers `A-x.xxx`

## Changelog
| Date | Change |
|---|---|
| 2026-10-21 | Created from `TEMP.KIEN TRUC.rte`. Rules R1–R5 confirmed by the user. |
| 2026-10-21 | R2 changed: Revit width factor is **0.80** (was 1.00). AutoCAD unchanged (1.00). |
