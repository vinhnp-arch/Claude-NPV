# place-bumps.ps1 - speed bump positions from the aisle network and the user's crosswalks.
# Read-only on drawings: writes bumps.csv (x,y,rot,why) for place-speedbump.lsp (*SB-CSV*).
# Rules (user 2026-10-16/19, from the corrected CT5 file; see SKILL.md):
#   A. APPROACH: every lane arriving at a junction or corner gets a bump, centred in the lane, bump centre
#      $approach (6000) from the junction centre. A dead-end stub counts as a leg (= traffic coming out of the stub).
#      Legs too short for it (< approach + 1000) get none.
#   B. CROSSWALK: one bump per lane on the side its traffic comes from, edge 2500 from the crossing centre line
#      (2000 clear of the bars) - EXCEPT
#        - crossings inside a dead-end stub (the stub's exit bump covers them),
#        - a lane whose traffic has just left a junction: crossing centre < $afterJunction (8000) from that junction
#          (that junction's approach bumps cover it; never a bump in the middle of a turn).
#   C. never on a crosswalk; NOT TOO CLOSE: two bumps in the same lane (same direction, < 1500 apart sideways) closer
#      than $minGap (10000) -> the later one in priority order is dropped (approach bumps first, then crosswalk bumps).
#      The two lanes of one crosswalk / one junction may be close (they are different lanes).
#   D. RAMP: no junction bump within $rampClear (15 m) of a ramp mouth - the ramp already has a bump (user 2026-10-19).
# Block geometry ("go giam toc"): local x 0..1600 across the lane (middle 800), local y 0..390 depth
#   (user's corrected size 2026-10-16, measured with ZOOM E).
param([Parameter(Mandatory)][string]$crosswalks, [Parameter(Mandatory)][string]$lines, [Parameter(Mandatory)][string]$nodes,
      [string]$network = '', [Parameter(Mandatory)][string]$out,
      [double]$setback = 2500, [double]$approach = 6000, [double]$afterJunction = 8000, [double]$minGap = 10000,
      [double]$aisleW = 5500, [double]$anyGap = 5500, [int]$cwFirst = 1, [double]$stubExit = 2400,
      [string]$skip = '',   # user corrections: "x,y;x,y" - drop any bump whose centre is within 3 m of these points
      [double]$rampClear = 15000)   # no junction bump this close to a ramp mouth: the ramp has its own bump (user 2026-10-19)
$MID = 800.0; $DEPTH = 390.0; $NODE_R = 7000; $TURN_HALF = 3000   # straight centreline pieces stop 3000 before a node
function U($x, $y) { $l = [math]::Sqrt($x * $x + $y * $y); [pscustomobject]@{ x = $x / $l; y = $y / $l } }
function Dot($a, $b) { $a.x * $b.x + $a.y * $b.y }
function Bump($edgeX, $edgeY, $v, $why, $prio, $tr, $feat) {
  # edge point = middle of the bump's near edge; v = depth direction; tr = travel direction of the lane
  $lx = [pscustomobject]@{ x = $v.y; y = - $v.x }
  [pscustomobject]@{ x = [math]::Round($edgeX - $lx.x * $MID, 1); y = [math]::Round($edgeY - $lx.y * $MID, 1)
                     rot = [math]::Round([math]::Atan2($lx.y, $lx.x) * 180 / [math]::PI, 3); why = $why
                     cx = $edgeX + $v.x * $DEPTH / 2; cy = $edgeY + $v.y * $DEPTH / 2; prio = $prio; tx = $tr.x; ty = $tr.y; feat = $feat } }

