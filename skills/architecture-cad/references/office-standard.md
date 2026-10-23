# Office CAD Standard (ISO công ty): index

**Source:** `CAD STANDARD.dwg` (company ISO library, saved 08/10/2026) and `InA1 - HGC.ctb`, read on 2026-10-13.
The source files are on drive `A:\`, which Claude must not access. Updates must come from copies the user provides.

**Rules for using the standard**
- The **written tables** in the source DWG are the standard. The layer properties stored in that DWG are out of date and must not be copied.
- If a value is not documented, don't invent one. Use `[Chờ bổ sung]`, `Tài liệu không đề cập` or `Cần xác nhận lại`.

## Where everything is

| Topic | Folder | Contents |
|---|---|---|
| Layers | [`../01_layers/`](../01_layers/README.md) | 14 allowed layers (colour, linetype, weights); `create-layers.lsp` → `OFFICE-LAYERS` |
| Fonts & text | [`../02_fonts/`](../02_fonts/README.md) | Arial only, width 1.00, text heights; `create-textstyles.lsp` → `OFFICE-TEXTSTYLE` |
| Plot style | [`../03_ctb/`](../03_ctb/README.md) | `InA1 - HGC.ctb`, pen table `ctb-pens.csv` |
| Dimensions | [`../04_dimstyles/`](../04_dimstyles/README.md) | `A 1-<scale>` styles; `create-dimstyles.lsp` → `OFFICE-DIMSTYLES` |
| Drawing titles | [`../05_drawing-titles/`](../05_drawing-titles/README.md) | Bilingual title formats and blocks |
| Symbols | [`../06_symbols/`](../06_symbols/README.md) | Symbol blocks and attributes |

## Summary of the standard

| Item | Standard |
|---|---|
| Units | Millimetres (`INSUNITS = 4`), model at 1:1 |
| Default annotation scale | 1:100 |
| Plot style | Colour-dependent: `InA1 - HGC.ctb` for **all sheet sizes** (**official**; its pen weights are the plot weights; prints in colour). Everything ByLayer |
| Layers | Only the 14 standard layers + `0` + `Defpoints`. **Any other layer is not allowed**. The 14th, `A-PAINT` (floor paint, colour 42), was added by the user on 2026-10-15 |
| Text | **Arial (Unicode), width 1.00**, layer `A-TEXT`; titles 5.0 / grid names 3.0 / notes and dims 2.0 mm printed; UPPERCASE |
| Dimensions | Styles named `A 1-<scale>` (e.g. `A 1-100` for 1/100), layer `A-DIM`, Arial 2.0, architectural ticks |
| Drawing titles | Two lines, Vietnamese / English, `TL : 1/xx` / `SCALE : 1/xx` |
| Sheet names / numbering | Not part of this standard |
| Standard scales | 1:5, 1:10, 1:20, 1:25, 1:50, 1:75, 1:100, 1:150, 1:200, 1:250, 1:500 (more on request) |

## Open questions
None. All resolved on 2026-10-13: the CTB is used for all sheet sizes, the `A 1-100` dimension values are confirmed, and title-block encoding and north arrow / scale bar blocks are out of scope.

## Known problems in the source DWG (do not copy)
- Layer colours and lineweights differ from the written table; `A-Dimension` used instead of `A-DIM`.
- Missing fonts (`vntimeh.shx`, AvantGarde); mixed TCVN3 and Unicode text; duplicate text and dimension styles.
- Downloaded block `设计行-半挂式台盆` with a WeChat advert.

---

## Changelog
| Date | Change |
|---|---|
| 2026-10-13 | Created from `CAD STANDARD.dwg`. Written table = standard; Arial for all text. |
| 2026-10-13 | Split into folders 01–06. Added CTB `InA1 - HGC.ctb`, `A 1-<scale>` dim styles, Arial width 1.00, extra layers not allowed, sheet numbering out of scope, 4 finish layers dropped. Setup scripts tested in AutoCAD 2027 core console. |
| 2026-10-13 | CTB weights made official (written-table lineweights outdated); colour printing confirmed. |
| 2026-10-13 | CTB used for all sheet sizes; `A 1-100` dimension values confirmed; title-block encoding and north arrow blocks out of scope. Standard complete. |
