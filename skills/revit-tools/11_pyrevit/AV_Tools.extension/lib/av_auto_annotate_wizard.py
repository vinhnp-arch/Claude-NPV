# -*- coding: utf-8 -*-
"""
Auto annotate - window (v0.1, 2026-11-04)
=========================================
Sketch agreed with the user 2026-11-03 (17_auto-annotate/README.md); built to
references/03_tool-ui-direction.md: 4 steps with Back / Next and a step bar
  1 Views   2 Items   3 Types   4 Check + create
with a live summary on the right, EN / VI, Arial, the last choices remembered.
READ-ONLY: nothing changes here. After ShowDialog: .choice = "create" with .job
({"view_ids": [...], "inputs": {...}}) and .remember (config key -> value).
Every handler is wrapped (`safe`); only element kinds already used in Revit 2027 windows of
this extension (Border, TextBlock, StackPanel, Button, ComboBox, TextBox, CheckBox,
ScrollViewer, DockPanel, Image). No variable name is reused for two window parts.
IronPython 2.7, WPF built in code; no f-strings, no all()/sum() over generators.
"""
from pyrevit.api import DB
from System import Uri
from System.Windows import (Window, Thickness, WindowStartupLocation, ResizeMode, HorizontalAlignment,
                            VerticalAlignment, TextWrapping, FontWeights, SystemParameters, Visibility,
                            CornerRadius)
from System.Windows.Controls import (TextBlock, StackPanel, Orientation, Button, ComboBox, TextBox, CheckBox,
                                     ScrollViewer, ScrollBarVisibility, DockPanel, Dock, Border, Image,
                                     ListBox, ListBoxItem, SelectionMode)
from System.Windows.Media import SolidColorBrush, Color, Brushes, FontFamily
from System.Windows.Media.Imaging import BitmapImage
from System.Windows.Input import Cursors

import av_autodim as AD
import av_auto_annotate as AA

LAST_ERROR = []
# the usual items of each plan type, set when the user switches the plan type (user 2026-11-04)
PRESET_ITEMS = {
    "tuong_xay": ["outer", "grids", "rooms", "open", "doors", "steps", "t_doors", "t_windows", "t_walls"],
    "tran": ["outer", "grids", "steps", "ceil_edges", "lights", "t_ceilings"],
    # user 2026-11-04: no stepped rows on lát sàn plans (all deleted by hand on P5 LT02 TẦNG 1)
    "lat_san": ["outer", "grids", "t_floors", "t_spots", "t_skirting", "t_legend"],
    # 2026-11-11 (user, Thang máy): MB TƯỜNG, SÀN = walls + floors on one plan: both sets of items.
    # Stepped rows kept (wall plan); Cần xác nhận lại (lát sàn plans have none)
    "tuong_san": ["outer", "grids", "rooms", "open", "doors", "steps", "t_doors", "t_windows", "t_walls",
                  "t_floors", "t_spots", "t_skirting", "t_legend"],
}
PRESET_KEYS = ["tuong_xay", "tran", "lat_san", "tuong_san", ""]   # built-in plan types ("" = Any, last)
DEFAULT_ITEMS = ["outer", "grids", "rooms", "open", "doors", "steps", "t_doors", "t_windows", "t_walls"]
USER_PREFIX = u"u:"         # plan type key of the user's own presets: "u:" + name (user 2026-11-05)
USER_CFG = "aa_user_presets"  # config key: JSON list of {"name", "words", "items", "sides"}
SEC_PER_VIEW = 20.0          # measured: P5 HẦM 1 core plan 1:75 ~26 s incl. a 14 s space search
SEC_SPACES = 15.0            # the space search, per view (P5)
SEC_PER_TAG = 1.5            # first real HẦM 1 run: 7 tags in ~11 s

