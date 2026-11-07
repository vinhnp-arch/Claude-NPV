# 04 — Layout guide (hướng dẫn dàn trang)

> Written 2026-11-02 from the user's finished sets and answers. Sources:
> - `E:\NPV\HGC\1510 Xuat File\CT1\07.Chi tiet loi thang.pdf` — **lift lobby** (cụm thang máy), 22 sheets A.07.0A–A.07.19
> - `E:\NPV\HGC\1508 Xuat File\CT1\PDF\CT1 TB.pdf` — **stairs** (thang bộ), 21 sheets A.08.0A–A.08.16
>
> Marks: `Cần xác nhận lại` = Claude's reading, not confirmed; `[Chờ bổ sung]` = still to be given.
> Status: built in Dàn trang 2.13 (2026-11-02) for new sheets without a saved preview layout. Not yet built: overflow to another sheet inside one run, `TẦNG 5A-21; 24-30` (merging non-adjacent runs).

## 1. The sheet is split into cells
- One view per cell. Cells are separated by **dashed lines** drawn on the sheet (user, Q1).
  - Line style: Revit's hidden line style `<Hidden>` (user, 2026-11-02).
- An empty cell is closed with a **diagonal dashed line** (seen on A.07.05).
- **Cell size depends on the view** (user, Q2): a big plan gets a big cell (A.08.04: HẦM 3 + HẦM 2 with the lift lobby takes the left half), narrow plans share equal small cells (A.08.05: 3 columns × 2 rows). Lift lobby plans are big: 2 × 2 cells (A.07.01, A.07.05).
- Nothing may leave the drawing frame (ACD.05.01 sections ran off the top).

## 2. View titles
- Keep the viewport type in use now (user, Q3). In the PDFs the title is underlined, under the bottom-left of the view, with the scale under it (`TL: 1:50`, `TL 1/75`).
- Grid bubbles, dimensions and tags of a view stay inside its own cell; a title must not touch the next view.

## 3. Location plan (MẶT BẰNG VỊ TRÍ)
- Small box: building outline, the stair / core highlighted, underlined title `MẶT BẰNG VỊ TRÍ`.
- **Usually top right** of the drawing area (user, Q4); top left on some sheets (A.08.01, A.08.04, A.07.xx) — used when the top right is taken by a big view (`Cần xác nhận lại`).

## 4. Notes legend (GHI CHÚ TƯỜNG XÂY / HOÀN THIỆN SÀN / TRẦN, symbols)
- **Placement depends on the legend's shape** (user, Q5):
  - tall and narrow (lift lobby, A.07.xx) → a full-height column next to the title block;
  - wide and low (stairs A.08.02) → a strip along the top, beside the location plan;
  - block (stairs A.08.04 / A.08.05) → the largest free cell.

## 5. Plans and sections
- Sections go **next to the plans when there is room**, otherwise **on their own sheet** (user, Q6: the TB set put them on their own sheet because there was no room). Never squeezed or off the frame.
- Stairs have **no ceiling plan** (ceiling = bare concrete, `CT-01`); lift lobby: walls+floor and ceiling on **separate** sheets in the 07 set, but the user keeps them **on one sheet** in the tool (2026-11-02).

## 6. Scale and fitting
- **Scale = best fit** (user, Q9): the largest standard scale at which the views fit their cells.
- **When views don't fit, move views to another sheet before shrinking** (user, Q10).
- The two together (user confirmed 2026-11-02): the preset's scale is the smallest allowed (stairs 1:50, lift lobby 1:75 in the PDFs); the tool may go **bigger** (e.g. 1:40) when there is room, never smaller; if the views don't fit at the preset scale, a new sheet is started.
- Standard scales to choose from (user OK 2026-11-02): 1:20, 1:25, 1:30, 1:40, 1:50, 1:75, 1:100.

## 7. Names (sheets and typical floors)
- Plan-type words per preset (user, Q7 OK):
  - stairs: `MẶT BẰNG THANG ST2 HẦM 3-TẦNG 1`, sections `MẶT CẮT THANG ST2 TẦNG 5A- TẦNG MÁI`;
  - lift lobby: `MẶT BẰNG TƯỜNG, SÀN CỤM THANG LT1 …`, ceiling `MẶT BẰNG TRẦN …`.
- Typical floors (user, Q8 OK): runs with gaps `TẦNG 5A-21; 24-30` (semicolon); two identical floors `HẦM 3 + HẦM 2`.
- View titles follow the same words: `MẶT BẰNG THANG ST2 TẦNG 5A-21; 24-30`.

## 8. Sheet order (both sets)
- General sheets first (`…0A` CHI TIẾT ĐIỂN HÌNH, `…0B` CHI TIẾT CHUNG), then per stair / core: plans (low → high), then sections.
- Stairs: `A.08.04` plans HẦM 3–TẦNG 1, `A.08.05` plans TẦNG 2–MÁI, `A.08.06` sections HẦM 3–TẦNG 3, `A.08.07` sections TẦNG 5A–MÁI.

## Open points
- None (2026-11-02). Location plan top left vs top right (§3) and legend placement by shape (§4) are Claude's readings of the PDFs; to be checked on the first sheets the tool makes.
