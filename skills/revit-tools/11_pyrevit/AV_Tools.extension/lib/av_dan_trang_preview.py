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
from System.Windows.Media import Brushes, SolidColorBrush, Color, DoubleCollection, FontFamily
from System.Windows.Shapes import Rectangle
from System.Windows.Input import Cursors

import av_dan_trang as core
from av_dan_trang_text import T

FT = core.FT
SNAP = 5.0              # mm
CANVAS_W = 1000.0       # px
PAD = 12.0              # mm of paper shown around the drawing area

COLOURS = {"view": (33, 150, 243), "loc": (46, 125, 50), "legend": (239, 108, 0), "sched": (123, 31, 162),
           "extra": (211, 47, 47),     # sections / elevations drawn for the previewed sheet (v1.12)
           "fixed": (136, 135, 128)}   # already on an existing sheet: grey dashed, can't be moved (v2.1)


def extra_boxes(doc, src, level, ev, main_scale, tpls, top_from=None):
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
            z0, z1 = core.extra_limits(doc, level, it, top_from)     # v2.4: top_from = a run's top level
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

    def __init__(self, win, doc, cache=None):
        self.win, self.doc = win, doc
        self.FontFamily = FontFamily("Arial")      # every NPV_Tool window (user 2026-10-29)
        self.lang = win.lang
        self.saved = False
        self.result = None
        self.is_auto = not bool(win.layout)
        # ("legend" | "sched", name) -> (w, h) mm, "tpls", "grids": model lookups; the caller may share
        # one dict between previews (v2.0 live sheet panel), they don't change while a window is open
        self.cache = cache if cache is not None else {}
        self.items = []             # dicts: key, kind, label, w, h, border
        self.pos = {}               # key -> (x, y) mm from the area's lower-left corner
        self.drag = None
        cfg = core.DEFAULTS
        self.mg, self.gap = float(cfg["margin_mm"]), float(cfg["gap_mm"])
        self.title_h, self.annot = float(cfg["title_mm"]), float(cfg["annot_mm"])
        # 2026-11-11 annotation margin around the PLAN views (the window's setting; None = off as before)
        mfun = getattr(win, "margin_mm", None)
        self.margin = core.margin_value(mfun() if callable(mfun) else None)
        self.annot_v = max(self.annot, self.margin) if self.margin is not None else self.annot
        self.margin_short = None    # mm the plan views are short with the margin (set by measure)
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
        # v2.4: several levels split into sheets -> pick which sheet of the split to look at
        sheets = win.preview_sheets() if hasattr(win, "preview_sheets") else None
        self.sheet_pick = bool(sheets)
        if self.sheet_pick:
            self.cb_row.ItemsSource = sheets
            self.cb_row.SelectedIndex = max(0, min(int(getattr(win, "page", 0) or 0), len(sheets) - 1))
        else:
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
        i = 0 if self.sheet_pick else self.cb_row.SelectedIndex     # sheet picker: the wizard's one row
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
        kp_name = win.loc_keyplan() if hasattr(win, "loc_keyplan") else None
        loc_on = win.loc_on() if hasattr(win, "loc_on") else bool(win.ck_loc.IsChecked)
        if loc_on and kp_name:
            # keyplan legend (v2.1): its own size, like a legend
            s_ = self.side_size("legend", kp_name)
            col_w = max(col_w, s_[0])
            side.append({"key": "loc", "kind": "loc", "label": kp_name, "w": s_[0], "h": s_[1]})
        elif loc_on and src is not None:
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
        px = None
        if hasattr(win, "preview_extras"):
            # step-by-step window, several levels (v2.4): the sections of every level on the shown
            # sheet, each with its level index "li" (None = the usual one-level way below)
            px = win.preview_extras(main_scale, tpls)
        if px is not None:
            for key, label, w, h, li in px:
                extras.append({"key": key, "kind": "extra", "label": label, "w": w, "h": h, "li": li})
            ev = None
        else:
            try:
                ev = r.extra_views()
            except Exception:
                ev = None
        if ev:
            level = r.level if r.is_level_row() else (src.GenLevel if src is not None else None)
            for key, label, w, h in extra_boxes(doc, src, level, ev, main_scale, tpls):
                extras.append({"key": key, "kind": "extra", "label": label, "w": w, "h": h})
        # already on an existing sheet (v2.1): boxes in mm from the area's lower-left corner
        fixed = []
        if hasattr(win, "occupied"):
            for i, (lab, kind, b) in enumerate(win.occupied() or []):
                fixed.append({"key": "fixed:%d" % i, "kind": "fixed", "label": lab, "w": b[2] - b[0],
                              "h": b[3] - b[1], "box": b})
        self.items = items + side + extras + fixed

        # automatic positions (same functions as the run; bubbles taken as the minimum room)
        self.margin_short = None
        Lm, Bm, Rm, Tm = self.mg, self.mg, self.AW - self.mg, self.AH - self.mg
        self.auto = {}
        for it in fixed:
            b = it["box"]
            self.auto[it["key"]] = ((b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0)
        if fixed:
            fr = core.free_rect_mm(Lm, Bm, Rm, Tm, [it["box"] for it in fixed], self.gap)
            if fr is not None and fr[2] - fr[0] >= 40.0 and fr[3] - fr[1] >= 40.0:
                Lm, Bm, Rm, Tm = fr
        Rv = Rm - col_w - self.gap if side else Rm
        self.side_w = col_w if side else 0.0          # v2.4: the wizard's automatic split reads it
        Bv = Bm
        Rp = Rv                                     # right edge of the plan views
        # v2.4, several levels on the shown sheet: the sections (one per run of levels next to
        # each other) stacked tight at the right, like the run (core.stack_layout_mm)
        stack = bool(extras) and px is not None and hasattr(win, "page_levels") and len(win.page_levels()) >= 2
        if stack:
            e_sizes = [(it["w"], it["h"]) for it in extras]
            e_runs = [int(it.get("li") or 0) for it in extras]
            e_slots, blk_w, blk_h = core.stack_layout_mm(e_sizes, e_runs, Lm, Bm, Rv, Tm, self.gap,
                                                         self.title_h, self.annot)
            for it, p in zip(extras, e_slots):
                self.auto[it["key"]] = p
            Rp = Rv - blk_w - self.gap
            extras = []
        rows = win.preview_rows() if (hasattr(win, "preview_rows") and not fixed) else None
        if rows and items:
            # one row per level like the run (core rows_mode): lowest level at the bottom
            n_lv, n_rec = int(rows[0]), max(1, int(rows[1]))
            n_cols = n_rec
            w_max = max([it["w"] for it in items] + [10.0])
            h_max = max([it["h"] for it in items] + [10.0])
            cells = [(w_max, h_max)] * (n_lv * n_cols)
            where = []
            for k, it in enumerate(items):
                li, ri = k // n_rec, k % n_rec
                c_ = (n_lv - 1 - li) * n_cols + ri
                if 0 <= c_ < len(cells):
                    cells[c_] = (it["w"], it["h"])
                where.append((it, c_))
            all_slots = core.grid_layout_mm(cells, [self.annot_v, self.annot_v], Lm, Bm, Rp, Tm, self.gap,
                                            self.title_h, self.annot_v, None, n_cols)
            self.margin_short = core.grid_short_mm(cells, Lm, Bm, Rp, Tm, self.gap, self.title_h,
                                                   self.annot_v, n_cols)
            for it, c_ in where:
                if 0 <= c_ < len(all_slots):
                    self.auto[it["key"]] = all_slots[c_]
                else:                               # not expected; keep every box placed
                    self.auto[it["key"]] = (Lm + it["w"] / 2.0, Bm + it["h"] / 2.0)
            items = []
        if extras:
            # the run's band under the plan views (core.extra_band_mm)
            e_sizes = [(it["w"], it["h"]) for it in extras]
            band = core.extra_band_mm(e_sizes, Rv - Lm, self.gap, self.title_h, self.annot)
            e_slots = core.grid_layout_mm(e_sizes, [self.annot, self.annot], Lm, Bm, Rv, Bm + band,
                                          self.gap, self.title_h, self.annot)
            for it, p in zip(extras, e_slots):
                self.auto[it["key"]] = p
            Bv = Bm + band + self.gap
        slots = []
        if items:                                   # grid_layout_mm needs at least one box
            sz_ = [(it["w"], it["h"]) for it in items]
            slots = core.grid_layout_mm(sz_, [self.annot_v, self.annot_v],
                                        Lm, Bv, Rp, Tm, self.gap, self.title_h, self.annot_v)
            best_ = None
            for c_ in range(1, len(sz_) + 1):      # plain loop (no min(<generator>) in IronPython)
                s_ = core.grid_short_mm(sz_, Lm, Bv, Rp, Tm, self.gap, self.title_h, self.annot_v, c_)
                if best_ is None or s_ < best_:
                    best_ = s_
            self.margin_short = best_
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
        if it["kind"] == "fixed":
            return list(it["box"])
        if it["kind"] in ("view", "extra"):
            a = self.annot_v if it["kind"] == "view" else self.annot     # 2026-11-11 margin on plans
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
            b.Cursor = Cursors.Arrow if it["kind"] == "fixed" else Cursors.SizeAll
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
            if it["kind"] != "fixed":
                b.MouseLeftButtonDown += self.make_down(it)
            else:
                b.Background = _brush(col, 25)
                tb.FontWeight = FontWeights.Normal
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
                if rects[i][0]["kind"] == "fixed" and rects[j][0]["kind"] == "fixed":
                    continue
                if min(p[2], q[2]) - max(p[0], q[0]) > 1.0 and min(p[3], q[3]) - max(p[1], q[1]) > 1.0:
                    bad.add(rects[i][0]["key"])
                    bad.add(rects[j][0]["key"])
                    hits.append(u"%s ↔ %s" % (rects[i][0]["label"], rects[j][0]["label"]))
        for it, q in rects:
            if it["kind"] == "fixed":
                continue
            if q[0] < -1 or q[1] < -1 or q[2] > self.AW + 1 or q[3] > self.AH + 1:
                bad.add(it["key"])
                out.append(it["label"])
        self.bad = bad              # keys of the boxes that overlap / stick out (live panel, v2.1)
        for it in self.items:
            b = it.get("border")
            if b is None:
                continue
            b.BorderBrush = Brushes.Red if it["key"] in bad else _brush(COLOURS[it["kind"]])
            b.BorderThickness = Thickness(2.5 if it["key"] in bad else 1.5)
        msgs = []
        if hits:
            msgs.append(T(self.lang, "pv_overlap", u"; ".join(hits[:4])))
        if out:
            msgs.append(T(self.lang, "pv_outside", u"; ".join(out[:4])))
        # 2026-11-11: the fit with the annotation margin (room for the dims / tags added later)
        if self.margin is None:
            m_txt = T(self.lang, "pv_margin_off")
        elif self.margin_short:
            m_txt = T(self.lang, "pv_margin_short", int(round(self.margin_short)), self.margin)
            msgs.append(m_txt)
            m_txt = None
        else:
            m_txt = T(self.lang, "pv_margin_fits", self.margin)
        txt = u"  ".join(msgs) if msgs else T(self.lang, "pv_ok")
        if m_txt:
            txt += u"  " + m_txt
        self.lb_status.Text = txt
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
        if self.sheet_pick:
            self.win.page = max(0, self.cb_row.SelectedIndex)   # the wizard measures this sheet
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
                if it["kind"] == "fixed":
                    continue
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
