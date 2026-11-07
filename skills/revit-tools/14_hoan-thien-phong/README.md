# 14: Hoàn thiện phòng (room finishes + labels on a plan view)

Button **NPV_Tool → Annotate → Hoàn thiện phòng**, agent entry `01_room_finish.py`. Logic in `11_pyrevit\AV_Tools.extension\lib\av_room_finish.py` (Python 2/3). Version 1.3, 2026-10-28: wall band (1.2: split lines, 2026-10-27; 1.1: spaces; 1.0: 2026-10-26).

| | Floor plan (incl. callouts) | Ceiling plan |
|---|---|---|
| Finish elements | floors whose type starts with `FA_FF` (`type_prefix`); structural slabs ignored | all ceilings |
| Default label | `AV_Keynote Tag : Keynote Number - Finishes Floor` | `… - Finishes Ceiling` |
| New finish value | Height Offset From Level (mm) | Height Offset From Level = ceiling height (mm) |

**Ceiling height never above the storey (2026-11-06, user).** The default height of a ceiling type is still the value most used for it in the model, but a ceiling is never built higher than the storey it sits in (next building-story level above, minus `CEIL_TOP_MARGIN_MM` 100 mm; margin `Cần xác nhận lại`). This applies to every source: typed, remembered, room standard or model default.
- Too high → the most used height of that type that does fit is used, with a note (*"4900 mm is above this storey (3300 mm high); used 2500 mm…"*).
- No height of that type fits → the room is not built and the message asks for the height (before, the message was only "Nothing to do").
- Found on P5 (dàn trang run, LT01 basements): Tran betong took +4900 mm from TẦNG 1, so the basement ceilings landed above the next level and out of the TRẦN views.
- Lib: `model_values`, `storey_height_mm` (building-story levels; P5 VỈA HÈ between HẦM 1 and TẦNG 1 is skipped when it is not one), `fit_height`. Tested (dry runs, rolled back) on P5 HẦM 3, CPython + IronPython.
- The window still prefills the model's most used height; the cap is applied when Create runs, and the note says what was used.

**Changes the model:** yes, only when you click Create: new floors / ceilings (rooms you tick that have none) and labels in the active view. One undo step (Ctrl+Z). Existing finishes and labels are never edited or deleted.

## Label placement (v1.7, 2026-11-03)
User request: the labels "don't look great yet"; do the general finish labels first (cote / level marks later).
- Each new label is moved to a **free spot inside its room**, as close as possible to the room point minus `tag_offset_mm` (`best_spot`, `LabelPlacer`). Everything is worked out in paper mm on the view plane, so it reads the same at 1:25 and 1:100 (rotated views too).
- **Never on** (hard): labels already in the view, labels placed earlier in the same run, room tags, text notes, spot elevations, generic annotations, dimension text and dimension lines (not the whole witness-line box). **Avoided** (soft, `SOFT_WEIGHT`): doors, windows, furniture, casework, plumbing fixtures, equipment, columns, stairs, generic models.
- A label must sit fully inside the room (columns and holes counted, `LABEL_GAP_MM` = 1 mm clear) and inside the crop. Small rooms are done first.
- **Leader** setting (window step 3, agent `leader`): `auto` (default) = only when the label doesn't fit in the room; then it goes to the nearest free spot up to `LEADER_REACH_MM` = 25 mm outside, crossing as few walls as possible, leader to the room point. `always` = P5 style (dot at the room point, label beside it, still inside the room when it fits). `never`. Old `True / False` = always / never.
- No free spot at all: the label stays at the room point and the report says so (`Cần xác nhận lại`).
- Default label type now prefers **AV_ floor / ceiling tags** (e.g. `AV_Floor Tag : Plan`, G19 standard; no hand-placed keynote needed), then the "Finishes Floor/Ceiling" keynote. A type you picked before is still remembered.
- **Only rooms fully inside the view get a label** (user, 2026-11-03: no labels for the next apartment): a room with less than `MIN_VISIBLE` = 95 % inside the crop is listed as skipped ("room cut by the view edge"). G19: own rooms 100 % in view, neighbours 8–75 %. Labels keep `CROP_MARGIN_MM` = 2 mm from the crop edge.
- **Except common areas** (user, 2026-11-03: "label corridor"): corridors, lobbies, common areas and stair halls need only `MIN_VISIBLE_COMMON` = 5 % in view (`is_common`: room number starting `CHUNG`, or name / linked-room name / space guess containing hành lang, sảnh, lobby, corridor, khu vực chung, buồng thang, thang bộ, lõi thang, cầu thang, stair; `COMMON_WORDS`). G19 CAN-08: corridor CHUNG-14 (75 % in view) labelled again, the 10 neighbour-apartment rooms still skipped. Other projects' naming: `Cần xác nhận lại`.
- **Narrow rooms**: when the label doesn't fit with its 1 mm clear space, a 2nd try without it, the label box allowed `TIGHT_MM` = 1 mm over the room line (tag boxes have an empty margin), before going outside with a leader.
- **User run with 0 labels (2026-11-03, G19 TẦNG 3 core)**: the window remembered the keynote "AV_Keynote Tag : Keynote Number - Finishes Floor / Ceiling" from earlier versions (one setting for all models), and G19 has no hand-placed element keynote to copy, so every label was skipped (`no_seed`, only a note). Now: (1) a keynote type with nothing to copy **falls back to the floor / ceiling tag the model uses most** (`no_seed_alt` note); re-checked in a rolled-back run on the same view with the keynote setting: 3 labels with `AV_Floor Tag : Plan` (P.Điện, stair hall, corridor), inside the rooms; (2) the window remembers the label type **per model** (`tag_floor_<model>`, `tag_ceiling_<model>`); the old shared keys are left in the config, unused.
- Default label type = the type **most used in the model** for these finishes (`tag_types` counts placed tags): G19 → `AV_Floor Tag : Plan` and `M_Ceiling Tag w Height H`. (Picking AV_ first chose G19's unused `AV_Celling Tag : Plan`, whose box is 6.7 × 16.8 mm.)
- Speed: the crop test now uses plain numbers (was ~1 ms per point through the API); the search only looks at obstacles near the room. About 0.35 s per label, mostly Revit making the tag.
- **Tested 2026-11-03 on G19_L3-32_detached (saved copy), dry runs rolled back**, hand labels + cotes removed first, IronPython (button engine):
  - CAN-03 MB LÁT SÀN 1:80: 7 / 7 apartment rooms labelled inside, near the room point (hand labels within ~5–10 mm); 5 neighbour rooms skipped; 4.3 s.
  - CAN-03 MB TRẦN 1:80 (`M_Ceiling Tag w Height H`, 15.7 × 7.6 mm): 7 / 7 inside (narrow WC2 by the tight try); 4.0 s.
  - CAN-03 WC1 MB LÁT SÀN 1:25: 1 label inside, neighbours skipped; 1.3 s.
  - CAN-08 MB LÁT SÀN 1:100: with the 95 % rule 9 labels inside (the 7 CH10 rooms + CHUNG-01 / 02 inside the apartment outline), 11 rooms cut by the view edge skipped (neighbour logias, living rooms, WCs, corridor); 2.3 s. CAN-03 floor again: same 7, 1.8 s.
  - Pictures drawn from the run's geometry (the agent can't export images): scratchpad `pic_can03_floor.png`, `pic_can03_ceil.png`, `pic_can08_floor.png`.
