# 22 Chi tiết thang máy (v0.2, 2026-11-16: + annotation)

Lift door details and the detail sheet, made from the office DWG detail
`Xref-Chi tiết chung thang máy.dwg` (sheet A.07.0C, CT1, Archivina). Agent runs only; no button yet.
Tested on `TEST PROJECT.rvt` (new project from the company template, two test shafts). **Not yet run on a
real project** (`Cần xác nhận lại`).

## What it makes
1. **2.5D door surround family** `AV_TM_KhuonCua_<lift>` (`TM` typical / fire lift, `TMR` garbage lift):
   face-based Generic Model with **no solids**, only symbolic lines on three planes, so it shows
   - in **plan**: the jamb lining through the opening reveal (CHI TIẾT 1),
   - in **section 2-2**: the head under the lintel with the 35x35 boxes and the striped panel (CHI TIẾT / CHI TIẾT 2),
   - in **elevation**: frame, door and stripes;
   nothing in 3D. Family origin = opening centre on the top line of the surround (CH 2650 typical, 2450 garbage),
   because the door hole has no wall face.
2. **Views** per placed surround (`<label> - <title>` as on A.07.0C): plan callout MẶT CẮT 1-1 (1:25, template 6.1),
   section MẶT CẮT 2-2 (1:25, template 6.2), elevation (1:25, no template: 2.4.1 is 1:50),
   details at the DWG scales (no template): typical CHI TIẾT KHUÔN CỬA / CHI TIẾT / CHI TIẾT 1 at 1:10,
   garbage CHI TIẾT 2 / CHI TIẾT 1 at 1:5.
3. **Sheet** CHI TIẾT CHUNG THANG MÁY: one band per lift door, main views left to right, details stacked on the right,
   spare width spread evenly, titles at Sắp xếp trang's standard place. Grids, levels and the marks of other views are
   hidden in these views (only hidden, nothing deleted), because they run past the crop and stretch the viewport boxes.

4. **Annotation** (v0.2, 2026-11-16, `13_annotate.py`, lib `av_tm_annotate.py`):
   - **Dimensions**: the DWG's 35 chains (`av_tm_family.DIM_CHAINS`, read from the layout's dimensions), type
     `AV_Dim 2.2mm_Cut dim 4mm`, on **named Strong reference planes** inside the family (`AV_TM_<axis>_<value>`,
     stretched with the sizes; on a redraw planes are moved, never deleted, so the dimensions stay attached).
   - **Level marks** SFL / FFL / CH (texts as the DWG, values from the sizes; CH from input `ch`, default 2650):
     triangle + line + text, because the template has no level-mark family (`Cần xác nhận lại`).
   - **Numbered notes** 1–9: boxed number (`AV_TM_Text 2.2mm_Arial_Box`, made from `AV_Text 2.2mm_Arial`) + leader at
     the DWG's places (`12_notes.json`, from `11_extract_notes.py`).
   - **Note list** on the sheet, under the widest main view with room (main views are top-aligned in their band).
   - Every item carries the extensible-storage mark `AV_TM_Annotation`: a re-run removes only those and draws again.
   - Run 2026-11-16 on TEST PROJECT: 35 dims, 10 level marks, 20 notes, 2 note lists, 4 s; re-run = no duplicates.

## Styles (v0.3, 2026-11-16)
The `lift` input picks the style (one family `AV_TM_KhuonCua_<lift>` each):
| lift | Source | Look | Views made |
|---|---|---|---|
| `TM` | A.07.0C | frame strips in the opening, striped inox panel | 1:25 + CHI TIẾT 1:10 |
| `TMR` | A.07.0C | garbage lift | 1:25 + CHI TIẾT 1/2 1:5 |
| `150TH` | `CHI TIET CHUNG THANG MAY 150TH.dwg` A-07.00 | inox cladding 1300, angled jambs through the wall (plan), floor indicator + floor sign, CH 2550 | plan 1:25, elevation + MẶT CẮT 01 1:20, CHI TIẾT ỐP CỬA 1:5 |
| `150TH_T1` | same, floor 1 | as 150TH, door 900, perforated panel up to CH 3550 | + CHI TIẾT 07 / 08 1:10 |

