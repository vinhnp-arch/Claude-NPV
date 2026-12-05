;;; place-dims.lsp - AutoDim: draw what dims.csv lists (written by analyse_ceiling.py).
;;; CHANGES THE DRAWING (run it on a copy):
;;;   op "new"    one linear dimension, on the layout named in the row (paper space) or in Model
;;;   op "move"   R8 fill: an existing dim of the user is shortened (one end point moved) so a missing
;;;               detector / sprinkler joins that chain; the "new" rows after it continue the chain
;;;   op "circle" a circle around a drawing error (near-aligned fixtures), on *AD-ERRLAYER*
;;; Nothing is erased. One UNDO step. The user's settings come back afterwards.
;;;
;;; Set before calling ADPLACE (the runner does this):
;;;   *AD-CSV*      full path of dims.csv
;;;   *AD-LAYOUT*   layout for rows without one ("Model" = model space)
;;;   *AD-STYLE*    dim style for the tool's dims when *AD-STYLEMAP* has no entry for the layout
;;;   *AD-STYLEMAP* list of (layout . style), e.g. (("Layout1" . "A layout 1-200"))
;;;   *AD-LAYER*    layer for the tool's dims (created with colour *AD-COLOR* only if missing)
;;;   *AD-COLOR*    colour number for a NEW dim layer only
;;;   *AD-DIMTXT*   printed text height (mm) for the tool's dims, or nil = the style's own
;;;   *AD-ERRLAYER* layer for the error circles (default "A-Symbol", colour 3 if it has to be made)