TX = {
    "title": (u"Auto annotate", u"Ghi chú tự động"),
    "lang": (u"Language:", u"Ngôn ngữ:"),
    "s1": (u"1 Views", u"1 Bản vẽ"),
    "s2": (u"2 Items", u"2 Nội dung"),
    "s3": (u"3 Types", u"3 Kiểu"),
    "s4": (u"4 Check + create", u"4 Kiểm tra + tạo"),
    "back": (u"Back", u"Quay lại"),
    "next": (u"Next", u"Tiếp"),
    "create": (u"Create", u"Tạo"),
    "cancel": (u"Cancel", u"Huỷ"),
    "where": (u"Where", u"Ở đâu"),
    "w_this": (u"This view", u"Bản vẽ đang mở"),
    "w_sheet": (u"Views on a sheet", u"Các view trên sheet"),
    "sheet": (u"Sheet", u"Sheet"),
    "preset": (u"Plan type", u"Loại mặt bằng"),
    "p_tx": (u"TƯỜNG XÂY", u"TƯỜNG XÂY"),
    "p_tran": (u"TRẦN (ceiling)", u"TRẦN"),
    "p_latsan": (u"LÁT SÀN (floor finish)", u"LÁT SÀN"),
    "p_tuongsan": (u"TƯỜNG, SÀN (walls + floors)", u"TƯỜNG, SÀN"),
    "t_floors": (u"Floor finishes", u"Hoàn thiện sàn"),
    "t_spots": (u"Spot elevations", u"Cao độ"),
    "tag_floor": (u"Floor finish tag", u"Tag hoàn thiện sàn"),
    "spot_type": (u"Spot elevation", u"Cao độ"),
    "t_skirting": (u"Skirting lines", u"Nét len chân tường"),
    "t_legend": (u"Material legend", u"Bảng ghi chú vật liệu"),
    "skirt_style": (u"Skirting line style", u"Kiểu nét len chân tường"),
    "skirt_note": (u"Skirting note type", u"Kiểu ghi chú len chân tường"),
    "skirt_text": (u"Skirting codes (floor=skirting)", u"Mã len chân tường (sàn=len)"),
    "skirt_text_h": (u"e.g. FT-01=BT-01; FP-03=BT-02. A floor not listed gets [Chờ bổ sung].",
                     u"vd FT-01=BT-01; FP-03=BT-02. Sàn chưa có trong danh sách: ghi [Chờ bổ sung]."),
    "p_any": (u"Any plan", u"Mọi mặt bằng"),
    "p_mine": (u"★ %s", u"★ %s"),
    "w_sheets": (u"Views on sheets", u"Các view trên các sheet"),
    "sheets": (u"Sheets", u"Sheet"),
    "filter_h": (u"type to filter (number or name)", u"gõ để lọc (số hoặc tên)"),
    "views_h": (u"Views of the ticked sheets. Each gets the items of its plan type, found from the view or "
                u"template name; change it in the list if needed. Views with no plan type found start unticked.",
                u"Các view của những sheet đã chọn. Mỗi view lấy nội dung theo loại mặt bằng, nhận từ tên view "
                u"hoặc template; đổi trong danh sách nếu cần. View không nhận ra loại mặt bằng sẽ để trống."),
    "no_sheet": (u"Tick at least one sheet above.", u"Hãy chọn ít nhất một sheet ở trên."),
    "b_tick_shown": (u"Tick shown", u"Chọn các sheet đang hiện"),
    "b_untick": (u"Untick all", u"Bỏ chọn tất cả"),
    "sheet_set": (u"Sheet set", u"Bộ sheet"),
    "set_none": (u"(choose a set)", u"(chọn bộ sheet)"),
    "with_type": (u"Sheets with", u"Sheet có"),
    "b_tick_type": (u"Tick them", u"Chọn"),
    "browser_h": (u"Click a sheet, Ctrl+click to add or remove one, Shift+click for a range, Ctrl+A for all shown. "
                  u"Sheets selected in the Project Browser before you open the window come ticked. "
                  u"Tick shown, a sheet set or 'Sheets with' add to the ticks.",
                  u"Bấm chọn một sheet, Ctrl+bấm để thêm / bỏ, Shift+bấm để chọn một dãy, Ctrl+A để chọn mọi sheet "
                  u"đang hiện. Sheet đang chọn trong Project Browser trước khi mở cửa sổ sẽ được chọn sẵn. "
                  u"Chọn các sheet đang hiện, bộ sheet hoặc 'Sheet có' sẽ chọn thêm."),
    "n_ticked": (u"%d sheet(s) ticked.", u"Đã chọn %d sheet."),
    "v_sheets": (u"Tick at least one sheet.", u"Hãy chọn ít nhất một sheet."),
    "edit_for": (u"Items for", u"Nội dung cho"),
    "edit_n": (u"%s  (%d view(s))", u"%s  (%d view)"),
    "edit_h": (u"Each plan type in this run has its own items and sides: pick one to see or change them. "
               u"Built-in and ★ plan types start from their preset each time; save changes as a preset to keep them.",
               u"Mỗi loại mặt bằng trong lần chạy này có nội dung và phía riêng: chọn một loại để xem hoặc sửa. "
               u"Loại có sẵn và ★ luôn bắt đầu từ preset; lưu thành preset để giữ thay đổi."),
    "v_items_p": (u"%s: tick at least one dimension or tag item.", u"%s: hãy chọn ít nhất một mục kích thước hoặc tag."),
    "v_sides_p": (u"%s: outer chains need at least one side.", u"%s: chuỗi ngoài cần ít nhất một phía."),
    "sum_views_sh": (u"%d view(s) on %d sheet(s)", u"%d view trên %d sheet"),
    "sum_type": (u"%s (%d): %s", u"%s (%d): %s"),
    "my_preset": (u"My presets", u"Preset của tôi"),
    "mp_save": (u"Save as preset…", u"Lưu thành preset…"),
    "mp_del": (u"Delete this preset", u"Xoá preset này"),
    "mp_h": (u"Saves the ticked items and sides under a name; it then shows in Plan type (step 1).",
             u"Lưu các mục và phía đang chọn dưới một tên; preset sẽ hiện trong Loại mặt bằng (bước 1)."),
    "mp_name": (u"Preset name (e.g. MẶT BẰNG ĐIỆN):", u"Tên preset (vd MẶT BẰNG ĐIỆN):"),
    "mp_words": (u"Words in the view or view template name that mark this kind of plan, separated by ; "
                 u"(accents and capitals don't matter). Views on the sheet whose name has one are ticked. "
                 u"Leave empty to tick every view.",
                 u"Các chữ trong tên view hoặc view template của loại mặt bằng này, cách nhau bằng dấu ; "
                 u"(không phân biệt dấu, hoa thường). View trên sheet có chữ này sẽ được đánh dấu. "
                 u"Để trống = đánh dấu mọi view."),
    "mp_over": (u"A preset called '%s' already exists. Replace it?", u"Đã có preset '%s'. Thay thế?"),
    "mp_saved": (u"Preset '%s' saved.", u"Đã lưu preset '%s'."),
    "mp_deleted": (u"Preset '%s' deleted.", u"Đã xoá preset '%s'."),
    "mp_del_q": (u"Delete your preset '%s'? (The model is not changed.)",
                 u"Xoá preset '%s'? (Mô hình không thay đổi.)"),
    "mp_not_mine": (u"Pick one of your presets (★) in Plan type first; the built-in ones can't be deleted.",
                    u"Hãy chọn một preset của bạn (★) trong Loại mặt bằng trước; preset có sẵn không xoá được."),
    "mp_builtin": (u"'%s' is a built-in plan type: choose another name.",
                   u"'%s' là loại mặt bằng có sẵn: hãy đặt tên khác."),
    "views": (u"Views", u"Các view"),
    "no_plans": (u"No plan view on this sheet.", u"Sheet này không có mặt bằng nào."),
    "not_plan": (u"The open view is not a plan: pick a sheet.", u"Bản vẽ đang mở không phải mặt bằng: hãy chọn sheet."),
    "dims": (u"Dimensions", u"Kích thước"),
    "i_outer": (u"Outer chains", u"Chuỗi ngoài"),
    "i_grids": (u"Grids", u"Trục"),
    "i_rooms": (u"Rooms", u"Phòng"),
    "i_open": (u"Openings in concrete walls", u"Lỗ mở tường BTCT"),
    "i_doors": (u"Doors no chain locates", u"Cửa chưa được định vị"),
    "i_steps": (u"Stepped rows (L borders)", u"Hàng bậc (khung chữ L)"),
    "i_ceiledge": (u"Ceiling edges", u"Mép trần"),
    "i_lights": (u"Lights / devices", u"Đèn / thiết bị"),
    "t_ceilings": (u"Ceilings", u"Trần"),
    "tag_ceiling": (u"Ceiling tag", u"Tag trần"),
    "tags": (u"Tags", u"Tag"),
    "t_doors": (u"Doors", u"Cửa đi"),
    "t_windows": (u"Windows", u"Cửa sổ"),
    "t_walls": (u"Walls", u"Tường"),
    "sides": (u"Sides", u"Phía"),
    "more": (u"More", u"Thêm"),
    "more_h": (u"links, spaces, wall tags", u"link, không gian, tag tường"),
    "o_links": (u"Linked models", u"Mô hình link"),
    "o_spaces": (u"Spaces without a room (+ about 15 s per view)",
                 u"Không gian chưa có room (+ khoảng 15 s mỗi view)"),
    "o_skip": (u"Skip what is already tagged", u"Bỏ qua đối tượng đã có tag"),
    "o_wallon": (u"Wall tags on", u"Tag tường cho"),
    "wo_finish": (u"finish walls (WF-..)", u"tường hoàn thiện (WF-..)"),
    "wo_masonry": (u"masonry walls", u"tường xây"),
    "dim_type": (u"Dimension type", u"Kiểu kích thước"),
    "tag_door": (u"Door tag", u"Tag cửa đi"),
    "tag_window": (u"Window tag", u"Tag cửa sổ"),
    "tag_wall": (u"Wall tag", u"Tag tường"),
    "leader": (u"Leader", u"Đường dẫn"),
    "l_auto": (u"Auto", u"Tự động"),
    "l_always": (u"Always", u"Luôn có"),
    "l_never": (u"Never", u"Không"),
    "dist": (u"Distances", u"Khoảng cách"),
    "dist_h": (u"paper mm unless said", u"mm giấy nếu không ghi khác"),
    "d_row1": (u"Outer row 1 from the crop", u"Hàng 1 cách khung"),
    "d_gap": (u"Between rows", u"Giữa các hàng"),
    "d_room": (u"Room chain from the wall (model mm)", u"Chuỗi phòng cách tường (mm thật)"),
    "none_type": (u"(none in the model)", u"(mô hình không có)"),
    "sum_views": (u"%d view(s)", u"%d view"),
    "sum_items": (u"Dimensions: %s", u"Kích thước: %s"),
    "sum_tags": (u"Tags: %s", u"Tag: %s"),
    "sum_none": (u"none", u"không"),
    "sum_time": (u"About %d s", u"Khoảng %d s"),
    "sum_undo": (u"One Ctrl+Z undoes it all", u"Một Ctrl+Z hoàn tác tất cả"),
    "v_views": (u"Tick at least one view.", u"Hãy chọn ít nhất một view."),
    "v_items": (u"Tick at least one dimension or tag item.", u"Hãy chọn ít nhất một mục kích thước hoặc tag."),
    "v_sides": (u"Outer chains need at least one side.", u"Chuỗi ngoài cần ít nhất một phía."),
    "v_num": (u"Distances must be numbers of 0 or more.", u"Khoảng cách phải là số từ 0 trở lên."),
    "check_h": (u"Nothing is changed until you click Create.", u"Chưa có gì thay đổi cho tới khi bạn bấm Tạo."),
    "check_view": (u"%s  (1:%d)", u"%s  (1:%d)"),
}


def T(lang, key, *args):
    pair = TX.get(key)
    if pair is None:
        return key
    s = pair[1] if lang == "vi" else pair[0]
    return s % args if args else s


def _natural(s):
    """'ACD.04.10' after 'ACD.04.9': numbers compared as numbers."""
    import re
    out = []
    for part in re.split(u"(\\d+)", s or u""):
        out.append((0, int(part), u"") if part.isdigit() else (1, 0, part.lower()))
    return out


def _rgb(h):
    return SolidColorBrush(Color.FromRgb(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)))


