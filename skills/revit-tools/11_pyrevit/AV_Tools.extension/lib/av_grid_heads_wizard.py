# -*- coding: utf-8 -*-
"""
Grid heads (Đầu trục) - picture-driven window
=============================================
v0.2 (2026-11-25, user: v0.1 "works ok though the UI is confusing"; user picked the "Click the picture" sketch).
The picture of the view's grids is the main control:
  - click a head (bubble with the grid name) = turn it on / off
  - drag a box on the picture = pick grids (crossing, like Revit); Ctrl+drag adds; a click on empty space clears
  - quick buttons Show all / Hide all / Top + Left only / Bottom + Right only work on the picked grids, else all;
    Reset puts every head back as it is in the view
Built to references/03_tool-ui-direction.md: one blue main button, EN | VI remembered, Arial, every WPF handler
wrapped (`safe`), no CaptureMouse, loop variables never reuse a window part, DoubleCollection built item by item.

The window never changes the model. After ShowDialog:
  .choice   "apply" | None (closed)
  .changes  [(grid id, end index, new state)] (av_grid_heads.changes_from)
  .state    {"lang", "last_preset"} - saved by the button; Shift+click repeats last_preset
"""
from System.Windows import (Window, Thickness, WindowStartupLocation, ResizeMode, VerticalAlignment,
                            HorizontalAlignment, TextWrapping, FontWeights, CornerRadius, SizeToContent, Size)
from System.Windows.Controls import (TextBlock, StackPanel, Orientation, Button, DockPanel, Dock, Border, Canvas,
                                     Image, WrapPanel)
from System.Windows.Shapes import Line, Rectangle
from System.Windows.Media import SolidColorBrush, Color, Brushes, FontFamily, DoubleCollection
from System.Windows.Media.Imaging import BitmapImage
from System.Windows.Input import Cursors, Keyboard, ModifierKeys
from System import Uri

import av_grid_heads as GH

LAST_ERROR = []
PIC_W = 640.0           # smallest picture; grows with the screen (see _screen_size)
PIC_MIN_H = 280.0
PIC_MAX_H = 460.0
PIC_W_MAX = 1100.0
PIC_PAD = 30.0          # room for the heads around the grids
OFF_DOT = 11.0          # a hidden head: small empty dot, name on hover (P4 79 grids: names of hidden heads cluttered)


def _screen_size():
    """(picture width, max picture height) for this screen: v0.2 P4 test, 79 grids were too dense at 640 px."""
    try:
        from System.Windows import SystemParameters
        area = SystemParameters.WorkArea
        w = min(PIC_W_MAX, max(PIC_W, area.Width * 0.72))
        h = max(PIC_MAX_H, min(area.Height - 300.0, 700.0))
        return w, h
    except Exception:
        return PIC_W, PIC_MAX_H
CLICK_PX = 4.0          # a drag shorter than this is a click

TXT = {
    "en": {"title": u"Grid heads",
           "hint": u"Click a head to turn it on / off  ·  drag a box over grids to pick them (Ctrl = add)",
           "works_all": u"Buttons below work on all %d grids.",
           "works_sel": u"Buttons below work on the %d picked grid(s): %s",
           "clear": u"clear pick",
           "show_all": u"Show all", "hide_all": u"Hide all", "top_left": u"Top + Left only",
           "bottom_right": u"Bottom + Right only", "reset": u"Reset",
           "top_left_tip": u"Vertical grids: head at the top only. Horizontal grids: head on the left only.",
           "bottom_right_tip": u"Vertical grids: head at the bottom only. Horizontal grids: head on the right only.",
           "reset_tip": u"Every head back as it is in the view now.",
           "k_on": u"on", "k_off": u"off", "k_show": u"will show", "k_hide": u"will hide",
           "sum": u"%d head(s) will change: %d show, %d hide",
           "sum_none": u"Nothing to change yet: click heads or use a button.",
           "only_view": u"Only this view changes · one Ctrl+Z undoes it.",
           "cancel": u"Close", "apply": u"Apply (%d)", "error": u"Error: %s",
           "head_tip": u"Grid %s: click to turn this head %s", "w_on": u"on", "w_off": u"off",
           "skipped": u"%d grid(s) can't be read: %s"},
    "vi": {"title": u"Đầu trục",
           "hint": u"Bấm vào đầu trục để bật / tắt  ·  kéo khung qua các trục để chọn (giữ Ctrl = chọn thêm)",
           "works_all": u"Các nút bên dưới áp dụng cho cả %d trục.",
           "works_sel": u"Các nút bên dưới áp dụng cho %d trục đã chọn: %s",
           "clear": u"bỏ chọn",
           "show_all": u"Hiện hết", "hide_all": u"Ẩn hết", "top_left": u"Chỉ Trên + Trái",
           "bottom_right": u"Chỉ Dưới + Phải", "reset": u"Đặt lại",
           "top_left_tip": u"Trục đứng: chỉ hiện đầu trên. Trục ngang: chỉ hiện đầu trái.",
           "bottom_right_tip": u"Trục đứng: chỉ hiện đầu dưới. Trục ngang: chỉ hiện đầu phải.",
           "reset_tip": u"Mọi đầu trục trở lại như hiện tại trong view.",
           "k_on": u"đang hiện", "k_off": u"đang ẩn", "k_show": u"sẽ hiện", "k_hide": u"sẽ ẩn",
           "sum": u"%d đầu trục sẽ đổi: %d hiện, %d ẩn",
           "sum_none": u"Chưa có gì để đổi: bấm vào đầu trục hoặc dùng một nút.",
           "only_view": u"Chỉ thay đổi view này · một Ctrl+Z hoàn tác.",
           "cancel": u"Đóng", "apply": u"Áp dụng (%d)", "error": u"Lỗi: %s",
           "head_tip": u"Trục %s: bấm để %s đầu này", "w_on": u"bật", "w_off": u"tắt",
           "skipped": u"%d trục không đọc được: %s"},
}


