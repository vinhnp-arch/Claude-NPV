# run-autodim.ps1 - AutoDim (ceiling fixtures, v2): chain dimensions wall -> every fixture row -> wall (main) plus
# secondary chains anchored to one wall, placed into a COPY of the user's DWG. The user's DWG is never modified.
#
# Output in -outDir: "<name> - autodim.dwg", one PDF per layout that got dims, check.png, dims.csv, errors.csv,
# chains.json, report.md
#
# Where the dims go (-space, default auto = user rule 2026-11-18):
#   on the LAYOUT(S) showing the plan (paper space): each part of the model goes to the layout whose main viewport
#   shows it, style = the drawing's own dim style on the layouts, else "A layout 1-<viewport scale>" (created from
#   the office "A 1-<scale>" with DIMSCALE 1 / DIMLFAC <scale> when missing); layer = the drawing's own, else A-Dimension;
#   1 mm text (override on the tool's dims only). Model space only when the drawing has no layout viewport.
# Drawing errors (fixtures misaligned by 5-100 mm) are circled on the layout, layer A-Symbol, and listed in errors.csv.
# Example:
#   run-autodim.ps1 -dwg "C:\Users\vinhn\Desktop\for AI\basse\CT2-Mat bang tran TMDV new.dwg" -outDir "<scratchpad>\run1"
param([Parameter(Mandatory)][string]$dwg, [Parameter(Mandatory)][string]$outDir,
      [string]$layout = '', [ValidateSet('auto', 'model', 'paper')][string]$space = 'auto',
      # empty = use the analyser's defaults (see analyse_ceiling.py --help); give a value only to override them
      [string]$fixtures = '', [string]$fixtureBlocks = '', [string]$rooms = '', [string]$edges = '',
      [string]$style = '', [string]$layer = '', [int]$scale = 0, [string]$area = '',
      [double]$textHeight = 1,       # printed dim text height in mm (user default 2026-11-18: 1); 0 = the dim style's own
      [switch]$ignoreExisting,       # dimension every room even if it already has dims (training / comparing)
      [switch]$allowNoWalls,         # go on when no wall face is found (default: stop - the plan xref is probably not loaded)
      [string]$testLayer = '')       # training only: put the tool's dims on this layer (red) next to the hand dims
