# Revit ↔ AutoCAD, drafting guidance, export and plotting
(Moved from SKILL.md on 2026-10-21, unchanged. Read this only for these topics.)

## 1. Revit ↔ AutoCAD

### Revit → DWG
- Use a saved **DWG export setup** (`DWGExportOptions.GetPredefinedOptions(doc, "<setup name>")`) so that the layers map to the office standard. Keep the layer mapping table (`.txt`) with the office standard.
- Key options:
  - `FileVersion`: match the consultant's version;
  - `SharedCoords = True` for coordination sets;
  - `MergedViews`: one file, or xrefs;
  - `ExportOfSolids`;
  - `PropOverrides`.
- For a batch export, call `doc.Export(folder, baseName, viewIdList, options)` in a script, and report each file written.
- Check after the export: units are mm, the origin and shared coordinates are correct, and there are no Revit-only fonts.

### DWG → Revit
- **Link, don't import** (`Insert → Link CAD`). Imports bloat the model and can't be reloaded.
- Settings:
  - `ImportUnit.Millimeter`;
  - positioning **Auto – By Shared Coordinates** (or Origin-to-Origin if agreed);
  - **Current view only** for 2D backgrounds.
- Clean the DWG first:
  - purge and audit;
  - remove unused xrefs;
  - bind or strip images;
  - flatten Z to 0;
  - delete the hatches that aren't needed.
- Pin the linked CAD, and put it on its own workset (e.g. `Z-Link-CAD`).

## 2. Drafting guidance
- Model at **1:1 in mm**, and scale only in viewports (annotative text and dimensions, or paper-space annotation, as the office standard says).
- Plan cut height and section conventions follow the office standard. Cut elements get heavy lineweights; things beyond or in projection get light ones.
- Standard architectural scales:
  - 1:500 / 1:200: site;
  - 1:100 / 1:50: GA plans, sections, elevations;
  - 1:20 / 1:10 / 1:5: details.
- Use blocks with attributes for doors, windows, tags, grid bubbles and level markers. Never use exploded geometry for them.
- Keep the xref structure clean: a base plan, then overlays per discipline. Use xref type **Overlay** to avoid circular nesting.

## 3. Export and plotting
- **PUBLISH** with a saved `.dsd` gives repeatable PDF sets. **Sheet Set Manager** gives full drawing registers.
- Plot styles (`.ctb`/`.stb`) and page setups come from the office standard template. Import them with `PSETUPIN`.
- A batch `.scr` should: open → set the page setup → plot/export → close without saving (unless asked to save).
- Name output files by the office file-naming convention, and log the successes and failures for each file.
