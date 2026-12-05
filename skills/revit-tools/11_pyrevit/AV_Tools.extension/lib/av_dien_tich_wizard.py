# -*- coding: utf-8 -*-
"""
Dien tich can ho (beta) - step-by-step window
=============================================
Built to `revit-tools/references/03_tool-ui-direction.md` (user OK on the sketch 2026-10-29):
  1. Level: the level, the kind of area (thong thuy now; tim tuong / gross later), where the
     apartment codes come from (a hand-drawn area plan of the level, auto, or numbering).
  2. Rules: chips (area tag, room name + m2, logia wall out, shafts out, columns out); rare
     settings folded in "More" (open when changed last time, with a one-line reason).
  3. Create: summary + the preview result; warns (red) when the level was already done.
Live panel on the right: Preview draws every apartment's outline, coloured by its difference to
the hand plan (green <= 1 m2, orange <= 2, red > 2), with the totals.

READ-ONLY window: Preview runs the engine with preview_only (its space search is rolled back).
After ShowDialog: .choice = "create" (with .inputs, .remember) | None (cancelled).
Every event handler is wrapped (`safe`): an error in a WPF handler of a window Revit is showing
closes Revit. IronPython 2.7 (pyRevit button), WPF built in code. No loop variable ever reuses a
name that holds a window part (D1).
"""
import json

from System import Uri
from System.Windows import (Window, Thickness, WindowStartupLocation, ResizeMode, HorizontalAlignment,
                            VerticalAlignment, TextWrapping, FontWeights, SystemParameters, Visibility,
                            CornerRadius, Point)
from System.Windows.Controls import (TextBlock, StackPanel, Orientation, Button, ComboBox, TextBox,
                                     ScrollViewer, ScrollBarVisibility, DockPanel, Dock, WrapPanel, Border,
                                     Canvas, Image)
from System.Windows.Media import SolidColorBrush, Color, Brushes, PointCollection, FontFamily
from System.Windows.Media.Imaging import BitmapImage
from System.Windows.Shapes import Polygon
from System.Windows.Input import Cursors, Mouse

import av_dien_tich_can_ho as core

LAST_ERROR = []
STEP_KEYS = ["s1", "s2", "s3"]
N_STEPS = 3
PANEL_W = 300.0
# what is drawn (doesn't change the outlines) / how it is measured
OUT_CHIPS = ["area_tags", "tag_outside", "room_labels", "colours", "schedule"]
RULE_CHIPS = ["logia_walls_out", "cut_shafts", "cut_structs", "wc_raw", "glass_mullion"]
CHIPS = OUT_CHIPS + RULE_CHIPS
MORE = [("gap_mm", 150.0), ("calc_height_mm", 100.0), ("floor_prefix", u"FA_FF"), ("entry_family", u"khoa thong minh"),
        ("entry_type", u"dw05"), ("wc_raw_mm", 25.0)]
SEC_EST = 30

