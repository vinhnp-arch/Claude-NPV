# 17 — Auto annotate (dimensions + tags on the views of a sheet)

Version **0.1**: engine 2026-11-03; button **NPV_Tool → Annotate → Auto annotate** added 2026-11-04 (window as sketched 2026-11-03).
First preset: **MẶT BẰNG TƯỜNG XÂY**.

## The button (2026-11-04)
4 steps, Back / Next, step bar (done steps ✓, clickable), live summary on the right, EN / VI, Arial. Every choice is remembered (pyRevit config `aa_*`).
1. **Views:** This view, or Views on a sheet: sheet list (the open sheet first), then the plan views with ticks. Plan type TƯỜNG XÂY pre-ticks the matching views. A view ticked by hand runs too.
2. **Items:**
   - dimension chips: Outer chains, Grids, Rooms, Openings in concrete walls, Doors no chain locates, Stepped rows;
   - tag chips: Doors, Windows, Walls;
   - Sides B / T / L / R;
   - folded **More**: linked models, **Spaces without a room (off; + about 15 s per view)**, skip tagged, wall tags on finish / masonry walls.
3. **Types:** dimension type (AV_ first), door / window / wall tag types (H1/H2 opening tag first, then a "Wall Tag" type, AV_, most used), leader, distances.
4. **Check + create:** the views and items, the time estimate. Create re-checks every step.

Each step checks its own input before Next. The run is one undo step with a progress bar (Cancel = everything undone). The report goes to the output window. No `script.exit()` after a change.

Files:
- `lib/av_auto_annotate_wizard.py` (window, `AnnotateWindow`);
- `AV Tools.tab/Annotate.panel/AutoAnnotate.pushbutton/` (`script.py`, `bundle.yaml`, `icon.png`).

