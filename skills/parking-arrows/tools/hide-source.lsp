;;; ------------------------------------------------------------
;;; Command: HIDESOURCE  -  after painting, put the original traffic block (boundary + centreline) on Defpoints
;;;                         so it stays visible on screen but does not plot to PDF (user rule, 2026-10-15)
;;; Modifies drawing: YES. Run on the COPY that received the paint (after PAINTPLACE). One UNDO step.
;;;   (setq *HS-PATTERN* "giao thong*")   model-space inserts to hide (wildcards ok)
;;; What it changes:
;;;   - the matching INSERT(s): layer -> Defpoints
;;;   - every entity directly inside that block definition: layer -> Defpoints (lines on their own layers would
;;;     still plot otherwise). Nested blocks are NOT edited (they may be shared with other drawings / symbols).
;;; It reports the inserts, how many entities changed, and the nested blocks left as they were.
;;; ------------------------------------------------------------
(defun c:HIDESOURCE ( / pat ss i ed bn done e eds n nested ni oldEcho)
  (setq oldEcho (getvar "CMDECHO")) (setvar "CMDECHO" 0)
  (command "_.UNDO" "_Begin")
  (setq pat (if *HS-PATTERN* *HS-PATTERN* "giao thong*") done nil n 0 ni 0 nested nil)
  (if (not (tblsearch "LAYER" "Defpoints"))
    (entmake '((0 . "LAYER") (100 . "AcDbSymbolTableRecord") (100 . "AcDbLayerTableRecord") (2 . "Defpoints") (70 . 0) (62 . 7) (6 . "Continuous"))))
  (if (setq ss (ssget "_X" '((0 . "INSERT") (410 . "Model"))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq ed (entget (ssname ss i)) i (1+ i) bn (cdr (assoc 2 ed)))
        (if (wcmatch (strcase bn) (strcase pat))
          (progn
            (entmod (subst '(8 . "Defpoints") (assoc 8 ed) ed)) (setq ni (1+ ni))
            (princ (strcat "\nHIDESOURCE: insert \"" bn "\" -> Defpoints"))
            (if (not (member bn done))
              (progn (setq done (cons bn done) e (tblobjname "BLOCK" bn))
                (while (setq e (entnext e))
                  (setq eds (entget e))
                  (if (/= (cdr (assoc 8 eds)) "Defpoints")
                    (progn (entmod (subst '(8 . "Defpoints") (assoc 8 eds) eds)) (setq n (1+ n))))
                  (if (and (= (cdr (assoc 0 eds)) "INSERT") (not (member (cdr (assoc 2 eds)) nested)))
                    (setq nested (cons (cdr (assoc 2 eds)) nested)))))))))))
  (if done (command "_.REGEN"))
  (command "_.UNDO" "_End") (setvar "CMDECHO" oldEcho)
  (princ (strcat "\nHIDESOURCE: " (itoa ni) " insert(s), " (itoa n) " entities inside moved to Defpoints"
                 (if nested (strcat "; nested blocks left as they were: " (vl-princ-to-string nested)) "")))
  (princ))