$cw = @(Import-Csv $crosswalks | Where-Object { $_.kind -eq 'array' })
$ln = @(Import-Csv $lines | ForEach-Object { [pscustomobject]@{ ax = [double]$_.ax; ay = [double]$_.ay; bx = [double]$_.bx; by = [double]$_.by } })
$allNd = @(Import-Csv $nodes | ForEach-Object { [pscustomobject]@{ id = $_.id; kind = $_.kind; x = [double]$_.x; y = [double]$_.y } })
$nd = @($allNd | Where-Object { $_.kind -eq 'junction' -or $_.kind -eq 'corner' })
$tips = @($allNd | Where-Object { $_.kind -eq 'end' -or $_.id -eq 'dead' })            # dead-end tips (line ends)

# legs leaving a junction: e = where the straight part starts, a = direction away from the node, len, far = far end
function Legs($node) {
  $out = New-Object System.Collections.ArrayList
  foreach ($s in $ln) {
    $sl = [math]::Sqrt(($s.bx - $s.ax) * ($s.bx - $s.ax) + ($s.by - $s.ay) * ($s.by - $s.ay)); if ($sl -lt 1) { continue }
    $sd = U ($s.bx - $s.ax) ($s.by - $s.ay)
    $t = ($node.x - $s.ax) * $sd.x + ($node.y - $s.ay) * $sd.y
    $off = [math]::Abs(($node.x - $s.ax) * $sd.y - ($node.y - $s.ay) * $sd.x)
    if ($off -lt 500 -and $t -gt $TURN_HALF - 100 -and $t -lt $sl - $TURN_HALF + 100) {      # runs through the node
      foreach ($sg in @(1, -1)) {
        $a = [pscustomobject]@{ x = $sd.x * $sg; y = $sd.y * $sg }
        $len = if ($sg -eq 1) { $sl - $t } else { $t }
        [void]$out.Add([pscustomobject]@{ a = $a; len = $len; line = $s }) }
      continue }
    $da = [math]::Sqrt(($s.ax - $node.x) * ($s.ax - $node.x) + ($s.ay - $node.y) * ($s.ay - $node.y))
    $db = [math]::Sqrt(($s.bx - $node.x) * ($s.bx - $node.x) + ($s.by - $node.y) * ($s.by - $node.y))
    if ([math]::Min($da, $db) -gt $NODE_R) { continue }
    if ($da -le $db) { $e = [pscustomobject]@{ x = $s.ax; y = $s.ay }; $a = $sd; $far = $sl + $da } else { $e = [pscustomobject]@{ x = $s.bx; y = $s.by }; $a = [pscustomobject]@{ x = - $sd.x; y = - $sd.y }; $far = $sl + $db }
    if ([math]::Abs((Dot $a (U ($e.x - $node.x + 1e-9) ($e.y - $node.y)))) -lt 0.7) { continue }   # not radial
    [void]$out.Add([pscustomobject]@{ a = $a; len = $far; line = $s }) }
  , $out }
function OnCrosswalk($cx, $cy) {   # bump centre within a crosswalk's bars (+ half the bump depth)?
  foreach ($c in $cw) {
    $px = [double]$c.x1; $py = [double]$c.y1; $L = [double]$c.span; $ux = ([double]$c.x2 - $px) / $L; $uy = ([double]$c.y2 - $py) / $L
    $t = ($cx - $px) * $ux + ($cy - $py) * $uy; $o = [math]::Abs(($cx - $px) * $uy - ($cy - $py) * $ux)
    if ($t -gt -200 -and $t -lt $L + 200 -and $o -lt 500 + $DEPTH / 2 + 100) { return $true } }
  return $false }

