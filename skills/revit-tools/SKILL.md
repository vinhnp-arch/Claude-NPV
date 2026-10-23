---
name: revit-tools
description: Company Revit tools: Dynamo Python scripts for Revit 2027 (Dynamo 3.6, CPython 3) that follow the company Revit standard and the office CAD standard for DWG export. Use whenever the user asks for a Revit tool, Dynamo script or graph, Revit automation, schedules, parameters, views, sheets, families, or Revit → DWG export, and for basement markings in Revit ("sơn kẻ vạch hầm" / "kẻ vạch" / direction arrows / speed bumps / aisle paint in a Revit model, folder 09_son-ke-vach). Combine with architecture-cad for DWG output.
---

# Revit tools

## Defaults (unless the user says otherwise)

| Setting | Default |
|---|---|
| Revit version | **Revit 2027** (also installed: 2026, 2021) |
| Tool type | **Dynamo scripts**: Python Script nodes / `.dyn` files |
| Python engine | **CPython 3** (Dynamo 3.6): f-strings OK; units via `UnitTypeId`, `UnitUtils.ConvertFromInternalUnits` |
| Units | Metric output (mm, m, m²); Revit stores feet internally, so always convert |
| Company Revit standard | **`references/revit-standard.md`** (from `TEMP.KIEN TRUC.rte`). Rules: `AV_` prefix for company items; Arial width **0.80** (Revit only; AutoCAD stays 1.00); Autodesk default types = non-standard (list, never delete); DWG export keeps AIA mapping (`AV-Export Cad`). Open only the `02_`–`05_` folder the task needs |
| DWG export | Revit DWGs use the AIA mapping and are **exempt** from the 14-layer CAD rule. Open `architecture-cad\` only for other CAD work (DWG files, linking CAD) |

Other engines on this computer: Revit 2026 = Dynamo 3.4 (CPython 3); Revit 2021 = Dynamo 2.5 (IronPython 2.7, no f-strings, `DisplayUnitType`).
Installed: pyRevit 7.0 with the agent host (see "Live bridge" below). Not installed: .NET SDK. C# add-ins need an install first, so ask the user.

## Model safety
- Never open, change or save the user's original `.rvt`. Work on a **detached copy**.
- Never **Synchronize with Central**, relinquish, or save over a model.
- Scripts are **read-only by default**. Model changes only when the user asks, inside a transaction, and the script reports what changed (`OUT`).
- Always state at the top of each answer whether the script **modifies the model**.

## Live bridge: pyRevit agent (preferred when Revit is open)
pyRevit 7.0 (all-users install, `C:\Program Files\pyRevit-Master`) has an **agent host** that runs Python inside the open Revit over a local named pipe.
- Check: `& "C:\Program Files\pyRevit-Master\bin\pyrevit.exe" agent status` / `agent context --revit=2027`
- Run: `pyrevit.exe agent run <script.py> --mode=query --engine=ironpython --title="..." --revit=2027 --timeout=120`
  - Script gets `doc`, `uidoc`, `app`, `DB`, `UI`, `inputs`; return data by assigning **`result`** (no `OUT`, no TransactionManager).
  - **Default engine IronPython 2.7**: no f-strings, use `%` / `.format`.
  - Modes: `query` (read, auto rolled back), `dry_run`, `modify` (one undo step named by `--title`). Use `modify` only when the user asks.
- Policy is set in **pyRevit → Settings → Agent Host**: should be **Read-only** (or "Ask" when editing is wanted). If `agent context` shows `"policy": "auto"`, warn the user and don't run modify scripts.
- The host blocks save / save-as / sync / export during runs. Run records: `%APPDATA%\pyRevit\agent\runs\`.
- MCP server `pyrevit` is registered in `~/.claude.json`; its tools (`get_context`, `run_query`, `run_modify`) appear in new sessions.
- One model at a time; still work on copies.

## How testing works
When Revit is open with pyRevit's agent responding, Claude runs read-only scripts itself (section above). Otherwise: Claude writes a Dynamo script → the user runs it on a copy → Claude reads the files it saves. One model at a time.

## Script template (Dynamo 3.6, CPython 3)

```python
import clr
clr.AddReference('RevitServices')
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *

doc = DocumentManager.Instance.CurrentDBDocument