Tests (P5_A_Tong, sheet ACD.04.02, IronPython = the button's engine, read-only / dry runs):
- **Harness:** the window built without showing it, the 4 steps driven from code, each step rendered to PNG (scratchpad `harness_aa.py`, `aa_step1..4_en/vi.png`).
  - EN and VI pass, 0 handler errors;
  - an empty step 2 is refused ("Tick at least one dimension or tag item.");
  - Create hands over `{view_ids, inputs}` and 17 remembered keys;
  - the active view is not switched.
- **Random actions** (`monkey_aa.py`): 3,000 + 5,000, 0 handler errors, 0 crashes.
- **Engine on IronPython with the window's job:** dry run OK, 16 s on the real HẦM 1 view (spaces off).
- **Found and fixed:** under IronPython, `Element.Name.GetValue` inside `type_label` gave '?' for every tag type (the same expression outside the function worked; cause not found) → the type name now comes from `SYMBOL_NAME_PARAM`.
- **Not done yet:** a real click by the user. The button needs **pyRevit → Reload** once to appear.

**Modifies the model:** adds dimensions and tags to the chosen plan views. Everything is one undo step, "AV Auto annotate". Existing elements are never edited or deleted.

| File | What it is |
|---|---|
| `../11_pyrevit/AV_Tools.extension/lib/av_auto_annotate.py` | Views, tag types, tag placement, `run_views` (inputs = `DEFAULTS`) |
| `../11_pyrevit/AV_Tools.extension/lib/av_autodim.py` | Dimensions. The outer chains are AutoDim's; the new mode **`interior`** adds the room chains (the AutoDim button can use it too) |
| `../11_pyrevit/AV_Tools.extension/lib/av_room_finish.py` | `best_spot` / `LabelPlacer` (free-spot search), reused unchanged |
| `01_auto_annotate.py` | Agent wrapper (CPython). Inputs: `view_ids`, or `sheet_id`, or nothing = the active view / sheet |

## Where the rules come from
The user's package `Desktop\for AI\Example tool\2026-11-02_goi-dynamo-dantrangcanho` contains the Dynamo tool **ARV_DanTrangCanHo v2**. It was reviewed on 2026-11-03 and its rules were ported, not its code as a whole. Sources:
- `04_tai-lieu/GHI-NHO.md`, section "Dim MB tường xây căn hộ": the architect's (KTS) hand corrections on G19 CAN-04, 2026-10-30.
- `MAU-CHI-TIET-CAN-HO.md` and the sample sheet A.CD.07436 (FPT Plaza 4).

The functions they were taken from: `make_room_dims`, `stagger_text`, `place_opening_tags` / `unclash_opening_tags`.

## Per view, in this order
1. **Outer dimensions** (AutoDim `exterior` + `grids`). Each side gets 2 rows: row 1 = walls, openings and grids; row 2 = the sum. All 4 sides by default. Offsets are AutoDim's **5 / 5 paper mm** from the crop. ARV used 500 mm, which is 10 mm at 1:50. Which one is the office rule: `Cần xác nhận lại`.
2. **Interior dimensions** (AutoDim `interior`). These are the KTS rules from CAN-04:
   - **References:** wall **core faces** and the door / window's **own faces**: the masonry opening = frame faces or reference planes, as in AutoDim. **No helper lines.**
   - **One continuous chain per room per direction**, from bounding wall to bounding wall. The chain also takes:
     - the core faces of any wall it crosses;
     - the openings in the walls along the line, when that wall lies within **1200 mm** of the line (`ROOM_JAMB_NEAR_MM`).
   - **Line position:** **600 mm** from the parallel wall (`room_off_mm`). Small rooms such as WCs get the line in the middle of the room, never in the corridor next to them.
   - **Avoiding annotations:** the first of these positions that doesn't cross a tag or text is used: 600 from one wall → 600 from the other → middle.
   - **Not done twice:** a direction already covered by a chain through the room that touches both bounding faces (within 25 mm) is skipped. That chain may be made by hand or by this run.
   - **Short number texts** that overlap their neighbour are pulled to the other side of the line, alternating left / right: 5 mm across, 4 mm along, on paper. Revit draws the leader if the dimension type has "leader when text moves".
   - **Which rooms:** those whose box is ≥ 90 % inside the crop. Host rooms, plus linked rooms on the same level.
3. **Door / window tags**: one per opening that has no tag yet, host + links.
   - **Tag type:** the opening tag **H1/H2** (`AV-Tag-Window-Lomo H2=0` for doors, `AV-Tag-Window-Lomo` for windows) when it is loaded, then AV_ tags, then the most used. The families are in the user's package (`04_tai-lieu/mau-ban-ve/mau tag cua/`). The tool does **not** load them. If they are missing, the report says so.
   - **Placement:** beside the wall, on either side, close to the opening. Never on a wall, a tag, text or a dimension (including the ones just made); door swings and furniture are avoided. With leader `auto`, it falls back to a free spot with a leader (attached).
4. **Wall tags** (user's rules, P5 `LÕI THANG 1 HẦM 1 (2) - TƯỜNG XÂY`, A-04.03, 2026-11-06; `wall_tag_on` = `room`, default; `_tag_walls_room`):
   - **Rule in one line:** one tag per finish per room, from inside the room, on the piece of wall the label can sit nearest to, with a straight leader square to the face.
   - **Tag:** the wall type's **keynote** (WF-01, WF-03A…), type `AV_Keynote Tag : Keynote Number - Finishes Wall`. Made by copying a hand-placed element keynote tag that tags something visible in the view (`_floor_seed(..., u"wall")`; Revit can't set Key Source). None found → no wall tags, the report asks for one.
   - **Finish shown:** cladding over masonry (within `WALL_COVER_MM` 30 mm, along ≥ `WALL_COVER_SHARE` 50 %) → the cladding's keynote; else the masonry's. No keynote (concrete WS_C300) → none, listed in the report. Lift cladding counts like any finish.
   - **Rooms:** ≥ 90 % inside the callout, or a common area with ≥ 1 m² in view; a room only peeking in (car park, 3 %) gets none. A point's room is the **smallest** room around it (`_room_of`).
   - **Not twice:** a finish already tagged in that room (by hand or an earlier run) is skipped.
   - **Where:** label as near the wall as fits (about 9 mm), never more than `WALL_MAX_DIST_MM`, on the wall's visible part; up to 6 pieces compared, the shortest leader wins (user: "nearest is fine").
   - **Speed (2026-11-07):** on a view Revit hasn't drawn yet, one copy call costs ~7 s whether it copies 1 or 4 tags, and the first size read after a change ~6 s (the next ones free). So the view's wall tags are copied together (1, 2, 4… per call, `_copy_tags`), measured in one go, a nearer piece re-points the same tag (`_retarget`) instead of deleting and copying again, and a label's size is reused by the run's other views (`_size`). P5 TM1 HẦM 2 + HẦM 1 wall plans (never drawn, wall tags only, dry run): **76 s → 57 s**, same tags, positions and leader ends (CPython and IronPython). This corrects the 2026-11-06 note below ("creating the tags first saves nothing"): it holds for `IndependentTag.Create`, not for copies.
   - Check (dry runs, 4 of the user's 5 tags removed): P. rác WF-03A on the same cladding piece (leader 6.6 vs 6.7 mm), KT WF-01 on the same wall, lift WF-03D added (user: "forgot, tag it"); the lobby WF-01 lands on another W1A wall of the lobby (nearest label spot) instead of the long left wall; user: "nearest is fine" (2026-11-06). CPython and IronPython give the same tags. Copying a keynote tag lists 154 elements as modified (Revit's refresh, see the lát sàn notes).
   - The window no longer shows the finish / masonry switch; old modes `finish` / `masonry` stay in the code.

## Inputs (`DEFAULTS`)
- **What to do:**
  - `preset` `"tuong_xay"`: only views whose name or template has TƯỜNG XÂY. `""` = any plan.
  - `dims` `["exterior", "interior"]`, `grids` True, `sides` B T L R.
  - `dim_type` `AV_Dim 2.2mm_Cut dim 4mm`. ARV used `AV_Dim 2mm_Cut dim 4mm`.
- **Tags:**
  - `tags` `["doors", "windows", "walls"]`, `wall_tag_on` `finish`.
  - `door_tag_type` / `window_tag_type` / `wall_tag_type` as `"Family : Type"`; empty = best guess.
  - `leader` `auto`.
- **Other:** `include_links`, `skip_tagged`, `room_min_visible` 0.9, `lang` en / vi.
- **Passed on to AutoDim:** `room_off_mm`, `stagger`, `offset_mm`, `row_gap_mm`, `min_seg_mm`, `wall_ref`.

## Tests: G19_L3-32_detached, sheet ACD.04.01 (2026-11-03)
Setup:
- **File:** saved detached copy, Revit 2027 session 25088.
- **Engine and mode:** CPython agent dry runs (rolled back), through `01_auto_annotate.py` with `sheet_id` 3613296.
- **What was checked:** pictures drawn from the run's geometry (scratchpad `probe_annotate.py` + `plot_geo.py`, `r1.png`…`r4.png`).
- **Sheet contents:** 3 views. `TẦNG 3 - Callout 1 - TƯỜNG XÂY` (1:50, no template, empty) was annotated. TRẦN and VỊ TRÍ were skipped as "not a TƯỜNG XÂY view".

| Run | Result | What was fixed after it |
|---|---|---|
| 1 | 14 dims, 12 tags, 6.3 s | Door tags sat on the door swings → door / window boxes are now **hard** obstacles. 7 wall tags were blank (`WA_M15` plaster, `WF_03_10` skirting: no Type Mark) → types without a Type Mark are skipped and listed. The stair hall had no interior dims (its box poked past the crop) → the "inside the view" share is now measured on the room **area**. The short outer numbers (33 / 38 / 50) overlapped → `stagger_outer` (Auto annotate only; AutoDim keeps its tested behaviour) |
| 2 | 14 dims, 11 tags, 8.7 s, 10 outer texts pulled | Rooms with **structure-link walls** (not room bounding) had no "bounding wall": the room edge lies outside the wall face → the wall **body** is tested against the room edge. One wall tag pointed at a wall running out of the crop → only the visible part of a wall counts |
| 3 | 20 dims, 11 tags, 9.7 s, every room in view dimensioned (stair hall 7050 / 2300, CHUNG-12 550 / 1600, lobby 2800 / 2300) | Wall tags still had no text: the most-used G19 wall tag `AV-Tag-VK-H1` shows nothing on finish walls → a type named "Wall Tag" goes first (`AV_Wall Tag : 8mm`). A tag with no free spot within 20 mm of its wall is taken back and listed (`WALL_MAX_DIST_MM`) |
| 4 | **20 dims, 9 tags, 10.9 s, 0 existing elements modified** | Door tags: `AV-Tag-Window-Lomo H2=0`, beside the walls, clear of the swings. Windows: `AV-Tag-Window-Lomo`. Wall tags: `AV_Wall Tag : 8mm` showing **WF-05** (`WA_F1_10_Op …`), next to their walls. 2 walls listed "no free spot" |

**Real run (kept, user approved in Revit):** the same 20 dims + 9 tags, **4.0 s** (the dry runs took longer because the probe also read the geometry back), 0 existing elements modified. Undo entry "Agent: Auto annotate ACD.04.01 TƯỜNG XÂY". Waiting for the user's check in Revit.

## Test: FPT P5_A_Tong, sheet ACD.04.00 (2026-11-04)
`LÕI THANG 1 HẦM 3 - TƯỜNG XÂY`: 1:75, template `CD.08.MBCTTMay_1/75`, empty before the run. Everything in it comes from links: walls / doors / rooms from `FPT P5_A_B3-B1_detached`, structure from `FPT P5_S_B3-B1`. The model has 37 link instances.
- **Dry run 1:** 10 dims + 4 door tags (H1/H2), **27.2 s**. The note "631 curved walls ignored" counted the walls of links far from the view.
- **Fix:** links with no level from 12 m below to 1.5 m above the cut plane are skipped (`_link_near`). The "ignored" count now covers walls in the view only.
- **Dry run 2:** the same chains and tags, **15.6 s**.
- **Real run:** user approved in Revit, 16.3 s, 14 elements added, 0 modified. Their ids are kept (scratchpad `p5_kept_ids.json`, run `01579cd897d4`) to read back the user's hand corrections.
- **What the run made:** one room inside the view (1742 Phòng đệm) got its 2 chains; the lift / stair shafts have no room. No wall tags: only 1 finish wall in view.
- **The user undid that run and redrew the callout border as an L shape** (crop shape edited, larger). The dry run showed AutoDim knew only the crop's box: linked walls in the cut-off corner went into the bottom chain.
  - **Fix:** `crop_xy` returns a `CropBox` with `.poly` (the crop outline) for shaped crops. `link_elem_in_view` drops linked elements whose box doesn't meet that outline (`_box_meets_poly`).
- **Real run 2:** user approved, 16.2 s, 12 dims + 7 door tags (3 more doors and 1 more room in view: 1735 KT. Nước, 490 | 980 | 60 / 2525), 0 modified. Ids in scratchpad `p5_kept_ids.json`, run `54b450855558`.
  - The outer rows still span the crop's box: the top row runs across the cut-off corner to the far right wall (5960). Whether L-shaped views want stepped rows: `Cần xác nhận lại`.

### Learnt from the user's hand corrections (P5 ACD.04.00, 2026-11-04)
Read back with scratchpad `read_back.py`; the user confirmed which differences are rules.
- **Wall thickness at both chain ends:** a room chain runs `180 | clear | 180` (both core faces of each bounding wall).
- **No repeats:** a room chain is skipped only when **every** point of it, doors included, is already in one chain (`_shown_in_one`). KT. Nước depth (on the right row): skipped. Phòng đệm depth with its door: made.
- **Side-by-side rooms** sharing a wall with lines within 1200 mm become one chain (`ROOM_JOIN_MM`).
- **Stepped outer rows** along the inner edges of an L-shaped crop (`_step_edges`, input `steps`; Auto annotate on, AutoDim button off). Made even when the main row shows the same points: the user kept both.
- **Openings in concrete walls** (mode `wall_openings`): one chain along the wall through the jambs of its Opening elements (`_opening_faces`: the wall's own cut faces carry no Reference, the Opening's faces do) + grids. The chain goes on the side toward the plan's middle (the lift lobby).
- **Doors no chain locates** (mode `free_doors`): a chain along the wall from the nearest wall / column / grid on each side, past the door swing.
- **Spaces without a room** (`spaces`): the rolled-back room search of Hoàn thiện phòng (links made Room Bounding, `NewRooms2`); 3 found on HẦM 3. The P5 passage the user dimensioned (`180 | 2160 | 180`) is open to the lobby, so it isn't an enclosed space and still gets no chain.
- **One-offs (no rule):** the row-end trims (45 | 135, 100 | 195), the right-row middle point. Door tags keep dodging other elements.
- **Fixed on the way:**
  - door and wall lists are now read whole before tags / dims are added (Revit stopped the loop: "iterator cannot proceed");
  - link types are listed before changing them in the space search.

Dry run on a clean duplicate of the view (rolled back) compared with the user's version:
- **Same as the user:** the door location chain `1200 | 1450 | 100`; the lift openings `300 | 500 | 1200 | 1150 | 1200 | 1150 | 1200 | …` on the lobby side; the Phòng đệm depth `320 | 980 | 1420`, plus the wall thicknesses.
- **Different:**
  - The stepped rows hold fewer points than the user's. Top step: tool `45 | 135`, user `1825 | 180 | 3955 | 180`. Right step: the user also has the bottom wall. Bottom-right step: the tool uses door frame faces (40 | 900 | 40), the user the masonry opening (980). `Cần xác nhận lại` with the user.
  - 2 extra door location chains the user didn't draw.
- **Speed: about 220 s on the duplicate**: outer rows 59 s, spaces search 37 s, openings + doors 35 s, tags 62 s. The same steps took about 16 s in total on the real view, so the never-drawn duplicate is the likely cause. To be measured on a real view.

### Test: P5 sheet ACD.04.02, `LÕI THANG 1 HẦM 1 - TƯỜNG XÂY` (1:75, shaped crop, empty), 2026-11-04
- **Dry run:** 17 dims + 7 door tags, 113 s. The 2 stepped rows were single wall-end pieces (`195`) → a stepped row now needs 3 points.
- **Fix:** the space search makes only the links near the level Room Bounding.
- **Real run (user approved): 15 dims + 7 door tags, 104 s, 0 modified.** Timing:

  | Step | Time |
  |---|---|
  | outer rows | 23 s |
  | spaces search | 31 s (12 spaces) |
  | interior | 10 s |
  | openings + doors | 23 s |
  | tags | 11 s |

  The run made:
  - door location chains in the 3 KT rooms (their widths are on the right row);
  - KT. Nước depth `180 | 1590 | 180`;
  - the lift openings chain;
  - the DF01 door chain `1200 | 1450 | 100`.

  Ids in scratchpad `h1_kept_ids.json`.
- **Too slow** compared with the 16 s of the first P5 run (before the new rules). The space search (31 s) and the openings / doors scan of the linked models (23 s) are the next things to speed up.

### Learnt from the user's corrections on HẦM 1 (ACD.04.02, 2026-11-04)
- **Rows of small rooms** (≤ `SMALL_ROOM_M2` 6 m², `Cần xác nhận lại`; KT, P. rác, WC…):
  - joined into ONE chain through their walls and clear sizes, without door positions;
  - placed `ROOM_ROW_OFF_MM` 600 mm outside the row, toward the middle of the plan;
  - a small room whose two wall faces are already in a chain stays out (KT. Điện).

  Bigger rooms keep their own chains. Rooms are now linked by the wall they share, not by sort order.
- **Openings chains:** 6 mm on paper from the wall (`OPEN_LINE_PAPER_MM`).
- **Door location chains** (user's words: "door on a wall chain near the callout border: continue the chain; door on a single wall inside the border: stop at the core of the next wall face"):
  - when the crop border lies within `DOOR_BORDER_MM` 1500 mm past the first wall, the chain carries on through the walls to the border;
  - otherwise it stops at the core face of the next wall (or a column face);
  - the walls are taken where the dimension line runs, and both sides of the door's wall are tried.
- **One-offs:** deleting the small rooms' door chains; the right-row `180 | 15` split.

Dry runs on a clean copy of the HẦM 1 view (rolled back):
- **Like the user's:**
  - small-room row line at `-277.6` (user `-277.8`);
  - lift openings at 6 mm;
  - DF01 door `1200 | 1450 | 100`;
  - outer rows as kept.
- **Still different:**
  - the row holds P. rác, KT. Nước and KT. Điện (`300 | 1400 | 180 | 1590 | 180 | 1405 | 180`); the user's takes the 2 roomless spaces below (`1205`, `775`) and ends on the column. KT. Điện is still in because its faces aren't in one existing chain within 25 mm;
  - the bottom door stays `700 | 1000 | 400` below its wall, where the user drew `505 | 1000 | 400 | 300 | 635` above it. Why the other side doesn't win: not traced yet.
- **Speed on the clean copy: 89 s.**

  | Step | Time |
  |---|---|
  | outer rows | 22 s |
  | spaces search | 14 s (was 31–37 s) |
  | interior | 5 s |
  | openings + doors | 15 s |
  | tags | 27 s |

### Speed (2026-11-04, P5 HẦM 1)
Profiled with cProfile in a dry run (scratchpad `profile_run.py`). Of 42 s on the real view:
- space search 18.5 s;
- 170 throw-away dimensions measuring door reference planes 14.5 s (the same doors measured again for the outer rows, room chains and door chains);
- reading the door list 7 times 2.9 s;
- link level checks 1 s.

Transactions themselves are cheap here: 5 commits with one detail line each 0.57 s, one commit with 5 lines 0.12 s.

Changes (results checked identical on a clean copy):
- each door is measured once per run (`_OPEN_CACHE`), and only Left / Right / Strong and **named** weak planes (P5 "4" / "5");
- the door list is read once per view (`_OPEN_LIST`), link levels once per linked model (`_LEVELS`);
- linked elements are pre-filtered by Revit to the crop box (+ 1 m) and the cut height (± 0.5 m) (`Src.collector`, `_near_filter`). That gave no measurable gain on its own but costs nothing;
- tried and undone: placing temporary rooms only in the view's loops (plan topology). It found 0 spaces and saved nothing, because the cost is the regenerate after making the links room bounding.

Result on the real view: **42 s → 26 s**:

| Step | Before | After |
|---|---|---|
| outer rows | 10 s | 4 s |
| openings + doors | 9 s | 4 s |
| space search | | 14.4 s, now the biggest part |

On a clean copy: 89 s → 62 s, of which tags 26 s (the copy is never drawn).

Not explained: since the pre-filter, the door chain `850 | 900 | 200` (bottom right of HẦM 1) is no longer made. The user had deleted that chain as a one-off. Walls, doors and columns in view come through the filter identically (checked).

## Preset MẶT BẰNG TRẦN (ceiling plans, 2026-11-04)
User's choice: ceiling tags + outer chains + ceiling edge dims + light / device positions. The tag is the 2-line one at the room centre (ARV / FPT rule). First test: P5 core sheets.
- **Preset `tran`:** views whose name or template has "TRẦN". In the window, plan type "TRẦN" sets its usual items (`PRESET_ITEMS`).
- **Ceiling tags** (`_tag_ceilings`, tags kind `ceilings`, input `ceiling_tag_type`):
  - one per room, on the ceiling whose bottom face lies over the room centre (`_covers`, link coordinates);
  - the centre is the point of the room's **visible part** farthest from its edges and the crop (`_room_centre(..., crop=)`; ARV used the largest rectangle, `Cần xác nhận lại`);
  - a room counts when ≥ 5 % of it is in the view (`CEIL_MIN_VISIBLE`): P5 Sảnh is 66 % in view;
  - a ceiling no room reaches is tagged in the middle of its visible outline;
  - lights / devices are hard obstacles, no leader.
  - **Tag type:** a 2-line "Height" / "…_H" family first (P5 `Tag Tran_H`; FPT `M_Ceiling Tag w Height H`).
- **Ceiling edges** (AutoDim mode `ceiling_edges`): every vertical face of a ceiling more than `CEIL_EDGE_AT_WALL_MM` 60 mm from a wall gets a chain from the nearest parallel wall face.
- **Lights** (mode `lights`: lighting fixtures, lighting devices, air terminals, fire alarm devices, sprinklers):
  - grouped in rows (±150 mm); one chain per row along it, through the light centres (CenterLeftRight / CenterFrontBack references), ending on the nearest wall each side;
  - a row with the same positions as one already chained is skipped.
- **P5 HẦM 1 TRẦN (`LÕI THANG 1 HẦM 1 - TRẦN`, 1:75), real run, user approved, IronPython (button engine), 12 s:**
  - 8 outer chains; 2 light chains (`400 | 2000 | 415`, `625 | 2000 | 2000 | 2000`); 0 edge chains (the CG-01 ceiling runs wall to wall);
  - 1 ceiling tag `Tag Tran_H` "CG-01 / 2450" in the visible part of the Sảnh;
  - the KT rooms have no ceiling modelled, so no tag.

  Ids in scratchpad `c_kept_ids.json`. The height shows `2450.00` (the P5 family's format).
- **Window:** plan type TRẦN; chips Ceiling edges, Lights / devices, tag Ceilings; Ceiling tag type. Random actions: 5,000, 0 errors.
- **P5 sheet ACD.04.05 (TẦNG 4), both views, real run, user approved, IronPython, 40 s** (`run_sheet_both.py`):
  - TƯỜNG XÂY: 10 dims + 6 door tags. The left side has no outer row (angled façade).
  - TRẦN: 20 dims + 3 ceiling tags.

  Fixed on the way:
  - **Ceiling tags with no free spot:** the light family's bounding box is 3 × 3 m (40 mm on paper) and covered the lobby. A light now keeps only ± `LIGHT_HALF_MM` 300 mm free.
  - **Lights of other floors:** the stacked TẦNG 4-18 link copies brought the lights of other floors. Lights / devices now count only between level − 300 mm and level + 6 m (`AD.on_floor`), for tags and light chains.
  - **Neighbours' rooms:** they poked into the view and got tags. Now a room needs ≥ 90 % in view; a common area (sảnh, hành lang, lobby, Phòng đệm…) needs ≥ 1 m² in view; a ceiling with no room needs ≥ 2 m² in view (`CEIL_MIN_SHOWN_M2`; the P5 TẦNG 4 lobby has no room, its ceiling is 26 % of 99.5 m² in view).
  - **A tag that doesn't fit inside** gets a short leader to a free spot outside.

  Ids in scratchpad `t4_kept_ids.json`.

### Learnt from the user's hand fixes on TẦNG 4 TRẦN (ACD.04.05, 2026-11-04)
Read back with `read_back.py` (`t4w_user.json`, `t4c_user.json`). TƯỜNG XÂY: nothing changed. TRẦN: 4 light / edge chains and 2 ceiling tags deleted, 2 light chains extended, the lobby tag moved.

| What the user did | Rule (user's answer) | In the code |
|---|---|---|
| Added the sprinkler 400 mm off the light row: `400 \| 1100 \| 900 \| 1130 \| 550` | "All devices, wall ends": a chain takes every light **and device** on its line and still ends at the nearest walls | Small Mechanical Equipment (≤ `CEIL_SMALL_EQUIP_MM` 600 mm, the ceiling speaker AV-LoaAmTran) and communication / data / security devices count too |
| Redrew the lobby's vertical chains as one: `970 \| 200 \| 2000 \| 830 \| 265 \| 505 \| 400 \| 2000 \| 680` (light columns + sprinkler / detector / speaker column 1100 mm apart) | Same answer | **Bands:** devices within `LIGHT_BAND_MM` 1200 mm across **and** inside the band's stretch make one chain per direction. On one line, devices more than `LIGHT_GAP_MM` 4 m apart are separate chains. The chain runs on the band's fullest row |
| Deleted `1500 \| 1300`, `1500 \| 4840`, `3030 \| 770` (one sprinkler each) | "Already shown elsewhere" | Fullest bands first; a side device whose position is already in a lights chain is dropped; a lone device already shown gets no chain |
| Deleted the `175` ceiling edge | "Already shown elsewhere" | **Not changed**: no chain in this view shows that edge, so the rule is unclear (`Cần xác nhận lại`) |
| Deleted both `2650` ceiling tags (neighbouring bedrooms, 2–8 % in view) | "Ceiling mostly outside" | A ceiling with no room tag of its own is skipped when the middle of its visible part lies in a room that is mostly outside the view (same 90 % / 1 m² rule as the room tags) |
| Moved the lobby tag ~33 mm down on paper | (not a rule) | — |

Also fixed: a re-run made the top outer row twice, because Revit stores door DS1's face reference without the closing `:SURFACE`. `ref_key` now ignores that ending.

Check, dry runs on the fixed sheet: the light chains the tool would make are all already there (skipped), the 2 neighbour tags aren't made, the outer rows aren't repeated. The only extra string is the `175` edge. IronPython, both views, 41 s.
The lobby vertical chain ends at walls (`480 | …`) and the last light; the user's ends at the grids. There is no wall at the top there (`Cần xác nhận lại`: end on a grid when no wall is found?).

### Test: P5 sheet ACD.04.08 (LT02 HẦM 3), both views empty, real run, user approved, 2026-11-04
- TƯỜNG XÂY: 11 dims + 5 door tags, 13 s. Room 1744 KT got no interior chain (no bounding wall on one side).
- TRẦN: 10 dims + 1 ceiling tag, 10 s. Light chains: `400 | 2000 | 2000 | 750` (horizontal) and `2400 | 2400 | 1205` (vertical, open at the car-park side: no wall there).
- Ids in scratchpad `h3_kept_ids.json`.
- **Learnt from the user's hand fixes (2026-11-04)**, "try not to let dims or tags interfere with the drawing objects". The tool's original output was rebuilt in a dry run and compared (`orig_geo.py`, `orig_refs.py`):

  | What the user did | In the code |
  |---|---|
  | Both light chains moved off the light symbols, toward the inside of the light group (5–7.5 mm on paper) | The chain line runs `LIGHT_LINE_GAP_PAPER_MM` 2.5 mm past the light's half size (at most `LIGHT_HALF_MAX_MM` 300 mm), toward the other rows (or the view middle). Dry run: 3.9 mm |
  | Vertical light chain started at the grid: `1300 \| 2400 \| 2400 \| 1205` | No wall at an end: the nearest grid within `LIGHT_GRID_REACH_MM` 3 m (`Cần xác nhận lại`) |
  | Ceiling tag moved from 1.5 mm under a light into the open space between the light rows | Lights keep `LIGHT_CLEAR_PAPER_MM` 3 mm extra clear. Dry run: 5 mm from the user's spot |
  | Bottom chain: `325 \| 800 \| 325` → `1450` (an 800 × 300 window inside door DF01's width) | "Doors as one opening": an opening whose faces lie inside another opening's width is left out (`_drop_nested_openings`, all plans) |
  | Left chain: a door face 250 mm past the last grid → "not relevant to the drawing" | Ceiling plans: outer chains stay between the outermost grids (`outer_within_grids`), so the total is grid to grid (7850) |
  | Left chain: added wall WA_M15 (`180`) | **Not done**: the outer row takes only the first wall seen from the view edge. The wall plan has the same row without it, and the user kept that |
  | Two DS1 door tags moved onto the wall line | User: "current layout is fine". Door tags still go beside the door; the wall line is only a fallback when nothing beside is free |

  Also added: detail lines and small detail items (≤ 40 mm) drawn in the view, and model lines of the links on this floor, are no-go areas for tags. The links' **detail lines** are not counted: on this sheet they lie under door tags the user kept, so they don't show.
  Dry runs after the change: the wall plan comes out exactly as before; 9 of the 10 ceiling chains match the user's.
- Fixed on the way: the first dry run gave **0 ceiling tags**. The lobby ceiling (68 % in view) has its middle inside the car-park room's outline: the core is a hole in that room, and the room test reads only the outer loop. The "mostly outside" rule now applies only to a ceiling that is itself less than `CEIL_OUTSIDE_SHARE` 50 % in view.

Seen, not changed:
- The window tags read `2400.0` / `1100.0400.0`: the decimals come from the Lomo family's label format (`Cần xác nhận lại` with the KTS).
- The outer chains keep 33 / 38 mm pieces between a door frame and a wall core on the left / right sides (AutoDim merges only below 20 mm).
- Lift shafts have no room, so they get no interior chain.

## Wall plans: open items worked on (2026-11-04, afternoon)
All dry runs on P5_A_Tong, rolled back, CPython agent; nothing kept. Scratchpad probes `dbg_room.py`, `dbg_doors.py`, `dbg_open.py`, `dbg_walls.py`, `probe_multi.py` (clean duplicates of several views in one run).

| Item | Cause found | Change |
|---|---|---|
| HẦM 3 LT02 (ACD.04.08): room 1744 KT got no chain | Revit gives that linked room an **open** boundary loop (the right wall is missing: it is in a model Revit can't see from there), so the tool read a 0.78 m² triangle | `_room_poly` closes a jump > `ROOM_GAP_MM` 5 mm along the walls on either side (`_gap_corner`, the bigger of the two corners). 1744 now 1708 × 2295 mm, chains `180 \| 1620 \| 300` and `180 \| 2055 \| 300`. 4 more HẦM 3 rooms had open loops and are read right now (1728, 1740, 1741, 874). Ceiling regression on the LT02 TRẦN view: same 10 chains + same tag spot as before |
| HẦM 1 LT01 (ACD.04.02): "bottom door" chain on the wrong side | It is a wall **Opening** (3299095), alone in a 2.1 m concrete wall, made by the openings rule (wall ends, side toward the plan middle). The user redrew it door-style on the P. rác side | **An opening alone in its wall is located like a door** (shared `locate()` in `_do_openings`, same as `free_doors`): nearest wall / column each side, both sides tried. No swing → tie goes toward the middle of the **crop** (`b.center` sat 1.2 m below this opening: grids and walls past the crop pulled it). Walls that only **touch** the host wall count too and are passed through (`_anchors(touch=)`, input `open_touch`, default on). Result `195 \| 105 \| 400 \| 1000 \| 400 \| 300 \| 635` vs the user's `505 \| 1000 \| 400 \| 300 \| 635` (only the right wall faces differ: the border carry-on). HẦM 3 LT01: now `1500 \| 1800 \| 195` where the user drew `180 \| 1815 \| 1500 \| 550` by hand (before: nothing) |
| The same rule on HẦM 3 LT02 | The user had **kept** the old `1050 \| 1300 \| 450` (wall end to wall end) for opening 3260272 | Now `105 \| 750 \| 1300 \| 150 \| 105 \| 180`. **`Cần xác nhận lại`** with the user which one is wanted there |
| HẦM 1: KT. Điện still in the small-room row | Tried "a row-end room whose far face another chain shows stays out": it also dropped P. rác (its bottom face is on the right outer row too). **Taken back.** The user's row also holds the 2 roomless spaces below (needs the spaces option) and ends on the column | Not changed. **`Cần xác nhận lại`**: why KT. Điện is out (column instead of a wall on its left? its top face on the outer row?) |
| New sheet type: stair plans ACD.05.00 (ST01 HẦM 3 / 2 / 1, 1:50) | Dry run: 20 chains in 90 s, 0 tags (no doors / windows in view). The left stair "wall" on grid X5 is a **structural column `350x7850`** (shear wall), so the left side had no row | New AutoDim input **`col_walls`** (Auto annotate: on for floor plans, off for ceiling plans): a side with no wall but a shear-wall column along it (`ColInfo.long_dir`: ≥ `COL_WALL_MIN_MM` 1500 mm and ≥ `COL_WALL_RATIO` 4 × its thickness) gets a row from the column's faces + the walls running into it + grids, column faces kept. ST01 HẦM 3: left row `2215 \| 180` + sum 2395. Top / bottom rows unchanged: they start on grid X5 (`150 \| 2750 \| 300`); the column's outer face stays out (the ACD.04.00 rule: no column faces beyond the outermost wall) |
| Side effect checked: TẦNG 4 LT01 (ACD.04.05) | Its left side (angled façade) had only the grid total | Now also `455 \| 180 \| 4835 \| 180 \| 2200` from a shear-wall column. Everything else identical to the kept run |

Button engine check (IronPython, dry run): ST01 HẦM 3 gives the same 8 chains as CPython. A re-run on the user's corrected HẦM 1 view adds 2 chains, both from before today's changes: the right outer row again (the user split its `180 | 15` by hand, so it no longer matches the tool's row) and KT. Điện's depth `180 | 1405 | 180` (the open item above). The opening chain is correctly seen as already there.

Also seen: P5 sheet ACD.04.03 (LT01 TẦNG 1) holds 13 dims + 2 window tags in `AV_Dim 2.2mm_Cut dim 4mm` that no agent run made (ids 10989677–10989706). Possibly the first real button click: `Cần xác nhận lại` with the user.

### Learnt from the user's corrections on G19 P. QUẠT THẢI 01 HẦM 1 - TƯỜNG, SÀN (2) (ZZ.10.04, 1:50, 2026-11-13)
Tool output first (8 chains: top `400 | 3825` to grid X1, a lone left `400`, room chains `200 | 4500 | 200` and `200 | 5190 | 400` through the room); the user's fix moved every inner wall to the outer chains. User's answers: inner walls **that reach the outer wall** only; chains inside a room only when no outer chain shows them; outer chains end at the last wall, or at a grid lying further out; **all wall plans**, whole floors included; a one-piece side chain (a lone wall thickness) is **kept**.

| Rule | Change |
|---|---|
| Outer row 1 takes every wall square to a facade wall that reaches its body (lands on it from inside or outside, meets its end, or runs through it to the view edge), where that facade wall, or the wall itself, is what this side sees at that point. Hidden behind a column / other wall: left out | `_facade_items` + new `_touches(w, f)`; the old "T-wall must itself be seen" stays as the first test |
| Room chains inside the room | No code change: `_shown_in_one` already skips a room chain whose points all sit in one chain; now the outer rows hold them |
| Chain ends | No code change: row 1 runs from the outermost item to the outermost item; grids are items |
| Duplicate test "same side of the model centre" used the walls' centre; a wall running 67 m out of the callout put it outside, so the left 5790 total blocked the right one | `Builder.is_existing` uses the **crop centre** (`_crop_center`, `b.side_center`) when the crop is on |

Result (dry run): all 8 chains equal the user's (`400 | 1026 | 200 | 2600 | 1900 | 200 | 600` + 6926, `400 | 1026 | 200 | 2600 | 2500 | 200` + 6926, `200 | 5190 | 400` + 5790 both sides, `200 | 100 | 1430 | 90 | 200 | 3370 | 400`); both room chains skipped.
Old vs new (dry runs, rolled back): P5 ST01 HẦM 1, ZZ.TEST.01, ZZ.TEST.02: identical. P5 TẦNG 2 (1:150): outer rows now also show the 80 mm apartment partitions (`7250` → `3610 | 80 | 3560`), 2 room chains fewer: user OK'd ("all plans"). G19 ZZ.10.01–10.05 rooms: the same pattern as above; P.QUẠT THẢI 02 gets a lone left `200` (kept by choice).

### Learnt from the user's corrections on G19 P.QUẠT THẢI 02 HẦM 1 - TƯỜNG, SÀN (2) (ZZ.10.01, 2026-11-13)
The bottom concrete wall 495534 (link) is a fraction of a degree off square, so Revit refuses its faces in the left / right strings: the tool made a lone `200` (left) and `350` (right). The user started both rows at **the end of the brick wall standing on it**: left `6040 | 200` + 6240 (end of 3232877), right `6016 | 350` + 6366 (end of 3232874). Along the off-square wall the two ends sit 25 mm apart; each side uses the wall nearest to it.

| Rule | Change |
|---|---|
| An off-square wall's faces are replaced by the square end face of ONE wall standing on it: outer rows the wall nearest that side, room chains the wall nearest the chain line | New `_square_subs(items, a, walls, view, pick)`, called in `_do_sides` (after the range filter) and `_do_interior` (before the repeat test; the refused faces are dropped there so the room depth is seen as already shown) |

Result (dry run): all 8 chains equal the user's; both room chains skipped. Old vs new on the other G19 rooms (ZZ.10.01–10.05): identical except P.QUẠT CẤP 02, right row `200 | 4800 | 200` → `746 | 200 | 4800 | 200` (a brick-wall end on an off-square wall, the same case): **`Cần xác nhận lại`** on that sheet.

## Preset MẶT BẰNG LÁT SÀN (floor finish plans, 2026-11-04)
User's choice ("Group A" of the proposal): outer chains + grids, a floor finish tag per finish floor, spot elevations; then (user's corrections) skirting lines and **no stepped rows**. Drain dims / slope arrows, tile layout chains and room chains come later.

**Where the rules come from.** Nothing was annotated on the test view yet, so the first rules are read from the office's own lát sàn views:
- P5 detail views at 1:50: A.CD.14.02 / .04 / .05 (WC) and A.CD.13.04 (Locker). They carry:
  - floor keynote tags `AV_Keynote Tag : Keynote Number - Finishes Floor` (FT-01C inside the floor without leader, FS-02 sills with a leader);
  - 2–3 spot elevations `AV-Spot Elevation- SFL _H 2`, no leader;
  - room chains, tile-module chains (`3600 =300x12v`) from the finish wall face, drain location dims (`130`), `AV_Slope Arow : i-1%`, the tile start mark `AV-Định Vị Lát : 300x600`.
- G19 apartment lát sàn sheets (A.5-103-x, A.5-108-x) use plain **Floor Tags** (11 on CAN-03 at 1:80) and about one spot elevation per room (7 on CAN-03).

**In the code (`av_auto_annotate.py`):**
- **Preset `lat_san`:** views whose name or template has "LÁT SÀN". The P5 lát sàn callouts share the template `CD.08.MBCTTMay_1/75` with the TƯỜNG XÂY views, so only the view name tells them apart.
- **Finish floors** (`finish_floors`):
  - **Which floors:** the type has a keynote and its name doesn't start with `FA_FS`. The "Structural" tick is not used: P5 has finish floors with it on (garden FT-01E, one FS-02).
  - **Where they are searched:** within ± `FLOOR_NEAR_MM` 600 mm of the level, with their own box filter. The shared link pre-filter only keeps things near the cut plane, and floors lie below it.
  - **Pieces joined:** pieces of the same type and height count as one floor (one tag) only when their **outlines** come within `FLOOR_JOIN_MM` 50 mm (`_polys_touch`). Boxes alone joined the LT02 TẦNG 1 lobby with the FT-01 room behind its wall, and the user had to add that room's tag + spot by hand.
- **Which floors get a tag:**
  - a floor ≥ `FLOOR_MIN_VISIBLE` 90 % in view, whatever its size (FS-02 sills are 0.2 m²);
  - a floor partly in view, when ≥ `FLOOR_MIN_SHOWN_M2` 2 m² of it shows;
  - below 50 % in view, the ceiling rule applies too: a floor whose visible part lies in a room mostly outside the view is left out.
  - `Cần xác nhận lại`.
- **Floor tag:**
  - **Placement:** in the middle of the floor's visible part (the point farthest from its edges and the crop), on a free spot, with leader `auto`: a sill too small for the tag gets a leader.
  - **Tag type:** a keynote tag type with "floor" in its name first (`floor_tag_type`).
  - **How it's made:** Revit can't create a keynote tag with its source set (one created by code is blank, and `TagMode` has no keynote mode), so the tool copies a keynote tag placed by hand (`_floor_seed`). The copy survives only when the floor (or wall) that hand tag points at is **visible in the target view**. Otherwise Revit drops it ("Some tags were not copied because they could not find a host").
    - The seed is picked in this order: in this view > a "floor" type > placed in a plan.
    - P5 LT02 TẦNG 1: tag 8699984 (FT-01 on the lobby floor, in "MẶT BẰNG HOÀN THIỆN SÀN TẦNG 1").
    - With no usable seed, the tool falls back to a type from Floor Tags with "floor" in its family name. If there is none, floor tags are skipped and the report says so.
  - **Reference:** tags take the floor's element reference. With the top-face reference, every tag type answered "The reference can not be tagged".
- **Spot elevation:**
  - **Which floors:** floors showing ≥ `FLOOR_SPOT_MIN_M2` 1 m² (none on sills), and not when the floor already has one in the view.
  - **Type:** `spot_type`; the first choice is a type with "SFL" in its name.
  - **Placement:** made at the floor's middle, measured (P5 symbol ≈ 17 × 8 mm on paper, measured point at its bottom-left), then made again on the nearest free spot inside the floor, no leader. The measured point always stays on the floor. With no free spot, it is left out and listed.
- **Skirting lines** (`_draw_skirting`, tags kind `skirting`; user 2026-11-04 "your job is to annotate, don't worry about modelling"): an annotation only. Detail lines in the view, drawn for every annotated floor showing ≥ 1 m², whatever the model holds. The model is never changed, and the tool doesn't look for modelled skirting (P5's own "op chan tuong" detail groups, skirting walls).
  - Rules read from the user's 7 hand lines round the LT02 TẦNG 1 lift lobby:
    - **Style:** `A-Hidden` (`skirt_style`).
    - **Position:** `SKIRT_OFFSET_MM` 50 mm inside the **visible** wall face. The user's lines: 50 mm from the plastered masonry, 40 mm from the 10 mm lift cladding (`Cần xác nhận lại`).
    - **Where:** along every wall **and column** round the floor (the lobby's right side is partly a 300 × 1500 shear-wall column).
    - **Breaks:** at doors and wall openings (DS1, the 3 lift openings), not at a cabinet recessed into the wall ("Tủ 840").
  - **How:** every 50 mm along each floor edge, a short probe goes out from the floor at `SKIRT_PROBE_Z_MM` 30 mm above the floor top and finds the first wall / column face. Doors and lift openings are cut down to the floor there; the cabinet's cut-out starts higher. Consecutive hits at the same distance make one piece, and pieces under 150 mm are dropped. Corner ends within 100 mm meet exactly (`_snap_corners`).
  - **Not drawn twice:** a line of the style already in the view, parallel within 20 mm and overlapping, is kept and nothing is added there. On the corrected view all 7 hand lines were recognised: 0 elements modified.
  - Lines are made before the tags and spots, which keep clear of them.
- **Skirting note** (`_skirt_notes`, part of the `skirting` kind; user 2026-11-04: "when there's skirting drawn with detail line, make a text with border pointing at it, like how I made"). Read from the user's note in the LT02 TẦNG 1 lobby.
  - **What:** one text note per floor whose skirting lines show, the tool's or hand-drawn ones of the same style.
  - **Text:** the skirting code **follows the floor finish** (user 2026-11-05: "changes per finish"). Table `skirt_codes` maps floor finish code → skirting code. Only **FT-01 → BT-01** is known (the user's lobby note); the other codes are `[Chờ bổ sung]` from the user.
    - A floor not in the table gets the text `skirt_text`, or `SKIRT_MISSING` "[Chờ bổ sung]" when that is empty. The report lists those finishes ("No skirting code for floor finish …").
    - In the window: step 3 "Skirting codes (floor=skirting)", written `FT-01=BT-01; FP-03=…` (`parse_codes` / `codes_text`), remembered as `aa_skirt_codes`.
  - **Type:** `skirt_note_type` `AV_Arial_2.2mm_arrow_border` (border on, filled 10 mm arrow, Arial 2.2 mm, width 0.8).
  - **Placement:** on a free spot inside the floor, its middle `SKIRT_NOTE_INTO_MM` 11 mm (paper) from the longest skirting line (the user's box: 8–14 mm). A straight leader from the box side facing the line goes to the nearest point of the line, so it is square to the line as in the user's note.
  - **Not twice:** a floor is skipped when a text note's leader already ends within 30 mm of one of its skirting lines. The user's lobby note is kept and the lobby gets no second one.
  - **Practice run on the corrected view (rolled back):** 4 notes (rooms 2 and 3, the FP-03 room, the stair top), 0 modified, 7.1 s with the 20 lines. The stair-top note lands just outside its floor, which shows only a strip inside the crop.
- **Window:** plan type LÁT SÀN (`PRESET_KEYS`), chips Floor finishes / Spot elevations / Skirting lines; step 3 types Floor finish tag / Spot elevation / Skirting line style (`A-Hidden` first) / Skirting note type + Skirting codes. Remembered as `aa_tag_floors`, `aa_tag_spots`, `aa_tag_skirting`, `aa_tag_skirt_note`, `aa_skirt_codes`. `run_views` keeps a run that only drew lines or notes (`out["lines"]`). Harness (IronPython, read-only, `harness_aa.py`): 4 steps OK, 0 errors, job = steps off + floors / spots / skirting with the right types.

**Revit side effect of copying a keynote tag:** every copy, even within the same view, makes Revit list 146 Path of Travel lines, the detail group type `H2.DuongThoatNan1`, 6 detail groups, a sheet and the "Keynote Tags On Sheets Tracker" as **modified** on P5. These are Revit's own refresh; nothing of their content is edited by the tool. Hoàn thiện phòng labels copy the same way. It is all inside the one undo step.

**Tests: P5 `LÕI THANG 2 TẦNG 1 - LÁT SÀN`** (ACD.04.11, 1:75, shaped crop, empty). All dry runs, rolled back.

| Run | Result | Fixed after it |
|---|---|---|
| 1 | 14 dims, 3 spots, 0 floor tags | The seed finder only knew tags on host elements |
| 2 | Seed found, copy dropped by Revit ("no host"); 152 elements listed as modified | Seed must tag an element visible in the view |
| 3 | 6 floor tags, but 2 sat outside the crop | Revit regenerates before the copied tag is measured (its box was still at the seed's place) |
| 4 | **14 dims + 6 floor tags + 2 spot elevations, 16.7 s** (tags 12.6 s). FT-01 lobby + small room, FP-03 (tag only), FT-01E (tag with leader), 2 × FS-02 with leaders. Spots on FP-03 / FT-01E left out (no free spot inside) | — |

Picture: scratchpad `ls4.png` (`probe_latsan.py` + `plot_latsan.py`).
- **IronPython (button engine):** same counts, 18 s.
- **Regression:** the engine before these edits (backup `_backup/av_auto_annotate_20261104-163039.py`) and the new one give identical dims and tags on the TƯỜNG XÂY (3 dims + 5 tags) and TRẦN (8 dims) views of the same sheet, 0 modified (`regress_old_new.py`).
- **Speed:** about +13 s per view for the tags. Each copied tag needs a regenerate (≈ 1–2 s each), so it grows with the number of floors.

**Real run (kept, user approved in Revit, 2026-11-04):** 14 dims + 6 floor tags + 2 spot elevations, 13.7 s, undo entry "Agent: Auto annotate LT02 TANG 1 LAT SAN". Tool output saved as scratchpad `lt02t1_tool.json` (`snap_view.py`).

### Learnt from the user's corrections on LT02 TẦNG 1 LÁT SÀN (2026-11-04)
Read back as `lt02t1_user.json`. The user: "overall the tag and elevation is alright".

| What the user did | Rule | In the code |
|---|---|---|
| Drew skirting as 7 `A-Hidden` detail lines round the lift lobby | Skirting = annotation lines on every floor; don't depend on the model ("A, like mine") | `_draw_skirting` (above). Practice run on the corrected view: lobby lines within 10 mm of the user's, 0 modified; 20 pieces round the other floors in view |
| Added an FT-01 tag + spot on the room behind the lobby's right wall | Bug: wrongly joined to the lobby | Floors join by outline, not box |
| Deleted 5 short chains (`1600 \| 300`, `458 \| 727 \| 180`, `300 \| 600 \| 1800`, `550 \| 180`, `80 \| 170 \| 1450 \| 100 \| 180`), all from the stepped rows | User: "leave them out": **no stepped rows on lát sàn plans** | `run_views`: a lát sàn view gets `steps` False unless the inputs say otherwise; window: the Stepped rows chip is off for plan type LÁT SÀN. Practice run on the corrected view: no stepped chain made |
| Merged `80 \| 170` → `250` on the right row; moved one FS-02 tag | One-offs | — |
| The FT-01E tag at the stair top was gone right after the run | `Cần xác nhận lại` (deleted by the user?) | — |

Practice runs of the whole preset on the corrected view (rolled back):
- IronPython, before the stepped-row change: 20 skirting pieces, 1 tag (FT-01E again), 6 chains (the deleted pieces again), 31.5 s.
- CPython, after it: 20 skirting pieces, 1 tag (FT-01E), 1 chain, 14.7 s. The chain is the right outer row made again: the user merged its `80 | 170` into `250`, so it no longer matches the tool's row (the same as on HẦM 1).
- Regression after all of today's lát sàn changes: TƯỜNG XÂY and TRẦN identical to the engine before them, 0 modified.

### GHI CHÚ legend: the rules at a glance (v0.10, 2026-11-07)
The current rules in one place, tightened from the history below (user: "tighten up the rule and the code to optimize time"). Code: `lib/av_finish_legend.py`; button "Material legend" (window `lib/av_finish_legend_window.py`).

| # | Rule | Source |
|---|---|---|
| L1 | One legend `GHI CHÚ - <sheet>` per sheet, or one unplaced `GHI CHÚ - TỔNG HỢP <first> - <last>` for many sheets. Older `GHI CHÚ VLHT` / `GHI CHÚ LÁT SÀN` legends count as this tool's (Replace / Skip). | user 2026-11-05/06 |
| L2 | It reads every TƯỜNG XÂY, TRẦN and LÁT SÀN plan on the sheet. | user 2026-11-05 |
| L3 | Sections, in the sample LT01 order: TƯỜNG XÂY, HOÀN THIỆN TƯỜNG XÂY, CHÂN TƯỜNG, HOÀN THIỆN TRẦN, HOÀN THIỆN SÀN, THIẾT BỊ TRẦN, BẢNG KÝ HIỆU. An empty section is left out. | sample LT01 |
| L4 | **TƯỜNG XÂY:** every wall shown in the TƯỜNG XÂY plans, one row per cut hatch of the core material; finish cladding is left out. | user "all wall shown", "one per material" |
| L5 | **Finish codes (wall, ceiling, floor):** tagged only, as printed on the tag (type Keynote only as a fallback). Skirting: notes whose leader ends on a detail line, in LÁT SÀN (and TƯỜNG, SÀN) plans; a note still reading `[Chờ bổ sung]` gets a row with the line sample and `[Chờ bổ sung]` as code and description (one row per line style), and the report names it. | user "Tagged only"; 2026-11-16 "Show it as [Chờ bổ sung]" |
| L6 | **Descriptions:** the model's legends (this tool's own first, then lát sàn / trần / ghi chú ones), else the type's Description, else `[Chờ bổ sung]`. Never a symbol-key label or a placeholder. | user "P5 legends" |
| L7 | **Samples:** a fill type named like the code; ceilings the hatch the ceiling shows; else the legend row's fill; else an empty box. | user corrections |
| L8 | **Devices:** the family types hanging in the TRẦN plans (between the cut plane and the view range top, inside the crop). Symbol and name from a P5 legend row, else the loaded family with `[Chờ bổ sung]`. Big symbols are kept and centred; the row keeps its text height; a divider runs down the rows. | user 2026-11-06 |
| L9 | **Symbol key:** one row per tag kind used. Ceiling and door tags are their real families; keynote tags are drawn (wall box, floor diamond 9 × 9 mm) around the sheet's code; spot elevations are the type's symbol with its FFL / SFL marks. Arrows point to the meanings from sample LT01. | user "draw, not copy", corrections |
| L10 | **Place:** where the replaced legend was (not checked for overlaps: the user chose that spot), else under the keyplan and its title (5 mm gap), with overlaps reported. The legend takes the reference's viewport type. The open view can't be replaced (the button says so). | user 2026-11-05/06, speed 2026-11-07 |
| L11 | **Speed:** each plan's annotations are read once, from its own elements, with no visibility pass. Devices: one search per plan and link, and a box filter for this model's own. One pass over the legends' texts; text is only measured when it may wrap; one sheet regenerate to place; no plan-viewport boxes asked for on a replace. | user 2026-11-07 |

**Speed measured (2026-11-07, P5 A.CD.14.03, replace, rolled back):** v0.9 66.9 s → v0.10 **10.4 s**; both legends identical element by element (118 items, 9 rows, 96 × 176.8 mm).

| Step | v0.9 | v0.10 | What cost the time |
|---|---|---|---|
| read the plans | 20.0 s | 1.7 s | each plan scanned through Revit's visibility pass 5 times |
| ceiling devices | 7.8 s | 2.1 s | this model's devices through the visibility pass (6.7 s), 11 searches per source |
| descriptions + wall hatches | 3.4 s | 2.0 s | 3 passes over every text note |
| draw | 2.8 s | 2.2 s | a refresh to measure every description |
| place | 30.7 s | 1.2 s | the overlap check: Revit's first look at a plan viewport's box costs 5.5-6 s per plan |

A first legend on a sheet (no old one) still runs the overlap check, about 6 s per plan on the sheet. IronPython (button) checked.

### Material legend for lát sàn sheets (2026-11-05)
User: "auto make a schedule of the material annotated in the drawing", then "a simple keynote legend that'll contain all the info". The model to copy is the legend under the keyplan of the sample sheet `Desktop\for AI\Example tool\Chi tiet loi thang-CHI TIẾT LÕI THANG LT01.pdf` (Archivina A-07.01). It has sections (masonry walls, wall finishes, skirting, ceiling finishes, floor finishes, ceiling devices, symbol key); each row is a sample (hatch / line / tile fill) + code | description, and only the codes used on the sheet are listed. The user chose a **drawn legend**, starting with the floor + skirting sections.

- **Code:** `lib/av_finish_legend.py` (`make_legend`), called by Auto annotate when the tags list has `legend` (window chip "Material legend", on for LÁT SÀN). One legend per sheet holding a run view, in the same Ctrl+Z.
- **What it lists (`collect`):** the floor finish codes of the floor tags in the sheet's lát sàn views, plus each skirting note's code and the line style its leader ends on.
- **Wall and ceiling sections (v0.3, user 2026-11-05: "add one for ceiling and wall", then "Tagged only"):**
  - **Which views:** the legend reads every TƯỜNG XÂY, TRẦN and LÁT SÀN plan on the sheet, not only the run's views (`_legends` in the engine). Skirting notes are read only in the lát sàn views, because other views have leader notes that aren't skirting.
  - **Codes come only from tags:**
    - keynote tags on walls give wall finishes (P5 `AV_Keynote Tag : Keynote Number - Finishes Wall`, e.g. WF-03C);
    - ceiling tags and keynote tags on ceilings give ceiling finishes. The P5 ceiling tag `Tag Tran_H` shows height + code (`2450.00` / `CG-01`), so the code is read from the ceiling type's Keynote.
    - P5's wall tags are all curtain-wall (VK) tags, so they're not read.
  - **Sections, in the sample sheet's order:** GHI CHÚ HOÀN THIỆN TƯỜNG XÂY, CHÂN TƯỜNG, HOÀN THIỆN TRẦN, SÀN. Wall and ceiling rows get the same fill rule as floors. Without a fill they get an empty box, as on the sample, and no report.
  - **Legend name:** now `GHI CHÚ VLHT - <sheet>` (as P5's `CD.08 GHI CHÚ VLHT`; `Cần xác nhận lại`). An older `GHI CHÚ LÁT SÀN - <sheet>` still counts as existing, so ACD.04.11 doesn't get a second one.
  - **Not done (the sample has them, nothing is tagged for them):** the masonry section "GHI CHÚ TƯỜNG XÂY" (brick / concrete hatches), the ceiling devices, and the symbol key (tag → "Kí hiệu vật liệu", "Cao độ trần"). `Cần xác nhận lại` whether they're wanted.
- **Walls = every wall shown (v0.4, user 2026-11-05: "with wall type, make legend of all wall shown instead", then "One per material"):** this replaces the tagged wall-finish section of v0.3.
  - **Section:** "GHI CHÚ TƯỜNG XÂY", header "Kí hiệu | Loại" (the sample sheet's masonry section), first in the legend. No code: the hatch is centred in the Kí hiệu cell.
  - **Which walls (`wall_hatches`):**
    - every basic wall shown in the sheet's TƯỜNG XÂY plans (host + links; linked walls only where they cross the cut plane and the crop);
    - finish cladding is left out (`is_finish_wall`);
    - each wall counts by its thickest core layer's material.
  - **One row per hatch seen:** materials with the same cut hatch make one row, since the plan can't tell them apart. P5: AV_GachNung_Dac and AV_GachNung_Rong are both 'Diagonal down 1MM', so they make one row; AV_BeTongCotThep is 'AV_BTCT'.
  - **Description and sample (`hatch_lookup`):** a legend row with a fill region of the same hatch and a text to its right; legends named "… tường xây" are read first. P5's "ghi chu tuong xay_H" gives 1-HachGachDacNung "Tường xây gạch" and AV_Hatch BTCT "Bê tông cốt thép". Otherwise `[Chờ bổ sung]` with a fill type of that hatch ('AV_' names first).
  - The materials' own fields hold nothing usable (P5: brick has no Description; concrete's is "physical material").
- **Ceiling fill = what the ceiling shows (v0.5, user 2026-11-05: "the fill for the ceiling is still wrong"):**
  - **Order:** a fill type named like the code; else the hatch the tagged ceiling shows in the plan (`_ceiling_hatch`: the surface pattern of the ceiling type's lowest layer, the side facing the room) matched to a fill type with that hatch ('AV_' names first); else a legend row's fill.
  - **P5 CG-01 "A_Thạch cao":** the bottom layer "A_Ceiling XX" has surface pattern "A_Ceiling xx", so the fill is "Tran thach cao khung xuong trim". P5's own "ghi chu tran hoan thien sanh thang may_H" uses it for "Trần thạch cao khung xương chìm". v0.3–0.4 copied "Tran nhôm" from "GHI CHÚ HOÀN THIỆN TRẦN HẦM".
  - **Kept legends fixed in place:** in ACD.04.11 and A.CD.14.03, the CG-01 fill's type was changed (ChangeTypeId, 2 fill regions, nothing deleted). Undo entry "Legend: CG-01 ceiling fill".
  - Floors still use a fill type named like the code, then the legend row; that rule wasn't changed.
- **Key rows are not descriptions (v0.3):** in a legend row, the nearest text to the right of the code is the description. If that text is a symbol-key label ("Tên loại…", "Ký hiệu…", "Cao độ…") or `[Chờ bổ sung]`, the code gets no description from that legend. A tall note that starts more than 8 mm above the code isn't used either. P5's locker legend has "CG-02 ← Tên loại trần", which v0.2 would have used as CG-02's description.
- **Descriptions (`lookup`), user's choice "P5 legends":** the P5 keynote file is on drive A: (`A:\0. DU AN\1.FPT P5\01.WIP\00.ARC\05.Keynote\FPT_P5_Keynote_Excel.txt`, only its path was read), so descriptions come from the legends already in the model.
  - **How a row is read:** a code text with a description text to its right on the same row; the fill region in that row gives the sample. Lát sàn legends are read first. A `[Chờ bổ sung]` text is never taken as a description, so the tool's own placeholders don't count. Descriptions the user types into a made legend do count for later runs: the BT-01 text typed on ACD.04.11 was picked up.
  - **Second source:** the floor type's Description field.
  - **Else:** `[Chờ bổ sung]`, and the report names the code.
- **Fill sample (v0.2, user 2026-11-05: "the FT-01 doesn't have the correct fill region type"):** the fill region type named exactly like the code comes first (P5 has `FT-01`, `Fp-03`, `FT-01G`, `FT-01a`, `FC-01C` …). If there isn't one, the fill from the code's legend row is used. If neither exists, an empty box is drawn and the report names the code. v0.1 used only legend rows, so FT-01 came out empty.
  - P5: FP-03 "Sàn sơn epoxy cách điện" (fill `Fp-03`), FS-02 "Len chân cửa đá granite đen kim sa trung 20mm" (`AV_Hatch đá granite đen`), FT-01E, FM-01 found. **FT-01 is described in no P5 legend or drafting view** (probably only in the keynote file): `[Chờ bổ sung]`.
- **Drawing (`draw`), styles copied from P5's 'GHI CHU LAT SAN PHÒNG KỸ THUẬT':**
  - **Sections:** "GHI CHÚ HOÀN THIỆN CHÂN TƯỜNG" then "GHI CHÚ HOÀN THIỆN SÀN" (the sample sheet's order), each a title row, a header "Ký hiệu | Ghi chú", and rows.
  - **Each row:** the code in a box (`AV_Text 2.5mm_Arial 0.8`, box `AV.Nét Thấy.W1`) | the sample (16 mm line in the skirting style, or a 16 × 5.2 mm fill; an empty box when no fill is known) | the description (`AV_Text 2.2mm_Arial_0.8`, wraps, the row grows).
  - **Grid and title:** grid line style "0", title `AV_Text 2.2mm_Arial đậm`.
  - **Size:** columns 18 | 20 | 58 mm (P5: 17.6 | 20 | 78, narrowed to the ~100 mm free under the keyplan; `Cần xác nhận lại`), legend scale 1:50.
- **The legend view:** the API can't create a legend, so an existing one is duplicated empty and named `GHI CHÚ LÁT SÀN - <sheet number>`. If that name already exists, nothing is made (reported).
- **Placement:** under the sheet's keyplan (a view named "… VỊ TRÍ", or scale ≥ 1:500), 5 mm below it, left edges lined up, with the keyplan's viewport type. An overlap with another view is reported.
- **Speed:** collecting every text note of the model in one pass, and reading positions only in legends that hold a wanted code, took the description search from 57 s to 4.5 s. The legend step is about 8 s.

Practice runs on P5 ACD.04.11 (rolled back):
- **Legend on its own:** 4 rows (BT-01 skirting; FP-03, FS-02, FT-01 floors), 96 × 56 mm, under the keyplan with no overlap. Only the sheet was modified (the new viewport). Picture: scratchpad `legend1.png`.
- **Whole LÁT SÀN preset with the legend, IronPython:** 6 rows (the new skirting notes add `[Chờ bổ sung]` rows), 47.5 s.
- **Regression:** TƯỜNG XÂY and TRẦN identical.
- **Window harness (VI):** 0 errors.

**Real run (kept, user approved in Revit, 2026-11-05):** legend only (`tags: ["legend"]`) on ACD.04.11.
- **Result:** legend view 10997930 "GHI CHÚ LÁT SÀN - ACD.04.11", 4 rows, 96 × 56 mm, 2.4 s, placed under the keyplan with the keyplan's viewport type (so its title shows). Only the sheet was modified.
- **Seen in Revit's picture:**
  - the BT-01 sample in `A-Hidden` looks solid at 16 mm (the style's dash is probably longer than the sample);
  - the codes sit slightly low in their boxes.

  Both are not changed yet.
- **FT-01 fill added (kept, user approved in Revit, 2026-11-05):** one `FT-01` fill region in the FT-01 row's empty sample box (20–36 × 49.9–55.1 mm), 0 modified, 0 deleted. Undo entry "Agent: … Legend: FT-01 fill". The BT-01 description is the user's own text.

Practice runs of v0.3 (wall + ceiling sections, rolled back):
- **A.CD.14.03 (KHU VỆ SINH NHÀ TRẺ TẦNG 2):** reads its TƯỜNG XÂY, TRẦN and LÁT SÀN plans and finds WF-03C "Gạch ốp WC", CG-01 "Trần thạch cao" and FT-01C (4-line description), so 3 rows, 96 × 81.6 mm. IronPython builds the same 75 items. Picture: scratchpad `legend_v03_cd1403.png`.
  - **CG-01's fill is `Tran nhôm`** because P5's own legend "GHI CHÚ HOÀN THIỆN TRẦN HẦM" draws it that way (`Cần xác nhận lại` in P5's legend).
  - FT-01C has no fill type, so an empty box is drawn and reported.
  - The sheet already has hand-made legends, and its big keyplan sits above the TƯỜNG XÂY view, so the new legend overlaps that view (reported, move by hand).
  - **Placing took 30 s:** Revit takes ~30 s to read this sheet's viewport boxes, even in a plain query.
- **CG-02 after the key-row fix:** CG-02 now reads "+ Trần khu vực vệ sinh, locker tầng 3, logia căn hộ" from "00_Cau tao chung chan tuong tran". That's where CG-02 is used, not what it's made of; the ceiling type's own Description "Trần thạch cao xương chìm chịu ẩm" would be better. `Cần xác nhận lại`.
- **ACD.04.11:** its TƯỜNG XÂY and TRẦN plans have no tags, so no new rows.
- **Regression:** TƯỜNG XÂY (3 dims + 5 tags) and TRẦN (14 dims + 3 tags) identical between the old and new engine.

**Real run of v0.3 (kept, user approved in Revit, 2026-11-05):** A.CD.14.03.
- **Result:** legend view 10999130 "GHI CHÚ VLHT - A.CD.14.03", 3 rows (WF-03C, CG-01, FT-01C), 96 × 81.6 mm, 60 items, 92 s in all (placing 12.7 s).
- **Changed:** only the sheet was modified; nothing was deleted.
- **Undo entry:** "Auto annotate legend".
- **To do by hand:** it overlaps the TƯỜNG XÂY plan, so the user moves it.
- **Revit sessions:** a second Revit 2027 session (pid 30412, not responding) was open, so the run named the P5 session (pid 28144).
- **Note:** that legend still has the v0.3 wall-finish row (WF-03C) instead of the v0.4 wall-type section.

Practice run of v0.4 on ACD.04.11 (rolled back; the old legend was renamed inside the run so the new name check let it through):
- **Size:** 7 rows, 96 × 105 mm, 85 items, ~10 s. Picture: scratchpad `legend_v04_acd0411.png`.
- **GHI CHÚ TƯỜNG XÂY:** "Tường xây gạch" (34 walls, solid + hollow brick) and "Bê tông cốt thép" (12 walls).
- **Other rows:** BT-01 (the user's text), CG-01 "Trần thạch cao" from the ceiling tag the user added on the TRẦN plan, FP-03, FS-02, and FT-01 `[Chờ bổ sung]`.
- **Overlap:** only with the old legend.
- **Regression:** TƯỜNG XÂY (3 dims + 5 tags) and TRẦN (7 dims + 3 tags, the view changed with the user's tag) identical between the old and new engine.

**Real run of v0.4 on ACD.04.11 (kept, user: "Yes, replace it", approved in Revit, 2026-11-05):**
- **New legend:** view 10999953 "GHI CHÚ VLHT - ACD.04.11" (viewport 11000092), 7 rows, as in the practice run.
- **Old legend deleted:** "GHI CHÚ LÁT SÀN - ACD.04.11" (10997930) was renamed first, so the user's BT-01 text was still read, then deleted with its viewport (87 elements).
- **Undo entries:** "Legend: rename old", "Auto annotate legend", "Legend: delete old".
- **Then moved 11.4 mm down** ("Legend: clear the keyplan title"). The first sheet picture showed the keyplan's title on the legend's top edge, but the next picture and GetLabelOutline both show the title inside the keyplan box (LabelOffset +10 mm), so the first picture was drawn before Revit refreshed the sheet. The legend now sits ~16 mm under the keyplan box instead of 5 mm.
- **Code:** the placement now goes under the lower of the keyplan's box and its title, then the 5 mm gap.

### Material legend button (2026-11-05)
User: "can we make a button that auto makes the legend?"
- **Where:** `AV_Tools.extension\AV Tools.tab\Annotate.panel\MaterialLegend.pushbutton\` (bundle.yaml, script.py, icon.png). It shows as "Material legend" next to Auto annotate after a pyRevit Reload.
- **One click, no window:**
  1. **Which sheets:** those selected in the Project Browser; else the open sheet; else a pick list.
  2. **Sheets that already have their legend** (`GHI CHÚ VLHT - …` or the old `GHI CHÚ LÁT SÀN - …`): asked once for all, "Replace" or "Skip them".
  3. **Replace:** the old legend is renamed, so descriptions typed into it are still read; the new one is made; then the old view is deleted with its viewport.
  4. **Report:** rows per sheet in the output window, plus a short message.
- **Messages:** English and Vietnamese together, as there is no window to choose a language.
- **Engine:** `AA.legend_sheets(doc, sheet_ids, replace, lang, progress)` and `AA.existing_legend(doc, sheet)` in `lib/av_auto_annotate.py`; the legend itself is `_legends` / `FL.make_legend` as for the Auto annotate chip. Nothing else is annotated.
- **Undo:** one TransactionGroup "AV Material legend" (one Ctrl+Z); with a progress bar that can stop and undo everything.
- **Test (IronPython, rolled back), ACD.04.11 + A.CD.14.03 with Replace:** both legends made, both old ones deleted, 214 added / 215 deleted / 4 modified. Reading the result back failed in the test script only (ElementId in IronPython).

### GHI CHÚ: ceiling devices + symbol key (v0.8, 2026-11-06)
User: "Ghi chú vlht should be just Ghi chú and contain ceiling devices shown and symbol key explanation like the base i sent". Layout agreed on a chat mockup; for the key the user chose "draw, not copy".
- **Name:** `GHI CHÚ - <sheet>`; the overall one is `GHI CHÚ - TỔNG HỢP <first> - <last>`. Older `GHI CHÚ VLHT - …` / `GHI CHÚ LÁT SÀN - …` legends still count as this tool's (Replace / Skip).
- **Section order (sample LT01):** TƯỜNG XÂY, HOÀN THIỆN TƯỜNG XÂY, CHÂN TƯỜNG, HOÀN THIỆN TRẦN, HOÀN THIỆN SÀN, **GHI CHÚ THIẾT BỊ TRẦN** (KÝ HIỆU | TÊN THIẾT BỊ), **BẢNG KÝ HIỆU** (title `Cần xác nhận lại`).
- **Devices (`devices_shown`, `device_lookup`):**
  - **Which:** the family types of lights, detectors, sprinklers, air terminals, mechanical equipment … in the sheet's TRẦN plans, host + links, inside the crop. Each must hang between the plan's cut plane and its view range top, or the next level.
  - **Fixes from the P5 test:** a floor-standing fire cabinet "AV_TuCuuHoa 840" and one from the floor above were listed. A-04.02's basement lights sit above the HẦM 2 view range and aren't shown there.
  - **Symbol and name, in order of trust:**
    1. a P5 legend row with a legend component of the same family type: it's copied, and the text level with it is the name (legends named "… trần" first; symbols taller than 20 mm are not a row);
    2. else the family type loaded in this model: a legend component copied and switched to it, named `[Chờ bổ sung]`;
    3. else no symbol, named `[Chờ bổ sung]`.
  - A symbol bigger than a row (20 mm) is removed again and reported. P5 "Đèn Dowlight Âm Trần1 : D120" draws a 60 mm block at 1:50.
  - **Fix:** in "Ghi chu MB tran" the "Báo cháy can ho" symbol spans two text rows. The name is now the text closest in height ("Đầu báo cháy dưới trần giả"), not the nearest to the right.
- **Symbol key (`key_items`):** one row per tag kind used on the sheet's finish plans, with arrows (text with a leader, arrow text type found by `_arrow_text_type`) to each label's meaning.
  - **Ceiling tag:** its real family is placed in the legend and shows its own sample text, as P5's CD.08 does ("CT-04 / CFL: …"). It points to "Kí hiệu vật liệu" and "Cao độ trần (so với sàn thô kết cấu)" (sample LT01).
  - **Door tag:** its real family, pointing to "Cao độ lỗ mở / Cao độ bậu cửa (so với sàn thô kết cấu)", plus the note "Lưu ý: Cao độ bậu cửa và lỗ mở là kích thước thô" (sample LT01).
  - **Keynote tags:** they show nothing in a legend; the P5 test gave an empty 8.5 mm square, and no P5 legend has one. So the shape is drawn around the sheet's code, as on the sample and P5's CD.08: a **box** for wall finishes (→ "Tên loại vật liệu tường hoàn thiện"), a **diamond** for floor finishes (→ "Tên loại sàn hoàn thiện"), a box for a keynote on a ceiling (→ "Tên loại trần", from CD.08).
  - **Spot elevations (user 2026-11-06: "add the legend for spot elevation too"):** one row per spot elevation type used on the finish plans.
    - A spot can't be placed in a legend, but its type's **Symbol** family can, as P5's CD.08 does ("AV_Spot Elevation").
    - The type's **Top / Bottom Indicator** texts (P5 "AV-Spot Elevation- SFL _H 2": FFL / SFL) are written beside the symbol.
    - Arrows point to the sample's meanings: FFL → "Cốt sàn hoàn thiện", SFL → "Cốt sàn thô". Another indicator gets `[Chờ bổ sung]` and is reported.
    - Spot slopes have no symbol and aren't listed.
    - **Practice run on ACD.04.11 (rolled back):** 15 rows, 96 × 195 mm; the key has ceiling tag, FT-01 diamond, spot FFL / SFL. The module loads in IronPython.
    - **Real run (kept, user: "Yes, replace ACD.04.11", approved in Revit):** legend view 11014090 "GHI CHÚ - ACD.04.11", 15 rows, where "GHI CHÚ VLHT - ACD.04.11" was; the old view was deleted (156 elements). One undo step "AV Material legend".
      - **Reported:** it overlaps the LÁT SÀN plan (move by hand); the D120 symbol was left out (too big); FT-01 and D120 have no description; 2 skirting notes still read `[Chờ bổ sung]`.
  - **Not in the key:** slope arrows, floor drains, tile setting points, and any tag kind with no meaning known (reported). `Cần xác nhận lại`.
- **Learnt from the user's corrections on ACD.04.11 (2026-11-06; read back and compared, then the user chose the rules, v0.9):**

  | User's change | Rule? | In code |
  |---|---|---|
  | Added the D120 downlight symbol the tool had left out, centred in its row, and typed "Đèn Downlight âm trần" | yes, "Keep big device symbols" | A device symbol is never dropped for its size; the row keeps the text's height, and the symbol's box centre goes in the row middle. Device names are looked up by the text whose middle is within 3 mm of the symbol's centre (`DEVICE_ROW_TOL_MM`), in this tool's own `GHI CHÚ - …` legends first. |
  | Drew the KÝ HIỆU \| TÊN THIẾT BỊ divider down through the device rows | yes, "Divider in device rows" | The device section's column line runs to its last row. |
  | Narrowed the FT-01 diamond from 15.6 × 9 to 9 × 9 mm | yes, "Square floor diamond" | `KEY_DIAMOND_MM` = 9, whatever the code length. |
  | Moved the legend off the sheet (ACD.04.11); moved A-04.02's up 27 mm | no (only for these sheets) | unchanged |
- **Practice runs (rolled back, Replace, each placed where the old legend was):**
  - **A-04.02:** 9 rows, 96 × 132 mm, no devices shown. Key: wall-finish box, ceiling tag, door tag.
  - **ACD.04.11:** 14 rows, 96 × 185 mm. Devices: the D120 symbol left out (too big), "Đầu phun Sprinkler", "Đầu báo cháy dưới trần giả". Key: ceiling tag, FT-01 diamond. It overlaps the LÁT SÀN plan (reported).
  - Pictures: scratchpad of session 3bf43bcd `ghichu_A-04_02.png`, `ghichu_ACD_04_11.png`. Picture exports are blocked inside the agent's practice runs, so the plots show the symbols as boxes.
  - The module loads in IronPython. `av_auto_annotate.py` is untouched (another chat is editing it).
- **Real run (kept, user: "Yes, replace A-04.02", approved in Revit, 2026-11-06):** legend view 11013294 "GHI CHÚ - A-04.02", 9 rows, 96 × 131.8 mm, where the old one was. The old "GHI CHÚ VLHT - A-04.02" was deleted (112 elements). One undo step "AV Material legend". Seen in Revit after the user opened it.
  - **Right:** the masonry hatches, the wall-finish and ceiling rows, the wall-finish box "WF-01" with its arrow, the ceiling tag showing its family's sample text "CT-04 / CFL: …" (as in P5's CD.08) with two arrows, and the door tag "H1 / 0" with two arrows.
  - **Wrong:** the door row's "Lưu ý" note sat on "Cao độ bậu cửa …".
  - **Fixed in code:** a row with a note gets 4.5 mm more at the bottom, with the symbol and arrows above it; the practice run gives a 1.3 mm gap.
  - **Replaced again (kept, user: "Switched, replace it", approved in Revit):** legend view 11013705 "GHI CHÚ - A-04.02", 9 rows, 96 × 133.1 mm, same place; the previous one was deleted (137 elements). The sheet picture shows it clear under "SƠ ĐỒ ĐIỂM DỪNG THANG MÁY PCCC".
- **Revit can't delete the open view:** replacing while the old legend is the active view failed with "ElementId cannot be deleted", and everything was rolled back. The button now checks first and asks the user to switch to another view.

### Wall finishes back in the legend (v0.7, 2026-11-06)
User: "ive added wall finish annotation, can the tool add that to the finish legend?"
- **New section:** "GHI CHÚ HOÀN THIỆN TƯỜNG XÂY" lists the codes of the keynote tags on walls in the sheet's TƯỜNG XÂY plans (P5 `Keynote Number - Finishes Wall`). It sits after the masonry section, as on the sample sheet.
- **Rows:** same rules as the other codes. The description comes from the legends, else the wall type's Description. The fill is a type named like the code or the legend row's fill, else an empty box, as on the sample (not reported).
- **Tag code first:** the code printed at the end of a tag now comes before the tagged type's Keynote. P5 A-04.02 has a ceiling tag "2450.00 / CG-01" on a ceiling whose type Keynote is CT-01; the legend listed CT-01 before.
- **Replace keeps the place:** the new legend goes at the old legend's top-left corner, with the old viewport's type. On A-04.02 the old one had been moved off the keyplan, and v0.6 put the new one back under the keyplan, onto "SƠ ĐỒ ĐIỂM DỪNG THANG MÁY PCCC".
- **Practice run on A-04.02 (rolled back, Replace):** 6 rows, 96 × 86 mm, no overlap. Picture: scratchpad of session 3bf43bcd `legend_a0402.png`.
  - Tường xây gạch, Bê tông cốt thép;
  - WF-01 "Bả 2 lớp, Sơn hoàn thiện nội thất 1 lớp lót 2 lớp màu", WF-03D "Ốp đá Granite kt 600x600 mm";
  - CG-01 "Trần thạch cao" (Tran thach cao khung xuong trim), CT-02 "Bả skimcoat, sơn hoàn thiện 01 lớp lót 02 lớp màu" (AV_Tran kimboad).
- Only `av_finish_legend.py` and the button changed (`av_auto_annotate.py` is being edited by another chat), so TƯỜNG XÂY / TRẦN annotation is unchanged.
- **Real run (kept, user: "Yes, replace it", approved in Revit, 2026-11-06):** A-04.02, legend view 11011891 "GHI CHÚ VLHT - A-04.02", 6 rows, where the old one was. The old legend view was deleted (80 elements). One undo step "AV Material legend". The sheet picture shows it clear in the right column under "SƠ ĐỒ ĐIỂM DỪNG THANG MÁY PCCC".

### Material legend window (2026-11-05)
User: "i need a window to select the sheets"; direction agreed on a chat mockup: "One screen".
- **Code:** `lib/av_finish_legend_window.py` (`LegendWindow`, `sheet_rows`), opened by `MaterialLegend.pushbutton\script.py`. It replaces the button's pop-up questions.
- **Left side:**
  - a search box and the chip "Finish sheets only" (on by default);
  - every real sheet in number order, with a tick box, its number and name;
  - **TX / TR / LS** marks for its TƯỜNG XÂY / TRẦN / LÁT SÀN plans, and "● legend" (orange) when it already has its legend;
  - the first 60 rows, then "… N more · show"; All / None buttons.
  - Sheets selected in the Project Browser, or else the open sheet, start ticked.
- **Right side:**
  - **Make:** One per sheet | One overall (chips with tooltips);
  - **Has a legend:** Replace | Skip (only for One per sheet);
  - summary lines: ticked, already have one, without a finish plan, how many legends will be made (green / orange / red).
- **Create** checks first: at least one ticked sheet with a finish plan, and not "every ticked sheet is skipped". Sheets without a finish plan are left out.
- **Remembered:** language, mode, Replace / Skip, the finish-only chip.
- **Rules followed (03_tool-ui-direction.md):** Arial, EN | VI, one blue button, every WPF handler wrapped (`safe`), and the window never changes the model.
- **Test so far (read-only, IronPython):** `sheet_rows` on P5 lists 336 sheets, 68 with finish plans, 4 with a legend, in 1.4 s. ACD.04.11, A.CD.14.02 and A.CD.14.03 show TX TR LS, and the first and last show "● legend".
- **Still to do:** the window harness (built from code, not shown), after the user saves the model (D1).

### Overall legend of many sheets (2026-11-05)
User: "make the overall legend of a bunch of sheets", then "Legend view only".
- **Button:** with two or more sheets selected, "Material legend" asks "One per sheet" or "One overall legend".
- **Overall** (`FL.legend_overall(doc, sheet_ids)`):
  - reads every TƯỜNG XÂY / TRẦN / LÁT SÀN plan of all the sheets (`FL.sheet_finish_views`);
  - lists each wall hatch and each code once, with the same rules as one sheet's legend (`FL.build_legend`, shared with `make_legend`);
  - draws it in a new legend view `GHI CHÚ VLHT - TỔNG HỢP <first> - <last>` (sheet numbers in natural order, ' (2)' when taken; `Cần xác nhận lại`);
  - places it on no sheet: you drag it from Project Browser > Legends;
  - one Ctrl+Z ("AV Material legend (overall)").
- **Where the code lives:** in `av_finish_legend.py`, not the shared `av_auto_annotate.py`, because another chat was editing that file (14:15–14:53 the same day).
- **Skirting notes still reading `[Chờ bổ sung]`** were left out of every legend and named in the report (until v0.10; since v0.11, 2026-11-16, they get a `[Chờ bổ sung]` row, see L5). ACD.04.11's LÁT SÀN plan has two (ids 11002637–38), made after this chat's last kept run.
- **Practice run (rolled back), ACD.04.11 + A.CD.14.02 / 14.03 / 14.04:** 10 rows, 96 × 144.6 mm, placed on 0 sheets, ~30–67 s (reading the walls of four plans is the slow part).
  - **Rows:** Tường xây gạch (83 walls), Bê tông cốt thép (15), BT-01, CG-01, CG-02, FP-03, FS-02, FT-01, FT-01C, FT-01E. Picture: scratchpad of session 3bf43bcd `overall_legend.png`.
  - **CG-02's fill is "AV_Hatch Chat long"** because the CG-02 ceiling on A.CD.14.04 shows the "Chat long" surface pattern in the model. Its description is still the usage note. `Cần xác nhận lại`.

## What it doesn't do yet
- **Button:** real runs so far went through the agent; a run from the button by the user is not confirmed (see ACD.04.03 above).
- **Not ported from ARV:**
  - pulling a chain off a tag after the tags are placed (`fit_inner_dims`); here, tags are placed after the dimensions and avoid them instead;
  - the extra lines through small shafts (`INNER_EXTRA`);
  - lining up the WC door tags on the room's middle axis;
  - spot elevations (cote) on wall / ceiling plans and text: they come later (lát sàn plans have spot elevations, see above).
- **Rotated and angled walls:** rotated views are handled (view right / up directions); angled walls are not dimensioned (as in AutoDim).

## Speed
- First estimate: about 15–20 s for a 1:50 wall plan.
- **Measured on ACD.04.01** (1:50 core plan, 9 links): **about 11 s** for 20 dimension strings + 9 tags (run 1, with 14 strings and 12 tags, took 6.3 s). Split between dims and tags: not measured.

### Speed pass (2026-11-06, P5 A-04.01 LÕI THANG 1 HẦM 3, dry runs, CPython)
Trigger: the dàn trang run took 82 / 77 / 95 s per wall plan and 69 / 63 / 74 s per ceiling plan (9.5 min for 6 views). Method: on the real view, the view's dims + tags deleted inside the rolled-back run, then `run_views` under cProfile (scratchpad `prof_view.py`); every result compared to a fingerprint of the old run (every dimension's position + values, every tag's position + text).

Two different causes:
1. **Every view: throw-away dimensions.** Door reference planes are measured with temporary dimensions; each had its own transaction + rollback (44 × 0.22 s = 9.8 s of a 21.6 s wall run). Now: `Builder.begin_batch / end_batch` (many measures, one rollback) and `premeasure_openings` (every door / window of the view measured up front in ONE batch); the cache keeps a door measured against its own frame for both anchor cases. Also: columns read once per view (`columns()` in `run`), tag usage counted once per run (`_USED` in `tag_types`, live only inside `run_views`).
2. **Views Revit has never drawn (made in the same dàn trang run): view collectors.** After each change Revit recomputes a never-drawn view's visibility, 3.5–7 s per `FilteredElementCollector(doc, view.Id)`. Now, inside a run (`snapshot_on/off`, owned by `run_views` or AutoDim's `run`):
   - `host_in_view`: the host elements visible in the view are read once, before anything is added (adding dims / tags doesn't change which model elements are visible); `Src.collector` uses it for the host;
   - `owned_by_view`: the view's own dimensions / tags / text / detail lines come from `OwnedByView` (no visibility pass), with the old result kept exactly: one that was there before the run counts only if it was visible then. P5 A-04.01 TRẦN holds a ceiling tag from the dàn trang run that Revit can't show; counting it moved the CG-01 tag 9 mm and skipped the lobby tag, so it is filtered out. Used by `_dim_marks`, `_annot_boxes`, the Builder's existing chains, `tagged_keys`, the placer's drafting lines, and the room-finish `LabelPlacer._annotations` (outside a run that one reads the view as before, so Hoàn thiện phòng is unchanged).

| View (same session, model warm) | Before | After | Result |
|---|---|---|---|
| Wall plan HẦM 3, real view | 20.8 s | 5.1 s | identical |
| Ceiling plan HẦM 3, real view | 19.5 s | 6.3 s | identical |
| Wall plan HẦM 3, never-drawn copy (= dàn trang case) | 74.4 s | 19.5 s | identical |

Left: **creating a tag on a never-drawn view** costs 2.8–9 s per tag (Revit builds the view's graphics; 0.02 s on a drawn view): 11 s of the 19.5 s above, about 40 s for the 5 ceiling tags of a never-drawn ceiling plan. Tried 2026-11-06 (scratchpad `exp_tags.py`, `exp_tags2.py`, never-drawn copy of the HẦM 3 wall plan, rolled back): every `IndependentTag.Create` costs 2.75–2.85 s whatever comes before it (4 in a row, after a move, after `doc.Regenerate()`); copying a tag costs 3.2–3.7 s; `RetagElement` is not in this API. So creating the tags first and placing them after (which would keep the same layout) saves nothing, and the code is unchanged. The cost is Revit's, per tag, on a view it has never shown. **Only lead left (not tested):** let the view be drawn once before tagging, e.g. the dàn trang flow opening each new view before Auto annotate. Switching the active view inside an agent run broke the rollback once (Dàn trang v2.0 incident), so it needs a real run, not a dry run (`Cần xác nhận lại`). Timings vary a lot with Revit's state (another client on the agent doubled them during the checks). IronPython (button engine) gives the same counts; its times were not measured cleanly.