$res = New-Object System.Collections.ArrayList
# ---- A0. dead-end stub exits (from the stub itself: the network can dissolve the junction at its mouth) ----
# stub = centreline piece with one end at a dead-end tip; e = its other end (where the straight part starts at the mouth).
# User's CT5 file: bump centre about 2400 inside the stub from e, in the lane coming OUT (keep right).
foreach ($tp in $tips) {
  foreach ($s in $ln) {
    $da = [math]::Sqrt(($s.ax - $tp.x) * ($s.ax - $tp.x) + ($s.ay - $tp.y) * ($s.ay - $tp.y))
    $db = [math]::Sqrt(($s.bx - $tp.x) * ($s.bx - $tp.x) + ($s.by - $tp.y) * ($s.by - $tp.y))
    if ([math]::Min($da, $db) -gt 500) { continue }
    $e = if ($da -le $db) { [pscustomobject]@{ x = $s.bx; y = $s.by } } else { [pscustomobject]@{ x = $s.ax; y = $s.ay } }
    $sl = [math]::Max($da, $db); if ($sl -lt $stubExit + 1000) { continue }
    $a = U ($tp.x - $e.x) ($tp.y - $e.y)                                             # into the stub
    $tout = [pscustomobject]@{ x = - $a.x; y = - $a.y }; $rt = [pscustomobject]@{ x = $tout.y; y = - $tout.x }
    $ex = $e.x + $a.x * ($stubExit - $DEPTH / 2) + $rt.x * $aisleW / 4; $ey = $e.y + $a.y * ($stubExit - $DEPTH / 2) + $rt.y * $aisleW / 4
    [void]$res.Add((Bump $ex $ey $a "A: stub exit (dead end at $([math]::Round($tp.x)),$([math]::Round($tp.y)))" 0 $tout "s$($tp.x)")) } }
# ---- A. approach bumps ----
# Rule A1 (user 2026-10-22, 150TH): at a T junction, a lane on the through road gets a bump only when it is on the
# INSIDE of the turn = on the same side as the stem (its right side faces the stem). The stem lane always gets one.
$nInside = 0
foreach ($n in $nd) {
  $legs = Legs $n
  $stem = $null
  if ($n.kind -eq 'junction' -and $legs.Count -eq 3) {
    foreach ($lg in $legs) { if (@($legs | Where-Object { (Dot $_.a $lg.a) -lt -0.9 }).Count -eq 0) { $stem = $lg.a } } }
  foreach ($lg in $legs) {
    if ($lg.len -lt $approach + 1000) { continue }
    $a = $lg.a; $tin = [pscustomobject]@{ x = - $a.x; y = - $a.y }; $rt = [pscustomobject]@{ x = $tin.y; y = - $tin.x }
    if ($stem -and (Dot $a $stem) -lt 0.9 -and (Dot $rt $stem) -lt 0.5) { $nInside++; continue }   # through lane on the outside of the turn
    $ex = $n.x + $a.x * ($approach - $DEPTH / 2) + $rt.x * $aisleW / 4; $ey = $n.y + $a.y * ($approach - $DEPTH / 2) + $rt.y * $aisleW / 4
    [void]$res.Add((Bump $ex $ey $a "A: approach to $($n.id) ($($n.kind))" $(if ($cwFirst) { 2 } else { 1 }) $tin "n$($n.id)")) } }
