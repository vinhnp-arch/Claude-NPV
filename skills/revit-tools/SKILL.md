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
| `10_dan-trang-hoan-thien/` | **Dàn trang hoàn thiện**: one callout → duplicates named `<callout> - <suffix>` 3 or 4 views (`count`), each with a view template or none + `scale` (default 1:50) for templates added later; ceiling rows get a matching callout on the level's ceiling plan → ONE new sheet, even grid laid out on the crop regions (2 × 2 / 2 + 1) inside the title block's drawing area. Modify, dry run first; agent, CPython. Logic in `11_pyrevit/.../lib/av_dan_trang.py`. See its README |
| `11_pyrevit/` | **pyRevit extension search path** (registered 2026-10-23): `AV_Tools.extension`, tab **AV Tools**. Buttons: Sheets → **Dàn trang hoàn thiện**. Shared code in `lib\` (Python 2/3: buttons run IronPython). Other PCs must register this folder once. See its README |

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
| 2026-10-23 | Added `10_dan-trang-hoan-thien/` (finish-sheet layout from a callout). Drawing area of `FPT P5_Khung A1` read from the family. P5 `HẦM 3(1) - Callout 1` dry run with test recipe 15.1/15.2/15.3: 3 views, 3 sheets, rolled back. Added `references/01_changelog.md`. |
| 2026-10-23 | `10_dan-trang-hoan-thien` v2 (user request): 3 or 4 views (`count`), all on ONE sheet in an even grid; views may have no template (set to `scale`, default 1:50); `kind: ceiling` without a template; layout on crop regions (bubbles/section heads outside the crop sit about 46/38 mm out on paper and change with templates). P5 kept: A.CD.2301, 4 views at 1:50 (v1 sheets undone by the user). Annotation crop offsets didn't change `View.Outline` in tests. |
| 2026-10-23 | Added `11_pyrevit/` (AV_Tools.extension, tab AV Tools; folder registered as a pyRevit extension path with the user's OK). Button Sheets → Dàn trang hoàn thiện asks for the callout, 3/4 views, sheet number and name. Logic moved to `lib/av_dan_trang.py`; `10_.../01_...py` is now the agent wrapper. Agent note: IronPython runs can't return Vietnamese text in `result` (ascii JSON error), so use CPython for results. |
| 2026-10-23 | Dàn trang hoàn thiện button v2 (user request): one WPF window (`ui.xaml`) with every option (callout, 3/4 views, name + optional template per view, scale, sheet number/name, live check for an existing sheet), remembers the last choices in the pyRevit config. Shared module: new input `callout_id`, `SHEET_NAME_PREFIX`. Agent note: test a WPF button by exec'ing its script up to the ShowDialog part as a **unicode** string (byte strings garble Vietnamese literals) and building the window without showing it. |
| 2026-10-23 | Dàn trang hoàn thiện button v3 (user request): many sheets per run (rows built in code), per-sheet `Lọc Giai Đoạn Hồ Sơ` / `Lọc Thư Mục Sheet` / `STT` (text params, existing values offered), "same for all" ticks, Number down, one TransactionGroup (all or nothing, one undo). Shared module: `sheet_params`, `SHEET_PARAMS`, `sheet_param_values()`. Agent note: IronPython needs `ElementId(Int64(x))` (plain int is ambiguous). |
| 2026-10-23 | Dàn trang hoàn thiện: "same callout on other levels" (⧉ per row → ⊕ rows; shared module `copy_from_id` / `host_plan_id`, helpers `other_levels`, `default_host_plan`, `callout_name_for_level`, `eid`). P5 dry runs OK. Agent note: in CPython agent runs, top-level list comprehensions can return None (`assigning None to unbound local` warnings); use plain loops in agent test scripts. Size check: button script about 560 lines, shared module about 520; about 4 s per sheet. |
| 2026-10-23 | Dàn trang hoàn thiện reliability pass: full button script tested with a harness (exec the script with `ShowDialog` / `forms.alert` / `SelectFromList` / `script.exit` / `print_md` / `ActiveView` patched, window driven from code), 6 scenarios OK. Fixed: template-controlled scale only shows after `doc.Regenerate()` (warning was never shown); key warnings now in the final alert. pyRevit config is JSON (bools/unicode round-trip fine). |
| 2026-10-23 | Dàn trang hoàn thiện stress test (P5, dry runs): 5 / 25 / 75 sheets × 4 views, 3.5–3.7 s per sheet, Revit memory +1–2 MB per sheet; the PC had only about 4 GB free. Added `batch_risk()` + limits (25 / 75 sheets, 300 views, 3 GB / 1 GB free), a live estimate line, a "Continue anyway?" check, a progress bar with Cancel and a memory safety stop (all roll back). Agent note: measure memory with `Process.PrivateMemorySize64` + `Microsoft.VisualBasic.Devices.ComputerInfo`; never stress Revit until it crashes (unsaved user work). |
| 2026-10-23 | **Dàn trang hoàn thiện v1.0 released.** Optimization for safety and smoothness: cached `View.Outline`, single regenerate plus a position check, warning swallower (IFailuresPreprocessor, IronPython only), worksharing ownership check, `finally` rollback, window caches. Speed is bound by Revit (`Viewport.Create` about 0.5 s per view with 5 links). Agent notes: Revit's "Project Not Saved Recently" dialog blocks agent runs (`revit_busy`), so ask the user to answer it; `GetProjectionToSheetTransform` has scale 1 (not usable to map a crop to the sheet); `Viewport.GetBoxOutline` is cheap but `View.Outline` isn't. |
