# 20 Setup check (Kiểm tra thiết lập)

**Read-only.** Run once on a new project's model, before the first dàn trang. It lists what the dàn trang tools need and whether this model has it, with how to fix each problem. Nothing is changed.

Why: on P5 the Thang máy preset had been saved on P4. Its templates locked TRẦN at 1:150, the location view was a shrunk floor plan instead of the keyplan, and some types didn't exist. Each one only showed up after a run.

## How to run
- **Button:** NPV_Tool → Sheets → **Setup check**. The report opens in pyRevit's output window (EN / VI follows the Dàn trang language).
- **Agent:** `01_setup_check.py` via `run_query` (CPython), inputs `lang` (en / vi), `only_problems` (True = hide the OK rows).
- Library: `lib/av_setup_check.py` (`run(doc, lang)` → `rows` + `counts`). It reuses the grand button's preset check (`av_dan_trang_tu_dong.check_preset`).

## What it checks
| Area | Checks |
|---|---|
| Model | Not a central file (work on a detached copy). |
| Keyplans | Keyplans made by the Keyplan tool, with their level and link; none → missing. |
| Each Dàn trang preset | Title block, view types, view templates, **templates that lock another scale** (OK when "Copy templates at the sheet's scale" is ticked), keyplan named in the preset, legends, **location = location plan while keyplans exist**, annotation margin. |
| Auto annotate | Dimension type `AV_Dim 2.2mm_Cut dim 4mm`; door, window, wall / keynote, ceiling, floor, spot elevation tag types; AV-Tag-Window-Lomo. |
| Hoàn thiện phòng | Floor finish types with the prefix (FA_FF…), ceiling types, the "… Finishes" keynote tag, room standards saved. |
| Sheets | Sheet parameters Lọc Giai Đoạn Hồ Sơ and Lọc Thư Mục Sheet. |

Status: ✅ OK, ⚠️ to check (works, but likely not what you want), ❌ missing (the tool will fail or skip that part).

## First run (P5_A_Tong, 2026-11-11)
24 OK, 6 to check, 3 missing, 29 s (CPython agent) / 3 s (IronPython). It found:
- preset "Thang máy": TRẦN template `4.4 Mặt Bằng Trần Chi tiết Căn Hộ` locks 1:150; location plan instead of keyplan; no margin (the ACD.11.01 problems);
- preset "THANG MÁY": P5 templates OK, but still location plan and no margin;
- preset "Thang bộ": P4 title block, a missing view type, a missing keyplan.

## Setting up a new project (order)
1. Saved detached copy; reload pyRevit.
2. **Setup check** → fix the ❌ rows first.
3. Keyplans: Keyplan tool, once per floor shape (basements, podium, typical, roof).
4. Dàn trang presets per kind (Thang máy = TƯỜNG, SÀN + TRẦN; Thang bộ; Căn hộ): this project's templates and title block, Location = Keyplan, legends, sheet naming / parameters, annotation margin (42 mm to start), "Copy templates at the sheet's scale" if needed. Name them with the project (e.g. "P5 Thang máy").
5. Auto annotate: check items / types per plan type.
6. **Setup check** again → all ✅ or understood ⚠️.
7. Test run on one core, 2–3 levels; fix the preset, not the sheets.
