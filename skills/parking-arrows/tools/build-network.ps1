# build-network.ps1 - build the aisle network JSON (input of place-arrows.ps1) straight from the DWG's driving centreline.
# Read-only: reads CSVs, writes a JSON + a node CSV. No drawing is touched.
#
# Inputs (exported from a COPY of the DWG with accoreconsole):
#   -centreline  centreline.csv from export-centreline.lsp (CLEXPORT, layer = ask the user; CT5: A-Line)
#   -ramps       optional: ramps.csv from CLEXPORT on the ramp layer/xref (*CL-OUT* "ramps.csv"). A centreline end
#                within RAMP_NEAR_MM of ramp geometry is a ramp mouth; other free ends are dead ends.
#   -baseX -baseY  drawing coords of the reference point (grid X1/Y1) -> "ref" (mmX 0, mmY 0)
#   -x0 -y1 -mmPerPx -width   preview frame: px = (X-x0)/mmPerPx, py = (y1-Y)/mmPerPx (same frame as the preview PNG)
#
# Method (see SKILL.md "Network from the DWG centreline"):
#   1. drop tiny objects (symbols on the same layer), split arcs are already chords
#   2. merge collinear pieces into straight LINES (>= MIN_LINE_MM); lines that continue each other with a small bend form a chain
#   3. a NODE = where two non-parallel lines meet or would meet if extended (<= NODE_REACH_MM past their ends) and are
#      actually joined in the drawing (path search through the fillet arcs). Candidates closer than NODE_MERGE_MM = one node.
#      Open directions = the sides on which the lines continue.
#   4. walk every open direction along its line to the next node (=> segment) or to a free end (=> dead end or ramp)
#   5. rule 4: two nodes joined by a segment shorter than STAGGER_MM become one crossroads
#   -rampMouths "X,Y,DIR;..."  ramps that sit INSIDE an aisle whose centreline runs straight through (CT1 Ham 2).
#                X,Y = where the ramp starts on this level (mm, drawing coords), DIR = direction a car drives INTO
#                the ramp from this level (N/S/E/W; ask the user which end is on this level). The run is cut there:
#                the near node keeps the move toward the ramp, the far part of the aisle (another level) is dropped.
param([string]$centreline, [string]$ramps = '', [string]$rampMouths = '', [double]$baseX, [double]$baseY,
      [double]$x0, [double]$y1, [double]$mmPerPx = 50, [int]$width = 2400,
      [string]$outJson, [string]$outNodes = '', [string]$source = '',
      [double]$chainGap = 1000, [switch]$chainedNotChamfer)
# -chainGap           CHAIN_GAP_MM override. 254HQV Ham 5 (Revit, 2026-11-19): gentle 15-20 deg bends drawn with big-radius
#                     arcs leave 1.06-1.8 m between the straight pieces; 2000 joins them. Default 1000 = CT1/CT5 behaviour.
# -chainedNotChamfer  a short diagonal that CONTINUES another line with a small bend (a chain link) is part of a curved
#                     aisle, not a corner chamfer, so it can make a node (254HQV Ham 5 south-west corner). Default off.
$MIN_OBJ_MM    = 3000   # objects smaller than this (bbox diagonal) are symbols, not centreline
$MERGE_ANG_DEG = 1.5    # collinear pieces: angle tolerance
$MERGE_OFF_MM  = 100    # collinear pieces: sideways tolerance
$MERGE_GAP_MM  = 1500   # collinear pieces: largest gap bridged (CT5 had a 0.6 m break; the ramp gap is 5.8 m)
$MIN_LINE_MM   = 1500   # shorter straight runs are arc chords / chamfers, not aisles
$CHAIN_ANG_DEG = 25     # a line continuing another with a bend below this is the same aisle (no node)
$CHAIN_GAP_MM  = $chainGap
$NODE_ANG_DEG  = 30     # lines meeting at a larger angle form a node
$NODE_REACH_MM = 6500   # a line may stop this far before the node (fillet radius ~3-6 m)
$SIDE_MM       = 1000   # a line continues on a side if it runs this far past the node
$NODE_MERGE_MM = 1500
$STAGGER_MM    = 5000   # rule 4
$AISLE_MM      = 5500   # user: aisles are usually about 5500 wide (mouth width / half width)
$LANE_MM       = 1500   # same as place-arrows.ps1 (snap-lanes.ps1 corrects it from the real edges)
$RAMP_NEAR_MM  = 5000
$D2R = [math]::PI / 180

