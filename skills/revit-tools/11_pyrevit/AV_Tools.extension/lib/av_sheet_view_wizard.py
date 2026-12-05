# -*- coding: utf-8 -*-
"""
Quản lý Sheet & View - four-step window (Scope -> List -> Action -> Done)
========================================================================
v0.1 (2026-11-25). Plan approved by the user (sketch in the plan). Built to references/03_tool-ui-direction.md:
step bar, chips, live panel on the right, one blue main button, EN | VI remembered, Arial, every WPF handler
wrapped (`safe`), no loop variable reuses a window part, no DoubleCollection([..]).

The window itself never changes the model: the model is read once (av_sheet_view.scan); filters, checks and the
rename preview are pure.
Actions: "export" (CSV saved from the window, the window stays open), "select" (the window closes, the button
selects the rows in Revit), "rename" (v0.2: rule + live before / after preview in step 3; the window closes and the
button applies .plan with av_sheet_view.apply_rename, one Ctrl+Z). Settings / duplicate are shown greyed.
After ShowDialog: .choice = "select" | "rename" | None, .ids, .plan, .remember (settings to keep), .lang.
"""
from System.Windows import (Window, Thickness, WindowStartupLocation, ResizeMode, VerticalAlignment,
                            TextWrapping, FontWeights, CornerRadius, GridLength, GridUnitType,
                            HorizontalAlignment, Visibility)
from System.Windows.Controls import (TextBlock, StackPanel, Orientation, Button, TextBox, ScrollViewer,
                                     ScrollBarVisibility, DockPanel, Dock, Border, CheckBox, Grid,
                                     ColumnDefinition, Image, ComboBox)
from System.Windows.Media import SolidColorBrush, Color, Brushes, FontFamily
from System.Windows.Media.Imaging import BitmapImage
from System.Windows.Input import Cursors
from System import Uri

import av_sheet_view as SV

LAST_ERROR = []
FIRST_ROWS = 80          # rows shown before "… N more · show"
SIDE_W = 300.0
SOON = ["settings", "duplicate"]                    # phases C-D
ACTIONS = ("export", "select", "rename")
RN_FLAGS = ("upper", "drop_copy", "tidy")
RN_TEXTS = ("find", "replace", "before", "after")

