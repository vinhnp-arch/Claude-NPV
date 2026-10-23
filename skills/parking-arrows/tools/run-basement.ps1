# run-basement.ps1 - ONE run per basement: arrows + aisle paint into a copy of the user's DWG, plus a check PDF and a report.
# The user's DWG is never modified: everything happens on copies inside -outDir.
#
# Per-file facts (ask the user, see SKILL.md "Ask first"):
#   -dwg           the user's DWG                         -level        basement number N (group block "mui ten ham N")
#   -clLayer       centreline layer (CT1/CT5: A-Line)     -edgeLayer    aisle boundary layer (CT1/CT5: A-line2)
#   -trafficBlock  block holding both (CT: "giao thong*") -columnBlock  column grid block (CT5: "CT5_Luoi cot Ham")
#   ramp, one of:  -rampLayers "*RAMP*,*DOC*" (a centreline that STOPS at the ramp; free end near ramp geometry = ramp)
#                  -rampMouths "X,Y,DIR"  (ramp INSIDE an aisle; DIR = drive-in direction from this level; ask which end)
#   -noPaint "x0,y0,x1,y1;..."  no-paint boxes (ramps: along = ramp hatch extent, across = aisle edges +-50)
#   -oneWay  "x,y;..."          points on one-way aisles (user decides) -> white centreline
# Example:
#   run-basement.ps1 -dwg "C:\...\H2 CT1 test.dwg" -level 2 -outDir "C:\...\scratchpad\ct1" -columnBlock "CT1_Luoi cot Ham" `
#                    -rampMouths "-90262,-191949,E" -noPaint "-90262,-195481,-68010,-188381"
param([Parameter(Mandatory)][string]$dwg, [Parameter(Mandatory)][int]$level, [Parameter(Mandatory)][string]$outDir,
      [string]$clLayer = 'A-Line', [string]$edgeLayer = 'A-line2', [string]$trafficBlock = 'giao thong*',
      [string]$columnBlock = '', [string]$columnLayers = '', [string]$gridBlock = '',
      [string]$rampLayers = '', [string]$rampPattern = '', [string]$rampMouths = '',
      [string]$noPaint = '', [string]$oneWay = '', [string]$arrowLayer = 'A-SYMBOL',
      [switch]$skipArrows, [switch]$skipPaint, [switch]$keepSource, [switch]$skipBumps,
      [string]$bumpSkip = '',   # user's bump corrections "x,y;..." (bump centres to leave out)
      [string]$arrowSkip = '',  # user's arrow corrections "x,y;..." (arrows within 3 m are left out; user 2026-10-22)
      [double]$clRadius = 1500, # centreline paint: every turn filleted to this radius (user 2026-10-22); 0 = keep as drawn
      [string]$area = '',       # "x0,y0,x1,y1": several levels in one DWG - grid, columns and crosswalks only from this area
      [string]$outName = '')    # output DWG name (no extension); lets several levels chain into ONE file
