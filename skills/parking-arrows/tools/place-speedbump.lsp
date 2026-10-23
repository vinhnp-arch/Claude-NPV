;;; place-speedbump.lsp - SPEEDBUMP: speed bumps (go giam toc) before every pedestrian crossing.
;;; Modifies drawing: YES (adds "go giam toc" inserts only; never erases or changes existing objects). One UNDO step.
;;; Needs export-crosswalks.lsp loaded first (crosswalks = arrays of "crosswalk bar", made by CROSSWALK).
;;; Rule (user 2026-10-16: "on either side to stop the upcoming traffic"; distances measured from sample CT2-3,
;;;   block "Vi tri go giam toc"):
;;;   - one bump per lane, on the side that lane's traffic COMES FROM (keep right: Vietnam drives on the right);
;;;   - bump edge 2500 from the crossing centre line = 2000 clear of the crossing bars (sample: 2500 and 2670);
;;;   - bump centred on the lane centre (a quarter of the span in from each boundary).
;;; Block "go giam toc": the user's corrected block (2026-10-16), local x 0..1600 (across the lane), local y 0..390 (depth).
;;;   Loaded from tools/speedbump-block-v2.dwg if the drawing doesn't have it (speedbump-block.dwg = old sample size).
;;; Table mode groups all bumps into ONE block *SB-GROUP* (e.g. "go giam toc ham 2", user 2026-10-16), inserted at
;;;   *SB-BASE* (grid X1/Y1, like the arrow group), so the user can correct them in one place.
;;; Two modes: (a) interactive / simple: rule 1 only, for every crosswalk array (needs export-crosswalks.lsp);
;;;   (b) table: (setq *SB-CSV* "C:/.../bumps.csv") from place-bumps.ps1, which also applies the TURN rule
;;;   (never in a turn; before the turn, 4000 clear) - used by run-basement.ps1.
;;; Settings: *SB-LAYER* (default A-Symbol, Can xac nhan lai), *SB-LIB* (library DWG), *SB-SETBACK* (2500).
;;; Re-running is safe: a bump already within 300 mm of a target is not placed again.
(setq *SB-BLOCK* "go giam toc" *SB-MID* 800.0 *SB-DEPTH* 390.0 *SB-LEN* 1600.0)   ; user's corrected size 1600 x 390 (2026-10-16)
(if (not *SB-SETBACK*) (setq *SB-SETBACK* 2500.0))

