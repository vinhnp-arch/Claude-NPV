# -*- coding: utf-8 -*-
"""
Sắp xếp trang - three-step window (Sheets -> Layout -> Apply)
============================================================
Sketch OK'd by the user 2026-11-05 (chat mockup), dragging boxes left out of v1 ("leave it out if it cost
too much"). Built to references/03_tool-ui-direction.md: step bar, chips, live sheet picture on the right,
one blue main button, EN | VI remembered, Arial, every WPF handler wrapped (`safe`: an error in a handler of
a window Revit shows closes Revit), no loop variable reuses a window part, no DoubleCollection([..]).

READ-ONLY window: it reads sheets (av_sap_xep_trang.read_sheet) and plans them (plan_sheet, pure) for the
picture and the summary; the model is changed only by the button after the window closes.
After ShowDialog: .choice = "apply" with .sheet_ids (the ticked sheets that fit + the short ones the user
picked Move / Arrange anyway for) and .inputs (options for av_sap_xep_trang.run, incl. overflow_by_sheet)
| None (cancelled). Short sheets (2026-11-10): step 3 shows the suggestion and the picks, Skip by default. .remember = settings to keep. IronPython 2.7, WPF in code.
"""
from System.Windows import (Window, Thickness, WindowStartupLocation, ResizeMode, VerticalAlignment,
                            TextWrapping, FontWeights, CornerRadius, GridLength, GridUnitType,
                            HorizontalAlignment)
from System.Windows.Controls import (TextBlock, StackPanel, Orientation, Button, TextBox, ScrollViewer,
                                     ScrollBarVisibility, DockPanel, Dock, Border, CheckBox, Grid,
                                     ColumnDefinition, Image, Canvas, ComboBox)
from System.Windows.Shapes import Rectangle, Line
from System.Windows.Media import SolidColorBrush, Color, Brushes, FontFamily, DoubleCollection
from System.Windows.Media.Imaging import BitmapImage
from System.Windows.Input import Cursors
from System import Uri

LAST_ERROR = []
FIRST_ROWS = 80          # rows shown before "… N more · show"
PIC_W = 340.0            # sheet picture width (px)

