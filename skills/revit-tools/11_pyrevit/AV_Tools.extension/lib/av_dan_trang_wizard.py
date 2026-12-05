# -*- coding: utf-8 -*-
"""
Dàn trang hoàn thiện - step-by-step window (v2.0)
================================================
Built to `revit-tools/references/03_tool-ui-direction.md` (user 2026-10-29). One sheet per run,
four steps; Back / Next and the step bar keep everything entered:
  1. Presentation: one level, or several levels on one sheet (or the table window for batches)
  2. Callout and levels: callout, the views as chips (names / templates folded away), and for
     several levels a short level list (the rest folded) with the callout each level uses
  3. Sheet: "Follow ISO settings" (stage + folder -> number, Lọc fields, templates of that stage
     listed first; names only warned about), number, name, title block, scale, sections /
     elevations edited in place ("Draw more …" opens the drawing window), folded Side column and
     More (open only when something in them changed last time, with the reason)
  4. Create: summary, name warnings, fit check
A live panel on the right (steps 2-4) draws the sheet with its boxes and says whether it fits.

Every step checks its own input before going on; Create re-checks all. Every event handler is
wrapped (`safe`): an error in a WPF handler of a window Revit is showing closes Revit.

READ-ONLY: nothing in the model changes here; core.run makes the views and the sheet.
After ShowDialog: .choice = "create" (with .job and .remember) | "classic" | None (cancelled)
| "batch" (v2.6: several callouts made with "Make callouts…": .pending_callouts = their ids, .remember =
the window's setup; the button script opens the Multi sheet window with one row each).
IronPython 2.7 (pyRevit button), WPF built in code.
"""
import re

from pyrevit.api import DB
from System import Uri
from System.Windows import (Window, Thickness, WindowStartupLocation, ResizeMode, HorizontalAlignment,
                            VerticalAlignment, TextWrapping, FontWeights, SystemParameters, GridLength,
                            Visibility, CornerRadius)
from System.Windows.Controls import (TextBlock, StackPanel, Orientation, Button, ComboBox, TextBox, CheckBox,
                                     ScrollViewer, ScrollBarVisibility, DockPanel, Dock, Grid, ColumnDefinition,
                                     RowDefinition, WrapPanel, Border, Canvas, Image)
from System.Windows.Media import SolidColorBrush, Color, Brushes, FontFamily, DoubleCollection
from System.Windows.Media.Imaging import BitmapImage
from System.Windows.Shapes import Rectangle
from System.Windows.Input import Cursors

import av_dan_trang as core
import av_naming as nm
from av_dan_trang_text import T

P_GD, P_TM, P_STT = core.SHEET_PARAMS
STEP_KEYS = ["wz_s1", "wz2_s2", "wz2_s3", "wz2_s4"]
N_STEPS = len(STEP_KEYS)
MAX_VIEW_ROWS = 6
# v2.5 Simple mode: (button key, the saved preset it loads, matched without letter case)
SIMPLE_KINDS = [("apt", u"Căn hộ"), ("lift", u"Thang máy"), ("stair", u"Thang bộ")]
PANEL_W = 200.0             # live sheet panel width (px)
LAST_ERROR = []             # tracebacks caught by `safe` (tests read them)


def _rgb(h):
    return SolidColorBrush(Color.FromRgb(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)))


# colours (03_tool-ui-direction D3): blue = main views, red = sections / elevations, green = location / OK,
# orange = legend / warning, purple = schedule
C = {"accent": _rgb("1E6FD0"), "accent_bg": _rgb("E6F1FB"), "border": _rgb("D0D5DB"), "text2": _rgb("5F6B7A"),
     "muted": _rgb("9AA3AE"), "surface": _rgb("F6F7F9"), "white": Brushes.White, "red": _rgb("D32F2F"),
     "red_bg": _rgb("FCEBEB"), "green": _rgb("2E7D32"), "orange": _rgb("EF6C00"), "orange_bg": _rgb("FAEEDA"),
     "purple": _rgb("7B1FA2"), "bad_bg": _rgb("FDECEC")}
KIND_COLOUR = {"view": "accent", "extra": "red", "loc": "green", "legend": "orange", "sched": "purple",
               "fixed": "muted"}
UI_FONT = "Arial"           # every NPV_Tool window (user 2026-10-29)


def dashed(a, b):
    """DoubleCollection built item by item (a Python list here crashed Revit 2027 on 2026-10-27)."""
    d = DoubleCollection()
    d.Add(float(a))
    d.Add(float(b))
    return d


def seg_paint(pairs):
    """Segmented buttons: [(button, selected)]."""
    for b, sel in pairs:
        b.Background = C["accent_bg"] if sel else C["white"]
        b.Foreground = C["accent"] if sel else Brushes.Black
        b.BorderBrush = C["accent"] if sel else C["border"]
        b.BorderThickness = Thickness(1)


def safe(fn):
    """Wrap a WPF event handler: keep the traceback, show the error in the status line, never
    let it reach WPF (that closes Revit)."""
    def wrapper(self, *args):
        try:
            return fn(self, *args)
        except Exception as e:
            import traceback
            LAST_ERROR.append(traceback.format_exc())
            try:
                self.status(u"Error / Lỗi: %s" % e, True)
            except Exception:
                pass
    wrapper.__name__ = fn.__name__
    return wrapper


def natural_key(s):
    out = []
    for part in re.split(r"(\d+)", s or u""):
        if part.isdigit():
            out.append((0, int(part), u""))
        elif part:
            out.append((1, 0, part.lower()))
    return out


def text_of(ctl):
    return (ctl.Text or u"").strip()


def label(text, bold=False, colour=None, wrap=False, width=None, size=None):
    t = TextBlock()
    t.Text = text
    t.VerticalAlignment = VerticalAlignment.Center
    if bold:
        t.FontWeight = FontWeights.SemiBold
    if colour:
        t.Foreground = C[colour]
    if wrap:
        t.TextWrapping = TextWrapping.Wrap
    if width:
        t.Width = width
    if size:
        t.FontSize = size
    return t


def hrow(*ctls, **kw):
    p = StackPanel()
    p.Orientation = Orientation.Horizontal
    p.Margin = kw.get("margin", Thickness(0, 3, 0, 3))
    for c in ctls:
        if c is not None:
            if c.Margin == Thickness(0):
                c.Margin = Thickness(0, 0, 8, 0)
            p.Children.Add(c)
    return p


def combo(items, width, editable=False):
    cb = ComboBox()
    cb.Width = width
    cb.IsEditable = editable
    cb.ItemsSource = list(items)
    if len(cb.ItemsSource):
        cb.SelectedIndex = 0
    return cb


def textbox(text, width):
    tb = TextBox()
    tb.Text = text or u""
    tb.Width = width
    tb.Padding = Thickness(3, 2, 3, 2)
    return tb


def button(text, handler, width=None, primary=False, link=False):
    b = Button()
    b.Content = text
    b.Padding = Thickness(12, 4, 12, 4)
    if width:
        b.Width = width
    if primary:
        b.Background = C["accent"]
        b.Foreground = C["white"]
        b.BorderBrush = C["accent"]
        b.FontWeight = FontWeights.SemiBold
    if link:
        b.Background = Brushes.Transparent
        b.BorderThickness = Thickness(0)
        b.Foreground = C["accent"]
        b.Padding = Thickness(2, 1, 2, 1)
        b.Cursor = Cursors.Hand
    b.Click += handler
    return b


def card(child, accent=False, margin=None):
    b = Border()
    b.BorderBrush = C["accent"] if accent else C["border"]
    b.BorderThickness = Thickness(1)
    b.CornerRadius = CornerRadius(6)
    b.Padding = Thickness(10, 8, 10, 8)
    b.Margin = margin or Thickness(0, 6, 0, 6)
    b.Background = C["white"]
    b.Child = child
    return b


class _Row(object):
    """What the layout preview needs to know about 'the sheet' (it was written for the table rows)."""

    def __init__(self, wz):
        self.wz = wz
        self.copy_from = None
        self.level = None

    def is_level_row(self):
        return False

    def callout(self):
        return self.wz.base_callout()

    def host(self):
        return None

    def extra_views(self):
        return self.wz.extra_views()


class _VRow(object):
    def __init__(self, suffix, template):
        self._s, self._t = suffix, template

    def suffix(self):
        return self._s

    def template(self):
        return self._t

    def kind(self):
        return "plan"


class _Fold(object):
    """A folded box: a header line (click to open / close) + content. Closed unless `reason`."""

    def __init__(self, wz, title, hint, content, reason=u""):
        self.wz, self.title, self.hint = wz, title, hint
        self.content = content
        self.open = bool(reason)
        self.reason = reason
        p = StackPanel()
        self.head = button(u"", self.toggle, link=True)
        self.head.HorizontalAlignment = HorizontalAlignment.Left
        self.head.Foreground = Brushes.Black
        p.Children.Add(self.head)
        content.Margin = Thickness(18, 6, 0, 2)
        p.Children.Add(content)
        self.box = card(p)
        if reason:
            self.box.BorderBrush = C["orange"]
        self.show()

    def show(self):
        arrow = u"▾" if self.open else u"▸"
        tail = (u"   " + self.reason) if self.reason else (u"   " + self.hint)
        self.head.Content = arrow + u"  " + self.title + tail
        self.content.Visibility = Visibility.Visible if self.open else Visibility.Collapsed

    def toggle(self, sender, args):
        self.wz.fold_toggled(self)


