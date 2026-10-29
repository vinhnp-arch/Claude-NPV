# run-column-paint.ps1 - ONE run per basement level: column-paint triangles + tags into a COPY of the user's DWG,
# plus a check PNG, a check PDF and a report. The user's DWG is never modified (all work happens in -outDir).
#
# Per-file facts (ask the user / find them, see SKILL.md):
#   -dwg      the user's DWG                 -level   level number N (group block "son cot ham N")
#   -area     "x0,y0,x1,y1" model window of this level (several levels in one DWG -> one window each)
#   -label    tag prefix, default "B<N>"     -zones   "A:x0,y0,x1,y1;B:..." (zone letter after the label), optional
#   -columns  column outline layers (wildcards, nested names like "MB cot vach tang ham$0$S-Cot vach")
#   -walls    wall / room / ramp layers      -blockers  layers that block a face (default: walls minus *Vua trat)
# Example (training file, level B2):
#   run-column-paint.ps1 -dwg "C:\...\Column paint example.dwg" -level 2 -outDir "<scratchpad>\b2" `
#     -area "8881336,-5180847,9020437,-5103470" -zones "A:8881336,-5180847,8950460,-5103470;B:8950460,-5180847,9020437,-5103470"
param([Parameter(Mandatory)][string]$dwg, [Parameter(Mandatory)][int]$level, [Parameter(Mandatory)][string]$outDir,
      [Parameter(Mandatory)][string]$area, [string]$label = '', [string]$zones = '',
      [string]$columns = '*S-Cot vach',
      [string]$walls = '*$0$A-Wall,*$0$A-Material,*$0$A-line1,*$0$A-line2,*$0$A-Line,*$0$A-WALL HIDDEN,*$0$A-Vua trat',
      [string]$blockers = '', [string]$grid = '', [double]$scale = 200, [string]$layer = 'A-SYMBOL', [string]$outName = '',
      [string]$reference = '',
      [string]$force = '')   # "x,y;..." columns the user wants marked despite a touching line (rules 3/3b)   # training only: JSON of the user's triangles, prints the agreement
