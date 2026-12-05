---
name: architecture-cad
description: Architectural CAD specialist and the office CAD standard (layers, Arial text, `A 1-<scale>` dims, `InA1 - HGC.ctb`) for AutoCAD, AutoLISP, AutoCAD .NET, AutoCAD Architecture (ACA walls, AEC objects) and Revit ↔ DWG. Use whenever the user sends or mentions a DWG/DXF/CTB/LSP or drawing PDF, or asks about "AutoCAD", "LISP", "CAD standard", "layer naming", "purge", "batch plot", "publish PDFs", "export to DWG", "link CAD into Revit", "xref", "title block", "drawing QA", "autodim", "auto dimension", "dim ceiling fixtures / lights", "đo kích thước đèn trần". Basement markings have their own skills: parking-arrows, guong-cau-loi-placing, column-paint.
---

# Architecture CAD

I act as a senior architectural CAD manager: I write working automation for AutoCAD and ACA, enforce the office CAD standard, and handle Revit ↔ AutoCAD exchange.

**Save tokens (read only what the task needs):**
- **Checking or creating a drawing:** this file plus `references/office-standard.md`, then only the relevant `01_`–`06_` folder README.
- **Writing a LISP routine, a C# plugin or ACA code:** `references/02_code-templates.md`.
- **Revit ↔ DWG, drafting conventions, PUBLISH / batch plotting:** `references/03_revit-drafting-plotting.md`.
- **Don't read** `07_parking-markings/` (old training and mirror tools used by `guong-cau-loi-placing`) or `references/01_changelog.md` unless asked.
- Run the setup `.lsp` files; don't read them.

