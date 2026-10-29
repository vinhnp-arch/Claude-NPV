# -*- coding: utf-8 -*-
"""
Dàn trang hoàn thiện - layout preview window (v1.6)
===================================================
Opened from the main window ("Preview / arrange layout…"). Shows the drawing area of the
chosen title block with one box per item of a sheet: the views (crop + the minimum room
for tags / bubbles + title band), the location plan, legends and schedules. Boxes can be
dragged (5 mm snap). "Save layout" stores the positions; they are used for EVERY sheet
(core.run checks overlaps with the real sizes). "Automatic layout" goes back to the
automatic grid + side column, which adapts to each sheet.

READ-ONLY: measures sizes from crop regions, legends (View.Outline) and schedule tables;
nothing in the model changes. Sizes are approximate: grid bubbles and tags around a view
are only known when Revit draws it during the run.

IronPython 2.7 (pyRevit button), WPF built in code.
"""
from pyrevit.api import DB
from System.Windows import (Window, Thickness, SizeToContent, WindowStartupLocation, ResizeMode, SystemParameters,
                            HorizontalAlignment, VerticalAlignment, TextWrapping, FontWeights)
from System.Windows.Controls import Canvas, Border, TextBlock, StackPanel, Orientation, Button, ComboBox
from System.Windows.Media import Brushes, SolidColorBrush, Color, DoubleCollection
from System.Windows.Shapes import Rectangle
from System.Windows.Input import Cursors

import av_dan_trang as core
from av_dan_trang_text import T

FT = core.FT
SNAP = 5.0              # mm
CANVAS_W = 1000.0       # px
PAD = 12.0              # mm of paper shown around the drawing area

COLOURS = {"view": (33, 150, 243), "loc": (46, 125, 50), "legend": (239, 108, 0), "sched": (123, 31, 162),
           "extra": (211, 47, 47)}     # sections / elevations drawn for the previewed sheet (v1.12)


def extra_boxes(doc, src, level, ev, main_scale, tpls):
    """Paper size (mm) of every view the drawing-window result `ev` will make, in the order the
    run makes them (items in order; an elevation's directions N, E, S, W as ticked):
    [(key 'extra:k', label, w, h)]. Section: drawn length x (top - bottom); elevation: the
    callout's crop across that direction x (top - bottom). Scale = the template's when one is
    chosen, else the drawing window's, else the sheet's."""
    out = []
    if not ev or src is None or level is None:
        return out
    corners = core.crop_corners_ft(src)
    xs = [c[0] for c in corners]
    ys = [c[1] for c in corners]
    s_scale = int(ev.get("scale") or 0) or main_scale

    def scale_of(tname):
        t = tpls.get(tname) if tname else None
        try:
            return (t.Scale if t is not None else 0) or s_scale
        except Exception:
            return s_scale

    k = 0
    for it in ev.get("items") or []:
        try:
            z0, z1 = core.extra_limits(doc, level, it)
        except Exception:
            continue
        h = (z1 - z0) * FT
        if it.get("kind") == "section":
            (x1, y1), (x2, y2) = it["p1"], it["p2"]
            w = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
            s = scale_of(ev.get("section_template"))
            out.append(("extra:%d" % k, u"%s %s" % (core.SECTION_WORD, it.get("name") or u""), w / s, h / s))
            k += 1
        else:
            s = scale_of(ev.get("elevation_template"))
            names = it.get("names") or {}
            for key in it.get("dirs") or []:
                across = (max(xs) - min(xs)) if key in ("N", "S") else (max(ys) - min(ys))
                out.append(("extra:%d" % k, u"%s %s" % (core.ELEVATION_WORD, names.get(key) or key),
                            across * FT / s, h / s))
                k += 1
    return out


def _brush(rgb, a=255):
    return SolidColorBrush(Color.FromArgb(a, rgb[0], rgb[1], rgb[2]))


def safe(fn):
    """Wrap a WPF event handler: an error inside a handler of a window Revit is showing takes the
    whole of Revit down, so catch it and show it in the status line instead (2026-10-28)."""
    def wrapper(self, *args):
        try:
            return fn(self, *args)
        except Exception as e:
            try:
                self.drag = None
                self.lb_status.Text = u"Error / Lỗi: %s" % e
                self.lb_status.Foreground = Brushes.Firebrick
            except Exception:
                pass
    wrapper.__name__ = fn.__name__
    return wrapper


def _snap(v):
    return round(v / SNAP) * SNAP