150TH sizes mean: `opening_w` = cladding width at the lobby face (1300), `door_w` = clear door (1100 / 900).
The DWG's 1:25 plan is drawn to 1460 / 1000 / wall 400 (`drawn` in `06_profiles.json`); it is stretched onto the
same sizes as the elevation (`Cần xác nhận lại`: plan and elevation of A-07.00 don't agree).
The wall hole must be at least `opening_w` wide (the straight steel members sit ~13 mm inside it) and reach 2300.
Annotation (2026-11-16): `DIM_CHAINS["150TH" / "150TH_T1"]` (A-07.00 chains, right / top only, as drawn) and
text + leader notes (A-07.00 has no numbered bubbles, note list or level-mark blocks) from
`15_extract_notes_150TH.py` -> `12_notes.json` (`{"text", "at", "tips"}`); the annotation crop widens to fit the
texts. Sheet AV-TM.02 "CHI TIẾT ĐIỂN HÌNH THANG MÁY" (placeholder number): typical band on top, floor-1 band below
without its plan (A-07.00 shows one plan; it did not fit). Run on TEST PROJECT: 19 dims, 7 notes, no overflow.
Finished 2026-11-16: plan 1:25 wall chains on the real walls (`add_wall_dims`: back wall | shaft | front wall, and
side wall | cladding frame ±700 | side wall, as VP3; walls of this model only, a linked shaft is reported) and CT05
"CHI TIẾT ỐP CỬA THANG MÁY" from model space (dims 30 / 400 / 50 / 30 20 / 60, four notes; CT05 draws the left jamb
turned 90°, the tool shows the right jamb upright, so the texts are stacked beside the jamb with the DWG's tips).
Plan stretch keeps the outer 30 mm rigid (`rigid_x` in `drawn.plan`): the 30 mm lobby box stays 30, not 13.
Run: 29 dims, 15 notes, no overflow.
CT05 matched to the user's detail (2026-11-16, "this is not the same detail"): the lobby wall's 20 mm stone on 30 mm
mortar is drawn (outline in the family from `$0$A-Wall`, plan zone +150 mm; hatch as tagged filled regions
`AV_Hatch vua` / `AV_Hatch Da Tu Nhien`, `FINISH_HATCH`), notes on the opening side wrapped ~27 mm (`at_edge`,
`width_mm`), the 60 at a fixed place (`{"edge": -54}` on the chain). `13_annotate` input `gap` (10 for AV-TM.02).
Rigid parts (2026-11-16, "hệ khung thép hộp is 30x30, in the model is drawn as rectangle"): `drawn.plan.rigid`
lists drawn intervals that keep their size in the stretch (`av_tm_family._expand`): X ±670..730 (lobby box + straight
member), ±452..482 (shaft-side box); Z -400..-370 and -30..0 (boxes at both wall faces). Only the free parts between
them take the size change, so every 30x30 box stays square for any opening / door / wall size.
Plan clean-up (2026-11-16, user image of the left jamb: "this part is overlapping", "the x lines are not needed"):
the rigid X parts are now ±660..730, and `split_at_box_corners` (05) adds a vertex to sloped lines passing within
12 mm of a box corner, at the corner's height. The tool moves only line ends, so the inox lines from the shaft box to
the 30x60 box used to cut the lobby box once the opening was narrower. Now they keep the DWG gap (4.5 / 7 mm) at
any size. `drop_lobby_finish` removes the mortar/stone lines on the lobby wall beyond the jamb from the family plan;
d_plan still shows the stone as filled regions.

Steel boxes as a nested family (2026-11-16, user: "the thép hộp should be drawn by family ... customizeable by the
tool"; choice: nested in the surround): `AV_TM_ThepHop_<W>x<D>` = Metric Generic Model, work-plane based, symbolic
rectangle + cross centred on its origin, one family per size, built and loaded into the surround by `ensure_family`
(`_box_family`) and placed on the reference plane `AV_TM_BoxPlane` (the surround's plan plane). Spots in
`05_extract_profiles.BOXES_150` (4 per jamb, mirrored; each keeps its anchor edge), the DWG lines inside them are
dropped. Size inputs `box_khung` (default 30x30) and `box_mat` (default 30x60, lobby-face box); the notes "Thép hộp
...x1mm" / "Hệ khung thép hộp ...x1mm" follow them (`size_key` in 12_notes.json). Checked in TEST PROJECT: the nested
boxes show in the project plan details.
Head sections too (2026-11-16): `SIDE_BOXES_150` (4 frame boxes at the wall faces above the door head / under the
lintel, the 30x60 face box at the head and on the band) and, floor 1, three 20x60 panel rails (`box_tam`, default
20x60 from CT06 "Thép hộp 20x60x1mm"), placed on the reference plane `AV_TM_BoxPlane_Side` (family YZ); in a section
a box shows turned (depth Z = D, height Y = W). Boxes per door: typical 14, floor 1 17. Shown in MẶT CẮT 01/02 and
CHI TIẾT 08.
Clear-up of tagged annotation now finds items by owner view (not visibility): a note outside a crop tightened
since was left as a duplicate. 2026-11-16: the placed 150TH surround was found 110 mm off the opening (not moved by
the tool; the family was unchanged) and was moved back with the user's approval. Not read from A-07.00 (views not built): MẶT CẮT 03, call panel, CHI TIẾT 09,
CT01-CT04, CT06.
CHI TIẾT 07: the DWG writes the edge strips 340 / 410 where they measure 34 / 41 (`Cần xác nhận lại`).
Revit: the floor-1 plan squeezes two box corners -> "Can't keep elements joined"; the family transaction now lets
Revit apply its own fix (unjoin) and reports it in `counts.revit`.

## Sizes (the user's table)
`opening_w, door_w, ffl, door_h, top, wall_t` (mm). Defaults = the DWG (`02_sizes-from-dwg.md`):
typical 1200 / 1000 / 50 / 2100 / 2650 / 300, garbage 1200 / 910 / 50 / 2100 / 2450 / 300.
The DWG lines are **stretched** to the sizes (piecewise: jamb zones and the panel keep their shape, the middle
stretches; the lining stretches with the wall). To change a size: run again, the family is redrawn in place and
the placed doors keep their position. The six sizes are also type parameters (for schedules only).
The structural opening must reach `ffl + door_h + 150` (2300 above SFL in the DWG): the 35x35 boxes sit under the lintel.

## Files
| File | What |
|---|---|
| `01_dwg-read/` | Read-only DWG reading: viewports, dimensions (`dims.json`), flattened line work with block names (`geom.txt`), plots, the LISP / Python used |
| `02_sizes-from-dwg.md` | Every size from the DWG, sourced or `Cần xác nhận lại` |
| `03_setup_test_shafts.py` | Test model only: two shafts with a door opening |
| `04_test_2d_family.py` | Risk test: a 2D-only face-based family shows in plan / elevation / section (passed) |
| `05_extract_profiles.py` | DWG line work -> family coordinates -> `06_profiles.json` (+ `06_profiles.png`) |
| `07_build_family.py` | Agent: build / redraw the families and place them (input `lifts`) |
| `08_make_views.py` | Agent: the views per placed surround (input `doors`) |
| `09_make_sheet.py` | Agent: the sheet (input `bands`) |
| `10_tidy_sheet.py` | Agent: tidy an existing sheet in place (hide grids / extra marks, layout, titles). Superseded by `13` once annotated |
| `11_extract_notes.py` | DWG note bubbles, leaders, level marks, note list -> family coordinates -> `12_notes.json` |
| `12_notes.json` | Notes per view, level marks, note lists (+ `legend_check` when two notes share a text) |
| `14_dwg-read-150TH/` | Read-only reading of the 150TH DWG (viewports, dims, notes, line work with block paths, plots) + `01_compare-with-A07-0C.md` |
| `15_extract_notes_150TH.py` | 150TH text + leader notes -> `12_notes.json` (TM / TMR entries kept) |
| `13_annotate.py` | Agent: families + reference planes, crops, dims, levels, notes, layout, note lists (input `bands`, `ch`) |
| `11_pyrevit/.../lib/av_tm_annotate.py` | Annotation logic (tagging, dims, levels, notes, note list) |
| `11_pyrevit/.../lib/av_tm_family.py` | Family logic (profiles, stretch, draw, load, place) |
| `11_pyrevit/.../lib/av_chi_tiet_thang_may.py` | Views + sheet logic |

## Order of a run
`07` (families + place) -> `08` (views) -> `09` (sheet). All modify runs: dry run first, one undo step each.
Measured on the test model: families 6 s, views 0.4 s, sheet 0.4 s (+ Revit drawing the sheet).

## Rules learnt (agent notes)
- On a vertical wall face the face-based family maps X -> along the wall, Y -> up, Z -> face normal.
- A face-based instance must sit on solid face (not in the door hole): origin on the top line.
- `doc.EditFamily` hands back the user's open Family Editor document if the family is open: the tool refuses
  (`close the Family Editor window of ... first`) instead of editing / closing it.
- The DWG draws the garbage lift wall 340 in section and 300 in plan: `drawn_wall_t` per drawing, defaults 300.
- Collinear overlapping DWG lines are merged (Revit warns "lines overlap" otherwise).
- Viewport boxes grow to grids / view marks that run past the crop even with annotation crop on: hide them.
- Template-controlled scale shows only after a regenerate (the report says 1:100 right after creation).
- The sheet browser organization (TEST PROJECT: `KienTruc_TKBVTC`) hides sheets whose `Lọc Giai Đoạn Hồ Sơ` is empty:
  `09` copies `Lọc Giai Đoạn Hồ Sơ` + `Lọc Thư Mục Sheet` from a lift sheet of the model (or input `sheet_params`).
  AV-TM.01 now sits in TKBVTC → A-4 CHI TIẾT THANG BỘ, TM, ĐƯỜNG DỐC, TS (user report 2026-11-14: "I don't see the sheet").

- Annotation from the DWG: leaders end on the bubble's edge (6.0 mm from a side bubble's insertion, 3.9 above /
  below); level-mark blocks stand 25-30 mm outside their viewport (take the nearest viewport box).
- A 2D-only family can be dimensioned through named reference planes + `FamilyInstance.GetReferenceByName`.
- Crops close to the DWG viewports + annotation crop 18 mm (wider on the side of a level mark) keep the sheet fitting.
- Viewport boxes read inside a run before Revit draws the view can be stale; layout numbers were right after commit.

## Open points (`Cần xác nhận lại`)
- DWG garbage-lift note list: notes **5 and 8** have the same text ("Liên kết bằng keo, băng dính chuyên dụng").
- DWG garbage-lift CH mark sits at the surround top (2450) but reads +2.650: the tool puts CH at the real ceiling.
- Level-mark family: none in the template; replace the line + text mark when the office has one.

## Not done yet (next)
- Door surround section 1-1 (horizontal cut through the panel, 1:10): plan lines of a family show in every plan,
  so it needs a drafting view.
- Corner cladding detail CTG (not part of the door surround).
- Solid fills from the DWG (lines only so far).
- Walls not parallel to the project axes (callouts are axis-aligned in v1).
- Button + window (after a sketch the user OKs); sheet number / name from `references/02_naming.md` (placeholder `AV-TM.01`).