def _brush(r, g, b):
    return SolidColorBrush(Color.FromRgb(r, g, b))


BLUE = _brush(30, 110, 210)
SEL = _brush(30, 110, 210)
GREY = _brush(120, 120, 120)
DARK = _brush(60, 60, 60)
FAINT = _brush(200, 205, 212)
LINE = _brush(205, 210, 218)
RED = _brush(200, 40, 40)
PIC_BG = _brush(250, 251, 253)
BOX_FILL = SolidColorBrush(Color.FromArgb(40, 30, 110, 210))
ARIAL = FontFamily("Arial")


def safe(fn):
    """Wrap a WPF handler: an uncaught error in a handler of a window Revit is showing closes Revit."""
    def wrapped(*args):
        try:
            return fn(*args)
        except Exception as err:
            import traceback
            LAST_ERROR.append(traceback.format_exc())
            try:
                args[0]._status(TXT[args[0].lang]["error"] % err, RED)
            except Exception:
                pass
    return wrapped


def _dashes(a, b):
    dc = DoubleCollection()
    dc.Add(a)
    dc.Add(b)
    return dc


class GridHeadsWindow(Window):
    def __init__(self, data, state, icon_path=None):
        state = dict(state or {})
        self.rows = data["rows"]
        self.scan_skipped = data.get("skipped") or []
        self.lang = state.get("lang") if state.get("lang") in TXT else "en"
        self.last_preset = state.get("last_preset") if state.get("last_preset") in GH.PRESETS else None
        self.targets = GH.targets_now(self.rows)
        known = set([r["id"] for r in self.rows])
        self.picked = []
        for i in (state.get("ids") or []):
            try:
                if int(i) in known and int(i) not in self.picked:
                    self.picked.append(int(i))
            except Exception:
                pass
        self.icon_path = icon_path
        self.choice = None
        self.changes = []
        self._drag = None               # (x, y) where a drag on the picture started
        self._box = None                # the rubber-band Rectangle while dragging
        self._sizes = {}                # (grid name, look) -> head size on the picture
        self.pic_w, self.pic_max_h = _screen_size()
        self._fit()
        self.Width = self.pic_w + 40
        self.SizeToContent = SizeToContent.Height
        self.ResizeMode = ResizeMode.NoResize
        self.WindowStartupLocation = WindowStartupLocation.CenterScreen
        self.FontFamily = ARIAL
        self.FontSize = 12
        self._build()
        self._refresh()

    # ---------------------------------------------------------------- data
    def t(self, key):
        return TXT[self.lang].get(key) or TXT["en"].get(key, key)

    @property
    def state(self):
        return {"lang": self.lang, "last_preset": self.last_preset}

    def _fit(self):
        """Picture size and view -> canvas mapping from the grids' extents (fixed for the window's life)."""
        xs = []
        ys = []
        for r in self.rows:
            seg = r["seg"]
            xs.append(seg[0])
            xs.append(seg[2])
            ys.append(seg[1])
            ys.append(seg[3])
        if not xs:
            xs = [0.0, 1.0]
            ys = [0.0, 1.0]
        self.x0, self.y0 = min(xs), min(ys)
        w = max(max(xs) - self.x0, 1e-6)
        h = max(max(ys) - self.y0, 1e-6)
        k = (self.pic_w - 2 * PIC_PAD) / w
        pic_h = h * k + 2 * PIC_PAD
        if pic_h > self.pic_max_h:
            k = (self.pic_max_h - 2 * PIC_PAD) / h
            pic_h = self.pic_max_h
        self.pic_h = max(pic_h, PIC_MIN_H)
        self.k = k
        self.ox = (self.pic_w - w * k) / 2.0
        self.oy = (self.pic_h - h * k) / 2.0

    def px(self, x):
        return self.ox + (x - self.x0) * self.k

    def py(self, y):
        return self.pic_h - (self.oy + (y - self.y0) * self.k)       # y up in the view, down on the canvas

    def _changes(self):
        return GH.changes_from(self.rows, self.targets)

    def _name(self, gid):
        for r in self.rows:
            if r["id"] == gid:
                return r["name"]
        return u"?"

    # ---------------------------------------------------------------- actions (pure on the window state)
    def flip(self, gid, k):
        key = (gid, k)
        if key in self.targets:
            self.targets[key] = not self.targets[key]
            self._refresh()

    def box_select(self, x0, y0, x1, y1, add=False):
        """Canvas box -> picked grids (crossing). A box under CLICK_PX = a click on empty space: clears."""
        if abs(x1 - x0) < CLICK_PX and abs(y1 - y0) < CLICK_PX:
            if not add:
                self.picked = []
            self._refresh()
            return
        hit = list(self.picked) if add else []
        for r in self.rows:
            seg = r["seg"]
            if GH.seg_hits_box(self.px(seg[0]), self.py(seg[1]), self.px(seg[2]), self.py(seg[3]),
                               (x0, y0, x1, y1)) and r["id"] not in hit:
                hit.append(r["id"])
        self.picked = hit
        self._refresh()

    def run_preset(self, name):
        if name == "reset":
            self.targets = GH.targets_now(self.rows)
        else:
            self.targets = GH.preset(self.rows, self.targets, self.picked or None, name)
            self.last_preset = name
        self._refresh()

    # ---------------------------------------------------------------- parts
    def _chip(self, text, on, handler, tag=None):
        chip = Border()
        chip.CornerRadius = CornerRadius(12)
        chip.Padding = Thickness(10, 3, 10, 3)
        chip.Margin = Thickness(4, 0, 0, 0)
        chip.BorderThickness = Thickness(1)
        chip.BorderBrush = BLUE if on else LINE
        chip.Background = BLUE if on else Brushes.White
        chip.Cursor = Cursors.Hand
        label = TextBlock()
        label.Text = text
        label.Foreground = Brushes.White if on else Brushes.Black
        chip.Child = label
        chip.Tag = tag
        chip.MouseLeftButtonUp += handler
        return chip

    def _button(self, text, handler, main=False, tag=None, tip=None):
        btn = Button()
        btn.Content = text
        btn.Padding = Thickness(12, 5, 12, 5)
        btn.Margin = Thickness(0, 0, 6, 6)
        btn.MinWidth = 70
        btn.Tag = tag
        if tip:
            btn.ToolTip = tip
        if main:
            btn.Background = BLUE
            btn.Foreground = Brushes.White
            btn.BorderBrush = BLUE
            btn.FontWeight = FontWeights.Bold
        btn.Click += handler
        return btn

    def _status(self, text, brush=None):
        self.status.Text = text
        self.status.Foreground = brush or GREY

    def _build(self):
        root = DockPanel()
        root.Margin = Thickness(14)
        self.Content = root
        head = DockPanel()
        head.Margin = Thickness(0, 0, 0, 6)
        DockPanel.SetDock(head, Dock.Top)
        root.Children.Add(head)
        self.lang_box = StackPanel()
        self.lang_box.Orientation = Orientation.Horizontal
        DockPanel.SetDock(self.lang_box, Dock.Right)
        head.Children.Add(self.lang_box)
        title_box = StackPanel()
        title_box.Orientation = Orientation.Horizontal
        if self.icon_path:
            try:
                img = Image()
                img.Source = BitmapImage(Uri(self.icon_path))
                img.Width = 28
                img.Height = 28
                img.Margin = Thickness(0, 0, 8, 0)
                title_box.Children.Add(img)
            except Exception:
                pass
        self.title_text = TextBlock()
        self.title_text.FontSize = 18
        self.title_text.FontWeight = FontWeights.Bold
        self.title_text.VerticalAlignment = VerticalAlignment.Center
        title_box.Children.Add(self.title_text)
        head.Children.Add(title_box)

        self.hint = TextBlock()
        self.hint.Foreground = GREY
        self.hint.TextWrapping = TextWrapping.Wrap
        self.hint.Margin = Thickness(0, 0, 0, 6)
        DockPanel.SetDock(self.hint, Dock.Top)
        root.Children.Add(self.hint)

        self.status = TextBlock()
        self.status.TextWrapping = TextWrapping.Wrap
        self.status.Margin = Thickness(0, 6, 0, 0)
        DockPanel.SetDock(self.status, Dock.Bottom)
        root.Children.Add(self.status)
        foot = DockPanel()
        foot.Margin = Thickness(0, 8, 0, 0)
        DockPanel.SetDock(foot, Dock.Bottom)
        root.Children.Add(foot)
        btns = StackPanel()
        btns.Orientation = Orientation.Horizontal
        DockPanel.SetDock(btns, Dock.Right)
        foot.Children.Add(btns)
        self.btn_cancel = Button()
        self.btn_cancel.Padding = Thickness(16, 5, 16, 5)
        self.btn_cancel.MinWidth = 80
        self.btn_cancel.Click += self._on_cancel
        self.btn_apply = Button()
        self.btn_apply.Padding = Thickness(16, 5, 16, 5)
        self.btn_apply.Margin = Thickness(6, 0, 0, 0)
        self.btn_apply.MinWidth = 100
        self.btn_apply.Background = BLUE
        self.btn_apply.Foreground = Brushes.White
        self.btn_apply.BorderBrush = BLUE
        self.btn_apply.FontWeight = FontWeights.Bold
        self.btn_apply.Click += self._on_apply
        btns.Children.Add(self.btn_cancel)
        btns.Children.Add(self.btn_apply)
        foot_left = StackPanel()
        self.summary = TextBlock()
        self.summary.FontWeight = FontWeights.Bold
        foot_left.Children.Add(self.summary)
        self.foot_note = TextBlock()
        self.foot_note.Foreground = GREY
        foot_left.Children.Add(self.foot_note)
        foot.Children.Add(foot_left)

        body = StackPanel()
        root.Children.Add(body)
        frame = Border()
        frame.BorderBrush = LINE
        frame.BorderThickness = Thickness(1)
        frame.Background = PIC_BG
        frame.HorizontalAlignment = HorizontalAlignment.Left
        body.Children.Add(frame)
        self.pic = Canvas()
        self.pic.Width = self.pic_w
        self.pic.Height = self.pic_h
        self.pic.ClipToBounds = True
        self.pic.Background = PIC_BG                    # a background is needed to get mouse events
        self.pic.Cursor = Cursors.Cross
        self.pic.MouseLeftButtonDown += self._on_pic_down
        self.pic.MouseMove += self._on_pic_move
        self.pic.MouseLeftButtonUp += self._on_pic_up
        self.pic.MouseLeave += self._on_pic_leave
        frame.Child = self.pic
        self.key = WrapPanel()
        self.key.Margin = Thickness(0, 6, 0, 0)
        body.Children.Add(self.key)
        self.works = WrapPanel()
        self.works.Margin = Thickness(0, 8, 0, 4)
        body.Children.Add(self.works)
        self.quick = WrapPanel()
        body.Children.Add(self.quick)

    # ---------------------------------------------------------------- refresh
    def _refresh(self):
        self.Title = self.t("title")
        self.title_text.Text = self.t("title")
        self.hint.Text = self.t("hint")
        self.lang_box.Children.Clear()
        for code in ("en", "vi"):
            self.lang_box.Children.Add(self._chip(code.upper(), self.lang == code, self._on_lang, code))

        self.works.Children.Clear()
        if self.picked:
            names = [self._name(i) for i in self.picked]
            shown = u", ".join(names[:8]) + (u" …" if len(names) > 8 else u"")
            tb = TextBlock()
            tb.Text = self.t("works_sel") % (len(self.picked), shown)
            tb.Foreground = SEL
            self.works.Children.Add(tb)
            link = TextBlock()
            link.Text = self.t("clear")
            link.Foreground = BLUE
            link.Cursor = Cursors.Hand
            link.Margin = Thickness(8, 0, 0, 0)
            link.MouseLeftButtonUp += self._on_clear
            self.works.Children.Add(link)
        else:
            tb = TextBlock()
            tb.Text = self.t("works_all") % len(self.rows)
            tb.Foreground = GREY
            self.works.Children.Add(tb)

        self.quick.Children.Clear()
        for name in ("show_all", "hide_all", "top_left", "bottom_right", "reset"):
            tip = self.t(name + "_tip") if name in ("top_left", "bottom_right", "reset") else None
            self.quick.Children.Add(self._button(self.t(name), self._on_preset, tag=name, tip=tip))

        changes = self._changes()
        cnt = GH.counts(self.rows, changes)
        if changes:
            self.summary.Text = self.t("sum") % (len(changes), cnt["show"], cnt["hide"])
            self.summary.Foreground = Brushes.Black
        else:
            self.summary.Text = self.t("sum_none")
            self.summary.Foreground = GREY
        self.foot_note.Text = self.t("only_view")
        self.btn_cancel.Content = self.t("cancel")
        self.btn_apply.Content = self.t("apply") % len(changes)
        self.btn_apply.IsEnabled = len(changes) > 0
        if self.scan_skipped:
            names = u", ".join([s[0] for s in self.scan_skipped[:5]])
            self._status(self.t("skipped") % (len(self.scan_skipped), names), GREY)
        else:
            self._status(u"", GREY)
        self._draw()

    # ---------------------------------------------------------------- picture
    def _head(self, name, look):
        """A grid head: pill with the grid name. look = on / off / show / hide."""
        pill = Border()
        pill.CornerRadius = CornerRadius(10)
        pill.MinWidth = 22
        pill.Height = 20
        pill.Padding = Thickness(4, 0, 4, 0)
        pill.Cursor = Cursors.Hand
        word = TextBlock()
        word.Text = name
        word.FontSize = 10
        word.HorizontalAlignment = HorizontalAlignment.Center
        word.VerticalAlignment = VerticalAlignment.Center
        if look == "on":
            pill.Background = Brushes.White
            pill.BorderBrush = DARK
            pill.BorderThickness = Thickness(1.5)
            word.Foreground = DARK
        elif look == "show":
            pill.Background = BLUE
            pill.BorderBrush = BLUE
            pill.BorderThickness = Thickness(1.5)
            word.Foreground = Brushes.White
            word.FontWeight = FontWeights.Bold
        elif look == "hide":
            pill.Background = Brushes.White
            pill.BorderBrush = RED
            pill.BorderThickness = Thickness(2)
            word.Foreground = RED
            word.FontWeight = FontWeights.Bold
        else:                                                    # hidden head: small empty dot, no name
            pill.CornerRadius = CornerRadius(OFF_DOT / 2.0)
            pill.MinWidth = OFF_DOT
            pill.Width = OFF_DOT
            pill.Height = OFF_DOT
            pill.Padding = Thickness(0)
            pill.Background = Brushes.White
            pill.BorderBrush = GREY
            pill.BorderThickness = Thickness(1)
            return pill
        pill.Child = word
        return pill

    def _draw(self):
        self.pic.Children.Clear()
        self._box = None
        self.key.Children.Clear()
        picked = set(self.picked)
        dots = []                                                # hidden heads, drawn under the named ones
        heads = []
        for r in self.rows:
            seg = r["seg"]
            ax, ay, bx, by = self.px(seg[0]), self.py(seg[1]), self.px(seg[2]), self.py(seg[3])
            ln = Line()
            ln.X1 = ax
            ln.Y1 = ay
            ln.X2 = bx
            ln.Y2 = by
            if r["id"] in picked:
                ln.Stroke = SEL
                ln.StrokeThickness = 3.0
            else:
                ln.Stroke = GREY
                ln.StrokeThickness = 1.0
                ln.StrokeDashArray = _dashes(8, 3)
            ln.ToolTip = r["name"]
            self.pic.Children.Add(ln)
            length = max(((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5, 1e-6)
            ux, uy = (bx - ax) / length, (by - ay) / length
            for end_k in (0, 1):
                if (r["id"], end_k) not in self.targets:
                    continue
                now = r["on"][end_k]
                want = self.targets[(r["id"], end_k)]
                look = ("on" if now else "off") if want == now else ("show" if want else "hide")
                pill = self._head(r["name"], look)
                size = self._sizes.get((r["name"], look))         # Measure is the slow part of a redraw
                if size is None:
                    pill.Measure(Size(200, 40))
                    size = (max(pill.DesiredSize.Width, OFF_DOT), max(pill.DesiredSize.Height, OFF_DOT))
                    self._sizes[(r["name"], look)] = size
                w, hgt = size
                sign = -1.0 if end_k == 0 else 1.0               # heads sit just past the line's end
                ex = (ax if end_k == 0 else bx) + sign * ux * (w / 2.0 + 1)
                ey = (ay if end_k == 0 else by) + sign * uy * (hgt / 2.0 + 1)
                Canvas.SetLeft(pill, ex - w / 2.0)
                Canvas.SetTop(pill, ey - hgt / 2.0)
                pill.Tag = (r["id"], end_k)
                pill.ToolTip = self.t("head_tip") % (r["name"], self.t("w_off") if want else self.t("w_on"))
                pill.MouseLeftButtonDown += self._on_head
                (dots if look == "off" else heads).append(pill)
        for pill in dots + heads:                                # heads above every line, named ones on top
            self.pic.Children.Add(pill)
        for look, key in (("on", "k_on"), ("off", "k_off"), ("show", "k_show"), ("hide", "k_hide")):
            item = StackPanel()
            item.Orientation = Orientation.Horizontal
            item.Margin = Thickness(0, 0, 14, 0)
            sample = self._head(u"A", look)
            sample.Cursor = Cursors.Arrow
            item.Children.Add(sample)
            word = TextBlock()
            word.Text = self.t(key)
            word.Foreground = GREY
            word.FontSize = 11
            word.VerticalAlignment = VerticalAlignment.Center
            word.Margin = Thickness(4, 0, 0, 0)
            item.Children.Add(word)
            self.key.Children.Add(item)

    def _rubber(self, x0, y0, x1, y1):
        if self._box is None:
            self._box = Rectangle()
            self._box.Stroke = BLUE
            self._box.StrokeThickness = 1
            self._box.StrokeDashArray = _dashes(4, 3)
            self._box.Fill = BOX_FILL
            self._box.IsHitTestVisible = False
            self.pic.Children.Add(self._box)
        Canvas.SetLeft(self._box, min(x0, x1))
        Canvas.SetTop(self._box, min(y0, y1))
        self._box.Width = abs(x1 - x0)
        self._box.Height = abs(y1 - y0)

    def _end_drag(self, pos):
        start = self._drag
        self._drag = None
        if start is None:
            return
        add = (Keyboard.Modifiers & ModifierKeys.Control) == ModifierKeys.Control
        self.box_select(start[0], start[1], pos[0], pos[1], add)

    # ---------------------------------------------------------------- handlers
    @safe
    def _on_head(self, sender, args):
        args.Handled = True                                      # not the start of a box on the picture
        self._drag = None
        gid, end_k = sender.Tag
        self.flip(gid, end_k)

    @safe
    def _on_pic_down(self, sender, args):
        p = args.GetPosition(self.pic)
        self._drag = (p.X, p.Y)

    @safe
    def _on_pic_move(self, sender, args):
        if self._drag is None:
            return
        p = args.GetPosition(self.pic)
        if abs(p.X - self._drag[0]) >= CLICK_PX or abs(p.Y - self._drag[1]) >= CLICK_PX:
            self._rubber(self._drag[0], self._drag[1], p.X, p.Y)

    @safe
    def _on_pic_up(self, sender, args):
        p = args.GetPosition(self.pic)
        self._end_drag((p.X, p.Y))

    @safe
    def _on_pic_leave(self, sender, args):
        if self._drag is not None:
            p = args.GetPosition(self.pic)
            self._end_drag((min(max(p.X, 0), self.pic_w), min(max(p.Y, 0), self.pic_h)))

    @safe
    def _on_clear(self, sender, args):
        self.picked = []
        self._refresh()

    @safe
    def _on_preset(self, sender, args):
        self.run_preset(sender.Tag)

    @safe
    def _on_lang(self, sender, args):
        self.lang = sender.Tag
        self._refresh()

    @safe
    def _on_apply(self, sender, args):
        changes = self._changes()
        if not changes:
            self._status(self.t("sum_none"), GREY)
            return
        self.changes = changes
        self.choice = "apply"
        self.Close()

    @safe
    def _on_cancel(self, sender, args):
        self.choice = None
        self.Close()