# ---------- 1. read + drop symbols ----------
$rows = Import-Csv $centreline
$byId = $rows | Group-Object id
$segs = New-Object System.Collections.ArrayList
$dropped = 0
foreach ($grp in $byId) {
  $xs = @(); $ys = @(); foreach ($r in $grp.Group) { $xs += [double]$r.ax, [double]$r.bx; $ys += [double]$r.ay, [double]$r.by }
  $mx = $xs | Measure-Object -Minimum -Maximum; $my = $ys | Measure-Object -Minimum -Maximum
  $diag = [math]::Sqrt([math]::Pow($mx.Maximum - $mx.Minimum, 2) + [math]::Pow($my.Maximum - $my.Minimum, 2))
  # a symbol = small AND closed (squares, triangles). Small open pieces (short fillet arcs at chamfered corners) are kept.
  $f0 = $grp.Group[0]; $fN = $grp.Group[$grp.Group.Count - 1]
  $closed = ([math]::Abs([double]$f0.ax - [double]$fN.bx) + [math]::Abs([double]$f0.ay - [double]$fN.by)) -lt 20
  if ($diag -lt $MIN_OBJ_MM -and $closed) { $dropped++; continue }
  foreach ($r in $grp.Group) {
    $sax = [double]$r.ax; $say = [double]$r.ay; $sbx = [double]$r.bx; $sby = [double]$r.by
    $sl = [math]::Sqrt(($sbx - $sax) * ($sbx - $sax) + ($sby - $say) * ($sby - $say))
    if ($sl -lt 1) { continue }
    [void]$segs.Add([pscustomobject]@{ ax = $sax; ay = $say; bx = $sbx; by = $sby; len = $sl; ux = ($sbx - $sax) / $sl; uy = ($sby - $say) / $sl; grp = -1 }) } }
Write-Host "segments: $($segs.Count)  (dropped $dropped small objects)"

# ---------- 2. straight lines ----------
$parent = @{}; for ($i = 0; $i -lt $segs.Count; $i++) { $parent[$i] = $i }
function Find($i) { while ($parent[$i] -ne $i) { $parent[$i] = $parent[$parent[$i]]; $i = $parent[$i] }; return $i }
function Union($i, $j) { $ri = Find $i; $rj = Find $j; if ($ri -ne $rj) { $parent[$ri] = $rj } }
$cosMerge = [math]::Cos($MERGE_ANG_DEG * $D2R)
for ($i = 0; $i -lt $segs.Count; $i++) { $si = $segs[$i]
  for ($j = $i + 1; $j -lt $segs.Count; $j++) { $sj = $segs[$j]
    if ([math]::Abs($si.ux * $sj.ux + $si.uy * $sj.uy) -lt $cosMerge) { continue }
    $o1 = [math]::Abs(($sj.ax - $si.ax) * (-$si.uy) + ($sj.ay - $si.ay) * $si.ux)
    $o2 = [math]::Abs(($sj.bx - $si.ax) * (-$si.uy) + ($sj.by - $si.ay) * $si.ux)
    if ($o1 -gt $MERGE_OFF_MM -or $o2 -gt $MERGE_OFF_MM) { continue }
    $p1 = ($sj.ax - $si.ax) * $si.ux + ($sj.ay - $si.ay) * $si.uy; $p2 = ($sj.bx - $si.ax) * $si.ux + ($sj.by - $si.ay) * $si.uy
    $lo = [math]::Min($p1, $p2); $hi = [math]::Max($p1, $p2)
    $gap = [math]::Max($lo - $si.len, 0 - $hi)
    if ($gap -le $MERGE_GAP_MM) { Union $i $j } } }
$lines = New-Object System.Collections.ArrayList
foreach ($g in (0..($segs.Count - 1) | Group-Object { Find $_ })) {
  $members = @($g.Group | ForEach-Object { $segs[$_] })
  $ref = $members | Sort-Object len -Descending | Select-Object -First 1
  $ux = $ref.ux; $uy = $ref.uy
  if ($ux -lt -1e-9 -or ([math]::Abs($ux) -lt 1e-9 -and $uy -lt 0)) { $ux = -$ux; $uy = -$uy }   # canonical: points E or N
  $ts = @(); foreach ($m in $members) { $ts += (($m.ax - $ref.ax) * $ux + ($m.ay - $ref.ay) * $uy); $ts += (($m.bx - $ref.ax) * $ux + ($m.by - $ref.ay) * $uy) }
  $mm = $ts | Measure-Object -Minimum -Maximum
  if ($mm.Maximum - $mm.Minimum -lt $MIN_LINE_MM) { continue }
  $L = [pscustomobject]@{ id = $lines.Count; ox = $ref.ax; oy = $ref.ay; ux = $ux; uy = $uy; s0 = $mm.Minimum; s1 = $mm.Maximum; segIdx = @($g.Group) }
  foreach ($k in $g.Group) { $segs[$k].grp = $L.id }
  [void]$lines.Add($L) }
function LPt($L, [double]$t) { , @(($L.ox + $L.ux * $t), ($L.oy + $L.uy * $t)) }
function LPar($L, [double]$px, [double]$py) { ($px - $L.ox) * $L.ux + ($py - $L.oy) * $L.uy }
Write-Host "lines: $($lines.Count)"
if ($outNodes) {   # debug: the straight lines found, same columns as centreline.csv
  $lines | ForEach-Object { $pa = LPt $_ $_.s0; $pb = LPt $_ $_.s1
    [pscustomobject]@{ ax = [math]::Round($pa[0]); ay = [math]::Round($pa[1]); bx = [math]::Round($pb[0]); by = [math]::Round($pb[1]); id = $_.id; source = 'line' } } |
    Export-Csv ($outNodes -replace '\.csv$', '-lines.csv') -NoTypeInformation -Encoding UTF8 }