(defun _ad-split (s sep / i out)
  ;; split a CSV line on a separator character
  (setq out '())
  (while (setq i (vl-string-search sep s))
    (setq out (cons (substr s 1 i) out) s (substr s (+ i 2))))
  (reverse (cons s out)))

(defun _ad-col (row i) (if (and (nth i row) (/= (nth i row) "")) (nth i row)))

(defun _ad-own-style (lay)
  ;; the tool's own style on that layout
  (cond ((and *AD-STYLEMAP* (assoc lay *AD-STYLEMAP*)) (cdr (assoc lay *AD-STYLEMAP*)))
        (T *AD-STYLE*)))

(defun _ad-goto (lay)
  ;; make LAY (a layout name, or "Model") the current space
  (if (= (strcase lay) "MODEL")
    (setvar "TILEMODE" 1)
    (progn (setvar "CTAB" lay) (command "_.PSPACE"))))

(defun _ad-at (x y)
  ;; block references in model space whose insertion point is within 0.5 mm of x,y
  (ssget "_X" (list '(0 . "INSERT") '(410 . "Model")
                    '(-4 . ">,>,*") (list 10 (- x 0.5) (- y 0.5) 0.0)
                    '(-4 . "<,<,*") (list 10 (+ x 0.5) (+ y 0.5) 0.0))))

(defun _ad-fix-nested (row / ss i ce bname flt ent d np dx dy done)
  ;; R9: move a fixture that sits inside a container block. The container is found by its insertion point
  ;; (xl,yl), the fixture inside the definition by its own point (x1,y1). A container used more than once is left
  ;; alone (moving inside it would move the fixture in every copy). Returns T / "shared" / nil.
  (setq ss (_ad-at (atof (nth 7 row)) (atof (nth 8 row))) i 0 done nil
        dx (- (atof (nth 5 row)) (atof (nth 3 row))) dy (- (atof (nth 6 row)) (atof (nth 4 row))))
  (while (and ss (not done) (< i (sslength ss)))
    (setq ce (ssname ss i) i (1+ i) bname (cdr (assoc 2 (entget ce)))
          flt (if (wcmatch bname "`**") (strcat "`" bname) bname))   ; *U.. names: escape the wildcard
    (setq ent (cdr (assoc -2 (tblsearch "BLOCK" bname))))
    (while (and ent (not done))
      (setq d (entget ent))
      (if (and (= (cdr (assoc 0 d)) "INSERT")
               (< (abs (- (car (cdr (assoc 10 d))) (atof (nth 3 row)))) 0.5)
               (< (abs (- (cadr (cdr (assoc 10 d))) (atof (nth 4 row)))) 0.5))
        (if (> (sslength (ssget "_X" (list '(0 . "INSERT") (cons 2 flt)))) 1)
          (setq done "shared")
          (progn
            (setq np (cdr (assoc 10 d)))
            (entmod (subst (cons 10 (list (+ (car np) dx) (+ (cadr np) dy) (caddr np))) (assoc 10 d) d))
            ;; its attributes follow it in the definition
            (if (= (cdr (assoc 66 d)) 1)
              (while (and (setq ent (entnext ent)) (= (cdr (assoc 0 (setq d (entget ent)))) "ATTRIB"))
                (foreach c '(10 11)
                  (if (assoc c d)
                    (setq np (cdr (assoc c d))
                          d (subst (cons c (list (+ (car np) dx) (+ (cadr np) dy) (caddr np))) (assoc c d) d))))
                (entmod d)))
            (entupd ce)
            (setq done T))))
      (if (and ent (not done)) (setq ent (entnext ent)))))
  done)

(defun _ad-layer (name col)
  (if (not (tblsearch "LAYER" name)) (command "_.-LAYER" "_M" name "_C" (itoa col) name "")))

(defun c:ADPLACE (/ old f ln row n bad moved flipped circles curlay cursty curspace op lay sty space own
                    e ed code np p1 p2 pl ang last0 errlay ss r fixed fixbad fixshared)
  ;; remember the user's settings so they come back exactly as they were
  (setq old (mapcar '(lambda (v) (cons v (getvar v))) '("CMDECHO" "OSMODE" "CLAYER" "DIMSTYLE" "DIMTXT" "DIMASSOC" "DIMLAYER" "CTAB")))
  (setvar "CMDECHO" 0)
  (command "_.UNDO" "_BE")
  (setvar "OSMODE" 0)
  (setvar "DIMASSOC" 1)                     ; plain (non-associative) dims: nothing to snap to in paper space
  (_ad-layer *AD-LAYER* *AD-COLOR*)
  (setq errlay (if *AD-ERRLAYER* *AD-ERRLAYER* "A-Symbol"))
  ;; read the CSV:
  ;; chain,zone,dir,x1,y1,x2,y2,xl,yl,angle,model_mm,op,handle,code,layer,style,tx,ty,layout
  (setq f (open *AD-CSV* "r") n 0 bad 0 moved 0 flipped 0 circles 0 curlay nil cursty nil curspace nil
        fixed 0 fixbad 0 fixshared 0)
  (read-line f)                             ; header
  (while (setq ln (read-line f))
    (setq row (_ad-split ln ",")
          op (if (_ad-col row 11) (_ad-col row 11) "new")
          space (if (_ad-col row 18) (_ad-col row 18) *AD-LAYOUT*))
    ;; switch space (layout) when the row asks for another one
    (if (/= space curspace) (progn (_ad-goto space) (setq curspace space curlay nil cursty nil)))
    (setq own (_ad-own-style space)
          lay (if (_ad-col row 14) (_ad-col row 14) *AD-LAYER*)
          sty (if (_ad-col row 15) (_ad-col row 15) own))
    (cond
      ((= op "fix")
       ;; R9: nudge a fixture so its dims come out on whole multiples of 5 mm
       (if (= (nth 13 row) "top")
         (if (setq ss (_ad-at (atof (nth 3 row)) (atof (nth 4 row))))
           (progn (command "_.MOVE" ss "" "_non" (list (atof (nth 3 row)) (atof (nth 4 row)))
                           "_non" (list (atof (nth 5 row)) (atof (nth 6 row))))
                  (setq fixed (1+ fixed)))
           (setq fixbad (1+ fixbad)))
         (progn
           (setq r (_ad-fix-nested row))
           (cond ((= r T) (setq fixed (1+ fixed)))
                 ((= r "shared") (setq fixshared (1+ fixshared)))
                 (T (setq fixbad (1+ fixbad)))))))
      ((= op "move")
       (setq e (handent (nth 12 row)) code (atoi (nth 13 row)))
       (if (and e (setq ed (entget e)) (assoc code ed))
         (progn
           (setq np (list (atof (nth 3 row)) (atof (nth 4 row)) (caddr (cdr (assoc code ed)))))
           (entmod (subst (cons code np) (assoc code ed) ed))
           (entupd e)
           (setq moved (1+ moved)))
         (setq bad (1+ bad))))
      ((= op "circle")
       (_ad-layer errlay 3)
       ;; red (colour 1) on purpose: a temporary marker that must stand out in the PDF whatever colour the
       ;; drawing's own A-Symbol layer has (CT5's prints pale grey); delete the circles once the drawing is fixed
       ;; true colour 255,0,0 as well: plot styles that print colour 1 black (CT5 "InA1 - HGC - PCCC.ctb")
       ;; still print true-colour objects in their own colour
       (if (entmake (list '(0 . "CIRCLE") (cons 8 errlay) '(62 . 1) '(420 . 16711680)
                          (cons 10 (list (atof (nth 3 row)) (atof (nth 4 row)) 0.0)) (cons 40 (atof (nth 7 row)))))
         (setq circles (1+ circles))
         (setq bad (1+ bad))))
      (T
       ;; layer / style only change when the row asks for another one
       (if (/= lay curlay) (progn (setvar "CLAYER" lay) (setvar "DIMLAYER" lay) (setq curlay lay)))
       (if (/= sty cursty)
         (progn
           (if (tblsearch "DIMSTYLE" sty)
             (command "_.-DIMSTYLE" "_R" sty)
             (princ (strcat "\nADPLACE: WARNING dim style not found: " sty " - using " (getvar "DIMSTYLE"))))
           (setq cursty sty)
           ;; text height override only on the tool's own dims, never on the user's chains (R8 rows)
           (if (and *AD-DIMTXT* (= sty own)) (setvar "DIMTXT" *AD-DIMTXT*))))
       (setq p1  (list (atof (nth 3 row)) (atof (nth 4 row)))
             p2  (list (atof (nth 5 row)) (atof (nth 6 row)))
             pl  (list (atof (nth 7 row)) (atof (nth 8 row)))
             ang (nth 9 row))
       ;; (command) cannot be wrapped in vl-catch-all-apply; count success by a new last entity instead
       (setq last0 (entlast))
       (command "_.DIMLINEAR" "_non" p1 "_non" p2 "_R" ang "_non" pl)
       (if (eq last0 (entlast))
         (setq bad (1+ bad))
         (progn
           (setq n (1+ n))
           ;; R4d: text moved to its free spot (cols tx, ty)
           (if (and (_ad-col row 16) (_ad-col row 17))
             (progn
               (setq ed (entget (entlast))
                     ed (subst (cons 11 (list (atof (nth 16 row)) (atof (nth 17 row)) 0.0)) (assoc 11 ed) ed)
                     ed (subst (cons 70 (logior (cdr (assoc 70 ed)) 128)) (assoc 70 ed) ed))   ; 128 = user text position
               (entmod ed) (entupd (entlast))
               (setq flipped (1+ flipped)))))))))
  (close f)
  (command "_.UNDO" "_E")
  ;; restore the user's settings (current layout last)
  (foreach v old
    (cond ((= (car v) "DIMSTYLE") (if (tblsearch "DIMSTYLE" (cdr v)) (command "_.-DIMSTYLE" "_R" (cdr v))))
          ((= (car v) "CTAB") (setvar "CTAB" (cdr v)))
          (T (setvar (car v) (cdr v)))))
  (princ (strcat "\nADPLACE: placed " (itoa n) " dimensions, " (itoa moved) " existing dims shortened, "
                 (itoa flipped) " texts moved to a free spot, " (itoa circles) " error circles, "
                 (itoa fixed) " fixtures nudged to whole 5 mm"
                 (if (> fixshared 0) (strcat " (" (itoa fixshared) " left: their block is used more than once)") "")
                 (if (> fixbad 0) (strcat " - FIXTURE NOT FOUND " (itoa fixbad)) "")
                 (if (> bad 0) (strcat " - FAILED " (itoa bad)) "")))
  (princ))
