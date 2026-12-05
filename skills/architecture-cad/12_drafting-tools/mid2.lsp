;;; ------------------------------------------------------------
;;; Command: MID2  -  Move objects to the middle of 2 points
;;;          or 2 objects (centre-to-centre)
;;; Modifies drawing: YES (moves objects, one UNDO step)
;;; Load: APPLOAD -> mid2.lsp, then type MID2
;;; ------------------------------------------------------------
(vl-load-com)

;; Bounding box (WCS) of a selection set -> (minPoint maxPoint)
(defun mid:bbox (ss / i o mn mx lo hi pmin pmax)
  (setq i 0)
  (repeat (sslength ss)
    (setq o (vlax-ename->vla-object (ssname ss i)) i (1+ i))
    (if (not (vl-catch-all-error-p
               (vl-catch-all-apply 'vla-GetBoundingBox (list o 'mn 'mx))))
      (progn
        (setq lo (vlax-safearray->list mn)
              hi (vlax-safearray->list mx))
        (setq pmin (if pmin (mapcar 'min pmin lo) lo)
              pmax (if pmax (mapcar 'max pmax hi) hi)))))
  (if pmin (list pmin pmax)))

;; Middle of two points
(defun mid:mid (a b) (mapcar '(lambda (x y) (/ (+ x y) 2.0)) a b))

;; Centre of one picked object (WCS), or nil
(defun mid:objcenter (msg / es bb)
  (if (and (setq es (entsel msg))
           (setq bb (mid:bbox (ssadd (car es)))))
    (mid:mid (car bb) (cadr bb))))

(defun c:MID2 ( / *error* doc ss bb bp p1 p2 c1 c2 target i n)
  ;; ---- Error handler: close undo group, quiet on Esc ----
  (defun *error* (msg)
    (if doc (vla-EndUndoMark doc))
    (if (not (wcmatch (strcase msg) "*CANCEL*,*QUIT*,*EXIT*"))
      (princ (strcat "\nError: " msg)))
    (princ))

  (setq doc (vla-get-ActiveDocument (vlax-get-acad-object)))

  ;; ---- 1. Objects to move (locked layers excluded) ----
  (princ "\nSelect objects to put in the middle: ")
  (if (not (setq ss (ssget "_:L")))
    (progn (princ "\nNothing selected.") (exit)))

  ;; ---- 2. Base point: picked, or centre of the selection ----
  (initget "Center")
  (setq bp (getpoint "\nBase point on the objects [Center] <Center>: "))
  (if (or (null bp) (= bp "Center"))
    (progn
      (setq bb (mid:bbox ss))
      (if (not bb) (progn (princ "\nCannot find object extents.") (exit)))
      (setq bp (mid:mid (car bb) (cadr bb))))      ; already WCS
    (setq bp (trans bp 1 0)))                       ; UCS -> WCS

  ;; ---- 3. The two "things": two points or two objects ----
  (initget "Object")
  (setq p1 (getpoint "\nFirst point [Object] <Object>: "))
  (if (or (null p1) (= p1 "Object"))
    (progn
      (if (not (setq c1 (mid:objcenter "\nPick FIRST object: ")))
        (progn (princ "\nNothing picked.") (exit)))
      (if (not (setq c2 (mid:objcenter "\nPick SECOND object: ")))
        (progn (princ "\nNothing picked.") (exit)))
      (setq target (mid:mid c1 c2)))
    (progn
      (setq p2 (getpoint p1 "\nSecond point: "))
      (if (not p2) (progn (princ "\nNo second point.") (exit)))
      (setq target (mid:mid (trans p1 1 0) (trans p2 1 0)))))

  ;; Keep the objects' own elevation (2D plans stay flat)
  (setq target (list (car target) (cadr target) (caddr bp)))

  ;; ---- 4. Move everything as one UNDO step ----
  (vla-StartUndoMark doc)
  (setq i 0 n 0)
  (repeat (sslength ss)
    (if (not (vl-catch-all-error-p
               (vl-catch-all-apply 'vla-Move
                 (list (vlax-ename->vla-object (ssname ss i))
                       (vlax-3d-point bp) (vlax-3d-point target)))))
      (setq n (1+ n)))
    (setq i (1+ i)))
  (vla-EndUndoMark doc)

  (princ (strcat "\nDone. " (itoa n) " object(s) moved to the middle."))
  (princ))

;;; ------------------------------------------------------------
;;; Command: MM  -  FAST version
;;;   1. Select objects first (or when asked)
;;;   2. Type MM, click point 1, click point 2  -> done
;;;   Base point mode is REMEMBERED (also after closing AutoCAD):
;;;     Center = centre of the selected objects (default)
;;;     Insert = insertion point of the first object (block/text/circle)
;;;     Pick   = click a base point each time
;;;   To change it: at "Point 1" type B, then C / I / P.
;;; Modifies drawing: YES (moves objects, one UNDO step)
;;; ------------------------------------------------------------

;; Base point (WCS) for the chosen mode, or nil
(defun mm:base (ss mode / bb e p)
  (cond
    ((= mode "Insert")
     (setq e (ssname ss 0)
           p (cdr (assoc 10 (entget e))))
     (if p
       (progn
         (if (= (length p) 2) (setq p (append p '(0.0))))   ; 2D polyline vertex
         (trans p e 0))))                                    ; object coords -> WCS
    ((= mode "Pick")
     (if (setq p (getpoint "\nBase point: ")) (trans p 1 0)))
    (t
     (if (setq bb (mid:bbox ss)) (mid:mid (car bb) (cadr bb))))))

(defun c:MM ( / *error* doc ss mode new bp p1 p2 target i)
  (defun *error* (msg)
    (if doc (vla-EndUndoMark doc))
    (if (not (wcmatch (strcase msg) "*CANCEL*,*QUIT*,*EXIT*"))
      (princ (strcat "\nError: " msg)))
    (princ))
  (setq doc (vla-get-ActiveDocument (vlax-get-acad-object)))

  ;; Use objects already selected (pickfirst); otherwise ask
  (if (not (setq ss (ssget "_I")))
    (setq ss (ssget "_:L")))
  (sssetfirst nil nil)                              ; clear grips
  (if (not ss) (progn (princ "\nNothing selected.") (exit)))

  ;; Remembered base mode (stored in AutoCAD's registry settings)
  (setq mode (getenv "MM_BASE"))
  (if (not (member mode '("Center" "Insert" "Pick"))) (setq mode "Center"))
  (if (= mode "Pick") (setq bp (mm:base ss mode)))

  ;; Point 1, with the B option to change the base mode
  (while
    (progn
      (initget "Base")
      (setq p1 (getpoint (strcat "\nPoint 1 [Base point] <base=" mode ">: ")))
      (= p1 "Base"))
    (initget "Center Insert Pick")
    (setq new (getkword
      (strcat "\nBase point [Center/Insert/Pick] <" mode ">: ")))
    (if new (setq mode new))
    (setenv "MM_BASE" mode)                         ; remember for next time
    (princ (strcat "\nBase mode set to " mode "."))
    (setq bp (if (= mode "Pick") (mm:base ss mode) nil)))
  (if (not p1) (exit))

  ;; Base point for Center / Insert (Insert falls back to Center)
  (if (not bp) (setq bp (mm:base ss mode)))
  (if (not bp) (setq bp (mm:base ss "Center")))
  (if (not bp) (progn (princ "\nCannot find a base point.") (exit)))

  ;; Point 2
  (if (not (setq p2 (getpoint p1 "\nPoint 2: "))) (exit))
  (setq target (mid:mid (trans p1 1 0) (trans p2 1 0))
        target (list (car target) (cadr target) (caddr bp)))

  ;; Move
  (vla-StartUndoMark doc)
  (setq i 0)
  (repeat (sslength ss)
    (vl-catch-all-apply 'vla-Move
      (list (vlax-ename->vla-object (ssname ss i))
            (vlax-3d-point bp) (vlax-3d-point target)))
    (setq i (1+ i)))
  (vla-EndUndoMark doc)
  (princ))

(princ "\nMID2 / MM loaded. MM = fast (select, MM, 2 clicks). MID2 = with options.")
(princ)
