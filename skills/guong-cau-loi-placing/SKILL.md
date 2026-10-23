---
name: guong-cau-loi-placing
description: Place convex traffic mirrors (gương cầu lồi, GCL) on basement car-park DWGs with rules trained with the user (CT1, CT5, 254HQV). Decides each mirror's spot and facing (junctions, corners, ramps, side paths, motorbike paths), inserts block GCL on A-Symbol, one container block per level. Use for gương cầu lồi, guong cau loi, GCL, convex / traffic / blind-corner mirror, placing, checking or reviewing mirrors on a tầng hầm plan, or learning from the user's edits to a mirror layout. Combine with architecture-cad.
---

# Gương cầu lồi (convex mirrors)

I decide **where** each mirror goes and **which way it faces**, build the mirrors into a copy of the DWG, and learn from the user's corrections. The rules were confirmed by the user (an architect) over 4 test projects, 2026-10-13/14.

**Save tokens:**
- **Run** the tools in `E:\AI\.claude\skills\architecture-cad\07_parking-markings\tools\gcl\` without reading them. The one exception is `place_main.py`, where only the per-project part changes:
  - the junction dict `J` (lines ~17–66);
  - the obstacle layers `OBST` (line ~67).

  Read just those lines.
- Read `references/01_learning-and-changelog.md` only when the user sends back an edited file.
- Read the 20 KB training history (`architecture-cad\07_parking-markings\01_convex-mirrors.md`) only when a rule is unclear or needs changing.

## Ground rules
- Work on a **copy** in the scratchpad, and write the result as a new file. Copy it next to the original **only after the user says yes** (one approval per file).
- Back up any user file to `_backup/` before changing it. Never delete. Never touch `A:\`. Write only where the global `CLAUDE.md` allows.
- When data is missing, write `[Chờ bổ sung]`, `Tài liệu không đề cập` or `Cần xác nhận lại`.
- Mirrors go on **`A-Symbol`** (office standard, architecture-cad). Don't add layers.

## Symbol
- **Block `GCL`:** define it with `-INSERT GCL=<path>/mirror_sym.dwg`. If the drawing has the old name `A$C74BD2207` and no `GCL` yet, use `-RENAME _B A$C74BD2207 GCL`.
- **Insert:** scale **0.7**, on `A-Symbol`. The insertion point is the mounting point on the wall, column or aisle edge.
- **Facing:**
  - the dome looks along local −Y, so the facing is (sin θ, −cos θ);
  - the rotation for a facing vector f is `θ = atan2(fx, −fy)`.
- **Container:** one block, base point 0,0, inserted once at 0,0 on `A-Symbol`.
  - Name: **`guong cau loi`** (one level) or **`guong cau loi b1`, `b2` …** (one per level).
  - Never redefine an existing container; if the name already exists, ask.

## Rules (all Confirmed)
**Which spots**
- **M1** Every junction on a main path gets mirrors. Start with two, then drop some with M8/M10/M11/M16. If unsure, keep both (deleting is easier for the user than adding).
- **M2** Main path first. Mirrors sit on the main path and show the paths joining it. If the main path isn't clear, **ask the user to draw it** (workflow step 3).
- **M7** A corner of **90° or sharper** gets **one** mirror at the outer corner tip, facing into the bend (bisector).
  - Obtuse or chamfered bends (about 135°) get none.
  - Small chamfers (about 3 m) still count as 90°. Trust the geometry, not the sketch.
- **M4** Ramp: one mirror at the entrance, facing the cars **leaving** the ramp, unless a nearby mirror already shows them. Ramp traffic is always a main path.
- **M13** Motorbike paths are treated like car paths.
- **M15** Find **side paths meeting the main route at about 90°** yourself, even if they aren't marked. Each gets **one** mirror on the main route, facing the side path.
- **M17** A path passing under or over a ramp is not a junction: no mirrors.
- Count a path at a junction only if it really passes through that point.

**How many**
- **M8** No duplicate coverage. Mirrors between two junctions close together (about 11 m) go first.
- **M10** A mirror must look down an aisle, not at a wall.
  - Staggered junctions usually get none.
  - Check both sight lines (±45° from the facing). If both are under about 5 m, drop the mirror and tell the user.
- **M11** Weight by traffic.
  - Drop a mirror that looks at a dead end or a low-traffic arm.
  - **Hubs** (where main paths or ramp traffic meet) keep both.
  - A junction with one dead-end arm gets 1.
- **M16** No mirror where it adds no vision (wide open hubs, straight ramp run-ins).
- **Dead-end aisles** get **1** mirror. Default side: the one that shows the driver leaving the dead end the oncoming main traffic.

**Where exactly**
- **M12** As close to the road as possible, right at the aisle edge.
  - Use a column only if it is ≤ **1 m** back from the edge; mount on the column corner, pointing the way the mirror faces.
  - Never pull a mirror back into a bay row. Keep off parking bays by sliding along the edge.
- **T-junction:** on the far side of the through aisle, **±3 m** from the side path's axis, each facing back towards it (f = stem − k·through, k = ±1).
- **Crossroads:** opposite corners, facing the centre.
  - **Key corner** = the corner ahead of the arriving main traffic (the sum of the arriving travel directions).
  - The opposite corner is used only at a hub.

## Workflow
**Running the scripts:** `accoreconsole.exe /i <copy.dwg> /s <script.scr> /l en-US`.
- In the tools, replace `__WORK__` with the work folder, using forward slashes.
- The `.scr` files need **LF line endings** (CR+LF repeats commands).
- For heavy files: run in the background, poll the log for the script's own `…FINISHED` line (not the echoed source), then kill the console.

Python: `%LOCALAPPDATA%\Programs\Python\Python312\python.exe`, run from the work folder, without `-I`. Only numpy and matplotlib are used; scipy and shapely aren't installed.

1. **Dump:**
   - `geodump.scr` → `geo.txt` (geometry in world coordinates, block depth ≤ 3);
   - `arrowdump.scr` → `arrows.csv` (arrows `1C` / `RE`; travel = rot + 180° when x-scale is +1, rot when it's −1; turn arrows sit about 8 m before a junction).
2. **Read the plan:**
   - `plot2.py` renders a window (edit `style()` per project);
   - `level_plot.py` shows one level with bays and arrows (env vars `WIN` and `GRID` for close-ups);
   - `aisle_tracer.py` gives a rough picture only.

   Find the levels (multi-level drawings may sit side by side; 254HQV levels are 189 m apart in X), and the aisle edges, columns, bays and ramps.
3. **Main path:** if it's not obvious, send **one clean plan per level** with the existing arrows drawn, and ask the user to draw the paths.
   - The user's colours: **red** = two-way car path, **blue** = down to the next basement, **green** = up to ground, **black** = motorbike.
   - Check the titles, because the pictures may come back in any order.
4. **Junctions:** list them by hand in `J` of `place_main.py` (level-local metres): `corner(c, arm1, arm2)`, `tee(c, stem, through)`, `hub(c, [corner dirs])`. Add the M15 side paths. The script ray-casts to the edges, snaps to columns (≤ 1 m), flags short sight lines and writes `marks_all.csv`.
5. **Preview:** `level_plot.py … marks_all.csv` for every level. Fix outliers: mirrors at a junction centre, deep inside an island, or with no edge found.
6. **Build:** `build_levels.py` (multi-level) or `build_single.py` (one level), then `SAVEAS` to a new file.
7. **Verify:** `verify_levels.scr` checks the GCL count per container, the container layer, and that the layer count is unchanged.
8. **Deliver:** send the previews and the DWG, and ask before copying the DWG next to the original.
9. **Learn** from the returned file: see `references/01_learning-and-changelog.md`.

Other tools in `gcl/`:
- `mirror_sym.dwg`: the symbol;
- `gcldump.scr`, `review_diff.py`, `review_plot.py`: learning from edits;
- `examples/`: 254HQV B1–B5 and CT5 positions, a preview and a main-path sheet.
