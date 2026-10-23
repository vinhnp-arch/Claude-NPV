# 07 — Parking markings (sơn kẻ vạch hầm): what is learned so far

> **Arrows moved to their own skill (2026-10-13).** For arrow position and type, use the standalone skill
> **`parking-arrows`** (`E:\AI\.claude\skills\parking-arrows\SKILL.md`). That is now the **master copy** of the arrow
> rules and tools (it also outputs mm coordinates and block rotations). This module keeps the sample-drawing analysis
> and the training history. Add new arrow rules in `parking-arrows`, not here.

Status: **in training**, built up step by step with the user. Only rules the user confirmed are marked
**Confirmed**. Values measured from the sample drawing are marked **Observed**: they describe that one
drawing and are not a written company standard.

Sample drawing: `CT2-3 - Chi tiet son ke vach.dwg` (Berjaya – Handico 12, Hầm 1–3), received 2026-10-13.
Detail and legend sheet: `Xref - Chi tiet son ke vach ham.dwg`.

## How another session uses this module
Use it when the user wants parking markings (sơn kẻ vạch hầm, parking arrows, mũi tên chỉ hướng) on a basement plan.
It sits inside the `architecture-cad` skill, so the office CAD standard (`../references/office-standard.md`) and the
global rules still apply: work on copies, no deleting, `_backup/` before edits, ask before writing outside
`E:\AI\.claude\skills\architecture-cad\`, never touch drive `A:\`.

**Scope so far: direction arrows (trained) and convex mirrors (in training, see `01_convex-mirrors.md`).** Bays come with the plan. Speed bumps, crossings and railings are not trained yet.

| File | What it does |
|---|---|
| `tools/place-arrows.ps1` | Takes a traced aisle network (JSON) and applies the rules below. Draws the proposed pointers on a PNG of the plan and writes a CSV. Read-only. |
| `tools/examples/ct5-ham2.json` | CT5 Hầm 2 network (user approved the arrow types). |
| `tools/examples/ct1-ham3.json` | CT1 Hầm 3 network (corrected with the user's sketch). |
| `tools/export-markings.lsp` | `ARROWDUMP`: exports arrows, mirrors, bumps, centrelines and bays from a finished DWG to CSV, so you can learn from or check against it. Read-only; runs in `accoreconsole`. |

**Steps for a new plan (PDF):**
1. Render the sheet: `pdftoppm -r 150 -f 1 -l 1 -png plan.pdf page` (Poppler is installed on this PC). Also make a
   2000-px-wide preview, and trace in that frame.
2. Work out the scale: pick a known grid dimension and divide its mm value by its pixel length to get `mmPerPx` (about 84 mm/px for an A0 sheet at 1/200).
3. Trace the aisle network:
   - **Nodes** go at junction and corner centres, listing only the open directions.
   - **Segments** run along aisle centrelines.
   - **Dead-end zones**: fingers, notches and stubs. Record the zone's middle and the direction going in.
   - **Ramp mouths**: follow the ramp's own arrows for which lane goes in.
   - **Staggered junctions** less than about 5 m apart become one node, with per-side attach points.
   - The faint dash-dot loops on architect plans show where the aisles run.
4. Run `place-arrows.ps1`, look at the PNG, and show the user. Expect corrections on positions (rule 12 needs columns and drains, which only the DWG shows).
5. Placing real blocks in a DWG is **not built yet**. Use blocks `1C` (straight) and `RE` (turn), stacked for combined pointers, on the layer the user confirms.

## Workflow (Confirmed)
- Drawn by hand in AutoCAD on top of the basement plan.
- **Car and motorbike bays already exist in the plan before marking starts**. Paint follows the bay positions as given;
  no bay layout rules are needed.
- Combined pointers (e.g. left + right + straight) are made by **stacking several arrow blocks at one spot**,
  not by making a new block.
- Layers: user agreed to "the suggestion" on 2026-10-13. Which of the two options (existing `A-SYMBOL` / `A-MATERIAL`, or new
  paint layers added to the standard) was meant: `Cần xác nhận lại`.

## How the sample drawing is built (Observed)
| Item | Block / layer | Notes |
|---|---|---|
| Car bay | block `oto`, paint on `0-ke vach` | 2400 × 5200, outline 100 mm wide, triangle + gap at the aisle end, 2 wheel stops |
| Motorbike bay | block `xe may HGC` / `xe may thuong`, `0-ke vach` | closed rectangle, 100 mm wide |
| Aisle centreline | polylines width **150** in blocks `giao thong H2/H3`, layer `0-ke vach 2` | yellow dashed; forms loops around islands with chamfered "diamonds" at junctions |
| Aisle edge | polylines width **200**, same blocks | grey; island outlines and perimeter |
| Straight arrow | `F4-CH04-CH05$0$1C` | 3000 long, tip at local −X (travel direction = rotation + 180°) |
| Turn arrow | `F4-CH04-CH05$0$RE` | straight then turning; head bends to local +Y; mirrored for the other side |
| Motorbike arrow | `motorbike arrow` | Hầm 1 |
| Mirror | `A$C74BD2207` (inside `guong cau loi`) | Renamed **`GCL`** in our drawings from 2026-10-14 (rule M9 in `01_convex-mirrors.md`) |
| Speed bump | `go giam toc` (inside `Vi tri go giam toc`) | |

## Arrow (pointer) rules
1. **Type = every move possible at the next junction** (Confirmed).
   T-junction → LR. If straight is also possible → LRS. Same logic for LS, RS, L, R.
2. **Never point a turn into a dead end** (Confirmed). A move that leads into a closed aisle or into a wall is left off the pointer.
   **But the dead-end zone itself still gets arrows going in and out** (straight arrows, one per lane) (Confirmed 2026-10-13).
3. **Spacing** (Confirmed, "not really ruled"): short runs get arrows only near their ends; long runs get a straight pair in the middle.
   **Over 40 m → add a straight pair in the middle** (Confirmed 2026-10-13; replaces the earlier 50 m figure).
7. **Ramps**: put an arrow pointing **into** the ramp and one pointing **out of** it (Confirmed 2026-10-13).
   Which lane is in and which is out follows the ramp's own direction arrows: `Cần xác nhận lại`.
4. **Keep right**: centreline always on the arrow's left (Observed: Hầm 2 93/93, Hầm 3 86/92).
5. **Lane position**: pointer centred in its lane, **1.25–1.75 m** from the centreline and the same from the aisle edge
   (Observed, both floors). Arrows run parallel to the aisle; a two-way aisle gets one pointer per lane, in opposite directions.
6. **Distance before junction**: turn pointer centre about **8 m before the middle of the crossing aisle**,
   which is about **4–5 m before the aisle opens** (Confirmed 2026-10-13). Sample drawing showed 4–10 m (Observed).
8. **Pairs at the ends of a run**: both lanes' arrows **side by side** at the same spot: the turn pointer for
   traffic arriving at the junction, and a straight arrow for traffic leaving it (Confirmed 2026-10-13).
9. **Dead-end zones** (fingers, notches, stubs): the in/out pair sits in the **middle of the zone** (Confirmed 2026-10-13).
10. **Corners** (only L or only R possible): pointer goes **before the bend**, the same as at a junction (Confirmed 2026-10-13).
11. **Short runs (under about 26 m)**: one pair in the middle; both arrows are the turn pointers for the junction each lane is heading to (Confirmed 2026-10-13).
    The cut-off is 26 m because end pairs 8 m in from each end need about 26 m to keep the 10 m gap of rule 13
    (user first agreed to 20 m, then chose "treat as short run" for 20–26 m runs).
12. **Avoid columns and drains**: shift an arrow along its lane so it doesn't sit on a column, floor drain or manhole.
    Bay entrances, crossings and doors are not a reason to shift (Confirmed 2026-10-13).
13. **Minimum gap between arrows in the same lane: about 10 m** (Confirmed 2026-10-13).

## Open questions
- Hầm 2 check (2026-10-13): 51 of 64 turn pointers match rules 1–2. The rest looked like detector errors
  (diagonal / chamfered aisles), not new rules. Not finished: `Cần xác nhận lại`.
- Mirrors, speed bumps, pedestrian crossings, railings: not started.

## Changelog
| Date | Change |
|---|---|
| 2026-10-13 | Created. Arrow rules 1–3 confirmed by user; rules 4–6 observed from the sample drawing. |
| 2026-10-13 | First placement test (CT1 Hầm 3, `Basement arrow test.pdf`). User corrections: arrows in/out of dead-end zones, in/out of ramp, middle arrows on 41.7–49.7 m runs. Rules 2, 3 updated; rule 7 added. |
| 2026-10-13 | Saved as a reusable module: added "How another session uses this", `tools/place-arrows.ps1` (generic, tested on both examples), `tools/export-markings.lsp`, example networks. Rules 6, 8–13 confirmed by user. |
| 2026-10-13 | Second test (CT5 Hầm 2, `CT5.pdf`): user said the **arrow types look right**. Not explicitly confirmed: staggered junction as one LRS crossroads, ramp in/out lanes. Exact positions still to be reviewed. |
