;;; 00_dump_blocks.lsp - BLKDUMP: write the geometry of named block definitions to a text file.
;;; Read-only on the drawing (reads the block table only; run it on a scratchpad COPY anyway).
;;; Used once to build the Revit families AV_SKV_Mui ten / AV_SKV_Go giam toc from the CAD blocks
;;; (parking-arrows\tools\arrow-blocks.dwg, speedbump-block-v2.dwg).
;;; Settings before calling:  (setq *BD-OUT* "C:/.../blocks.txt" *BD-NAMES* '("S" "L" ...))
;;; Output, one line per entity, block-local coordinates (mm):
;;;   B|name|basex basey
;;;   P|block|layer|closed|constwidth|x y bulge;x y bulge;...      LWPOLYLINE
;;;   L|block|layer|x y;x y                                        LINE
;;;   A|block|layer|cx cy|r|a0|a1                                  ARC (radians)
;;;   C|block|layer|cx cy|r                                        CIRCLE
;;;   S|block|layer|x y;x y;x y;x y                                SOLID / 2D solid (DXF order 10 11 12 13)
;;;   H|block|layer|pattern|loop#|x y bulge;...                    HATCH polyline-type boundary loops
;;;   E|block|layer|x y;x y                                        HATCH line edges (non-polyline loops)
;;;   I|block|layer|name|x y|rot|sx|sy                             nested INSERT (not expanded)
;;;   X|block|type                                                 anything else (reported, not dumped)

(defun _bd-xy (p) (strcat (rtos (car p) 2 4) " " (rtos (cadr p) 2 4)))

(defun _bd-lwpoly (ed / out b pts)
  (setq out "")
  (foreach g ed
    (cond ((= (car g) 10) (setq pts (cons (list (cdr g) 0.0) pts)))
          ((and (= (car g) 42) pts) (setq pts (cons (list (car (car pts)) (cdr g)) (cdr pts))))))
  (foreach p (reverse pts)
    (setq out (strcat out (if (= out "") "" ";") (_bd-xy (car p)) " " (rtos (cadr p) 2 6))))
  out)

;; HATCH: walk boundary loops. Polyline loops (type flag bit 2) -> H lines; edge loops -> line edges as E lines,
;; arc edges as A lines (enough for arrow outlines).
(defun _bd-hatch (blk lay ed / pat rest n flag nv hasb pts s etype p1 p2 loopi)
  (setq pat (cdr (assoc 2 ed)) loopi 0
        rest (member (assoc 91 ed) ed) n (cdr (car rest)) rest (cdr rest))
  (repeat n
    (while (/= (car (car rest)) 92) (setq rest (cdr rest)))
    (setq flag (cdr (car rest)) rest (cdr rest) loopi (1+ loopi))
    (if (= 2 (logand flag 2))
      (progn                                             ; polyline loop: 72 hasbulge, 73 closed, 93 nverts, (10 [42])*
        (setq hasb (cdr (assoc 72 rest)) nv (cdr (assoc 93 rest)) rest (member (assoc 93 rest) rest) rest (cdr rest) s "")
        (repeat nv
          (setq p1 (cdr (car rest)) rest (cdr rest) b 0.0)
          (if (and (/= hasb 0) (= (car (car rest)) 42)) (setq b (cdr (car rest)) rest (cdr rest)))
          (setq s (strcat s (if (= s "") "" ";") (_bd-xy p1) " " (rtos b 2 6))))
        (write-line (strcat "H|" blk "|" lay "|" pat "|" (itoa loopi) "|" s) *BD-F*))
      (progn                                             ; edge loop: 93 nedges, then 72 type + data
        (setq nv (cdr (assoc 93 rest)) rest (member (assoc 93 rest) rest) rest (cdr rest))
        (repeat nv
          (setq etype (cdr (car rest)) rest (cdr rest))
          (cond
            ((= etype 1) (setq p1 (cdr (assoc 10 rest)) p2 (cdr (assoc 11 rest)))
             (write-line (strcat "E|" blk "|" lay "|" (_bd-xy p1) ";" (_bd-xy p2)) *BD-F*)
             (setq rest (cdr (member (assoc 11 rest) rest))))
            ((= etype 2)
             (write-line (strcat "A|" blk "|" lay "|" (_bd-xy (cdr (assoc 10 rest))) "|" (rtos (cdr (assoc 40 rest)) 2 4) "|"
                                 (rtos (* (/ pi 180.0) (cdr (assoc 50 rest))) 2 6) "|" (rtos (* (/ pi 180.0) (cdr (assoc 51 rest))) 2 6)
                                 "|ccw" (itoa (cdr (assoc 73 rest)))) *BD-F*)
             (setq rest (cdr (member (assoc 73 rest) rest))))
            (T (write-line (strcat "X|" blk "|hatch-edge-type-" (itoa etype)) *BD-F*)))))))
  T)

(defun c:BLKDUMP ( / blk e ed typ lay hdr)
  (setq *BD-F* (open *BD-OUT* "w"))
  (foreach nm *BD-NAMES*
    (if (setq hdr (tblobjname "BLOCK" nm))
      (progn
        (write-line (strcat "B|" nm "|" (_bd-xy (cdr (assoc 10 (entget hdr))))) *BD-F*)
        (setq e (entnext hdr))
        (while (and e (/= (cdr (assoc 0 (setq ed (entget e)))) "ENDBLK"))
          (setq typ (cdr (assoc 0 ed)) lay (cdr (assoc 8 ed)))
          (cond
            ((= typ "LWPOLYLINE")
             (write-line (strcat "P|" nm "|" lay "|" (itoa (logand 1 (cdr (assoc 70 ed)))) "|"
                                 (rtos (if (assoc 43 ed) (cdr (assoc 43 ed)) 0.0) 2 4) "|" (_bd-lwpoly ed)) *BD-F*))
            ((= typ "LINE")
             (write-line (strcat "L|" nm "|" lay "|" (_bd-xy (cdr (assoc 10 ed))) ";" (_bd-xy (cdr (assoc 11 ed)))) *BD-F*))
            ((= typ "ARC")
             (write-line (strcat "A|" nm "|" lay "|" (_bd-xy (cdr (assoc 10 ed))) "|" (rtos (cdr (assoc 40 ed)) 2 4) "|"
                                 (rtos (cdr (assoc 50 ed)) 2 6) "|" (rtos (cdr (assoc 51 ed)) 2 6)) *BD-F*))
            ((= typ "CIRCLE")
             (write-line (strcat "C|" nm "|" lay "|" (_bd-xy (cdr (assoc 10 ed))) "|" (rtos (cdr (assoc 40 ed)) 2 4)) *BD-F*))
            ((= typ "SOLID")
             (write-line (strcat "S|" nm "|" lay "|" (_bd-xy (cdr (assoc 10 ed))) ";" (_bd-xy (cdr (assoc 11 ed))) ";"
                                 (_bd-xy (cdr (assoc 12 ed))) ";" (_bd-xy (cdr (assoc 13 ed)))) *BD-F*))
            ((= typ "HATCH") (_bd-hatch nm lay ed))
            ((= typ "INSERT")
             (write-line (strcat "I|" nm "|" lay "|" (cdr (assoc 2 ed)) "|" (_bd-xy (cdr (assoc 10 ed))) "|"
                                 (rtos (cdr (assoc 50 ed)) 2 6) "|" (rtos (cdr (assoc 41 ed)) 2 4) "|" (rtos (cdr (assoc 42 ed)) 2 4)) *BD-F*))
            (T (write-line (strcat "X|" nm "|" typ) *BD-F*)))
          (setq e (entnext e))))
      (write-line (strcat "X|" nm "|MISSING") *BD-F*)))
  (close *BD-F*)
  (princ "\nBLKDUMP done.")
  (princ))
(princ "\nBLKDUMP loaded.")
(princ)
