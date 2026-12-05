# 11 — PDF QC (kiểm tra bản vẽ PDF)

Checks drawing PDFs, both AutoCAD plots and Revit exports, before they are issued. It writes an Excel issue list. **The tool only reads the PDFs.** It never changes, moves or saves them. The `pdf-qc` agent (`E:\AI\.claude\agents\pdf-qc.md`) runs it and adds a visual review page by page.

## Run
Use Python 3.12 by full path, and **don't** add `-I` (it hides the PDF libraries). `py` opens Python 3.15, which has none of them.
```
%LOCALAPPDATA%\Programs\Python\Python312\python.exe 01_pdf_qc.py -pdf <file.pdf | folder> -outDir <new folder> [-list <drawing list .xlsx/.csv/.txt/.pdf>] [-paper A1] [-source auto|cad|revit]
... 01_pdf_qc.py -outDir <same folder> -merge visual.json        # adds the visual findings, rebuilds the xlsx
... 01_pdf_qc.py -zoom <file.pdf> -page 3 -rect 380,180,480,220 -out zoom.png [-dpi 200]   # mm from the top-left corner
```
Speed: a 7-page A1 test set takes about 2 s. Most of the time goes on rendering the page pictures.

## Output (`-outDir`)
- `qc_report.xlsx`
  - **Summary:** files, totals, and one row per check (PASS / FAIL / CHECK).
  - **By sheet** (the main tab, user's request 2026-11-23): one row per sheet, with **all its problems in one cell**. FAIL rows come first, then title-block problems before content problems, then the font / SHX lines that repeat on every sheet. Empty **Status** and **Note** columns are there for the user. The first row holds problems that apply to the whole set.
  - **Issues:** No | File | Page | Sheet no. | Group | Check | Result | Detail | Source (auto/visual). FAIL rows come first.
  - **Sheets:** one row per page with sheet no., how it was found, name, paper, size, fonts, issue counts and picture.
- `marked\<file>_QC.pdf` (user's request 2026-11-23: the mm coordinates could not be found in AutoCAD) is a **marked-up copy** of each PDF:
  - A red box with a number sits at every problem that has a place.
  - A note at each sheet's top-left lists all of its problems.
  - The numbers are the same as in that sheet's **By sheet** cell. Hover over a box, or open the comments list in the PDF viewer, to read the problem.
  - The source PDFs are only read; the copy is saved under a new name. It is about the same size as the source.
- The report gives places in words: `[title block]` or `[drawing, top-left]` / `top` / `centre` …, not mm.
- `qc.json` holds the same data for the agent. It includes each problem's box (`bbox`, in page points).
- `pages\pNNN_<file>.png` is the full page (longest side 2400 px). `pages\pNNN_<file>_tb.png` is the title-block crop at 200 dpi.

**FAIL** breaks the office standard. **CHECK** needs a person to look, because it may be intentional.

## Checks
| Group | Check | Result | Rule / source |
|---|---|---|---|
| Print setup | Paper size | FAIL if not the `-paper` size; CHECK for non-ISO sizes | ISO A0–A4 ± 2 mm |
| | Mixed paper sizes | CHECK | Pages differing from the most common size (only when `-paper` is not given) |
| | Blank page | FAIL | No text and almost no ink |
| | Paper edge | CHECK | Ink in the outer ~2 mm of the paper, which may be cut off when printed |
| | Font | FAIL | A font used by text that is not Arial, or a TCVN3/VNI font (`.Vn…`, `VNI-…`) (office-standard: Arial only) |
| | Font embedded | CHECK | Font not embedded in the PDF |
| | Vietnamese encoding | FAIL | Text that looks like TCVN3 or VNI (e.g. `Vieät`) |
| | Colour | CHECK | Page is black/grey only, although `InA1 - HGC.ctb` prints in colour |
| | Text layer | CHECK | No selectable text (SHX text, a scan, or a flattened page). Text checks are skipped and only the visual review applies |
| | PDF comments / PDF layers | CHECK | Markups left in, or PDF layers switched off (AutoCAD's hidden "SHX text" comments are not counted here) |
| | SHX text | FAIL | AutoCAD wrote SHX text (seen from its hidden "AutoCAD SHX Text" comments); office standard is Arial only. That text is not text-checked |
| | Student stamp | FAIL | "Autodesk Student/Educational" text |
| Title block | Sheet number | FAIL (CHECK if there is no text layer) | Revit `<AC\|AS\|AF\|AFF\|ACD>.NN.NN` (revit-tools `references/02_naming.md`). The bottom-right-most match is used, so callout references to other sheets are skipped. CAD sheets: found next to a label from `02_title_labels.json`, otherwise from the file name or bookmark |
| | Duplicate sheet number | FAIL | |
| | Sheet number format | CHECK | Dots/dashes differ from most sheets (e.g. `A.0801` among `A.08.NN`) |
| | Sheet number gap | CHECK | Gaps inside one group (everything before the last 2–3 digits, e.g. `A.06.` or `ACD.07.`). A sheet with no number often fills such a gap, so the gap tells you its likely number |
| | Sheet order | CHECK | Pages inside one PDF not in sheet-number order (e.g. A.08.19 before A.08.18) |
| | Title block missing | FAIL | Most sheets show the title-block labels, but this sheet (which has text) shows fewer than 2: printed without the title block (CT23 A.08.30) |
| | Number vs file name / bookmark | FAIL | Single-page files only for the file name |
| | Title block consistency | FAIL when the text is close to the set's value (likely a typo or an old value); CHECK when it is missing | Lines found on ≥ 60 % of the same-size sheets are taken as the set's values (project, company, date …). Names in fields (drafter …) are left out, because they change from sheet to sheet |
| | Title block text overlap | FAIL | Any two title-block texts overlapping (> 5 % of the smaller box). Example: A.05.02 CT1, where the drafter name sits on "QUẢN LÝ KỸ THUẬT" |
| | Title block text moved | CHECK | A title-block text sitting > 2.5 mm away from every place it usually sits. A place counts as usual when ≥ 30 % of the sheets use it, so a name printed in two fields on every sheet is fine (CT5: BÙI NGỌC LÂM). Sheet-name lines are left out |
| | Text written twice | CHECK | The same title-block text twice on top of itself |
| | Signature missing | FAIL | The sign-off area under a `signature_fields` label (TỔNG GIÁM ĐỐC, CHỦ NHIỆM DỰ ÁN, CHỦ TRÌ THIẾT KẾ, THIẾT KẾ VẼ, QUẢN LÝ KỸ THUẬT) has almost no ink once its texts and box lines are taken out, while the same field is signed on ≥ 30 % of the set (CT1 A.07.17). A signature is lines or a picture, never text. Ink means darker than 245 / 255, because some signatures are plotted very light grey. Unsigned fields score 0–5 and signed ones 150–600 |
| | Empty title-block field | FAIL | Nothing under a field label: `field_labels` in `02_title_labels.json` (CHỦ NHIỆM DỰ ÁN, CHỦ TRÌ THIẾT KẾ, THIẾT KẾ VẼ, QUẢN LÝ KỸ THUẬT, TÊN BẢN VẼ), each with how far below the label its value may start, measured on A1 and scaled by paper size (A0 × 1.41) |
| | Drawing title scale | FAIL | `TL : 1/xx` scale not in 1/5, 10, 20, 25, 50, 75, 100, 150, 200, 250, 500 (office-standard) |
| | Bilingual title | FAIL when the VN and EN scales differ or EN has no VN line; CHECK when VN has no EN line (section MTEXT titles carry TL only). 10 or more VN-only titles → one set row listing the pages. `TL 1:50` is read like `TL 1/50` | `05_drawing-titles/README.md` |
| | Drawing title case | CHECK | Title not UPPERCASE |
| | Drawing list | FAIL | From `-list`, or a page that shows ≥ 5 other sheet numbers: sheets missing from the set or from the list |
| Content | Overlapping text | CHECK | Text boxes overlapping > 30 % (max 20 per page) |
| | Leftover text | FAIL | `{3D}`, `Copy of`, `Unnamed`, `Chưa đặt tên`, `XXX`, `?`, `###` (an unfilled reference, e.g. "Chi tiết xem bản vẽ #######"). `XXXX` can be part of a drawn symbol (CT1 lift call panel): the visual review clears it |
| | (all) | | More than 3 rows of one check on one page → one row with the count and the first 3 |
| | Placeholder text | CHECK | Revit default values (`Owner`, `Project Name`, `Author`, `Designer`, `Issue Date` …) as a whole line |
| | Draft stamp | CHECK | `DRAFT`, `BẢN NHÁP`, `PRELIMINARY`, `NOT FOR CONSTRUCTION` |
| Visual (agent) | Anything seen on the pictures | FAIL/CHECK | Empty viewports, missing dims/tags, leftover red-lines or temporary objects, cut-off views, wrong revision, typos |

## Limits and open items
- **Title-block region:** when the sheet number is in the bottom-right corner, the title block is the **full-height strip on the right**, starting at the `TÊN BẢN VẼ` label (the office CAD title block, CT1). Otherwise the region runs from 20 % of the page width left of the number to the right edge, and from 45 % of the page height above it to the bottom. The Revit title block `KhungTen_A1` is not yet tested. `Cần xác nhận lại`
- **`02_title_labels.json`:** `KÝ HIỆU BẢN VẼ` (number) and `TÊN BẢN VẼ` (name) are confirmed on CT1. The other words are still a starter list. `Cần xác nhận lại`
- **Revit view titles:** whether Revit sheets use `TL : 1/xx` / `SCALE : 1/xx` is `Cần xác nhận lại`. When they show no such titles, the tool reports CHECK.
- **Revision and date** are not checked one by one. The title-block consistency check catches values that differ from the rest of the set, and the agent reads the revision on each title-block crop.
- **Tags or annotations cut by a viewport edge are NOT found** (CT1 A.08.09, user 2026-11-23). AutoCAD leaves out the part outside the viewport, so the PDF only has a leader or a half object ending on the viewport edge, which looks the same as a wall or grid cropped on purpose. A rule built on leader lines that start on a viewport edge was tried and gave 160 false hits on one PDF while still missing the real one. This needs a DWG check: annotation objects whose extents cross a viewport boundary.
- **AutoCAD SHX text** is drawn as lines in the PDF, so no text checks can run on it (see Text layer). Arial TrueType text is fully checked.
- Tested on a synthetic 7-page set (11 planted faults, all found) and on the real AutoCAD sets CT1 (67 sheets, about 30 s), CT23 (120 sheets incl. 3 A0, about 115 s) and CT5 (68 sheets, about 55 s). See the changelog. No Revit-exported set has been run yet.
