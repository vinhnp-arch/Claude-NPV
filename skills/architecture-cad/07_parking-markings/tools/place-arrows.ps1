# place-arrows.ps1 - propose parking-aisle arrows from a traced aisle network (rules in ../README.md)
# Read-only for drawings: it only writes a PNG preview and a CSV of pointers.
#
# Usage:
#   powershell -File place-arrows.ps1 -network net.json -pagePng sheet.png -outPng out.png [-outCsv out.csv]
#
# net.json (see examples/): all coordinates in the SAME pixel frame as "previewWidth" (image y points DOWN)
# {
#   "previewWidth": 2000,          # width of the image the coordinates were traced on
#   "mmPerPx": 84.2,               # drawing scale in that frame (e.g. a known grid dimension / its pixel length)
#   "nodes":    { "A": ["W","E","S"], ... },            # junctions/corners: OPEN directions only (no dead ends, rule 2)
#   "segments": [ ["A","B", ax,ay, bx,by], ... ],       # aisle runs between nodes (attach points may differ per side)
#   "deadEnds": [ { "x":597, "y":240, "dir":"N" }, ... ],   # middle of each dead-end zone + direction going IN (rule 9)
#   "ramps":    [ { "x":1255, "yIn":897, "dirIn":"W", "yOut":937, "node":"K" } ]   # horizontal ramp mouths (rule 7)
# }
param([string]$network, [string]$pagePng, [string]$outPng, [string]$outCsv = '')
Add-Type -AssemblyName System.Drawing
$net = Get-Content $network -Raw | ConvertFrom-Json
$MM = [double]$net.mmPerPx
# --- rule values (README rules 3, 5, 6, 11, 13) ---
$LANE   = 1500 / $MM     # lane offset from centreline (rule 5)
$BEFORE = 8000 / $MM     # pointer centre before node centre (rule 6)
$MIDLEN = 40             # runs longer than this get a middle straight pair (rule 3)
$SHORT  = 26             # runs shorter than this get one middle pair of turn pointers (rule 11)
$V = @{ N = @(0, -1); S = @(0, 1); E = @(1, 0); W = @(-1, 0) }
$NODES = @{}; foreach ($p in $net.nodes.PSObject.Properties) { $NODES[$p.Name] = @($p.Value) }

function Moves($node, [double]$dx, [double]$dy) {          # rule 1: every possible move at the next junction
  $lx = $dy; $ly = -$dx; $m = @()
  foreach ($o in $NODES[$node]) { $ox = $V[$o][0]; $oy = $V[$o][1]
    if ($ox -eq -$dx -and $oy -eq -$dy) { continue }                    # no U-turn
    if ($ox -eq $dx -and $oy -eq $dy) { $m += 'S' } elseif ($ox * $lx + $oy * $ly -gt 0) { $m += 'L' } else { $m += 'R' } }
  return (($m | Sort-Object) -join '') }
$ptrs = New-Object System.Collections.ArrayList
function Add([double]$x, [double]$y, [double]$dx, [double]$dy, [string]$t, [string]$why) {
  [void]$ptrs.Add([pscustomobject]@{ x = [math]::Round($x, 1); y = [math]::Round($y, 1); dx = $dx; dy = $dy; type = $t; why = $why }) }