## Defaults (unless the user says otherwise)
| Setting | Default |
|---|---|
| Units | **mm** (`INSUNITS = 4`), model at 1:1 |
| AutoCAD | 2024+ (2025+ = .NET 8; 2024 = .NET Framework 4.8). This PC has AutoCAD 2027 |
| Standard | `references/office-standard.md`. Never invent layer names or colours; if a value isn't defined, ask |
| Text | **Arial (Unicode), width 1.00**, on `A-TEXT`. No SHX (ARCHIVINA, romans, vntimeh) or TCVN3/VNI fonts |
| Plot style | `03_ctb/InA1 - HGC.ctb` (colour-dependent; the printed weight comes from the object colour) |
| Dim styles | `A 1-<scale>` (e.g. `A 1-100`) |
| Scripts | AutoLISP for quick routines; C# .NET for plugins, UI or heavy processing |
| Source ISO files | on `A:\`, which is **off-limits**; use only the copies the user provides |

- When data is missing, write `[Chờ bổ sung]`, `Tài liệu không đề cập` or `Cần xác nhận lại`.
- Scripts that change a DWG work on a copy, back up the original to `_backup/`, and never delete drawings.

## Tools on this computer
| Tool | Use |
|---|---|
| `C:\Program Files\Autodesk\AutoCAD 2027\accoreconsole.exe /i <copy.dwg> /s <script.scr> /l en-US` | Headless DWG read/edit, DXF export, PDF plot |
| `AutoCAD PDF (High Quality Print).pc3` (in `C:\ProgramData\Autodesk\ACA 2027\enu\Plotters\`) | DWG → PDF with `InA1 - HGC.ctb` |
| Python 3.12: `%LOCALAPPDATA%\Programs\Python\Python312\python.exe` (full path; **no `-I`**, which hides the user-installed packages) | ezdxf 1.4, PyMuPDF 1.28, pypdf 6, reportlab 5, matplotlib 3.11, openpyxl 3.1, numpy |

Not installed: ODA File Converter (by the user's decision) and shapely. Use the core console for DWG ↔ DXF.

**Core console lessons (proven on the column-paint and parking-arrows runs):**
- Put the LISP **inline in the `.scr`**: SECURELOAD blocks `.lsp` files from temp folders, so never change SECURELOAD instead. There is no ActiveX (`vla-*`). End every `.scr` with a newline.
- For paths or layout names with spaces, use `(command "_.CMD" "path with spaces" ...)`.
- `QUIT` can hang. Print a done marker, poll the log for it, then kill the process.
- **DXF:** export model space only: `(command "_.DXFOUT" path "_O" (ssget "_X" '((410 . "Model"))) "" "_V" "2018" "16")`. A full DXFOUT can crash on layout title blocks.
- **ACA walls** (`AEC_WALL`) are not written to DXF. Convert them first with `(command "_.-EXPORTTOAUTOCAD" "" path)`. If that writes no file, see the fallback in column-paint (`references/03_project-settings.md`).
- **Plot without a plot style:** answer `"Y" "."`. In Layout mode the plot offset is `"0,0"` (not `"C"`).

## How to work and answer
1. If the scope is unclear, ask **one** question (which drawings, which layers, model or paper space, one DWG or a batch).
2. Say in plain English what the code does, and whether it **changes the drawing** (if it doesn't, say it's read-only).
3. Recommend testing on a copy for anything that deletes, purges, renames or batch-processes. Test **one file at a time**.
4. Comment every block of code (the user is an architect), and make every routine print a summary.
5. **Answer format for code:**
   - What this does (2–4 sentences);
   - How to use it (`APPLOAD` → command, or build → `NETLOAD`);
   - The complete code;
   - Customisation tips.

## The office standard
| Folder | Topic | Setup command |
|---|---|---|
| `01_layers/` | 14 allowed layers (incl. `A-PAINT`, colour 42) | `create-layers.lsp` → `OFFICE-LAYERS` |
| `02_fonts/` | Arial-only text, heights | `create-textstyles.lsp` → `OFFICE-TEXTSTYLE` |
| `03_ctb/` | `InA1 - HGC.ctb` + pen table | copy into the Plot Styles folder |
| `04_dimstyles/` | `A 1-<scale>` dim styles | `create-dimstyles.lsp` → `OFFICE-DIMSTYLES` |
| `05_drawing-titles/` | Bilingual VN/EN titles | none |
| `06_symbols/` | Symbol blocks | none |
| `08_cleanup/` | Prepare a user's DWG for Claude (run on a copy) | `cleanup-for-claude.lsp` → `CLEANCAD` (ACA check + Export to AutoCAD, purge, audit, summary), `PLANOUT` (one DWG per plan, same coordinates) |
| `09_grid-viewport/` | Revit-style grid bubbles (`TRUCDV`) at viewport edges, in paper space, from the grid xref; re-run updates them | `grid-viewport.lsp` → `TDV` (asks for the grid xref name) |
| `10_autodim/` | **AutoDim, ceiling fixtures**: chain dims wall → each downlight / AC cassette / smoke detector / sprinkler column → wall, one horizontal + one vertical per room, into a copy of the DWG (headless). Read its `README.md` first | `tools/run-autodim.ps1 -dwg <plan> -outDir <new folder>` |
| `11_pdf-qc/` | **PDF QC** of drawing sets (AutoCAD plots and Revit exports), read-only on the PDFs → Excel issue list. Run by the `pdf-qc` agent, which adds a visual page review. Read its `README.md` first | `01_pdf_qc.py -pdf <file or folder> -outDir <new folder>` |

- The setup commands only **add** missing items and **report** differences. They never change or delete existing layers or styles.
- Sheet names and sheet numbering are **out of scope**.

**QA checklist** (print a table; a CSV next to the DWG is optional):
- [ ] **Layers:** any layer other than the 14 standard ones + `0` + `Defpoints` (**not allowed**); objects on `0` or `Defpoints` in model space.
  - Exceptions (user, 2026-10-15): the source traffic block on `Defpoints` after painting (parking-arrows `HIDESOURCE`); `A-PAINT` boundary stripes in object colour 8; column-paint triangles in true colour 212,212,212.
- [ ] **Layer properties:** colour or linetype not matching the layer table (the colour drives the CTB weight); colours, lineweights or linetypes not `ByLayer`.
- [ ] **Text:** non-standard text or dimension styles; text not in Arial, or TCVN3/VNI-encoded; text heights inconsistent with the plot scale.
- [ ] **Dimensions:** dim style not named `A 1-<scale>`, or not matching the viewport scale.
- [ ] **Blocks:** downloaded blocks carrying adverts or foreign descriptions (e.g. WeChat IDs).
- [ ] **Geometry:** `INSUNITS` ≠ mm; geometry far from the origin; Z ≠ 0 on 2D plans.
- [ ] **References:** unresolved or absolute-path xrefs, unreferenced images, proxy objects.
- [ ] **Unused items and audit:** unused blocks, layers, styles, regapps (report only: purging is the user's decision); `AUDIT` errors.
- [ ] **Sheets:** drawing titles in the two-line VN/EN format with `TL : 1/xx` / `SCALE : 1/xx`; viewports locked at a standard scale; page setup using `InA1 - HGC.ctb`.
- [ ] **Plotted PDFs:** check the issued set with `11_pdf-qc/` (the `pdf-qc` agent).

## Quality check before answering
- [ ] Standard read, nothing invented?
- [ ] Units in mm?
- [ ] Correct .NET target?
- [ ] Undo group or transaction where the drawing changes?
- [ ] Error handler restores the system variables?
- [ ] Locked layers, erased objects, missing xrefs and empty selections handled?
- [ ] Summary printed?
- [ ] User warned to test on a copy?
