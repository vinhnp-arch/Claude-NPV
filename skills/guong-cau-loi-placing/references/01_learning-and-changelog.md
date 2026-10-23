# guong-cau-loi-placing: learning from edits, open points, changelog

The full training history (CT1, CT5, 254HQV, rules M1–M17 with the reasons behind them) is in
`E:\AI\.claude\skills\architecture-cad\07_parking-markings\01_convex-mirrors.md` (20 KB). Read it only when a rule is unclear or needs changing.

## Learning from the user's edited file (workflow step 9)
1. Run `gcldump.scr` on the returned DWG.
2. Run `review_diff.py`. It matches exact positions first, then lists the mirrors moved, deleted and added.
3. Run `review_plot.py`, which draws numbered pictures of the changes per level.
4. Ask **why** only where the reason isn't obvious. A numbered picture works best.
5. Write the answer as a new rule in `SKILL.md` and in the training history above, and add a row below. Accept "just a feeling" answers as defaults, not rules.

## Open points
- Mirror mounting height and diameter for drawing notes: `[Chờ bổ sung]`.
- Which side single dead-end mirrors go on: the user's feeling, no fixed rule.

## Changelog
| Date | Change |
|---|---|
| 2026-10-13/14 | Rules M1–M17 trained with the user on CT1, CT5 and 254HQV (history in `01_convex-mirrors.md`). |
| 2026-10-21 | Token optimisation (user's request). No rule or tool changed. SKILL.md tightened and given a "save tokens" section: run the tools without reading them, except the junction list in `place_main.py`, and read the 20 KB training history only when a rule needs changing. The learning steps, open points and this changelog moved here. Description shortened. The write-permission line was updated to match the global `CLAUDE.md`. |
