;;; ============================================================================
;;; grid-viewport.lsp  -  Command: TDV  (grid bubbles at the edge of each viewport, like Revit)
;;; Modifies drawing: YES - adds grid bubbles (block TRUCDV) and short leader lines in PAPER space only.
;;;   It never changes the xref, the model or the viewports. One run = one UNDO step.
;;;
;;; What it does
;;;   1. TDV opens a dialog: choose the grid xref and its grid layer from drop-down lists
;;;      (or "Pick a grid line <" to pick it on screen), check the bubble settings.
;;;   2. Reads the grid lines and their names (TRUCDV bubbles, or short texts) from the xref.
;;;   3. For each viewport, finds where every grid line leaves the viewport and puts a bubble
;;;      just outside that edge, scaled so the grid name prints at 3.0 mm whatever the viewport scale.
;;;   4. Running it again replaces only the bubbles TDV made before for that viewport (tagged with xdata
;;;      "AV_TDV" + the viewport handle). Nothing drawn by hand is touched.
;;;   A message box at the end says what was done (or why nothing was done).
;;; -TDV = the same on the command line, no dialog (also used by scripts / the core console).
;;; Settings are saved in the drawing. No ActiveX, so it also runs in the core console.
;;; ============================================================================

;; ---------------------------------------------------------------- settings --
(setq *tdv-defaults*
  '(("XREF" . "")             ; last grid xref used
    ("LAYER" . "*A-AXIS*")    ; grid line layer(s) inside the xref, wildcards ok (xref layers are XREF|layer)
    ("BLOCK" . "TRUCDV")      ; bubble block (office standard, 06_symbols)
    ("SIDES" . "TBLR")        ; viewport sides that get bubbles: T top, B bottom, L left, R right
    ("GAP" . "5")             ; paper mm between viewport edge and bubble
    ("LEADER" . "Y")          ; draw a short A-AXIS line from the edge to the bubble
    ("HEIGHT" . "3.0")        ; printed grid-name height in mm (standard: grid names 3.0)
    ("ROT_T" . "0")           ; bubble block rotation (degrees) on each side: top, bottom, left, right
    ("ROT_B" . "0")           ;   (the grid name always stays upright)
    ("ROT_L" . "0")
    ("ROT_R" . "0")
    ;; "Create block" shape, in block units (user's drawing 2026-10-26: circle R16, cross lines 10, name 10 high).
    ;; The block is scaled at insertion so the name prints at HEIGHT, so only the proportions matter.
    ("BRAD" . "16")           ; circle radius
    ("BLINE" . "10")          ; length of the 4 cross lines outside the circle (0 = none)
    ("BTXT" . "10")))         ; grid-name text height
(setq *tdv-minlen* 1000.0)    ; model lines shorter than this (mm) are not treated as grid lines

(defun _tdv-cfg (k) (cdr (assoc k *tdv-cfg*)))
(defun _tdv-set (k v) (setq *tdv-cfg* (subst (cons k v) (assoc k *tdv-cfg*) *tdv-cfg*)))