$ErrorActionPreference = 'Stop'
$T = $PSScriptRoot; $TL = $T.Replace('\', '/')
if (-not (Test-Path -LiteralPath $dwg)) { throw "DWG not found: $dwg" }
if ($dwg -like 'A:\*') { throw 'Drive A:\ is off-limits (user rule).' }
New-Item -ItemType Directory -Force $outDir | Out-Null
$O = (Resolve-Path $outDir).Path; $OL = $O.Replace('\', '/')
if ((Test-Path "$O\dims.csv") -or (Test-Path "$O\work.dwg")) { throw "outDir already used - give each run its own -outDir: $O" }
$name = [IO.Path]::GetFileNameWithoutExtension($dwg)
$acc = 'C:\Program Files\Autodesk\AutoCAD 2027\accoreconsole.exe'
if (-not (Test-Path $acc)) { $acc = Get-ChildItem 'C:\Program Files\Autodesk' -Recurse -Filter accoreconsole.exe -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName }
if (-not $acc) { throw 'accoreconsole.exe not found' }
$py = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
$log = New-Object System.Collections.ArrayList
function Say($m) { Write-Host $m; [void]$log.Add($m) }

# Run one core-console step. The console sometimes hangs on QUIT, so each script prints a done marker;
# once it shows up in the log we give it a few seconds and stop the process ourselves.
function RunScr([string]$dwgPath, [string]$body, [string]$tag, [string]$pattern = '') {
  $scrPath = Join-Path $O "step-$tag.scr"
  [IO.File]::WriteAllText($scrPath, ($body.TrimEnd() + "`r`n(princ `"\n$($tag.ToUpper())DONE`")`r`n_.QUIT`r`n_Y`r`n"))   # final newline
  $logPath = "$scrPath.log"
  $p = Start-Process -FilePath $acc -ArgumentList @('/i', "`"$dwgPath`"", '/s', "`"$scrPath`"", '/l', 'en-US') -NoNewWindow -PassThru -RedirectStandardOutput $logPath
  $t0 = Get-Date; $done = "$($tag.ToUpper())DONE`""
  while (-not $p.HasExited) {
    Start-Sleep 3
    $txt = ''; try { $fs = [IO.File]::Open($logPath, 'Open', 'Read', 'ReadWrite'); $sr = New-Object IO.StreamReader($fs); $txt = $sr.ReadToEnd(); $sr.Close() } catch {}
    if (($txt -replace "`0", '') -match [regex]::Escape($done)) { Start-Sleep 8; if (-not $p.HasExited) { $p.Kill() }; break }
    if (((Get-Date) - $t0).TotalMinutes -gt 15) { $p.Kill(); throw "AutoCAD step '$tag' timed out (15 min) - see $logPath" } }
  $txt = ([IO.File]::ReadAllText($logPath)) -replace "`0", ''
  if ($pattern) { foreach ($l in ($txt -split "`r?`n")) { if ($l -match $pattern -and $l -notmatch '^Command:') { Say ('  ' + $l.Trim()) } } }
  return $txt }

Say "== AutoDim ceiling - $name =="
# ---- 1. work copy -> plain AutoCAD (ACA walls are not written to DXF) -> model-space DXF ----
$work = Join-Path $O 'work.dwg'; Copy-Item -LiteralPath $dwg $work -Force
$plain = "$OL/work-plain.dwg"
[void](RunScr $work "(setvar `"FILEDIA`" 0)`r`n(command `"_.-EXPORTTOAUTOCAD`" `"`" `"$plain`")" 'exp')
$src = if (Test-Path $plain) { $plain } else { Say '  EXPORTTOAUTOCAD wrote no file - using the copy as is'; $work }
$dxf = "$OL/work.dxf"
[void](RunScr $src "(setvar `"FILEDIA`" 0)`r`n(setvar `"TILEMODE`" 1)`r`n(command `"_.DXFOUT`" `"$dxf`" `"_O`" (ssget `"_X`" '((410 . `"Model`"))) `"`" `"_V`" `"2018`" `"16`")" 'dxf')
if (-not (Test-Path $dxf) -or ((Get-Content $dxf -Tail 1) -ne 'EOF')) { throw 'DXF export failed or incomplete' }

