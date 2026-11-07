# Dàn trang hoàn thiện — hand check in Revit (about 10 minutes)

Version 2.3, 2026-10-30. These are the things the automatic tests could not do: real mouse clicks and how the result looks on paper. Tick each line; write what went wrong next to it and send it back.

**Before you start:** open a **working copy** of the model (not the original), **save it**, close other Dàn trang windows. Everything below can be undone with **one Ctrl+Z** per run.

## A. Step 1 (step-by-step window)
- [ ] Click **One level**, then **Several levels on one sheet**: the clicked one turns blue, the **Single sheet** block keeps the blue frame.
- [ ] Click the **Multi sheet** block: it gets the blue frame, the two options go pale, the blue button reads **Open table window >** (fully readable).
- [ ] Click **Open table window >**: the table window opens.
- [ ] In the table window click **< Step by step** (bottom left): the step-by-step window opens again, on **Single sheet**.

## B. Table window look
- [ ] Header: icon, "Dàn trang hoàn thiện · Multi sheet", Preset box, Language box. Switch to **Tiếng Việt** and back: all texts change.
- [ ] Make the window smaller by dragging a corner: the cards scroll, **Cancel / Create** stay visible.

## C. Callouts that already have their sheet
- [ ] In the Callout list, a callout that already has its sheet shows **"✓ on A.CD.…"** after its name.
- [ ] Pick it in a row: the red line at the bottom says **"Row 1 already on …"**.
- [ ] Click **Create**: a question lists it; answer **No** → nothing happens.
- [ ] Open a plan that has done and new callouts, click **+ Add callouts on the active view**: only the new ones are added, the line says how many were skipped.

## D. Presets
- [ ] Set up a sheet type (e.g. views, templates, scale, side column), click **Save as…**, name it e.g. **WC**.
- [ ] Change something (e.g. the scale), then pick **WC** in the Preset box: the window reopens with WC's settings; the sheet numbers and callouts are not taken from the preset.
- [ ] Open the step-by-step window: **WC** is in its Preset box too.
- [ ] **Delete** asks first; **No** keeps it.

## E. Follow ISO settings (table window)
- [ ] Tick **Follow ISO settings**, pick **ACD · TKBVTC** and a folder (e.g. **11. ChiTietCanHo**): sheet numbers become ACD.11.xx (grey, locked), Lọc Giai Đoạn / Lọc Thư Mục are filled and locked, **Number down** is greyed.
- [ ] Add or move a row: the numbers follow the row order.
- [ ] Untick: everything is editable again.

## F. Layout preview (mouse)
- [ ] **Preview / arrange layout…**: drag a view box with the mouse — it moves in 5 mm steps; drop it on another box — both turn red and the line under the picture names them.
- [ ] **Save layout**, run one sheet: the views land where you dragged them.

## G. On paper (make one sheet, then look at it / print to PDF)
- [ ] Location plan at about 1:750: the **red dashed box** sits on the right apartment, the **label and leader** are readable and not clipped.
- [ ] Viewport type **"Title w Line"** (if you use it): titles don't run into the view below.
- [ ] Location template **AV_MatBangViTri** (links hidden, Coarse): nothing you need is missing.

## H. Make callouts (v2.6)
- [ ] Simple → **Thang máy** → step 2 → **Make callouts…**: the Callout window opens on the open plan with only **Cores** ticked.
- [ ] Create there → the Multi sheet window opens with one row per core, LÕI THANG 1, 2, 3 … in order, each with its own sheet name.
- [ ] Same with **Thang bộ** (stairs) and **Căn hộ** (apartments; pick the area plan in the Callout window).
- [ ] Simple card with no preset yet → click it → step 2 says "Setting up preset …"; set it up, Create → next time the card shows ✓ and opens with that setup.
- [ ] Only one callout made → it is picked in step 2 (no table window).
- [ ] Cancel in the Callout window → nothing changes, the status line says so.
- [ ] Ctrl+Z after making the sheets removes the sheets first, then a second Ctrl+Z removes the callouts.
- [ ] Change the margin in the Callout window, save the preset again → next time that preset opens the Callout window with that margin.

## I. Plans for new callouts (v2.7)
- [ ] A callout on a level with **no ceiling plan**, TRẦN view ticked, More → *Plan for ceiling callouts* = Existing → a ceiling plan of that level is made and the TRẦN view appears on the sheet.
- [ ] Same with *New plan for callouts* → a plan "… - CALLOUT" is made; run it again on another callout of that level → the same plan is reused (no "(2)").
- [ ] Step 2, several levels: a level without a floor plan offers "new copy on a new plan" and can be ticked.
- [ ] The new plans look right (view type, template, view range) and the closing report lists them.

