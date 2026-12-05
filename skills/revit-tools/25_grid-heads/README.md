# 25 — Grid heads (Đầu trục)

**v0.2, 2026-11-25.** User request: "a tool to quickly turn off and on grid heads on a plan". v0.1 had a small window of chips (grids / ends / action) and picked grids in Revit with a rectangle. The user's verdict on v0.1 was "work ok though the UI is confusing", so v0.2 is the **"Click the picture"** layout the user chose from three sketches.

**What it does:** turns grid heads (bubbles) on or off in one view (plan, ceiling plan, structural / area plan, section, elevation, detail). Only the bubble visibility in that view changes. Grid lines, their 2D / 3D extents, other views and the model grids stay as they are. **One Ctrl+Z** (`NPV - Grid heads`) undoes a run.

## Button: NPV_Tool → Views → Grid heads
- **Which view:** the open view. On a **sheet** it uses the selected viewport's view, or the only plan / section / elevation with grids on the sheet. When there are several, it asks which one.
- **Click** opens the window. The picture of the view's grids is the main control:
  - **Visible heads** are labels with the grid name. **Hidden heads** are small empty dots (the name shows on hover).
  - **Click a head** to turn it on or off. A head that will appear turns blue; a head that will disappear turns red.
  - **Drag a box** over grids to pick them. It works like Revit's crossing pick: every grid the box touches is picked. Ctrl+drag adds to the pick; a click on empty space clears it. Picked grids are drawn thick and blue. Grids selected in Revit start picked.
  - **Quick buttons** work on the picked grids, or on all grids when none are picked: **Show all**, **Hide all**, **Top + Left only** (vertical grids: head at the top; horizontal grids: head on the left; the other end off), **Bottom + Right only**, and **Reset** (every head back as it is in the view).
  - A mostly vertical grid has a top and a bottom end; a mostly horizontal one has a left and a right end. For angled grids the stronger direction wins, and at exactly 45° the ends count as top and bottom.
  - **Apply (n)** shows how many heads will change. Nothing changes in Revit before Apply.
  - The picture grows with the screen, up to about 1100 × 700 px. EN | VI, remembered.
- **Shift+click** repeats the **last quick button** at once, with no window. It works on the grids selected in Revit, or on all grids in the view when none are selected. When no quick button has been used yet, Shift+click opens the window.
- Grids of **linked models** can't be changed by the Revit API, so they are not listed.

## Files
| File | What |
|---|---|
| `11_pyrevit/AV_Tools.extension/lib/av_grid_heads.py` | Logic: `scan` (read-only), `grid_views_on_sheet`, `targets_now` / `preset` / `changes_from` / `seg_hits_box` (pure, v0.2), `plan` (pure, agent), `apply` (one transaction), `run` |
| `11_pyrevit/AV_Tools.extension/lib/av_grid_heads_wizard.py` | Window built in code: the clickable picture, the box pick, the quick buttons, `safe` handlers, head sizes cached |
| `11_pyrevit/AV_Tools.extension/AV Tools.tab/Views.panel/GridHeads.pushbutton/` | Button: `script.py`, `bundle.yaml`, `icon.png` |
| `25_grid-heads/01_grid_heads.py` | Agent wrapper (`scan_only`, or `ids` / `sides` / `action` / `commit` / `read_back`) |

## Speed
Measured on FPT P4 B3-B1 (79 grids, IronPython): scan 0.07 s, window opens in 0.16 s, each click or box redraws the picture in about 0.03 s.

## Test log
| Date | Test | Result |
|---|---|---|
| 2026-11-25 | TEST PROJECT "Tầng 1" (2 grids: A horizontal + pinned, X1 vertical), scan, CPython | 0.02 s; A = left / right, X1 = top / bottom, checked against the end coordinates |
| 2026-11-25 | Dry run CPython: hide Left + Top | A left off, X1 top off, others on; only the view's `ExtentElem` modified; 0.1 s |
| 2026-11-25 | Dry run IronPython: toggle X1 only; "show" with all on; empty apply | X1 both off, A unchanged; 0 changes; nothing done |
| 2026-11-25 | Button harness (IronPython, script.py exec'd, window never shown, pick faked): pick X1 → window reopens with Selected (1) → hide top + left → apply | 2 windows, only X1 top hidden, config saved, Revit selection set once, 0 errors |
| 2026-11-25 | Harness Shift+click with config `top,left` / hide, no selection | No window, A left + X1 top hidden |
| 2026-11-25 | Harness VI, A preselected, bottom only + toggle | Scope starts on Selected, "Áp dụng (0)", nothing changes message, no model change |
| 2026-11-25 | Random actions on the window | 3,000 actions, 0 errors; window rendered to PNG and looked right |
| 2026-11-25 | pyRevit reload | Button listed under NPV_Tool → Views |
| 2026-11-25 | User clicked v0.1 | "work ok though the UI is confusing" → v0.2 |
| 2026-11-25 | v0.2, FPT P4 B3-B1, sheet "MẶT BẰNG SƠN KẺ VẠCH TẦNG 1" open (79 grids, view found from the sheet) | Picture rendered to PNG: the first try cluttered (hidden heads drawn as faint labels, picture 640 px) → hidden heads as dots + picture sized to the screen, readable |
| 2026-11-25 | v0.2 harness: box over the top-left → Bottom + Right only → click XB5's right head → Apply | Only the 8 picked grids + XB5 changed (17 heads), XA6 / YA3 untouched; rolled back |
| 2026-11-25 | v0.2 harness: Shift+click with last button Top + Left only, no selection | No window; all 79 grids top / left on, other end off; rolled back |
| 2026-11-25 | v0.2 random actions (clicks, drags, Ctrl, leaving the picture mid-drag, buttons, EN / VI) | 1,000 actions, 0 errors (3,000 timed out under the agent's tracing, ~90 ms per action there) |
| — | Real mouse clicks / drags in the window, the sheet view list with several plans | `Cần xác nhận lại` (user to click) |
