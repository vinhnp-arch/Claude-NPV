# -*- coding: utf-8 -*-
"""
Keyplan - step-by-step window
=============================
Built to `revit-tools/references/03_tool-ui-direction.md`. Three steps, Back / Next and the
step bar keep everything entered:
  1. Keyplans: one card per keyplan (usually basement / ground / apartment): on / off, legend
     name, source chip Model | DWG; Model = this model or a loaded link + level; DWG = file,
     unit, layer chips for the outline and the grids (read from the file on request).
  2. Look: grids, bubbles, voids as chips; gap, simplify, scale; line / text styles folded away.
  3. Create: summary, new legend or redraw the existing one, time estimate.
A live panel on the right shows the chosen keyplan's outline + grids once previewed.

READ-ONLY window: nothing in the model changes here. Preview reads the model; a DWG is imported
into a temporary view inside a transaction that is ROLLED BACK at once (core.read_dwg).
After ShowDialog: .choice = "create" (with .inputs, .cache, .remember) | None (cancelled).
Every event handler is wrapped (`safe`): an error in a WPF handler of a window Revit is showing
closes Revit. IronPython 2.7 (pyRevit button), WPF built in code.
"""
import json
import os
import time

from System import Uri
from System.Windows import (Window, Thickness, WindowStartupLocation, ResizeMode, HorizontalAlignment,
                            VerticalAlignment, TextWrapping, FontWeights, SystemParameters, Visibility,
                            CornerRadius, Point)
from System.Windows.Controls import (TextBlock, StackPanel, Orientation, Button, ComboBox, TextBox,
                                     ScrollViewer, ScrollBarVisibility, DockPanel, Dock, WrapPanel, Border,
                                     Canvas, Image)
from System.Windows.Media import SolidColorBrush, Color, Brushes, PointCollection, DoubleCollection, FontFamily
from System.Windows.Media.Imaging import BitmapImage
from System.Windows.Shapes import Polygon, Line as WLine, Ellipse
from System.Windows.Input import Cursors, Mouse

import av_keyplan as core

LAST_ERROR = []
STEP_KEYS = ["s1", "s2", "s3"]
N_STEPS = 3
MAX_ROWS = 6
PANEL_W = 250.0
GAPS = [600, 800, 1000, 1200, 1500]
TOLS = [100, 200, 300, 500, 800]
SCALE_CHOICES = [0, 200, 250, 300, 400, 500, 600, 750, 1000, 1250, 1500, 2000]
BUBBLES = ["top_left", "both", "bottom_right", "none"]
UNITS = ["mm", "cm", "m"]
GRID_NAMES = ["auto", "model", "none"]
APT_LABELS = ["number", "code", "name", "none"]
LOBBY_MODES = ["lobby", "common"]
REACHES = [2000, 3000, 4000, 5000, 6000]
DETAIL_CHIPS = (("apartments", "d_apts"), ("cores", "d_cores"), ("lobbies", "d_lobbies"),
                ("walls", "d_walls"), ("ramps", "d_ramps"), ("columns", "d_columns"))