$ErrorActionPreference = 'Stop'
$T = $PSScriptRoot; $TL = $T.Replace('\', '/')
if (-not (Test-Path $dwg)) { throw "DWG not found: $dwg" }
if ($dwg -like 'A:\*') { throw 'Drive A:\ is off-limits (user rule).' }
New-Item -ItemType Directory -Force $outDir | Out-Null
$O = (Resolve-Path $outDir).Path; $OL = $O.Replace('\', '/')
$name = [IO.Path]::GetFileNameWithoutExtension($dwg)
$acc = Get-ChildItem 'C:\Program Files\Autodesk' -Recurse -Filter accoreconsole.exe -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
if (-not $acc) { throw 'accoreconsole.exe not found' }
$log = New-Object System.Collections.ArrayList
function Say($m) { Write-Host $m; [void]$log.Add($m) }
function Lsp([string]$s) { if ($s) { '"' + $s.Replace('\', '/').Replace('"', '\"') + '"' } else { 'nil' } }
function RunScr([string]$dwgPath, [string]$scr, [string]$pattern) {
  $scrPath = Join-Path $O ([IO.Path]::GetFileNameWithoutExtension($dwgPath) + '-' + [guid]::NewGuid().ToString('N').Substring(0, 6) + '.scr')
  [IO.File]::WriteAllText($scrPath, ($scr.TrimEnd() + "`r`n"))   # final newline: without it the last "_Y" is never entered and QUIT hangs
  $logPath = "$scrPath.log"
  $p = Start-Process -FilePath $acc -ArgumentList @('/i', "`"$dwgPath`"", '/s', "`"$scrPath`"", '/l', 'en-US') -NoNewWindow -PassThru -RedirectStandardOutput $logPath
  if (-not $p.WaitForExit(900000)) { $p.Kill(); throw "AutoCAD step timed out (15 min) - a prompt was probably not answered; see $logPath" }
  $txt = ([IO.File]::ReadAllText($logPath)) -replace "`0", ''
  foreach ($l in ($txt -split "`r?`n")) { if ($l -match $pattern -and $l -notmatch '^Command:') { Say ('  ' + $l.Trim()) } } }

Say "== $name (Ham $level) =="
# ---- 1. exports from a work copy ----
$work = Join-Path $O 'work.dwg'; Copy-Item $dwg $work -Force
$scr = @"
(load "$TL/export-grid.lsp")
(setq *GB-PATTERN* $(Lsp $gridBlock) *GB-AREA* $(if ($area) { "'(" + ($area.Split(',') -join ' ') + ")" } else { 'nil' }))
GRIDBASE
(load "$TL/export-centreline.lsp")
(setq *CL-LAYER* $(Lsp $clLayer) *CL-PATTERN* $(Lsp $trafficBlock) *CL-OUT* "centreline.csv")
CLEXPORT
$(if ($rampLayers) { "(setq *CL-LAYER* $(Lsp $rampLayers) *CL-PATTERN* $(Lsp $rampPattern) *CL-OUT* `"ramps.csv`")`nCLEXPORT" })
(load "$TL/export-edges.lsp")
(setq *PE-PATTERN* $(Lsp $trafficBlock))
EDGEEXPORT
(load "$TL/export-paths.lsp")
(setq *PX-LAYERS* $(Lsp "$clLayer,$edgeLayer") *PX-PATTERN* $(Lsp $trafficBlock) *PX-OUT* "paths.csv")
PATHEXPORT
(load "$TL/export-columns.lsp")
(setq *CE-BLOCK* $(Lsp $columnBlock) *CE-LAYERS* $(Lsp $columnLayers))
COLEXPORT
(load "$TL/export-crosswalks.lsp")
(setq *CW-OUT* "$OL/crosswalks.csv")
CWEXPORT
_.QUIT
_Y
"@
Say '1. exporting (read-only, on a copy)'
RunScr $work $scr '^(GRIDBASE: |CLEXPORT:|EDGEEXPORT:|PATHEXPORT:|COLEXPORT:|CWEXPORT:|.*error)'
if (-not (Test-Path "$O\base.txt")) { throw 'Grid X1/Y1 not found - pass -gridBlock' }
$b = (Get-Content "$O\base.txt" -Raw).Trim().Split(','); $baseX = [double]$b[0]; $baseY = [double]$b[1]
# several levels in one drawing: keep only this level's columns and crosswalks
if ($area) {
  $ar = $area.Split(',') | ForEach-Object { [double]$_ }
  function InA($x, $y) { $x -ge $ar[0] -and $x -le $ar[2] -and $y -ge $ar[1] -and $y -le $ar[3] }
  $cols = @(Import-Csv "$O\columns.csv" | Where-Object { InA ([double]$_.x0) ([double]$_.y0) })
  $cols | Export-Csv "$O\columns.csv" -NoTypeInformation -Encoding UTF8; Say "  area: $($cols.Count) columns in this level"
  if (Test-Path "$O\crosswalks.csv") { $cwl = @(Import-Csv "$O\crosswalks.csv" | Where-Object { InA ([double]$_.cx) ([double]$_.cy) })
    if ($cwl.Count) { $cwl | Export-Csv "$O\crosswalks.csv" -NoTypeInformation -Encoding UTF8 } else { Set-Content "$O\crosswalks.csv" 'kind,x1,y1,x2,y2,cx,cy,span,bars,handle,layer' }
    Say "  area: $($cwl.Count) crosswalks in this level" } }
# the centreline is ALWAYS midway between the boundaries (user 2026-10-20): move the exported centreline (network)
# and the painted centreline (paths) to the middle of the aisle before anything uses them
& "$T\recentre.ps1" -file "$O\centreline.csv" -edges "$O\edges.csv" -edgeLayer $edgeLayer *>&1 | ForEach-Object { Say "  $_" }
& "$T\recentre.ps1" -file "$O\paths.csv" -edges "$O\edges.csv" -edgeLayer $edgeLayer -layer $clLayer *>&1 | ForEach-Object { Say "  $_" }
# no-paint boxes: when none are given, one box around each ramp outline from ramps.csv (+100 mm)
if (-not $noPaint -and (Test-Path "$O\ramps.csv")) {
  $bx = New-Object System.Collections.ArrayList
  Import-Csv "$O\ramps.csv" | Group-Object id | ForEach-Object {
    $xs = $_.Group | ForEach-Object { [double]$_.ax; [double]$_.bx }; $ys = $_.Group | ForEach-Object { [double]$_.ay; [double]$_.by }
    [void]$bx.Add(@(($xs | Measure-Object -Minimum).Minimum, ($ys | Measure-Object -Minimum).Minimum, ($xs | Measure-Object -Maximum).Maximum, ($ys | Measure-Object -Maximum).Maximum)) }
  # a ramp can be drawn as several pieces (TH: 10 small A-line2 parts): merge pieces less than 3 m apart into one box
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
& "$T\build-network.ps1" @nb *>&1 | ForEach-Object { "$_" } | Where-Object { $_ -match '^(network:|rule 4|ramp|pass-through)' } | ForEach-Object { Say "  $_" }
& "$T\draw-network.ps1" -lines "$O\nodes-lines.csv" -edges "$O\edges.csv" -nodes "$O\nodes.csv" -out "$O\network-check.png" -x0 $x0 -x1 $x1 -y0 $y0 -y1 $y1 -W $W -edgeLayer $edgeLayer

# ---- 4a. speed bumps for the user's crosswalks (arrays of "crosswalk bar") ----
# Crosswalks and bumps come BEFORE arrows (user 2026-10-16): arrows that sit on them are shifted, the rest stay.
$doBumps = $false
$hasCw = (Test-Path "$O\crosswalks.csv") -and @(Import-Csv "$O\crosswalks.csv" | Where-Object { $_.kind -eq 'array' }).Count -gt 0
if (-not $skipBumps) {   # junction / stub bumps need no crosswalks (TH test, 2026-10-20)
  if (-not (Test-Path "$O\crosswalks.csv")) { Set-Content "$O\crosswalks.csv" 'kind,x1,y1,x2,y2,cx,cy,span,bars,handle,layer' }
  Say '3. speed bumps'
  & "$T\place-bumps.ps1" -crosswalks "$O\crosswalks.csv" -lines "$O\nodes-lines.csv" -nodes "$O\nodes.csv" -network "$O\network.json" -out "$O\bumps.csv" -skip $bumpSkip *>&1 | ForEach-Object { Say "  $_" }
  $doBumps = Test-Path "$O\bumps.csv" }
# obstacles for the arrows = columns + crosswalk bars + bumps (boxes in model coordinates)
$obs = New-Object System.Collections.ArrayList
Import-Csv "$O\columns.csv" | ForEach-Object { [void]$obs.Add($_) }
function BoxOf($pts, $lay) { $xs = $pts | ForEach-Object { $_[0] }; $ys = $pts | ForEach-Object { $_[1] }
  [pscustomobject]@{ x0 = [math]::Round(($xs | Measure-Object -Minimum).Minimum); y0 = [math]::Round(($ys | Measure-Object -Minimum).Minimum)
                     x1 = [math]::Round(($xs | Measure-Object -Maximum).Maximum); y1 = [math]::Round(($ys | Measure-Object -Maximum).Maximum); layer = $lay } }
if ($hasCw) { foreach ($c in (Import-Csv "$O\crosswalks.csv" | Where-Object { $_.kind -eq 'array' })) {
  $px = [double]$c.x1; $py = [double]$c.y1; $qx = [double]$c.x2; $qy = [double]$c.y2; $l = [double]$c.span
  $ux = ($qx - $px) / $l; $uy = ($qy - $py) / $l; $dx = - $uy * 500; $dy = $ux * 500; $ex = $ux * 50; $ey = $uy * 50
  [void]$obs.Add((BoxOf @(@(($px - $ex + $dx), ($py - $ey + $dy)), @(($px - $ex - $dx), ($py - $ey - $dy)), @(($qx + $ex + $dx), ($qy + $ey + $dy)), @(($qx + $ex - $dx), ($qy + $ey - $dy))) 'crosswalk')) } }
if ($doBumps) { foreach ($b in (Import-Csv "$O\bumps.csv")) {
  $r = [double]$b.rot * [math]::PI / 180; $c0 = [math]::Cos($r); $s0 = [math]::Sin($r); $bx = [double]$b.x; $by = [double]$b.y
  $pts = foreach ($lp in @(@(0, 0), @(1600, 0), @(1600, 390), @(0, 390))) { , @(($bx + $c0 * $lp[0] - $s0 * $lp[1]), ($by + $s0 * $lp[0] + $c0 * $lp[1])) }
  [void]$obs.Add((BoxOf $pts 'bump')) } }
$obs | Select-Object x0, y0, x1, y1, layer | Export-Csv "$O\obstacles.csv" -NoTypeInformation -Encoding UTF8

# ---- 4. arrows ----
if (-not $skipArrows) {
  Say '3b. arrows'
  & "$T\place-arrows.ps1" -network "$O\network.json" -pagePng "$O\background.png" -outPng "$O\arrows-preview.png" -outCsv "$O\arrows-1-raw.csv" *>&1 | ForEach-Object { "$_" } | Where-Object { $_ -match 'pointers:|CHECK|AT OPENING' } | ForEach-Object { Say "  $_" }
  & "$T\snap-lanes.ps1" -arrows "$O\arrows-1-raw.csv" -edges "$O\edges.csv" -baseX $baseX -baseY $baseY -out "$O\arrows-2-snap.csv" -edgeLayer $edgeLayer *>&1 | ForEach-Object { Say "  $_" }
  & "$T\avoid-columns.ps1" -arrows "$O\arrows-2-snap.csv" -columns "$O\obstacles.csv" -baseX $baseX -baseY $baseY -out "$O\arrows.csv" -maxShift 4000 *>&1 | ForEach-Object { Say "  (columns, crosswalks, bumps) $_" }
  # never on a ramp (user 2026-10-22): drop arrows inside a no-paint (ramp) box, and the user's per-project deletions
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
           network = "$O\network.json"; baseX = $baseX; baseY = $baseY }
  if ($noPaint) { $pp.noPaint = $noPaint }; if ($oneWay) { $pp.oneWay = $oneWay }
  & "$T\paint.ps1" @pp *>&1 | ForEach-Object { "$_" } | Where-Object { $_ -match '^(stub|road width|paint:)' } | ForEach-Object { Say "  $_" }
  if ($clRadius -gt 0) {   # every centreline turn = one fillet of $clRadius (user 2026-10-22)
    Copy-Item "$O\paint.csv" "$O\paint-0-before-fillet.csv" -Force
    & python -I "$T\fillet-centre.py" "$O\paint-0-before-fillet.csv" "$O\paint.csv" $clRadius *>&1 | ForEach-Object { Say "  $_" } } }

# ---- 6. place everything into ONE copy + plot ----
Say '5. drawing'
$oN = if ($outName) { $outName } else { "$name - markings" }
$final = Join-Path $O "$oN.dwg"
if (Test-Path $final) { $bk = Join-Path $O '_backup'; New-Item -ItemType Directory -Force $bk | Out-Null; Copy-Item $final (Join-Path $bk ("$oN" + '_' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.dwg')) }
if ((Resolve-Path $dwg).Path -ne $final) { Copy-Item $dwg $final -Force }
$pdf = Join-Path $O $(if ($outName) { "$outName - Ham $level.pdf" } else { "$name - markings.pdf" })
$scr = ''
if (-not $skipArrows) { $scr += "(load `"$TL/place-arrows.lsp`")`n(setq *PA-CSV* `"$OL/arrows.csv`" *PA-BASE* '($baseX $baseY) *PA-GROUP* `"mui ten ham $level`" *PA-LAYER* $(Lsp $arrowLayer))`nPLACEARROWS`n" }
if (-not $skipPaint) { $scr += "(load `"$TL/place-paint.lsp`")`n(setq *PP-CSV* `"$OL/paint.csv`")`nPAINTPLACE`n" }
if ($doBumps) { $scr += "(load `"$TL/place-speedbump.lsp`")`n(setq *SB-CSV* `"$OL/bumps.csv`" *SB-GROUP* `"go giam toc ham $level`" *SB-BASE* '($baseX $baseY))`nSPEEDBUMP`n" }
if (-not $skipPaint -and -not $keepSource) { $scr += "(load `"$TL/hide-source.lsp`")`n(setq *HS-PATTERN* $(Lsp $trafficBlock))`nHIDESOURCE`n" }
$scr += @"
_.QSAVE
_.-PLOT
Y
Model
DWG To PDF.pc3
ISO full bleed A0 (1189.00 x 841.00 MM)
M
L
N
W
$x0,$y0
$x1,$y1
F
C
Y
.
Y
A
"$pdf"
N
Y
_.QUIT
_Y
"@
RunScr $final $scr '^(PLACEARROWS:|PAINTPLACE:|SPEEDBUMP:|HIDESOURCE:|.*[Ee]rror)'

# ---- 7. report ----
$rep = Join-Path $O 'report.md'
$body = @("# $name - Ham $level markings", '', "Base point X1/Y1: $baseX, $baseY", "Output: $final", "PDF: $pdf",
          "Check pictures: network-check.png, arrows-preview.png", '', '```') + $log + @('```')
[IO.File]::WriteAllText($rep, ($body -join "`r`n"), [Text.Encoding]::UTF8)
Say "done -> $final"
