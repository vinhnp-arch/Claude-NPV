# paint.ps1 - aisle paint stripes (boundary + centreline) from exported paths, cut at columns.
# Read-only for drawings: reads CSVs, writes paint.csv for place-paint.lsp (PAINTPLACE).
#
# Standard (user's detail "CHI TIET SON TIM DUONG VA DUONG GIAO THONG", 16.Chi tiet son ke vach.pdf, and sample CT2-3 DWG):
#   aisle boundary: solid stripe 200 mm wide, offset INTO the aisle so its outer edge sits on the boundary line
#   centreline:     dashed stripe 150 mm wide, 1800 paint / 1800 gap (linetype ROAD_1800_1800), on the centreline itself
#   columns:        a stripe stops flush at a column face (user, 2026-10-15: "stop just at the column"),
#                   but only if it would overlap the column by more than 15 mm; a smaller overlap is left (user, 2026-10-15)
#   ramps:          no paint on a ramp (user, 2026-10-15) -> pass the ramp area as a -noPaint box (any overlap is cut)
#   one-way aisles: white centreline (PDF note); the USER says which aisles are one-way -> -oneWay points
#   dash pattern:   restarts at every vertex (polyline linetype generation off), as in the sample (user, 2026-10-15)
#
# Usage: paint.ps1 -paths paths.csv -columns columns.csv -out paint.csv [-edgeLayer A-line2] [-clLayer A-Line]
#        [-noPaint "x0,y0,x1,y1;..."]   boxes (drawing mm) where nothing is painted, e.g. a ramp
#        [-oneWay "x,y;..."]            points on one-way aisles: centreline pieces within 3 m become kind 'centre1' (white)
param([string]$paths, [string]$columns, [string]$out, [string]$edgeLayer = 'A-line2', [string]$clLayer = 'A-Line',
      [double]$edgeW = 200, [double]$clW = 150, [string]$preview = '', [string]$noPaint = '', [string]$oneWay = '',
      [string]$network = '', [double]$baseX = 0, [double]$baseY = 0, [double]$stubMaxShift = 500,
      [double]$edgeInset = -1,   # >= 0: fixed boundary stripe offset into the aisle (100 = old 5300 everywhere)
      [string]$roadMode = 'straight',   # 'straight' (default, user 2026-10-15): whole straight side 5500 or 5300; 'local': step in only at columns
      [double]$dodgeMax = 0)   # > 0 (straight mode): a side still touching a wall on its outer side moves in to clear it (see StraightChain)
#        [-network net.json -baseX .. -baseY ..]  dead-end stubs whose stripes hit a column are slid sideways (paint only,
#                                                 same width) by the smallest shift up to -stubMaxShift mm that clears them
$STUB_STEP = 5    # mm, shift search step
$TAPER_MM = 1000  # mm, length over which the boundary stripe steps in 100 mm near a column (1:10)
$TOL = 5          # mm, end-to-end joining
$MINPIECE = 50    # mm, drop slivers shorter than this
$ARCSTEP = 5      # deg, chord step when an arc has to be cut
$COL_TOL = 15     # mm, a stripe may overlap a column by up to this much without being cut (user 2026-10-15)
$DODGE_LEN = 1000 # mm, an overlap at least this long along a side counts as a wall alongside (-dodgeMax)

function SegLen($s) { $c = [math]::Sqrt([math]::Pow($s.bx - $s.ax, 2) + [math]::Pow($s.by - $s.ay, 2))
  if ([math]::Abs($s.bu) -lt 1e-9) { return $c }
  $th = 4 * [math]::Atan([math]::Abs($s.bu)); $r = $c / (2 * [math]::Sin($th / 2)); return $r * $th }
function Rev($s) { [pscustomobject]@{ ax = $s.bx; ay = $s.by; bx = $s.ax; by = $s.ay; bu = - $s.bu } }
# tangent angle at start / end of a segment (bulge: + = CCW)
function TanA($s) { [math]::Atan2($s.by - $s.ay, $s.bx - $s.ax) - 2 * [math]::Atan($s.bu) }
function TanB($s) { [math]::Atan2($s.by - $s.ay, $s.bx - $s.ax) + 2 * [math]::Atan($s.bu) }
function D2($ax, $ay, $bx, $by) { [math]::Sqrt(($ax - $bx) * ($ax - $bx) + ($ay - $by) * ($ay - $by)) }
function ArcPts($s, [double]$stepDeg) {   # points along a segment (chords for arcs)
  if ([math]::Abs($s.bu) -lt 1e-9) { return , @(@($s.ax, $s.ay), @($s.bx, $s.by)) }
  $c = D2 $s.ax $s.ay $s.bx $s.by; $th = 4 * [math]::Atan($s.bu)                 # signed included angle
  $r = $c / (2 * [math]::Sin([math]::Abs($th) / 2))
  $mx = ($s.ax + $s.bx) / 2; $my = ($s.ay + $s.by) / 2; $ch = [math]::Atan2($s.by - $s.ay, $s.bx - $s.ax)
  $h = $r * [math]::Cos([math]::Abs($th) / 2); $sg = [math]::Sign($th)
  $cx = $mx - [math]::Sin($ch) * $h * $sg; $cy = $my + [math]::Cos($ch) * $h * $sg   # centre on the left for CCW
  if ([math]::Abs($th) -gt [math]::PI) { $cx = $mx + [math]::Sin($ch) * $h * $sg; $cy = $my - [math]::Cos($ch) * $h * $sg }
  $a0 = [math]::Atan2($s.ay - $cy, $s.ax - $cx); $n = [math]::Max(1, [math]::Ceiling([math]::Abs($th) * 180 / [math]::PI / $stepDeg))
  $pts = @(); for ($i = 0; $i -le $n; $i++) { $a = $a0 + $th * $i / $n; $pts += , @(($cx + $r * [math]::Cos($a)), ($cy + $r * [math]::Sin($a))) }
  $pts[0] = @($s.ax, $s.ay); $pts[$n] = @($s.bx, $s.by); return , $pts }

