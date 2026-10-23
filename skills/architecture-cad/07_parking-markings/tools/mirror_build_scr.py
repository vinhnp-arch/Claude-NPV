"""Write build.scr: insert mirrors (block GCL) from marks.csv into the COPY ct1.dwg, group them into one block, save as ct1_mirrors.dwg.
Edit S (scratchpad folder holding mirror_sym.dwg) and the output name for each project. Script must keep LF line endings."""
import csv
S = "C:/Users/vinhn/AppData/Local/Temp/claude/E--AI/fa9ebca0-3a65-4307-9b01-8b25be6b1e02/scratchpad/ct1"
rows = list(csv.DictReader(open("marks.csv", encoding="utf-8")))
L = []
L.append("_.FILEDIA 0")
L.append('(setq *oldos* (getvar "OSMODE") *oldly* (getvar "CLAYER")) (setvar "OSMODE" 0) (setvar "ATTREQ" 0)')
# Mirror block is named GCL (user rule 2026-10-14). If the drawing lacks GCL it is defined from mirror_sym.dwg
# (the CT2-3 symbol, originally A$C74BD2207) by inserting "GCL=<path>/mirror_sym.dwg".
L.append('(setq blk "GCL" ss (ssadd) n 0)')
# layer A-Symbol must exist (office layer); create only if missing
L.append('(if (not (tblsearch "LAYER" "A-Symbol")) (command "_.-LAYER" "_N" "A-Symbol" ""))')
L.append('(setvar "CLAYER" "A-Symbol")')
# define the symbol from the exported file if this drawing doesn't have it yet (first insert uses name=file)
L.append(f'(setq src (if (tblsearch "BLOCK" blk) blk (strcat blk "={S}/mirror_sym.dwg")))')
L.append('(defun _m (x y r) (command "_.-INSERT" src (list x y 0.0) 0.7 0.7 r) (setq src blk ss (ssadd (entlast) ss) n (1+ n)))')
for r in rows:
    L.append(f'(_m {float(r["x"]):.1f} {float(r["y"]):.1f} {float(r["rot"]):.1f})')
# container block name: keep the sample name unless it already exists
L.append('(setq cn (if (tblsearch "BLOCK" "guong cau loi") "guong cau loi H2" "guong cau loi"))')
L.append('(command "_.-BLOCK" cn (list 0.0 0.0 0.0) ss "")')
L.append('(command "_.-INSERT" cn (list 0.0 0.0 0.0) 1 1 0)')
L.append('(princ (strcat "\\nMIRRORS: " (itoa n) " mirrors grouped into block [" cn "] on layer " (cdr (assoc 8 (entget (entlast))))))')
L.append('(setvar "OSMODE" *oldos*) (setvar "CLAYER" *oldly*)')
L.append(f'_.SAVEAS 2018 "{S}/ct1_mirrors.dwg"')
L.append("_.QUIT _Y")
open("build.scr", "w", encoding="ascii").write("\n".join(L) + "\n")
print(len(rows), "mirrors in script")

