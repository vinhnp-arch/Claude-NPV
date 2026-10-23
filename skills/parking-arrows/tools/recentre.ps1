# recentre.ps1 - rule (user 2026-10-20): the CENTRELINE is always exactly midway between the two aisle boundaries,
# even where the drawn centreline is off-centre. Rewrites a segment CSV in place (an export copy, never the DWG).
#   -file    centreline.csv (ax,ay,bx,by,id,...) or paths.csv (ax,ay,bx,by,bulge,layer,lt,id)
#   -edges   edges.csv (boundary segments), -edgeLayer the boundary layer
#   -layer   only rows on this layer are moved (paths.csv holds boundaries too); omit for centreline.csv
# Method:
#   1. every straight piece >= 1.5 m is sampled every 4 m: a ray each way to the nearest boundary (1.5-6 m away);
#      the piece moves sideways by the median of half the differences;
#   2. the move is stored at the piece's two vertices in ONE map for the whole file (pieces with the same direction are
#      averaged, crossing pieces are added), so separate LINE / ARC objects that share a vertex move together;
#   3. any other vertex takes the move of the map vertex it touches, or of the straight piece it sits ON (T-joins),
#      otherwise it is interpolated along its own chain - the line stays connected.
param([Parameter(Mandatory)][string]$file, [Parameter(Mandatory)][string]$edges, [string]$edgeLayer = '', [string]$layer = '',
      [double]$minSeg = 1500, [double]$minHalf = 1500, [double]$maxHalf = 6000, [double]$minMove = 30, [double]$maxMove = 2500,
      [switch]$report)
$rows = @(Import-Csv $file)
$bd = @(Import-Csv $edges | Where-Object { -not $edgeLayer -or $_.layer -eq $edgeLayer } |
        ForEach-Object { [pscustomobject]@{ ax = [double]$_.ax; ay = [double]$_.ay; bx = [double]$_.bx; by = [double]$_.by } })
function Ray($px, $py, $dx, $dy) {
  $best = $null
  foreach ($s in $bd) {
    $ex = $s.bx - $s.ax; $ey = $s.by - $s.ay; $den = $dx * $ey - $dy * $ex
    if ([math]::Abs($den) -lt 1e-9) { continue }
    $t = (($s.ax - $px) * $ey - ($s.ay - $py) * $ex) / $den; $u = (($s.ax - $px) * $dy - ($s.ay - $py) * $dx) / $den
    if ($t -gt 50 -and $u -ge -0.001 -and $u -le 1.001 -and ($best -eq $null -or $t -lt $best)) { $best = $t } }
  $best }
function Key($x, $y) { '{0},{1}' -f [math]::Round($x / 20), [math]::Round($y / 20) }   # 20 mm vertex grid
$hasBulge = $rows.Count -gt 0 -and ($rows[0].PSObject.Properties.Name -contains 'bulge')
$work = @($rows | Where-Object { -not $layer -or $_.layer -eq $layer })

# ---- 1 + 2: moves of the straight pieces, stored per vertex ----
$contrib = @{}; $pieces = New-Object System.Collections.ArrayList; $moved = 0; $checked = 0
foreach ($r in $work) {
  $b = if ($hasBulge) { [double]$r.bulge } else { 0 }
  $ax = [double]$r.ax; $ay = [double]$r.ay; $bx = [double]$r.bx; $by = [double]$r.by
  $dx = $bx - $ax; $dy = $by - $ay; $L = [math]::Sqrt($dx * $dx + $dy * $dy)
  if ([math]::Abs($b) -gt 1e-6 -or $L -lt $minSeg) { continue }
  $ux = $dx / $L; $uy = $dy / $L; $nx = - $uy; $ny = $ux; $checked++
  $offs = New-Object System.Collections.ArrayList
  for ($s = [math]::Min(1000, $L / 2); $s -le $L - [math]::Min(1000, $L / 2) + 1; $s += 4000) {
    $sx = $ax + $ux * $s; $sy = $ay + $uy * $s
    $tp = Ray $sx $sy $nx $ny; $tm = Ray $sx $sy (- $nx) (- $ny)
    if ($tp -ne $null -and $tm -ne $null -and $tp -ge $minHalf -and $tm -ge $minHalf -and $tp -le $maxHalf -and $tm -le $maxHalf) { [void]$offs.Add(($tp - $tm) / 2) } }
  $off = 0; if ($offs.Count) { $so = @($offs | Sort-Object); $off = $so[[math]::Floor($so.Count / 2)] }
  if ([math]::Abs($off) -lt $minMove -or [math]::Abs($off) -gt $maxMove) { $off = 0 } else { $moved++ }
  if ($report) { '  piece at {0},{1} len {2}: {3} valid samples -> move {4}' -f [math]::Round(($ax + $bx) / 2), [math]::Round(($ay + $by) / 2), [math]::Round($L), $offs.Count, [math]::Round($off) }
  [void]$pieces.Add([pscustomobject]@{ ax = $ax; ay = $ay; ux = $ux; uy = $uy; L = $L; mx = $nx * $off; my = $ny * $off; nx = $nx; ny = $ny })
  foreach ($p in @(@($ax, $ay), @($bx, $by))) { $k = Key $p[0] $p[1]
    if (-not $contrib.ContainsKey($k)) { $contrib[$k] = New-Object System.Collections.ArrayList }
    [void]$contrib[$k].Add(@(($nx * $off), ($ny * $off), $nx, $ny)) } }