# ---------- exact stripe/column test ----------
# stripe piece = from (ax,ay) along unit (ux,uy) for length L, half width h. Column box c = x0,y0,x1,y1.
# Returns $null if they don't meet, else @(depth across the stripe, tmin, tmax along the piece) of the true intersection.
# (testing the two directions separately over-reports slanted pieces next to long walls)
function ClipBox([double]$ax, [double]$ay, [double]$ux, [double]$uy, [double]$L, $c, [double]$h) {
  $nx = -$uy; $ny = $ux
  $poly = New-Object System.Collections.ArrayList
  foreach ($q in @(@($c[0], $c[1]), @($c[2], $c[1]), @($c[2], $c[3]), @($c[0], $c[3]))) {
    $dx = $q[0] - $ax; $dy = $q[1] - $ay; [void]$poly.Add(@(($dx * $ux + $dy * $uy), ($dx * $nx + $dy * $ny))) }
  # clip to t >= 0, t <= L, s <= h, s >= -h   (each limit: k*coord <= m)
  foreach ($lim in @(@(0, -1, 0), @(0, 1, $L), @(1, 1, $h), @(1, -1, $h))) {
    $ax2 = $lim[0]; $k = $lim[1]; $m = $lim[2]; $np2 = New-Object System.Collections.ArrayList
    for ($i = 0; $i -lt $poly.Count; $i++) { $p1 = $poly[$i]; $p2 = $poly[($i + 1) % $poly.Count]
      $v1 = $k * $p1[$ax2] - $m; $v2 = $k * $p2[$ax2] - $m
      if ($v1 -le 0) { [void]$np2.Add($p1) }
      if (($v1 -le 0) -ne ($v2 -le 0)) { $f = $v1 / ($v1 - $v2); [void]$np2.Add(@(($p1[0] + ($p2[0] - $p1[0]) * $f), ($p1[1] + ($p2[1] - $p1[1]) * $f))) } }
    $poly = $np2; if ($poly.Count -lt 3) { return $null } }
  $t0 = 1e18; $t1 = -1e18; $s0 = 1e18; $s1 = -1e18
  foreach ($p in $poly) { if ($p[0] -lt $t0) { $t0 = $p[0] }; if ($p[0] -gt $t1) { $t1 = $p[0] }; if ($p[1] -lt $s0) { $s0 = $p[1] }; if ($p[1] -gt $s1) { $s1 = $p[1] } }
  if ($t1 - $t0 -lt 1e-6) { return $null }
  return , @(($s1 - $s0), $t0, $t1, $s0, $s1) }   # s0/s1: across the stripe, + = left of the piece

# ---------- read ----------
$raw = @(Import-Csv $paths)
# drop symbols drawn on the same layers: small (< 3 m) CLOSED objects, e.g. CT5's ramp direction triangles
$all = foreach ($g in ($raw | Group-Object id)) {
  $v = @($g.Group); $xs = @(); $ys = @(); foreach ($q in $v) { $xs += [double]$q.ax, [double]$q.bx; $ys += [double]$q.ay, [double]$q.by }
  $mx = $xs | Measure-Object -Minimum -Maximum; $my = $ys | Measure-Object -Minimum -Maximum
  $diag = [math]::Sqrt([math]::Pow($mx.Maximum - $mx.Minimum, 2) + [math]::Pow($my.Maximum - $my.Minimum, 2))
  $closed = ([math]::Abs([double]$v[0].ax - [double]$v[$v.Count - 1].bx) + [math]::Abs([double]$v[0].ay - [double]$v[$v.Count - 1].by)) -lt 20
  if ($diag -lt 3000 -and $closed) { continue }
  foreach ($q in $v) { [pscustomobject]@{ ax = [double]$q.ax; ay = [double]$q.ay; bx = [double]$q.bx; by = [double]$q.by; bu = [double]$q.bulge; layer = $q.layer } } }
# cut boxes: x0,y0,x1,y1,tolerance  (columns: COL_TOL; no-paint zones such as ramps: 0 = any overlap is cut)
$cols = @(Import-Csv $columns | ForEach-Object { , @([double]$_.x0, [double]$_.y0, [double]$_.x1, [double]$_.y1, $COL_TOL) })
$nCol = $cols.Count
foreach ($z in ($noPaint -split ';' | Where-Object { $_.Trim() })) { $q = $z.Split(',') | ForEach-Object { [double]$_ }
  $cols += , @([math]::Min($q[0], $q[2]), [math]::Min($q[1], $q[3]), [math]::Max($q[0], $q[2]), [math]::Max($q[1], $q[3]), 0.0) }
$oneWayPts = @(); foreach ($z in ($oneWay -split ';' | Where-Object { $_.Trim() })) { $q = $z.Split(',') | ForEach-Object { [double]$_ }; $oneWayPts += , @($q[0], $q[1]) }
$clSegs = @($all | Where-Object { $_.layer -ceq $clLayer })
$edSegs = @($all | Where-Object { $_.layer -ceq $edgeLayer })
Write-Host "segments: boundary $($edSegs.Count), centreline $($clSegs.Count); columns $nCol; no-paint zones $($cols.Count - $nCol); one-way points $($oneWayPts.Count)"

# ---------- chain pieces end to end (smoothest continuation at a fork) ----------
function Chains($segs) {
  $used = @{}; $chains = New-Object System.Collections.ArrayList
  for ($i = 0; $i -lt $segs.Count; $i++) { if ($used[$i]) { continue }
    $used[$i] = 1; $ch = New-Object System.Collections.ArrayList; [void]$ch.Add($segs[$i])
    foreach ($dir in 'fwd', 'back') {
      while ($true) {
        if ($dir -eq 'fwd') { $e = $ch[$ch.Count - 1]; $px = $e.bx; $py = $e.by; $ta = TanB $e } else { $e = $ch[0]; $px = $e.ax; $py = $e.ay; $ta = (TanA $e) + [math]::PI }
        $best = -1; $bs = $null; $bd = 1e9
        for ($j = 0; $j -lt $segs.Count; $j++) { if ($used[$j]) { continue }; $s = $segs[$j]
          foreach ($cand in @($s, (Rev $s))) {
            $sx = $(if ($dir -eq 'fwd') { $cand.ax } else { $cand.bx }); $sy = $(if ($dir -eq 'fwd') { $cand.ay } else { $cand.by })
            if ((D2 $px $py $sx $sy) -gt $TOL) { continue }
            $tb = $(if ($dir -eq 'fwd') { TanA $cand } else { (TanB $cand) + [math]::PI })
            $dd = [math]::Abs([math]::Atan2([math]::Sin($tb - $ta), [math]::Cos($tb - $ta)))
            if ($dd -lt $bd) { $bd = $dd; $best = $j; $bs = $cand } } }
        if ($best -lt 0) { break }
        $used[$best] = 1; if ($dir -eq 'fwd') { [void]$ch.Add($bs) } else { $ch.Insert(0, $bs) } } }
    [void]$chains.Add($ch) }
  return , $chains }

# ---------- nearest distance to the centreline (for the aisle side) ----------
$clPts = @(); foreach ($s in $clSegs) { foreach ($p in (ArcPts $s 10)) { $clPts += , $p } }
$clLines = @(); for ($i = 0; $i -lt $clSegs.Count; $i++) { $pp = ArcPts $clSegs[$i] 10; for ($k = 0; $k -lt $pp.Count - 1; $k++) { $clLines += , @($pp[$k][0], $pp[$k][1], $pp[$k + 1][0], $pp[$k + 1][1]) } }
function DistCL([double]$px, [double]$py) { $best = 1e18
  foreach ($l in $clLines) { $vx = $l[2] - $l[0]; $vy = $l[3] - $l[1]; $l2 = $vx * $vx + $vy * $vy; $t = 0.0
    if ($l2 -gt 0) { $t = [math]::Max(0.0, [math]::Min(1.0, (($px - $l[0]) * $vx + ($py - $l[1]) * $vy) / $l2)) }
    $d = D2 ($l[0] + $vx * $t) ($l[1] + $vy * $t) $px $py; if ($d -lt $best) { $best = $d } }
  return $best }

