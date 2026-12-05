# run-engine.ps1 - son ke vach for REVIT: run the parking-arrows rules engine on the CSVs written by 01_export_geometry.py.
# Read-only on models and drawings: reads/writes CSV + PNG + report.md inside -runDir only.
# The engine scripts are called IN PLACE from E:\AI\.claude\skills\parking-arrows\tools (never copied; options added
# there are off by default so CAD runs are unchanged, e.g. paint.ps1 -dodgeMax), in the
# same order as run-basement.ps1 (steps after the AutoCAD export, before the AutoCAD placement):
#   recentre -> network (+ network-check.png) -> speed bumps -> obstacles -> arrows (raw, lane snap, avoid columns,
#   ramp/skip filter) -> paint -> fillet R1500.
# Output for 02_place_markings.py: arrows.csv, bumps.csv, paint.csv (+ report.md, network-check.png, arrows-preview.png).
# Options are the run-basement.ps1 options with the same meaning (see parking-arrows SKILL.md "Ask first"):
#   -rampMouths "X,Y,DIR"   -noPaint "x0,y0,x1,y1;..."   -oneWay "x,y;..."   -bumpSkip / -arrowSkip "x,y;..."   -clRadius 1500
# Example:
#   run-engine.ps1 -runDir "E:\AI\.claude\skills\revit-tools\09_son-ke-vach\01_P5_ham3" -level 3
param([Parameter(Mandatory)][string]$runDir, [Parameter(Mandatory)][string]$level,
      [string]$clLayer = 'A-Line', [string]$edgeLayer = 'A-line2',
      [string]$rampMouths = '', [string]$noPaint = '', [string]$oneWay = '',
      [string]$bumpSkip = '', [string]$arrowSkip = '', [double]$clRadius = 1500,
      [switch]$skipArrows, [switch]$skipPaint, [switch]$skipBumps,
      [double]$chainGap = 1000, [switch]$chainedNotChamfer, [double]$dodgeMax = 100)
# -dodgeMax 100 (default here; 0 = CAD behaviour): a boundary side that still touches a wall on its outer side moves in
#   to clear the face (paint.ps1 -dodgeMax, user 2026-11-20 254HQV Ham 5: "this line is not dodging the wall right")
# -chainGap 2000 -chainedNotChamfer : build-network options for centrelines with big-radius gentle bends and curved
#   corners (254HQV Ham 5, 2026-11-19); defaults = CAD behaviour
#   run-engine.ps1 -runDir <run> -level 5 -chainGap 2000 -chainedNotChamfer
$ErrorActionPreference = 'Stop'
$T = 'E:\AI\.claude\skills\parking-arrows\tools'
if (-not (Test-Path "$T\build-network.ps1")) { throw "parking-arrows engine not found in $T" }
$O = (Resolve-Path $runDir).Path
if ($O -like 'A:\*') { throw 'Drive A:\ is off-limits (user rule).' }
foreach ($f in 'centreline.csv', 'edges.csv', 'paths.csv', 'columns.csv', 'base.txt') {
  if (-not (Test-Path "$O\$f")) { throw "$f missing in $O - run 01_export_geometry.py first" } }
# the engine reads clLayer/edgeLayer from the CSVs; 01_export writes exactly these names
$exp = if (Test-Path "$O\export.json") { Get-Content "$O\export.json" -Raw -Encoding UTF8 | ConvertFrom-Json } else { $null }
if ($exp) { $clLayer = $exp.cl_layer; $edgeLayer = $exp.edge_layer }
$log = New-Object System.Collections.ArrayList
function Say($m) { Write-Host $m; [void]$log.Add($m) }
$b = (Get-Content "$O\base.txt" -Raw).Trim().Split(','); $baseX = [double]$b[0]; $baseY = [double]$b[1]
$name = if ($exp) { "$($exp.model) - $($exp.view)" } else { Split-Path $O -Leaf }
Say "== $name (Ham $level), source: $(if ($exp) { $exp.source } else { '?' }) =="
if (@(Import-Csv "$O\centreline.csv").Count -eq 0) { throw 'centreline.csv is empty - no aisle centreline was found (see export.json notes)' }