# chains: line ends that continue each other with a small bend
$cosChain = [math]::Cos($CHAIN_ANG_DEG * $D2R)
$link = @{}   # key "lineId:+1" / "lineId:-1" -> @(otherLineId, otherEndSign)
foreach ($A in $lines) { foreach ($B in $lines) { if ($B.id -le $A.id) { continue }
  $c = [math]::Abs($A.ux * $B.ux + $A.uy * $B.uy); if ($c -lt $cosChain -or $c -ge $cosMerge) { continue }
  foreach ($ea in 1, -1) { $pa = LPt $A $(if ($ea -gt 0) { $A.s1 } else { $A.s0 })
    foreach ($eb in 1, -1) { $pb = LPt $B $(if ($eb -gt 0) { $B.s1 } else { $B.s0 })
      if ([math]::Sqrt([math]::Pow($pa[0] - $pb[0], 2) + [math]::Pow($pa[1] - $pb[1], 2)) -le $CHAIN_GAP_MM) {
        $link["$($A.id):$ea"] = @($B.id, $eb); $link["$($B.id):$eb"] = @($A.id, $ea) } } } } }

# ---------- vertex graph for "really joined" checks ----------
function VKey([double]$x, [double]$y) { "{0},{1}" -f [math]::Round($x / 50), [math]::Round($y / 50) }
$adj = @{}; $vpos = @{}; $vline = @{}
foreach ($s in $segs) { $ka = VKey $s.ax $s.ay; $kb = VKey $s.bx $s.by
  $vpos[$ka] = @($s.ax, $s.ay); $vpos[$kb] = @($s.bx, $s.by)
  if (-not $adj[$ka]) { $adj[$ka] = New-Object System.Collections.ArrayList }; if (-not $adj[$kb]) { $adj[$kb] = New-Object System.Collections.ArrayList }
  [void]$adj[$ka].Add($kb); [void]$adj[$kb].Add($ka)
  if ($s.grp -ge 0) { if (-not $vline[$ka]) { $vline[$ka] = @{} }; if (-not $vline[$kb]) { $vline[$kb] = @{} }; $vline[$ka][$s.grp] = 1; $vline[$kb][$s.grp] = 1 } }
# an arc that ends partway along a straight line (T-junction) shares no vertex with it: join the arc end to that line
$JOIN_TOL_MM = 250
$vkeys = @($vpos.Keys)
foreach ($k in $vkeys) { $px = $vpos[$k][0]; $py = $vpos[$k][1]
  foreach ($s in $segs) {
    if ($px -lt [math]::Min($s.ax, $s.bx) - $JOIN_TOL_MM -or $px -gt [math]::Max($s.ax, $s.bx) + $JOIN_TOL_MM) { continue }
    if ($py -lt [math]::Min($s.ay, $s.by) - $JOIN_TOL_MM -or $py -gt [math]::Max($s.ay, $s.by) + $JOIN_TOL_MM) { continue }
    $t = [math]::Max(0.0, [math]::Min($s.len, ($px - $s.ax) * $s.ux + ($py - $s.ay) * $s.uy))
    if ([math]::Sqrt([math]::Pow($s.ax + $s.ux * $t - $px, 2) + [math]::Pow($s.ay + $s.uy * $t - $py, 2)) -gt $JOIN_TOL_MM) { continue }
    $ka = VKey $s.ax $s.ay; $kb = VKey $s.bx $s.by
    foreach ($kk in $ka, $kb) { if ($kk -ne $k -and -not $adj[$k].Contains($kk)) { [void]$adj[$k].Add($kk); [void]$adj[$kk].Add($k) } } } }
$ends = @($adj.Keys | Where-Object { $adj[$_].Count -eq 1 })
# small breaks: a loose end joins any point within MERGE_GAP_MM (CT5: 0.6 m break where two arcs meet)
foreach ($ka in $ends) { foreach ($kb in $vkeys) { if ($ka -eq $kb -or $adj[$ka].Contains($kb)) { continue }
  $d = [math]::Sqrt([math]::Pow($vpos[$ka][0] - $vpos[$kb][0], 2) + [math]::Pow($vpos[$ka][1] - $vpos[$kb][1], 2))
  if ($d -le $MERGE_GAP_MM) { [void]$adj[$ka].Add($kb); [void]$adj[$kb].Add($ka) } } }
function OnLine($k, $Lid) {   # vertex belongs to the line, or is an arc end touching it (T-join edge to its segment)
  if ($vline[$k] -and $vline[$k][$Lid]) { return $true }
  foreach ($nb in $adj[$k]) { if ($vline[$nb] -and $vline[$nb][$Lid]) { return $true } }
  return $false }
