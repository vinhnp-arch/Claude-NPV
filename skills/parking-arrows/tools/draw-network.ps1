# draw-network.ps1 - PNG of the aisle lines (+ optional detected nodes) in a given model-space window.
# Used by run-basement.ps1: background for the arrow preview, and a picture to CHECK the network that was read.
# Read-only for drawings.
param([string]$lines, [string]$edges = '', [string]$nodes = '', [string]$out,
      [double]$x0, [double]$x1, [double]$y0, [double]$y1, [int]$W = 2400, [string]$edgeLayer = 'A-line2')
Add-Type -AssemblyName System.Drawing
$sc = $W / ($x1 - $x0); $H = [int](($y1 - $y0) * $sc)
$bmp = New-Object System.Drawing.Bitmap $W, $H
$g = [System.Drawing.Graphics]::FromImage($bmp); $g.SmoothingMode = 'AntiAlias'; $g.Clear([System.Drawing.Color]::White)
function P([double]$x, [double]$y) { New-Object System.Drawing.PointF ([single](($x - $x0) * $sc)), ([single](($y1 - $y) * $sc)) }
if ($edges -and (Test-Path $edges)) {
  $pe = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(140, 0, 160, 0)), 1
  foreach ($r in Import-Csv $edges) { if ($r.layer -ceq $edgeLayer) { $g.DrawLine($pe, (P $r.ax $r.ay), (P $r.bx $r.by)) } } }
$pl = New-Object System.Drawing.Pen ([System.Drawing.Color]::FromArgb(200, 120, 120, 255)), 1
foreach ($r in Import-Csv $lines) { $g.DrawLine($pl, (P $r.ax $r.ay), (P $r.bx $r.by)) }
if ($nodes -and (Test-Path $nodes)) { $fb = New-Object System.Drawing.Font 'Arial', 11
  foreach ($n in Import-Csv $nodes) { $p = P $n.x $n.y
    $b = switch ($n.kind) { 'end' { [System.Drawing.Brushes]::Red } 'corner' { [System.Drawing.Brushes]::Orange } 'ramp' { [System.Drawing.Brushes]::Black } default { [System.Drawing.Brushes]::Blue } }
    $g.FillEllipse($b, $p.X - 6, $p.Y - 6, 12, 12); $g.DrawString(($n.id + ' ' + $n.dirs), $fb, [System.Drawing.Brushes]::Black, $p.X + 7, $p.Y - 7) } }
$bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png); $g.Dispose(); $bmp.Dispose()
