# 02 — Fonts & text

**Rule: Arial (TrueType, Unicode) for ALL text, Vietnamese included, width factor 1.00, on layer `A-TEXT`.**
Not allowed: SHX fonts (ARCHIVINA.SHX, romans, simplex, vntimeh…), TCVN3 / VNI fonts (.VnAvant, VHAVAN, VHARIALN…), and TCVN3-encoded text.

## Text sizes (printed height on paper, mm)

| Text type | Example | Height | Width | Case |
|---|---|---|---|---|
| Drawing titles, plan names | `MẶT BẰNG, DẦM D1-1…` | 5.0 | 1.00 | UPPERCASE |
| Grid names | `1, 2, 3… A, B, C` | 3.0 | 1.00 | UPPERCASE |
| Element names on plans | `D1-30X60, DP1-22X40, C1, W1…` | 2.0 | 1.00 | UPPERCASE |
| Notes, dimension text | `BÊ TÔNG CẤP BỀN B22,5 (M300), SÀN HẠ CỐT…` | 2.0 | 1.00 | UPPERCASE |

Model-space height = printed height × scale (e.g. 2.0 at 1:100 = 200 units), or use annotative text.

## Text style
| Style name | Font file | Height | Width | Note |
|---|---|---|---|---|
| `Arial` | `arial.ttf` | 0 (variable) | 1.00 | Single standard style. Name taken from the source DWG: `Cần xác nhận lại` |

## Script — `create-textstyles.lsp`
Command **`OFFICE-TEXTSTYLE`**: creates the `Arial` style if missing. If it exists with another font or width it only **reports** the difference (no change).
It also lists any other text styles that use non-Arial fonts so you can clean them up yourself.