class WizardWindow(Window):

    def __init__(self, doc, uidoc, remembered, icon_path=None, make_keyplan=None, presets=None, start_step=1,
                 make_callouts=None):
        self.doc, self.uidoc, self.remembered = doc, uidoc, remembered
        self.make_callouts = make_callouts  # v2.6: callable(owner, kinds) -> [callout view ids made]
        self.pending_callouts = []
        self.presets = presets              # v2.3: PresetStore of the button script (None = no preset box)
        self.preset_names = []
        self._preset_busy = False
        self.icon_path = icon_path
        self.make_keyplan = make_keyplan    # callable(owner) -> [legend names made] (opens the Keyplan tool)
        self.FontFamily = FontFamily(UI_FONT)
        self.choice = None
        self.job = None
        self.remember = {}
        self.step = 1
        self.reached = 1                    # furthest step reached (the step bar can jump back to any)
        self.left_step1 = False
        self.ready = False
        self.lang = remembered("lang", "en")
        if self.lang not in ("en", "vi"):
            self.lang = "en"
        self.load_model()
        self.extra = None                   # drawn sections / elevations ({"items": [...], settings ...})
        self.extra_settings = remembered("extra_settings", None) or {}
        self.plan_cache = {}
        self.pv_cache = {}                  # model lookups shared by every preview / live panel refresh
        self.layout = None
        self.layout_sig = None
        self.level_rows = []
        self.levels_for = None
        self.rows = [_Row(self)]
        self.extra_bad = False
        # v2.4: several levels on several sheets
        sm = remembered("wz_split", "auto")
        if sm not in ("auto", "hand"):
            try:
                sm = max(1, min(8, int(sm)))
            except Exception:
                sm = "auto"
        self.split_mode = sm
        self.cuts = set(remembered("wz_cuts", None) or [])
        self.page = 0                       # which sheet the live panel shows
        self._split_busy = False
        self._auto_key, self._auto_k = None, 1
        self.extra_place = "sheet" if remembered("wz_extra_place", "next") == "sheet" else "next"
        self.last_side_w = 0.0              # side column width measured by the live panel
        self._relive = False
        self.jobs = None
        self.reload_step = 1                # v2.5: step to reopen on after a Simple button

        self.Title = T(self.lang, "wz_title")
        self.ResizeMode = ResizeMode.CanResize
        self.WindowStartupLocation = WindowStartupLocation.CenterScreen
        self.Background = C["surface"]
        wa = SystemParameters.WorkArea
        self.Width = min(1000.0, wa.Width - 40)
        self.Height = min(760.0, wa.Height - 40)
        self.build()
        self.ready = True
        self.show_step()
        if start_step and start_step > 1:
            self.batch = False              # a Simple button always means the step-by-step way
            self.step_to(min(int(start_step), N_STEPS))
        if self.setup_preset():
            self.status(T(self.lang, "sm_setup_on", self.setup_preset()))

    # ------------------------------------------------------------------ model data (read once)
    def load_model(self):
        doc, rem = self.doc, self.remembered
        guess = core.callout_from_context(doc, self.uidoc)
        try:
            last_id = int(rem("last_callout", 0))
        except Exception:
            last_id = 0
        active = doc.ActiveView

        def rank(v):
            if guess is not None and v.Id == guess.Id:
                return 0
            if last_id and int(v.Id.Value) == last_id:
                return 1
            if active is not None and v.GetCalloutParentId() == active.Id:
                return 2
            return 3

        self.callouts = [v for v in core.list_callouts(doc)
                         if v.ViewType in (DB.ViewType.FloorPlan, DB.ViewType.CeilingPlan)]
        self.callouts.sort(key=lambda v: (rank(v), natural_key(v.Name)))
        self.placed = core.placed_view_sheets(doc)     # v2.3: callouts that already have their sheet
        self.done_cache = {}
        self.parent_names = {}
        for v in self.callouts:
            p = doc.GetElement(v.GetCalloutParentId())
            self.parent_names[v.Id.Value] = p.Name if p is not None else u"?"
        self.plan_t, self.ceil_t = [], []
        for t in DB.FilteredElementCollector(doc).OfClass(DB.View):
            if t.IsTemplate:
                if t.ViewType == DB.ViewType.FloorPlan:
                    self.plan_t.append(t.Name)
                elif t.ViewType == DB.ViewType.CeilingPlan:
                    self.ceil_t.append(t.Name)
        self.plan_t.sort()
        self.ceil_t.sort()
        self.levels = list(core.levels_by_height(doc))
        self.level_names = [lv.Name for lv in self.levels]
        self.plans_by_level = {}
        for lv in self.levels:
            self.plans_by_level[lv.Id.Value] = core.floor_plans_on_level(doc, lv)
        self.titleblocks = core.list_titleblocks(doc)
        self.vp_types = core.list_viewport_types(doc)
        self.patterns = core.list_line_patterns(doc)
        self.legends = core.list_legends(doc)
        self.schedules = core.list_schedules(doc)
        self.param_vals = {}
        for p in (P_GD, P_TM):
            try:
                self.param_vals[p] = core.sheet_param_values(doc, p)
            except Exception:
                self.param_vals[p] = []
        self.sheet_numbers = [s.SheetNumber for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet)]
        self.existing_numbers = set(self.sheet_numbers)
        # v2.1: existing sheets, keyplans, mark styles
        self.sheets = core.list_sheets(doc)
        self.sheet_cache = {}               # sheet id -> (contents, title block type, origin)
        self.keyplans = core.list_keyplans(doc)
        self.fill_types = core.list_fill_types(doc)
        self.line_styles = core.list_line_styles(doc)
        saved = rem("view_rows", None) or [list(r) for r in core.PRESET]
        ticks = rem("wz_ticks", None)
        self.saved_rows = []
        for i, r in enumerate(saved[:MAX_VIEW_ROWS]):
            r = list(r) + [u"", u"", u"", u""]
            on = bool(ticks[i]) if (ticks and i < len(ticks)) else True
            self.saved_rows.append((on, r[0] or u"", r[1] or u"", r[2] or "plan", r[3] or u""))
        while len(self.saved_rows) < MAX_VIEW_ROWS:
            self.saved_rows.append((False, u"", u"", "plan", u""))

    # ------------------------------------------------------------------ frame
    def build(self):
        L = self.lang
        root = DockPanel()

        # header: icon + name + language
        head = DockPanel()
        head.Background = C["white"]
        DockPanel.SetDock(head, Dock.Top)
        lang_p = hrow(label(T(L, "lang_label"), colour="text2"), margin=Thickness(0, 8, 14, 8))
        self.cb_lang = combo([u"English", u"Tiếng Việt"], 105)
        self.cb_lang.SelectedIndex = 1 if L == "vi" else 0
        self.cb_lang.SelectionChanged += self.lang_changed
        lang_p.Children.Add(self.cb_lang)
        DockPanel.SetDock(lang_p, Dock.Right)
        head.Children.Add(lang_p)
        # v2.3 presets: named setups shared with the table window
        if self.presets is not None:
            pre_p = hrow(label(T(L, "preset_label"), colour="text2"), margin=Thickness(0, 8, 16, 8))
            self.cb_preset = combo([], 190)
            self.fill_presets()
            self.cb_preset.SelectionChanged += self.preset_picked
            pre_p.Children.Add(self.cb_preset)
            pre_p.Children.Add(button(T(L, "preset_save"), self.preset_save_click))
            pre_p.Children.Add(button(T(L, "preset_del"), self.preset_del_click))
            DockPanel.SetDock(pre_p, Dock.Right)
            head.Children.Add(pre_p)
        title = hrow(margin=Thickness(14, 8, 0, 8))
        if self.icon_path:
            try:
                img = Image()
                img.Source = BitmapImage(Uri(self.icon_path))
                img.Width = img.Height = 24
                title.Children.Add(img)
            except Exception:
                pass
        title.Children.Add(label(u"Dàn trang hoàn thiện", bold=True, size=15))
        head.Children.Add(title)
        root.Children.Add(head)

        # step bar
        self.stepbar = StackPanel()
        self.stepbar.Orientation = Orientation.Horizontal
        self.stepbar.Margin = Thickness(14, 6, 14, 6)
        DockPanel.SetDock(self.stepbar, Dock.Top)
        self.step_buttons = []
        for i in range(N_STEPS):
            b = button(u"", self.make_step_handler(i + 1), link=True)
            b.Margin = Thickness(0, 0, 6, 0)
            b.Padding = Thickness(10, 4, 10, 4)
            self.step_buttons.append(b)
            self.stepbar.Children.Add(b)
        root.Children.Add(self.stepbar)

        # bottom bar
        bottom = DockPanel()
        bottom.Background = C["white"]
        DockPanel.SetDock(bottom, Dock.Bottom)
        bts = StackPanel()
        bts.Orientation = Orientation.Horizontal
        bts.Margin = Thickness(0, 8, 14, 8)
        DockPanel.SetDock(bts, Dock.Right)
        self.bt_cancel = button(T(L, "wz_cancel"), self.cancel_click, 90)
        self.bt_back = button(T(L, "wz_back"), self.back_click, 100)
        self.bt_next = button(T(L, "wz_next"), self.next_click, 110, primary=True)
        self.bt_create = button(T(L, "wz_create"), self.create_click, 130, primary=True)
        for b in (self.bt_cancel, self.bt_back, self.bt_next, self.bt_create):
            b.Margin = Thickness(8, 0, 0, 0)
            bts.Children.Add(b)
        bottom.Children.Add(bts)
        self.lb_status = label(u"", wrap=True)
        self.lb_status.Margin = Thickness(14, 8, 8, 8)
        bottom.Children.Add(self.lb_status)
        root.Children.Add(bottom)

        # live sheet panel (right)
        self.panel = self.build_panel()
        DockPanel.SetDock(self.panel, Dock.Right)
        root.Children.Add(self.panel)

        self.sv = ScrollViewer()
        self.sv.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        self.sv.Padding = Thickness(16, 10, 16, 10)
        self.sv.Background = C["white"]
        root.Children.Add(self.sv)
        self.Content = root

        self.panels = [self.build_step1(), self.build_step2(), self.build_step3(), self.build_step4()]

    def make_step_handler(self, n):
        def h(sender, args):
            self.goto_step(n)
        return h

    def status(self, text, bad=False):
        self.lb_status.Text = text or u""
        self.lb_status.Foreground = C["red"] if bad else C["text2"]

    def show_step(self):
        L = self.lang
        for i, b in enumerate(self.step_buttons):
            n = i + 1
            name = u"%d  %s" % (n, T(L, STEP_KEYS[i]))
            if n == self.step:
                b.Content = name
                b.Background = C["accent_bg"]
                b.Foreground = C["accent"]
                b.FontWeight = FontWeights.SemiBold
            elif n < self.reached or (n < self.step):
                b.Content = u"✓ " + name
                b.Background = Brushes.Transparent
                b.Foreground = C["green"]
                b.FontWeight = FontWeights.Normal
            else:
                b.Content = name
                b.Background = Brushes.Transparent
                b.Foreground = C["muted"]
                b.FontWeight = FontWeights.Normal
        self.sv.Content = self.panels[self.step - 1]
        self.sv.ScrollToTop()
        self.bt_back.IsEnabled = self.step > 1
        if getattr(self, "block_cards", None):
            self.paint_mode()           # Next button text: "Open table window >" only on step 1
        self.bt_next.Visibility = Visibility.Visible if self.step < N_STEPS else Visibility.Collapsed
        if self.step == 1 and getattr(self, "ui_mode", "info") == "simple":
            self.bt_next.Visibility = Visibility.Collapsed      # v2.5: the kind buttons go on themselves
        self.bt_create.Visibility = Visibility.Visible if self.step == N_STEPS else Visibility.Collapsed
        self.cb_lang.IsEnabled = self.step == 1 and not self.left_step1
        self.panel.Visibility = Visibility.Visible if self.step > 1 else Visibility.Collapsed
        self.status(T(L, "wz_lang_locked") if (self.step == 1 and self.left_step1) else u"")
        if self.step == 2:
            self.show_mode_parts()
        if self.step == 3:
            self.enter_step3()
        if self.step == 4:
            self.fill_summary()
        if self.step > 1:
            self.refresh_live()

    # ------------------------------------------------------------------ step 1
    def build_step1(self):
        """Two blocks side by side in rank (user 2026-10-30): 1 Single sheet, with its two options
        underneath (one level / several levels on one sheet); 2 Many sheets at once, which opens
        the table window."""
        L = self.lang
        outer = StackPanel()
        # v2.5: Simple | Info switch. Simple = one button per kind of sheet set (each loads the saved
        # preset of the same name, then goes to step 2); Info = the full first screen below.
        if not hasattr(self, "ui_mode"):
            um = self.remembered("wz_ui", None)
            if um not in ("simple", "info"):
                um = "info"
                for key, name in SIMPLE_KINDS:      # plain loop (no any(<generator>) in IronPython)
                    if self.simple_preset(key):
                        um = "simple"
                        break
            self.ui_mode = um
        self.bt_ui_simple = button(T(L, "sm_simple"), self.ui_simple_click)
        self.bt_ui_info = button(T(L, "sm_info"), self.ui_info_click)
        self.bt_ui_simple.Margin = Thickness(0)
        self.bt_ui_info.Margin = Thickness(0)
        outer.Children.Add(hrow(label(T(L, "sm_show"), colour="text2"), self.bt_ui_simple, self.bt_ui_info,
                                margin=Thickness(0, 0, 0, 8)))
        self.simple_panel = self.build_simple()
        outer.Children.Add(self.simple_panel)
        p = StackPanel()
        self.info_panel = p
        outer.Children.Add(p)
        mode = self.remembered("wz_mode", "one")
        self.mode = "multi" if mode == "multi" else "one"
        self.batch = bool(self.remembered("wz_batch", False))
        self.block_cards = {}

        def block(key, tkey, dkey, inner=None):
            sp = StackPanel()
            head = label(T(L, tkey), bold=True, size=15)
            sp.Children.Add(head)
            d = label(T(L, dkey), colour="text2", wrap=True)
            d.Margin = Thickness(0, 3, 0, 0)
            sp.Children.Add(d)
            if inner is not None:
                inner.Margin = Thickness(0, 8, 0, 0)
                sp.Children.Add(inner)
            frame = Button()
            frame.Content = sp
            frame.HorizontalContentAlignment = HorizontalAlignment.Stretch
            frame.Padding = Thickness(14, 10, 14, 10)
            frame.Margin = Thickness(0, 6, 0, 6)
            frame.Click += self.make_block_handler(key)
            self.block_cards[key] = frame
            return frame

        # block 1: single sheet, with the two ways to present it
        opts = StackPanel()
        self.mode_cards = {}
        for key, tkey, dkey in (("one", "wz_one", "wz_one_d"), ("multi", "wz_multi", "wz_multi_d")):
            sp = StackPanel()
            sp.Children.Add(label(T(L, tkey), bold=True, size=13))
            d = label(T(L, dkey), colour="text2", wrap=True)
            d.Margin = Thickness(0, 3, 0, 0)
            sp.Children.Add(d)
            opt = Button()
            opt.Content = sp
            opt.HorizontalContentAlignment = HorizontalAlignment.Left
            opt.Padding = Thickness(12, 8, 12, 8)
            opt.Margin = Thickness(0, 4, 0, 4)
            opt.Click += self.make_mode_handler(key)
            self.mode_cards[key] = opt
            opts.Children.Add(opt)
        p.Children.Add(block("single", "wz_single", "wz_single_d", opts))
        # block 2: many sheets at once -> the table window
        p.Children.Add(block("batch", "wz_batch", "wz_batch_d"))
        self.paint_mode()
        self.paint_ui()
        return outer

    # --- v2.5 Simple mode: one button per kind of sheet set
    def simple_preset(self, key):
        """Name of the saved preset for a Simple button (same name, any letter case), or None."""
        want = (dict(SIMPLE_KINDS).get(key) or u"").strip().lower()
        if not want or self.presets is None:
            return None
        try:
            names = self.presets.names()
        except Exception:
            return None
        for n in names:
            if (n or u"").strip().lower() == want:
                return n
        return None

    def build_simple(self):
        L = self.lang
        p = StackPanel()
        self.simple_states = {}

        def kind_button(key, title_key, desc_key, size):
            sp = StackPanel()
            sp.Children.Add(label(T(L, title_key), bold=True, size=size))
            d = label(T(L, desc_key), colour="text2", wrap=True)
            d.Margin = Thickness(0, 3, 0, 0)
            sp.Children.Add(d)
            st = label(u"", wrap=True)
            st.Margin = Thickness(0, 6, 0, 0)
            sp.Children.Add(st)
            self.simple_states[key] = st
            bt = Button()
            bt.Content = sp
            bt.HorizontalContentAlignment = HorizontalAlignment.Stretch
            bt.Padding = Thickness(14, 10, 14, 10)
            bt.Margin = Thickness(0, 6, 0, 6)
            bt.Background = C["white"]
            bt.BorderBrush = C["border"]
            bt.Click += self.make_simple_handler(key)
            return bt

        p.Children.Add(kind_button("apt", "sm_apt", "sm_apt_d", 15))
        # "Dàn trang thang": one card, its two kinds side by side
        core_p = StackPanel()
        core_p.Children.Add(label(T(L, "sm_core"), bold=True, size=15))
        cd = label(T(L, "sm_core_d"), colour="text2", wrap=True)
        cd.Margin = Thickness(0, 3, 0, 4)
        core_p.Children.Add(cd)
        two = Grid()
        for i in range(2):
            two.ColumnDefinitions.Add(ColumnDefinition())
        lift = kind_button("lift", "sm_lift", "sm_lift_d", 13)
        stair = kind_button("stair", "sm_stair", "sm_stair_d", 13)
        lift.Margin = Thickness(0, 4, 6, 0)
        stair.Margin = Thickness(6, 4, 0, 0)
        Grid.SetColumn(lift, 0)
        Grid.SetColumn(stair, 1)
        two.Children.Add(lift)
        two.Children.Add(stair)
        core_p.Children.Add(two)
        p.Children.Add(card(core_p))
        hint = label(T(L, "sm_hint"), colour="muted", wrap=True)
        hint.Margin = Thickness(0, 10, 0, 0)
        p.Children.Add(hint)
        self.paint_simple()
        return p

    def paint_simple(self):
        L = self.lang
        for key, name in SIMPLE_KINDS:
            st = self.simple_states.get(key)
            if st is None:
                continue
            found = self.simple_preset(key)
            st.Text = T(L, "sm_ready", found) if found else T(L, "sm_missing", name)
            st.Foreground = C["green"] if found else C["orange"]

    def make_simple_handler(self, key):
        def h(sender, args):
            self.simple_clicked(key)
        return h

    @safe
    def simple_clicked(self, key):
        L = self.lang
        name = self.simple_preset(key)
        if not name:
            # v2.6.1 (user 2026-10-31): no preset yet -> make it here from the current setup and go to
            # step 2; the user's choices are saved into it on the first Create (setup mode)
            name = dict(SIMPLE_KINDS).get(key) or key
            if self.presets is None:
                return
            self.presets.save(name, self.settings_now())
            self.remember = {"lang": L, "wz_ui": "simple", "wz_batch": False, "wz_setup_preset": name}
            self.reload_step = 2
            self.choice = "reload"
            self.Close()
            return
        if self.presets.apply(name):
            # the button script reopens the window with the preset, straight on step 2
            self.remember = {"lang": L, "wz_ui": "simple", "wz_batch": False}
            self.reload_step = 2
            self.choice = "reload"
            self.Close()
        else:
            self.status(T(L, "sm_missing", name), True)

    @safe
    def ui_simple_click(self, sender, args):
        self.ui_mode = "simple"
        self.paint_ui()

    @safe
    def ui_info_click(self, sender, args):
        self.ui_mode = "info"
        self.paint_ui()

    def paint_ui(self):
        if not getattr(self, "info_panel", None):
            return
        simple = self.ui_mode == "simple"
        seg_paint([(self.bt_ui_simple, simple), (self.bt_ui_info, not simple)])
        self.simple_panel.Visibility = Visibility.Visible if simple else Visibility.Collapsed
        self.info_panel.Visibility = Visibility.Collapsed if simple else Visibility.Visible
        if hasattr(self, "bt_next") and self.step == 1:
            # Simple: the kind buttons go on by themselves; Next only in Info
            self.bt_next.Visibility = Visibility.Collapsed if simple else Visibility.Visible

    def make_mode_handler(self, key):
        def h(sender, args):
            self.mode_clicked(key)
            args.Handled = True             # don't also click the block around it
        return h

    def make_block_handler(self, key):
        def h(sender, args):
            self.block_clicked(key)
        return h

    @safe
    def mode_clicked(self, key):
        self.mode = key
        self.batch = False
        self.paint_mode()

    @safe
    def block_clicked(self, key):
        self.batch = key == "batch"
        self.paint_mode()

    def paint_mode(self):
        for k, frame in self.block_cards.items():
            on = (k == "batch") == self.batch
            frame.BorderBrush = C["accent"] if on else C["border"]
            frame.BorderThickness = Thickness(2 if on else 1)
            frame.Background = C["white"]
        for k, opt in self.mode_cards.items():
            on = k == self.mode and not self.batch
            opt.BorderBrush = C["accent"] if on else C["border"]
            opt.BorderThickness = Thickness(2 if on else 1)
            opt.Background = C["accent_bg"] if on else C["white"]
            opt.Opacity = 0.55 if self.batch else 1.0
        if hasattr(self, "bt_next"):
            table = self.batch and self.step == 1
            self.bt_next.Content = T(self.lang, "wz_open_table" if table else "wz_next")
            self.bt_next.Width = 180 if table else 110

    def multi(self):
        return self.mode == "multi"

    # ------------------------------------------------------------------ step 2
    def build_step2(self):
        L = self.lang
        p = StackPanel()
        self.tb_filter = textbox(u"", 220)
        self.tb_filter.TextChanged += self.filter_changed
        p.Children.Add(hrow(label(T(L, "wz_filter"), colour="text2", width=70), self.tb_filter))
        self.cb_callout = combo([], 560)
        self.cb_callout.SelectionChanged += self.callout_changed
        p.Children.Add(hrow(label(T(L, "wz_callout"), colour="text2", width=70), self.cb_callout))
        # v2.6: run the Callout tool from here (kind from the Simple preset)
        self.bt_make_co = button(T(L, "wz2_make_co"), self.make_co_click)
        self.bt_make_co.ToolTip = T(L, "wz2_make_co_tip")
        p.Children.Add(hrow(label(u"", width=70), self.bt_make_co))
        self.shown_callouts = []
        self.fill_callouts()

        p.Children.Add(self.group_title(T(L, "wz2_views")))
        self.chips = WrapPanel()
        p.Children.Add(self.chips)
        # names / kinds / templates of the view rows: folded away
        g = Grid()
        for w in (200, 130, 330):
            cd = ColumnDefinition()
            cd.Width = GridLength(w)
            g.ColumnDefinitions.Add(cd)
        self.vrow_ui = []
        for i, (on, sfx, tpl, kind, vtype) in enumerate(self.saved_rows):
            tb = textbox(sfx, 185)
            cb_kind = combo([T(L, "type_plan"), T(L, "type_ceiling")], 120)
            cb_kind.SelectedIndex = 1 if kind == "ceiling" else 0
            cb_tpl = combo([], 320)
            ui = {"on": bool(on and sfx), "sfx": tb, "kind": cb_kind, "tpl": cb_tpl, "vtype": vtype, "tpl_keep": tpl}
            self.fill_tpl(ui, tpl)
            cb_kind.SelectionChanged += self.make_kind_handler(ui)
            tb.TextChanged += self.make_sfx_handler()
            g.RowDefinitions.Add(RowDefinition())
            for col, c in enumerate((tb, cb_kind, cb_tpl)):
                c.Margin = Thickness(0, 2, 0, 2)
                Grid.SetRow(c, i)
                Grid.SetColumn(c, col)
                g.Children.Add(c)
            self.vrow_ui.append(ui)
        self.fold_views = _Fold(self, T(L, "wz2_names_tpl"), T(L, "wz2_names_tpl_h"), g)
        p.Children.Add(self.fold_views.box)
        self.refresh_chips()

        self.levels_box = StackPanel()
        self.levels_box.Children.Add(self.group_title(T(L, "wz_levels")))
        # v2.11: quick ticks + one list of every level, lowest first (scrolls inside a fixed height)
        self._lv_bulk = False
        self.cb_lv_from = combo([], 130)
        self.cb_lv_to = combo([], 130)
        bt_rng = button(T(L, "wz_lv_range"), self.lv_range_click)
        bt_rng.ToolTip = T(L, "wz_lv_range_h")
        bt_h = button(T(L, "wz_lv_height"), self.lv_height_click)        # v2.12
        bt_h.ToolTip = T(L, "wz_lv_height_h")
        self.h_span = {}                    # v2.12: level id -> [first, last] of the run it stands for
        self.h_label = {}                   # v2.12: level id -> 'TẦNG 4-19'
        self.lb_lv_height = label(u"", colour="text2", wrap=True)
        self.levels_box.Children.Add(hrow(button(T(L, "wz_lv_all"), self.lv_all_click),
                                          button(T(L, "wz_lv_none"), self.lv_none_click),
                                          label(T(L, "wz_lv_from"), colour="text2"), self.cb_lv_from,
                                          label(T(L, "wz_lv_to"), colour="text2"), self.cb_lv_to, bt_rng))
        self.levels_box.Children.Add(hrow(bt_h, self.lb_lv_height))
        self.levels_main = StackPanel()
        sv_lv = ScrollViewer()
        sv_lv.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        sv_lv.MaxHeight = 360
        sv_lv.Content = self.levels_main
        self.levels_box.Children.Add(sv_lv)
        self.levels_more = StackPanel()     # kept (empty, hidden): the fold of v2.10 and before
        self.fold_levels = _Fold(self, T(L, "wz2_more_levels", 0), u"", self.levels_more)
        self.fold_levels.box.Visibility = Visibility.Collapsed
        # v2.4: split the ticked levels into sheets (auto by fit, n per sheet, or by hand)
        self.split_box = StackPanel()
        self.split_box.Children.Add(self.group_title(T(L, "wz4_split")))
        self.cb_split = combo(self.split_items(), 230)
        self.cb_split.SelectedIndex = self.split_index()
        self.cb_split.SelectionChanged += self.split_changed
        self.lb_split = label(u"", colour="text2")
        self.split_box.Children.Add(hrow(label(T(L, "wz4_per_sheet"), colour="text2", width=120),
                                         self.cb_split, self.lb_split))
        self.cut_panel = WrapPanel()
        self.cut_panel.Margin = Thickness(0, 4, 0, 2)
        self.split_box.Children.Add(self.cut_panel)
        hint = label(T(L, "wz4_cut_h"), colour="muted", wrap=True)
        self.split_box.Children.Add(hint)
        self.levels_box.Children.Add(self.split_box)
        p.Children.Add(self.levels_box)
        return p

    def group_title(self, text):
        t = label(text, bold=True)
        t.Margin = Thickness(0, 14, 0, 4)
        return t

    def make_kind_handler(self, ui):
        def h(sender, args):
            self.kind_changed(ui)
        return h

    def make_sfx_handler(self):
        def h(sender, args):
            self.sfx_changed()
        return h

    @safe
    def kind_changed(self, ui):
        self.fill_tpl(ui, None)
        self.refresh_live()

    @safe
    def sfx_changed(self):
        if self.ready:
            self.refresh_chips()

    def refresh_chips(self):
        """One chip per named view row; click = on / off."""
        self.chips.Children.Clear()
        for ui in self.vrow_ui:
            name = text_of(ui["sfx"])
            if not name:
                ui["on"] = False
                continue
            b = Button()
            on = ui["on"]
            b.Content = (u"✓ " if on else u"") + name
            b.Padding = Thickness(10, 3, 10, 3)
            b.Margin = Thickness(0, 2, 6, 2)
            b.BorderBrush = C["accent"] if on else C["border"]
            b.Background = C["accent_bg"] if on else C["white"]
            b.Foreground = C["accent"] if on else Brushes.Black
            b.Click += self.make_chip_handler(ui)
            self.chips.Children.Add(b)

    def make_chip_handler(self, ui):
        def h(sender, args):
            self.chip_clicked(ui)
        return h

    @safe
    def chip_clicked(self, ui):
        ui["on"] = not ui["on"]
        self.refresh_chips()
        self.refresh_live()

    def tpl_list(self, kind):
        """Templates of that kind; with the ISO switch on, that stage's templates first (the folder's
        own first of all), then the rest (a finishing sheet uses other folders' templates too)."""
        names = list(self.ceil_t if kind == "ceiling" else self.plan_t)
        if getattr(self, "iso_on", False) and self.iso_stage:
            st = nm.stage(self.iso_stage)
            tp = st[3] if st else u""
            own = [n for n in names if nm.template_matches(n, self.iso_stage, self.iso_folder)]
            stage_t = [n for n in names if tp and n.startswith(tp + u".") and n not in own]
            rest = [n for n in names if n not in own and n not in stage_t]
            names = own + stage_t + rest
        return names

    def fill_tpl(self, ui, keep):
        kind = "ceiling" if ui["kind"].SelectedIndex == 1 else "plan"
        if keep is None:
            i = ui["tpl"].SelectedIndex
            names_old = ui.get("tpl_names") or []
            keep = names_old[i - 1] if 1 <= i <= len(names_old) else u""
        names = self.tpl_list(kind)
        ui["tpl_names"] = names
        ui["tpl"].ItemsSource = [T(self.lang, "none_tpl")] + names
        ui["tpl"].SelectedIndex = 1 + names.index(keep) if (keep and keep in names) else 0

    def fill_callouts(self):
        f = text_of(self.tb_filter).lower()
        keep = self.base_callout_raw()
        self.shown_callouts = [v for v in self.callouts if not f or f in v.Name.lower()
                               or f in self.parent_names[v.Id.Value].lower()]
        labels = []
        for v in self.shown_callouts:
            lab = T(self.lang, "callout_on", v.Name, self.parent_names[v.Id.Value])
            done = self.done_for(v)
            if done:
                lab += T(self.lang, "done_mark", u", ".join(done))
            labels.append(lab)
        self.cb_callout.ItemsSource = labels
        idx = 0
        if keep is not None:
            for i, v in enumerate(self.shown_callouts):
                if v.Id == keep.Id:
                    idx = i
        self.cb_callout.SelectedIndex = idx if self.shown_callouts else -1

    def base_callout_raw(self):
        try:
            i = self.cb_callout.SelectedIndex
            return self.shown_callouts[i] if 0 <= i < len(self.shown_callouts) else None
        except Exception:
            return None

    def base_callout(self):
        """The lowest ticked level's own callout (several levels), else the picked callout."""
        co = self.base_callout_raw()
        if co is None or not self.multi():
            return co
        for lr in self.ticked_levels():
            i = lr["cb"].SelectedIndex
            src = lr["choices"][i] if 0 <= i < len(lr["choices"]) else None
            if src is not None and src[0] in ("own", "existing"):
                return src[1]
            break
        return co

    def base_level(self):
        co = self.base_callout()
        return co.GenLevel if co is not None else None

    @safe
    def filter_changed(self, sender, args):
        self.fill_callouts()

    def setup_preset(self):
        """v2.6.1: name of the preset being set up from a Simple card (saved again on the first Create),
        while it is still the preset in use; else None."""
        name = self.remembered("wz_setup_preset", u"") or u""
        if not name or self.presets is None:
            return None
        try:
            cur = self.presets.current() or u""
        except Exception:
            return None
        return name if cur.strip().lower() == name.strip().lower() else None

    def finish_setup(self):
        """Setup mode: the window's setup goes into the preset; the flag is cleared (self.remember)."""
        name = self.setup_preset()
        if name:
            try:
                self.presets.save(name, self.settings_now())
            except Exception:
                return
            self.remember = dict(self.remember or {})
            self.remember["wz_setup_preset"] = u""

    def preset_callout_kinds(self):
        """v2.6: the Callout window's kinds for the preset in use, when it is one of the Simple presets
        (Căn hộ -> apartments, Thang máy -> cores, Thang bộ -> stairs); None = the Callout tool's own."""
        if self.presets is None:
            return None
        try:
            cur = (self.presets.current() or u"").strip().lower()
        except Exception:
            return None
        if not cur:
            return None
        for key, _name in SIMPLE_KINDS:
            n = self.simple_preset(key)
            if n and n.strip().lower() == cur:
                return list(core.SIMPLE_CALLOUT_KINDS.get(key) or []) or None
        return None

    def reload_callouts(self, first_ids):
        """Callout list read again after the Callout tool ran; the new ones (first_ids) first."""
        first = set(first_ids)
        self.callouts = [v for v in core.list_callouts(self.doc)
                         if v.ViewType in (DB.ViewType.FloorPlan, DB.ViewType.CeilingPlan)]
        self.callouts.sort(key=lambda v: (0 if int(v.Id.Value) in first else 1, natural_key(v.Name)))
        for v in self.callouts:
            if v.Id.Value not in self.parent_names:
                pv = self.doc.GetElement(v.GetCalloutParentId())
                self.parent_names[v.Id.Value] = pv.Name if pv is not None else u"?"

    @safe
    def make_co_click(self, sender, args):
        L = self.lang
        if self.make_callouts is None:
            self.status(T(L, "wz2_no_co_tool"), True)
            return
        made = self.make_callouts(self, self.preset_callout_kinds()) or []
        if not made:
            self.status(T(L, "wz2_co_none"), True)
            return
        self.reload_callouts(made)
        if self.tb_filter.Text:
            self.tb_filter.Text = u""          # refills the list
        else:
            self.fill_callouts()
        if len(made) > 1:
            # several: each gets its own sheet in the Multi sheet window, with this window's setup
            self.pending_callouts = list(made)
            rem = dict(self.settings_now())
            rem.update({"lang": L, "wz_batch": True, "wz_ui": getattr(self, "ui_mode", "info")})
            self.remember = rem
            self.finish_setup()
            self.choice = "batch"
            self.Close()
            return
        ids = [int(v.Id.Value) for v in self.shown_callouts]
        if int(made[0]) in ids:
            self.cb_callout.SelectedIndex = ids.index(int(made[0]))
            self.status(T(L, "wz2_co_one", self.shown_callouts[ids.index(int(made[0]))].Name))
        else:
            v = self.doc.GetElement(core.eid(made[0])) if hasattr(core, "eid") else None
            self.status(T(L, "wz2_co_hidden", v.Name if v is not None else made[0]), True)

    def done_for(self, v):
        """Sheet numbers that already hold this callout's views (v2.3), cached."""
        if getattr(self, "vrow_ui", None):
            sfx = tuple(text_of(ui["sfx"]) for ui in self.vrow_ui)
        else:
            sfx = tuple(r[1] for r in self.saved_rows)
        key = (v.Id.Value, sfx)
        if key not in self.done_cache:
            self.done_cache[key] = core.done_sheets(self.placed, v.Name, sfx)
        return self.done_cache[key]

    @safe
    def callout_changed(self, sender, args):
        if self.ready and self.step == 2:
            self.show_mode_parts()
            self.refresh_live()
            co = self.base_callout_raw()
            done = self.done_for(co) if co is not None else []
            self.status(T(self.lang, "done_warn", co.Name, u", ".join(done)) if done else u"")

    def show_mode_parts(self):
        self.levels_box.Visibility = Visibility.Visible if self.multi() else Visibility.Collapsed
        if self.multi():
            co = self.base_callout_raw()
            if co is not None and self.levels_for != co.Id.Value:
                self.build_levels(co)
            self.refresh_split()
        if not self.shown_callouts:
            self.status(T(self.lang, "wz_callout_none"), True)

    def build_levels(self, co):
        """One line per level: tick + the callout that level uses. Likely levels in the main list
        (own level, levels with a callout named like this one, levels ticked last time); the rest
        folded under 'N more levels'."""
        L, doc = self.lang, self.doc
        self.levels_main.Children.Clear()
        self.levels_more.Children.Clear()
        self.level_rows = []
        self.levels_for = co.Id.Value
        own = co.GenLevel.Id.Value if co.GenLevel is not None else None
        last = set(self.remembered("wz_levels", None) or [])
        by_level = {}
        for v in self.callouts:
            if v.ViewType == co.ViewType and v.GenLevel is not None and v.Id != co.Id:
                by_level.setdefault(v.GenLevel.Id.Value, []).append(v)
        loc_end = u" - %s" % core.DEFAULTS["location_suffix"]
        n_more = 0
        for lv in self.levels:
            ck = CheckBox()
            ck.Content = lv.Name
            ck.Width = 170
            ck.VerticalAlignment = VerticalAlignment.Center
            ck.Checked += self.make_level_handler()
            ck.Unchecked += self.make_level_handler()
            choices = []
            want = core.callout_name_for_level(co, lv)
            named = False
            if lv.Id.Value == own:
                choices.append(("own", co))
            else:
                ex = sorted(by_level.get(lv.Id.Value, []), key=lambda v: (v.Name != want, natural_key(v.Name)))
                for v in ex:
                    choices.append(("existing", v))
                    if v.Name == want:
                        named = True
                plans = self.plans_by_level.get(lv.Id.Value) or []
                usable = [pl for pl in plans if not pl.Name.endswith(loc_end)] or plans
                best = core.default_host_plan(doc, co, usable) if usable else None
                plans = ([pl for pl in plans if not pl.Name.endswith(loc_end)] +
                         [pl for pl in plans if pl.Name.endswith(loc_end)])
                ordered = ([best] if best is not None else []) + [pl for pl in plans if best is None or pl.Id != best.Id]
                for pl in ordered:
                    choices.append(("copy", pl))
                choices.append(("newplan", lv))    # v2.7: a new callout on a plan made by the tool
            labels = []
            for kind, el in choices:
                if kind == "own":
                    lab_ = T(L, "wz_own")
                elif kind == "existing":
                    lab_ = T(L, "wz_existing", el.Name)
                elif kind == "newplan":
                    lab_ = T(L, "wz_newplan")
                else:
                    lab_ = T(L, "wz_newcopy", el.Name)
                if kind in ("own", "existing") and self.done_for(el):
                    lab_ += T(L, "done_mark", u", ".join(self.done_for(el)))     # v2.4: already on a sheet
                labels.append(lab_)
            cb = combo(labels or [T(L, "wz_no_plan")], 460)
            cb.SelectionChanged += self.make_level_handler()
            if not choices:
                cb.IsEnabled = False
                ck.IsEnabled = False
                ck.Foreground = C["muted"]
            else:
                pick = 0
                for i, (kind, el) in enumerate(choices):
                    if kind == "existing" and el.Name == want:
                        pick = i
                        break
                else:
                    pick = self.default_level_pick(choices)
                cb.SelectedIndex = pick
            row = hrow(ck, cb)
            # v2.11: every level in one list, in height order; last time's levels only pre-ticked
            self._lv_bulk = True
            try:
                if lv.Id.Value == own:
                    ck.IsChecked = True
                    ck.IsEnabled = False
                elif choices and lv.Name in last:
                    pk, pel = choices[cb.SelectedIndex] if 0 <= cb.SelectedIndex < len(choices) else (None, None)
                    done_pick = pk in ("own", "existing") and bool(self.done_for(pel))
                    ck.IsChecked = not done_pick     # v2.4: done levels start unticked
            finally:
                self._lv_bulk = False
            self.levels_main.Children.Add(row)
            self.level_rows.append({"level": lv, "ck": ck, "cb": cb, "choices": choices})
        names = [lr["level"].Name for lr in self.level_rows]
        self.cb_lv_from.ItemsSource = names
        self.cb_lv_to.ItemsSource = names
        if names:
            self.cb_lv_from.SelectedIndex = 0
            self.cb_lv_to.SelectedIndex = len(names) - 1
        self.fold_levels.title = T(L, "wz2_more_levels", n_more)
        self.fold_levels.show()
        self.fold_levels.box.Visibility = Visibility.Collapsed

    def lv_set(self, want):
        """v2.11: tick exactly the level rows for which want(index, row) is True (own level stays);
        one refresh at the end."""
        self._lv_bulk = True
        try:
            for i, lr in enumerate(self.level_rows):
                if lr["ck"].IsEnabled:
                    lr["ck"].IsChecked = bool(want(i, lr))
        finally:
            self._lv_bulk = False
        self.level_changed()

    def lv_height_clear(self):
        self.h_span, self.h_label = {}, {}
        self.lb_lv_height.Text = u""

    @safe
    def lv_all_click(self, sender, args):
        self.lv_height_clear()
        self.lv_set(lambda i, lr: True)

    @safe
    def lv_none_click(self, sender, args):
        self.lv_height_clear()
        self.lv_set(lambda i, lr: False)

    @safe
    def lv_height_click(self, sender, args):
        """v2.12: tick one level per run of equal storey heights (below and above)."""
        co = self.base_callout_raw()
        own = co.GenLevel if co is not None else None
        why_txt = u""
        why, secs = {}, None
        try:
            if co is None:
                raise ValueError(u"no callout")
            # 2026-11-16: runs also cut where the layout in the callout area changes (read-only)
            plan, why, secs = core.layout_plan(self.doc, co, self.levels, own)
            parts_w = []
            for lv in self.levels:
                if lv.Id.Value in why:
                    parts_w.append(u"%s (%s)" % (lv.Name, why[lv.Id.Value]))
            if parts_w:
                why_txt = T(self.lang, "wz_lv_layout_why", u"; ".join(parts_w), secs)
        except Exception:
            import traceback
            LAST_ERROR.append(traceback.format_exc())
            plan = core.height_plan(self.levels, own)
            why, secs = {}, None
        self.lv_height_clear()
        want = set()
        parts = []
        for rep, span, lab in plan:
            want.add(rep.Id.Value)
            if span:
                self.h_span[rep.Id.Value] = span
                self.h_label[rep.Id.Value] = lab
                parts.append(lab)
        self.lv_set(lambda i, lr: lr["level"].Id.Value in want)
        try:                                    # 2026-11-17 (user): one summary of the suggested levels
            head = core.suggest_text(plan, why, secs, len(self.levels), self.lang)
        except Exception:
            head = T(self.lang, "wz_lv_height_info", len(plan), len(self.levels), u", ".join(parts) if parts else u"-")
        self.lb_lv_height.Text = head + (u"\n" + why_txt if why_txt else u"")

    def level_labels_job(self):
        """v2.12: {'<level id>': 'TẦNG 4-19'} for core.run (new callouts of a typical run)."""
        return dict((u"%d" % int(k), v) for k, v in (getattr(self, "h_label", None) or {}).items())

    @safe
    def lv_range_click(self, sender, args):
        a, b = self.cb_lv_from.SelectedIndex, self.cb_lv_to.SelectedIndex
        if a < 0 or b < 0:
            return
        lo, hi = min(a, b), max(a, b)
        self.lv_height_clear()
        self.lv_set(lambda i, lr: lo <= i <= hi)

    def host_choice(self, which):
        """v2.7: 'existing' | 'new' for "floor" / "ceiling" (step 3 More fold, else remembered)."""
        cb = getattr(self, "cb_host_" + which, None)
        if cb is not None and cb.SelectedIndex in (0, 1):
            return "new" if cb.SelectedIndex == 1 else "existing"
        v = self.remembered("host_" + which, "existing")
        return "new" if v == "new" else "existing"

    def default_level_pick(self, choices):
        """Index of the default choice of a level row without a callout of the wanted name: the tool's
        new plan when "new" is chosen (or no plan exists), else the first existing plan (v2.7)."""
        first_copy = first_new = None
        for i, (kind, el) in enumerate(choices):
            if kind == "copy" and first_copy is None:
                first_copy = i
            if kind == "newplan" and first_new is None:
                first_new = i
        if self.host_choice("floor") == "new" and first_new is not None:
            return first_new
        if first_copy is not None:
            return first_copy
        return first_new if first_new is not None else 0

    @safe
    def host_changed(self, sender, args):
        """Floor host switched: level rows that copy the callout follow it."""
        if not self.ready:
            return
        for lr in self.level_rows:
            kinds = [k for k, _e in lr["choices"]]
            i = lr["cb"].SelectedIndex
            if 0 <= i < len(kinds) and kinds[i] in ("copy", "newplan"):
                lr["cb"].SelectedIndex = self.default_level_pick(lr["choices"])
        self.refresh_live()

    def make_level_handler(self):
        def h(sender, args):
            self.level_changed()
        return h

    @safe
    def level_changed(self):
        if getattr(self, "_lv_bulk", False):      # v2.11: quick ticks refresh once at the end
            return
        if self.ready:
            self.page = 0
            self.refresh_split()
            self.refresh_live()

    def ticked_levels(self):
        return [lr for lr in self.level_rows if lr["ck"].IsChecked]

    def recipe(self):
        out = []
        for ui in self.vrow_ui:
            name = text_of(ui["sfx"])
            if not (ui["on"] and name):
                continue
            kind = "ceiling" if ui["kind"].SelectedIndex == 1 else "plan"
            i = ui["tpl"].SelectedIndex
            names = ui.get("tpl_names") or []
            tpl = names[i - 1] if 1 <= i <= len(names) else u""
            out.append([name, tpl, kind, ui["vtype"]])
        return out

    def check_step2(self):
        L = self.lang
        if self.base_callout_raw() is None:
            return T(L, "wz_v_callout")
        rec = self.recipe()
        names = [r[0] for r in rec]
        if not rec or len(set(names)) != len(names):
            return T(L, "wz_v_views")
        if self.multi():
            co = self.base_callout_raw()
            if self.levels_for != co.Id.Value:
                self.build_levels(co)
            t = self.ticked_levels()
            if len(t) < 2:
                return T(L, "wz_v_levels")
            for lr in t:
                if not lr["choices"] or lr["cb"].SelectedIndex < 0:
                    return T(L, "wz_v_level_src", lr["level"].Name)
        return None

    def level_runs_of(self, levels):
        """v2.4: `levels` (level rows, low to high) cut into runs of levels next to each other in
        the step-2 list: [[level row, ...], ...]. One continuous section is made per run."""
        pos = {}
        for i, lr in enumerate(self.level_rows):
            pos[lr["level"].Id.Value] = i
        runs, last = [], None
        for lr in levels:
            p = pos.get(lr["level"].Id.Value)
            if runs and p is not None and last is not None and p == last + 1:
                runs[-1].append(lr)
            else:
                runs.append([lr])
            last = p
        return runs

    def job_runs(self, levels):
        """Runs as indexes into the job's level list (only levels that go into the job)."""
        idx, k = {}, 0
        for lr in levels:
            i = lr["cb"].SelectedIndex
            if 0 <= i < len(lr["choices"]):
                idx[lr["level"].Id.Value] = k
                k += 1
        out = []
        for run in self.level_runs_of(levels):
            r = [idx[lr["level"].Id.Value] for lr in run if lr["level"].Id.Value in idx]
            if r:
                out.append(r)
        return out

    def levels_job(self, levels=None):
        """[level entry for core.run], number of new callouts: for `levels` (level rows), default all
        ticked levels (v2.4: one sheet's group)."""
        out, n_new = [], 0
        co = self.base_callout_raw()
        if co is None or self.levels_for != co.Id.Value:
            return out, n_new           # the level list belongs to another callout (or none is picked)
        for lr in (self.ticked_levels() if levels is None else levels):
            i = lr["cb"].SelectedIndex
            if not (0 <= i < len(lr["choices"])):
                continue
            kind, el = lr["choices"][i]
            if kind == "copy":
                out.append({"copy_from_id": int(co.Id.Value), "host_plan_id": int(el.Id.Value)})
                n_new += 1
            elif kind == "newplan":             # v2.7: the host plan is made by core.run
                out.append({"copy_from_id": int(co.Id.Value), "host_plan_id": 0, "level_id": int(el.Id.Value)})
                n_new += 1
            else:
                out.append({"callout_id": int(el.Id.Value)})
        return out, n_new

    # ------------------------------------------------------------------ step 3
    def build_step3(self):
        L, rem = self.lang, self.remembered
        p = StackPanel()
        W = 140

        # --- new sheet / existing sheet (v2.1)
        self.sheet_mode = rem("wz_sheet_mode", "new")
        if self.sheet_mode not in ("new", "existing"):
            self.sheet_mode = "new"
        self.bt_new = button(T(L, "wz3_new"), self.sheet_new_click)
        self.bt_exist = button(T(L, "wz3_existing"), self.sheet_exist_click)
        self.bt_new.Margin = Thickness(0)
        self.bt_exist.Margin = Thickness(0)
        p.Children.Add(hrow(label(T(L, "wz3_sheet"), bold=True, width=W), self.bt_new, self.bt_exist))
        self.ex_body = StackPanel()
        self.sheet_labels = [u"%s  %s" % (s.SheetNumber, s.Name) for s in self.sheets]
        self.sheet_order = list(range(len(self.sheets)))
        self.cb_sheet = combo([], 460, editable=True)
        self.cb_sheet.SelectionChanged += self.sheet_picked
        self.ex_body.Children.Add(hrow(label(T(L, "wz3_pick"), colour="text2", width=W), self.cb_sheet))
        self.lb_on_sheet = label(u"", colour="text2", wrap=True)
        self.lb_on_sheet.Margin = Thickness(W, 0, 0, 4)
        self.ex_body.Children.Add(self.lb_on_sheet)
        p.Children.Add(self.ex_body)
        self.last_sheet_id = rem("wz_sheet_id", 0)

        # --- Follow ISO settings
        iso = StackPanel()
        self.iso_on = bool(rem("wz_iso", False))
        self.iso_stage = rem("wz_stage", u"ACD") or u"ACD"
        if not nm.stage_usable(self.iso_stage):
            self.iso_stage = u"ACD"
        self.iso_folder = rem("wz_folder", u"") or u""
        self.bt_iso = Button()
        self.bt_iso.Padding = Thickness(10, 3, 10, 3)
        self.bt_iso.HorizontalAlignment = HorizontalAlignment.Left
        self.bt_iso.Click += self.iso_toggle
        iso.Children.Add(hrow(label(T(L, "wz2_iso"), bold=True), self.bt_iso,
                              label(T(L, "wz2_iso_h"), colour="text2")))
        self.iso_body = StackPanel()
        self.stage_bar = StackPanel()
        self.stage_bar.Orientation = Orientation.Horizontal
        self.stage_buttons = {}
        for pref, sname, gd, tp in nm.STAGES:
            b = Button()
            b.Content = pref
            b.Padding = Thickness(9, 2, 9, 2)
            b.Margin = Thickness(0, 0, 4, 0)
            b.ToolTip = sname if nm.stage_usable(pref) else u"%s  [Chờ bổ sung]" % sname
            b.IsEnabled = nm.stage_usable(pref)
            b.Click += self.make_stage_handler(pref)
            self.stage_buttons[pref] = b
            self.stage_bar.Children.Add(b)
        self.iso_body.Children.Add(hrow(label(T(L, "wz2_stage"), colour="text2", width=W), self.stage_bar))
        self.cb_folder = combo([], 330)
        self.cb_folder.SelectionChanged += self.folder_changed
        self.lb_suggest = label(u"", colour="text2")
        self.iso_body.Children.Add(hrow(label(T(L, "wz2_folder"), colour="text2", width=W), self.cb_folder,
                                        self.lb_suggest))
        self.lb_iso_vals = label(u"", colour="text2", wrap=True)
        self.lb_iso_vals.Margin = Thickness(W, 2, 0, 2)
        self.iso_body.Children.Add(self.lb_iso_vals)
        iso.Children.Add(self.iso_body)
        self.iso_card = card(iso)
        p.Children.Add(self.iso_card)

        # --- main sheet fields
        self.tb_number = textbox(u"", 160)
        self.tb_number.TextChanged += self.live_text_changed
        self.row_number = hrow(label(T(L, "wz_number"), colour="text2", width=W), self.tb_number)
        p.Children.Add(self.row_number)
        self.tb_name = textbox(u"", 520)
        self.tb_name.TextChanged += self.live_text_changed
        self.row_name = hrow(label(T(L, "wz_name"), colour="text2", width=W), self.tb_name)
        p.Children.Add(self.row_name)
        # v2.9: sheet names by pattern (plan type + middle text + code + levels), numbers left free
        self.ck_nm = CheckBox()
        self.ck_nm.Content = T(L, "nm_on")
        self.ck_nm.ToolTip = T(L, "nm_on_wz_h")
        self.ck_nm.VerticalAlignment = VerticalAlignment.Center
        self.ck_nm.IsChecked = bool(rem("nm_on", False))
        self.ck_nm.Click += self.nm_changed
        self.tb_nm_mid = textbox(u"%s" % rem("nm_mid", core.NAME_MID_DEFAULT), 140)
        self.tb_nm_type = textbox(u"%s" % (rem("nm_type", u"") or u""), 120)    # v2.13
        self.tb_nm_type.ToolTip = T(L, "nm_type_h")
        self.tb_nm_code = textbox(u"", 70)
        self.tb_nm_code.ToolTip = T(L, "nm_code_h")
        self.nm_code_auto = True
        self.tb_nm_gap = textbox(u"%s" % rem("nm_gap", 0), 40)
        self.tb_nm_gap.ToolTip = T(L, "nm_gap_h")
        self._nm_busy = False
        for tb in (self.tb_nm_mid, self.tb_nm_code, self.tb_nm_gap, self.tb_nm_type):
            tb.TextChanged += self.nm_changed
        self.row_nm = hrow(label(u"", width=W), self.ck_nm, label(T(L, "nm_type"), colour="text2"), self.tb_nm_type,
                           label(T(L, "nm_mid"), colour="text2"), self.tb_nm_mid,
                           label(T(L, "nm_code"), colour="text2"), self.tb_nm_code,
                           label(T(L, "nm_gap"), colour="text2"), self.tb_nm_gap)
        p.Children.Add(self.row_nm)
        self.lb_from_sheet = label(T(L, "wz3_from_sheet"), colour="muted", wrap=True)
        self.lb_from_sheet.Margin = Thickness(W, 2, 0, 4)
        p.Children.Add(self.lb_from_sheet)
        # v2.4: the sheets this run makes (several levels split into sheets / a sections sheet)
        self.lb_sheets = label(u"", colour="text2", wrap=True)
        self.lb_sheets.Margin = Thickness(W, 2, 0, 6)
        p.Children.Add(self.lb_sheets)
        labels = [lab for lab, _ in self.titleblocks]
        self.cb_tb = combo(labels, 330)
        last_tb = rem("titleblock", u"")
        if last_tb in labels:
            self.cb_tb.SelectedIndex = labels.index(last_tb)
        else:
            for i, lab in enumerate(labels):
                if core.DEFAULTS["titleblock"] in lab:
                    self.cb_tb.SelectedIndex = i
                    break
        self.cb_tb.SelectionChanged += self.tb_changed
        self.tb_scale = textbox(u"%s" % rem("scale", core.DEFAULTS["scale"]), 55)
        self.tb_scale.TextChanged += self.live_text_changed
        p.Children.Add(hrow(label(T(L, "wz2_tb_scale"), colour="text2", width=W), self.cb_tb,
                            label(u"1 :"), self.tb_scale))
        self.lb_area = label(u"", colour="text2")
        self.lb_area.Margin = Thickness(W, 0, 0, 4)
        p.Children.Add(self.lb_area)

        # --- sections / elevations, edited in place
        ex = StackPanel()
        self.ck_extra = CheckBox()
        self.ck_extra.Content = label(T(L, "wz2_extra"), bold=True)
        self.ck_extra.VerticalAlignment = VerticalAlignment.Center
        self.ck_extra.Checked += self.extra_ticked
        self.ck_extra.Unchecked += self.extra_ticked
        self.bt_draw = button(T(L, "wz_draw"), self.draw_click)
        self.bt_draw.Margin = Thickness(14, 0, 0, 0)
        ex.Children.Add(hrow(self.ck_extra, self.bt_draw))
        # v2.4 (several levels): sections next to each level's plans, or on their own sheet
        self.bt_place_next = button(T(L, "wz4_next"), self.place_next_click)
        self.bt_place_sheet = button(T(L, "wz4_own_sheet"), self.place_sheet_click)
        self.bt_place_next.Margin = Thickness(0)
        self.bt_place_sheet.Margin = Thickness(0)
        self.place_row = hrow(label(T(L, "wz4_place"), colour="text2", width=W - 22),
                              self.bt_place_next, self.bt_place_sheet, margin=Thickness(22, 6, 0, 0))
        ex.Children.Add(self.place_row)
        self.extra_grid = StackPanel()
        self.extra_grid.Margin = Thickness(22, 4, 0, 0)
        ex.Children.Add(self.extra_grid)
        self.lb_extra_hint = label(u"", colour="text2", wrap=True)
        self.lb_extra_hint.Margin = Thickness(22, 4, 0, 0)
        ex.Children.Add(self.lb_extra_hint)
        self.extra_card = card(ex)
        p.Children.Add(self.extra_card)

        # --- side column (folded)
        side = StackPanel()
        self.ck_loc = CheckBox()
        self.ck_loc.Content = T(L, "loc_on")
        self.ck_loc.IsChecked = bool(rem("loc_on", False))
        self.ck_loc.Width = W
        self.ck_loc.Checked += self.live_changed
        self.ck_loc.Unchecked += self.live_changed
        self.cb_loc_tpl = combo([T(L, "none_loc_tpl")] + self.plan_t, 330)
        last = rem("loc_tpl", u"")
        if last in self.plan_t:
            self.cb_loc_tpl.SelectedIndex = 1 + self.plan_t.index(last)
        side.Children.Add(hrow(self.ck_loc, label(T(L, "loc_tpl")), self.cb_loc_tpl))
        # location: floor plan copy or keyplan legend (v2.1)
        self.loc_kind = rem("wz_loc_kind", "plan")
        if self.loc_kind not in ("plan", "keyplan"):
            self.loc_kind = "plan"
        self.bt_loc_plan = button(T(L, "wz3_loc_plan"), self.loc_plan_click)
        self.bt_loc_kp = button(T(L, "wz3_loc_kp"), self.loc_kp_click)
        self.bt_loc_plan.Margin = Thickness(0)
        self.bt_loc_kp.Margin = Thickness(0)
        side.Children.Add(hrow(label(u"", width=W), self.bt_loc_plan, self.bt_loc_kp))
        self.kp_body = StackPanel()
        self.cb_kp = combo([], 330)
        self.cb_kp.SelectionChanged += self.kp_changed
        self.bt_make_kp = button(T(L, "wz3_make_kp"), self.make_kp_click)
        self.kp_body.Children.Add(hrow(label(T(L, "wz3_keyplan"), colour="text2", width=W), self.cb_kp,
                                       self.bt_make_kp))
        self.lb_kp_state = label(u"", colour="orange", wrap=True)
        self.lb_kp_state.Margin = Thickness(W, 0, 0, 2)
        self.kp_body.Children.Add(self.lb_kp_state)
        self.mark_user = None               # None = automatic (fill for apartments, else outline)
        self.bt_m_fill = button(T(L, "wz3_m_fill"), self.make_mark_handler("fill"))
        self.bt_m_line = button(T(L, "wz3_m_line"), self.make_mark_handler("line"))
        self.bt_m_none = button(T(L, "wz3_m_none"), self.make_mark_handler("none"))
        for b in (self.bt_m_fill, self.bt_m_line, self.bt_m_none):
            b.Margin = Thickness(0)
        self.kp_body.Children.Add(hrow(label(T(L, "wz3_mark"), colour="text2", width=W),
                                       self.bt_m_fill, self.bt_m_line, self.bt_m_none))
        self.mark_shape = rem("wz_mark_shape", "outline")
        if self.mark_shape not in ("outline", "rect"):
            self.mark_shape = "outline"
        self.bt_s_out = button(T(L, "wz3_s_out"), self.make_shape_handler("outline"))
        self.bt_s_rect = button(T(L, "wz3_s_rect"), self.make_shape_handler("rect"))
        self.bt_s_out.Margin = Thickness(0)
        self.bt_s_rect.Margin = Thickness(0)
        self.ck_mark_label = CheckBox()
        self.ck_mark_label.Content = T(L, "wz3_label")
        self.ck_mark_label.IsChecked = bool(rem("wz_mark_label", True))
        self.ck_mark_label.Margin = Thickness(14, 0, 0, 0)
        self.ck_mark_label.VerticalAlignment = VerticalAlignment.Center
        self.kp_body.Children.Add(hrow(label(T(L, "wz3_shape"), colour="text2", width=W),
                                       self.bt_s_out, self.bt_s_rect, self.ck_mark_label))
        side.Children.Add(self.kp_body)
        self.lb_side_why = label(u"", colour="orange", wrap=True)
        side.Children.Add(self.lb_side_why)
        self.cb_legend = combo([T(L, "none_item")] + self.legends, 330)
        last_lg = rem("legend", u"")
        if last_lg in self.legends:
            self.cb_legend.SelectedIndex = 1 + self.legends.index(last_lg)
        self.cb_legend.SelectionChanged += self.live_changed
        side.Children.Add(hrow(label(T(L, "legend"), colour="text2", width=W), self.cb_legend))
        self.cb_sched = combo([T(L, "none_item")] + self.schedules, 330)
        last_sc = rem("schedule", u"")
        if last_sc in self.schedules:
            self.cb_sched.SelectedIndex = 1 + self.schedules.index(last_sc)
        self.cb_sched.SelectionChanged += self.live_changed
        side.Children.Add(hrow(label(T(L, "schedule"), colour="text2", width=W), self.cb_sched))
        why = []
        if rem("loc_on", False):
            why.append(T(L, "loc_on"))
        if last_lg in self.legends:
            why.append(T(L, "legend").rstrip(u":"))
        if last_sc in self.schedules:
            why.append(T(L, "schedule").rstrip(u":"))
        self.fold_side = _Fold(self, T(L, "wz2_side"), T(L, "wz2_side_h"), side,
                               T(L, "wz2_open_why", u", ".join(why)) if why else u"")
        p.Children.Add(self.fold_side.box)

        # --- more (folded)
        more = StackPanel()
        self.cb_vp = combo([T(L, "vp_default")] + self.vp_types, 300)
        last_vp = rem("viewport_type", core.DEFAULTS["viewport_type"])
        if last_vp in self.vp_types:
            self.cb_vp.SelectedIndex = 1 + self.vp_types.index(last_vp)
        more.Children.Add(hrow(label(T(L, "vp_type"), colour="text2", width=W), self.cb_vp))
        # 2026-11-11 annotation margin (mm on paper, empty = off as before); kept with a preset
        last_m = core.margin_value(rem("annot_margin_mm", None))
        self.tb_margin = textbox(u"%g" % last_m if last_m is not None else u"", 60)
        self.tb_margin.ToolTip = T(L, "margin_tip", core.MEASURED_MARGIN_MM)
        self.tb_margin.TextChanged += self.live_text_changed
        bt_m = button(T(L, "margin_use", core.MEASURED_MARGIN_MM), self.margin_use_click, link=True)
        bt_m.ToolTip = T(L, "margin_tip", core.MEASURED_MARGIN_MM)
        more.Children.Add(hrow(label(T(L, "margin_label"), colour="text2", width=W), self.tb_margin, bt_m))
        # 2026-11-11 (user): same scale for every plan - copy a scale-locking template (off = warn only)
        self.ck_tplcopy = CheckBox()
        self.ck_tplcopy.Content = T(L, "tplcopy_label")
        self.ck_tplcopy.ToolTip = T(L, "tplcopy_tip")
        self.ck_tplcopy.IsChecked = bool(rem("tpl_scale_copy", False))
        self.ck_tplcopy.Margin = Thickness(W, 2, 0, 6)
        more.Children.Add(self.ck_tplcopy)
        # 2026-11-17 (user): grids cut just past each plan's border (that view only)
        self.ck_trim = CheckBox()
        self.ck_trim.Content = T(L, "trim_grids")
        self.ck_trim.ToolTip = T(L, "trim_grids_h")
        self.ck_trim.IsChecked = bool(rem("trim_grids", False))
        self.ck_trim.Margin = Thickness(W, 0, 0, 6)
        more.Children.Add(self.ck_trim)
        self.cb_crop = combo([T(L, "no_change"), T(L, "solid")] + self.patterns, 300)
        last_pat = rem("crop_pattern", u"")
        if last_pat == core.SOLID:
            self.cb_crop.SelectedIndex = 1
        elif last_pat in self.patterns:
            self.cb_crop.SelectedIndex = 2 + self.patterns.index(last_pat)
        more.Children.Add(hrow(label(T(L, "crop_border"), colour="text2", width=W), self.cb_crop))
        self.cb_gd = combo(self.param_vals.get(P_GD) or [], 300, editable=True)
        self.cb_gd.Text = rem("val_gd", u"") or u""
        more.Children.Add(hrow(label(P_GD, colour="text2", width=W), self.cb_gd))
        self.cb_tm = combo(self.param_vals.get(P_TM) or [], 300, editable=True)
        self.cb_tm.Text = rem("val_tm", u"") or u""
        more.Children.Add(hrow(label(P_TM, colour="text2", width=W), self.cb_tm))
        self.tb_stt = textbox(u"", 80)
        more.Children.Add(hrow(label(P_STT, colour="text2", width=W), self.tb_stt))
        # v2.7: host plans for new callouts (floor: other levels; ceiling: ceiling views)
        host_items = [T(L, "host_existing"), T(L, "host_new")]
        self.cb_host_floor = combo(host_items, 300)
        self.cb_host_floor.SelectedIndex = 1 if rem("host_floor", "existing") == "new" else 0
        self.cb_host_floor.ToolTip = T(L, "host_tip")
        self.cb_host_floor.SelectionChanged += self.host_changed
        more.Children.Add(hrow(label(T(L, "host_floor"), colour="text2", width=W), self.cb_host_floor))
        self.cb_host_ceiling = combo(host_items, 300)
        self.cb_host_ceiling.SelectedIndex = 1 if rem("host_ceiling", "existing") == "new" else 0
        self.cb_host_ceiling.ToolTip = T(L, "host_tip")
        more.Children.Add(hrow(label(T(L, "host_ceiling"), colour="text2", width=W), self.cb_host_ceiling))
        # keyplan mark fill / outline, from the model's own lists (v2.1)
        self.cb_mfill = combo(self.fill_types, 300)
        last_mf = rem("wz_mark_fill", u"")
        if last_mf in self.fill_types:
            self.cb_mfill.SelectedIndex = self.fill_types.index(last_mf)
        more.Children.Add(hrow(label(T(L, "wz3_mark_fill"), colour="text2", width=W), self.cb_mfill))
        self.cb_mline = combo(self.line_styles, 300)
        last_ml = rem("wz_mark_line", u"")
        if last_ml in self.line_styles:
            self.cb_mline.SelectedIndex = self.line_styles.index(last_ml)
        more.Children.Add(hrow(label(T(L, "wz3_mark_line"), colour="text2", width=W), self.cb_mline))
        why = []
        if (last_mf and self.fill_types and last_mf != self.fill_types[0]) or \
                (last_ml and self.line_styles and last_ml != self.line_styles[0]):
            why.append(T(L, "wz3_mark"))
        if last_pat:
            why.append(T(L, "crop_border").rstrip(u":"))
        if rem("host_floor", "existing") == "new" or rem("host_ceiling", "existing") == "new":
            why.append(T(L, "host_words"))
        if last_vp and last_vp != core.DEFAULTS["viewport_type"]:
            why.append(T(L, "vp_type").rstrip(u":"))
        if not self.iso_on and (rem("val_gd", u"") or rem("val_tm", u"")):
            why.append(u"Lọc GĐ / TM")
        self.fold_more = _Fold(self, T(L, "wz2_more"), T(L, "wz2_more_h"), more,
                               T(L, "wz2_open_why", u", ".join(why)) if why else u"")
        p.Children.Add(self.fold_more.box)

        self.area = None
        self.tb_changed(None, None)
        self.paint_iso()
        self.fill_keyplans(None)
        self.fill_sheets()
        if self.sheet_mode == "existing":
            self.sheet_picked(None, None)
        self.paint_sheet()
        self.paint_side()
        return p

    # --- v2.9 sheet names by pattern
    def nm_on(self):
        try:
            return bool(self.ck_nm.IsChecked)
        except Exception:
            return False

    def nm_gap(self):
        try:
            return max(0, int(text_of(self.tb_nm_gap) or u"0"))
        except (ValueError, AttributeError):
            return 0

    def nm_levels(self, levels=None):
        """Level names of the sheet in elevation order (`levels`: level rows; default all ticked, or the
        callout's own level for one sheet)."""
        if levels is None and self.multi():
            levels = self.ticked_levels()
        if levels is not None:
            lv = [lr["level"] for lr in levels]
            for lr in levels:               # v2.12: a typical run counts with its first and last level
                lv += list((getattr(self, "h_span", None) or {}).get(lr["level"].Id.Value) or [])
            seen, out = set(), []
            for l in sorted(lv, key=lambda l: l.Elevation):
                if l.Name not in seen:
                    seen.add(l.Name)
                    out.append(l.Name)
            return out
        co = self.base_callout_raw()
        return [co.GenLevel.Name] if (co is not None and co.GenLevel is not None) else []

    def nm_name(self, levels=None):
        return core.pattern_sheet_name(text_of(self.tb_nm_mid), text_of(self.tb_nm_code),
                                       [r[2] for r in self.recipe()], self.nm_levels(levels),
                                       text_of(self.tb_nm_type))

    def nm_refresh(self):
        """Code from the callout name (until typed); with the pattern on, the name box is filled by it."""
        if self._nm_busy:
            return
        self._nm_busy = True
        try:
            co = self.base_callout_raw()
            cid = int(co.Id.Value) if co is not None else 0
            if cid != getattr(self, "_nm_code_for", cid):      # another callout: read its code again
                self.nm_code_auto = True
            self._nm_code_for = cid
            if self.nm_code_auto:
                c = core.callout_code(co.Name if co is not None else u"")
                if text_of(self.tb_nm_code) != c:
                    self.tb_nm_code.Text = c
            on = self.nm_on()
            for tb in (self.tb_nm_mid, self.tb_nm_code, self.tb_nm_gap, self.tb_nm_type):
                tb.IsEnabled = on
            self.tb_name.IsReadOnly = on
            self.tb_name.Background = C["surface"] if on else C["white"]
            if on:
                n = self.nm_name()
                if (self.tb_name.Text or u"") != n:
                    self.tb_name.Text = n
        finally:
            self._nm_busy = False

    def nm_changed(self, sender, args):
        if self._nm_busy or not self.ready:
            return
        if sender is self.tb_nm_code:
            self.nm_code_auto = False
        self.nm_refresh()
        self.refresh_live()

    def enter_step3(self):
        if not text_of(self.tb_name):
            co = self.base_callout_raw()
            self.tb_name.Text = co.Name.upper() if co is not None else u""
        self.nm_refresh()                   # v2.9
        self.paint_iso()
        self.fill_keyplans(self.loc_keyplan_raw())
        self.paint_sheet()
        self.paint_side()
        self.show_extra()

    # --- new / existing sheet (v2.1)
    def fill_sheets(self):
        """Sheet list; with the ISO switch on, the sheets of the chosen stage + folder first."""
        keep = self.picked_sheet()
        want = keep.Id.Value if keep is not None else (int(self.last_sheet_id or 0) or None)
        pre = u""
        if self.iso_on and self.iso_folder:
            code = nm.folder_code(self.iso_folder)
            if code:
                pre = u"%s.%s." % (self.iso_stage, code)
        order = list(range(len(self.sheets)))
        if pre:
            order.sort(key=lambda i: (0 if self.sheets[i].SheetNumber.startswith(pre) else 1,
                                      natural_key(self.sheets[i].SheetNumber)))
        self.sheet_order = order
        self._painting = True
        try:
            self.cb_sheet.ItemsSource = [self.sheet_labels[i] for i in order]
            self.cb_sheet.SelectedIndex = -1
            for k, i in enumerate(order):
                if want is not None and self.sheets[i].Id.Value == want:
                    self.cb_sheet.SelectedIndex = k
                    break
        finally:
            self._painting = False

    def picked_sheet(self):
        if self.sheet_mode != "existing":
            return None
        k = self.cb_sheet.SelectedIndex
        order = getattr(self, "sheet_order", [])
        if 0 <= k < len(order):
            return self.sheets[order[k]]
        return None

    def sheet_data(self, sh):
        key = sh.Id.Value
        if key not in self.sheet_cache:
            tb, origin = core.sheet_titleblock(self.doc, sh)
            self.sheet_cache[key] = (core.sheet_contents(self.doc, sh), tb, origin)
        return self.sheet_cache[key]

    def occupied(self):
        """For the layout preview: what is on the picked sheet, in mm from the drawing area's corner."""
        sh = self.picked_sheet()
        if sh is None:
            return []
        con, tb, (ox, oy) = self.sheet_data(sh)
        a = self.area or core.DEFAULT_AREA
        out = []
        for n, kind, b in con["boxes"]:
            out.append((n, kind, [b[0] - ox - a[0], b[1] - oy - a[1], b[2] - ox - a[0], b[3] - oy - a[1]]))
        return out

    @safe
    def sheet_new_click(self, sender, args):
        self.set_sheet_mode("new")

    @safe
    def sheet_exist_click(self, sender, args):
        self.set_sheet_mode("existing")

    def set_sheet_mode(self, mode):
        self.sheet_mode = mode
        if mode == "new":
            self.tb_changed(None, None)
        else:
            self.sheet_picked(None, None)
        self.paint_sheet()
        self.paint_side()
        self.refresh_live()

    @safe
    def sheet_picked(self, sender, args):
        if getattr(self, "_painting", False):
            return
        sh = self.picked_sheet()
        if sh is not None:
            con, tb, origin = self.sheet_data(sh)
            if tb is not None:
                for i, (lab, t) in enumerate(self.titleblocks):
                    if t.Id == tb.Id:
                        self._painting = True
                        try:
                            self.cb_tb.SelectedIndex = i
                        finally:
                            self._painting = False
                        break
                self.area = core.titleblock_area(self.doc, tb)
                a = self.area or core.DEFAULT_AREA
                self.lb_area.Text = T(self.lang, "area_auto" if self.area else "area_default", a[2] - a[0], a[3] - a[1])
            # scale: the one most used by the views already there (still editable)
            if con["scales"]:
                best = max(set(con["scales"]), key=con["scales"].count)
                self.tb_scale.Text = u"%d" % best
        if self.ready:
            self.paint_sheet()
            self.paint_side()
            self.refresh_live()

    def paint_sheet(self):
        L = self.lang
        ex = self.sheet_mode == "existing"
        seg_paint([(self.bt_new, not ex), (self.bt_exist, ex)])
        vis = lambda on: Visibility.Visible if on else Visibility.Collapsed   # noqa: E731
        self.ex_body.Visibility = vis(ex)
        self.row_number.Visibility = vis(not ex)
        self.row_name.Visibility = vis(not ex)
        self.lb_from_sheet.Visibility = vis(ex)
        self.paint_sheets_list()
        self.cb_tb.IsEnabled = not ex
        sh = self.picked_sheet()
        if ex and sh is not None:
            con = self.sheet_data(sh)[0]
            counts = {}
            for n, kind, b in con["boxes"]:
                counts[kind] = counts.get(kind, 0) + 1
            parts = [u"%d %s" % (counts[k], T(L, "k_" + k)) for k in ("view", "loc", "legend", "sched") if counts.get(k)]
            self.lb_on_sheet.Text = T(L, "wz3_on_sheet", u", ".join(parts)) if parts else T(L, "wz3_empty_sheet")
        else:
            self.lb_on_sheet.Text = u""

    # --- side column: location kind, keyplan, mark (v2.1)
    def loc_keyplan_raw(self):
        k = self.cb_kp.SelectedIndex
        names = getattr(self, "kp_names", [])
        return names[k] if 0 <= k < len(names) else None

    def loc_keyplan(self):
        """Keyplan legend name when the location is a keyplan (the layout preview asks)."""
        if self.loc_on() and self.loc_kind == "keyplan":
            return self.loc_keyplan_raw()
        return None

    def loc_on(self):
        """Location ticked and not greyed out (the existing sheet already has one)."""
        return bool(self.ck_loc.IsChecked) and bool(self.ck_loc.IsEnabled)

    def kp_info(self, name):
        for n, i in self.keyplans:
            if n == name:
                return i
        return None

    def fill_keyplans(self, keep):
        """Keyplans: ready ones of the callout's level first, then ready, then the ones to redraw."""
        co = self.base_callout_raw() if hasattr(self, "cb_callout") else None
        lv = co.GenLevel.Name if (co is not None and co.GenLevel is not None) else u""
        if keep is None:
            keep = self.remembered("wz_keyplan", u"")

        def rank(x):
            n, i = x
            return (0 if i.get("ready") else 1, 0 if (lv and (i.get("level") == lv or lv in n)) else 1, n)
        items = sorted(self.keyplans, key=rank)
        self.kp_names = [n for n, i in items]
        labels = [n + (u"" if i.get("ready") else T(self.lang, "wz3_kp_redraw")) for n, i in items]
        self._painting = True
        try:
            self.cb_kp.ItemsSource = labels
            self.cb_kp.SelectedIndex = self.kp_names.index(keep) if keep in self.kp_names else (0 if labels else -1)
        finally:
            self._painting = False

    def mark_style(self):
        if self.mark_user:
            return self.mark_user
        co = self.base_callout_raw()
        return "fill" if (co is not None and core.is_apartment(co.Name)) else "line"

    def make_mark_handler(self, style):
        def h(sender, args):
            self.mark_clicked(style)
        return h

    @safe
    def mark_clicked(self, style):
        self.mark_user = style
        self.paint_side()
        self.refresh_live()

    def make_shape_handler(self, shape):
        def h(sender, args):
            self.shape_clicked(shape)
        return h

    @safe
    def shape_clicked(self, shape):
        self.mark_shape = shape
        self.paint_side()
        self.refresh_live()

    @safe
    def loc_plan_click(self, sender, args):
        self.loc_kind = "plan"
        self.paint_side()
        self.refresh_live()

    @safe
    def loc_kp_click(self, sender, args):
        self.loc_kind = "keyplan"
        self.paint_side()
        self.refresh_live()

    @safe
    def kp_changed(self, sender, args):
        if getattr(self, "_painting", False) or not self.ready:
            return
        self.paint_side()
        self.refresh_live()

    @safe
    def make_kp_click(self, sender, args):
        if self.make_keyplan is None:
            self.status(T(self.lang, "wz3_no_kp_tool"), True)
            return
        made = self.make_keyplan(self) or []
        self.keyplans = core.list_keyplans(self.doc)
        self.legends = core.list_legends(self.doc)
        keep_lg = self.side_values("legend")[0]
        self.cb_legend.ItemsSource = [T(self.lang, "none_item")] + self.legends
        self.cb_legend.SelectedIndex = (1 + self.legends.index(keep_lg[0])) if (keep_lg and keep_lg[0] in self.legends) else 0
        self.pv_cache.clear()
        self.fill_keyplans(made[0] if made else self.loc_keyplan_raw())
        self.status(T(self.lang, "wz3_kp_made", u", ".join(made)) if made else T(self.lang, "wz3_kp_nothing"),
                    not made)
        self.paint_side()
        self.refresh_live()

    def kp_state(self):
        """'ok' | 'old' | 'dwg' | 'none' (no keyplan picked) | 'off' (location not a keyplan / no mark)."""
        if not self.loc_keyplan():
            return "off" if not (self.ck_loc.IsChecked and self.loc_kind == "keyplan") else "none"
        if self.mark_style() == "none":
            return "off"
        i = self.kp_info(self.loc_keyplan())
        if i is None or not i.get("ready"):
            return "old"
        if i.get("source") == "dwg":
            return "dwg"
        return "ok"

    def paint_side(self):
        L = self.lang
        kp = self.loc_kind == "keyplan"
        seg_paint([(self.bt_loc_plan, not kp), (self.bt_loc_kp, kp)])
        self.kp_body.Visibility = Visibility.Visible if kp else Visibility.Collapsed
        self.cb_loc_tpl.IsEnabled = not kp
        st = self.mark_style()
        seg_paint([(self.bt_m_fill, st == "fill"), (self.bt_m_line, st == "line"), (self.bt_m_none, st == "none")])
        seg_paint([(self.bt_s_out, self.mark_shape == "outline"), (self.bt_s_rect, self.mark_shape == "rect")])
        msg = {"old": T(L, "wz3_kp_old"), "dwg": T(L, "wz3_kp_dwg")}.get(self.kp_state(), u"")
        if kp and not self.kp_names:
            msg = T(L, "wz3_kp_none")
        self.lb_kp_state.Text = msg
        self.lb_kp_state.Visibility = Visibility.Visible if msg else Visibility.Collapsed
        # items the existing sheet already has: greyed out with the reason
        sh = self.picked_sheet()
        con = self.sheet_data(sh)[0] if sh is not None else None
        have = []
        for key, ctl, what in (("location", self.ck_loc, T(L, "k_loc")), ("legend", self.cb_legend, T(L, "k_legend")),
                               ("schedule", self.cb_sched, T(L, "k_sched"))):
            on = bool(con and con.get(key))
            ctl.IsEnabled = not on
            ctl.ToolTip = T(L, "wz3_already", what) if on else None
            if on:
                have.append(what)
        self.kp_body.IsEnabled = self.ck_loc.IsEnabled
        self.bt_loc_plan.IsEnabled = self.bt_loc_kp.IsEnabled = self.ck_loc.IsEnabled
        self.lb_side_why.Text = T(L, "wz3_already", u", ".join(have)) if have else u""
        self.lb_side_why.Visibility = Visibility.Visible if have else Visibility.Collapsed

    # --- ISO switch
    @safe
    def iso_toggle(self, sender, args):
        self.iso_on = not self.iso_on
        self.paint_iso()
        self.refresh_tpls()
        self.fill_sheets()

    def make_stage_handler(self, pref):
        def h(sender, args):
            self.stage_clicked(pref)
        return h

    @safe
    def stage_clicked(self, pref):
        if not nm.stage_usable(pref):
            return
        self.iso_stage = pref
        self.iso_folder = u""
        self.paint_iso()
        self.refresh_tpls()
        self.fill_sheets()

    @safe
    def folder_changed(self, sender, args):
        if not self.ready or getattr(self, "_painting", False):
            return
        i = self.cb_folder.SelectedIndex
        folders = nm.FOLDERS.get(self.iso_stage) or []
        self.iso_folder = folders[i] if 0 <= i < len(folders) else u""
        self.paint_iso()
        self.refresh_tpls()
        self.fill_sheets()

    def paint_iso(self):
        """Show the switch state; when on, fill and lock the number and the Lọc fields."""
        L = self.lang
        self._painting = True
        try:
            on = self.iso_on
            self.bt_iso.Content = T(L, "wz2_on") if on else T(L, "wz2_off")
            self.bt_iso.Background = C["accent_bg"] if on else C["white"]
            self.bt_iso.Foreground = C["accent"] if on else C["text2"]
            self.iso_card.BorderBrush = C["accent"] if on else C["border"]
            self.iso_body.Visibility = Visibility.Visible if on else Visibility.Collapsed
            for pref, b in self.stage_buttons.items():
                sel = pref == self.iso_stage
                b.Background = C["accent_bg"] if sel else C["white"]
                b.Foreground = C["accent"] if sel else Brushes.Black
                b.BorderBrush = C["accent"] if sel else C["border"]
            folders = nm.FOLDERS.get(self.iso_stage) or []
            co = self.base_callout_raw()
            sug = nm.suggest_folder(self.iso_stage, co.Name if co is not None else u"")
            if self.iso_folder in nm.OLD_SPELLING:
                self.iso_folder = nm.OLD_SPELLING[self.iso_folder]
            if self.iso_folder not in folders:
                self.iso_folder = sug
            self.cb_folder.ItemsSource = folders
            self.cb_folder.SelectedIndex = folders.index(self.iso_folder) if self.iso_folder in folders else -1
            self.lb_suggest.Text = T(L, "wz2_suggested") if (sug and sug == self.iso_folder) else u""
            self.tb_number.IsReadOnly = on
            self.tb_number.Background = C["surface"] if on else C["white"]
            for cb in (self.cb_gd, self.cb_tm):
                cb.IsEnabled = not on
            if on:
                st = nm.stage(self.iso_stage)
                num = nm.next_sheet_number(self.sheet_numbers, self.iso_stage, self.iso_folder)
                self.tb_number.Text = num
                self.cb_gd.Text = st[2] if st else u""
                self.cb_tm.Text = self.iso_folder
                self.lb_iso_vals.Text = (T(L, "wz2_iso_vals", num or u"–", self.cb_gd.Text or u"–",
                                           self.iso_folder or u"–") if self.iso_folder else T(L, "wz2_pick_folder"))
        finally:
            self._painting = False

    def refresh_tpls(self):
        for ui in self.vrow_ui:
            self.fill_tpl(ui, None)

    # --- sections / elevations
    def extra_views(self):
        if not hasattr(self, "ck_extra"):           # step 3 not built yet
            return None
        if self.ck_extra.IsChecked and self.extra and self.extra.get("items"):
            return self.extra
        return None

    def extra_count(self):
        ev = self.extra_views()
        n = 0
        for it in (ev or {}).get("items") or []:
            n += len(it.get("dirs") or []) if it.get("kind") == "elevation" else 1
        return n

    def show_extra(self):
        """Rows to edit in place: kind | name | bottom level + mm | top level + mm | delete."""
        L = self.lang
        on = bool(self.ck_extra.IsChecked)
        self.extra_card.BorderBrush = C["accent"] if on else C["border"]
        self.bt_draw.IsEnabled = on
        items = (self.extra or {}).get("items") or []
        self.bt_draw.Content = T(L, "wz2_draw_more") if items else T(L, "wz_draw")
        self.extra_grid.Children.Clear()
        self.extra_grid.Visibility = Visibility.Visible if (on and items) else Visibility.Collapsed
        if on and items:
            head = hrow(label(T(L, "wz2_kind"), colour="text2", width=78), label(T(L, "dw_name"), colour="text2", width=118),
                        label(T(L, "dw_bottom"), colour="text2", width=196), label(T(L, "dw_top"), colour="text2", width=196))
            self.extra_grid.Children.Add(head)
            for k, it in enumerate(items):
                if it.get("kind") == "section":
                    self.extra_grid.Children.Add(self.extra_row(it, None, True))
                else:
                    for j, d in enumerate(it.get("dirs") or []):
                        self.extra_grid.Children.Add(self.extra_row(it, d, j == 0))
        if not on:
            self.lb_extra_hint.Text = T(L, "wz_skip")
        elif not items:
            self.lb_extra_hint.Text = T(L, "wz_extra_none")
        else:
            self.lb_extra_hint.Text = T(L, "wz_extra_multi") if self.multi() else u""
        self.check_extra_rows()
        self.paint_place()
        self.paint_sheets_list()

    def extra_row(self, it, d, with_limits):
        L = self.lang
        if d is None:
            kind = T(L, "dw_sec")
            name = it.get("name") or u""
        else:
            kind = u"%s %s" % (T(L, "dw_elev"), d)
            name = (it.get("names") or {}).get(d) or d
        lb = label(kind, colour="red", width=78)
        tb = textbox(name, 110)
        tb.TextChanged += self.make_extra_name_handler(it, d)
        parts = [lb, tb]
        if with_limits:
            for which, key_lv, key_mm, first in (("bottom", "bottom_level", "bottom_mm", "dw_lv_own"),
                                                 ("top", "top_level", "top_mm", "dw_lv_above")):
                cb = combo([T(L, first)] + self.level_names, 120)
                cur = it.get(key_lv) or u""
                cb.SelectedIndex = 1 + self.level_names.index(cur) if cur in self.level_names else 0
                v = it.get(key_mm, core.DEFAULT_BOTTOM_MM if which == "bottom" else core.DEFAULT_TOP_MM)
                mm = textbox(u"%g" % float(v) if v is not None else u"", 60)
                if v is None:
                    mm.Background = C["bad_bg"]
                cb.SelectionChanged += self.make_extra_lv_handler(it, key_lv, cb)
                mm.TextChanged += self.make_extra_mm_handler(it, key_mm, mm)
                cb.Margin = Thickness(0, 0, 4, 0)
                mm.Margin = Thickness(0, 0, 12, 0)
                parts += [cb, mm]
        else:
            parts.append(label(T(L, "wz2_same_limits"), colour="muted", width=392))
        rm = button(u"✕", self.make_extra_del_handler(it, d), link=True)
        rm.Foreground = C["text2"]
        rm.ToolTip = T(L, "wz2_delete")
        parts.append(rm)
        return hrow(*parts, margin=Thickness(0, 2, 0, 2))

    def make_extra_name_handler(self, it, d):
        def h(sender, args):
            self.extra_name_changed(it, d, sender)
        return h

    @safe
    def extra_name_changed(self, it, d, tb):
        if d is None:
            it["name"] = text_of(tb)
        else:
            it.setdefault("names", {})[d] = text_of(tb)

    def make_extra_lv_handler(self, it, key, cb):
        def h(sender, args):
            self.extra_lv_changed(it, key, cb)
        return h

    @safe
    def extra_lv_changed(self, it, key, cb):
        i = cb.SelectedIndex
        it[key] = self.level_names[i - 1] if i >= 1 else u""
        self.check_extra_rows()
        self.refresh_live()

    def make_extra_mm_handler(self, it, key, tb):
        def h(sender, args):
            self.extra_mm_changed(it, key, tb)
        return h

    @safe
    def extra_mm_changed(self, it, key, tb):
        try:
            it[key] = float(text_of(tb).replace(u",", u"."))
            tb.Background = C["white"]
        except ValueError:
            it[key] = None
            tb.Background = C["bad_bg"]
        self.check_extra_rows()
        self.refresh_live()

    def make_extra_del_handler(self, it, d):
        def h(sender, args):
            self.extra_delete(it, d)
        return h

    @safe
    def extra_delete(self, it, d):
        items = (self.extra or {}).get("items") or []
        if d is None or len(it.get("dirs") or []) <= 1:
            if it in items:
                items.remove(it)
        else:
            it["dirs"] = [x for x in it["dirs"] if x != d]
            (it.get("names") or {}).pop(d, None)
        self.show_extra()
        self.refresh_live()

    def check_extra_rows(self):
        """Every drawn item has a name and limits with the top above the bottom. Sets self.extra_bad."""
        self.extra_bad = None
        if not self.ck_extra.IsChecked:
            return
        lvl = self.base_level()
        for it in (self.extra or {}).get("items") or []:
            label_ = it.get("name") if it.get("kind") == "section" else u"/".join(
                [(it.get("names") or {}).get(d) or d for d in it.get("dirs") or []])
            if it.get("kind") == "section" and not (it.get("name") or u"").strip():
                self.extra_bad = T(self.lang, "wz2_v_extra_name")
                return
            if it.get("bottom_mm") is None or it.get("top_mm") is None:
                self.extra_bad = T(self.lang, "wz2_v_extra_mm", label_)
                return
            if lvl is not None:
                try:
                    core.extra_limits(self.doc, lvl, it)
                except Exception as e:
                    self.extra_bad = T(self.lang, "wz2_v_extra_lim", label_, e)
                    return

    @safe
    def extra_ticked(self, sender, args):
        self.show_extra()
        self.refresh_live()

    @safe
    def draw_click(self, sender, args):
        from av_dan_trang_draw import DrawWindow, read_plan
        src = self.base_callout()
        if src is None:
            self.status(T(self.lang, "wz_v_callout"), True)
            return
        # a row with a number that isn't one yet: fix it here first (the drawing window needs numbers)
        for it in (self.extra or {}).get("items") or []:
            if it.get("bottom_mm") is None or it.get("top_mm") is None:
                lab = it.get("name") or u"/".join(it.get("dirs") or [])
                self.status(T(self.lang, "wz2_v_extra_mm", lab), True)
                return
        key = int(src.Id.Value)
        if key not in self.plan_cache:
            self.plan_cache[key] = read_plan(self.doc, src)
        dw = DrawWindow(self.doc, src, self.lang, self.extra, self.extra_settings, self.plan_cache[key])
        try:
            dw.Owner = self
        except Exception:
            pass
        dw.ShowDialog()
        if dw.result is not None:
            self.extra = dw.result
            self.extra_settings = dw.settings
        self.show_extra()
        self.refresh_live()

    # --- sheet fields
    def selected_titleblock(self):
        i = self.cb_tb.SelectedIndex
        return self.titleblocks[i][1] if 0 <= i < len(self.titleblocks) else None

    @safe
    def tb_changed(self, sender, args):
        tb = self.selected_titleblock()
        self.area = core.titleblock_area(self.doc, tb) if tb is not None else None
        a = self.area or core.DEFAULT_AREA
        self.lb_area.Text = T(self.lang, "area_auto" if self.area else "area_default", a[2] - a[0], a[3] - a[1])
        if self.ready:
            self.refresh_live()

    @safe
    def live_text_changed(self, sender, args):
        if self.ready:
            self.refresh_live()

    @safe
    def live_changed(self, sender, args):
        if self.ready:
            self.refresh_live()

    def scale(self):
        try:
            s = int(text_of(self.tb_scale))
            return s if s > 0 else None
        except ValueError:
            return None

    def crop_choice(self):
        i = self.cb_crop.SelectedIndex
        if i <= 0:
            return u""
        if i == 1:
            return core.SOLID
        return self.patterns[i - 2]

    def vp_choice(self):
        i = self.cb_vp.SelectedIndex
        return self.vp_types[i - 1] if i >= 1 else u""

    def margin_mm(self):
        """2026-11-11: the annotation margin typed in "More" (mm on paper), None = off / not a number."""
        tb = getattr(self, "tb_margin", None)
        if tb is None:                      # step 3 not built yet: what was remembered
            return core.margin_value(self.remembered("annot_margin_mm", None))
        return core.margin_value(text_of(tb).replace(u",", u"."))

    def tpl_copy_on(self):
        """2026-11-11: "Copy templates at the sheet's scale" ticked (step 3 not built: what was remembered)."""
        ck = getattr(self, "ck_tplcopy", None)
        if ck is None:
            return bool(self.remembered("tpl_scale_copy", False))
        return bool(ck.IsChecked)

    def trim_on(self):
        """2026-11-17: "Trim grids to the border" ticked (step 3 not built: what was remembered)."""
        ck = getattr(self, "ck_trim", None)
        if ck is None:
            return bool(self.remembered("trim_grids", False))
        return bool(ck.IsChecked)

    @safe
    def margin_use_click(self, sender, args):
        self.tb_margin.Text = u"%g" % core.MEASURED_MARGIN_MM

    def side_values(self, kind):
        cb, names = (self.cb_legend, self.legends) if kind == "legend" else (self.cb_sched, self.schedules)
        if not cb.IsEnabled:                # greyed out: the existing sheet already has one
            return [], []
        i = cb.SelectedIndex
        return ([names[i - 1]] if i >= 1 else []), []

    def view_count(self, row):
        return len(self.recipe())

    @property
    def vrows(self):
        return [_VRow(r[0], r[1]) for r in self.recipe()]

    def preview_views(self, main_scale, tpls):
        rec = self.recipe()
        n = len(rec)
        if self.multi():
            names = [lr["level"].Name for lr in self.page_levels()]     # v2.4: the sheet being shown
        else:
            co = self.base_callout_raw()
            names = [co.GenLevel.Name if (co is not None and co.GenLevel is not None) else u""]
        out = []
        for li, lname in enumerate(names):
            for ri, r in enumerate(rec):
                s = main_scale
                if r[1] and r[1] in tpls:
                    try:
                        s = tpls[r[1]].Scale or main_scale
                    except Exception:
                        pass
                lab = (u"%s · %s" % (lname, r[0])) if self.multi() else r[0]
                if r[2] == "ceiling":
                    lab += T(self.lang, "pv_ceiling")
                out.append((li * n + ri, lab, s))
        return out

    def signature(self):
        # v2.4: a saved arrangement is for one sheet of the split; the others follow it, so the
        # signature keeps the shown sheet's level count (not names) and the split / placement
        lv = 0                              # paging between sheets keeps the arrangement
        groups = [len(g) for g in self.level_groups()] if self.multi() else []
        return repr((self.multi(), self.recipe(), lv, groups, self.extra_place, self.extra_count(),
                     self.cb_legend.SelectedIndex, self.cb_sched.SelectedIndex, bool(self.ck_loc.IsChecked),
                     self.sheet_mode, self.cb_sheet.SelectedIndex, self.loc_kind, self.loc_keyplan_raw(),
                     self.loc_on(), self.side_values("legend")[0], self.side_values("sched")[0]))

    def check_step3(self):
        L = self.lang
        if self.sheet_mode == "existing":
            if self.picked_sheet() is None:
                return T(L, "wz3_v_sheet")
        else:
            if self.iso_on and not self.iso_folder:
                return T(L, "wz2_pick_folder")
            num = text_of(self.tb_number)
            if not num:
                return T(L, "wz_v_number")
            if num in self.existing_numbers:
                return T(L, "wz_v_number_exists", num)
            if not text_of(self.tb_name):
                return T(L, "wz_v_name")
            if self.selected_titleblock() is None:
                return T(L, "v_tb")
        if self.loc_on() and self.loc_kind == "keyplan" and not self.loc_keyplan_raw():
            return T(L, "wz3_v_kp")
        if self.scale() is None:
            return T(L, "v_scale")
        if self.ck_extra.IsChecked and not ((self.extra or {}).get("items")):
            return T(L, "wz_v_extra")
        self.check_extra_rows()
        if self.extra_bad:
            return self.extra_bad
        # v2.4: several sheets -> new sheets only; every planned number filled, free and different
        if self.several_sheets():
            if self.sheet_mode == "existing":
                return T(L, "wz4_v_new_only")
            plan = self.planned_sheets()
            seen = []
            for num, nm_ in plan["plan"] + plan["sec"]:
                if not num:
                    return T(L, "wz4_v_num_empty")
                if num in self.existing_numbers:
                    return T(L, "wz_v_number_exists", num)
                if num in seen:
                    return T(L, "wz4_v_num_dup", num)
                seen.append(num)
        return None

    # ------------------------------------------------------------------ live sheet panel
    def build_panel(self):
        L = self.lang
        b = Border()
        b.Width = PANEL_W + 30
        b.Background = C["surface"]
        b.BorderBrush = C["border"]
        b.BorderThickness = Thickness(1, 0, 0, 0)
        b.Padding = Thickness(14, 12, 14, 12)
        p = StackPanel()
        p.Children.Add(label(T(L, "wz2_this_sheet"), colour="text2"))
        # v2.4: several sheets -> ◀ Sheet i / n ▶ (names kept apart from `b`, see the bars below)
        self.bt_page_prev = button(u"◀", self.page_prev_click, link=True)
        self.bt_page_next = button(u"▶", self.page_next_click, link=True)
        self.lb_page = label(u"", colour="accent", bold=True)
        self.lb_page.Margin = Thickness(8, 0, 8, 0)
        self.lb_page.VerticalAlignment = VerticalAlignment.Center
        self.page_row = hrow(self.bt_page_prev, self.lb_page, self.bt_page_next, margin=Thickness(0, 4, 0, 0))
        self.page_row.Visibility = Visibility.Collapsed
        p.Children.Add(self.page_row)
        self.canvas = Canvas()
        self.canvas.Width = PANEL_W
        self.canvas.Height = PANEL_W / 1.41
        self.canvas.Margin = Thickness(0, 8, 0, 8)
        p.Children.Add(self.canvas)
        p.Children.Add(self.build_key())
        self.lb_counts = label(u"", wrap=True)
        self.lb_counts.Margin = Thickness(0, 6, 0, 0)
        p.Children.Add(self.lb_counts)
        self.lb_fit = label(u"", wrap=True)         # only for "can't draw yet" messages (v2.1)
        self.lb_fit.Margin = Thickness(0, 6, 0, 6)
        p.Children.Add(self.lb_fit)
        # status as lines, not sentences (v2.1): fit bar + keyplan-mark bar, words in the tooltip
        bars = DockPanel()
        bars.Margin = Thickness(0, 6, 0, 0)
        self.bar_mark = Border()
        self.bar_fit = Border()
        # NB: not `b` here - `b` is this panel's outer Border; reusing the name put the panel inside its
        # own status bar (a loop in the visual tree), which closed Revit 3 times on 2026-10-29.
        for bar in (self.bar_mark, self.bar_fit):
            bar.Width, bar.Height = 26.0, 5.0
            bar.CornerRadius = CornerRadius(2)
            bar.Margin = Thickness(6, 0, 0, 0)
            bar.VerticalAlignment = VerticalAlignment.Center
            DockPanel.SetDock(bar, Dock.Right)
            bars.Children.Add(bar)
        self.bt_arrange = button(T(L, "wz_preview"), self.preview_click, link=True)
        self.bt_arrange.HorizontalAlignment = HorizontalAlignment.Left
        bars.Children.Add(self.bt_arrange)
        p.Children.Add(bars)
        self.lb_layout = label(u"", colour="text2", wrap=True)
        p.Children.Add(self.lb_layout)
        b.Child = p
        return b

    def build_key(self):
        """Line key under the small sheet: a sample of each line, words only in the tooltips."""
        # Text only: line characters in colour (label() is used all over the v2.0 window). Two keys built
        # from WPF shapes (Line, then Border + dashed Rectangle) closed Revit 2027 on 2026-10-29.
        L = self.lang
        p = hrow(margin=Thickness(0, 2, 0, 0))
        for glyph, colour, key in ((u"┄┄", "muted", "key_fixed"), (u"━━", "accent", "key_view"),
                                   (u"━━", "red", "key_extra"), (u"━━", "green", "key_loc"),
                                   (u"━", "orange", "key_side"), (u"■", "red", "key_mfill"),
                                   (u"□", "red", "key_mline")):
            t = label(glyph, colour=colour, size=13)
            t.ToolTip = T(L, key)
            t.Margin = Thickness(0, 0, 7, 0)
            p.Children.Add(t)
        return p

    def paint_bar(self, bar, state, tip):
        bar.Background = {"ok": C["green"], "warn": C["orange"], "bad": C["red"]}.get(state, C["border"])
        bar.ToolTip = tip

    def refresh_live(self):
        """Redraw the small sheet: boxes from the layout preview's measuring (not shown), counts,
        fit status. Never raises (a failed refresh only says so in the panel)."""
        if not self.ready or self.step < 2:
            return
        L = self.lang
        try:
            self.show_layout_state()
            # v2.4: which sheet of the split is shown (the others follow its arrangement)
            groups = self.level_groups()
            if len(groups) > 1:
                self.page = max(0, min(self.page, len(groups) - 1))
                self.lb_page.Text = T(L, "wz4_page", self.page + 1, len(groups))
                self.bt_page_prev.IsEnabled = self.page > 0
                self.bt_page_next.IsEnabled = self.page < len(groups) - 1
                self.page_row.Visibility = Visibility.Visible
            else:
                self.page = 0
                self.page_row.Visibility = Visibility.Collapsed
            self.paint_sheets_list()
            c = self.canvas
            c.Children.Clear()
            rec = self.recipe()
            n_lv = len(self.ticked_levels()) if self.multi() else 1
            n_new = self.levels_job()[1] if self.multi() else 0
            self.lb_counts.Text = T(L, "wz2_counts", n_lv, n_lv * len(rec), self.extra_count(), n_new)
            bad = self.check_step2() or (T(L, "v_scale") if self.scale() is None else None)
            if not bad and self.step >= 3 and self.sheet_mode == "existing" and self.picked_sheet() is None:
                bad = T(L, "wz3_v_sheet")
            if bad:
                self.lb_fit.Text = bad
                self.lb_fit.Foreground = C["text2"]
                self.lb_fit.Visibility = Visibility.Visible
                self.paint_bar(self.bar_fit, None, u"")
                self.paint_bar(self.bar_mark, None, u"")
                return
            self.lb_fit.Visibility = Visibility.Collapsed
            from av_dan_trang_preview import PreviewWindow
            pv = PreviewWindow(self, self.doc, self.pv_cache)
            pv.check()
            # v2.4: the side column's width decides how many levels fit; if it changed the automatic
            # split, redo the chips and draw once more (only once: _relive stops a loop)
            side_w = float(getattr(pv, "side_w", 0.0) or 0.0)
            if abs(side_w - float(self.last_side_w or 0.0)) > 0.5:
                before = self.cuts_of(groups)
                self.last_side_w = side_w
                if self.multi() and self.split_mode == "auto" and not self._relive:
                    if self.cuts_of(self.level_groups()) != before or len(self.level_groups()) != len(groups):
                        self._relive = True
                        try:
                            self.refresh_split()
                            self.refresh_live()
                        finally:
                            self._relive = False
                        return
            hit = getattr(pv, "bad", set())
            k = PANEL_W / pv.AW
            c.Height = pv.AH * k
            frame = Border()
            frame.Width, frame.Height = PANEL_W, pv.AH * k
            frame.BorderBrush = C["text2"]
            frame.BorderThickness = Thickness(1)
            frame.Background = C["white"]
            c.Children.Add(frame)
            for it in pv.items:
                r = pv.rect_mm(it)
                col = KIND_COLOUR.get(it["kind"], "accent")
                bx = Border()                   # plain Borders only (see build_key)
                bx.Width = max(3.0, (r[2] - r[0]) * k)
                bx.Height = max(3.0, (r[3] - r[1]) * k)
                bx.BorderThickness = Thickness(1)
                if it["kind"] == "fixed":       # already on the sheet: grey, not moved
                    bx.BorderBrush = C["muted"]
                    bx.Background = C["surface"]
                elif it["key"] in hit:          # overlaps / sticks out: red
                    bx.BorderBrush = C["red"]
                    bx.BorderThickness = Thickness(1.5)
                    bx.Background = C["bad_bg"]
                else:
                    bx.BorderBrush = C[col]
                    bx.Background = C["red_bg"] if col == "red" else C["accent_bg"]
                bx.ToolTip = it["label"]
                Canvas.SetLeft(bx, r[0] * k)
                Canvas.SetTop(bx, (pv.AH - r[3]) * k)
                c.Children.Add(bx)
                if it["key"] == "loc" and self.loc_keyplan() and self.mark_style() != "none":
                    m = Border()                # the mark, drawn small in the middle of the keyplan box
                    m.Width = max(4.0, min(bx.Width, bx.Height) * 0.25)
                    m.Height = m.Width
                    if self.mark_style() == "fill":
                        m.Background = C["red"]
                    else:
                        m.BorderBrush = C["red"]
                        m.BorderThickness = Thickness(1.2)
                    Canvas.SetLeft(m, r[0] * k + (bx.Width - m.Width) / 2.0)
                    Canvas.SetTop(m, (pv.AH - r[3]) * k + (bx.Height - m.Height) / 2.0)
                    c.Children.Add(m)
            fits = not hit and not getattr(pv, "margin_short", None)    # 2026-11-11: short with the margin = red
            badge = Border()                    # ✓ / ✕ badge in the sheet's top-right corner
            badge.Width = 16.0
            badge.Height = 16.0
            badge.CornerRadius = CornerRadius(8)
            badge.Background = C["green"] if fits else C["red"]
            mk = label(u"✓" if fits else u"✕", colour="white", size=11)
            mk.HorizontalAlignment = HorizontalAlignment.Center
            badge.Child = mk
            badge.ToolTip = pv.lb_status.Text
            Canvas.SetLeft(badge, PANEL_W - 20.0)
            Canvas.SetTop(badge, 4.0)
            c.Children.Add(badge)
            self.paint_bar(self.bar_fit, "ok" if fits else ("warn" if self.sheet_mode == "existing" else "bad"),
                           T(L, "bar_fit", T(L, "bar_ok") if fits else pv.lb_status.Text))
            ks = self.kp_state()
            self.paint_bar(self.bar_mark, {"ok": "ok", "old": "warn", "dwg": "warn", "none": "bad"}.get(ks),
                           T(L, "bar_mark", {"ok": T(L, "bar_ok"), "old": T(L, "wz3_kp_old"),
                                             "dwg": T(L, "wz3_kp_dwg"), "none": T(L, "wz3_v_kp")}.get(ks, T(L, "bar_off"))))
            self.fit_ok = fits
            self.fit_text = pv.lb_status.Text
        except Exception as e:
            import traceback
            LAST_ERROR.append(traceback.format_exc())
            self.lb_fit.Text = T(L, "wz_sum_fit", u"?  (%s)" % e)
            self.lb_fit.Foreground = C["orange"]
            self.lb_fit.Visibility = Visibility.Visible

    @safe
    def preview_click(self, sender, args):
        from av_dan_trang_preview import PreviewWindow
        bad = self.check_step2() or (T(self.lang, "v_scale") if self.scale() is None else None)
        if bad:
            self.status(bad, True)
            return
        pv = PreviewWindow(self, self.doc, self.pv_cache)
        try:
            pv.Owner = self
        except Exception:
            pass
        pv.ShowDialog()
        if pv.saved:
            self.layout = pv.result
            self.layout_sig = self.signature() if pv.result else None
        self.refresh_live()

    def show_layout_state(self):
        if self.layout and self.layout_sig != self.signature():
            self.layout = None
            self.layout_sig = None
            self.status(T(self.lang, "wz_layout_reset"))
        self.lb_layout.Text = T(self.lang, "wz2_lay_saved" if self.layout else "wz2_lay_auto")

    # ------------------------------------------------------------------ step 4
    def build_step4(self):
        p = StackPanel()
        self.sum_box = StackPanel()
        p.Children.Add(self.sum_box)
        return p

    def fill_summary(self):
        L = self.lang
        self.show_layout_state()
        self.sum_box.Children.Clear()
        co = self.base_callout_raw()
        rec = self.recipe()
        lines = [T(L, "wz_sum_mode", T(L, "wz_multi" if self.multi() else "wz_one")),
                 T(L, "wz_sum_callout", co.Name if co is not None else u"?")]
        n_levels = 1
        if self.multi():
            t = self.ticked_levels()
            n_levels = len(t)
            lines.append(T(L, "wz_sum_levels", u", ".join(lr["level"].Name for lr in t)))
            lines.append(T(L, "wz_sum_copies", self.levels_job()[1]))
        lines.append(T(L, "wz_sum_views", n_levels * len(rec), u", ".join(r[0] for r in rec)))
        lines.append(T(L, "wz_sum_extra", self.extra_count()))
        sh = self.picked_sheet()
        several = self.several_sheets()
        if sh is not None:
            lines.append(T(L, "wz3_sum_existing", sh.SheetNumber, sh.Name))
        elif several:
            # v2.4: one line per sheet this run makes
            plan = self.planned_sheets()
            lines.append(T(L, "wz4_sum_sheets", len(plan["plan"]) + len(plan["sec"]),
                           self.cb_tb.SelectedItem or u"?", text_of(self.tb_scale)))
            for num, name in plan["plan"] + plan["sec"]:
                lines.append(u"      %s   %s" % (num, name))
            if self.iso_on:
                lines.append(T(L, "wz2_sum_iso", self.iso_stage, self.iso_folder))
        else:
            lines.append(T(L, "wz_sum_sheet", text_of(self.tb_number), text_of(self.tb_name),
                           self.cb_tb.SelectedItem or u"?", text_of(self.tb_scale)))
            if self.iso_on:
                lines.append(T(L, "wz2_sum_iso", self.iso_stage, self.iso_folder))
        side = []
        if self.loc_keyplan():
            lines.append(T(L, "wz3_sum_kp", self.loc_keyplan(),
                           T(L, {"fill": "wz3_m_fill", "line": "wz3_m_line", "none": "wz3_m_none"}[self.mark_style()])))
        elif self.loc_on():
            side.append(T(L, "loc_on"))
        side += self.side_values("legend")[0] + self.side_values("sched")[0]
        lines.append(T(L, "wz_sum_side", u", ".join(side) if side else T(L, "none_item")))
        lines.append(T(L, "wz2_lay_saved" if self.layout else "wz2_lay_auto"))
        for s in lines:
            t = label(s, wrap=True)
            t.Margin = Thickness(0, 3, 0, 3)
            self.sum_box.Children.Add(t)
        # name warnings (never blocking; with the ISO switch on, from the company naming rules)
        warn = []
        if co is not None and self.done_for(co):
            warn.append(T(L, "done_warn", co.Name, u", ".join(self.done_for(co))))
        if sh is not None and not getattr(self, "fit_ok", True):
            warn.append(T(L, "wz3_sum_overlap", getattr(self, "fit_text", u"")))
        if self.loc_keyplan() and self.kp_state() in ("old", "dwg"):
            warn.append(T(L, "wz3_kp_old" if self.kp_state() == "old" else "wz3_kp_dwg"))
        if self.iso_on and sh is None:
            names = [(T(L, "wz_name").rstrip(u":"), text_of(self.tb_name))]
            for it in (self.extra_views() or {}).get("items") or []:
                if it.get("kind") == "section":
                    names.append((T(L, "dw_sec"), it.get("name") or u""))
            for what, n in names:
                for w in nm.name_warnings(n):
                    warn.append(T(L, "wz2_warn_" + w, what, n))
        for w in warn:
            t = label(u"⚠ " + w, colour="orange", wrap=True)
            t.Margin = Thickness(0, 3, 0, 3)
            self.sum_box.Children.Add(t)
        t = label(T(L, "wz_sum_undo"), colour="text2", wrap=True)
        t.Margin = Thickness(0, 14, 0, 0)
        self.sum_box.Children.Add(t)

    # ------------------------------------------------------------------ navigation
    def check(self, step):
        return {2: self.check_step2, 3: self.check_step3}.get(step, lambda: None)()

    def goto_step(self, n):
        self.step_to(n)

    @safe
    def step_to(self, n):
        """Back: always. Forward: every step on the way must pass its check."""
        n = max(1, min(N_STEPS, n))
        if self.step == 1 and n > 1 and self.batch:
            self.classic_click(None, None)      # "Many sheets at once" goes to the table window
            return
        while self.step < n:
            bad = self.check(self.step)
            if bad:
                self.show_step()
                self.status(bad, True)
                return
            if self.step == 1:
                self.left_step1 = True
            self.step += 1
            self.reached = max(self.reached, self.step)
        if n < self.step:
            self.step = n
        self.show_step()

    @safe
    def next_click(self, sender, args):
        self.step_to(self.step + 1)

    @safe
    def back_click(self, sender, args):
        self.step_to(self.step - 1)

    @safe
    def classic_click(self, sender, args):
        self.choice = "classic"
        self.remember = {"lang": self.lang, "wz_batch": True, "wz_ui": getattr(self, "ui_mode", "info")}
        self.Close()

    @safe
    def cancel_click(self, sender, args):
        self.choice = None
        self.Close()

    def fold_toggled(self, fold):
        self._fold(fold)

    @safe
    def _fold(self, fold):
        fold.open = not fold.open
        fold.show()

    @safe
    def lang_changed(self, sender, args):
        if not self.ready or self.left_step1:
            return
        self.lang = "vi" if self.cb_lang.SelectedIndex == 1 else "en"
        mode = self.mode
        self.ready = False
        self.Title = T(self.lang, "wz_title")
        self.build()
        self.mode = mode
        self.paint_mode()
        self.ready = True
        self.show_step()

    # ------------------------------------------------------------------ v2.4 several levels on several sheets
    def split_items(self):
        return [T(self.lang, "wz4_auto")] + [T(self.lang, "wz4_per", n) for n in range(1, 9)] + [T(self.lang, "wz4_hand")]

    def split_index(self):
        if self.split_mode == "hand":
            return 9
        if self.split_mode == "auto":
            return 0
        try:
            return max(1, min(8, int(self.split_mode)))
        except Exception:
            return 0

    def level_groups(self):
        """Ticked levels (low to high) cut into sheets: [[level row, ...], ...]. One group (or [[]])
        when the mode is one level."""
        if not self.multi():
            return [[]]
        t = self.ticked_levels()
        if not t:
            return [[]]
        if self.split_mode == "hand":
            out, cur = [], []
            for lr in t:
                cur.append(lr)
                if lr["level"].Name in self.cuts:
                    out.append(cur)
                    cur = []
            if cur:
                out.append(cur)
            return out
        k = self.auto_k(t) if self.split_mode == "auto" else max(1, int(self.split_mode))
        return [t[i:i + k] for i in range(0, len(t), k)]

    def cuts_of(self, groups):
        """Names of the levels a sheet ends with (all groups but the last)."""
        out = set()
        for grp in groups[:-1]:
            if grp:
                out.add(grp[-1]["level"].Name)
        return out

    def page_levels(self):
        groups = self.level_groups()
        self.page = max(0, min(self.page, len(groups) - 1))
        return groups[self.page]

    def extra_place_sheet(self):
        """Sections / elevations on their own sheet (several levels only). v2.13 (guide 04 §5): "next to
        the plans" moves them to their own sheet when the plans + sections don't fit."""
        if not (self.multi() and bool(self.extra_views())):
            return False
        if self.extra_place == "sheet":
            return True
        return self.sec_no_room()

    def sec_no_room(self):
        """v2.13: True when, with as many levels per sheet as the plans alone allow, a sheet with its
        sections no longer fits. Never raises (False when it can't be worked out)."""
        try:
            t = self.ticked_levels()
            key = (repr([lr["level"].Name for lr in t]), repr(self.recipe()), self.scale(),
                   repr(self.extra_views_job()), repr(getattr(self, "area", None)))
            if getattr(self, "_secroom_key", None) == key:
                return self._secroom
            self._sec_probe = False
            k = 1
            for n in range(len(t), 0, -1):
                if self.group_fits(t[:n]):
                    k = n
                    break
            self._sec_probe = True
            bad = False
            for i in range(0, len(t), k):
                if not self.group_fits(t[i:i + k]):
                    bad = True
                    break
            self._secroom_key, self._secroom = key, bad
            return bad
        except Exception:
            return False
        finally:
            self._sec_probe = None

    def extra_views_job(self):
        """The drawn items for the run. Several levels: levels picked in the drawing as 'the base
        level' / 'the level above it' become relative ('' = each level / the level above each)."""
        ev = self.extra_views()
        if not ev or not self.multi():
            return ev
        base = self.base_level()
        above = core.level_above(self.doc, base) if base is not None else None
        items = []
        for it in ev.get("items") or []:
            it2 = dict(it)
            if base is not None and it2.get("bottom_level") == base.Name:
                it2["bottom_level"] = u""
            if above is not None and it2.get("top_level") == above.Name:
                it2["top_level"] = u""
            items.append(it2)
        out = dict(ev)
        out["items"] = items
        return out

    def run_extra_boxes(self, run, main_scale, tpls):
        """[(label, w, h)] of the sections / elevations made for a run of levels (paper mm):
        from the run's lowest level to the level above its highest (as the run makes them)."""
        from av_dan_trang_preview import extra_boxes
        src = self.base_callout()
        ev = self.extra_views_job()
        if not ev or src is None or not run:
            return []
        lo, hi = run[0]["level"], run[-1]["level"]
        rng = core.level_range_text([lr["level"].Name for lr in run])
        return [(u"%s · %s" % (rng, lab), w, h)
                for key, lab, w, h in extra_boxes(self.doc, src, lo, ev, main_scale, tpls, hi)]

    def stack_boxes(self, levels, main_scale, tpls):
        """([(label, w, h)], [run index]) of the sections next to the plans of one sheet."""
        boxes, runs = [], []
        probe = getattr(self, "_sec_probe", None)           # v2.13: sec_no_room() asks with / without
        if self.extra_views() and (probe if probe is not None else not self.extra_place_sheet()):
            for ri, run in enumerate(self.level_runs_of(levels)):
                for b_ in self.run_extra_boxes(run, main_scale, tpls):
                    boxes.append(b_)
                    runs.append(ri)
        return boxes, runs

    def fit_tpls(self):
        if "tpls" not in self.pv_cache:
            self.pv_cache["tpls"] = core.template_map(self.doc)
        return self.pv_cache["tpls"]

    def group_cells(self, levels):
        """(plan cell sizes, columns, stacked section sizes, their run indexes) of one sheet:
        one row per level of plan views; the sections per run of levels stacked at the right
        (next to the plans only); the same the run lays out."""
        main_scale = self.scale() or 50
        tpls = self.fit_tpls()
        src = self.base_callout()
        if src is not None:
            cb = src.CropBox
            mw, mh = (cb.Max.X - cb.Min.X) * core.FT, (cb.Max.Y - cb.Min.Y) * core.FT
        else:
            mw, mh = 5000.0, 4000.0
        rec_sizes = []
        for r in self.recipe():
            s = main_scale
            if r[1] and r[1] in tpls:
                try:
                    s = tpls[r[1]].Scale or main_scale
                except Exception:
                    pass
            rec_sizes.append((mw / s, mh / s))
        n_cols = max(1, len(rec_sizes))
        cells = []
        for li in range(len(levels)):
            cells.extend(rec_sizes)
        boxes, runs = self.stack_boxes(levels, main_scale, tpls)
        return cells, n_cols, [(w, h) for lab, w, h in boxes], runs

    def group_fits(self, levels):
        cells, n_cols, s_sizes, s_runs = self.group_cells(levels)
        d = core.DEFAULTS
        a = getattr(self, "area", None) or core.DEFAULT_AREA     # step 3 may not be built yet
        mg, gap = float(d["margin_mm"]), float(d["gap_mm"])
        title_h, annot = float(d["title_mm"]), float(d["annot_mm"])
        # v2.13.1: the same cell packing as the run (plans one level per row group, sections as cells,
        # the side column measured by the preview kept free at the right)
        W = a[2] - a[0] - 2 * mg
        H = a[3] - a[1] - 2 * mg
        side_w = float(getattr(self, "last_side_w", 0.0) or 0.0)
        if side_w:
            W -= side_w + gap
        # 2026-11-11: plans keep the annotation margin (dims / tags added later); None = 10 mm as before
        m = self.margin_mm()
        room_v = max(annot, m) if m is not None else annot
        groups = []
        for i in range(0, len(cells), max(1, n_cols)):
            groups.append([(("v", i + j), w + 2 * room_v, h + 2 * room_v + title_h)
                           for j, (w, h) in enumerate(cells[i:i + max(1, n_cols)])])
        for k, (w, h) in enumerate(s_sizes):
            groups.append([(("e", k), w + 2 * annot, h + 2 * annot + title_h)])
        if not groups:
            return True
        return core.cell_pack(groups, W, H, gap)["fits"]

    def auto_k(self, t):
        """Most levels per sheet that still fit (at least 1)."""
        key = (repr([lr["level"].Name for lr in t]), repr(self.recipe()), self.scale(), self.extra_count(),
               repr(self.extra_views_job()), self.extra_place, self.margin_mm(),
               getattr(self, "last_side_w", 0.0), repr(getattr(self, "area", None)), self.base_callout_raw().Id.Value
               if self.base_callout_raw() is not None else 0)
        if self._auto_key == key:
            return self._auto_k
        k = 1
        for n in range(len(t), 0, -1):
            ok = True                       # every sheet of this split must fit (runs differ per sheet)
            for i in range(0, len(t), n):
                if not self.group_fits(t[i:i + n]):
                    ok = False
                    break
            if ok:
                k = n
                break
        self._auto_key, self._auto_k = key, k
        return k

    def planned_sheets(self):
        """{"plan": [(number, name)] one per group, "sec": [(number, name)] or []} (several levels).
        Numbers: with ISO the next free ones in order, else the typed number counted on."""
        groups = self.level_groups()
        n_g = len(groups)
        sec = self.extra_place_sheet()
        total = n_g * (2 if sec else 1)
        first = text_of(self.tb_number)
        nums = []
        gap = self.nm_gap()                 # v2.9: numbers left free after each sheet
        if self.iso_on and self.iso_folder:
            taken = list(self.existing_numbers)
            for i in range(total):
                n = nm.next_sheet_number(taken, self.iso_stage, self.iso_folder)
                taken.append(n)
                nums.append(n)
                for k in range(1, gap + 1):
                    b = core.bump_number(n, k)
                    if b:
                        taken.append(b)
        else:
            rest = core.gap_numbers(core.bump_number(first, 1 + gap), total - 1, gap,
                                    self.existing_numbers) if core.bump_number(first, 0) else []
            for i in range(total):
                if i == 0:
                    nums.append(first)
                elif rest:
                    nums.append(rest[i - 1] if i - 1 < len(rest) else u"")
                else:
                    nums.append(core.bump_number(first, i) or u"")
        name = text_of(self.tb_name)
        plan, secs = [], []
        pat = self.nm_on()
        for gi, grp in enumerate(groups):
            rng = core.level_range_text([lr["level"].Name for lr in grp]) if (n_g > 1 and grp) else u""
            # v2.9: with the name pattern, each sheet is named from its own levels
            pname = self.nm_name(grp) if (pat and grp) else (u"%s %s" % (name, rng)).strip()
            plan.append((nums[gi], pname))
            if sec:
                # sections sheet: the plan name + " - " + section word (Cần xác nhận lại)
                secs.append((nums[n_g + gi], (u"%s - %s" % (pname, core.SECTION_WORD)) if pat else
                             (u"%s - %s %s" % (name, core.SECTION_WORD, rng)).strip()))
        return {"plan": plan, "sec": secs}

    def several_sheets(self):
        return self.multi() and (len(self.level_groups()) > 1 or self.extra_place_sheet())

    def sheets_text(self):
        """One line per planned sheet (step 3 list and the summary)."""
        plan = self.planned_sheets()
        lines = [u"%s   %s" % (n, nm_) for n, nm_ in plan["plan"]]
        lines += [u"%s   %s" % (n, nm_) for n, nm_ in plan["sec"]]
        return u"\n".join(lines)

    def refresh_split(self):
        """Step 2: the level chips with the cuts between them, and how many sheets that makes."""
        if not getattr(self, "cut_panel", None):
            return
        L = self.lang
        self.split_box.Visibility = Visibility.Visible if self.multi() else Visibility.Collapsed
        self.cut_panel.Children.Clear()
        if not self.multi():
            return
        groups = self.level_groups()
        t = [lr for grp in groups for lr in grp]
        cut_after = self.cuts_of(groups)
        for i, lr in enumerate(t):
            chip = Border()
            chip.CornerRadius = CornerRadius(10)
            chip.Padding = Thickness(9, 2, 9, 2)
            chip.Margin = Thickness(0, 3, 0, 3)
            chip.Background = C["accent_bg"]
            chip.BorderBrush = C["accent"]
            chip.BorderThickness = Thickness(1)
            chip.Child = label(lr["level"].Name, colour="accent")
            self.cut_panel.Children.Add(chip)
            if i < len(t) - 1:
                name = lr["level"].Name
                cut = name in cut_after
                knife = button(u"┃" if cut else u"·", self.make_cut_handler(name), link=True)
                knife.Foreground = C["red"] if cut else C["muted"]
                knife.FontWeight = FontWeights.Bold
                knife.Padding = Thickness(7, 1, 7, 1)
                knife.ToolTip = T(L, "wz4_cut_tip")
                self.cut_panel.Children.Add(knife)
        self.lb_split.Text = T(L, "wz4_sheets", len(groups))

    def make_cut_handler(self, name):
        def h(sender, args):
            self.cut_clicked(name)
        return h

    @safe
    def cut_clicked(self, name):
        if self.split_mode != "hand":
            # start from the cuts shown now, then toggle this one
            self.cuts = self.cuts_of(self.level_groups())
            self.split_mode = "hand"
            self._split_busy = True
            try:
                self.cb_split.SelectedIndex = self.split_index()
            finally:
                self._split_busy = False
        if name in self.cuts:
            self.cuts.discard(name)
        else:
            self.cuts.add(name)
        self.page = 0
        self.refresh_split()
        self.refresh_live()

    @safe
    def split_changed(self, sender, args):
        if self._split_busy or not self.ready:
            return
        i = self.cb_split.SelectedIndex
        if i == 9:
            if self.split_mode != "hand":
                self.cuts = self.cuts_of(self.level_groups())
            self.split_mode = "hand"
        elif 1 <= i <= 8:
            self.split_mode = i
        else:
            self.split_mode = "auto"
        self.page = 0
        self.refresh_split()
        self.refresh_live()

    @safe
    def place_next_click(self, sender, args):
        self.extra_place = "next"
        self.paint_place()
        self.refresh_split()
        self.refresh_live()

    @safe
    def place_sheet_click(self, sender, args):
        self.extra_place = "sheet"
        self.paint_place()
        self.refresh_split()
        self.refresh_live()

    def paint_place(self):
        if not getattr(self, "place_row", None):
            return
        self.place_row.Visibility = Visibility.Visible if (self.multi() and self.ck_extra.IsChecked) else Visibility.Collapsed
        seg_paint([(self.bt_place_next, self.extra_place != "sheet"), (self.bt_place_sheet, self.extra_place == "sheet")])

    def paint_sheets_list(self):
        """Step 3: the list of sheets this run makes, shown only when it makes more than one.
        Never raises (a list that can't be worked out yet just stays empty)."""
        if not getattr(self, "lb_sheets", None):
            return
        txt = u""
        try:
            if self.several_sheets():
                txt = T(self.lang, "wz4_list") + u"\n" + self.sheets_text()
        except Exception:
            import traceback
            LAST_ERROR.append(traceback.format_exc())
            txt = u""
        self.lb_sheets.Text = txt
        self.lb_sheets.Visibility = Visibility.Visible if txt else Visibility.Collapsed

    @safe
    def page_prev_click(self, sender, args):
        self.page = max(0, self.page - 1)
        self.refresh_live()

    @safe
    def page_next_click(self, sender, args):
        self.page = min(len(self.level_groups()) - 1, self.page + 1)
        self.refresh_live()

    # hooks for the layout preview / live panel (it measures the sheet being shown)
    def preview_sheets(self):
        """Labels of the sheets of the split for the big preview's picker (None = one sheet).
        Picking one sets self.page; an arrangement saved there is used by every sheet."""
        try:
            groups = self.level_groups() if self.multi() else []
            if len(groups) < 2:
                return None
            plan = self.planned_sheets()["plan"]
            out = []
            for i in range(len(groups)):
                num, name = plan[i] if i < len(plan) else (u"", u"")
                out.append(u"%d / %d   %s   %s" % (i + 1, len(groups), num, name))
            return out
        except Exception:
            import traceback
            LAST_ERROR.append(traceback.format_exc())
            return None

    def preview_rows(self):
        """(levels on the shown sheet, recipe rows, columns) when the views go in one row per level."""
        if not self.multi() or self.layout:
            return None
        lv = self.page_levels()
        if len(lv) < 2:
            return None
        n_rec = len(self.recipe())
        return (len(lv), n_rec, n_rec)

    def preview_extras(self, main_scale, tpls):
        """[(key, label, w, h, run index)] of the sections / elevations on the shown sheet
        (several levels: one per run of levels next to each other, stacked), None = the usual
        one-level way."""
        if not self.multi():
            return None
        boxes, runs = self.stack_boxes(self.page_levels(), main_scale, tpls)
        out = []
        for k in range(len(boxes)):
            lab, w, h = boxes[k]
            out.append(("extra:%d" % k, lab, w, h, runs[k]))
        return out

    # ------------------------------------------------------------------ v2.3 presets
    def fill_presets(self):
        self.preset_names = self.presets.names()
        self._preset_busy = True
        self.cb_preset.ItemsSource = [T(self.lang, "preset_none")] + self.preset_names
        cur = self.presets.current()
        self.cb_preset.SelectedIndex = 1 + self.preset_names.index(cur) if cur in self.preset_names else 0
        self._preset_busy = False

    @safe
    def preset_picked(self, sender, args):
        if self._preset_busy or not self.ready:
            return
        i = self.cb_preset.SelectedIndex
        if 1 <= i <= len(self.preset_names) and self.presets.apply(self.preset_names[i - 1]):
            self.choice = "reload"          # the button script reopens the window with the preset
            self.Close()

    @safe
    def preset_save_click(self, sender, args):
        from pyrevit import forms
        L = self.lang
        name = (forms.ask_for_string(default=u"", prompt=T(L, "preset_ask"), title=u"Dàn trang hoàn thiện") or u"").strip()
        if not name:
            return
        self.presets.save(name, self.settings_now())
        self.fill_presets()
        self.status(T(L, "preset_saved", name))

    @safe
    def preset_del_click(self, sender, args):
        from pyrevit import forms
        L = self.lang
        i = self.cb_preset.SelectedIndex
        if not (1 <= i <= len(self.preset_names)):
            self.status(T(L, "preset_pick_first"), True)
            return
        name = self.preset_names[i - 1]
        if forms.alert(T(L, "preset_del_ask", name), title=u"Dàn trang hoàn thiện", yes=True, no=True):
            self.presets.delete(name)
            self.fill_presets()
            self.status(T(L, "preset_deleted", name))

    def settings_now(self):
        """The window's setup as remembered keys (what a preset keeps): views, templates, view types,
        scale, title block, side column, sections / elevations settings, ISO stage / folder. Never the
        sheet number, callout, levels or an existing sheet."""
        L = self.lang
        legends = self.side_values("legend")[0]
        scheds = self.side_values("sched")[0]
        loc_i = self.cb_loc_tpl.SelectedIndex
        rows, ticks = [], []
        for ui in self.vrow_ui:
            s = text_of(ui["sfx"])
            if not s:
                continue
            kind = "ceiling" if ui["kind"].SelectedIndex == 1 else "plan"
            i = ui["tpl"].SelectedIndex
            names = ui.get("tpl_names") or []
            rows.append([s, names[i - 1] if 1 <= i <= len(names) else u"", kind, ui["vtype"]])
            ticks.append(bool(ui["on"]))
        return {"wz_mode": self.mode, "scale": self.scale() or core.DEFAULTS["scale"],
                "titleblock": self.cb_tb.SelectedItem or u"",
                "crop_pattern": self.crop_choice() or u"", "viewport_type": self.vp_choice(),
                "host_floor": self.host_choice("floor"), "host_ceiling": self.host_choice("ceiling"),
                "loc_on": bool(self.ck_loc.IsChecked), "loc_tpl": self.plan_t[loc_i - 1] if loc_i >= 1 else u"",
                "legend": legends[0] if legends else u"", "schedule": scheds[0] if scheds else u"",
                "legends": legends, "schedules": scheds,
                "val_gd": u"" if self.iso_on else text_of(self.cb_gd),
                "val_tm": u"" if self.iso_on else text_of(self.cb_tm),
                "view_rows": rows, "wz_ticks": ticks, "extra_settings": self.extra_settings,
                "wz_iso": bool(self.iso_on), "wz_stage": self.iso_stage, "wz_folder": self.iso_folder,
                "wz_loc_kind": self.loc_kind, "wz_keyplan": self.loc_keyplan_raw() or u"",
                "wz_mark_shape": self.mark_shape, "wz_mark_label": bool(self.ck_mark_label.IsChecked),
                "wz_mark_fill": self.cb_mfill.SelectedItem or u"",
                "wz_mark_line": self.cb_mline.SelectedItem or u"",
                "annot_margin_mm": self.margin_mm(),        # 2026-11-11 (None = off)
                "tpl_scale_copy": self.tpl_copy_on(),       # 2026-11-11
                "trim_grids": self.trim_on(),               # 2026-11-17
                "grid_trim_mm": self.remembered("grid_trim_mm", None),
                "wz_split": self.split_mode if self.split_mode != "hand" else "auto",   # cuts belong to levels
                "wz_extra_place": self.extra_place,
                "nm_on": self.nm_on(), "nm_mid": text_of(self.tb_nm_mid) if hasattr(self, "tb_nm_mid") else
                core.NAME_MID_DEFAULT, "nm_gap": self.nm_gap(),
                "nm_type": text_of(self.tb_nm_type) if hasattr(self, "tb_nm_type") else u""}

    @safe
    def create_click(self, sender, args):
        for st in (2, 3):
            bad = self.check(st)
            if bad:
                self.step = st
                self.show_step()
                self.status(bad, True)
                return
        self.show_layout_state()
        self.job = self.build_job()
        self.jobs = self.build_jobs(self.job)
        self.finish_setup()                 # v2.6.1: a preset being set up keeps these choices
        self.choice = "create"
        self.Close()

    def build_jobs(self, job):
        """v2.4: several levels split into sheets -> one job per sheet (same settings; its levels,
        number, name; sections made on every level, next to the plans or on their own sheet).
        One sheet otherwise: [job] unchanged."""
        if not self.multi():
            return [job]
        plan = self.planned_sheets()
        groups = self.level_groups()
        ev = self.extra_views_job()
        out = []
        for gi, grp in enumerate(groups):
            j = dict(job)
            j["levels"], _ = self.levels_job(grp)
            num, name = plan["plan"][gi]
            j["sheet_number"], j["sheet_name"] = num, name
            j["batch_numbers"] = [n_ for n_, x_ in plan["plan"] + plan["sec"]]     # v2.13.1
            if ev:
                j["extra_views"] = ev
                j["extra_per_level"] = True
                j["extra_runs"] = self.job_runs(grp)     # one continuous cut per run of levels
                if plan["sec"]:
                    s_num, s_name = plan["sec"][gi]
                    j["extra_sheet"] = {"sheet_number": s_num, "sheet_name": s_name}
            out.append(j)
        return out

    def build_job(self):
        L = self.lang
        tb = self.selected_titleblock()
        legends = self.side_values("legend")[0]
        scheds = self.side_values("sched")[0]
        loc_i = self.cb_loc_tpl.SelectedIndex
        loc_tpl = self.plan_t[loc_i - 1] if loc_i >= 1 else u""
        params = {P_GD: text_of(self.cb_gd), P_TM: text_of(self.cb_tm), P_STT: text_of(self.tb_stt)}
        rec = self.recipe()
        job = {"lang": L, "count": 0, "recipe": rec, "scale": self.scale(),
               "sheet_number": text_of(self.tb_number), "sheet_name": text_of(self.tb_name),
               "sheet_params": params, "crop_pattern": self.crop_choice(),
               "host_floor": self.host_choice("floor"), "host_ceiling": self.host_choice("ceiling"),
               "titleblock_id": int(tb.Id.Value), "area_mm": self.area, "viewport_type": self.vp_choice(),
               "location": self.loc_on(), "location_template": loc_tpl,
               "legends": legends, "schedules": scheds, "layout": self.layout,
               "annot_margin_mm": self.margin_mm(),         # 2026-11-11 annotation margin (None = off)
               "tpl_scale_copy": self.tpl_copy_on(),        # 2026-11-11 copy scale-locking templates
               "trim_grids": self.trim_on(),                # 2026-11-17 grids cut past the border
               "grid_trim_mm": self.remembered("grid_trim_mm", None)}
        sh = self.picked_sheet()
        if sh is not None:
            job["sheet_id"] = int(sh.Id.Value)
        if self.loc_on() and self.loc_kind == "keyplan":
            job.update({"location_kind": "keyplan", "keyplan": self.loc_keyplan_raw() or u"",
                        "mark": self.mark_style(), "mark_shape": self.mark_shape,
                        "mark_label": bool(self.ck_mark_label.IsChecked),
                        "mark_fill": self.cb_mfill.SelectedItem or u"", "mark_line": self.cb_mline.SelectedItem or u""})
        co = self.base_callout_raw()
        if self.multi():
            job["levels"], _ = self.levels_job()
            job["level_labels"] = self.level_labels_job()       # v2.12
        else:
            job["callout_id"] = int(co.Id.Value)
        ev = self.extra_views()
        if ev:
            job["extra_views"] = ev
        # remembered for next time: the setup (same keys a preset keeps) + this sheet's own choices
        self.remember = self.settings_now()
        self.remember.update({
            "lang": L, "wz_batch": False, "last_callout": int(co.Id.Value),
            "wz_ui": getattr(self, "ui_mode", "info"),
            "wz_levels": [lr["level"].Name for lr in self.ticked_levels()] if self.multi() else [],
            "wz_cuts": sorted(self.cuts) if self.split_mode == "hand" else [],
            "wz_split": self.split_mode,        # a preset keeps "auto" for hand cuts; this run keeps "hand"
            "wz_sheet_mode": self.sheet_mode, "wz_sheet_id": int(sh.Id.Value) if sh is not None else 0})
        return job
