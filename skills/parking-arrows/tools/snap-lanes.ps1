# snap-lanes.ps1 - rule 15: put every arrow exactly on its lane centre line.
# The two aisle edges (boundaries) are found in the DWG; the aisle centreline is halfway between them, and each lane
# centre is halfway between the centreline and its edge = a quarter of the aisle width in from the edge (user sketch 2026-10-14).
# Keep right: the arrow belongs to the lane on the RIGHT of its travel direction.
#
# Input : arrow CSV from place-arrows.ps1 (X_mm, Y_mm = arrow centre relative to base; travelDeg), edges CSV from
#         export-edges.lsp (ax,ay,bx,by,layer in MODEL coords), base point (model coords of the network ref point).
# Output: same CSV with X_mm / Y_mm moved sideways only, plus aisleW_mm, lateral_mm (shift), snap (ok / CHECK).
# Read-only for drawings.
param([string]$arrows, [string]$edges, [double]$baseX, [double]$baseY, [string]$out,
      [string]$edgeLayer = 'A-line2', [double]$minW = 4000, [double]$maxW = 9500, [double]$sample = 1000,
      [double]$defaultW = 5500)   # used only when just one edge is found (user: aisles are usually about 5500)
$E = Import-Csv $edges | Where-Object { $_.layer -eq $edgeLayer } | ForEach-Object { ,([double[]]@($_.ax, $_.ay, $_.bx, $_.by)) }
function Ray([double]$px, [double]$py, [double]$dx, [double]$dy, [double]$max) {
  $bt = $max
  foreach ($s in $E) { $ex = $s[2] - $s[0]; $ey = $s[3] - $s[1]
    $den = $dx * $ey - $dy * $ex; if ([math]::Abs($den) -lt 1e-9) { continue }
    $t = (($s[0] - $px) * $ey - ($s[1] - $py) * $ex) / $den
    $u = (($s[0] - $px) * $dy - ($s[1] - $py) * $dx) / $den
    if ($t -gt 0.0 -and $t -lt $bt -and $u -ge 0.0 -and $u -le 1.0) { $bt = $t } }
  return $bt }
function RaySeg([double]$px, [double]$py, [double]$dx, [double]$dy, [double]$max) {   # nearest edge piece hit, or $null
  $bt = $max; $hit = $null
  foreach ($s in $E) { $ex = $s[2] - $s[0]; $ey = $s[3] - $s[1]
    $den = $dx * $ey - $dy * $ex; if ([math]::Abs($den) -lt 1e-9) { continue }
    $t = (($s[0] - $px) * $ey - ($s[1] - $py) * $ex) / $den
    $u = (($s[0] - $px) * $dy - ($s[1] - $py) * $dx) / $den
    if ($t -gt 0.0 -and $t -lt $bt -and $u -ge 0.0 -and $u -le 1.0) { $bt = $t; $hit = $s } }
  return $hit }