- Not handled: threshold strips (FS-02, separate small floors at doors) are not rooms, so they get no label. Small common areas fully inside the view (G19 CHUNG-01 / 02) are labelled when they have a finish; leave them without a room type (and "label existing" off) if they should stay blank.
- Constants above are first values, `Cần xác nhận lại` after more sheets.

## Labels taken out of the button (2026-11-03)
User decision: "roll back the label tool, focus on defining room bound and making finishes"; labels and dimensions will be a separate tool.
- The button **makes no labels any more**: step 3 is now "3 Create" (summary + optional dotted skirting line); the label controls are kept in `ui.xaml` but hidden (`lab_box`, Collapsed) so nothing else breaks; `create_click` always sends `label: False`; the summary and the end message no longer count labels.
- Kept (they are about rooms and finishes): the shaft fix for cores without slabs, the faster crop test, finishes in links, everything about building floors / ceilings / skirting / wall finish.
- Kept in the library, **unused by the button**, for the new label tool to reuse: `best_spot`, `LabelPlacer` (incl. `place_on_wall`), `leader_mode`, `is_common` / `MIN_VISIBLE`, `tag_types` ranking, `resolve_wall_tag`, keynote fallback. The agent entry `01_room_finish.py` still labels when asked (`label` input).
- Not checked in Revit: the window with the hidden step 3 (G19 had unsaved work); parse checks only.

## Wall labels: skirting / wall finish (v1.7, 2026-11-03; taken out of the button the same day)
User request: pick the label family for floor, ceiling **and wall** in the tool.
- Step 3 now has **Label type, walls** (first item "— no wall labels —") with ticks **wall finish** (default on) and **skirting** (default off). Floor plans only. Remembered per model (`tag_wall_<model>`, `label_wallfin`, `label_skirt`).
- What gets a label: the skirting / wall finish **built in this run**, one label per room on its **longest piece**, about `WALL_LABEL_INTO_MM` = 9 mm (paper) into the room with a **leader to the middle of that piece** (CT5 style WF-01 boxes), placed on a free spot like the floor labels (`LabelPlacer.place_on_wall`). Rooms cut by the view edge follow the same rule as floor labels. Existing bands are not labelled yet (`Cần xác nhận lại`).
- Wall label types = Wall Tags + keynotes (`tag_types(doc, "wall")`); default = a type named "Wall Tag" (G19 `AV_Wall Tag : 8mm`), then the "Finishes Wall" keynote. Not the most-used one: G19's most used wall tag `AV-Tag-VK-H1` shows no text on a finish wall. A keynote with nothing to copy falls back to a wall tag (`resolve_wall_tag`).
- **Blank labels**: a wall tag shows the wall type's **Type Mark** (keynote tag: its Keynote). G19 `WF_03_10 (…)` finish types have neither → blank label; the report says "wall type … has no Type Mark" (`wall_blank`). `WA_F1_10` (mark WF-04) shows WF-04.
- Tested G19 CAN-03 MB LÁT SÀN (rolled back): wall finish 2400 mm in PK, PN1, WC1, WC2 → 4 wall labels WF-04, leaders to the walls, clear of the hand floor tags / cotes; ~5 s for the 4 rooms incl. building. The run's only "modified" element is Revit's internal System Data.