# ---- B. crosswalk bumps ----
foreach ($c in $cw) {
  $p = [pscustomobject]@{ x = [double]$c.x1; y = [double]$c.y1 }; $q = [pscustomobject]@{ x = [double]$c.x2; y = [double]$c.y2 }
  $L = [double]$c.span; $u = U ($q.x - $p.x) ($q.y - $p.y); $m = [pscustomobject]@{ x = ($p.x + $q.x) / 2; y = ($p.y + $q.y) / 2 }
  $d = [pscustomobject]@{ x = - $u.y; y = $u.x }
  # inside a dead-end stub? = a dead-end tip lies along the driving axis within 20 m and within half a span sideways
  $inStub = @($tips | Where-Object { $o = [math]::Abs(($_.x - $m.x) * $u.x + ($_.y - $m.y) * $u.y); $t = [math]::Abs(($_.x - $m.x) * $d.x + ($_.y - $m.y) * $d.y); $o -lt $L / 2 -and $t -lt 20000 }).Count -gt 0
  if ($inStub) { continue }
  foreach ($side in @($p, $q)) {
    $k = if ($side -eq $p) { 0.25 } else { 0.75 }
    $lc = [pscustomobject]@{ x = $p.x + $u.x * $L * $k; y = $p.y + $u.y * $L * $k }
    $tr = if (($d.y * ($side.x - $m.x) - $d.x * ($side.y - $m.y)) -gt 0) { $d } else { [pscustomobject]@{ x = - $d.x; y = - $d.y } }
    $v = [pscustomobject]@{ x = - $tr.x; y = - $tr.y }                             # upstream
    # junction just behind (upstream) this lane?
    $near = @($nd | Where-Object { $pr = ($_.x - $m.x) * $v.x + ($_.y - $m.y) * $v.y; $o = [math]::Abs(($_.x - $m.x) * $v.y - ($_.y - $m.y) * $v.x)
                                   $pr -gt 0 -and $pr -lt $afterJunction -and $o -lt $L / 2 })
    if ($near.Count -gt 0) { continue }
    [void]$res.Add((Bump ($lc.x + $v.x * $setback) ($lc.y + $v.y * $setback) $v 'B: before the crosswalk' $(if ($cwFirst) { 1 } else { 2 }) $tr "c$($c.handle)")) } }

# ---- C. not on a crosswalk, not too close in the same lane ----
$final = New-Object System.Collections.ArrayList; $dropped = 0
$skipPts = @($skip.Split(';') | Where-Object { $_ -match ',' } | ForEach-Object { $xy = $_.Split(','); [pscustomobject]@{ x = [double]$xy[0]; y = [double]$xy[1] } })
$nSkip = 0; $nRamp = 0
$ramps = @($allNd | Where-Object { $_.kind -eq 'ramp' })
foreach ($b in ($res | Sort-Object prio)) {
  if ($b.why -like 'A: approach*' -and @($ramps | Where-Object { [math]::Sqrt(($_.x - $b.cx) * ($_.x - $b.cx) + ($_.y - $b.cy) * ($_.y - $b.cy)) -lt $rampClear }).Count -gt 0) { $nRamp++; continue }
  if (@($skipPts | Where-Object { [math]::Sqrt(($_.x - $b.cx) * ($_.x - $b.cx) + ($_.y - $b.cy) * ($_.y - $b.cy)) -lt 3000 }).Count -gt 0) { $nSkip++; continue }
  if ($b.why -like 'A:*' -and (OnCrosswalk $b.cx $b.cy)) { $dropped++; continue }
  $clash = @($final | Where-Object {
      $dd = [math]::Sqrt(($b.cx - $_.cx) * ($b.cx - $_.cx) + ($b.cy - $_.cy) * ($b.cy - $_.cy))
      if ($_.feat -eq $b.feat) { $false }                                           # two lanes of one crosswalk / one junction
      elseif ($anyGap -gt 0 -and $dd -lt $anyGap) { $true }                         # any two bumps too close
      else { ($_.tx * $b.tx + $_.ty * $b.ty) -gt 0.9 -and
             [math]::Abs(($b.cx - $_.cx) * $b.ty - ($b.cy - $_.cy) * $b.tx) -lt 1500 -and $dd -lt $minGap } })
  if ($clash.Count -gt 0) { $dropped++; continue }
  [void]$final.Add($b) }
$final | Select-Object x, y, rot, why | Export-Csv $out -NoTypeInformation -Encoding UTF8
$na = @($final | Where-Object { $_.why -like 'A:*' }).Count; $nb = @($final | Where-Object { $_.why -like 'B:*' }).Count
"bumps: $($final.Count) ($na before junctions/corners, $nb at crosswalks); $dropped dropped (on a crosswalk, < $([math]::Round($minGap / 1000)) m in the same lane or < $([math]::Round($anyGap / 1000, 1)) m from any other); $nSkip removed by the user's skip list; $nInside not placed (outside lane of a T, rule A1); $nRamp within $([math]::Round($rampClear / 1000)) m of a ramp"
