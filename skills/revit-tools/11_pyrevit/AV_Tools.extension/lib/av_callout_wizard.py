# -*- coding: utf-8 -*-
"""
Callout - window for apartments, lift cores and stairs (v0.1, 2026-10-31)
=========================================================================
Sketch agreed with the user 2026-10-31 (13_callout-can-ho/README.md, "Planned: stairs and lift
cores"); built to references/03_tool-ui-direction.md. One window:
  Make: Apartments / Cores / Stairs (chips) · On plan · Margin (one for all) · Auto-name (patterns)
  list of what was found (tick, kind, name editable in place, size) · live picture of the plan
  folded: Names (patterns), View settings (view type, scale, template for cores + stairs),
  Apartments (area plan, offset, view type, scale).
READ-ONLY: nothing changes here. After ShowDialog: .choice = "create" with .job and .remember.
Every handler is wrapped (`safe`). Only element kinds already proven in Revit 2027 are used
(Border, TextBlock, StackPanel, Button, ComboBox, TextBox, CheckBox, ScrollViewer, DockPanel,
Canvas). No variable name is reused for two window parts (a reused name closed Revit 3 times on
2026-10-29). IronPython 2.7, WPF built in code.
"""
from pyrevit.api import DB
from System import Uri
from System.Windows import (Window, Thickness, WindowStartupLocation, ResizeMode, HorizontalAlignment,
                            VerticalAlignment, TextWrapping, FontWeights, SystemParameters, Visibility,
                            CornerRadius)
from System.Windows.Controls import (TextBlock, StackPanel, Orientation, Button, ComboBox, TextBox, CheckBox,
                                     ScrollViewer, ScrollBarVisibility, DockPanel, Dock, Border, Canvas, Image)
from System.Windows.Media import SolidColorBrush, Color, Brushes, FontFamily
from System.Windows.Media.Imaging import BitmapImage
from System.Windows.Input import Cursors

import av_callout_core as core
import av_callout_can_ho as apt

LAST_ERROR = []
PIC_W = 230.0
SCALES = [20, 25, 30, 35, 50, 65, 75, 100]

TX = {
    "title": (u"Callout", u"Callout"),
    "lang": (u"Language:", u"Ngôn ngữ:"),
    "make": (u"Make", u"Tạo"),
    "k_apt": (u"Apartments", u"Căn hộ"),
    "k_core": (u"Cores", u"Lõi thang"),
    "k_stair": (u"Stairs", u"Thang bộ"),
    "k_room": (u"Technical rooms", u"Phòng kỹ thuật"),
    "kind_room": (u"Room", u"Phòng"),
    "pat_room": (u"Room:", u"Phòng:"),
    "key_room": (u"Technical room callout", u"Callout phòng kỹ thuật"),
    "rooms_in_core": (u"Include rooms inside cores", u"Gồm cả phòng trong lõi"),
    "rooms_names": (u"Rooms", u"Phòng"),
    "rooms_none": (u"No technical room found on these levels.", u"Không thấy phòng kỹ thuật ở các tầng này."),
    "found4": (u"%d core(s) · %d stair(s) · %d room(s) · %d apartment(s)", u"%d lõi · %d thang bộ · %d phòng · %d căn hộ"),
    "on_plan": (u"On plan", u"Trên mặt bằng"),
    "margin": (u"Margin", u"Lề"),
    "margin_h": (u"mm past the walls, same for all", u"mm ngoài tường, giống nhau cho tất cả"),
    "auto": (u"Auto-name", u"Tự đặt tên"),
    "auto_h": (u"typed names are kept", u"tên đã gõ được giữ"),
    "f_names": (u"Name patterns", u"Mẫu tên"),
    "f_names_h": (u"{n} {nn} {range} {level}", u"{n} {nn} {range} {level}"),
    "pat_core": (u"Core:", u"Lõi:"),
    "pat_stair": (u"Stair:", u"Thang bộ:"),
    "f_view": (u"View settings", u"Thiết lập view"),
    "f_view_h": (u"cores + stairs: view type, scale, template", u"lõi + thang bộ: kiểu view, tỷ lệ, template"),
    "vtype": (u"View type:", u"Kiểu view:"),
    "parent_type": (u"(same as the plan)", u"(giống mặt bằng)"),
    "scale": (u"Scale 1 :", u"Tỷ lệ 1 :"),
    "tpl": (u"Template:", u"Template:"),
    "none": (u"(none)", u"(không)"),
    "f_apt": (u"Apartments", u"Căn hộ"),
    "f_apt_h": (u"area plan, offset, view type, scale", u"mặt bằng diện tích, offset, kiểu view, tỷ lệ"),
    "area_plan": (u"Area plan:", u"MB diện tích:"),
    "offset": (u"Offset mm:", u"Offset mm:"),
    "no_area_plan": (u"No area plan on this level.", u"Tầng này không có mặt bằng diện tích."),
    "kind_core": (u"Core", u"Lõi"),
    "kind_stair": (u"Stair", u"Thang"),
    "kind_apt": (u"Apt", u"Căn"),
    "dem": (u"+ phòng đệm", u"+ phòng đệm"),
    "found": (u"%d core(s) · %d stair(s) · %d apartment(s)", u"%d lõi · %d thang bộ · %d căn hộ"),
    "this_plan": (u"This plan", u"Mặt bằng này"),
    "create": (u"Create %d callout(s)", u"Tạo %d callout"),
    "cancel": (u"Cancel", u"Huỷ"),
    "v_none": (u"Tick at least one item.", u"Hãy chọn ít nhất một mục."),
    "v_name": (u"Every ticked item needs a name.", u"Mỗi mục đã chọn cần có tên."),
    "v_twice": (u"Name used twice: %s", u"Tên bị trùng: %s"),
    "v_scale": (u"Scale must be a whole number above 0.", u"Tỷ lệ phải là số nguyên lớn hơn 0."),
    "v_margin": (u"Margin must be a number of mm (0 or more).", u"Lề phải là số mm (từ 0 trở lên)."),
    "v_plan": (u"Pick a floor plan.", u"Hãy chọn một mặt bằng."),
    "taken": (u"name exists: will get (2)", u"tên đã có: sẽ thêm (2)"),
    "key_core": (u"Core callout", u"Callout lõi thang"),
    "key_stair": (u"Stair callout", u"Callout thang bộ"),
    "key_apt": (u"Apartment callout", u"Callout căn hộ"),
    "reading": (u"Reading the plan…", u"Đang đọc mặt bằng…"),
    "many": (u"Many levels", u"Nhiều tầng"),
    "many_from": (u"from", u"từ"),
    "many_to": (u"to", u"đến"),
    "many_h": (u"stairs: one per storey-height run; cores: one per layout. About 20 s per level to read.",
               u"thang bộ: một callout cho mỗi dãy tầng cùng chiều cao; lõi: một callout cho mỗi bố trí. Đọc khoảng 20 giây mỗi tầng."),
    "levels_n": (u"%d levels", u"%d tầng"),
    "place_on": (u"Place on", u"Đặt trên"),
    "set_auto": (u"(the plan named like each level)", u"(mặt bằng mang tên của từng tầng)"),
    "set_n": (u"%s   · %d levels", u"%s   · %d tầng"),
    "set_missing": (u"No plan '%s' on %s: used '%s'.", u"Không có mặt bằng '%s' ở %s: dùng '%s'."),
    "set_new": (u"New set… (made on Create)", u"Bộ mới… (tạo khi bấm Tạo)"),
    "ns_pat": (u"Name", u"Tên"),
    "ns_vt": (u"View type", u"Kiểu view"),
    "v_ns_many": (u"A new set of plans needs 'Many levels'.", u"Bộ mặt bằng mới cần chọn 'Nhiều tầng'."),
    "v_ns_pat": (u"The new set's name needs {level} (e.g. MB CALLOUT {level}).", u"Tên bộ mới cần có {level} (vd. MB CALLOUT {level})."),
    "v_ns_vt": (u"Pick a view type for the new set.", u"Hãy chọn kiểu view cho bộ mới."),
}


