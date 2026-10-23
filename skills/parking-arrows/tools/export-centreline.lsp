;;; ------------------------------------------------------------
;;; Command: CLEXPORT  -  export the driving centreline as straight segments in MODEL coordinates
;;; Modifies drawing: NO (read-only). Runs in accoreconsole.
;;; The centreline layer differs per project - ASK the user (CT5 Ham 2 test: "A-Line").
;;;   (setq *CL-LAYER* "A-Line")                 layer name (wildcards ok)
;;;   (setq *CL-PATTERN* "giao thong*")          optional: only look inside these model-space block inserts
;;;                                              (nil = whole model space incl. all nested blocks)
;;; LINE, ARC, CIRCLE, LWPOLYLINE (bulges) are read; arcs/bulges are split into chords of max ~10 deg.
;;; Nested blocks are walked (up to 4 levels). Entities on layer 0 inside a block take the insert's layer.
;;; Output: <drawing folder>\centreline.csv   columns: ax,ay,bx,by,id,source
;;;   id = one number per source object (so arcs/polylines keep their pieces together)
;;; ------------------------------------------------------------
(defun _cl-xf (p ins ang sx sy / x y)
  (setq x (* sx (car p)) y (* sy (cadr p)))
  (list (+ (car ins) (- (* x (cos ang)) (* y (sin ang)))) (+ (cadr ins) (+ (* x (sin ang)) (* y (cos ang))))))
(defun _cl-out (a b src)
  (write-line (strcat (rtos (car a) 2 1) "," (rtos (cadr a) 2 1) "," (rtos (car b) 2 1) "," (rtos (cadr b) 2 1)
                      "," (itoa *cl-id*) "," src) *cl-f*)
  (setq *cl-n* (1+ *cl-n*)))
;; arc in local coords -> chords
(defun _cl-arc (c r a0 a1 xf src / n i p q da)
  (while (< a1 a0) (setq a1 (+ a1 pi pi)))
  (setq n (max 1 (fix (+ 0.999 (/ (- a1 a0) (/ pi 18.0))))) da (/ (- a1 a0) n) i 0
        p (apply xf (list (polar c a0 r))))
  (repeat n (setq i (1+ i) q (apply xf (list (polar c (+ a0 (* i da)) r)))) (_cl-out p q src) (setq p q)))
;; polyline vertex pair with bulge
(defun _cl-bulge (p1 p2 b xf src / d th r mid c a0 a1)
  (if (< (abs b) 1e-9)
    (_cl-out (apply xf (list p1)) (apply xf (list p2)) src)
    (progn
      (setq d (distance p1 p2) th (* 4.0 (atan (abs b))) r (/ d (* 2.0 (sin (/ th 2.0))))
            mid (polar p1 (angle p1 p2) (/ d 2.0))
            c (polar mid (+ (angle p1 p2) (if (> b 0) (/ pi 2.0) (/ pi -2.0))) (* r (cos (/ th 2.0)))))
      (if (> b 0) (_cl-arc c r (angle c p1) (angle c p2) xf src)
                  (_cl-arc c r (angle c p2) (angle c p1) xf src)))))
(defun _cl-ent (ed lay ins ang sx sy src / typ xf vs n i p1 p2 b cl)
  (setq typ (cdr (assoc 0 ed))
        xf (list 'lambda '(p) (list '_cl-xf 'p (list 'quote ins) ang sx sy)))
  (if (wcmatch (strcase lay) (strcase *cl-lay*))
    (progn
      (setq *cl-id* (1+ *cl-id*))
      (cond
        ((= typ "LINE") (_cl-out (_cl-xf (cdr (assoc 10 ed)) ins ang sx sy) (_cl-xf (cdr (assoc 11 ed)) ins ang sx sy) src))
        ((= typ "ARC")
         ;; mirrored inserts (sx*sy<0) reverse arc sense; chords stay correct because we transform points
         (_cl-arc (cdr (assoc 10 ed)) (cdr (assoc 40 ed)) (cdr (assoc 50 ed)) (cdr (assoc 51 ed)) xf src))
        ((= typ "CIRCLE") (_cl-arc (cdr (assoc 10 ed)) (cdr (assoc 40 ed)) 0.0 (* 2 pi) xf src))
        ((= typ "LWPOLYLINE")
         (setq vs nil cl (= 1 (logand 1 (cdr (assoc 70 ed)))))
         (foreach g ed
           (cond ((= (car g) 10) (setq vs (cons (list (cdr g) 0.0) vs)))
                 ((and (= (car g) 42) vs) (setq vs (cons (list (car (car vs)) (cdr g)) (cdr vs))))))
         (setq vs (reverse vs) n (length vs) i 0)
         (while (< i (1- n))
           (_cl-bulge (car (nth i vs)) (car (nth (1+ i) vs)) (cadr (nth i vs)) xf src) (setq i (1+ i)))
         (if (and cl (> n 2)) (_cl-bulge (car (last vs)) (car (car vs)) (cadr (last vs)) xf src)))))))
(defun _cl-walk (bname inslay ins ang sx sy depth / e ed lay)
  (setq e (tblobjname "BLOCK" bname))
  (while (setq e (entnext e))
    (setq ed (entget e) lay (cdr (assoc 8 ed)))
    (if (= lay "0") (setq lay inslay))
    (if (and (= (cdr (assoc 0 ed)) "INSERT") (< depth 4))
      (_cl-walk (cdr (assoc 2 ed)) lay (_cl-xf (cdr (assoc 10 ed)) ins ang sx sy) (+ ang (cdr (assoc 50 ed)))
                (* sx (cdr (assoc 41 ed))) (* sy (cdr (assoc 42 ed))) (1+ depth))
      (_cl-ent ed lay ins ang sx sy bname))))
(defun c:CLEXPORT ( / ss i ed nm)
  (setq *cl-lay* (if *CL-LAYER* *CL-LAYER* "A-Line") *cl-n* 0 *cl-id* 0)
  ;; optional *CL-OUT* = output file name (default centreline.csv), e.g. "ramps.csv" with *CL-LAYER* "A-Ramp*"
  (setq *cl-f* (open (strcat (getvar "DWGPREFIX") (if *CL-OUT* *CL-OUT* "centreline.csv")) "w"))
  (write-line "ax,ay,bx,by,id,source" *cl-f*)
  (if (setq ss (ssget "_X" '((410 . "Model"))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq ed (entget (ssname ss i)) i (1+ i))
        (if (= (cdr (assoc 0 ed)) "INSERT")
          (if (or (not *CL-PATTERN*) (wcmatch (strcase (cdr (assoc 2 ed))) (strcase *CL-PATTERN*)))
            (_cl-walk (cdr (assoc 2 ed)) (cdr (assoc 8 ed)) (cdr (assoc 10 ed)) (cdr (assoc 50 ed))
                      (cdr (assoc 41 ed)) (cdr (assoc 42 ed)) 0))
          (if (not *CL-PATTERN*) (_cl-ent ed (cdr (assoc 8 ed)) '(0 0) 0.0 1.0 1.0 "MODEL"))))))
  (close *cl-f*)
  (princ (strcat "\nCLEXPORT: " (itoa *cl-n*) " segments from " (itoa *cl-id*) " objects on layer " *cl-lay* " -> centreline.csv"))
  (princ))