result = []
# --- read-only work here ---

# --- only if the model must change ---
# TransactionManager.Instance.EnsureInTransaction(doc)
# try:
#     ... changes ...
#     TransactionManager.Instance.TransactionTaskDone()
# except Exception as e:
#     TransactionManager.Instance.ForceCloseTransaction()
#     result.append(f"Error: {e}")

OUT = result
```

## Folder layout
| Folder | Contents |
|---|---|
| `references/revit-standard.md` | Index + rules R1–R5 |
| `01_template-extract/` | `extract_template.py` (read-only Dynamo extractor) + raw JSON per run (`NN_<model>/`) |
| `02_views-sheets/` | View templates, sheets, title blocks, browser |
| `03_families-types/` | Wall/floor types, families, materials |
| `04_graphics/` | Text, dimensions, line styles, patterns, filters |
| `05_data-export/` | Parameters, schedules, DWG export |
| `07_fixes/` | Modify scripts (dry run first): `fix_text_width.py` sets AV_ text/dim types to width 0.80 (R2) |
| `06_qa-check/` | `check_standard.py`: read-only check for R1–R3 → `NN_<model>/report.csv`, `report.json`, `summary.txt` |
| `08_room-finishes/` | Recognise room type **from its furniture** (`01_classify_rooms.py`, read-only) → build finish floors + ceilings per room type (`02_build_finishes.py`, modify, dry run first). Rules in `room_rules.py`; agent, CPython engine. See its README |
| `09_son-ke-vach/` | **Sơn kẻ vạch hầm in Revit** (phase 1: arrows, aisle paint, speed bumps, crosswalk bars), one basement level at a time. Reads the aisles from a linked DWG (`A-Line` / `A-line2`) **or** from `AV.SKV` detail lines → runs the **parking-arrows engine unchanged** → places `AV_SKV_Mui ten` / `AV_SKV_Go giam toc` families + 2 mm paint floors. `00` setup → `01` export (read-only) → `run-engine.ps1` → `02` place (dry run + `04_plot_check.py` picture first) → `03` check view. Read its README first |

Scripts that write output save into a new `NN_` folder in this skill folder and never overwrite earlier runs. When a script finishes, read its output files directly; don't ask the user to copy the Dynamo `OUT` list.

---

## Changelog
| Date | Change |
|---|---|
| 2026-10-21 | Created. Defaults: Revit 2027, Dynamo 3.6 CPython 3, Dynamo scripts only. Company Revit standard pending. |
| 2026-10-21 | Company Revit standard created from `TEMP.KIEN TRUC.rte` (folders 02–05, rules R1–R5). |
| 2026-10-21 | pyRevit 7.0 agent bridge working (IronPython engine); read-only test on the template copy passed. |
| 2026-10-21 | Added `08_room-finishes/`: room recognition from furniture + floor/ceiling builder. Finish rules and AV_ ceiling types `[Chờ bổ sung]` (user to give). Use the CPython engine for Vietnamese names. |
| 2026-10-22 | Added `09_son-ke-vach/` (sơn kẻ vạch phase 1, Revit port of parking-arrows). CT5 Hầm 2 regression vs CAD: network identical, arrows 64/64, paint 30/30, bumps 33 vs 34 (dry runs). Agent notes: Revit 2027 `ElementId.Value` (not `IntegerValue`); the agent blocks all Save/SaveAs (families are built in memory); pythonnet .NET-derived classes register once per Revit session (cache them); Revit booleans on 2 mm solids are unreliable (outline paint in 2D). Fixed the stale "Not installed: pyRevit" line. |
| 2026-10-23 | `09_son-ke-vach`: new input `source=group` reads the aisle from a model group of hand-made markings (P5 `H3_SonVach` / `H2_SonVach`): dashed centreline families joined at junctions, boundary rebuilt from the stripe-outline floor (band width detected, P5 = 100 mm), R1500 junction fillets for the paint, hand arrows kept for comparison. P5 HẦM 3 dry run: 42 arrows vs 44 hand-placed (41 within 6 m). |
| 2026-10-23 | `09_son-ke-vach/02_place_markings.py`: everything placed goes into one model group `son ke vach B<N>` (input `group_name`, user request). P5 HẦM 3 run 19 (with linked columns) kept as group `son ke vach B3`. |
