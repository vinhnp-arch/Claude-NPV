# avoid-columns.ps1 - rule 14: shift arrows along their lane so they don't sit on a column.
# Input: arrow CSV from place-arrows.ps1 (needs X_mm, Y_mm, travelDeg), column boxes CSV (x0,y0,x1,y1[,layer]) in MODEL
# coordinates (e.g. from a DWG export), and the base point = model coordinates of the network's ref point.
# Output: same CSV with X_mm / Y_mm adjusted and a "shift_mm" column. Read-only for drawings.
param([string]$arrows, [string]$columns, [double]$baseX, [double]$baseY, [string]$out,
      [double]$clear = 150, [double]$halfLen = 1500, [double]$halfWid = 700, [double]$maxShift = 3000)
$cols = Import-Csv $columns | Where-Object { $_.layer -notmatch 'Clound|Cloud' } |
        ForEach-Object { ,@(([double]$_.x0 - $clear), ([double]$_.y0 - $clear), ([double]$_.x1 + $clear), ([double]$_.y1 + $clear)) }
function Hits([double]$cx, [double]$cy, [double]$ux, [double]$uy) {
  # arrow footprint = rectangle along travel (halfLen) x across (halfWid, covers the turn heads); test against boxes
  $ex = [math]::Abs($ux) * $halfLen + [math]::Abs($uy) * $halfWid
  $ey = [math]::Abs($uy) * $halfLen + [math]::Abs($ux) * $halfWid
  foreach ($c in $cols) { if ($cx + $ex -gt $c[0] -and $cx - $ex -lt $c[2] -and $cy + $ey -gt $c[1] -and $cy - $ey -lt $c[3]) { return $true } }
  return $false }
$rows = Import-Csv $arrows; $moved = 0; $stuck = 0; $defHalf = $halfLen
foreach ($r in $rows) {
  # the real length of this arrow block (S 3000, L/R/LR 2677, LS/SR/LSR 4177): with a fixed 3000 the long combined
  # arrows' tips ran onto speed bumps (user, TH 2026-10-20)
  $halfLen = if ($r.lenMM -as [double]) { [double]$r.lenMM / 2 } else { $defHalf }
  $a = [double]$r.travelDeg * [math]::PI / 180; $ux = [math]::Round([math]::Cos($a), 6); $uy = [math]::Round([math]::Sin($a), 6)
  $mx = [double]$r.X_mm + $baseX; $my = [double]$r.Y_mm + $baseY; $shift = 0
  if (Hits $mx $my $ux $uy) {
    $shift = $null
    for ($d = 250; $d -le $maxShift -and $shift -eq $null; $d += 250) {
      foreach ($sgn in -1, 1) {                       # try backwards first (further from the junction), then forwards
        if ($shift -eq $null -and -not (Hits ($mx + $sgn*$d*$ux) ($my + $sgn*$d*$uy) $ux $uy)) { $shift = $sgn * $d } } }
    if ($shift -eq $null) { $shift = 0; $stuck++; $r.why = "$($r.why) | ON COLUMN - check by hand" }
    else { $moved++; $r.X_mm = [math]::Round([double]$r.X_mm + $shift*$ux); $r.Y_mm = [math]::Round([double]$r.Y_mm + $shift*$uy)
           $r.why = "$($r.why) | shifted $shift mm off column" }
  }
  $r | Add-Member shift_mm $shift -Force
}
$rows | Export-Csv $out -NoTypeInformation -Encoding UTF8
Write-Host "arrows: $($rows.Count)  shifted off columns: $moved  still on a column: $stuck  (columns checked: $($cols.Count))"