function Joined($Lid, $Mid, [double]$px, [double]$py, [double]$reach = $NODE_REACH_MM) {
  # long through-lines have no vertex near the node, so seed with the arc ends touching them (CT1 Ham 2)
  $rad = $reach + 3000; $seen = @{}; $q = New-Object System.Collections.Queue
  foreach ($k in $vpos.Keys) {
    if ([math]::Sqrt([math]::Pow($vpos[$k][0] - $px, 2) + [math]::Pow($vpos[$k][1] - $py, 2)) -gt $rad) { continue }
    if (OnLine $k $Lid) { $q.Enqueue($k); $seen[$k] = 1 } }
  while ($q.Count -gt 0) { $k = $q.Dequeue()
    if (OnLine $k $Mid) { return $true }
    foreach ($n in $adj[$k]) { if ($seen[$n]) { continue }
      if ([math]::Sqrt([math]::Pow($vpos[$n][0] - $px, 2) + [math]::Pow($vpos[$n][1] - $py, 2)) -gt $rad) { continue }
      $seen[$n] = 1; $q.Enqueue($n) } }
  return $false }

# ---------- 3. nodes ----------
function Compass([double]$vx, [double]$vy) { if ([math]::Abs($vx) -ge [math]::Abs($vy)) { if ($vx -gt 0) { 'E' } else { 'W' } } else { if ($vy -gt 0) { 'N' } else { 'S' } } }
$cosNode = [math]::Cos($NODE_ANG_DEG * $D2R)
$cands = New-Object System.Collections.ArrayList
$NODE_LINE_MM = 5000   # shorter lines (45-degree chamfers at corners) don't make nodes; the corner is where the long lines meet
$CHAMFER_MM   = 12000  # a diagonal line (>20 deg off the axes) shorter than this is a corner chamfer (CT1 Ham 2: 7.6 m)
$isCham = @{}
foreach ($L in $lines) { $ang = [math]::Atan2([math]::Abs($L.uy), [math]::Abs($L.ux)) * 180 / [math]::PI
  $isCham[$L.id] = ([math]::Min($ang, 90 - $ang) -gt 20 -and ($L.s1 - $L.s0) -lt $CHAMFER_MM)
  if ($chainedNotChamfer -and ($link["$($L.id):1"] -or $link["$($L.id):-1"])) { $isCham[$L.id] = $false } }
function EndDist($L, $p) { $e0 = LPt $L $L.s0; $e1 = LPt $L $L.s1
  [math]::Min([math]::Sqrt([math]::Pow($e0[0] - $p[0], 2) + [math]::Pow($e0[1] - $p[1], 2)), [math]::Sqrt([math]::Pow($e1[0] - $p[0], 2) + [math]::Pow($e1[1] - $p[1], 2))) }
foreach ($A in $lines) { foreach ($B in $lines) { if ($B.id -le $A.id) { continue }
  if ($A.s1 - $A.s0 -lt $NODE_LINE_MM -or $B.s1 - $B.s0 -lt $NODE_LINE_MM) { continue }
  if ($isCham[$A.id] -or $isCham[$B.id]) { continue }
  # a chamfer joining the two lines' ends lets them meet further out
  $reach = $NODE_REACH_MM
  foreach ($D in $lines) { if (-not $isCham[$D.id]) { continue }
    $d0 = LPt $D $D.s0; $d1 = LPt $D $D.s1
    if (((EndDist $A $d0) -le $NODE_REACH_MM -and (EndDist $B $d1) -le $NODE_REACH_MM) -or ((EndDist $A $d1) -le $NODE_REACH_MM -and (EndDist $B $d0) -le $NODE_REACH_MM)) {
      $reach = $NODE_REACH_MM + ($D.s1 - $D.s0) + 2000 } }
  $cr = $A.ux * $B.uy - $A.uy * $B.ux
  if ([math]::Abs($A.ux * $B.ux + $A.uy * $B.uy) -gt $cosNode) { continue }
  $tA = (($B.ox - $A.ox) * $B.uy - ($B.oy - $A.oy) * $B.ux) / $cr
  $P = LPt $A $tA; $tB = LPar $B $P[0] $P[1]
  $dA = [math]::Max(0, [math]::Max($A.s0 - $tA, $tA - $A.s1)); $dB = [math]::Max(0, [math]::Max($B.s0 - $tB, $tB - $B.s1))
  if ($dA -gt $reach -or $dB -gt $reach) {
    if ($dA -lt 15000 -and $dB -lt 15000) { Write-Verbose ("too far: lines {0},{1} at {2:N0},{3:N0} ({4:N0} / {5:N0} mm past the ends)" -f $A.id, $B.id, $P[0], $P[1], $dA, $dB) }
    continue }
  if (-not (Joined $A.id $B.id $P[0] $P[1] $reach)) { Write-Verbose ("not joined: lines {0},{1} at {2:N0},{3:N0}" -f $A.id, $B.id, $P[0], $P[1]); continue }
  [void]$cands.Add([pscustomobject]@{ x = $P[0]; y = $P[1]; on = @{ $A.id = $tA; $B.id = $tB } }) } }