(defun _sb-unit (v / l) (setq l (distance '(0 0) v)) (list (/ (car v) l) (/ (cadr v) l)))
(defun _sb-add (a b k) (list (+ (car a) (* k (car b))) (+ (cadr a) (* k (cadr b)))))
(defun _sb-dot (a b) (+ (* (car a) (car b)) (* (cadr a) (cadr b))))

(defun _sb-exists (pt / ss i hit)            ; a "go giam toc" insert already placed near pt (insertion point)?
  (if (setq ss (ssget "_X" (list '(0 . "INSERT") (cons 2 *SB-BLOCK*) '(410 . "Model"))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (if (< (distance (cdr (assoc 10 (entget (ssname ss i)))) (list (car pt) (cadr pt) 0.0)) 300.0) (setq hit T))
        (setq i (1+ i)))))
  hit)

;; MEASUREMENT 1 while loading, so imperial-flagged drawings don't shrink the block 25.4x (2026-10-21)
(defun _sb-loadlib (lib / ms)
  (if (and lib (findfile lib))
    (progn (setq ms (getvar "MEASUREMENT")) (setvar "MEASUREMENT" 1)
      (command "_.-INSERT" (strcat *SB-BLOCK* "=" lib) "_non" "0,0" "1" "1" "0")
      (setvar "MEASUREMENT" ms) (entdel (entlast)) T)))

;; place the bump for the lane whose centre is c, next to boundary end "side" (p or q) of a crossing with
;; direction u (p -> q). Returns T if placed.
(defun _sb-lane (c side mid u lay / d t1 v lx ins rot)
  (setq d (list (- (cadr u)) (car u)))                       ; driving axis
  ;; keep right: travel t has the lane's boundary on its RIGHT; right(t) = (t.y, -t.x)
  (setq t1 (if (> (_sb-dot (list (cadr d) (- (car d))) (list (- (car side) (car mid)) (- (cadr side) (cadr mid)))) 0) d (list (- (car d)) (- (cadr d)))))
  (setq v   (list (- (car t1)) (- (cadr t1)))                ; upstream = away from the crossing, against travel
        lx  (list (cadr v) (- (car v)))                      ; block local x (across the lane); local y = v (depth)
        ins (_sb-add (_sb-add c v *SB-SETBACK*) lx (- *SB-MID*))
        rot (angle '(0 0) lx))
  (if (_sb-exists ins)
    (progn (princ "\nSPEEDBUMP: already there, skipped.") nil)
    (progn
      (entmake (list '(0 . "INSERT") (cons 2 *SB-BLOCK*) (cons 8 lay) (list 10 (car ins) (cadr ins) 0.0)
                     (cons 50 rot) '(41 . 1.0) '(42 . 1.0) '(43 . 1.0)))
      T)))

(defun _sb-split (s / i out)
  (while (setq i (vl-string-search "," s)) (setq out (cons (substr s 1 i) out) s (substr s (+ i 2))))
  (reverse (cons s out)))

(defun c:SPEEDBUMP ( / lay cws p q L u mid k n f row ins base)
  (if (= (getvar "TILEMODE") 0) (setvar "TILEMODE" 1))
  (setq lay (if *SB-LAYER* *SB-LAYER* "A-Symbol") k 0 n 0)
  (if (not (tblsearch "LAYER" lay))
    (entmake (list '(0 . "LAYER") '(100 . "AcDbSymbolTableRecord") '(100 . "AcDbLayerTableRecord")
                   (cons 2 lay) '(70 . 0) '(62 . 3) '(6 . "Continuous"))))
  (command "_.UNDO" "_Begin")
  (if (not (tblsearch "BLOCK" *SB-BLOCK*))
    (progn
      (if (and (not *SB-LIB*) (findfile "E:/AI/.claude/skills/parking-arrows/tools/speedbump-block-v2.dwg"))
        (setq *SB-LIB* "E:/AI/.claude/skills/parking-arrows/tools/speedbump-block-v2.dwg"))
      (if (not *SB-LIB*) (setq *SB-LIB* (getfiled "Speed bump block missing - pick speedbump-block-v2.dwg" "" "dwg" 0)))
      (_sb-loadlib *SB-LIB*)))
  (cond
   ((not (tblsearch "BLOCK" *SB-BLOCK*)) (princ "\nSPEEDBUMP: block \"go giam toc\" not found, nothing placed."))
   ;; table mode (run-basement / place-bumps.ps1, with the turn rule): x,y,rot,why = insertion point + rotation in degrees
   ((and *SB-CSV* *SB-GROUP* (tblsearch "BLOCK" *SB-GROUP*))
    (princ (strcat "\nSPEEDBUMP: block \"" *SB-GROUP* "\" already exists - nothing placed (not overwritten).")))
   (*SB-CSV*
    (setq base (if *SB-BASE* *SB-BASE* '(0.0 0.0)))
    ;; group block: bumps stored relative to the base point
    (if *SB-GROUP* (entmake (list '(0 . "BLOCK") (cons 2 *SB-GROUP*) '(70 . 0) '(10 0.0 0.0 0.0))))
    (setq f (open *SB-CSV* "r")) (read-line f)
    (while (setq row (read-line f))
      (setq row (_sb-split (vl-string-translate "\"" " " row)))
      (if (>= (length row) 3)
        (progn (setq ins (list (atof (car row)) (atof (cadr row))) n (1+ n))
          (if (or *SB-GROUP* (not (_sb-exists ins)))
            (progn (entmake (list '(0 . "INSERT") (cons 2 *SB-BLOCK*) (cons 8 lay)
                                  (if *SB-GROUP* (list 10 (- (car ins) (car base)) (- (cadr ins) (cadr base)) 0.0) (list 10 (car ins) (cadr ins) 0.0))
                                  (cons 50 (* (atof (caddr row)) (/ pi 180.0))) '(41 . 1.0) '(42 . 1.0) '(43 . 1.0)))
                   (setq k (1+ k)))))))
    (close f)
    (if *SB-GROUP*
      (progn (entmake '((0 . "ENDBLK")))
        (entmake (list '(0 . "INSERT") (cons 2 *SB-GROUP*) (cons 8 lay) (list 10 (car base) (cadr base) 0.0)
                       '(50 . 0.0) '(41 . 1.0) '(42 . 1.0) '(43 . 1.0)))
        (princ (strcat "\nSPEEDBUMP: grouped in block \"" *SB-GROUP* "\".")))))
   (T
    (if (not _cwx-arrays) (progn (alert "Load export-crosswalks.lsp first (APPLOAD).") (exit)))
    (foreach cw (setq cws (_cwx-arrays))
      (setq p (car cw) q (cadr cw) L (distance p q) u (_sb-unit (list (- (car q) (car p)) (- (cadr q) (cadr p))))
            mid (_sb-add p u (/ L 2.0)) n (1+ n))
      (if (< (/ L 2.0) *SB-LEN*)
        (princ (strcat "\nSPEEDBUMP: CHECK crossing at " (rtos (car mid) 2 0) "," (rtos (cadr mid) 2 0)
                       ": lane " (rtos (/ L 2.0) 2 0) " mm is narrower than the bump (" (rtos *SB-LEN* 2 0) ").")))
      (if (_sb-lane (_sb-add p u (/ L 4.0)) p mid u lay) (setq k (1+ k)))
      (if (_sb-lane (_sb-add p u (* 0.75 L)) q mid u lay) (setq k (1+ k))))))
  (command "_.UNDO" "_End")
  (princ (strcat "\nSPEEDBUMP: " (itoa k) " bump(s) placed (" (itoa n) (if *SB-CSV* " in the table" " crossing(s)") "), on " lay "."))
  (princ))
(princ "\nSPEEDBUMP loaded (needs export-crosswalks.lsp).")
(princ)