TXT = {
    "en": {
        "title": u"Apartment area (beta)", "lang": u"Language",
        "s1": u"Level", "s2": u"Rules", "s3": u"Create",
        "back": u"Back", "next": u"Next", "create": u"Create", "cancel": u"Cancel",
        "intro": u"Draws one Area per apartment on a NEW area plan in its own scheme, with area tags, colours and an area schedule. Your hand-drawn plans are never changed. One Ctrl+Z undoes the run.",
        "level": u"Level", "kind": u"Kind of area", "k_tt": u"Thông thủy", "k_tim": u"Tim tường (later)", "k_gross": u"Gross (later)",
        "codes": u"Apartment codes from", "c_auto": u"Auto (hand plan with most apartments)", "c_none": u"None: number 01, 02 …",
        "codes_hint": u"Name and Comments are copied from the hand-drawn Area at the same spot; a repeated Number (e.g. CH) becomes the end of the code (.03 → 03).",
        "kind_hint": u"Thông thủy: finish face to finish face. The outline follows the finish floors (FA_FF…) and the rooms where there is no floor; internal partitions count; the logia's outer wall, technical boxes with their walls, columns and the entrance sill are left out.",
        "c_area_tags": u"Area tag", "c_room_labels": u"Room name + m²", "c_logia_walls_out": u"Logia wall out",
        "c_cut_shafts": u"Technical boxes out", "c_cut_structs": u"Columns out",
        "c_tag_outside": u"Tag outside + leader", "c_colours": u"Colours + legend", "c_schedule": u"Area schedule",
        "c_wc_raw": u"WC: raw face − 25", "c_glass_mullion": u"Glass: mullion face",
        "h_out": u"Draw", "h_rules": u"Measure",
        "rules_hint": u"The last two are Acvn.BDT rules (BDT CAD QC-03, QC-12), off by default: totals move away from the hand plan when on.",
        "chips_hint": u"Click to switch on / off.",
        "more": u"More", "more_hint": u"gap, room height, floor types, entrance doors, WC offset",
        "m_wc_raw_mm": u"WC offset from the raw face (mm)",
        "changed": u"changed last time",
        "m_gap_mm": u"Internal walls up to (mm, half)", "m_calc_height_mm": u"Room search height (mm)",
        "m_floor_prefix": u"Finish floor types start with", "m_entry_family": u"Entrance door family contains",
        "m_entry_type": u"… or door type starts with",
        "sum_head": u"Will make:", "sum_level": u"Level: %s", "sum_scheme": u"Scheme: %s (made on first run)",
        "sum_plan": u"New area plan: %s", "sum_codes": u"Codes from: %s", "sum_opts": u"Options: %s",
        "sum_time": u"About %d s. Nothing changes until Create; one Ctrl+Z undoes everything.",
        "sum_pv": u"Preview: %d apartments, %.2f m² (hand plan %.2f m²)",
        "sum_nopv": u"Not previewed yet: click Preview on the right (about %d s).",
        "done_err": u"%s already has Areas in '%s' (plan: %s). Open that plan and use Update (Views → Area tools) to redraw it, or delete that plan first.",
        "preview": u"Preview", "pv_none": u"No preview yet: click Preview.",
        "pv_busy": u"Reading the level (about %d s) …",
        "pv_info": u"%d apartments · %.2f m²", "pv_hand": u"Hand plan %.2f m² · Δ %+.2f",
        "pv_cols": u"≤1 m²: %d   ≤2: %d   >2: %d", "pv_notes": u"%d note(s)", "pv_time": u"%.0f s",
        "pv_err": u"Preview failed: %s", "pv_stale": u"Settings changed since the preview: click Preview again.",
        "e_level": u"Pick a level.", "e_num": u"'%s' must be a number.",
    },
    "vi": {
        "title": u"Diện tích căn hộ (beta)", "lang": u"Ngôn ngữ",
        "s1": u"Tầng", "s2": u"Quy tắc", "s3": u"Tạo",
        "back": u"Quay lại", "next": u"Tiếp", "create": u"Tạo", "cancel": u"Huỷ",
        "intro": u"Vẽ một Area cho mỗi căn hộ trên MẶT BẰNG DIỆN TÍCH MỚI, trong scheme riêng, kèm tag diện tích, tô màu và bảng thống kê. Mặt bằng vẽ tay không bị thay đổi. Ctrl+Z một lần để hoàn tác.",
        "level": u"Tầng", "kind": u"Loại diện tích", "k_tt": u"Thông thủy", "k_tim": u"Tim tường (sau)", "k_gross": u"Gross (sau)",
        "codes": u"Mã căn lấy từ", "c_auto": u"Tự động (MB vẽ tay có nhiều căn nhất)", "c_none": u"Không: đánh số 01, 02 …",
        "codes_hint": u"Tên và Comments lấy từ Area vẽ tay cùng vị trí; Number trùng nhau (vd CH) thành đuôi mã (.03 → 03).",
        "kind_hint": u"Thông thủy: từ mặt hoàn thiện đến mặt hoàn thiện. Đường bo theo sàn hoàn thiện (FA_FF…) và phòng ở chỗ không có sàn; tường ngăn trong căn được tính; tường bao lô gia, hộp kỹ thuật kèm tường, cột và bậc cửa vào không tính.",
        "c_area_tags": u"Tag diện tích", "c_room_labels": u"Tên phòng + m²", "c_logia_walls_out": u"Bỏ tường lô gia",
        "c_cut_shafts": u"Bỏ hộp kỹ thuật", "c_cut_structs": u"Bỏ cột",
        "c_tag_outside": u"Tag ngoài căn + leader", "c_colours": u"Tô màu + chú giải", "c_schedule": u"Bảng thống kê",
        "c_wc_raw": u"WC: mặt thô − 25", "c_glass_mullion": u"Kính: mặt đố",
        "h_out": u"Thể hiện", "h_rules": u"Cách đo",
        "rules_hint": u"Hai mục cuối là quy tắc của Acvn.BDT (BDT CAD QC-03, QC-12), mặc định tắt: bật lên thì tổng lệch khỏi MB vẽ tay.",
        "chips_hint": u"Bấm để bật / tắt.",
        "more": u"Thêm", "more_hint": u"khe tường, cao độ tìm phòng, loại sàn, cửa vào, lùi WC",
        "m_wc_raw_mm": u"WC lùi từ mặt thô (mm)",
        "changed": u"đã đổi lần trước",
        "m_gap_mm": u"Tường ngăn đến (mm, một nửa)", "m_calc_height_mm": u"Cao độ tìm phòng (mm)",
        "m_floor_prefix": u"Loại sàn hoàn thiện bắt đầu bằng", "m_entry_family": u"Family cửa vào chứa",
        "m_entry_type": u"… hoặc type cửa bắt đầu bằng",
        "sum_head": u"Sẽ tạo:", "sum_level": u"Tầng: %s", "sum_scheme": u"Scheme: %s (tạo ở lần chạy đầu)",
        "sum_plan": u"Mặt bằng diện tích mới: %s", "sum_codes": u"Mã căn từ: %s", "sum_opts": u"Tuỳ chọn: %s",
        "sum_time": u"Khoảng %d s. Chưa có gì thay đổi đến khi bấm Tạo; Ctrl+Z một lần để hoàn tác.",
        "sum_pv": u"Xem trước: %d căn, %.2f m² (MB vẽ tay %.2f m²)",
        "sum_nopv": u"Chưa xem trước: bấm Xem trước bên phải (khoảng %d s).",
        "done_err": u"%s đã có Area trong '%s' (mặt bằng: %s). Mở mặt bằng đó và dùng Cập nhật (Views → Công cụ diện tích) để vẽ lại, hoặc xoá mặt bằng đó trước.",
        "preview": u"Xem trước", "pv_none": u"Chưa xem trước: bấm Xem trước.",
        "pv_busy": u"Đang đọc tầng (khoảng %d s) …",
        "pv_info": u"%d căn · %.2f m²", "pv_hand": u"MB vẽ tay %.2f m² · Δ %+.2f",
        "pv_cols": u"≤1 m²: %d   ≤2: %d   >2: %d", "pv_notes": u"%d ghi chú", "pv_time": u"%.0f s",
        "pv_err": u"Không xem trước được: %s", "pv_stale": u"Đã đổi cài đặt sau khi xem trước: bấm Xem trước lại.",
        "e_level": u"Chọn tầng.", "e_num": u"'%s' phải là số.",
    },
}


