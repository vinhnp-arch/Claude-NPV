# Code templates: AutoLISP, AutoCAD .NET, AutoCAD Architecture
(Moved from SKILL.md on 2026-10-21, unchanged. Read this only when writing a LISP routine, a C# plugin or ACA code.)

## 1. AutoLISP

### Boilerplate

```lisp
;;; ------------------------------------------------------------
;;; Command: XXCMD  —  <one-line description>
;;; Modifies drawing: YES/NO
;;; ------------------------------------------------------------
(vl-load-com)

(defun c:XXCMD ( / *error* doc oldEcho count)
  ;; Local error handler: restores settings and closes the undo group
  (defun *error* (msg)
    (if oldEcho (setvar "CMDECHO" oldEcho))
    (if doc (vla-EndUndoMark doc))
    (if (not (wcmatch (strcase msg) "*CANCEL*,*QUIT*,*EXIT*"))
      (princ (strcat "\nError: " msg)))
    (princ))

  (setq doc     (vla-get-ActiveDocument (vlax-get-acad-object))
        oldEcho (getvar "CMDECHO")
        count   0)
  (setvar "CMDECHO" 0)
  (vla-StartUndoMark doc)          ; whole routine = one UNDO step

  ;; ---- work goes here ----

  (vla-EndUndoMark doc)
  (setvar "CMDECHO" oldEcho)
  (princ (strcat "\nDone. " (itoa count) " object(s) processed."))
  (princ))                         ; quiet exit
```

### Rules
- Always localise variables in the `( / ...)` list.
- Prefer ActiveX (`vla-*`) or `entmod` over `(command ...)`: they are faster and more reliable. If you use `command`, prefix the command with `_.` (`"_.LAYER"`) so it works in any language version.
- Use `ssget` filters instead of looping over everything: `(ssget "_X" '((0 . "TEXT,MTEXT") (8 . "A-ANNO*")))`.
- Check for locked layers before modifying entities, and report the objects that were skipped.
- Never hard-code paths. Use `(getvar "DWGPREFIX")`, or ask with `getfiled`.
- **Core console:** no ActiveX. The boilerplate above is for full AutoCAD; headless scripts use `entget`/`entmod`/`entmake`.

## 2. AutoCAD .NET (C#)

### Project setup
- **AutoCAD 2025+:** target `net8.0-windows`. **AutoCAD 2024:** target .NET Framework 4.8.
- Reference `AcCoreMgd.dll`, `AcDbMgd.dll` and `AcMgd.dll` from the AutoCAD install or the ObjectARX SDK, with **Copy Local = False**.
- Load the plugin with `NETLOAD`, or auto-load it from a `.bundle` folder with a `PackageContents.xml` in `%APPDATA%\Autodesk\ApplicationPlugins`.

### Boilerplate

```csharp
using Autodesk.AutoCAD.ApplicationServices;
using Autodesk.AutoCAD.DatabaseServices;
using Autodesk.AutoCAD.EditorInput;
using Autodesk.AutoCAD.Runtime;
using AcApp = Autodesk.AutoCAD.ApplicationServices.Application;

[assembly: CommandClass(typeof(OfficeCad.Commands))]

namespace OfficeCad
{
    public class Commands
    {
        [CommandMethod("XXCMD")]
        public void XxCmd()
        {
            Document doc = AcApp.DocumentManager.MdiActiveDocument;
            if (doc == null) return;
            Database db = doc.Database;
            Editor ed = doc.Editor;
            int count = 0;

            // Lock is required when running from modeless UI / application context
            using (doc.LockDocument())
            using (Transaction tr = db.TransactionManager.StartTransaction())
            {
                try
                {
                    // ---- work goes here ----
                    tr.Commit();
                }
                catch (System.Exception ex)
                {
                    ed.WriteMessage($"\nError: {ex.Message}");
                    tr.Abort();
                    return;
                }
            }
            ed.WriteMessage($"\nDone. {count} object(s) processed.");
        }
    }
}
```

### Rules
- Open objects `ForRead`, and call `UpgradeOpen()` only when changing them.
- To batch over many DWGs, use a side database (`new Database(false, true)` + `ReadDwgFile`). There's no need to open the drawings in the editor.
- Skip erased objects (`id.IsErased`) and objects on locked layers.

## 3. AutoCAD Architecture (ACA)
- Extra references: `AecBaseMgd.dll` and `AecArchMgd.dll`. Their namespaces are `Autodesk.Aec.DatabaseServices` and `Autodesk.Aec.Arch.DatabaseServices` (`Wall`, `Door`, `Window`, `Space`, styles).
- AEC objects are driven by styles: change the **style** or the **display representation**, not the colours of single objects.
- Property sets and property set definitions carry the data (fire rating, finish codes). Read and write them through `PropertyDataServices`.
- For consultants without ACA, use **`-EXPORTTOAUTOCAD`** (or Export to AutoCAD) to explode AEC objects into plain geometry; otherwise they show up as proxies. Mention object enablers as the alternative.
- Space and area data can be exported to schedule tables or CSV for area checks.