TXT = {
    "en": {"title": u"Sắp xếp trang", "s1": u"1 Sheets", "s2": u"2 Layout", "s3": u"3 Apply",
           "search": u"Filter", "active": u"Active sheet", "untick": u"Untick all", "read": u"Check ticked",
           "read_tip": u"Reads the ticked sheets that are not checked yet. A sheet Revit has not drawn yet in this "
                       u"session takes 10-40 s (Revit draws its views).",
           "slow": u"Sheets not opened yet take 10-40 s each to check.",
           "more": u"… %d more · show", "fits": u"fits", "unread": u"not checked yet",
           "short_w": u"%d mm too wide", "short_h": u"%d mm too tall", "short_wh": u"%d x %d mm too big",
           "skip_no_titleblock": u"no title block", "skip_no_area": u"title block frame not found",
           "skip_no_free_space": u"pinned items fill it", "read_err": u"could not be read",
           "before": u"before", "after": u"after", "pick": u"Click a sheet name to see it here.",
           "outside": u"%d view(s) outside the sheet", "others": u"%d note(s) / image(s) stay put",
           "far": u"%d title(s) far from their view", "pinned": u"%d pinned item(s) stay put",
           "rules": u"Rules", "lines": u"Dashed cell lines", "lines_tip": u"<Hidden> lines between the cells; a "
           u"diagonal in an empty cell. Lines from an earlier run of this tool are replaced.",
           "std_on": u"Titles in one place under each view", "std_tip": u"Every view title goes to the same "
           u"spot: bottom-left, just under its view. Saves room when titles sit far below (P5 ACD.04: 17-40 mm).",
           "far_on": u"Far titles back under their view", "far_tip": u"A title more than 50 mm from its view "
           u"(e.g. a location plan parked off the sheet) is put back under the view's bottom-left.",
           "old": u"Remove old dashed lines (%d)", "old_tip": u"Plain <Hidden> straight lines already on the "
           u"ticked sheets (not made by this tool) are deleted. Off unless you switch it on.",
           "spacing": u"Spacing", "auto": u"Auto", "fixed": u"Fixed",
           "auto_tip": u"Margin / gap 10 / 15 mm, then 5 / 10, then 0 / 6 until the sheet fits.",
           "margin": u"margin mm", "gap": u"gap mm", "sheet": u"Sheet", "used": u"spacing %s / %s mm",
           "reordered": u"a view left level order (last resort)",
           "ok_line": u"%d moved · %d line(s)", "ok_titles": u" · %d title(s) put back",
           "left": u"left as is: %s", "summary_n": u"%d sheet(s) will be tidied, %d left as is.",
           "summary_t": u"Scales are never changed. One Ctrl+Z undoes everything.",
           "back": u"Back", "next": u"Next", "cancel": u"Cancel", "apply": u"Apply to %d sheet(s)",
           "e_none": u"Tick at least one sheet.", "e_num": u"Margin and gap must be numbers (mm, 0 or more).",
           "e_nofit": u"None of the ticked sheets fits: nothing to apply.",
           "e_unread": u"Some ticked sheets are not checked yet: click 'Check ticked' or Next.",
           "status_read": u"Checked %d sheet(s) in %.0f s.", "error": u"Error: %s",
           "foot": u"%d ticked · %d fit",
           # 2026-11-10 sheets that don't fit: a suggestion + the user's pick (default Skip)
           "o_move": u"Move and arrange both", "o_any": u"Arrange anyway", "o_skip": u"Skip",
           "o_move_tip": u"The listed views go to the sheet named; both sheets are tidied. A new sheet gets the "
                         u"same title block, name and parameters. Views and sheets are never deleted.",
           "o_any_tip": u"The views that fit are tidied inside the frame; the short views are parked just right "
                        u"of the paper (off the sheet) and listed. Nothing goes over the title block.",
           "o_skip_tip": u"Left as it is (as before).",
           "sg_move": u"Suggestion: move %s", "sg_to_old": u"to %s (it has room)", "sg_to_new": u"to a new sheet %s",
           "sg_to_bad": u"to a new sheet %s, but they don't fit there either",
           "sg_none": u"No set of views can come off to make the rest fit: only Skip.",
           "sg_park": u"parked beside the sheet: %s", "sg_wait": u"Checking the next sheet of the set…",
           "e_nothing": u"Nothing to apply: no ticked sheet fits, and no short sheet has Move or Arrange anyway.",
           "e_noread": u"None of the ticked sheets could be checked.",
           "summary_o": u"%d short sheet(s): views moved off · %d: arranged anyway."},
    "vi": {"title": u"Sắp xếp trang", "s1": u"1 Sheet", "s2": u"2 Bố cục", "s3": u"3 Áp dụng",
           "search": u"Lọc", "active": u"Sheet đang mở", "untick": u"Bỏ chọn hết", "read": u"Kiểm tra sheet đã chọn",
           "read_tip": u"Đọc các sheet đã chọn mà chưa kiểm tra. Sheet Revit chưa vẽ trong phiên này mất 10-40 s "
                       u"(Revit phải vẽ các view).",
           "slow": u"Sheet chưa mở mất 10-40 s mỗi sheet để kiểm tra.",
           "more": u"… thêm %d · hiện", "fits": u"vừa", "unread": u"chưa kiểm tra",
           "short_w": u"thiếu %d mm chiều ngang", "short_h": u"thiếu %d mm chiều cao", "short_wh": u"thiếu %d x %d mm",
           "skip_no_titleblock": u"không có khung tên", "skip_no_area": u"không tìm thấy khung bản vẽ",
           "skip_no_free_space": u"đã kín bởi mục bị ghim", "read_err": u"không đọc được",
           "before": u"trước", "after": u"sau", "pick": u"Bấm tên sheet để xem ở đây.",
           "outside": u"%d view nằm ngoài sheet", "others": u"%d ghi chú / hình giữ nguyên",
           "far": u"%d tên view nằm xa view", "pinned": u"%d mục bị ghim giữ nguyên",
           "rules": u"Quy tắc", "lines": u"Nét đứt chia ô", "lines_tip": u"Nét <Hidden> giữa các ô; ô trống có "
           u"đường chéo. Nét của lần chạy trước của công cụ này được thay.",
           "std_on": u"Tên view cùng một vị trí dưới view", "std_tip": u"Mọi tên view được đặt cùng một chỗ: "
           u"góc dưới trái, sát dưới view. Đỡ tốn chỗ khi tên view nằm xa bên dưới (P5 ACD.04: 17-40 mm).",
           "far_on": u"Đưa tên view xa về dưới view", "far_tip": u"Tên view cách view hơn 50 mm (vd. mặt bằng vị "
           u"trí để ngoài sheet) được đưa về góc dưới trái của view.",
           "old": u"Xoá nét đứt cũ (%d)", "old_tip": u"Các nét <Hidden> thẳng đã có trên sheet được chọn (không do "
           u"công cụ này vẽ) sẽ bị xoá. Mặc định tắt.",
           "spacing": u"Khoảng cách", "auto": u"Tự động", "fixed": u"Cố định",
           "auto_tip": u"Lề / khe 10 / 15 mm, rồi 5 / 10, rồi 0 / 6 cho đến khi vừa.",
           "margin": u"lề mm", "gap": u"khe mm", "sheet": u"Sheet", "used": u"khoảng cách %s / %s mm",
           "reordered": u"một view ra khỏi thứ tự tầng (bất đắc dĩ)",
           "ok_line": u"%d dời · %d nét", "ok_titles": u" · %d tên view đưa về",
           "left": u"giữ nguyên: %s", "summary_n": u"%d sheet sẽ được sắp xếp, %d giữ nguyên.",
           "summary_t": u"Không đổi tỉ lệ. Một lần Ctrl+Z hoàn tác tất cả.",
           "back": u"Quay lại", "next": u"Tiếp", "cancel": u"Huỷ", "apply": u"Áp dụng cho %d sheet",
           "e_none": u"Hãy chọn ít nhất một sheet.", "e_num": u"Lề và khe phải là số (mm, từ 0).",
           "e_nofit": u"Không sheet nào vừa: không có gì để áp dụng.",
           "e_unread": u"Còn sheet chưa kiểm tra: bấm 'Kiểm tra sheet đã chọn' hoặc Tiếp.",
           "status_read": u"Đã kiểm tra %d sheet trong %.0f s.", "error": u"Lỗi: %s",
           "foot": u"đã chọn %d · %d vừa",
           "o_move": u"Chuyển view và sắp xếp cả hai", "o_any": u"Vẫn sắp xếp", "o_skip": u"Bỏ qua",
           "o_move_tip": u"Các view liệt kê được chuyển sang sheet nêu tên; cả hai sheet được sắp xếp. Sheet mới có "
                         u"cùng khung tên, tên và tham số. Không bao giờ xoá view hay sheet.",
           "o_any_tip": u"Các view vừa được sắp trong khung; view không vừa được để ngay bên phải tờ giấy (ngoài "
                        u"sheet) và liệt kê. Không đặt gì lên khung tên.",
           "o_skip_tip": u"Giữ nguyên (như trước).",
           "sg_move": u"Gợi ý: chuyển %s", "sg_to_old": u"sang %s (còn chỗ)", "sg_to_new": u"sang sheet mới %s",
           "sg_to_bad": u"sang sheet mới %s, nhưng ở đó cũng không vừa",
           "sg_none": u"Không bỏ bớt view nào để phần còn lại vừa: chỉ Bỏ qua.",
           "sg_park": u"để bên cạnh sheet: %s", "sg_wait": u"Đang kiểm tra sheet kế tiếp…",
           "e_nothing": u"Không có gì để áp dụng: không sheet nào vừa, và không sheet thiếu chỗ nào chọn Chuyển "
                        u"hoặc Vẫn sắp xếp.",
           "e_noread": u"Không kiểm tra được sheet nào đã chọn.",
           "summary_o": u"%d sheet thiếu chỗ: chuyển view · %d: vẫn sắp xếp."},
}