# ---- 1. centreline midway between the boundaries (same as run-basement) ----
& "$T\recentre.ps1" -file "$O\centreline.csv" -edges "$O\edges.csv" -edgeLayer $edgeLayer *>&1 | ForEach-Object { Say "  $_" }
& "$T\recentre.ps1" -file "$O\paths.csv" -edges "$O\edges.csv" -edgeLayer $edgeLayer -layer $clLayer *>&1 | ForEach-Object { Say "  $_" }
# no-paint boxes from the ramp outlines (+100 mm, pieces < 3 m apart merged) when none are given
if (-not $noPaint -and (Test-Path "$O\ramps.csv")) {
  $bx = New-Object System.Collections.ArrayList
  Import-Csv "$O\ramps.csv" | Group-Object id | ForEach-Object {
    $xs = $_.Group | ForEach-Object { [double]$_.ax; [double]$_.bx }; $ys = $_.Group | ForEach-Object { [double]$_.ay; [double]$_.by }
    [void]$bx.Add(@(($xs | Measure-Object -Minimum).Minimum, ($ys | Measure-Object -Minimum).Minimum, ($xs | Measure-Object -Maximum).Maximum, ($ys | Measure-Object -Maximum).Maximum)) }
  do { $merged = $false
    for ($i = 0; $i -lt $bx.Count -and -not $merged; $i++) { for ($j = $i + 1; $j -lt $bx.Count -and -not $merged; $j++) {
      $a = $bx[$i]; $c = $bx[$j]
      if ($a[0] - 3000 -le $c[2] -and $c[0] - 3000 -le $a[2] -and $a[1] - 3000 -le $c[3] -and $c[1] - 3000 -le $a[3]) {
        $bx[$i] = @([math]::Min($a[0], $c[0]), [math]::Min($a[1], $c[1]), [math]::Max($a[2], $c[2]), [math]::Max($a[3], $c[3])); $bx.RemoveAt($j); $merged = $true } } } } while ($merged)
  $noPaint = ($bx | ForEach-Object { '{0},{1},{2},{3}' -f [math]::Round($_[0] - 100), [math]::Round($_[1] - 100), [math]::Round($_[2] + 100), [math]::Round($_[3] + 100) }) -join ';'
  Say "  no-paint boxes from the ramp outlines: $noPaint" }

# ---- 2. frame for previews / network (centreline extents + 8 m) ----
$cl = Import-Csv "$O\centreline.csv"
$xs = $cl | ForEach-Object { [double]$_.ax; [double]$_.bx }; $ys = $cl | ForEach-Object { [double]$_.ay; [double]$_.by }
$x0 = ($xs | Measure-Object -Minimum).Minimum - 8000; $x1 = ($xs | Measure-Object -Maximum).Maximum + 8000
$y0 = ($ys | Measure-Object -Minimum).Minimum - 8000; $y1 = ($ys | Measure-Object -Maximum).Maximum + 8000
$W = 2400; $mpp = ($x1 - $x0) / $W
& "$T\draw-network.ps1" -lines "$O\centreline.csv" -edges "$O\edges.csv" -out "$O\background.png" -x0 $x0 -x1 $x1 -y0 $y0 -y1 $y1 -W $W -edgeLayer $edgeLayer

# ---- 3. network ----
Say '2. aisle network from the centreline'
$nb = @{ centreline = "$O\centreline.csv"; baseX = $baseX; baseY = $baseY; x0 = $x0; y1 = $y1; mmPerPx = $mpp; width = $W
         outJson = "$O\network.json"; outNodes = "$O\nodes.csv"; source = "$name, centreline $clLayer" }
if (Test-Path "$O\ramps.csv") { $nb.ramps = "$O\ramps.csv" }
if ($rampMouths) { $nb.rampMouths = $rampMouths }
$nb.chainGap = $chainGap; if ($chainedNotChamfer) { $nb.chainedNotChamfer = $true }
& "$T\build-network.ps1" @nb *>&1 | ForEach-Object { "$_" } | Where-Object { $_ -match '^(network:|rule 4|ramp|pass-through)' } | ForEach-Object { Say "  $_" }
& "$T\draw-network.ps1" -lines "$O\nodes-lines.csv" -edges "$O\edges.csv" -nodes "$O\nodes.csv" -out "$O\network-check.png" -x0 $x0 -x1 $x1 -y0 $y0 -y1 $y1 -W $W -edgeLayer $edgeLayer

