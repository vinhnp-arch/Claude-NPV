# -*- coding: utf-8 -*-
"""
Material legend - sheet window (one screen)
===========================================
User 2026-11-05: "i need a window to select the sheets", direction "One screen" (chat mockup):
  left:  search box + chip "Finish sheets only", the sheet list with tick boxes; each row shows the sheet's
         plans (TX = TƯỜNG XÂY, TR = TRẦN, LS = LÁT SÀN) and '● legend' when it already has its legend;
         long lists are short at first ("… N more · show"); All / None.
  right: Make (One per sheet | One overall), Has a legend (Replace | Skip), a short summary.
  bottom: Cancel, one blue Create.
Built to references/03_tool-ui-direction.md: Arial, chips, EN | VI remembered, every WPF handler wrapped
(`safe`: an error in a handler of a window Revit shows closes Revit), no loop variable reuses a window part.
READ-ONLY window: nothing in the model changes here. After ShowDialog: .choice = "create" with .sheet_ids,
.mode ("per_sheet" | "overall"), .replace, .lang, .remember | None (cancelled). IronPython 2.7, WPF in code.
"""
from System.Windows import (Window, Thickness, WindowStartupLocation, ResizeMode, HorizontalAlignment,
                            VerticalAlignment, TextWrapping, FontWeights, CornerRadius, GridLength,
                            GridUnitType)
from System.Windows.Controls import (TextBlock, StackPanel, Orientation, Button, TextBox, ScrollViewer,
                                     ScrollBarVisibility, DockPanel, Dock, Border, CheckBox, Grid,
                                     ColumnDefinition, Image)
from System.Windows.Media import SolidColorBrush, Color, Brushes, FontFamily
from System.Windows.Media.Imaging import BitmapImage
from System.Windows.Input import Cursors
from System import Uri

LAST_ERROR = []
FIRST_ROWS = 60          # rows shown before "… N more · show"

