# 29 Dựng hình thang / Stair modelling · v0.1, 2026-11-27

**What:** draws stairs (and their railings) in a Revit 2027 model through the pyRevit agent. **It CHANGES the model**, so:
dry run first → short report → user OK → real run (Revit's own approve prompt, policy "ask") = **one undo step**.
It never deletes or edits existing elements, never changes the active view, never saves / syncs / relinquishes.
Used by the stair agent `agents\thang-bo.md` for the job "Model stairs / railings".

**Status:** v0.1. **One stair kind trained: the U-shape storey stair** (office tower stair: flight 1, half landing,
flight 2 back beside flight 1). Built for real once on **TEST PROJECT** (`Desktop\for AI\Revit\TEST PROJECT.rvt`,
test model chosen by the user, not saved): Tầng 1 → Tầng 2 (stair 1194151) and stacked on it Tầng 2 → Tầng 3 (stair
1194900, taller 4750 storey), both checked with `27_kiem-tra-thang` (latest `03_TEST PROJECT\06_report.md`).
Not yet used on a project model. Other jobs (straight stair, copy up levels, railings on existing stairs, rebuild
from a plan): not trained.

## Files
| File | What |
|---|---|
| `01_read_setup.py` | **Read-only.** Levels + storey heights, the riser count / height per storey for the public and housing rules, stair types (family, max riser, min tread, min width, run / landing type), railing types (top rail), stairs already in the model. Run first; never invent a type |
| `02_build_u_stair.py` | **Modify.** Builds one U-shape stair from inputs (below). Guards, build, read back, checks; `result` = plan, built (ids, risers, runs, landing, railings), checks (pass / fail), clashes, warnings, time |
| `04_move_stair.py` | **Modify.** Moves one stair made by this tool (Comments = tag) with its railings by `move_mm` [dx, dy]; railings follow the stair (checked). Written 2026-11-27, dry-run tested only (the user then asked for a 4-flight stair instead) |
| `03_TEST PROJECT\` | Training run: `01_inputs.json` (27 check project facts, all `null` on this test model), the 27 check's `02_stairs.json`, `03_check.csv`, `report.md` |

## How to run (pyRevit agent, engine CPython)
1. `get_context` (several Revit sessions → pass `revit=<pid>`). Work on a **copy / test model** only; policy must be `ask`
   (if `auto`, stop and tell the user). Model must not be workshared (the script stops).
2. `run_query` `exec(open(r"E:\AI\.claude\skills\revit-tools\29_dung-hinh-thang\01_read_setup.py", encoding="utf-8").read(), globals())`
   → show levels, types, riser counts. Ask the user: levels, stair type, railing type, spot, direction, turn side,
   stair kind (public / TMDV). Never assume names (no office Revit stair naming standard yet).
3. `run_modify dry_run=true` with `02_build_u_stair.py` and the inputs → report plan + checks + clashes (mm).
4. User OK → `run_modify` (not dry). Revit shows its approve prompt; the user approves there too.
5. Verify: `capture_view(view="3d", elements=[stair + railing ids])`, then the 27 check (`02_check_stairs.py`,
   `project_file` = `NN_<model>\01_inputs.json`, `out_dir` = `29_dung-hinh-thang\NN_<model>`, `return_rows` true) and show
   the rows of the new stair id.

## Inputs (`02_build_u_stair.py`, mm)
| Input | Default | Note |
|---|---|---|
| `base_level`, `top_level` | required | level names as in the model |
| `base_offset_mm`, `top_offset_mm` | 0 | |
| `stair_type` | required | name from `01_read_setup.py` |
| `railing_type` | null | null = no type change; Revit still adds its own railings (rule 2) |
| `rule` | `public` | `public` riser ≤ 180 / tread ≥ 280; `housing` ≤ 190 / ≥ 250 (TMDV) |
| `tread_mm` | rule minimum (280 / 250) | a real rectangular step, no nosing (office rule) |
| `riser_count` | fewest risers with riser ≤ rule max | |
| `flight1_risers` | ceil(risers / 2) | flight 1 is never shorter than flight 2 (2 flights only) |
| `flights` | 2 | 2 = U-shape; 4, 6 … = switchback laps stacked in the same plan, with a landing at both ends (rule 10) |
| `flight_risers` | even split, remainder on the last | e.g. [7, 7, 7, 6]; only the last flight may be shorter |
| `run_width_mm` | 1260 | = 1200 clear + 60 handrail strip (`Cần xác nhận lại`) |
| `gap_mm` | 130 | CT2-3 prints 1200 + 130 + 1200; CT1 / CT5 = 60 + 90 + 60 with 20 each side of the 90 |
| `landing_depth_mm` | = run width | QCVN 06 Q29 minimum (landing ≥ flight width); office plans show 1235–1850 |
| `origin_mm` [x, y] | required | outer corner at the foot of flight 1, project internal coordinates |
| `direction_deg` | 90 | walking direction of flight 1 (0 = +X, 90 = +Y) |
| `turn` | `right` | side of flight 2, seen walking up flight 1 |
| `tag` | `29_dung-hinh-thang` | written to Comments of the stair + railings, to find what the tool made |
| `allow_overlap` | false | stop when model elements already sit in the stair box |

## Trained rules (TEST PROJECT, 2026-11-27)
1. **Riser count from the storey height:** n = ceil(H / max riser) for the stair's rule, riser = H / n; tread = rule minimum.
   3300 public → **19 × 173.68**, tread 280, flights **10 + 9** (9 + 8 treads, 2520 + 2240), 2R + T = 627 (QCXDVN 05 550–700).
   Same arithmetic as the office sets (CT1 basement 3300 = 173.6 × 19). Housing 3300 → 18 × 183.33.
2. **Revit adds railings by itself** when the stair edit scope commits (both sides, the outer one wrapping the landing:
   4890 + 9930 path). `Railing.Create` then refuses ("already has associated railings"). The tool adopts those railings and
   sets the chosen type on them (they are new elements of the same run). Wall-side handrail RL-02 vs a free railing: not trained.
3. **Run path lines are at model height (absolute z).** A line at z = 0 fails when the base level is not at 0 ("not a valid
   location path", Tầng 2). Run / landing `BaseElevation` / `TopElevation` read back **relative to the stair base**
   (landing 1736.8 on both Tầng 1 and Tầng 2 stairs). Dry runs on Tầng 1 → 2 and Tầng 2 → 3 both built correctly.
4. **Order inside the edit scope:** change type → `DesiredRisersNumber` → `ActualTreadDepth` → run 1 → run 2 at run 1's top →
   sketched landing (rectangle, depth `landing_depth_mm`, full width 2 × run + gap). Commit scope, then railings + Comments in a
   second transaction; the agent keeps the whole run as one undo step.
5. **Guards (never delete):** stop on a workshared model, on a stair type whose limits (max riser / min tread / min width) refuse
   the sizes, on < 3 risers in a flight (Q32), on riser > rule max, and when model elements are already inside the stair box
   (a re-run at the same spot stops there instead of deleting the earlier stair).
6. **Verification = the 27 check.** New stair X01 on TEST PROJECT: **13 pass · 0 fail · 3 to confirm** (VP1 handrail deduction
   `[Chờ bổ sung]`; Q13 no stair door, nothing but the stair was built; Q50 fire-safety height not given). The 1 fail in that
   report is the stair already in TEST PROJECT (X02, width 1000 < office 1200), not made by this tool.
7. **Stacking the next storey** ("draw another stair from the last stair to Tầng 3", user 2026-11-27): read the stair below
   (run paths, read-only) and use its start corner, direction and turn side as `origin_mm` / `direction_deg` / `turn`. Read it
   fresh each time: the user had moved the first stair (y 0 → −5900) and Tầng 3 (+6600 → +8050) by hand between runs.
   The clash guard ignores a stair below whose top = this stair's base and whose plan box overlaps (its runs, landing, railings,
   top rails, rail extension lines reach up past the floor); anything else in the box still stops the run.
8. **Taller storey than the one below** (4750 on top of 3300): the stair gets longer (27 × 175.93, flights 14 + 13, 4900 long
   instead of 3780). User choice: **same start line** as the stair below; the landing ends further out (y −1000 instead of
   −2120). The other option ("same landing wall", flight 1 starting further back) was not chosen. Whether this holds for real
   shafts (a shaft is usually sized for its tallest storey): `Cần xác nhận lại`.
9. **Result Tầng 2 → 3** (stair 1194900, real run approved by the user): 27 × 175.93, tread 280, 2R + T = 632, landing at +2463
   above Tầng 2. The 27 check puts both storeys in one shaft X01: **23 pass · 0 fail · 5 to confirm** (VP1 ×2, Q13 ×2, Q50) +
   Q26 info "risers differ between storeys" (174 / 176, read per storey flight as the user chose).
10. **4-flight stair to fit a shaft** (user: "make a 4 flight stair to fit inside" the 3 walls they drew around the lower stair,
    WA_M15-B100-M15 130 thick; inside 2650 × 3957, open on the south). Layout: flight 1 up on the left from the floor to the far
    landing (north wall), flight 2 back on the right to a near landing (south end), flight 3 up on the left over flight 1, flight 4
    back on the right over flight 2 to the floor. 4750 → 27 × 175.93, flights **7 + 7 + 7 + 6** (1680 / 1680 / 1680 / 1400),
    landings at +1231.5 / +2463 / +3694.4, each 1260 × 2650. **Depth needed 1260 + 1680 + 1260 = 4200 > 3957 inside**, 243 short
    with the code sizes (tread 280, riser ≤ 180, landing ≥ flight width). The user said "just make it, I'll correct it": built with
    the far landing against the north wall face (y −2120) and the near landing **243 past the open end of the side walls**
    (y −6320). 6 flights would fit the depth but stacked headroom drops to 1759 < 2000.
11. **Headroom for stacked flights** (3+ flights): the builder checks ≈ (risers of two flights × riser) − landing thickness ≥ 2000
    (QCXDVN 05 3.4.1.3): 4750 / 4 flights → 2463 − 300 = **2163**. Approximate: the flight's own waist is not subtracted.
12. **Revit's own railings on a stacked stair** run as one path over all flights (inner 6830, outer 21950) and Revit warns 8 ×
    "Highlighted lines overlap" (the paths overlap in plan). Kept as is; the user will correct railings by hand. Splitting the
    railing per flight: not trained.
13. **Result** (stair 1195673, real run approved in Revit, 177 elements, 0 changed, 0.9 s script): 27 check **13 pass · 0 fail · 3
    to confirm** for the new stair (VP1, Q13, Q50). The earlier 2-flight Tầng 2 → 3 stair **1194900 is still in the model** in the
    same space (the tool never deletes; the user said they will correct it), so the shaft now lists two Tầng 2 → 3 flights.

## Speed (speed rule)
Measured on TEST PROJECT: dry run **0.36–0.46 s** script time (≈ 0.5 s round trip); real run 0.42 s script time
(10.5 s in total including the user's approve prompt in Revit). 125 elements added (stair, 2 runs, landing, 2 railings +
their sketches, paths, balusters), 0 modified. The clash check is one bounding-box filter (no geometry read). 27 check: 0.05 s.
Stacked stair (rule 7): reading the dependent elements of the stair below adds about **+0.6 s** (script 1.0–1.1 s; real run
5.7 s with the approve prompt).

## Cần xác nhận lại / not trained yet
- **Run width basis:** Revit run width = structure edge. 1260 = 1200 clear + 60 handrail strip assumes the flight runs from the
  wall finish to the inner 60 handrail (CT5 2680 chain: 15 + 1200 + 60 + 20 + 90 + 20 + 60 + 1200 + 15). Whether the office
  models the flight to the rough wall (then + 15) and how far RL-02 stands out: ask the user.
- **Landing depth:** default = flight width (QCVN minimum). The office plans show 1235–1850; which to use per project: ask.
- **Railings:** TEST PROJECT has only `1100mm` (user: use it for now). Office RL-01 flight railing is 900, tum railing 1100;
  the wall side normally has a wall handrail RL-02, not a full railing. No office railing type / name exists yet.
- **Stair type:** TEST PROJECT has only Autodesk default types (`Monolithic Stair` used, cast-in-place, run 150 deep, landing
  300 thick). No `AV_` stair type and no office naming standard (user: "not sure about standard on those yet").
- Floor landings / slab openings, stair walls, doors, rooms: not made (the tool builds the stair only).
- Other jobs (straight flight, copy up levels / multistorey, railings on existing stairs, rebuild from a plan, picking the spot
  in Revit): not trained.

## User corrections learnt
- 2026-11-27: the user moved the first stair and the Tầng 3 level by hand after the first run. Not turned into a rule (no
  reason given); the tool now re-reads positions and levels before every run instead of reusing earlier inputs.
- 2026-11-27: taller storey → "same start" layout (rule 8). Ask before making it the default for other projects.
- 2026-11-27: the user drew shaft walls around the lower stair and asked for a **4-flight** upper stair to fit inside them
  (rule 10), instead of moving the 2-flight one. It does not fit by 243 with code sizes; user: "just make it, I'll correct it".
  What they change afterwards (walls, landings, railings, removing stair 1194900) is still to be read back and learnt.
