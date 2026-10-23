;;; ------------------------------------------------------------
;;; Command: COLEXPORT  -  export column outlines (rule 14) as bounding boxes in MODEL coordinates
;;; Modifies drawing: NO (read-only). Runs in accoreconsole.
;;;   (setq *CE-BLOCK* "CT1_Luoi cot Ham")         column grid block name (wildcards ok) - differs per project, ask/inventory
;;;   (setq *CE-LAYERS* "*S-WALL*,*COLUMN*,*COT*")  optional: layers of the column outlines
;;; Closed polylines with the short side under 3 m and the long side under 10 m are taken as columns / wall-columns. Nested blocks walked (4 levels),
;;; insert rotation and scale are applied.
;;; Output: <drawing folder>\columns.csv   columns: x0,y0,x1,y1,layer
;;; ------------------------------------------------------------
(defun _ce-xf (p ins ang sx sy / x y)
  (setq x (* sx (car p)) y (* sy (cadr p)))
  (list (+ (car ins) (- (* x (cos ang)) (* y (sin ang)))) (+ (cadr ins) (+ (* x (sin ang)) (* y (cos ang))))))
(defun _ce-walk (f bname ins ang sx sy depth / e ed xs ys p)
  (setq e (tblobjname "BLOCK" bname))
  (while (setq e (entnext e))
    (setq ed (entget e))
    (cond
      ((and (= (cdr (assoc 0 ed)) "LWPOLYLINE") (= 1 (logand 1 (cdr (assoc 70 ed))))
            (wcmatch (strcase (cdr (assoc 8 ed))) (strcase *ce-lay*)))
       (setq xs nil ys nil)
       (foreach g ed (if (= (car g) 10) (progn (setq p (_ce-xf (cdr g) ins ang sx sy)) (setq xs (cons (car p) xs) ys (cons (cadr p) ys)))))
       ;; columns and wall-columns: short side under 3 m, long side under 10 m (cores and long walls skipped)
       (if (and (< (min (- (apply 'max xs) (apply 'min xs)) (- (apply 'max ys) (apply 'min ys))) 3000)
                (< (max (- (apply 'max xs) (apply 'min xs)) (- (apply 'max ys) (apply 'min ys))) 10000))
         (progn (setq *ce-n* (1+ *ce-n*))
           (write-line (strcat (rtos (apply 'min xs) 2 0) "," (rtos (apply 'min ys) 2 0) ","
                               (rtos (apply 'max xs) 2 0) "," (rtos (apply 'max ys) 2 0) "," (cdr (assoc 8 ed))) f))))
      ((and (= (cdr (assoc 0 ed)) "INSERT") (< depth 4))
       (_ce-walk f (cdr (assoc 2 ed)) (_ce-xf (cdr (assoc 10 ed)) ins ang sx sy) (+ ang (cdr (assoc 50 ed)))
                 (* sx (cdr (assoc 41 ed))) (* sy (cdr (assoc 42 ed))) (1+ depth))))))
(defun c:COLEXPORT ( / f ss i ed)
  (setq *ce-lay* (if *CE-LAYERS* *CE-LAYERS* "*S-WALL*,*COLUMN*,*COT*") *ce-n* 0)
  (setq f (open (strcat (getvar "DWGPREFIX") "columns.csv") "w"))
  (write-line "x0,y0,x1,y1,layer" f)
  (if (and *CE-BLOCK* (setq ss (ssget "_X" (list '(0 . "INSERT") (cons 2 *CE-BLOCK*) '(410 . "Model")))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq ed (entget (ssname ss i)) i (1+ i))
        (_ce-walk f (cdr (assoc 2 ed)) (cdr (assoc 10 ed)) (cdr (assoc 50 ed)) (cdr (assoc 41 ed)) (cdr (assoc 42 ed)) 0))))
  (close f)
  (princ (strcat "\nCOLEXPORT: " (itoa *ce-n*) " columns -> columns.csv" (if *CE-BLOCK* "" " (set *CE-BLOCK* first!)")))
  (princ))
