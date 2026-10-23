# Convex mirrors (gương cầu lồi): what is learned so far

> **Moved to its own skill (2026-10-14):** `E:\AI\.claude\skills\guong-cau-loi-placing\SKILL.md` is now the **master copy** of
> the mirror rules and workflow. Tools are in `tools/gcl/`. This file keeps the training history: add new rules to the skill first.

Status: **in training**. Rules the user approved are in "Placement rules (Confirmed)". The rest is **Observed** in one sample drawing.
Mark rules **Confirmed** (with the date) only after the user agrees.

## Placement rules (Confirmed 2026-10-14)
M1. **Every junction gets mirrors** (T-junctions and crossroads; corners follow M7). Don't skip junctions: the user
    deletes the ones not needed (Confirmed 2026-10-14). Start from **two per junction**, then use M2 and M8 to drop the
    one that adds nothing. **If unsure, keep both**: deleting is easier for the user than adding.
M2. **Main path first** (Confirmed 2026-10-14, refined after the CT1 H2 review). Find the **main path** through the
    basement: on CT1 H2 the user drew it as the central spine, running from the top outer aisle straight down to the
    bottom outer aisle. Prioritise mirrors **on the main path** that let vehicles **see the other paths** joining it.
    At junctions along or next to the main path, one well-placed mirror is often enough: the user cut 6 of the
    pairs on CT1 H2 down to one. If you can't tell which path is the main one, **ask the user to draw it** (a red
    arrow on the preview works) before placing anything.
M3. **Mount on columns where possible.** If there is no column in the right spot, use the place with **the least
    clutter**, and try **not to place a mirror on top of a parking bay**.
M4. **Ramps get mirrors at the ramp entrance, facing the cars leaving the ramp**, unless a mirror behind the
    entrance (e.g. at the junction the ramp aisle runs into) already shows the vehicles heading towards the ramp.
    On CT1 H2 all 4 ramp-mouth mirrors were deleted for this reason, because J3 and J4 already cover it (Confirmed 2026-10-14).
