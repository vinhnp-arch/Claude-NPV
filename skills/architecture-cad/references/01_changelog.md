# architecture-cad: changelog (moved from SKILL.md on 2026-10-21)

| Date | Change |
|---|---|
| 2026-10-13 | Initial version: AutoCAD/LISP/.NET, ACA, Revit interop, QA, drafting, plotting. Office standard pending (`references/office-standard.md`). |
| 2026-10-13 | Linked to the global rules: missing-data markers, `_backup/` copy of each original DWG, no deleting. |
| 2026-10-13 | Office standard created from `CAD STANDARD.dwg`: layer table, text, titles, symbols. Arial for all text; CTB plot styles; drive A: off-limits; new QA checks. |
| 2026-10-13 | Standard split into folders 01–06; CTB `InA1 - HGC.ctb` added; `A 1-<scale>` dim styles; Arial width 1.00; extra layers not allowed; sheet numbering out of scope; 3 tested setup scripts. |
| 2026-10-13 | CTB pen weights are the official plot weights (layer table weights outdated); colour printing. |
| 2026-10-13 | CTB for all sheet sizes; dimension values confirmed; standard complete. Global rule added: apply this standard to every CAD file the user sends. |
| 2026-10-13 | Added "Tools on this computer": Python 3.12 + ezdxf, PyMuPDF, pypdf, reportlab, matplotlib, openpyxl; AutoCAD PDF plotters. |
| 2026-10-13 | Added module `07_parking-markings/` (arrow placement rules trained with the user, placer tool, DWG export LISP) and its trigger phrases. |
| 2026-10-21 | Token optimisation (user's request). No standard value changed. SKILL.md cut from 16.6 KB to the essentials: defaults, tools, the standard and QA checklist, and a "save tokens" section saying what to read when. Moved word for word: LISP/.NET/ACA templates → `02_code-templates.md`; Revit interop, drafting and plotting → `03_revit-drafting-plotting.md`; the changelog → this file. Added the core-console lessons learned on the column-paint and parking-arrows runs. Description shortened; basement-marking requests now point to the separate skills. `07_parking-markings/` left in place, because `guong-cau-loi-placing` uses its files. |
| 2026-10-21 | New `08_cleanup/cleanup-for-claude.lsp` (user's request): `CLEANCAD` lists ACA objects (also nested in blocks) and offers `-EXPORTTOAUTOCAD`, then runs PURGE ×3 + regapps, AUDIT, and a summary; `PLANOUT` writes one DWG per boxed plan (WBLOCK at 0,0 + OOPS). Tested headless on a CT5 copy: 370 ACA objects found, plain copy written, audit 0 errors, PLANOUT file extents 111631,-140629 to 248112,-56894 (coordinates kept). In the core console, ACA is detected with `(getcname "-EXPORTTOAUTOCAD")`, and `layoutlist` isn't available. |