;; read the settings stored in the drawing (XRECORD "AV_TDV" in the named object dictionary)
(defun _tdv-load ( / x i)
  (setq *tdv-cfg* (mapcar '(lambda (p) (cons (car p) (cdr p))) *tdv-defaults*))
  (if (setq x (dictsearch (namedobjdict) "AV_TDV"))
    (foreach g x
      (if (and (= (car g) 1) (setq i (vl-string-search "=" (cdr g))))
        (if (assoc (substr (cdr g) 1 i) *tdv-cfg*)
          (_tdv-set (substr (cdr g) 1 i) (substr (cdr g) (+ i 2)))))))
  *tdv-cfg*)

;; write the settings back into the drawing
(defun _tdv-save ( / x)
  (if (dictsearch (namedobjdict) "AV_TDV") (dictremove (namedobjdict) "AV_TDV"))
  (if (setq x (entmakex (append '((0 . "XRECORD") (100 . "AcDbXrecord"))
                                (mapcar '(lambda (p) (cons 1 (strcat (car p) "=" (cdr p)))) *tdv-cfg*))))
    (dictadd (namedobjdict) "AV_TDV" x)))

;; ------------------------------------------------------------ small helpers --
(defun _tdv-g (c ed def / v) (if (setq v (assoc c ed)) (cdr v) def))   ; group value or default
(defun _tdv-dot (a b) (+ (* (car a) (car b)) (* (cadr a) (cadr b))))
(defun _tdv-crs (a b) (- (* (car a) (cadr b)) (* (cadr a) (car b))))
(defun _tdv-sub (a b) (list (- (car a) (car b)) (- (cadr a) (cadr b))))
(defun _tdv-add (a b) (list (+ (car a) (car b)) (+ (cadr a) (cadr b))))
(defun _tdv-mul (a k) (list (* (car a) k) (* (cadr a) k)))
(defun _tdv-unit (a / l) (setq l (distance '(0 0) a)) (if (> l 1e-12) (_tdv-mul a (/ 1.0 l)) '(1.0 0.0)))
(defun _tdv-p2 (p) (list (car p) (cadr p)))

;; report line: printed on the command line and collected for the message box at the end
(defun _tdv-say (s)
  (princ (strcat "\n" s))
  (setq *tdv-rep* (strcat (if *tdv-rep* *tdv-rep* "") (if (member *tdv-rep* '(nil "")) "" "\n") s)))

;; full AutoCAD (dialogs, message boxes) or the core console?
(defun _tdv-gui () (not (wcmatch (strcase (getvar "PROGRAM")) "*CORE*")))

;; layer name without the xref prefix ("GRID|A-AXIS" -> "A-AXIS"); wildcard-safe layer pattern
(defun _tdv-short (s / i) (if (setq i (vl-string-position (ascii "|") s nil T)) (substr s (+ i 2)) s))
(defun _tdv-esc (s / out c i)
  (setq out "" i 1)
  (repeat (strlen s)
    (setq c (substr s i 1) i (1+ i) out (strcat out (if (vl-string-search c "#@.*?~[]-,`") "`" "") c)))
  out)
(defun _tdv-pat (ln) (if (vl-string-search "|" ln) (strcat "*|" (_tdv-esc (_tdv-short ln))) (_tdv-esc ln)))

;; 2D affine matrix (a b c d e f):  x' = a*x + b*y + c   y' = d*x + e*y + f
(setq *tdv-I* '(1.0 0.0 0.0 0.0 1.0 0.0))
(defun _tdv-ap (m p)
  (list (+ (* (nth 0 m) (car p)) (* (nth 1 m) (cadr p)) (nth 2 m))
        (+ (* (nth 3 m) (car p)) (* (nth 4 m) (cadr p)) (nth 5 m))))
(defun _tdv-mm (p c)                                ; parent matrix x child matrix
  (list (+ (* (nth 0 p) (nth 0 c)) (* (nth 1 p) (nth 3 c)))
        (+ (* (nth 0 p) (nth 1 c)) (* (nth 1 p) (nth 4 c)))
        (+ (* (nth 0 p) (nth 2 c)) (* (nth 1 p) (nth 5 c)) (nth 2 p))
        (+ (* (nth 3 p) (nth 0 c)) (* (nth 4 p) (nth 3 c)))
        (+ (* (nth 3 p) (nth 1 c)) (* (nth 4 p) (nth 4 c)))
        (+ (* (nth 3 p) (nth 2 c)) (* (nth 4 p) (nth 5 c)) (nth 5 p))))
(defun _tdv-msc (m) (sqrt (abs (- (* (nth 0 m) (nth 4 m)) (* (nth 1 m) (nth 3 m))))))  ; size factor

;; matrix of one INSERT: block coordinates -> coordinates of the space that holds the insert
;; (block base point, rotation, X/Y scale and mirroring included)
(defun _tdv-insm (ed / base ins ang sx sy a b d e)
  (setq base (cdr (assoc 10 (entget (tblobjname "BLOCK" (cdr (assoc 2 ed))))))
        ins (cdr (assoc 10 ed)) ang (_tdv-g 50 ed 0.0) sx (_tdv-g 41 ed 1.0) sy (_tdv-g 42 ed 1.0)
        a (* sx (cos ang)) b (- (* sy (sin ang))) d (* sx (sin ang)) e (* sy (cos ang)))
  (list a b (- (car ins) (+ (* a (car base)) (* b (cadr base))))
        d e (- (cadr ins) (+ (* d (car base)) (* e (cadr base))))))

;; xrefs of the drawing; is a block an xref; has it got content (= loaded)?
(defun _tdv-isxref (bn / b) (and (setq b (tblsearch "BLOCK" bn)) (= 4 (logand 4 (cdr (assoc 70 b))))))
(defun _tdv-loaded (bn / b)          ; xref: flag 32 = resolved (found and loaded)
  (and (setq b (tblsearch "BLOCK" bn)) (or (= 0 (logand 4 (cdr (assoc 70 b)))) (= 32 (logand 32 (cdr (assoc 70 b)))))))
(defun _tdv-xreflist ( / b out)
  (setq b (tblnext "BLOCK" T))
  (while b
    (if (= 4 (logand 4 (cdr (assoc 70 b)))) (setq out (cons (cdr (assoc 2 b)) out)))
    (setq b (tblnext "BLOCK")))
  (vl-sort out '(lambda (a b) (< (strcase a) (strcase b)))))

;; layer visible (not frozen, not off)?
(defun _tdv-layon (ln / l)
  (and (setq l (tblsearch "LAYER" ln)) (= 0 (logand 1 (cdr (assoc 70 l)))) (> (cdr (assoc 62 l)) 0)))

;; strip MTEXT formatting codes ({\fArial;A} -> A)
(defun _tdv-clean (s / i c out)
  (setq i 1 out "")
  (while (<= i (strlen s))
    (setq c (substr s i 1))
    (cond ((member c '("{" "}")) (setq i (1+ i)))
          ((= c "\\")
           (setq c (substr s (1+ i) 1))
           (cond ((member (strcase c) '("P")) (setq out (strcat out " ") i (+ i 2)))
                 ((member (strcase c) '("L" "O" "K")) (setq i (+ i 2)))
                 ((member c '("\\" "{" "}")) (setq out (strcat out c) i (+ i 2)))
                 (T (while (and (<= i (strlen s)) (/= (substr s i 1) ";")) (setq i (1+ i))) (setq i (1+ i)))))
          (T (setq out (strcat out c) i (1+ i)))))
  (vl-string-trim " " out))

;; ------------------------------------------------------- read the xref grid --
;; first circle of a block definition (the bubble outline), cached: (centre radius) or nil
(defun _tdv-bcirc (bn / c e ed)
  (if (setq c (assoc bn *tdv-circ*)) (cdr c)
    (progn
      (setq e (tblobjname "BLOCK" bn))
      (while (and (not c) (setq e (entnext e)))
        (setq ed (entget e))
        (if (= "CIRCLE" (cdr (assoc 0 ed))) (setq c (list (_tdv-p2 (cdr (assoc 10 ed))) (cdr (assoc 40 ed))))))
      (setq *tdv-circ* (cons (cons bn c) *tdv-circ*))
      c)))

;; an attributed insert = possible grid bubble: name = first non-empty attribute
(defun _tdv-addbub (e ed m bm / a ad nm pos h c)
  (setq a (entnext e))
  (while (and a (= "ATTRIB" (cdr (assoc 0 (setq ad (entget a))))))
    (if (and (not nm) (/= "" (_tdv-clean (cdr (assoc 1 ad)))))
      (setq nm (_tdv-clean (cdr (assoc 1 ad))) h (cdr (assoc 40 ad))
            pos (if (or (/= 0 (_tdv-g 72 ad 0)) (/= 0 (_tdv-g 74 ad 0))) (cdr (assoc 11 ad)) (cdr (assoc 10 ad)))))
    (setq a (entnext a)))
  (if nm
    (if (setq c (_tdv-bcirc (cdr (assoc 2 ed))))
      ;; bubble outline found: use the circle centre and radius
      (setq *tdv-bubs* (cons (list nm (_tdv-ap bm (car c)) (* (cadr c) (_tdv-msc bm))) *tdv-bubs*))
      ;; no circle: attribute position (attributes live in the space that holds the insert -> matrix m)
      (setq *tdv-bubs* (cons (list nm (_tdv-ap m pos) (* 1.5 h (_tdv-msc m))) *tdv-bubs*)))))

;; a short TEXT / MTEXT = possible grid name (used only when no bubble insert names the grid)
(defun _tdv-addtxt (ed m / s h p typ)
  (setq typ (cdr (assoc 0 ed)) s (_tdv-clean (cdr (assoc 1 ed))) h (_tdv-g 40 ed 1.0))
  (if (and (> (strlen s) 0) (<= (strlen s) 4) (not (vl-string-search " " s)))
    (progn
      (setq p (cond ((and (= typ "TEXT") (or (/= 0 (_tdv-g 72 ed 0)) (/= 0 (_tdv-g 73 ed 0)))) (cdr (assoc 11 ed)))
                    ((= typ "TEXT") (_tdv-add (cdr (assoc 10 ed)) (list (* 0.35 h (strlen s)) (* 0.5 h))))
                    (T (cdr (assoc 10 ed)))))
      (setq *tdv-txts* (cons (list s (_tdv-ap m p) (* 1.5 h (_tdv-msc m))) *tdv-txts*)))))

;; one straight piece of line in model coordinates: counted per layer; kept if it is on the grid layer
(defun _tdv-seg (a b ln m / pa pb c)
  (setq pa (_tdv-ap m a) pb (_tdv-ap m b))
  (if (> (distance pa pb) *tdv-minlen*)
    (progn
      (if (setq c (assoc ln *tdv-lc*))
        (setq *tdv-lc* (subst (cons ln (1+ (cdr c))) c *tdv-lc*))
        (setq *tdv-lc* (cons (cons ln 1) *tdv-lc*)))
      (if (wcmatch (strcase ln) (strcase (_tdv-cfg "LAYER")))
        (if (_tdv-layon ln)
          (setq *tdv-lines* (cons (list pa pb ln) *tdv-lines*))
          (setq *tdv-hid* (1+ *tdv-hid*)))))))

;; walk a block definition: collect grid lines, bubbles and texts in model coordinates
;;   m = block -> model matrix   pl = layer of the parent insert (entities on layer 0 inherit it)
(defun _tdv-walk (bn m depth pl / e ed typ ln vs bm)
  (setq e (tblobjname "BLOCK" bn))
  (while (setq e (entnext e))
    (setq ed (entget e) typ (cdr (assoc 0 ed)) ln (cdr (assoc 8 ed)))
    (if (= (strcase ln) "0") (setq ln pl))
    (cond
      ((= typ "LINE") (_tdv-seg (cdr (assoc 10 ed)) (cdr (assoc 11 ed)) ln m))
      ((= typ "LWPOLYLINE")
       ;; every straight segment of the polyline (arc segments are skipped)
       (setq vs nil)
       (foreach g ed
         (cond ((= 10 (car g)) (setq vs (cons (list (cdr g) 0.0) vs)))
               ((and (= 42 (car g)) vs) (setq vs (cons (list (car (car vs)) (cdr g)) (cdr vs))))))
       (setq vs (reverse vs))
       (if (= 1 (logand 1 (_tdv-g 70 ed 0))) (setq vs (append vs (list (car vs)))))
       (while (cadr vs)
         (if (< (abs (cadr (car vs))) 1e-9) (_tdv-seg (car (car vs)) (car (cadr vs)) ln m))
         (setq vs (cdr vs))))
      ((= typ "INSERT")
       (setq bm (_tdv-mm m (_tdv-insm ed)))
       (if (= 1 (_tdv-g 66 ed 0)) (_tdv-addbub e ed m bm))
       (if (< depth 6) (_tdv-walk (cdr (assoc 2 ed)) bm (1+ depth) ln)))
      ((member typ '("TEXT" "MTEXT")) (_tdv-addtxt ed m))
      ((wcmatch typ "AEC*") (setq *tdv-aec* (1+ *tdv-aec*))))))

;; does block BN hold xref XN somewhere inside (any depth, through xrefs and ordinary blocks)?
;; answers are remembered in *tdv-has* so big drawings are walked only once
(defun _tdv-has (bn xn depth / c e ed r)
  (cond
    ((= (strcase bn) (strcase xn)) T)
    ((setq c (assoc (strcase bn) *tdv-has*)) (cdr c))
    ((> depth 8) nil)
    (T
     (setq e (tblobjname "BLOCK" bn))
     (while (and (not r) e (setq e (entnext e)))
       (setq ed (entget e))
       (if (and (= "INSERT" (cdr (assoc 0 ed))) (_tdv-has (cdr (assoc 2 ed)) xn (1+ depth))) (setq r T)))
     (setq *tdv-has* (cons (cons (strcase bn) r) *tdv-has*))
     r)))

;; every placement of xref XN in model space: directly, nested in other xrefs, or inside blocks
;; (in the host or inside an xref): list of (matrix layer)
(defun _tdv-findin (ed m xn depth / bn bm e)
  (setq bn (cdr (assoc 2 ed)) bm (_tdv-mm m (_tdv-insm ed)))
  (cond ((= (strcase bn) (strcase xn)) (setq *tdv-found* (cons (list bm (cdr (assoc 8 ed))) *tdv-found*)))
        ((and (< depth 8) (_tdv-has bn xn 0))
         (setq e (tblobjname "BLOCK" bn))
         (while (setq e (entnext e))
           (if (= "INSERT" (cdr (assoc 0 (entget e)))) (_tdv-findin (entget e) bm xn (1+ depth)))))))
(defun _tdv-find (xn / ss i)
  (setq *tdv-found* nil *tdv-has* nil)
  (if (setq ss (ssget "_X" '((0 . "INSERT") (410 . "Model"))))
    (repeat (setq i (sslength ss)) (_tdv-findin (entget (ssname ss (setq i (1- i)))) *tdv-I* xn 0)))
  *tdv-found*)

;; read the whole xref; returns the number of placements found in model space
(defun _tdv-scan (xn)
  (setq *tdv-lines* nil *tdv-bubs* nil *tdv-txts* nil *tdv-circ* nil *tdv-lc* nil *tdv-aec* 0 *tdv-hid* 0)
  (foreach f (_tdv-find xn) (_tdv-walk xn (car f) 0 (cadr f)))
  (length *tdv-found*))

;; join collinear pieces into grid lines:  grid = (u o tmin tmax layer)
;;   u = direction, o = offset along the normal, tmin..tmax = extent along u
(defun _tdv-grids (lines / out p1 p2 u n hit)
  (foreach l lines
    (setq p1 (car l) p2 (cadr l))
    (if (> (distance p1 p2) *tdv-minlen*)
      (progn
        (setq u (_tdv-unit (_tdv-sub p2 p1)) hit nil)
        (foreach g out
          (if (and (not hit) (< (abs (_tdv-crs (car g) u)) 1e-5)
                   (< (abs (- (_tdv-dot (list (- (cadr (car g))) (car (car g))) p1) (cadr g))) 1.0))
            (setq hit g)))
        (if hit
          (setq u (car hit)
                out (subst (list u (cadr hit) (min (caddr hit) (_tdv-dot u p1) (_tdv-dot u p2))
                                 (max (cadddr hit) (_tdv-dot u p1) (_tdv-dot u p2)) (nth 4 hit)) hit out))
          (setq n (list (- (cadr u)) (car u))
                out (cons (list u (_tdv-dot n p1) (min (_tdv-dot u p1) (_tdv-dot u p2))
                                (max (_tdv-dot u p1) (_tdv-dot u p2)) (caddr l)) out))))))
  out)

;; name of a grid: the bubble (or text) sitting on its extension at / beyond one end
(defun _tdv-name (g cands / u n best bd c r d tt)
  (setq u (car g) n (list (- (cadr u)) (car u)))
  (foreach b cands
    (setq c (cadr b) r (caddr b) d (abs (- (_tdv-dot n c) (cadr g))) tt (_tdv-dot u c))
    (if (and (< d (* 0.5 r))
             (or (< tt (+ (caddr g) r)) (> tt (- (cadddr g) r)))
             (> tt (- (caddr g) (* 6 r))) (< tt (+ (cadddr g) (* 6 r)))
             (or (not bd) (< d bd)))
      (setq best (car b) bd d)))
  best)

;; -------------------------------------------------------- viewport geometry --
;; model (WCS) -> paper:  DCS = rotate(P - target, twist);  paper = centre + scale * (DCS - view centre)
(defun _tdv-m2p (ed p / q a s)
  (setq q (_tdv-sub p (cdr (assoc 17 ed))) a (_tdv-g 51 ed 0.0)
        s (/ (cdr (assoc 41 ed)) (cdr (assoc 45 ed)))
        q (list (- (* (car q) (cos a)) (* (cadr q) (sin a))) (+ (* (car q) (sin a)) (* (cadr q) (cos a)))))
  (_tdv-add (_tdv-p2 (cdr (assoc 10 ed))) (_tdv-mul (_tdv-sub q (cdr (assoc 12 ed))) s)))

;; plan view?  (looking straight down)
(defun _tdv-plan (ed / d)
  (setq d (cdr (assoc 16 ed)))
  (and (< (abs (car d)) 1e-6) (< (abs (cadr d)) 1e-6) (> (caddr d) 0)))

;; viewport outline in paper space: clip boundary if the viewport is clipped, else its rectangle
(defun _tdv-poly (ed / c w h ce ced pts v i)
  (setq c (cdr (assoc 10 ed)) w (/ (cdr (assoc 40 ed)) 2.0) h (/ (cdr (assoc 41 ed)) 2.0))
  (if (and (setq ce (cdr (assoc 340 ed))) (= 65536 (logand 65536 (_tdv-g 90 ed 0))) (setq ced (entget ce)))
    (cond
      ((= "LWPOLYLINE" (cdr (assoc 0 ced)))
       (setq pts (mapcar '(lambda (g) (_tdv-p2 (cdr g))) (vl-remove-if-not '(lambda (g) (= 10 (car g))) ced))))
      ((= "POLYLINE" (cdr (assoc 0 ced)))
       (setq v (entnext ce))
       (while (= "VERTEX" (cdr (assoc 0 (entget v))))
         (setq pts (cons (_tdv-p2 (cdr (assoc 10 (entget v)))) pts) v (entnext v)))
       (setq pts (reverse pts)))
      ((= "CIRCLE" (cdr (assoc 0 ced)))
       (setq i 0)
       (repeat 72 (setq pts (cons (polar (cdr (assoc 10 ced)) (* i (/ pi 36)) (cdr (assoc 40 ced))) pts) i (1+ i)))
       (setq pts (mapcar '_tdv-p2 pts)))
      (T (princ (strcat "\n  (clip shape " (cdr (assoc 0 ced)) " not supported - using the viewport rectangle)")))))
  (if (< (length pts) 3)
    (setq pts (list (list (- (car c) w) (- (cadr c) h)) (list (+ (car c) w) (- (cadr c) h))
                    (list (+ (car c) w) (+ (cadr c) h)) (list (- (car c) w) (+ (cadr c) h)))))
  pts)

;; point inside polygon? (ray casting)
(defun _tdv-inside (p poly / in a)
  (setq in nil a (last poly))
  (foreach b poly
    (if (and (/= (> (cadr a) (cadr p)) (> (cadr b) (cadr p)))
             (< (car p) (+ (car a) (/ (* (- (car b) (car a)) (- (cadr p) (cadr a))) (- (cadr b) (cadr a))))))
      (setq in (not in)))
    (setq a b))
  in)

;; parameters (0..1 along A->B) where segment AB crosses the polygon outline
(defun _tdv-cuts (pa pb poly / r q s den tt uu out)
  (setq r (_tdv-sub pb pa) q (last poly))
  (foreach p poly
    (setq s (_tdv-sub p q) den (_tdv-crs r s))
    (if (> (abs den) 1e-12)
      (progn
        (setq tt (/ (_tdv-crs (_tdv-sub q pa) s) den) uu (/ (_tdv-crs (_tdv-sub q pa) r) den))
        (if (and (>= tt 0) (<= tt 1) (>= uu 0) (<= uu 1)) (setq out (cons tt out)))))
    (setq q p))
  out)

;; ------------------------------------------------------------ bubble block --
;; (k radius centre-offset base attdefs geometry): k = scale so the name prints at HEIGHT mm
;;   geometry = points of the block's lines / polylines relative to the circle centre (block units),
;;   used to find how far the block reaches towards the viewport (e.g. a stub line on the bubble)
(defun _tdv-binfo (bn h / e ed base circ atts k off pts)
  (setq e (tblobjname "BLOCK" bn) base (_tdv-p2 (cdr (assoc 10 (entget e)))))
  (while (setq e (entnext e))
    (setq ed (entget e))
    (cond ((and (not circ) (= "CIRCLE" (cdr (assoc 0 ed)))) (setq circ ed))
          ((and (= "ATTDEF" (cdr (assoc 0 ed))) (= 0 (logand 2 (cdr (assoc 70 ed))))) (setq atts (cons ed atts)))
          ((= "LINE" (cdr (assoc 0 ed))) (setq pts (cons (cdr (assoc 10 ed)) (cons (cdr (assoc 11 ed)) pts))))
          ((= "LWPOLYLINE" (cdr (assoc 0 ed)))
           (foreach g ed (if (= 10 (car g)) (setq pts (cons (cdr g) pts)))))))
  (if (setq atts (reverse atts))
    (progn
      (setq k (/ h (cdr (assoc 40 (car atts))))
            off (_tdv-sub (_tdv-p2 (cond (circ (cdr (assoc 10 circ)))
                                         ((or (/= 0 (_tdv-g 72 (car atts) 0)) (/= 0 (_tdv-g 74 (car atts) 0))) (cdr (assoc 11 (car atts))))
                                         (T (cdr (assoc 10 (car atts))))))
                          base))
      (list k (if circ (* k (cdr (assoc 40 circ))) (* 1.5 h)) off base atts
            (mapcar '(lambda (p) (_tdv-sub (_tdv-sub (_tdv-p2 p) base) off)) pts)))))

;; create a bubble block when the drawing has none (shape from the user's drawing):
;;   circle radius R + 4 cross lines L long outside the circle (top, bottom, left, right)
;;   + grid-name attribute (tag GRID, Arial, height H, middle centre). Base point = circle centre,
;;   everything on layer 0 / ByLayer so the bubble takes the colour of A-SYMBOL.
;;   Never replaces an existing block: returns T if created, nil if a block with that name already exists.
(defun _tdv-mkblock (bn r len th)
  (if (not (tblsearch "BLOCK" bn))
    (progn
      (if (not (tblsearch "STYLE" "Arial"))          ; office text style (02_fonts)
        (entmake '((0 . "STYLE") (100 . "AcDbSymbolTableRecord") (100 . "AcDbTextStyleTableRecord")
                   (2 . "Arial") (70 . 0) (40 . 0.0) (41 . 1.0) (50 . 0.0) (71 . 0) (42 . 2.5)
                   (3 . "arial.ttf") (4 . ""))))
      (entmake (list '(0 . "BLOCK") (cons 2 bn) '(70 . 2) '(10 0.0 0.0 0.0)))
      (entmake (list '(0 . "CIRCLE") '(8 . "0") '(10 0.0 0.0 0.0) (cons 40 r)))
      (if (> len 0)
        (foreach d '((0 1) (0 -1) (-1 0) (1 0))
          (entmake (list '(0 . "LINE") '(8 . "0")
                         (list 10 (* r (car d)) (* r (cadr d)) 0.0)
                         (list 11 (* (+ r len) (car d)) (* (+ r len) (cadr d)) 0.0)))))
      (entmake (list '(0 . "ATTDEF") '(100 . "AcDbEntity") '(8 . "0") '(100 . "AcDbText") '(10 0.0 0.0 0.0) (cons 40 th)
                     '(1 . "") '(7 . "Arial") '(41 . 1.0) '(72 . 1) '(11 0.0 0.0 0.0)
                     '(100 . "AcDbAttributeDefinition") '(3 . "GRID NAME") '(2 . "GRID") '(70 . 0) '(74 . 2)))
      (if (entmake '((0 . "ENDBLK"))) T))))

(defun _tdv-rot (p a) (list (- (* (car p) (cos a)) (* (cadr p) (sin a))) (+ (* (car p) (sin a)) (* (cadr p) (cos a)))))

;; how far the bubble (rotated by A) reaches from its circle centre towards direction IN (paper mm)
(defun _tdv-reach (bi a in / d)
  (setq d (nth 1 bi))
  (foreach q (nth 5 bi) (setq d (max d (_tdv-dot (_tdv-rot (_tdv-mul q (nth 0 bi)) a) in))))
  d)

;; insert one bubble with its circle centre at C (paper space), block rotated by A (radians),
;; name in the first attribute; the attribute texts stay upright
(defun _tdv-insert (c name vph bi a / k ins base first)
  (setq k (nth 0 bi) base (nth 3 bi)
        ins (_tdv-sub c (_tdv-rot (_tdv-mul (nth 2 bi) k) a)) first T)
  (entmake (list '(0 . "INSERT") '(100 . "AcDbEntity") '(8 . "A-SYMBOL") '(100 . "AcDbBlockReference") '(66 . 1)
                 (cons 2 (_tdv-cfg "BLOCK")) (list 10 (car ins) (cadr ins) 0.0) (cons 41 k) (cons 42 k) (cons 43 k)
                 (cons 50 a) (list -3 (list "AV_TDV" (cons 1000 vph)))))
  (foreach a2 (nth 4 bi)
    (entmake (list '(0 . "ATTRIB") '(100 . "AcDbEntity")
                   (cons 8 (if (= "0" (cdr (assoc 8 a2))) "A-SYMBOL" (cdr (assoc 8 a2)))) '(100 . "AcDbText")
                   (append '(10) (_tdv-add ins (_tdv-rot (_tdv-mul (_tdv-sub (cdr (assoc 10 a2)) base) k) a)) '(0.0))
                   (cons 40 (* k (cdr (assoc 40 a2)))) (cons 1 (if first name (_tdv-g 1 a2 "")))
                   (cons 50 (_tdv-g 50 a2 0.0)) (cons 41 (_tdv-g 41 a2 1.0)) (cons 51 (_tdv-g 51 a2 0.0))
                   (cons 7 (_tdv-g 7 a2 "Standard")) (cons 72 (_tdv-g 72 a2 0))
                   (append '(11) (_tdv-add ins (_tdv-rot (_tdv-mul (_tdv-sub (_tdv-g 11 a2 '(0 0 0)) base) k) a)) '(0.0))
                   '(100 . "AcDbAttribute") (cons 2 (cdr (assoc 2 a2))) (cons 70 (_tdv-g 70 a2 0)) (cons 74 (_tdv-g 74 a2 0))))
    (setq first nil))
  (entmake '((0 . "SEQEND") (100 . "AcDbEntity") (8 . "A-SYMBOL"))))

;; remove the bubbles TDV placed earlier for this viewport (only objects tagged AV_TDV + this handle)
(defun _tdv-clear (vph / ss i e n)
  (setq n 0)
  (if (setq ss (ssget "_X" (list (cons 410 (getvar "CTAB")) '(-3 ("AV_TDV")))))
    (repeat (setq i (sslength ss))
      (setq e (ssname ss (setq i (1- i))))
      (if (= vph (cdr (assoc 1000 (cdr (cadr (assoc -3 (entget e '("AV_TDV"))))))))
        (progn (if (= "INSERT" (cdr (assoc 0 (entget e)))) (setq n (1+ n))) (entdel e)))))
  n)

;; ------------------------------------------------------------ one viewport --
;; returns (placed unnamed replaced)
(defun _tdv-dovp (vp grids bi / ed vph poly froz gap sides u n pa pb cuts dir pt side placed unnamed old s rot reach)
  (setq ed (entget vp) vph (cdr (assoc 5 ed)) poly (_tdv-poly ed)
        gap (atof (_tdv-cfg "GAP")) sides (strcase (_tdv-cfg "SIDES")) placed 0 unnamed 0)
  ;; layers frozen in this viewport (VP freeze)
  (foreach g ed (if (= 341 (car g)) (setq froz (cons (strcase (cdr (assoc 2 (entget (cdr g))))) froz))))
  (setq old (_tdv-clear vph))
  (foreach g grids
    (if (not (member (strcase (nth 4 g)) froz))
      (progn
        (setq u (car g) n (list (- (cadr u)) (car u))
              pa (_tdv-m2p ed (_tdv-add (_tdv-mul n (cadr g)) (_tdv-mul u (caddr g))))
              pb (_tdv-m2p ed (_tdv-add (_tdv-mul n (cadr g)) (_tdv-mul u (cadddr g))))
              dir (_tdv-unit (_tdv-sub pb pa)))
        (if (setq cuts (_tdv-cuts pa pb poly))
          ;; each end of the grid that lies outside the viewport gets a bubble where the line leaves it
          (foreach e (list (list (not (_tdv-inside pa poly)) (apply 'min cuts) (_tdv-mul dir -1.0))
                           (list (not (_tdv-inside pb poly)) (apply 'max cuts) dir))
            (if (car e)
              (progn
                (setq pt (_tdv-add pa (_tdv-mul (_tdv-sub pb pa) (cadr e))) s (caddr e)
                      side (if (>= (abs (car s)) (abs (cadr s))) (if (> (car s) 0) "R" "L") (if (> (cadr s) 0) "T" "B")))
                (if (vl-string-search side sides)
                  (progn
                    ;; block rotation for this side; the bubble is pushed out so that the part of the block
                    ;; nearest the viewport (circle, or a stub line) ends exactly at the end of the leader line
                    (setq rot (* pi (/ (atof (_tdv-cfg (strcat "ROT_" side))) 180.0))
                          reach (_tdv-reach bi rot (_tdv-mul s -1.0)))
                    (if (and (= "Y" (strcase (_tdv-cfg "LEADER"))) (> gap 0))
                      (entmake (list '(0 . "LINE") '(8 . "A-AXIS") (append '(10) pt '(0.0))
                                     (append '(11) (_tdv-add pt (_tdv-mul s gap)) '(0.0))
                                     (list -3 (list "AV_TDV" (cons 1000 vph))))))
                    (_tdv-insert (_tdv-add pt (_tdv-mul s (+ gap reach))) (nth 5 g) vph bi rot)
                    (setq placed (1+ placed))
                    (if (= "?" (nth 5 g)) (setq unnamed (1+ unnamed))))))))))))
  (list placed unnamed old))

;; ----------------------------------------------------------------- the run --
;; XN = grid xref name, SS = selection set of viewports (a polygonal viewport may come in as its clip outline)
(defun tdv-run (xn ss / msg bi grids vps i e ed v r tot s names nvp)
  (if (not *tdv-cfg*) (_tdv-load))
  (setq tot 0 nvp 0)
  (cond
    ((not (tblsearch "BLOCK" (_tdv-cfg "BLOCK")))
     (_tdv-say (strcat "TDV: block " (_tdv-cfg "BLOCK") " is not in this drawing.\nInsert it once from the company"
                       " library (06_symbols), or let TDV create a simple one (Create block).")))
    ((setq msg (vl-some '(lambda (ln / l)
                           (cond ((not (setq l (tblsearch "LAYER" ln))) (strcat "layer " ln " is missing - run OFFICE-LAYERS first"))
                                 ((= 4 (logand 4 (cdr (assoc 70 l)))) (strcat "layer " ln " is locked - unlock it first"))))
                        '("A-SYMBOL" "A-AXIS")))
     (_tdv-say (strcat "TDV: " msg ".")))
    ((not (setq bi (_tdv-binfo (_tdv-cfg "BLOCK") (atof (_tdv-cfg "HEIGHT")))))
     (_tdv-say (strcat "TDV: block " (_tdv-cfg "BLOCK") " has no attribute for the grid name.")))
    ((not (_tdv-loaded xn)) (_tdv-say (strcat "TDV: xref " xn " is not loaded - reload it in the XREF palette.")))
    ((= 0 (_tdv-scan xn)) (_tdv-say (strcat "TDV: xref " xn " is not placed in model space.")))
    (T
     ;; 1. the grid lines of the xref, named from their bubbles / texts
     (setq grids (mapcar '(lambda (g) (append g (list (cond ((_tdv-name g *tdv-bubs*)) ((_tdv-name g *tdv-txts*)) ("?")))))
                         (_tdv-grids *tdv-lines*)))
     (setq names "")
     (foreach g (vl-sort grids '(lambda (a b) (< (nth 5 a) (nth 5 b)))) (setq names (strcat names " " (nth 5 g))))
     (_tdv-say (strcat "Xref " xn ", grid layer " (_tdv-cfg "LAYER") ": " (itoa (length grids)) " grid line(s):" names))
     (if (not grids)
       (progn
         (if (> *tdv-hid* 0)
           (_tdv-say (strcat "TDV: " (itoa *tdv-hid*) " line(s) on that layer are on a frozen or off layer - turn it on.")))
         (if (> *tdv-aec* 0)
           (_tdv-say (strcat "TDV: the xref holds " (itoa *tdv-aec*) " ACA object(s) (e.g. column grids). These are not"
                             " read - use Export to AutoCAD on the grid drawing first.")))
         (_tdv-say "Layers with lines in this xref:")
         (foreach l (vl-sort *tdv-lc* '(lambda (a b) (> (cdr a) (cdr b))))
           (_tdv-say (strcat "    " (car l) "  (" (itoa (cdr l)) ")")))
         (_tdv-say "Choose the grid layer in the TDV dialog (or -TDV > Settings > Layer)."))
       (progn
         ;; 2. viewports (a clip outline stands for its viewport)
         (repeat (setq i (sslength ss))
           (setq e (ssname ss (setq i (1- i))) ed (entget e) v nil)
           (if (= "VIEWPORT" (cdr (assoc 0 ed))) (setq v e)
             (foreach g ed (if (and (= 330 (car g)) (= "VIEWPORT" (cdr (assoc 0 (entget (cdr g)))))) (setq v (cdr g)))))
           (if (and v (not (member v vps))) (setq vps (cons v vps))))
         ;; 3. place the bubbles, viewport by viewport, as one UNDO step
         (regapp "AV_TDV")
         (command "_.UNDO" "_BE") (setq *tdv-undo* T)
         (foreach v vps
           (setq ed (entget v))
           (cond
             ((= 1 (_tdv-g 69 ed 0)) nil)                                  ; the sheet itself
             ((not (_tdv-plan ed))
              (_tdv-say (strcat "  Viewport " (cdr (assoc 5 ed)) ": not a plan view - skipped")))
             (T
              (setq r (_tdv-dovp v grids bi) tot (+ tot (car r)) nvp (1+ nvp)
                    s (/ (cdr (assoc 41 ed)) (cdr (assoc 45 ed))))
              (_tdv-say (strcat "  Viewport " (cdr (assoc 5 ed))
                                (if (< s 1) (strcat " (1:" (rtos (/ 1.0 s) 2 0) ")") (strcat " (" (rtos s 2 2) ":1)"))
                                ": " (itoa (car r)) " bubble(s)"
                                (if (> (cadr r) 0) (strcat ", " (itoa (cadr r)) " without a name (?)") "")
                                (if (> (caddr r) 0) (strcat ", " (itoa (caddr r)) " old TDV bubble(s) replaced") ""))))))
         (command "_.UNDO" "_E") (setq *tdv-undo* nil)
         (_tdv-set "XREF" xn) (_tdv-save)
         (cond
           ((= nvp 0) (_tdv-say "TDV: no plan viewport selected - nothing placed."))
           ((= tot 0) (_tdv-say "TDV: 0 bubbles - no grid line leaves these viewports through their edges.\nCheck that the viewports show this xref's grid, and the grid layer."))
           (T (_tdv-say (strcat "TDV: done - " (itoa tot) " bubble(s) placed. Undo = one step."))))))))
  tot)

;; ---------------------------------------------------------- user prompts --
;; pick a line of the grid xref through a viewport: returns (xref-name layer) or nil
(defun _tdv-pick ( / s x)
  (if (= 1 (getvar "CVPORT")) (command "_.MSPACE"))
  (setq s (nentsel "\nPick a grid line of the xref (inside a viewport): "))
  (if (/= 1 (getvar "CVPORT")) (command "_.PSPACE"))
  (if (= 4 (length s))
    (foreach c (cadddr s)                     ; containers, innermost first
      (if (and (not x) (= "INSERT" (cdr (assoc 0 (entget c)))) (_tdv-isxref (cdr (assoc 2 (entget c)))))
        (setq x (cdr (assoc 2 (entget c)))))))
  (cond ((and s x) (list x (cdr (assoc 8 (entget (car s))))))
        (s (princ "\n  That object is not part of an xref.") nil)))

;; pick (or type) the distance from the viewport edge to the grid head, in paper space
(defun _tdv-pickgap ( / d)
  (if (/= 1 (getvar "CVPORT")) (command "_.PSPACE"))
  (initget 4)
  (if (setq d (getdist (strcat "\nDistance from the viewport edge to the grid head - pick two points or type it <"
                               (_tdv-cfg "GAP") ">: ")))
    (_tdv-set "GAP" (rtos d 2 2))))

;; --- dialog (full AutoCAD) ---
(defun _tdv-dcl ( / fn f)
  (setq fn (vl-filename-mktemp "tdv" nil ".dcl"))
  (if (setq f (open fn "w"))
    (progn
      (foreach l
        '("tdv : dialog { label = \"TDV - grid bubbles at viewport edges\";"
          "  : boxed_column { label = \"Grid\";"
          "    : popup_list { key = \"xref\"; label = \"Grid xref:\"; width = 60; }"
          "    : popup_list { key = \"layer\"; label = \"Grid layer:\"; width = 60; }"
          "    : row { : button { key = \"pick\"; label = \"Pick a grid line <\"; fixed_width = true; }"
          "            : text { key = \"info\"; width = 44; } }"
          "  }"
          "  : boxed_column { label = \"Bubbles\";"
          "    : row { : edit_box { key = \"block\"; label = \"Bubble block:\"; edit_width = 20; }"
          "            : button { key = \"mk\"; label = \"Create block\"; fixed_width = true; } }"
          "    : row { : text { label = \"New block shape:\"; fixed_width = true; }"
          "            : edit_box { key = \"br\"; label = \"circle R\"; edit_width = 5; }"
          "            : edit_box { key = \"bl\"; label = \"cross lines\"; edit_width = 5; }"
          "            : edit_box { key = \"bt\"; label = \"text height\"; edit_width = 5; } }"
          "    : boxed_row { label = \"Sides that get bubbles, and block rotation on each side (degrees)\";"
          "      : column { : toggle { key = \"sT\"; label = \"Top\"; }    : edit_box { key = \"rT\"; edit_width = 6; } }"
          "      : column { : toggle { key = \"sB\"; label = \"Bottom\"; } : edit_box { key = \"rB\"; edit_width = 6; } }"
          "      : column { : toggle { key = \"sL\"; label = \"Left\"; }   : edit_box { key = \"rL\"; edit_width = 6; } }"
          "      : column { : toggle { key = \"sR\"; label = \"Right\"; }  : edit_box { key = \"rR\"; edit_width = 6; } } }"
          "    : row { : edit_box { key = \"gap\"; label = \"Distance viewport edge to grid head (mm):\"; edit_width = 6; }"
          "            : button { key = \"pgap\"; label = \"Pick <\"; fixed_width = true; }"
          "            : edit_box { key = \"height\"; label = \"Text height (mm):\"; edit_width = 6; } }"
          "    : toggle { key = \"leader\"; label = \"Short line from the viewport edge to the bubble\"; }"
          "  }"
          "  : text { key = \"msg\"; width = 64; }"
          "  : row { : button { key = \"all\"; label = \"All viewports on this layout\"; is_default = true; }"
          "          : button { key = \"sel\"; label = \"Select viewports <\"; }"
          "          : button { key = \"cancel\"; label = \"Cancel\"; is_cancel = true; } }"
          "}")
        (write-line l f))
      (close f)
      fn)))

;; fill the layer drop-down for the chosen xref: layers holding lines, most lines first
(defun _tdv-dlg-lay ( / xn i sel)
  (setq xn (nth (atoi (get_tile "xref")) *tdv-xl*) *tdv-dl* nil)
  (set_tile "msg" "")
  (cond
    ((not (_tdv-loaded xn)) (set_tile "info" "Not loaded - reload it in the XREF palette."))
    ((= 0 (_tdv-scan xn)) (set_tile "info" "Not placed in model space."))
    (T
     (setq *tdv-dl* (vl-sort *tdv-lc* '(lambda (a b) (> (cdr a) (cdr b)))))
     (set_tile "info" (cond (*tdv-dl* (strcat (itoa (length *tdv-dl*)) " layer(s) with lines"))
                            ((> *tdv-aec* 0) "Only ACA objects - Export to AutoCAD first.")
                            (T "No lines found in this xref.")))))
  (start_list "layer")
  (if *tdv-dl*
    (foreach l *tdv-dl* (add_list (strcat (_tdv-short (car l)) "     (" (itoa (cdr l)) " lines)")))
    (add_list "-"))
  (end_list)
  ;; preselect the layer that matches the saved setting, else the one with most lines
  (setq i 0)
  (foreach l *tdv-dl*
    (if (and (not sel) (wcmatch (strcase (car l)) (strcase (_tdv-cfg "LAYER")))) (setq sel i))
    (setq i (1+ i)))
  (set_tile "layer" (itoa (cond (sel) (0)))))

;; keep what was typed (before picking on screen)
(defun _tdv-dlg-keep ( / g h sd)
  (setq *tdv-dx* (nth (atoi (get_tile "xref")) *tdv-xl*)
        sd (apply 'strcat (mapcar '(lambda (k) (if (= "1" (get_tile (strcat "s" k))) k "")) '("T" "B" "L" "R"))))
  (if (/= "" (get_tile "block")) (_tdv-set "BLOCK" (get_tile "block")))
  (if (and (setq g (distof (get_tile "br"))) (> g 0)) (_tdv-set "BRAD" (rtos g 2 2)))
  (if (and (setq g (distof (get_tile "bl"))) (>= g 0)) (_tdv-set "BLINE" (rtos g 2 2)))
  (if (and (setq g (distof (get_tile "bt"))) (> g 0)) (_tdv-set "BTXT" (rtos g 2 2)))
  (if (/= "" sd) (_tdv-set "SIDES" sd))
  (if (setq g (distof (get_tile "gap"))) (_tdv-set "GAP" (rtos (abs g) 2 2)))
  (if (and (setq h (distof (get_tile "height"))) (> h 0)) (_tdv-set "HEIGHT" (rtos h 2 2)))
  (foreach k '("T" "B" "L" "R")
    (if (setq g (distof (get_tile (strcat "r" k)))) (_tdv-set (strcat "ROT_" k) (rtos g 2 2))))
  (_tdv-set "LEADER" (if (= "1" (get_tile "leader")) "Y" "N")))

;; "Create block" button: make the bubble block named in the Block box (never replaces an existing one)
(defun _tdv-dlg-mk ( / bn r l h)
  (setq bn (vl-string-trim " " (get_tile "block"))
        r (distof (get_tile "br")) l (distof (get_tile "bl")) h (distof (get_tile "bt")))
  (cond
    ((= bn "") (set_tile "msg" "Type a name for the new block first."))
    ((tblsearch "BLOCK" bn) (set_tile "msg" (strcat "Block " bn " is already in this drawing - not changed.")))
    ((or (not r) (<= r 0)) (set_tile "msg" "Circle R must be a number above 0."))
    ((or (not l) (< l 0)) (set_tile "msg" "Cross lines must be 0 or more."))
    ((or (not h) (<= h 0)) (set_tile "msg" "Text height must be a number above 0."))
    ((_tdv-mkblock bn r l h)
     (_tdv-set "BRAD" (rtos r 2 2)) (_tdv-set "BLINE" (rtos l 2 2)) (_tdv-set "BTXT" (rtos h 2 2))
     (set_tile "msg" (strcat "Block " bn " created: circle R" (rtos r 2 1) ", cross lines " (rtos l 2 1)
                             ", name " (rtos h 2 1) " high (Arial). Printed size follows Text height.")))
    (T (set_tile "msg" "Could not create the block."))))

;; check the dialog values; store them and return T, or show what is wrong and return nil
(defun _tdv-dlg-store ( / xn g h sd)
  (setq xn (nth (atoi (get_tile "xref")) *tdv-xl*) g (distof (get_tile "gap")) h (distof (get_tile "height"))
        sd (apply 'strcat (mapcar '(lambda (k) (if (= "1" (get_tile (strcat "s" k))) k "")) '("T" "B" "L" "R"))))
  (cond
    ((not (_tdv-loaded xn)) (set_tile "msg" (strcat xn " is not loaded - reload it first.")) nil)
    ((not *tdv-dl*) (set_tile "msg" "No lines found in this xref - choose another xref.") nil)
    ((not (tblsearch "BLOCK" (get_tile "block")))
     (set_tile "msg" (strcat "Block " (get_tile "block") " is not in this drawing - click Create block, or insert it once.")) nil)
    ((or (not g) (< g 0)) (set_tile "msg" "Gap must be a number (mm).") nil)
    ((or (not h) (<= h 0)) (set_tile "msg" "Text height must be a number above 0.") nil)
    ((= sd "") (set_tile "msg" "Tick at least one side.") nil)
    ((vl-some '(lambda (k) (not (distof (get_tile (strcat "r" k))))) '("T" "B" "L" "R"))
     (set_tile "msg" "Each rotation must be a number of degrees (0, 90, 180, 270 ...).") nil)
    (T
     (setq *tdv-dx* xn)
     (foreach k '("T" "B" "L" "R") (_tdv-set (strcat "ROT_" k) (rtos (distof (get_tile (strcat "r" k))) 2 2)))
     (_tdv-set "LAYER" (_tdv-pat (car (nth (atoi (get_tile "layer")) *tdv-dl*))))
     (_tdv-set "BLOCK" (get_tile "block")) (_tdv-set "SIDES" sd) (_tdv-set "GAP" (rtos g 2 2))
     (_tdv-set "HEIGHT" (rtos h 2 2)) (_tdv-set "LEADER" (if (= "1" (get_tile "leader")) "Y" "N"))
     T)))

;; the dialog: returns "ALL" / "SEL" (xref in *tdv-dx*), nil = cancelled, NODCL = no dialogs here
(defun _tdv-dialog ( / dcl id act p)
  (setq *tdv-xl* (_tdv-xreflist))
  (cond
    ((not *tdv-xl*) (_tdv-say "TDV: no xref is attached to this drawing - attach the grid xref first.") nil)
    ((or (not (setq dcl (_tdv-dcl))) (< (setq id (load_dialog dcl)) 0)) 'NODCL)
    (T
     (if (not (member *tdv-dx* *tdv-xl*))
       (setq *tdv-dx* (cond ((vl-some '(lambda (b) (if (= (strcase b) (strcase (_tdv-cfg "XREF"))) b)) *tdv-xl*))
                            ((car *tdv-xl*)))))
     (setq act 3)
     (while (member act '(3 4))                 ; 3 = pick a grid line, 4 = pick the distance: reopen after
       (if (not (new_dialog "tdv" id))
         (setq act -1)
         (progn
           (start_list "xref")
           (foreach b *tdv-xl* (add_list (strcat b (if (_tdv-loaded b) "" "     (not loaded)"))))
           (end_list)
           (set_tile "xref" (itoa (vl-position *tdv-dx* *tdv-xl*)))
           (_tdv-dlg-lay)
           (set_tile "block" (_tdv-cfg "BLOCK"))
           (set_tile "br" (_tdv-cfg "BRAD"))
           (set_tile "bl" (_tdv-cfg "BLINE"))
           (set_tile "bt" (_tdv-cfg "BTXT"))
           (if (not (tblsearch "BLOCK" (_tdv-cfg "BLOCK")))
             (set_tile "msg" (strcat "Block " (_tdv-cfg "BLOCK") " is not in this drawing - click Create block to make one.")))
           (action_tile "mk" "(_tdv-dlg-mk)")
           (foreach k '("T" "B" "L" "R")
             (set_tile (strcat "s" k) (if (vl-string-search k (strcase (_tdv-cfg "SIDES"))) "1" "0"))
             (set_tile (strcat "r" k) (_tdv-cfg (strcat "ROT_" k))))
           (set_tile "gap" (_tdv-cfg "GAP"))
           (set_tile "height" (_tdv-cfg "HEIGHT"))
           (set_tile "leader" (if (= "Y" (strcase (_tdv-cfg "LEADER"))) "1" "0"))
           (action_tile "xref" "(_tdv-dlg-lay)")
           (action_tile "pick" "(_tdv-dlg-keep) (done_dialog 3)")
           (action_tile "pgap" "(_tdv-dlg-keep) (done_dialog 4)")
           (action_tile "all" "(if (_tdv-dlg-store) (done_dialog 1))")
           (action_tile "sel" "(if (_tdv-dlg-store) (done_dialog 2))")
           (action_tile "cancel" "(done_dialog 0)")
           (setq act (start_dialog))
           ;; "Pick a grid line": pick on screen, then reopen the dialog with that xref and layer
           (if (and (= act 3) (setq p (_tdv-pick)))
             (progn
               (setq *tdv-dx* (car p))
               (_tdv-set "LAYER" (_tdv-pat (cadr p)))
               (if (not (member *tdv-dx* *tdv-xl*)) (setq *tdv-xl* (append *tdv-xl* (list *tdv-dx*))))))
           ;; "Pick <" distance: two points on the sheet, then reopen the dialog with that distance
           (if (= act 4) (_tdv-pickgap)))))
     (unload_dialog id)
     (cond ((= act 1) "ALL") ((= act 2) "SEL") ((= act -1) 'NODCL)))))

;; --- command line (-TDV, core console) ---
(defun _tdv-settings ( / k v)
  (while
    (progn
      (princ (strcat "\nTDV settings: Layer=" (_tdv-cfg "LAYER") "  Block=" (_tdv-cfg "BLOCK") "  Sides=" (_tdv-cfg "SIDES")
                     "  Gap=" (_tdv-cfg "GAP") "  Leader=" (_tdv-cfg "LEADER") "  Height=" (_tdv-cfg "HEIGHT")
                     "  Rotation T/B/L/R=" (_tdv-cfg "ROT_T") "/" (_tdv-cfg "ROT_B") "/" (_tdv-cfg "ROT_L") "/" (_tdv-cfg "ROT_R")))
      (initget "Layer Block Sides Rotation Gap Leader Height eXit")
      (setq k (getkword "\nChange [Layer/Block/Sides/Rotation/Gap/Leader/Height/eXit] <eXit>: "))
      (and k (/= k "eXit")))
    (cond
      ((= k "Layer")
       (setq v (getstring T (strcat "\nGrid line layer(s) in the xref, wildcards ok <" (_tdv-cfg "LAYER") ">: ")))
       (if (/= v "") (_tdv-set "LAYER" v)))
      ((= k "Block")
       (setq v (getstring T (strcat "\nBubble block name <" (_tdv-cfg "BLOCK") ">: ")))
       (if (/= v "") (_tdv-set "BLOCK" v)))
      ((= k "Sides")
       (setq v (strcase (getstring (strcat "\nSides that get bubbles, any of T B L R <" (_tdv-cfg "SIDES") ">: "))))
       (if (and (/= v "") (wcmatch v "~*[~TBLR]*")) (_tdv-set "SIDES" v)))
      ((= k "Rotation")
       (foreach sd '(("T" . "top") ("B" . "bottom") ("L" . "left") ("R" . "right"))
         (if (setq v (getreal (strcat "\nBlock rotation on the " (cdr sd) " side, degrees <" (_tdv-cfg (strcat "ROT_" (car sd))) ">: ")))
           (_tdv-set (strcat "ROT_" (car sd)) (rtos v 2 2)))))
      ((= k "Gap") (_tdv-pickgap))
      ((= k "Leader")
       (initget "Yes No")
       (if (setq v (getkword (strcat "\nDraw a short line from the edge to the bubble [Yes/No] <" (_tdv-cfg "LEADER") ">: ")))
         (_tdv-set "LEADER" (substr v 1 1))))
      ((= k "Height")
       (initget 6)
       (if (setq v (getreal (strcat "\nPrinted grid-name height, mm <" (_tdv-cfg "HEIGHT") ">: ")))
         (_tdv-set "HEIGHT" (rtos v 2 2))))))
  (_tdv-save))

;; ask for the grid xref: name, number from the list, Pick, Settings, or Enter = last used
(defun _tdv-askxref ( / xl i def ans x done)
  (if (not (setq xl (_tdv-xreflist)))
    (progn (_tdv-say "TDV: no xref is attached to this drawing - attach the grid xref first.") nil)
    (progn
      (princ "\nXrefs in this drawing:")
      (setq i 0)
      (foreach b xl (princ (strcat "\n  " (itoa (setq i (1+ i))) ". " b (if (_tdv-loaded b) "" "   (not loaded)"))))
      (setq def (_tdv-cfg "XREF"))
      (while (not done)
        (setq ans (vl-string-trim " " (getstring T (strcat "\nGrid xref name or number [Pick/Settings]"
                                                           (if (/= def "") (strcat " <" def ">") "") ": "))))
        (cond
          ((and (= ans "") (= def "")) (setq done T))                       ; nothing chosen -> stop
          ((wcmatch (strcase ans) "P,PICK")
           (if (setq ans (_tdv-pick)) (progn (setq x (car ans) done T) (_tdv-set "LAYER" (_tdv-pat (cadr ans))))))
          ((wcmatch (strcase ans) "S,SETTINGS") (_tdv-settings))
          (T
           (if (= ans "") (setq ans def))
           (if (and (> (atoi ans) 0) (<= (atoi ans) (length xl)) (= ans (itoa (atoi ans)))) (setq ans (nth (1- (atoi ans)) xl)))
           (setq ans (vl-some '(lambda (b) (if (= (strcase b) (strcase ans)) b)) xl))
           (cond ((not ans) (princ "\n  No xref with that name - type a name or number from the list."))
                 ((not (_tdv-loaded ans)) (princ (strcat "\n  " ans " is not loaded - reload it in the XREF palette first.")))
                 (T (setq x ans done T))))))
      x)))

;; ---------------------------------------------------------------- commands --
(defun _tdv-main (usedlg / *error* oldecho mode ss d)
  (defun *error* (msg)
    (if *tdv-undo* (progn (command-s "_.UNDO" "_E") (setq *tdv-undo* nil)))
    (if oldecho (setvar "CMDECHO" oldecho))
    (if (not (wcmatch (strcase msg) "*CANCEL*,*QUIT*,*EXIT*"))
      (progn (princ (strcat "\nTDV error: " msg)) (if (_tdv-gui) (alert (strcat "TDV stopped with an error:\n" msg)))))
    (princ))
  (setq oldecho (getvar "CMDECHO") *tdv-rep* "")
  (setvar "CMDECHO" 0)
  (if (= 1 (getvar "TILEMODE"))
    (_tdv-say "TDV: open a layout tab first - the bubbles go in paper space.")
    (progn
      (_tdv-load)
      (setq mode (if (and usedlg (_tdv-gui)) (_tdv-dialog) 'NODCL))
      ;; command-line version (-TDV, core console, or no dialog available)
      (if (eq mode 'NODCL)
        (if (setq *tdv-dx* (_tdv-askxref))
          (progn
            ;; no bubble block in the drawing: offer to create a simple one
            (if (not (tblsearch "BLOCK" (_tdv-cfg "BLOCK")))
              (progn
                (initget "Yes No")
                (if (/= "No" (getkword (strcat "\nBlock " (_tdv-cfg "BLOCK") " is not in this drawing. Create one? [Yes/No] <Yes>: ")))
                  (progn
                    (initget 6)
                    (if (setq d (getreal (strcat "\nCircle radius <" (_tdv-cfg "BRAD") ">: "))) (_tdv-set "BRAD" (rtos d 2 2)))
                    (initget 4)
                    (if (setq d (getreal (strcat "\nCross lines outside the circle (0 = none) <" (_tdv-cfg "BLINE") ">: "))) (_tdv-set "BLINE" (rtos d 2 2)))
                    (initget 6)
                    (if (setq d (getreal (strcat "\nGrid-name text height <" (_tdv-cfg "BTXT") ">: "))) (_tdv-set "BTXT" (rtos d 2 2)))
                    (if (_tdv-mkblock (_tdv-cfg "BLOCK") (atof (_tdv-cfg "BRAD")) (atof (_tdv-cfg "BLINE")) (atof (_tdv-cfg "BTXT")))
                      (_tdv-say (strcat "Block " (_tdv-cfg "BLOCK") " created: circle R" (_tdv-cfg "BRAD") ", cross lines "
                                        (_tdv-cfg "BLINE") ", name " (_tdv-cfg "BTXT") " high (Arial).")))))))
            (if (/= 1 (getvar "CVPORT")) (command "_.PSPACE"))
            (princ "\nSelect viewports <Enter = all viewports on this layout>: ")
            (setq mode (if (setq ss (ssget '((0 . "VIEWPORT,LWPOLYLINE,POLYLINE,CIRCLE")))) "SS" "ALL")))
          (setq mode nil)))
      (cond
        ((not mode) (if (= *tdv-rep* "") (princ "\nTDV: cancelled - nothing changed.")))
        (T
         (if (/= 1 (getvar "CVPORT")) (command "_.PSPACE"))
         (if (= mode "SEL")
           (progn (princ "\nSelect viewports: ") (setq ss (ssget '((0 . "VIEWPORT,LWPOLYLINE,POLYLINE,CIRCLE"))))))
         (if (= mode "ALL") (setq ss (ssget "_X" (list '(0 . "VIEWPORT") (cons 410 (getvar "CTAB"))))))
         (if ss (tdv-run *tdv-dx* ss) (_tdv-say "TDV: no viewport selected - nothing changed."))))))
  ;; show the result in a message box, so it cannot be missed
  (if (and (_tdv-gui) (/= *tdv-rep* "")) (alert *tdv-rep*))
  (setvar "CMDECHO" oldecho)
  (princ))

(defun c:TDV () (_tdv-main T))        ; dialog with drop-down lists
(defun c:-TDV () (_tdv-main nil))     ; command line only

(princ "\ngrid-viewport.lsp loaded - type TDV (dialog) or -TDV (command line) for grid bubbles at viewport edges.")
(princ)