class PreviewWindow(Window):
    """Drag-and-drop layout of one sheet. After ShowDialog: .saved (bool) and .result
    (layout dict for core.run, or None = automatic)."""

    def __init__(self, win, doc):
        self.win, self.doc = win, doc
        self.lang = win.lang
        self.saved = False
        self.result = None
        self.is_auto = not bool(win.layout)
        self.cache = {}             # ("legend" | "sched", name) -> (w, h) mm
        self.items = []             # dicts: key, kind, label, w, h, border
        self.pos = {}               # key -> (x, y) mm from the area's lower-left corner
        self.drag = None
        cfg = core.DEFAULTS
        self.mg, self.gap = float(cfg["margin_mm"]), float(cfg["gap_mm"])
        self.title_h, self.annot = float(cfg["title_mm"]), float(cfg["annot_mm"])
        a = win.area or core.DEFAULT_AREA
        self.AW, self.AH = a[2] - a[0], a[3] - a[1]
        # canvas: 1000 px wide, smaller when the screen is (window bars take about 230 px)
        wa = SystemParameters.WorkArea
        aspect = (self.AW + 2 * PAD) / (self.AH + 2 * PAD)
        self.cw = max(400.0, min(CANVAS_W, wa.Width - 60, (wa.Height - 230) * aspect))
        self.k = self.cw / (self.AW + 2 * PAD)

        L = self.lang
        self.Title = T(L, "pv_title")
        self.SizeToContent = SizeToContent.WidthAndHeight
        self.ResizeMode = ResizeMode.NoResize
        self.WindowStartupLocation = WindowStartupLocation.CenterOwner
        root = StackPanel()
        root.Margin = Thickness(12)

        bar = StackPanel()
        bar.Orientation = Orientation.Horizontal
        lb = TextBlock()
        lb.Text = T(L, "pv_sheet")
        lb.VerticalAlignment = VerticalAlignment.Center
        lb.Margin = Thickness(0, 0, 6, 0)
        bar.Children.Add(lb)
        self.cb_row = ComboBox()
        self.cb_row.Width = 460
        self.cb_row.ItemsSource = [self.row_label(i, r) for i, r in enumerate(win.rows, 1)]
        self.cb_row.SelectedIndex = 0
        self.cb_row.SelectionChanged += self.row_changed
        bar.Children.Add(self.cb_row)
        bt_auto = Button()
        bt_auto.Content = T(L, "pv_auto")
        bt_auto.Margin = Thickness(12, 0, 0, 0)
        bt_auto.Padding = Thickness(10, 2, 10, 2)
        bt_auto.Click += self.auto_click
        bar.Children.Add(bt_auto)
        root.Children.Add(bar)

        hint = TextBlock()
        hint.Text = T(L, "pv_hint")
        hint.Foreground = Brushes.Gray
        hint.TextWrapping = TextWrapping.Wrap
        hint.MaxWidth = self.cw
        hint.Margin = Thickness(0, 6, 0, 6)
        root.Children.Add(hint)

        self.canvas = Canvas()
        self.canvas.Width = self.cw
        self.canvas.Height = (self.AH + 2 * PAD) * self.k
        self.canvas.Background = Brushes.WhiteSmoke
        self.canvas.MouseMove += self.mouse_move
        self.canvas.MouseLeftButtonUp += self.mouse_up
        frame = Border()
        frame.BorderBrush = Brushes.Gray
        frame.BorderThickness = Thickness(1)
        frame.Child = self.canvas
        root.Children.Add(frame)

        self.lb_status = TextBlock()
        self.lb_status.Margin = Thickness(0, 6, 0, 6)
        self.lb_status.TextWrapping = TextWrapping.Wrap
        self.lb_status.MaxWidth = self.cw
        root.Children.Add(self.lb_status)

        bts = StackPanel()
        bts.Orientation = Orientation.Horizontal
        bts.HorizontalAlignment = HorizontalAlignment.Right
        for key, handler in (("pv_save", self.save_click), ("pv_cancel", self.cancel_click)):
            b = Button()
            b.Content = T(L, key)
            b.Width = 130
            b.Height = 26
            b.Margin = Thickness(8, 0, 0, 0)
            b.Click += handler
            bts.Children.Add(b)
        root.Children.Add(bts)
        self.Content = root

        self.measure()
        self.start_positions()
        self.draw()

    # ------------------------------------------------------------------ data
    def row_label(self, i, r):
        if r.is_level_row():
            return u"%d.  ⊕ %s  (%s)" % (i, r.copy_from.Name, r.level.Name)
        c = r.callout()
        return u"%d.  %s" % (i, c.Name if c is not None else u"?")

    def row(self):
        i = self.cb_row.SelectedIndex
        rows = self.win.rows
        return rows[i] if 0 <= i < len(rows) else rows[0]

    def side_size(self, kind, name):
        key = (kind, name)
        if key not in self.cache:
            size = None
            if kind == "legend":
                v = core.legend_by_name(self.doc, name)
                size = core.legend_size_mm(v) if v is not None else None
            else:
                s = core.schedule_by_name(self.doc, name)
                size = core.schedule_size_mm(s) if s is not None else None
            self.cache[key] = size or (100.0, 60.0)
        return self.cache[key]

    def measure(self):
        """Sizes (mm on paper) of every item for the previewed row, and the automatic positions."""
        win, doc = self.win, self.doc
        r = self.row()
        src = r.copy_from if r.is_level_row() else r.callout()
        n = win.view_count(r)
        try:
            main_scale = int((win.tb_scale.Text or u"").strip()) or 50
        except ValueError:
            main_scale = 50
        if "tpls" not in self.cache:
            self.cache["tpls"] = core.template_map(doc)
        tpls = self.cache["tpls"]
        if src is not None:
            cb = src.CropBox
            mw, mh = (cb.Max.X - cb.Min.X) * FT, (cb.Max.Y - cb.Min.Y) * FT
        else:
            mw, mh = 5000.0, 4000.0
        items = []
        if hasattr(win, "preview_views"):
            # step-by-step window (v1.13): it lists the views itself (one per level x recipe row)
            for key_i, label, s in win.preview_views(main_scale, tpls):
                items.append({"key": "view:%d" % key_i, "kind": "view", "label": label, "w": mw / s, "h": mh / s})
            n = 0
        for i in range(n):
            vr = win.vrows[i]
            tname = vr.template()
            s = main_scale
            if tname and tname in tpls:
                try:
                    s = tpls[tname].Scale or main_scale
                except Exception:
                    pass
            label = vr.suffix() or u"%d" % (i + 1)
            if vr.kind() == "ceiling":
                label += T(self.lang, "pv_ceiling")
            items.append({"key": "view:%d" % i, "kind": "view", "label": label, "w": mw / s, "h": mh / s})

        legends, _ = win.side_values("legend")
        scheds, _ = win.side_values("sched")
        lg = [("legend:%d" % i, n_, self.side_size("legend", n_)) for i, n_ in enumerate(legends)]
        sc = [("sched:%d" % i, n_, self.side_size("sched", n_)) for i, n_ in enumerate(scheds)]
        col_w = core.column_width(core.DEFAULTS["column_mm"], [s_[0] for _, _, s_ in lg + sc])
        H = self.AH - 2 * self.mg
        side = []
        if win.ck_loc.IsChecked and src is not None:
            plan = r.host() if r.is_level_row() else doc.GetElement(src.GetCalloutParentId())
            lw, lh = 120.0, 90.0
            if plan is not None:
                if "grids" not in self.cache:
                    self.cache["grids"] = core.grid_rect(doc)
                rect, _ = core.location_model_rect(doc, plan, src, self.cache["grids"])
                if rect is not None:
                    pw, ph = (rect[2] - rect[0]) * FT, (rect[3] - rect[1]) * FT
                    used = sum(s_[1] + self.title_h + self.gap for _, _, s_ in lg) + sum(s_[1] + self.gap for _, _, s_ in sc)
                    room = min(H * float(core.DEFAULTS["location_max_h"]), H - used - self.title_h)
                    s = core.LOCATION_SCALES[core.pick_location_scale(pw, ph, col_w, max(40.0, room))]
                    lw, lh = pw / s, ph / s
            side.append({"key": "loc", "kind": "loc", "label": T(self.lang, "pv_loc"), "w": lw, "h": lh})
        for key, name, s_ in lg:
            side.append({"key": key, "kind": "legend", "label": name, "w": s_[0], "h": s_[1]})
        for key, name, s_ in sc:
            side.append({"key": key, "kind": "sched", "label": name, "w": s_[0], "h": s_[1]})
        # sections / elevations of this sheet (only when its row has them switched on and drawn)
        extras = []
        try:
            ev = r.extra_views()
        except Exception:
            ev = None
        if ev:
            level = r.level if r.is_level_row() else (src.GenLevel if src is not None else None)
            for key, label, w, h in extra_boxes(doc, src, level, ev, main_scale, tpls):
                extras.append({"key": key, "kind": "extra", "label": label, "w": w, "h": h})
        self.items = items + side + extras

        # automatic positions (same functions as the run; bubbles taken as the minimum room)
        Lm, Bm, Rm, Tm = self.mg, self.mg, self.AW - self.mg, self.AH - self.mg
        Rv = Rm - col_w - self.gap if side else Rm
        self.auto = {}
        Bv = Bm
        if extras:
            # the run's band under the plan views (core.extra_band_mm)
            e_sizes = [(it["w"], it["h"]) for it in extras]
            band = core.extra_band_mm(e_sizes, Rv - Lm, self.gap, self.title_h, self.annot)
            e_slots = core.grid_layout_mm(e_sizes, [self.annot, self.annot], Lm, Bm, Rv, Bm + band,
                                          self.gap, self.title_h, self.annot)
            for it, p in zip(extras, e_slots):
                self.auto[it["key"]] = p
            Bv = Bm + band + self.gap
        slots = core.grid_layout_mm([(it["w"], it["h"]) for it in items], [self.annot, self.annot],
                                    Lm, Bv, Rv, Tm, self.gap, self.title_h, self.annot)
        for it, p in zip(items, slots):
            self.auto[it["key"]] = p
        tops = [(it["key"], it["w"], it["h"]) for it in side if it["kind"] in ("loc", "legend")]
        bottoms = [(it["key"], it["w"], it["h"]) for it in side if it["kind"] == "sched"]
        if side:
            pos, _ = core.side_layout_mm(Rm, Bm, Tm, col_w, self.gap, self.title_h, tops, bottoms)
            self.auto.update(pos)

    def start_positions(self):
        lay = self.win.layout or {}
        views = lay.get("views") or []
        sidep = lay.get("side") or {}
        for it in self.items:
            key = it["key"]
            p = None
            if not self.is_auto:
                if it["kind"] == "view":
                    i = int(key.split(":")[1])
                    p = views[i] if i < len(views) else None
                else:
                    p = sidep.get(key)
            self.pos[key] = tuple(p) if p else self.auto[key]

    # ------------------------------------------------------------------ drawing
    def rect_mm(self, it):
        """[x0, y0, x1, y1] the item takes on paper (mm from the area corner), incl. title band."""
        x, y = self.pos[it["key"]]
        w, h = it["w"], it["h"]
        if it["kind"] in ("view", "extra"):
            a = self.annot
            return [x - w / 2 - a, y - h / 2 - a - self.title_h, x + w / 2 + a, y + h / 2 + a]
        if it["kind"] in ("loc", "legend"):
            return [x - w / 2, y - h / 2 - self.title_h, x + w / 2, y + h / 2]
        return [x - w / 2, y - h / 2, x + w / 2, y + h / 2]

    def px(self, x):
        return (PAD + x) * self.k

    def py(self, y):
        return (PAD + self.AH - y) * self.k

    def draw(self):
        c = self.canvas
        c.Children.Clear()
        paper = Rectangle()
        paper.Width, paper.Height = self.AW * self.k, self.AH * self.k
        paper.Fill = Brushes.White
        paper.Stroke = Brushes.DimGray
        Canvas.SetLeft(paper, self.px(0))
        Canvas.SetTop(paper, self.py(self.AH))
        c.Children.Add(paper)
        inner = Rectangle()
        inner.Width, inner.Height = (self.AW - 2 * self.mg) * self.k, (self.AH - 2 * self.mg) * self.k
        inner.Stroke = Brushes.LightGray
        # filled item by item: IronPython converting a Python list here is the pattern linked
        # to the Revit 2027 crash on 2026-10-27 (.NET died compiling the conversion)
        dash = DoubleCollection()
        dash.Add(4.0)
        dash.Add(3.0)
        inner.StrokeDashArray = dash
        Canvas.SetLeft(inner, self.px(self.mg))
        Canvas.SetTop(inner, self.py(self.AH - self.mg))
        c.Children.Add(inner)
        for it in self.items:
            b = Border()
            col = COLOURS[it["kind"]]
            b.Background = _brush(col, 50)
            b.BorderBrush = _brush(col)
            b.BorderThickness = Thickness(1.5)
            b.Cursor = Cursors.SizeAll
            tb = TextBlock()
            tb.Text = it["label"]
            tb.TextWrapping = TextWrapping.Wrap
            tb.FontSize = 11
            tb.FontWeight = FontWeights.SemiBold
            tb.Foreground = _brush(col)
            tb.HorizontalAlignment = HorizontalAlignment.Center
            tb.VerticalAlignment = VerticalAlignment.Center
            tb.Margin = Thickness(3)
            b.Child = tb
            b.ToolTip = u"%s  (%d × %d mm)" % (it["label"], int(it["w"]), int(it["h"]))
            b.MouseLeftButtonDown += self.make_down(it)
            it["border"] = b
            c.Children.Add(b)
            self.place(it)
        self.check()

    def place(self, it):
        r = self.rect_mm(it)
        b = it["border"]
        b.Width = max(6.0, (r[2] - r[0]) * self.k)
        b.Height = max(6.0, (r[3] - r[1]) * self.k)
        Canvas.SetLeft(b, self.px(r[0]))
        Canvas.SetTop(b, self.py(r[3]))

    def check(self):
        """Mark overlapping / outside items in red and say so under the canvas."""
        rects = [(it, self.rect_mm(it)) for it in self.items]
        bad, hits, out = set(), [], []
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                p, q = rects[i][1], rects[j][1]
                if min(p[2], q[2]) - max(p[0], q[0]) > 1.0 and min(p[3], q[3]) - max(p[1], q[1]) > 1.0:
                    bad.add(rects[i][0]["key"])
                    bad.add(rects[j][0]["key"])
                    hits.append(u"%s ↔ %s" % (rects[i][0]["label"], rects[j][0]["label"]))
        for it, q in rects:
            if q[0] < -1 or q[1] < -1 or q[2] > self.AW + 1 or q[3] > self.AH + 1:
                bad.add(it["key"])
                out.append(it["label"])
        for it in self.items:
            b = it["border"]
            b.BorderBrush = Brushes.Red if it["key"] in bad else _brush(COLOURS[it["kind"]])
            b.BorderThickness = Thickness(2.5 if it["key"] in bad else 1.5)
        msgs = []
        if hits:
            msgs.append(T(self.lang, "pv_overlap", u"; ".join(hits[:4])))
        if out:
            msgs.append(T(self.lang, "pv_outside", u"; ".join(out[:4])))
        self.lb_status.Text = u"  ".join(msgs) if msgs else T(self.lang, "pv_ok")
        self.lb_status.Foreground = Brushes.Firebrick if msgs else Brushes.SeaGreen

    # ------------------------------------------------------------------ dragging
    def make_down(self, it):
        def down(sender, e):
            self.start_drag(it, e)
        return down

    @safe
    def start_drag(self, it, e):
        p = e.GetPosition(self.canvas)
        self.drag = (it, p.X, p.Y, self.pos[it["key"]])
        it["border"].CaptureMouse()
        e.Handled = True

    @safe
    def mouse_move(self, sender, e):
        if self.drag is None:
            return
        it, x0, y0, start = self.drag
        p = e.GetPosition(self.canvas)
        x = _snap(start[0] + (p.X - x0) / self.k)
        y = _snap(start[1] - (p.Y - y0) / self.k)
        x = min(max(x, 0.0), self.AW)
        y = min(max(y, 0.0), self.AH)
        self.pos[it["key"]] = (x, y)
        self.is_auto = False
        self.place(it)
        self.check()

    @safe
    def mouse_up(self, sender, e):
        if self.drag is not None:
            self.drag[0]["border"].ReleaseMouseCapture()
            self.drag = None

    # ------------------------------------------------------------------ buttons
    @safe
    def row_changed(self, sender, args):
        self.measure()
        for it in self.items:
            if self.is_auto or it["key"] not in self.pos:
                self.pos[it["key"]] = self.auto[it["key"]]
        self.draw()

    @safe
    def auto_click(self, sender, args):
        self.is_auto = True
        self.pos = dict(self.auto)
        self.draw()

    @safe
    def save_click(self, sender, args):
        if self.is_auto:
            self.result = None
        else:
            old = self.win.layout or {}
            views = list(old.get("views") or [])
            n_slots = len(self.win.vrows)
            for it in self.items:
                if it["kind"] == "view":
                    n_slots = max(n_slots, int(it["key"].split(":")[1]) + 1)
            while len(views) < n_slots:
                views.append(None)
            side = {}
            for it in self.items:
                x, y = self.pos[it["key"]]
                p = [round(x, 1), round(y, 1)]
                if it["kind"] == "view":
                    views[int(it["key"].split(":")[1])] = p
                else:
                    side[it["key"]] = p
            self.result = {"views": views, "side": side}
        self.saved = True
        self.Close()

    @safe
    def cancel_click(self, sender, args):
        self.Close()