# ---------- offset a chain sideways by d (+ = left of travel) ----------
function OffsetChain($ch, [double]$d) {
  $o = New-Object System.Collections.ArrayList
  foreach ($s in $ch) { $ta = TanA $s; $tb = TanB $s
    [void]$o.Add([pscustomobject]@{ ax = $s.ax - [math]::Sin($ta) * $d; ay = $s.ay + [math]::Cos($ta) * $d
                                    bx = $s.bx - [math]::Sin($tb) * $d; by = $s.by + [math]::Cos($tb) * $d; bu = $s.bu }) }
  # corners (non-tangent joints): meet the two offset lines (lines only), else average
  for ($i = 0; $i -lt $o.Count - 1; $i++) { $p = $o[$i]; $q = $o[$i + 1]
    if ((D2 $p.bx $p.by $q.ax $q.ay) -lt 1) { continue }
    $hit = $null
    if ([math]::Abs($p.bu) -lt 1e-9 -and [math]::Abs($q.bu) -lt 1e-9) {
      $ux = $p.bx - $p.ax; $uy = $p.by - $p.ay; $vx = $q.bx - $q.ax; $vy = $q.by - $q.ay; $den = $ux * $vy - $uy * $vx
      if ([math]::Abs($den) -gt 1e-6) { $t = (($q.ax - $p.ax) * $vy - ($q.ay - $p.ay) * $vx) / $den; $hit = @(($p.ax + $ux * $t), ($p.ay + $uy * $t)) } }
    if (-not $hit) { $hit = @((($p.bx + $q.ax) / 2), (($p.by + $q.ay) / 2)) }
    $p.bx = $hit[0]; $p.by = $hit[1]; $q.ax = $hit[0]; $q.ay = $hit[1] }
  return , $o }

# ---------- cut a stripe path at columns (stripe half width h) -> list of pieces (lists of segments) ----------
function CutChain($ch, [double]$h) {
  $pieces = New-Object System.Collections.ArrayList; $cur = New-Object System.Collections.ArrayList; $cuts = 0
  foreach ($s in $ch) {
    # arcs are kept whole unless a column is near; then replaced by chords
    $subs = @($s)
    if ([math]::Abs($s.bu) -gt 1e-9) {
      $pp = ArcPts $s $ARCSTEP; $near = $false
      foreach ($c in $cols) { foreach ($p in $pp) { if ($p[0] -gt $c[0] - $h - 50 -and $p[0] -lt $c[2] + $h + 50 -and $p[1] -gt $c[1] - $h - 50 -and $p[1] -lt $c[3] + $h + 50) { $near = $true; break } }; if ($near) { break } }
      if ($near) { $subs = @(); for ($k = 0; $k -lt $pp.Count - 1; $k++) { $subs += [pscustomobject]@{ ax = $pp[$k][0]; ay = $pp[$k][1]; bx = $pp[$k + 1][0]; by = $pp[$k + 1][1]; bu = 0.0 } } } }
    foreach ($q in $subs) {
      if ([math]::Abs($q.bu) -gt 1e-9) { [void]$cur.Add($q); continue }
      $L = D2 $q.ax $q.ay $q.bx $q.by; if ($L -lt 1e-6) { continue }
      $ux = ($q.bx - $q.ax) / $L; $uy = ($q.by - $q.ay) / $L; $nx = -$uy; $ny = $ux
      $blocked = @()
      $bl = New-Object System.Collections.ArrayList
      foreach ($c in $cols) {
        if ($c[2] -lt [math]::Min($q.ax, $q.bx) - $h -or $c[0] -gt [math]::Max($q.ax, $q.bx) + $h -or $c[3] -lt [math]::Min($q.ay, $q.by) - $h -or $c[1] -gt [math]::Max($q.ay, $q.by) + $h) { continue }
        # cut only if the stripe really overlaps the column by more than its tolerance across the stripe
        # (columns: 15 mm, user 2026-10-15; no-paint zones: 0). Exact intersection, so cuts are only as long as the column.
        $cb = ClipBox $q.ax $q.ay $ux $uy $L $c $h
        if ($cb -and $cb[0] -gt $c[4]) { [void]$bl.Add([pscustomobject]@{ a = $cb[1]; b = $cb[2] }) } }
      if ($bl.Count -eq 0) { [void]$cur.Add($q); continue }
      $blocked = @(); foreach ($o2 in @($bl | Sort-Object a)) { $blocked += , @($o2.a, $o2.b) }; $t = 0.0
      foreach ($b in $blocked) {
        if ($b[0] -gt $t) { [void]$cur.Add([pscustomobject]@{ ax = $q.ax + $ux * $t; ay = $q.ay + $uy * $t; bx = $q.ax + $ux * $b[0]; by = $q.ay + $uy * $b[0]; bu = 0.0 }) }
        if ($cur.Count -gt 0) { [void]$pieces.Add($cur) }; $cur = New-Object System.Collections.ArrayList; $cuts++
        $t = [math]::Max($t, $b[1]) }
      if ($t -lt $L) { [void]$cur.Add([pscustomobject]@{ ax = $q.ax + $ux * $t; ay = $q.ay + $uy * $t; bx = $q.bx; by = $q.by; bu = 0.0 }) } } }
  if ($cur.Count -gt 0) { [void]$pieces.Add($cur) }
  $keep = New-Object System.Collections.ArrayList
  foreach ($p in $pieces) { $len = 0.0; foreach ($s in $p) { $len += SegLen $s }; if ($len -ge $MINPIECE) { [void]$keep.Add($p) } }
  return , @($keep, $cuts) }

# ---------- build ----------
$rows = New-Object System.Collections.ArrayList; $script:pieceNo = 0; $nCut = @{ edge = 0; cl = 0 }
function Emit($piece, [string]$kind) {
  $script:pieceNo++
  for ($i = 0; $i -lt $piece.Count; $i++) { $s = $piece[$i]
    [void]$rows.Add([pscustomobject]@{ piece = $script:pieceNo; kind = $kind; x = [math]::Round($s.ax, 1); y = [math]::Round($s.ay, 1); bulge = [math]::Round($s.bu, 8) }) }
  $lastSeg = $piece[$piece.Count - 1]
  [void]$rows.Add([pscustomobject]@{ piece = $script:pieceNo; kind = $kind; x = [math]::Round($lastSeg.bx, 1); y = [math]::Round($lastSeg.by, 1); bulge = 0 }) }