TXT = {
    "en": {"title": u"Material legend", "search": u"Search", "finish_only": u"Finish sheets only",
           "make": u"Make", "per_sheet": u"One per sheet", "overall": u"One overall",
           "per_sheet_tip": u"Each ticked sheet gets its own legend under its keyplan.",
           "overall_tip": u"One legend listing everything the ticked sheets use, each item once. It goes to "
                          u"Project Browser > Legends, not on a sheet: drag it where you need it.",
           "has": u"Has a legend", "replace": u"Replace", "skip": u"Skip",
           "replace_tip": u"The old legend is deleted after the new one is made; descriptions typed into it are kept.",
           "all": u"All", "none": u"None", "cancel": u"Cancel", "create": u"Create",
           "more": u"… %d more · show", "legend": u"● legend", "no_plans": u"no finish plan",
           "s_ticked": u"%d sheet(s) ticked", "s_has": u"%d already have a legend", "s_noplan": u"%d without a finish plan (skipped)",
           "s_per": u"→ %d legend(s), under each keyplan", "s_over": u"→ 1 overall legend in Project Browser > Legends",
           "s_skip": u"%d skipped (already have one)", "s_repl": u"%d replaced",
           "e_none": u"Tick at least one sheet.", "e_noplan": u"None of the ticked sheets has a TƯỜNG XÂY / TRẦN / LÁT SÀN plan.",
           "e_all_skip": u"Every ticked sheet already has a legend and 'Skip' is chosen: nothing to make.",
           "key": u"TX / TR / LS = TƯỜNG XÂY / TRẦN / LÁT SÀN plan on the sheet", "error": u"Error: %s"},
    "vi": {"title": u"Bảng ghi chú vật liệu", "search": u"Tìm", "finish_only": u"Chỉ sheet hoàn thiện",
           "make": u"Tạo", "per_sheet": u"Từng sheet", "overall": u"Bảng tổng hợp",
           "per_sheet_tip": u"Mỗi sheet được chọn có bảng riêng, đặt dưới keyplan.",
           "overall_tip": u"Một bảng liệt kê mọi vật liệu của các sheet được chọn, mỗi mục một lần. Bảng nằm trong "
                          u"Project Browser > Legends, chưa đặt lên sheet: kéo vào sheet cần dùng.",
           "has": u"Sheet đã có bảng", "replace": u"Thay thế", "skip": u"Bỏ qua",
           "replace_tip": u"Bảng cũ bị xoá sau khi bảng mới được tạo; mô tả đã gõ vào bảng cũ vẫn được giữ.",
           "all": u"Tất cả", "none": u"Bỏ chọn", "cancel": u"Huỷ", "create": u"Tạo",
           "more": u"… thêm %d · hiện", "legend": u"● đã có bảng", "no_plans": u"không có MB hoàn thiện",
           "s_ticked": u"Đã chọn %d sheet", "s_has": u"%d sheet đã có bảng", "s_noplan": u"%d sheet không có MB hoàn thiện (bỏ qua)",
           "s_per": u"→ %d bảng, đặt dưới keyplan", "s_over": u"→ 1 bảng tổng hợp trong Project Browser > Legends",
           "s_skip": u"%d bỏ qua (đã có bảng)", "s_repl": u"%d thay thế",
           "e_none": u"Hãy chọn ít nhất một sheet.", "e_noplan": u"Các sheet được chọn không có MB TƯỜNG XÂY / TRẦN / LÁT SÀN.",
           "e_all_skip": u"Mọi sheet được chọn đã có bảng và đang chọn 'Bỏ qua': không có gì để tạo.",
           "key": u"TX / TR / LS = có MB TƯỜNG XÂY / TRẦN / LÁT SÀN trên sheet", "error": u"Lỗi: %s"},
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


def sheet_rows(doc):
    """[{"id", "number", "name", "tx", "tr", "ls", "has"}] for every real sheet (placeholders left out), in
    sheet-number order. READ-ONLY. Plans are told apart like the legend does (lib/av_finish_legend.py)."""
    import av_finish_legend as FL
    from pyrevit import DB
    names = set()
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        try:
            if v.ViewType == DB.ViewType.Legend:
                names.add(FL.nfc(v.Name))
        except Exception:
            continue
    rows = []
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        try:
            if s.IsPlaceholder:
                continue
            ids, sk, wl = FL.sheet_finish_views(doc, s)
            has = False
            for nm in [FL.legend_name(s)] + FL.old_legend_names(s):
                if FL.nfc(nm) in names:
                    has = True
            rows.append({"id": FL.iv(s.Id), "number": FL.nfc(s.SheetNumber), "name": FL.nfc(s.Name),
                         "tx": bool(wl), "ls": bool(sk), "tr": len(ids) > len(sk) + len(wl), "has": has})
        except Exception:
            continue
    rows.sort(key=lambda r: FL.natural(r["number"]))
    return rows


class LegendWindow(Window):
    def __init__(self, doc, uidoc, remembered, icon_path=None, preselect=None, rows=None):
        self.doc = doc
        self.lang = remembered("lang", "en") if remembered("lang", "en") in TXT else "en"
        self.mode = remembered("mode", "per_sheet")
        if self.mode not in ("per_sheet", "overall"):
            self.mode = "per_sheet"
        self.replace = bool(remembered("replace", False))
        self.finish_only = bool(remembered("finish_only", True))
        self.choice = None
        self.sheet_ids = []
        self.remember = {}
        self.rows = rows if rows is not None else sheet_rows(doc)
        pre = set(preselect or [])
        self.ticked = set([r["id"] for r in self.rows if r["id"] in pre])
        self.show_all = False
        self.icon_path = icon_path
        self.Width = 820
        self.Height = 620
        self.MinWidth = 700
        self.MinHeight = 480
        self.ResizeMode = ResizeMode.CanResize
        self.WindowStartupLocation = WindowStartupLocation.CenterScreen
        self.FontFamily = ARIAL
        self.FontSize = 12
        self._build()
        self._refresh()

    # ---------------------------------------------------------------- texts
    def t(self, key):
        return TXT[self.lang][key]

    # ---------------------------------------------------------------- parts
    def _chip(self, text, on, handler, tip=None):
        chip = Border()
        chip.CornerRadius = CornerRadius(12)
        chip.Padding = Thickness(12, 4, 12, 4)
        chip.Margin = Thickness(0, 0, 6, 6)
        chip.BorderThickness = Thickness(1)
        chip.BorderBrush = BLUE if on else LINE
        chip.Background = BLUE if on else Brushes.White
        chip.Cursor = Cursors.Hand
        label = TextBlock()
        label.Text = text
        label.Foreground = Brushes.White if on else Brushes.Black
        chip.Child = label
        if tip:
            chip.ToolTip = tip
        chip.MouseLeftButtonUp += handler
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

    def _build(self):
        root = DockPanel()
        root.Margin = Thickness(14)
        self.Content = root
        # header: icon + name + EN | VI
        head = DockPanel()
        head.Margin = Thickness(0, 0, 0, 10)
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
        # bottom: All / None ... Cancel / Create, then the status line
        self.status = TextBlock()
        self.status.TextWrapping = TextWrapping.Wrap
        self.status.Margin = Thickness(0, 6, 0, 0)
        DockPanel.SetDock(self.status, Dock.Bottom)
        root.Children.Add(self.status)
        foot = DockPanel()
        foot.Margin = Thickness(0, 10, 0, 0)
        DockPanel.SetDock(foot, Dock.Bottom)
        root.Children.Add(foot)
        right_btns = StackPanel()
        right_btns.Orientation = Orientation.Horizontal
        DockPanel.SetDock(right_btns, Dock.Right)
        foot.Children.Add(right_btns)
        self.btn_cancel = self._button(u"", self._on_cancel)
        self.btn_create = self._button(u"", self._on_create, main=True)
        right_btns.Children.Add(self.btn_cancel)
        right_btns.Children.Add(self.btn_create)
        left_btns = StackPanel()
        left_btns.Orientation = Orientation.Horizontal
        foot.Children.Add(left_btns)
        self.btn_all = self._button(u"", self._on_all)
        self.btn_all.Margin = Thickness(0, 0, 6, 0)
        self.btn_none = self._button(u"", self._on_none)
        self.btn_none.Margin = Thickness(0, 0, 6, 0)
        left_btns.Children.Add(self.btn_all)
        left_btns.Children.Add(self.btn_none)
        # body: list (left) | choices (right)
        body = Grid()
        col_a = ColumnDefinition()
        col_a.Width = GridLength(1, GridUnitType.Star)
        col_b = ColumnDefinition()
        col_b.Width = GridLength(250)
        body.ColumnDefinitions.Add(col_a)
        body.ColumnDefinitions.Add(col_b)
        root.Children.Add(body)
        left = DockPanel()
        Grid.SetColumn(left, 0)
        body.Children.Add(left)
        bar = DockPanel()
        bar.Margin = Thickness(0, 0, 0, 6)
        DockPanel.SetDock(bar, Dock.Top)
        left.Children.Add(bar)
        self.search_label = TextBlock()
        self.search_label.VerticalAlignment = VerticalAlignment.Center
        self.search_label.Margin = Thickness(0, 0, 6, 0)
        DockPanel.SetDock(self.search_label, Dock.Left)
        bar.Children.Add(self.search_label)
        self.filter_box = StackPanel()
        self.filter_box.Orientation = Orientation.Horizontal
        self.filter_box.Margin = Thickness(8, 6, 0, 0)
        DockPanel.SetDock(self.filter_box, Dock.Right)
        bar.Children.Add(self.filter_box)
        self.search = TextBox()
        self.search.Padding = Thickness(4, 3, 4, 3)
        self.search.VerticalAlignment = VerticalAlignment.Center
        self.search.TextChanged += self._on_search
        bar.Children.Add(self.search)
        self.key_text = TextBlock()
        self.key_text.Foreground = GREY
        self.key_text.FontSize = 11
        self.key_text.Margin = Thickness(0, 6, 0, 0)
        DockPanel.SetDock(self.key_text, Dock.Bottom)
        left.Children.Add(self.key_text)
        frame = Border()
        frame.BorderBrush = LINE
        frame.BorderThickness = Thickness(1)
        left.Children.Add(frame)
        scroll = ScrollViewer()
        scroll.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        frame.Child = scroll
        self.list_panel = StackPanel()
        self.list_panel.Margin = Thickness(6)
        scroll.Content = self.list_panel
        side = Border()
        side.Background = LIGHT
        side.CornerRadius = CornerRadius(6)
        side.Padding = Thickness(12)
        side.Margin = Thickness(12, 0, 0, 0)
        Grid.SetColumn(side, 1)
        body.Children.Add(side)
        self.side_panel = StackPanel()
        side.Child = self.side_panel

    # ---------------------------------------------------------------- refresh
    def _visible_rows(self):
        q = (self.search.Text or u"").strip().lower()
        out = []
        for row in self.rows:
            if self.finish_only and not (row["tx"] or row["tr"] or row["ls"]):
                continue
            if q and q not in (row["number"] + u" " + row["name"]).lower():
                continue
            out.append(row)
        return out

    def _refresh(self):
        self.Title = self.t("title")
        self.title_text.Text = self.t("title")
        self.lang_box.Children.Clear()
        self.lang_box.Children.Add(self._chip(u"EN", self.lang == "en", self._on_en))
        self.lang_box.Children.Add(self._chip(u"VI", self.lang == "vi", self._on_vi))
        self.search_label.Text = self.t("search")
        self.filter_box.Children.Clear()
        self.filter_box.Children.Add(self._chip(self.t("finish_only"), self.finish_only, self._on_finish_only))
        self.key_text.Text = self.t("key")
        self.btn_all.Content = self.t("all")
        self.btn_none.Content = self.t("none")
        self.btn_cancel.Content = self.t("cancel")
        self.btn_create.Content = self.t("create")
        self._fill_list()
        self._fill_side()

    def _fill_list(self):
        self.list_panel.Children.Clear()
        rows = self._visible_rows()
        n_show = len(rows) if self.show_all else min(len(rows), FIRST_ROWS)
        for row in rows[:n_show]:
            line = DockPanel()
            line.Margin = Thickness(0, 2, 0, 2)
            tags = StackPanel()
            tags.Orientation = Orientation.Horizontal
            DockPanel.SetDock(tags, Dock.Right)
            line.Children.Add(tags)
            for key, on in (("TX", row["tx"]), ("TR", row["tr"]), ("LS", row["ls"])):
                tag = TextBlock()
                tag.Text = key
                tag.Margin = Thickness(6, 0, 0, 0)
                tag.Foreground = BLUE if on else LINE
                tag.FontWeight = FontWeights.Bold if on else FontWeights.Normal
                tags.Children.Add(tag)
            mark = TextBlock()
            mark.Width = 110
            mark.Margin = Thickness(10, 0, 0, 0)
            if row["has"]:
                mark.Text = self.t("legend")
                mark.Foreground = ORANGE
            elif not (row["tx"] or row["tr"] or row["ls"]):
                mark.Text = self.t("no_plans")
                mark.Foreground = GREY
            tags.Children.Add(mark)
            box = CheckBox()
            box.IsChecked = row["id"] in self.ticked
            box.Tag = row["id"]
            box.Content = u"%s   %s" % (row["number"], row["name"])
            box.ToolTip = u"%s - %s" % (row["number"], row["name"])
            box.Checked += self._on_tick
            box.Unchecked += self._on_tick
            line.Children.Add(box)
            self.list_panel.Children.Add(line)
        if n_show < len(rows):
            more = TextBlock()
            more.Text = self.t("more") % (len(rows) - n_show)
            more.Foreground = BLUE
            more.Cursor = Cursors.Hand
            more.Margin = Thickness(0, 6, 0, 0)
            more.MouseLeftButtonUp += self._on_more
            self.list_panel.Children.Add(more)

    def _counts(self):
        by_id = dict((r["id"], r) for r in self.rows)
        ticked = [by_id[i] for i in self.ticked if i in by_id]
        has = [r for r in ticked if r["has"]]
        noplan = [r for r in ticked if not (r["tx"] or r["tr"] or r["ls"])]
        usable = [r for r in ticked if (r["tx"] or r["tr"] or r["ls"])]
        return ticked, has, noplan, usable

    def _section(self, text):
        head = TextBlock()
        head.Text = text
        head.FontWeight = FontWeights.Bold
        head.Margin = Thickness(0, 8, 0, 6)
        self.side_panel.Children.Add(head)

    def _fill_side(self):
        self.side_panel.Children.Clear()
        self._section(self.t("make"))
        chips = StackPanel()
        chips.Orientation = Orientation.Horizontal
        chips.Children.Add(self._chip(self.t("per_sheet"), self.mode == "per_sheet", self._on_per_sheet,
                                      self.t("per_sheet_tip")))
        chips.Children.Add(self._chip(self.t("overall"), self.mode == "overall", self._on_overall,
                                      self.t("overall_tip")))
        self.side_panel.Children.Add(chips)
        if self.mode == "per_sheet":
            self._section(self.t("has"))
            chips2 = StackPanel()
            chips2.Orientation = Orientation.Horizontal
            chips2.Children.Add(self._chip(self.t("replace"), self.replace, self._on_replace, self.t("replace_tip")))
            chips2.Children.Add(self._chip(self.t("skip"), not self.replace, self._on_skip))
            self.side_panel.Children.Add(chips2)
        ticked, has, noplan, usable = self._counts()
        lines = [(self.t("s_ticked") % len(ticked), Brushes.Black)]
        if noplan:
            lines.append((self.t("s_noplan") % len(noplan), ORANGE))
        if self.mode == "per_sheet":
            if has:
                lines.append((self.t("s_has") % len(has), ORANGE))
                if self.replace:
                    lines.append((self.t("s_repl") % len([r for r in has if r in usable]), ORANGE))
                else:
                    lines.append((self.t("s_skip") % len([r for r in has if r in usable]), GREY))
            n_make = len([r for r in usable if self.replace or not r["has"]])
            lines.append((self.t("s_per") % n_make, GREEN if n_make else RED))
        else:
            lines.append((self.t("s_over"), GREEN if usable else RED))
        self._section(u" ")
        for text, brush in lines:
            tb = TextBlock()
            tb.Text = text
            tb.Foreground = brush
            tb.TextWrapping = TextWrapping.Wrap
            tb.Margin = Thickness(0, 0, 0, 4)
            self.side_panel.Children.Add(tb)
        self._status(u"", Brushes.Black)

    def _status(self, text, brush):
        self.status.Text = text
        self.status.Foreground = brush

    # ---------------------------------------------------------------- handlers
    @safe
    def _on_en(self, sender, e):
        self.lang = "en"
        self._refresh()

    @safe
    def _on_vi(self, sender, e):
        self.lang = "vi"
        self._refresh()

    @safe
    def _on_finish_only(self, sender, e):
        self.finish_only = not self.finish_only
        self._refresh()

    @safe
    def _on_search(self, sender, e):
        self._fill_list()

    @safe
    def _on_more(self, sender, e):
        self.show_all = True
        self._fill_list()

    @safe
    def _on_tick(self, sender, e):
        sid = sender.Tag
        if sender.IsChecked:
            self.ticked.add(sid)
        elif sid in self.ticked:
            self.ticked.remove(sid)
        self._fill_side()

    @safe
    def _on_all(self, sender, e):
        for row in self._visible_rows():
            self.ticked.add(row["id"])
        self._refresh()

    @safe
    def _on_none(self, sender, e):
        for row in self._visible_rows():
            if row["id"] in self.ticked:
                self.ticked.remove(row["id"])
        self._refresh()

    @safe
    def _on_per_sheet(self, sender, e):
        self.mode = "per_sheet"
        self._fill_side()

    @safe
    def _on_overall(self, sender, e):
        self.mode = "overall"
        self._fill_side()

    @safe
    def _on_replace(self, sender, e):
        self.replace = True
        self._fill_side()

    @safe
    def _on_skip(self, sender, e):
        self.replace = False
        self._fill_side()

    @safe
    def _on_cancel(self, sender, e):
        self.choice = None
        self.Close()

    def check(self):
        """'' when Create may go on, else the message naming what to fix."""
        ticked, has, noplan, usable = self._counts()
        if not ticked:
            return self.t("e_none")
        if not usable:
            return self.t("e_noplan")
        if self.mode == "per_sheet" and not self.replace and not [r for r in usable if not r["has"]]:
            return self.t("e_all_skip")
        return u""

    @safe
    def _on_create(self, sender, e):
        msg = self.check()
        if msg:
            self._status(msg, RED)
            return
        ticked, has, noplan, usable = self._counts()
        self.sheet_ids = [r["id"] for r in usable]
        self.choice = "create"
        self.remember = {"lang": self.lang, "mode": self.mode, "replace": self.replace,
                         "finish_only": self.finish_only}
        self.Close()