# ---- 2. read the layouts: biggest viewport per layout, and the dimensions already on each layout (read-only) ----
$dump = "$OL/layout.txt"
$probe = @"
(setvar "CMDECHO" 0)
(defun _p (p) (if p (strcat (rtos (car p) 2 4) "," (rtos (cadr p) 2 4)) ""))
(defun _r (v) (if v (rtos v 2 6) ""))
(setq f (open "$dump" "w"))
(if (setq ss (ssget "_X" '((-4 . "<OR") (0 . "VIEWPORT") (0 . "DIMENSION") (-4 . "OR>"))))
  (progn (setq i 0)
    (repeat (sslength ss)
      (setq d (entget (ssname ss i)) i (1+ i))
      (if (= (cdr (assoc 0 d)) "VIEWPORT")
        (if (/= (cdr (assoc 69 d)) 1)
          (write-line (strcat "VP|" (cdr (assoc 410 d)) "|" (_p (cdr (assoc 10 d))) "|" (_r (cdr (assoc 40 d))) "|" (_r (cdr (assoc 41 d))) "|" (_p (cdr (assoc 12 d))) "|" (_r (cdr (assoc 45 d))) "|" (_r (cdr (assoc 51 d)))) f))
        (write-line (strcat "DIM|" (_p (cdr (assoc 13 d))) "|" (_p (cdr (assoc 14 d))) "|" (_p (cdr (assoc 10 d))) "|" (_r (cdr (assoc 42 d))) "||" (_r (cdr (assoc 50 d))) "|" (cdr (assoc 3 d)) "|" (itoa (cdr (assoc 70 d))) "|" (cdr (assoc 8 d)) "|" (cdr (assoc 410 d)) "|" (cdr (assoc 5 d))) f)))))
(close f)
"@
[void](RunScr $work $probe 'probe')
$lines = if (Test-Path $dump) { Get-Content $dump -Encoding Default } else { @() }
$vpsAll = foreach ($l in ($lines | Where-Object { $_ -like 'VP|*' })) {
  $q = $l.Split('|'); $c = $q[2].Split(','); $v = $q[5].Split(',')
  [pscustomobject]@{ layout = $q[1]; pcx = [double]$c[0]; pcy = [double]$c[1]; w = [double]$q[3]; h = [double]$q[4]; vcx = [double]$v[0]; vcy = [double]$v[1]; vh = [double]$q[6]; twist = [double]$q[7] } }
# skip the layout's own sheet viewport (it shows paper space itself: view centre = its centre, 1:1). Its ID is not
# always 1 on layouts that aren't current, and its size follows the zoom the layout was saved with (CT2 / CT3
# Layout2, 2026-11-18: saved zoomed out, it became the "biggest" viewport and tầng 2 got no dims)
$vpsAll = @($vpsAll | Where-Object { -not ([math]::Abs($_.vcx - $_.pcx) -lt 0.01 -and [math]::Abs($_.vcy - $_.pcy) -lt 0.01 -and [math]::Abs($_.vh - $_.h) -lt 0.01) })
# the main plan viewport of each layout = the biggest one (or only -layout when given)
$vps = @($vpsAll | Group-Object layout | ForEach-Object { $_.Group | Sort-Object { $_.w * $_.h } -Descending | Select-Object -First 1 } |
         Where-Object { (-not $layout) -or $_.layout -eq $layout } | Where-Object { [math]::Abs($_.twist) -lt 1e-6 })
$dimsAll = foreach ($l in ($lines | Where-Object { $_ -like 'DIM|*' })) { $q = $l.Split('|'); [pscustomobject]@{ line = $l; style = $q[7]; layer = $q[9]; layout = $q[10] } }
$onLayouts = @($dimsAll | Where-Object { $_.layout -ne 'Model' })
# user rule 2026-11-18: the dims go on the layout(s) showing the plan; model space only when there is no viewport
if ($space -eq 'auto') { $space = if ($vps.Count) { 'paper' } else { 'model' } }
if ($space -eq 'paper' -and -not $vps.Count) { throw 'No layout viewport found' }
if (-not $layer) {
  $layer = if ($onLayouts.Count) { ($onLayouts | Group-Object layer | Where-Object { $_.Name -ne 'Defpoints' } | Sort-Object Count -Descending | Select-Object -First 1).Name }
           else { 'A-Dimension' } }   # user default 2026-11-18
# dim style per layout: the drawing's own (most used on the layouts) or "A layout 1-<scale>"
$styleMap = @{}; $needStyles = @{}
$vpParts = @(); $pdxf = @()
$k = 0
foreach ($v in $vps) {
  $S = $v.vh / $v.h; $Si = [int][math]::Round($S)
  $st = if ($style) { $style } elseif ($onLayouts.Count) { ($onLayouts | Group-Object style | Sort-Object Count -Descending | Select-Object -First 1).Name } else { "A layout 1-$Si" }
  $styleMap[$v.layout] = $st; if ($st -like 'A layout 1-*') { $needStyles[$st] = $Si }
  $vpParts += ('{0}|{1},{2},{3},{4},{5},{6},{7}' -f $v.layout, $v.pcx, $v.pcy, $v.vcx, $v.vcy, $S, $v.w, $v.h)
  $k++; $pdxf += [pscustomobject]@{ layout = $v.layout; path = "$OL/paper-$k.dxf" }
  Say ("  layout '{0}': viewport 1:{1:N0} -> style '{2}'" -f $v.layout, $S, $st) }
if (-not $scale) { $scale = if ($vps.Count) { [int][math]::Round($vps[0].vh / $vps[0].h) } else { 100 } }
if ($space -eq 'model') { $styleMap = @{}; if (-not $style) { $style = "A 1-$scale" } }
Say "  dims go to: $space space, layer '$layer' ($($onLayouts.Count) dims already on the layouts)"
$existing = "$O\existing.txt"
[IO.File]::WriteAllLines($existing, [string[]]@($onLayouts | ForEach-Object { $_.line }))

# ---- 2b. paper space of each layout (ceiling tags, labels): obstacles for the dims ----
if ($space -eq 'paper') {
  $body = "(setvar `"FILEDIA`" 0)`r`n(setvar `"CMDECHO`" 0)"
  foreach ($p in $pdxf) {
    $body += "`r`n(setvar `"CTAB`" `"$($p.layout)`")`r`n(command `"_.PSPACE`")" +
             "`r`n(if (setq ss (ssget `"_X`" '((410 . `"$($p.layout)`") (-4 . `"<NOT`") (0 . `"VIEWPORT`") (-4 . `"NOT>`"))))" +
             " (command `"_.DXFOUT`" `"$($p.path)`" `"_O`" ss `"`" `"_V`" `"2018`" `"16`"))" }
  [void](RunScr $src $body 'paper') }

# ---- 3. decide the chains (read-only) ----
$args2 = @("$T\analyse_ceiling.py", '--dxf', $dxf, '--out', $O)
if ($fixtures) { $args2 += "--fixtures=$fixtures" }
if ($fixtureBlocks) { $args2 += "--fixture-blocks=$fixtureBlocks" }
if ($rooms) { $args2 += "--rooms=$rooms" }
if ($edges) { $args2 += "--edges=$edges" }
if ($space -eq 'paper') {
  $args2 += @("--vps=$($vpParts -join ';')", "--existing=$existing")
  $ld = @($pdxf | Where-Object { Test-Path $_.path } | ForEach-Object { "$($_.layout)=$($_.path)" })
  if ($ld.Count) { $args2 += "--layout-dxf=$($ld -join ';')" } }
$args2 += "--scale=$scale"
if ($textHeight -gt 0) { $args2 += "--text-height=$textHeight" }
if ($ignoreExisting) { $args2 += '--ignore-existing' }
if ($allowNoWalls) { $args2 += '--allow-no-walls' }
if ($area) { $args2 += "--area=$area" }
$env:PYTHONIOENCODING = 'utf-8'
$ErrorActionPreference = 'Continue'   # python writes harmless ezdxf warnings to stderr
$out = & $py @args2 2>&1 | ForEach-Object { "$_" }
$ErrorActionPreference = 'Stop'
foreach ($l in $out) { if ($l -match '^(ANALYSE|COMPARE)') { Say "  $l" } }
if (-not (Test-Path "$O\dims.csv")) { $out | Select-Object -Last 15 | ForEach-Object { Say "  $_" }; throw 'analyse_ceiling.py failed' }
$csvRows = @(Import-Csv "$O\dims.csv")
$nrows = $csvRows.Count

# ---- 4. place into a copy + one PDF per layout that got dims ----
$final = Join-Path $O "$name - autodim.dwg"; Copy-Item -LiteralPath $dwg $final -Force
$useLayer = if ($testLayer) { $testLayer } else { $layer }
$pdfs = @()
if ($nrows -gt 0) {
  # styles: office "A 1-<s>" via OFFICE-DIMSTYLES (only adds missing ones); "A layout 1-<s>" made from it when missing:
  # same settings, DIMSCALE 1 (paper space) and DIMLFAC <s> so it measures real mm through a 1:<s> viewport
  $dsl = (Resolve-Path (Join-Path $T '..\..\04_dimstyles\create-dimstyles.lsp')).Path.Replace('\', '/')
  $ensure = ''
  if ($space -eq 'model') {
    $ensure = "(if (and (not (tblsearch `"DIMSTYLE`" `"$style`")) (wcmatch `"$style`" `"A 1-*`")) (progn (load `"$dsl`") (c:OFFICE-DIMSTYLES) (princ `"\nADPLACE: office dim styles added`")))`r`n" }
  foreach ($st in $needStyles.Keys) {
    $s = $needStyles[$st]
    $ensure += "(if (not (tblsearch `"DIMSTYLE`" `"$st`")) (progn" +
               " (if (not (tblsearch `"DIMSTYLE`" `"A 1-$s`")) (progn (load `"$dsl`") (c:OFFICE-DIMSTYLES)))" +
               " (setq _cur (getvar `"DIMSTYLE`"))" +
               " (if (tblsearch `"DIMSTYLE`" `"A 1-$s`") (command `"_.-DIMSTYLE`" `"_R`" `"A 1-$s`"))" +
               " (setvar `"DIMSCALE`" 1.0) (setvar `"DIMLFAC`" $s.0)" +
               " (command `"_.-DIMSTYLE`" `"_S`" `"$st`")" +
               " (if (tblsearch `"DIMSTYLE`" _cur) (command `"_.-DIMSTYLE`" `"_R`" _cur))" +
               " (princ `"\nADPLACE: dim style $st created (from A 1-$s, DIMSCALE 1, DIMLFAC $s)`")))`r`n" }
  $map = ($styleMap.Keys | ForEach-Object { "(`"$_`" . `"$($styleMap[$_])`")" }) -join ' '
  $plotLayouts = @($csvRows | ForEach-Object { $_.layout } | Where-Object { $_ -and $_ -ne 'Model' } | Sort-Object -Unique)
  if (-not $plotLayouts.Count -and $space -eq 'model') { $plotLayouts = @($vps | ForEach-Object { $_.layout }) }
  $plot = "(setvar `"BACKGROUNDPLOT`" 0)"
  foreach ($pl in $plotLayouts) {
    $pf = "$OL/$name - autodim - $pl.pdf"; $pdfs += $pf
    $plot += "`r`n(command `"_.-PLOT`" `"N`" `"$pl`" `"`" `"DWG To PDF.pc3`" `"$pf`" `"N`" `"Y`")" }
  $defLayout = if ($space -eq 'paper') { $vps[0].layout } else { 'Model' }
  $defStyle = if ($style) { $style } elseif ($styleMap.Count) { $styleMap[$defLayout] } else { "A 1-$scale" }
  $scr = @"