# ---------- dead-end stubs: slide the whole stub sideways so its stripes clear the columns (user 2026-10-15) ----------
# Needs -network (build-network.ps1 JSON) + -baseX/-baseY. Moves PAINT only (both edges, mouth fillets, centreline);
# the stub width stays the same. Pieces parallel to the shift (the main aisle edge at the mouth) just get longer/shorter.
function SegExcess($s, [double]$h) {   # worst overlap beyond tolerance (mm, <=0 = clear) and the columns causing it
  $worst = -1e9; $hits = @()
  $pp = ArcPts $s $ARCSTEP
  for ($k = 0; $k -lt $pp.Count - 1; $k++) {
    $ax = $pp[$k][0]; $ay = $pp[$k][1]; $bx = $pp[$k + 1][0]; $by = $pp[$k + 1][1]
    $L = D2 $ax $ay $bx $by; if ($L -lt 1e-6) { continue }
    $ux = ($bx - $ax) / $L; $uy = ($by - $ay) / $L; $nx = -$uy; $ny = $ux
    for ($ci = 0; $ci -lt $nCol; $ci++) { $c = $cols[$ci]
      if ($c[2] -lt [math]::Min($ax, $bx) - $h -or $c[0] -gt [math]::Max($ax, $bx) + $h -or $c[3] -lt [math]::Min($ay, $by) - $h -or $c[1] -gt [math]::Max($ay, $by) + $h) { continue }
      $cb = ClipBox $ax $ay $ux $uy $L $c $h; if (-not $cb) { continue }
      $ex = $cb[0] - $COL_TOL
      if ($ex -gt $worst) { $worst = $ex }; if ($ex -gt 0) { $hits += $ci } } }
  return , @($worst, $hits) }
function SegHitsColumn($s, [double]$h) {   # any real column (not no-paint zones) overlapped by more than its tolerance?
  $pp = ArcPts $s $ARCSTEP
  for ($k = 0; $k -lt $pp.Count - 1; $k++) {
    $ax = $pp[$k][0]; $ay = $pp[$k][1]; $bx = $pp[$k + 1][0]; $by = $pp[$k + 1][1]
    $L = D2 $ax $ay $bx $by; if ($L -lt 1e-6) { continue }
    $ux = ($bx - $ax) / $L; $uy = ($by - $ay) / $L; $nx = -$uy; $ny = $ux
    for ($ci = 0; $ci -lt $nCol; $ci++) { $c = $cols[$ci]
      if ($c[2] -lt [math]::Min($ax, $bx) - $h -or $c[0] -gt [math]::Max($ax, $bx) + $h -or $c[3] -lt [math]::Min($ay, $by) - $h -or $c[1] -gt [math]::Max($ay, $by) + $h) { continue }
      $cb = ClipBox $ax $ay $ux $uy $L $c $h
      if ($cb -and $cb[0] -gt $c[4]) { return $true } } }
  return $false }
function OffsetSeg($s, [double]$d) { $ta = TanA $s; $tb = TanB $s
  [pscustomobject]@{ ax = $s.ax - [math]::Sin($ta) * $d; ay = $s.ay + [math]::Cos($ta) * $d; bx = $s.bx - [math]::Sin($tb) * $d; by = $s.by + [math]::Cos($tb) * $d; bu = $s.bu } }
