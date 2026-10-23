;;; ------------------------------------------------------------
;;; Command: EDGEEXPORT  -  export aisle edge lines (the green traffic outlines) as straight segments, MODEL coords
;;; Modifies drawing: NO (read-only). Runs in accoreconsole.
;;; Looks inside model-space block inserts whose name matches *PE-PATTERN* (default "giao thong*"),
;;; and at model-space objects on layers matching *PE-LAYERS* (default none). Polylines are split into
;;; vertex-to-vertex segments (arc bulges are treated as chords - fine for straight aisle edges).
;;; Output: <drawing folder>\edges.csv   columns: ax,ay,bx,by,layer,source
;;; ------------------------------------------------------------
(defun _pe-xf (p ins ang sx sy / x y)
  (setq x (* sx (car p)) y (* sy (cadr p)))
  (list (+ (car ins) (- (* x (cos ang)) (* y (sin ang)))) (+ (cadr ins) (+ (* x (sin ang)) (* y (cos ang))))))
(defun _pe-seg (f a b lay src)
  (write-line (strcat (rtos (car a) 2 1) "," (rtos (cadr a) 2 1) "," (rtos (car b) 2 1) "," (rtos (cadr b) 2 1) "," lay "," src) f))
(defun _pe-ent (f ed ins ang sx sy src / typ pts n i)
  (setq typ (cdr (assoc 0 ed)))
  (cond
    ((= typ "LINE") (_pe-seg f (_pe-xf (cdr (assoc 10 ed)) ins ang sx sy) (_pe-xf (cdr (assoc 11 ed)) ins ang sx sy) (cdr (assoc 8 ed)) src))
    ((= typ "LWPOLYLINE")
     (setq pts nil)
     (foreach g ed (if (= (car g) 10) (setq pts (cons (_pe-xf (cdr g) ins ang sx sy) pts))))
     (setq pts (reverse pts) n (length pts) i 0)
     (while (< i (1- n)) (_pe-seg f (nth i pts) (nth (1+ i) pts) (cdr (assoc 8 ed)) src) (setq i (1+ i)))
     (if (and (= 1 (logand 1 (cdr (assoc 70 ed)))) (> n 2)) (_pe-seg f (last pts) (car pts) (cdr (assoc 8 ed)) src)))))
(defun _pe-walk (f bname ins ang sx sy depth / e ed)
  (setq e (tblobjname "BLOCK" bname))
  (while (setq e (entnext e))
    (setq ed (entget e))
    (if (and (= (cdr (assoc 0 ed)) "INSERT") (< depth 2))
      (_pe-walk f (cdr (assoc 2 ed)) (_pe-xf (cdr (assoc 10 ed)) ins ang sx sy) (+ ang (cdr (assoc 50 ed)))
                (* sx (cdr (assoc 41 ed))) (* sy (cdr (assoc 42 ed))) (1+ depth))
      (_pe-ent f ed ins ang sx sy bname))))
(defun c:EDGEEXPORT ( / f ss i ed pat lays n)
  (setq pat (if *PE-PATTERN* *PE-PATTERN* "giao thong*") lays *PE-LAYERS* n 0)
  (setq f (open (strcat (getvar "DWGPREFIX") "edges.csv") "w"))
  (write-line "ax,ay,bx,by,layer,source" f)
  (if (setq ss (ssget "_X" '((0 . "INSERT") (410 . "Model"))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq ed (entget (ssname ss i)) i (1+ i))
        (if (wcmatch (strcase (cdr (assoc 2 ed))) (strcase pat))
          (progn (setq n (1+ n))
            (_pe-walk f (cdr (assoc 2 ed)) (cdr (assoc 10 ed)) (cdr (assoc 50 ed)) (cdr (assoc 41 ed)) (cdr (assoc 42 ed)) 0))))))
  (if (and lays (setq ss (ssget "_X" (list '(410 . "Model") (cons 8 lays)))))
    (progn (setq i 0)
      (repeat (sslength ss) (_pe-ent f (entget (ssname ss i)) '(0 0) 0.0 1.0 1.0 "MODEL") (setq i (1+ i)))))
  (close f)
  (princ (strcat "\nEDGEEXPORT: " (itoa n) " container block(s) exported to edges.csv")) (princ))
