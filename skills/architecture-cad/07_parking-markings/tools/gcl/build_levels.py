"""build.scr for 254HQV: insert GCL mirrors per level from marks_all.csv, one container block per level (M6/M9)."""
import csv
S = "__WORK__"   # replace with the scratchpad work folder (forward slashes); copy mirror_sym.dwg there
LEVEL_PREFIX = "guong cau loi b"   # one container per level (M6); single-level drawings: use build_single.py
rows = list(csv.DictReader(open("marks_all.csv", encoding="utf-8")))
L = ["_.FILEDIA 0",
     '(setq *oldos* (getvar "OSMODE") *oldly* (getvar "CLAYER")) (setvar "OSMODE" 0) (setvar "ATTREQ" 0)',
     '(if (not (tblsearch "LAYER" "A-Symbol")) (command "_.-LAYER" "_N" "A-Symbol" ""))',
     '(setvar "CLAYER" "A-Symbol")',
     '(setq blk "GCL" *log* "")',
     f'(setq src (if (tblsearch "BLOCK" blk) blk (strcat blk "={S}/mirror_sym.dwg")))',
     '(defun _m (x y r) (command "_.-INSERT" src (list x y 0.0) 0.7 0.7 r) (setq src blk ss (ssadd (entlast) ss) n (1+ n)))',
     # one container per level; never redefine an existing one (M6)
     '(defun _grp (cn) (if (tblsearch "BLOCK" cn) (setq *log* (strcat *log* " | SKIPPED " cn " (exists)")) '
     '(progn (command "_.-BLOCK" cn (list 0.0 0.0 0.0) ss "") (command "_.-INSERT" cn (list 0.0 0.0 0.0) 1 1 0) '
     '(setq *log* (strcat *log* " | " cn ": " (itoa n))))))']
for lv in sorted({int(r["level"]) for r in rows}):
    L.append("(setq ss (ssadd) n 0)")
    for r in rows:
        if int(r["level"]) == lv:
            L.append(f'(_m {float(r["x"]):.1f} {float(r["y"]):.1f} {float(r["rot"]):.1f})')
    L.append(f'(_grp "guong cau loi b{lv}")')
L.append('(princ (strcat "\\nBUILD-RESULT" *log*))')
L.append('(setvar "OSMODE" *oldos*) (setvar "CLAYER" *oldly*)')
L.append(f'_.SAVEAS 2018 "{S}/hqv/hqv_mirrors.dwg"')
L.append('(princ "\\nSAVE-FINISHED")')
L.append("_.QUIT _Y")
open("build.scr", "w", encoding="ascii", newline="\n").write("\n".join(L) + "\n")
print(len(rows), "mirrors")