$stubReport = @()
if ($network -and (Test-Path $network)) {
  $net = Get-Content $network -Raw | ConvertFrom-Json; $mpp = [double]$net.mmPerPx
  $V4 = @{ N = @(0, 1); S = @(0, -1); E = @(1, 0); W = @(-1, 0) }
  # aisle side of every boundary piece (+1 left / -1 right of the piece's own direction), taken from the same
  # whole-outline vote the paint uses (a per-piece guess is wrong on small mouth fillets)
  $sideKey = @{}
  foreach ($ch0 in (Chains $edSegs)) { $vote = 0.0
    foreach ($s in $ch0) { $mx = ($s.ax + $s.bx) / 2; $my = ($s.ay + $s.by) / 2; $a = [math]::Atan2($s.by - $s.ay, $s.bx - $s.ax)
      $lx = - [math]::Sin($a); $ly = [math]::Cos($a)
      $vote += $(if ((DistCL ($mx + $lx * 800) ($my + $ly * 800)) -lt (DistCL ($mx - $lx * 800) ($my - $ly * 800))) { 1 } else { -1 }) * (SegLen $s) }
    $sd = $(if ($vote -ge 0) { 1 } else { -1 })
    foreach ($s in $ch0) { $k1 = '{0:F0},{1:F0},{2:F0},{3:F0}' -f $s.ax, $s.ay, $s.bx, $s.by; $k2 = '{0:F0},{1:F0},{2:F0},{3:F0}' -f $s.bx, $s.by, $s.ax, $s.ay
      $sideKey[$k1] = $sd; $sideKey[$k2] = - $sd } }
  $sideOf = @{}; foreach ($s in $edSegs) { $k = '{0:F0},{1:F0},{2:F0},{3:F0}' -f $s.ax, $s.ay, $s.bx, $s.by; $sideOf[$s] = $(if ($sideKey.ContainsKey($k)) { $sideKey[$k] } else { 1 }) }
  foreach ($de in @($net.deadEnds)) { if (-not $de -or -not $de.mouth) { continue }
    $u = $V4[$de.dir]; $vx = - $u[1]; $vy = $u[0]
    $mX = $baseX + ([double]$de.mouth.x - [double]$net.ref.px) * $mpp; $mY = $baseY - ([double]$de.mouth.y - [double]$net.ref.py) * $mpp
    $cX = $baseX + ([double]$de.x - [double]$net.ref.px) * $mpp; $cY = $baseY - ([double]$de.y - [double]$net.ref.py) * $mpp
    $halfW = [double]$de.mouth.w * $mpp / 2
    $nX = $mX - $u[0] * $halfW; $nY = $mY - $u[1] * $halfW                  # node on the main centreline
    $eX = 2 * $cX - $mX; $eY = 2 * $cY - $mY; $Lend = ($eX - $nX) * $u[0] + ($eY - $nY) * $u[1]
    $bHalf = $halfW + 3500
    $inBox = { param($px, $py) $aa = ($px - $nX) * $u[0] + ($py - $nY) * $u[1]; $bb = ($px - $nX) * $vx + ($py - $nY) * $vy
      ($aa -ge -50 -and $aa -le $Lend + 500 -and [math]::Abs($bb) -le $bHalf) }
    # classify pieces: move whole / slide one end (parallel to the shift) / blocks the move
    $moves = @(); $ok = $true; $why = ''
    foreach ($s in @($edSegs + $clSegs)) { $ia = & $inBox $s.ax $s.ay; $ib = & $inBox $s.bx $s.by
      if ($ia -and $ib) { $moves += , @($s, 'both'); continue }
      if (-not $ia -and -not $ib) { continue }
      $L = D2 $s.ax $s.ay $s.bx $s.by; $par = ([math]::Abs($s.bu) -lt 1e-9 -and $L -gt 0 -and [math]::Abs((($s.bx - $s.ax) * $vy - ($s.by - $s.ay) * $vx) / $L) -lt 0.035)
      if ($par) { $moves += , @($s, $(if ($ia) { 'a' } else { 'b' })) } else { $ok = $false; $why = 'another aisle joins next to it'; break } }
    $stubEdges = @($moves | Where-Object { $_[0].layer -ceq $edgeLayer -and $_[1] -eq 'both' } | ForEach-Object { $_[0] })
    $stubCl = @($moves | Where-Object { $_[0].layer -ceq $clLayer -and $_[1] -eq 'both' } | ForEach-Object { $_[0] })
    $hitAt = { param([double]$d)
      foreach ($s in $stubEdges) { $q = [pscustomobject]@{ ax = $s.ax + $vx * $d; ay = $s.ay + $vy * $d; bx = $s.bx + $vx * $d; by = $s.by + $vy * $d; bu = $s.bu }
        if (SegHitsColumn (OffsetSeg $q ($sideOf[$s] * $edgeW / 2)) ($edgeW / 2)) {
          Write-Verbose ("  d={0}: edge piece {1:N0},{2:N0}->{3:N0},{4:N0} bulge {5:N2} side {6} hits a column" -f $d, $s.ax, $s.ay, $s.bx, $s.by, $s.bu, $sideOf[$s]); return $true } }
      foreach ($s in $stubCl) { $q = [pscustomobject]@{ ax = $s.ax + $vx * $d; ay = $s.ay + $vy * $d; bx = $s.bx + $vx * $d; by = $s.by + $vy * $d; bu = $s.bu }
        if (SegHitsColumn $q ($clW / 2)) { return $true } }
      return $false }
    $label = "stub {0} at {1:N0},{2:N0}" -f $de.dir, $cX, $cY
    if ($stubEdges.Count -eq 0) { continue }
    if (-not (& $hitAt 0.0)) { continue }                                  # stripes already clear: leave it
    if (-not $ok) { $stubReport += "$label : cut by a column, NOT moved ($why)"; continue }
    $best = $null
    for ($d = $STUB_STEP; $d -le $stubMaxShift; $d += $STUB_STEP) { foreach ($sg in 1, -1) { if (-not (& $hitAt ($sg * $d))) { $best = $sg * $d; break } }; if ($null -ne $best) { break } }
    $keepJoined = $false
    if ($null -eq $best) {
      # no shift clears it: take the shift with the smallest worst overlap and keep the stripes connected
      # (user 2026-10-15, CT5 notch: "just keep it connected, it's fine"); the columns involved are not cut for this stub
      $excessAt = { param([double]$d) $w = -1e9; $hs = @()
        foreach ($s in $stubEdges) { $q = [pscustomobject]@{ ax = $s.ax + $vx * $d; ay = $s.ay + $vy * $d; bx = $s.bx + $vx * $d; by = $s.by + $vy * $d; bu = $s.bu }
          $res = SegExcess (OffsetSeg $q ($sideOf[$s] * $edgeW / 2)) ($edgeW / 2); if ($res[0] -gt $w) { $w = $res[0] }; $hs += $res[1] }
        foreach ($s in $stubCl) { $q = [pscustomobject]@{ ax = $s.ax + $vx * $d; ay = $s.ay + $vy * $d; bx = $s.bx + $vx * $d; by = $s.by + $vy * $d; bu = $s.bu }
          $res = SegExcess $q ($clW / 2); if ($res[0] -gt $w) { $w = $res[0] }; $hs += $res[1] }
        return , @($w, $hs) }
      $bw = 1e9; $bestHits = @()
      for ($d = - $stubMaxShift; $d -le $stubMaxShift; $d += $STUB_STEP) { $e = & $excessAt $d
        if ($e[0] -lt $bw - 0.01 -or ([math]::Abs($e[0] - $bw) -lt 0.01 -and [math]::Abs($d) -lt [math]::Abs($best))) { $bw = $e[0]; $best = $d; $bestHits = $e[1] } }
      foreach ($ci in ($bestHits | Select-Object -Unique)) { $cols[$ci][4] = 1e9 }   # don't cut at these columns
      $keepJoined = $true }
    foreach ($m in $moves) { $s = $m[0]
      if ($m[1] -ne 'b') { $s.ax += $vx * $best; $s.ay += $vy * $best }
      if ($m[1] -ne 'a') { $s.bx += $vx * $best; $s.by += $vy * $best } }
    $dirTxt = $(if ([math]::Abs($vx) -gt 0.5) { if ($vx * $best -gt 0) { 'east' } else { 'west' } } else { if ($vy * $best -gt 0) { 'north' } else { 'south' } })
    if ($keepJoined) { $stubReport += ("{0} : no shift clears it; paint moved {1:N0} mm {2} (smallest worst overlap, about {3:N0} mm) and kept connected - CHECK" -f $label, [math]::Abs($best), $dirTxt, ($bw + $COL_TOL)) }
    else { $stubReport += ("{0} : paint moved {1:N0} mm {2} so its stripes run continuous" -f $label, [math]::Abs($best), $dirTxt) } } }
foreach ($line in $stubReport) { Write-Host $line }

# ---------- boundary road width (user 2026-10-15): stripe CENTRED on the boundary (road 5500 between stripe centres);
#            only where a column would overlap it by more than COL_TOL does it step in by half its width (5300),
#            with a 1:10 taper either side; step-ins closer than 2 tapers apart are joined ----------
function ArcInfo($s) {   # centre, radius, start angle, signed sweep
  $c = D2 $s.ax $s.ay $s.bx $s.by; $th = 4 * [math]::Atan($s.bu); $r = $c / (2 * [math]::Sin([math]::Abs($th) / 2))
  $mx = ($s.ax + $s.bx) / 2; $my = ($s.ay + $s.by) / 2; $ch = [math]::Atan2($s.by - $s.ay, $s.bx - $s.ax)
  $h = $r * [math]::Cos([math]::Abs($th) / 2); $sg = [math]::Sign($th)
  $cx = $mx - [math]::Sin($ch) * $h * $sg; $cy = $my + [math]::Cos($ch) * $h * $sg
  if ([math]::Abs($th) -gt [math]::PI) { $cx = $mx + [math]::Sin($ch) * $h * $sg; $cy = $my - [math]::Cos($ch) * $h * $sg }
  return , @($cx, $cy, $r, [math]::Atan2($s.ay - $cy, $s.ax - $cx), $th) }
function PtTan($s, [double]$f) {   # point and tangent angle at fraction f of the piece
  if ([math]::Abs($s.bu) -lt 1e-9) { return , @(($s.ax + ($s.bx - $s.ax) * $f), ($s.ay + ($s.by - $s.ay) * $f), [math]::Atan2($s.by - $s.ay, $s.bx - $s.ax)) }
  $ai = ArcInfo $s; $a = $ai[3] + $ai[4] * $f
  return , @(($ai[0] + $ai[2] * [math]::Cos($a)), ($ai[1] + $ai[2] * [math]::Sin($a)), ($a + [math]::Sign($ai[4]) * [math]::PI / 2)) }