(setvar "FILEDIA" 0)
$ensure(load "$TL/place-dims.lsp")
(setq *AD-CSV* "$OL/dims.csv" *AD-LAYOUT* "$defLayout" *AD-STYLE* "$defStyle" *AD-STYLEMAP* '($map) *AD-LAYER* "$useLayer" *AD-COLOR* $(if ($testLayer) { 1 } else { 8 }) *AD-DIMTXT* $(if ($textHeight -gt 0) { $textHeight } else { 'nil' }) *AD-ERRLAYER* "A-Symbol")
ADPLACE
_.QSAVE
$plot
"@
  [void](RunScr $final $scr 'place' '^(ADPLACE:|.*[Ee]rror)') }
else { Say '  nothing to place (every room already dimensioned?)' }

# ---- 5. report ----
$nErr = @($csvRows | Where-Object { $_.op -eq 'circle' }).Count
$rep = @("# AutoDim ceiling - $name", '', "Date: $(Get-Date -Format 'yyyy-MM-dd HH:mm')", '',
         "- Output DWG (copy): ``$final``") + ($pdfs | ForEach-Object { "- Layout PDF: ``$_``" }) +
       @("- Check picture: ``$O\check.png``",
         "- Dims: $space space, layer ``$useLayer``, styles: $(($styleMap.GetEnumerator() | ForEach-Object { "$($_.Key) = $($_.Value)" }) -join ', ')",
         "- Drawing errors circled (layer A-Symbol): $nErr - list in ``$O\errors.csv``", '',
         '## Run log', '') + ($log | ForEach-Object { "    $_" })
$rep += @('', '## Open items', '- Rotated or curved fixture layouts are not dimensioned.',
          '- Lines that could not avoid a stair / tag are listed as CHECK in the run log.')
[IO.File]::WriteAllLines("$O\report.md", $rep, (New-Object Text.UTF8Encoding($true)))
Say "Done: $final"
