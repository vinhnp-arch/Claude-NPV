;;; ------------------------------------------------------------
;;; Command: OFFICE-TEXTSTYLE — create the standard Arial text style
;;; Modifies drawing: YES (adds the style if missing; never edits existing styles)
;;; Source: 02_fonts/README.md (office CAD standard)
;;; ------------------------------------------------------------

(defun office:make-arial ()
  ;; Create text style "Arial" (arial.ttf, variable height, width 1.0) if it does not exist
  (if (not (tblsearch "STYLE" "Arial"))
    (progn
      (entmake '((0 . "STYLE") (100 . "AcDbSymbolTableRecord") (100 . "AcDbTextStyleTableRecord")
                 (2 . "Arial") (70 . 0) (40 . 0.0) (41 . 1.0) (50 . 0.0) (71 . 0) (42 . 2.5)
                 (3 . "arial.ttf") (4 . "")))
      T)
    nil))

(defun c:OFFICE-TEXTSTYLE ( / r font bad e)
  (if (office:make-arial)
    (princ "\nText style \"Arial\" created (arial.ttf, width 1.00).")
    (progn
      (setq e (tblsearch "STYLE" "Arial"))
      (if (or (not (wcmatch (strcase (cdr (assoc 3 e))) "ARIAL*.TTF"))
              (not (equal (cdr (assoc 41 e)) 1.0 1e-6)))
        (princ (strcat "\nStyle \"Arial\" exists but differs: font " (cdr (assoc 3 e))
                       ", width " (rtos (cdr (assoc 41 e)) 2 2) "  (standard arial.ttf / 1.00) - NOT changed."))
        (princ "\nStyle \"Arial\" already matches the standard."))))
  ;; Report other styles that use non-Arial fonts
  (setq r (tblnext "STYLE" T) bad '())
  (while r
    (setq font (cdr (assoc 3 r)))
    (if (and (/= (cdr (assoc 2 r)) "")
             (or (not (wcmatch (strcase font) "ARIAL*.TTF"))
                 (not (equal (cdr (assoc 41 r)) 1.0 1e-6))))
      (setq bad (cons (strcat (cdr (assoc 2 r)) "  (" font ", width " (rtos (cdr (assoc 41 r)) 2 2) ")") bad)))
    (setq r (tblnext "STYLE")))
  (if bad
    (progn (princ "\nNon-standard text styles (not Arial, or width not 1.00):")
           (foreach b (reverse bad) (princ (strcat "\n  " b)))))
  (princ))
