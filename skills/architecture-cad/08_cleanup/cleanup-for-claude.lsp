;;; ==========================================================================
;;; cleanup-for-claude.lsp   (architecture-cad skill, 2026-10-21)
;;; Prepares a DWG so Claude can read it quickly. RUN IT ON A COPY.
;;;
;;; CLEANCAD  - in the current drawing:
;;;             1. lists AutoCAD Architecture objects (AEC walls etc.) and their layers,
;;;                also inside blocks; offers to write a plain "Export to AutoCAD" copy
;;;             2. purges everything unused (3 passes) and unused regapps
;;;             3. AUDIT with fix
;;;             4. prints a summary (layouts, xrefs, ACA objects)
;;;             Modifies drawing: YES (purge + audit). Nothing used is deleted.
;;;
;;; PLANOUT   - for a model with many plans: draw a box around each plan,
;;;             give it a name (e.g. B2), and it is saved as its own DWG
;;;             "<drawing> - <name>.dwg" in the same folder, with the SAME
;;;             coordinates (base point 0,0). The current drawing is not changed.
;;;             Repeat for each plan; press Enter at the name prompt to finish.
;;;
;;; Load: APPLOAD -> pick this file. Then type CLEANCAD or PLANOUT.
;;; ==========================================================================

;; ---------- helper: count AEC (ACA) objects per type and layer ----------
;; Walks model space and every block definition, because ACA walls are often
;; nested inside blocks or bound xrefs.
(defun cfc:aec-scan ( / res blk e ed typ key pair)
  (setq res '())
  ;; local function: add one entity to the tally
  (defun cfc:tally (ed / typ key pair)
    (setq typ (cdr (assoc 0 ed)))
    (if (wcmatch typ "AEC_*")
      (progn
        (setq key  (strcat typ " | " (cdr (assoc 8 ed)))
              pair (assoc key res))
        (if pair
          (setq res (subst (cons key (1+ (cdr pair))) pair res))
          (setq res (cons (cons key 1) res))))))
  ;; 1. model space (and paper space) objects
  (setq e (entnext))
  (while e
    (cfc:tally (entget e))
    (setq e (entnext e)))
  ;; 2. objects inside block definitions
  (setq blk (tblnext "BLOCK" T))
  (while blk
    (setq e (cdr (assoc -2 blk)))
    (while e
      (setq ed (entget e))
      (if (/= (cdr (assoc 0 ed)) "ENDBLK") (cfc:tally ed))
      (setq e (entnext e)))
    (setq blk (tblnext "BLOCK")))
  res)

;; ---------- CLEANCAD ----------
(defun c:CLEANCAD ( / *error* oldEcho oldDia ans aec total plain n lay xr blk)
  (defun *error* (msg)
    (if oldEcho (setvar "CMDECHO" oldEcho))
    (if oldDia  (setvar "FILEDIA" oldDia))
    (if (not (wcmatch (strcase msg) "*CANCEL*,*QUIT*,*EXIT*"))
      (princ (strcat "\nError: " msg)))
    (princ))
  (setq oldEcho (getvar "CMDECHO") oldDia (getvar "FILEDIA"))

  ;; safety: this changes the drawing, so make sure the user works on a copy
  (initget "Yes No")
  (setq ans (getkword "\nCLEANCAD purges and audits THIS drawing. Is it a copy? [Yes/No] <No>: "))
  (if (/= ans "Yes")
    (progn (princ "\nStopped. Save a copy first (SAVEAS), open it, and run CLEANCAD again.") (exit)))
  (setvar "CMDECHO" 0)

  ;; 1. ACA objects
  (princ "\n--- 1. AutoCAD Architecture objects ---")
  (setq aec (cfc:aec-scan) total 0)
  (foreach p aec (setq total (+ total (cdr p))) (princ (strcat "\n   " (itoa (cdr p)) "  " (car p))))
  (if (= total 0)
    (princ "\n   none (good)")
    (if (getcname "-EXPORTTOAUTOCAD")      ; exists only in AutoCAD Architecture
      (progn
        (initget "Yes No")
        (setq ans (getkword (strcat "\n   " (itoa total) " ACA object(s). Write a plain 'Export to AutoCAD' copy now? [Yes/No] <Yes>: ")))
        (if (/= ans "No")
          (progn
            (setq plain (strcat (getvar "DWGPREFIX") (vl-filename-base (getvar "DWGNAME")) " - plain.dwg"))
            (if (findfile plain)
              (princ (strcat "\n   Not written: " plain " already exists (rename or move it first)."))
              (progn
                (setvar "FILEDIA" 0)
                (command "_.-EXPORTTOAUTOCAD" "" plain)
                (setvar "FILEDIA" oldDia)
                (if (findfile plain)
                  (princ (strcat "\n   Written: " plain "\n   -> open THAT file and run CLEANCAD on it, then send it to Claude."))
                  (princ "\n   Export wrote no file. Try EXPLODE on the walls in your copy, or send the file as it is.")))))))
      (princ "\n   This is not AutoCAD Architecture: open the file in ACA and use Export to AutoCAD.")))

  ;; 2. purge (several passes, because purging one item can free another)
  (princ "\n--- 2. Purge ---")
  (repeat 3 (command "_.-PURGE" "_All" "*" "_No"))
  (command "_.-PURGE" "_Regapps" "*" "_No")
  (princ " done")

  ;; 3. audit and fix errors
  (princ "\n--- 3. Audit ---")
  (command "_.AUDIT" "_Yes")
  (princ " done")

  ;; 4. summary: layouts and xrefs (report only; Claude doesn't delete anything)
  (princ "\n--- 4. Summary ---")
  ;; count paper-space layouts from the layout dictionary (minus "Model")
  (setq n -1)
  (foreach d (dictsearch (namedobjdict) "ACAD_LAYOUT")
    (if (= (car d) 3) (setq n (1+ n))))
  (princ (strcat "\n   Layouts: " (itoa n)
                 (if (> n 0) "  (tip: use PLANOUT to send only the plans, without layouts)" "")))
  (setq xr 0 blk (tblnext "BLOCK" T))
  (while blk
    (if (= 4 (logand 4 (cdr (assoc 70 blk)))) (setq xr (1+ xr)))
    (setq blk (tblnext "BLOCK")))
  (princ (strcat "\n   Attached xrefs: " (itoa xr) (if (> xr 0) "  (bind them, or Claude won't see their content)" "")))
  (setq lay 0 blk (tblnext "LAYER" T))
  (while blk (setq lay (1+ lay) blk (tblnext "LAYER")))
  (princ (strcat "\n   Layers left after purge: " (itoa lay)))
  (princ "\n   SAVE the drawing now (QSAVE).")
  (setvar "CMDECHO" oldEcho)
  (princ))

;; ---------- PLANOUT ----------
(defun c:PLANOUT ( / *error* oldEcho oldDia name p1 p2 ss path count)
  (defun *error* (msg)
    (if oldEcho (setvar "CMDECHO" oldEcho))
    (if oldDia  (setvar "FILEDIA" oldDia))
    (if (not (wcmatch (strcase msg) "*CANCEL*,*QUIT*,*EXIT*"))
      (princ (strcat "\nError: " msg)))
    (princ))
  (setq oldEcho (getvar "CMDECHO") oldDia (getvar "FILEDIA") count 0)
  (if (/= (getvar "TILEMODE") 1) (setvar "TILEMODE" 1))   ; work in model space
  (while (/= "" (setq name (getstring T "\nPlan name (e.g. B2), or Enter to finish: ")))
    (setq path (strcat (getvar "DWGPREFIX") (vl-filename-base (getvar "DWGNAME")) " - " name ".dwg"))
    (cond
      ((findfile path)
       (princ (strcat "\n   " path " already exists - choose another name.")))
      ((and (setq p1 (getpoint "\n   First corner of the box around the plan: "))
            (setq p2 (getcorner p1 "\n   Other corner: "))
            (setq ss (ssget "_C" p1 p2)))
       ;; WBLOCK the selection with base point 0,0 so coordinates don't move,
       ;; then OOPS brings the objects back into this drawing (WBLOCK removes them).
       (setvar "CMDECHO" 0)
       (setvar "FILEDIA" 0)
       (command "_.-WBLOCK" path "" "0,0,0" ss "")
       (command "_.OOPS")
       (setvar "FILEDIA" oldDia)
       (setvar "CMDECHO" oldEcho)
       (if (findfile path)
         (progn (setq count (1+ count))
                (princ (strcat "\n   Saved " (itoa (sslength ss)) " object(s) -> " path)))
         (princ "\n   Not saved - check the command line.")))
      (T (princ "\n   Nothing selected."))))
  (princ (strcat "\nPLANOUT: " (itoa count) " plan file(s) written. Run CLEANCAD on each before sending."))
  (princ))

(princ "\ncleanup-for-claude loaded: CLEANCAD (purge, audit, ACA check), PLANOUT (one DWG per plan).")
(princ)