function BlockedF($s, [double]$h) {   # fractions [f0,f1] of the piece where a stripe centred on it hits a column beyond COL_TOL
  $out = @(); $pp = ArcPts $s $ARCSTEP; $n = $pp.Count - 1
  for ($k = 0; $k -lt $n; $k++) {
    $ax = $pp[$k][0]; $ay = $pp[$k][1]; $bx = $pp[$k + 1][0]; $by = $pp[$k + 1][1]
    $L = D2 $ax $ay $bx $by; if ($L -lt 1e-6) { continue }
    $ux = ($bx - $ax) / $L; $uy = ($by - $ay) / $L; $nx = -$uy; $ny = $ux
    for ($ci = 0; $ci -lt $nCol; $ci++) { $c = $cols[$ci]
      if ($c[2] -lt [math]::Min($ax, $bx) - $h -or $c[0] -gt [math]::Max($ax, $bx) + $h -or $c[3] -lt [math]::Min($ay, $by) - $h -or $c[1] -gt [math]::Max($ay, $by) + $h) { continue }
      # step in whenever a column overlaps by more than COL_TOL (even a column a stub was allowed to touch); exact test
      $cb = ClipBox $ax $ay $ux $uy $L $c $h
      if (-not $cb -or $cb[0] -le [math]::Min($c[4], $COL_TOL)) { continue }
      $tmin = $cb[1]; $tmax = $cb[2]
      $out += , @((($k + $tmin / $L) / $n), (($k + $tmax / $L) / $n)) } }
  return , $out }
function StepInChain($ch, [int]$side) {
  $full = $edgeW / 2
  # 1. blocked stretches along the chain (arc length s)
  $lens = @(); $tot = 0.0; foreach ($s in $ch) { $l = SegLen $s; $lens += $l; $tot += $l }
  $blk = New-Object System.Collections.ArrayList; $s0 = 0.0
  for ($i = 0; $i -lt $ch.Count; $i++) { foreach ($b in (BlockedF $ch[$i] $full)) { [void]$blk.Add([pscustomobject]@{ a = ($s0 + $b[0] * $lens[$i]); b = ($s0 + $b[1] * $lens[$i]) }) }; $s0 += $lens[$i] }
  # 2. zones: blocked stretch +- taper, joined when they overlap (objects, not pairs: a 1-item sort unwraps pairs)
  $zl = New-Object System.Collections.ArrayList
  foreach ($b in @($blk | Sort-Object a)) {
    if ($zl.Count -gt 0 -and $b.a - $TAPER_MM -le $zl[$zl.Count - 1].b + $TAPER_MM) { $zl[$zl.Count - 1].b = [math]::Max($zl[$zl.Count - 1].b, $b.b) }
    else { [void]$zl.Add([pscustomobject]@{ a = $b.a; b = $b.b }) } }
  $zones = @(); foreach ($z in $zl) { $zones += , @($z.a, $z.b) }
  $script:stepIns += $zones.Count
  foreach ($z in $zones) { Write-Verbose ("  step-in: chain from {0:N0},{1:N0} side {2}: s {3:N0}..{4:N0} of {5:N0}" -f $ch[0].ax, $ch[0].ay, $side, $z[0], $z[1], $tot) }
  # closed outline: a taper may run across the start/end point, so also look at the zones shifted by one lap
  $closedCh = (D2 $ch[0].ax $ch[0].ay $ch[$ch.Count - 1].bx $ch[$ch.Count - 1].by) -lt 5
  if ($closedCh -and $zones.Count -gt 0) { $zz = @(); foreach ($z in $zones) { $zz += , @($z[0], $z[1]); $zz += , @(($z[0] - $tot), ($z[1] - $tot)); $zz += , @(($z[0] + $tot), ($z[1] + $tot)) }; $zones = $zz }
  $dAt = { param([double]$sv) $d = 0.0
    foreach ($z in $zones) { $a = $z[0]; $b = $z[1]
      if ($sv -ge $a -and $sv -le $b) { return $full }
      if ($sv -lt $a -and $sv -gt $a - $TAPER_MM) { $d = [math]::Max($d, $full * (1 - ($a - $sv) / $TAPER_MM)) }
      if ($sv -gt $b -and $sv -lt $b + $TAPER_MM) { $d = [math]::Max($d, $full * (1 - ($sv - $b) / $TAPER_MM)) } }
    return $d }
  $brk = @(); foreach ($z in $zones) { $brk += ($z[0] - $TAPER_MM), $z[0], $z[1], ($z[1] + $TAPER_MM) }
  # 3. offset piece by piece (split at the breakpoints; arcs with a changing offset become 5-degree chords)
  $o = New-Object System.Collections.ArrayList; $s0 = 0.0
  for ($i = 0; $i -lt $ch.Count; $i++) { $s = $ch[$i]; $L = $lens[$i]
    $fs = @(0.0); foreach ($bp in $brk) { $f = ($bp - $s0) / $L; if ($f -gt 1e-6 -and $f -lt 1 - 1e-6) { $fs += $f } }; $fs += 1.0; $fs = @($fs | Sort-Object)
    for ($k = 0; $k -lt $fs.Count - 1; $k++) { $f0 = $fs[$k]; $f1 = $fs[$k + 1]
      $d0 = & $dAt ($s0 + $f0 * $L); $d1 = & $dAt ($s0 + $f1 * $L)
      $isArc = [math]::Abs($s.bu) -gt 1e-9
      $steps = 1; if ($isArc -and [math]::Abs($d1 - $d0) -gt 0.5) { $steps = [math]::Max(1, [math]::Ceiling([math]::Abs(4 * [math]::Atan($s.bu)) * ($f1 - $f0) * 180 / [math]::PI / $ARCSTEP)) }
      for ($j = 0; $j -lt $steps; $j++) { $g0 = $f0 + ($f1 - $f0) * $j / $steps; $g1 = $f0 + ($f1 - $f0) * ($j + 1) / $steps
        $e0 = $d0 + ($d1 - $d0) * $j / $steps; $e1 = $d0 + ($d1 - $d0) * ($j + 1) / $steps
        $p = PtTan $s $g0; $q = PtTan $s $g1
        $bu = 0.0; if ($isArc -and $steps -eq 1) { $bu = [math]::Tan(4 * [math]::Atan($s.bu) * ($g1 - $g0) / 4) }
        [void]$o.Add([pscustomobject]@{ ax = $p[0] - [math]::Sin($p[2]) * $side * $e0; ay = $p[1] + [math]::Cos($p[2]) * $side * $e0
                                        bx = $q[0] - [math]::Sin($q[2]) * $side * $e1; by = $q[1] + [math]::Cos($q[2]) * $side * $e1; bu = $bu }) } }
    $s0 += $L }
  # 4. corners (non-tangent joints): meet the two offset lines, else average (as OffsetChain)
  for ($i = 0; $i -lt $o.Count - 1; $i++) { $p = $o[$i]; $q = $o[$i + 1]
    if ((D2 $p.bx $p.by $q.ax $q.ay) -lt 1) { continue }
    $hit = $null
    if ([math]::Abs($p.bu) -lt 1e-9 -and [math]::Abs($q.bu) -lt 1e-9) {
      $ux = $p.bx - $p.ax; $uy = $p.by - $p.ay; $vx2 = $q.bx - $q.ax; $vy2 = $q.by - $q.ay; $den = $ux * $vy2 - $uy * $vx2
      if ([math]::Abs($den) -gt 1e-6) { $t = (($q.ax - $p.ax) * $vy2 - ($q.ay - $p.ay) * $vx2) / $den; $hit = @(($p.ax + $ux * $t), ($p.ay + $uy * $t)) } }
    if (-not $hit) { $hit = @((($p.bx + $q.ax) / 2), (($p.by + $q.ay) / 2)) }
    $p.bx = $hit[0]; $p.by = $hit[1]; $q.ax = $hit[0]; $q.ay = $hit[1] }
  return , $o }
