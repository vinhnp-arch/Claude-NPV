# 26 Thang bộ – tổng quan (stair knowledge base) · v0.1, 2026-11-27

The shared "overall understanding" of stairs used by the stair agent `E:\AI\.claude\agents\thang-bo.md`.
The agent reads this section first, then hands each job to its own section. Each job is trained separately.
Revit only (pyRevit agent), Revit 2027. Status: **being built** (`Cần xác nhận lại` until the user checks it).

## What is here
| File / folder | What it is | Status |
|---|---|---|
| `01_kien-thuc-thang-bo.md` | Knowledge base: terms VN/EN, stair kinds, office sizes, building facts (CT1 / CT2-3 / CT5), how stairs live in Revit, routing table, user answers | written; grows with each job |
| `02_dwg-read-CT1\` | Reading of the CT1 stair set (from PDF) | done |
| `03_dwg-read-CT2-3\` | Reading of the CT2-3 stair set (from PDF) | done |
| `04_dwg-read-CT5\` | Reading of the CT5 stair set (from PDF) | done |
| `05_so-sanh-mau.md` | What CT1 / CT2-3 / CT5 share and where they differ | done |
| `06_qcvn06-thang.md` | QCVN 06:2022/BXD + SĐ1:2023 stair rules Q01–Q65 (clause + page); 10 values spot-checked against the PDF | done – **main rule source** |
| `07_qcvn05-thang.md` | QCXDVN 05:2008 stair rules (25; from an 8-page excerpt). The check uses Bảng 3.1: public stairs riser ≤ 180 / tread ≥ 280, TMDV = housing row riser ≤ 190 / tread ≥ 250 (user 2026-11-27) | done; still in force? `Cần xác nhận lại` |
| `08_nfpa5000-thang.md` | NFPA 5000 stair-related rules (10; free preview ch. 1–8 only, the stair chapter 11 is missing) | reference only, not used by the check |

Which standard wins when they disagree: QCVN 06 for fire safety; QCXDVN 05 for step sizes as the user chose; NFPA 5000 only
as background. Anything else: `Cần xác nhận lại`, ask the user.

Sources (user's choice 2026-11-27): the office **PDFs** `C:\Users\vinhn\Desktop\for AI\PDFs\<CT1|CT23|CT5>\`
(08 = thang bộ / STH, 05 = TMDV, 16 = lan can / tay vịn) and `Example tool\...CHI TIẾT THANG PCCC LÕI THANG LT03.pdf`.
The sample DWGs in `example DWG\Stair\` are **not opened**: their sheet-number fields point to sheet set files on drive A:,
and AutoCAD may try to reach A: when it opens them (1 CT5 copy was opened once before this was found; `Cần xác nhận lại`
whether A: was touched). Folder names `0N_dwg-read-…` stay as planned. Meaning of "STH" / "TMDV": `Cần xác nhận lại`.

## The stair jobs (one section each, trained separately)
| Job | Where | Status |
|---|---|---|
| Code / design check (QCVN 06 + QCXDVN 05 steps + office 1200 clear width, read-only report) | `27_kiem-tra-thang\` | live v0.1, trained on FPT P5_A_Tong |
| Stair detail sheets (from the office DWG samples, like 22 Chi tiết thang máy) | `28_chi-tiet-thang-bo\` | not trained yet |
| Model stairs / railings | `29_dung-hinh-thang\` | live v0.1: U-shape storey stair only, trained on TEST PROJECT |
| Finish sheets (dàn trang Thang bộ) | `dan-trang` agent + `19_dan-trang-tu-dong\` | live (existing) |

## Rules
Follow `revit-tools\SKILL.md` (model safety, speed rule, pyRevit agent) and the user's CLAUDE.md: work on copies,
read-only unless asked, dry run first, never delete, never invent numbers (`[Chờ bổ sung]`, `Tài liệu không đề cập`,
`Cần xác nhận lại`), nothing leaves the PC.
