# -*- coding: utf-8 -*-
"""
Dàn trang hoàn thiện - drawing window for sections / elevations (v1.12)
======================================================================
Opened from a sheet row's ✎ button (only when that row's "Sect./elev." tick is on).
Shows a clean line drawing of the row's callout, read from the model inside its crop
region (walls, columns, doors / windows, rooms, grids; host + linked models), and lets you:
  - draw a SECTION: click the start, then the end (Shift = horizontal / vertical); it looks to
    the LEFT of the line (the ▲ marks show the looking side); ⇄ flips it,
  - place an ELEVATION: click a point, then tick the directions it looks (N / E / S / W of the plan),
  - set per view: name, depth (0 = to the crop edge), bottom = level + mm, top = level + mm
    (or one set of limits for all), and for all drawn views of the sheet: view types, templates, scale.
After ShowDialog: .result = dict for core.run's "extra_views" (None = cancelled).

READ-ONLY: nothing in the model changes here; core.run makes the views.
IronPython 2.7 (pyRevit button), WPF built in code.
"""
import math

from pyrevit.api import DB
from System.Windows import (Window, Thickness, SizeToContent, WindowStartupLocation, ResizeMode,
                            HorizontalAlignment, VerticalAlignment, TextWrapping, FontWeights, Point)
from System.Windows.Controls import (Canvas, Border, TextBlock, StackPanel, Orientation, Button, ComboBox,
                                     TextBox, CheckBox, RadioButton, ScrollViewer, ScrollBarVisibility,
                                     DockPanel, Dock, GroupBox)
from System.Windows.Media import Brushes, SolidColorBrush, Color, DoubleCollection, PointCollection, FontFamily
from System.Windows.Shapes import Line, Polygon, Ellipse, Polyline
from System.Windows.Input import Keyboard, ModifierKeys, Key, Cursors

import av_dan_trang as core
from av_dan_trang_text import T

FT = core.FT
CANVAS_MAX_W = 820.0
CANVAS_MAX_H = 640.0
M = 24.0                      # px margin around the crop
CUT_MM = 1200.0               # plan cut height above the level
STAIR_BELOW_MM = 200.0        # v2.14 stair runs / landings / railings read from level - 200 mm …
STAIR_ABOVE_MM = 2400.0       # … to level + 2400 mm (Cần xác nhận lại on other models)
SLAB_MM = 400.0               # v2.14 floors whose box is within level ± 400 mm
DOOR_NEAR_MM = 4000.0         # v2.15 doors placed this close to the crop (or inside it) widen the preview (P5 ST02 T7: 3.5 m) ...
DOOR_MIN_W_MM = 1200.0        # ... if at least this wide (stair / lobby doors; as the Callout tool's rule) ...
DOOR_PAD_MM = 1500.0          # ... to show this much round each of them (swing + the space in front)
PICK_PX = 8.0                 # click tolerance
DIR_KEYS = ["N", "E", "S", "W"]
DIR_ARROWS = {"N": u"↑", "E": u"→", "S": u"↓", "W": u"←"}
LETTERS = u"ABCDEFGHJKLMNPQRSTUVWXYZ"
PREFER_SECTION_TYPE = u"MatCatThangMay"                    # P5 lift section type (55 views use its template)
PREFER_SECTION_TPL = u"2.4 Mặt Cắt Chi tiết Thang Máy"
PREFER_ELEV_TPL = u"2.4 Mặt Đứng Chi Tiết Thang Máy"


LAST_ERROR = []             # tracebacks caught by `safe` (tests read them)


def safe(fn):
    """Wrap a WPF event handler: an error inside a handler of a window Revit is showing takes
    the whole of Revit down (seen 2026-10-28), so catch it, keep the traceback and show it in
    the window's status line instead."""
    def wrapper(self, *args):
        try:
            return fn(self, *args)
        except Exception as e:
            import traceback
            LAST_ERROR.append(traceback.format_exc())
            try:
                self.lb_status.Text = u"Error / Lỗi: %s" % e
                self.lb_status.Foreground = Brushes.Firebrick
            except Exception:
                pass
    wrapper.__name__ = fn.__name__
    return wrapper


def _dc(values):
    """DoubleCollection from numbers (built item by item: IronPython can't convert a list)."""
    dc = DoubleCollection()
    for v in values:
        dc.Add(float(v))
    return dc


def _brush(r, g, b, a=255):
    return SolidColorBrush(Color.FromArgb(a, r, g, b))


RED = _brush(211, 47, 47)
BLUE = _brush(25, 118, 210)
WALL = _brush(60, 60, 60)
WALL_FILL = _brush(200, 200, 200)
COL_FILL = _brush(120, 120, 120)
FAINT = _brush(150, 150, 150)
GRID = _brush(120, 160, 120)
SLAB = _brush(185, 185, 185)        # v2.14 floor edges
TREAD = _brush(130, 130, 130)       # v2.14 tread lines
RAIL = _brush(90, 90, 90)           # v2.14 railings
PATH = _brush(25, 118, 210)         # v2.14 stair walk line + arrow


# ---------------------------------------------------------------------------
# Plan geometry inside the callout (read-only)
# ---------------------------------------------------------------------------
def _outline(x0, y0, x1, y1, z0, z1):
    return DB.Outline(DB.XYZ(x0, y0, z0), DB.XYZ(x1, y1, z1))


def _sources(doc):
    """[(document, transform or None)]: the model and every loaded link."""
    out = [(doc, None)]
    for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        ld = li.GetLinkDocument()
        if ld is not None:
            out.append((ld, li.GetTotalTransform()))
    return out


def _to_host(t, p):
    return t.OfPoint(p) if t is not None else p


