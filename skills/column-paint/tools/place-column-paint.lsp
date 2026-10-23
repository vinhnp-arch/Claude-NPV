;;; ------------------------------------------------------------
;;; Command: CPPLACE  -  insert column-paint triangles + tags from marks.csv (made by analyse.py)
;;; Modifies drawing: YES (adds objects only; never erases or changes the user's objects).
;;; Run it on a COPY of the drawing. Whole run = one UNDO step.
;;;
;;; CSV (header row required): kind,x,y,rot,khu,so
;;;   TRI rows: x,y = triangle TIP, rot = block rotation (deg)
;;;   TAG rows: x,y = tag box TOP-LEFT corner, khu = "B2A", so = "001"
;;; Blocks (library = skill folder blocks\, the user may edit them):
;;;   "son cot tam giac"  01_son-cot-tam-giac.dwg  tip at base point, points +Y at rotation 0
;;;   "son cot ten"       02_son-cot-ten.dwg       base = box top-left; attributes KHU and SO
;;;   If the drawing already has a block of that name, the drawing's own definition is used.
;;; All marks of one level are wrapped into ONE block "son cot ham N" (like "mui ten ham N"), inserted at *CP-BASE*.
;;;
;;; Headless (accoreconsole): set before calling CPPLACE
;;;   (setq *CP-CSV* "C:/.../marks.csv" *CP-BASE* '(x y) *CP-GROUP* "son cot ham 2"
;;;         *CP-LIB* "E:/AI/.claude/skills/column-paint/blocks" *CP-SCALE* 1.0 *CP-LAYER* "A-SYMBOL")
;;; ------------------------------------------------------------
(defun _cp-split (s d / out cur i c)
  (setq out '() cur "" i 1)
  (while (<= i (strlen s))
    (setq c (substr s i 1))
    (if (= c d) (setq out (cons cur out) cur "") (setq cur (strcat cur c)))
    (setq i (1+ i)))
  (reverse (cons cur out)))

;; define block NAME from library file FILE (temporary insert of our own, deleted again)
;; MEASUREMENT 1 while loading, so imperial-flagged drawings don't shrink the block 25.4x (2026-10-21)
(defun _cp-loadblk (name file / ar ms)
  (if (and (not (tblsearch "BLOCK" name)) (findfile file))
    (progn
      (setq ar (getvar "ATTREQ")) (setvar "ATTREQ" 0)
      (setq ms (getvar "MEASUREMENT")) (setvar "MEASUREMENT" 1)
      (command "_.-INSERT" (strcat name "=" file) "_non" "0,0" "1" "1" "0")
      (setvar "MEASUREMENT" ms)
      (entdel (entlast))
      (setvar "ATTREQ" ar)))
  (tblsearch "BLOCK" name))

;; list of ATTDEFs in a block definition: (tag pt10 pt11 height style h-just v-just width)
(defun _cp-attdefs (bname / e ed out)
  (setq e (tblobjname "BLOCK" bname))
  (while (setq e (entnext e))
    (setq ed (entget e))
    (if (= (cdr (assoc 0 ed)) "ATTDEF")
      (setq out (cons (list (cdr (assoc 2 ed)) (cdr (assoc 10 ed)) (cdr (assoc 11 ed)) (cdr (assoc 40 ed))
                            (cdr (assoc 7 ed)) (cdr (assoc 72 ed)) (cdr (assoc 74 ed)) (cdr (assoc 41 ed))) out))))
  (reverse out))

(defun _cp-pt (base d k) (list (+ (car base) (* k (car d))) (+ (cadr base) (* k (cadr d))) 0.0))

(defun _cp-tag (pt k lay khu so defs / v)
  (entmake (list '(0 . "INSERT") '(66 . 1) '(2 . "son cot ten") (cons 8 lay) (cons 10 pt)
                 (cons 41 k) (cons 42 k) (cons 43 k) '(50 . 0.0)))
  (foreach d defs
    (setq v (cond ((= (strcase (car d)) "KHU") khu) ((= (strcase (car d)) "SO") so) (T "")))
    (entmake (list '(0 . "ATTRIB") (cons 8 lay) (cons 10 (_cp-pt pt (nth 1 d) k)) (cons 11 (_cp-pt pt (nth 2 d) k))
                   (cons 40 (* k (nth 3 d))) (cons 1 v) (cons 2 (car d)) '(70 . 0) (cons 7 (nth 4 d))
                   (cons 72 (nth 5 d)) (cons 74 (nth 6 d)) (cons 41 (nth 7 d)) '(50 . 0.0))))
  (entmake '((0 . "SEQEND"))))

(defun c:CPPLACE ( / *error* undo oldEcho csv base lay grp lib k f line row nT nG skipped last ss e defs)
  (defun *error* (msg)
    (if f (close f))
    (if undo (command "_.UNDO" "_End"))
    (if oldEcho (setvar "CMDECHO" oldEcho))
    (if (not (wcmatch (strcase msg) "*CANCEL*,*QUIT*,*EXIT*")) (princ (strcat "\nError: " msg)))
    (princ))
  (setq oldEcho (getvar "CMDECHO") nT 0 nG 0 skipped 0)
  (setvar "CMDECHO" 0)
  (if (= (getvar "TILEMODE") 0) (setvar "TILEMODE" 1))
  (command "_.UNDO" "_Begin") (setq undo T)

  ;; ---- settings ----
  (setq lay (if *CP-LAYER* *CP-LAYER* "A-SYMBOL")
        lib (if *CP-LIB* *CP-LIB* "E:/AI/.claude/skills/column-paint/blocks")
        k   (if *CP-SCALE* *CP-SCALE* 1.0)
        csv (cond (*CP-CSV*) ((getfiled "Column paint marks (marks.csv)" "" "csv" 0)))
        base (cond (*CP-BASE*) ((getpoint "\nPick the base point for the level block: ")))
        grp (cond (*CP-GROUP*) ((strcat "son cot ham " (getstring "\nLevel number N for block \"son cot ham N\": ")))))
  (if (not (and csv base)) (progn (princ "\nCPPLACE: no CSV or base point - nothing done.") (exit)))
  (if (tblsearch "BLOCK" grp)
    (progn (princ (strcat "\nCPPLACE: block \"" grp "\" already exists - nothing done (won't overwrite it).")) (exit)))

  ;; ---- blocks + layer ----
  (_cp-loadblk "son cot tam giac" (strcat lib "/01_son-cot-tam-giac.dwg"))
  (_cp-loadblk "son cot ten" (strcat lib "/02_son-cot-ten.dwg"))
  (if (not (and (tblsearch "BLOCK" "son cot tam giac") (tblsearch "BLOCK" "son cot ten")))
    (progn (princ (strcat "\nCPPLACE: blocks missing - check the library folder " lib)) (exit)))
  (setq defs (_cp-attdefs "son cot ten"))
  (if (not (tblsearch "LAYER" lay))
    (entmake (list '(0 . "LAYER") '(100 . "AcDbSymbolTableRecord") '(100 . "AcDbLayerTableRecord")
                   (cons 2 lay) '(70 . 0) '(62 . 3) '(6 . "Continuous"))))

  ;; ---- read CSV and insert ----
  (setq last (entlast))
  (setq f (open csv "r"))
  (read-line f)                                  ; header: kind,x,y,rot,khu,so
  (while (setq line (read-line f))
    (setq row (_cp-split line ","))
    (cond
      ((= (car row) "TRI")
       (entmake (list '(0 . "INSERT") '(2 . "son cot tam giac") (cons 8 lay)
                      (list 10 (atof (nth 1 row)) (atof (nth 2 row)) 0.0)
                      (cons 41 k) (cons 42 k) (cons 43 k) (cons 50 (* pi (/ (atof (nth 3 row)) 180.0)))))
       (setq nT (1+ nT)))
      ((= (car row) "TAG")
       (_cp-tag (list (atof (nth 1 row)) (atof (nth 2 row)) 0.0) k lay (nth 4 row) (nth 5 row) defs)
       (setq nG (1+ nG)))
      (T (setq skipped (1+ skipped)))))
  (close f) (setq f nil)

  ;; ---- wrap everything of this level into one block ----
  (if (> (+ nT nG) 0)
    (progn
      (setq ss (ssadd) e (if last (entnext last) (entnext)))
      (while e (if (not (member (cdr (assoc 0 (entget e))) '("ATTRIB" "SEQEND"))) (ssadd e ss)) (setq e (entnext e)))
      (command "_.-BLOCK" grp "_non" base ss "")
      (entmake (list '(0 . "INSERT") (cons 2 grp) (cons 8 lay) (cons 10 base) '(41 . 1.0) '(42 . 1.0) '(43 . 1.0) '(50 . 0.0)))))

  (command "_.UNDO" "_End") (setq undo nil)
  (setvar "CMDECHO" oldEcho)
  (princ (strcat "\nCPPLACE: " (itoa nT) " triangles and " (itoa nG) " tags on layer " lay
                 ", grouped in block \"" grp "\"" (if (> skipped 0) (strcat ", " (itoa skipped) " rows skipped") "") "."))
  (princ))