# ---- 4a. speed bumps (before arrows, user 2026-10-16) ----
$doBumps = $false
$hasCw = (Test-Path "$O\crosswalks.csv") -and @(Import-Csv "$O\crosswalks.csv" | Where-Object { $_.kind -eq 'array' }).Count -gt 0
if (-not $skipBumps) {
  if (-not (Test-Path "$O\crosswalks.csv")) { Set-Content "$O\crosswalks.csv" 'kind,x1,y1,x2,y2,cx,cy,span,bars,handle,layer' }
  Say '3. speed bumps'
  & "$T\place-bumps.ps1" -crosswalks "$O\crosswalks.csv" -lines "$O\nodes-lines.csv" -nodes "$O\nodes.csv" -network "$O\network.json" -out "$O\bumps.csv" -skip $bumpSkip *>&1 | ForEach-Object { Say "  $_" }
  $doBumps = Test-Path "$O\bumps.csv" }
# obstacles for the arrows = columns + crosswalks + bumps
$obs = New-Object System.Collections.ArrayList
Import-Csv "$O\columns.csv" | ForEach-Object { [void]$obs.Add($_) }
function BoxOf($pts, $lay) { $xs = $pts | ForEach-Object { $_[0] }; $ys = $pts | ForEach-Object { $_[1] }
  [pscustomobject]@{ x0 = [math]::Round(($xs | Measure-Object -Minimum).Minimum); y0 = [math]::Round(($ys | Measure-Object -Minimum).Minimum)
                     x1 = [math]::Round(($xs | Measure-Object -Maximum).Maximum); y1 = [math]::Round(($ys | Measure-Object -Maximum).Maximum); layer = $lay } }
if ($hasCw) { foreach ($c in (Import-Csv "$O\crosswalks.csv" | Where-Object { $_.kind -eq 'array' })) {
  $px = [double]$c.x1; $py = [double]$c.y1; $qx = [double]$c.x2; $qy = [double]$c.y2; $l = [double]$c.span
  $ux = ($qx - $px) / $l; $uy = ($qy - $py) / $l; $dx = - $uy * 500; $dy = $ux * 500; $ex = $ux * 50; $ey = $uy * 50
  [void]$obs.Add((BoxOf @(@(($px - $ex + $dx), ($py - $ey + $dy)), @(($px - $ex - $dx), ($py - $ey - $dy)), @(($qx + $ex + $dx), ($qy + $ey + $dy)), @(($qx + $ex - $dx), ($qy + $ey - $dy))) 'crosswalk')) } }
if ($doBumps) { foreach ($bb in (Import-Csv "$O\bumps.csv")) {
  $r = [double]$bb.rot * [math]::PI / 180; $c0 = [math]::Cos($r); $s0 = [math]::Sin($r); $bx0 = [double]$bb.x; $by0 = [double]$bb.y
  $pts = foreach ($lp in @(@(0, 0), @(1600, 0), @(1600, 390), @(0, 390))) { , @(($bx0 + $c0 * $lp[0] - $s0 * $lp[1]), ($by0 + $s0 * $lp[0] + $c0 * $lp[1])) }
  [void]$obs.Add((BoxOf $pts 'bump')) } }
$obs | Select-Object x0, y0, x1, y1, layer | Export-Csv "$O\obstacles.csv" -NoTypeInformation -Encoding UTF8