## Linked models: finishes in links (v1.6, 2026-10-31)
- Walls of links already enclosed spaces and linked room names were already suggested. New: **finish floors / ceilings of links** count as the room's finish (`_linked_finish_candidates`: same category, on a link level at this level's height, floor types filtered by the prefix). Before, P4 rooms showed "no finish: will be built" over a linked finish.
- Finish id of a linked finish: `link id:element id` (`cand_id`); the window shows **↗ link name** after the type. Labels go through the link (`finish_ref` → `Reference.CreateLinkReference`); tags of linked elements count as labels (`GetTaggedElementIds`).
- P4 TẦNG 3, lift callout `TM2_ … TẦNG 3-20`: 7 spaces, all with a linked finish (corridor S07 from `FPT P4_A_L3`, the others from `APARTMENT 1`; only the TẦNG 3 instance of APARTMENT 1 matched); 1 534 linked finish floors on the level; scan 49 s (26 links). A keynote on a linked floor was made in a dry run (tag → link 2030957, floor 989469).
- Not tested: a full labelled run on P4: the open model has **no element keynote to copy** (`no_seed`), so labels can't be made there yet (same as any model without one).
- Tested 2026-10-31 on FPT P4_A_Site_detached (the open model is only the site; every floor, apartment and structure model is a link, 26 link instances), TẦNG 3, dry runs / previews only, IronPython (button engine). A linked level counts as the open model's level when within **300 mm** in height (`LINK_LEVEL_TOL_MM`, `Cần xác nhận lại`).

## Spaces without a Room (v1.1, 2026-10-27)
Elevator cores, lobbies and technical rooms often have no Room, or a room that "leaks" because their walls are only in a **linked** model that isn't Room Bounding (P5: the core's concrete walls are in `FPT P5_S_L4-18`; none of the 5 links is Room Bounding). The tool searches twice:
1. **The model as it is**: real rooms and their own outlines.
2. **Linked walls counted** (inside a transaction that is always rolled back: every link type set Room Bounding, then Revit fills each empty enclosed loop of the level with a temporary room, like Place Rooms Automatically). A door sits inside its wall, so 4 walls + a door is a closed loop.

Merge rules (`_merge`):
- Real rooms keep **their own outline**, unless the room **leaks**: linked walls shrink it below half (`LEAK_RATIO` 0.5) *and* by more than 20 m² (`LEAK_MIN_M2`). Then the linked-wall outline is used, and a ⚠ warning names the room so it can be fixed in the model. Draft limits, `Cần xác nhận lại`.
- Rooms **not enclosed** in the model (0 m²) that are enclosed with linked walls use that outline (⚠ too).
- Temporary rooms become spaces **S01, S02…** (top to bottom, left to right) only if they are not part of a real room kept with its own outline. So a living room cut by a linked wall stays one room; the core is split into its real spaces. Spaces under 1 m² (shafts, wall gaps, `min_space_m2`) are left out.
- New finishes are built from the outline of that search (finish face). Comments `agent:roomfinish:floor:space:S06` for spaces. Nothing of the temporary search is kept: no Room element, no link setting.
- Spaces are **never ticked** by themselves, and "Apply to all" doesn't tick them either (lift shafts and stairs are spaces too). The window's **map** shows every room and space, coloured by status and numbered, so you can see which is which (click a shape → its row).

P5 "Loi thang 1" (Tầng 7 core): room 1645 "P. Ngủ" 229.94 m² in the model → 11.19 m² (leak); lobby = room "1760 WC" (not enclosed, 65.80 m²); 15 spaces: S06 = the 3 lift shafts (no wall between them → one space), S08 = stair, S03/S05/S07/S10/S11/S12/S14 = technical rooms. Other P5 leaks reported: 1666 P. Ngủ 156.52 → 12.59, 1770 P.Khách+ăn 67.44 → 31.87, 1503 P.Ngủ 32.36 → 12.24, 1810 Logia 38.65 → 3.09 m².

## Split lines on the map (v1.2, 2026-10-27)
- **✏ Draw split line** above the map, then drag across a space, past its walls (Shift = horizontal / vertical). Right-click a line, **Undo last line**, Ctrl+Z (outside a text box) or **Clear lines** remove them.
- Each line is a Room Separation Line **only inside the temporary search** (rolled back with it): nothing is kept in the model. After each change the window searches again (≈ 3.7 s on P5 "Loi thang 1").
- A real room crossed by a line takes the split outline; the rest becomes a space.
- Choices carry over by position: every piece of a split space keeps its type, value and tick; a space merged back (line removed) takes the choice of the old space inside it. Rooms keep theirs by id.
- Lines are remembered **per view** (pyRevit config key `split_<view UniqueId>`, feet), and come back next time.
- Agent input `split_lines`: `[[x1, y1, x2, y2], …]` in feet.
- P5 test: 2 lines across S06 (the 3 lift shafts, 17.25 m²) → 3 × 5.75 m², granite choice carried to all 3, Create = 3 floors of 5.75 m² + 12 labels (dry run).

## Finish floor types per model (v1.2)
- Floor plans: box **"Finish types start with"** (several: `SHT-, FF-`), remembered per model (key `prefix_<md5 of the path>`), **Search again** applies it.
- First time: `auto_prefix()` = `FA_FF` if the model has such types, else the start (up to `-` / `_`) of the thin (≤ 100 mm) floor types in use: G19 → `FF-, SHT-`.
- G19 has no keynote labels yet, so the default label is its `AV_Floor Tag : Plan` (no copy needed).

