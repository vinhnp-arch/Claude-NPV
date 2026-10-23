;;; place-crossing.lsp - CROSSWALK: pedestrian crossing (son ke vach cho nguoi di bo), boundary to boundary.
;;; Modifies drawing: YES (adds one associative array per crossing; never erases or changes existing objects). One UNDO step.
;;; The USER chooses the position (user 2026-10-16): pick a point on one aisle boundary, then on the other.
;;;   Use osnap Nearest for the first pick and Perpendicular for the second, so the crossing is square to the aisle.
;;;   Repeat for more crossings; Enter to finish.
;;; Headless: (setq *CW-PAIRS* '(((x1 y1) (x2 y2)) ...)) then CROSSWALK.  Optional *CW-LAYER* (default A-Paint).
;;; Look (PDF detail "SON KE VACH CHO NGUOI DI BO" + sample CT2-3 arrays):
;;;   bars 100 wide (along the crossing) x 1000 long (along the driving direction), one every 250 (100 paint / 150 gap),
;;;   first and last bar centred on the boundary lines (sample: 5000 -> 21 bars, 5500 -> 23 bars), grey colour 8.
;;;   If the span is not a multiple of 250 the bars keep the 250 step and the set is centred between the picks.
;;; TAG (user 2026-10-16): each crossing = an ASSOCIATIVE ARRAY (ARRAYRECT) of the named block "crosswalk bar".
;;;   Tools find crosswalks by that block name (export-crosswalks.lsp), e.g. for speed bumps. Never rename it.
;;;   The user can grip-edit count/spacing, move, copy or mirror the array; it stays recognisable.
(setq *CW-STEP* 250.0 *CW-BARW* 100.0 *CW-BARL* 1000.0 *CW-COLOR* 8 *CW-BLOCK* "crosswalk bar")

(defun _cw-bar-block ()
  ;; item block: one bar along local X, base at its middle; the array runs along local Y (rows) and the whole
  ;; array is turned so Y = across the aisle, X = driving direction. Layer 0 + ByBlock colour,
  ;; so the insert's layer/colour (A-Paint, 8) control the print
  (if (not (tblsearch "BLOCK" *CW-BLOCK*))
    (progn
      (entmake (list '(0 . "BLOCK") (cons 2 *CW-BLOCK*) '(70 . 0) '(10 0.0 0.0 0.0)))
      (entmake (list '(0 . "LWPOLYLINE") '(100 . "AcDbEntity") '(8 . "0") '(62 . 0)
                     '(100 . "AcDbPolyline") '(90 . 2) '(70 . 0) (cons 43 *CW-BARW*)
                     (list 10 (- (/ *CW-BARL* 2.0)) 0.0) (list 10 (/ *CW-BARL* 2.0) 0.0)))
      (entmake '((0 . "ENDBLK"))))))

(defun _cw-make (p1 p2 lay / L n off ang p0 bar arr)
  (setq p1 (list (car p1) (cadr p1) 0.0) p2 (list (car p2) (cadr p2) 0.0) L (distance p1 p2))
  (if (< L 1000.0)
    (progn (princ "\nCROSSWALK: picks less than 1 m apart, skipped.") nil)
    (progn
      (setq n   (1+ (fix (+ (/ L *CW-STEP*) 1e-6)))       ; bars that fit at the 250 step
            off (/ (- L (* (1- n) *CW-STEP*)) 2.0)        ; centre the set between the picks
            ang (angle p1 p2)
            p0  (polar p1 ang off))                       ; first bar centre
      ;; first bar, unrotated; the array is built along WCS +Y (rows) and rotated afterwards
      (entmake (list '(0 . "INSERT") (cons 2 *CW-BLOCK*) (cons 8 lay) (cons 62 *CW-COLOR*)
                     (list 10 (car p0) (cadr p0) 0.0) '(50 . 0.0) '(41 . 1.0) '(42 . 1.0) '(43 . 1.0)))
      (setq bar (entlast))
      ;; AutoCAD 2027 prompts (checked 2026-10-16): Count -> ROWS first, then columns; with 1 column, Spacing asks only
      ;; the row distance. ("_COL n 250" took 250 as the TOTAL length.)
      (command "_.ARRAYRECT" bar "" "_COU" n 1 "_S" *CW-STEP* "_X")
      (setq arr (entlast))
      (if (eq arr bar)
        (progn (princ "\nCROSSWALK: ARRAYRECT failed, single bar left in place.") nil)
        (progn
          ;; rows run along +Y (90 deg); turn them onto the crossing direction
          (if (not (equal ang (/ pi 2.0) 1e-9)) (command "_.ROTATE" arr "" "_non" p0 (* (- ang (/ pi 2.0)) (/ 180.0 pi))))
          (princ (strcat "\nCROSSWALK: " (itoa n) " bars, span " (rtos L 2 0) " mm, from "
                         (rtos (car p1) 2 0) "," (rtos (cadr p1) 2 0) " to " (rtos (car p2) 2 0) "," (rtos (cadr p2) 2 0)))
          n)))))

(defun c:CROSSWALK ( / lay p1 p2 k old wu)
  (if (= (getvar "TILEMODE") 0) (setvar "TILEMODE" 1))
  (setq lay (if *CW-LAYER* *CW-LAYER* "A-Paint") k 0)
  (if (not (tblsearch "LAYER" lay))
    (entmake (list '(0 . "LAYER") '(100 . "AcDbSymbolTableRecord") '(100 . "AcDbLayerTableRecord")
                   (cons 2 lay) '(70 . 0) '(62 . 42) '(420 . 12293634) '(6 . "Continuous"))))
  (_cw-bar-block)
  (setq old (list (getvar "CLAYER") (getvar "CECOLOR") (getvar "CMDECHO")))
  (command "_.UNDO" "_Begin")
  (setq wu (= (getvar "WORLDUCS") 1))
  (if (not wu) (command "_.UCS" "_W"))                  ; picks and array axis in world coordinates
  (setvar "CMDECHO" 0) (setvar "CLAYER" lay) (setvar "CECOLOR" (itoa *CW-COLOR*))   ; the array object takes these
  (if *CW-PAIRS*
    (foreach pr *CW-PAIRS* (if (_cw-make (car pr) (cadr pr) lay) (setq k (1+ k))))
    (while (setq p1 (getpoint "\nCrossing: point on the first boundary (Enter to finish): "))
      (if (setq p2 (getpoint p1 "\nPoint on the other boundary (use Perpendicular): "))
        (if (_cw-make p1 p2 lay) (setq k (1+ k))))))
  (setvar "CLAYER" (car old)) (setvar "CECOLOR" (cadr old)) (setvar "CMDECHO" (caddr old))
  (if (not wu) (command "_.UCS" "_P"))                  ; give the user's UCS back
  (command "_.UNDO" "_End")
  (princ (strcat "\nCROSSWALK: " (itoa k) " crossing(s) placed on " lay " (arrays of \"" *CW-BLOCK* "\")."))
  (princ))
(princ "\nCROSSWALK loaded: pick boundary, then the other boundary (Perpendicular).")
(princ)