# ---- 4. arrows ----
if (-not $skipArrows) {
  Say '3b. arrows'
  & "$T\place-arrows.ps1" -network "$O\network.json" -pagePng "$O\background.png" -outPng "$O\arrows-preview.png" -outCsv "$O\arrows-1-raw.csv" *>&1 | ForEach-Object { "$_" } | Where-Object { $_ -match 'pointers:|CHECK|AT OPENING' } | ForEach-Object { Say "  $_" }
  & "$T\snap-lanes.ps1" -arrows "$O\arrows-1-raw.csv" -edges "$O\edges.csv" -baseX $baseX -baseY $baseY -out "$O\arrows-2-snap.csv" -edgeLayer $edgeLayer *>&1 | ForEach-Object { Say "  $_" }
  & "$T\avoid-columns.ps1" -arrows "$O\arrows-2-snap.csv" -columns "$O\obstacles.csv" -baseX $baseX -baseY $baseY -out "$O\arrows.csv" -maxShift 4000 *>&1 | ForEach-Object { Say "  (columns, crosswalks, bumps) $_" }
  $boxes = @($noPaint.Split(';') | Where-Object { $_ -match ',' } | ForEach-Object { , ([double[]]$_.Split(',')) })
  $askip = @($arrowSkip.Split(';') | Where-Object { $_ -match ',' } | ForEach-Object { , ([double[]]$_.Split(',')) })
  $all = @(Import-Csv "$O\arrows.csv"); $keep = New-Object System.Collections.ArrayList; $nOnRamp = 0; $nAskip = 0
  foreach ($a in $all) {
    $ax = [double]$a.X_mm + $baseX; $ay = [double]$a.Y_mm + $baseY
    if (@($boxes | Where-Object { $ax -gt $_[0] -and $ax -lt $_[2] -and $ay -gt $_[1] -and $ay -lt $_[3] }).Count -gt 0) { $nOnRamp++; continue }
    if (@($askip | Where-Object { [math]::Sqrt(($ax - $_[0]) * ($ax - $_[0]) + ($ay - $_[1]) * ($ay - $_[1])) -lt 3000 }).Count -gt 0) { $nAskip++; continue }
    [void]$keep.Add($a) }
  if ($nOnRamp + $nAskip -gt 0) { Copy-Item "$O\arrows.csv" "$O\arrows-3-beforeRampFilter.csv" -Force; $keep | Export-Csv "$O\arrows.csv" -NoTypeInformation -Encoding UTF8 }
  Say "  arrows dropped: $nOnRamp on a ramp (no-paint box), $nAskip by the user's arrow skip list"
  Import-Csv "$O\arrows.csv" | Where-Object { $_.snap -match 'CHECK' } | ForEach-Object { Say ("  CHECK arrow {0} at {1},{2}: {3}" -f $_.type, $_.X_mm, $_.Y_mm, $_.snap) } }

# ---- 5. paint ----
if (-not $skipPaint) {
  Say '4. paint'
  $pp = @{ paths = "$O\paths.csv"; columns = "$O\columns.csv"; out = "$O\paint.csv"; edgeLayer = $edgeLayer; clLayer = $clLayer
           network = "$O\network.json"; baseX = $baseX; baseY = $baseY; dodgeMax = $dodgeMax }
  if ($noPaint) { $pp.noPaint = $noPaint }; if ($oneWay) { $pp.oneWay = $oneWay }
  & "$T\paint.ps1" @pp *>&1 | ForEach-Object { "$_" } | Where-Object { $_ -match '^(stub|road width|paint:)' } | ForEach-Object { Say "  $_" }
  if ($clRadius -gt 0) {
    Copy-Item "$O\paint.csv" "$O\paint-0-before-fillet.csv" -Force
    & python -I "$T\fillet-centre.py" "$O\paint-0-before-fillet.csv" "$O\paint.csv" $clRadius *>&1 | ForEach-Object { Say "  $_" } } }

# ---- 6. report ----
$cnt = @{ arrows = $(if (Test-Path "$O\arrows.csv") { @(Import-Csv "$O\arrows.csv").Count } else { 0 })
          bumps = $(if (Test-Path "$O\bumps.csv") { @(Import-Csv "$O\bumps.csv").Count } else { 0 })
          paint = $(if (Test-Path "$O\paint.csv") { @(Import-Csv "$O\paint.csv" | Select-Object -ExpandProperty piece -Unique).Count } else { 0 }) }
Say ("result: {0} arrows, {1} bumps, {2} paint pieces -> next: 02_place_markings.py (dry run first)" -f $cnt.arrows, $cnt.bumps, $cnt.paint)
$body = @("# $name - Ham $level son ke vach (Revit)", '', "Base point: $baseX, $baseY", "Run folder: $O",
          "Check pictures: network-check.png, arrows-preview.png", '', '```') + $log + @('```')
[IO.File]::WriteAllText((Join-Path $O 'report.md'), ($body -join "`r`n"), [Text.Encoding]::UTF8)