# merge close candidates
$nodes = New-Object System.Collections.ArrayList
foreach ($c in $cands) {
  $hit = $null; foreach ($n in $nodes) { if ([math]::Sqrt([math]::Pow($n.x - $c.x, 2) + [math]::Pow($n.y - $c.y, 2)) -le $NODE_MERGE_MM) { $hit = $n; break } }
  if ($hit) { $k = $hit.k + 1; $hit.x = ($hit.x * $hit.k + $c.x) / $k; $hit.y = ($hit.y * $hit.k + $c.y) / $k; $hit.k = $k
    foreach ($lid in $c.on.Keys) { $hit.on[$lid] = $c.on[$lid] } }
  else { [void]$nodes.Add([pscustomobject]@{ x = $c.x; y = $c.y; k = 1; on = $c.on.Clone(); name = ''; dirs = @{}; grp = '' }) } }
# open directions: a line continues past the node on that side
foreach ($n in $nodes) { foreach ($lid in @($n.on.Keys)) { $L = $lines[$lid]; $t = LPar $L $n.x $n.y; $n.on[$lid] = $t
  if ($L.s1 -gt $t + $SIDE_MM -or $link["$($L.id):1"]) { if ($L.s1 -gt $t) { $n.dirs[(Compass $L.ux $L.uy)] = @($lid, 1) } }
  if ($L.s0 -lt $t - $SIDE_MM -or $link["$($L.id):-1"]) { if ($L.s0 -lt $t) { $n.dirs[(Compass (-$L.ux) (-$L.uy))] = @($lid, -1) } } } }
# names: top to bottom, left to right
$i = 0; foreach ($n in ($nodes | Sort-Object @{e = { - [math]::Round($_.y / 2000) } }, x)) { $i++; $n.name = 'N{0:D2}' -f $i; $n.grp = $n.name }
Write-Host "nodes: $($nodes.Count)"

# ---------- ramps ----------
$rampSegs = @(); if ($ramps -and (Test-Path $ramps)) { $rampSegs = @(Import-Csv $ramps) }
function NearRamp([double]$px, [double]$py) {
  foreach ($r in $rampSegs) { $ax = [double]$r.ax; $ay = [double]$r.ay; $bx = [double]$r.bx; $by = [double]$r.by
    $vx = $bx - $ax; $vy = $by - $ay; $l2 = $vx * $vx + $vy * $vy; $t = 0.0
    if ($l2 -gt 0) { $t = [math]::Max(0.0, [math]::Min(1.0, (($px - $ax) * $vx + ($py - $ay) * $vy) / $l2)) }
    if ([math]::Sqrt([math]::Pow($ax + $vx * $t - $px, 2) + [math]::Pow($ay + $vy * $t - $py, 2)) -le $RAMP_NEAR_MM) { return $true } }
  return $false }

# ---------- 4. walk ----------
function Walk($n, $d) {   # returns @{kind='node'|'end'; node; ptA; ptB}
  $lid = $n.dirs[$d][0]; $sg = $n.dirs[$d][1]; $L = $lines[$lid]; $t0 = $n.on[$lid]
  $ptA = LPt $L $t0; $guard = 0
  while ($guard -lt 10) { $guard++
    $best = $null; $bt = 1e18
    foreach ($m in $nodes) { if ($m -eq $n) { continue }; if (-not $m.on.ContainsKey($L.id)) { continue }
      $dt = $sg * ($m.on[$L.id] - $t0); if ($dt -gt 500 -and $dt -lt $bt) { $bt = $dt; $best = $m } }
    if ($best) { return @{ kind = 'node'; node = $best; ptA = $ptA; ptB = (LPt $L $best.on[$L.id]); line = $L } }
    $nx = $link["$($L.id):$sg"]
    if (-not $nx) { return @{ kind = 'end'; ptA = $ptA; ptB = (LPt $L $(if ($sg -gt 0) { $L.s1 } else { $L.s0 })); line = $L } }
    $L = $lines[$nx[0]]; $sg = - $nx[1]; $t0 = $(if ($nx[1] -gt 0) { $L.s1 } else { $L.s0 }) - $sg * 1 } }
function ToPx($p) { , @([math]::Round(($p[0] - $x0) / $mmPerPx, 1), [math]::Round(($y1 - $p[1]) / $mmPerPx, 1)) }