C = {"accent": _rgb("1E6FD0"), "accent_bg": _rgb("E6F1FB"), "border": _rgb("D0D5DB"), "text2": _rgb("5F6B7A"),
     "muted": _rgb("9AA3AE"), "surface": _rgb("F6F7F9"), "white": Brushes.White, "red": _rgb("D32F2F"),
     "green": _rgb("2E7D32"), "green_bg": _rgb("EAF3DE")}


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


def combo(items, width):
    cb = ComboBox()
    cb.Width = width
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


def load_user_presets(raw):
    """The user's own presets from the config: [{"name", "words", "items", "sides"}].
    The value may come back as the JSON text or already as a list (pyRevit reads lists back)."""
    import json
    data = raw
    if not isinstance(raw, (list, tuple)):
        try:
            data = json.loads(raw) if raw else []
        except Exception:
            data = []
    out = []
    for p in data or []:
        try:
            name = u"%s" % p.get("name", u"")
            name = name.strip()
            if not name:
                continue
            out.append({"name": name,
                        "words": [u"%s" % w for w in (p.get("words") or []) if (u"%s" % w).strip()],
                        "items": [str(k) for k in (p.get("items") or [])],
                        "sides": [str(s) for s in (p.get("sides") or []) if str(s) in ("B", "T", "L", "R")]})
        except Exception:
            pass
    return out


def dump_user_presets(presets):
    """JSON text (ASCII only, safe in the pyRevit config file)."""
    import json
    return json.dumps(presets, ensure_ascii=True)


class Chip(object):
    """On / off choice shown as a rounded button (UI guide D3)."""

    def __init__(self, wz, key, text, on):
        self.wz, self.key, self.on = wz, key, bool(on)
        self.btn = button(text, self.click)
        self.btn.Margin = Thickness(0, 2, 6, 2)
        self.btn.Padding = Thickness(10, 3, 10, 3)
        self.paint()

    def paint(self):
        self.btn.Background = C["accent_bg"] if self.on else C["white"]
        self.btn.Foreground = C["accent"] if self.on else Brushes.Black
        self.btn.BorderBrush = C["accent"] if self.on else C["border"]

    def click(self, sender, args):
        self.wz.chip_clicked(self)