TXT = {
    "en": {"title": u"Sheet & View manager", "s1": u"1 Scope", "s2": u"2 List", "s3": u"3 Action", "s4": u"4 Done",
           "what": u"What to look at", "sheets": u"Sheets (%d)", "views": u"Views (%d)",
           "iso": u"Follow ISO settings", "iso_tip": u"Company naming checks from 02_naming: sheet number "
           u"<Prefix>.NN.NN, folder = number, drawing set, templates of the folder, names in capitals with accents.",
           "iso_share": u"%d of %d sheet numbers follow <Prefix>.NN.NN.",
           "iso_low": u"This model uses another numbering: switch 'Follow ISO settings' off to hide those warnings.",
           "count_as": u"Also count as 'not on a sheet'", "k_3d": u"3D views", "k_legend": u"Legends",
           "k_schedule": u"Schedules",
           "ro": u"Unused views and empty sheets are only listed, never deleted: delete them by hand in Revit if "
                 u"you want (select them in step 3). The model changes only with 'Rename / renumber' and the blue "
                 u"button in step 4.",
           "a_rename_tip": u"Change names or numbers of the rows: find / replace, add before / after, CAPITALS, "
                           u"drop 'Copy n', or ISO sheet numbers. Preview below; one Ctrl+Z undoes it all.",
           "rn_field": u"Change", "f_name": u"Sheet name", "f_number": u"Sheet number", "f_vname": u"View name",
           "rn_iso": u"ISO numbers", "rn_off": u"Off",
           "rn_iso_tip": u"Each sheet gets <prefix>.<NN of its 'Lọc Thư Mục Sheet'>.<next free number>, in the "
                         u"order of the current numbers. Covers / lists are left as they are.",
           "rn_find": u"Find", "rn_replace": u"Replace with", "rn_case": u"Match case", "rn_before": u"Add before",
           "rn_after": u"Add after", "rn_upper": u"CAPITALS", "rn_drop_copy": u"Drop 'Copy n'",
           "rn_tidy": u"Tidy spaces", "rn_preview": u"Preview", "rn_with": u"already used by %s",
           "rn_more": u"… %d more · show",
           "e_nothing": u"Nothing would change: set a rule (or every row is left as it is, see the red lines).",
           "sum_rename": u"%d will be renamed in one go: one Ctrl+Z ('AV Đổi tên sheet / view') undoes it all. "
                         u"Nothing is saved or synced.",
           "sum_rename_skip": u"%d left as they are (red ones can't change: see step 3).",
           "sum_modify": u"This changes the model.", "go_rename": u"Rename %d",
           "search": u"Filter", "only": u"Only problems", "all_shown": u"Tick all shown", "untick": u"Untick all",
           "covers": u"Covers / lists", "other_num": u"Other numbering", "folder": u"Folder", "any": u"(any folder)",
           "on": u"On a sheet", "off": u"Not on a sheet",
           "g_plan": u"Plans", "g_ceiling": u"Ceiling", "g_section": u"Sections", "g_elevation": u"Elevations",
           "g_detail": u"Details", "g_drafting": u"Drafting", "g_3d": u"3D", "g_legend": u"Legends",
           "g_schedule": u"Schedules", "g_other": u"Other",
           "more": u"… %d more · show", "none": u"Nothing matches the filters.",
           "a_export": u"Save list (CSV)", "a_select": u"Select in Revit", "a_rename": u"Rename / renumber",
           "a_settings": u"Edit settings", "a_duplicate": u"Duplicate sheets",
           "soon": u"Coming in the next version.",
           "a_export_tip": u"A CSV file (opens in Excel) of the rows, with their problems in words.",
           "a_select_tip": u"The window closes and the rows are selected in Revit (Project Browser), e.g. to "
                           u"delete unused views by hand. Nothing is changed.",
           "applies": u"Applies to: %s", "ticked_n": u"the %d ticked row(s)", "shown_n": u"the %d row(s) shown "
           u"(nothing ticked)",
           "sum_mode": u"%s · %d row(s)", "sum_export": u"A CSV file will be saved where you choose. The window "
           u"stays open.", "sum_select": u"The window closes and %d element(s) are selected in Revit.",
           "sum_ro": u"Nothing in the model changes.",
           "back": u"Back", "next": u"Next", "cancel": u"Close", "go_export": u"Save list…",
           "go_select": u"Select %d in Revit",
           "e_rows": u"No row: change the filters.", "e_action": u"Pick an action.",
           "e_soon": u"This action comes in the next version.",
           "saved": u"Saved %d row(s): %s", "save_fail": u"Could not save: %s", "error": u"Error: %s",
           "foot": u"%d shown · %d ticked", "total": u"In this model", "n_ok": u"%d OK", "n_warn": u"%d to check",
           "n_bad": u"%d problem(s)", "pick": u"Click a name to see it here.", "t_num": u"Number",
           "t_tb": u"Title block", "t_views": u"%d view(s), %d schedule(s)", "t_type": u"Type",
           "t_level": u"Level", "t_scale": u"Scale", "t_tpl": u"Template", "t_sheet": u"Sheet",
           "t_nosheet": u"not on a sheet", "t_none": u"(none)", "t_ok": u"No problem found.",
           "scan": u"Read %d sheets and %d views in %.1f s."},
    "vi": {"title": u"Quản lý Sheet & View", "s1": u"1 Phạm vi", "s2": u"2 Danh sách", "s3": u"3 Thao tác",
           "s4": u"4 Xong", "what": u"Xem gì", "sheets": u"Sheet (%d)", "views": u"View (%d)",
           "iso": u"Theo quy định ISO", "iso_tip": u"Kiểm tra đặt tên của công ty (02_naming): số hiệu "
           u"<Tiền tố>.NN.NN, thư mục = số hiệu, bộ hồ sơ, template của thư mục, tên viết hoa có dấu.",
           "iso_share": u"%d / %d số hiệu sheet theo <Tiền tố>.NN.NN.",
           "iso_low": u"Mô hình này dùng cách đánh số khác: tắt 'Theo quy định ISO' để ẩn các cảnh báo đó.",
           "count_as": u"Tính thêm là 'chưa lên sheet'", "k_3d": u"View 3D", "k_legend": u"Legend",
           "k_schedule": u"Bảng thống kê",
           "ro": u"View không dùng và sheet trống chỉ được liệt kê, không bao giờ bị xoá: muốn xoá thì xoá tay "
                 u"trong Revit (chọn chúng ở bước 3). Mô hình chỉ thay đổi với 'Đổi tên / số hiệu' và nút xanh ở "
                 u"bước 4.",
           "a_rename_tip": u"Đổi tên hoặc số hiệu các dòng: tìm / thay, thêm trước / sau, VIẾT HOA, bỏ 'Copy n', "
                           u"hoặc số hiệu ISO. Xem trước bên dưới; một Ctrl+Z hoàn tác tất cả.",
           "rn_field": u"Đổi", "f_name": u"Tên sheet", "f_number": u"Số hiệu sheet", "f_vname": u"Tên view",
           "rn_iso": u"Số hiệu ISO", "rn_off": u"Tắt",
           "rn_iso_tip": u"Mỗi sheet nhận <tiền tố>.<NN của 'Lọc Thư Mục Sheet'>.<số trống tiếp theo>, theo thứ "
                         u"tự số hiệu hiện tại. Bìa / danh mục giữ nguyên.",
           "rn_find": u"Tìm", "rn_replace": u"Thay bằng", "rn_case": u"Phân biệt hoa thường",
           "rn_before": u"Thêm trước", "rn_after": u"Thêm sau", "rn_upper": u"VIẾT HOA", "rn_drop_copy": u"Bỏ 'Copy n'",
           "rn_tidy": u"Gọn khoảng trắng", "rn_preview": u"Xem trước", "rn_with": u"trùng với %s",
           "rn_more": u"… thêm %d · hiện",
           "e_nothing": u"Không có gì để đổi: đặt quy tắc (hoặc mọi dòng đều giữ nguyên, xem dòng đỏ).",
           "sum_rename": u"%d dòng sẽ được đổi một lần: một Ctrl+Z ('AV Đổi tên sheet / view') hoàn tác tất cả. "
                         u"Không lưu, không đồng bộ.",
           "sum_rename_skip": u"%d dòng giữ nguyên (dòng đỏ không đổi được: xem bước 3).",
           "sum_modify": u"Thao tác này thay đổi mô hình.", "go_rename": u"Đổi %d",
           "search": u"Lọc", "only": u"Chỉ có vấn đề", "all_shown": u"Chọn hết đang hiện", "untick": u"Bỏ chọn hết",
           "covers": u"Bìa / danh mục", "other_num": u"Số hiệu khác", "folder": u"Thư mục", "any": u"(mọi thư mục)",
           "on": u"Đã lên sheet", "off": u"Chưa lên sheet",
           "g_plan": u"Mặt bằng", "g_ceiling": u"Trần", "g_section": u"Mặt cắt", "g_elevation": u"Mặt đứng",
           "g_detail": u"Chi tiết", "g_drafting": u"Drafting", "g_3d": u"3D", "g_legend": u"Legend",
           "g_schedule": u"Thống kê", "g_other": u"Khác",
           "more": u"… thêm %d · hiện", "none": u"Không có dòng nào khớp bộ lọc.",
           "a_export": u"Lưu danh sách (CSV)", "a_select": u"Chọn trong Revit", "a_rename": u"Đổi tên / số hiệu",
           "a_settings": u"Sửa thiết lập", "a_duplicate": u"Nhân bản sheet",
           "soon": u"Có ở phiên bản sau.",
           "a_export_tip": u"File CSV (mở bằng Excel) của các dòng, kèm vấn đề bằng lời.",
           "a_select_tip": u"Cửa sổ đóng và các dòng được chọn trong Revit (Project Browser), vd. để xoá tay view "
                           u"không dùng. Không thay đổi gì.",
           "applies": u"Áp dụng cho: %s", "ticked_n": u"%d dòng đã chọn", "shown_n": u"%d dòng đang hiện "
           u"(chưa chọn dòng nào)",
           "sum_mode": u"%s · %d dòng", "sum_export": u"File CSV sẽ được lưu ở nơi bạn chọn. Cửa sổ vẫn mở.",
           "sum_select": u"Cửa sổ đóng và %d đối tượng được chọn trong Revit.",
           "sum_ro": u"Không thay đổi gì trong mô hình.",
           "back": u"Quay lại", "next": u"Tiếp", "cancel": u"Đóng", "go_export": u"Lưu danh sách…",
           "go_select": u"Chọn %d trong Revit",
           "e_rows": u"Không có dòng nào: đổi bộ lọc.", "e_action": u"Hãy chọn một thao tác.",
           "e_soon": u"Thao tác này có ở phiên bản sau.",
           "saved": u"Đã lưu %d dòng: %s", "save_fail": u"Không lưu được: %s", "error": u"Lỗi: %s",
           "foot": u"%d đang hiện · %d đã chọn", "total": u"Trong mô hình", "n_ok": u"%d đạt",
           "n_warn": u"%d cần xem", "n_bad": u"%d lỗi", "pick": u"Bấm vào tên để xem ở đây.", "t_num": u"Số hiệu",
           "t_tb": u"Khung tên", "t_views": u"%d view, %d bảng", "t_type": u"Loại", "t_level": u"Tầng",
           "t_scale": u"Tỉ lệ", "t_tpl": u"Template", "t_sheet": u"Sheet", "t_nosheet": u"chưa lên sheet",
           "t_none": u"(không)", "t_ok": u"Không thấy vấn đề.",
           "scan": u"Đã đọc %d sheet và %d view trong %.1f s."},
}


