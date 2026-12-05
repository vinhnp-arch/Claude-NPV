# 27 Kiểm tra thang / Stair code check · v0.1, 2026-11-27

**What:** a read-only check of the stairs in a Revit model against QCVN 06:2022/BXD + SĐ1:2023 (stair rules Q01–Q65 in
`26_thang-bo-tong-quan\06_qcvn06-thang.md`; the edition the user gave, 2026-11-27, open to later updates). It lists every stair
(host + linked models), groups the storey flights into stair shafts, names them with the office stair codes (ST01 …),
checks the model-checkable rules and writes a report for the architect. **It never changes the model** (`run_query` only).

**Status:** v0.1 trained on **FPT P5_A_Tong** (2026-11-27): the lister and the check run on P5, the user reviewed the first report
and answered 5 training questions (rules 10–13 below); second report `03_FPT P5_A_Tong\report.md` = 439 pass · 37 fail · 45 to confirm.
Third report `03_FPT P5_A_Tong\07_report.md` (office rules VP1 + Q05 added, user "Add both") = 456 pass · 51 fail · 104 to confirm.
Rules marked `Cần xác nhận lại` below are not trained yet. Used by the `thang-bo` agent for the job "Code / design check".

## Files
| File | What |
|---|---|
| `01_list_stairs.py` | Stair lister (read-only). Every stair in host + loaded links: type, mark, base / top level (link and host), height, risers, riser, tread, runs (width, style, risers, footprint), landings (size, footprint), railings hosted + nearby, room as modelled, doors near the stair (fire rating, width, height, rooms each side, swing flags), stair-door pick, shafts with office names. `inputs`: `out_path` (save JSON), `summary_only`, `shafts_only` |
| `02_check_stairs.py` | Rules engine. Runs the lister (as a library) or reads a saved lister JSON, applies the rules, writes `NN_stairs.json`, `NN_check.csv`, `report.md` into `out_dir`. Also runs **without Revit**: `python 02_check_stairs.py <stairs.json> <inputs.json> [out_dir]` (fast re-checks while training) |
| `04_headroom.py` | Headroom measurer (read-only, Revit only): clear zones over every run / landing / floor landing, lowest element above, saved in the stairs JSON as `headroom`. Called by `02` in Revit (input `headroom`, default true); can run alone (`inputs` `{"stairs": [ids]}`) |
| `NN_<model>\` | One folder per model: lister JSONs, `NN_inputs.json` (project facts), `NN_check.csv` (every row), `report.md` |

## How to run (pyRevit agent, engine CPython, `run_query`)
1. `get_context` (pick the Revit pid if several are open). Saved, detached copy only; policy not `auto`.
2. Step 1, list: `exec(open(r"E:\AI\.claude\skills\revit-tools\27_kiem-tra-thang\01_list_stairs.py", encoding="utf-8").read(), globals())`,
   inputs `{"summary_only": true, "shafts_only": true}` → show the shafts to the user.
3. Step 2, project inputs: ask once, save `NN_<model>\NN_inputs.json` (copy the P5 one as a template). Unknown = `null`, never guessed.
   Fields: `group`, `pccc_height_m {min,max}`, `fire_degree`, `people_per_floor_over_200`, per office stair `escape`, `kind`, `enclosure`,
   `group` (stair override, e.g. F1.1 nursery), `people_over_15`; `unnamed_stairs.escape`.
4. Step 3, check: `02_check_stairs.py` with inputs `{"project_file": "...\\NN_inputs.json", "out_dir": "...\\NN_<model>"}`.
5. Read `report.md`, add a short plain-words "Start here" at the top, show it to the user.

## Speed (speed rule)
Headroom (04) adds about 15 ms per zone on TEST PROJECT (no links); on P5 (about 350 zones × 20 link placements) not measured yet.
P5 (47 stairs in 4 links, one link placed 15 times): lister **2.7–2.9 s**, rules **0.03 s**, whole check run about **3.3 s**.
The doors / railings index is built once per link document (not per stair). No geometry solids are read.

## What it checks (v0.1)
Pass / fail from the model: **Q23** slope ≤ 45° · **Q24** tread ≥ 250 · **Q25** riser 50–220 · **Q26** same riser / tread in a flight
and in the whole shaft · **Q27** curved / winder runs · **Q29** landing ≥ flight width · **Q31** straight-flight landing ≥ 1.0 m ·
**Q32** ≥ 3 risers · **Q33** railing on stairs rising > 450 · **Q37** gap between flights ≥ 75 mm · **Q19** flight width
(by group / people inputs) and flight ≥ widest stair door · **Q14** stair door ≥ flight width · **Q13** door height / width ·
**Q10** door fire rating vs bậc chịu lửa · **Q53** N3 lobby area · **Q20** (only F1.3 > 75 m) · **Q50 / Q48** enclosure kind vs height.
Added on the user's request (2026-11-27, not QCVN 06): **VP1** office clear width ≥ 1200 between handrails (not TMDV / SKT2) ·
**Q05** steps by QCXDVN 05:2008 Bảng 3.1 (public: riser ≤ 180, tread ≥ 280, or ≥ 250 if a floor < 100 m²; TMDV = housing: ≤ 190 / ≥ 250).
Settings in `NN_inputs.json` → `office` (defaults in `OFFICE_DEFAULTS`); per stair `use` = public / housing / TMDV (default public).
VP1 gives pass / fail only when `office.handrail_deduction_mm` is known (`[Chờ bổ sung]`); until then a flight < 1200 fails and
≥ 1200 is "to confirm".
**Q05H headroom** (QCXDVN 05:2008 3.4.1.3 p11 + Hình 3.2 p12, added 2026-11-28 on the user's request): ≥ 2000 mm, measured vertically
from the nosing line over flights and from the top surface over landings and floor landings; **< 2000 fail, 2000–2029 warning** (user).
Two rows per stair (flights; landings + floor landings) with the lowest value, where (run + nosing number, storey) and what (category,
id, type, link). Needs Revit: offline re-checks reuse the `headroom` block of the stairs JSON (none in the P5 JSONs from 2026-11-27).
Not yet: see the report's "Not checked" list (Q04/05, Q09, Q11/12, Q16, Q34, Q38–Q47, Q56–Q64, other QCVN 05 rules …).

## Trained rules (learnt on P5, 2026-11-27)
1. **All stairs may be in links.** P5 has none in the host. One link (`P5_A_L4-L18`) holds one storey's stairs and is placed
   15 times; each placement is one flight. Host level = nearest host level to the link stair's base after the link transform.
2. **Shafts:** flights whose plan boxes (host coordinates) overlap ≥ 30 % are one stair shaft, sorted by height.
3. **Office names from views:** a shaft takes the code of the host plan views named `STxx_…` / `STHxx_…` whose crop covers ≥ 60 %
   of the shaft and whose level lies in the shaft's height (± 600 mm). P5: ST01–ST09 matched one shaft each. Other shafts get
   `X01…` (never "S01", which clashed with the office's ST names). ST08 = stair to the lift machine room (user).
4. **Stair rooms are not modelled on P5** (rooms around the cores leak: "P. Ngủ" 156 m², "KT Điện" 2,328 m²). So the stair
   door is picked by position: on each level of the stair (base / top / between), the **nearest fire-rated door within 4.5 m of the
   runs and landings**, plus fire-rated doors within 0.5 m of it rated at least as high (an EI30 apartment door 20 mm behind
   the EI60 stair door on ST06 is dropped). P5 stair doors: DF01 / DF02 1450 × 2200 EI60.
5. **Railings:** `GetAssociatedRailings()` misses some; railings whose host is the stair, a run or a landing also count.
6. **Sketched runs report width 0.** Width ≈ footprint area ÷ path length. Used for pass / fail only when the run is drawn as a
   rectangle; odd shapes → "to confirm".
7. **Landing ↔ run:** a run belongs to a landing when it touches it in plan (≤ 60 mm) **and** starts or ends at the landing height
   (± one riser + 50 mm: a run can end without its last riser, P5 ST07–ST09; and a sketched flight can sit over a lower landing, P5 ST03).
8. **Q29 landing width:** straight landing = across the run; turning landing = depth in the walking direction of each touching run.
   Floor landings (part of the slab) are not read.
9. **Q37** = plan distance between side-by-side opposite runs (structure edges).

Learnt from the user's review of the first P5 report (2026-11-27):

10. **Door leaves are a project input** (`door_types` in `NN_inputs.json`, by type name): P5 DF01 / DF02 1450 × 2200 = two equal
    leaves, **both open for escape** → escape width = full 1420. Door types not listed: leaf layout unknown, so the check shows
    both outcomes (single leaf = full width, double = half) and gives "to confirm" when the result depends on it.
11. **Q26 is read per storey flight** (`q26_scope: "flight"`): risers / treads must match inside one storey flight; differences between
    storeys of one shaft are shown as info (n.a.), not as a fail. `q26_scope: "enclosure"` gives the strict reading.
12. **Q14 also applies to doors from TUM stairs into technical rooms** (ST07–ST09): kept as fails.
13. **ST01 / ST02 TẦNG 1 → 2** (flights side by side with no gap, shallow landings): the user is not sure if this is the design →
    kept as fails, `Cần xác nhận lại`.

User answers relayed by the knowledge-base session (`26_…\01_kien-thuc-thang-bo.md` §2, 3, 6, 8; 2026-11-27):

14. **Edition** = the one the user gave (QCVN 06:2022/BXD + SĐ1:2023); stay open for later updates.
15. **Stair kind (2.4.2) and enclosure (2.4.3) are given by the user per project**: always ask, never guess (step 2 above).
16. **"All stairs must comply with the fire-escape rules"** (user, general). On P5 the user chose "list only" for the 13 duplex stairs and the
    4 steps at TẦNG 3, so P5 keeps that. On a new project the default answer is "escape: yes" for every stair.
17. **Storey-to-storey riser / tread differences** (Q26): the user is not sure of the reading but wants them **reported when noticed**.
    The check always lists them (info rows in the report).
18. Codes: **STH** = basement stair (only for escape from the basement): the name rule above already reads `STH…` views. **TMDV** = thương
    mại dịch vụ. **KTTM** = kỹ thuật thang máy (probably). "Thang PCCC" = probably the firefighting lift, not a stair (user: "probably"; `Cần xác nhận lại`): not checked here. P1 / P2
    differ per project: not checked.

Headroom (Q05H), built and tested 2026-11-28 on TEST PROJECT:

19. **What counts overhead** (user): structure + ceilings = floors, structural framing, stair runs / landings (the same stair's
    upper flights too: they are the overhead in switchback stairs), ceilings, roofs, walls. MEP, light fittings and sprinklers are
    **not** counted. Railings are not counted.
20. **Method = clear-zone solids, not rays** (changed from the planned vertical rays: exact, needs no 3D view, view settings
    can't hide anything). Zone over a run: nosing line + 50 → + 3000 mm, 50 mm in from the run edges; the nosing line is the line of
    slope riser / tread through the run's highest points, so begin / end with riser and sketched runs need no special case. Landings:
    top + 50 → + 3000. Floor landings: one run width in front of the first riser / beyond the last. The zone is moved into the host and
    into every loaded link placement; touching elements are cut with it and the lowest cut vertex gives the clear height (exact for
    flat faces). Revit facts: `ElementIntersectsSolidFilter` finds the whole Stairs element but **not its runs / landings** (taken by
    bounding box, solids cut directly); a run's bounding box is the whole stair's; run footprint / path Z = stair base.
21. **Element standing in a zone** (lowest cut < 300 mm above the walking line: a wall beside, a slab overlapping the stair end) is
    a model note, not headroom.
22. **Test** (TEST PROJECT, dry run, rolled back, nothing kept): a 150 mm floor strip set 1900 above nosing 6 of flight 1 →
    **1900.0 at nosing 6, culprit the strip**; a strip 2015 above flight 2 → 2014.9 (warning). Real values: switchback Tầng 2 → 3
    flight 1 under flight 3 = **2110** (2463 lap − 353 flight thickness), landing under landing 2141, floor landing Tầng 2 2163. Time
    0.25 s for 16 zones (3 stairs).

## Cần xác nhận lại (not trained yet)
- **Headroom on P5** (not run yet: P5 was not open in Revit on 2026-11-28): speed with 4 links / 15 placements, and 2–3 results to
  compare with sections the user cuts by hand. Multistorey stairs and winders (nosing line taken straight) not tested. The same zones
  could also check QCVN 06 Q38 (nothing projecting below 2.2 m): offered, not built.
- **Office clear width ≥ 1200 mm for every escape stair** (user, via the knowledge-base session): checked as VP1 since 2026-11-27,
  but only "to confirm" while the handrail deduction is missing. Still open:
  how far the wall handrail RL-02 stands out from the wall (not read from the detail), and which other SKT stairs it covers.
  Inner side: the 60 strip beside the 90 gap is the handrail (user, via the knowledge-base session), so the 1200 is measured to it. Wall side: where a wall
  handrail is fitted, the 1200 is measured to that handrail (user, "Yes, to handrail", via the knowledge-base session).
  **Not for TMDV stairs (900–1000) or SKT2 (1100)** (user "1. No", via the knowledge-base session, read as the answer to "does
  the 1200 also apply to TMDV and SKT2?"; those stairs still follow the QCVN fire-escape rules). Revit run width = structure edge, so the clear width needs a deduction `[Chờ bổ sung]`.
- **Office step 280** (user): a 280 rectangular step without nosing. For public-building stairs the 250 going + nosing method is **not** wanted (user "Nah",
  replacing the earlier "last resort"). Checked as Q05 since
  2026-11-27. Source named by the user: **QCVN 05, page 11**. The knowledge-base session read the user's own extract
  (QCXDVN 05:2008/BXD, Table 3.1 p11): public-building stairs riser ≤ 180, tread ≥ 280 (≥ 250 if one floor < 100 m²); housing stairs
  riser ≤ 190, tread ≥ 250; 3.3.6: tread excludes the part covered by the step above (a nosing does not count). Row: **"most of the
  stairs we use are công trình công cộng"** (user, via the knowledge-base session) → default public-building row (riser ≤ 180,
  tread ≥ 280). Exception named: **TMDV stairs are not public → housing row** (riser ≤ 190, tread ≥ 250; user "Yes, use housing"); no other
  exception named. Whether the 2008 edition is still in force: `Cần xác nhận lại`. The office
  building descriptions (CT1, CT2+CT3, CT5) list the codes used but do not give fire group, fire-safety height, bậc chịu lửa or
  people per floor, so step 2 must still ask those. The fire-protection description (`…TM.PCCC.<project>.pdf`, CT1 / CT23 / CT5)
  does give **bậc chịu lửa** (degree I on all three, p4) and whether sprinklers are fitted (yes; whole-building cover not confirmed):
  in step 2, ask for that PDF first. Fire group, fire-safety height, S class, people per floor and stair / enclosure kinds are in
  neither document: still asked. QCVN 06 Q24 asks ≥ 250. Values checked in the user's PDF (Desktop\for AI\TIêu chuẩn\QCVN-05-2008.pdf
  p11). P5: is any floor < 100 m² (250 treads allowed)? `Cần xác nhận lại` (29 rows "to confirm").
- Width basis for Q19 (Revit run width = structure edge, vs clear between handrail and wall).
- Door clear width / height: frame deduction `[Chờ bổ sung]` (the check uses nominal sizes); leaf layout of the TUM doors DS04 / DS1.
- **Q19 "flight not narrower than any exit door on it"** (3.4.1): with DF01 / DF02 at 1420 (both leaves) and flights at 1200, this fails
  on 27 rows. It's the literal text; whether the office keeps this reading was not asked yet.
- Q26 tolerance (1 mm used).
- Lobby rooms: P5 names "Khoang đệm" / "Phòng đệm" (word `đệm` used); basement stair doors of ST01 / ST02 open onto "Sảnh".
  Whether a lobby is also the firefighting-lift lobby (Q53 6 m²).
- N3 accepted as the N1 replacement (Q50, pressurisation = MEP).
- Duplicate flights at TẦNG 18 → 19 in ST01 / ST02 (L4-L18 link copy at TẦNG 18 + L19-Roof link).
- Which room Revit reports as ToRoom for the swing side (needed for Q11 later).
- The stair-door pick and the name-from-view rule on other projects. The office has **no Revit standard yet** for naming / modelling
  stairs, stair types, rooms or door closers (user: "not sure about standard on those yet"), so never assume names; the `STxx_` view
  rule is what P5 used, and other models fall back to `X01…`.
- Fire appraisal 425/TĐ-PCCC: the user does not have it ("Không có"); project fire inputs come from the user or the TM.PCCC PDF.