def T(lang, key, *args):
    pair = TX.get(key)
    if pair is None:
        return key
    s = pair[1] if lang == "vi" else pair[0]
    return s % args if args else s


def _rgb(h):
    return SolidColorBrush(Color.FromRgb(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)))


C = {"accent": _rgb("1E6FD0"), "accent_bg": _rgb("E6F1FB"), "border": _rgb("D0D5DB"), "text2": _rgb("5F6B7A"),
     "muted": _rgb("9AA3AE"), "surface": _rgb("F6F7F9"), "white": Brushes.White, "red": _rgb("D32F2F"),
     "green": _rgb("2E7D32"), "green_bg": _rgb("EAF3DE"), "orange": _rgb("BA7517"), "orange_bg": _rgb("FAEEDA"),
     "blue_bg": _rgb("E6F1FB"), "purple": _rgb("534AB7"), "purple_bg": _rgb("EEEDFE")}
KIND_COL = {"core": ("green", "green_bg"), "stair": ("orange", "orange_bg"), "apt": ("accent", "blue_bg"),
            "room": ("purple", "purple_bg")}
KIND_KEY = {"apt": "k_apt", "core": "k_core", "stair": "k_stair", "room": "k_room"}


def safe(fn):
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
    row = StackPanel()
    row.Orientation = Orientation.Horizontal
    row.Margin = kw.get("margin", Thickness(0, 3, 0, 3))
    for ctl in ctls:
        if ctl is not None:
            if ctl.Margin == Thickness(0):
                ctl.Margin = Thickness(0, 0, 8, 0)
            row.Children.Add(ctl)
    return row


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


def button(text, handler, primary=False, link=False):
    bt = Button()
    bt.Content = text
    bt.Padding = Thickness(12, 4, 12, 4)
    if primary:
        bt.Background = C["accent"]
        bt.Foreground = C["white"]
        bt.BorderBrush = C["accent"]
        bt.FontWeight = FontWeights.SemiBold
    if link:
        bt.Background = Brushes.Transparent
        bt.BorderThickness = Thickness(0)
        bt.Foreground = Brushes.Black
        bt.Padding = Thickness(2, 1, 2, 1)
        bt.Cursor = Cursors.Hand
    bt.Click += handler
    return bt


def card(child):
    frame = Border()
    frame.BorderBrush = C["border"]
    frame.BorderThickness = Thickness(1)
    frame.CornerRadius = CornerRadius(6)
    frame.Padding = Thickness(10, 6, 10, 6)
    frame.Margin = Thickness(0, 6, 0, 6)
    frame.Background = C["white"]
    frame.Child = child
    return frame


class Fold(object):
    def __init__(self, wz, title, hint, content, is_open=False):
        self.wz, self.title, self.hint, self.content = wz, title, hint, content
        self.open = is_open
        box = StackPanel()
        self.head = button(u"", self.toggle, link=True)
        self.head.HorizontalAlignment = HorizontalAlignment.Left
        box.Children.Add(self.head)
        content.Margin = Thickness(18, 4, 0, 2)
        box.Children.Add(content)
        self.frame = card(box)
        self.show()

    def show(self):
        self.head.Content = (u"▾  " if self.open else u"▸  ") + self.title + u"   " + self.hint
        self.content.Visibility = Visibility.Visible if self.open else Visibility.Collapsed

    def toggle(self, sender, args):
        self.wz.fold_clicked(self)