def _brush(r, g, b):
    return SolidColorBrush(Color.FromRgb(r, g, b))


def _brush_a(a, r, g, b):
    return SolidColorBrush(Color.FromArgb(a, r, g, b))


BLUE = _brush(30, 110, 210)
GREY = _brush(120, 120, 120)
LIGHT = _brush(235, 240, 247)
LINE = _brush(205, 210, 218)
ORANGE = _brush(214, 120, 20)
RED = _brush(200, 40, 40)
GREEN = _brush(40, 140, 70)
PURPLE = _brush(130, 70, 180)
ARIAL = FontFamily("Arial")
KIND_RGB = {"plan": (30, 110, 210), "section": (200, 40, 40), "loc": (40, 140, 70), "legend": (214, 120, 20),
            "schedule": (130, 70, 180)}


def _dc(*vals):
    """DoubleCollection item by item (DoubleCollection([..]) throws in IronPython and closed Revit once)."""
    d = DoubleCollection()
    for v in vals:
        d.Add(float(v))
    return d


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


def ask_overflow(shorts, lang="en"):
    """For callers without this window (Dàn trang tự động, 2026-11-10): one small question per short sheet.
    shorts = [(sheet id, label, report "suggestion" dict)]. -> {sheet id: "move" | "anyway"}; closing the
    question or picking Skip leaves that sheet as it is (nothing moves without a pick)."""
    from pyrevit import forms
    T = TXT.get(lang) or TXT["en"]
    out = {}
    for sid, label, sg in shorts:
        if not sg or not sg.get("ok"):
            continue
        opts = []
        tgt = sg.get("target") or {}
        if tgt.get("fits"):
            opts.append(T["o_move"])
        opts.append(T["o_any"])
        opts.append(T["o_skip"])
        msg = u"%s\n%s" % (label, sg.get("text") or u"")
        pick = forms.CommandSwitchWindow.show(opts, message=msg)
        if pick == T["o_move"]:
            out[sid] = "move"
        elif pick == T["o_any"]:
            out[sid] = "anyway"
    return out


def sheet_rows(doc):
    """[{"id", "number", "name", "n"}] for real sheets with at least one viewport, in sheet-number order.
    READ-ONLY and cheap (no view outlines read)."""
    from pyrevit import DB
    import av_sap_xep_trang as SX
    rows = []
    for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        try:
            if s.IsPlaceholder:
                continue
            n = s.GetAllViewports().Count
            if n < 1:
                continue
            rows.append({"id": int(s.Id.Value), "number": s.SheetNumber, "name": s.Name, "n": n})
        except Exception:
            continue
    rows.sort(key=lambda r: SX._natural(r["number"]))
    return rows