$segOut = New-Object System.Collections.ArrayList; $seenPair = @{}
$dead = New-Object System.Collections.ArrayList; $rampOut = New-Object System.Collections.ArrayList
$V = @{ N = @(0, 1); S = @(0, -1); E = @(1, 0); W = @(-1, 0) }   # mm frame, Y up
foreach ($n in $nodes) { foreach ($d in @($n.dirs.Keys)) {
  $w = Walk $n $d
  if ($w.kind -eq 'node') {
    # same two nodes can be joined by two different aisles (both sides of an island): key on the run's midpoint too
    $key = ((@($n.name, $w.node.name) | Sort-Object) -join '|') + ('@{0},{1}' -f [math]::Round(($w.ptA[0] + $w.ptB[0]) / 1000), [math]::Round(($w.ptA[1] + $w.ptB[1]) / 1000))
    if (-not $seenPair[$key]) { $seenPair[$key] = 1
      $len = [math]::Sqrt([math]::Pow($w.ptB[0] - $w.ptA[0], 2) + [math]::Pow($w.ptB[1] - $w.ptA[1], 2))
      [void]$segOut.Add([pscustomobject]@{ a = $n; b = $w.node; pa = $w.ptA; pb = $w.ptB; len = $len; da = $d }) } }
  else {
    $E = $w.ptB; $u = $V[$d]
    if (NearRamp $E[0] $E[1]) {
      [void]$rampOut.Add([pscustomobject]@{ node = $n; dir = $d; pa = $w.ptA; pe = $E }) }
    else {
      $mouth = @(($w.ptA[0] + $u[0] * $AISLE_MM / 2), ($w.ptA[1] + $u[1] * $AISLE_MM / 2))
      # pa + dv kept so a -rampMouths point on this run can turn it back into a ramp (4a, 2026-10-21, 254HQV B1)
      [void]$dead.Add([pscustomobject]@{ node = $n; dir = $d; mouth = $mouth; pe = $E; pa = $w.ptA; dv = $n.dirs[$d] })
      $n.dirs.Remove($d) } } } }   # rule 2: dead-end direction is not a move

# ---------- 4a. ramps inside an aisle (-rampMouths): cut the run at the ramp start ----------
$OPPd = @{ N = 'S'; S = 'N'; E = 'W'; W = 'E' }
$cutSegs = New-Object System.Collections.ArrayList   # runs already cut by a mouth (a second mouth of the same ramp may sit on them)
if ($rampMouths) { foreach ($spec in ($rampMouths -split ';' | Where-Object { $_.Trim() })) {
  $pp = $spec.Split(','); $rx = [double]$pp[0]; $ry = [double]$pp[1]; $rd = $pp[2].Trim().ToUpper(); $ru = $V[$rd]
  $hitS = $null
  foreach ($s in $segOut) {
    $vx = $s.pb[0] - $s.pa[0]; $vy = $s.pb[1] - $s.pa[1]; $l2 = $vx * $vx + $vy * $vy; if ($l2 -le 0) { continue }
    $t = (($rx - $s.pa[0]) * $vx + ($ry - $s.pa[1]) * $vy) / $l2
    if ($t -le 0 -or $t -ge 1) { continue }
    if ([math]::Sqrt([math]::Pow($s.pa[0] + $vx * $t - $rx, 2) + [math]::Pow($s.pa[1] + $vy * $t - $ry, 2)) -le 3000) { $hitS = $s; break } }
  if (-not $hitS) {
    # (2026-10-21, 254HQV B1) the run may end free inside the ramp (dead end), or have been cut already by the other
    # mouth of the same ramp (a ramp open at both ends on this level): the node behind the mouth gets the ramp.
    $hitD = $null
    foreach ($dd in $dead) {
      $vx = $dd.pe[0] - $dd.pa[0]; $vy = $dd.pe[1] - $dd.pa[1]; $l2 = $vx * $vx + $vy * $vy; if ($l2 -le 0) { continue }
      $t = [math]::Max(0.0, [math]::Min(1.0, (($rx - $dd.pa[0]) * $vx + ($ry - $dd.pa[1]) * $vy) / $l2))
      if ([math]::Sqrt([math]::Pow($dd.pa[0] + $vx * $t - $rx, 2) + [math]::Pow($dd.pa[1] + $vy * $t - $ry, 2)) -le 3000) { $hitD = $dd; break } }
    if ($hitD) {
      $dead.Remove($hitD); $hitD.node.dirs[$hitD.dir] = $hitD.dv
      [void]$rampOut.Add([pscustomobject]@{ node = $hitD.node; dir = $rd; pa = $hitD.pa; pe = @($rx, $ry) })
      Write-Host ("ramp mouth at {0:N0},{1:N0}: {2} -> ramp ({3}); dead-end run becomes the ramp" -f $rx, $ry, $hitD.node.name, $rd); continue }
    $hitC = $null
    foreach ($s in $cutSegs) {
      $vx = $s.pb[0] - $s.pa[0]; $vy = $s.pb[1] - $s.pa[1]; $l2 = $vx * $vx + $vy * $vy; if ($l2 -le 0) { continue }
      $t = (($rx - $s.pa[0]) * $vx + ($ry - $s.pa[1]) * $vy) / $l2
      if ($t -le 0 -or $t -ge 1) { continue }
      if ([math]::Sqrt([math]::Pow($s.pa[0] + $vx * $t - $rx, 2) + [math]::Pow($s.pa[1] + $vy * $t - $ry, 2)) -le 3000) { $hitC = $s; break } }
    if ($hitC) {
      if ((($rx - $hitC.pa[0]) * $ru[0] + ($ry - $hitC.pa[1]) * $ru[1]) -gt 0) { $near = $hitC.a; $nearPt = $hitC.pa } else { $near = $hitC.b; $nearPt = $hitC.pb }
      if ($near -eq $hitC.farN -and $hitC.farVal -and -not $near.dirs.ContainsKey($rd)) { $near.dirs[$rd] = $hitC.farVal }   # give back the move removed by the first cut
      [void]$rampOut.Add([pscustomobject]@{ node = $near; dir = $rd; pa = $nearPt; pe = @($rx, $ry) })
      Write-Host ("ramp mouth at {0:N0},{1:N0}: {2} -> ramp ({3}); second mouth of an already cut run" -f $rx, $ry, $near.name, $rd); continue }
    Write-Host "ramp mouth $spec : no run passes there - CHECK"; continue }
  # near node = the one a car leaves to drive INTO the ramp (behind the mouth)
  if ((($rx - $hitS.pa[0]) * $ru[0] + ($ry - $hitS.pa[1]) * $ru[1]) -gt 0) { $near = $hitS.a; $nearPt = $hitS.pa; $farN = $hitS.b }
  else { $near = $hitS.b; $nearPt = $hitS.pb; $farN = $hitS.a }
  $segOut.Remove($hitS)
  $back = $OPPd[$rd]; $farVal = $null; if ($farN.dirs.ContainsKey($back)) { $farVal = $farN.dirs[$back]; $farN.dirs.Remove($back) }   # far side is another level
  [void]$cutSegs.Add([pscustomobject]@{ a = $hitS.a; b = $hitS.b; pa = $hitS.pa; pb = $hitS.pb; farN = $farN; farVal = $farVal })
  [void]$rampOut.Add([pscustomobject]@{ node = $near; dir = $rd; pa = $nearPt; pe = @($rx, $ry) })
  Write-Host ("ramp mouth at {0:N0},{1:N0}: {2} -> ramp ({3}); run to {4} cut" -f $rx, $ry, $near.name, $rd, $farN.name) } }

