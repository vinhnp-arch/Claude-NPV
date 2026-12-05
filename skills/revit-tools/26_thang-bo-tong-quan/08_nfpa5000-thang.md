# 08 NFPA 5000 – nội dung liên quan thang bộ / NFPA 5000 stair-related content · v0.1, 2026-11-27

Third rule source for the later read-only Revit stair check (`27_kiem-tra-thang\`), next to `06_qcvn06-thang.md` and `07_qcvn05-thang.md`.
Read-only knowledge: nothing here changes a model. Status: **draft, `Cần xác nhận lại`** until the user checks it.

## Nguồn / Source
- File: `C:\Users\vinhn\Desktop\for AI\TIêu chuẩn\5000 2024.pdf` (137 pages, Letter; added by the user 2026-11-27).
- Title: **NFPA 5000, Building Construction and Safety Code, 2024 Edition**. Imperial units with SI in brackets; converted values below keep the code's SI figure.
- **This is a preview copy, not the full code.** Every page carries a "click to view the full PDF" watermark, and the file stops part-way
  through 8.12 (Vertical Openings) at printed page 5000-134. It holds the front matter and **Chapters 1–8 only**.
- **The stair rules are not in it.** Stair geometry, handrails, guards, exit enclosures and smokeproof enclosures are in **Chapter 11
  (Means of Egress)**, which this PDF does not contain. The PDF only points to them (see "Missing" below). Values from Chapter 11: `[Chờ bổ sung]`.
  Getting the full code costs money → ask the user; nothing was downloaded.
- Whether NFPA 5000 applies to any office project (e.g. only when a client or contract names it): **`Cần xác nhận lại`**.
- Page numbers below = **printed** page numbers "5000-xx" (printed = PDF page − 3, checked on 9 pages).
- Clause text is summarised in my own words (NFPA text is copyrighted); nothing was filled from memory.

## Định nghĩa / Definitions found (Chapter 3)
| Term | Meaning (summary) | Clause – page |
|---|---|---|
| Stair – Aisle stair | Stair inside a seating area that directly serves seat rows, incl. transition stairs to an aisle or landing | 3.3.622.1 – 5000-75 |
| Stair – Outside stair | Stair with at least one side open to the outer air | 3.3.622.2 – 5000-75 |
| Stairway | One or more flights plus landings / platforms forming a continuous passage from one story to another | 3.3.623 – 5000-75 |
| Guard | Vertical protective barrier along exposed edges of stairways, balconies and similar areas | 3.3.299 – 5000-62 |
| Handrail | Bar, pipe or similar member giving people a handhold | 3.3.312 – 5000-62 |
| Exit | Part of the means of egress separated from all other spaces by construction / equipment, giving a protected way to the exit discharge | 3.3.204 – 5000-57 |
| Exit access | Part of the means of egress leading to an exit | 3.3.206 – 5000-57 |
| Smokeproof enclosure | Enclosure designed to limit the movement of smoke and fire products | 3.3.193.2 – 5000-57 |
| Story height | Floor top surface to the floor / roof top surface above | 3.3.324.2 – 5000-62 |
| Stories in height | Count starts at the level of exit discharge, ends at the highest occupiable level | 3.3.631.2 – 5000-75 |

Mapping to QCVN 06 (my reading, `Cần xác nhận lại`): exit stair in an enclosure ≈ cầu thang loại 1 in buồng thang; outside stair ≈ loại 3;
smokeproof enclosure ≈ buồng thang N1/N2/N3 (requirements differ; not comparable without Chapter 11).

## Bảng quy định / Rules table

| ID | Chủ đề / Topic | Quy định (VN) / Rule (EN) | Giá trị / Value | Áp dụng cho / Applies to | Điều – trang / Clause – page | Kiểm tra trên mô hình / Model check |
|---|---|---|---|---|---|---|
| N-01 | Khi nào cần lối lên mái / When roof access is needed | VN: Cần lối lên mái khi mái bằng hoặc dốc < 3:12 **và** nhà từ 4 tầng trở lên hoặc mái cao ≥ 40 ft (12 m) so với mặt đất. EN: Roof access required for flat roofs / pitch < 3 in 12 where the building has ≥ 4 stories or the roof is ≥ 40 ft (12 m) above grade plane. | Pitch < 3:12; ≥ 4 stories or ≥ 12 m | Buildings with low-slope roofs | 4.6.1 – 5000-85 | partly – roof slope and roof level from the model; stories counted per 3.3.631.2 is an input |
| N-02 | Số lối lên mái / Number of roof accesses | VN: Ít nhất 1 lối; thêm 1 lối cho mỗi 100.000 ft² (9300 m²) diện tích mái. EN: At least one, plus one per 100,000 ft² (9300 m²) of roof. | 1 + 1 per 9300 m² roof | As N-01 | 4.6.2 – 5000-85 | partly – roof area from roofs / floors; count of accesses from stairs / ladders reaching the roof |
| N-03 | Lối lên mái bằng thang bộ / Roof access by stair | VN: Ít nhất một lối lên mái bằng cầu thang theo 11.2.2.3 (không có trong PDF); lối bổ sung được dùng thang leo (11.2.9) hoặc thiết bị bậc so le (11.2.11). EN: At least one roof access by a stair per 11.2.2.3; extra ones may be ladders or alternating tread devices. | — (stair geometry `[Chờ bổ sung]`) | As N-01 | 4.6.3 – 5000-85 | partly – a Stairs element whose top level = roof level exists |
| N-04 | Cửa lên mái / Roof access door | VN: Lối lên mái có cửa mở được dễ dàng từ hai phía cho lực lượng chữa cháy. EN: Door readily operable from both sides by fire department personnel. | — | As N-01 | 4.6.4 – 5000-85 | no – hardware |
| N-05 | Bao che lỗ mở sàn / Floor-opening enclosures | VN: Lỗ mở qua sàn phải bao che bằng tường fire barrier, liên tục từ sàn tới sàn / mái. Cấp chịu lửa: nối ≥ 4 tầng: 2 giờ; nối ≤ 3 tầng: 1 giờ (không thấp hơn sàn bị xuyên, không cần quá 2 giờ). **Bao che lối ra (thang thoát hiểm) theo 11.1.3.2 – không có trong PDF.** EN: Enclosure of floor openings: ≥ 4 stories 2 h; ≤ 3 stories 1 h; exit enclosures per 11.1.3.2 (missing). | 2 h (≥ 4 stories) / 1 h (≤ 3 stories); exits `[Chờ bổ sung]` | Shafts and floor openings; exit stairs only via 11.1.3.2 | 8.12.1.2 – 5000-133; 8.12.1.5 – 5000-134 | partly – walls of the stair room: Fire Rating parameter (`FIRE_RATING`) vs floors connected; continuity floor to floor by geometry |
| N-06 | Cửa trong tường bao thang / Doors in stair shaft walls | VN: Bảng 8.7.2.2 – "Vertical shafts (including stairways, exits, and refuse chutes)": tường 2 giờ → cửa 1½ giờ; tường 1 giờ → cửa 1 giờ; kính ô nhìn cửa: cỡ tối đa đã thử nghiệm, ký hiệu D-H-90 / D-H-W-90 (tường 2 h) hoặc D-H-60 / D-H-W-60 (tường 1 h); ô kính bên / ô trên cửa: phải là loại chịu lửa (fire resistance) 2 h / 1 h, loại chỉ ngăn lửa (fire protection) không được phép (NP). EN: Opening protectives in stair / exit shaft walls as listed. | Wall 2 h → door 1½ h; wall 1 h → door 1 h | Stair and exit shafts | 8.7.2.2, Bảng 8.7.2.2 – 5000-126 | yes – door `DOOR_FIRE_RATING` / `FIRE_RATING` vs host wall `FIRE_RATING` (value format of the office parameters `Cần xác nhận lại`) |
| N-07 | Cửa chống cháy tự đóng / Self-closing fire doors | VN: Cửa chống cháy lắp theo NFPA 80, có nhãn, tự đóng hoặc tự động đóng (trừ khi quy định khác). EN: Fire doors per NFPA 80, labelled, self-closing or automatic-closing. | — | All fire doors incl. stair doors | 8.7.3.1–8.7.3.3 – 5000-126 | no – hardware / certificate |
| N-08 | Thang xuyên sàn tách khối (podium) / Stair through a podium slab | VN: Khi dùng sàn chịu lửa 3 giờ để tách hai khối nhà, bao che thang bộ, dốc, thang cuốn, hộp kỹ thuật xuyên sàn đó: ≥ 2 giờ; hoặc nếu tường phía dưới là 3 giờ thì phần phía trên được 1 giờ khi: khối trên không bắt buộc loại I, bao che nối < 4 tầng, cửa phía trên ≥ 1 giờ. EN: Stair enclosures through the 3-hour separating slab: ≥ 2 h, or 1 h above with the listed conditions. | ≥ 2 h, or 1 h above (conditions) | Podium buildings using 7.4.3.6.5 | 7.4.3.6.5 (3) – 5000-112 | partly – wall Fire Rating above / below the separating floor (which floor is the separation: input) |
| N-09 | Thang gỗ khối / Mass-timber stairs | VN: Nhà loại IV (gỗ khối): bậc và cổ bậc được làm bằng gỗ khối đặc. Bao che lối ra, hộp thang máy, hộp kỹ thuật: theo chiều cao nhà – gỗ khối được dùng tới 180 ft (54,9 m) / 85 ft (25,9 m) tùy nhánh; 180–270 ft (54,9–82,3 m) phải vật liệu không cháy hoặc hạn chế cháy; 85–180 ft một phần cấp chịu lửa do tấm thạch cao. EN: Type IV mass-timber limits for stair treads / risers and exit enclosures as listed. | 54.9 m / 25.9 m / 82.3 m limits | Type IV (mass timber) buildings | 7.2.5.6.1.1 (4)–(5), 7.2.5.6.1.2 (3)–(4), 7.2.5.6.6.1 – 5000-104 | no – material and construction type (inputs) |
| N-10 | Phương án tính năng / Performance-based option | VN: Khi thiết kế theo phương án tính năng (Chương 5), vẫn phải giữ các yêu cầu quy định cho thang bộ 11.2.2 (trừ một số mục), bảo vệ (11.1.8), giật cấp (11.1.7), dốc (11.2.5), chiếu sáng và chỉ dẫn lối thoát (11.8–11.10). EN: The performance-based option still requires the prescriptive stair, guard, ramp, lighting and marking rules of Chapter 11 (with listed exceptions). | — | Performance-based designs only | 5.3.2 – 5000-87 | no – scope note (content in Chapter 11, missing) |

## Thiếu trong PDF / Missing from this PDF (referred to, not included → `[Chờ bổ sung]`)
The PDF names these Chapter 11 clauses but does not contain them, so their values are not known here:
- 11.1.3.2 exit enclosures (fire rating of escape-stair enclosures) — from 8.12.1.5 (4).
- 11.1.7 changes in level; 11.1.8 guards — from 5.3.2.
- 11.2.1 doors; 11.2.2 stairs, incl. 11.2.2.3 (stair used for roof access) and 11.2.2.5.x, 11.2.2.7.x (named in 5.3.2) — from 4.6.3, 5.3.2.
- 11.2.5 ramps; 11.2.9 fire escape ladders; 11.2.11 alternating tread devices — from 4.6.3, 5.3.2.
- 11.3 capacity of means of egress (stair width per person); 11.5.2 impediments to egress — from 5.3.2.
- 11.8 illumination, 11.9 emergency lighting, 11.10 marking of means of egress — from 5.3.2.
- Chapter 12 accessibility; 49.5 indoor space dimensions (headroom) — from 5.3.4, 5.3.5.4.
- Rest of 8.12 after 8.12.3 (atrium) — PDF ends mid-clause.

## So với QCVN 06 / QCVN 05 / How this fits
Facts only; the user decides which code governs (`Cần xác nhận lại`).
| Topic | QCVN 06 | QCVN 05 | NFPA 5000 (this PDF) |
|---|---|---|---|
| Riser / tread / width / handrails / guards | Q19–Q37 | Q5-01–Q5-17 | Chapter 11 – not in the PDF |
| Stair enclosure fire rating | Table 4: inner walls REI 120 / 90 / 60 / 45 by fire-resistance degree | — | Floor-opening enclosures 2 h (≥ 4 stories) / 1 h; exit enclosures per 11.1.3.2 (missing) |
| Stair door rating | EI 60 / 30 / 15 by degree (Q10) | — | Door 1½ h in 2 h shaft wall; 1 h in 1 h wall |
| Roof access by stair | 6.7 roof exits (door ≥ 0.75 × 1.5 m) | — | Required for low-slope roofs on ≥ 4 stories or ≥ 12 m; ≥ 1 by stair |

## Cách một bản kiểm tra đọc mô hình / How a check would read the model
Read-only (no transaction). API names must be tried on a test copy first (`Cần xác nhận lại` for each).
| ID | Reading |
|---|---|
| N-01, N-02 | Roofs: slope parameter < 3:12 (14.04°); highest roof level − ground level ≥ 12 m; roof area sum ÷ 9300 m² → accesses needed. |
| N-03 | At least one `Stairs` whose top level (`STAIRS_TOP_LEVEL_PARAM`, name `Cần xác nhận lại`) is the roof level. |
| N-05 | Walls bounding each stair room: `FIRE_RATING` ≥ 2 h when the stair connects ≥ 4 stories, else ≥ 1 h (value format of the office parameter `[Chờ bổ sung]`). For exit stairs: `[Chờ bổ sung]` (11.1.3.2). |
| N-06 | Each door hosted in a stair-room wall: wall 2 h → door ≥ 1½ h (90 min); wall 1 h → door ≥ 1 h. |
| N-08 | Input: which floor is the 3-hour separation; stair-room walls below / above it vs 2 h / 1 h. |

## Cần người đánh giá / Rules needing a human judgement
- N-04, N-07 door hardware and labels; N-09 construction type and materials; N-10 whether the design is performance-based.
- Whether NFPA 5000 applies to the project at all, and which code governs where it differs from QCVN 06.
- How "stories" and "grade plane" are counted for N-01 (NFPA definitions differ from QCVN 06 "chiều cao PCCC").

## Đếm / Count
10 rules (N-01–N-10): **1 `yes`**, **5 `partly`**, **4 `no`** → 6 rules where a Revit model can check all or part of the rule.
- yes: N-06
- partly: N-01 N-02 N-03 N-05 N-08
- no: N-04 N-07 N-09 N-10
The main stair rules of NFPA 5000 (Chapter 11) are **not** in this PDF: `[Chờ bổ sung]` until the user provides the full code.
