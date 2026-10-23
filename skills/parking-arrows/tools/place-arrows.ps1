# place-arrows.ps1 - decide position and type of parking-aisle arrows from a traced aisle network.
# Rules: see ../SKILL.md (rule numbers in comments). Read-only for drawings: writes a PNG preview and a CSV only.
#
# Usage:
#   powershell -NoProfile -ExecutionPolicy Bypass -File place-arrows.ps1 -network net.json -pagePng sheet.png -outPng out.png [-outCsv out.csv]
#
# net.json - coordinates in the frame of "previewWidth" px (image y points DOWN):
# {
#   "previewWidth": 2000, "mmPerPx": 84.2,
#   "nodes":    { "A": ["W","E","S"], ... },                    # OPEN directions only (rule 2)
#   "segments": [ ["A","B", ax,ay, bx,by], ... ],
#   "deadEnds": [ { "x":597, "y":240, "dir":"N",                # zone middle + direction going IN (rule 13)
#                   "mouthDirs":["E","W"],                      # directions open where the zone meets the aisle (rule 2b)
#                   "mouth": {"x":597, "y":302, "w":70} } ],    # opening centre on the aisle edge + width (rule 16)
#   "openings": [ {"x":..,"y":..,"w":..} ],                     # other openings to keep arrows off (rule 16)
#   "ramps":    [ { "x":1255, "yIn":897, "dirIn":"W", "yOut":937, "node":"K" } ],   # ramp mouths (rule 3): old E/W format;
#               build-network also writes "xIn","xOut" (any direction N/S/E/W) - used when present
#   "ref":      { "px":255, "py":859, "mmX":0, "mmY":0 }        # optional: a point with known drawing coords (Y up)
# }
param([string]$network, [string]$pagePng, [string]$outPng, [string]$outCsv = '')
Add-Type -AssemblyName System.Drawing
$net = Get-Content $network -Raw | ConvertFrom-Json
$MM = [double]$net.mmPerPx
# ---- rule constants (edit here when the user changes a number) ----
$LANE_MM    = 1500    # rule 6: lane offset from centreline
$BEFORE_MM  = 8000    # rule 7: pointer centre before node centre
$SHORTEND_MM = 5500   # rule 16: end pairs on a short run whose middle is blocked (user: 5-6 m from the junction centre)
$MIDLEN_M   = 40      # rule 11: longer runs get a middle straight pair
$SHORT_M    = 26      # rule 10: shorter runs get one middle pair of turn pointers
$GAP_M      = 10      # rule 12: min gap between arrows in the same lane
$MOUTH_CLEAR_MM = 500 # rule 16: clearance between an arrow end and the edge of an opening
$MOUTH_REACH_MM = 7000 # rule 16: an opening affects arrows within this distance across the aisle
# user's blocks (arrows.dwg, 2026-10-14): name = type, base = middle of the stem foot, pointing up (+Y)
$BLOCK  = @{ S = 'S'; L = 'L'; R = 'R'; LR = 'LR'; LS = 'LS'; RS = 'SR'; LRS = 'LSR' }
$LEN_MM = @{ S = 3000; L = 2677; R = 2677; LR = 2677; LS = 4177; RS = 4177; LRS = 4177 }
$LANE = $LANE_MM / $MM; $BEFORE = $BEFORE_MM / $MM
$V = @{ N = @(0, -1); S = @(0, 1); E = @(1, 0); W = @(-1, 0) }
$NODES = @{}; foreach ($p in $net.nodes.PSObject.Properties) { $NODES[$p.Name] = @($p.Value) }

function MovesDirs($dirs, [double]$dx, [double]$dy) {      # rule 1: every possible move, given the open directions
  # snap the travel direction to N/S/E/W first: runs built from a DWG centreline can be a few degrees off-axis
  if ([math]::Abs($dx) -ge [math]::Abs($dy)) { $dx = [math]::Sign($dx); $dy = 0 } else { $dy = [math]::Sign($dy); $dx = 0 }
  $lx = $dy; $ly = -$dx; $m = @()
  foreach ($o in $dirs) { $ox = $V[$o][0]; $oy = $V[$o][1]
    if ($ox -eq -$dx -and $oy -eq -$dy) { continue }
    if ($ox -eq $dx -and $oy -eq $dy) { $m += 'S' } elseif ($ox * $lx + $oy * $ly -gt 0) { $m += 'L' } else { $m += 'R' } }
  return (($m | Sort-Object) -join '') }
