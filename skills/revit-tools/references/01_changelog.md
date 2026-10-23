# revit-tools — changelog (plain words, for the skill log)

| Date | Change |
|---|---|
| 2026-10-21 | Tool set started for Revit 2027 / Dynamo 3.6 |
| 2026-10-21 | Company Revit standard written down from the office template |
| 2026-10-21 | Claude can now read the open Revit model directly through pyRevit |
| 2026-10-21 | New tool: recognises each room's type from its furniture and builds floor and ceiling finishes |
| 2026-10-22 | New tool: basement markings (arrows, aisle paint, speed bumps) placed straight into Revit |
| 2026-10-23 | Basement markings can now read hand-drawn markings already in the model, and put everything placed into one group per level |
| 2026-10-23 | New tool "Dàn trang hoàn thiện": copies a callout once per finish drawing, names it, applies the view template and lays the views out neatly on new sheets |
| 2026-10-23 | "Dàn trang hoàn thiện" now puts all views on one sheet in a neat grid, lets you choose 3 or 4 views, and can leave the template empty for you to add later |
| 2026-10-23 | New "AV Tools" tab in Revit with a "Dàn trang hoàn thiện" button: pick the callout, choose 3 or 4 views, type the sheet number and name |
| 2026-10-23 | "Dàn trang hoàn thiện" button now opens one window with all options at once (callout, 3 or 4 views, view names and templates, scale, sheet number and name) and remembers your last choices |
| 2026-10-23 | "Dàn trang hoàn thiện" can now make many sheets at once, fill each sheet's Lọc Giai Đoạn Hồ Sơ, Lọc Thư Mục Sheet and STT, and give all sheets the same values with one tick |
| 2026-10-23 | "Dàn trang hoàn thiện" can copy a callout to other levels (same area, on that level's plan) and make its views and sheet too |
| 2026-10-23 | "Dàn trang hoàn thiện" checked from start to finish in 6 situations (including mistakes and a failure halfway); the closing message now lists anything you should look at |
| 2026-10-23 | "Dàn trang hoàn thiện" was tested with up to 75 sheets at once. It now warns before batches that are too big or when the PC is low on memory, shows a progress bar you can cancel, and stops safely if memory runs low |
| 2026-10-23 | "Dàn trang hoàn thiện" version 1.0: safer and smoother. Revit warnings no longer interrupt a batch (they're listed at the end), it checks whether a plan is being edited by a colleague, any problem undoes the whole batch, and the window reacts faster while typing |
