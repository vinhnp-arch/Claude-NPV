# 23 File status (Tình trạng file)

**The report is read-only.** Since v0.3 the button also **offers a clean-up** after the report (see below); that part changes the model, but only after you tick, preview and confirm it. The report itself covers the state of the open model, and what makes it large or slow. Each item is graded ✅ OK, ⚠️ to check or ❌ problem, with advice in plain words. Nothing in the model is changed: no transaction, no save, no sync.

User request (2026-11-17): a tool that reports the current file status, and checks what makes the file lag or grow too large.

## How to run
- **Button:** NPV_Tool → Model → **File status**. Pick **Quick**, **Full + geometry** or **Full + family sizes in MB** (about 1 min).
  - The report opens in pyRevit's output window, in EN or VI following the Dàn trang language.
  - "Top actions" come first, then one table per section.
  - Element ids in the tables are links: click one to select the element in Revit.
  - The report is saved to `23_file-status\NN_<model>_<YYYYMMDD-HHMM>\` as `report.html` (the output window) and `summary.json` (the numbers, kept for later comparisons).
- **Agent:** `01_file_status.py` via `run_query` (CPython or IronPython). Inputs:
  - `lang` (en / vi)
  - `deep` (geometry scan)
  - `sizes` (family sizes; implies `deep`)
  - `measure` (False = open the families but don't save the temp copy; agent runs must use this, because the agent blocks Save As)
  - `disk` (False = don't read the .rvt on disk)
  - `only_problems`
- **Library:** `11_pyrevit\AV_Tools.extension\lib\av_file_status.py`.
  - `run(doc, lang, deep, disk, progress)` returns `rows`, `counts`, `top`, `summary` and `timings`.
  - Folders and saving: `next_folder()`, `save_summary()`.

## What it checks
| Section | Checks |
|---|---|
| File & worksharing | Path; size on disk; last saved; Revit version the file was saved in vs the running one (`BasicFileInfo`, file header only); not workshared / detached / local / **central opened directly** (❌); unsaved changes; starting view (none or a heavy plan / 3D = ⚠️). Per workset: open or closed, editable, owner, element count. Links sharing a workset with model elements (they can't be closed when opening the file). |
| Size & lag causes | Imported (not linked) CAD with its view; CAD visible in all views (not "current view only"); raster images (largest in px); **purgeable items** (`Document.GetUnusedElements`, by kind); families / types / instances; in-place families by category; most-placed families; groups (unused types, largest = members × copies); design options; elements by category (top 15); line / fill patterns and line styles from CAD (`IMPORT-…`); views not on sheets (%); views named "Copy"; views without a template. **Full scan only:** heaviest families = geometry faces of one instance (Fine) × number of instances, top 10 (≥ 200,000 = ⚠️). |
| Model health | Warning count, and the top 10 warning types with element links. Rooms: placed / not placed / not enclosed or redundant. |
| Links | Each Revit / IFC / DWG / image / PDF link: loaded, **not found** or **unloaded** (❌; closed workset or unloaded only for you = ⚠️), overlay or attachment, nested, number placed, not pinned (⚠️), path. Link status comes from Revit itself: the tool never opens link paths. |
| Project summary | Project Information (⚠️ when Revit's placeholders such as "Project Name" or "Owner" are still there), phases, levels (m), counts of sheets / views / schedules / rooms / elements. |

## Size of large objects (v0.2, 2026-11-17)
User request: report the size of large objects. User choice: exact MB for the families most likely to be heavy.

Revit has no "size of this element" in its API. So:

| Object | How its size is found |
|---|---|
| **Families** (scan "Full + family sizes") | **Exact MB.** The tool opens each candidate family and saves a copy over ONE temp file, `%TEMP%\NPV_FileStatus\measure.rfa`, overwritten each time. It reads the file size and closes the family without saving. It also lists what is inside (CAD imports, images, nested families, types) and gives advice per family. Candidates, max 40 (`SIZE_CANDIDATES`), in this order: all title blocks (logos / CAD inside), most faces per copy, most geometry in total, most types, most placed. "About x % of the file" = measured MB ÷ .rvt size, a rough guide only (the project compresses differently). |
| **Raster images** | **Estimate**: width × height × 4 bytes (uncompressed). The project keeps the compressed image, so the real share is smaller. |
| **Imported CAD** (Full scans) | **Number of drawn objects** inside each import (curves, solids, blocks opened). There is no MB figure for these. |

Safety for the family step:
- The project is never changed.
- A family you have open in the Family Editor is skipped and never closed.
- Revit warnings raised inside the opened families are dismissed and errors rolled back (family documents only).
- Revit's "document warning" box shown when a family can't be opened is answered Cancel, so that family is skipped instead of stopping the scan. G19's `AV_ThangMayCanHo22x25` can't be opened at all ("Constraints are not satisfied").
- One temp file (+ a possible Revit backup `measure.0001.rfa`) stays in `%TEMP%\NPV_FileStatus\`.

G19 agent run (copies not saved, because the agent blocks Save As):
- 39 families opened / read / closed in 30.7 s (IronPython).
- Title blocks `Khung A1-TB` (3 CAD imports) and `Khung A1-tt` (2), `A1 metric` (3 images).
- D2 doors with 15–22 nested families.
- With Save As the button should take about 45–70 s (estimate, `Cần xác nhận lại`).
- The MB values are only measured when the user clicks the button.

## Clean-up (v0.3, 2026-11-17, changes the model)
User request: "can the tool offer to clean up automatically?" User choices:
- purge unused + CAD leftovers only;
- keep AV_ items and Autodesk defaults;
- checklist + preview.

**Flow:**
1. After the report, a checklist offers the two actions with their counts:
   - **Purge unused**: Revit's unused list, repeated up to 6 passes until nothing is left.
   - **CAD leftovers**: `IMPORT-` line styles no line uses, then `IMPORT-` line patterns nothing uses.
2. **Preview:** the clean-up runs and is then rolled back. It lists:
   - the counts by kind, and the first names;
   - what was kept and why;
   - CAD patterns still in use;
   - **the placed-element check**: every placed element is recorded before and checked after.
3. A confirm box shows the number of items. It adds a warning if you have unsaved changes, and a red warning if any placed element would disappear.
4. **Clean-up:** one TransactionGroup, so **one Ctrl+Z undoes it all**. Warnings are dismissed; an error rolls that step back. **It never saves.**
5. The report (with the clean-up) is saved to the run folder. Run File status again to see the new numbers.

Not offered on a read-only file or a central file opened directly.

**Kept, never deleted:**
- names starting `AV_` / `AV-` / `AV `, including families with such a name;
- types shown by Legend Components placed in legend views, and their families;
- Autodesk default types, materials and view templates: names containing a `DEFAULT_PATTERNS` entry, the same list as `06_qa-check` (rule R3). Edit both together.

The report's "Purgeable" row now grades only what the clean-up would remove ("+ n kept on purpose").

**CAD line patterns "in use"** = used by any of:
- a category, sub-category or CAD layer style (projection or cut);
- a category or filter override in a view or template;
- an ElementId parameter of a type (e.g. grid ends).

Not checked: per-element overrides in views; such lines would show Solid. Revit's own Purge doesn't list line patterns at all (G19: 0 of 376).

**G19 dry runs** (all rolled back):
- 2,705 items deleted in 3 passes:
  - 1,312 + 60 appearance assets
  - 353 CAD line patterns
  - 199 families
  - 114 materials
  - 73 group types
- Revit removed 27,943 more elements with them: the families' types and inner parts, and the unused group types' contents. Revit's Purge Unused does the same.
- Kept: 209 AV_ items, 80 Autodesk defaults, 23 CAD patterns in use.
- 0 of 13,000 placed elements lost; 0 failed.
- Timings: preview 16.8 s, clean-up 14.4–16.0 s.
- Report afterwards: purgeable ❌ 2,202 → ✅ 0, CAD patterns ❌ 376 → ⚠️ 23, problems 6 → 4.
- About 100 elements are "modified" by the purge (types whose nested families were purged, the CAD link styles refreshed); nothing visible is removed.

Lesson from the first preview: 201 "Legend Components" seemed lost. They are hidden per-type records (plain `Element`, in no view; G19 has 0 placed legend components), so the placed check now ignores such records.

Not yet run for real by the user (`Cần xác nhận lại`).

## Grading limits (`LIMITS` at the top of the lib, `Cần xác nhận lại`)
These are my proposal, not an office standard. Change the numbers in `LIMITS`.

| Item | ⚠️ from | ❌ from |
|---|---|---|
| File size | 300 MB | 600 MB |
| Warnings | 500 | 2000 |
| Imported CAD | 1 | 10 |
| CAD visible in all views | 1 | 5 |
| In-place families | 20 | 50 |
| Purgeable items | 200 | 1000 |
| Views not on sheets | 30 % | 50 % |
| Largest raster image (px) | 4000 | 8000 |
| Views named "Copy" | 20 | 100 |
| CAD patterns / line styles | 10 | 50 |
| Largest group (members × copies) | 500 | 2000 |
| Rooms not placed / not enclosed | 1 | 20 |
| One family (saved .rfa) | 5 MB | 15 MB |
| One image (uncompressed estimate) | 20 MB | 60 MB |
| One imported CAD (drawn objects) | 5000 | 20000 |

## Not covered
- Sizes of families outside the 40 candidates (measuring all of them = minutes on big models).
- Sizes of in-place families (Revit can't open them as a family file).
- Nested family depth.
- Elements borrowed by other users (needs a per-element worksharing check).

## Test runs (G19_A_B2-L2, 205.8 MB, 2026-11-17, read-only)
| Run | Time |
|---|---|
| IronPython quick | 8.2 s (elements by category 5.1 s, purge 1.7 s) |
| CPython full + geometry | 3.0 s |
| Button harness (EN + VI, output and forms faked, saved into the scratchpad) | OK: 5 section tables, numbered folders, `report.html` + `summary.json` |

Found on G19:
- 2480 purgeable items (1318 appearance assets, 237 families)
- 86 / 99 views not on sheets
- 63 rooms not placed
- 376 `IMPORT-…` line patterns
- DWG link `G19_tang tum, mai.dwg` not found; `ME.H2 RANH.dwg` unloaded
- no starting view
- Project Information still on Revit placeholders
- heaviest family `D2_ST_OP_TB_TayGat` (1,247 faces × 25)

Not yet clicked by the user in Revit (`Cần xác nhận lại`).