function Moves($node, [double]$dx, [double]$dy) { MovesDirs $NODES[$node] $dx $dy }

# ---- openings (rule 16) ----
$OPEN = @()
foreach ($d in @($net.deadEnds)) { if ($d -and $d.mouth) { $OPEN += $d.mouth } }
foreach ($o in @($net.openings)) { if ($o) { $OPEN += $o } }
function HalfLenPx([string]$t) { if ($LEN_MM.ContainsKey($t)) { $LEN_MM[$t] / 2 / $MM } else { 1500 / $MM } }
function AtOpening([double]$x, [double]$y, [double]$dx, [double]$dy, [string]$t) {
  foreach ($o in $OPEN) {
    $along = ([double]$o.x - $x) * $dx + ([double]$o.y - $y) * $dy
    $across = [math]::Abs(([double]$o.x - $x) * (-$dy) + ([double]$o.y - $y) * $dx)
    if ($across -lt ($MOUTH_REACH_MM / $MM) -and [math]::Abs($along) -lt ([double]$o.w / 2 + (HalfLenPx $t) + $MOUTH_CLEAR_MM / $MM)) { return $true } }
  return $false }

$ptrs = New-Object System.Collections.ArrayList
function Add([double]$x, [double]$y, [double]$dx, [double]$dy, [string]$t, [string]$why) {
  [void]$ptrs.Add([pscustomobject]@{ x = [math]::Round($x, 1); y = [math]::Round($y, 1); dx = $dx; dy = $dy; type = $t; why = $why }) }

