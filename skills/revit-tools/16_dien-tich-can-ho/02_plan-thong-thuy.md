# Plan: Diện tích căn hộ v0.3: thông thủy rules read from "DO DT TANG ĐH"

> Approved by the user on 2026-10-29. Copied here from Claude Code's plan file (auto-named `read-the-area-plan-purrfect-popcorn.md` in `%USERPROFILE%\.claude\plans\`).

## Context
The user wants the hand-drawn thông thủy plan **DO DT TANG ĐH** (P5, TẦNG 7, Rentable scheme) turned into rules for a tool. Read-only findings:
- **The hand Areas trace the finish floors.** About 98 % of the hand boundary lies exactly on edges of the `FA_FF_…` finish floors (wood, `…_Logia`, `…_Logia 2`, WC ceramic, `…Logia - ranh`). The rest is on link column faces and the structural slab edge.
- **That explains the odd offsets:**
  - the "+130 mm from the glazing" (the logia floor stops before the glass);
  - the "+300 / +350 from the cladding";
  - the 20 mm cases (tile finish walls).
- **Per apartment:** hand Area − sum of its finish floors = 0.70 … 3.21 m², i.e. the internal partitions. Rule: **hand = the apartment's finish floors + the internal walls between them.**
- **Annotations on the plan:**
  - 27 `AV_Ki hieu hkt` markers numbering the technical boxes, with a legend (Trục kỹ thuật điện / nước / tăng áp / hút khói / bù khí / hút mùi, Đệm rác, P. Rác, P. Đệm);
  - 35 `AV_Dim 1mm-check` shaft dimensions and grid dimensions;
  - 78 dashed lines ("net dut xam");
  - area tag `M_Area Tag 2`.
- **Overruled by the user:** the user's own correction on .03 overrules DO DT in one place. The wall between a logia and an indoor room is left out.

**User decisions (2026-10-29):**
- **Source:** finish floors, rooms as backup. Where a floor and a room disagree, the floor wins.
- **Logia:** recognised by floor type containing "Logia", or by a room named Logia / Ban công. The glass-door guess goes.
- **Annotations:** area tag per apartment only.
- **Scheme:** the tool's own AV_ scheme.
- **Entrance door sill** (granite threshold floor): not counted; the area stops at the wall face.

## Rules the tool will apply (thông thủy)
1. **Apartments:** grouping by doors stays as today (`group()`, `reading_order()`), using rooms + temporary rooms.
2. **Pieces of an apartment:**
   - every `FA_FF` finish floor whose sample point lies in one of the apartment's rooms (top-face loops, holes kept);
   - for a room with no finish floor covering at least half of it, the room outline (finish face), flagged in the report.
3. **Door sills** (a small floor lying across a door's wall) count only when both sides of that door are indoor rooms of the same apartment. Never at the entrance door, and never at a logia ↔ indoor door: that door is part of the outer wall.
4. **Logia piece:** its floor type contains "Logia" (`logia_names` also checked on the room under it).
5. **Outline:** the existing `outline()` pipeline, fed with the pieces instead of the rooms:
   - indoor pieces joined across internal walls (gap 150 mm → partitions up to 300 mm count);
   - the wall between a logia piece and an indoor piece is cut out; glazing under 90 mm stays;
   - shafts with their enclosure cut out (Shaft Openings grown 250 mm, minus pieces, stubs removed);
   - columns and structural walls cut out;
   - a logia left on its own is joined back by one 100 mm link.
6. **Build:**
   - a new area plan in the tool's own scheme;
   - the scheme name becomes **`AV_DT THONG THUY`**, so each of the user's 3 area types can get its own scheme later. This also avoids the "level already has Areas" stop, because the v0.1 Areas sit in `AV_DIEN TICH CAN HO AUTO`;
   - one Area per apartment, with Name / Comments copied from DO DT and Number from the code tail;
   - **area tag only** (`room_labels` default False);
   - one TransactionGroup = one Ctrl+Z; nothing existing is changed or deleted.

## Changes
File: `11_pyrevit\AV_Tools.extension\lib\av_dien_tich_can_ho.py`.
- **New:**
  - `finish_floors(doc, level, prefix="FA_FF")`: host floors with top within ±300 mm of the level → `[{type, loops(mm), pt, m2}]`. Loops come from `HostObjectUtils.GetTopFaces` + `GetEdgesAsCurveLoops`; the sample point comes from `face.IsInside`.
  - `apartment_pieces(...)`: returns pieces + logia flags + list of rooms without floors. Uses the door-to-room data in `scan()`, and door `open` data for the sill test.
- **Changed:**
  - `logia_keys()` → floor type or room name only (glass-door rule removed).
  - `run()`: pieces fed to `outline()` when `source="floors"` (default; `"rooms"` keeps the v0.2 behaviour).
  - New report fields: `source`, `rooms_without_floor`, `floors_used`, `sills_left_out`.
  - `DEFAULTS`: `source="floors"`, `floor_prefix="FA_FF"`, `scheme="AV_DT THONG THUY"`, `room_labels=False`.
- **Docs:**
  - `README.md` here: rules table + test log;
  - `references\01_changelog.md`;
  - `SKILL.md`.

## Verification
1. **Preview** (`preview_only`, dry run, CPython agent) on TẦNG 7:
   - 24 / 24 in one piece;
   - per apartment, compare with DO DT: expected = DO DT − (logia-wall strips + entrance sills), each listed in the report;
   - list any room without a floor.
2. **Plots** (scratchpad):
   - the .03 corner against the user's red line;
   - .19;
   - the whole floor, auto vs DO DT.
3. **Build dry run:** 24 Areas enclosed, no Redundant / not-enclosed warnings, timing.
4. **Commit:** only after the user says so (Revit approval prompt). Then capture the new plan and compare the totals with DO DT.