$ErrorActionPreference = 'Stop'
$T = $PSScriptRoot; $TL = $T.Replace('\', '/')
$B = (Resolve-Path (Join-Path $T '..\blocks')).Path.Replace('\', '/')
if (-not (Test-Path $dwg)) { throw "DWG not found: $dwg" }
if ($dwg -like 'A:\*') { throw 'Drive A:\ is off-limits (user rule).' }
if (-not $label) { $label = "B$level" }
New-Item -ItemType Directory -Force $outDir | Out-Null
$O = (Resolve-Path $outDir).Path
if ((Test-Path "$O\marks.csv") -or (Test-Path "$O\work.dwg")) { throw "outDir already used - give each run its own -outDir: $O" }
$name = if ($outName) { $outName } else { [IO.Path]::GetFileNameWithoutExtension($dwg) }
$acc = Get-ChildItem 'C:\Program Files\Autodesk' -Recurse -Filter accoreconsole.exe -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
if (-not $acc) { throw 'accoreconsole.exe not found' }
$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
$log = New-Object System.Collections.ArrayList
function Say($m) { Write-Host $m; [void]$log.Add($m) }
function RunScr([string]$dwgPath, [string]$scr, [string]$pattern) {
  $scrPath = Join-Path $O ('step-' + [guid]::NewGuid().ToString('N').Substring(0, 6) + '.scr')
  [IO.File]::WriteAllText($scrPath, ($scr.TrimEnd() + "`r`n"))   # final newline, or the last answer is never entered
  $logPath = "$scrPath.log"
  $p = Start-Process -FilePath $acc -ArgumentList @('/i', "`"$dwgPath`"", '/s', "`"$scrPath`"", '/l', 'en-US') -NoNewWindow -PassThru -RedirectStandardOutput $logPath
  if (-not $p.WaitForExit(900000)) { $p.Kill(); throw "AutoCAD step timed out (15 min) - see $logPath" }
  $txt = ([IO.File]::ReadAllText($logPath)) -replace "`0", ''
  foreach ($l in ($txt -split "`r?`n")) { if ($l -match $pattern -and $l -notmatch '^Command:') { Say ('  ' + $l.Trim()) } } }

Say "== $name - son cot ham $level (label $label) =="
# ---- 1. DXF of a work copy (read-only analysis) ----
# AutoCAD Architecture walls (AEC_WALL) are NOT written to DXF, so the work copy is first converted with
# -EXPORTTOAUTOCAD (ACA walls -> plain lines/hatches; CT5 lobby walls, 2026-10-20). Without ACA: plain DXF.
$work = Join-Path $O 'work.dwg'; Copy-Item $dwg $work -Force
$plain = (Join-Path $O 'work-plain.dwg').Replace('\', '/')
RunScr $work "(setvar `"FILEDIA`" 0)`n(command `"_.-EXPORTTOAUTOCAD`" `"`" `"$plain`")`n_.QUIT`n_Y" '([Ee]rror)'
$src = if (Test-Path $plain) { Say '  AEC objects converted (EXPORTTOAUTOCAD)'; $plain } else { Say '  EXPORTTOAUTOCAD wrote no file - ACA walls will be read from a plot (step 1b)'; $work }
$dxf = (Join-Path $O 'work.dxf').Replace('\', '/')
# Model space ONLY (150TH B1, 2026-10-20: a full DXFOUT crashed the core console on a layout title block).
# The console sometimes hangs on QUIT after this export, so wait for "DXFDONE" and then stop it ourselves.
$scrPath = Join-Path $O 'step-dxf.scr'
[IO.File]::WriteAllText($scrPath, "(setvar `"FILEDIA`" 0)`r`n(setvar `"TILEMODE`" 1)`r`n(command `"_.DXFOUT`" `"$dxf`" `"_O`" (ssget `"_X`" '((410 . `"Model`"))) `"`" `"_V`" `"2018`" `"16`")`r`n(princ `"\nDXFDONE`")`r`n_.QUIT`r`n_Y`r`n")
$p = Start-Process -FilePath $acc -ArgumentList @('/i', "`"$src`"", '/s', "`"$scrPath`"", '/l', 'en-US') -NoNewWindow -PassThru -RedirectStandardOutput "$scrPath.log"
$t0 = Get-Date
while (-not $p.HasExited) {
  Start-Sleep 3
  $txt = ''; try { $fs = [IO.File]::Open("$scrPath.log", 'Open', 'Read', 'ReadWrite'); $sr = New-Object IO.StreamReader($fs); $txt = $sr.ReadToEnd(); $sr.Close() } catch {}
  if (($txt -replace "`0", '') -match 'DXFDONE"') { Start-Sleep 15; if (-not $p.HasExited) { $p.Kill(); Say '  (core console stopped after the DXF was written)' }; break }
  if (((Get-Date) - $t0).TotalMinutes -gt 15) { $p.Kill(); throw "DXF export timed out - see $scrPath.log" } }
if (-not (Test-Path $dxf) -or ((Get-Content $dxf -Tail 1) -ne 'EOF')) { throw 'DXF export failed or incomplete' }

# ---- 1b. EXPORTTOAUTOCAD failed: read nested ACA walls back from a colour-coded plot (150TH B3, 2026-10-20) ----
$extraWalls = ''
if (-not (Test-Path $plain)) {
  $a4 = $area.Split(',')
  $wpdf = (Join-Path $O 'aca-walls.pdf').Replace('\', '/')
  $wcopy = Join-Path $O 'aca-walls.dwg'; Copy-Item $dwg $wcopy -Force
  $scrPath = Join-Path $O 'step-acawalls.scr'
  $lsp = @"
(setvar "FILEDIA" 0) (setvar "CMDECHO" 0) (setvar "BACKGROUNDPLOT" 0) (setvar "TILEMODE" 1)
(setq wl nil b (tblnext "BLOCK" T))
(while b (setq e (cdr (assoc -2 b)))
  (while e (setq ed (entget e))
    (if (and (= (cdr (assoc 0 ed)) "AEC_WALL") (not (member (cdr (assoc 8 ed)) wl))) (setq wl (cons (cdr (assoc 8 ed)) wl)))
    (setq e (entnext e)))
  (setq b (tblnext "BLOCK")))
(if (setq ss (ssget "_X" '((0 . "AEC_WALL")))) (progn (setq i 0) (repeat (sslength ss) (setq ed (entget (ssname ss i)) i (1+ i))
  (if (not (member (cdr (assoc 8 ed)) wl)) (setq wl (cons (cdr (assoc 8 ed)) wl))))))
(princ (strcat "\nACAWALLS: layers " (vl-princ-to-string wl)))
(setq l (tblnext "LAYER" T))
(while l (setq ed (entget (tblobjname "LAYER" (cdr (assoc 2 l)))) col (if (member (cdr (assoc 2 l)) wl) 6 8))
  (setq ed (subst (cons 62 (if (minusp (cdr (assoc 62 ed))) (- col) col)) (assoc 62 ed) ed))
  (if (assoc 420 ed) (setq ed (vl-remove (assoc 420 ed) ed)))
  (entmod ed) (setq l (tblnext "LAYER")))
(command "_.-PLOT" "Y" "Model" "DWG To PDF.pc3" "ISO full bleed A0 (1189.00 x 841.00 MM)" "M" "L" "N" "W" "$($a4[0]),$($a4[1])" "$($a4[2]),$($a4[3])" "F" "C" "Y" "." "N" "A" "$wpdf" "N" "Y")
(princ "\nPLOTDONE")
"@
  [IO.File]::WriteAllText($scrPath, $lsp + "`r`n_.QUIT`r`n_Y`r`n")
  $p = Start-Process -FilePath $acc -ArgumentList @('/i', "`"$wcopy`"", '/s', "`"$scrPath`"", '/l', 'en-US') -NoNewWindow -PassThru -RedirectStandardOutput "$scrPath.log"
  $t0 = Get-Date
  while (-not $p.HasExited) {
    Start-Sleep 3
    $txt = ''; try { $fs = [IO.File]::Open("$scrPath.log", 'Open', 'Read', 'ReadWrite'); $sr = New-Object IO.StreamReader($fs); $txt = $sr.ReadToEnd(); $sr.Close() } catch {}
    if (($txt -replace "`0", '') -match 'PLOTDONE"') { Start-Sleep 10; if (-not $p.HasExited) { $p.Kill() }; break }
    if (((Get-Date) - $t0).TotalMinutes -gt 15) { $p.Kill(); break } }
  $txt = ([IO.File]::ReadAllText("$scrPath.log")) -replace "`0", ''
  if ($txt -match 'ACAWALLS: layers \(([^)]*)\)') { Say "  ACA wall layers: $($Matches[1])" } elseif ($txt -match 'ACAWALLS: layers nil') { Say '  no ACA walls in the drawing' }
  if ((Test-Path $wpdf) -and $txt -notmatch 'ACAWALLS: layers nil') {
    $extraWalls = Join-Path $O 'aca-walls.csv'
    $ErrorActionPreference = 'Continue'
    $o2 = & $py "$T\aca-walls-from-pdf.py" $wpdf $area $extraWalls $dxf 2>&1 | ForEach-Object { "$_" }
    $ErrorActionPreference = 'Stop'
    foreach ($l in $o2) { if ($l -match '^ACAPDF') { Say "  $l" } }
    if (-not (Test-Path $extraWalls)) { $extraWalls = ''; Say '  CHECK: ACA walls could not be read from the plot - rooms/walls may be missing' } } }

# ---- 2. decide the marks ----
# "--area=..." form: the area may start with "-", which argparse would read as an option
$args2 = @("$T\analyse.py", '--dxf', $dxf, "--area=$area", '--level', $label, '--out', $O, '--columns', $columns,
           "--walls=$walls", '--scale', "$scale")
if ($blockers) { $args2 += @('--blockers', $blockers) }
if ($grid) { $args2 += @('--grid', $grid) }
if ($force) { $args2 += @("--force=$force") }
if ($zones) { $args2 += @('--zones', $zones) }
if ($reference) { $args2 += @('--reference', $reference) }
if ($extraWalls) { $args2 += @('--extra-walls', $extraWalls) }
$ErrorActionPreference = 'Continue'   # python writes harmless ezdxf warnings to stderr
$out = & $py @args2 2>&1 | ForEach-Object { "$_" }
$ErrorActionPreference = 'Stop'
foreach ($l in $out) { if ($l -match '^(ANALYSE|COMPARE)') { Say "  $l" } }
if (-not (Test-Path "$O\marks.csv")) { $out | Select-Object -Last 15 | ForEach-Object { Say "  $_" }; throw 'analyse.py failed' }
$summary = (Get-Content "$O\analysis.json" -Raw | ConvertFrom-Json).summary
$bx = $summary.base[0]; $by = $summary.base[1]

# ---- 3. place into a copy + check PDF ----
$final = Join-Path $O "$name - son cot.dwg"; Copy-Item $dwg $final -Force
$pdf = (Join-Path $O "$name - son cot ham $level.pdf").Replace('\', '/')
$a = $area.Split(',')
$scr = @"
(setvar "FILEDIA" 0)
(load "$TL/place-column-paint.lsp")
(setq *CP-CSV* "$($O.Replace('\','/'))/marks.csv" *CP-BASE* '($bx $by) *CP-GROUP* "son cot ham $level" *CP-LIB* "$B" *CP-SCALE* $($scale / 200.0) *CP-LAYER* "$layer")
CPPLACE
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
$($a[0]),$($a[1])
$($a[2]),$($a[3])
F
C
Y
InA1 - HGC.ctb
Y
A
"$pdf"
N
Y
_.QUIT
_Y
"@
RunScr $final $scr '^(CPPLACE:|.*[Ee]rror)'

# ---- 4. report ----
$rep = @("# Column paint - $name - son cot ham $level", '', "Date: $(Get-Date -Format 'yyyy-MM-dd HH:mm')", '',
         "- Output DWG: ``$final`` (block ``son cot ham $level`` on ``$layer``, base point $bx,$by)",
         "- Check PDF: ``$pdf``", "- Check picture: ``$O\check.png``", '', '## Run log', '') + ($log | ForEach-Object { "    $_" })
$rep += @('', '## Open items', '- Numbering order is a suggestion (snake by grid rows per zone): `Cần xác nhận lại` with the user.',
          '- Cores / lift lobbies (G1, LOBBY) and corner guards are not placed yet.')
[IO.File]::WriteAllLines("$O\report.md", $rep, (New-Object Text.UTF8Encoding($true)))
Say "Done: $final"