$script:stepIns = 0
# ---------- road width, "straight" mode (user 2026-10-15, replaces the local step-in): keep every straight side STRAIGHT.
#   A straight side (run of collinear lines) is 5500 (stripe centred) if no column blocks it, otherwise the WHOLE side is
#   5300 (stripe inset 100). Changes between sides happen only on the corner arcs (offset varies along the arc).
#   A blocked arc is 5300 and pulls both neighbouring sides to 5300. ----------
function StraightChain($ch, [int]$side) {
  $full = $edgeW / 2; $n = $ch.Count
  $isArc = @(); foreach ($s in $ch) { $isArc += ([math]::Abs($s.bu) -gt 1e-9) }
  # (assign first: @(f) would wrap the returned empty list as one item and every side would look blocked)
  $blocked = @(); foreach ($s in $ch) { $bf = BlockedF $s $full; $blocked += ($bf.Count -gt 0) }
  # straight runs: consecutive collinear lines
  $run = @(0) * $n; $r = 0
  for ($i = 0; $i -lt $n; $i++) {
    if ($i -gt 0) { $p = $ch[$i - 1]; $q = $ch[$i]
      $same = (-not $isArc[$i]) -and (-not $isArc[$i - 1]) -and ([math]::Abs([math]::Sin((TanA $q) - (TanB $p))) -lt 0.009)
      if (-not $same) { $r++ } }
    $run[$i] = $r }
  $closedCh = (D2 $ch[0].ax $ch[0].ay $ch[$n - 1].bx $ch[$n - 1].by) -lt 5
  if ($closedCh -and $n -gt 1 -and $run[$n - 1] -ne $run[0] -and -not $isArc[0] -and -not $isArc[$n - 1] -and [math]::Abs([math]::Sin((TanA $ch[0]) - (TanB $ch[$n - 1]))) -lt 0.009) {
    $last = $run[$n - 1]; for ($i = 0; $i -lt $n; $i++) { if ($run[$i] -eq $last) { $run[$i] = $run[0] } } }   # run across the start point
  $runFull = @{}
  for ($i = 0; $i -lt $n; $i++) { if (-not $isArc[$i] -and $blocked[$i]) { $runFull[$run[$i]] = $true } }
  for ($i = 0; $i -lt $n; $i++) { if ($isArc[$i] -and $blocked[$i]) {          # blocked arc pulls its neighbouring sides in
      foreach ($j in @(($i - 1), ($i + 1))) { $jj = $j; if ($closedCh) { $jj = ($j + $n) % $n }
        if ($jj -ge 0 -and $jj -lt $n -and -not $isArc[$jj]) { $runFull[$run[$jj]] = $true } } } }
  # inset at each piece's start / end
  $dLine = @(); for ($i = 0; $i -lt $n; $i++) { $dLine += $(if (-not $isArc[$i] -and $runFull[$run[$i]]) { $full } else { 0.0 }) }
  # dodge (-dodgeMax > 0; user 2026-11-20, 254HQV Ham 5: "this line is not dodging the wall right" - a 5470 mm aisle
  # between two walls left both 5300 stripes 15 mm on the walls, inside COL_TOL). A straight side that still touches
  # an obstacle on its OUTER side moves further into the aisle by that overlap + 1 mm so its outer edge clears the
  # face: overlaps >= DODGE_LEN along the side (a wall alongside) up to -dodgeMax mm, short ones (a column corner) up to
  # COL_TOL; anything deeper is cut as before. The whole straight side moves (stays straight); arcs follow.
  if ($dodgeMax -gt 0) {
    $extra = @{}
    for ($i = 0; $i -lt $n; $i++) { if ($isArc[$i]) { continue }
      $sg = $ch[$i]; $Lg = D2 $sg.ax $sg.ay $sg.bx $sg.by; if ($Lg -lt 1e-6) { continue }
      $ux = ($sg.bx - $sg.ax) / $Lg; $uy = ($sg.by - $sg.ay) / $Lg
      $gx = $sg.ax - $uy * $side * $dLine[$i]; $gy = $sg.ay + $ux * $side * $dLine[$i]
      $hx = $gx + $ux * $Lg; $hy = $gy + $uy * $Lg
      for ($ci = 0; $ci -lt $nCol; $ci++) { $c = $cols[$ci]
        if ($c[2] -lt [math]::Min($gx, $hx) - $full -or $c[0] -gt [math]::Max($gx, $hx) + $full -or $c[3] -lt [math]::Min($gy, $hy) - $full -or $c[1] -gt [math]::Max($gy, $hy) + $full) { continue }
        $cb = ClipBox $gx $gy $ux $uy $Lg $c $full
        if (-not $cb -or $cb[0] -lt 0.5) { continue }
        if ((($cb[3] + $cb[4]) / 2) * $side -ge 0) { continue }            # on the aisle side: not a wall beyond the edge
        $lim = $(if (($cb[2] - $cb[1]) -ge $DODGE_LEN) { $dodgeMax } else { $COL_TOL })
        if ($cb[0] -gt $lim) { continue }
        $k = $run[$i]; if (-not $extra.ContainsKey($k) -or $extra[$k] -lt $cb[0]) { $extra[$k] = $cb[0] } } }
    for ($i = 0; $i -lt $n; $i++) { if (-not $isArc[$i] -and $extra.ContainsKey($run[$i])) { $dLine[$i] += [math]::Ceiling($extra[$run[$i]]) + 1 } }
    foreach ($v in $extra.Values) { $script:dodged++; if ($v -gt $script:dodgeBig) { $script:dodgeBig = $v } } }
  $nbD = { param([int]$j) if ($closedCh) { $j = ($j + $n) % $n }; if ($j -lt 0 -or $j -ge $n) { return $null }
    if ($isArc[$j]) { return $null }; return $dLine[$j] }
  $o = New-Object System.Collections.ArrayList
  for ($i = 0; $i -lt $n; $i++) { $s = $ch[$i]
    if (-not $isArc[$i]) { $d0 = $dLine[$i]; $d1 = $dLine[$i] }
    else {
      $dp = & $nbD ($i - 1); $dn = & $nbD ($i + 1)
      if ($blocked[$i]) { $d0 = $full; $d1 = $full }
      else { $d0 = $(if ($null -ne $dp) { $dp } elseif ($null -ne $dn) { $dn } else { 0.0 }); $d1 = $(if ($null -ne $dn) { $dn } else { $d0 }) } }
    if ($d0 -ne 0 -or $d1 -ne 0) { if ($d0 -ne $d1 -or $d0 -gt 0) { $script:stepIns += 0 } }
    $steps = 1; if ($isArc[$i] -and [math]::Abs($d1 - $d0) -gt 0.5) { $steps = [math]::Max(2, [math]::Ceiling([math]::Abs(4 * [math]::Atan($s.bu)) * 180 / [math]::PI / $ARCSTEP)) }
    for ($j = 0; $j -lt $steps; $j++) { $g0 = $j / $steps; $g1 = ($j + 1) / $steps
      $e0 = $d0 + ($d1 - $d0) * $g0; $e1 = $d0 + ($d1 - $d0) * $g1
      $p = PtTan $s $g0; $q = PtTan $s $g1
      $bu = 0.0; if ($isArc[$i] -and $steps -eq 1) { $bu = $s.bu }
      [void]$o.Add([pscustomobject]@{ ax = $p[0] - [math]::Sin($p[2]) * $side * $e0; ay = $p[1] + [math]::Cos($p[2]) * $side * $e0
                                      bx = $q[0] - [math]::Sin($q[2]) * $side * $e1; by = $q[1] + [math]::Cos($q[2]) * $side * $e1; bu = $bu }) } }
  $script:sides5300 += @($runFull.Keys).Count
  $lineRuns = @{}; for ($i = 0; $i -lt $n; $i++) { if (-not $isArc[$i]) { $lineRuns[$run[$i]] = 1 } }
  $script:sidesAll += $lineRuns.Count
  # corners (non-tangent joints): meet the two offset lines, else average (as OffsetChain)
  for ($i = 0; $i -lt $o.Count - 1; $i++) { $p = $o[$i]; $q = $o[$i + 1]
    if ((D2 $p.bx $p.by $q.ax $q.ay) -lt 1) { continue }
    $hit = $null
    if ([math]::Abs($p.bu) -lt 1e-9 -and [math]::Abs($q.bu) -lt 1e-9) {
      $ux = $p.bx - $p.ax; $uy = $p.by - $p.ay; $vx2 = $q.bx - $q.ax; $vy2 = $q.by - $q.ay; $den = $ux * $vy2 - $uy * $vx2
      if ([math]::Abs($den) -gt 1e-6) { $t = (($q.ax - $p.ax) * $vy2 - ($q.ay - $p.ay) * $vx2) / $den; $hit = @(($p.ax + $ux * $t), ($p.ay + $uy * $t)) } }
    if (-not $hit) { $hit = @((($p.bx + $q.ax) / 2), (($p.by + $q.ay) / 2)) }
    $p.bx = $hit[0]; $p.by = $hit[1]; $q.ax = $hit[0]; $q.ay = $hit[1] }
  return , $o }