foreach ($sg in $net.segments) {
  $na = $sg[0]; $nb = $sg[1]; $ax = [double]$sg[2]; $ay = [double]$sg[3]; $bx = [double]$sg[4]; $by = [double]$sg[5]
  $len = [math]::Sqrt(($bx - $ax) * ($bx - $ax) + ($by - $ay) * ($by - $ay)); $ux = ($bx - $ax) / $len; $uy = ($by - $ay) / $len
  $Lm = $len * $MM / 1000
  $rABx = -$uy; $rABy = $ux; $rBAx = $uy; $rBAy = -$ux                  # rule 5: right of travel = (-dy, dx)
  $tAB = Moves $nb $ux $uy; $tBA = Moves $na (-$ux) (-$uy)            # turn pointers of each lane
  # a "pair" at distance t (px) from A: lane A->B gets typeAB, lane B->A gets typeBA
  $pairClear = { param($t, $typeAB, $typeBA)
    $px = $ax + $ux * $t; $py = $ay + $uy * $t
    -not ((AtOpening ($px + $rABx * $LANE) ($py + $rABy * $LANE) $ux $uy $typeAB) -or (AtOpening ($px + $rBAx * $LANE) ($py + $rBAy * $LANE) (-$ux) (-$uy) $typeBA)) }
  $addPair = { param($t, $typeAB, $typeBA, $why)
    $px = $ax + $ux * $t; $py = $ay + $uy * $t
    Add ($px + $rABx * $LANE) ($py + $rABy * $LANE) $ux $uy $typeAB "$na-$nb $why"
    Add ($px + $rBAx * $LANE) ($py + $rBAy * $LANE) (-$ux) (-$uy) $typeBA "$na-$nb $why" }
  # shift a pair along the run (direction sgn) until it is clear of openings; returns new t or $null
  $findClear = { param($t0, $sgn, $typeAB, $typeBA, $maxShiftM)
    $sgn = [double]$sgn                                                 # a bare -1 argument arrives as the STRING "-1"
    for ($d = 0.0; $d -le $maxShiftM * 1000 / $MM; $d += 250 / $MM) { $t = $t0 + $sgn * $d
      if ($t -le 0 -or $t -ge $len) { break }
      if (& $pairClear $t $typeAB $typeBA) { return $t } }
    return $null }
  $note = ''
  if ($Lm -lt $SHORT_M) {                                               # rule 10
    if (& $pairClear ($len / 2) $tAB $tBA) { & $addPair ($len / 2) $tAB $tBA 'short run' }
    else {                                                              # rule 16: middle blocked -> end pairs if 10 m fits
      $e = $SHORTEND_MM / $MM
      if (($len - 2 * $e) * $MM / 1000 -ge $GAP_M) {
        $tB = & $findClear ($len - $e) -1 $tAB 'S' 2; $tA = & $findClear $e 1 'S' $tBA 2
        if ($tB -ne $null -and $tA -ne $null -and ($tB - $tA) * $MM / 1000 -ge $GAP_M) {
          & $addPair $tB $tAB 'S' 'short run, end (middle at an opening)'; & $addPair $tA 'S' $tBA 'short run, end (middle at an opening)'
          $note = ' (middle at an opening -> end pairs)' }
        else { $note = ' (middle at an opening, no room: CHECK BY HAND)'; & $addPair ($len / 2) $tAB $tBA 'short run AT OPENING - check' } }
      else {
        $t = & $findClear ($len / 2) 1 $tAB $tBA 4; if ($t -eq $null) { $t = & $findClear ($len / 2) -1 $tAB $tBA 4 }
        if ($t -ne $null) { & $addPair $t $tAB $tBA 'short run, shifted off an opening'; $note = ' (shifted off an opening)' }
        else { & $addPair ($len / 2) $tAB $tBA 'short run AT OPENING - check'; $note = ' (AT OPENING: check)' } } }
  } else {                                                              # rules 7, 8, 9 (+16: shift into the run)
    $tB = & $findClear ($len - $BEFORE) -1 $tAB 'S' 6; if ($tB -eq $null) { $tB = $len - $BEFORE; $note += ' (B-end at opening: check)' }
    $tA = & $findClear $BEFORE 1 'S' $tBA 6;            if ($tA -eq $null) { $tA = $BEFORE;        $note += ' (A-end at opening: check)' }
    & $addPair $tB $tAB 'S' 'end'; & $addPair $tA 'S' $tBA 'end'
    if ($Lm -gt $MIDLEN_M) {                                            # rule 11 (+16: drop if at an opening or too close)
      $tm = $len / 2
      $gapOk = (($tm - $tA) * $MM / 1000 -ge $GAP_M) -and (($tB - $tm) * $MM / 1000 -ge $GAP_M)
      if ((& $pairClear $tm 'S' 'S') -and $gapOk) { & $addPair $tm 'S' 'S' 'middle' } else { $note += ' (middle pair dropped: opening/gap)' } }
  }
  Write-Host ("{0,-10} {1,6:N1} m{2}" -f "$na-$nb", $Lm, $note)
}
foreach ($d in @($net.deadEnds)) { if (-not $d) { continue }             # rules 2, 13; out arrow = moves at the mouth (2b)
  $ix = $V[$d.dir][0]; $iy = $V[$d.dir][1]; $rx = -$iy; $ry = $ix
  $outT = if ($d.mouthDirs) { MovesDirs @($d.mouthDirs) (-$ix) (-$iy) } else { 'S' }
  if (-not $outT) { $outT = 'S' }
  Add ($d.x + $rx * $LANE) ($d.y + $ry * $LANE) $ix $iy 'S' 'dead-end in'
  Add ($d.x - $rx * $LANE) ($d.y - $ry * $LANE) (-$ix) (-$iy) $outT 'dead-end out' }
foreach ($r in @($net.ramps)) { if (-not $r) { continue }                # rule 3 (any direction since 2026-10-23)
  $ix = $V[$r.dirIn][0]; $iy = $V[$r.dirIn][1]
  # new format: xIn/yIn + xOut/yOut (build-network, all directions); old format: x + yIn/yOut (E/W, traced PDFs)
  $xi = $(if ($null -ne $r.xIn) { [double]$r.xIn } else { [double]$r.x }); $xo = $(if ($null -ne $r.xOut) { [double]$r.xOut } else { [double]$r.x })
  Add $xi $r.yIn $ix $iy 'S' 'ramp in'
  Add $xo $r.yOut (-$ix) (-$iy) (Moves $r.node (-$ix) (-$iy)) 'ramp out' }