class CalloutWindow(Window):

    def __init__(self, doc, uidoc, remembered, icon_path=None):
        self.doc, self.uidoc, self.rem = doc, uidoc, remembered
        self.FontFamily = FontFamily("Arial")
        self.choice, self.job, self.remember = None, None, {}
        self.ready = False
        self.lang = remembered("lang", "en")
        if self.lang not in ("en", "vi"):
            self.lang = "en"
        self.icon_path = icon_path
        self.kinds = set(remembered("cw_kinds", None) or ["core", "stair"])
        self.room_skip = set(remembered("cw_room_skip", None) or [])   # 0.14: unticked technical-room names
        self.typed = {}                 # row key -> name typed by the user (kept across refreshes)
        self.rows = []
        self.found_notes = []
        self.load_model()
        self.Title = T(self.lang, "title")
        self.WindowStartupLocation = WindowStartupLocation.CenterScreen
        self.ResizeMode = ResizeMode.CanResize
        self.Background = C["surface"]
        wa = SystemParameters.WorkArea
        self.Width = min(980.0, wa.Width - 40)
        self.Height = min(720.0, wa.Height - 40)
        self.build()
        self.ready = True
        self.refresh_found()

    # ------------------------------------------------------------------ model data
    def load_model(self):
        doc = self.doc
        plans = [v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan)
                 if not v.IsTemplate and not v.IsCallout and v.ViewType == DB.ViewType.FloorPlan
                 and v.GenLevel is not None]
        plans.sort(key=lambda v: (v.GenLevel.Elevation, v.Name))
        self.plans = plans
        act = self.uidoc.ActiveView if self.uidoc is not None else None
        self.plan_i = 0
        last = self.rem("cw_plan", u"")
        for i, v in enumerate(plans):
            if act is not None and v.Id == act.Id:
                self.plan_i = i
                break
        else:
            for i, v in enumerate(plans):
                if v.Name == last:
                    self.plan_i = i
        self.vtypes = core.view_types(doc)
        self.vtype_names = [core.type_name(t) for t in self.vtypes]
        self.templates = [v.Name for v in apt.floor_plan_templates(doc)]
        self.view_names = set(v.Name for v in DB.FilteredElementCollector(doc).OfClass(DB.View))
        self.area_plans = apt.list_area_plans(doc)
        # 0.7: many levels: the levels that have a floor plan, low to high; data read once per level
        have = set(core.iv(v.GenLevel.Id) for v in plans)
        self.many_levels = [l for l in core.levels_low_high(doc) if core.iv(l.Id) in have]
        self.level_cache = {}
        self.plan_sets = core.plan_sets(doc)        # 0.8: [(pattern, n levels)]

    def plan(self):
        i = self.cb_plan.SelectedIndex
        return self.plans[i] if 0 <= i < len(self.plans) else None

    # ------------------------------------------------------------------ frame
    def build(self):
        L, rem = self.lang, self.rem
        root = DockPanel()
        head = DockPanel()
        head.Background = C["white"]
        DockPanel.SetDock(head, Dock.Top)
        lang_row = hrow(label(T(L, "lang"), colour="text2"), margin=Thickness(0, 8, 14, 8))
        self.cb_lang = combo([u"English", u"Tiếng Việt"], 105)
        self.cb_lang.SelectedIndex = 1 if L == "vi" else 0
        self.cb_lang.SelectionChanged += self.lang_changed
        lang_row.Children.Add(self.cb_lang)
        DockPanel.SetDock(lang_row, Dock.Right)
        head.Children.Add(lang_row)
        title_row = hrow(margin=Thickness(14, 8, 0, 8))
        if self.icon_path:
            try:
                img = Image()
                img.Source = BitmapImage(Uri(self.icon_path))
                img.Width = 24
                img.Height = 24
                title_row.Children.Add(img)
            except Exception:
                pass
        title_row.Children.Add(label(T(L, "title"), bold=True, size=15))
        head.Children.Add(title_row)
        root.Children.Add(head)

        bottom = DockPanel()
        bottom.Background = C["white"]
        DockPanel.SetDock(bottom, Dock.Bottom)
        bts = StackPanel()
        bts.Orientation = Orientation.Horizontal
        bts.Margin = Thickness(0, 8, 14, 8)
        DockPanel.SetDock(bts, Dock.Right)
        self.bt_cancel = button(T(L, "cancel"), self.cancel_click)
        self.bt_create = button(T(L, "create", 0), self.create_click, primary=True)
        self.bt_cancel.Margin = Thickness(8, 0, 0, 0)
        self.bt_create.Margin = Thickness(8, 0, 0, 0)
        bts.Children.Add(self.bt_cancel)
        bts.Children.Add(self.bt_create)
        bottom.Children.Add(bts)
        self.lb_status = label(u"", wrap=True)
        self.lb_status.Margin = Thickness(14, 8, 8, 8)
        bottom.Children.Add(self.lb_status)
        root.Children.Add(bottom)

        side = self.build_picture()
        DockPanel.SetDock(side, Dock.Right)
        root.Children.Add(side)

        body = StackPanel()
        W = 110
        # make: chips
        self.chip = {}
        chips_row = hrow(label(T(L, "make"), colour="text2", width=W))
        for kind in ("apt", "core", "stair", "room"):
            ch = button(T(L, KIND_KEY[kind]), self.make_chip_handler(kind))
            ch.Margin = Thickness(0, 0, 6, 0)
            self.chip[kind] = ch
            chips_row.Children.Add(ch)
        body.Children.Add(chips_row)
        # 0.14: technical rooms: which names, and whether rooms inside a core callout count
        self.room_panel = StackPanel()
        self.ck_in_core = CheckBox()
        self.ck_in_core.Content = T(L, "rooms_in_core")
        self.ck_in_core.IsChecked = bool(rem("cw_room_in_core", False))
        self.ck_in_core.VerticalAlignment = VerticalAlignment.Center
        self.ck_in_core.Checked += self.room_opts_changed
        self.ck_in_core.Unchecked += self.room_opts_changed
        self.room_panel.Children.Add(hrow(label(T(L, "rooms_names"), colour="text2", width=W), self.ck_in_core))
        self.room_names_box = StackPanel()
        self.room_names_box.Margin = Thickness(W, 0, 0, 4)
        self.room_panel.Children.Add(self.room_names_box)
        body.Children.Add(self.room_panel)
        self.cb_plan = combo([u"%s  ·  %s" % (v.Name, v.GenLevel.Name) for v in self.plans], 420)
        self.cb_plan.SelectedIndex = self.plan_i if self.plans else -1
        self.cb_plan.SelectionChanged += self.plan_changed
        body.Children.Add(hrow(label(T(L, "on_plan"), colour="text2", width=W), self.cb_plan))
        # 0.7: many levels (from / to); the plan above sets the view type of the plans used
        self.ck_many = CheckBox()
        self.ck_many.Content = T(L, "many")
        self.ck_many.IsChecked = False      # always starts off: reading many levels takes minutes
        self.ck_many.VerticalAlignment = VerticalAlignment.Center
        self.ck_many.Checked += self.many_changed
        self.ck_many.Unchecked += self.many_changed
        lv_names = [l.Name for l in self.many_levels]
        self.cb_from = combo(lv_names, 140)
        self.cb_to = combo(lv_names, 140)
        p0 = self.plans[self.plan_i] if self.plans else None
        i0 = 0
        for i, l in enumerate(self.many_levels):
            if p0 is not None and l.Id == p0.GenLevel.Id:
                i0 = i
        self.cb_from.SelectedIndex = i0 if lv_names else -1
        self.cb_to.SelectedIndex = len(lv_names) - 1 if lv_names else -1
        self.cb_from.SelectionChanged += self.many_changed
        self.cb_to.SelectionChanged += self.many_changed
        body.Children.Add(hrow(label(u"", width=W), self.ck_many, label(T(L, "many_from"), colour="text2"),
                               self.cb_from, label(T(L, "many_to"), colour="text2"), self.cb_to))
        body.Children.Add(hrow(label(u"", width=W), label(T(L, "many_h"), colour="text2", wrap=True)))
        # 0.8: which set of plans the callouts go on (many levels)
        self.cb_set = combo([T(L, "set_auto")] + [T(L, "set_n", p, n) for p, n in self.plan_sets] +
                            [T(L, "set_new")], 420)
        self.cb_set.SelectedIndex = 0
        last_set = rem("cw_set", u"")
        for i, (p, n) in enumerate(self.plan_sets):
            if p == last_set:
                self.cb_set.SelectedIndex = i + 1
        if last_set == u"*new*":
            self.cb_set.SelectedIndex = len(self.plan_sets) + 1
        self.cb_set.SelectionChanged += self.set_changed
        body.Children.Add(hrow(label(T(L, "place_on"), colour="text2", width=W), self.cb_set))
        # 0.9: a brand-new set of plans: name pattern, view type, template (made on Create)
        self.tb_ns_pat = textbox(rem("cw_ns_pat", u"MB CALLOUT {level}"), 220)
        self.fp_types = [t for t in self.vtypes if t.ViewFamily == DB.ViewFamily.FloorPlan]
        self.cb_ns_vt = combo([core.type_name(t) for t in self.fp_types], 180)
        self.cb_ns_vt.SelectedIndex = 0 if self.fp_types else -1
        want_vt = rem("cw_ns_vt", u"")
        for i, t in enumerate(self.fp_types):
            if want_vt and core.type_name(t) == want_vt:      # (P5 has a floor plan type with no name)
                self.cb_ns_vt.SelectedIndex = i
        self.cb_ns_tpl = combo([T(L, "none")] + self.templates, 220)
        self.cb_ns_tpl.SelectedIndex = 0
        last_nt = rem("cw_ns_tpl", u"")
        if last_nt in self.templates:
            self.cb_ns_tpl.SelectedIndex = 1 + self.templates.index(last_nt)
        self.row_ns = hrow(label(u"", width=W), label(T(L, "ns_pat"), colour="text2"), self.tb_ns_pat,
                           label(T(L, "ns_vt"), colour="text2"), self.cb_ns_vt,
                           label(T(L, "tpl"), colour="text2"), self.cb_ns_tpl)
        body.Children.Add(self.row_ns)
        self.row_ns.Visibility = Visibility.Visible if self.new_set_on() else Visibility.Collapsed
        self.tb_margin = textbox(u"%s" % rem("cw_margin", int(core.MARGIN_MM)), 60)
        self.tb_margin.LostFocus += self.margin_changed
        body.Children.Add(hrow(label(T(L, "margin"), colour="text2", width=W), self.tb_margin,
                               label(T(L, "margin_h"), colour="text2")))
        self.ck_auto = CheckBox()
        self.ck_auto.Content = T(L, "auto")
        self.ck_auto.IsChecked = bool(rem("cw_auto", True))
        self.ck_auto.VerticalAlignment = VerticalAlignment.Center
        self.ck_auto.Checked += self.auto_changed
        self.ck_auto.Unchecked += self.auto_changed
        body.Children.Add(hrow(label(u"", width=W), self.ck_auto, label(T(L, "auto_h"), colour="text2")))

        # the list
        self.list_box = StackPanel()
        list_card = card(self.list_box)
        body.Children.Add(list_card)

        # folds
        names_p = StackPanel()
        self.tb_pat_core = textbox(rem("cw_pat_core", core.DEFAULTS["pattern_core"]), 300)
        self.tb_pat_stair = textbox(rem("cw_pat_stair", core.DEFAULTS["pattern_stair"]), 300)
        self.tb_pat_room = textbox(rem("cw_pat_room", core.DEFAULTS["pattern_room"]), 300)
        self.tb_pat_core.LostFocus += self.pattern_changed
        self.tb_pat_stair.LostFocus += self.pattern_changed
        self.tb_pat_room.LostFocus += self.pattern_changed
        names_p.Children.Add(hrow(label(T(L, "pat_core"), colour="text2", width=80), self.tb_pat_core))
        names_p.Children.Add(hrow(label(T(L, "pat_stair"), colour="text2", width=80), self.tb_pat_stair))
        names_p.Children.Add(hrow(label(T(L, "pat_room"), colour="text2", width=80), self.tb_pat_room))
        changed = (self.tb_pat_core.Text != core.DEFAULTS["pattern_core"] or
                   self.tb_pat_stair.Text != core.DEFAULTS["pattern_stair"] or
                   self.tb_pat_room.Text != core.DEFAULTS["pattern_room"])
        self.fold_names = Fold(self, T(L, "f_names"), T(L, "f_names_h"), names_p, changed)
        body.Children.Add(self.fold_names.frame)

        view_p = StackPanel()
        self.cb_vtype = combo([T(L, "parent_type")] + self.vtype_names, 300)
        last_vt = rem("cw_vtype", u"")
        if last_vt in self.vtype_names:
            self.cb_vtype.SelectedIndex = 1 + self.vtype_names.index(last_vt)
        view_p.Children.Add(hrow(label(T(L, "vtype"), colour="text2", width=80), self.cb_vtype))
        self.cb_scale = combo([u"%d" % s for s in SCALES], 80, editable=True)
        self.cb_scale.Text = u"%s" % rem("cw_scale", 50)
        view_p.Children.Add(hrow(label(T(L, "scale"), colour="text2", width=80), self.cb_scale))
        self.cb_tpl = combo([T(L, "none")] + self.templates, 300)
        last_tp = rem("cw_tpl", u"")
        if last_tp in self.templates:
            self.cb_tpl.SelectedIndex = 1 + self.templates.index(last_tp)
        view_p.Children.Add(hrow(label(T(L, "tpl"), colour="text2", width=80), self.cb_tpl))
        self.fold_view = Fold(self, T(L, "f_view"), T(L, "f_view_h"), view_p, bool(last_vt or last_tp))
        body.Children.Add(self.fold_view.frame)

        apt_p = StackPanel()
        self.cb_area = combo([], 300)
        self.cb_area.SelectionChanged += self.area_changed
        apt_p.Children.Add(hrow(label(T(L, "area_plan"), colour="text2", width=80), self.cb_area))
        self.cb_offset = combo([u"%d" % o for o in apt.OFFSET_CHOICES], 80)
        try:
            self.cb_offset.SelectedIndex = apt.OFFSET_CHOICES.index(int(rem("offset_mm", 0)))
        except Exception:
            self.cb_offset.SelectedIndex = 0
        apt_p.Children.Add(hrow(label(T(L, "offset"), colour="text2", width=80), self.cb_offset))
        self.cb_apt_vtype = combo(self.vtype_names, 300)
        want = rem("view_type", apt.DEFAULTS["view_type"])
        if want in self.vtype_names:
            self.cb_apt_vtype.SelectedIndex = self.vtype_names.index(want)
        apt_p.Children.Add(hrow(label(T(L, "vtype"), colour="text2", width=80), self.cb_apt_vtype))
        self.cb_apt_scale = combo([u"%d" % s for s in SCALES], 80, editable=True)
        self.cb_apt_scale.Text = u"%s" % rem("scale", apt.DEFAULTS["scale"])
        apt_p.Children.Add(hrow(label(T(L, "scale"), colour="text2", width=80), self.cb_apt_scale))
        self.fold_apt = Fold(self, T(L, "f_apt"), T(L, "f_apt_h"), apt_p, False)
        body.Children.Add(self.fold_apt.frame)

        scroller = ScrollViewer()
        scroller.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        scroller.Padding = Thickness(16, 10, 16, 10)
        scroller.Background = C["white"]
        scroller.Content = body
        root.Children.Add(scroller)
        self.Content = root
        self.paint_chips()

    def build_picture(self):
        L = self.lang
        pane = Border()
        pane.Width = PIC_W + 30
        pane.Background = C["surface"]
        pane.BorderBrush = C["border"]
        pane.BorderThickness = Thickness(1, 0, 0, 0)
        pane.Padding = Thickness(14, 12, 14, 12)
        col = StackPanel()
        col.Children.Add(label(T(L, "this_plan"), colour="text2"))
        self.pic = Canvas()
        self.pic.Width = PIC_W
        self.pic.Height = PIC_W
        self.pic.Margin = Thickness(0, 8, 0, 8)
        col.Children.Add(self.pic)
        key_row = hrow(margin=Thickness(0, 2, 0, 0))     # line key: words only on hover
        for glyph, colour, key in ((u"■", "green", "key_core"), (u"■", "orange", "key_stair"),
                                   (u"■", "purple", "key_room"), (u"■", "accent", "key_apt")):
            sample = label(glyph, colour=colour, size=13)
            sample.ToolTip = T(L, key)
            sample.Margin = Thickness(0, 0, 8, 0)
            key_row.Children.Add(sample)
        col.Children.Add(key_row)
        self.lb_found = label(u"", wrap=True)
        self.lb_found.Margin = Thickness(0, 8, 0, 0)
        col.Children.Add(self.lb_found)
        self.lb_notes = label(u"", colour="text2", wrap=True)
        self.lb_notes.Margin = Thickness(0, 6, 0, 0)
        col.Children.Add(self.lb_notes)
        pane.Child = col
        return pane

    def status(self, text, bad=False):
        self.lb_status.Text = text or u""
        self.lb_status.Foreground = C["red"] if bad else C["text2"]

    # ------------------------------------------------------------------ chips
    def make_chip_handler(self, kind):
        def h(sender, args):
            self.chip_clicked(kind)
        return h

    @safe
    def chip_clicked(self, kind):
        if kind in self.kinds:
            self.kinds.discard(kind)
        else:
            self.kinds.add(kind)
        self.paint_chips()
        self.refresh_found()

    def paint_chips(self):
        for kind, ch in self.chip.items():
            on = kind in self.kinds
            ch.Background = C["accent_bg"] if on else C["white"]
            ch.Foreground = C["accent"] if on else Brushes.Black
            ch.BorderBrush = C["accent"] if on else C["border"]
            ch.Content = (u"✓ " if on else u"") + T(self.lang, KIND_KEY[kind])
        self.fold_apt.frame.Visibility = Visibility.Visible if "apt" in self.kinds else Visibility.Collapsed
        self.room_panel.Visibility = Visibility.Visible if "room" in self.kinds else Visibility.Collapsed

    # ------------------------------------------------------------------ technical rooms (0.14)
    def room_opts(self):
        return {"skip": sorted(self.room_skip), "in_core": bool(self.ck_in_core.IsChecked)}

    @safe
    def room_opts_changed(self, sender, args):
        if self.ready:
            self.refresh_found()

    def make_room_name_handler(self, key):
        def h(sender, args):
            self.room_name_clicked(key, sender)
        return h

    @safe
    def room_name_clicked(self, key, ck):
        if ck.IsChecked:
            self.room_skip.discard(key)
        else:
            self.room_skip.add(key)
        if self.ready:
            self.refresh_found()

    def fill_room_names(self, levels):
        """One tick box per technical-room name found on `levels` (with how many), in rows of 3."""
        L = self.lang
        self.room_names_box.Children.Clear()
        names = {}
        for l in levels:
            try:
                rooms = core.read_level(self.doc, l, self.level_cache)["rooms"]
            except Exception:
                rooms = []
            for k, (shown, n) in core.tech_names(rooms).items():
                if k not in names:
                    names[k] = [shown, 0]
                names[k][1] += n
        if not names:
            self.room_names_box.Children.Add(label(T(L, "rooms_none"), colour="text2"))
            return
        row = None
        for i, k in enumerate(sorted(names, key=lambda x: names[x][0].upper())):
            if i % 3 == 0:
                row = hrow(margin=Thickness(0, 1, 0, 1))
                self.room_names_box.Children.Add(row)
            ck = CheckBox()
            ck.Content = u"%s (%d)" % (names[k][0], names[k][1])
            ck.Width = 210
            ck.IsChecked = k not in self.room_skip
            ck.Checked += self.make_room_name_handler(k)
            ck.Unchecked += self.make_room_name_handler(k)
            row.Children.Add(ck)

    # ------------------------------------------------------------------ inputs
    def margin(self):
        try:
            m = float((self.tb_margin.Text or u"").strip())
            return m if m >= 0 else None
        except ValueError:
            return None

    def scale_of(self, cb):
        try:
            s = int((cb.Text or u"").strip())
            return s if s > 0 else None
        except ValueError:
            return None

    @safe
    def plan_changed(self, sender, args):
        if self.ready:
            self.refresh_found()

    @safe
    def many_changed(self, sender, args):
        if self.ready:
            self.refresh_found()

    def many_on(self):
        return bool(getattr(self, "ck_many", None) is not None and self.ck_many.IsChecked)

    def plan_set(self):
        i = self.cb_set.SelectedIndex if getattr(self, "cb_set", None) is not None else 0
        return self.plan_sets[i - 1][0] if 1 <= i <= len(self.plan_sets) else None

    def new_set_on(self):
        return getattr(self, "cb_set", None) is not None and self.cb_set.SelectedIndex == len(self.plan_sets) + 1

    def new_set(self):
        """0.9: {"pattern", "view_type", "template"} of the new set, or None."""
        if not self.new_set_on():
            return None
        vi, ti = self.cb_ns_vt.SelectedIndex, self.cb_ns_tpl.SelectedIndex
        return {"pattern": (self.tb_ns_pat.Text or u"").strip(),
                "view_type": core.type_name(self.fp_types[vi]) if 0 <= vi < len(self.fp_types) else u"",
                "template": self.templates[ti - 1] if ti >= 1 else u""}

    @safe
    def set_changed(self, sender, args):
        self.row_ns.Visibility = Visibility.Visible if self.new_set_on() else Visibility.Collapsed
        if self.ready and not self.new_set_on():
            self.refresh_found()

    def many_range(self):
        a, b = self.cb_from.SelectedIndex, self.cb_to.SelectedIndex
        if a < 0 or b < 0:
            return []
        if a > b:
            a, b = b, a
        return self.many_levels[a:b + 1]

    @safe
    def margin_changed(self, sender, args):
        if self.ready:
            if self.margin() is None:
                self.status(T(self.lang, "v_margin"), True)
                return
            self.refresh_found()

    @safe
    def auto_changed(self, sender, args):
        if self.ready:
            self.fill_names()

    @safe
    def pattern_changed(self, sender, args):
        if self.ready:
            self.fill_names()

    @safe
    def area_changed(self, sender, args):
        if self.ready and not getattr(self, "_filling", False):
            self.refresh_found()

    def fold_clicked(self, fold):
        self._fold(fold)

    @safe
    def _fold(self, fold):
        fold.open = not fold.open
        fold.show()

    # ------------------------------------------------------------------ finding
    def area_plans_here(self):
        p = self.plan()
        if p is None:
            return []
        return [v for v in self.area_plans if v.GenLevel is not None and v.GenLevel.Id == p.GenLevel.Id]   # links too (v1.3)

    def refresh_found(self):
        """Read the plan again (read only) and rebuild the list. Never raises."""
        L = self.lang
        p = self.plan()
        self.found = []
        self.found_notes = []
        try:
            if p is None:
                self.status(T(L, "v_plan"), True)
            else:
                m = self.margin()
                if m is None:
                    m = core.MARGIN_MM
                eng = [k for k in ("core", "stair", "room") if k in self.kinds]
                rooms = self.room_opts() if "room" in self.kinds else None
                if eng and self.many_on():
                    # 0.7: many levels, one item per group of levels, each on its lowest level's plan
                    pat = self.plan_set()
                    plans = core.level_plans(self.doc, p, pat)
                    if pat:                     # levels without a plan of the chosen set: say which plan is used
                        for l in self.many_range():
                            v = plans.get(core.iv(l.Id))
                            if v is not None and core.plan_pattern(v) != pat:
                                self.found_notes.append(T(L, "set_missing", pat, l.Name, v.Name))
                    if rooms is not None:
                        self.fill_room_names(self.many_range())
                    items, notes = core.find_items_levels(self.doc, self.many_range(), plans, m, L,
                                                          kinds=eng, cache=self.level_cache, rooms=rooms)
                    self.found_notes.extend(notes)
                    for it in items:
                        # a callout of that name exists already: start unticked (a re-run adds only what's missing)
                        self.found.append(dict(it, key=u"%s:%d:%s" % (it["kind"], it["n"], it.get("range") or u""),
                                               tick=self.auto_name(it) not in self.view_names))
                elif eng:
                    if rooms is not None:
                        self.fill_room_names([p.GenLevel])
                    items, notes = core.find_items(self.doc, p, m, L, cache=self.level_cache, rooms=rooms)
                    self.found_notes.extend(notes)
                    for it in items:
                        if it["kind"] in self.kinds:
                            self.found.append(dict(it, key=u"%s:%d" % (it["kind"], it["n"])))
                if "apt" in self.kinds:
                    self.fill_area_plans()
                    ap = self.area_plan()
                    if ap is None:
                        self.found_notes.append(T(L, "no_area_plan"))
                    else:
                        for r in apt.area_rows(self.doc, ap):
                            if not r["placed"]:
                                continue
                            box = self.area_box(r["id"])
                            self.found.append({"kind": "apt", "key": u"apt:%s" % r["id"], "id": r["id"],
                                               "name": r["callout"], "box": box, "tick": apt.default_ticked(r),
                                               "n": 0, "with_dem": False})
                self.status(u"")
        except Exception as e:
            import traceback
            LAST_ERROR.append(traceback.format_exc())
            self.status(u"%s" % e, True)
        self.build_list()
        self.draw_picture()

    def fill_area_plans(self):
        here = self.area_plans_here()
        names = [apt.area_plan_label(v) for v in here]
        keep = self.area_plan()
        self._filling = True
        try:
            self.cb_area.ItemsSource = names
            idx = 0
            for i, v in enumerate(here):
                if keep is not None and apt.plan_key(v) == apt.plan_key(keep):
                    idx = i
            self.cb_area.SelectedIndex = idx if names else -1
        finally:
            self._filling = False
        self._area_here = here

    def area_plan(self):
        here = getattr(self, "_area_here", [])
        i = self.cb_area.SelectedIndex
        return here[i] if 0 <= i < len(here) else None

    def area_box(self, area_id):
        try:
            a, tr = apt.area_by_id(self.doc, area_id)
            pts, _z = apt.area_outline_mm(a, tr)
            return list(apt.bbox(pts)) if pts else None
        except Exception:
            return None

    # ------------------------------------------------------------------ list
    def auto_name(self, it):
        L = self.lang
        if it["kind"] == "apt":
            return it["name"]
        pat = {"core": self.tb_pat_core, "stair": self.tb_pat_stair, "room": self.tb_pat_room}[it["kind"]].Text
        if it.get("range"):                     # 0.7: many levels
            return core.auto_name(pat, it["n"], it["range"], it.get("level_name") or u"", it.get("room"))
        p = self.plan()
        return core.auto_name(pat, it["n"], core.range_of(p.Name, p.GenLevel.Name), p.GenLevel.Name, it.get("room"))

    def build_list(self):
        L = self.lang
        self.list_box.Children.Clear()
        self.rows = []
        for it in self.found:
            ck = CheckBox()
            ck.IsChecked = bool(it.get("tick", True))
            ck.VerticalAlignment = VerticalAlignment.Center
            ck.Checked += self.tick_changed
            ck.Unchecked += self.tick_changed
            fg, bg = KIND_COL[it["kind"]]
            tag = Border()
            tag.Background = C[bg]
            tag.CornerRadius = CornerRadius(3)
            tag.Width = 52
            tag.Padding = Thickness(4, 1, 4, 1)
            tag.Child = label(T(L, "kind_" + it["kind"]), colour=fg, size=11)
            name_tb = textbox(self.typed.get(it["key"]) or (self.auto_name(it) if self.ck_auto.IsChecked else it["name"]), 330)
            name_tb.TextChanged += self.make_name_handler(it["key"], name_tb)
            b = it.get("box")
            size = u"%.1f×%.1f" % ((b[2] - b[0]) / 1000.0, (b[3] - b[1]) / 1000.0) if b else u""
            if it.get("with_dem"):
                size += u"  " + T(L, "dem")
            if it.get("levels") and len(it["levels"]) > 1:
                size += u"  · " + T(L, "levels_n", len(it["levels"]))
            line = hrow(ck, tag, name_tb, label(size, colour="text2"), margin=Thickness(0, 2, 0, 2))
            self.list_box.Children.Add(line)
            self.rows.append({"it": it, "ck": ck, "tb": name_tb})
        self.paint_names()
        self.update_counts()

    def make_name_handler(self, key, tb):
        def h(sender, args):
            self.name_typed(key, tb)
        return h

    @safe
    def name_typed(self, key, tb):
        if getattr(self, "_filling_names", False):
            return
        self.typed[key] = tb.Text
        self.paint_names()

    def fill_names(self):
        self._filling_names = True
        try:
            for r in self.rows:
                key = r["it"]["key"]
                if key in self.typed:
                    continue
                r["tb"].Text = self.auto_name(r["it"]) if self.ck_auto.IsChecked else r["it"]["name"]
        finally:
            self._filling_names = False
        self.paint_names()

    def paint_names(self):
        """Orange = a view with that name exists (it will get (2)); red = empty or used twice."""
        seen = {}
        for r in self.rows:
            if r["ck"].IsChecked:
                n = (r["tb"].Text or u"").strip()
                seen[n] = seen.get(n, 0) + 1
        for r in self.rows:
            n = (r["tb"].Text or u"").strip()
            bad = r["ck"].IsChecked and (not n or seen.get(n, 0) > 1)
            r["tb"].Foreground = C["red"] if bad else (C["orange"] if n in self.view_names else Brushes.Black)
            r["tb"].ToolTip = T(self.lang, "taken") if n in self.view_names else None

    @safe
    def tick_changed(self, sender, args):
        self.paint_names()
        self.update_counts()
        self.draw_picture()

    def ticked(self):
        return [r for r in self.rows if r["ck"].IsChecked]

    def update_counts(self):
        L = self.lang
        n = {"core": 0, "stair": 0, "apt": 0, "room": 0}
        for r in self.ticked():
            n[r["it"]["kind"]] += 1
        self.lb_found.Text = T(L, "found4", n["core"], n["stair"], n["room"], n["apt"])
        self.lb_notes.Text = u"\n".join(self.found_notes[:4])
        self.bt_create.Content = T(L, "create", len(self.ticked()))

    # ------------------------------------------------------------------ picture
    def draw_picture(self):
        pic = self.pic
        pic.Children.Clear()
        boxes = [(r["it"]["kind"], r["it"]["box"], r["ck"].IsChecked, r["tb"].Text) for r in self.rows if r["it"].get("box")]
        if not boxes:
            return
        # frame the ticked items (unticked copies drawn far away would shrink the picture)
        on_boxes = [b for b in boxes if b[2]] or boxes
        x0 = min(b[1][0] for b in on_boxes)
        y0 = min(b[1][1] for b in on_boxes)
        x1 = max(b[1][2] for b in on_boxes)
        y1 = max(b[1][3] for b in on_boxes)
        boxes = [b for b in boxes if b[1][2] >= x0 and b[1][0] <= x1 and b[1][3] >= y0 and b[1][1] <= y1]
        span = max(x1 - x0, y1 - y0, 1.0)
        k = (PIC_W - 10.0) / span
        frame = Border()
        frame.Width = PIC_W
        frame.Height = (y1 - y0) * k + 10.0
        frame.BorderBrush = C["border"]
        frame.BorderThickness = Thickness(1)
        frame.Background = C["white"]
        pic.Children.Add(frame)
        pic.Height = frame.Height
        for kind, b, on, name in boxes:
            fg, bg = KIND_COL[kind]
            rect = Border()
            rect.Width = max(3.0, (b[2] - b[0]) * k)
            rect.Height = max(3.0, (b[3] - b[1]) * k)
            rect.BorderBrush = C[fg] if on else C["muted"]
            rect.BorderThickness = Thickness(1.5 if on else 1.0)
            rect.Background = C[bg] if on else C["surface"]
            rect.ToolTip = name
            Canvas.SetLeft(rect, 5.0 + (b[0] - x0) * k)
            Canvas.SetTop(rect, 5.0 + (y1 - b[3]) * k)
            pic.Children.Add(rect)

    # ------------------------------------------------------------------ language / buttons
    @safe
    def lang_changed(self, sender, args):
        if not self.ready:
            return
        self.lang = "vi" if self.cb_lang.SelectedIndex == 1 else "en"
        self.ready = False
        self.Title = T(self.lang, "title")
        self.build()
        self.ready = True
        self.refresh_found()

    @safe
    def cancel_click(self, sender, args):
        self.choice = None
        self.Close()

    def check(self):
        L = self.lang
        if self.plan() is None:
            return T(L, "v_plan")
        if self.margin() is None:
            return T(L, "v_margin")
        rows = self.ticked()
        if not rows:
            return T(L, "v_none")
        seen = set()
        for r in rows:
            n = (r["tb"].Text or u"").strip()
            if not n:
                return T(L, "v_name")
            if n in seen:
                return T(L, "v_twice", n)
            seen.add(n)
        has_apt, has_other = False, False          # plain loop: any(<generator>) is an IronPython trap
        for r in rows:
            if r["it"]["kind"] == "apt":
                has_apt = True
            else:
                has_other = True
        if has_other and self.scale_of(self.cb_scale) is None:
            return T(L, "v_scale")
        if has_apt and self.scale_of(self.cb_apt_scale) is None:
            return T(L, "v_scale")
        ns = self.new_set()
        if ns is not None:
            if not self.many_on():
                return T(L, "v_ns_many")
            if u"{level}" not in ns["pattern"]:
                return T(L, "v_ns_pat")
            if not ns["view_type"]:
                return T(L, "v_ns_vt")
        return None

    @safe
    def create_click(self, sender, args):
        bad = self.check()
        if bad:
            self.status(bad, True)
            return
        self.job = self.build_job()
        self.choice = "create"
        self.Close()

    def build_job(self):
        p = self.plan()
        rows = self.ticked()
        items = [{"kind": r["it"]["kind"], "box": r["it"]["box"], "n": r["it"]["n"],
                  "outline": r["it"].get("outline"),          # shaped crop (stair + lobby in an L)
                  "parent_id": r["it"].get("parent_id"),      # 0.7: many levels: the group's plan
                  "level_id": r["it"].get("level_id"),        # 0.9: the new set's plan is made on it
                  "room": r["it"].get("room"),                # 0.14: technical rooms' names
                  "name": (r["tb"].Text or u"").strip()} for r in rows if r["it"]["kind"] != "apt"]
        apts = [r for r in rows if r["it"]["kind"] == "apt"]
        vt_i = self.cb_vtype.SelectedIndex
        tp_i = self.cb_tpl.SelectedIndex
        job = {"lang": self.lang, "parent_id": int(p.Id.Value), "items": items,
               "view_type": self.vtype_names[vt_i - 1] if vt_i >= 1 else u"",
               "scale": self.scale_of(self.cb_scale) or 50,
               "template": self.templates[tp_i - 1] if tp_i >= 1 else u"",
               "apartments": None, "new_set": self.new_set(),
               "kinds": ["core", "stair", "room"],                 # 0.14: what to make is the ticked rows
               "pattern_core": self.tb_pat_core.Text, "pattern_stair": self.tb_pat_stair.Text,
               "pattern_room": self.tb_pat_room.Text}
        if apts:
            ap = self.area_plan()
            names = {}
            for r in apts:
                names[r["it"]["id"]] = (r["tb"].Text or u"").strip()
            job["apartments"] = {"lang": self.lang, "area_plan_id": apt.plan_key(ap), "parent_id": int(p.Id.Value),
                                 "area_ids": [r["it"]["id"] for r in apts], "names": names,
                                 "offset_mm": apt.OFFSET_CHOICES[max(0, self.cb_offset.SelectedIndex)],
                                 "view_type": self.cb_apt_vtype.SelectedItem or apt.DEFAULTS["view_type"],
                                 "scale": self.scale_of(self.cb_apt_scale) or apt.DEFAULTS["scale"]}
        self.remember = {"lang": self.lang, "cw_kinds": sorted(self.kinds), "cw_plan": p.Name,
                         "cw_margin": self.margin(), "cw_auto": bool(self.ck_auto.IsChecked),
                         "cw_pat_core": self.tb_pat_core.Text, "cw_pat_stair": self.tb_pat_stair.Text,
                         "cw_vtype": job["view_type"], "cw_scale": job["scale"], "cw_tpl": job["template"],
                         "cw_many": self.many_on(),
                         "cw_pat_room": self.tb_pat_room.Text, "cw_room_skip": sorted(self.room_skip),
                         "cw_room_in_core": bool(self.ck_in_core.IsChecked),
                         "cw_set": u"*new*" if self.new_set_on() else (self.plan_set() or u"")}
        ns = self.new_set()
        if ns is not None:
            self.remember.update({"cw_ns_pat": ns["pattern"], "cw_ns_vt": ns["view_type"], "cw_ns_tpl": ns["template"]})
        if job["apartments"]:
            self.remember.update({"offset_mm": job["apartments"]["offset_mm"],
                                  "view_type": job["apartments"]["view_type"], "scale": job["apartments"]["scale"]})
        return job