$script:sides5300 = 0; $script:sidesAll = 0; $script:dodged = 0; $script:dodgeBig = 0.0

$edChains = Chains $edSegs; $clChains = Chains $clSegs
Write-Host "chains: boundary $($edChains.Count), centreline $($clChains.Count)"
foreach ($ch in $edChains) {
  # aisle side: the side facing the centreline (length-weighted vote)
  $vote = 0.0
  foreach ($s in $ch) { $mx = ($s.ax + $s.bx) / 2; $my = ($s.ay + $s.by) / 2; $a = [math]::Atan2($s.by - $s.ay, $s.bx - $s.ax)
    $lx = - [math]::Sin($a); $ly = [math]::Cos($a)
    $dl = DistCL ($mx + $lx * 800) ($my + $ly * 800); $dr = DistCL ($mx - $lx * 800) ($my - $ly * 800)
    $vote += $(if ($dl -lt $dr) { 1 } else { -1 }) * (SegLen $s) }
  $side = $(if ($vote -ge 0) { 1 } else { -1 })
  if ($edgeInset -ge 0) { $off = OffsetChain $ch ($side * $edgeInset) }          # fixed inset (old behaviour)
  elseif ($roadMode -eq 'local') { $off = StepInChain $ch $side }               # 5500, 5300 only right at columns (tapers)
  else { $off = StraightChain $ch $side }                                       # default: whole straight side 5500 or 5300
  $res = CutChain $off ($edgeW / 2); $nCut.edge += $res[1]
  foreach ($p in $res[0]) { Emit $p 'edge' } }
function IsOneWay($s) {   # straight piece passing within 3 m of a one-way point given by the user
  foreach ($w in $oneWayPts) { $vx = $s.bx - $s.ax; $vy = $s.by - $s.ay; $l2 = $vx * $vx + $vy * $vy; $t = 0.0
    if ($l2 -gt 0) { $t = [math]::Max(0.0, [math]::Min(1.0, (($w[0] - $s.ax) * $vx + ($w[1] - $s.ay) * $vy) / $l2)) }
    if ((D2 ($s.ax + $vx * $t) ($s.ay + $vy * $t) $w[0] $w[1]) -le 3000) { return $true } }
  return $false }
foreach ($ch in $clChains) {
  # split the chain where it changes between two-way (yellow) and one-way (white)
  $runs = New-Object System.Collections.ArrayList; $run = New-Object System.Collections.ArrayList; $runKind = $null
  foreach ($s in $ch) { $k = $(if ($oneWayPts.Count -gt 0 -and (IsOneWay $s)) { 'centre1' } else { 'centre' })
    if ($runKind -and $k -ne $runKind) { [void]$runs.Add(@($runKind, $run)); $run = New-Object System.Collections.ArrayList }
    [void]$run.Add($s); $runKind = $k }
  if ($run.Count -gt 0) { [void]$runs.Add(@($runKind, $run)) }
  foreach ($rk in $runs) {
    $res = CutChain $rk[1] ($clW / 2); $nCut.cl += $res[1]
    foreach ($p in $res[0]) { Emit $p $rk[0] } } }
$rows | Export-Csv $out -NoTypeInformation -Encoding UTF8
$np = @($rows | Group-Object piece); $ne = @($np | Where-Object { $_.Group[0].kind -eq 'edge' }).Count
$n1 = @($np | Where-Object { $_.Group[0].kind -eq 'centre1' }).Count
if ($edgeInset -lt 0 -and $roadMode -eq 'local') { Write-Host "road width: 5500 road; stepped in to 5300 at $($script:stepIns) column stretch(es)" }
if ($edgeInset -lt 0 -and $roadMode -ne 'local') { Write-Host "road width: $($script:sides5300) of $($script:sidesAll) straight sides at 5300 because of columns, the rest 5500; changes only on corner arcs" }
if ($edgeInset -lt 0 -and $roadMode -ne 'local' -and $dodgeMax -gt 0) { Write-Host ("road width: {0} straight sides moved further in to clear a wall / column face (largest {1:N0} mm)" -f $script:dodged, $script:dodgeBig) }
Write-Host ("paint: {0} polylines ({1} boundary, {2} centreline of which {3} one-way/white); cuts (columns + no-paint zones): boundary {4}x, centreline {5}x -> {6}" -f $np.Count, $ne, ($np.Count - $ne), $n1, $nCut.edge, $nCut.cl, $out)
