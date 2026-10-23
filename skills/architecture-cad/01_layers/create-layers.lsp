;;; ------------------------------------------------------------
;;; Command: OFFICE-LAYERS — create the office standard layers
;;; Modifies drawing: YES (adds missing layers only; never edits existing ones)
;;; Source: 01_layers/README.md (office CAD standard)
;;; ------------------------------------------------------------

;; (name  colour  linetype  lineweight-in-1/100-mm  description)
;; Lineweights = CTB pen weights of "InA1 - HGC.ctb" (standard since 2026-10-13)
(setq *office-layers*
  '(("A-COLUMN"    1   "Continuous" 25 "Columns")
    ("A-WALL"      7   "Continuous" 25 "Walls")
    ("A-LINE1"     4   "Continuous" 30 "Main lines")
    ("A-SYMBOL"    3   "Continuous" 25 "Symbols, tags, callouts")
    ("A-LINE2"     5   "Continuous"  9 "Secondary lines")
    ("A-TEXT"      2   "Continuous"  5 "All text - Arial")
    ("A-DIM"       8   "Continuous" 15 "Dimensions")
    ("A-HIDDEN"    9   "DASHED"      0 "Hidden / overhead lines")
    ("A-DOOR"      6   "Continuous" 30 "Doors")
    ("A-MATERIAL"  8   "Continuous" 15 "Material hatches")
    ("A-MATERIALS" 8   "Continuous" 15 "Material hatches 2")
    ("A-AXIS"      251 "CENTER"      9 "Grid / axis lines")
    ("A-INTERIOR"  148 "Continuous"  9 "Interior / furniture")
    ("A-PAINT"     42  "Continuous"  9 "Floor paint - basement aisle stripes (added 2026-10-15)")))

(defun office:loadlt (lt)
  ;; Load a linetype from acadiso.lin only if it is not already in the drawing
  (if (and (not (tblsearch "LTYPE" lt)) (findfile "acadiso.lin"))
    (command "_.-LINETYPE" "_Load" lt "acadiso.lin" ""))
  (tblsearch "LTYPE" lt))

(defun c:OFFICE-LAYERS ( / *error* oldEcho made diff e name col lt)
  (defun *error* (msg)
    (if oldEcho (setvar "CMDECHO" oldEcho))
    (command-s "_.UNDO" "_End")
    (if (not (wcmatch (strcase msg) "*CANCEL*,*QUIT*,*EXIT*")) (princ (strcat "\nError: " msg)))
    (princ))
  (setq oldEcho (getvar "CMDECHO") made 0 diff '())
  (setvar "CMDECHO" 0)
  (command "_.UNDO" "_Begin")

  (foreach L *office-layers*
    (setq name (nth 0 L) col (nth 1 L) lt (nth 2 L))
    (if (tblsearch "LAYER" name)
      ;; Existing layer: report only, never modify
      (progn
        (setq e (tblsearch "LAYER" name))
        (if (or (/= (abs (cdr (assoc 62 e))) col) (/= (strcase (cdr (assoc 6 e))) (strcase lt)))
          (setq diff (cons (strcat name ": colour " (itoa (abs (cdr (assoc 62 e)))) " / " (cdr (assoc 6 e))
                                   "  (standard " (itoa col) " / " lt ")") diff))))
      ;; Missing layer: create it
      (progn
        (if (not (office:loadlt lt)) (setq lt "Continuous"))
        (entmake (list '(0 . "LAYER") '(100 . "AcDbSymbolTableRecord") '(100 . "AcDbLayerTableRecord")
                       (cons 2 name) '(70 . 0) (cons 62 col) (cons 6 lt) (cons 370 (nth 3 L)) '(290 . 1)))
        (setq made (1+ made)))))

  (command "_.UNDO" "_End")
  (setvar "CMDECHO" oldEcho)
  (princ (strcat "\nOFFICE-LAYERS: " (itoa made) " layer(s) created."))
  (if diff
    (progn (princ "\nExisting layers that differ from the standard (NOT changed):")
           (foreach d (reverse diff) (princ (strcat "\n  " d))))
    (princ "\nAll existing standard layers match."))
  (princ))