foreach ($sg in $net.segments) {
  $na = $sg[0]; $nb = $sg[1]; $ax = [double]$sg[2]; $ay = [double]$sg[3]; $bx = [double]$sg[4]; $by = [double]$sg[5]
  $len = [math]::Sqrt(($bx - $ax) * ($bx - $ax) + ($by - $ay) * ($by - $ay)); $ux = ($bx - $ax) / $len; $uy = ($by - $ay) / $len
  $Lm = $len * $MM / 1000
  $rABx = -$uy; $rABy = $ux; $rBAx = $uy; $rBAy = -$ux                  # keep right (rule 4): right of travel = (-dy, dx)
  if ($Lm -lt $SHORT) {
    $mx = ($ax + $bx) / 2; $my = ($ay + $by) / 2
    Add ($mx + $rABx * $LANE) ($my + $rABy * $LANE) $ux $uy (Moves $nb $ux $uy) "$na-$nb short"
    Add ($mx + $rBAx * $LANE) ($my + $rBAy * $LANE) (-$ux) (-$uy) (Moves $na (-$ux) (-$uy)) "$na-$nb short"
  } else {
    $px = $bx - $ux * $BEFORE; $py = $by - $uy * $BEFORE                 # rule 8: side-by-side end pairs
    Add ($px + $rABx * $LANE) ($py + $rABy * $LANE) $ux $uy (Moves $nb $ux $uy) "$na-$nb end"
    Add ($px + $rBAx * $LANE) ($py + $rBAy * $LANE) (-$ux) (-$uy) 'S' "$na-$nb end"
    $px = $ax + $ux * $BEFORE; $py = $ay + $uy * $BEFORE
    Add ($px + $rBAx * $LANE) ($py + $rBAy * $LANE) (-$ux) (-$uy) (Moves $na (-$ux) (-$uy)) "$na-$nb end"
    Add ($px + $rABx * $LANE) ($py + $rABy * $LANE) $ux $uy 'S' "$na-$nb end"
    if ($Lm -gt $MIDLEN) { $mx = ($ax + $bx) / 2; $my = ($ay + $by) / 2
      Add ($mx + $rABx * $LANE) ($my + $rABy * $LANE) $ux $uy 'S' "$na-$nb mid"
      Add ($mx + $rBAx * $LANE) ($my + $rBAy * $LANE) (-$ux) (-$uy) 'S' "$na-$nb mid" }
  }
  Write-Host ("{0,-10} {1,6:N1} m" -f "$na-$nb", $Lm)
}
foreach ($d in @($net.deadEnds)) { if (-not $d) { continue }             # rule 2 + 9: in/out pair mid-zone
  $ix = $V[$d.dir][0]; $iy = $V[$d.dir][1]; $rx = -$iy; $ry = $ix
  Add ($d.x + $rx * $LANE) ($d.y + $ry * $LANE) $ix $iy 'S' 'dead-end in'
  Add ($d.x - $rx * $LANE) ($d.y - $ry * $LANE) (-$ix) (-$iy) 'S' 'dead-end out' }
foreach ($r in @($net.ramps)) { if (-not $r) { continue }                # rule 7: into and out of the ramp
  $ix = $V[$r.dirIn][0]; $iy = $V[$r.dirIn][1]
  Add $r.x $r.yIn $ix $iy 'S' 'ramp in'
  Add $r.x $r.yOut (-$ix) (-$iy) (Moves $r.node (-$ix) (-$iy)) 'ramp out' }

# --- draw preview ---
$img = [System.Drawing.Bitmap]::FromFile($pagePng); $bmp = New-Object System.Drawing.Bitmap $img; $img.Dispose()
$f = $bmp.Width / [double]$net.previewWidth
$g = [System.Drawing.Graphics]::FromImage($bmp); $g.SmoothingMode = 'AntiAlias'
function P($x, $y) { New-Object System.Drawing.PointF ([float]($x * $f)), ([float]($y * $f)) }
$font = New-Object System.Drawing.Font 'Arial', ([float](4.2 * $f)), ([System.Drawing.FontStyle]::Bold)
foreach ($p in $ptrs) {
  $col = if ($p.type -eq 'S') { [System.Drawing.Color]::RoyalBlue } else { [System.Drawing.Color]::Crimson }
  $pen = New-Object System.Drawing.Pen $col, ([float](1.6 * $f)); $pen.CustomEndCap = New-Object System.Drawing.Drawing2D.AdjustableArrowCap 3, 3
  $plain = New-Object System.Drawing.Pen $col, ([float](1.6 * $f))
  $h = 3000 / $MM / 2                                                    # 3000 mm arrow
  $tx = $p.x - $p.dx * $h; $ty = $p.y - $p.dy * $h; $kx = $p.x + $p.dx * ($h * 0.35); $ky = $p.y + $p.dy * ($h * 0.35)
  $lx = $p.dy; $ly = -$p.dx
  if ($p.type -match 'S') { $g.DrawLine($pen, (P $tx $ty), (P ($p.x + $p.dx * $h) ($p.y + $p.dy * $h))) } else { $g.DrawLine($plain, (P $tx $ty), (P $kx $ky)) }
  if ($p.type -match 'L') { $g.DrawLine($pen, (P $kx $ky), (P ($kx + $lx * $h * 0.8 + $p.dx * 4) ($ky + $ly * $h * 0.8 + $p.dy * 4))) }
  if ($p.type -match 'R') { $g.DrawLine($pen, (P $kx $ky), (P ($kx - $lx * $h * 0.8 + $p.dx * 4) ($ky - $ly * $h * 0.8 + $p.dy * 4))) }
  $g.DrawString($p.type, $font, (New-Object System.Drawing.SolidBrush $col), (P ($p.x + 4) ($p.y - 9)))
}
$bmp.Save($outPng); $g.Dispose(); $bmp.Dispose()
if ($outCsv) { $ptrs | Export-Csv $outCsv -NoTypeInformation }
Write-Host "pointers: $($ptrs.Count)"
$ptrs | Group-Object type | Sort-Object Count -Descending | ForEach-Object { Write-Host ("  {0,-4} {1}" -f $_.Name, $_.Count) }
