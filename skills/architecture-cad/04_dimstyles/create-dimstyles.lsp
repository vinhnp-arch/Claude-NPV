;;; ------------------------------------------------------------
;;; Command: OFFICE-DIMSTYLES — create office dimension styles "A 1-<scale>"
;;; Modifies drawing: YES (adds missing styles only; existing styles are skipped)
;;; Source: 04_dimstyles/README.md (office CAD standard)
;;; ------------------------------------------------------------

;; Scales to create — add more here if needed
(setq *office-dim-scales* '(5 10 20 25 50 75 100 150 200 250 500))

;; Base settings (printed sizes in mm) — from "A 1-100", text = Arial 1.00
(setq *office-dim-vars*
  '(("DIMTXT" . 2.0) ("DIMASZ" . 1.3) ("DIMGAP" . 0.6) ("DIMEXO" . 1.0) ("DIMEXE" . 1.0)
    ("DIMDLE" . 1.0) ("DIMDLI" . 7.0) ("DIMCEN" . 1.5) ("DIMTAD" . 1) ("DIMTIH" . 0)
    ("DIMTOH" . 0) ("DIMTOFL" . 1) ("DIMTIX" . 1) ("DIMTMOVE" . 2) ("DIMCLRD" . 256)
    ("DIMCLRE" . 256) ("DIMCLRT" . 2) ("DIMDEC" . 0) ("DIMLUNIT" . 2) ("DIMTSZ" . 0.0)
    ("DIMSAH" . 1) ("DIMBLK1" . "_ArchTick") ("DIMBLK2" . "_ArchTick")))

(defun c:OFFICE-DIMSTYLES ( / *error* oldEcho oldStyle saved made skipped name)
  (defun *error* (msg)
    (office:dim-restore saved oldStyle)
    (if oldEcho (setvar "CMDECHO" oldEcho))
    (command-s "_.UNDO" "_End")
    (if (not (wcmatch (strcase msg) "*CANCEL*,*QUIT*,*EXIT*")) (princ (strcat "\nError: " msg)))
    (princ))
  (setq oldEcho (getvar "CMDECHO") oldStyle (getvar "DIMSTYLE") made '() skipped '())
  (setvar "CMDECHO" 0)
  (command "_.UNDO" "_Begin")

  ;; Arial text style is required by the dim styles
  (if (not (tblsearch "STYLE" "Arial"))
    (entmake '((0 . "STYLE") (100 . "AcDbSymbolTableRecord") (100 . "AcDbTextStyleTableRecord")
               (2 . "Arial") (70 . 0) (40 . 0.0) (41 . 1.0) (50 . 0.0) (71 . 0) (42 . 2.5)
               (3 . "arial.ttf") (4 . ""))))

  ;; Remember current dim variables so the user's settings come back afterwards
  (setq saved (mapcar '(lambda (p) (cons (car p) (getvar (car p))))
                      (append *office-dim-vars* '(("DIMSCALE") ("DIMTXSTY")))))

  ;; If the current style is annotative, DIMSCALE is locked — start from "Standard" (non-annotative)
  (if (tblsearch "DIMSTYLE" "Standard") (command "_.-DIMSTYLE" "_Restore" "Standard"))

  (foreach s *office-dim-scales*
    (setq name (strcat "A 1-" (itoa s)))
    (if (tblsearch "DIMSTYLE" name)
      (setq skipped (cons name skipped))
      (progn
        (foreach p *office-dim-vars* (setvar (car p) (cdr p)))
        (setvar "DIMTXSTY" "Arial")
        (if (vl-catch-all-error-p (vl-catch-all-apply 'setvar (list "DIMSCALE" (float s))))
          (exit))   ; base style is annotative: stop (the error handler restores everything)
        (command "_.-DIMSTYLE" "_Save" name)
        (setq made (cons name made)))))

  (office:dim-restore saved oldStyle)
  (command "_.UNDO" "_End")
  (setvar "CMDECHO" oldEcho)
  (princ (strcat "\nOFFICE-DIMSTYLES: " (itoa (length made)) " style(s) created."))
  (if made (princ (strcat "\n  Created: " (office:join (reverse made)))))
  (if skipped (princ (strcat "\n  Already existed (NOT changed): " (office:join (reverse skipped)))))
  (princ))

(defun office:dim-restore (saved oldStyle)
  ;; Put back the user's dim variables and current dim style
  ;; An empty arrowhead name ("") means "default" and must be set back as "."
  ;; (command-s is used so this also works from inside the error handler)
  (if saved (foreach p saved
    (cond ((and (wcmatch (car p) "DIMBLK*") (= (cdr p) "")) (vl-catch-all-apply 'setvar (list (car p) ".")))
          ((cdr p) (vl-catch-all-apply 'setvar (list (car p) (cdr p)))))))
  (if (and oldStyle (tblsearch "DIMSTYLE" oldStyle)) (command-s "_.-DIMSTYLE" "_Restore" oldStyle)))

(defun office:join (lst / out)
  (setq out "")
  (foreach x lst (setq out (if (= out "") x (strcat out ", " x))))
  out)