# ---- drawing coordinates + AutoCAD block (needs "ref") ----
foreach ($p in $ptrs) {
  $deg = [math]::Round([math]::Atan2(-$p.dy, $p.dx) * 180 / [math]::PI); if ($deg -lt 0) { $deg += 360 }   # travel, Y up
  $rot = ($deg - 90 + 360) % 360                                        # user blocks point up (+Y): rotation = travel - 90
  $p | Add-Member travelDeg $deg; $p | Add-Member block $BLOCK[$p.type]; $p | Add-Member rotDeg $rot
  $p | Add-Member lenMM $LEN_MM[$p.type]
  if ($net.ref) {
    $p | Add-Member X_mm ([math]::Round([double]$net.ref.mmX + ($p.x - [double]$net.ref.px) * $MM))   # arrow CENTRE
    $p | Add-Member Y_mm ([math]::Round([double]$net.ref.mmY - ($p.y - [double]$net.ref.py) * $MM))
  }
}

# ---- preview ----
$img = [System.Drawing.Bitmap]::FromFile($pagePng); $bmp = New-Object System.Drawing.Bitmap $img; $img.Dispose()
$f = $bmp.Width / [double]$net.previewWidth
$g = [System.Drawing.Graphics]::FromImage($bmp); $g.SmoothingMode = 'AntiAlias'
function P($x, $y) { New-Object System.Drawing.PointF ([float]($x * $f)), ([float]($y * $f)) }
$font = New-Object System.Drawing.Font 'Arial', ([float](4.2 * $f)), ([System.Drawing.FontStyle]::Bold)
foreach ($o in $OPEN) { $g.DrawEllipse((New-Object System.Drawing.Pen ([System.Drawing.Color]::Orange), ([float](0.8 * $f))),
  [float](([double]$o.x - [double]$o.w / 2) * $f), [float](([double]$o.y - [double]$o.w / 2) * $f), [float]([double]$o.w * $f), [float]([double]$o.w * $f)) }
foreach ($p in $ptrs) {
  $col = if ($p.type -eq 'S') { [System.Drawing.Color]::RoyalBlue } else { [System.Drawing.Color]::Crimson }
  $pen = New-Object System.Drawing.Pen $col, ([float](1.6 * $f)); $pen.CustomEndCap = New-Object System.Drawing.Drawing2D.AdjustableArrowCap 3, 3
  $plain = New-Object System.Drawing.Pen $col, ([float](1.6 * $f))
  $h = $p.lenMM / $MM / 2
  $tx = $p.x - $p.dx * $h; $ty = $p.y - $p.dy * $h; $kx = $p.x + $p.dx * ($h * 0.35); $ky = $p.y + $p.dy * ($h * 0.35)
  $lx = $p.dy; $ly = -$p.dx
  if ($p.type -match 'S') { $g.DrawLine($pen, (P $tx $ty), (P ($p.x + $p.dx * $h) ($p.y + $p.dy * $h))) } else { $g.DrawLine($plain, (P $tx $ty), (P $kx $ky)) }
  if ($p.type -match 'L') { $g.DrawLine($pen, (P $kx $ky), (P ($kx + $lx * $h * 0.8 + $p.dx * 4) ($ky + $ly * $h * 0.8 + $p.dy * 4))) }
  if ($p.type -match 'R') { $g.DrawLine($pen, (P $kx $ky), (P ($kx - $lx * $h * 0.8 + $p.dx * 4) ($ky - $ly * $h * 0.8 + $p.dy * 4))) }
  $g.DrawString($p.type, $font, (New-Object System.Drawing.SolidBrush $col), (P ($p.x + 4) ($p.y - 9)))
}
$bmp.Save($outPng); $g.Dispose(); $bmp.Dispose()
if ($outCsv) { $ptrs | Export-Csv $outCsv -NoTypeInformation -Encoding UTF8 }
Write-Host "pointers: $($ptrs.Count)"
$ptrs | Group-Object type | Sort-Object Count -Descending | ForEach-Object { Write-Host ("  {0,-4} {1}" -f $_.Name, $_.Count) }