TXT = {
    "en": {
        "title": u"Keyplan", "lang": u"Language",
        "s1": u"Keyplans", "s2": u"Look", "s3": u"Create",
        "back": u"Back", "next": u"Next", "create": u"Create", "cancel": u"Cancel",
        "intro": u"Each keyplan becomes a legend with plain 2D lines (outline + grid lines), so it can go on many sheets and keeps the file light.",
        "role_basement": u"Basement", "role_ground": u"Ground floor", "role_typical": u"Apartment floor", "role_other": u"Keyplan",
        "on": u"✓ On", "off": u"Off", "name": u"Legend name",
        "model": u"Model", "dwg": u"DWG file", "view": u"Plan view", "pick_view": u"(pick a plan view)",
        "view_hint": u"Set the view up first (VG, crop, links): everything it shows is copied as lines; fills are left out.",
        "e_view": u"'%s': pick a plan view.",
        "from": u"From", "level": u"Level", "walls": u"%d walls", "pick_level": u"(pick a level)",
        "this_model": u"This model", "file": u"File", "browse": u"Browse…", "unit": u"Unit",
        "read_layers": u"Read layers", "layers_out": u"Outline from", "layers_grid": u"Grids from",
        "layers_hint": u"Click 'Read layers' to list the file's layers (a few seconds; nothing stays in the model).",
        "grid_names": u"Grid names", "gn_auto": u"Numbered (1, 2… / A, B…)", "gn_model": u"From model grids", "gn_none": u"No names",
        "add": u"+ Add keyplan", "remove": u"✕",
        "unloaded": u"Links not loaded (load them in Manage Links to use them): %s",
        "grids": u"Grid lines", "voids": u"Inner voids", "bubbles": u"Bubbles",
        "b_top_left": u"Top / left", "b_both": u"Both ends", "b_bottom_right": u"Bottom / right", "b_none": u"None",
        "gap": u"Close gaps up to (mm, each side)", "tol": u"Simplify (mm)", "scale": u"Scale",
        "scale_auto": u"Auto: fit %d × %d mm",
        "gap_hint": u"Openings narrower than about twice this are closed (corridor ends, doors).",
        "styles": u"Line and text styles", "styles_hint": u"outline, grid, apartments, lifts, lobby fill, text, fit size",
        "st_outline": u"Outline", "st_grid": u"Grid line", "st_bubble": u"Bubble", "st_text": u"Text", "fit": u"Fit size (mm)",
        "changed": u"changed last time",
        "exists": u"If a legend with this name exists", "ex_new": u"Make a new one (2)", "ex_update": u"Redraw it (stays on its sheets)",
        "sum_head": u"%d keyplan(s) will be made as legends:",
        "sum_row": u"%s   ←   %s",
        "sum_prev": u"   %s × %s m, %d corners, %d grids, 1:%d",
        "sum_noprev": u"   not previewed yet (about %d s)",
        "sum_time": u"About %d s. Nothing changes until Create; one Ctrl+Z undoes everything.",
        "preview": u"Preview", "preview_all": u"Preview all", "pv_none": u"No preview yet: click Preview.",
        "pv_info": u"%s × %s m · %d corners · %d grids · 1:%d · %.1f s",
        "pv_fit_bad": u"Bigger than the fit size at 1:%d: pick a larger scale or fit size.",
        "pv_err": u"Preview failed: %s",
        "busy": u"Reading %s …",
        "e_none": u"Turn on at least one keyplan.",
        "e_name": u"Give every keyplan a legend name.",
        "e_twice": u"Two keyplans use the name '%s'.",
        "e_level": u"'%s': pick a level.",
        "e_file": u"'%s': the DWG file was not found.",
        "e_layers": u"'%s': tick at least one outline layer.",
        "e_fit": u"Fit size must be two numbers above 20 mm.",
        "e_max": u"At most %d keyplans per run.",
        "dwg_filter": u"AutoCAD drawing (*.dwg)|*.dwg",
        "detail": u"More detail", "d_apts": u"Apartments", "d_cores": u"Lifts & stairs", "d_lobbies": u"Lobbies",
        "d_ramps": u"Ramps", "d_columns": u"Columns", "d_walls": u"Inner walls", "st_wall": u"Inner walls", "all_models": u"All linked models (by level height)",
        "overlays": u"Outline of", "overlays_hint": u"(dashed, from all files; e.g. the building above)",
        "st_column": u"Columns", "st_ramp": u"Ramps", "st_overlay": u"Other levels",
        "area_plan": u"Area plan", "no_area_plans": u"(no area plan on this level)",
        "apt_label": u"Labels", "lb_number": u"Number (03)", "lb_code": u"Code (Comments)", "lb_name": u"Name", "lb_none": u"No labels",
        "lobby_mode": u"Lobbies", "lm_lobby": u"Around lifts & stairs", "lm_common": u"Whole common area",
        "layers_detail": u"Detail from",
        "st_apt": u"Apartments", "st_core": u"Lifts, stairs", "st_lobby": u"Lobby outline", "lobby_fill": u"Lobby fill",
        "fill_none": u"(outline only)", "reach": u"Lobby reach (mm)",
        "sum_detail": u"   + %s",
        "pv_detail": u"%d apartments · %d lifts · %d stairs · %d lobbies",
    },
    "vi": {
        "title": u"Keyplan", "lang": u"Ngôn ngữ",
        "s1": u"Keyplan", "s2": u"Hiển thị", "s3": u"Tạo",
        "back": u"Quay lại", "next": u"Tiếp", "create": u"Tạo", "cancel": u"Huỷ",
        "intro": u"Mỗi keyplan là một legend chỉ gồm nét 2D (đường bao + trục), đặt được trên nhiều sheet và giữ file nhẹ.",
        "role_basement": u"Tầng hầm", "role_ground": u"Tầng 1", "role_typical": u"Tầng căn hộ", "role_other": u"Keyplan",
        "on": u"✓ Bật", "off": u"Tắt", "name": u"Tên legend",
        "model": u"Mô hình", "dwg": u"File DWG", "view": u"Mặt bằng", "pick_view": u"(chọn mặt bằng)",
        "view_hint": u"Chỉnh view trước (VG, crop, link): mọi thứ view hiển thị được chép thành nét; bỏ qua hatch / fill.",
        "e_view": u"'%s': chọn một mặt bằng.",
        "from": u"Lấy từ", "level": u"Tầng", "walls": u"%d tường", "pick_level": u"(chọn tầng)",
        "this_model": u"Mô hình này", "file": u"File", "browse": u"Chọn…", "unit": u"Đơn vị",
        "read_layers": u"Đọc layer", "layers_out": u"Đường bao từ", "layers_grid": u"Trục từ",
        "layers_hint": u"Bấm 'Đọc layer' để liệt kê các layer của file (vài giây; không để lại gì trong mô hình).",
        "grid_names": u"Tên trục", "gn_auto": u"Đánh số (1, 2… / A, B…)", "gn_model": u"Theo trục mô hình", "gn_none": u"Không tên",
        "add": u"+ Thêm keyplan", "remove": u"✕",
        "unloaded": u"Link chưa load (load trong Manage Links để dùng): %s",
        "grids": u"Trục", "voids": u"Lỗ thông tầng", "bubbles": u"Đầu trục",
        "b_top_left": u"Trên / trái", "b_both": u"Hai đầu", "b_bottom_right": u"Dưới / phải", "b_none": u"Không",
        "gap": u"Lấp khe đến (mm, mỗi bên)", "tol": u"Đơn giản hoá (mm)", "scale": u"Tỉ lệ",
        "scale_auto": u"Tự động: vừa %d × %d mm",
        "gap_hint": u"Các khe hẹp hơn khoảng hai lần số này được lấp (đầu hành lang, cửa).",
        "styles": u"Kiểu nét và chữ", "styles_hint": u"đường bao, trục, căn hộ, thang, tô sảnh, chữ, khung vừa",
        "st_outline": u"Đường bao", "st_grid": u"Nét trục", "st_bubble": u"Đầu trục", "st_text": u"Chữ", "fit": u"Khung vừa (mm)",
        "changed": u"đã đổi lần trước",
        "exists": u"Nếu đã có legend trùng tên", "ex_new": u"Tạo legend mới (2)", "ex_update": u"Vẽ lại legend đó (giữ trên các sheet)",
        "sum_head": u"Sẽ tạo %d keyplan dạng legend:",
        "sum_row": u"%s   ←   %s",
        "sum_prev": u"   %s × %s m, %d góc, %d trục, 1:%d",
        "sum_noprev": u"   chưa xem trước (khoảng %d s)",
        "sum_time": u"Khoảng %d s. Chưa có gì thay đổi đến khi bấm Tạo; Ctrl+Z một lần để hoàn tác.",
        "preview": u"Xem trước", "preview_all": u"Xem trước tất cả", "pv_none": u"Chưa xem trước: bấm Xem trước.",
        "pv_info": u"%s × %s m · %d góc · %d trục · 1:%d · %.1f s",
        "pv_fit_bad": u"Lớn hơn khung vừa ở 1:%d: chọn tỉ lệ hoặc khung lớn hơn.",
        "pv_err": u"Không xem trước được: %s",
        "busy": u"Đang đọc %s …",
        "e_none": u"Bật ít nhất một keyplan.",
        "e_name": u"Đặt tên legend cho mọi keyplan.",
        "e_twice": u"Hai keyplan cùng tên '%s'.",
        "e_level": u"'%s': chọn tầng.",
        "e_file": u"'%s': không tìm thấy file DWG.",
        "e_layers": u"'%s': chọn ít nhất một layer đường bao.",
        "e_fit": u"Khung vừa phải là hai số lớn hơn 20 mm.",
        "e_max": u"Tối đa %d keyplan mỗi lần chạy.",
        "dwg_filter": u"Bản vẽ AutoCAD (*.dwg)|*.dwg",
        "detail": u"Chi tiết thêm", "d_apts": u"Căn hộ", "d_cores": u"Thang máy & thang bộ", "d_lobbies": u"Sảnh",
        "d_ramps": u"Đường dốc", "d_columns": u"Cột", "d_walls": u"Tường trong", "st_wall": u"Tường trong", "all_models": u"Tất cả file link (theo cao độ tầng)",
        "overlays": u"Đường bao tầng", "overlays_hint": u"(nét đứt, từ mọi file; vd. công trình phía trên)",
        "st_column": u"Cột", "st_ramp": u"Đường dốc", "st_overlay": u"Tầng khác",
        "area_plan": u"MB diện tích", "no_area_plans": u"(tầng này không có MB diện tích)",
        "apt_label": u"Nhãn", "lb_number": u"Số (03)", "lb_code": u"Mã (Comments)", "lb_name": u"Tên", "lb_none": u"Không nhãn",
        "lobby_mode": u"Sảnh", "lm_lobby": u"Quanh thang máy & thang bộ", "lm_common": u"Toàn bộ khu chung",
        "layers_detail": u"Chi tiết từ",
        "st_apt": u"Căn hộ", "st_core": u"Thang máy, thang bộ", "st_lobby": u"Nét bao sảnh", "lobby_fill": u"Tô sảnh",
        "fill_none": u"(chỉ nét bao)", "reach": u"Phạm vi sảnh (mm)",
        "sum_detail": u"   + %s",
        "pv_detail": u"%d căn hộ · %d thang máy · %d thang bộ · %d sảnh",
    },
}


def tr(lang, key, *args):
    t = (TXT.get(lang) or TXT["en"]).get(key) or TXT["en"][key]
    return t % args if args else t


def _rgb(h):
    return SolidColorBrush(Color.FromRgb(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)))


C = {"accent": _rgb("1E6FD0"), "accent_bg": _rgb("E6F1FB"), "border": _rgb("D0D5DB"), "text2": _rgb("5F6B7A"),
     "muted": _rgb("9AA3AE"), "surface": _rgb("F6F7F9"), "white": Brushes.White, "red": _rgb("D32F2F"),
     "green": _rgb("2E7D32"), "orange": _rgb("EF6C00"), "grid": _rgb("7FA7E0"), "lobby_bg": _rgb("FAEEDA")}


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
# small WPF helpers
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
    for c in ctls:
        if c is not None:
            if c.Margin == Thickness(0):
                c.Margin = Thickness(0, 0, 8, 0)
            p.Children.Add(c)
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