class TidyWindow(Window):
    def __init__(self, doc, remembered, icon_path=None, preselect=None, rows=None, reader=None,
                 active_id=None, by_num=None):
        import av_sap_xep_trang as SX
        self.SX = SX
        self.doc = doc
        self.lang = remembered("lang", "en") if remembered("lang", "en") in TXT else "en"
        self.lines_on = bool(remembered("cell_lines", True))
        self.far_on = bool(remembered("fix_titles", True))
        self.std_on = bool(remembered("std_titles", True))
        self.old_on = False                     # never remembered on: deleting is a choice per run
        self.auto = bool(remembered("auto_spacing", True))
        self.margin_txt = u"%s" % remembered("margin_mm", 10)
        self.gap_txt = u"%s" % remembered("gap_mm", 15)
        self.choice = None
        self.sheet_ids = []
        self.inputs = {}
        self.remember = {}
        self.step = 1
        self.rows = rows if rows is not None else sheet_rows(doc)
        self.by_id = dict((r["id"], r) for r in self.rows)
        pre = set(preselect or [])
        self.ticked = set([r["id"] for r in self.rows if r["id"] in pre])
        self.active_id = active_id
        self.infos = {}                         # sheet id -> read_sheet() result (or {"error": text})
        self._plan_cache = {}                   # (sheet id, options) -> (info, plan, short)
        # 2026-11-10 sheets that don't fit: sheet id -> "skip" | "move" | "anyway" (never remembered: a pick
        # per run; default skip = as before) and the suggestions (they read the next sheet of the set)
        self.overflow = {}
        self._sg_cache = {}
        self._by_num = by_num
        self.focus = None
        for r in self.rows:
            if r["id"] in self.ticked:
                self.focus = r["id"]
                break
        self.show_all = False
        self.icon_path = icon_path
        self.reader = reader or self._read_from_model
        self.Width = 980
        self.Height = 640
        self.MinWidth = 820
        self.MinHeight = 520
        self.ResizeMode = ResizeMode.CanResize
        self.WindowStartupLocation = WindowStartupLocation.CenterScreen
        self.FontFamily = ARIAL
        self.FontSize = 12
        self._build()
        # the preselected sheets are usually open / drawn already: check them at once (fast)
        self._read(list(self.ticked)[:4])
        self._refresh()

    # ---------------------------------------------------------------- texts / model access
    def t(self, key):
        return TXT[self.lang][key]

    def _read_from_model(self, sid):
        from pyrevit import DB
        import av_dan_trang as core
        sheet = self.doc.GetElement(core.eid(sid))
        return self.SX.read_sheet(self.doc, sheet, self.SX.make_opts({}))

    def _read(self, ids):
        import time
        t0 = time.time()
        n = 0
        for sid in ids:
            if sid in self.infos:
                continue
            try:
                self.infos[sid] = self.reader(sid)
            except Exception as err:
                self.infos[sid] = {"error": u"%s" % err}
            n += 1
        return n, time.time() - t0

    def _opts(self):
        inp = {"fix_titles": self.far_on, "std_titles": self.std_on}
        if not self.auto:
            m, g = self._spacing_values()
            if m is not None:
                inp["margin_mm"], inp["gap_mm"] = m, g
        return inp

    def _spacing_values(self):
        try:
            m = float((self.margin_box.Text if hasattr(self, "margin_box") else self.margin_txt).replace(u",", u"."))
            g = float((self.gap_box.Text if hasattr(self, "gap_box") else self.gap_txt).replace(u",", u"."))
            if m < 0 or g < 0 or m > 100 or g > 100:
                return None, None
            return m, g
        except Exception:
            return None, None

    def _plan(self, sid):
        """(info, plan, short) with the current options, None when not read / not readable."""
        info = self.infos.get(sid)
        if info is None or info.get("error"):
            return None
        inp = self._opts()
        key = (sid, inp.get("fix_titles"), inp.get("std_titles"), inp.get("margin_mm"), inp.get("gap_mm"))
        hit = self._plan_cache.get(key)
        if hit is not None:
            return hit
        # cached per sheet + options: a sheet that doesn't fit tries every spacing (0.9 s on IronPython)
        pl = self.SX.plan_sheet(info, self.SX.make_opts(inp))
        res = (info, pl, self.SX.short_of(pl))
        self._plan_cache[key] = res
        return res

    def _is_short(self, sid):
        """Read, has a frame, doesn't fit."""
        res = self._plan(sid)
        return res is not None and not res[1]["fits"] and not res[1].get("skip")

    def _suggest(self, sid):
        """Overflow suggestion of a short sheet with the current options (cached). Reads the next sheet of the
        set (10-40 s the first time Revit draws it)."""
        if not self._is_short(sid):
            return None
        inp = self._opts()
        key = (sid, inp.get("fix_titles"), inp.get("std_titles"), inp.get("margin_mm"), inp.get("gap_mm"))
        if key in self._sg_cache:
            return self._sg_cache[key]
        if self._by_num is None:
            self._by_num = self.SX.sheet_number_index(self.doc)
        info = self.infos[sid]
        nid = self.SX._next_sheet_id(info, self._by_num)
        nxt = None
        if nid is not None and nid != sid:
            if nid not in self.infos:
                old = self.Cursor
                self.Cursor = Cursors.Wait
                try:
                    self._read([nid])
                finally:
                    self.Cursor = old
            nxt = self.infos.get(nid)
            if nxt is not None and nxt.get("error"):
                nxt = None
        sg = self.SX.overflow_suggestion(info, self.SX.make_opts(inp), nxt, set(self._by_num.keys()))
        self._sg_cache[key] = sg
        return sg

    def _choice(self, sid):
        """The pick that will really run: a pick the suggestion can't do falls back to skip."""
        c = self.overflow.get(sid, "skip")
        if c == "skip":
            return c
        sg = self._suggest(sid)
        if sg is None or not sg["ok"]:
            return "skip"
        if c == "move" and not sg["target"]["fits"]:
            return "skip"
        return c

    def _actionable(self):
        """Ticked sheets that will change: the ones that fit + short ones with Move / Arrange anyway."""
        out = list(self._fitting())
        for r in self.rows:
            sid = r["id"]
            if sid in self.ticked and sid not in out and self._is_short(sid) and self._choice(sid) != "skip":
                out.append(sid)
        return out

    def _state_text(self, sid):
        """(text, brush) for a sheet row / summary."""
        info = self.infos.get(sid)
        if info is None:
            return self.t("unread"), GREY
        if info.get("error"):
            return self.t("read_err"), RED
        res = self._plan(sid)
        info, pl, short = res
        if pl.get("skip"):
            key = "skip_" + pl["skip"]
            return (self.t(key) if key in TXT[self.lang] else pl["skip"]), ORANGE
        if pl["fits"]:
            return u"✓ " + self.t("fits"), GREEN
        if short and short[0] and short[1]:
            return u"✕ " + self.t("short_wh") % (short[0], short[1]), RED
        if short and short[1]:
            return u"✕ " + self.t("short_h") % short[1], RED
        return u"✕ " + self.t("short_w") % ((short or [0])[0]), RED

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

    def _build(self):
        root = DockPanel()
        root.Margin = Thickness(14)
        self.Content = root
        head = DockPanel()
        head.Margin = Thickness(0, 0, 0, 8)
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
        # step bar
        self.step_bar = StackPanel()
        self.step_bar.Orientation = Orientation.Horizontal
        self.step_bar.Margin = Thickness(0, 0, 0, 10)
        DockPanel.SetDock(self.step_bar, Dock.Top)
        root.Children.Add(self.step_bar)
        # bottom: status line + buttons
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
        self.btn_back = self._button(u"", self._on_back)
        self.btn_next = self._button(u"", self._on_next, main=True)
        right_btns.Children.Add(self.btn_cancel)
        right_btns.Children.Add(self.btn_back)
        right_btns.Children.Add(self.btn_next)
        self.foot_note = TextBlock()
        self.foot_note.Foreground = GREY
        self.foot_note.VerticalAlignment = VerticalAlignment.Center
        foot.Children.Add(self.foot_note)
        # body: page (left) | picture (right)
        body = Grid()
        col_a = ColumnDefinition()
        col_a.Width = GridLength(1, GridUnitType.Star)
        col_b = ColumnDefinition()
        col_b.Width = GridLength(PIC_W + 30)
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
        self.side_panel = StackPanel()
        side.Child = self.side_panel

    # ---------------------------------------------------------------- refresh
    def _refresh(self):
        self.Title = self.t("title")
        self.title_text.Text = self.t("title")
        self.lang_box.Children.Clear()
        self.lang_box.Children.Add(self._chip(u"EN", self.lang == "en", self._on_en))
        self.lang_box.Children.Add(self._chip(u"VI", self.lang == "vi", self._on_vi))
        self.step_bar.Children.Clear()
        for k, key in ((1, "s1"), (2, "s2"), (3, "s3")):
            pill = Border()
            pill.CornerRadius = CornerRadius(6)
            pill.Padding = Thickness(10, 3, 10, 3)
            pill.Margin = Thickness(0, 0, 6, 0)
            pill.Background = BLUE if k == self.step else (LIGHT if k < self.step else Brushes.White)
            pill.BorderBrush = LINE
            pill.BorderThickness = Thickness(1)
            pill.Tag = k
            pill.Cursor = Cursors.Hand
            word = TextBlock()
            word.Text = (u"✓ " if k < self.step else u"") + self.t(key)
            word.Foreground = Brushes.White if k == self.step else Brushes.Black
            pill.Child = word
            pill.MouseLeftButtonUp += self._on_step_click
            self.step_bar.Children.Add(pill)
        self.btn_cancel.Content = self.t("cancel")
        self.btn_back.Content = self.t("back")
        self.btn_back.Visibility = self._vis(self.step > 1)
        n_ok = len(self._actionable()) if self.step >= 3 else len(self._fitting())
        self.btn_next.Content = self.t("next") if self.step < 3 else (self.t("apply") % n_ok)
        self.foot_note.Text = self._foot_text()
        self.page.Children.Clear()
        if self.step == 1:
            self._page_sheets()
        elif self.step == 2:
            self._page_layout()
        else:
            self._page_apply()
        self._fill_side()

    def _vis(self, on):
        from System.Windows import Visibility
        return Visibility.Visible if on else Visibility.Collapsed

    def _foot_text(self):
        n_t = len(self.ticked)
        n_ok = len(self._fitting())
        n_unread = len([sid for sid in self.ticked if sid not in self.infos])
        out = self.t("foot") % (n_t, n_ok)
        if n_unread:
            out += u" · %d %s" % (n_unread, self.t("unread"))
        return out

    def _fitting(self):
        out = []
        for r in self.rows:
            sid = r["id"]
            if sid not in self.ticked:
                continue
            res = self._plan(sid)
            if res is None:
                continue
            if res[1]["fits"] and not res[1].get("skip"):
                out.append(sid)
        return out

    # ---- step 1: sheets
    def _visible_rows(self):
        """Rows passing the filter; the ticked sheets first (likely items first, UI guide D3), each part in
        sheet-number order."""
        q = (self.search.Text or u"").strip().lower() if hasattr(self, "search") else u""
        top, rest = [], []
        for row in self.rows:
            if q and q not in (row["number"] + u" " + row["name"]).lower():
                continue
            (top if row["id"] in self.ticked else rest).append(row)
        return top + rest

    def _page_sheets(self):
        bar = DockPanel()
        bar.Margin = Thickness(0, 0, 0, 6)
        DockPanel.SetDock(bar, Dock.Top)
        self.page.Children.Add(bar)
        label = self._text(self.t("search"), wrap=False, margin=Thickness(0, 0, 6, 0))
        label.VerticalAlignment = VerticalAlignment.Center
        DockPanel.SetDock(label, Dock.Left)
        bar.Children.Add(label)
        old = self.search.Text if hasattr(self, "search") else u""
        self.search = TextBox()
        self.search.Padding = Thickness(4, 3, 4, 3)
        self.search.Text = old
        self.search.TextChanged += self._on_search
        bar.Children.Add(self.search)
        chips = StackPanel()
        chips.Orientation = Orientation.Horizontal
        chips.Margin = Thickness(0, 0, 0, 4)
        DockPanel.SetDock(chips, Dock.Top)
        self.page.Children.Add(chips)
        chips.Children.Add(self._chip(self.t("active"), False, self._on_active))
        chips.Children.Add(self._chip(self.t("untick"), False, self._on_untick))
        chips.Children.Add(self._chip(self.t("read"), False, self._on_read, self.t("read_tip")))
        note = self._text(self.t("slow"), GREY, 11, margin=Thickness(0, 6, 0, 0))
        DockPanel.SetDock(note, Dock.Bottom)
        self.page.Children.Add(note)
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

    def _fill_list(self):
        self.list_panel.Children.Clear()
        rows = self._visible_rows()
        n_show = len(rows) if self.show_all else min(len(rows), FIRST_ROWS)
        for row in rows[:n_show]:
            line = DockPanel()
            line.Margin = Thickness(0, 2, 0, 2)
            text, brush = self._state_text(row["id"])
            state = self._text(text, brush, wrap=False, margin=Thickness(10, 0, 0, 0))
            DockPanel.SetDock(state, Dock.Right)
            line.Children.Add(state)
            box = CheckBox()
            box.IsChecked = row["id"] in self.ticked
            box.Tag = row["id"]
            box.VerticalAlignment = VerticalAlignment.Center
            box.Checked += self._on_tick
            box.Unchecked += self._on_tick
            DockPanel.SetDock(box, Dock.Left)
            line.Children.Add(box)
            name = self._text(u"%s   %s" % (row["number"], row["name"]),
                              BLUE if row["id"] == self.focus else Brushes.Black, wrap=False,
                              margin=Thickness(4, 0, 0, 0))
            name.Tag = row["id"]
            name.Cursor = Cursors.Hand
            name.ToolTip = u"%s - %s" % (row["number"], row["name"])
            name.MouseLeftButtonUp += self._on_focus
            line.Children.Add(name)
            self.list_panel.Children.Add(line)
        if n_show < len(rows):
            more = self._text(self.t("more") % (len(rows) - n_show), BLUE, margin=Thickness(0, 6, 0, 0))
            more.Cursor = Cursors.Hand
            more.MouseLeftButtonUp += self._on_more
            self.list_panel.Children.Add(more)

    # ---- step 2: layout
    def _page_layout(self):
        col = StackPanel()
        self.page.Children.Add(col)
        col.Children.Add(self._text(self.t("rules"), bold=True, margin=Thickness(0, 0, 0, 6)))
        chips = StackPanel()
        chips.Orientation = Orientation.Horizontal
        col.Children.Add(chips)
        chips.Children.Add(self._chip(self.t("lines"), self.lines_on, self._on_lines, self.t("lines_tip")))
        chips.Children.Add(self._chip(self.t("std_on"), self.std_on, self._on_std, self.t("std_tip")))
        if not self.std_on:                     # with every title in one place, far titles are covered too
            chips.Children.Add(self._chip(self.t("far_on"), self.far_on, self._on_far, self.t("far_tip")))
        n_old = 0
        for sid in self.ticked:
            info = self.infos.get(sid)
            if info and not info.get("error"):
                n_old += len(info.get("old_lines") or [])
        chips2 = StackPanel()
        chips2.Orientation = Orientation.Horizontal
        col.Children.Add(chips2)
        chips2.Children.Add(self._chip(self.t("old") % n_old, self.old_on, self._on_old, self.t("old_tip")))
        col.Children.Add(self._text(self.t("spacing"), bold=True, margin=Thickness(0, 10, 0, 6)))
        sp = StackPanel()
        sp.Orientation = Orientation.Horizontal
        col.Children.Add(sp)
        sp.Children.Add(self._chip(self.t("auto"), self.auto, self._on_auto, self.t("auto_tip")))
        sp.Children.Add(self._chip(self.t("fixed"), not self.auto, self._on_fixed))
        if not self.auto:
            nums = StackPanel()
            nums.Orientation = Orientation.Horizontal
            nums.Margin = Thickness(0, 2, 0, 0)
            col.Children.Add(nums)
            m_old = self.margin_box.Text if hasattr(self, "margin_box") else self.margin_txt
            g_old = self.gap_box.Text if hasattr(self, "gap_box") else self.gap_txt
            self.margin_box = TextBox()
            self.margin_box.Width = 50
            self.margin_box.Text = m_old
            self.margin_box.TextChanged += self._on_number
            self.gap_box = TextBox()
            self.gap_box.Width = 50
            self.gap_box.Text = g_old
            self.gap_box.TextChanged += self._on_number
            nums.Children.Add(self.margin_box)
            nums.Children.Add(self._text(self.t("margin"), GREY, wrap=False, margin=Thickness(4, 2, 14, 0)))
            nums.Children.Add(self.gap_box)
            nums.Children.Add(self._text(self.t("gap"), GREY, wrap=False, margin=Thickness(4, 2, 0, 0)))
            self._mark_numbers()
        col.Children.Add(self._text(self.t("sheet"), bold=True, margin=Thickness(0, 12, 0, 6)))
        self.sheet_combo = ComboBox()
        self.sheet_combo.Width = 320
        self.sheet_combo.HorizontalAlignment = HorizontalAlignment.Left
        self._combo_ids = []
        for r in self.rows:
            if r["id"] in self.ticked:
                self._combo_ids.append(r["id"])
                self.sheet_combo.Items.Add(u"%s   %s" % (r["number"], r["name"]))
        if self.focus in self._combo_ids:
            self.sheet_combo.SelectedIndex = self._combo_ids.index(self.focus)
        self.sheet_combo.SelectionChanged += self._on_combo
        col.Children.Add(self.sheet_combo)

    def _mark_numbers(self):
        m, g = self._spacing_values()
        bad = m is None
        for box in (self.margin_box, self.gap_box):
            box.BorderBrush = RED if bad else LINE

    # ---- step 3: apply
    def _page_apply(self):
        scroll = ScrollViewer()
        scroll.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        self.page.Children.Add(scroll)
        col = StackPanel()
        scroll.Content = col
        n_ok, n_left = 0, 0
        for r in self.rows:
            sid = r["id"]
            if sid not in self.ticked:
                continue
            line = DockPanel()
            line.Margin = Thickness(0, 3, 0, 3)
            res = self._plan(sid)
            if res is not None and res[1]["fits"] and not res[1].get("skip"):
                info, pl, short = res
                moved = 0
                titles = 0
                for mv in pl["moves"]:
                    if abs(mv["dx"]) >= 0.05 or abs(mv["dy"]) >= 0.05:
                        moved += 1
                    if mv.get("fix_title"):
                        titles += 1
                text = self.t("ok_line") % (moved, len(pl["segs"]) if self.lines_on else 0)
                if titles:
                    text += self.t("ok_titles") % titles
                brush = GREEN
                n_ok += 1
            else:
                state, brush = self._state_text(sid)
                text = self.t("left") % state.replace(u"✕ ", u"")
                if self._is_short(sid) and self._choice(sid) != "skip":
                    text = state
                else:
                    n_left += 1
            right = self._text(text, brush, wrap=False, margin=Thickness(10, 0, 0, 0))
            DockPanel.SetDock(right, Dock.Right)
            line.Children.Add(right)
            line.Children.Add(self._text(u"%s   %s" % (r["number"], r["name"]), wrap=False))
            col.Children.Add(line)
            if self._is_short(sid):
                self._overflow_block(col, sid)
        n_mv = len([s for s in self.ticked if self._is_short(s) and self._choice(s) == "move"])
        n_an = len([s for s in self.ticked if self._is_short(s) and self._choice(s) == "anyway"])
        col.Children.Add(self._text(self.t("summary_n") % (n_ok, n_left), bold=True, margin=Thickness(0, 12, 0, 4)))
        if n_mv or n_an:
            col.Children.Add(self._text(self.t("summary_o") % (n_mv, n_an), bold=True))
        col.Children.Add(self._text(self.t("summary_t"), GREY))

    def _sg_lines(self, sg):
        """Plain lines describing a suggestion."""
        if sg is None or not sg["ok"]:
            return [self.t("sg_none")]
        tg = sg["target"]
        if tg["kind"] == "existing":
            to = self.t("sg_to_old") % tg["number"]
        elif tg["fits"]:
            to = self.t("sg_to_new") % tg["number"]
        else:
            to = self.t("sg_to_bad") % tg["number"]
        return [(self.t("sg_move") % u", ".join(sg["move_names"])) + u" " + to]

    def _overflow_block(self, col, sid):
        """Under a short sheet: the suggestion and the three picks (Skip unless the user picks)."""
        sg = self._suggest(sid)
        box = StackPanel()
        box.Margin = Thickness(18, 0, 0, 8)
        col.Children.Add(box)
        for s_ in self._sg_lines(sg):
            box.Children.Add(self._text(s_, ORANGE, 11))
        chips = StackPanel()
        chips.Orientation = Orientation.Horizontal
        box.Children.Add(chips)
        c = self._choice(sid)
        can_move = sg is not None and sg["ok"] and sg["target"]["fits"]
        can_any = sg is not None and sg["ok"]
        for key, val, can, tip in (("o_move", "move", can_move, "o_move_tip"), ("o_any", "anyway", can_any, "o_any_tip"),
                                   ("o_skip", "skip", True, "o_skip_tip")):
            chip = self._chip(self.t(key), c == val, self._on_overflow, self.t(tip))
            chip.Tag = (sid, val)
            if not can:
                chip.IsEnabled = False
                chip.Opacity = 0.4
            chips.Children.Add(chip)

    # ---- right: sheet picture
    def _fill_side(self):
        self.side_panel.Children.Clear()
        sid = self.focus
        row = self.by_id.get(sid)
        if row is None:
            self.side_panel.Children.Add(self._text(self.t("pick"), GREY))
            return
        after = self.step >= 2
        head = u"%s · %s" % (row["number"], self.t("after") if after else self.t("before"))
        self.side_panel.Children.Add(self._text(head, bold=True))
        info = self.infos.get(sid)
        if info is None or info.get("error"):
            text, brush = self._state_text(sid)
            self.side_panel.Children.Add(self._text(text, brush))
            return
        res = self._plan(sid)
        info, pl, short = res
        text, brush = self._state_text(sid)
        self.side_panel.Children.Add(self._text(text, brush, bold=True))
        show_after = after and pl["fits"] and not pl.get("skip")
        hide, extra = (), []
        c = self._choice(sid) if (self.step >= 3 and self._is_short(sid)) else "skip"
        if c != "skip":
            # the short sheet as it will be: the views that stay tidied; moved views gone, parked ones beside
            sg = self._suggest(sid)
            pl = sg["keep"]
            show_after = True
            if c == "move":
                hide = set(sg["move"])
            else:
                extra = sg["park"]
        self.side_panel.Children.Add(self._picture(info, pl, show_after, hide, extra))
        notes = []
        if c != "skip":
            for s_ in self._sg_lines(sg):
                notes.append((s_, ORANGE))
            if c == "anyway":
                notes.append((self.t("sg_park") % u", ".join([m["name"] for m in sg["park"]]), ORANGE))
        if show_after and pl.get("spacing"):
            notes.append((self.t("used") % (int(pl["spacing"][0]), int(pl["spacing"][1])), GREY))
        if show_after and pl.get("reordered"):
            notes.append((self.t("reordered"), ORANGE))
        area = info.get("area")
        n_out = 0
        n_far = 0
        n_pin = 0
        for it in info["items"]:
            f = it["foot"]
            if area and (f[2] < area[0] or f[0] > area[2] or f[3] < area[1] or f[1] > area[3]):
                n_out += 1
            if it.get("fix_title") and not self.std_on:
                n_far += 1
            if it.get("pinned"):
                n_pin += 1
        if n_out and not show_after:
            notes.append((self.t("outside") % n_out, ORANGE))
        if n_far:
            notes.append((self.t("far") % n_far, ORANGE))
        if n_pin:
            notes.append((self.t("pinned") % n_pin, GREY))
        n_oth = 0
        for k in (info.get("others") or {}):
            n_oth += info["others"][k]
        if n_oth:
            notes.append((self.t("others") % n_oth, GREY))
        for text, brush in notes:
            self.side_panel.Children.Add(self._text(text, brush, 11))

    def _picture(self, info, pl, show_after, hide=(), extra=()):
        area = info.get("area") or [0.0, 0.0, 841.0, 594.0]
        boxes = []
        after_of = {}
        if show_after:
            for mv in pl["moves"]:
                after_of[mv["key"]] = mv["after"]
            for mv in extra:                    # parked views (Arrange anyway)
                after_of[mv["key"]] = mv["after"]
        for it in info["items"]:
            if it["key"] in hide:               # moved to another sheet
                continue
            f = after_of.get(it["key"], it["foot"]) if show_after else it["foot"]
            boxes.append((it, f))
        x0, y0, x1, y1 = area[0] - 15, area[1] - 15, area[2] + 15, area[3] + 15
        for it, f in boxes:
            x0, y0 = min(x0, f[0] - 5), min(y0, f[1] - 5)
            x1, y1 = max(x1, f[2] + 5), max(y1, f[3] + 5)
        k = PIC_W / max(1.0, (x1 - x0))
        canvas = Canvas()
        canvas.Width = PIC_W
        canvas.Height = (y1 - y0) * k
        canvas.Background = Brushes.White
        canvas.ClipToBounds = True
        canvas.Margin = Thickness(0, 4, 0, 6)

        def put_rect(r_, fill, stroke, dash=False):
            rect = Rectangle()
            rect.Width = max(1.0, (r_[2] - r_[0]) * k)
            rect.Height = max(1.0, (r_[3] - r_[1]) * k)
            rect.Stroke = stroke
            rect.StrokeThickness = 1
            if fill is not None:
                rect.Fill = fill
            if dash:
                rect.StrokeDashArray = _dc(3, 2)
            Canvas.SetLeft(rect, (r_[0] - x0) * k)
            Canvas.SetTop(rect, (y1 - r_[3]) * k)
            canvas.Children.Add(rect)

        put_rect(area, None, Brushes.Black)
        if show_after and self.lines_on:
            for s in pl["segs"]:
                seg = Line()
                seg.X1, seg.Y1 = (s[0] - x0) * k, (y1 - s[1]) * k
                seg.X2, seg.Y2 = (s[2] - x0) * k, (y1 - s[3]) * k
                seg.Stroke = GREY
                seg.StrokeThickness = 1
                seg.StrokeDashArray = _dc(4, 3)
                canvas.Children.Add(seg)
        for it, f in boxes:
            rgb = KIND_RGB.get(it["kind"], (120, 120, 120))
            if it.get("pinned"):
                rgb = (120, 120, 120)
            outside = f[2] < area[0] or f[0] > area[2] or f[3] < area[1] or f[1] > area[3]
            put_rect(f, _brush_a(60, rgb[0], rgb[1], rgb[2]), _brush(rgb[0], rgb[1], rgb[2]), dash=outside)
        return canvas

    def _status(self, text, brush):
        self.status.Text = text
        self.status.Foreground = brush

    # ---------------------------------------------------------------- checks
    def check_step(self, step):
        """'' when the step may go on, else the message naming what to fix."""
        if step >= 1 and not self.ticked:
            return self.t("e_none")
        if step >= 2 and not self.auto and self._spacing_values()[0] is None:
            return self.t("e_num")
        if step >= 2 and not self._workable():
            return self.t("e_nofit")
        if step >= 3 and not self._actionable():
            return self.t("e_nothing")
        return u""

    def _workable(self):
        """Ticked sheets that fit or are short (a short sheet now gets a suggestion on step 3, user 2026-11-10)."""
        out = []
        for r in self.rows:
            sid = r["id"]
            if sid not in self.ticked:
                continue
            res = self._plan(sid)
            if res is not None and not res[1].get("skip"):
                out.append(sid)
        return out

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
    def _on_step_click(self, sender, e):
        k = sender.Tag
        if k < self.step:
            self.step = k
            self._refresh()
            return
        while self.step < k:
            if not self._go_next():
                return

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
            if self.focus is None:
                self.focus = sid
        elif sid in self.ticked:
            self.ticked.remove(sid)
        self.foot_note.Text = self._foot_text()
        self._status(u"", Brushes.Black)

    @safe
    def _on_focus(self, sender, e):
        self.focus = sender.Tag
        if self.focus in self.ticked:
            self._read([self.focus])
        self._fill_list()
        self._fill_side()

    @safe
    def _on_active(self, sender, e):
        if self.active_id in self.by_id:
            self.ticked.add(self.active_id)
            self.focus = self.active_id
            self._read([self.active_id])
        self._refresh()

    @safe
    def _on_untick(self, sender, e):
        self.ticked = set()
        self._refresh()

    @safe
    def _on_read(self, sender, e):
        self._read_ticked()
        self._refresh()

    def _read_ticked(self):
        old = self.Cursor
        self.Cursor = Cursors.Wait
        try:
            ids = [r["id"] for r in self.rows if r["id"] in self.ticked]
            n, secs = self._read(ids)
        finally:
            self.Cursor = old
        if n:
            self._status(self.t("status_read") % (n, secs), GREY)

    @safe
    def _on_lines(self, sender, e):
        self.lines_on = not self.lines_on
        self._refresh()

    @safe
    def _on_std(self, sender, e):
        self.std_on = not self.std_on
        self._refresh()

    @safe
    def _on_far(self, sender, e):
        self.far_on = not self.far_on
        self._refresh()

    @safe
    def _on_old(self, sender, e):
        self.old_on = not self.old_on
        self._refresh()

    @safe
    def _on_auto(self, sender, e):
        self.auto = True
        self._refresh()

    @safe
    def _on_fixed(self, sender, e):
        self.auto = False
        self._refresh()

    @safe
    def _on_number(self, sender, e):
        self._mark_numbers()
        if self._spacing_values()[0] is None:
            self._status(self.t("e_num"), RED)
            return
        self._status(u"", Brushes.Black)
        self.btn_next.Content = self.t("next") if self.step < 3 else (self.t("apply") % len(self._actionable()))
        self.foot_note.Text = self._foot_text()
        self._fill_side()

    @safe
    def _on_overflow(self, sender, e):
        if not sender.IsEnabled:
            return
        sid, val = sender.Tag
        self.overflow[sid] = val
        self.focus = sid
        self._status(u"", Brushes.Black)
        self._refresh()

    @safe
    def _on_combo(self, sender, e):
        i = self.sheet_combo.SelectedIndex
        if 0 <= i < len(self._combo_ids):
            self.focus = self._combo_ids[i]
            self._fill_side()

    @safe
    def _on_back(self, sender, e):
        if self.step > 1:
            self.step -= 1
            self._status(u"", Brushes.Black)
            self._refresh()

    def _go_next(self):
        """Step checks its own input before going on (UI guide D1). Step 1 reads the ticked sheets first."""
        if self.step == 1:
            msg = self.check_step(1)
            if msg:
                self._status(msg, RED)
                return False
            self._read_ticked()
            if self.focus not in self.ticked:
                self.focus = None
                for r in self.rows:
                    if r["id"] in self.ticked:
                        self.focus = r["id"]
                        break
            if not self._workable():
                self._refresh()                 # rows now show why each sheet can't be done
                self._status(self.t("e_nofit"), RED)
                return False
        elif self.step == 2:
            msg = self.check_step(2)
            if msg:
                self._status(msg, RED)
                return False
        self.step += 1
        self._status(u"", Brushes.Black)
        self._refresh()
        return True

    @safe
    def _on_next(self, sender, e):
        if self.step < 3:
            self._go_next()
            return
        msg = self.check_step(3)
        if msg:
            self._status(msg, RED)
            return
        self.sheet_ids = self._actionable()
        inp = dict(self._opts())
        inp["cell_lines"] = self.lines_on
        inp["remove_old_lines"] = self.old_on
        # 2026-11-10: only the short sheets the user picked Move / Arrange anyway for (nothing else changes)
        picks = {}
        for sid in self.sheet_ids:
            if self._is_short(sid):
                picks[sid] = self._choice(sid)
        if picks:
            inp["overflow_by_sheet"] = picks
        self.inputs = inp
        m, g = self._spacing_values()
        self.remember = {"lang": self.lang, "cell_lines": self.lines_on, "fix_titles": self.far_on,
                         "std_titles": self.std_on,
                         "auto_spacing": self.auto}
        if m is not None:
            self.remember["margin_mm"] = m
            self.remember["gap_mm"] = g
        self.choice = "apply"
        self.Close()

    @safe
    def _on_cancel(self, sender, e):
        self.choice = None
        self.Close()
