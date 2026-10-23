# 04 — Dimension styles

**Rule: official dimension styles start with `A`, named `A 1-<scale>`, one per drawing scale.**
Example: `A 1-100` is for 1/100 drawings. Make new scales as needed with the same settings and `DIMSCALE = <scale>`.

## Base settings (from `A 1-100` in the source DWG, text changed to Arial 1.00)

| Setting | Variable | Value (printed mm) |
|---|---|---|
| Overall scale | DIMSCALE | = drawing scale (100 for `A 1-100`) |
| Text style | DIMTXSTY | `Arial` (source used `Archi- Arial` at width 0.8; replaced by the Arial rule) |
| Text height | DIMTXT | 2.0 |
| Text colour | DIMCLRT | 2 |
| Text position | DIMTAD / DIMTIH / DIMTOH | Above line / aligned / aligned (1 / 0 / 0) |
| Text gap | DIMGAP | 0.6 |
| Text movement | DIMTMOVE | 2 (move text freely, no leader) |
| Arrowheads | DIMBLK1 / DIMBLK2 | `_ArchTick` (architectural tick) |
| Tick size | DIMASZ | 1.3 |
| Dim line extension | DIMDLE | 1.0 |
| Ext. line extension / offset | DIMEXE / DIMEXO | 1.0 / 1.0 |
| Baseline spacing | DIMDLI | 7.0 |
| Centre mark | DIMCEN | 1.5 |
| Line colours | DIMCLRD / DIMCLRE | ByLayer |
| Precision | DIMDEC | 0 (whole mm) |
| Force line inside / text inside | DIMTOFL / DIMTIX | On / On |

Values copied from `A 1-100`: confirmed current by the user (2026-10-13).

## Styles the script creates
`A 1-5`, `A 1-10`, `A 1-20`, `A 1-25`, `A 1-50`, `A 1-75`, `A 1-100`, `A 1-150`, `A 1-200`, `A 1-250`, `A 1-500`. Edit the scale list at the top of the file to add more.

## Script — `create-dimstyles.lsp`
Command **`OFFICE-DIMSTYLES`**: creates any missing `A 1-xx` styles (and the `Arial` text style if needed).
- **Existing styles with the same name are skipped, not redefined.** The script reports them.
- Your current dimension style and dim settings are restored at the end; one UNDO step.
- Not covered: paper-space dimension style `A layout 100` (DIMSCALE 0, DIMLFAC 100) found in the source. Whether it's still used: `Cần xác nhận lại`.
