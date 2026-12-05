# 16 — Diện tích căn hộ (apartment Areas found automatically)

> **Version 0.3, 2026-10-29: thông thủy.** Engine only (agent runs). Rules read from the hand plan **DO DT TANG ĐH** plus the user's corrections. The plan is in `02_plan-thong-thuy.md`.
> - Tested with dry runs on FPT P5_A_L4-L18, TẦNG 7 (24 apartments).
> - Kept in the model: v0.1 (scheme `AV_DIEN TICH CAN HO AUTO`) and **v0.3 thông thủy on TẦNG 7** (scheme `AV_DT THONG THUY`).
> - **No button yet:** the window is to be sketched for the user first (`references/03_tool-ui-direction.md` D5).
>
> **Version 0.5, 2026-11-19: button + finishing from Acvn.BDT** (see "v0.5" below). Button **Views → Diện tích căn hộ (beta)** + pulldown **Công cụ diện tích** (Update, Pick-to-fix, Delete, Export). **Not yet run in Revit:** only offline tests (P5 was not open; the only open model's structure link is on drive A:). `Cần xác nhận lại` on the first P5 run.

## v0.5: what came from the colleague's Acvn.BDT (2026-11-19)
Acvn.BDT R0.3.5 (a colleague's pyRevit tab, `Desktop\for AI\Example tool\AcvnBDT.extension`, 14–18/11/2026, tested on FPT P5 T7 and HQV tower B) measures one apartment at a time from the rooms you pick or from the hand Areas, and rewrites the boundary lines of the scheme you are in. User's choices (2026-11-19): bring in its rules too and whatever completes the tool; its WC / glass rules as options, off; reuse its BDT_ shared parameters; port the code into our lib (no dependency on its files).

| From Acvn.BDT | Where | Default |
|---|---|---|
| Area tag **outside** the apartment, straight leader square to the edge (8 mm on paper off the edge, 9 mm into it; never over another Area / tag / stair / lift / shaft; fewest walls under it; apartments with fewest clean spots first). API tricks kept: the tag is made AT the leader end, then the leader switched on, then the head moved out | `lib/av_dien_tich_hoan_thien.py` `TagPlacer`, `place_tag`, `tag_areas` | on (`tag_outside`); tag type = most used on the hand plan, else `M_Area Tag 2` |
| Colour scheme by apartment Name (or Number) with pastel colours + colour legend right of the plan | `ensure_colours`, `ensure_legend` | on (`colours`, `colour_scheme` "AV_DT THONG THUY", `colour_by` "name", `legend`) |
| Schedule STT / TẦNG / MÃ CĂN / TÊN / DIỆN TÍCH (m²) / TỔNG CỘNG, filtered on `BDT_DienTich > 0`, sorted by STT (level, then code with CH2 before CH10) | `ensure_schedule`, `number_stt` | on (`schedule`, name `BẢNG THỐNG KÊ DIỆN TÍCH THÔNG THỦY`); an existing schedule of that name is kept as is |
| Shared parameters `BDT_DienTich` (Area), `BDT_GhiChu` (Text), `BDT_STT` (Integer), **same GUIDs** (`6f1b8a52-…a11/12/13`); bound to Areas through a temporary file in the Windows temp folder, the user's own shared parameter file is set back | `ensure_params`, `set_values` | on (`bdt_params`) |
| **WC from the raw wall face − 25 mm** (BDT CAD QC-03): WC = name WC / Vệ sinh / Toilet or a toilet / shower … fixture inside (host + links); its piece = the room at the core boundary shrunk 25 mm, instead of its floors | engine `wc_rooms`, `apartment_pieces(wc=…)` | **off** (`wc_raw`, `wc_raw_mm` 25) |
| **Curtain walls from the inner mullion face** (QC-12): rooms end on the curtain wall's location line; room × a 400 mm strip from the mullion face is added | engine `glass_bands`, `_mullion_depths` | **off** (`glass_mullion`, `glass_depth_mm` 400) |
| **Update** (Cập nhật): redraw the tool's plan of a level with the settings stored on it (`read_mark` → `inputs`); every boundary line of that plan deleted and redrawn; old Areas matched by code (Comments), else Number, else position, and kept (number, tag, edits), moved inside their outline when needed; new apartments get an Area + tag; unmatched Areas kept and listed | engine `run(update=True)`, `tool_plan`, `_match_area` | button |
| **Pick-to-fix** (Sửa căn): click the spaces of one apartment (orange highlight in a rolled-back TransactionGroup, Acvn.BDT `ToSang`); stored on the plan as `overrides` (points, mm), later picks win, Update keeps them; "remove all fixes" too | engine `apply_overrides`, `space_at`, `spaces`; `Highlighter` | button |
| **Delete** (Xoá căn): Area + its tag + its own boundary lines (lines shared with another Area stay; loose bits inside go), STT renumbered | `delete_apartments` | button |
| **Export** (Xuất bảng): CSV (UTF-8 BOM, the Windows list separator and decimal sign) of this level or the project, total row | button `XuatBang` + `table_rows` | button |

**Not taken from Acvn.BDT** (on purpose): rewriting the boundary lines of the scheme you are in (ours never touches hand plans); its room-boundary outline (ours follows the finish floors, which match DO DT 98 %); its per-file settings in Project Information (ours keeps the settings on the plan it made); the "raw face − 15 mm" mode (not asked).

**Offline tests (2026-11-19, CPython, no Revit):** overrides (pick 2 of 3 spaces → old apartment keeps 1, later pick wins), wall click finds no space, WC inset 2000 × 1500 → 1950 × 1450, CH2 before CH10, stored inputs skip level / overrides, outline-with-hole test, tag placer (neighbour above → tag below, 0.8 m off the edge at 1:100, leader 0.9 m in; a second tag doesn't overlap the first). **Still to test in Revit (P5 TẦNG 7, dry runs):** build + finishing (tags with leaders, colour scheme: an area scheme copied from Rentable may have no colour scheme to copy → note; legend; schedule; BDT_ binding), Update on the kept v0.3 plan (id 12470194, no stored inputs → defaults), Pick-to-fix highlight, Delete, Export, both Acvn.BDT rules on.

**Logic:** one shared module, `../11_pyrevit/AV_Tools.extension/lib/av_dien_tich_can_ho.py` (Python 2/3; uses the solid helpers of `av_keyplan.py`). `01_dien_tich_can_ho.py` here is the agent entry point (pyRevit agent, CPython).

**Modifies the model** unless `preview_only` is True. It adds:
- one new area plan `MẶT BẰNG DIỆN TÍCH THÔNG THỦY CĂN HỘ <LEVEL>`;
- boundary lines, Areas and tags in it;
- the first time only, a new area scheme `AV_DT THONG THUY` (a copy of Rentable). One scheme per kind of area: the user uses 3, and thông thủy comes first.

Everything happens in one TransactionGroup "AV Dien tich can ho" (one Ctrl+Z). It never changes existing views, rooms, floors, areas, schemes or walls, and never deletes anything.

## Linked models (v0.4, 2026-10-31)
- **Names** of spaces: the room of a link at the space's point (`linked_room_name`).
- **Doors of links** (`_linked_doors`): their own From / To rooms belong to the link, so the two sides are found among the open model's spaces, 300 mm past each wall face, 1 m above the level. Ids `link id:door id`.
- **Thin walls and Room Separation Lines of links** count (`_seg_element`); **FA_FF finish floors of links** (`_finish_floors_of`, moved into the open model's coordinates).
- Fixed on the way: `FloorType.Name` / `WallType.Name` throw in IronPython (button engine), so every finish floor was skipped there (`_tname` reads the type name parameter).
- Speed: `floor_rooms` checks room boxes first; `door_sill` once per floor (`_sill`). Without this the P4 preview timed out (> 500 s).
- P4 TẦNG 3: 748 spaces, 559 linked doors (549 with a space on both sides), 1 509 linked finish floors (5 951 m²). **P4's entrance door is not the P5 one**: no door matches `khoa thong minh` / `DW05`. As a trial, `entry_type = ["dw04"]` (DW04_1000X2200, 27 of them open onto the three biggest spaces): **76 apartments**, 8 corridors, e.g. 01 = 83.18 m² (rooms 83.06 m²); some outlines in 2–3 pieces. **User 2026-10-31: P4's entrance is DW04** → `entry_fallbacks` (DEFAULTS): tried only when no door of the level matches `entry_family` / `entry_type`, so P5 is unchanged; the report notes "used the P4 entrance (dw04)". Default preview on P4 TẦNG 3: 76 apartments, 8 corridors, 280 s; **one or more apartments came out at 0 m² (outline failed), fixed the same day**, see below.
- **Outline fixes (2026-10-31, P4 TẦNG 3):** before: apartment 68 failed (0 m²) and 24 of 76 came out in 2–3 pieces (Area only in the largest). Causes and fixes:
  - a room outline crossing itself (68: a 15 mm sliver where it meets a linked wall; Revit refused the apartment) → `untangle()` cuts the loop at the crossing, bigger part kept;
  - concrete walls of the structure link between bedrooms and the living room are left out as structure and split the apartment → the door link used for logias now also goes through **any inside door** (`bridge_all_doors`, 100 mm wide), only where it joins pieces;
  - a logia ending 30 mm short of the wall was not reached by its door link → the link reaches **60 mm** into each room (`bridge_into_mm`, was 5);
  - one finish floor element with two separate regions (this logia + the neighbour's) → regions touching no room of the apartment are dropped (`_floor_in`).
  - After: **76 of 76 in one piece**, none failed, 43.64–120.66 m², every apartment within 3 m² of its rooms; 326 s. **Not re-checked on P5** (the same rules apply there): `Cần xác nhận lại` on the next P5 run. Full preview 345 s (outlines of 76 apartments): slow.
- Tested 2026-10-31 on FPT P4_A_Site_detached (the open model is only the site; every floor, apartment and structure model is a link, 26 link instances), TẦNG 3, dry runs / previews only, IronPython (button engine). A linked level counts as the open model's level when within **300 mm** in height (`LINK_LEVEL_TOL_MM`, `Cần xác nhận lại`).

## Why
Callout căn hộ, Keyplan and Dàn trang read the apartment outline from hand-drawn Areas. This tool draws those Areas from the model, so nobody has to trace them.

## What DO DT TANG ĐH showed (read-only, 2026-10-29)
- **98 % on finish floors:** the hand boundary lies on edges of the `FA_FF_…` finish floors (wood, `…_Logia`, `…_Logia 2`, WC ceramic, `…Logia - ranh`). The rest is on link column faces and the structural slab edge.
- **Hand = floors + partitions:** hand Area − its floors = 0.70 … 3.21 m² per apartment, which is the internal partitions.
- **Offsets explained:** the logia floor stops 130 mm before the glazing, and floors stop at the cladding. That is the "+130 / +300 / +350 mm" seen against the walls.
- **On the plan:**
  - 27 `AV_Ki hieu hkt` technical-box markers with a legend (Trục kỹ thuật điện / nước / tăng áp / hút khói / bù khí / hút mùi, Đệm rác, P. Rác, P. Đệm);
  - 35 `AV_Dim 1mm-check` shaft dimensions and grid dimensions;
  - 78 dashed lines;
  - `M_Area Tag 2` tags.

## Thông thủy rules (user 2026-10-29)
Finish face to finish face of the walls that bound the apartment.

| Item | Rule |
|---|---|
| Source | the apartment's **finish floors** (`FA_FF` types) **+ its rooms**. Rooms fill where there is no floor (e.g. under kitchen cabinets); next to glazing / cladding (walls < 60 mm, not `WA_F…` tile walls) the **floor edge wins** (room minus a 400 mm band there) |
| Internal partitions between rooms | count (filled in, up to 300 mm thick) |
| Bounding walls (façade, corridor, neighbour) | line on the inside finish face |
| Wall between a **logia** and an indoor room | **left out** (building's outer wall, user's correction on .03, overrules DO DT). Each side is measured to its own face. Glazing under 90 mm stays in |
| Door sills (granite floors in a door opening) | count only between two indoor rooms of the apartment. **Not** at the entrance door, **not** at a logia door |
| Technical boxes | slab openings (Shaft Openings) **with their enclosure walls** left out, cut back to the room faces. A slab opening with the finish floor laid over it is not a technical box |
| Structural elements | columns and structural walls left out (+ 50 mm finish, cut back to the room faces) |
| Logia cut off by its wall | joined back through one door with a 100 mm link, only when needed |

**Logia:**
- A space with finish floors: decided by its **floor type** (`Logia` in the name). P5 room names are unreliable: .06's 25 m² living area is named "Logia", and there is a 73 m² "WC".
- A space without floors: decided by its room name (Logia / Lô gia / Ban công / Balcony).

## How it works
1. **Spaces** (rolled back):
   - link types are made Room Bounding;
   - the level's **room computation height is raised to 100 mm** (P5 TẦNG 7 has 0 mm, so walls set 35–50 mm up didn't bound rooms and a WC leaked into the corridor; 1200 mm split rooms at low walls, tested);
   - `NewRooms2` fills empty spaces.
2. **Apartments** by doors (`group()`):
   - corridor = a space with ≥ 2 entrance doors (P5: `khoa thong minh` family, `DW05` type);
   - follow doors and Room Separation Lines, never into a corridor or a space with its own exit.
3. **Pieces:**
   - the floors whose sample point is in the apartment's rooms;
   - the rooms (minus thin-wall bands);
   - the sills between indoor rooms.
4. **Outline:**
   - pieces grown by 150 mm, joined, shrunk back (square corners);
   - cutters (logia walls, shafts, structure), each minus the pieces and cleaned of thin stubs;
   - logia links if needed.
   - Robustness: 5 mm snap when a join fails, bigger gap for thick walls, split bottom faces merged edge by edge.
5. **Codes:** Name / Comments copied from the hand Area at the same spot (`copy_from` "auto"). A repeated Number ("CH") becomes the code tail (`P5-(04-18).03` → `03`). Otherwise 01, 02 … in reading order. The user's naming rule is `[Chờ bổ sung]`.
6. **Build:**
   - new area plan with the hand plan's view template;
   - boundary lines squared to the axes within 0.5°;
   - one Area per apartment;
   - area tag (room texts optional, default off).
   - Stops if the level already has Areas in the scheme.

## Inputs (`inputs` dict, see `DEFAULTS` in the lib)
| Key | Default | Notes |
|---|---|---|
| `level` | active view's level | name or id |
| `preview_only` | False | True = read only, report + outlines |
| `source` | `floors` | `rooms` = v0.2 room-only method |
| `floor_prefix` | `FA_FF` | finish floor types |
| `scheme` / `scheme_from` | `AV_DT THONG THUY` / `Rentable` | |
| `copy_from` | `auto` | area plan name to copy codes from, or "" |
| `area_tags`, `room_labels`, `room_lines` | True, False, False | |
| `calc_height_mm` | 100 | room computation height while finding spaces |
| `thin_band_mm` | 400 | how deep the floor edge wins next to glazing / cladding |
| `gap_mm` | 150 | partitions up to 300 mm count |
| `logia_walls_out`, `logia_thin_mm`, `logia_names` | True, 45, Logia… | |
| `cut_shafts`, `shaft_wall_mm`, `shaft_open_mm` | True, 250, 110 | |
| `cut_structs`, `struct_finish_mm`, `struct_open_mm` | True, 50, 30 | |
| `bridge_mm` | 100 | logia link width |
| `entry_family`, `entry_type`, `corridor_min_entries` | P5 words, 2 | |
| `debug_geo` | False | outlines, hand outlines and leftover spaces in the report |

## Test log (FPT P5_A_L4-L18, TẦNG 7)
| Run | Result |
|---|---|
| v0.1 door-grouping test | 24 apartments, one entrance each, none leaking into a neighbour (separation-line + own-exit rules: 4 → 24 matched) |
| v0.1 previews / builds | Micro-edges, shrink on the joined solid, merged split faces, shafts with walls, 5 mm snap. Areas belong to level + scheme → own scheme. **Kept** (user OK in Revit): scheme `AV_DIEN TICH CAN HO AUTO`, plan `MẶT BẰNG DIỆN TÍCH CĂN HỘ TẦNG 7` (id 12457955), 1906.20 m² vs hand 1901.65 |
| v0.2 (user correction on .03) | Logia walls left out, clean shaft cut, columns out, logia links. .19: kitchen called a logia; folding door without a point → link between facing room faces |
| v0.3 read of DO DT | Floors rule found (see above) |
| v0.3 previews | Wood floor under several rooms → coverage by room point; corridor leak into the .23 / .11 WCs → computation height 100 mm (1200 failed); kitchen strip without floor → rooms fill gaps, floor wins only at thin walls; .06 living "Logia" → floors decide; shafts under a floor kept. **24 / 24 one piece; every apartment 0.12–1.20 m² below DO DT** (= the logia walls DO DT counts); holes match DO DT's except .20 (0.40 m²) and .17 (0.10 m²) |
| v0.3 build dry run | 24 Areas enclosed, 1293 boundary lines, 24 tags, **no warnings**, total 1888.12 m², **25.7 s** (scan 5.4, outlines 13.3). Rolled back |
| **v0.3 kept** (user "Yes, create it", approved in Revit) | New scheme `AV_DT THONG THUY` + plan `MẶT BẰNG DIỆN TÍCH THÔNG THỦY CĂN HỘ TẦNG 7` (id 12470194, template `Layout Concept`, 1:200). 24 Areas enclosed, 1888.11 m² vs DO DT 1901.65 m² (−13.54 m² = the logia walls). DO DT / hand plans unchanged. No warnings, 27.3 s. One undo step "Agent: Dien tich thong thuy TANG 7" |

## Agent notes
- **Door rooms:** CPython `d.get_FromRoom(phase)` (`d.FromRoom[phase]` picked a wrong overload).
- **Door point:** some doors have no Location point (box centre instead).
- **Door width:** on the TYPE in P5 (the instance value is 0).
- **Warnings:** `IFailuresPreprocessor` is IronPython-only in these libs; agent dry runs list the warnings.
- **Bounding-box filters** catch huge detail items / groups: check the element type before trusting a hit.

## Still to do
- Window sketch, then the button; IronPython run.
- Naming rule from the user.
- The other 2 area types.
- The .20 / .17 extra holes (what are they).
- A second floor / project to check the P5-specific door words.