## J. Fix existing sheets (v2.8)
- [ ] Multi sheet window, section 1 = your lift views incl. TRẦN → **Fix existing sheets…** lists your lift sheets.
- [ ] Tick a few → the message lists "+ TRẦN" per sheet; Yes → the TRẦN views appear in the free space, the old views have not moved.
- [ ] Sheet numbers, names and Lọc fields unchanged; one Ctrl+Z removes only the added views (and any plan made for them).

## K. Sheet names by pattern (v2.9)
- [ ] Multi sheet window: tick **Name sheets by pattern**, middle text `CỤM THANG` → each row's name becomes `MẶT BẰNG TƯỜNG, SÀN, TRẦN CỤM THANG <code> <level>`; a stair callout (ST01…) fills its code by itself.
- [ ] Type a code in the small box → the name follows; type your own name → it stays when you change other things.
- [ ] Only floor-plan views (no TRẦN) → name starts `MẶT BẰNG TƯỜNG, SÀN`; only TRẦN → `MẶT BẰNG TRẦN`.
- [ ] *Leave free after each sheet* = 2, first number A.07.01, **Number down** → 01, 04, 07 …
- [ ] Step-by-step, several levels (e.g. HẦM 3–HẦM 1): the sheet list shows `… HẦM 3- HẦM 1`; the name box is locked while the tick is on.
- [ ] Save a preset, reopen it → the tick, middle text and gap come back.
- [ ] **Fix existing sheets…** with the tick on → it asks to rename, showing old → new; Yes → names changed; one Ctrl+Z puts the old names back.
- [ ] Check the combined wording `MẶT BẰNG TƯỜNG, SÀN, TRẦN` is what the office wants.

## L. Same levels for all (v2.10)
- [ ] Table with 2–3 callouts, **Levels: one sheet per level**, **Same levels for all…** → tick 3 levels → each callout gets 3 level rows under it.
- [ ] Again with **all levels of a callout on one sheet**, Levels per sheet **Auto** → one row per callout showing `[TẦNG 3- TẦNG 6]` (more rows only when they don't fit); Create → the sheets hold one row of views per level.
- [ ] Levels per sheet = 2 → the levels are split 2 by 2; names and numbers follow.
- [ ] A level without a floor plan → a plan is made for it; one Ctrl+Z removes everything.
- [ ] After **Make callouts…** (one row per callout) the button works the same.

## M. Level list in step 2 (v2.11)
- [ ] Several levels mode, step 2: one list HẦM 3 → TẦNG MÁI, no "N more levels" fold; the callout's own level ticked and greyed.
- [ ] **All** / **None** work; **From TẦNG 4 to TẦNG 19 → Tick only these** ticks exactly that range (+ own level).
- [ ] The list scrolls inside the window; the split into sheets updates after each click.

## N. Levels by storey height (v2.12)
- [ ] Step 2, several levels: **Tick by level height** → the line under it lists the typical runs (P4: TẦNG 4-19); one level per run is ticked, mezzanines included.
- [ ] A callout on a level inside a typical run (e.g. TẦNG 7) → that run is drawn on TẦNG 7, not on TẦNG 4.
- [ ] Create → the new callout of the run is called `… - TẦNG 4-19`; with the name pattern on the sheet name says `TẦNG 4- TẦNG 19` (or the full range of the sheet).
- [ ] Multi sheet window: **Same levels by height** in both Levels modes.
- [ ] On a model where two floors differ by a few mm: they are treated as different (no tolerance, as agreed).

## O. Cell layout (v2.13)
- [ ] New stair sheet (several levels, keyplan, legend): views in cells, dashed `<Hidden>` lines between them, lines aligned, nothing outside the frame, titles not touching the next view.
- [ ] Keyplan top right; a tall legend in the column under it; a wide legend as a top strip; an empty cell has a diagonal.
- [ ] Preset 1:100 with few views → the scale goes up (e.g. 1:50), never below the preset's scale.
- [ ] Step-by-step with sections "next to the plans" and many levels → sections move to their own sheet by themselves.
- [ ] Plan type `MẶT BẰNG`, middle text `THANG` → `MẶT BẰNG THANG ST01 TẦNG 1- TẦNG TUM`.

## Result
| Part | OK? | Notes |
|---|---|---|
| A Step 1 | | |
| B Table look | | |
| C Already done | | |
| D Presets | | |
| E ISO | | |
| F Preview drag | | |
| G On paper | | |
| H Make callouts | | |
| I Plans for callouts | | |
| J Fix existing sheets | | |
| K Sheet names | | |
| L Same levels for all | | |
| M Level list | | |
| N Levels by height | | |
| O Cell layout | | |