def _local_box(t, x0, y0, x1, y1, z0, z1):
    """The host box (feet) expressed in a link's coordinates (axis-aligned box around it)."""
    if t is None:
        return x0, y0, x1, y1, z0, z1
    inv = t.Inverse
    pts = [inv.OfPoint(DB.XYZ(x, y, z)) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    return (min(p.X for p in pts), min(p.Y for p in pts), max(p.X for p in pts),
            max(p.Y for p in pts), min(p.Z for p in pts), max(p.Z for p in pts))


def read_plan(doc, callout):
    """What the callout shows at cut height, in model mm:
    {"rect": [x0, y0, x1, y1], "walls": [[(x, y) * 4]], "arcs": [[(x, y)...]], "cols": [[x0, y0, x1, y1]],
     "openings": [[x0, y0, x1, y1]], "rooms": [(x, y, name)], "grids": [((x, y), (x, y), name)]}"""
    corners = core.crop_corners_ft(callout)
    xs = [c[0] for c in corners]
    ys = [c[1] for c in corners]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    lvz = callout.GenLevel.ProjectElevation if callout.GenLevel is not None else 0.0
    cut = lvz + CUT_MM / FT
    crop_mm = [x0 * FT, y0 * FT, x1 * FT, y1 * FT]
    # v2.15: doors on / near the crop edge (the stair shaft's door) widen what is read and shown
    nr, pd = DOOR_NEAR_MM / FT, DOOR_PAD_MM / FT
    vx0, vy0, vx1, vy1 = x0, y0, x1, y1
    for d, t in _sources(doc):
        try:
            bx = _local_box(t, x0 - nr, y0 - nr, x1 + nr, y1 + nr, cut - 0.05, cut + 0.05)
            flt = DB.BoundingBoxIntersectsFilter(_outline(*bx))
            for e in DB.FilteredElementCollector(d).OfCategory(DB.BuiltInCategory.OST_Doors) \
                    .WhereElementIsNotElementType().WherePasses(flt):
                # the insertion point, not the box (P5: a smart-lock door family's box is 13.4 m long);
                # wide doors only (stair doors D2A_ST_OP_TB 1.42 m; apartment doors 0.8-1.0 m)
                try:
                    wp = e.Symbol.get_Parameter(DB.BuiltInParameter.DOOR_WIDTH) or \
                        e.get_Parameter(DB.BuiltInParameter.DOOR_WIDTH)
                    wd = wp.AsDouble() if wp is not None else 0.0
                    p = _to_host(t, e.Location.Point)
                except Exception:
                    continue
                if wd * FT < DOOR_MIN_W_MM:
                    continue
                if not (x0 - nr <= p.X <= x1 + nr and y0 - nr <= p.Y <= y1 + nr):
                    continue
                r_ = wd / 2.0 + pd
                vx0, vy0 = min(vx0, p.X - r_), min(vy0, p.Y - r_)
                vx1, vy1 = max(vx1, p.X + r_), max(vy1, p.Y + r_)
        except Exception:
            LAST_ERROR.append(u"read_plan doors: %s" % d.Title)
    x0, y0, x1, y1 = vx0, vy0, vx1, vy1
    out = {"rect": crop_mm, "view": [x0 * FT, y0 * FT, x1 * FT, y1 * FT], "walls": [], "arcs": [], "cols": [],
           "openings": [], "rooms": [], "grids": []}

    def mm(p):
        return (p.X * FT, p.Y * FT)

    for d, t in _sources(doc):
        bx = _local_box(t, x0, y0, x1, y1, cut - 0.05, cut + 0.05)
        flt = DB.BoundingBoxIntersectsFilter(_outline(*bx))
        # walls: footprint from the location line and the width
        for w in DB.FilteredElementCollector(d).OfClass(DB.Wall).WherePasses(flt):
            try:
                c = w.Location.Curve
                half = w.Width / 2.0
            except Exception:
                continue
            if isinstance(c, DB.Line):
                a, b = c.GetEndPoint(0), c.GetEndPoint(1)
                dv = (b - a)
                if dv.GetLength() < 1e-6:
                    continue
                dv = dv.Normalize()
                n = DB.XYZ(-dv.Y, dv.X, 0) * half
                quad = [a + n, b + n, b - n, a - n]
                out["walls"].append([mm(_to_host(t, p)) for p in quad])
            else:
                out["arcs"].append([mm(_to_host(t, p)) for p in c.Tessellate()])
        # columns (architectural + structural)
        for cat in (DB.BuiltInCategory.OST_Columns, DB.BuiltInCategory.OST_StructuralColumns):
            for e in DB.FilteredElementCollector(d).OfCategory(cat).WhereElementIsNotElementType().WherePasses(flt):
                bb = e.get_BoundingBox(None)
                if bb is None:
                    continue
                a, b = _to_host(t, bb.Min), _to_host(t, bb.Max)
                out["cols"].append([min(a.X, b.X) * FT, min(a.Y, b.Y) * FT, max(a.X, b.X) * FT, max(a.Y, b.Y) * FT])
        # doors / windows: their boxes (host and links; P4 has every door in a link)
        for cat in (DB.BuiltInCategory.OST_Doors, DB.BuiltInCategory.OST_Windows):
            for e in DB.FilteredElementCollector(d).OfCategory(cat).WhereElementIsNotElementType().WherePasses(flt):
                bb = e.get_BoundingBox(None)
                if bb is None:
                    continue
                cs = [_to_host(t, DB.XYZ(a, b, bb.Min.Z)) for a in (bb.Min.X, bb.Max.X) for b in (bb.Min.Y, bb.Max.Y)]
                out["openings"].append([min([c.X for c in cs]) * FT, min([c.Y for c in cs]) * FT,
                                        max([c.X for c in cs]) * FT, max([c.Y for c in cs]) * FT])
        # rooms of a link on the link level at the callout level's height (+-300 mm)
        if t is not None and callout.GenLevel is not None:
            for r in DB.FilteredElementCollector(d).OfCategory(DB.BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
                try:
                    if r.Area <= 0 or r.Location is None or r.Level is None:
                        continue
                    if abs(r.Level.ProjectElevation + t.Origin.Z - lvz) * FT > 300.0:
                        continue
                    p = t.OfPoint(r.Location.Point)
                except Exception:
                    continue
                if x0 <= p.X <= x1 and y0 <= p.Y <= y1:
                    nm = r.get_Parameter(DB.BuiltInParameter.ROOM_NAME)
                    out["rooms"].append((p.X * FT, p.Y * FT, nm.AsString() if nm is not None else u""))
    # v2.14: stairs (runs, landings, treads, walk line), railings and floor edges, host + links,
    # each source read on its own (one failing link never stops the drawing)
    out.update({"stairs": [], "treads": [], "paths": [], "rails": [], "slab": []})

    def seg_add(key, pts):
        """Polyline (host feet) -> clipped segments in mm under `key`."""
        for i in range(len(pts) - 1):
            s_ = _clip(pts[i], pts[i + 1], x0, y0, x1, y1)
            if s_ is not None:
                out[key].append(((s_[0][0] * FT, s_[0][1] * FT), (s_[1][0] * FT, s_[1][1] * FT)))

    def host_pts(t, curves):
        pts = []
        for c in curves:
            for p in c.Tessellate():
                h = _to_host(t, p)
                if not pts or abs(pts[-1][0] - h.X) > 1e-6 or abs(pts[-1][1] - h.Y) > 1e-6:
                    pts.append((h.X, h.Y))
        return pts

    zs0, zs1 = lvz - STAIR_BELOW_MM / FT, lvz + STAIR_ABOVE_MM / FT
    for d, t in _sources(doc):
        try:
            bxs = _local_box(t, x0, y0, x1, y1, zs0, zs1)
            flt_s = DB.BoundingBoxIntersectsFilter(_outline(*bxs))
            for st in DB.FilteredElementCollector(d).OfClass(DB.Architecture.Stairs).WherePasses(flt_s):
                try:
                    depth = st.ActualTreadDepth
                except Exception:
                    depth = 0.0
                landing_boxes = []          # (x0, y0, x1, y1) in the source's coordinates
                for lid in st.GetStairsLandings():
                    try:
                        lp = []
                        for c_ in d.GetElement(lid).GetFootprintBoundary():
                            lp.extend([c_.GetEndPoint(0), c_.GetEndPoint(1)])
                        landing_boxes.append((min([q.X for q in lp]), min([q.Y for q in lp]),
                                              max([q.X for q in lp]), max([q.Y for q in lp])))
                    except Exception:
                        pass
                for rid in st.GetStairsRuns():
                    run = d.GetElement(rid)
                    bb = run.get_BoundingBox(None) if run is not None else None
                    if bb is None or bb.Max.Z < bxs[4] or bb.Min.Z > bxs[5]:
                        continue
                    fp = host_pts(t, list(run.GetFootprintBoundary()))
                    seg_add("stairs", fp + fp[:1])
                    path = list(run.GetStairsPath())
                    pp = host_pts(t, path)
                    if len(pp) >= 2:
                        out["paths"].append([(p[0] * FT, p[1] * FT) for p in pp])
                    # tread lines: across each straight piece of the walk line every tread depth, cut
                    # to the run's own outline; none on a landing (a bent walk line crosses one)
                    edges = []
                    for c_ in run.GetFootprintBoundary():
                        tes = list(c_.Tessellate())
                        for k_ in range(len(tes) - 1):
                            edges.append((tes[k_], tes[k_ + 1]))
                    for pc_ in (path if len(path) == 1 else []):    # a bent walk line (U run sketched with
                        if not isinstance(pc_, DB.Line) or depth <= 1e-6:   # its landing): outline only
                            continue
                        a, b = pc_.GetEndPoint(0), pc_.GetEndPoint(1)
                        ln_ = a.DistanceTo(b)
                        if ln_ < 1.5 * depth:
                            continue
                        dv = (b - a).Normalize()
                        nu = DB.XYZ(-dv.Y, dv.X, 0)
                        n_ = int(round(ln_ / depth))
                        for i in range(1, n_):
                            c = a + dv * (depth * i)
                            if _in_boxes(c, landing_boxes):
                                continue
                            # across the run outline through c (ActualRunWidth is 0 on P4's linked stairs)
                            span = _span_across(c, nu, edges)
                            if span is None:
                                continue
                            p1, p2 = _to_host(t, c + nu * span[0]), _to_host(t, c + nu * span[1])
                            seg_add("treads", [(p1.X, p1.Y), (p2.X, p2.Y)])
                for lid in st.GetStairsLandings():
                    ld_ = d.GetElement(lid)
                    bb = ld_.get_BoundingBox(None) if ld_ is not None else None
                    if bb is None or bb.Max.Z < bxs[4] or bb.Min.Z > bxs[5]:
                        continue
                    fp = host_pts(t, list(ld_.GetFootprintBoundary()))
                    seg_add("stairs", fp + fp[:1])
            for rl in DB.FilteredElementCollector(d).OfClass(DB.Architecture.Railing).WherePasses(flt_s):
                try:
                    seg_add("rails", host_pts(t, list(rl.GetPath())))
                except Exception:
                    pass
            # floors around this level: their sketch (outline + openings)
            bxf = _local_box(t, x0, y0, x1, y1, lvz - SLAB_MM / FT, lvz + SLAB_MM / FT)
            flt_f = DB.BoundingBoxIntersectsFilter(_outline(*bxf))
            for f in DB.FilteredElementCollector(d).OfClass(DB.Floor).WherePasses(flt_f):
                try:
                    sk = d.GetElement(f.SketchId)
                    for arr in sk.Profile:
                        seg_add("slab", host_pts(t, list(arr)))
                except Exception:
                    pass
        except Exception:
            LAST_ERROR.append(u"read_plan stairs: %s" % d.Title)
    # rooms of the callout's level (host model) with their names
    for r in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
        try:
            if r.Area <= 0 or r.LevelId != callout.GenLevel.Id:
                continue
            p = r.Location.Point
        except Exception:
            continue
        if x0 <= p.X <= x1 and y0 <= p.Y <= y1:
            nm = r.get_Parameter(DB.BuiltInParameter.ROOM_NAME)
            out["rooms"].append((p.X * FT, p.Y * FT, nm.AsString() if nm is not None else u""))
    # grids, clipped to the crop: the host's, then linked grids with a name not seen yet
    # (P5: two structure links both carry the grids; one line per name, host first)
    seen = set()
    for d, t in _sources(doc):
        for g in DB.FilteredElementCollector(d).OfClass(DB.Grid):
            try:
                c = g.Curve
                nm = g.Name
            except Exception:
                continue
            if not isinstance(c, DB.Line) or nm in seen:
                continue
            a, b = _to_host(t, c.GetEndPoint(0)), _to_host(t, c.GetEndPoint(1))
            seg = _clip((a.X, a.Y), (b.X, b.Y), x0, y0, x1, y1)
            if seg is not None:
                seen.add(nm)
                out["grids"].append(((seg[0][0] * FT, seg[0][1] * FT), (seg[1][0] * FT, seg[1][1] * FT), nm))
    return out


def _in_boxes(p, boxes, tol=1e-3):
    """v2.14: point p (XYZ) strictly inside one of the boxes (x0, y0, x1, y1)."""
    for b in boxes:
        if b[0] + tol < p.X < b[2] - tol and b[1] + tol < p.Y < b[3] - tol:
            return True
    return False


def _span_across(c, nu, edges):
    """v2.14: the stretch [s0, s1] along c + s * nu that lies inside the outline `edges` [(XYZ, XYZ)]
    and contains c (s = 0); None when c is outside."""
    hits = []
    for p, q in edges:
        ex, ey = q.X - p.X, q.Y - p.Y
        den = nu.X * ey - nu.Y * ex
        if abs(den) < 1e-12:
            continue
        wx, wy = p.X - c.X, p.Y - c.Y
        s = (wx * ey - wy * ex) / den
        u = (wx * nu.Y - wy * nu.X) / den
        if -1e-9 <= u <= 1.0 + 1e-9:
            hits.append(s)
    hits.sort()
    lo, hi = None, None
    for s in hits:
        if s <= 1e-9:
            lo = s
        elif hi is None:
            hi = s
    if lo is None or hi is None or hi - lo < 1e-6:
        return None
    return lo, hi


def _clip(p, q, x0, y0, x1, y1):
    """Liang-Barsky: the part of segment p-q inside the box, or None."""
    t0, t1 = 0.0, 1.0
    dx, dy = q[0] - p[0], q[1] - p[1]
    for pp, qq in ((-dx, p[0] - x0), (dx, x1 - p[0]), (-dy, p[1] - y0), (dy, y1 - p[1])):
        if abs(pp) < 1e-12:
            if qq < 0:
                return None
        else:
            r = qq / pp
            if pp < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
    if t0 > t1:
        return None
    return (p[0] + t0 * dx, p[1] + t0 * dy), (p[0] + t1 * dx, p[1] + t1 * dy)


def _to_float(text):
    try:
        return float((text or u"").strip().replace(u",", u"."))
    except Exception:
        return None


# ---------------------------------------------------------------------------
# The window
# ---------------------------------------------------------------------------
class DrawWindow(Window):
    """Draw sections / elevations on one callout. `data` = the row's earlier result (to edit),
    `remembered` = last settings {section_type, elevation_type, section_template, elevation_template,
    scale, bottom_level, bottom_mm, top_level, top_mm, same_limits}."""

    def __init__(self, doc, callout, lang, data=None, remembered=None, plan=None):
        self.doc, self.callout, self.lang = doc, callout, lang
        self.FontFamily = FontFamily("Arial")      # every NPV_Tool window (user 2026-10-29)
        self.result = None
        self.items = []             # dicts (see core.DEFAULTS["extra_views"]) + "_ui"
        self.sel = None
        self.p1 = None              # first click of a section being drawn
        self.rubber = None
        self.ready = False
        rem = dict(remembered or {})
        if data:
            for k in ("section_type", "elevation_type", "section_template", "elevation_template", "scale"):
                if data.get(k) is not None:
                    rem[k] = data[k]
        self.plan = plan if plan is not None else read_plan(doc, callout)
        self.crop = list(self.plan["rect"])           # v2.15: the callout's crop ...
        x0, y0, x1, y1 = self.plan.get("view") or self.plan["rect"]   # ... and what is shown (to its doors)
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1
        w, h = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
        self.k = min((CANVAS_MAX_W - 2 * M) / w, (CANVAS_MAX_H - 2 * M) / h)
        self.cw, self.ch = w * self.k + 2 * M, h * self.k + 2 * M
        # levels for the limit combos: "" = callout's level / level above, then every level by height
        self.levels = [lv.Name for lv in core.levels_by_height(doc)]

        L = lang
        self.Title = T(L, "dw_title", callout.Name)
        self.SizeToContent = SizeToContent.WidthAndHeight
        self.ResizeMode = ResizeMode.NoResize
        self.WindowStartupLocation = WindowStartupLocation.CenterOwner
        root = DockPanel()
        root.Margin = Thickness(10)

        # --- top: tools + hint
        top = StackPanel()
        DockPanel.SetDock(top, Dock.Top)
        bar = StackPanel()
        bar.Orientation = Orientation.Horizontal
        lb = TextBlock()
        lb.Text = T(L, "dw_tool")
        lb.VerticalAlignment = VerticalAlignment.Center
        lb.Margin = Thickness(0, 0, 8, 0)
        bar.Children.Add(lb)
        self.rb = {}
        for key, txt in (("select", "dw_t_select"), ("section", "dw_t_section"), ("elevation", "dw_t_elev")):
            r = RadioButton()
            r.Content = T(L, txt)
            r.GroupName = "tool"
            r.Margin = Thickness(0, 0, 14, 0)
            r.VerticalAlignment = VerticalAlignment.Center
            r.Checked += self.tool_changed
            bar.Children.Add(r)
            self.rb[key] = r
        top.Children.Add(bar)
        hint = TextBlock()
        hint.Text = T(L, "dw_hint")
        hint.Foreground = Brushes.Gray
        hint.TextWrapping = TextWrapping.Wrap
        hint.MaxWidth = self.cw + 450
        hint.Margin = Thickness(0, 4, 0, 6)
        top.Children.Add(hint)
        root.Children.Add(top)

        # --- bottom: status + buttons
        bottom = DockPanel()
        DockPanel.SetDock(bottom, Dock.Bottom)
        bottom.Margin = Thickness(0, 8, 0, 0)
        bts = StackPanel()
        bts.Orientation = Orientation.Horizontal
        DockPanel.SetDock(bts, Dock.Right)
        for key, handler in (("dw_clear", self.clear_click), ("dw_ok", self.ok_click), ("dw_cancel", self.cancel_click)):
            b = Button()
            b.Content = T(L, key)
            b.MinWidth = 110
            b.Height = 26
            b.Padding = Thickness(10, 0, 10, 0)
            b.Margin = Thickness(8, 0, 0, 0)
            b.Click += handler
            if key == "dw_ok":
                b.FontWeight = FontWeights.Bold
            bts.Children.Add(b)
        bottom.Children.Add(bts)
        self.lb_status = TextBlock()
        self.lb_status.TextWrapping = TextWrapping.Wrap
        self.lb_status.VerticalAlignment = VerticalAlignment.Center
        bottom.Children.Add(self.lb_status)
        root.Children.Add(bottom)

        # --- right: settings + list of drawn views
        right = StackPanel()
        right.Width = 450
        right.Margin = Thickness(10, 0, 0, 0)
        DockPanel.SetDock(right, Dock.Right)
        right.Children.Add(self.build_settings(rem))
        head = TextBlock()
        head.Text = T(L, "dw_items")
        head.FontWeight = FontWeights.SemiBold
        head.Margin = Thickness(0, 8, 0, 4)
        right.Children.Add(head)
        self.sp_items = StackPanel()
        sv = ScrollViewer()
        sv.Height = max(200.0, self.ch - 250.0)
        sv.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        sv.Content = self.sp_items
        right.Children.Add(sv)
        root.Children.Add(right)

        # --- centre: canvas
        self.canvas = Canvas()
        self.canvas.Width = self.cw
        self.canvas.Height = self.ch
        self.canvas.Background = Brushes.White
        self.canvas.ClipToBounds = True
        self.canvas.MouseLeftButtonDown += self.mouse_down
        self.canvas.MouseMove += self.mouse_move
        self.canvas.MouseRightButtonDown += self.right_down
        frame = Border()
        frame.BorderBrush = Brushes.Gray
        frame.BorderThickness = Thickness(1)
        frame.Child = self.canvas
        frame.VerticalAlignment = VerticalAlignment.Top
        root.Children.Add(frame)
        self.Content = root
        self.KeyDown += self.key_down

        for it in (data or {}).get("items") or []:
            self.add_item(dict(it), select=False)
        self.ready = True
        self.rb["section"].IsChecked = True
        self.redraw()
        self.lb_status.Text = T(L, "dw_loading", len(self.plan["walls"]) + len(self.plan["arcs"]),
                                len(self.plan["cols"]), len(self.plan["openings"]), len(self.plan["rooms"]),
                                len(self.plan["grids"]))

    # ------------------------------------------------------------ settings
    def build_settings(self, rem):
        L = self.lang
        gb = GroupBox()
        gb.Header = T(L, "dw_settings")
        sp = StackPanel()
        gb.Content = sp
        s_types = core.list_section_types(self.doc)
        e_types = core.list_elevation_types(self.doc)
        s_tpls, e_tpls = core.list_vertical_templates(self.doc)
        none = T(L, "none_tpl")
        self.s_types, self.e_types, self.s_tpls, self.e_tpls = s_types, e_types, s_tpls, e_tpls

        def row(label, ctl):
            dp = DockPanel()
            dp.Margin = Thickness(0, 2, 0, 2)
            lb = TextBlock()
            lb.Text = label
            lb.Width = 170
            lb.VerticalAlignment = VerticalAlignment.Center
            DockPanel.SetDock(lb, Dock.Left)
            dp.Children.Add(lb)
            dp.Children.Add(ctl)
            sp.Children.Add(dp)
            return ctl

        def combo(items, want, prefer=None):
            cb = ComboBox()
            cb.ItemsSource = items
            if want in items:
                cb.SelectedItem = want
            elif prefer and prefer in items:
                cb.SelectedItem = prefer
            elif items:
                cb.SelectedIndex = 0
            return cb

        self.cb_s_type = row(T(L, "dw_s_type"), combo(s_types, rem.get("section_type"), PREFER_SECTION_TYPE))
        self.cb_e_type = row(T(L, "dw_e_type"), combo(e_types, rem.get("elevation_type")))
        st = rem.get("section_template")
        if st is None:
            st = PREFER_SECTION_TPL if PREFER_SECTION_TPL in s_tpls else u""
        self.cb_s_tpl = row(T(L, "dw_s_tpl"), combo([none] + s_tpls, st or none))
        et = rem.get("elevation_template")
        if et is None:
            et = PREFER_ELEV_TPL if PREFER_ELEV_TPL in e_tpls else u""
        self.cb_e_tpl = row(T(L, "dw_e_tpl"), combo([none] + e_tpls, et or none))
        self.tb_scale = row(T(L, "dw_scale"), TextBox())
        self.tb_scale.Text = u"%s" % int(rem.get("scale") or 0)
        # shared limits
        self.ck_same = CheckBox()
        self.ck_same.Content = T(L, "dw_all_limits")
        self.ck_same.Margin = Thickness(0, 6, 0, 2)
        self.ck_same.IsChecked = bool(rem.get("same_limits", False))
        self.ck_same.Checked += self.same_changed
        self.ck_same.Unchecked += self.same_changed
        sp.Children.Add(self.ck_same)
        self.shared = self.limit_controls({"bottom_level": rem.get("bottom_level", u""),
                                           "bottom_mm": rem.get("bottom_mm", core.DEFAULT_BOTTOM_MM),
                                           "top_level": rem.get("top_level", u""),
                                           "top_mm": rem.get("top_mm", core.DEFAULT_TOP_MM)})
        sp.Children.Add(self.shared["panel"])
        return gb

    def level_items(self, which):
        own = T(self.lang, "dw_lv_own" if which == "bottom" else "dw_lv_above")
        return [own] + self.levels

    def limit_controls(self, it):
        """Bottom [level] [mm]   Top [level] [mm] -> dict of controls + panel."""
        L = self.lang
        sp = StackPanel()
        sp.Orientation = Orientation.Horizontal
        sp.Margin = Thickness(0, 2, 0, 2)
        ctl = {"panel": sp}
        for which, key_lv, key_mm in (("bottom", "bottom_level", "bottom_mm"), ("top", "top_level", "top_mm")):
            lb = TextBlock()
            lb.Text = T(L, "dw_" + which)
            lb.Margin = Thickness(0 if which == "bottom" else 10, 0, 4, 0)
            lb.VerticalAlignment = VerticalAlignment.Center
            sp.Children.Add(lb)
            cb = ComboBox()
            cb.Width = 120
            items = self.level_items(which)
            cb.ItemsSource = items
            want = it.get(key_lv) or u""
            cb.SelectedIndex = items.index(want) if want and want in items else 0
            sp.Children.Add(cb)
            tb = TextBox()
            tb.Width = 52
            tb.Margin = Thickness(4, 0, 0, 0)
            tb.Text = u"%+d" % int(round(float(it.get(key_mm, 0))))
            sp.Children.Add(tb)
            ctl[which] = (cb, tb)
        return ctl

    def read_limits(self, ctl, bad, label):
        out = {}
        for which in ("bottom", "top"):
            cb, tb = ctl[which]
            out[which + "_level"] = self.levels[cb.SelectedIndex - 1] if cb.SelectedIndex > 0 else u""
            v = _to_float(tb.Text)
            if v is None:
                bad.append(u"%s %s" % (label, T(self.lang, "dw_" + which)))
                v = 0.0
            out[which + "_mm"] = v
        return out

    @safe
    def same_changed(self, sender, args):
        same = bool(self.ck_same.IsChecked)
        for it in self.items:
            it["_ui"]["limits"]["panel"].IsEnabled = not same

    # ------------------------------------------------------------ coordinates
    def px(self, x):
        return M + (x - self.x0) * self.k

    def py(self, y):
        return M + (self.y1 - y) * self.k

    def model(self, p):
        return (self.x0 + (p.X - M) / self.k, self.y1 - (p.Y - M) / self.k)

    # ------------------------------------------------------------ items
    def next_section_name(self):
        used = set(it.get("name") for it in self.items if it["kind"] == "section")
        n = 1
        while u"%d-%d" % (n, n) in used:
            n += 1
        return u"%d-%d" % (n, n)

    def add_item(self, it, select=True):
        it.setdefault("depth_mm", 0)
        if "bottom_mm" not in it:
            # a newly drawn view starts with the shared limits (default level -300 / level above +300)
            cur = self.read_limits(self.shared, [], u"")
            for k, v in cur.items():
                it.setdefault(k, v)
        if it["kind"] == "section":
            it.setdefault("name", self.next_section_name())
        else:
            it.setdefault("dirs", list(DIR_KEYS))
        it["_ui"] = self.item_row(it)
        self.items.append(it)
        self.sp_items.Children.Add(it["_ui"]["panel"])
        if select:
            self.select(it)
        self.refresh()

    def item_row(self, it):
        L = self.lang
        b = Border()
        b.BorderThickness = Thickness(1)
        b.BorderBrush = Brushes.LightGray
        b.Padding = Thickness(6, 4, 6, 4)
        b.Margin = Thickness(0, 0, 0, 4)
        sp = StackPanel()
        b.Child = sp
        ui = {"panel": b}
        line1 = DockPanel()
        rm = Button()
        rm.Content = u"✕"
        rm.Width = 24
        rm.Padding = Thickness(0)
        DockPanel.SetDock(rm, Dock.Right)
        rm.Click += lambda s, a: self.remove_item(it)
        line1.Children.Add(rm)
        kind = TextBlock()
        kind.Text = T(L, "dw_sec" if it["kind"] == "section" else "dw_elev")
        kind.FontWeight = FontWeights.SemiBold
        kind.Width = 80
        kind.VerticalAlignment = VerticalAlignment.Center
        DockPanel.SetDock(kind, Dock.Left)
        line1.Children.Add(kind)
        inner = StackPanel()
        inner.Orientation = Orientation.Horizontal
        if it["kind"] == "section":
            tb = TextBox()
            tb.Width = 70
            tb.Text = it.get("name") or u""
            tb.ToolTip = T(L, "dw_name")
            tb.TextChanged += lambda s, a: self.name_changed(it)
            inner.Children.Add(tb)
            ui["name"] = tb
            fl = Button()
            fl.Content = T(L, "dw_flip")
            fl.Margin = Thickness(6, 0, 0, 0)
            fl.Padding = Thickness(6, 0, 6, 0)
            fl.Click += lambda s, a: self.flip(it)
            inner.Children.Add(fl)
        else:
            ui["dirs"] = {}
            for key in DIR_KEYS:
                ck = CheckBox()
                ck.Content = DIR_ARROWS[key]
                ck.Margin = Thickness(0, 0, 8, 0)
                ck.VerticalAlignment = VerticalAlignment.Center
                ck.IsChecked = key in (it.get("dirs") or [])
                ck.Click += lambda s, a: self.dirs_changed(it)
                inner.Children.Add(ck)
                ui["dirs"][key] = ck
            lab = TextBlock()
            lab.Foreground = Brushes.Gray
            lab.VerticalAlignment = VerticalAlignment.Center
            inner.Children.Add(lab)
            ui["letters"] = lab
        line1.Children.Add(inner)
        sp.Children.Add(line1)
        line2 = StackPanel()
        line2.Orientation = Orientation.Horizontal
        line2.Margin = Thickness(0, 3, 0, 0)
        lb = TextBlock()
        lb.Text = T(L, "dw_depth")
        lb.VerticalAlignment = VerticalAlignment.Center
        lb.Margin = Thickness(0, 0, 4, 0)
        line2.Children.Add(lb)
        dp = TextBox()
        dp.Width = 60
        dp.Text = u"%d" % int(round(float(it.get("depth_mm") or 0)))
        dp.LostFocus += lambda s, a: self.redraw()
        line2.Children.Add(dp)
        ui["depth"] = dp
        sp.Children.Add(line2)
        # view type of THIS view: "(as set above)" = the section / elevation type for all drawn views
        line3 = StackPanel()
        line3.Orientation = Orientation.Horizontal
        line3.Margin = Thickness(0, 3, 0, 0)
        lb = TextBlock()
        lb.Text = T(L, "dw_vtype")
        lb.VerticalAlignment = VerticalAlignment.Center
        lb.Margin = Thickness(0, 0, 4, 0)
        line3.Children.Add(lb)
        vt = ComboBox()
        vt.Width = 250
        types = self.s_types if it["kind"] == "section" else self.e_types
        items = [T(L, "dw_vtype_same")] + list(types)
        vt.ItemsSource = items
        want = it.get("view_type") or u""
        vt.SelectedIndex = items.index(want) if want and want in items else 0
        line3.Children.Add(vt)
        ui["vtype"] = vt
        sp.Children.Add(line3)
        ui["limits"] = self.limit_controls(it)
        ui["limits"]["panel"].IsEnabled = not bool(self.ck_same.IsChecked)
        sp.Children.Add(ui["limits"]["panel"])
        b.MouseLeftButtonDown += lambda s, a: self.select(it)
        return ui

    @safe
    def name_changed(self, it):
        it["name"] = (it["_ui"]["name"].Text or u"").strip()
        self.redraw()

    @safe
    def dirs_changed(self, it):
        it["dirs"] = [k for k in DIR_KEYS if it["_ui"]["dirs"][k].IsChecked]
        self.refresh()

    @safe
    def flip(self, it):
        it["p1"], it["p2"] = it["p2"], it["p1"]
        self.redraw()

    @safe
    def remove_item(self, it):
        self.sp_items.Children.Remove(it["_ui"]["panel"])
        self.items.remove(it)
        if self.sel is it:
            self.sel = None
        self.refresh()

    @safe
    def select(self, it):
        self.sel = it
        for x in self.items:
            x["_ui"]["panel"].BorderBrush = BLUE if x is it else Brushes.LightGray
        self.redraw()

    def letters(self):
        """Elevation view letters A, B, C … in item order, N E S W within an item."""
        out, k = {}, 0
        for it in self.items:
            if it["kind"] != "elevation":
                continue
            names = {}
            for key in DIR_KEYS:
                if key in (it.get("dirs") or []):
                    names[key] = LETTERS[k % len(LETTERS)] + (u"%d" % (k // len(LETTERS)) if k >= len(LETTERS) else u"")
                    k += 1
            out[id(it)] = names
        return out

    @safe
    def refresh(self):
        lt = self.letters()
        n_s = n_e = 0
        for it in self.items:
            if it["kind"] == "section":
                n_s += 1
            else:
                names = lt.get(id(it), {})
                n_e += len(names)
                it["_ui"]["letters"].Text = u"  " + u" ".join(u"%s=%s" % (DIR_ARROWS[k], names[k]) for k in DIR_KEYS if k in names)
        if self.ready:
            self.lb_status.Text = T(self.lang, "dw_counts", n_s, n_e) if self.items else T(self.lang, "dw_none")
        self.redraw()

    # ------------------------------------------------------------ drawing
    def arrow_head(self, a, b, brush):
        """v2.14: small filled arrow head at b, pointing from a to b (walk line = up)."""
        ax, ay, bx, by = self.px(a[0]), self.py(a[1]), self.px(b[0]), self.py(b[1])
        dx, dy = bx - ax, by - ay
        ln = math.hypot(dx, dy)
        if ln < 1e-6:
            return
        ux, uy = dx / ln, dy / ln
        s = 7.0
        pts = [(bx, by), (bx - ux * s - uy * s * 0.45, by - uy * s + ux * s * 0.45),
               (bx - ux * s + uy * s * 0.45, by - uy * s - ux * s * 0.45)]
        self.poly(pts, brush, brush, 0.5, px=True)

    def line(self, a, b, brush, w=1.0, dash=None):
        ln = Line()
        ln.X1, ln.Y1, ln.X2, ln.Y2 = self.px(a[0]), self.py(a[1]), self.px(b[0]), self.py(b[1])
        ln.Stroke = brush
        ln.StrokeThickness = w
        if dash:
            ln.StrokeDashArray = _dc(dash)
        self.canvas.Children.Add(ln)
        return ln

    def poly(self, pts, fill, stroke=None, w=1.0, px=False):
        pg = Polygon()
        pc = PointCollection()
        for p in pts:
            pc.Add(Point(p[0], p[1]) if px else Point(self.px(p[0]), self.py(p[1])))
        pg.Points = pc
        pg.Fill = fill
        if stroke is not None:
            pg.Stroke = stroke
            pg.StrokeThickness = w
        self.canvas.Children.Add(pg)
        return pg

    def text(self, x, y, s, brush=Brushes.Black, size=11, bold=False, px=False):
        tb = TextBlock()
        tb.Text = s
        tb.FontSize = size
        tb.Foreground = brush
        if bold:
            tb.FontWeight = FontWeights.Bold
        Canvas.SetLeft(tb, x if px else self.px(x))
        Canvas.SetTop(tb, y if px else self.py(y))
        self.canvas.Children.Add(tb)
        return tb

    def depth_ft(self, it, look, origin):
        v = _to_float(it["_ui"]["depth"].Text) if "_ui" in it else None
        if v:
            return v
        c0, c1, c2, c3 = self.crop
        corners = [(c0, c1), (c2, c1), (c2, c3), (c0, c3)]
        return core.depth_to_edge_ft(origin[0] / FT, origin[1] / FT, look[0], look[1],
                                     [(c[0] / FT, c[1] / FT) for c in corners]) * FT

    @safe
    def redraw(self):
        if not hasattr(self, "canvas"):
            return
        cv = self.canvas
        cv.Children.Clear()
        P = self.plan
        # crop border (v2.15: the view may show more, up to the doors: the crop is dashed)
        c0, c1, c2, c3 = self.crop
        if [c0, c1, c2, c3] == [self.x0, self.y0, self.x1, self.y1]:
            self.poly([(c0, c1), (c2, c1), (c2, c3), (c0, c3)], Brushes.Transparent, FAINT, 1.0)
        for a, b in (((c0, c1), (c2, c1)), ((c2, c1), (c2, c3)), ((c2, c3), (c0, c3)), ((c0, c3), (c0, c1))):
            self.line(a, b, PATH, 1.2, [6, 4])
        for a, b, name in P["grids"]:
            self.line(a, b, GRID, 0.8, [8, 3, 2, 3])
            self.text(a[0], a[1], name, GRID, 10)
        for q in P["walls"]:
            self.poly(q, WALL_FILL, WALL, 0.8)
        for arc in P["arcs"]:
            pl = Polyline()
            pc = PointCollection()
            for p in arc:
                pc.Add(Point(self.px(p[0]), self.py(p[1])))
            pl.Points = pc
            pl.Stroke = WALL
            pl.StrokeThickness = 3.0
            cv.Children.Add(pl)
        for c in P["cols"]:
            self.poly([(c[0], c[1]), (c[2], c[1]), (c[2], c[3]), (c[0], c[3])], COL_FILL, WALL, 0.8)
        for o in P["openings"]:
            self.poly([(o[0], o[1]), (o[2], o[1]), (o[2], o[3]), (o[0], o[3])], Brushes.White, FAINT, 0.8)
        for x, y, name in P["rooms"]:
            self.text(x, y, name, FAINT, 10)
        # v2.14: floors, stairs (runs, landings, treads, walk line), railings
        for a, b in P.get("slab") or []:
            self.line(a, b, SLAB, 0.7)
        for a, b in P.get("treads") or []:
            self.line(a, b, TREAD, 0.6)
        for a, b in P.get("stairs") or []:
            self.line(a, b, WALL, 1.1)
        for a, b in P.get("rails") or []:
            self.line(a, b, RAIL, 1.0)
        for pts in P.get("paths") or []:
            for i in range(len(pts) - 1):
                self.line(pts[i], pts[i + 1], PATH, 0.9)
            self.arrow_head(pts[-2], pts[-1], PATH)
        lt = self.letters()
        for it in self.items:
            brush = BLUE if it is self.sel else RED
            if it["kind"] == "section":
                self.draw_section(it, brush)
            else:
                self.draw_elevation(it, brush, lt.get(id(it), {}))

    def draw_section(self, it, brush):
        a, b = it["p1"], it["p2"]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1.0
        ux, uy = dx / L, dy / L
        look = (-uy, ux)                                   # left of p1 -> p2
        mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
        d = self.depth_ft(it, look, mid)
        # far clip area (faint dashed box)
        far_a = (a[0] + look[0] * d, a[1] + look[1] * d)
        far_b = (b[0] + look[0] * d, b[1] + look[1] * d)
        self.line(a, far_a, brush, 0.6, [4, 3])
        self.line(b, far_b, brush, 0.6, [4, 3])
        self.line(far_a, far_b, brush, 0.6, [4, 3])
        self.line(a, b, brush, 2.0)
        # ▲ at both ends towards the looking side (screen y is down)
        s = 9.0
        for e, inward in ((a, 1.0), (b, -1.0)):
            ex, ey = self.px(e[0]), self.py(e[1])
            lx, ly = look[0], -look[1]
            tx, ty = ux * inward, -uy * inward
            pts = [(ex, ey), (ex + tx * s * 1.2, ey + ty * s * 1.2), (ex + lx * s, ey + ly * s)]
            self.poly(pts, brush, px=True)
        self.text(self.px(a[0]) - 6 - look[0] * 16, self.py(a[1]) - 8 + look[1] * 16, it.get("name") or u"",
                  brush, 11, True, px=True)

    def draw_elevation(self, it, brush, names):
        x, y = self.px(it["p"][0]), self.py(it["p"][1])
        r = 8.0
        el = Ellipse()
        el.Width = el.Height = 2 * r
        el.Stroke = brush
        el.StrokeThickness = 1.5
        el.Fill = Brushes.White
        Canvas.SetLeft(el, x - r)
        Canvas.SetTop(el, y - r)
        self.canvas.Children.Add(el)
        for key in it.get("dirs") or []:
            dx, dy = core.DIRS[key]
            sx, sy = dx, -dy                              # screen
            nx, ny = -sy, sx
            tip = (x + sx * (r + 9), y + sy * (r + 9))
            pts = [(x + sx * r + nx * 6, y + sy * r + ny * 6), tip, (x + sx * r - nx * 6, y + sy * r - ny * 6)]
            self.poly(pts, brush, px=True)
            if key in names:
                self.text(tip[0] + sx * 4 - 4, tip[1] + sy * 4 - 8, names[key], brush, 11, True, px=True)

    # ------------------------------------------------------------ mouse / keys
    def tool(self):
        for k, r in self.rb.items():
            if r.IsChecked:
                return k
        return "select"

    @safe
    def tool_changed(self, sender, args):
        self.cancel_rubber()
        if hasattr(self, "canvas"):
            self.canvas.Cursor = Cursors.Arrow if self.tool() == "select" else Cursors.Cross

    def cancel_rubber(self):
        self.p1 = None
        if self.rubber is not None and hasattr(self, "canvas"):
            self.canvas.Children.Remove(self.rubber)
        self.rubber = None

    def snapped(self, p):
        """Shift: make the section line horizontal or vertical."""
        if self.p1 is None or not (Keyboard.Modifiers & ModifierKeys.Shift):
            return p
        if abs(p[0] - self.p1[0]) >= abs(p[1] - self.p1[1]):
            return (p[0], self.p1[1])
        return (self.p1[0], p[1])

    def click_at(self, model_pt, shift=False):
        """One left click at a model point (mm); used by the mouse and by tests."""
        tool = self.tool()
        if tool == "section":
            if self.p1 is None:
                self.p1 = model_pt
                return
            p2 = model_pt
            if shift:
                p2 = (p2[0], self.p1[1]) if abs(p2[0] - self.p1[0]) >= abs(p2[1] - self.p1[1]) else (self.p1[0], p2[1])
            if math.hypot(p2[0] - self.p1[0], p2[1] - self.p1[1]) * self.k < 6:
                return                                      # a double click, not a line
            it = {"kind": "section", "p1": [self.p1[0], self.p1[1]], "p2": [p2[0], p2[1]]}
            self.cancel_rubber()
            self.add_item(it)
        elif tool == "elevation":
            self.add_item({"kind": "elevation", "p": [model_pt[0], model_pt[1]]})
        else:
            self.select(self.hit(model_pt))

    def hit(self, p):
        best, bd = None, PICK_PX / self.k
        for it in self.items:
            if it["kind"] == "section":
                a, b = it["p1"], it["p2"]
                dx, dy = b[0] - a[0], b[1] - a[1]
                L2 = dx * dx + dy * dy or 1.0
                t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
                d = math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))
            else:
                d = math.hypot(p[0] - it["p"][0], p[1] - it["p"][1]) - 8.0 / self.k
            if d <= bd:
                best, bd = it, d
        return best

    @safe
    def mouse_down(self, sender, e):
        pos = e.GetPosition(self.canvas)
        self.click_at(self.model(pos), bool(Keyboard.Modifiers & ModifierKeys.Shift))
        self.Focus()

    @safe
    def mouse_move(self, sender, e):
        if self.p1 is None:
            return
        p = self.snapped(self.model(e.GetPosition(self.canvas)))
        if self.rubber is None:
            self.rubber = Line()
            self.rubber.Stroke = RED
            self.rubber.StrokeThickness = 1.5
            self.rubber.StrokeDashArray = _dc([4, 2])
            self.canvas.Children.Add(self.rubber)
        self.rubber.X1, self.rubber.Y1 = self.px(self.p1[0]), self.py(self.p1[1])
        self.rubber.X2, self.rubber.Y2 = self.px(p[0]), self.py(p[1])

    @safe
    def right_down(self, sender, e):
        self.cancel_rubber()

    @safe
    def key_down(self, sender, e):
        if e.Key == Key.Escape:
            self.cancel_rubber()
        elif (e.Key == Key.Delete and self.sel is not None
              and not isinstance(Keyboard.FocusedElement, (TextBox, ComboBox))):
            self.remove_item(self.sel)

    # ------------------------------------------------------------ buttons
    def collect(self):
        """(result dict, problems)."""
        bad = []
        scale = _to_float(self.tb_scale.Text)
        if scale is None or scale < 0:
            bad.append(T(self.lang, "dw_scale"))
            scale = 0
        shared = self.read_limits(self.shared, bad, u"")
        same = bool(self.ck_same.IsChecked)
        lt = self.letters()
        items = []
        for i, it in enumerate(self.items, 1):
            out = dict((k, v) for k, v in it.items() if k != "_ui")
            d = _to_float(it["_ui"]["depth"].Text)
            if d is None or d < 0:
                bad.append(u"#%d %s" % (i, T(self.lang, "dw_depth")))
                d = 0
            out["depth_mm"] = d
            vt = it["_ui"]["vtype"]
            out["view_type"] = vt.SelectedItem if vt.SelectedIndex > 0 else u""
            out.update(shared if same else self.read_limits(it["_ui"]["limits"], bad, u"#%d" % i))
            if it["kind"] == "elevation":
                out["names"] = lt.get(id(it), {})
                if not out.get("dirs"):
                    continue                     # no direction ticked: nothing to make
            items.append(out)
        none = T(self.lang, "none_tpl")
        res = {"items": items,
               "section_type": self.cb_s_type.SelectedItem or u"",
               "elevation_type": self.cb_e_type.SelectedItem or u"",
               "section_template": u"" if self.cb_s_tpl.SelectedItem in (None, none) else self.cb_s_tpl.SelectedItem,
               "elevation_template": u"" if self.cb_e_tpl.SelectedItem in (None, none) else self.cb_e_tpl.SelectedItem,
               "scale": int(scale or 0)}
        self.settings = {"section_type": res["section_type"], "elevation_type": res["elevation_type"],
                         "section_template": res["section_template"], "elevation_template": res["elevation_template"],
                         "scale": res["scale"], "same_limits": same}
        self.settings.update(shared)
        return res, bad

    @safe
    def ok_click(self, sender, args):
        res, bad = self.collect()
        if bad:
            self.lb_status.Text = T(self.lang, "dw_bad", u", ".join(bad))
            return
        self.result = res
        self.Close()

    @safe
    def clear_click(self, sender, args):
        for it in list(self.items):
            self.remove_item(it)

    @safe
    def cancel_click(self, sender, args):
        self.result = None
        self.Close()