$rows = Import-Csv $arrows; $ok = 0; $chk = 0; $turned = 0
foreach ($r in $rows) {
  $a = [double]$r.travelDeg * [math]::PI / 180; $ux = [math]::Round([math]::Cos($a), 6); $uy = [math]::Round([math]::Sin($a), 6)
  $nx = -$uy; $ny = $ux                                   # left normal (Y up)
  $cx = [double]$r.X_mm + $baseX; $cy = [double]$r.Y_mm + $baseY
  # slanted aisles (user 2026-10-15): the arrow runs PARALLEL to the boundary next to it. Take the direction of the
  # edge pieces found sideways (within 25 deg of the travel direction) and turn the arrow onto it, same sense.
  $angs = @()
  foreach ($sd in 1, -1) { $hs = RaySeg $cx $cy ($nx * $sd) ($ny * $sd) $maxW
    if ($hs) { $ea = [math]::Atan2($hs[3] - $hs[1], $hs[2] - $hs[0]); if ([math]::Cos($ea - $a) -lt 0) { $ea += [math]::PI }
      $dd = [math]::Atan2([math]::Sin($ea - $a), [math]::Cos($ea - $a)); if ([math]::Abs($dd) -lt 25 * [math]::PI / 180) { $angs += $dd } } }
  if ($angs.Count -gt 0) { $dd = ($angs | Measure-Object -Average).Average
    if ([math]::Abs($dd) -gt 0.3 * [math]::PI / 180) {
      $a = $a + $dd; $deg = [math]::Round($a * 180 / [math]::PI, 1); if ($deg -lt 0) { $deg += 360 }; if ($deg -ge 360) { $deg -= 360 }
      $r.travelDeg = $deg; if ($r.PSObject.Properties['rotDeg']) { $r.rotDeg = [math]::Round((($deg - 90) % 360 + 360) % 360, 1) }
      $ux = [math]::Cos($a); $uy = [math]::Sin($a); $nx = -$uy; $ny = $ux; $turned++ } }
  # sample across the arrow length; keep samples where both edges are found and the width is plausible
  # if the traced point is outside the aisle (e.g. the aisle jogs sideways), probe sideways up to 3 m to find it;
  # distances are converted back to the ORIGINAL point (dl + o, dr - o)
  $vals = @()
  foreach ($o in 0, 500, -500, 1000, -1000, 1500, -1500, 2000, -2000, 2500, -2500, 3000, -3000) {
    foreach ($k in -1, 0, 1) { $px = $cx + $ux * $k * $sample + $nx * $o; $py = $cy + $uy * $k * $sample + $ny * $o
      $dl = Ray $px $py $nx $ny $maxW; $dr = Ray $px $py (-$nx) (-$ny) $maxW
      if ($dl -lt $maxW -and $dr -lt $maxW -and ($dl + $dr) -ge $minW -and ($dl + $dr) -le $maxW) { $vals += ,@(($dl + $o), ($dr - $o)) } }
    if ($vals.Count -gt 0) { break } }
  if ($vals.Count -eq 0) {   # an edge has a gap here (e.g. an island chamfer left undrawn): measure up to 3 m further along the lane
    foreach ($k in -2, 2, -3, 3) { $px = $cx + $ux * $k * $sample; $py = $cy + $uy * $k * $sample
      $dl = Ray $px $py $nx $ny $maxW; $dr = Ray $px $py (-$nx) (-$ny) $maxW
      if ($dl -lt $maxW -and $dr -lt $maxW -and ($dl + $dr) -ge $minW -and ($dl + $dr) -le $maxW) { $vals += ,@($dl, $dr) } } }
  if ($vals.Count -eq 0) {
    # fallback for an incomplete boundary (CT1 Ham 2): one edge found -> assume the usual aisle width (user: about 5500)
    $one = $null
    foreach ($k in 0, -1, 1) { $px = $cx + $ux * $k * $sample; $py = $cy + $uy * $k * $sample
      $dl = Ray $px $py $nx $ny $maxW; $dr = Ray $px $py (-$nx) (-$ny) $maxW
      if ($dr -lt $defaultW) { $one = @(($defaultW - $dr), $dr, 'right'); break }
      if ($dl -lt $defaultW) { $one = @($dl, ($defaultW - $dl), 'left'); break } }
    if ($one) {
      $shift = $one[1] - $defaultW / 4
      $r.X_mm = [math]::Round([double]$r.X_mm - $nx * $shift); $r.Y_mm = [math]::Round([double]$r.Y_mm - $ny * $shift)
      $r | Add-Member aisleW_mm "$defaultW (assumed)" -Force; $r | Add-Member lateral_mm ([math]::Round(-$shift)) -Force
      $r | Add-Member snap "CHECK: only the $($one[2]) edge found, width $defaultW assumed" -Force; $chk++; continue }
    $r | Add-Member aisleW_mm '' -Force; $r | Add-Member lateral_mm 0 -Force; $r | Add-Member snap 'CHECK: edges not found' -Force; $chk++; continue }
  # use the sample with the narrowest width (the real aisle, not a side opening)
  $best = $vals | Sort-Object { $_[0] + $_[1] } | Select-Object -First 1
  $w = $best[0] + $best[1]; $dr = $best[1]
  $shift = $dr - $w / 4                                    # move towards the right edge by this much (negative = to the left)
  $r.X_mm = [math]::Round([double]$r.X_mm - $nx * $shift); $r.Y_mm = [math]::Round([double]$r.Y_mm - $ny * $shift)
  $r | Add-Member aisleW_mm ([math]::Round($w)) -Force; $r | Add-Member lateral_mm ([math]::Round(-$shift)) -Force
  $r | Add-Member snap 'ok' -Force; $ok++
}
$rows | Export-Csv $out -NoTypeInformation -Encoding UTF8
Write-Host "arrows: $($rows.Count)  snapped to lane centre: $ok  edges not found (left as is, check): $chk  turned parallel to a slanted boundary: $turned"