def _brush(r, g, b):
    return SolidColorBrush(Color.FromRgb(r, g, b))


BLUE = _brush(30, 110, 210)
GREY = _brush(120, 120, 120)
LIGHT = _brush(235, 240, 247)
LINE = _brush(205, 210, 218)
ORANGE = _brush(214, 120, 20)
RED = _brush(200, 40, 40)
GREEN = _brush(40, 140, 70)
ARIAL = FontFamily("Arial")
LEVEL_BRUSH = {"ok": GREEN, "warn": ORANGE, "bad": RED, "info": GREY}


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


def default_saver(window, file_name):
    """Save dialog -> path or None (a file the user picks; nothing else is written)."""
    from Microsoft.Win32 import SaveFileDialog
    dlg = SaveFileDialog()
    dlg.FileName = file_name
    dlg.DefaultExt = ".csv"
    dlg.Filter = "CSV (*.csv)|*.csv"
    ok = dlg.ShowDialog(window)
    return dlg.FileName if ok else None


class SheetViewWindow(Window):
    def __init__(self, doc, remembered, icon_path=None, data=None, saver=None):
        self.doc = doc
        self.lang = remembered("lang", "en") if remembered("lang", "en") in TXT else "en"
        self.mode = remembered("mode", "sheets") if remembered("mode", "sheets") in ("sheets", "views") else "sheets"
        self.iso = bool(remembered("iso", True))
        extra = remembered("extra_kinds", u"") or u""
        self.extra = set([k for k in extra.split(u",") if k in ("3d", "legend", "schedule")])
        self.action = remembered("action", "export") if remembered("action", "export") in ACTIONS else "export"
        self.rule = SV.empty_rule()
        if remembered("rn_field", "name") in SV.RN_FIELDS:
            self.rule["field"] = remembered("rn_field", "name")
        self.rn_show_all = False
        self._plan_cache = None
        self._typing = None                 # DispatcherTimer: preview redrawn after a short pause in typing
        self.step = 1
        self.choice = None
        self.ids = []
        self.plan = None
        self.remember = {}
        self.saver = saver or default_saver
        self.icon_path = icon_path
        self.data = data if data is not None else SV.scan(doc, self._opts())
        if data is not None:
            SV.apply_checks(self.data, self._opts())
        self.codes = set()
        self.only = False
        self.groups = set()
        self.prefixes = set()
        self.folder = None
        self.on_sheet = None
        self.search_text = u""
        self.ticked = {"sheets": set(), "views": set()}
        self.focus = None
        self.show_all = False
        self.Width = 1040
        self.Height = 680
        self.MinWidth = 860
        self.MinHeight = 540
        self.ResizeMode = ResizeMode.CanResize
        self.WindowStartupLocation = WindowStartupLocation.CenterScreen
        self.FontFamily = ARIAL
        self.FontSize = 12
        self._build()
        self.Closed += self._on_closed
        self._refresh()
        self._status(self.t("scan") % (len(self.data["sheets"]), len(self.data["views"]),
                                       self.data.get("timing_s") or 0.0), GREY)

    # ---------------------------------------------------------------- data
    def t(self, key):
        return TXT[self.lang].get(key) or TXT["en"].get(key, key)

    def _opts(self):
        kinds = list(SV.NOT_ON_SHEET_DEFAULT)
        for k in ("3d", "legend", "schedule"):
            if k in self.extra:
                kinds.append(k)
        return {"iso": self.iso, "not_on_sheet_kinds": kinds}

    def _rows(self):
        """Rows of the current mode passing the filters (pure)."""
        if self.mode == "sheets":
            return SV.filter_rows(self.data, "sheets", codes=self.codes, search=self.search_text,
                                  prefixes=self.prefixes, folder=self.folder, only_problems=self.only)
        return SV.filter_rows(self.data, "views", codes=self.codes, search=self.search_text, groups=self.groups,
                              on_sheet=self.on_sheet, only_problems=self.only)

    def _targets(self):
        """Ticked rows (in list order), else every row shown."""
        rows = self._rows()
        tk = self.ticked[self.mode]
        if tk:
            out = []
            for r in self.data[self.mode]:
                if r["id"] in tk:
                    out.append(r)
            return out
        return rows

    def _plan(self):
        """Rename preview of the targets with the current rule (pure). Kept until the rule, the mode or the targets
        change: P4 all 1,243 views = 0.37 s per plan in IronPython, so it is never computed twice for one click."""
        targets = self._targets()
        key = (self.mode, repr(sorted(self.rule.items())), tuple([r["id"] for r in targets]))
        if self._plan_cache is None or self._plan_cache[0] != key:
            self._plan_cache = (key, SV.plan_rename(self.data, self.mode, targets, self.rule))
        return self._plan_cache[1]

    def _by_id(self, rid):
        for r in self.data[self.mode]:
            if r["id"] == rid:
                return r
        return None

    # ---------------------------------------------------------------- parts
    def _chip(self, text, on, handler, tip=None, tag=None, enabled=True):
        chip = Border()
        chip.CornerRadius = CornerRadius(12)
        chip.Padding = Thickness(12, 4, 12, 4)
        chip.Margin = Thickness(0, 0, 6, 6)
        chip.BorderThickness = Thickness(1)
        chip.BorderBrush = BLUE if on else LINE
        chip.Background = BLUE if on else Brushes.White
        chip.Cursor = Cursors.Hand if enabled else Cursors.Arrow
        label = TextBlock()
        label.Text = text
        label.Foreground = Brushes.White if on else Brushes.Black
        chip.Child = label
        if tip:
            chip.ToolTip = tip
        chip.Tag = tag
        if enabled:
            chip.MouseLeftButtonUp += handler
        else:
            chip.Opacity = 0.45
        return chip

    def _button(self, text, handler, main=False):
        btn = Button()
        btn.Content = text
        btn.Padding = Thickness(16, 5, 16, 5)
        btn.Margin = Thickness(6, 0, 0, 0)
        btn.MinWidth = 80
        if main:
            btn.Background = BLUE
            btn.Foreground = Brushes.White
            btn.BorderBrush = BLUE
            btn.FontWeight = FontWeights.Bold
        btn.Click += handler
        return btn

    def _text(self, text, brush=None, size=None, bold=False, margin=None, wrap=True):
        tb = TextBlock()
        tb.Text = text
        if brush is not None:
            tb.Foreground = brush
        if size:
            tb.FontSize = size
        if bold:
            tb.FontWeight = FontWeights.Bold
        if wrap:
            tb.TextWrapping = TextWrapping.Wrap
        tb.Margin = margin or Thickness(0, 0, 0, 4)
        return tb

    def _hrow(self, margin=None):
        sp = StackPanel()
        sp.Orientation = Orientation.Horizontal
        sp.Margin = margin or Thickness(0, 0, 0, 2)
        return sp

    def _wrap_row(self):
        from System.Windows.Controls import WrapPanel
        wp = WrapPanel()
        wp.Margin = Thickness(0, 0, 0, 2)
        return wp

    def _status(self, text, brush=None):
        self.status.Text = text
        self.status.Foreground = brush or GREY

    def _vis(self, on):
        return Visibility.Visible if on else Visibility.Collapsed

    def _build(self):
        root = DockPanel()
        root.Margin = Thickness(14)
        self.Content = root
        head = DockPanel()
        head.Margin = Thickness(0, 0, 0, 8)
        DockPanel.SetDock(head, Dock.Top)
        root.Children.Add(head)
        self.lang_box = self._hrow()
        DockPanel.SetDock(self.lang_box, Dock.Right)
        head.Children.Add(self.lang_box)
        title_box = self._hrow()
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
        self.step_bar = self._hrow(Thickness(0, 0, 0, 10))
        DockPanel.SetDock(self.step_bar, Dock.Top)
        root.Children.Add(self.step_bar)
        self.status = TextBlock()
        self.status.TextWrapping = TextWrapping.Wrap
        self.status.Margin = Thickness(0, 6, 0, 0)
        DockPanel.SetDock(self.status, Dock.Bottom)
        root.Children.Add(self.status)
        foot = DockPanel()
        foot.Margin = Thickness(0, 10, 0, 0)
        DockPanel.SetDock(foot, Dock.Bottom)
        root.Children.Add(foot)
        right_btns = self._hrow(Thickness(0))
        DockPanel.SetDock(right_btns, Dock.Right)
        foot.Children.Add(right_btns)
        self.btn_cancel = self._button(u"", self._on_cancel)
        self.btn_back = self._button(u"", self._on_back)
        self.btn_next = self._button(u"", self._on_next, main=True)
        right_btns.Children.Add(self.btn_cancel)
        right_btns.Children.Add(self.btn_back)
        right_btns.Children.Add(self.btn_next)
        self.foot_note = TextBlock()
        self.foot_note.Foreground = GREY
        self.foot_note.VerticalAlignment = VerticalAlignment.Center
        foot.Children.Add(self.foot_note)
        body = Grid()
        col_a = ColumnDefinition()
        col_a.Width = GridLength(1, GridUnitType.Star)
        col_b = ColumnDefinition()
        col_b.Width = GridLength(SIDE_W + 24)
        body.ColumnDefinitions.Add(col_a)
        body.ColumnDefinitions.Add(col_b)
        root.Children.Add(body)
        self.page = DockPanel()
        Grid.SetColumn(self.page, 0)
        body.Children.Add(self.page)
        side = Border()
        side.Background = LIGHT
        side.CornerRadius = CornerRadius(6)
        side.Padding = Thickness(12)
        side.Margin = Thickness(12, 0, 0, 0)
        Grid.SetColumn(side, 1)
        body.Children.Add(side)
        side_scroll = ScrollViewer()
        side_scroll.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        side.Child = side_scroll
        self.side_panel = StackPanel()
        side_scroll.Content = self.side_panel

    # ---------------------------------------------------------------- refresh
    def _refresh(self):
        self.Title = self.t("title")
        self.title_text.Text = self.t("title")
        self.lang_box.Children.Clear()
        self.lang_box.Children.Add(self._chip(u"EN", self.lang == "en", self._on_lang, tag="en"))
        self.lang_box.Children.Add(self._chip(u"VI", self.lang == "vi", self._on_lang, tag="vi"))
        self.step_bar.Children.Clear()
        for k in (1, 2, 3, 4):
            pill = Border()
            pill.CornerRadius = CornerRadius(6)
            pill.Padding = Thickness(10, 3, 10, 3)
            pill.Margin = Thickness(0, 0, 6, 0)
            pill.Background = BLUE if k == self.step else (LIGHT if k < self.step else Brushes.White)
            pill.BorderBrush = LINE
            pill.BorderThickness = Thickness(1)
            pill.Tag = k
            pill.Cursor = Cursors.Hand if k < self.step else Cursors.Arrow
            word = TextBlock()
            word.Text = (u"✓ " if k < self.step else u"") + self.t("s%d" % k)
            word.Foreground = Brushes.White if k == self.step else Brushes.Black
            pill.Child = word
            pill.MouseLeftButtonUp += self._on_step_click
            self.step_bar.Children.Add(pill)
        self.btn_cancel.Content = self.t("cancel")
        self.btn_back.Content = self.t("back")
        self.btn_back.Visibility = self._vis(self.step > 1)
        if self.step < 4:
            self.btn_next.Content = self.t("next")
        elif self.action == "export":
            self.btn_next.Content = self.t("go_export")
        elif self.action == "rename":
            self.btn_next.Content = self.t("go_rename") % self._plan()["n_change"]
        else:
            self.btn_next.Content = self.t("go_select") % len(self._targets())
        self.page.Children.Clear()
        if self.step == 1:
            self._page_scope()
        elif self.step == 2:
            self._page_list()
        elif self.step == 3:
            self._page_action()
        else:
            self._page_done()
        self._fill_side()
        self._fill_foot()

    def _fill_foot(self):
        self.foot_note.Text = self.t("foot") % (len(self._rows()), len(self.ticked[self.mode]))

    # ---- step 1: scope
    def _page_scope(self):
        col = StackPanel()
        self.page.Children.Add(col)
        col.Children.Add(self._text(self.t("what"), bold=True, margin=Thickness(0, 0, 0, 6)))
        row1 = self._hrow()
        col.Children.Add(row1)
        row1.Children.Add(self._chip(self.t("sheets") % len(self.data["sheets"]), self.mode == "sheets",
                                     self._on_mode, tag="sheets"))
        row1.Children.Add(self._chip(self.t("views") % len(self.data["views"]), self.mode == "views",
                                     self._on_mode, tag="views"))
        row2 = self._hrow(Thickness(0, 8, 0, 2))
        col.Children.Add(row2)
        row2.Children.Add(self._chip(self.t("iso"), self.iso, self._on_iso, self.t("iso_tip")))
        ok, total = self.data.get("iso_share") or SV.iso_share(self.data["sheets"])
        if total:
            low = ok * 2 < total                 # most numbers follow another scheme (older project)
            col.Children.Add(self._text(self.t("iso_share") % (ok, total), ORANGE if low else GREY, 11))
            if low and self.iso:
                col.Children.Add(self._text(self.t("iso_low"), ORANGE, 11))
        if self.mode == "views":
            col.Children.Add(self._text(self.t("count_as"), bold=True, margin=Thickness(0, 10, 0, 6)))
            row3 = self._hrow()
            col.Children.Add(row3)
            for k in ("3d", "legend", "schedule"):
                row3.Children.Add(self._chip(self.t("k_" + k), k in self.extra, self._on_extra, tag=k))
        col.Children.Add(self._text(self.t("ro"), GREY, 11, margin=Thickness(0, 14, 0, 0)))

    # ---- step 2: list
    def _page_list(self):
        top = StackPanel()
        DockPanel.SetDock(top, Dock.Top)
        self.page.Children.Add(top)
        bar = DockPanel()
        bar.Margin = Thickness(0, 0, 0, 6)
        top.Children.Add(bar)
        label = self._text(self.t("search"), wrap=False, margin=Thickness(0, 0, 6, 0))
        label.VerticalAlignment = VerticalAlignment.Center
        DockPanel.SetDock(label, Dock.Left)
        bar.Children.Add(label)
        self.search = TextBox()
        self.search.Padding = Thickness(4, 3, 4, 3)
        self.search.Text = self.search_text
        self.search.TextChanged += self._on_search
        bar.Children.Add(self.search)
        # problem chips with counts (counted on the mode's rows before the problem filter)
        base = SV.filter_rows(self.data, self.mode)
        cnt = SV.code_counts(base)
        probs = self._wrap_row()
        top.Children.Add(probs)
        probs.Children.Add(self._chip(self.t("only"), self.only, self._on_only))
        order = SV.SHEET_CODES if self.mode == "sheets" else SV.VIEW_CODES
        for code in order:
            n = cnt.get(code, 0)
            if not n and code not in self.codes:
                continue
            chip = self._chip(u"%s %d" % (SV.problem_text(code, self.lang), n), code in self.codes, self._on_code,
                              SV.problem_text(code, self.lang, True), tag=code)
            chip.BorderBrush = LEVEL_BRUSH[SV.problem_level(code)] if code not in self.codes else BLUE
            probs.Children.Add(chip)
        filt = self._wrap_row()
        top.Children.Add(filt)
        if self.mode == "sheets":
            found = []
            for r in self.data["sheets"]:
                p = SV.parse_number(r["number"])
                pre = p[0] if p else (u"" if SV.is_cover_number(r["number"]) else u"?")
                if pre not in found:
                    found.append(pre)
            for pre in found:
                lab = self.t("covers") if pre == u"" else (self.t("other_num") if pre == u"?" else pre)
                filt.Children.Add(self._chip(lab, pre in self.prefixes, self._on_prefix, tag=pre))
            folders = []
            for r in self.data["sheets"]:
                f = (r.get("params") or {}).get(SV.P_FOLDER, u"")
                if f and f not in folders:
                    folders.append(f)
            folders.sort(key=SV.natural_key)
            if folders:
                self.folder_combo = ComboBox()
                self.folder_combo.Width = 220
                self.folder_combo.Margin = Thickness(4, 0, 0, 6)
                self.folder_combo.Items.Add(self.t("any"))
                for f in folders:
                    self.folder_combo.Items.Add(f)
                self._folders = [None] + folders
                self.folder_combo.SelectedIndex = self._folders.index(self.folder) if self.folder in self._folders \
                    else 0
                self.folder_combo.SelectionChanged += self._on_folder
                filt.Children.Add(self.folder_combo)
        else:
            present = []
            for r in self.data["views"]:
                if r["group"] not in present:
                    present.append(r["group"])
            for g, _names in SV.KIND_GROUPS + [("other", [])]:
                if g in present:
                    filt.Children.Add(self._chip(self.t("g_" + g), g in self.groups, self._on_group, tag=g))
            filt.Children.Add(self._chip(self.t("on"), self.on_sheet is True, self._on_onsheet, tag="on"))
            filt.Children.Add(self._chip(self.t("off"), self.on_sheet is False, self._on_onsheet, tag="off"))
        ticks = self._hrow(Thickness(0, 0, 0, 4))
        top.Children.Add(ticks)
        ticks.Children.Add(self._chip(self.t("all_shown"), False, self._on_tick_all))
        ticks.Children.Add(self._chip(self.t("untick"), False, self._on_untick))
        frame = Border()
        frame.BorderBrush = LINE
        frame.BorderThickness = Thickness(1)
        self.page.Children.Add(frame)
        scroll = ScrollViewer()
        scroll.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        frame.Child = scroll
        self.list_panel = StackPanel()
        self.list_panel.Margin = Thickness(6)
        scroll.Content = self.list_panel
        self._fill_list()

    def _row_label(self, r):
        if self.mode == "sheets":
            return u"%s   %s" % (r["number"], r["name"])
        where = u", ".join(r["sheet_numbers"]) if r["sheet_numbers"] else u"—"
        kind = self.t("g_" + r["group"])
        names = dict(SV.KIND_GROUPS).get(r["group"]) or []
        if names and r["type"] != names[0]:          # e.g. AreaPlan / EngineeringPlan named like the floor plan
            kind = u"%s (%s)" % (kind, r["type"])
        if r.get("level"):
            kind = u"%s · %s" % (kind, r["level"])
        return u"%s   ·  %s  ·  %s" % (r["name"], kind, where)

    def _fill_list(self):
        self.list_panel.Children.Clear()
        rows = self._rows()
        if not rows:
            self.list_panel.Children.Add(self._text(self.t("none"), GREY))
            return
        n_show = len(rows) if self.show_all else min(len(rows), FIRST_ROWS)
        tk = self.ticked[self.mode]
        for r in rows[:n_show]:
            line = DockPanel()
            line.Margin = Thickness(0, 2, 0, 2)
            marks = self._hrow(Thickness(10, 0, 0, 0))
            DockPanel.SetDock(marks, Dock.Right)
            line.Children.Add(marks)
            for code in r.get("problems") or []:
                bar = Border()                      # status as short coloured lines, words on hover
                bar.Width = 14
                bar.Height = 5
                bar.Margin = Thickness(2, 0, 0, 0)
                bar.CornerRadius = CornerRadius(2)
                bar.Background = LEVEL_BRUSH[SV.problem_level(code)]
                bar.VerticalAlignment = VerticalAlignment.Center
                bar.ToolTip = SV.problem_text(code, self.lang, True)
                marks.Children.Add(bar)
            box = CheckBox()
            box.IsChecked = r["id"] in tk
            box.Tag = r["id"]
            box.VerticalAlignment = VerticalAlignment.Center
            box.Checked += self._on_tick
            box.Unchecked += self._on_tick
            DockPanel.SetDock(box, Dock.Left)
            line.Children.Add(box)
            name = self._text(self._row_label(r), BLUE if r["id"] == self.focus else Brushes.Black, wrap=False,
                              margin=Thickness(4, 0, 0, 0))
            name.Tag = r["id"]
            name.Cursor = Cursors.Hand
            name.MouseLeftButtonUp += self._on_focus
            line.Children.Add(name)
            self.list_panel.Children.Add(line)
        if n_show < len(rows):
            more = self._text(self.t("more") % (len(rows) - n_show), BLUE, margin=Thickness(0, 6, 0, 0))
            more.Cursor = Cursors.Hand
            more.MouseLeftButtonUp += self._on_more
            self.list_panel.Children.Add(more)

    # ---- step 3: action
    def _page_action(self):
        col = StackPanel()
        DockPanel.SetDock(col, Dock.Top)
        self.page.Children.Add(col)
        acts = self._wrap_row()
        col.Children.Add(acts)
        for key in ACTIONS:
            acts.Children.Add(self._chip(self.t("a_" + key), self.action == key, self._on_action,
                                         self.t("a_%s_tip" % key), tag=key))
        for key in SOON:
            if key == "duplicate" and self.mode != "sheets":
                continue
            acts.Children.Add(self._chip(self.t("a_" + key), False, self._on_action, self.t("soon"), tag=key,
                                         enabled=False))
        tk = len(self.ticked[self.mode])
        what = (self.t("ticked_n") % tk) if tk else (self.t("shown_n") % len(self._rows()))
        col.Children.Add(self._text(self.t("applies") % what, margin=Thickness(0, 10, 0, 4)))
        col.Children.Add(self._text(self.t("a_%s_tip" % self.action), GREY, 11))
        if self.action == "rename":
            self._rename_panel(col)
        else:
            self.page.Children.Add(StackPanel())          # last child fills the page

    # ---- step 3, rename: rule + live preview
    def _text_box(self, key, width=170):
        box = TextBox()
        box.Width = width
        box.Padding = Thickness(4, 2, 4, 2)
        box.Margin = Thickness(4, 0, 12, 0)
        box.Text = self.rule.get(key) or u""
        box.Tag = key
        box.TextChanged += self._on_rn_text
        return box

    def _labeled(self, row, key):
        lab = self._text(self.t("rn_" + key), wrap=False, margin=Thickness(0, 0, 0, 0))
        lab.VerticalAlignment = VerticalAlignment.Center
        lab.MinWidth = 78
        row.Children.Add(lab)
        row.Children.Add(self._text_box(key))

    def _rename_panel(self, col):
        sheets = self.mode == "sheets"
        field = self.rule.get("field") if sheets else "name"
        iso = (self.rule.get("iso") or u"") if (sheets and field == "number") else u""
        row = self._wrap_row()
        row.Margin = Thickness(0, 10, 0, 2)
        col.Children.Add(row)
        lab = self._text(self.t("rn_field"), bold=True, wrap=False, margin=Thickness(0, 4, 10, 0))
        row.Children.Add(lab)
        if sheets:
            row.Children.Add(self._chip(self.t("f_name"), field == "name", self._on_rn_field, tag="name"))
            row.Children.Add(self._chip(self.t("f_number"), field == "number", self._on_rn_field, tag="number"))
        else:
            row.Children.Add(self._chip(self.t("f_vname"), True, self._on_rn_field, tag="name"))
        if sheets and field == "number":
            row2 = self._wrap_row()
            col.Children.Add(row2)
            row2.Children.Add(self._text(self.t("rn_iso"), bold=True, wrap=False, margin=Thickness(0, 4, 10, 0)))
            row2.Children.Add(self._chip(self.t("rn_off"), not iso, self._on_rn_iso, tag=u""))
            for pre in SV.ISO_PREFIXES:
                row2.Children.Add(self._chip(pre, iso == pre, self._on_rn_iso, self.t("rn_iso_tip"), tag=pre))
            if iso:
                col.Children.Add(self._text(self.t("rn_iso_tip"), GREY, 11))
        if not iso:
            line1 = self._hrow(Thickness(0, 6, 0, 4))
            col.Children.Add(line1)
            self._labeled(line1, "find")
            self._labeled(line1, "replace")
            line1.Children.Add(self._chip(self.t("rn_case"), bool(self.rule.get("match_case")), self._on_rn_flag,
                                          tag="match_case"))
            line2 = self._hrow(Thickness(0, 0, 0, 4))
            col.Children.Add(line2)
            self._labeled(line2, "before")
            self._labeled(line2, "after")
            flags = self._wrap_row()
            col.Children.Add(flags)
            for key in RN_FLAGS:
                flags.Children.Add(self._chip(self.t("rn_" + key), bool(self.rule.get(key)), self._on_rn_flag,
                                              tag=key))
        self.rn_counts = self._wrap_row()
        self.rn_counts.Margin = Thickness(0, 6, 0, 4)
        col.Children.Add(self.rn_counts)
        frame = Border()
        frame.BorderBrush = LINE
        frame.BorderThickness = Thickness(1)
        self.page.Children.Add(frame)
        scroll = ScrollViewer()
        scroll.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        frame.Child = scroll
        self.preview_panel = StackPanel()
        self.preview_panel.Margin = Thickness(6)
        scroll.Content = self.preview_panel
        self._fill_preview()

    def _fill_preview(self):
        """Counts + before / after lines (problems first, then changes, then rows left as they are)."""
        plan = self._plan()
        if plan["n_change"] and self.status.Text == self.t("e_nothing"):
            self._status(u"", GREY)                    # the rule now changes something: old warning gone
        self.rn_counts.Children.Clear()
        self.rn_counts.Children.Add(self._text(self.t("rn_preview") + u":", bold=True, wrap=False,
                                               margin=Thickness(0, 0, 10, 0)))
        for st in SV.RN_ORDER:
            n = plan["counts"].get(st, 0)
            if n:
                self.rn_counts.Children.Add(self._text(u"%d %s" % (n, SV.rn_text(st, self.lang)),
                                                       LEVEL_BRUSH[SV.rn_level(st)], 11, wrap=False,
                                                       margin=Thickness(0, 0, 12, 0)))
        rank = {}
        for k_, st in enumerate(["conflict", "bad_char", "empty", "no_folder", "owned", "change", "same", "cover",
                                 "system"]):
            rank[st] = k_
        items = sorted(plan["items"], key=lambda it: rank.get(it["status"], 99))
        self.preview_panel.Children.Clear()
        n_show = len(items) if self.rn_show_all else min(len(items), FIRST_ROWS)
        for it in items[:n_show]:
            lvl = SV.rn_level(it["status"])
            line = DockPanel()
            line.Margin = Thickness(0, 1, 0, 1)
            tag = self._text(SV.rn_text(it["status"], self.lang), LEVEL_BRUSH[lvl], 11, wrap=False,
                             margin=Thickness(10, 0, 0, 0))
            if it["status"] == "conflict" and it.get("with"):
                tag.ToolTip = self.t("rn_with") % it["with"]          # who holds it: on hover, keeps names wide
                line.ToolTip = tag.ToolTip
            DockPanel.SetDock(tag, Dock.Right)
            line.Children.Add(tag)
            if it["new"] != it["old"] and it["status"] not in ("same", "cover", "system"):
                txt = u"%s   →   %s" % (it["old"], it["new"])
            else:
                txt = it["old"]
            if self.mode == "sheets" and plan["field"] == "name":
                row = self._by_id(it["id"])
                if row is not None:
                    txt = u"%s   %s" % (row["number"], txt)
            line.Children.Add(self._text(txt, Brushes.Black if lvl == "ok" else (RED if lvl == "bad" else GREY),
                                         wrap=False, margin=Thickness(0)))
            self.preview_panel.Children.Add(line)
        if n_show < len(items):
            more = self._text(self.t("rn_more") % (len(items) - n_show), BLUE, margin=Thickness(0, 6, 0, 0))
            more.Cursor = Cursors.Hand
            more.MouseLeftButtonUp += self._on_rn_more
            self.preview_panel.Children.Add(more)
        if not items:
            self.preview_panel.Children.Add(self._text(self.t("e_rows"), GREY))

    # ---- step 4: done
    def _page_done(self):
        col = StackPanel()
        self.page.Children.Add(col)
        rows = self._targets()
        mode_word = self.t("sheets").split(u" (")[0] if self.mode == "sheets" else self.t("views").split(u" (")[0]
        col.Children.Add(self._text(self.t("sum_mode") % (mode_word, len(rows)), bold=True))
        cnt = {"ok": 0, "warn": 0, "bad": 0}
        for r in rows:
            cnt[SV.row_level(r)] += 1
        line = self._hrow(Thickness(0, 4, 0, 8))
        col.Children.Add(line)
        for lvl, key in (("ok", "n_ok"), ("warn", "n_warn"), ("bad", "n_bad")):
            line.Children.Add(self._text(self.t(key) % cnt[lvl], LEVEL_BRUSH[lvl], wrap=False,
                                         margin=Thickness(0, 0, 14, 0)))
        if self.action == "export":
            col.Children.Add(self._text(self.t("sum_export")))
        elif self.action == "select":
            col.Children.Add(self._text(self.t("sum_select") % len(rows)))
        if self.action != "rename":
            col.Children.Add(self._text(self.t("sum_ro"), GREY))
            return
        plan = self._plan()
        col.Children.Add(self._text(self.t("sum_modify"), ORANGE, bold=True))
        col.Children.Add(self._text(self.t("sum_rename") % plan["n_change"]))
        left = len(plan["items"]) - plan["n_change"]
        if left:
            col.Children.Add(self._text(self.t("sum_rename_skip") % left, GREY))
        k_ = 0
        for it in plan["items"]:
            if it["status"] != "change":
                continue
            if k_ >= 12:
                col.Children.Add(self._text(u"…", GREY, 11, margin=Thickness(0, 1, 0, 1)))
                break
            col.Children.Add(self._text(u"%s   →   %s" % (it["old"], it["new"]), GREY, 11, wrap=False,
                                        margin=Thickness(0, 1, 0, 1)))
            k_ += 1

    # ---- right: live panel
    def _bar_line(self, n, total, brush, text):
        holder = DockPanel()
        holder.Margin = Thickness(0, 2, 0, 2)
        lab = self._text(text, brush, 11, wrap=False, margin=Thickness(6, 0, 0, 0))
        DockPanel.SetDock(lab, Dock.Right)
        holder.Children.Add(lab)
        bar = Border()
        bar.Height = 6
        bar.CornerRadius = CornerRadius(3)
        bar.Background = brush
        bar.HorizontalAlignment = HorizontalAlignment.Left
        bar.Width = max(2.0, (SIDE_W - 120.0) * (float(n) / total if total else 0.0))
        bar.VerticalAlignment = VerticalAlignment.Center
        holder.Children.Add(bar)
        return holder

    def _fill_side(self):
        sp = self.side_panel
        sp.Children.Clear()
        sp.Children.Add(self._text(self.t("total"), bold=True))
        for mode in ("sheets", "views"):
            rows = self.data[mode]
            cnt = {"ok": 0, "warn": 0, "bad": 0}
            for r in rows:
                cnt[SV.row_level(r)] += 1
            sp.Children.Add(self._text(self.t(mode) % len(rows), BLUE if mode == self.mode else Brushes.Black,
                                       margin=Thickness(0, 6, 0, 2)))
            for lvl, key in (("ok", "n_ok"), ("warn", "n_warn"), ("bad", "n_bad")):
                sp.Children.Add(self._bar_line(cnt[lvl], len(rows), LEVEL_BRUSH[lvl], self.t(key) % cnt[lvl]))
        sp.Children.Add(self._text(u"", margin=Thickness(0, 6, 0, 0)))
        r = self._by_id(self.focus) if self.focus is not None else None
        if r is None:
            sp.Children.Add(self._text(self.t("pick"), GREY, 11))
            return
        if self.mode == "sheets":
            sp.Children.Add(self._text(u"%s  %s" % (r["number"], r["name"]), bold=True))
            sp.Children.Add(self._text(u"%s: %s" % (self.t("t_tb"), r.get("titleblock") or self.t("t_none")), GREY, 11))
            for pn in SV.SHEET_PARAMS[:2]:
                if pn in (r.get("params") or {}):
                    sp.Children.Add(self._text(u"%s: %s" % (pn, r["params"][pn] or self.t("t_none")), GREY, 11))
            sp.Children.Add(self._text(self.t("t_views") % (r["n_views"], r["n_schedules"]), GREY, 11))
        else:
            sp.Children.Add(self._text(r["name"], bold=True))
            sp.Children.Add(self._text(u"%s: %s" % (self.t("t_type"), r["type"]), GREY, 11))
            if r["level"]:
                sp.Children.Add(self._text(u"%s: %s" % (self.t("t_level"), r["level"]), GREY, 11))
            if r.get("scale"):
                sp.Children.Add(self._text(u"%s: 1:%d" % (self.t("t_scale"), r["scale"]), GREY, 11))
            sp.Children.Add(self._text(u"%s: %s" % (self.t("t_tpl"), r["template"] or self.t("t_none")), GREY, 11))
            sp.Children.Add(self._text(u"%s: %s" % (self.t("t_sheet"), u", ".join(r["sheet_numbers"]) or
                                                     self.t("t_nosheet")), GREY, 11))
        probs = r.get("problems") or []
        if not probs:
            sp.Children.Add(self._text(self.t("t_ok"), GREEN, margin=Thickness(0, 6, 0, 0)))
        for code in probs:
            sp.Children.Add(self._text(u"■ " + SV.problem_text(code, self.lang, True),
                                       LEVEL_BRUSH[SV.problem_level(code)], 11, margin=Thickness(0, 4, 0, 0)))

    # ---------------------------------------------------------------- checks per step
    def _check_step(self, k):
        """None when step k is fine, else the message naming what to fix."""
        if k == 2 and not self._targets():
            return self.t("e_rows")
        if k == 3:
            if self.action in SOON:
                return self.t("e_soon")
            if self.action not in ACTIONS:
                return self.t("e_action")
            if not self._targets():
                return self.t("e_rows")
            if self.action == "rename" and not self._plan()["n_change"]:
                return self.t("e_nothing")
        return None

    def _keep(self):
        self.remember = {"lang": self.lang, "mode": self.mode, "iso": self.iso,
                         "extra_kinds": u",".join(sorted(self.extra)), "action": self.action,
                         "rn_field": self.rule.get("field") or "name"}

    def _file_name(self):
        import datetime
        title = u"%s" % (self.data.get("doc") or u"model")
        for ch in u'\\/:*?"<>|':
            title = title.replace(ch, u"_")
        return u"%s_%s_%s.csv" % (title, self.mode, datetime.datetime.now().strftime("%Y%m%d-%H%M"))

    # ---------------------------------------------------------------- handlers (all wrapped)
    @safe
    def _on_lang(self, sender, args):
        self.lang = sender.Tag
        self._refresh()

    @safe
    def _on_step_click(self, sender, args):
        k = sender.Tag
        if k < self.step:
            self.step = k
            self._refresh()

    @safe
    def _on_mode(self, sender, args):
        if sender.Tag != self.mode:
            self.mode = sender.Tag
            self.codes = set()
            self.focus = None
            self.show_all = False
            self._refresh()

    @safe
    def _on_iso(self, sender, args):
        self.iso = not self.iso
        SV.apply_checks(self.data, self._opts())
        self.codes = set([c for c in self.codes if self.iso or c not in SV.ISO_CODES])
        self._refresh()

    @safe
    def _on_extra(self, sender, args):
        k = sender.Tag
        if k in self.extra:
            self.extra.discard(k)
        else:
            self.extra.add(k)
        SV.apply_checks(self.data, self._opts())
        self._refresh()

    @safe
    def _on_search(self, sender, args):
        self.search_text = self.search.Text or u""
        self._fill_list()
        self._fill_foot()

    @safe
    def _on_only(self, sender, args):
        self.only = not self.only
        self._refresh()

    @safe
    def _on_code(self, sender, args):
        c = sender.Tag
        if c in self.codes:
            self.codes.discard(c)
        else:
            self.codes.add(c)
        self._refresh()

    @safe
    def _on_prefix(self, sender, args):
        p = sender.Tag
        if p in self.prefixes:
            self.prefixes.discard(p)
        else:
            self.prefixes.add(p)
        self._refresh()

    @safe
    def _on_folder(self, sender, args):
        i = self.folder_combo.SelectedIndex
        self.folder = self._folders[i] if 0 <= i < len(self._folders) else None
        self._fill_list()
        self._fill_foot()

    @safe
    def _on_group(self, sender, args):
        g = sender.Tag
        if g in self.groups:
            self.groups.discard(g)
        else:
            self.groups.add(g)
        self._refresh()

    @safe
    def _on_onsheet(self, sender, args):
        want = True if sender.Tag == "on" else False
        self.on_sheet = None if self.on_sheet is want else want
        self._refresh()

    @safe
    def _on_tick(self, sender, args):
        rid = sender.Tag
        if sender.IsChecked:
            self.ticked[self.mode].add(rid)
        else:
            self.ticked[self.mode].discard(rid)
        self._fill_foot()

    @safe
    def _on_tick_all(self, sender, args):
        for r in self._rows():
            self.ticked[self.mode].add(r["id"])
        self._refresh()

    @safe
    def _on_untick(self, sender, args):
        self.ticked[self.mode] = set()
        self._refresh()

    @safe
    def _on_focus(self, sender, args):
        self.focus = sender.Tag
        self._fill_list()
        self._fill_side()

    @safe
    def _on_more(self, sender, args):
        self.show_all = True
        self._fill_list()

    @safe
    def _on_action(self, sender, args):
        self.action = sender.Tag
        self._refresh()

    @safe
    def _on_rn_field(self, sender, args):
        self.rule["field"] = sender.Tag
        if sender.Tag != "number":
            self.rule["iso"] = u""
        self.rn_show_all = False
        self._refresh()

    @safe
    def _on_rn_iso(self, sender, args):
        self.rule["iso"] = sender.Tag or u""
        self.rn_show_all = False
        self._refresh()

    @safe
    def _on_rn_flag(self, sender, args):
        k = sender.Tag
        self.rule[k] = not self.rule.get(k)
        self._refresh()

    @safe
    def _on_rn_text(self, sender, args):
        # the rule follows every key; the preview is redrawn 0.3 s after the last key (0.5 s per redraw with
        # 1,243 views), and only the preview: the text box keeps the keyboard. Next always uses the current rule.
        self.rule[sender.Tag] = sender.Text or u""
        if self._typing is None:
            from System.Windows.Threading import DispatcherTimer
            from System import TimeSpan
            self._typing = DispatcherTimer()
            self._typing.Interval = TimeSpan.FromMilliseconds(300)
            self._typing.Tick += self._on_typing_pause
        self._typing.Stop()
        self._typing.Start()

    @safe
    def _on_closed(self, sender, args):
        if self._typing is not None:
            self._typing.Stop()

    @safe
    def _on_typing_pause(self, sender, args):
        self._typing.Stop()
        if self.step == 3 and self.action == "rename":
            self._fill_preview()

    @safe
    def _on_rn_more(self, sender, args):
        self.rn_show_all = True
        self._fill_preview()

    @safe
    def _on_back(self, sender, args):
        if self.step > 1:
            self.step -= 1
            self._refresh()

    @safe
    def _on_cancel(self, sender, args):
        self._keep()
        self.choice = None
        self.Close()

    @safe
    def _on_next(self, sender, args):
        if self.step < 4:
            msg = self._check_step(self.step)
            if msg:
                self._status(msg, RED)
                return
            self.step += 1
            self._status(u"", GREY)
            self._refresh()
            return
        for k in (2, 3):                        # Create re-checks every step
            msg = self._check_step(k)
            if msg:
                self._status(msg, RED)
                return
        rows = self._targets()
        self._keep()
        if self.action == "export":
            path = self.saver(self, self._file_name())
            if not path:
                return
            try:
                n = SV.export_csv(rows, self.mode, path, self.lang)
                self._status(self.t("saved") % (n, path), GREEN)
            except Exception as err:
                self._status(self.t("save_fail") % err, RED)
            return
        if self.action == "rename":
            self.plan = self._plan()
            self.choice = "rename"
            self.Close()
            return
        self.ids = [r["id"] for r in rows]
        self.choice = "select"
        self.Close()