def tr(lang, key, *args):
    t = (TXT.get(lang) or TXT["en"]).get(key) or TXT["en"][key]
    return t % args if args else t


def _rgb(h):
    return SolidColorBrush(Color.FromRgb(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)))


C = {"accent": _rgb("1E6FD0"), "accent_bg": _rgb("E6F1FB"), "border": _rgb("D0D5DB"), "text2": _rgb("5F6B7A"),
     "muted": _rgb("9AA3AE"), "surface": _rgb("F6F7F9"), "white": Brushes.White, "red": _rgb("D32F2F"),
     "green": _rgb("2E7D32"), "orange": _rgb("EF6C00"),
     "f_green": _rgb("C8E6C9"), "f_orange": _rgb("FFE0B2"), "f_red": _rgb("FFCDD2"), "f_blue": _rgb("E6F1FB")}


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


# ---------------------------------------------------------------------------
# small WPF helpers (same look as Keyplan / Dàn trang)
# ---------------------------------------------------------------------------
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
    p = WrapPanel() if kw.get("wrap") else StackPanel()
    if not kw.get("wrap"):
        p.Orientation = Orientation.Horizontal
    p.Margin = kw.get("margin", Thickness(0, 3, 0, 3))
    for ctl in ctls:
        if ctl is not None:
            if ctl.Margin == Thickness(0):
                ctl.Margin = Thickness(0, 0, 8, 0)
            p.Children.Add(ctl)
    return p


def combo(items, width):
    cb = ComboBox()
    cb.Width = width
    for it in items:
        cb.Items.Add(it)
    if cb.Items.Count:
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


def chip(text, on, handler, enabled=True):
    b = Button()
    b.Content = text
    b.Padding = Thickness(10, 3, 10, 3)
    b.Margin = Thickness(0, 2, 6, 2)
    b.Cursor = Cursors.Hand
    paint_chip(b, on)
    b.IsEnabled = enabled
    if handler is not None:
        b.Click += handler
    return b


def paint_chip(b, on):
    b.Background = C["accent_bg"] if on else C["white"]
    b.BorderBrush = C["accent"] if on else C["border"]
    b.Foreground = C["accent"] if on else C["text2"]
    b.FontWeight = FontWeights.SemiBold if on else FontWeights.Normal


def card(child):
    b = Border()
    b.BorderBrush = C["border"]
    b.BorderThickness = Thickness(1)
    b.CornerRadius = CornerRadius(6)
    b.Padding = Thickness(10, 8, 10, 8)
    b.Margin = Thickness(0, 6, 0, 6)
    b.Background = C["white"]
    b.Child = child
    return b


def heading(text):
    t = label(text, bold=True)
    t.Margin = Thickness(0, 4, 0, 2)
    return t


