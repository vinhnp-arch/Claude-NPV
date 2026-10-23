# prep.ps1 <dwg> <outDir> : copy, list viewports, EXPORTTOAUTOCAD, model-only DXF (inventory before a run)
param([string]$dwg, [string]$out)
$acc = 'C:\Program Files\Autodesk\AutoCAD 2027\accoreconsole.exe'
New-Item -ItemType Directory -Force $out | Out-Null
Copy-Item $dwg "$out\src.dwg" -Force
function Run($in, $scr, $name, $donePat) {
  [IO.File]::WriteAllText("$out\$name.scr", $scr)
  $p = Start-Process -FilePath $acc -ArgumentList @('/i', "`"$in`"", '/s', "`"$out\$name.scr`"", '/l', 'en-US') -NoNewWindow -PassThru -RedirectStandardOutput "$out\$name.log"
  $t0 = Get-Date
  while (-not $p.HasExited) {
    Start-Sleep 3
    $t = ''; try { $fs = [IO.File]::Open("$out\$name.log", 'Open', 'Read', 'ReadWrite'); $sr = New-Object IO.StreamReader($fs); $t = $sr.ReadToEnd(); $sr.Close() } catch {}
    if ($donePat -and (($t -replace "`0", '') -match $donePat)) { Start-Sleep 10; if (-not $p.HasExited) { $p.Kill() }; break }
    if (((Get-Date) - $t0).TotalMinutes -gt 10) { $p.Kill(); "TIMEOUT $name"; break } } }
$vp = @'
(setvar "CMDECHO" 0)
(princ (strcat "\nLAYOUTS: " (vl-princ-to-string (layoutlist))))
(if (setq ss (ssget "_X" '((0 . "VIEWPORT"))))
  (progn (setq i 0) (repeat (sslength ss) (setq ed (entget (ssname ss i)) i (1+ i))
    (if (> (cdr (assoc 45 ed)) 20000)
      (princ (strcat "\nVP: " (cdr (assoc 410 ed)) " viewctr " (vl-princ-to-string (cdr (assoc 12 ed))) " viewh " (rtos (cdr (assoc 45 ed)) 2 0)
                     " paper " (rtos (cdr (assoc 40 ed)) 2 1) "x" (rtos (cdr (assoc 41 ed)) 2 1)))))))
(princ "\nVPDONE")
(princ)
'@
Run "$out\src.dwg" ($vp + "`r`n_.QUIT`r`n_Y`r`n") 'vp' 'VPDONE"'
(([IO.File]::ReadAllText("$out\vp.log")) -replace "`0", '') -split "`r?`n" | Select-String '^(LAYOUTS|VP):' | ForEach-Object { $_.Line }
$plain = "$out/plain.dwg".Replace('\', '/')
Run "$out\src.dwg" "(setvar `"FILEDIA`" 0)`r`n(command `"_.-EXPORTTOAUTOCAD`" `"`" `"$plain`")`r`n(princ `"\nEXPDONE`")`r`n_.QUIT`r`n_Y`r`n" 'exp' 'EXPDONE"'
$src = if (Test-Path $plain) { $plain } else { "$out\src.dwg" }
$dxf = "$out/model.dxf".Replace('\', '/')
Run $src "(setvar `"FILEDIA`" 0)`r`n(setvar `"TILEMODE`" 1)`r`n(command `"_.DXFOUT`" `"$dxf`" `"_O`" (ssget `"_X`" '((410 . `"Model`"))) `"`" `"_V`" `"2018`" `"16`")`r`n(princ `"\nDXFDONE`")`r`n_.QUIT`r`n_Y`r`n" 'dxf' 'DXFDONE"'
"plain: $(Test-Path $plain)  dxf end: $(Get-Content "$out\model.dxf" -Tail 1)"