$vmove = @{}
foreach ($k in $contrib.Keys) {
  $groups = New-Object System.Collections.ArrayList
  foreach ($c in $contrib[$k]) { $g = $null; foreach ($gg in $groups) { if ([math]::Abs($gg[2] * $c[2] + $gg[3] * $c[3]) -gt 0.9) { $g = $gg } }
    if ($g) { $g[0] = ($g[0] + $c[0]) / 2; $g[1] = ($g[1] + $c[1]) / 2 } else { [void]$groups.Add(@($c[0], $c[1], $c[2], $c[3])) } }
  $sx = 0; $sy = 0; foreach ($g in $groups) { $sx += $g[0]; $sy += $g[1] }
  $vmove[$k] = @($sx, $sy) }
function MoveOf($x, $y) {   # move of a vertex: map vertex, else a straight piece it sits on (T-join), else $null
  $k = Key $x $y; if ($vmove.ContainsKey($k)) { return $vmove[$k] }
  foreach ($p in $pieces) { $t = ($x - $p.ax) * $p.ux + ($y - $p.ay) * $p.uy; $o = [math]::Abs(($x - $p.ax) * $p.nx + ($y - $p.ay) * $p.ny)
    if ($t -gt 100 -and $t -lt $p.L - 100 -and $o -lt 50) { return @($p.mx, $p.my) } }
  return $null }

# ---- 3: apply along each chain (consecutive rows sharing a vertex) ----
$chains = New-Object System.Collections.ArrayList; $cur = New-Object System.Collections.ArrayList
foreach ($r in $work) {
  if ($cur.Count -gt 0) { $l = $cur[$cur.Count - 1]
    if ($l.id -ne $r.id -or [math]::Abs([double]$l.bx - [double]$r.ax) -gt 1 -or [math]::Abs([double]$l.by - [double]$r.ay) -gt 1) { [void]$chains.Add($cur); $cur = New-Object System.Collections.ArrayList } }
  [void]$cur.Add($r) }
if ($cur.Count) { [void]$chains.Add($cur) }
foreach ($ch in $chains) {
  $n = $ch.Count
  $vx = New-Object double[] ($n + 1); $vy = New-Object double[] ($n + 1); $mx = New-Object double[] ($n + 1); $my = New-Object double[] ($n + 1); $has = New-Object bool[] ($n + 1)
  for ($i = 0; $i -lt $n; $i++) { $vx[$i] = [double]$ch[$i].ax; $vy[$i] = [double]$ch[$i].ay }; $vx[$n] = [double]$ch[$n - 1].bx; $vy[$n] = [double]$ch[$n - 1].by
  for ($i = 0; $i -le $n; $i++) { $m = MoveOf $vx[$i] $vy[$i]; if ($m) { $mx[$i] = $m[0]; $my[$i] = $m[1]; $has[$i] = $true } }
  $known = @(0..$n | Where-Object { $has[$_] }); if ($known.Count -eq 0) { continue }
  $cum = New-Object double[] ($n + 1); for ($i = 1; $i -le $n; $i++) { $cum[$i] = $cum[$i - 1] + [math]::Sqrt(($vx[$i] - $vx[$i - 1]) * ($vx[$i] - $vx[$i - 1]) + ($vy[$i] - $vy[$i - 1]) * ($vy[$i] - $vy[$i - 1])) }
  for ($i = 0; $i -le $n; $i++) {
    if ($has[$i]) { continue }
    $p = @($known | Where-Object { $_ -lt $i }); $q = @($known | Where-Object { $_ -gt $i })
    if ($p.Count -and $q.Count) { $a = $p[-1]; $c = $q[0]; $w = ($cum[$i] - $cum[$a]) / [math]::Max(1e-6, $cum[$c] - $cum[$a]); $mx[$i] = $mx[$a] + ($mx[$c] - $mx[$a]) * $w; $my[$i] = $my[$a] + ($my[$c] - $my[$a]) * $w }
    elseif ($p.Count) { $mx[$i] = $mx[$p[-1]]; $my[$i] = $my[$p[-1]] } else { $mx[$i] = $mx[$q[0]]; $my[$i] = $my[$q[0]] } }
  for ($i = 0; $i -lt $n; $i++) {
    $ch[$i].ax = [math]::Round($vx[$i] + $mx[$i], 2); $ch[$i].ay = [math]::Round($vy[$i] + $my[$i], 2)
    $ch[$i].bx = [math]::Round($vx[$i + 1] + $mx[$i + 1], 2); $ch[$i].by = [math]::Round($vy[$i + 1] + $my[$i + 1], 2) } }
$rows | Export-Csv $file -NoTypeInformation -Encoding UTF8
"recentre: $moved of $checked straight centreline pieces moved to the middle of the aisle -> $([IO.Path]::GetFileName($file))"