def chip(text, on, handler):
    b = Button()
    b.Content = text
    b.Padding = Thickness(10, 3, 10, 3)
    b.Margin = Thickness(0, 2, 6, 2)
    b.Cursor = Cursors.Hand
    paint_chip(b, on)
    b.Click += handler
    return b


def paint_chip(b, on):
    b.Background = C["accent_bg"] if on else C["white"]
    b.BorderBrush = C["accent"] if on else C["border"]
    b.Foreground = C["accent"] if on else C["text2"]
    b.FontWeight = FontWeights.SemiBold if on else FontWeights.Normal


def card(child, accent=False):
    b = Border()
    b.BorderBrush = C["accent"] if accent else C["border"]
    b.BorderThickness = Thickness(1)
    b.CornerRadius = CornerRadius(6)
    b.Padding = Thickness(10, 8, 10, 8)
    b.Margin = Thickness(0, 6, 0, 6)
    b.Background = C["white"]
    b.Child = child
    return b


def _dc(values):
    """DoubleCollection item by item (a list conversion has crashed Revit under IronPython)."""
    d = DoubleCollection()
    for v in values:
        d.Add(float(v))
    return d


# ---------------------------------------------------------------------------
# window
# ---------------------------------------------------------------------------
class KeyplanWindow(Window):

    def __init__(self, doc, uidoc, remembered, icon_path=None):
        self.doc, self.uidoc, self.remembered = doc, uidoc, remembered
        self.icon_path = icon_path
        self.FontFamily = FontFamily("Arial")      # every NPV_Tool window (user 2026-10-29)
        self.choice = None
        self.inputs = None
        self.remember = {}
        self.cache = {}
        self.layer_cache = {}
        self.step = 1
        self.reached = 1
        self.ready = False
        self.lang = remembered("lang", "en")
        if self.lang not in ("en", "vi"):
            self.lang = "en"
        self.load_model()
        self.sel = 0                       # row shown in the live panel

        self.Title = tr(self.lang, "title")
        self.ResizeMode = ResizeMode.CanResize
        self.WindowStartupLocation = WindowStartupLocation.CenterScreen
        self.Background = C["surface"]
        wa = SystemParameters.WorkArea
        self.Width = min(1020.0, wa.Width - 40)
        self.Height = min(720.0, wa.Height - 40)
        self.build()
        self.ready = True
        self.show_step()

    # ------------------------------------------------------------------ model data
    def load_model(self):
        doc = self.doc
        self.sources = [{"key": core.ALL, "label": u"*", "short": u"*", "doc": None, "tf": None, "loaded": True}]
        self.unloaded = []
        for s in core.sources(doc):
            if s["loaded"]:
                self.sources.append(s)
            elif s["short"] not in self.unloaded:
                self.unloaded.append(s["short"])
        self.level_cache = {}
        self.ap_cache = {}
        self.fill_types = core.filled_region_type_names(doc)
        self.styles = core.line_style_names(doc)
        self.text_types = core.text_type_names(doc)
        look = dict(core.DEFAULTS)
        saved = self._json(self.remembered("look", u""))
        self.look_changed = False
        if isinstance(saved, dict):
            for k, v in saved.items():
                if k in look and k not in ("rows", "lang", "preview_only"):
                    if look[k] != v:
                        self.look_changed = True
                    look[k] = v
        self.look = look
        rows = self._json(self.remembered("rows", u""))
        if not isinstance(rows, list) or not rows:
            rows = core.guess_rows(doc)
        self.rows = []
        keys = set([s["key"] for s in self.sources])
        for r in rows[:MAX_ROWS]:
            rr = dict(core.ROW_DEFAULTS)
            rr.update(r)
            rr.setdefault("on", True)
            rr.setdefault("role", "other")
            if rr.get("source") == "model" and rr.get("link") not in keys:
                rr["link"] = u""
            self.rows.append(rr)

    def _json(self, s):
        try:
            return json.loads(s) if s else None
        except Exception:
            return None

    def levels(self, key):
        if key not in self.level_cache:
            src = None
            for s in self.sources:
                if s["key"] == key:
                    src = s
            if key == core.ALL:
                self.level_cache[key] = core.levels_all(self.doc)
            else:
                self.level_cache[key] = core.levels_for(src["doc"]) if src else []
        return self.level_cache[key]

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
            b = button(u"", self.make_step_handler(i + 1), link=True)
            b.Margin = Thickness(0, 0, 6, 0)
            b.Padding = Thickness(10, 4, 10, 4)
            self.step_buttons.append(b)
            self.stepbar.Children.Add(b)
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
        for b in (self.bt_cancel, self.bt_back, self.bt_next, self.bt_create):
            b.Margin = Thickness(8, 0, 0, 0)
            bts.Children.Add(b)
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
        self.p2 = self.build_step2()
        self.p3 = StackPanel()
        self.build_step1()

    def make_step_handler(self, n):
        def h(sender, args):
            self.step_to(n)
        return h

    def status(self, text, bad=False):
        self.lb_status.Text = text or u""
        self.lb_status.Foreground = C["red"] if bad else C["text2"]

    def show_step(self):
        L = self.lang
        for i, b in enumerate(self.step_buttons):
            n = i + 1
            name = u"%d  %s" % (n, tr(L, STEP_KEYS[i]))
            if n == self.step:
                b.Content = name
                b.Background = C["accent_bg"]
                b.Foreground = C["accent"]
                b.FontWeight = FontWeights.SemiBold
            elif n < self.reached or n < self.step:
                b.Content = u"✓ " + name
                b.Background = Brushes.Transparent
                b.Foreground = C["green"]
                b.FontWeight = FontWeights.Normal
            else:
                b.Content = name
                b.Background = Brushes.Transparent
                b.Foreground = C["muted"]
                b.FontWeight = FontWeights.Normal
        if self.step == 3:
            self.build_step3()
        self.sv.Content = [self.p1, self.p2, self.p3][self.step - 1]
        self.sv.ScrollToTop()
        self.bt_back.IsEnabled = self.step > 1
        self.bt_next.Visibility = Visibility.Visible if self.step < N_STEPS else Visibility.Collapsed
        self.bt_create.Visibility = Visibility.Visible if self.step == N_STEPS else Visibility.Collapsed
        self.status(u"")
        self.refresh_panel()

    # ------------------------------------------------------------------ step 1: keyplans
    def build_step1(self):
        L = self.lang
        p = self.p1
        p.Children.Clear()
        p.Children.Add(label(tr(L, "intro"), colour="text2", wrap=True))
        for i, r in enumerate(self.rows):
            p.Children.Add(self.row_card(i, r))
        if len(self.rows) < MAX_ROWS:
            b = button(tr(L, "add"), self.add_click, link=True)
            b.HorizontalAlignment = HorizontalAlignment.Left
            b.Margin = Thickness(0, 6, 0, 0)
            p.Children.Add(b)
        if self.unloaded:
            t = label(tr(L, "unloaded", u", ".join(self.unloaded)), colour="muted", wrap=True)
            t.Margin = Thickness(0, 12, 0, 0)
            p.Children.Add(t)

    def row_card(self, i, r):
        L = self.lang
        sp = StackPanel()
        role = tr(L, "role_" + (r.get("role") if r.get("role") in ("basement", "ground", "typical") else "other"))
        on = bool(r.get("on", True))
        top = DockPanel()
        rm = button(tr(L, "remove"), self.make_row_handler(self.remove_row, i), link=True)
        rm.Foreground = C["muted"]
        DockPanel.SetDock(rm, Dock.Right)
        top.Children.Add(rm)
        head = hrow(chip(tr(L, "on") if on else tr(L, "off"), on, self.make_row_handler(self.toggle_row, i)),
                    label(role, bold=True, width=110), margin=Thickness(0))
        tb = textbox(r.get("name"), 250)
        tb.ToolTip = tr(L, "name")
        tb.TextChanged += self.make_text_handler(i, "name", tb)
        head.Children.Add(tb)
        top.Children.Add(head)
        sp.Children.Add(top)
        if not on:
            sp.Opacity = 0.75
            return card(sp)
        src = r.get("source", "model")
        srow = hrow(label(tr(L, "from"), colour="text2", width=70),
                    chip(tr(L, "model"), src == "model", self.make_source_handler(i, "model")),
                    chip(tr(L, "view"), src == "view", self.make_source_handler(i, "view")),
                    chip(tr(L, "dwg"), src == "dwg", self.make_source_handler(i, "dwg")))
        sp.Children.Add(srow)
        if src == "view":
            pv = self.plan_view_names()
            cb_v = combo([tr(L, "pick_view")] + pv, 400)
            cb_v.SelectedIndex = (pv.index(r.get("view")) + 1) if r.get("view") in pv else 0
            cb_v.SelectionChanged += self.make_combo_handler(i, "view", cb_v, [u""] + pv)
            sp.Children.Add(hrow(label(tr(L, "view"), colour="text2", width=70), cb_v))
            sp.Children.Add(hrow(label(u"", width=70),
                                 label(tr(L, "view_hint"), colour="muted", wrap=True, width=430)))
        elif src == "model":
            labels = []
            seen = {}
            for s in self.sources:
                if s["key"] == core.ALL:
                    labels.append(tr(L, "all_models"))
                    continue
                if s["key"] == u"":
                    labels.append(tr(L, "this_model"))
                    continue
                # the same file linked twice: keep the instance number to tell them apart
                seen[s["short"]] = seen.get(s["short"], 0) + 1
                labels.append(s["short"] if seen[s["short"]] == 1 else s["label"])
            cb_src = combo(labels, 300)
            keys = [s["key"] for s in self.sources]
            cb_src.SelectedIndex = keys.index(r.get("link")) if r.get("link") in keys else 0
            cb_src.SelectionChanged += self.make_link_handler(i, cb_src)
            lv = self.levels(keys[cb_src.SelectedIndex] if keys else u"")
            items = [tr(L, "pick_level")]
            names = [u""]
            for l in lv:
                items.append(u"%s   ·   %s" % (l[0], tr(L, "walls", l[2])) if l[2] else l[0])
                names.append(l[0])
            cb_lv = combo(items, 260)
            cb_lv.SelectedIndex = names.index(r.get("level")) if r.get("level") in names else 0
            cb_lv.SelectionChanged += self.make_level_handler(i, cb_lv, names)
            sp.Children.Add(hrow(label(u"", width=70), cb_src, cb_lv))
            self.detail_rows(sp, i, r, keys[cb_src.SelectedIndex] if keys else u"")
        else:
            tb_f = textbox(r.get("dwg_path"), 330)
            tb_f.TextChanged += self.make_text_handler(i, "dwg_path", tb_f)
            cb_u = combo(UNITS, 60)
            cb_u.SelectedIndex = UNITS.index(r.get("dwg_unit")) if r.get("dwg_unit") in UNITS else 0
            cb_u.SelectionChanged += self.make_combo_handler(i, "dwg_unit", cb_u, UNITS)
            sp.Children.Add(hrow(label(tr(L, "file"), colour="text2", width=70), tb_f,
                                 button(tr(L, "browse"), self.make_row_handler(self.browse, i)),
                                 label(tr(L, "unit"), colour="text2"), cb_u))
            layers = self.layer_cache.get(r.get("dwg_path") or u"")
            known = sorted(layers.keys()) if layers else []
            outl = list(r.get("outline_layers") or [])
            gril = list(r.get("grid_layers") or [])
            names = known if known else sorted(set(outl + gril + list(r.get("detail_layers") or [])))
            detl = list(r.get("detail_layers") or [])
            for key, sel in (("outline_layers", outl), ("grid_layers", gril), ("detail_layers", detl)):
                if key == "detail_layers" and not known and not detl:
                    continue                    # offered once the file's layers are read
                wp = WrapPanel()
                tk = {"outline_layers": "layers_out", "grid_layers": "layers_grid", "detail_layers": "layers_detail"}[key]
                wp.Children.Add(label(tr(L, tk), colour="text2", width=96))
                for n in names:
                    cnt = (u"  %d" % layers[n]) if layers and n in layers else u""
                    wp.Children.Add(chip(n + cnt, n in sel, self.make_layer_handler(i, key, n)))
                wp.Margin = Thickness(0, 3, 0, 3)
                sp.Children.Add(wp)
            rl = button(tr(L, "read_layers"), self.make_row_handler(self.read_layers, i), link=True)
            hint = label(u"" if known else tr(L, "layers_hint"), colour="muted", wrap=True, width=430)
            sp.Children.Add(hrow(label(u"", width=96), rl, hint))
            gn_items = [tr(L, "gn_auto"), tr(L, "gn_model"), tr(L, "gn_none")]
            cb_gn = combo(gn_items, 200)
            cb_gn.SelectedIndex = GRID_NAMES.index(r.get("grid_names")) if r.get("grid_names") in GRID_NAMES else 0
            cb_gn.SelectionChanged += self.make_combo_handler(i, "grid_names", cb_gn, GRID_NAMES)
            sp.Children.Add(hrow(label(tr(L, "grid_names"), colour="text2", width=96), cb_gn))
        info = self.row_info(i)
        if info:
            t = label(info[0], colour="red" if info[1] else "green", wrap=True)
            t.Margin = Thickness(0, 4, 0, 0)
            sp.Children.Add(t)
        return card(sp, accent=(i == self.sel))

    def row_info(self, i):
        r = self.rows[i]
        b = self.cached(r)
        if b is None:
            return None
        if isinstance(b, Exception):
            return (tr(self.lang, "pv_err", b), True)
        s, fits = core.fit_scale(b, core._opts(self.look_inputs()))
        inf = b["info"]
        return (tr(self.lang, "pv_info", inf["size_m"][0], inf["size_m"][1], inf["segments"], inf["grids"],
                   s, inf["total_s"]), False)

    def area_plans(self, key, level):
        k = (key, level)
        if k not in self.ap_cache:
            src = None
            for s in self.sources:
                if s["key"] == key:
                    src = s
            if key == core.ALL and level:
                plans = []
                try:
                    for s2, l2 in core.matches_for(self.doc, {"name": u"", "link": core.ALL, "level": level}, self.lang):
                        for p in core.area_plans_for(s2["doc"], l2.Name):
                            if p[0] not in [q[0] for q in plans]:
                                plans.append(p)
                except Exception:
                    plans = []
                self.ap_cache[k] = plans
            else:
                self.ap_cache[k] = core.area_plans_for(src["doc"], level) if (src and src["doc"] and level) else []
        return self.ap_cache[k]

    def detail_rows(self, sp, i, r, key):
        """'More detail' chips on a model card + the settings of the chips that are on."""
        L = self.lang
        wp = WrapPanel()
        wp.Margin = Thickness(0, 4, 0, 2)
        wp.Children.Add(label(tr(L, "detail"), colour="text2", width=96))
        for k, tk in DETAIL_CHIPS:
            wp.Children.Add(chip(tr(L, tk), bool(r.get(k)), self.make_detail_handler(i, k)))
        sp.Children.Add(wp)
        # outlines of other levels (from all files), drawn dashed: e.g. the building above a basement
        ov = WrapPanel()
        ov.Margin = Thickness(0, 2, 0, 2)
        ov.Children.Add(label(tr(L, "overlays"), colour="text2", width=96))
        chosen = list(r.get("overlays") or [])
        names = []
        for l in self.levels(core.ALL):
            if l[2] > 0 and l[0] != r.get("level") and l[0] not in names:
                names.append(l[0])
        for n in chosen:
            if n not in names:
                names.append(n)
        for n in names:
            ov.Children.Add(chip(n, n in chosen, self.make_overlay_handler(i, n)))
        ov.Children.Add(label(tr(L, "overlays_hint"), colour="muted"))
        sp.Children.Add(ov)
        if r.get("apartments") or r.get("lobbies"):
            plans = self.area_plans(key, r.get("level"))
            if plans:
                items = [u"%s  (%s, %d)" % (p[0], p[1], p[2]) for p in plans]
                pnames = [p[0] for p in plans]
                cb = combo(items, 300)
                cb.SelectedIndex = pnames.index(r.get("area_plan")) if r.get("area_plan") in pnames else 0
                cb.SelectionChanged += self.make_combo_handler(i, "area_plan", cb, pnames)
                line = hrow(label(tr(L, "area_plan"), colour="text2", width=96), cb)
                if r.get("apartments"):
                    cl = combo([tr(L, "lb_" + x) for x in APT_LABELS], 130)
                    cl.SelectedIndex = APT_LABELS.index(r.get("apt_label")) if r.get("apt_label") in APT_LABELS else 0
                    cl.SelectionChanged += self.make_combo_handler(i, "apt_label", cl, APT_LABELS)
                    line.Children.Add(cl)
                sp.Children.Add(line)
            else:
                sp.Children.Add(hrow(label(u"", width=96), label(tr(L, "no_area_plans"), colour="orange")))
        if r.get("lobbies"):
            cm = combo([tr(L, "lm_" + x) for x in LOBBY_MODES], 220)
            cm.SelectedIndex = LOBBY_MODES.index(r.get("lobby_mode")) if r.get("lobby_mode") in LOBBY_MODES else 0
            cm.SelectionChanged += self.make_combo_handler(i, "lobby_mode", cm, LOBBY_MODES)
            sp.Children.Add(hrow(label(tr(L, "lobby_mode"), colour="text2", width=96), cm))

    def make_overlay_handler(self, i, name):
        def h(sender, args):
            self.overlay_toggled(i, name)
        return h

    @safe
    def overlay_toggled(self, i, name):
        lst = list(self.rows[i].get("overlays") or [])
        if name in lst:
            lst.remove(name)
        else:
            lst.append(name)
        self.rows[i]["overlays"] = lst
        self.sel = i
        self.rebuild1()

    def make_detail_handler(self, i, key):
        def h(sender, args):
            self.detail_toggled(i, key)
        return h

    @safe
    def detail_toggled(self, i, key):
        self.rows[i][key] = not bool(self.rows[i].get(key))
        self.sel = i
        self.rebuild1()

    # factories (closures per row)
    def make_row_handler(self, fn, i):
        def h(sender, args):
            fn(i)
        return h

    def make_text_handler(self, i, key, tb):
        def h(sender, args):
            self.text_changed(i, key, tb)
        return h

    def make_source_handler(self, i, src):
        def h(sender, args):
            self.set_source(i, src)
        return h

    def make_link_handler(self, i, cb):
        def h(sender, args):
            self.link_changed(i, cb)
        return h

    def make_level_handler(self, i, cb, names):
        def h(sender, args):
            self.level_changed(i, cb, names)
        return h

    def make_combo_handler(self, i, key, cb, values):
        def h(sender, args):
            self.combo_changed(i, key, cb, values)
        return h

    def make_layer_handler(self, i, key, name):
        def h(sender, args):
            self.layer_toggled(i, key, name)
        return h

    @safe
    def text_changed(self, i, key, tb):
        self.rows[i][key] = (tb.Text or u"").strip()
        if key == "dwg_path":
            self.refresh_panel()

    @safe
    def toggle_row(self, i):
        self.rows[i]["on"] = not self.rows[i].get("on", True)
        self.sel = i
        self.rebuild1()

    @safe
    def remove_row(self, i):
        if len(self.rows) <= 1:
            return
        self.rows.pop(i)
        self.sel = min(self.sel, len(self.rows) - 1)
        self.rebuild1()

    @safe
    def add_click(self, sender, args):
        if len(self.rows) >= MAX_ROWS:
            self.status(tr(self.lang, "e_max", MAX_ROWS), True)
            return
        r = dict(core.ROW_DEFAULTS)
        r.update({"name": u"KEYPLAN %d" % (len(self.rows) + 1), "role": "other", "on": True})
        self.rows.append(r)
        self.sel = len(self.rows) - 1
        self.rebuild1()

    def plan_view_names(self):
        if getattr(self, "_pviews", None) is None:
            try:
                self._pviews = [n for n, _ in core.plan_views(self.doc)]
            except Exception:
                self._pviews = []
        return self._pviews

    @safe
    def set_source(self, i, src):
        self.rows[i]["source"] = src
        if src == "view" and not self.rows[i].get("view"):
            # start with the open plan view (the one the user just set up)
            try:
                av = self.uidoc.ActiveView if self.uidoc is not None else None
                if av is not None and av.Name in self.plan_view_names():
                    self.rows[i]["view"] = av.Name
            except Exception:
                pass
        self.sel = i
        self.rebuild1()

    @safe
    def link_changed(self, i, cb):
        if not self.ready:
            return
        k = cb.SelectedIndex
        if 0 <= k < len(self.sources):
            self.rows[i]["link"] = self.sources[k]["key"]
            self.rows[i]["level"] = u""
        self.sel = i
        self.rebuild1()

    @safe
    def level_changed(self, i, cb, names):
        if not self.ready:
            return
        k = cb.SelectedIndex
        self.rows[i]["level"] = names[k] if 0 <= k < len(names) else u""
        self.rows[i]["area_plan"] = u""          # area plans belong to a level
        self.sel = i
        self.rebuild1()

    @safe
    def combo_changed(self, i, key, cb, values):
        if not self.ready:
            return
        k = cb.SelectedIndex
        if 0 <= k < len(values):
            self.rows[i][key] = values[k]
            self.sel = i
            self.refresh_panel()

    @safe
    def layer_toggled(self, i, key, name):
        lst = list(self.rows[i].get(key) or [])
        if name in lst:
            lst.remove(name)
        else:
            lst.append(name)
        self.rows[i][key] = lst
        self.sel = i
        self.rebuild1()

    @safe
    def browse(self, i):
        from Microsoft.Win32 import OpenFileDialog
        dlg = OpenFileDialog()
        dlg.Filter = tr(self.lang, "dwg_filter")
        cur = self.rows[i].get("dwg_path") or u""
        if cur and os.path.isdir(os.path.dirname(cur)):
            dlg.InitialDirectory = os.path.dirname(cur)
        if dlg.ShowDialog(self) == True:     # noqa: E712 (Nullable[bool])
            self.rows[i]["dwg_path"] = dlg.FileName
            self.sel = i
            self.rebuild1()

    @safe
    def read_layers(self, i):
        r = self.rows[i]
        path = r.get("dwg_path") or u""
        if not os.path.isfile(path):
            self.status(tr(self.lang, "e_file", r.get("name")), True)
            return
        self.status(tr(self.lang, "busy", os.path.basename(path)))
        Mouse.OverrideCursor = Cursors.Wait
        try:
            self.layer_cache[path] = core.dwg_layers(self.doc, path, r.get("dwg_unit", "mm"))
        finally:
            Mouse.OverrideCursor = None
        self.sel = i
        self.rebuild1()
        self.status(u"%d layers" % len(self.layer_cache[path]))

    def rebuild1(self):
        off = self.sv.VerticalOffset
        self.build_step1()
        self.sv.Content = self.p1 if self.step == 1 else self.sv.Content
        self.sv.ScrollToVerticalOffset(off)
        self.refresh_panel()

    def check_step1(self):
        L = self.lang
        on = [r for r in self.rows if r.get("on", True)]
        if not on:
            return tr(L, "e_none")
        seen = set()
        for r in on:
            n = (r.get("name") or u"").strip()
            if not n:
                return tr(L, "e_name")
            if n in seen:
                return tr(L, "e_twice", n)
            seen.add(n)
            if r.get("source") == "dwg":
                if not os.path.isfile(r.get("dwg_path") or u""):
                    return tr(L, "e_file", n)
                if not r.get("outline_layers"):
                    return tr(L, "e_layers", n)
            elif r.get("source") == "view":
                if not r.get("view"):
                    return tr(L, "e_view", n)
            elif not r.get("level"):
                return tr(L, "e_level", n)
        return None

    # ------------------------------------------------------------------ step 2: look
    def build_step2(self):
        L = self.lang
        lk = self.look
        p = StackPanel()
        self.chips2 = {}
        row = hrow(label(u"", width=0))
        for key in ("grids", "voids"):
            b = chip(tr(L, key), bool(lk.get(key)), self.make_look_toggle(key))
            self.chips2[key] = b
            row.Children.Add(b)
        p.Children.Add(row)
        wp = WrapPanel()
        wp.Children.Add(label(tr(L, "bubbles"), colour="text2", width=150))
        self.bubble_chips = {}
        for bkey in BUBBLES:
            b = chip(tr(L, "b_" + bkey), lk.get("bubbles") == bkey, self.make_bubble_handler(bkey))
            self.bubble_chips[bkey] = b
            wp.Children.Add(b)
        wp.Margin = Thickness(0, 4, 0, 4)
        p.Children.Add(wp)
        self.cb_gap = combo([u"%d" % g for g in GAPS], 90)
        self.cb_gap.SelectedIndex = GAPS.index(int(lk["gap_mm"])) if int(lk["gap_mm"]) in GAPS else GAPS.index(1000)
        self.cb_gap.SelectionChanged += self.look_changed_ev
        p.Children.Add(hrow(label(tr(L, "gap"), colour="text2", width=230), self.cb_gap))
        h = label(tr(L, "gap_hint"), colour="muted", wrap=True)
        h.Margin = Thickness(0, 0, 0, 4)
        p.Children.Add(h)
        self.cb_tol = combo([u"%d" % g for g in TOLS], 90)
        self.cb_tol.SelectedIndex = TOLS.index(int(lk["tol_mm"])) if int(lk["tol_mm"]) in TOLS else TOLS.index(300)
        self.cb_tol.SelectionChanged += self.look_changed_ev
        p.Children.Add(hrow(label(tr(L, "tol"), colour="text2", width=230), self.cb_tol))
        self.cb_scale = combo([u""] * len(SCALE_CHOICES), 200)
        self.fill_scale_items()
        sc = int(lk.get("scale") or 0)
        self.cb_scale.SelectedIndex = SCALE_CHOICES.index(sc) if sc in SCALE_CHOICES else 0
        self.cb_scale.SelectionChanged += self.look_changed_ev
        p.Children.Add(hrow(label(tr(L, "scale"), colour="text2", width=230), self.cb_scale))
        # folded styles
        inner = StackPanel()
        self.cb_st = {}
        for key, tkey in (("outline_style", "st_outline"), ("grid_style", "st_grid"), ("bubble_style", "st_bubble"),
                          ("apt_style", "st_apt"), ("core_style", "st_core"), ("lobby_style", "st_lobby"),
                          ("wall_style", "st_wall"), ("column_style", "st_column"), ("ramp_style", "st_ramp"), ("overlay_style", "st_overlay")):
            cb = combo(self.styles, 260)
            if lk.get(key) in self.styles:
                cb.SelectedIndex = self.styles.index(lk.get(key))
            cb.SelectionChanged += self.look_changed_ev
            self.cb_st[key] = cb
            inner.Children.Add(hrow(label(tr(L, tkey), colour="text2", width=110), cb))
        cb = combo(self.text_types, 260)
        if lk.get("text_type") in self.text_types:
            cb.SelectedIndex = self.text_types.index(lk.get("text_type"))
        cb.SelectionChanged += self.look_changed_ev
        self.cb_st["text_type"] = cb
        inner.Children.Add(hrow(label(tr(L, "st_text"), colour="text2", width=110), cb))
        self.cb_fill = combo([tr(L, "fill_none")] + list(self.fill_types), 260)
        if lk.get("lobby_fill") in self.fill_types:
            self.cb_fill.SelectedIndex = self.fill_types.index(lk.get("lobby_fill")) + 1
        self.cb_fill.SelectionChanged += self.look_changed_ev
        inner.Children.Add(hrow(label(tr(L, "lobby_fill"), colour="text2", width=110), self.cb_fill))
        self.cb_reach = combo([u"%d" % x for x in REACHES], 90)
        rv = int(lk.get("lobby_reach_mm") or 3000)
        self.cb_reach.SelectedIndex = REACHES.index(rv) if rv in REACHES else REACHES.index(3000)
        self.cb_reach.SelectionChanged += self.look_changed_ev
        inner.Children.Add(hrow(label(tr(L, "reach"), colour="text2", width=110), self.cb_reach))
        self.tb_fw = textbox(u"%d" % int(lk["fit_w_mm"]), 60)
        self.tb_fh = textbox(u"%d" % int(lk["fit_h_mm"]), 60)
        self.tb_fw.TextChanged += self.fit_changed
        self.tb_fh.TextChanged += self.fit_changed
        inner.Children.Add(hrow(label(tr(L, "fit"), colour="text2", width=110), self.tb_fw, label(u"×"), self.tb_fh))
        self.fold_open = bool(self.look_changed)
        self.fold_head = button(u"", self.fold_click, link=True)
        self.fold_head.HorizontalAlignment = HorizontalAlignment.Left
        self.fold_head.Foreground = Brushes.Black
        self.fold_inner = inner
        inner.Margin = Thickness(18, 6, 0, 2)
        fp = StackPanel()
        fp.Children.Add(self.fold_head)
        fp.Children.Add(inner)
        box = card(fp)
        if self.look_changed:
            box.BorderBrush = C["orange"]
        p.Children.Add(box)
        self.paint_fold()
        return p

    def fill_scale_items(self):
        try:
            fw, fh = int(float(self.tb_fw.Text)), int(float(self.tb_fh.Text))
        except Exception:
            fw, fh = int(self.look["fit_w_mm"]), int(self.look["fit_h_mm"])
        k = self.cb_scale.SelectedIndex
        self.cb_scale.Items.Clear()
        for s in SCALE_CHOICES:
            self.cb_scale.Items.Add(tr(self.lang, "scale_auto", fw, fh) if s == 0 else u"1:%d" % s)
        self.cb_scale.SelectedIndex = k if k >= 0 else 0

    def paint_fold(self):
        L = self.lang
        arrow = u"▾" if self.fold_open else u"▸"
        tail = tr(L, "changed") if self.look_changed else tr(L, "styles_hint")
        self.fold_head.Content = u"%s  %s   %s" % (arrow, tr(L, "styles"), tail)
        self.fold_inner.Visibility = Visibility.Visible if self.fold_open else Visibility.Collapsed

    @safe
    def fold_click(self, sender, args):
        self.fold_open = not self.fold_open
        self.paint_fold()

    def make_look_toggle(self, key):
        def h(sender, args):
            self.look_toggle(key)
        return h

    def make_bubble_handler(self, bkey):
        def h(sender, args):
            self.bubble_set(bkey)
        return h

    @safe
    def look_toggle(self, key):
        self.look[key] = not bool(self.look.get(key))
        paint_chip(self.chips2[key], self.look[key])
        self.refresh_panel()

    @safe
    def bubble_set(self, bkey):
        self.look["bubbles"] = bkey
        for k, b in self.bubble_chips.items():
            paint_chip(b, k == bkey)
        self.refresh_panel()

    @safe
    def look_changed_ev(self, sender, args):
        if not self.ready:
            return
        self.read_look()
        self.refresh_panel()

    @safe
    def fit_changed(self, sender, args):
        if not self.ready:
            return
        self.ready = False
        try:
            self.fill_scale_items()
        finally:
            self.ready = True
        self.read_look()
        self.refresh_panel()

    def read_look(self):
        lk = self.look
        lk["gap_mm"] = float(GAPS[max(0, self.cb_gap.SelectedIndex)])
        lk["tol_mm"] = float(TOLS[max(0, self.cb_tol.SelectedIndex)])
        lk["scale"] = SCALE_CHOICES[max(0, self.cb_scale.SelectedIndex)]
        for key, cb in self.cb_st.items():
            if cb.SelectedItem is not None:
                lk[key] = cb.SelectedItem
        k = self.cb_fill.SelectedIndex
        lk["lobby_fill"] = self.fill_types[k - 1] if 1 <= k <= len(self.fill_types) else u""
        lk["lobby_reach_mm"] = float(REACHES[max(0, self.cb_reach.SelectedIndex)])
        try:
            fw, fh = float(self.tb_fw.Text), float(self.tb_fh.Text)
            if fw > 20 and fh > 20:
                lk["fit_w_mm"], lk["fit_h_mm"] = fw, fh
        except Exception:
            pass

    def check_step2(self):
        try:
            fw, fh = float(self.tb_fw.Text), float(self.tb_fh.Text)
        except Exception:
            return tr(self.lang, "e_fit")
        if fw <= 20 or fh <= 20:
            return tr(self.lang, "e_fit")
        self.read_look()
        return None

    def look_inputs(self):
        d = {}
        for k in core.DEFAULTS:
            if k in self.look and k not in ("rows", "preview_only"):
                d[k] = self.look[k]
        d["lang"] = self.lang
        return d

    # ------------------------------------------------------------------ step 3: create
    def build_step3(self):
        L = self.lang
        p = self.p3
        p.Children.Clear()
        on = [(i, r) for i, r in enumerate(self.rows) if r.get("on", True)]
        p.Children.Add(label(tr(L, "sum_head", len(on)), bold=True, size=14))
        secs = 0.0
        for i, r in on:
            src = (u"%s · %s" % (os.path.basename(r.get("dwg_path") or u""), u", ".join(r.get("outline_layers") or []))
                   if r.get("source") == "dwg" else
                   u"%s: %s" % (tr(L, "view"), r.get("view")) if r.get("source") == "view" else
                   u"%s · %s" % (self.source_label(r.get("link")), r.get("level")))
            sp = StackPanel()
            sp.Children.Add(label(tr(L, "sum_row", r.get("name"), src), bold=True))
            extra = []
            if r.get("source") == "view":
                pass
            elif r.get("source") == "dwg":
                if r.get("detail_layers"):
                    extra.append(tr(L, "layers_detail") + u" " + u", ".join(r.get("detail_layers")))
            else:
                for k, tk in DETAIL_CHIPS:
                    if r.get(k):
                        extra.append(tr(L, tk))
                if r.get("overlays"):
                    extra.append(tr(L, "overlays") + u" " + u", ".join(r.get("overlays")))
            if extra:
                sp.Children.Add(label(tr(L, "sum_detail", u", ".join(extra)), colour="text2"))
            b = self.cached(r)
            if b is not None and not isinstance(b, Exception):
                inf = b["info"]
                s, fits = core.fit_scale(b, core._opts(self.look_inputs()))
                sp.Children.Add(label(tr(L, "sum_prev", inf["size_m"][0], inf["size_m"][1], inf["segments"],
                                         inf["grids"], s), colour="green" if fits else "orange"))
                secs += 0.6
            else:
                est = 12 if r.get("source") == "dwg" else 6
                sp.Children.Add(label(tr(L, "sum_noprev", est), colour="text2"))
                secs += est
            p.Children.Add(card(sp))
        wp = WrapPanel()
        wp.Margin = Thickness(0, 10, 0, 4)
        wp.Children.Add(label(tr(L, "exists"), colour="text2", width=230))
        upd = bool(self.look.get("update"))
        self.ex_chips = [chip(tr(L, "ex_new"), not upd, self.make_update_handler(False)),
                         chip(tr(L, "ex_update"), upd, self.make_update_handler(True))]
        for c in self.ex_chips:
            wp.Children.Add(c)
        p.Children.Add(wp)
        t = label(tr(L, "sum_time", max(1, int(round(secs)))), colour="text2", wrap=True)
        t.Margin = Thickness(0, 10, 0, 0)
        p.Children.Add(t)

    def source_label(self, key):
        for s in self.sources:
            if s["key"] == key:
                if key == core.ALL:
                    return tr(self.lang, "all_models")
                return tr(self.lang, "this_model") if key == u"" else s["short"]
        return key

    def make_update_handler(self, val):
        def h(sender, args):
            self.update_set(val)
        return h

    @safe
    def update_set(self, val):
        self.look["update"] = val
        paint_chip(self.ex_chips[0], not val)
        paint_chip(self.ex_chips[1], val)

    # ------------------------------------------------------------------ live panel
    def build_panel(self):
        L = self.lang
        b = Border()
        b.Width = PANEL_W + 24
        b.Background = C["surface"]
        b.Padding = Thickness(12, 10, 12, 10)
        sp = StackPanel()
        self.cb_pv = combo([], PANEL_W)
        self.cb_pv.SelectionChanged += self.pv_row_changed
        sp.Children.Add(self.cb_pv)
        self.canvas = Canvas()
        self.canvas.Width = PANEL_W - 2          # + 2 px border = the panel's inner width
        self.canvas.Height = PANEL_W - 2
        self.canvas.Background = C["white"]
        self.canvas.ClipToBounds = True
        bd = Border()
        bd.BorderBrush = C["border"]
        bd.BorderThickness = Thickness(1)
        bd.Margin = Thickness(0, 8, 0, 6)
        bd.Child = self.canvas
        sp.Children.Add(bd)
        self.lb_pv = label(u"", colour="text2", wrap=True, width=PANEL_W)
        self.lb_pv.VerticalAlignment = VerticalAlignment.Top     # several lines: never centred over its neighbours
        sp.Children.Add(self.lb_pv)
        bts = hrow(button(tr(L, "preview"), self.preview_click), button(tr(L, "preview_all"), self.preview_all_click),
                   margin=Thickness(0, 8, 0, 0))
        sp.Children.Add(bts)
        b.Child = sp
        return b

    def on_rows(self):
        return [(i, r) for i, r in enumerate(self.rows) if r.get("on", True)]

    def refresh_panel(self):
        was = self.ready
        self.ready = False
        try:
            self.cb_pv.Items.Clear()
            idx = []
            for i, r in self.on_rows():
                self.cb_pv.Items.Add(r.get("name") or u"?")
                idx.append(i)
            self.pv_idx = idx
            # the panel shows the highlighted row, or the first one that is on (self.sel unchanged)
            self.pv_sel = self.sel if self.sel in idx else (idx[0] if idx else -1)
            if idx:
                self.cb_pv.SelectedIndex = idx.index(self.pv_sel)
        finally:
            self.ready = was
        self.draw_preview()

    @safe
    def pv_row_changed(self, sender, args):
        if not self.ready:
            return
        k = self.cb_pv.SelectedIndex
        if 0 <= k < len(self.pv_idx):
            self.sel = self.pv_idx[k]
            if self.step == 1:
                self.rebuild1()
            else:
                self.draw_preview()

    def cached(self, r):
        sig = core.row_signature(dict(core.ROW_DEFAULTS, **r), core._opts(self.look_inputs()))
        return self.cache.get(sig)

    def draw_preview(self):
        L = self.lang
        self.canvas.Children.Clear()
        k = getattr(self, "pv_sel", -1)
        if k < 0 or k >= len(self.rows) or not self.rows[k].get("on", True):
            self.lb_pv.Text = u""
            return
        r = self.rows[k]
        b = self.cached(r)
        if b is None:
            self.lb_pv.Text = tr(L, "pv_none")
            self.lb_pv.Foreground = C["text2"]
            return
        if isinstance(b, Exception):
            self.lb_pv.Text = tr(L, "pv_err", b)
            self.lb_pv.Foreground = C["red"]
            return
        o = core._opts(self.look_inputs())
        s, fits = core.fit_scale(b, o)
        inf = b["info"]
        txt = tr(L, "pv_info", inf["size_m"][0], inf["size_m"][1], inf["segments"], inf["grids"], s, inf["total_s"])
        if inf.get("apartments") or inf.get("lifts") or inf.get("stairs") or inf.get("lobbies"):
            txt += u"\n" + tr(L, "pv_detail", inf.get("apartments", 0), inf.get("lifts", 0),
                              inf.get("stairs", 0), inf.get("lobbies", 0))
        if not fits:
            txt += u"\n" + tr(L, "pv_fit_bad", s)
        for n in b.get("notes") or []:
            txt += u"\n• " + n
        self.lb_pv.Text = txt
        self.lb_pv.Foreground = C["text2"] if fits else C["orange"]
        box = b["box"]
        ext = o["grid_ext_mm"] * s if o.get("grids") else 0.0
        x0, y0, x1, y1 = box[0] - ext, box[1] - ext, box[2] + ext, box[3] + ext
        w, h = max(x1 - x0, 1.0), max(y1 - y0, 1.0)
        pad = 10.0
        k = (PANEL_W - 2 * pad) / max(w, h)
        ox = pad + (PANEL_W - 2 * pad - w * k) / 2.0
        oy = pad + (PANEL_W - 2 * pad - h * k) / 2.0

        def P(pt):
            return Point(ox + (pt[0] - x0) * k, PANEL_W - (oy + (pt[1] - y0) * k))
        if o.get("grids"):
            gbox = (x0, y0, x1, y1)
            for gname, (a, bb) in core.thin_grids(b["grids"], o["bubble_mm"] * s)[0]:
                seg = core.extend_line_to_box(a, bb, gbox)
                if seg is None:
                    continue
                ln = WLine()
                p1, p2 = P(seg[0]), P(seg[1])
                ln.X1, ln.Y1, ln.X2, ln.Y2 = p1.X, p1.Y, p2.X, p2.Y
                ln.Stroke = C["grid"]
                ln.StrokeThickness = 0.8
                ln.StrokeDashArray = _dc([4, 3])
                self.canvas.Children.Add(ln)
        def poly(pts, stroke, thick, fill=None, closed=True):
            if closed:
                pg = Polygon()
            else:
                from System.Windows.Shapes import Polyline
                pg = Polyline()
            pc = PointCollection()
            for pt in pts:
                pc.Add(P(pt))
            pg.Points = pc
            pg.Stroke = stroke
            pg.StrokeThickness = thick
            if fill is not None:
                pg.Fill = fill
            self.canvas.Children.Add(pg)
        for lp in b["loops"]:
            poly(lp, Brushes.Black, 1.4, C["accent_bg"])
        det = b.get("detail") or {}
        for outer, holes in det.get("lobbies", []):
            poly(outer, C["orange"], 0.6, C["lobby_bg"])
        for pts, _lab, _p in det.get("apts", []):
            poly(pts, C["text2"], 0.6)
        for box in det.get("lifts", []):
            poly(box, C["red"], 0.8)
            poly([box[0], box[2]], C["red"], 0.5, closed=False)
            poly([box[1], box[3]], C["red"], 0.5, closed=False)
        for seg in det.get("walls", []):
            poly(seg, C["text2"], 0.6, closed=False)
        for box in det.get("columns", []):
            poly(box, C["muted"], 0.5)
        for h in det.get("ramps", []):
            poly(h, C["accent"], 0.8)
        for lp in det.get("overlays", []):
            pg = poly(lp, C["text2"], 0.8)
        for h in det.get("stairs", []):
            poly(h, C["green"], 0.8)
        for pts in det.get("dwg", []):
            poly(pts, C["text2"], 0.5, closed=False)
        for lp in b["loops"]:                     # outline again on top
            poly(lp, Brushes.Black, 1.4)

    def preview_rows(self, rows):
        L = self.lang
        inputs = self.look_inputs()
        Mouse.OverrideCursor = Cursors.Wait
        try:
            for i, r in rows:
                if self.cached(r) is not None:
                    continue
                self.status(tr(L, "busy", r.get("name")))
                sig = core.row_signature(dict(core.ROW_DEFAULTS, **r), core._opts(inputs))
                try:
                    core.preview_row(self.doc, r, inputs, L, self.cache)
                except Exception as e:
                    self.cache[sig] = Exception(u"%s" % e)
        finally:
            Mouse.OverrideCursor = None
        self.status(u"")
        if self.step == 1:
            self.rebuild1()
        elif self.step == 3:
            self.build_step3()
            self.refresh_panel()
        else:
            self.refresh_panel()

    @safe
    def preview_click(self, sender, args):
        if self.step == 2:
            self.read_look()
        rows = [(i, r) for i, r in self.on_rows() if i == getattr(self, "pv_sel", self.sel)]
        bad = self.row_problem(rows)
        if bad:
            self.status(bad, True)
            return
        self.preview_rows(rows)

    @safe
    def preview_all_click(self, sender, args):
        if self.step == 2:
            self.read_look()
        rows = self.on_rows()
        bad = self.row_problem(rows)
        if bad:
            self.status(bad, True)
            return
        self.preview_rows(rows)

    def row_problem(self, rows):
        L = self.lang
        for i, r in rows:
            n = r.get("name") or u"?"
            if r.get("source") == "dwg":
                if not os.path.isfile(r.get("dwg_path") or u""):
                    return tr(L, "e_file", n)
                if not r.get("outline_layers"):
                    return tr(L, "e_layers", n)
            elif r.get("source") == "view":
                if not r.get("view"):
                    return tr(L, "e_view", n)
            elif not r.get("level"):
                return tr(L, "e_level", n)
        return None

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
                self.read_look()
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
            self.read_look()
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
        inputs = self.look_inputs()
        rows = []
        for r in self.rows:
            if r.get("on", True):
                d = dict(r)
                d["name"] = (d.get("name") or u"").strip()
                rows.append(d)
        inputs["rows"] = rows
        self.inputs = inputs
        look = {}
        for k, v in self.look.items():
            if k not in ("rows", "preview_only", "lang"):
                look[k] = v
        self.remember = {"lang": self.lang,
                         "rows": json.dumps(self.rows, ensure_ascii=False),
                         "look": json.dumps(look, ensure_ascii=False)}
        self.choice = "create"
        self.Close()
