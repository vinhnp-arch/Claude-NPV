# Tool window direction (how NPV_Tool windows should look and behave)

**Source:** design talk with the user on 2026-10-28 / 29, while reworking *Dàn trang hoàn thiện* (sketches of steps 2 and 3 + the "Follow ISO settings" block).
**Status:** live guide. Use it for every new or reworked pyRevit window in `11_pyrevit/AV_Tools.extension`. Change a rule only when the user says so, and log it at the bottom.
**Rule for the user's other tools:** sketch and chat first, build only after the user OKs the direction (user 2026-10-29).

## D1. Stability first, speed later
- **One thing at a time.** A window makes one sheet / one item per run. A batch window (table) may stay as an extra, reachable from step 1, but the step-by-step window is the main way in.
- **Every WPF event handler is wrapped** (`@safe`): catch the error, keep the traceback in `LAST_ERROR`, show it in the status line. An uncaught error in a handler of a window Revit is showing closes Revit (seen 2026-10-28).
- **IronPython traps:** no `DoubleCollection([..])` (build item by item), no `all(<generator>)`, no f-strings.
- **Never reuse a variable name that holds a window part** (e.g. a loop `for b in …` inside a function whose `b` is the panel's Border): putting a control inside its own child loops WPF forever and closes Revit with no message (3 crashes on 2026-10-29). Name loop variables after what they hold (`bar`, `chip`).
- **Each step checks its own input before Next**, with one plain message naming what to fix. **Create re-checks every step.**
- **Nothing half-made in the model:** one `TransactionGroup` / transaction for the run, a `SubTransaction` per optional item, roll back everything on error. One Ctrl+Z undoes the run.
- **Warn before, not after:** a fit / size check is visible before Create (green = fits, red = what to change).
- **Stale inputs are dropped, never silently reused:** e.g. an arranged layout is reset when the views it was arranged for change, and the user is told.
- **The window never changes the model.** Only Create does, through the shared lib (`lib/av_*.py`), which stays separately testable.
- **Before handing over:** dry runs on a copy, a button harness (window driven from code), and a random-action test of the window (thousands of actions, 0 bugs, 0 caught errors).
- **Test safety (after a crash on 2026-10-29):**
  - A harness must never switch Revit's active view (block `uidoc.ActiveView = …` and assert it): closing that view during the agent's undo breaks the undo.
  - Run tests on a model the user has just saved, one scenario per run, and check after each run that it undid cleanly.
  - If an undo ever fails: stop, tell the user, and ask them to restart Revit before anything else runs (a fix-up in the same session crashed Revit).
  - **Read-only window tests can close Revit too** (2026-10-29): the "saved model first" rule covers every test, read-only ones included.
  - Window harnesses write each method name to a log file on disk as it runs (flushed), so after a crash the log shows the last call.

## D2. Flow: a few steps, Back / Next keep everything
- About **4 steps**. Pattern used for Dàn trang: *1 Presentation → 2 Source and levels → 3 Sheet (optional parts inside it) → 4 Create (summary)*.
- Optional extras (e.g. sections / elevations) are **an option inside the step they belong to**, not a step of their own (user 2026-10-29).
- **Step bar along the top:** done steps get a ✓ and can be clicked to go back.
- **Language EN | VI** at the top right; remembered.
- **Remember the last choices** (pyRevit config). The table window and the step window read the same keys.

## D3. Look
- **Header:** tool icon + tool name + EN | VI. Icons are flat, in the blue style of the Callout căn hộ / Dàn trang icons.
- **Calm controls:** few, large elements. **One blue main button** (Next / Create); the others are plain.
- **On / off choices as chips** (click to toggle), not grids of tick boxes. Rare settings (templates, view types) sit behind a small link.
- **Long lists are short at first:** show the likely items and fold the rest ("9 more · show"); group repeats (e.g. typical floors).
- **Live panel on the right:** a small picture of the result (e.g. the sheet with its boxes), the counts, and the fit status. It updates as the user changes things.
- **Folded boxes** for rarely used settings (e.g. *Side column*, *More*): **closed when nothing in them changed; open when something changed last time, with a one-line reason** (user 2026-10-29).
- **Edit items in place:** drawn / added items are rows the user can rename, change and delete right there; a separate window is only for drawing new ones (user 2026-10-29).
- **Font: Arial** in every tool window (user 2026-10-29); text inside Revit keeps the Revit standard (Arial, width 0.80).
- **Status as lines, not sentences** (user 2026-10-29): the live panel shows a line key (a sample of each line / colour, words only on hover), a ✓ / ✕ badge on the sheet picture, and short coloured status bars (green OK, orange warning, red problem); problems are drawn on the picture (red boxes), the words go in tooltips and the summary.
- **Colours mean the same thing in every tool:** blue = main views / plans, red = sections / elevations, green = location plan / OK, orange = legend / warning, purple = schedule; red text = must fix.

## D4. "Follow ISO settings" switch (company naming)
Rules come from `references/02_naming.md`. The tools read them from one module, `11_pyrevit/AV_Tools.extension/lib/av_naming.py`, a mirror of that file (buttons are shared without the skills folder). When `02_naming.md` changes, update `av_naming.py` in the same change; gaps stay empty there, never guessed.
- **The user picks:** stage (`AC` / `AS` / `AF` / `AFF` / `ACD`; stages whose folders are still `[Chờ bổ sung]` are greyed out) and the folder (item code) for that stage.
- **Filled in and locked:** sheet number `<stage>.<folder NN>.<next free>` (read from the model; 2 digits from `00`, 3 past 99), `Lọc Giai Đoạn Hồ Sơ`, `Lọc Thư Mục Sheet`, and the view template lists (only that folder's templates; `AFF` uses `AF`).
- **Only warned about:** names without accents, not in capitals, or with `Copy 1`.
- **Never locked:** section / elevation names (the drafter sets them, user 2026-10-29) and anything else the naming file marks `Cần xác nhận lại`.
- **Suggest, always allow choosing:** a default folder may be suggested (e.g. from keywords in the source's name) if it costs little code; the user can always pick another (user 2026-10-29).
- Covers and drawing lists are never touched or flagged (02_naming N3).
- One output = one folder and one number, even when it shows several levels (user 2026-10-29).

## D5. Before building a new window
1. Sketch the main step(s) for the user (chat mockup), agree on the direction.
2. Shared logic in `lib/av_<tool>.py` (no UI), the window in `lib/av_<tool>_wizard.py` or the button folder, texts EN / VI in one table.
3. Test as in D1, write the README test log and a plain changelog line.

## Changelog
| Date | Change |
|---|---|
| 2026-10-29 | Created from the Dàn trang hoàn thiện redesign talk (steps, look, folding, inline editing, ISO switch, stability rules). |
| 2026-10-29 | Added: variable-name trap that closed Revit, read-only tests need a saved model too, step log in harnesses. |