class AnnotateWindow(Window):

    def __init__(self, doc, uidoc, remembered, icon_path=None):
        self.doc, self.uidoc, self.rem = doc, uidoc, remembered
        self.FontFamily = FontFamily("Arial")
        self.choice, self.job, self.remember = None, None, {}
        self.ready = False
        self.lang = remembered("lang", "en")
        if self.lang not in ("en", "vi"):
            self.lang = "en"
        self.icon_path = icon_path
        self.step = 0
        self.done_steps = set()
        self.view_ticks = {}             # view id -> CheckBox
        self.user_presets = load_user_presets(remembered(USER_CFG, u""))
        self.presets_dirty = False       # True after a save / delete: the button stores them (even on Cancel)
        self.load_model()
        self.init_state()
        self.Title = T(self.lang, "title")
        self.WindowStartupLocation = WindowStartupLocation.CenterScreen
        self.ResizeMode = ResizeMode.CanResize
        self.Background = C["surface"]
        wa = SystemParameters.WorkArea
        self.Width = min(900.0, wa.Width - 40)
        self.Height = min(640.0, wa.Height - 40)
        self.build()
        self.ready = True
        self.show_step(0)

    # ------------------------------------------------------------------ model data
    def load_model(self):
        doc = self.doc
        act = self.uidoc.ActiveView if self.uidoc is not None else None
        self.active = act
        self.active_is_plan = AD.is_plan(act)
        sheets = [s for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet)
                  if not s.IsPlaceholder and len(list(s.GetAllViewports()))]
        sheets.sort(key=lambda s: _natural(s.SheetNumber))
        self.sheets = sheets
        self.sheet_i = 0
        for i, s in enumerate(sheets):
            if act is not None and s.Id == act.Id:
                self.sheet_i = i
                break
        self.sel_ids = []
        try:
            self.sel_ids = list(self.uidoc.Selection.GetElementIds())
        except Exception:
            pass
        # sheets selected in the Project Browser: ticked when the window opens
        ids = set(AD.iv(s.Id) for s in sheets)
        self.browser_sheets = [AD.iv(i) for i in self.sel_ids if AD.iv(i) in ids]
        # Revit sheet sets (print / export sets): [(name, [sheet ids])]
        self.sheet_sets = []
        try:
            for vss in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheetSet):
                sids = []
                for v in vss.Views:
                    if isinstance(v, DB.ViewSheet) and AD.iv(v.Id) in ids:
                        sids.append(AD.iv(v.Id))
                if sids:
                    self.sheet_sets.append((vss.Name, sids))
            self.sheet_sets.sort(key=lambda r: _natural(r[0]))
        except Exception:
            pass
        self.dim_types = AD.linear_dim_type_names(doc)
        self.dim_types.sort(key=lambda n: (0 if n.startswith(u"AV_") else 1, n))
        self.tag_rows = {}
        for kind in ("doors", "windows", "walls", "ceilings", "floors"):
            self.tag_rows[kind] = [r[1] for r in AA.tag_types(doc, kind)]
        self.tag_rows["spots"] = [r[1] for r in AA.spot_types(doc)]
        styles = AA.skirt_styles(doc)
        if AA.SKIRT_STYLE in styles:          # the usual style first
            styles.remove(AA.SKIRT_STYLE)
            styles.insert(0, AA.SKIRT_STYLE)
        self.tag_rows["skirting"] = styles
        self.tag_rows["skirt_note"] = [r[1] for r in AA.note_types(doc)]

    # ------------------------------------------------------------------ frame
    def build(self):
        L = self.lang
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

        bar = StackPanel()
        bar.Orientation = Orientation.Horizontal
        bar.Margin = Thickness(14, 2, 14, 4)
        DockPanel.SetDock(bar, Dock.Top)
        self.step_btns = []
        for k in range(4):
            sb = button(u"", self.step_click)
            sb.Tag = k
            sb.Margin = Thickness(0, 0, 6, 0)
            sb.MinWidth = 120
            self.step_btns.append(sb)
            bar.Children.Add(sb)
        root.Children.Add(bar)

        bottom = DockPanel()
        bottom.Background = C["white"]
        DockPanel.SetDock(bottom, Dock.Bottom)
        bts = StackPanel()
        bts.Orientation = Orientation.Horizontal
        bts.Margin = Thickness(0, 8, 14, 8)
        DockPanel.SetDock(bts, Dock.Right)
        self.bt_cancel = button(T(L, "cancel"), self.cancel_click)
        self.bt_back = button(T(L, "back"), self.back_click)
        self.bt_next = button(T(L, "next"), self.next_click, primary=True)
        for bt in (self.bt_cancel, self.bt_back, self.bt_next):
            bt.Margin = Thickness(8, 0, 0, 0)
            bts.Children.Add(bt)
        bottom.Children.Add(bts)
        self.lb_status = label(u"", wrap=True)
        self.lb_status.Margin = Thickness(14, 8, 8, 8)
        bottom.Children.Add(self.lb_status)
        root.Children.Add(bottom)

        side = StackPanel()
        side.Width = 230
        side.Margin = Thickness(0, 6, 14, 6)
        self.sum_box = StackPanel()
        side.Children.Add(card(self.sum_box))
        DockPanel.SetDock(side, Dock.Right)
        root.Children.Add(side)

        self.pages = [self.build_views(), self.build_items(), self.build_types(), self.build_check()]
        holder = StackPanel()
        for pg in self.pages:
            holder.Children.Add(pg)
        sv = ScrollViewer()
        sv.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        sv.Margin = Thickness(14, 0, 8, 0)
        sv.Content = holder
        root.Children.Add(sv)
        self.Content = root

    # ------------------------------------------------------------------ run state (kept across a language switch)
    def init_state(self):
        """Choices that live on the window, not on its controls: where, ticked sheets / views, each
        view's plan type, the items of each plan type for this run (user 2026-11-05: many views and
        sheets in one run, each view with its own preset)."""
        rem = self.rem
        self.doc_key = self.doc.PathName or self.doc.Title
        self.where = rem("aa_where", "sheet")
        if not self.sheets:
            self.where = "this"
        if self.where == "this" and not self.active_is_plan and self.sheets:
            self.where = "sheet"
        ids = set(AD.iv(s.Id) for s in self.sheets)
        self.sheet_on = set()
        if self.browser_sheets:                                # sheets selected in the Project Browser
            self.sheet_on.update(self.browser_sheets)
            self.where = "sheet"
        elif self.active is not None and AD.iv(self.active.Id) in ids:
            self.sheet_on.add(AD.iv(self.active.Id))          # the open sheet
        elif rem("aa_sheets_doc", u"") == self.doc_key:
            for n in rem("aa_sheet_ids", []) or []:
                try:
                    if int(n) in ids:
                        self.sheet_on.add(int(n))
                except Exception:
                    pass
        self.sheet_filter = u""
        self.view_on = {}            # view id -> ticked
        self.view_preset = {}        # view id -> plan type key
        self.run_items = {}          # plan type key -> set of item keys (this run)
        self.run_sides = {}          # plan type key -> sides
        self.preset_keys, self.preset_labels = list(PRESET_KEYS), []
        if self.active_is_plan:
            self.this_key = self.match_preset(self.active)
        else:
            self.this_key = rem("aa_preset", "tuong_xay")
        self.edit_key = self.this_key

    def match_preset(self, view):
        """Plan type of a view from its name / template name: the user's presets first, then the
        built-in ones ('tran' last: its word is the loosest), else "" (Any plan)."""
        if view is None:
            return ""
        for p in self.user_presets:
            if p["words"] and AA.view_kind_ok(self.doc, view, p["words"]):
                return USER_PREFIX + p["name"]
        for k in AA.KIND_ORDER:
            if AA.view_kind_ok(self.doc, view, k):
                return k
        return ""

    # ------------------------------------------------------------------ step 1: views
    def build_views(self):
        L = self.lang
        page = StackPanel()
        W = 110
        self.ch_this = Chip(self, "w_this", T(L, "w_this"), self.where == "this")
        self.ch_sheet = Chip(self, "w_sheet", T(L, "w_sheets"), self.where == "sheet")
        page.Children.Add(card(hrow(label(T(L, "where"), colour="text2", width=W), self.ch_this.btn,
                                    self.ch_sheet.btn)))
        # This view: its plan type (found from the view name; can be changed)
        self.cb_preset = combo([], 260)
        self.fill_presets(self.this_key)
        self.cb_preset.SelectionChanged += self.preset_changed
        self.this_box = card(hrow(label(T(L, "preset"), colour="text2", width=W), self.cb_preset))
        page.Children.Add(self.this_box)
        # Sheets: a list to tick, with a filter
        sb = StackPanel()
        self.tb_filter = textbox(self.sheet_filter, 220)
        self.tb_filter.TextChanged += self.filter_changed
        sb.Children.Add(hrow(label(T(L, "sheets"), colour="text2", width=W), self.tb_filter,
                             label(T(L, "filter_h"), colour="muted")))
        # quick ticking (user 2026-11-05: "I have to select sheets by hand")
        self.bt_tick_shown = button(T(L, "b_tick_shown"), self.tick_shown_click)
        self.bt_untick = button(T(L, "b_untick"), self.untick_click)
        self.cb_set = combo([T(L, "set_none")] + [n for n, _ids in self.sheet_sets], 200)
        self.cb_set.SelectionChanged += self.set_changed
        quick = hrow(label(u"", width=W), self.bt_tick_shown, self.bt_untick,
                     label(T(L, "sheet_set"), colour="text2"), self.cb_set)
        sb.Children.Add(quick)
        self.cb_with = combo([], 200)
        self.cb_with.ItemsSource = list(self.preset_labels[:-1])        # every plan type but Any
        self.bt_with = button(T(L, "b_tick_type"), self.tick_type_click)
        sb.Children.Add(hrow(label(u"", width=W), label(T(L, "with_type"), colour="text2"), self.cb_with,
                             self.bt_with))
        hint_b = label(T(L, "browser_h"), colour="muted", wrap=True)
        hint_b.Margin = Thickness(W, 0, 0, 4)
        sb.Children.Add(hint_b)
        # list box: click / Ctrl+click / Shift+click / Ctrl+A like the Project Browser (user 2026-11-05);
        # the highlighted sheets are the ticked ones
        self.lb_sheets = ListBox()
        self.lb_sheets.SelectionMode = SelectionMode.Extended
        self.lb_sheets.MaxHeight = 200
        self.lb_sheets.Margin = Thickness(W, 2, 0, 2)
        self.sheet_text = {}
        for s in self.sheets:
            self.sheet_text[AD.iv(s.Id)] = u"%s - %s" % (s.SheetNumber, s.Name)
        self.apply_filter()
        self.lb_sheets.SelectionChanged += self.sheets_selected
        sb.Children.Add(self.lb_sheets)
        self.sheet_card = card(sb)
        page.Children.Add(self.sheet_card)
        # the ticked sheets' views, each with its plan type
        vb = StackPanel()
        vb.Children.Add(label(T(L, "views_h"), colour="text2", wrap=True))
        self.view_list = StackPanel()
        vb.Children.Add(self.view_list)
        self.views_card = card(vb)
        page.Children.Add(self.views_card)
        self.fill_views()
        return page

    def fill_presets(self, want):
        """(Re)fill the plan type lists' keys / names and select `want` in the This-view list."""
        L = self.lang
        keys = list(PRESET_KEYS[:-1])
        names = [T(L, "p_tx"), T(L, "p_tran"), T(L, "p_latsan"), T(L, "p_tuongsan")]
        for p in self.user_presets:
            keys.append(USER_PREFIX + p["name"])
            names.append(T(L, "p_mine", p["name"]))
        keys.append("")
        names.append(T(L, "p_any"))
        self.preset_keys, self.preset_labels = keys, names
        self.cb_preset.ItemsSource = names
        self.cb_preset.SelectedIndex = keys.index(want) if want in keys else len(keys) - 1

    def preset_label(self, key):
        if key in self.preset_keys:
            return self.preset_labels[self.preset_keys.index(key)]
        return T(self.lang, "p_any")

    def preset_key(self):
        i = self.cb_preset.SelectedIndex
        keys = self.preset_keys
        return keys[i] if 0 <= i < len(keys) else ""

    def user_preset(self, key=None):
        """The user's preset dict for a plan type key (default: the one being edited), or None."""
        key = self.edit_key if key is None else key
        if not key.startswith(USER_PREFIX):
            return None
        name = key[len(USER_PREFIX):]
        for p in self.user_presets:
            if p["name"] == name:
                return p
        return None

    def apply_filter(self):
        """(Re)fill the sheet list: sheets matching the filter plus every ticked one, ticked = selected.
        Only shown rows are in the list, so Shift+click ranges never pick a hidden sheet."""
        f = AA.plain(self.sheet_filter)
        was = self.ready
        self.ready = False
        try:
            self.lb_sheets.Items.Clear()
            self.sheet_rows = {}
            for s in self.sheets:
                sid = AD.iv(s.Id)
                txt = self.sheet_text[sid]
                if f and f not in AA.plain(txt) and sid not in self.sheet_on:
                    continue
                row = ListBoxItem()
                row.Content = txt
                row.Tag = sid
                row.Padding = Thickness(4, 1, 4, 1)
                self.lb_sheets.Items.Add(row)
                self.sheet_rows[sid] = row
            for sid, row in self.sheet_rows.items():
                row.IsSelected = sid in self.sheet_on
        finally:
            self.ready = was

    def fill_views(self):
        self.view_list.Children.Clear()
        self.view_ticks = {}
        self.view_scale = {}
        sheet_mode = self.where == "sheet" and bool(self.sheets)
        self.this_box.Visibility = Visibility.Collapsed if sheet_mode else Visibility.Visible
        vis = Visibility.Visible if sheet_mode else Visibility.Collapsed
        self.sheet_card.Visibility = vis
        self.views_card.Visibility = vis
        if not sheet_mode:
            return
        L = self.lang
        keys, names = self.preset_keys, self.preset_labels
        shown = False
        for s in self.sheets:
            if AD.iv(s.Id) not in self.sheet_on:
                continue
            shown = True
            head = label(u"%s - %s" % (s.SheetNumber, s.Name), bold=True)
            head.Margin = Thickness(0, 6, 0, 2)
            self.view_list.Children.Add(head)
            sel = self.sel_ids if (self.active is not None and s.Id == self.active.Id) else None
            rows = AA.views_on_sheet(self.doc, s, None, sel)
            if not rows:
                self.view_list.Children.Add(label(T(L, "no_plans"), colour="muted"))
                continue
            for vw, _ok in rows:
                vid = AD.iv(vw.Id)
                if vid not in self.view_preset:
                    self.view_preset[vid] = self.match_preset(vw)
                if vid not in self.view_on:
                    self.view_on[vid] = self.view_preset[vid] != ""    # no plan type found: unticked
                cbx = CheckBox()
                cbx.Content = T(L, "check_view", vw.Name, vw.Scale)
                cbx.IsChecked = bool(self.view_on[vid])
                cbx.Tag = vid
                cbx.Width = 330
                cbx.VerticalAlignment = VerticalAlignment.Center
                cbx.ToolTip = vw.Name
                cbx.Checked += self.view_ticked
                cbx.Unchecked += self.view_ticked
                cb = combo(names, 200)
                key = self.view_preset[vid]
                cb.SelectedIndex = keys.index(key) if key in keys else len(keys) - 1
                cb.Tag = vid
                cb.SelectionChanged += self.view_preset_changed
                self.view_ticks[vid] = cbx
                self.view_scale[vid] = vw.Scale
                self.view_list.Children.Add(hrow(cbx, cb, margin=Thickness(0, 1, 0, 1)))
        if not shown:
            self.view_list.Children.Add(label(T(L, "no_sheet"), colour="muted"))

    def view_ids(self):
        if self.where == "this":
            return [AD.iv(self.active.Id)] if self.active_is_plan else []
        out = []
        for vid, cbx in self.view_ticks.items():
            if cbx.IsChecked:
                out.append(vid)
        return sorted(out)

    def key_of(self, vid):
        return self.this_key if self.where == "this" else self.view_preset.get(vid, "")

    def used_keys(self):
        """Plan types of the views in this run, in view order."""
        if self.where == "this":
            return [self.this_key]
        out = []
        for vid in self.view_ids():
            k = self.view_preset.get(vid, "")
            if k not in out:
                out.append(k)
        return out

    # ------------------------------------------------------------------ step 2: items
    def build_items(self):
        L, rem = self.lang, self.rem
        page = StackPanel()
        W = 110
        # which plan type's items are shown below (each plan type of the run has its own)
        eb = StackPanel()
        self.cb_edit = combo([], 300)
        self.cb_edit.SelectionChanged += self.edit_changed
        eb.Children.Add(hrow(label(T(L, "edit_for"), colour="text2", width=W), self.cb_edit))
        hint0 = label(T(L, "edit_h"), colour="muted", wrap=True)
        hint0.Margin = Thickness(W, 0, 0, 2)
        eb.Children.Add(hint0)
        page.Children.Add(card(eb))
        self.item_chips = {}
        row1 = hrow(label(T(L, "dims"), colour="text2", width=W))
        for key, txt in (("outer", "i_outer"), ("grids", "i_grids"), ("rooms", "i_rooms")):
            ch = Chip(self, key, T(L, txt), False)
            self.item_chips[key] = ch
            row1.Children.Add(ch.btn)
        row1b = hrow(label(u"", width=W))
        for key, txt in (("open", "i_open"), ("doors", "i_doors"), ("steps", "i_steps")):
            ch = Chip(self, key, T(L, txt), False)
            self.item_chips[key] = ch
            row1b.Children.Add(ch.btn)
        row1c = hrow(label(u"", width=W))
        for key, txt in (("ceil_edges", "i_ceiledge"), ("lights", "i_lights")):
            ch = Chip(self, key, T(L, txt), False)
            self.item_chips[key] = ch
            row1c.Children.Add(ch.btn)
        row2 = hrow(label(T(L, "tags"), colour="text2", width=W))
        for key, txt in (("t_doors", "t_doors"), ("t_windows", "t_windows"), ("t_walls", "t_walls"),
                         ("t_ceilings", "t_ceilings")):
            ch = Chip(self, key, T(L, txt), False)
            self.item_chips[key] = ch
            row2.Children.Add(ch.btn)
        row2b = hrow(label(u"", width=W))
        for key, txt in (("t_floors", "t_floors"), ("t_spots", "t_spots"), ("t_skirting", "t_skirting"),
                         ("t_legend", "t_legend")):
            ch = Chip(self, key, T(L, txt), False)
            self.item_chips[key] = ch
            row2b.Children.Add(ch.btn)
        row3 = hrow(label(T(L, "sides"), colour="text2", width=W))
        self.side_chips = {}
        for sd in ("B", "T", "L", "R"):
            ch = Chip(self, "side_" + sd, sd, False)
            self.side_chips[sd] = ch
            row3.Children.Add(ch.btn)
        box = StackPanel()
        for r in (row1, row1b, row1c, row2, row2b, row3):
            box.Children.Add(r)
        page.Children.Add(card(box))
        # the user's own presets: save the ticks above under a name / delete one (user 2026-11-05)
        mine = StackPanel()
        self.bt_psave = button(T(L, "mp_save"), self.preset_save_click)
        self.bt_pdel = button(T(L, "mp_del"), self.preset_delete_click)
        for bt in (self.bt_psave, self.bt_pdel):
            bt.Margin = Thickness(0, 0, 8, 0)
        mine.Children.Add(hrow(label(T(L, "my_preset"), colour="text2", width=W), self.bt_psave, self.bt_pdel))
        hint = label(T(L, "mp_h"), colour="muted", wrap=True)
        hint.Margin = Thickness(W, 0, 0, 2)
        mine.Children.Add(hint)
        page.Children.Add(card(mine))
        self.refresh_items()
        # More (folded)
        more = StackPanel()
        self.cx_links = CheckBox()
        self.cx_links.Content = T(L, "o_links")
        self.cx_links.IsChecked = bool(rem("aa_links", True))
        self.cx_spaces = CheckBox()
        self.cx_spaces.Content = T(L, "o_spaces")
        self.cx_spaces.IsChecked = bool(rem("aa_spaces", False))
        self.cx_skip = CheckBox()
        self.cx_skip.Content = T(L, "o_skip")
        self.cx_skip.IsChecked = bool(rem("aa_skip", True))
        for cx in (self.cx_links, self.cx_spaces, self.cx_skip):
            cx.Margin = Thickness(0, 3, 0, 3)
            cx.Checked += self.any_changed
            cx.Unchecked += self.any_changed
            more.Children.Add(cx)
        self.cb_wallon = combo([T(L, "wo_finish"), T(L, "wo_masonry")], 200)
        self.cb_wallon.SelectedIndex = 0 if rem("aa_wall_on", "finish") == "finish" else 1
        # (2026-11-06, user on P5 HẦM 1 (2): wall tags = one keynote per finish per room; the finish /
        # masonry switch no longer applies, so it is not shown. The control stays for old code paths.)
        changed = (not self.cx_links.IsChecked) or self.cx_spaces.IsChecked or (not self.cx_skip.IsChecked)
        self.more_open = bool(changed)
        self.more_body = more
        self.bt_more = button(u"", self.more_click, link=True)
        self.bt_more.HorizontalAlignment = HorizontalAlignment.Left
        fold = StackPanel()
        fold.Children.Add(self.bt_more)
        more.Margin = Thickness(18, 4, 0, 2)
        fold.Children.Add(more)
        page.Children.Add(card(fold))
        self.paint_more()
        return page

    def items_of(self, key):
        """This run's items of a plan type, started from its preset (★ = the user's saved items,
        built-in = PRESET_ITEMS, Any = the last ticks)."""
        if key not in self.run_items:
            up = self.user_preset(key)
            sides = None
            if up is not None:
                items, sides = up["items"], up["sides"]
            elif key in PRESET_ITEMS:
                items = PRESET_ITEMS[key]
            else:
                items = self.rem("aa_items", None) or DEFAULT_ITEMS
            self.run_items[key] = set(items)
            self.run_sides[key] = list(sides or self.rem("aa_sides", None) or ["B", "T", "L", "R"])
        return self.run_items[key]

    def refresh_items(self):
        """Fill the 'Items for' list with the run's plan types and show the chosen one's items."""
        if not hasattr(self, "cb_edit"):
            return
        keys = self.used_keys() or [self.edit_key]
        if self.edit_key not in keys:
            self.edit_key = keys[0]
        self.edit_keys = keys
        counts = {}
        for vid in self.view_ids():
            k = self.key_of(vid)
            counts[k] = counts.get(k, 0) + 1
        names = [T(self.lang, "edit_n", self.preset_label(k), counts.get(k, 0)) for k in keys]
        was = self.ready
        self.ready = False
        try:
            self.cb_edit.ItemsSource = names
            self.cb_edit.SelectedIndex = keys.index(self.edit_key)
        finally:
            self.ready = was
        self.load_chips()

    def load_chips(self):
        on = self.items_of(self.edit_key)
        for key, ch in self.item_chips.items():
            ch.on = key in on
            ch.paint()
        sides = self.run_sides.get(self.edit_key) or []
        for sd, ch in self.side_chips.items():
            ch.on = sd in sides
            ch.paint()

    def store_chips(self):
        self.run_items[self.edit_key] = set(self.items_on())
        self.run_sides[self.edit_key] = [s for s in ("B", "T", "L", "R") if self.side_chips[s].on]

    def paint_more(self):
        L = self.lang
        self.bt_more.Content = (u"▾  " if self.more_open else u"▸  ") + T(L, "more") + u"   " + T(L, "more_h")
        self.more_body.Visibility = Visibility.Visible if self.more_open else Visibility.Collapsed

    # ------------------------------------------------------------------ step 3: types
    def build_types(self):
        L, rem = self.lang, self.rem
        page = StackPanel()
        W = 130
        box = StackPanel()
        self.cb_dim = combo(self.dim_types or [T(L, "none_type")], 320)
        self._select(self.cb_dim, self.dim_types, rem("aa_dim_type", AA.DEFAULTS["dim_type"]))
        box.Children.Add(hrow(label(T(L, "dim_type"), colour="text2", width=W), self.cb_dim))
        self.cb_tag = {}
        for kind, key in (("doors", "tag_door"), ("windows", "tag_window"), ("walls", "tag_wall"),
                          ("ceilings", "tag_ceiling"), ("floors", "tag_floor"), ("spots", "spot_type"),
                          ("skirting", "skirt_style"), ("skirt_note", "skirt_note")):
            names = self.tag_rows.get(kind) or []
            cb = combo(names or [T(L, "none_type")], 320)
            self._select(cb, names, rem("aa_tag_" + kind, u""))
            self.cb_tag[kind] = cb
            box.Children.Add(hrow(label(T(L, key), colour="text2", width=W), cb))
        self.tb_skirt = textbox(u"%s" % rem("aa_skirt_codes", AA.codes_text(AA.DEFAULTS["skirt_codes"])), 320)
        self.tb_skirt.ToolTip = T(L, "skirt_text_h")
        box.Children.Add(hrow(label(T(L, "skirt_text"), colour="text2", width=W), self.tb_skirt))
        self.cb_leader = combo([T(L, "l_auto"), T(L, "l_always"), T(L, "l_never")], 140)
        self.cb_leader.SelectedIndex = {"auto": 0, "always": 1, "never": 2}.get(rem("aa_leader", "auto"), 0)
        box.Children.Add(hrow(label(T(L, "leader"), colour="text2", width=W), self.cb_leader))
        page.Children.Add(card(box))
        dist = StackPanel()
        dist.Children.Add(label(T(L, "dist") + u"  ·  " + T(L, "dist_h"), colour="text2"))
        self.tb_row1 = textbox(u"%s" % rem("aa_row1", 5), 60)
        self.tb_gap = textbox(u"%s" % rem("aa_gap", 5), 60)
        self.tb_room = textbox(u"%s" % rem("aa_room_off", 600), 60)
        for key, tb in (("d_row1", self.tb_row1), ("d_gap", self.tb_gap), ("d_room", self.tb_room)):
            tb.TextChanged += self.any_changed
            dist.Children.Add(hrow(label(T(L, key), width=260), tb))
        page.Children.Add(card(dist))
        return page

    def _select(self, cb, names, wanted):
        if wanted and names and wanted in names:
            cb.SelectedIndex = names.index(wanted)

    # ------------------------------------------------------------------ step 4: check
    def build_check(self):
        page = StackPanel()
        self.check_box = StackPanel()
        page.Children.Add(card(self.check_box))
        return page

    def fill_check(self):
        L = self.lang
        self.check_box.Children.Clear()
        self.check_box.Children.Add(label(T(L, "check_h"), colour="text2", wrap=True))
        for vid in self.view_ids():
            vw = self.doc.GetElement(AD.eid(vid))
            if vw is not None:
                self.check_box.Children.Add(label(u"•  " + T(L, "check_view", vw.Name, vw.Scale) + u"   →  " +
                                                  self.preset_label(self.key_of(vid)), wrap=True))
        for line in self.summary_lines():
            self.check_box.Children.Add(label(line, colour="text2", wrap=True))

    # ------------------------------------------------------------------ summary panel
    def items_on(self):
        out = []
        for key, ch in self.item_chips.items():
            if ch.on:
                out.append(key)
        return out

    def item_names(self, on):
        L = self.lang
        names = []
        for key, txt in (("outer", "i_outer"), ("grids", "i_grids"), ("rooms", "i_rooms"), ("open", "i_open"),
                         ("doors", "i_doors"), ("steps", "i_steps"), ("ceil_edges", "i_ceiledge"),
                         ("lights", "i_lights")):
            if key in on:
                names.append(T(L, txt))
        tags = []
        for key in ("t_doors", "t_windows", "t_walls", "t_ceilings", "t_floors", "t_spots", "t_skirting", "t_legend"):
            if key in on:
                tags.append(T(L, key))
        return names, tags

    def summary_lines(self):
        L = self.lang
        ids = self.view_ids()
        n = len(ids)
        if self.where == "sheet":
            lines = [T(L, "sum_views_sh", n, len(self.sheet_on))]
        else:
            lines = [T(L, "sum_views", n)]
        counts = {}
        for vid in ids:
            k = self.key_of(vid)
            counts[k] = counts.get(k, 0) + 1
        secs = 0.0
        for k in self.used_keys():
            d_names, t_names = self.item_names(self.items_of(k))
            c = counts.get(k, 0)
            lines.append(T(L, "sum_type", self.preset_label(k), c,
                           u", ".join(d_names + t_names) if (d_names or t_names) else T(L, "sum_none")))
            secs += c * SEC_PER_VIEW + (c * 8 * SEC_PER_TAG if t_names else 0)
        if self.cx_spaces.IsChecked:
            secs += n * SEC_SPACES
        lines.append(T(L, "sum_time", int(round(secs))))
        lines.append(T(L, "sum_undo"))
        return lines

    def select_edit(self, key):
        """Show `key`'s items on step 2 (used to point at the plan type that needs a fix)."""
        if key in getattr(self, "edit_keys", []):
            self.edit_key = key
            self.refresh_items()

    def refresh_summary(self):
        if not self.ready:
            return
        self.sum_box.Children.Clear()
        for k, line in enumerate(self.summary_lines()):
            self.sum_box.Children.Add(label(line, bold=(k == 0), wrap=True, colour=None if k == 0 else "text2"))

    # ------------------------------------------------------------------ steps
    def show_step(self, k):
        L = self.lang
        self.step = k
        for i, pg in enumerate(self.pages):
            pg.Visibility = Visibility.Visible if i == k else Visibility.Collapsed
        names = ["s1", "s2", "s3", "s4"]
        for i, sb in enumerate(self.step_btns):
            sb.Content = (u"✓ " if i in self.done_steps and i != k else u"") + T(L, names[i])
            sb.Background = C["accent_bg"] if i == k else C["white"]
            sb.Foreground = C["accent"] if i == k else Brushes.Black
            sb.BorderBrush = C["accent"] if i == k else C["border"]
        self.bt_back.IsEnabled = k > 0
        self.bt_next.Content = T(L, "create") if k == 3 else T(L, "next")
        if k == 3:
            self.fill_check()
        self.refresh_summary()
        self.status(u"")

    def check_step(self, k):
        """One plain message naming what to fix, or None (UI guide D1)."""
        L = self.lang
        if k == 0:
            if self.where == "this" and not self.active_is_plan:
                return T(L, "not_plan")
            if self.where == "sheet" and not self.sheet_on:
                return T(L, "v_sheets")
            if not self.view_ids():
                return T(L, "v_views")
        if k == 1:
            # every plan type of the run needs items (and sides for its outer chains)
            for key in self.used_keys():
                on = self.items_of(key)
                if not on:
                    self.select_edit(key)
                    return T(L, "v_items_p", self.preset_label(key))
                if "outer" in on and not self.run_sides.get(key):
                    self.select_edit(key)
                    return T(L, "v_sides_p", self.preset_label(key))
        if k == 2:
            for tb in (self.tb_row1, self.tb_gap, self.tb_room):
                try:
                    if float(tb.Text.strip().replace(u",", u".")) < 0:
                        return T(L, "v_num")
                except Exception:
                    return T(L, "v_num")
        return None

    def status(self, text, error=False):
        self.lb_status.Text = text
        self.lb_status.Foreground = C["red"] if error else C["text2"]

    # ------------------------------------------------------------------ handlers
    @safe
    def chip_clicked(self, chip):
        if chip.key in ("w_this", "w_sheet"):
            self.where = "this" if chip.key == "w_this" else "sheet"
            self.ch_this.on = self.where == "this"
            self.ch_sheet.on = self.where == "sheet"
            self.ch_this.paint()
            self.ch_sheet.paint()
            self.fill_views()
            self.refresh_items()
        else:
            chip.on = not chip.on
            chip.paint()
            self.store_chips()
        self.refresh_summary()

    @safe
    def sheets_selected(self, sender, args):
        """Selection in the sheet list changed (click, Ctrl / Shift+click, Ctrl+A)."""
        if not self.ready:
            return
        for sid, row in self.sheet_rows.items():
            if row.IsSelected:
                self.sheet_on.add(sid)
            else:
                self.sheet_on.discard(sid)
        self.fill_views()
        self.refresh_items()
        self.refresh_summary()

    def set_sheets(self, ids, add=True):
        """Tick (add) or replace the ticked sheets in one go, then rebuild the views once."""
        if add:
            self.sheet_on.update(ids)
        else:
            self.sheet_on = set(ids)
        self.apply_filter()
        self.fill_views()
        self.refresh_items()
        self.refresh_summary()
        self.status(T(self.lang, "n_ticked", len(self.sheet_on)))

    @safe
    def tick_shown_click(self, sender, args):
        self.set_sheets(list(self.sheet_rows.keys()))

    @safe
    def untick_click(self, sender, args):
        self.set_sheets([], add=False)

    @safe
    def set_changed(self, sender, args):
        if not self.ready:
            return
        i = self.cb_set.SelectedIndex - 1               # row 0 = "(choose a set)"
        if 0 <= i < len(self.sheet_sets):
            self.set_sheets(self.sheet_sets[i][1])

    @safe
    def tick_type_click(self, sender, args):
        """Tick every sheet holding a plan view of the chosen plan type (found from the view names)."""
        i = self.cb_with.SelectedIndex
        if not (0 <= i < len(self.preset_keys) - 1):
            return
        key = self.preset_keys[i]
        ids = set(AD.iv(s.Id) for s in self.sheets)
        by_sheet, seen = {}, {}
        for vp in DB.FilteredElementCollector(self.doc).OfClass(DB.Viewport):
            sid = AD.iv(vp.SheetId)
            if sid not in ids:
                continue
            vid = AD.iv(vp.ViewId)
            if vid not in seen:
                vw = self.doc.GetElement(vp.ViewId)
                seen[vid] = self.match_preset(vw) if AD.is_plan(vw) else None
            by_sheet.setdefault(sid, []).append(vid)
        found = [sid for sid, vids in by_sheet.items() if [v for v in vids if seen[v] == key]]
        # on sheets newly ticked this way only the chosen plan type's views start ticked
        for sid in found:
            if sid in self.sheet_on:
                continue
            for vid in by_sheet[sid]:
                if seen[vid] is not None and vid not in self.view_on:
                    self.view_on[vid] = seen[vid] == key
        self.set_sheets(sorted(found))

    @safe
    def filter_changed(self, sender, args):
        self.sheet_filter = self.tb_filter.Text or u""
        self.apply_filter()

    @safe
    def view_ticked(self, sender, args):
        if not self.ready:
            return
        self.view_on[int(sender.Tag)] = bool(sender.IsChecked)
        self.refresh_items()
        self.refresh_summary()

    @safe
    def view_preset_changed(self, sender, args):
        if not self.ready:
            return
        i = sender.SelectedIndex
        if not (0 <= i < len(self.preset_keys)):
            return
        vid = int(sender.Tag)
        self.view_preset[vid] = self.preset_keys[i]
        self.view_on[vid] = True                 # choosing a plan type means: annotate this view
        cbx = self.view_ticks.get(vid)
        if cbx is not None and not cbx.IsChecked:
            was = self.ready
            self.ready = False
            try:
                cbx.IsChecked = True
            finally:
                self.ready = was
        self.edit_key = self.preset_keys[i]
        self.refresh_items()
        self.refresh_summary()

    @safe
    def preset_changed(self, sender, args):
        """This view: its plan type changed."""
        if self.ready:
            self.this_key = self.preset_key()
            self.edit_key = self.this_key
            self.refresh_items()
            self.refresh_summary()

    @safe
    def edit_changed(self, sender, args):
        if not self.ready:
            return
        i = self.cb_edit.SelectedIndex
        if 0 <= i < len(self.edit_keys):
            self.edit_key = self.edit_keys[i]
            self.load_chips()
            self.refresh_summary()

    def presets_refilled(self):
        """After a save / delete: plan type lists, the views' lists and the items again."""
        was = self.ready
        self.ready = False
        try:
            self.fill_presets(self.this_key)
        finally:
            self.ready = was
        self.fill_views()
        self.refresh_items()
        self.refresh_summary()

    @safe
    def preset_save_click(self, sender, args):
        from pyrevit import forms
        L = self.lang
        items = self.items_on()
        if not items:
            self.status(T(L, "v_items"), True)
            return
        up = self.user_preset()
        name = forms.ask_for_string(default=up["name"] if up is not None else u"", prompt=T(L, "mp_name"),
                                    title=T(L, "title"))
        name = (name or u"").strip()
        if not name:
            return
        for txt in ("p_tx", "p_tran", "p_latsan", "p_tuongsan", "p_any"):
            if AA.plain(name) in (AA.plain(T("en", txt)), AA.plain(T("vi", txt))):
                self.status(T(L, "mp_builtin", name), True)
                return
        old = None
        for p in self.user_presets:
            if p["name"] == name:
                old = p
        if old is not None and (up is None or up["name"] != name):
            if not forms.alert(T(L, "mp_over", name), title=T(L, "title"), yes=True, no=True):
                return
        dflt = u"; ".join(old["words"]) if old is not None else name
        words = forms.ask_for_string(default=dflt, prompt=T(L, "mp_words"), title=T(L, "title"))
        if words is None:
            return
        rec = {"name": name,
               "words": [w.strip() for w in words.split(u";") if w.strip()],
               "items": sorted(items),
               "sides": [s for s in ("B", "T", "L", "R") if self.side_chips[s].on]}
        if old is not None:
            self.user_presets[self.user_presets.index(old)] = rec
        else:
            self.user_presets.append(rec)
        self.presets_dirty = True
        # the views of the plan type being edited now use the saved preset
        new_key, was_key = USER_PREFIX + name, self.edit_key
        self.run_items[new_key] = set(items)
        self.run_sides[new_key] = list(rec["sides"])
        for vid in list(self.view_preset.keys()):
            if self.view_preset[vid] == was_key:
                self.view_preset[vid] = new_key
        if self.this_key == was_key:
            self.this_key = new_key
        self.edit_key = new_key
        self.presets_refilled()
        self.status(T(L, "mp_saved", name))

    @safe
    def preset_delete_click(self, sender, args):
        from pyrevit import forms
        L = self.lang
        up = self.user_preset()
        if up is None:
            self.status(T(L, "mp_not_mine"), True)
            return
        if not forms.alert(T(L, "mp_del_q", up["name"]), title=T(L, "title"), yes=True, no=True):
            return
        key = USER_PREFIX + up["name"]
        self.user_presets.remove(up)
        self.presets_dirty = True
        self.run_items.pop(key, None)
        self.run_sides.pop(key, None)
        for vid in list(self.view_preset.keys()):
            if self.view_preset[vid] == key:
                self.view_preset[vid] = ""
        if self.this_key == key:
            self.this_key = ""
        self.edit_key = ""
        self.presets_refilled()
        self.status(T(L, "mp_deleted", up["name"]))

    @safe
    def any_changed(self, sender, args):
        self.refresh_summary()

    @safe
    def more_click(self, sender, args):
        self.more_open = not self.more_open
        self.paint_more()

    @safe
    def step_click(self, sender, args):
        k = int(sender.Tag)
        if k == self.step:
            return
        if k > self.step:
            for i in range(self.step, k):
                msg = self.check_step(i)
                if msg:
                    self.status(msg, True)
                    return
                self.done_steps.add(i)
        self.show_step(k)

    @safe
    def back_click(self, sender, args):
        if self.step > 0:
            self.show_step(self.step - 1)

    @safe
    def next_click(self, sender, args):
        msg = self.check_step(self.step)
        if msg:
            self.status(msg, True)
            return
        self.done_steps.add(self.step)
        if self.step < 3:
            self.show_step(self.step + 1)
            return
        # Create re-checks every step (UI guide D1)
        for i in range(3):
            msg = self.check_step(i)
            if msg:
                self.show_step(i)
                self.status(msg, True)
                return
        self.make_job()
        self.choice = "create"
        self.Close()

    @safe
    def cancel_click(self, sender, args):
        self.choice = None
        self.Close()

    @safe
    def lang_changed(self, sender, args):
        if not self.ready:
            return
        self.lang = "vi" if self.cb_lang.SelectedIndex == 1 else "en"
        try:
            self.remember["lang"] = self.lang
        except Exception:
            pass
        # rebuild in the new language; sheets, views, plan types and items live on the window
        step, done = self.step, set(self.done_steps)
        state = self.current_state()
        orig = self.rem

        def rem2(key, default):
            if key in state:
                return state[key]
            return orig(key, default)
        self.rem = rem2
        self.ready = False
        self.Title = T(self.lang, "title")
        try:
            self.build()
        finally:
            self.rem = orig
        self.done_steps = done
        self.ready = True
        self.show_step(step)

    # ------------------------------------------------------------------ result
    def conv(self, on, sides):
        """Item keys of the window -> run_views settings."""
        dims = []
        for key, mode in (("outer", "exterior"), ("rooms", "interior"), ("open", "wall_openings"),
                          ("doors", "free_doors"), ("ceil_edges", "ceiling_edges"), ("lights", "lights")):
            if key in on:
                dims.append(mode)
        tags = []
        for key, kind in (("t_doors", "doors"), ("t_windows", "windows"), ("t_walls", "walls"),
                          ("t_ceilings", "ceilings"), ("t_floors", "floors"), ("t_spots", "spots"),
                          ("t_skirting", "skirting"), ("t_legend", "legend")):
            if key in on:
                tags.append(kind)
        return {"dims": dims, "tags": tags, "grids": "grids" in on, "steps": "steps" in on,
                "sides": [s for s in ("B", "T", "L", "R") if s in (sides or [])]}

    def make_inputs(self):
        def num(tb, dflt):
            try:
                return float(tb.Text.strip().replace(u",", u"."))
            except Exception:
                return dflt

        def pick(cb, names):
            i = cb.SelectedIndex
            return names[i] if names and 0 <= i < len(names) else u""
        key0 = (self.used_keys() or [self.edit_key])[0]
        out = self.conv(self.items_of(key0), self.run_sides.get(key0))
        out.update({
            # the ticks decide: the plan type only pre-ticks the list (a view ticked by hand runs too)
            "preset": "",
            "include_links": bool(self.cx_links.IsChecked),
            "spaces": bool(self.cx_spaces.IsChecked),
            "skip_tagged": bool(self.cx_skip.IsChecked),
            "wall_tag_on": "room",
            "dim_type": pick(self.cb_dim, self.dim_types) or AA.DEFAULTS["dim_type"],
            "door_tag_type": pick(self.cb_tag["doors"], self.tag_rows.get("doors")),
            "window_tag_type": pick(self.cb_tag["windows"], self.tag_rows.get("windows")),
            "wall_tag_type": pick(self.cb_tag["walls"], self.tag_rows.get("walls")),
            "ceiling_tag_type": pick(self.cb_tag["ceilings"], self.tag_rows.get("ceilings")),
            "floor_tag_type": pick(self.cb_tag["floors"], self.tag_rows.get("floors")),
            "spot_type": pick(self.cb_tag["spots"], self.tag_rows.get("spots")),
            "skirt_style": pick(self.cb_tag["skirting"], self.tag_rows.get("skirting")) or AA.SKIRT_STYLE,
            "skirt_note_type": pick(self.cb_tag["skirt_note"], self.tag_rows.get("skirt_note")) or AA.SKIRT_NOTE_TYPE,
            "skirt_codes": AA.parse_codes(self.tb_skirt.Text),
            "leader": ("auto", "always", "never")[max(0, self.cb_leader.SelectedIndex)],
            "offset_mm": num(self.tb_row1, 5.0),
            "row_gap_mm": num(self.tb_gap, 5.0),
            "room_off_mm": num(self.tb_room, 600.0),
            "lang": self.lang,
        })
        return out

    def make_job(self):
        per_view = {}
        if self.where == "sheet":
            for vid in self.view_ids():
                k = self.key_of(vid)
                d = self.conv(self.items_of(k), self.run_sides.get(k))
                d["label"] = self.preset_label(k)
                per_view[vid] = d
        self.job = {"view_ids": self.view_ids(), "inputs": self.make_inputs(), "per_view": per_view}
        self.remember = self.current_state()

    def current_state(self):
        """Config key -> value of every choice in the window (kept by the button; also used to
        rebuild the window in the other language)."""
        inp = self.make_inputs()
        st = {
            "lang": self.lang, "aa_where": self.where, "aa_preset": self.this_key,
            "aa_sides": list(self.run_sides.get(self.edit_key) or []),
            "aa_sheet_ids": sorted(self.sheet_on), "aa_sheets_doc": self.doc_key,
            "aa_links": inp["include_links"], "aa_spaces": inp["spaces"],
            "aa_skip": inp["skip_tagged"], "aa_wall_on": inp["wall_tag_on"], "aa_dim_type": inp["dim_type"],
            "aa_tag_doors": inp["door_tag_type"], "aa_tag_windows": inp["window_tag_type"],
            "aa_tag_walls": inp["wall_tag_type"], "aa_tag_ceilings": inp["ceiling_tag_type"],
            "aa_tag_floors": inp["floor_tag_type"], "aa_tag_spots": inp["spot_type"],
            "aa_tag_skirting": inp["skirt_style"], "aa_tag_skirt_note": inp["skirt_note_type"],
            "aa_skirt_codes": AA.codes_text(inp["skirt_codes"]),
            "aa_leader": inp["leader"], "aa_row1": inp["offset_mm"],
            "aa_gap": inp["row_gap_mm"], "aa_room_off": inp["room_off_mm"],
        }
        if "" in self.run_items:               # Any plan: its ticks are remembered for next time
            st["aa_items"] = sorted(self.run_items[""])
        return st