# ---------- 4b. a node left with only straight-through moves (the mouth of a dead end) is not a decision point:
#                join its two runs into one (the dead end keeps its mouth for rule 16) ----------
$OPP = @{ N = 'S'; S = 'N'; E = 'W'; W = 'E' }
# remember the moves at each dead end's mouth before pass-through nodes are dissolved (rule 2b)
foreach ($d in $dead) { $d | Add-Member md0 @($d.node.dirs.Keys | Sort-Object) }
$changed = $true
while ($changed) { $changed = $false
  foreach ($n in $nodes) {
    $ds = @($n.dirs.Keys); if ($ds.Count -ne 2 -or $OPP[$ds[0]] -ne $ds[1]) { continue }
    $sa = @($segOut | Where-Object { $_.a -eq $n -or $_.b -eq $n })
    if ($sa.Count -ne 2) { continue }
    # far end + its point for each run
    $far = foreach ($s in $sa) { if ($s.a -eq $n) { @{ node = $s.b; pt = $s.pb } } else { @{ node = $s.a; pt = $s.pa } } }
    $len = [math]::Sqrt([math]::Pow($far[1].pt[0] - $far[0].pt[0], 2) + [math]::Pow($far[1].pt[1] - $far[0].pt[1], 2))
    foreach ($s in $sa) { $segOut.Remove($s) }
    [void]$segOut.Add([pscustomobject]@{ a = $far[0].node; b = $far[1].node; pa = $far[0].pt; pb = $far[1].pt; len = $len; da = '' })
    $n.dirs.Clear(); $n.grp = ''; $changed = $true
    Write-Host ("pass-through {0} dissolved: {1}-{2} {3:N1} m" -f $n.name, $far[0].node.name, $far[1].node.name, ($len / 1000))
    break } }
$nodes = [System.Collections.ArrayList]@($nodes | Where-Object { $_.grp -ne '' })

# ---------- 5. rule 4: staggered junctions ----------
$keep = New-Object System.Collections.ArrayList
foreach ($s in $segOut) {
  if ($s.len -lt $STAGGER_MM) {
    $ga = $s.a.grp; $gb = $s.b.grp; $nm = (@($ga, $gb) | Sort-Object)[0]
    foreach ($n in $nodes) { if ($n.grp -eq $ga -or $n.grp -eq $gb) { $n.grp = $nm } }
    Write-Host ("rule 4: {0} + {1} ({2:N1} m apart) -> one crossroads {3}" -f $s.a.name, $s.b.name, ($s.len / 1000), $nm) }
  else { [void]$keep.Add($s) } }
$groupDirs = @{}
foreach ($n in $nodes) { if (-not $groupDirs[$n.grp]) { $groupDirs[$n.grp] = @{} }; foreach ($d in $n.dirs.Keys) { $groupDirs[$n.grp][$d] = 1 } }

