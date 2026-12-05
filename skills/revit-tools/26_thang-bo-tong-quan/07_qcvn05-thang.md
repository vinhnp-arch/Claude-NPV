# 07 QCVN 05 – quy định cho thang bộ / QCXDVN 05:2008 stair rules · v0.1, 2026-11-27

Second rule source for the later read-only Revit stair check (`27_kiem-tra-thang\`), next to `06_qcvn06-thang.md`.
QCVN 06 covers fire safety (escape stairs); QCVN 05 covers everyday safety of use (steps, headroom, handrails, guards).
Read-only knowledge: nothing here changes a model. Status: **draft, `Cần xác nhận lại`** until the user checks it.

## Nguồn / Source
- File: `C:\Users\vinhn\Desktop\for AI\TIêu chuẩn\QCVN-05-2008.pdf` (8 pages, Letter; added by the user 2026-11-27).
- Title on the cover: **QCXDVN 05:2008/BXD** – "Nhà ở và công trình công cộng – An toàn sinh mạng và sức khoẻ"
  (Dwellings and Public Buildings – Occupational Health and Safety). Issued by Quyết định 09/2008/QĐ-BXD, 06/06/2008 (p2).
- **Excerpt only.** The PDF holds the cover and printed pages 2, 10, 11, 12, 13, 14 and 26. Missing: chapter 1–2, section 3.1
  (general rules referred to by 3.2.2), the rest of 3.4.3 after p14 (guards for pedestrians, cut off mid-sentence), and chapters 4–6.
  Anything that would be on the missing pages: `[Chờ bổ sung]`.
- Whether QCXDVN 05:2008 is still in force, or replaced / amended, for the office projects: **`Cần xác nhận lại`** (the PDF does not say).
- The PDF text layer uses old Vietnamese fonts (VnArial) and comes out garbled, so every value below was read from the **page images**.
- Page numbers below = **printed** page numbers (PDF page 3 = p10 … PDF page 7 = p14, PDF page 8 = p26).
- Clause text is summarised; short quotes only. Nothing was filled from memory.

## Từ ngữ / Terms (3.3, p10)
| Term | Meaning in QCVN 05 |
|---|---|
| Cầu thang / Stair | Part with steps, landings (chiếu tới) and maybe intermediate landings (chiếu nghỉ) for moving between levels |
| Cầu thang xoắn / Spiral stair | Stair built around a column or an open centre |
| Vế thang / Flight | Part of a stair with continuous steps |
| Bản bậc vát / Winder (tapered tread) | Tread whose nosing is not parallel to the nosing or edge of the landing above it |
| Chiều cao bậc (H) / Riser height | Height between adjacent steps |
| Chiều rộng bậc (B) / Tread going | Horizontal size from front to back of a tread **minus the part the tread above overlaps**, i.e. nosing to nosing (Hình 3.1, p11) |
| Đường dốc / Ramp | Slope steeper than 1:20 for people and vehicles between levels |

## Bảng quy định / Rules table

| ID | Chủ đề / Topic | Quy định (VN) / Rule (EN) | Giá trị / Value | Áp dụng cho / Applies to | Điều – trang / Clause – page | Kiểm tra trên mô hình / Model check |
|---|---|---|---|---|---|---|
| Q5-01 | Kích thước bậc / Riser & tread limits | VN: Mọi bậc thang thỏa Bảng 3.1: công trình công cộng H ≤ 180 mm, B ≥ 280 mm (sàn một tầng < 100 m² cho phép B ≥ 250 mm); nhà ở H ≤ 190 mm, B ≥ 250 mm. Thang cho người khuyết tật theo quy chuẩn tiếp cận riêng. EN: Public buildings: riser ≤ 180, going ≥ 280 (≥ 250 if one floor < 100 m²); dwellings: riser ≤ 190, going ≥ 250. | Public: H ≤ 180, B ≥ 280 (250); dwelling: H ≤ 190, B ≥ 250 (mm) | All stairs | 3.4.1.1 a) – p10; Bảng 3.1 – p11 | yes – actual riser height and tread depth vs building use input (public / dwelling; floor area < 100 m²) |
| Q5-02 | Công thức bước / Step formula | VN: 2H + B không nhỏ hơn 550 mm và không lớn hơn 700 mm (trừ thang mầm non, Q5-03). EN: 2 × riser + going between 550 and 700 mm. | 550 ≤ 2H + B ≤ 700 mm | All stairs except kindergartens | 3.4.1.1 a) – p10 | yes – from riser height and tread depth |
| Q5-03 | Thang mầm non / Kindergarten | VN: Cầu thang trong cơ sở giáo dục mầm non có chiều cao bậc tối đa 120 mm. EN: Kindergarten stairs: riser ≤ 120 mm. | H ≤ 120 mm | Kindergartens | 3.4.1.1 b) – p10 | yes – riser height (needs building use input) |
| Q5-04 | Lối đi giữa hàng ghế / Aisles between seat rows | VN: Công trình tập trung đông người: độ dốc lớn nhất lối đi giữa các hàng ghế 35°. EN: Assembly buildings: aisle between seat rows ≤ 35°. | ≤ 35° | Assembly halls with stepped seating | 3.4.1.1 d) – p10 | partly – stepped aisles modelled as stairs: riser ÷ tread; as floors: by a person |
| Q5-05 | Cách đo bậc, bậc hở / How steps are measured; open risers | VN: Kích thước bậc đo theo Hình 3.1: B đo từ mũi bậc này đến mũi bậc kia. Bậc không có cổ bậc (bậc hở) phải trùm lên nhau ít nhất 16 mm. EN: Going is measured nosing to nosing; open-riser treads overlap ≥ 16 mm. | Overlap ≥ 16 mm | Open-riser stairs | 3.4.1.1 c) – p10; 3.4.1.2 a) – p11; Hình 3.1 – p11 | partly – open risers and nosing length from the stair type; whether Revit tread depth equals QCVN 05 "B" `Cần xác nhận lại` |
| Q5-06 | Mặt bậc phẳng / Level treads | VN: Mặt bậc thang phải ngang phẳng. EN: Treads must be level and flat. | — | All stairs | 3.4.1.2 a) – p11 | no – construction / finish |
| Q5-07 | Bậc hở có trẻ em / Open risers, children | VN: Cầu thang bậc hở có trẻ dưới 5 tuổi sử dụng: khe hở không cao quá 100 mm. EN: Where children under 5 use open-riser stairs, the gap ≤ 100 mm. | Gap ≤ 100 mm | Buildings used by children under 5 | 3.4.1.2 b) – p11 | partly – riser height minus tread thickness for open-riser types; "children use it" is an input |
| Q5-08 | Chiều cao thông thủy / Headroom | VN: Chiều cao thông thủy cầu thang và lối đi ≥ 2 m, đo thẳng đứng từ đường mũi bậc và từ mặt chiếu tới/chiếu nghỉ (Hình 3.2). EN: Clear headroom ≥ 2 m above the nosing line and above landings. | ≥ 2.0 m | All stairs and passages | 3.4.1.3 – p11; Hình 3.2 – p12 | partly – find floors, beams, stairs, ducts above the nosing line / landings closer than 2 m |
| Q5-09 | Chiếu tới, chiếu nghỉ / Landings | VN: Chiều dài và chiều rộng mỗi chiếu tới, chiếu nghỉ ít nhất bằng chiều rộng nhỏ nhất của vế thang. EN: Every landing's length and width ≥ the smallest flight width. | Length and width ≥ min flight width | All stairs | 3.4.1.4 a) – p12 | yes – landing footprint both ways vs run widths |
| Q5-10 | Chiếu phẳng / Level landings | VN: Chiếu tới, chiếu nghỉ cần phải ngang phẳng. EN: Landings must be level. | — | All stairs | 3.4.1.4 b) – p12 | no – construction (Revit landings are flat) |
| Q5-11 | Bậc vát / Winders | VN: Đo chiều rộng bậc vát: vế < 1 m đo ở giữa bậc; vế ≥ 1 m đo tại hai điểm cách hai bên 270 mm; tại đó phải thỏa 3.4.1.1. Bậc vát rộng nhỏ nhất 50 mm (chỗ hẹp). Thang có cả bậc thẳng và bậc vát: bậc vát không nhỏ hơn bậc thẳng. Chiều dài chiếu nghỉ đo ở đường tâm (Hình 3.3). EN: Winder going measured mid-tread (flight < 1 m) or 270 mm from each side (≥ 1 m), must meet Q5-01/Q5-02; ≥ 50 mm at the narrow end; winders not narrower than the straight treads. | 270 mm points; narrow end ≥ 50 mm | Stairs with winders | 3.4.1.5 a) – p12; Hình 3.3 – p13 | partly – winder / sketched runs: tread geometry at the measuring points. On escape routes QCVN 06 Q27/Q28 is stricter |
| Q5-12 | Thang xoắn hẹp / Tight spiral stair | VN: Thang trong khu vực chật hẹp phục vụ không quá một phòng có người sử dụng được phép có bậc nhỏ hơn yêu cầu quy chuẩn. EN: A spiral stair in a tight space serving at most one occupied room may have smaller treads. | — (exemption) | Spiral stairs | 3.4.1.5 b) – p12 | no – needs a person to confirm the use |
| Q5-13 | Tay vịn / Handrails | VN: Vế thang rộng dưới 1 m: tay vịn ít nhất một bên; rộng hơn 1 m: hai bên (một bên là tường thì được không có tay vịn ở bên tường). EN: Flight < 1 m: handrail on at least one side; > 1 m: both sides, except a wall side may have none. | < 1 m → 1 side; > 1 m → 2 sides | All stairs | 3.4.1.6 – p13 | partly – count railings per run; wall side needs walls along the run. Flight exactly 1.0 m: the text says "dưới 1 m" and "rộng hơn 1 m" → `Cần xác nhận lại` |
| Q5-14 | Tay vịn kéo dài / Handrail extension | VN: Công trình công cộng hoặc có người khuyết tật sử dụng: tay vịn kéo dài phủ hết hai bậc cuối cùng. EN: Public buildings / buildings used by disabled people: handrail covers the last two steps. | Over the last 2 steps | Public buildings; accessible buildings | 3.4.1.6 – p13 | partly – railing path end vs run end (extension length beyond "two last steps" not given) |
| Q5-15 | Lan can cạnh hở / Guards on open edges | VN: Vế thang, chiếu tới, chiếu nghỉ phải có lan can bảo vệ ở các cạnh hở. EN: Flights and landings need guards on open edges. | — | All stairs | 3.4.1.7 a) – p13 | partly – railings along run / landing edges not against a wall |
| Q5-16 | Lan can có trẻ em / Child-safe guards | VN: Công trình có trẻ dưới 5 tuổi lui tới: khe hở lan can không lọt quả cầu đường kính 100 mm; không có cấu tạo để trẻ dễ trèo qua. EN: Where children under 5 go: no gap passes a 100 mm sphere; not climbable. | Gap < 100 mm sphere | Buildings used by children under 5 | 3.4.1.7 b) – p13 | partly – baluster spacing from railing type; "not climbable" by a person |
| Q5-17 | Chiều cao lan can / Guard height | VN: Bảng 3.2 – nhà ở, cơ quan, trường học, công sở, công trình công cộng: lô gia và sân thượng từ 9 tầng trở lên 1400; vế thang, đường dốc 900; vị trí khác 1100. Nơi tập trung đông người: 530 mm trước ghế ngồi cố định 800; vế thang, đường dốc 900; vị trí khác 1100. EN: Minimum guard heights as listed. | Flight / ramp ≥ 900; other ≥ 1100; loggia / roof terrace from 9 floors ≥ 1400; 530 mm in front of fixed seats ≥ 800 (mm) | All guards | 3.4.1.7 c) – p14; Bảng 3.2 – p14 | yes – railing top height on runs ≥ 900. Whether a stair **landing** counts as "vế thang" (900) or "vị trí khác" (1100), and where height is measured from: `Cần xác nhận lại` |
| Q5-18 | Độ dốc đường dốc / Ramp slope | VN: Độ dốc lớn nhất của đường dốc ≤ 1:12 công trình công cộng; ≤ 1:10 nhà chung cư. EN: Ramp slope ≤ 1:12 public, ≤ 1:10 apartment buildings. | ≤ 1:12 / ≤ 1:10 | Ramps | 3.4.2.1 – p14 | yes – ramp rise ÷ run |
| Q5-19 | Thông thủy đường dốc / Ramp headroom | VN: Đường dốc, chiếu tới, chiếu nghỉ có chiều cao thông thủy tối thiểu 2 m. EN: Ramp and landing headroom ≥ 2 m. | ≥ 2.0 m | Ramps | 3.4.2.2 – p14 | partly – as Q5-08 |
| Q5-20 | Mặt đường dốc / Ramp surface | VN: Không có vật cản cố định; bề mặt chống trượt. EN: No fixed obstacles; slip-resistant surface. | — | Ramps | 3.4.2.3 – p14 | no – finish / site |
| Q5-21 | Tay vịn đường dốc / Ramp handrails | VN: Dốc rộng < 1 m: tay vịn ít nhất một bên; rộng hơn: hai bên; nối hai cao độ chênh < 600 mm không bắt buộc. Cao tay vịn 900–1000 mm, chắc, nắm chặt được. Dốc cho người khuyết tật theo quy chuẩn tiếp cận. EN: Ramp handrails as listed; height 900–1000 mm; none required if rise < 600 mm. | H 900–1000 mm; rise < 600 mm exempt | Ramps | 3.4.2.4 – p14 | partly – railings on ramp, top height; grip by a person |
| Q5-22 | Lan can đường dốc / Ramp guards | VN: Đường dốc, chiếu tới, chiếu nghỉ có lan can che chắn tại cạnh hở như cầu thang. EN: Ramps and their landings need guards on open edges, as stairs. | As Q5-15, Q5-17 | Ramps | 3.4.2.5 – p14 | partly – as Q5-15 |
| Q5-23 | Lan can người đi bộ / Pedestrian guards | VN: Phải có lan can chắn các cạnh trống của sàn, ban công, lô gia, mái (kể cả giếng trời và lỗ mở khác) và nơi khác có người đi lại; ga ra ô tô … (đoạn sau bị cắt, trang 15 không có trong PDF). EN: Guards at open edges of floors, balconies, loggias, roofs, light wells and openings; garage part and the rest `[Chờ bổ sung]`. | `[Chờ bổ sung]` | Stairwell openings, voids | 3.4.3.1 a) – p14 (rest missing) | partly – open edges of the stairwell floor opening without a railing |
| Q5-24 | Cách âm tường thang / Stair wall sound insulation | VN: Bảng 7.1 dòng 5: tường, vách giữa các căn hộ, giữa phòng ở của căn hộ với cầu thang, phòng đệm, sảnh: chỉ số cách âm không khí ≥ 45 dB. EN: Walls between an apartment's rooms and the stair / lobby: airborne ≥ 45 dB. | ≥ 45 dB airborne | Apartment buildings | 7.2, Bảng 7.1 – p26 | partly – only if wall types carry a sound-rating parameter (name `[Chờ bổ sung]`) |
| Q5-25 | Cách âm cửa ra thang / Door sound insulation | VN: Bảng 7.1 dòng 8: cửa đi hướng ra cầu thang, sảnh, hành lang ≥ 20 dB cách âm không khí. EN: Doors opening onto the stair, lobby, corridor: airborne ≥ 20 dB. | ≥ 20 dB airborne | Apartment buildings | 7.2, Bảng 7.1 – p26 | partly – only if door types carry a sound-rating parameter (name `[Chờ bổ sung]`) |

## So với QCVN 06 / How this fits with QCVN 06 (`06_qcvn06-thang.md`)
Facts only; which value governs a project is for the user / designer (`Cần xác nhận lại`). A check could report both.
| Topic | QCVN 06 (escape stairs) | QCVN 05 (all stairs) | Note |
|---|---|---|---|
| Riser | Q25: 50–220 mm | Q5-01: ≤ 180 public, ≤ 190 dwelling; Q5-03: ≤ 120 kindergarten | QCVN 05 is tighter |
| Tread / going | Q24: ≥ 250 mm (exceptions 220 / 120) | Q5-01: ≥ 280 public (250 if floor < 100 m²), ≥ 250 dwelling | QCVN 05 is tighter for public buildings |
| Step formula | Tài liệu không đề cập | Q5-02: 550 ≤ 2H + B ≤ 700 mm | New |
| Headroom | Q38: no projections below 2.2 m in enclosures; Q39: 2 m on horizontal parts | Q5-08: ≥ 2 m above the nosing line and landings | Fills the 06 gap "general stair headroom" |
| Landings | Q29: width ≥ flight width; Q31: intermediate ≥ 1.0 m | Q5-09: length **and** width ≥ smallest flight width | Partly fills the 06 gap "U-landing length" |
| Handrails | Q33: railing where rise > 450 mm; Q34: on flights and landings, size "per other standards" | Q5-13, Q5-14: sides by flight width, extension over last 2 steps | Fills the 06 gap; stair handrail **height** still not given (ramp only: 900–1000) |
| Guard height | Kind 3 stairs and N1 approaches 1.2 m; roof ladder landing 0.6 m | Q5-17: flights 900, other places 1100, high loggias 1400 | Fills the 06 gap "internal guard height" |
| Baluster gaps | Tài liệu không đề cập | Q5-16: 100 mm sphere where children under 5 go | Only for children under 5 |
| Winders / curved | Q27, Q28: banned on escape routes except 3.4.4; ≤ 3 winders per turn | Q5-11: how to measure; ≥ 50 mm narrow end | QCVN 06 limits apply on escape routes |
| Flight gap | Q37: ≥ 75 mm (N2 > 75 m: 100 mm) | Tài liệu không đề cập (in the pages given) | — |

## Cách một bản kiểm tra đọc mô hình / How a check would read the model
Read-only (no transaction). API names must be tried on a test copy first (`Cần xác nhận lại` for each). Revit stores feet → convert to mm.
**Inputs not in the model** (ask once; parameter names `[Chờ bổ sung]`): building use for Bảng 3.1 / 3.2 (public, dwelling, kindergarten,
assembly), whether one floor is < 100 m², whether children under 5 use the building, whether disabled people use it, number of floors (for 1400 mm).
| ID | Reading |
|---|---|
| Q5-01 | `Stairs.ActualRiserHeight` ≤ 180 / 190 mm; `Stairs.ActualTreadDepth` ≥ 280 / 250 mm by the use input. Check that Revit tread depth = nosing-to-nosing going (nosing not added) `Cần xác nhận lại`. |
| Q5-02 | 2 × `ActualRiserHeight` + `ActualTreadDepth` between 550 and 700 mm (skip when use = kindergarten). |
| Q5-03 | Use = kindergarten → `ActualRiserHeight` ≤ 120 mm. |
| Q5-04 | Stairs inside rooms marked as assembly seating: atan(riser ÷ tread) ≤ 35°. |
| Q5-05 | Run type without risers (`StairsRunType.HasRisers` = false, name `Cần xác nhận lại`) → nosing length / tread overlap ≥ 16 mm from the stair / tread type. |
| Q5-07 | Children input = yes and open risers → riser height − tread thickness ≤ 100 mm. |
| Q5-08 | Along each run, points on the nosing line every tread and on each landing: look upward (e.g. `ReferenceIntersector` against floors, beams, stairs, ducts) → hit closer than 2.0 m is flagged. Method `Cần xác nhận lại`. |
| Q5-09 | Each landing footprint (`StairsLanding.GetFootprintBoundary()`): both plan sizes ≥ smallest `StairsRun.ActualRunWidth` of the stair. |
| Q5-11 | Winder / sketched runs: tread going at mid-width (run width < 1 m) or at 270 mm from each side (≥ 1 m) meets Q5-01/Q5-02; narrow end ≥ 50 mm. |
| Q5-13 | Railings with `Railing.HostId` = the stair, grouped by side of each run; run width > 1 m → 2 sides unless a wall runs along that side. |
| Q5-14 | Public / accessible input → railing path reaches at least past the last 2 treads at each end of the run. |
| Q5-15, Q5-22 | Run / landing edges with no wall and no railing within `[Chờ bổ sung]` mm → flagged. |
| Q5-16 | Children input = yes → baluster spacing from the railing type (`[Chờ bổ sung]`) < 100 mm. |
| Q5-17 | Railing type `TopRailHeight` (`RailingType.TopRailHeight`) ≥ 900 mm on runs and ramps; other places ≥ 1100 mm; landings basis `Cần xác nhận lại`. |
| Q5-18 | Ramps (category Ramps): rise ÷ horizontal length ≤ 1/12 (public) or 1/10 (apartment). Parameter names `Cần xác nhận lại`. |
| Q5-19 | As Q5-08 on ramps and their landings. |
| Q5-21 | Ramp width < 1 m → ≥ 1 railing; wider → 2; rise < 600 mm exempt; top height 900–1000 mm. |
| Q5-23 | Floor openings around the stair (shaft / opening edges) without a railing → flagged; rest of the clause `[Chờ bổ sung]`. |
| Q5-24, Q5-25 | Wall / door types around the stair room: sound-rating parameter ≥ 45 / 20 dB, if the office uses such a parameter (`[Chờ bổ sung]`). |

## Cần người đánh giá / Rules needing a human judgement
- Q5-06, Q5-10 level treads and landings; Q5-20 obstacles and slip resistance (construction / finish).
- Q5-12 whether a tight spiral stair really serves only one room.
- Q5-16 "not climbable"; Q5-21 handrail is firm and graspable.
- Building-use inputs for Q5-01/Q5-03/Q5-04/Q5-17 and the children / disabled-use flags for Q5-07, Q5-14, Q5-16.
- Q5-13 flight exactly 1.0 m wide; Q5-17 landing guard height (900 or 1100) and measuring point.
- Which code governs where QCVN 05 and QCVN 06 differ (riser, tread).

## Tài liệu không đề cập / Not in the pages given (do not invent)
- Number of risers per flight (min / max) — not in QCVN 06 either.
- Handrail height on **stairs** (only ramps: 900–1000 mm, Q5-21); handrail extension length beyond "the last two steps".
- Gap between flights; nosing size; slip resistance values.
- Accessible stairs and ramps: referred to the accessibility code ("Quy chuẩn xây dựng công trình đảm bảo cho người tàn tật tiếp cận sử dụng"), not in this PDF.
- Missing pages (rest of 3.4.3 guards, other chapters): `[Chờ bổ sung]` — ask the user for the full document if needed.

## Đếm / Count
25 rules (Q5-01–Q5-25): **6 `yes`**, **15 `partly`**, **4 `no`** → 21 rules where a Revit model can check all or part of the rule.
- yes: Q5-01 Q5-02 Q5-03 Q5-09 Q5-17 Q5-18
- no: Q5-06 Q5-10 Q5-12 Q5-20
- partly: all others.
