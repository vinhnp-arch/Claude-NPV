# -*- coding: utf-8 -*-
"""
Grid heads (Đầu trục) - show / hide / toggle grid bubbles in ONE view
=====================================================================
v0.1 (2026-11-25, user request: "a tool to quickly turn off and on grid heads on a plan"; small window + pick
grids with a rectangle). Shared by the button (Views -> Grid heads, IronPython) and the agent wrapper
25_grid-heads/01_grid_heads.py (CPython / IronPython). Python 2/3, no f-strings.

Only bubble visibility in the given view changes (Grid.ShowBubbleInView / HideBubbleInView). Grid lines, their
2D / 3D extents, other views and the model grids are not touched. Grids of linked models can't be changed by
the API and are not listed.

Ends are named by how each grid sits in the view: a mostly vertical grid has a top and a bottom end, a mostly
horizontal one a left and a right end (the stronger direction wins for angled grids; at exactly 45 deg it is
top / bottom). The same rule works in sections / elevations (grids there are vertical: top / bottom).

  scan(doc, view)                     -> {"rows": [...], "skipped": [(name, why)]}   read-only
  plan(rows, ids, sides, action)      -> [(grid id, end index, new state)]          pure
  apply(doc, view, changes, title)    -> {"changed": n, "skipped": [(name, why)]}  ONE transaction
"""
from Autodesk.Revit import DB

SIDES = ("top", "bottom", "left", "right")
ACTIONS = ("show", "hide", "toggle")
ENDS = (DB.DatumEnds.End0, DB.DatumEnds.End1)
TX_NAME = u"NPV - Grid heads"

# View types where grids can show (plans, sections, elevations, callouts of them).
VIEW_TYPES = (DB.ViewType.FloorPlan, DB.ViewType.CeilingPlan, DB.ViewType.EngineeringPlan, DB.ViewType.AreaPlan,
              DB.ViewType.Section, DB.ViewType.Elevation, DB.ViewType.Detail)


def id_value(eid):
    """ElementId -> int (Revit 2024+ .Value, older .IntegerValue)."""
    try:
        return int(eid.Value)
    except Exception:
        return int(eid.IntegerValue)


def eid(n):
    """int -> ElementId (Int64 overload; a plain int is ambiguous in IronPython)."""
    from System import Int64
    return DB.ElementId(Int64(int(n)))


def view_ok(view):
    """-> (True, None) when grid heads can be set in `view`, else (False, reason key)."""
    if view is None:
        return False, "no_view"
    try:
        if view.IsTemplate:
            return False, "template"
    except Exception:
        pass
    if view.ViewType not in VIEW_TYPES:
        return False, "view_type"
    return True, None


def grid_views_on_sheet(doc, sheet, selected_ids=None):
    """v0.2 (2026-11-25, the user works from sheets): views on `sheet` where grid heads can be set and that show
    grids of this model. A selected viewport wins: -> [its view]. Else every such view, in sheet order. Read-only."""
    sel = set([id_value(i) for i in (selected_ids or [])])
    found = []
    chosen = []
    for vp_id in sheet.GetAllViewports():
        vp = doc.GetElement(vp_id)
        if vp is None:
            continue
        v = doc.GetElement(vp.ViewId)
        if v is None or not view_ok(v)[0]:
            continue
        if DB.FilteredElementCollector(doc, v.Id).OfClass(DB.Grid).GetElementCount() == 0:
            continue
        found.append(v)
        if id_value(vp_id) in sel:
            chosen.append(v)
    return chosen or found


def _curves(grid, view):
    for kind in (DB.DatumExtentType.ViewSpecific, DB.DatumExtentType.Model):
        try:
            cs = list(grid.GetCurvesInView(kind, view))
            if cs:
                return cs
        except Exception:
            pass
    return []


def _to_view(view, p):
    """Model point -> (x, y) in the view's plane (feet), x along RightDirection, y along UpDirection."""
    o = view.Origin
    d = p - o
    return (d.DotProduct(view.RightDirection), d.DotProduct(view.UpDirection))


def sides_of(p0, p1):
    """(x, y) of End0 and End1 in view coordinates -> (side of End0, side of End1). Pure."""
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    if abs(dy) >= abs(dx):
        return ("top", "bottom") if p0[1] > p1[1] else ("bottom", "top")
    return ("right", "left") if p0[0] > p1[0] else ("left", "right")


def scan(doc, view):
    """Every grid of this model shown in `view`, with each end's side and bubble state. Read-only.
    Row: {"id", "name", "sides": (s0, s1), "on": (b0, b1), "can": (c0, c1), "seg": (x0, y0, x1, y1)}."""
    rows = []
    skipped = []
    grids = list(DB.FilteredElementCollector(doc, view.Id).OfClass(DB.Grid))
    for grid in grids:
        name = grid.Name
        try:
            cs = _curves(grid, view)
            if not cs:
                skipped.append((name, u"no curve in this view"))
                continue
            a = _to_view(view, cs[0].GetEndPoint(0))
            b = _to_view(view, cs[-1].GetEndPoint(1))
            s0, s1 = sides_of(a, b)
            on = []
            can = []
            for end in ENDS:
                try:
                    on.append(bool(grid.IsBubbleVisibleInView(end, view)))
                    can.append(True)
                except Exception:
                    on.append(False)
                    can.append(False)
            rows.append({"id": id_value(grid.Id), "name": name, "sides": (s0, s1), "on": tuple(on),
                         "can": tuple(can), "seg": (a[0], a[1], b[0], b[1]),
                         "pinned": bool(getattr(grid, "Pinned", False))})
        except Exception as err:
            skipped.append((name, u"%s" % err))
    rows.sort(key=lambda r: natural_key(r["name"]))
    return {"rows": rows, "skipped": skipped}


