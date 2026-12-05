# Kiểm tra thang bộ theo QCVN 06 / Stair code check · TEST PROJECT

Tool: `27_kiem-tra-thang` v0.1 (2026-11-27, trained on FPT P5_A_Tong). **Read-only**: nothing in the model was changed. Date: 2026-11-27.
Rules and values: `26_thang-bo-tong-quan\06_qcvn06-thang.md` (QCVN 06:2022/BXD + SĐ1:2023, the edition the user gave, 2026-11-27; open to later updates).
Also checked on the user's request: **VP1** office clear width ≥ 1200 mm, and **Q05** steps by QCXDVN 05:2008/BXD Bảng 3.1 (public stairs riser ≤ 180 / tread ≥ 280; TMDV = housing row riser ≤ 190 / tread ≥ 250). Whether the 2008 edition is still in force: `Cần xác nhận lại`.

## Đầu vào / Project inputs used
| Item | Value |
|---|---|
| Group | `Cần xác nhận lại` |
| PCCC height | `Cần xác nhận lại` |
| Bậc chịu lửa | `Cần xác nhận lại` |
| > 200 people on a floor | `Cần xác nhận lại` |
| Office clear width (VP1) | ≥ 1200 mm between handrails; not for TMDV, SKT2; handrail deduction: `[Chờ bổ sung]` |
| A floor < 100 m² (Q05 tread 250) | `Cần xác nhận lại` |
| Unnamed stairs | new project default: every stair is an escape stair (27 README rule 16) |
| Q26 reading | per storey flight (differences between storeys = info) |

## Tóm tắt / Summary per stair
| Stair | Pass | Fail | To confirm | n.a. |
|---|---|---|---|---|
| 2 unnamed stairs (X…) | – | – | – | listed only |

## Không đạt / Fails
- **VP1 Thông thủy vế thang ≥ 1200 (quy định văn phòng) / Office clear width** (Office rule (user 2026-11-27)), required ≥ 1200 mm clear.
  - X02 · Tầng 1 → Tầng 2: structure width 1000 mm
  - Note: Clear width = between handrails (inner handrail = the 60 strip; wall side to the wall handrail where fitted; user). The structure width is already below 1200, so the clear width is too.

## Cần xác nhận / To confirm
- **Q05 Bậc thang theo QCXDVN 05:2008 / Steps, QCVN 05** (QCXDVN 05:2008/BXD Bảng 3.1 – p11; 3.3.6 – p10), required tread ≥ 280 mm (Bảng 3.1 row 1, công trình công cộng).
  - X02 · Tầng 1 → Tầng 2: tread 250 mm
  - Note: use public (default: most office stairs are public, user). Tread = Revit tread depth (going, nosing not counted); ≥ 250 is allowed only if one floor of the building is < 100 m² (note * of Bảng 3.1): Cần xác nhận lại
- **Q13 Kích thước cửa thoát nạn / Exit door size** (3.2.9 – p51), required .
  - X01 · Tầng 1 → Tầng 2: no fire-rated door found near the stair
  - X01 · Tầng 2 → Tầng 3: no fire-rated door found near the stair
  - X01 · Tầng 2 → Tầng 3: no fire-rated door found near the stair
  - X02 · Tầng 1 → Tầng 2: no fire-rated door found near the stair
  - Note: Stair door not found (rule: nearest fire-rated door on each level)
- **Q19 Chiều rộng bản thang / Flight width** (3.4.1 – p56), required ≥ 900 or 1200 mm.
  - X02 · Tầng 1 → Tầng 2: 1000 mm (runs: 1000)
  - Note: Width = Revit run width (structure edge); measuring basis Cần xác nhận lại. Needs: > 200 people on any floor except floor 1? (Cần xác nhận lại)
- **Q50 Buồng thang không nhiễm khói bắt buộc / Smoke-proof required** (3.4.13 – p60–61), required smoke-proof (N) above 28 m.
  - X01 · Tầng 1 → Tầng 2 … Tầng 2 → Tầng 3 (3 flights): PCCC height unknown
  - X02 · Tầng 1 → Tầng 2: PCCC height unknown
  - Note: PCCC height not given
- **VP1 Thông thủy vế thang ≥ 1200 (quy định văn phòng) / Office clear width** (Office rule (user 2026-11-27)), required ≥ 1200 mm clear.
  - X01 · Tầng 1 → Tầng 2: structure width 1260 mm (margin 60 for handrails)
  - X01 · Tầng 2 → Tầng 3: structure width 1260 mm (margin 60 for handrails)
  - X01 · Tầng 2 → Tầng 3: structure width 1260 mm (margin 60 for handrails)
  - Note: Clear width = between handrails (inner handrail = the 60 strip; wall side to the wall handrail where fitted; user). How far the handrails stand into the flight (RL-02 projection) is [Chờ bổ sung]: with no margin, any handrail inside the flight width makes it < 1200.

## Ghi chú mô hình / Model notes
- X01: two flights overlap in height (1194900 / 1195673 overlap in height) – a link copy repeats a flight that another link also has. Duplicate in the model? Cần xác nhận lại.
- Stair rooms are not modelled in this model (rooms around the cores leak, e.g. 'P. Ngủ', 'KT Điện'): stair doors were picked as the nearest fire-rated door on each level of the stair.

## Chưa kiểm tra / Not checked in this version
- Q04, Q05, Q08: fire resistance of enclosure walls and flights (wall / stair type ratings)
- Q09, Q15, Q17, Q18: door closers, sequence closers, keyless opening, re-entry (hardware, not modelled)
- Q11, Q12: door swing direction and door leaf over the landing (swing geometry not read yet)
- Q16: roller / revolving / sliding doors on stair exits
- Q34: railings on every open side of flights and landings (only 'any railing on the stair' is checked, Q33)
- Q38, Q39: projections below 2.2 m and clear height over landings
- Q40–Q43: things not allowed in the enclosure, lifts, chutes, exit to outside at ground floor
- Q44–Q47: natural light / windows of the enclosure, smoke vents
- Q56–Q60: basement lobbies, open stairs, hose outlets, roof exits
- Q62–Q64: stair separation and travel distances
- Q02, Q06, Q07, Q46, Q51, Q54, Q61, Q65: need people / specs / MEP, not the model
- QCVN 05 (not asked): 2H + B 550–700, nursery riser ≤ 120 (3.4.1.1), headroom ≥ 2 m (3.4.1.3), landings and handrails (3.4.1.4 …)
- Not in QCVN 06 (Tài liệu không đề cập): risers per flight, handrail height for inside stairs, general headroom.

## Đầy đủ / Full table
All 59 rows: `08_check.csv` (opens in Excel).

## Thời gian / Time
- read stairs from Revit (01 lister): 0.02 s
- rules: 0.0 s
