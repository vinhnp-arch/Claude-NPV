;;; ------------------------------------------------------------
;;; Command: ARROWDUMP  -  export arrows, mirrors, speed bumps, aisle lines and car bays to CSV
;;; Modifies drawing: NO (read-only). Pure AutoLISP, so it also runs in accoreconsole.
;;; Output: <drawing folder>\arrows.csv
;;;   MODEL,INS,<block>,x,y,rotation(deg),sx,sy,layer          - arrow / mirror / bump inserts in model space
;;;   <container block>,PL,<layer>,width,closed,"x y;x y;..."   - polylines inside "giao thong*" blocks
;;;   <container block>,INS,<block>,x,y,rot,sx,sy               - inserts inside container blocks
;;; Block names are the ones used in the CT2-3 sample drawing (see ../README.md); edit the wcmatch patterns
;;; below for other projects.
;;; Headless use:
;;;   accoreconsole.exe /i "copy-of-drawing.dwg" /s run.scr /l en-US
;;;   run.scr:  (load "C:/path/export-markings.lsp")  ARROWDUMP  _.QUIT  _Y
;;; Always run on a COPY of the user's DWG (office rule).
;;; ------------------------------------------------------------
(defun _r (x) (rtos x 2 1))
(defun _w (f lst) (write-line (apply 'strcat (cdr (apply 'append (mapcar '(lambda (s) (list "," s)) lst)))) f))
;; walk a block definition, writing its entities translated by insertion point bp (block base assumed 0,0)
(defun _walk (f bname bp tag / e ed typ pts)
  (setq e (tblobjname "BLOCK" bname))
  (while (setq e (entnext e))
    (setq ed (entget e) typ (cdr (assoc 0 ed)))
    (cond
      ((= typ "LWPOLYLINE")
       (setq pts nil)
       (foreach g ed (if (= (car g) 10) (setq pts (cons (strcat (_r (+ (car bp) (cadr g))) " " (_r (+ (cadr bp) (caddr g)))) pts))))
       (_w f (list tag "PL" (cdr (assoc 8 ed)) (if (assoc 43 ed) (_r (cdr (assoc 43 ed))) "var")
                   (itoa (logand 1 (cdr (assoc 70 ed)))) (apply 'strcat (mapcar '(lambda (s) (strcat s ";")) (reverse pts))))))
      ((= typ "INSERT")
       (_w f (list tag "INS" (cdr (assoc 2 ed)) (_r (+ (car bp) (cadr (assoc 10 ed)))) (_r (+ (cadr bp) (caddr (assoc 10 ed))))
                   (_r (* (/ 180 pi) (cdr (assoc 50 ed)))) (_r (cdr (assoc 41 ed))) (_r (cdr (assoc 42 ed)))))))))

(defun c:ARROWDUMP ( / f ss i ed nm out ip n)
  (setq out (strcat (getvar "DWGPREFIX") "arrows.csv") f (open out "w") n 0)
  (if (setq ss (ssget "_X" '((0 . "INSERT") (410 . "Model"))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq ed (entget (ssname ss i)) i (1+ i) nm (cdr (assoc 2 ed)) ip (cdr (assoc 10 ed)))
        (cond
          ;; arrows (straight 1C, turn RE, motorbike), mirrors, speed bumps
          ((wcmatch nm "*$0$RE,*$0$1C,motorbike arrow,A$C74BD2207,GCL,go giam toc")
           (setq n (1+ n))
           (_w f (list "MODEL" "INS" nm (_r (car ip)) (_r (cadr ip)) (_r (* (/ 180 pi) (cdr (assoc 50 ed))))
                       (_r (cdr (assoc 41 ed))) (_r (cdr (assoc 42 ed))) (cdr (assoc 8 ed)))))
          ;; container blocks: centrelines/edges, car bays, mirror and bump groups
          ((wcmatch nm "giao thong*,CT 23_DoXeOtO*,guong cau loi,Vi tri go giam toc")
           (_walk f nm ip nm))))))
  (close f)
  (princ (strcat "\nARROWDUMP: " (itoa n) " marking inserts written to " out)) (princ))