def natural_key(text):
    """'XA2' before 'XA10'. Pure."""
    import re
    out = []
    for part in re.split(r"(\d+)", text or u""):
        out.append((0, int(part), u"") if part.isdigit() else (1, 0, part.lower()))
    return out


def plan(rows, ids, sides, action):
    """Which ends change. `ids` = grid ids to work on (None = all rows); `sides` = iterable of SIDES; `action` in
    ACTIONS. -> [(grid id, end index 0/1, new state bool)], only ends whose state really changes. Pure."""
    want = set(sides or [])
    pick = None if ids is None else set([int(i) for i in ids])
    out = []
    for r in rows:
        if pick is not None and r["id"] not in pick:
            continue
        for k in (0, 1):
            if r["sides"][k] not in want or not r["can"][k]:
                continue
            if action == "show":
                new = True
            elif action == "hide":
                new = False
            else:
                new = not r["on"][k]
            if new != r["on"][k]:
                out.append((r["id"], k, new))
    return out


def counts(rows, changes):
    """-> {"grids": n, "on": heads on now, "show": will show, "hide": will hide}. Pure."""
    n_on = 0
    for r in rows:
        for k in (0, 1):
            if r["on"][k]:
                n_on += 1
    show = 0
    for c in changes:
        if c[2]:
            show += 1
    return {"grids": len(rows), "on": n_on, "show": show, "hide": len(changes) - show}


# v0.2 (2026-11-25, user: "the UI is confusing" -> picture-driven window): the window keeps a wanted state per
# end ("targets", {(grid id, end index): bool}), changed by clicking heads or by the quick buttons below.
PRESETS = ("show_all", "hide_all", "top_left", "bottom_right")


def targets_now(rows):
    """Wanted state = current state (nothing changes yet). Pure."""
    out = {}
    for r in rows:
        for k in (0, 1):
            if r["can"][k]:
                out[(r["id"], k)] = r["on"][k]
    return out


def preset(rows, targets, ids, name):
    """Quick button `name` (PRESETS) on the grids `ids` (None = all) -> new targets dict. 'top_left' = heads on
    the top end of vertical grids and the left end of horizontal ones, the other end off; 'bottom_right' the
    reverse. Pure."""
    out = dict(targets)
    pick = None if ids is None else set([int(i) for i in ids])
    for r in rows:
        if pick is not None and r["id"] not in pick:
            continue
        for k in (0, 1):
            if (r["id"], k) not in out:
                continue
            side = r["sides"][k]
            if name == "show_all":
                out[(r["id"], k)] = True
            elif name == "hide_all":
                out[(r["id"], k)] = False
            elif name == "top_left":
                out[(r["id"], k)] = side in ("top", "left")
            elif name == "bottom_right":
                out[(r["id"], k)] = side in ("bottom", "right")
    return out


def changes_from(rows, targets):
    """Targets -> [(grid id, end index, new state)] for ends that differ from now. Pure."""
    out = []
    for r in rows:
        for k in (0, 1):
            want = targets.get((r["id"], k))
            if want is not None and want != r["on"][k]:
                out.append((r["id"], k, want))
    return out


def seg_hits_box(x0, y0, x1, y1, box):
    """True when the segment crosses or lies in box (bx0, by0, bx1, by1), like Revit's crossing pick. Pure
    (Liang-Barsky)."""
    bx0, by0, bx1, by1 = min(box[0], box[2]), min(box[1], box[3]), max(box[0], box[2]), max(box[1], box[3])
    dx = x1 - x0
    dy = y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - bx0), (dx, bx1 - x0), (-dy, y0 - by0), (dy, by1 - y0)):
        if abs(p) < 1e-12:
            if q < 0:
                return False
            continue
        t = q / p
        if p < 0:
            if t > t1:
                return False
            t0 = max(t0, t)
        else:
            if t < t0:
                return False
            t1 = min(t1, t)
    return t0 <= t1


def apply(doc, view, changes, title=None):
    """MODIFIES the model: shows / hides the given bubble ends in `view`, in ONE transaction (one Ctrl+Z).
    A grid Revit refuses is skipped and named; any other error rolls the whole run back and is raised again."""
    res = {"changed": 0, "skipped": []}
    if not changes:
        return res
    t = DB.Transaction(doc, title or TX_NAME)
    t.Start()
    try:
        for gid, k, new in changes:
            grid = doc.GetElement(eid(gid))
            if grid is None:
                res["skipped"].append((u"#%d" % gid, u"not found"))
                continue
            try:
                if new:
                    grid.ShowBubbleInView(ENDS[k], view)
                else:
                    grid.HideBubbleInView(ENDS[k], view)
                res["changed"] += 1
            except Exception as err:
                res["skipped"].append((grid.Name, u"%s" % err))
        if res["changed"]:
            t.Commit()
        else:
            t.RollBack()
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    return res


def run(doc, view, ids, sides, action, commit=True):
    """scan + plan + apply in one call (agent wrapper and the button's Shift+click). commit=False = plan only."""
    data = scan(doc, view)
    changes = plan(data["rows"], ids, sides, action)
    out = {"view": view.Name, "counts": counts(data["rows"], changes), "scan_skipped": data["skipped"],
           "changes": len(changes)}
    if commit:
        out.update(apply(doc, view, changes))
    return out