## Window size (v1.2.1, 2026-10-27)
User report: the window was taller than the screen (content ≈ 1048 px on a 1032 px work area), so Create was out of reach. Now: resizable, capped to `SystemParameters.WorkArea`, header on top, status + Create / Cancel docked at the bottom, the middle in a ScrollViewer (`sv_main`), room list max 240 px.

## Outlines with tiny gaps (v1.2.2, 2026-10-27)
User report: the fire escape lobby next to the lift (P5 "Loi thang 1", S02, 3.99 m²) got no shape on the map and couldn't be built. Cause: at the wall **finish faces**, the model's Room Separation Line across its open side missed the linked concrete wall by **0.4 mm**, so the outline wasn't closed (at wall centres it was). `_close_gaps()` now joins boundary pieces that miss by less than 5 mm (`GAP_MM`) by stretching the straight piece; larger gaps still count as open. Result: outline closed, floor 3.96 m² + label FT-01 (dry run).

## Crash on 2026-10-27, 09:26
Revit 2027 closed during a harness run on G19 (access violation in `coreclr.dll`; .NET stack in `System.Linq.Expressions.Compiler`). Most likely cause: IronPython converting a Python list in `DoubleCollection([4.0, 2.0])` (dashed line while drawing). Now filled item by item. The mouse handlers (`map_down` / `map_move` / `map_up`, which capture the mouse) were **not** run from the agent afterwards: test them by hand in the real window. Rule kept: no unsaved work open in Revit during agent tests.