M5. **Layer `A-Symbol`** (one of the 13 office layers), same as the sample drawing.
M6. **Group all mirrors into one block when done** (Confirmed 2026-10-14). After placing, select every mirror
    insert and make it one block named **`guong cau loi`** (base point 0,0, so positions don't move), inserted once at
    0,0 on layer `A-Symbol`. The mirrors inside stay on `A-Symbol`. **A drawing with several basement levels gets
    one container per level: `guong cau loi b1`, `guong cau loi b2`, … (lower case `b` + level number, Confirmed
    2026-10-14).** A single-level drawing uses `guong cau loi`. Never redefine an existing container: if the name exists, ask. Reason: easier to control (move,
    hide, freeze, delete all mirrors at once).
M7. **Sharp corners get one mirror** (Confirmed 2026-10-14). Where the aisle turns a corner of **90° or sharper**,
    put **one** mirror on the **outer corner**, facing into the bend along its bisector, so drivers see the path coming
    up. Obtuse or chamfered corners (e.g. 135°) get none. On CT1 H2: top-left (−138.5, −175.1) m at 45° and top-right
    (−51.8, −175.1) m at 315°, each about 0.9 m in from the outer edge corner on the diagonal. The bottom corners
    (chamfered, about 93° to 135°) got none.
M8. **No duplicate coverage** (from M4 and the CT1 H2 review). Don't add a mirror whose view is already shown by
    another mirror close by. Mirrors between two junctions that are close together (CT1 H2: J5 and J7, about 11 m apart)
    are the first ones to drop.
M9. **The single mirror block is named `GCL`** (Confirmed 2026-10-14). Every mirror is an insert of block **`GCL`**
    (gương cầu lồi), never the imported name `A$C74BD2207`. New drawings: define it with `-INSERT GCL=<module>/tools/mirror_sym.dwg`.
    Drawings that already have `A$C74BD2207`: `-RENAME _B A$C74BD2207 GCL` (only if `GCL` doesn't exist yet).
    Container block stays `guong cau loi` (M6).
M10. **A mirror must look down an aisle, not at a wall** (Confirmed 2026-10-14, CT5 J10). Where the arms of a junction
    are **staggered** (offset, not in one straight line), the standard corner positions mostly reflect walls and do
    nothing, so leave them out. Check each mirror's two reflected sight lines: each should run along an open aisle
    for a useful distance. If neither does, drop the mirror or find a spot where they do. If no spot works, leave the
    junction without mirrors and mention it to the user.
M11. **Weight by traffic** (Confirmed 2026-10-14, CT5 J6/J7). A mirror whose view points at a **dead end or a
    low-traffic arm** is dropped. Junctions that are **major traffic hubs** (where main paths meet, ramp traffic) keep
    both mirrors (CT5: J12 kept both, J8 and J15 kept both). Junctions where one arm is a dead end get 1 mirror,
    serving the main-path arms.
M12. **As close to the road as possible** (Confirmed 2026-10-14, CT5 J3a). Mirrors sit right at the aisle edge.
    A mirror pulled back into a bay row or behind a column line is in a "disadvantaged spot". Snap to a column only
    if it keeps the mirror at the aisle edge (≤ 1 m back, Confirmed 2026-10-14). Otherwise stay on the edge (overrides M3).
M15. **Side paths joining the main route get a mirror, even if the user didn't mark them** (Confirmed 2026-10-14,
    254HQV B3–B5). Before placing, look over the plan for every aisle that meets the marked main route at about a right
    angle (perpendicular). Give each meeting point **one** mirror on the main route, facing the side path, so the side
    path's drivers can see the main route. The user only notices these once the plan is open, so find them yourself.
M16. **No mirror where it adds no vision** (Confirmed 2026-10-14, 254HQV B1). Wide open hubs and straight ramp
    run-ins, where drivers already see everything, get no mirror (B1 hub at ramp D, and ramp C: all 4 deleted, "not
    doing anything"). Together with M10, ask before placing: does this mirror show a driver something they can't see?
M17. **A path passing under (or over) a ramp is not a junction** (Confirmed 2026-10-14, 254HQV B5). Where an aisle runs
    underneath a ramp, the two don't meet, so no mirrors there. Only the ramp's real entrance counts (M4).
M13. **Motorbike paths get mirrors too** (Confirmed 2026-10-14, 254HQV B2). Treat a motorbike path the user marks
    like a car main path (corners, junctions, rules M1–M12).
M14. **How the user marks main paths** (254HQV, 2026-10-14): red = two-way car path; blue = path going down to the
    next basement; green = path going up to ground; black = motorbike path. All of these are main paths. A level can
    be **split into separate halves with no path between them** (254HQV B3–B5): treat each half on its own.
    The user may send the level pictures in any order, so check each picture's title or layout before reading it.
    Dead-end aisles get **1 mirror**. Which side is the user's judgement ("just a feeling"): default to the side that
    shows the driver leaving the dead end the oncoming main traffic, and expect the user to adjust.

### CT1 H2 review (2026-10-14): what the user kept
- **Kept both** at the outer-wall T-junctions: J1 (top, where the main path starts), J9 (bottom, where it ends), J10, J4.
- **Cut to one**: J2 (kept the south one), J3 (kept NW), J5 (kept north), J6 (kept north), J7 (kept south), J8 (kept east).
  The user's reason is M2. The exact choice per junction isn't a fixed geometric rule yet, so check it in the next
  test: `Cần xác nhận lại`.
- **Deleted** all 4 ramp-mouth mirrors (M4). **Added** 2 corner mirrors (M7). Picture: `05_ct1-h2-user-changes.png`.

### 254HQV review (2026-10-14): user kept 56, changed 33 (pictures `09_hqv-test/11_…15_`)
- **Corners kept**, but often nudged 1–3 m **further into the outer corner** (B4/B5 E2, E3, E6, E8; B2 M3). Corner
  mirrors belong right at the corner tip, not 0.3 m back on a chamfer (Observed).
- **B4-W3 deleted**: the "square" corner in the user's sketch is really a diagonal (obtuse) bend, so it gets no mirror (M7).
  Trust the drawing geometry, not the sketch.
- **Inner-lane T (B3/B4 W5)**: kept 1 of 2 (W5a, west side) (M11).
- **Added on B3, B4, B5**: one mirror under the Tower A island at about (−25.5, −31.6), facing south; one on the diagonal ring
  at about (−10.5, −48); one or two near (2.8, −26…−35) where the ring meets the north path. Reason: a side path perpendicular
  to the main route that wasn't marked (M15).
- **Deleted**: B1 hub W3 (both) and the B1 G3 pair: "not doing anything" (M16). B5 W1 pair: the left aisle runs under the
  ramp, not a ramp entrance (M17). B1 G1b, B2 E1a, B3 E1b/E9: one of a pair dropped (M11/M16).
  B2 E3: pair cut to 1 corner mirror. That corner is cars only: the motorbike route doesn't pass through it, so it is
  a plain corner (M7, 1 mirror). I had misread the motorbike path as joining there (Confirmed 2026-10-14).
  Lesson: only count a path at a junction if it really passes through that point. Check each path's actual route.

### What a "main path" is (user, CT5 H2, 2026-10-14)
- The user draws the main path as **arrows with a travel direction**. On CT5 it was a whole circulation network, not
  one spine: the outer loop (top aisle west → west aisle south → bottom aisle east → ramp → up the ramp aisle), the
  middle aisle (south), the middle cross aisle (east) and the right aisle (north). Only dead-end fingers and notches
  were left off. Picture: `06_ct5-h2-junctions-main-path.png` (user's blue arrows are in the chat history only).
- **The path from the ramp is always a main path**, because the traffic comes from there (Confirmed).
- Workflow: show a numbered junction map with a guessed main path in red, and let the user correct it with arrows.

### Placement method used on CT5 H2 (tool `tools/examples/ct5_h2_place.py`), waiting for the user's review
- **T-junctions**: T pair (far side, ±3 m, facing back to the stem). Positions found by casting a ray to the aisle edges (`A-line2`).
- **Crossroads**: pair on opposite corners. The **key corner** = the sum of the main-path travel directions arriving
  there (e.g. traffic going east and north → NE corner, facing SW). That corner sits ahead of both main approaches.
- **Dead-end fingers / notches**: T pair as well (M1 "if unsure keep both"). The user hasn't said yet whether they need mirrors: `Cần xác nhận lại`.
- **Corners (M7)**: diagonal ray from inside the bend to the outer edge, mirror 0.3 m back from the hit point, facing into the bend.
  Small chamfers (about 3 m) count as a 90° corner (`Cần xác nhận lại`).
- **Columns (M3)**: snap only if the column is within **2 m** of the aisle-edge point. At 3–3.5 m the mirror ends up
  behind parked cars.
- **Ramp**: no separate mirrors, because the corner mirror where the ramp aisle turns already shows cars leaving the ramp (M4/M8).

### CT5 H2 review (2026-10-14): user kept 18 of 28, deleted 10, added/moved none
- **Corners C1, C13, C14, C16 all kept**, so small chamfers (about 3 m) count as 90° corners (M7) and no ramp mirrors were needed (Observed).
- **Dead-end fingers / notches**: each kept **one** of the pair (J2, J4, J5: the west one; J9: the north one; J11:
  the west one). So dead ends get **1 mirror**. Which side: user's feeling, no fixed rule (M12 note).
- **Crossroads**: J6 kept only the key corner (NW), because J6b pointed at the dead-end finger (M11). J12 kept both
  (a hub). J10 lost both: the arms are staggered, so the mirrors looked at walls (M10).
- **T-junctions**: J8 and J15 kept both. J3a was deleted for sitting in a disadvantaged spot, pulled back off the road (M12).
  J7b was deleted for pointing at a low-traffic / dead-end arm (M11).
- Picture: `08_ct5-h2-user-changes.png`.

Starting layout for each pair (Observed geometry, see "Where they go"):
- **T-junction:** both mirrors on the far side of the through aisle, opposite the side aisle, about ±3 m from its
  centreline, facing diagonally back towards it.
- **Crossroads:** two diagonally opposite corners, each facing the junction centre, about 4–6 m from it. Choose the
  diagonal with M2.
- **Corner (bend):** one mirror on the outer corner, only if the corner is 90° or sharper (M7).
- Rotation always diagonal (45/135/225/315°), block scale 0.7. Then move each mirror onto a column (M3).
- **Crossroads where one arm is the ramp aisle** (used in the CT1 H2 test): main route = traffic from the ramp, so the
  pair goes like a T for that route: on the two corners **across from the ramp aisle**, facing back towards it.
- Small column (≤ 1 m): mount on the column **corner that points the way the mirror faces**. Long wall: nearest point.

## How to place them in a DWG (tested 2026-10-14, CT1 H2)
1. Work on a **copy** in the scratchpad. Dump geometry with the GEODUMP LISP (recursive, world coordinates) and
   render it (`tools/mirror_plot.py`) to read aisle centrelines, islands, columns, bays and the ramp.
   On CT1 the aisle block `giao thong…` has centrelines on `A-Line` and island / perimeter edges on `A-line2`
   (half aisle width 2750 mm); columns are `S-Wall` polylines in `CT1_Luoi cot…`; bays are in `xep xe…`.
2. List the junctions by hand from the centrelines, then compute positions with a script like
   `tools/examples/ct1_h2_place.py` (T rule, snap to columns within 3.5 m, slide off bays). Write `marks.csv`.
3. Show the preview PNG, then build: `tools/mirror_build_scr.py` writes a core-console script that
   inserts block `GCL` (M9; defined as `GCL=mirror_sym.dwg`, the symbol WBLOCKed from the CT2-3 sample, if the drawing
   lacks it), scale 0.7, layer `A-Symbol`, then `-BLOCK guong cau loi` at 0,0 + `-INSERT` at 0,0 (M6), then `SAVEAS`
   to a new file. Never save over the user's drawing.
4. **Core-console scripts must use LF line endings only.** CR+LF counts as two Enters and repeats the last command
   (the script hangs on `FILEDIA`).
5. Verify the saved file: count of mirrors inside the block, container layer, layer count unchanged.

### Heavy multi-level drawings (learned on `254HQV-Mat bang ham chung.dwg`, 5 levels, 2026-10-14)
- Levels can sit side by side in one model space. On 254HQV: B1–B5 at X offsets 0 / 189 / 378 / 567 / 756 m. Find the
  offsets from the per-level blocks (e.g. `MBCV Tang ham N`, `xf-luoi truc Ham` inserts).
- GEODUMP: stream polyline points with `princ` (no long `strcat`), and **limit block depth to 3**. Thousands of nested
  car blocks otherwise take more than 10 minutes. Run it in the background and wait for the real "FINISHED" output line,
  not the echoed source text.
- **Existing direction arrows (`1C` / `RE`) show the car traffic.** Dump them separately with rotation. Travel
  direction = rotation + 180° (x-scale +1) or = rotation (x-scale −1). Turn arrows (`RE`) sit about 8 m before a junction.
- Where a zone has no arrows (and often no bays drawn), its main path is unknown, so **ask the user to draw it**
  (M2). Send one clean plan per level with the existing arrows drawn on it (`09_hqv-test/`).
- An automatic aisle tracer (flood fill from arrows + thinning, `tools/examples/hqv_net.py`) is a useful picture but
  too noisy to pick junctions by itself: parking strips and ramp hatches create false branches. Choose junctions by
  hand from close-ups, then compute positions by script.

Source: `CT2-3 - Chi tiet son ke vach.dwg` (Berjaya – Handico 12), analysed 2026-10-13 on a read-only copy.
- Hầm 2 and Hầm 3 use the same container block `guong cau loi` (26 mirrors each, identical layout).
- Hầm 1 has 4 loose mirror inserts in model space (not analysed yet).
- Positions: `tools/examples/01_ct23-mirrors.csv`. Preview of Hầm 2: `02_ct23-ham2-mirrors.png`
  (magenta dot = mirror, arrow = facing direction).

## The symbol (Observed)
| Item | Value |
|---|---|
| Block | **`GCL`** from 2026-10-14 (M9). Called `A$C74BD2207` in the CT2-3 sample. Sits inside container `guong cau loi` |
| Layer | `A-Symbol` (insert); block contents on layer `0` |
| Scale | **0.7** (x is ±0.7: mirrored copies are used) |
| Insertion point | mounting point on the wall / column corner |
| Facing | the dome and sight rays point to local **−Y**. Facing direction = (sin θ, −cos θ) for rotation θ |
| Rotation | **always diagonal: 45°, 135°, 225° or 315°**. Never along an aisle |
| Size | dome about 1090 mm radius in the block, so about 760 mm at scale 0.7 |

## Where they go (Observed on Hầm 2, 26 mirrors)
| Situation | Count | What the drawing does |
|---|---|---|
| **A. T-junction on the perimeter aisle** (a side aisle meets the outer aisle along the wall) | 12 (6 pairs) | **A pair** on the far side of the through aisle, opposite the stem: one each side of the stem axis, about **±3 m** from it (measured 2.9–3.6 m). Both face diagonally back toward the stem mouth. Mounted on the bay-end / column line. |
| **B. Crossroads between islands** | 8 (4 pairs) | **A pair on two diagonally opposite island corners**, mounted on the column at the corner, each facing the junction centre. About 4–6 m from the centre. On Hầm 2 the pairs are always NW + SE (or NE + SW at the 220 k crossing). |
| **C. Single mirror** | 6 | Numbered C1–C6 in `03_ct23-ham2-single-mirrors.png`. C1, C2, C6 are on island corners at T-junctions, C3 and C5 are on the perimeter wall where a side aisle meets it, and C4 is at the bottom-left outer corner. The user couldn't give a rule for single mirrors, so new plans get **two** (M1). |

Not every junction in the sample has mirrors (e.g. the crossing near −56 m, 163 m). For new plans, M1 applies: two everywhere, and the user removes extras.

## Open questions for the user
Answered 2026-10-14: M1–M5.
1. Ramp entrance: two mirrors assumed (M4): `Cần xác nhận lại`.
2. Mirrors at bends (corner with no side aisle): placement not seen in the sample: `Cần xác nhận lại`.
3. Mounting height / mirror diameter for the legend or notes: `[Chờ bổ sung]`.

## Changelog
| Date | Change |
|---|---|
| 2026-10-13 | Created from the CT2-3 sample drawing: symbol, placement groups A–C (Observed), open questions. |
| 2026-10-14 | User answers: rules M1–M4 Confirmed (main routes only, main route decides, columns / least clutter / not on bays, ramp entrances). Group C pictured as `03_ct23-ham2-single-mirrors.png`. |
| 2026-10-14 | 254HQV review: 56 kept, 33 changes. New M15 (find unmarked perpendicular side paths yourself, 1 mirror each), M16 (no mirror where it adds no vision), M17 (path under a ramp is not a junction). Corner mirrors go right at the corner tip. |
| 2026-10-14 | Major test `254HQV-Mat bang ham chung.dwg` (5 levels): the user drew the main paths, 60 mirrors placed (B1 11, B2 11, B3 16, B4 12, B5 10), one container per level `guong cau loi b1`…`b5` (M6). New M13 (motorbike paths) and M14 (colour legend, split levels). Heavy-file notes added. Previews in `09_hqv-test/`, positions `tools/examples/04_hqv-b1-b5-mirrors.csv`. Waiting for user review. |
| 2026-10-14 | User's reasons for the CT5 deletions: new M10 (sight line down an aisle, skip staggered junctions), M11 (weight by traffic, drop views into dead ends, hubs keep both), M12 (as close to the road as possible, overrides M3 column snap). Dead-end side = user's feeling. |
| 2026-10-14 | CT5 H2 review: 18 of 28 kept, findings in "CT5 H2 review". New M9: mirror block named `GCL`. Renamed in the user's `CT5 Ham 2 test - guong cau loi.dwg` (backup in `for AI\_backup\`). Build script, GEODUMP and ARROWDUMP updated for `GCL`. |
| 2026-10-14 | Second DWG test, `CT5 Ham 2 test.dwg`: the user drew the main path. 28 mirrors (7 T/crossroads pairs, 5 finger pairs, 4 corners), grouped into `guong cau loi`. Added "what a main path is", the key-corner method and the 2 m column snap. Preview `07_ct5-h2-mirror-test.png`, positions `tools/examples/03_ct5-h2-mirrors.csv`. Waiting for user review. |
| 2026-10-14 | User review of the CT1 H2 test (14 kept, 10 deleted, 2 added). M2 refined to "main path first, mirrors help it see other paths", M4: skip ramp mirrors when mirrors behind already cover the ramp. New M7 (one mirror at corners of 90° or sharper) and M8 (no duplicate coverage). |
| 2026-10-14 | First DWG test, `H2 CT1 test.dwg`: 24 mirrors (10 junctions × 2 + 2 ramp mouths × 2), grouped into block `guong cau loi`. Rule M6 added. Preview `04_ct1-h2-mirror-test.png`, positions `tools/examples/02_ct1-h2-mirrors.csv`. Waiting for user review. |
| 2026-10-14 | M1 changed to "two mirrors at every junction, user deletes extras". M4: ramp mirrors face the cars leaving the ramp. M5: layer `A-Symbol` Confirmed. Added starting layout per junction type. |
