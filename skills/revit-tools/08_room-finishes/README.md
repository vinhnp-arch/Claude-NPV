# 08: Room finishes (recognise rooms from furniture → floors + ceilings)

Revit 2027, pyRevit agent, **CPython** engine (Vietnamese names break IronPython's JSON output).

| File | What it does | Changes the model? |
|---|---|---|
| `room_rules.py` | **The file you edit**: furniture signatures, combined types, finish rules, AV_ ceiling types | — |
| `finishes_common.py` | Shared helpers (recognition, output folders, CSV) | No |
| `01_classify_rooms.py` | Recognises each room's type from its furniture and writes the report | **No** (read-only) |
| `02_build_finishes.py` | Creates the missing AV_ ceiling types, then the floors and ceilings | **Yes**: one transaction "AV Room finishes" |
| `03_detect_spaces.py` | Finds every enclosed space on a level **without Room elements** (temporary `NewRooms2`, rolled back), recognises each one, saves outlines to `spaces.json` | **No** (rolled back) |
| `04_mark_spaces.py` | New view `AV_Check Spaces - <level>` with one colour-coded **filled region** + text per space, so the user can check and correct | **Yes**: annotation only, one transaction |
| `NN_<model>_classify/`, `NN_<model>_spaces/`, `NN_<model>_build[-dryrun]/` | Output per run (never overwritten) | — |

## Spaces without Room elements (03 → 04)
- Spaces under `MIN_SPACE_AREA_M2` (1.0 m², draft) are wall gaps / shafts: kept in `spaces.json`, not marked.
- Spaces are numbered `S01…` top-to-bottom, left-to-right on each run.
- **Correcting:** in the check view, change a filled region's Comments `agent:space:S14:bedroom`, last part = room type id from `room_rules.ROOM_TYPES` (e.g. `wc`, `living_dining_kitchen`, `skip`), and use Edit Boundary to fix the outline.
- An outline that touches itself (squeezes through a narrow wall gap) can't be a filled region: it gets a 600×600 marker and is listed as failed. Fix the walls or draw its region by hand.
- Tested on TT.SAPA-A-Hotel-Typical Tầng 2: 160 spaces found (149 without rooms), 91 ≥ 1 m² marked, 2 markers only (S33, S98).

## How recognition works
1. Every placed Furniture / Plumbing Fixture / Furniture System / Casework / Specialty Equipment instance is matched by **family name** against `SIGNATURES` (accents ignored, "contains").
2. The instance's room is found with `FamilyInstance.get_Room(last phase)`, falling back to the room at its insertion point.
3. Weights are added up per room type. A type is **present** when its score is at least `PRESENT_SCORE` (8, about one key item).
4. One present type → that type. Several → `COMBOS` (e.g. sofa + dining table + cooker → `living_dining_kitchen`). Anything else, or only weak items (e.g. just a shoe cabinet) → status `Cần xác nhận lại`.
5. A room with no matching furniture → `unknown` (the room name is reported, not used).

Tested on simulated rooms: bedroom, WC, WC + washing machine, open-plan living/dining/kitchen, loggia, kitchen → all `ok`; shoe cabinet only / bed + cooker → flagged.

## How building works
- Outline = room boundary at the **wall finish face**, including holes (columns).
- Floor: `Floor.Create` + `FLOOR_HEIGHTABOVELEVEL_PARAM` = `floor_offset_mm`. Ceiling: `Ceiling.Create` + `CEILING_HEIGHTABOVELEVEL_PARAM` = `ceiling_height_mm`, both on the room's level.
- New elements are tagged `agent:roomfinish:floor:<roomId>` / `...:ceiling:<roomId>` in Comments.
- **Re-runs skip** rooms that already have a tagged floor or ceiling. Nothing is deleted.
- Rules still `[Chờ bổ sung]`, uncertain rooms (unless `include_uncertain`) and open boundaries → skipped, with the reason given in `build.csv`.
- AV_ ceiling types are duplicated from `600 x 1200mm Grid` (compound). `Generic` is a Basic Ceiling with no layers, so it can't be the base.
- Read-back: the floor area is compared with the room area; a difference over 1% is flagged.

## Run (Claude, through the pyRevit agent)
```
# 1. read-only report
run_query(engine="cpython", workspace="E:\\AI\\.claude\\skills\\revit-tools\\08_room-finishes",
          script='exec(open(r"E:\\AI\\.claude\\skills\\revit-tools\\08_room-finishes\\01_classify_rooms.py", encoding="utf-8").read())')
# 2. dry run, then the real run after the user's OK (agent policy must be "Ask", not "auto")
run_modify(dry_run=true, engine="cpython", workspace=..., inputs={"dry_run": true},
           script='exec(open(r"...\\02_build_finishes.py", encoding="utf-8").read())')
```

## Limits
- Furniture in **linked** models isn't seen. Rooms must be in the host model.
- A room's base offset is ignored: offsets and heights are measured from the room's level.
- Families with other names are only recognised once they're added to `SIGNATURES`.
- The weights are a draft by Claude: `Cần xác nhận lại` after the first run on a real project.
