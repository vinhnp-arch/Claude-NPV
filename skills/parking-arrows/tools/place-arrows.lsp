;;; ------------------------------------------------------------
;;; Command: PLACEARROWS  -  insert parking arrows from the CSV made by place-arrows.ps1
;;; Modifies drawing: YES (adds arrows only; never erases or changes existing objects).
;;; Run it on a COPY of the drawing. Whole run = one UNDO step.
;;;
;;; CSV columns used (header row required): block, X_mm, Y_mm, travelDeg, lenMM
;;;   X_mm / Y_mm = arrow CENTRE, relative to the network's reference point (normally grid X1/Y1 intersection).
;;; User's arrow blocks (arrows.dwg, 2026-10-14): one block per type, named S, L, R, LR, LS, SR, LSR;
;;;   base point = middle of the stem foot; arrow points UP (+Y) at rotation 0.
;;;   => rotation = travel - 90 deg; insertion = centre - (len/2) * travel direction.
;;; All arrows of one basement are then wrapped into ONE block (user rule), e.g. "mui ten ham 2", inserted at the base point.
;;;
;;; Interactive:  APPLOAD place-arrows.lsp -> PLACEARROWS -> pick CSV -> pick the X1/Y1 grid intersection -> type the level number
;;; Headless (accoreconsole): set these before calling PLACEARROWS:
;;;   (setq *PA-CSV* "C:/path/arrows.csv" *PA-BASE* '(x y) *PA-GROUP* "mui ten ham 2" *PA-LIB* "C:/path/arrows.dwg")
;;; Optional: *PA-LAYER* (default "A-SYMBOL", Cần xác nhận lại)
;;; ------------------------------------------------------------
;; CSV split that respects double-quoted fields (notes may contain commas)
(defun _pa-split (s d / out cur inq i c)
  (setq out '() cur "" inq nil i 1)
  (while (<= i (strlen s))
    (setq c (substr s i 1))
    (cond ((= c "\"") (setq inq (not inq)))
          ((and (= c d) (not inq)) (setq out (cons cur out) cur ""))
          (T (setq cur (strcat cur c))))
    (setq i (1+ i)))
  (reverse (cons cur out)))
(defun _pa-unq (s) (vl-string-trim "\" " s))
(defun _pa-need () '("S" "L" "R" "LR" "LS" "SR" "LSR"))
(defun _pa-missing () (vl-remove-if '(lambda (b) (tblsearch "BLOCK" b)) (_pa-need)))
;; bring the arrow blocks in from the library DWG: inserting a DWG copies its block table. We place that temporary
;; insert, delete it again (it is our own object, not the user's), then purge the library's wrapper block definition.
;; (No cancel: a cancel inside a script stops the whole script.)
;; MEASUREMENT 1 (metric) while loading: in an imperial-flagged drawing (MEASUREMENT 0, e.g. 254HQV)
;; the library blocks came in 25.4x too small (S 118 mm instead of 3000). Fixed 2026-10-21.
(defun _pa-loadlib (lib / nm ms)
  (if (and lib (findfile lib))
    (progn
      (setq ms (getvar "MEASUREMENT")) (setvar "MEASUREMENT" 1)
      (command "_.-INSERT" lib "_non" "0,0" "1" "1" "0")
      (setvar "MEASUREMENT" ms)
      (entdel (entlast))
      (setq nm (vl-filename-base lib))
      (if (tblsearch "BLOCK" nm) (command "_.-PURGE" "_Blocks" nm "_No"))
      T)))
(defun _pa-insert (blk pt rotdeg lay)
  (entmake (list '(0 . "INSERT") (cons 2 blk) (cons 8 lay) (cons 10 pt)
                 '(41 . 1.0) '(42 . 1.0) '(43 . 1.0) (cons 50 (* pi (/ rotdeg 180.0))))))

(defun c:PLACEARROWS ( / *error* undo oldEcho csv base lay grp f line hdr iB iX iY iD iL row
                         blk x y deg len a pt nP skipped miss last ss e lvl)
  (defun *error* (msg)
    (if f (close f))
    (if undo (command "_.UNDO" "_End"))
    (if oldEcho (setvar "CMDECHO" oldEcho))
    (if (not (wcmatch (strcase msg) "*CANCEL*,*QUIT*,*EXIT*")) (princ (strcat "\nError: " msg)))
    (princ))
  (setq oldEcho (getvar "CMDECHO") nP 0 skipped 0)
  (setvar "CMDECHO" 0)
  (if (= (getvar "TILEMODE") 0) (progn (setvar "TILEMODE" 1) (princ "\nPLACEARROWS: switched to the Model tab.")))
  (command "_.UNDO" "_Begin") (setq undo T)

  ;; ---- settings ----
  (setq lay (if *PA-LAYER* *PA-LAYER* "A-SYMBOL"))
  (setq csv (cond (*PA-CSV*) ((getfiled "Arrow table (CSV from place-arrows.ps1)" "" "csv" 0))))
  (setq base (cond (*PA-BASE*) ((getpoint "\nPick the reference point (grid X1/Y1 intersection): "))))
  (setq grp (cond (*PA-GROUP*)
                  ((setq lvl (getstring "\nBasement number for the group block \"mui ten ham N\" (Enter = no group): "))
                   (if (/= lvl "") (strcat "mui ten ham " lvl)))))
  (if (not (and csv base)) (progn (princ "\nPLACEARROWS: no CSV or base point - nothing done.") (exit)))
  (if (and grp (tblsearch "BLOCK" grp))
    (progn (princ (strcat "\nPLACEARROWS: block \"" grp "\" already exists - nothing done (won't overwrite it).")) (exit)))

  ;; ---- blocks ----
  (if (_pa-missing)
    (progn
      ;; default library = the copy kept in the skill (user's arrows.dwg, saved 2026-10-14)
      (if (and (not *PA-LIB*) (findfile "E:/AI/.claude/skills/parking-arrows/tools/arrow-blocks.dwg"))
        (setq *PA-LIB* "E:/AI/.claude/skills/parking-arrows/tools/arrow-blocks.dwg"))
      (if (not *PA-LIB*) (setq *PA-LIB* (getfiled "Arrow blocks missing - pick the arrow block DWG (arrows.dwg)" "" "dwg" 0)))
      (_pa-loadlib *PA-LIB*)))
  (if (setq miss (_pa-missing))
    (progn (princ (strcat "\nPLACEARROWS: arrow blocks missing: " (vl-princ-to-string miss) " - nothing done.")) (exit)))
  (if (not (tblsearch "LAYER" lay))
    (entmake (list '(0 . "LAYER") '(100 . "AcDbSymbolTableRecord") '(100 . "AcDbLayerTableRecord")
                   (cons 2 lay) '(70 . 0) '(62 . 3) '(6 . "Continuous"))))

  ;; ---- read CSV and insert ----
  (setq last (entlast))
  (setq f (open csv "r") hdr (mapcar '_pa-unq (_pa-split (read-line f) ",")))
  (setq iB (vl-position "block" hdr) iX (vl-position "X_mm" hdr) iY (vl-position "Y_mm" hdr)
        iD (vl-position "travelDeg" hdr) iL (vl-position "lenMM" hdr))
  (if (not (and iB iX iY iD iL))
    (progn (close f) (setq f nil) (princ "\nPLACEARROWS: CSV needs columns block, X_mm, Y_mm, travelDeg, lenMM (re-run place-arrows.ps1 with a \"ref\").") (exit)))
  (while (setq line (read-line f))
    (setq row (mapcar '_pa-unq (_pa-split line ",")))
    (setq blk (nth iB row))
    (if (or (= blk "") (= (nth iX row) "") (not (tblsearch "BLOCK" blk)))
      (setq skipped (1+ skipped))
      (progn
        (setq x (atof (nth iX row)) y (atof (nth iY row)) deg (atof (nth iD row)) len (atof (nth iL row))
              a (* pi (/ deg 180.0))
              ;; centre -> insertion point at the stem foot
              pt (list (- (+ (car base) x) (* 0.5 len (cos a))) (- (+ (cadr base) y) (* 0.5 len (sin a))) 0.0))
        (_pa-insert blk pt (- deg 90.0) lay)
        (setq nP (1+ nP)))))
  (close f) (setq f nil)

  ;; ---- wrap all new arrows into one block per basement ----
  (if (and grp (> nP 0))
    (progn
      (setq ss (ssadd) e (if last (entnext last) (entnext)))
      (while e (ssadd e ss) (setq e (entnext e)))
      (command "_.-BLOCK" grp "_non" base ss "")
      (entmake (list '(0 . "INSERT") (cons 2 grp) (cons 8 lay) (cons 10 base) '(41 . 1.0) '(42 . 1.0) '(43 . 1.0) '(50 . 0.0)))))

  (command "_.UNDO" "_End") (setq undo nil)
  (setvar "CMDECHO" oldEcho)
  (princ (strcat "\nPLACEARROWS: " (itoa nP) " arrows inserted on layer " lay
                 (if grp (strcat ", grouped in block \"" grp "\"") "")
                 (if (> skipped 0) (strcat ", " (itoa skipped) " rows skipped") "") "."))
  (princ))
