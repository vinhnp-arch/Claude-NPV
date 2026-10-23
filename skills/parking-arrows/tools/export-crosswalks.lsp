;;; export-crosswalks.lsp - CWEXPORT: read-only. Finds pedestrian crossings and writes crosswalks.csv.
;;; Modifies drawing: NO.
;;;   (setq *CW-OUT* "C:/path/crosswalks.csv")   required
;;; What counts as a crosswalk (tag agreed with the user 2026-10-16):
;;;   kind "array" : a model-space insert of an anonymous block (ARRAYRECT array) that holds inserts of "crosswalk bar"
;;;   kind "bar"   : a loose "crosswalk bar" insert in model space (e.g. after EXPLODE); group these by position yourself
;;; Columns: kind,x1,y1,x2,y2,cx,cy,span,bars,handle,layer
;;;   x1,y1 / x2,y2 = first and last bar centre (= the two boundary lines), cx,cy = middle, span = their distance (mm).
;;;   For a loose bar: x1,y1 = x2,y2 = bar centre, span 0, bars 1.
(setq *CW-BLOCK* (if *CW-BLOCK* *CW-BLOCK* "crosswalk bar"))

(defun _cwx-xf (pt ins rot sx sy)           ; block-local point -> world (insert point, rotation, x/y scale)
  (list (+ (car ins) (- (* (cos rot) (* sx (car pt))) (* (sin rot) (* sy (cadr pt)))))
        (+ (cadr ins) (+ (* (sin rot) (* sx (car pt))) (* (cos rot) (* sy (cadr pt)))))))

(defun _cwx-direct (bn / e ed out)           ; insert points of "crosswalk bar" directly inside block bn
  (setq e (tblobjname "BLOCK" bn))
  (while (setq e (entnext e))
    (setq ed (entget e))
    (if (and (= (cdr (assoc 0 ed)) "INSERT") (= (strcase (cdr (assoc 2 ed))) (strcase *CW-BLOCK*)))
      (setq out (cons (cdr (assoc 10 ed)) out))))
  out)

(defun _cwx-bars (bn / e ed nm sub out)      ; bar centres in block bn's coordinates
  ;; an ARRAYRECT array block holds inserts of an anonymous ITEM block, which holds the "crosswalk bar" insert
  ;; (same structure as the user's CT2-3 sample), so look one level down as well
  (setq e (tblobjname "BLOCK" bn))
  (while (setq e (entnext e))
    (setq ed (entget e))
    (if (= (cdr (assoc 0 ed)) "INSERT")
      (progn (setq nm (cdr (assoc 2 ed)))
        (cond ((= (strcase nm) (strcase *CW-BLOCK*)) (setq out (cons (cdr (assoc 10 ed)) out)))
              ((and (wcmatch nm "`*U*") (setq sub (_cwx-direct nm)))
               (foreach p sub
                 (setq out (cons (_cwx-xf p (cdr (assoc 10 ed)) (cdr (assoc 50 ed))
                                         (if (assoc 41 ed) (cdr (assoc 41 ed)) 1.0) (if (assoc 42 ed) (cdr (assoc 42 ed)) 1.0)) out))))))))
  out)

(defun _cwx-far (pts / a b best d)            ; the two bar centres farthest apart = the crossing's ends
  (setq best -1.0)
  (foreach p pts (foreach q pts (if (> (setq d (distance p q)) best) (setq best d a p b q))))
  (list a b))

(defun _cwx-arrays ( / ss i ed bn pts ends sx sy out)   ; list of (end1 end2 bars handle) for every crosswalk array
  (if (setq ss (ssget "_X" '((0 . "INSERT") (410 . "Model"))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq ed (entget (ssname ss i)) i (1+ i) bn (cdr (assoc 2 ed))
              sx (if (assoc 41 ed) (cdr (assoc 41 ed)) 1.0) sy (if (assoc 42 ed) (cdr (assoc 42 ed)) 1.0))
        (if (and (wcmatch bn "`*U*") (setq pts (_cwx-bars bn)) (> (length pts) 1))
          (progn (setq ends (_cwx-far pts))
            (setq out (cons (list (_cwx-xf (car ends) (cdr (assoc 10 ed)) (cdr (assoc 50 ed)) sx sy)
                                  (_cwx-xf (cadr ends) (cdr (assoc 10 ed)) (cdr (assoc 50 ed)) sx sy)
                                  (length pts) (cdr (assoc 5 ed))) out)))))))
  (reverse out))

(defun c:CWEXPORT ( / ss i ed bn pts ends ins rot sx sy p q f n nb)
  (setq f (open *CW-OUT* "w") n 0 nb 0)
  (write-line "kind,x1,y1,x2,y2,cx,cy,span,bars,handle,layer" f)
  (if (setq ss (ssget "_X" '((0 . "INSERT") (410 . "Model"))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq ed (entget (ssname ss i)) i (1+ i) bn (cdr (assoc 2 ed))
              ins (cdr (assoc 10 ed)) rot (cdr (assoc 50 ed))
              sx (if (assoc 41 ed) (cdr (assoc 41 ed)) 1.0) sy (if (assoc 42 ed) (cdr (assoc 42 ed)) 1.0))
        (cond
          ((and (wcmatch bn "`*U*") (setq pts (_cwx-bars bn)) (> (length pts) 1))
           (setq ends (_cwx-far pts) p (_cwx-xf (car ends) ins rot sx sy) q (_cwx-xf (cadr ends) ins rot sx sy) n (1+ n))
           (write-line (strcat "array," (rtos (car p) 2 1) "," (rtos (cadr p) 2 1) "," (rtos (car q) 2 1) "," (rtos (cadr q) 2 1) ","
                               (rtos (/ (+ (car p) (car q)) 2.0) 2 1) "," (rtos (/ (+ (cadr p) (cadr q)) 2.0) 2 1) ","
                               (rtos (distance p q) 2 1) "," (itoa (length pts)) "," (cdr (assoc 5 ed)) "," (cdr (assoc 8 ed))) f))
          ((= (strcase bn) (strcase *CW-BLOCK*))
           (setq nb (1+ nb))
           (write-line (strcat "bar," (rtos (car ins) 2 1) "," (rtos (cadr ins) 2 1) "," (rtos (car ins) 2 1) "," (rtos (cadr ins) 2 1) ","
                               (rtos (car ins) 2 1) "," (rtos (cadr ins) 2 1) ",0,1," (cdr (assoc 5 ed)) "," (cdr (assoc 8 ed))) f))))))
  (close f)
  (princ (strcat "\nCWEXPORT: " (itoa n) " crosswalk array(s), " (itoa nb) " loose bar(s) -> " *CW-OUT*))
  (princ))