# ---------------------------------------------------------------------------
# window
# ---------------------------------------------------------------------------
class DienTichWindow(Window):

    def __init__(self, doc, uidoc, remembered, icon_path=None):
        self.doc, self.uidoc, self.remembered = doc, uidoc, remembered
        self.icon_path = icon_path
        self.FontFamily = FontFamily("Arial")      # every NPV_Tool window (user 2026-10-29)
        self.choice = None
        self.inputs = None
        self.remember = {}
        self.cache = {}                            # signature -> preview report (or Exception)
        self.step = 1
        self.reached = 1
        self.ready = False
        self.more_open = False
        self.lang = remembered("lang", "en")
        if self.lang not in ("en", "vi"):
            self.lang = "en"
        self.load_model()

        self.Title = tr(self.lang, "title")
        self.ResizeMode = ResizeMode.CanResize
        self.WindowStartupLocation = WindowStartupLocation.CenterScreen
        self.Background = C["surface"]
        wa = SystemParameters.WorkArea
        self.Width = min(1000.0, wa.Width - 40)
        self.Height = min(700.0, wa.Height - 40)
        self.build()
        self.ready = True
        self.show_step()

    # ------------------------------------------------------------------ model data
    def load_model(self):
        self.levels = core.levels_list(self.doc)
        self.level_names = [n for n, _e in self.levels]
        cur = u""
        try:
            gl = self.uidoc.ActiveView.GenLevel
            if gl is not None:
                cur = gl.Name
        except Exception:
            pass
        last = self.remembered("level", u"")
        self.level = cur if cur in self.level_names else (last if last in self.level_names else u"")
        saved = self._json(self.remembered("opts", u""))
        self.opts = {}
        for k in CHIPS:
            self.opts[k] = bool(core.DEFAULTS.get(k))
        for k, v in MORE:
            self.opts[k] = v
        self.more_changed = False
        if isinstance(saved, dict):
            for k, v in saved.items():
                if k in self.opts:
                    self.opts[k] = v
            for k, v in MORE:
                if saved.get(k, v) != v:
                    self.more_changed = True
        self.more_open = self.more_changed
        self.copy_from = self.remembered("copy_from", u"auto") or u"auto"
        self.plans_cache = {}

    def _json(self, s):
        try:
            return json.loads(s) if s else None
        except Exception:
            return None

    def plans(self, level):
        if level not in self.plans_cache:
            try:
                self.plans_cache[level] = core.source_plan_names(self.doc, level, core.DEFAULTS["scheme"])
            except Exception:
                self.plans_cache[level] = []
        return self.plans_cache[level]

    def inputs_now(self):
        d = {"level": self.level, "copy_from": self.copy_from, "lang": self.lang}
        for k in CHIPS:
            d[k] = bool(self.opts.get(k))
        for k, v in MORE:
            d[k] = self.opts.get(k, v)
        if isinstance(d["entry_family"], (str, type(u""))):
            d["entry_family"] = [w.strip() for w in d["entry_family"].split(u",") if w.strip()]
        if isinstance(d["entry_type"], (str, type(u""))):
            d["entry_type"] = [w.strip() for w in d["entry_type"].split(u",") if w.strip()]
        return d

    def signature(self):
        d = self.inputs_now()
        d.pop("lang", None)
        for k in OUT_CHIPS:                                 # don't change the outlines
            d.pop(k, None)
        return json.dumps(d, sort_keys=True, ensure_ascii=False)

    # ------------------------------------------------------------------ frame
    def build(self):
        L = self.lang
        root = DockPanel()
        head = DockPanel()
        head.Background = C["white"]
        DockPanel.SetDock(head, Dock.Top)
        lang_p = hrow(label(tr(L, "lang"), colour="text2"), margin=Thickness(0, 8, 14, 8))
        self.cb_lang = combo([u"English", u"Tiếng Việt"], 105)
        self.cb_lang.SelectedIndex = 1 if L == "vi" else 0
        self.cb_lang.SelectionChanged += self.lang_changed
        lang_p.Children.Add(self.cb_lang)
        DockPanel.SetDock(lang_p, Dock.Right)
        head.Children.Add(lang_p)
        title = hrow(margin=Thickness(14, 8, 0, 8))
        if self.icon_path:
            try:
                img = Image()
                img.Source = BitmapImage(Uri(self.icon_path))
                img.Width = img.Height = 24
                title.Children.Add(img)
            except Exception:
                pass
        title.Children.Add(label(tr(L, "title"), bold=True, size=15))
        head.Children.Add(title)
        root.Children.Add(head)

        self.stepbar = StackPanel()
        self.stepbar.Orientation = Orientation.Horizontal
        self.stepbar.Margin = Thickness(14, 6, 14, 6)
        DockPanel.SetDock(self.stepbar, Dock.Top)
        self.step_buttons = []
        for i in range(N_STEPS):
            sb = button(u"", self.make_step_handler(i + 1), link=True)
            sb.Margin = Thickness(0, 0, 6, 0)
            sb.Padding = Thickness(10, 4, 10, 4)
            self.step_buttons.append(sb)
            self.stepbar.Children.Add(sb)
        root.Children.Add(self.stepbar)

        bottom = DockPanel()
        bottom.Background = C["white"]
        DockPanel.SetDock(bottom, Dock.Bottom)
        bts = StackPanel()
        bts.Orientation = Orientation.Horizontal
        bts.Margin = Thickness(0, 8, 14, 8)
        DockPanel.SetDock(bts, Dock.Right)
        self.bt_cancel = button(tr(L, "cancel"), self.cancel_click, 90)
        self.bt_back = button(tr(L, "back"), self.back_click, 100)
        self.bt_next = button(tr(L, "next"), self.next_click, 110, primary=True)
        self.bt_create = button(tr(L, "create"), self.create_click, 130, primary=True)
        for bt in (self.bt_cancel, self.bt_back, self.bt_next, self.bt_create):
            bt.Margin = Thickness(8, 0, 0, 0)
            bts.Children.Add(bt)
        bottom.Children.Add(bts)
        self.lb_status = label(u"", wrap=True)
        self.lb_status.Margin = Thickness(14, 8, 8, 8)
        bottom.Children.Add(self.lb_status)
        root.Children.Add(bottom)

        self.panel = self.build_panel()
        DockPanel.SetDock(self.panel, Dock.Right)
        root.Children.Add(self.panel)

        self.sv = ScrollViewer()
        self.sv.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        self.sv.Padding = Thickness(16, 10, 16, 10)
        self.sv.Background = C["white"]
        root.Children.Add(self.sv)
        self.Content = root
        self.p1 = StackPanel()
        self.p2 = StackPanel()
        self.p3 = StackPanel()
        self.build_step1()
        self.build_step2()

    def make_step_handler(self, n):
        def h(sender, args):
            self.step_to(n)
        return h

    def status(self, text, bad=False):
        self.lb_status.Text = text or u""
        self.lb_status.Foreground = C["red"] if bad else C["text2"]

    def show_step(self):
        L = self.lang
        for i, sb in enumerate(self.step_buttons):
            n = i + 1
            name = u"%d  %s" % (n, tr(L, STEP_KEYS[i]))
            if n == self.step:
                sb.Content = name
                sb.Background = C["accent_bg"]
                sb.Foreground = C["accent"]
                sb.FontWeight = FontWeights.SemiBold
            elif n < self.reached or n < self.step:
                sb.Content = u"✓ " + name
                sb.Background = Brushes.Transparent
                sb.Foreground = C["green"]
                sb.FontWeight = FontWeights.Normal
            else:
                sb.Content = name
                sb.Background = Brushes.Transparent
                sb.Foreground = C["muted"]
                sb.FontWeight = FontWeights.Normal
        if self.step == 3:
            self.build_step3()
        self.sv.Content = [self.p1, self.p2, self.p3][self.step - 1]
        self.sv.ScrollToTop()
        self.bt_back.IsEnabled = self.step > 1
        self.bt_next.Visibility = Visibility.Visible if self.step < N_STEPS else Visibility.Collapsed
        self.bt_create.Visibility = Visibility.Visible if self.step == N_STEPS else Visibility.Collapsed
        self.status(u"")
        self.draw_preview()

    # ------------------------------------------------------------------ step 1: level
    def build_step1(self):
        L = self.lang
        p = self.p1
        p.Children.Clear()
        p.Children.Add(label(tr(L, "intro"), colour="text2", wrap=True))
        sp = StackPanel()
        sp.Children.Add(heading(tr(L, "level")))
        self.cb_level = combo(self.level_names, 260)
        if self.level in self.level_names:
            self.cb_level.SelectedIndex = self.level_names.index(self.level)
        else:
            self.cb_level.SelectedIndex = -1
        self.cb_level.SelectionChanged += self.level_changed
        sp.Children.Add(hrow(self.cb_level))
        sp.Children.Add(heading(tr(L, "kind")))
        sp.Children.Add(hrow(chip(tr(L, "k_tt"), True, None), chip(tr(L, "k_tim"), False, None, False),
                             chip(tr(L, "k_gross"), False, None, False), wrap=True))
        sp.Children.Add(label(tr(L, "kind_hint"), colour="text2", wrap=True))
        p.Children.Add(card(sp))
        cp = StackPanel()
        cp.Children.Add(heading(tr(L, "codes")))
        self.cb_codes = combo([], 360)
        self.fill_codes()
        self.cb_codes.SelectionChanged += self.codes_changed
        cp.Children.Add(hrow(self.cb_codes))
        cp.Children.Add(label(tr(L, "codes_hint"), colour="text2", wrap=True))
        p.Children.Add(card(cp))

    def fill_codes(self):
        L = self.lang
        was = self.ready
        self.ready = False
        try:
            self.cb_codes.Items.Clear()
            self.code_values = [u"auto"]
            self.cb_codes.Items.Add(tr(L, "c_auto"))
            rows = self.plans(self.level) if self.level else []
            for name, n in rows:
                self.code_values.append(name)
                self.cb_codes.Items.Add(u"%s  (%d)" % (name, n))
            self.code_values.append(u"")
            self.cb_codes.Items.Add(tr(L, "c_none"))
            if self.copy_from not in self.code_values:
                self.copy_from = u"auto"
            self.cb_codes.SelectedIndex = self.code_values.index(self.copy_from)
        finally:
            self.ready = was

    @safe
    def level_changed(self, sender, args):
        if not self.ready:
            return
        k = self.cb_level.SelectedIndex
        if 0 <= k < len(self.level_names):
            self.level = self.level_names[k]
            self.fill_codes()
            self.draw_preview()

    @safe
    def codes_changed(self, sender, args):
        if not self.ready:
            return
        k = self.cb_codes.SelectedIndex
        if 0 <= k < len(self.code_values):
            self.copy_from = self.code_values[k]
            self.draw_preview()

    def check_step1(self):
        if not self.level:
            return tr(self.lang, "e_level")
        return None

    # ------------------------------------------------------------------ step 2: rules
    def build_step2(self):
        L = self.lang
        p = self.p2
        p.Children.Clear()
        self.chip_ctl = {}
        for head, keys, hint in (("h_out", OUT_CHIPS, "chips_hint"), ("h_rules", RULE_CHIPS, "rules_hint")):
            sp = StackPanel()
            sp.Children.Add(heading(tr(L, head)))
            wp = WrapPanel()
            wp.Margin = Thickness(0, 4, 0, 4)
            for key in keys:
                ch = chip(tr(L, "c_" + key), bool(self.opts.get(key)), self.make_chip_handler(key))
                self.chip_ctl[key] = ch
                wp.Children.Add(ch)
            sp.Children.Add(wp)
            sp.Children.Add(label(tr(L, hint), colour="text2", wrap=True))
            p.Children.Add(card(sp))
        # folded "More"
        mp = StackPanel()
        self.bt_more = button(u"", self.more_click, link=True)
        self.bt_more.HorizontalAlignment = HorizontalAlignment.Left
        mp.Children.Add(self.bt_more)
        self.more_box = StackPanel()
        self.more_tb = {}
        for key, dflt in MORE:
            val = self.opts.get(key, dflt)
            if isinstance(val, list):
                val = u", ".join(val)
            tb = textbox(u"%s" % (int(val) if isinstance(val, float) and val == int(val) else val), 170)
            tb.TextChanged += self.more_text_changed
            self.more_tb[key] = tb
            self.more_box.Children.Add(hrow(label(tr(L, "m_" + key), width=230), tb))
        mp.Children.Add(self.more_box)
        p.Children.Add(card(mp))
        self.paint_more()

    def paint_more(self):
        L = self.lang
        arrow = u"▾ " if self.more_open else u"▸ "
        txt = arrow + tr(L, "more") + u"  ·  " + tr(L, "more_hint")
        if self.more_changed:
            txt += u"  (" + tr(L, "changed") + u")"
        self.bt_more.Content = txt
        self.more_box.Visibility = Visibility.Visible if self.more_open else Visibility.Collapsed

    @safe
    def more_click(self, sender, args):
        self.more_open = not self.more_open
        self.paint_more()

    @safe
    def more_text_changed(self, sender, args):
        if self.ready:
            self.draw_preview()        # a stale preview is marked as such

    def make_chip_handler(self, key):
        def h(sender, args):
            self.chip_toggled(key)
        return h

    @safe
    def chip_toggled(self, key):
        self.opts[key] = not bool(self.opts.get(key))
        paint_chip(self.chip_ctl[key], self.opts[key])
        self.draw_preview()

    def read_more(self):
        """Text boxes -> opts. Returns an error text or None."""
        L = self.lang
        for key, dflt in MORE:
            raw = (self.more_tb[key].Text or u"").strip()
            if isinstance(dflt, float):
                try:
                    self.opts[key] = float(raw.replace(u",", u"."))
                except Exception:
                    return tr(L, "e_num", tr(L, "m_" + key))
            else:
                self.opts[key] = raw or dflt
        return None

    def check_step2(self):
        return self.read_more()

    # ------------------------------------------------------------------ step 3: create
    def build_step3(self):
        L = self.lang
        p = self.p3
        p.Children.Clear()
        sp = StackPanel()
        sp.Children.Add(heading(tr(L, "sum_head")))
        plan = u"MẶT BẰNG DIỆN TÍCH THÔNG THỦY CĂN HỘ " + (self.level or u"").upper()
        codes = tr(L, "c_auto") if self.copy_from == u"auto" else (self.copy_from or tr(L, "c_none"))
        on = [tr(L, "c_" + k) for k in CHIPS if self.opts.get(k)]
        for line in (tr(L, "sum_level", self.level), tr(L, "sum_scheme", core.DEFAULTS["scheme"]),
                     tr(L, "sum_plan", plan), tr(L, "sum_codes", codes), tr(L, "sum_opts", u", ".join(on))):
            sp.Children.Add(label(u"• " + line, wrap=True))
        rep = self.cache.get(self.signature())
        if isinstance(rep, dict):
            hand = 0.0
            tot = 0.0
            for a in rep.get("apartments", []):
                tot += a.get("m2") or 0.0
                hand += a.get("hand_m2") or 0.0
            sp.Children.Add(label(u"• " + tr(L, "sum_pv", len(rep.get("apartments", [])), tot, hand), wrap=True))
            done = rep.get("level_done") or []
            if done:
                t = label(tr(L, "done_err", self.level, core.DEFAULTS["scheme"], u", ".join(done)), colour="red", wrap=True)
                t.Margin = Thickness(0, 8, 0, 0)
                sp.Children.Add(t)
        else:
            sp.Children.Add(label(u"• " + tr(L, "sum_nopv", SEC_EST), colour="text2", wrap=True))
        t2 = label(tr(L, "sum_time", SEC_EST), colour="text2", wrap=True)
        t2.Margin = Thickness(0, 8, 0, 0)
        sp.Children.Add(t2)
        p.Children.Add(card(sp))

    # ------------------------------------------------------------------ live panel
    def build_panel(self):
        L = self.lang
        b = Border()
        b.Width = PANEL_W + 24
        b.Background = C["surface"]
        b.Padding = Thickness(12, 10, 12, 10)
        sp = StackPanel()
        self.canvas = Canvas()
        self.canvas.Width = PANEL_W - 2
        self.canvas.Height = PANEL_W - 2
        self.canvas.Background = C["white"]
        self.canvas.ClipToBounds = True
        bd = Border()
        bd.BorderBrush = C["border"]
        bd.BorderThickness = Thickness(1)
        bd.Margin = Thickness(0, 0, 0, 6)
        bd.Child = self.canvas
        sp.Children.Add(bd)
        self.lb_pv = label(u"", colour="text2", wrap=True, width=PANEL_W)
        self.lb_pv.VerticalAlignment = VerticalAlignment.Top
        sp.Children.Add(self.lb_pv)
        self.bt_preview = button(tr(L, "preview"), self.preview_click)
        self.bt_preview.HorizontalAlignment = HorizontalAlignment.Left
        self.bt_preview.Margin = Thickness(0, 8, 0, 0)
        sp.Children.Add(self.bt_preview)
        b.Child = sp
        return b

    def draw_preview(self):
        L = self.lang
        self.canvas.Children.Clear()
        if self.step == 2:
            self.read_more()
        rep = self.cache.get(self.signature())
        if rep is None:
            stale = False
            for v in self.cache.values():
                if isinstance(v, dict) and v.get("level") == self.level:
                    stale = True
            self.lb_pv.Text = tr(L, "pv_stale") if stale else tr(L, "pv_none")
            self.lb_pv.Foreground = C["orange"] if stale else C["text2"]
            return
        if isinstance(rep, Exception):
            self.lb_pv.Text = tr(L, "pv_err", rep)
            self.lb_pv.Foreground = C["red"]
            return
        apts = rep.get("apartments", [])
        xs, ys = [], []
        for a in apts:
            for lp in (a.get("geo") or {}).get("outers", []):
                for pt in lp:
                    xs.append(pt[0])
                    ys.append(pt[1])
        if not xs:
            self.lb_pv.Text = tr(L, "pv_none")
            return
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        w, h = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
        pad = 8.0
        k = (PANEL_W - 2 * pad) / max(w, h)
        ox = pad + (PANEL_W - 2 * pad - w * k) / 2.0
        oy = pad + (PANEL_W - 2 * pad - h * k) / 2.0

        def P(pt):
            return Point(ox + (pt[0] - x0) * k, PANEL_W - (oy + (pt[1] - y0) * k))

        n_g = n_o = n_r = 0
        tot = hand = 0.0
        for a in apts:
            g = a.get("geo") or {}
            d = a.get("diff_m2")
            if d is None:
                fill = C["f_blue"]
            elif abs(d) <= 1.0:
                fill, n_g = C["f_green"], n_g + 1
            elif abs(d) <= 2.0:
                fill, n_o = C["f_orange"], n_o + 1
            else:
                fill, n_r = C["f_red"], n_r + 1
            tot += a.get("m2") or 0.0
            hand += a.get("hand_m2") or 0.0
            for lp in g.get("outers", []):
                pg = Polygon()
                pc = PointCollection()
                for pt in lp:
                    pc.Add(P(pt))
                pg.Points = pc
                pg.Stroke = C["text2"]
                pg.StrokeThickness = 0.7
                pg.Fill = fill
                self.canvas.Children.Add(pg)
            for lp in g.get("holes", []):
                pg = Polygon()
                pc = PointCollection()
                for pt in lp:
                    pc.Add(P(pt))
                pg.Points = pc
                pg.Stroke = C["text2"]
                pg.StrokeThickness = 0.5
                pg.Fill = C["white"]
                self.canvas.Children.Add(pg)
            outs = g.get("outers") or []
            if outs:
                cx = sum([pt[0] for pt in outs[0]]) / float(len(outs[0]))
                cy = sum([pt[1] for pt in outs[0]]) / float(len(outs[0]))
                tb = TextBlock()
                tb.Text = a.get("number") or u""
                tb.FontSize = 8
                tb.Foreground = C["text2"]
                c = P((cx, cy))
                Canvas.SetLeft(tb, c.X - 6)
                Canvas.SetTop(tb, c.Y - 6)
                self.canvas.Children.Add(tb)
        lines = [tr(L, "pv_info", len(apts), tot)]
        if hand > 0:
            lines.append(tr(L, "pv_hand", hand, tot - hand))
            lines.append(tr(L, "pv_cols", n_g, n_o, n_r))
        notes = rep.get("notes") or []
        if notes:
            lines.append(tr(L, "pv_notes", len(notes)))
            for n in notes[:4]:
                lines.append(u"• " + n)
        sec = (rep.get("sec") or {}).get("total")
        if sec:
            lines.append(tr(L, "pv_time", sec))
        self.lb_pv.Text = u"\n".join(lines)
        done = rep.get("level_done") or []
        self.lb_pv.Foreground = C["red"] if (done or n_r) else C["text2"]

    @safe
    def preview_click(self, sender, args):
        L = self.lang
        if not self.level:
            self.status(tr(L, "e_level"), True)
            return
        bad = self.read_more()
        if bad:
            self.status(bad, True)
            return
        sig = self.signature()
        d = self.inputs_now()
        d["preview_only"] = True
        d["debug_geo"] = True
        self.status(tr(L, "pv_busy", SEC_EST))
        Mouse.OverrideCursor = Cursors.Wait
        try:
            try:
                self.cache[sig] = core.run(self.doc, self.uidoc, d)
            except Exception as e:
                self.cache[sig] = Exception(u"%s" % e)
        finally:
            Mouse.OverrideCursor = None
        self.status(u"")
        if self.step == 3:
            self.build_step3()
        self.draw_preview()

    # ------------------------------------------------------------------ navigation
    def check(self, step):
        return {1: self.check_step1, 2: self.check_step2}.get(step, lambda: None)()

    @safe
    def step_to(self, n):
        n = max(1, min(N_STEPS, n))
        while self.step < n:
            bad = self.check(self.step)
            if bad:
                self.show_step()
                self.status(bad, True)
                return
            self.step += 1
            self.reached = max(self.reached, self.step)
        if n < self.step:
            if self.step == 2:
                self.read_more()
            self.step = n
        self.show_step()

    @safe
    def next_click(self, sender, args):
        self.step_to(self.step + 1)

    @safe
    def back_click(self, sender, args):
        self.step_to(self.step - 1)

    @safe
    def cancel_click(self, sender, args):
        self.choice = None
        self.Close()

    @safe
    def lang_changed(self, sender, args):
        if not self.ready:
            return
        if self.step >= 2:
            self.read_more()
        self.lang = "vi" if self.cb_lang.SelectedIndex == 1 else "en"
        self.ready = False
        self.Title = tr(self.lang, "title")
        self.build()
        self.ready = True
        self.show_step()

    @safe
    def create_click(self, sender, args):
        for st in (1, 2):
            bad = self.check(st)
            if bad:
                self.step = st
                self.show_step()
                self.status(bad, True)
                return
        rep = self.cache.get(self.signature())
        if isinstance(rep, dict) and rep.get("level_done"):
            self.status(tr(self.lang, "done_err", self.level, core.DEFAULTS["scheme"], u", ".join(rep["level_done"])), True)
            return
        self.inputs = self.inputs_now()
        self.inputs["preview_only"] = False
        keep = {}
        for k in CHIPS:
            keep[k] = bool(self.opts.get(k))
        for k, v in MORE:
            keep[k] = self.opts.get(k, v)
        self.remember = {"lang": self.lang, "level": self.level, "copy_from": self.copy_from,
                         "opts": json.dumps(keep, ensure_ascii=False)}
        self.choice = "create"
        self.Close()