# ---------- output ----------
$jNodes = [ordered]@{}; foreach ($g in ($groupDirs.Keys | Sort-Object)) { $jNodes[$g] = @($groupDirs[$g].Keys | Sort-Object) }
$jSegs = @(); foreach ($s in $keep) { $pa = ToPx $s.pa; $pb = ToPx $s.pb; $jSegs += , @($s.a.grp, $s.b.grp, $pa[0], $pa[1], $pb[0], $pb[1]) }
$jDead = @(); foreach ($d in $dead) {
  $m = ToPx $d.mouth; $e = ToPx $d.pe; $mid = @([math]::Round(($m[0] + $e[0]) / 2, 1), [math]::Round(($m[1] + $e[1]) / 2, 1))
  $md = $(if ($d.node.grp) { @($groupDirs[$d.node.grp].Keys | Where-Object { $_ -ne $d.dir } | Sort-Object) } else { $d.md0 })
  $jDead += [ordered]@{ x = $mid[0]; y = $mid[1]; dir = $d.dir; mouthDirs = $md; mouth = [ordered]@{ x = $m[0]; y = $m[1]; w = [math]::Round($AISLE_MM / $mmPerPx, 1) }; node = $d.node.name } }
$jRamp = @(); $LANEpx = $LANE_MM / $mmPerPx
# rule 3 for every ramp direction (N/S added 2026-10-23, P5 Ham 3 Revit test): the in arrow sits midway between the
# node and the ramp mouth in the lane going IN (right of travel), the out arrow beside it in the other lane.
# px frame (y down): travel N = (0,-1), S = (0,1), E = (1,0), W = (-1,0); right of travel = (-dy, dx).
$PXV = @{ N = @(0, -1); S = @(0, 1); E = @(1, 0); W = @(-1, 0) }
foreach ($r in $rampOut) {
  if (-not $PXV.ContainsKey($r.dir)) { Write-Host "ramp at $($r.node.name) runs $($r.dir): unknown direction - CHECK BY HAND"; continue }
  $a = ToPx $r.pa; $e = ToPx $r.pe; $cx = ($a[0] + $e[0]) / 2; $cy = ($a[1] + $e[1]) / 2
  $tv = $PXV[$r.dir]; $rgx = - $tv[1]; $rgy = $tv[0]
  $jr = [ordered]@{ dirIn = $r.dir; node = $r.node.grp
                    xIn = [math]::Round($cx + $rgx * $LANEpx, 1); yIn = [math]::Round($cy + $rgy * $LANEpx, 1)
                    xOut = [math]::Round($cx - $rgx * $LANEpx, 1); yOut = [math]::Round($cy - $rgy * $LANEpx, 1) }
  if ($r.dir -eq 'E' -or $r.dir -eq 'W') { $jr.x = [math]::Round($cx, 1) }     # old E/W format (x, yIn, yOut) kept
  $jRamp += $jr }
$rp = ToPx @($baseX, $baseY)
$out = [ordered]@{
  source = $(if ($source) { $source } else { "built by build-network.ps1 from $centreline" })
  previewWidth = $width; mmPerPx = $mmPerPx
  ref = [ordered]@{ px = $rp[0]; py = $rp[1]; mmX = 0; mmY = 0; note = 'grid X1/Y1 from the DWG' }
  nodes = $jNodes; segments = $jSegs; deadEnds = $jDead; ramps = $jRamp }
$out | ConvertTo-Json -Depth 6 | Set-Content $outJson -Encoding UTF8
if ($outNodes) {
  $rowsN = foreach ($n in $nodes) { [pscustomobject]@{ id = $n.name; grp = $n.grp; x = [math]::Round($n.x); y = [math]::Round($n.y); dirs = (@($n.dirs.Keys | Sort-Object) -join ''); kind = $(if ($n.dirs.Count -le 2) { 'corner' } else { 'junction' }) } }
  $rowsN += foreach ($d in $dead) { [pscustomobject]@{ id = 'dead'; grp = $d.node.name; x = [math]::Round($d.pe[0]); y = [math]::Round($d.pe[1]); dirs = $d.dir; kind = 'end' } }
  $rowsN += foreach ($r in $rampOut) { [pscustomobject]@{ id = 'ramp'; grp = $r.node.name; x = [math]::Round($r.pe[0]); y = [math]::Round($r.pe[1]); dirs = $r.dir; kind = 'ramp' } }
  $rowsN | Export-Csv $outNodes -NoTypeInformation -Encoding UTF8 }
Write-Host ("network: {0} nodes, {1} segments, {2} dead ends, {3} ramps -> {4}" -f $jNodes.Count, $jSegs.Count, $jDead.Count, $jRamp.Count, $outJson)
foreach ($s in $keep) { Write-Host ("  {0}-{1} {2:N1} m" -f $s.a.grp, $s.b.grp, ($s.len / 1000)) }