## Wall band: skirting / low paint strip (v1.3, 2026-10-28)
User request: finishes that cover only the bottom of the wall (skirting, a paint strip 100 mm high), as a line at a chosen offset from the room boundary. **Floor plans only** (section 4 + "Band" column are hidden on ceiling plans).
- **A = Band wall (3D)**: a wall of the type you pick (Basic walls, thinnest first), `height_mm` high from `base_mm`, its outer face `offset_mm` from the room boundary at the wall finish face (+ into the room, − into the wall). Location line = centreline; **Room Bounding off**; joins at both ends disallowed (never merges with the real walls); finish side turned to the room (`Flip` if needed). Comments `agent:roomfinish:band:<row key>`.
- **C = Dotted line (2D)**: detail lines in this view at `offset_mm`, line style picked (default: an AV_ dotted style, then any "dot / chấm", then "dash / đứt / hidden": P5 → `<Hidden Lines>`). Either A, C, or both.
- Runs only along boundary pieces that are **walls** (host or linked, curtain walls excluded) and, with "Around columns too", **columns**; never along Room Separation Lines (the scan now records each boundary piece's kind, `kinds`). Straight pieces in one line are joined (a wall split at every T-junction = one band piece); corners trimmed by `CurveLoop.CreateViaOffset` (fallback: curve by curve). Pieces < 50 mm dropped (`MIN_PIECE_MM`).
- **Doors left free** ("Stop at doors"): doors of the host and of every link within 1.5 m of the level, whose point is within 400 mm + offset of the band and whose facing is square to it. Walls near the X / Y axes: the door's box along the wall (frame / architrave included); other angles and arcs: door width centred on the door point (`Cần xác nhận lại`).
- Window: section 4 (band wall + type, height, base offset; dotted line + style; offset; doors; columns), column **Band** per room (header tick = all / none), status line counts them. Band ticks are remembered **by room name** (ticked if any room of that name was ticked last time); a room that already has a band from this tool starts unticked (tooltip says so; ticking it adds a second band).
- Agent inputs: `band_ids` (row keys) + `band` {see `BAND_DEFAULTS`}. `band_ids` with an empty `room_ids` = band only (no finish / label work).
- P5 `CĂN HỘ P5-04.15 … LÁT SÀN`, 9 rooms, dry runs (CPython + IronPython): `WA_F1_10` 100 mm → 99 band walls (11.9 m in WC 1581 … 33.8 m in the living room 1836), 8 door openings left free in 1836; dotted lines the same; band walls Room Bounding 0, 100 mm. Window harness (IronPython, not shown): section 4 / ceiling hidden / EN-VI / band-only inputs / memory OK.
- **P5 WCs:** the WC rooms already have full-height `WA_F1_10` tile walls (room bounding) and the room boundary sits **5 mm inside** them, so a band at offset 0 overlaps the tiles by 5 mm (Revit warning "walls overlap", swallowed in the button). Offset 5 mm or untick the WCs; why the boundary is 5 mm in: `Cần xác nhận lại`. One overlap was still reported at offset 5 mm (not traced).
- Speed: scan unchanged (≈ 4 s on that view); building ≈ **0.15 s per room** for A (1.4 s for 9 rooms / 99 walls), less for C. Measured, below the 0.3–0.6 s first estimate.
- Fixed with it: IronPython's `json.dumps` fails on Vietnamese text, so saving the window's memory (type per room name, last values, band ticks) crashed Create for Vietnamese names; now `ensure_ascii=False`.

## Band corners joined (2026-10-28)
User report: band walls were made but not joined (corners overlapped). Joins were disallowed at both ends of every piece. Now an end that meets another band piece of the same room gets `AllowWallJoinAtEnd`, so corners join band to band, **unless** the end overlaps a real wall (`_overlaps_real_wall`: host wall whose centreline is closer than its half width + the band's half width); after regenerating, any end that still joined a non-band wall is disallowed again. Free ends (doors, openings) stay unjoined. Report: "n corner end(s) left unjoined…".
Why the check: allowing joins everywhere made 60 band ends join the WC tile walls and changed **87 existing elements** (dimensions, keynotes, a group) in a dry run. With the check: 04.15, 9 rooms, 99 band walls: 78 ends joined band-to-band, **0 to real walls**, 1 existing element modified (as before joins).
**WCs corrected:** the P5 WC tile walls (`WA_F1_10`, room bounding) stand **inside** the room boundary, not 5 mm into it as written above: unjoined corner ends in the 4 WCs = 32 at offset 0, 32 at 5 mm, 36 at 10 mm, **6 at 15 mm** (2 overlap warnings left). For WCs use offset ≈ 15 mm or leave them out. Why the tile walls lie inside the boundary: `Cần xác nhận lại`.

## Shafts left out (v1.3.1, 2026-10-28)
User report: the lift shafts showed up as rooms (S06 = 3 lift shafts, the trash lift) and got a band. Now spaces **without a Room** are dropped from the list and the band when they are shafts (`find_shafts`, input `skip_shafts`, default on). On the **map** they stay visible (user request, same day): grey outline with an X corner to corner and a grey number, tooltip = the reason; not clickable to a row (scan result `shaft_rows`). Map check rendered to PNG on P5 Loi thang 1: S03, S04, S06, S07, S12 crossed, 15 rows in the list. Rules:
- **a lift family inside**: family / type name, accents and signs removed, contains `thangmay`, `elevator` or `lift` (host or link, base within 1.5 m of the level), tested at the **centre of its 3D box**. Not the insertion point: P5 lift families (`AV_ThangMayCanHoop inox`, `AV_ThangMayRac`, `AV_ThangMayPCCCCanHo`) are inserted from the door side, so the point lies in the lobby in front (user report, same day: lobbies S09 / S13 were crossed out). After the fix, Loi thang 1 (with and without the user's split line): S03 fire lift, S04 no slab, S06 lift block, S07 trash lift; lobbies kept. Apartment 04.15: S03 (12.32 m², no slab) still left out, what it is: `Cần xác nhận lại`.
- **no floor slab under it**: any floor (host or link, top within −1500…+300 mm of the level) under fewer than 10 % of 5 × 5 sample points (`SHAFT_MAX_COVER`).
- Measured on P5 "Loi thang 1" (slab cover): lift block S06 0 %, small shafts S03 / S04 / S07 0 %, stair S08 42 %, every room and other space 97–100 %. Result: S03, S04, S06, S07, S12 left out; numbers of the other spaces unchanged (shafts are dropped after numbering). Apartment 04.15: one small shaft (S03) left out.
- Shown in the window's status line and the report as "skipped: shaft…". Real rooms are never dropped (placed on purpose).
- Speed: window opening +0.5 s (apartment) to +1.3 s (core view), IronPython.
- Not covered: a lift shaft whose slab is NOT cut and that has no lift family (draw a split line or untick it); stairs stay in the list.
- **2026-11-03 (v1.7), user report "the view doesn't recognise rooms"**: G19 TẦNG 3 stair core (`TẦNG 3 - Callout 2 - TƯỜNG XÂY`, 1:50) has **no floor slab at all** under the stair hall and the electrical room (no floor in the host or any link within ±3 m of the level), so both spaces were dropped as shafts with the real shafts; the user then placed rooms 266 P.Điện / 267 Buồng thang bộ by hand. Now a no-slab space is **kept** when a door that is not a lift door stands on its outline (door point within `SHAFT_DOOR_MM` = 450 mm of it, host + links) or a stair stands in it (`_door_on`, `_stair_in`). Re-checked with the two hand rooms removed (rolled back): stair hall S02 22.22 m² and P.Điện S04 4.97 m² found, the 2 real shafts (no door) still left out. Possible side effect: a technical shaft with an access door modelled as a door now stays in the list (`Cần xác nhận lại`).

## Stairs cut out of new floors (2026-10-28)
User request: S08 is the stair core; its finish floor must leave out the stair. New **finish floors** (not ceilings, not existing floors) now subtract the footprints of the **runs and landings** (`GetFootprintBoundary`) of every stair, host or link, reaching the level (box within ±600 mm of it: starting there or arriving from below) (`stair_footprints`, `cut_stairs`, input `cut_stairs`, default on). Method: room outline extruded 1 ft, each footprint extruded through it, Boolean difference, top faces → one floor per separate piece (same type, offset, Comments). Report: "stair left out: x m² (n floor pieces)"; the area check compares with room − stair. If the room point now lies on the stair, the label anchor moves to a point on the floor (`_point_on`).
**Well included (same day, user report: a strip of floor was built in the stairwell between the two flights):** each stair is now cut out as ONE outline, the **convex hull** of its runs and landings (`_hull_loop`), so the well between the flights goes too. S08: cut 8.33 → **9.03 m²** (well ≈ 0.70 m²), floor 7.65 m² in 1 piece, the well's middle point outside the floor (read-only check of `cut_stairs`). Limit: on an L-shaped stair the hull also takes the triangle inside the L (`Cần xác nhận lại` when one comes up). The S08 floor built before this fix (element 12469062, 8.34 m²) still covers the well: delete it by hand and build again.
First version: P5 Loi thang 1, S08 (16.68 m², stair = 2 runs + 1 landing per level), dry runs CPython + IronPython: stair 8.33 m² left out, floor 8.34 m² in 1 piece, none of the 6 stair parts (this level + the one arriving from below) under the floor, label FT-01 with its leader end on the floor; 0.32 s for the room. Not covered: stairs drawn as generic models / floors / in-place families (no Stairs element).

## Map = the view boundary (2026-10-28)
User report: the map's extent was not the view's. Cause: the frame was the crop box (P5 Loi thang 1: 15.0 × 7.8 m), but rooms only partly in the view were drawn whole, up to 23 m past it, and the 990 × 250 px canvas (much wider than the view) showed them on both sides. Now: `crop_outline()` (scan key `crop_poly`: crop shape if edited, else the 4 crop box corners, rotated crops included) sets the frame; the canvas is **clipped** to it (`clip_to_view`, PathGeometry built item by item) and its border is drawn on top; the map height follows the view's proportions (220–380 px, `MAP_MIN_H` / `MAP_MAX_H`); room / space / shaft numbers are drawn last and kept inside the frame (`place_label`). Checked by rendering the map to PNG next to Revit's own export of the view (Loi thang 1, apartment 04.15): same extent and layout.

## Cleaner window (2026-10-28)
User request: "too much info at once". Same features, less on screen:
- Settings in **3 tabs**: New finish / Label / Wall band (Wall band hidden on ceiling plans); one shows at a time.
- Explanation paragraphs moved to **tooltips** (hover a tab, the ⓘ next to the legend, the offset box, the split-line buttons, "x / y shown"). The `*_hint` TextBlocks stay in the XAML collapsed, their texts feed the tooltips.
- The long map sentence is a **colour legend** (Labelled / Has a finish / No finish / Shaft).
- Split lines: just "n split line(s)"; filter: "x / y shown".
- Status: 2 lines; room problems and skipped rooms as "⚠ n room problem(s)" / "n left out", details in the status tooltip.
- Shorter labels (tab names without numbers, "Offset from room edge (mm)", "Apply to ticked rooms"); VI space name "không gian".
- Map max height 320 px so the window (≈ 972 px) fits a 1080p screen (work area 1032 px).
Checked by rendering the whole window (EN + VI) to PNG with the window's styles (`ContentControl` host with `win.Resources`, FontFamily, FontSize): no horizontal scroll, no cut labels.

## Filter + same settings for many rooms (2026-10-28)
User request: filter the rooms and give the chosen ones the same setting. Section 3 now has **Filter (number / name)** (accents and signs ignored, `core._plain`: "ngu" finds "P. Ngủ") and **Show** (All / Ticked / No finish / Has finish / Labelled / Spaces). Rows that don't match are hidden, their map shapes faint (opacity 0.25), "x of y shown". **All / None**, the **Band** header tick and **Apply** (section 2, now "Apply to ticked rooms without a finish") act only on the rooms shown; Apply gives the type + value to the ticked ones among them, or to every room shown when none is ticked. Ticks of hidden rows are kept (and count for Create). The filter survives a new search (split line) and the language switch. Harness (IronPython, P5 Loi thang 1, 16 rows): No finish = 7 shown; 2 ticked → Apply typed only those 2; none ticked → all 7; "S0" + None unticked only S01 / S09, hidden ticks kept.

## Double-click on the map (2026-10-28)
User request: double-click a shape on the map to tick / untick that room (`toggle_row`, via `ClickCount` in `map_click`; a single click still only finds its row). A labelled room (tick greyed out) toggles its **Band** tick instead (floor plans). Shafts (grey X) do nothing. Not active while ✏ Draw split line is on. Harness (IronPython, P5 Loi thang 1): S15 (has finish) on → off → on, S08 (no finish) off → on → off, 1566 (labelled) Band off → on → off.

## Three steps: room standards → rooms per view → labels (v1.5, 2026-10-28)
User request: "some stages to the UX instead of all info at once": 1. room standards (room type + its finishes: walls, floor, ceiling), 2. which type each room is in each view, with an auto mode, 3. labels (simple for now). User choice for walls: **skirting + wall finish**, both optional per room type. The window (`ui.xaml` rewritten, `script.py` rewritten) replaces the v1.4 window; the engine (`scan`, `run`, band method) is the same.
- **Step 1 Room standards**: list of room types (+ New, Duplicate, Remove, **From room names**, Import… / Export… JSON) and an editor: name, "Also matches" words for Auto, **Floor finish** (type + offset), **Ceiling** (type + height), **Skirting** (wall type + height + offset), **Wall finish** (wall type + height or **up to the ceiling** of that room type + offset). Kept per user for every project (config `room_standards`); types are kept by name, a type missing in the model is shown in red. "From room names" adds one room type per name of the reference view with the finishes the older versions remembered.
- **Step 2 Rooms per view**: left = every plan of the same kind (reference view first, bold; tick = do it; click the name = show it; filter). Right = the shown view: Auto, Clear types, "Room type for ticked: [ ] Set", filter, ticks, split lines, map coloured by room type with a legend, list (room, name for rules, finish now, room type, how it was found). A view is searched the first time it is shown; its room types come from its last run (positions), else Auto (`auto_assign`: 1. same spot in another view, any level; 2. name for rules = a room type's name or word, or contains one: "vệ sinh chung" → WC; 3. memory `std_by_room`).
- **Step 3 Labels and create**: label on / off, label type for floors and for ceilings, leader, offset, "also label existing finishes of rooms without a room type", dotted skirting line in floor plans + line style; a summary per ticked view (`plan_for`). Views never shown get their room types by Auto while it runs.
- **Run** (`run_standards`, one TransactionGroup = one Ctrl+Z, progress bar with cancel = everything undone): per view, the **floor AND ceiling** of each room's type are built where missing, whatever the kind of view (`restatus` finds the other kind's finishes; labels only in views of their kind); skirting (`agent:roomfinish:band:`) and wall finish (`agent:roomfinish:wallfin:`) only where the room has none of that kind yet (`band_points`: a band wall of that kind with its middle inside the room; works for spaces too). A level already built in the batch is searched again before its next view. Existing elements are never changed.
- Tests: offline only (`std_keys`, `auto_assign`: name, word, contains, lift-lobby guess, same spot, memory, deleted room type ignored; `plan_for`). **Not yet run in Revit** (model had unsaved changes): `Cần xác nhận lại`. Time estimate = search time of the reference view × views × 2: `Cần xác nhận lại`.
- Limits: the wall finish leaves door openings free but runs across windows (`Cần xác nhận lại`); spaces' bands made before v1.5 are found by position only from now on.

## Many views at once + name for rules (v1.4, 2026-10-28; window replaced by v1.5)
User request: finish many views at once, on different levels ("like Dàn trang makes callouts on many levels"), with names that can be typed in the tool plus an auto option; aim for usage and stability first.
- **Name for rules** (new column in the room list). Auto: the room name without its trailing number (`rule_name`: "WC 1", "WC-2" → "WC"); spaces: a guess (`guess_names`): a room of a linked model at the space's point, a stair standing in it ("Stair" / "Cầu thang"), or a space within 600 mm of a lift shaft ("Lift lobby" / "Sảnh thang máy"; a guess, `Cần xác nhận lại`). The key ignores accents, signs, spaces and case (`rule_key`). You can type another name: kept by the tool only (config `rule_names_<model>`: rooms by id, spaces by a point on their level), **Revit rooms are never renamed**. Typing a name in a row without a type proposes the type remembered for that name. The filter also searches these names.
- Memory (type and band per name) now uses the name for rules, so spaces get remembered too; memories from before v1.4 (exact room name) still count.
- **Other views** (4th tab): every other plan of the same kind (floor / ceiling, `plan_views`), lowest level first, filter by level / name, ticks remembered per model. The view open in the window is the **reference**. **Check ticked** searches the ticked views (read-only, progress bar with cancel) and shows per view "x label, y build, z band, n not matched" (hover for the unmatched rooms); the counts follow your choices when you come back to the tab.
- Per room of another view (`inputs_for`): 1. the reference room / space **at the same spot** (each one's point inside the other's outline: typical floors), else 2. the reference room with the **same name for rules**, else 3. the type / band **remembered** for that name, else **not matched** (not built, listed in the report). Rooms that already have a finish are labelled unless the matching reference room is unticked.
- **Create** asks first with a time estimate (search time of this view × views × 1.5: `Cần xác nhận lại`), then runs everything in **one TransactionGroup** (`run_many`): one Ctrl+Z undoes all views; Cancel on the progress bar undoes everything. Floors, ceilings and band walls belong to a level: a view whose level was already built in the batch is searched again first, so a room shown in two views gets **one** floor (and a label in each view), and a band is not made twice. A view without its own element keynote copies the first keynote placed in the batch. A view that fails is reported and the others go on.
- The one-view path is unchanged when no other view is ticked.
- Tests: offline (`rule_name`, `rule_key`, `inputs_for`: position / name / memory / unmatched / band already done / typed space name: all as expected). **Not yet tested in Revit** (the model had unsaved changes): `Cần xác nhận lại`.

## What it does, per room in the view
1. Rooms = rooms (and spaces, see above) of the view's level whose outline reaches into the view crop. Unplaced → listed as skipped.
2. **Finish under the room?** Tested at the room point (where the room tag sits) against the finish outline (sketch, holes included; top face as fallback). If the point is in a gap, 7 × 7 points over the whole room are tested; the finish under most of them counts if it covers ≥ 10 % of the room (`MIN_COVER`); the window then shows "on 72 % of the room".
3. **Already labelled?** A tag of that finish in this view whose head (or free leader end) lies in the room → "✓ labelled", left alone. A finish serving only this room with any label in the view also counts.
4. **Label**: leader dot `tag_offset_mm` (paper, default 7) below the room point (kept inside the crop and on the finish), head 8 mm right / 6 mm down; without leader the head sits at the dot.
5. **Build** (no finish, ticked, type + value given): room boundary at the **wall finish face**, holes kept (`Floor.Create` / `Ceiling.Create`), Comments `agent:roomfinish:floor:<roomId>` (same marker as `08_room-finishes`), then the label.

## Keynote labels: why a copy
The Revit API can't set a keynote tag's **Key Source** (read-only), and `IndependentTag.Create` leaves it "None": the label shows blank. So the tool takes a **seed**, an element keynote placed by hand (in this view, or in another view whose element is visible here), copies it into the view and points it at the finish (`AddReferences` / `RemoveReferences`). Key Source stays "Element" and the text is right (FT-01C, CG-02…). No seed in the model → no labels, with a message (place one keynote by hand, or pick a floor / ceiling tag type).

## Window
1. Label type (keynote / floor / ceiling tags, matching "Finishes …" type first), leader on/off (default on: 592 of 732 P5 floor labels have one), offset.
2. "Type for all" + value → **Apply to all rooms without a finish**. The value box is filled with the value **most used for that type in the model** (read, not invented); empty when the type isn't used yet (then the last value you typed for it).
3. Room list: tick, room (number, name, m²), finish now (type + keynote, orange = no keynote), and for rooms without a finish a type list + value. The type is **remembered by room name** (next time every "WC" proposes the same type). All / None / Selected in model (rooms or their finishes), "Only label, don't build anything".
EN / Tiếng Việt switch, remembers its choices (pyRevit config).

## Agent use
```
run_query(engine="cpython", script='exec(open(r"E:\\AI\\.claude\\skills\\revit-tools\\14_hoan-thien-phong\\01_room_finish.py", encoding="utf-8").read(), globals())',
          inputs={"scan_only": true, "view_id": 10759004})            # read-only scan
run_modify(dry_run=true, engine="cpython", script=<same>,
           inputs={"view_id": 10756455, "type": "A_Thạch cao"})         # dry run first
```
Inputs (see `DEFAULTS`): `view_id`, `room_ids`, `create`, `label`, `type_prefix`, `type` / `types {roomId: name}`, `offset_mm` / `offsets {roomId: mm}`, `tag_type`, `leader`, `tag_offset_mm`, `leader_dx_mm`, `leader_dy_mm`, `lang`.

## Tested on P5 (FPT P5_A_L4-L18, 2026-10-26, dry runs, rolled back)
| Test | Result |
|---|---|
| Scan of 380 cropped plan views (1 807 room rows) | median 0.32 s, max 0.58 s per view; no room left as "no finish" once the whole-room search was in |
| `CĂN HỘ P5-04.15 … LÁT SÀN` | 4 rooms already labelled (matches the hand labels), 6 labelled by the tool: FT-01C / FT-01D / FW-01 / FT-01; 2.2–3.3 s |
| `CĂN HỘ P5-04.04 … LÁT SÀN` | 8 labelled, incl. WC 1813 whose sloped split floor (WC1 + 4 WC2 pieces) was first missed (fixed: sketch outline + whole-room search); 3.5 s |
| `CĂN HỘ P5-04.07 … TRẦN` | 6 ceiling labels CG-01 / CG-02; Logia 1765 ceiling built at 2650 mm (most used for `A_Thạch cao`), 3.34 m² before the coverage fix (the room is in fact 72 % covered: now labelled instead) |
| `LOCGIA 1 … P5-04.02` | floor built (Logia type @ 20 mm, model value) + label FT-01B; this kitchen turned out to be under the apartment's wood floor outside the crop → fixed (detection ignores the crop) |
| IronPython (button engine) | same results, Vietnamese messages OK |
| Button harness (window built from `script.py` without showing it, driven from code, IronPython) | floor + ceiling views: right label type preselected, counts right, EN/VI switch, Create → 6 + 6 labels, no failures. Simulated room without a finish: blocked until a type is chosen; picking a type fills the model value (50); Apply to all; typed value kept on language switch; "Only label" disables the type box; a new window proposes the same type for the same room name |

| v1.1 spaces, "Loi thang 1" | before: room list empty (core had no rooms, 1645 leaked) = "nothing happened". After: 4 rooms + lobby + 15 spaces; S06 built (granite @ 50 mm, 17.25 m² = space) + 10 labels; S03 built in CPython (Son Epoxy @ 10, label FP-03) |
| v1.1 apartment views | own room outlines kept (1836 living still "labelled"); corridor appears as a space (87.4 m², FT-01); leaks reported |
| v1.1 bugs fixed | coverage check against every floor of the level (271 885 tests, 8.3 s → 3.3 s); a keynote seed already tagging the target floor made the copy fail ("already tagged"), and a room whose label failed vanished from the report (now listed under "Not done") |

Speed: opening the window = **about 3.3–4 s per view** (two searches, one with linked walls); before v1.1 it was 0.3–0.6 s. Create: about **0.3–0.45 s per room** (one transaction per room inside the group, keynote copy). A 10-room apartment view ≈ 3 s. No noticeable memory cost.

## Limits
- Rooms and finishes from the host model only (walls in links ARE counted to find spaces). Full-height wall finishes are not built; low ones are, as a wall band (v1.3).
- Spaces have no name: they show as S01…; Revit sees no wall between lift shafts in one core block, so they come out as one space.
- A space's number can change when walls change (it is ordered by position each time the window opens).
- One label per room: a corridor floor through 3 rooms gets 3 labels; a room with several finishes (e.g. WC floor + threshold strip) gets the label of the one under the room point (or under most of the room).
- The room `Floor Finish` / `Ceiling Finish` parameters are not read or written (empty in all 1 141 P5 rooms).
- Label positions are a first draft (`tag_offset_mm` 7, leader 8 / 6 mm): `Cần xác nhận lại` after the first real run.
- Types without a keynote (P5: `FA_FF_M40-TL10_Ceramic600x600_MauSang`, `FA_FF_M30-NS20_ĐaBaZan 600x600_MauGhi`) give a blank keynote label; shown in orange and in the report.
