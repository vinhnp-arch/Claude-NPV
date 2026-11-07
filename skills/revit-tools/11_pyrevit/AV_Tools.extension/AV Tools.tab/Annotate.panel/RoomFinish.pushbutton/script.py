# -*- coding: utf-8 -*-
"""Hoàn thiện phòng (v1.5): three steps.
  1. Room standards: room types (WC, Bedroom…) and their finishes: floor, ceiling, skirting,
     wall finish.
  2. Rooms per view: which room type each room is, in this view and in other views (any level);
     an Auto button fills it from the room at the same spot in another view, the room name, or
     the last run.
  3. Labels and create: one TransactionGroup for all views = one Ctrl+Z.
English / Tiếng Việt (switch at the top of the window)."""
import json
import time

import System
from pyrevit import revit, DB, forms, script
from System.Windows import Thickness, GridLength, GridUnitType, TextTrimming, HorizontalAlignment, Point, FontWeights
from System.Windows.Controls import (CheckBox, ComboBox, Grid, ColumnDefinition, TextBlock, TextBox, Canvas,
                                     RadioButton, ListBoxItem, StackPanel, Orientation, Border)
from System.Windows.Media import Brushes, BrushConverter, PointCollection
from System.Windows.Shapes import Polygon

import av_room_finish as core

TITLE = u"Hoàn thiện phòng"
LANGS = [("en", u"English"), ("vi", u"Tiếng Việt")]
VIS = System.Windows.Visibility

TXT = {
    "en": {
        "info": u"Hoàn thiện phòng: reference view '%s' (level %s)",
        "t_std": u"1  Room standards", "t_assign": u"2  Rooms per view", "t_label": u"3  Create",
        "hint_std": u"Make the room types of the project and their finishes. Kept for all your projects; Export / Import to share them.",
        "hint_assign": u"Tick the views to do on the left, click a view's name to see it. Give each room its room type (Auto fills it in; change any row by hand).",
        "hint_label": u"Check what will be made (optional dotted skirting line), then Create. One Ctrl+Z undoes everything. Labels: use the separate label tool.",
        "b_back": u"◀ Back", "b_next": u"Next ▶", "b_create": u"Create", "b_cancel": u"Cancel",
        "l_footer": u"Nothing is changed until you press Create.",
        # stage 1
        "l_prefix": u"Finish floor types start with", "b_prefix": u"Search again",
        "b_add": u"+ New", "b_dup": u"Duplicate", "b_del": u"Remove", "b_fromrooms": u"From room names",
        "b_import": u"Import…", "b_export": u"Export…",
        "fromrooms_tip": u"Adds one room type per room name of the reference view that has no room type yet (WC 1 and WC-2 = one 'WC'), with the finishes the tool remembers for that name.",
        "l_sname": u"Room type", "l_swords": u"Also matches (auto)",
        "swords_tip": u"Other room names that mean this room type, separated by commas, e.g. 'vệ sinh, toilet, wc chung'. Accents, signs, spaces and numbers are ignored. A room name that contains one of them also matches ('wc chung' contains 'wc').",
        "f_on": u"Floor finish", "l_fval": u"Offset (mm)",
        "c_on": u"Ceiling", "l_cval": u"Height (mm)",
        "k_on": u"Skirting", "l_kh": u"Height (mm)", "l_koff": u"Offset",
        "w_on": u"Wall finish", "l_wh": u"Height (mm)", "l_woff": u"Offset",
        "w_ceil": u"Up to the ceiling (ceiling height of this room type)",
        "off_tip": u"From the room edge (wall finish face): 0 = on it, + = into the room, − = into the wall.",
        "s_help": u"Floor and ceiling are built only where the room has none yet (an existing one is never changed). Skirting and wall finish are thin walls of the chosen type along the room's walls and columns; door openings stay free; they don't change the rooms and never join your walls.",
        "pick": u"(choose)",
        "new_std": u"New room type",
        "warn_missing": u"Not in this model: %s",
        "warn_dup": u"Another room type has this name.",
        "std_flags": u"%s   [%s]",
        "del_confirm": u"Remove the room type '%s'? Rooms given this type lose it.",
        "imported": u"%d room type(s) imported.",
        "fromrooms_done": u"%d room type(s) added.",
        "fromrooms_none": u"Every room name of the reference view already has a room type.",
        # stage 2
        "l_views": u"Views (tick = do it)", "b_vall": u"Tick shown", "b_vnone": u"Untick all",
        "l_vcount": u"%d view(s) ticked", "vfilt_tip": u"Filter by level or view name",
        "v_info": u"%s   (level %s, %s)", "mode_floor": u"floor plan", "mode_ceiling": u"ceiling plan",
        "b_auto": u"⚡ Auto", "auto_tip": u"Fills the room type of the rooms without one: 1. the room at the same spot in another view (any level: typical floors), 2. the room name or one of the 'Also matches' words, 3. what this name got last time.",
        "b_clear_types": u"Clear types", "clear_tip": u"Removes the room type of the ticked rooms shown (all shown when none is ticked).",
        "l_set": u"Room type for ticked:", "b_set": u"Set",
        "set_tip": u"Gives this room type to the ticked rooms shown (all shown when none is ticked).",
        "l_filter": u"Filter", "show_items": [u"All", u"Ticked", u"No type", u"With type", u"Spaces"],
        "l_shown": u"%d / %d shown",
        "b_all": u"Tick all", "b_none": u"Untick", "b_sel": u"Selected in model",
        "draw": u"✏ Split line", "b_undo": u"Undo line", "b_clear": u"Clear lines", "l_lines": u"%d split line(s)",
        "lines_tip": u"Split a space: turn on ✏ and drag across it, past its walls (Shift = straight). Right-click a line to remove it. Only used by the tool, nothing is added to the model; remembered for this view.",
        "h_room": u"Room", "h_rule": u"Name", "h_status": u"Now", "h_type": u"Room type", "h_how": u"",
        "rule_tip": u"Name used to find the room type (auto: the room name without its number; spaces: stair, lift lobby or a linked room). Type another one if you like: only the tool keeps it, your Revit rooms are not renamed.",
        "no_type": u"—",
        "how_position": u"auto: same spot", "how_name": u"auto: name", "how_memory": u"auto: last time", "how_saved": u"last run",
        "st_none": u"no %s", "st_has": u"%s", "st_lab": u"%s ✓",
        "kind_floor": u"floor", "kind_ceiling": u"ceiling",
        "space_name": u"space",
        "lg_none": u"no type", "lg_shaft": u"shaft, left out",
        "map_tip": u"Colour = room type. Click a shape to find its row, double-click to tick it.",
        "auto_done": u"Auto: %d room(s) got a type (%d same spot, %d name, %d last time); %d without.",
        "status2": u"%s: %d room(s), %d with a room type, %d ticked.",
        "no_sel": u"No room (or finish) of this view is selected in the model.",
        "loading": u"Searching '%s'…",
        "v_err": u"could not be searched: %s",
        # stage 3
        "lab_on": u"Label the finishes (floor plans: floors, ceiling plans: ceilings)",
        "l_tag_floor": u"Label type, floors", "l_tag_ceiling": u"Label type, ceilings",
        "l_tag_wall": u"Label type, walls", "wall_none": u"— no wall labels —",
        "lab_wallfin": u"wall finish", "lab_skirt": u"skirting",
        "l_leader": u"Leader",
        "leader_items": [u"Only when the label doesn't fit in the room", u"Always", u"Never"],
        "l_toff": u"Below the room point (paper mm)",
        "l_place": u"Each label goes on a free spot in its room, as close as possible to that point: never on another label, room tag, text or dimension, and avoiding doors and furniture. Small rooms are done first.",
        "lab_exist": u"Also label existing finishes of rooms without a room type",
        "line_on": u"Dotted skirting line in floor plans",
        "l_summary": u"What will be done",
        "sum_view": u"%s  (%s): %d room(s) with a type: %d %s to build, %d skirting, %d wall finish",
        "sum_other": u"  (+ %s where missing, checked while it runs)",
        "sum_unloaded": u"%s  (%s): not opened; room types by Auto while it runs (same spot, then name)",
        "need_std": u"Make at least one room type first (step 1).",
        "need_views": u"Tick at least one view (step 2).",
        "need_any": u"No room has a room type yet (step 2).",
        "bad_toff": u"'Below the room point' must be a number in mm, e.g. 7.",
        "bad_std": u"Check these room types (step 1): a ticked finish needs a type and a number:\n\n%s",
        "confirm": u"Create the finishes in %d view(s)?\n\nThe search of the reference view took %.1f s, so expect roughly %s. You can cancel on the progress bar: then nothing is changed.",
        "progress": u"Hoàn thiện phòng",
        "done": u"%d view(s) done: %d floor(s), %d ceiling(s), %d skirting, %d wall finish.",
        "errors": u"%d view(s) with nothing done or a problem: see the output window.",
        "cancelled": u"Cancelled: nothing was changed.",
        "nothing": u"Nothing was changed.\n\n%s",
        "undo": u"Ctrl+Z removes them all.",
        "bad_view": u"Open a floor plan or a ceiling plan first (the active view is '%s').",
        "no_window": u"The window couldn't open; nothing was changed.\n\n%s",
        "md_view": u"## %s", "md_notes": u"Notes",
        "min": u"%.0f min", "sec": u"%.0f s",
    },
    "vi": {
        "info": u"Hoàn thiện phòng: bản vẽ mẫu '%s' (tầng %s)",
        "t_std": u"1  Tiêu chuẩn phòng", "t_assign": u"2  Phòng trong từng bản vẽ", "t_label": u"3  Tạo",
        "hint_std": u"Tạo các loại phòng của dự án và hoàn thiện của chúng. Được nhớ cho mọi dự án; Xuất / Nhập để chia sẻ.",
        "hint_assign": u"Chọn các bản vẽ cần làm ở bên trái, bấm vào tên bản vẽ để xem. Gán loại phòng cho từng phòng (Tự động sẽ điền; có thể sửa tay từng dòng).",
        "hint_label": u"Kiểm tra những gì sẽ tạo (nét chấm len chân tường nếu cần), rồi bấm Tạo. Một lần Ctrl+Z hoàn tác tất cả. Ghi chú: dùng công cụ ghi chú riêng.",
        "b_back": u"◀ Quay lại", "b_next": u"Tiếp ▶", "b_create": u"Tạo", "b_cancel": u"Hủy",
        "l_footer": u"Chưa có thay đổi nào cho đến khi bấm Tạo.",
        "l_prefix": u"Kiểu sàn hoàn thiện bắt đầu bằng", "b_prefix": u"Tìm lại",
        "b_add": u"+ Mới", "b_dup": u"Nhân bản", "b_del": u"Bỏ", "b_fromrooms": u"Từ tên phòng",
        "b_import": u"Nhập…", "b_export": u"Xuất…",
        "fromrooms_tip": u"Thêm một loại phòng cho mỗi tên phòng của bản vẽ mẫu chưa có loại phòng (WC 1 và WC-2 = một 'WC'), với hoàn thiện công cụ đã nhớ cho tên đó.",
        "l_sname": u"Loại phòng", "l_swords": u"Cũng khớp với (tự động)",
        "swords_tip": u"Các tên phòng khác cùng nghĩa, cách nhau bằng dấu phẩy, ví dụ 'vệ sinh, toilet, wc chung'. Bỏ qua dấu, ký hiệu, khoảng trắng và số. Tên phòng có chứa một từ trong đó cũng khớp ('wc chung' chứa 'wc').",
        "f_on": u"Sàn hoàn thiện", "l_fval": u"Cao độ (mm)",
        "c_on": u"Trần", "l_cval": u"Cao độ trần (mm)",
        "k_on": u"Len chân tường", "l_kh": u"Cao (mm)", "l_koff": u"Cách mép",
        "w_on": u"Hoàn thiện tường", "l_wh": u"Cao (mm)", "l_woff": u"Cách mép",
        "w_ceil": u"Lên đến trần (cao độ trần của loại phòng này)",
        "off_tip": u"Tính từ mép phòng (mặt hoàn thiện tường): 0 = tại đó, + = vào trong phòng, − = vào trong tường.",
        "s_help": u"Sàn và trần chỉ được tạo ở phòng chưa có (cái đã có không bao giờ bị sửa). Len chân tường và hoàn thiện tường là tường mỏng theo kiểu đã chọn chạy dọc tường và cột của phòng; chừa ô cửa đi; không làm thay đổi phòng và không nối với tường của bạn.",
        "pick": u"(chọn)",
        "new_std": u"Loại phòng mới",
        "warn_missing": u"Không có trong mô hình này: %s",
        "warn_dup": u"Đã có loại phòng khác cùng tên.",
        "std_flags": u"%s   [%s]",
        "del_confirm": u"Bỏ loại phòng '%s'? Các phòng đã gán loại này sẽ mất loại.",
        "imported": u"Đã nhập %d loại phòng.",
        "fromrooms_done": u"Đã thêm %d loại phòng.",
        "fromrooms_none": u"Mọi tên phòng trong bản vẽ mẫu đều đã có loại phòng.",
        "l_views": u"Bản vẽ (đánh dấu = làm)", "b_vall": u"Chọn đang hiện", "b_vnone": u"Bỏ chọn hết",
        "l_vcount": u"Đã chọn %d bản vẽ", "vfilt_tip": u"Lọc theo tầng hoặc tên bản vẽ",
        "v_info": u"%s   (tầng %s, %s)", "mode_floor": u"mặt bằng sàn", "mode_ceiling": u"mặt bằng trần",
        "b_auto": u"⚡ Tự động", "auto_tip": u"Điền loại phòng cho các phòng chưa có: 1. phòng cùng vị trí trong bản vẽ khác (mọi tầng: tầng điển hình), 2. tên phòng hoặc một từ trong 'Cũng khớp với', 3. lựa chọn lần trước cho tên này.",
        "b_clear_types": u"Xóa loại", "clear_tip": u"Xóa loại phòng của các phòng đang chọn trong số đang hiện (tất cả đang hiện nếu chưa chọn phòng nào).",
        "l_set": u"Loại cho phòng đã chọn:", "b_set": u"Gán",
        "set_tip": u"Gán loại phòng này cho các phòng đang chọn trong số đang hiện (tất cả đang hiện nếu chưa chọn phòng nào).",
        "l_filter": u"Lọc", "show_items": [u"Tất cả", u"Đang chọn", u"Chưa có loại", u"Đã có loại", u"Không gian"],
        "l_shown": u"đang hiện %d / %d",
        "b_all": u"Chọn hết", "b_none": u"Bỏ chọn", "b_sel": u"Đang chọn trong mô hình",
        "draw": u"✏ Đường chia", "b_undo": u"Bỏ đường vừa vẽ", "b_clear": u"Xóa đường chia", "l_lines": u"%d đường chia",
        "lines_tip": u"Chia một không gian: bật ✏ rồi kéo ngang qua nó, vượt qua tường (Shift = thẳng). Bấm chuột phải vào đường để xóa. Chỉ công cụ dùng, không thêm gì vào mô hình; được nhớ cho bản vẽ này.",
        "h_room": u"Phòng", "h_rule": u"Tên", "h_status": u"Hiện có", "h_type": u"Loại phòng", "h_how": u"",
        "rule_tip": u"Tên dùng để tìm loại phòng (tự động: tên phòng bỏ số; không gian: cầu thang, sảnh thang máy hoặc phòng trong link). Có thể gõ tên khác: chỉ công cụ ghi nhớ, phòng trong Revit không bị đổi tên.",
        "no_type": u"—",
        "how_position": u"tự động: cùng vị trí", "how_name": u"tự động: theo tên", "how_memory": u"tự động: lần trước", "how_saved": u"lần chạy trước",
        "st_none": u"chưa có %s", "st_has": u"%s", "st_lab": u"%s ✓",
        "kind_floor": u"sàn", "kind_ceiling": u"trần",
        "space_name": u"không gian",
        "lg_none": u"chưa có loại", "lg_shaft": u"hộp thang, bỏ qua",
        "map_tip": u"Màu = loại phòng. Bấm vào hình để tìm dòng, bấm đúp để chọn.",
        "auto_done": u"Tự động: %d phòng được gán loại (%d cùng vị trí, %d theo tên, %d lần trước); %d chưa có.",
        "status2": u"%s: %d phòng, %d đã có loại, %d đang chọn.",
        "no_sel": u"Không có phòng (hoặc hoàn thiện) nào của bản vẽ này đang được chọn.",
        "loading": u"Đang tìm trong '%s'…",
        "v_err": u"không tìm được: %s",
        "lab_on": u"Ghi chú hoàn thiện (mặt bằng sàn: sàn, mặt bằng trần: trần)",
        "l_tag_floor": u"Kiểu ghi chú sàn", "l_tag_ceiling": u"Kiểu ghi chú trần",
        "l_tag_wall": u"Kiểu ghi chú tường", "wall_none": u"— không ghi chú tường —",
        "lab_wallfin": u"hoàn thiện tường", "lab_skirt": u"len chân tường",
        "l_leader": u"Đường dẫn",
        "leader_items": [u"Chỉ khi ghi chú không vừa trong phòng", u"Luôn có", u"Không bao giờ"],
        "l_toff": u"Dưới điểm phòng (mm giấy)",
        "l_place": u"Mỗi ghi chú được đặt vào chỗ trống trong phòng, gần điểm đó nhất: không đè lên ghi chú khác, tag phòng, chữ hay kích thước, và tránh cửa, đồ nội thất. Phòng nhỏ được xếp trước.",
        "lab_exist": u"Ghi chú cả hoàn thiện đã có của phòng chưa gán loại",
        "line_on": u"Nét chấm len chân tường trên mặt bằng sàn",
        "l_summary": u"Những gì sẽ làm",
        "sum_view": u"%s  (%s): %d phòng có loại: tạo %d %s, %d len, %d hoàn thiện tường",
        "sum_other": u"  (+ %s nếu thiếu, kiểm tra trong lúc chạy)",
        "sum_unloaded": u"%s  (%s): chưa mở; loại phòng gán Tự động trong lúc chạy (cùng vị trí, rồi theo tên)",
        "need_std": u"Hãy tạo ít nhất một loại phòng trước (bước 1).",
        "need_views": u"Hãy chọn ít nhất một bản vẽ (bước 2).",
        "need_any": u"Chưa có phòng nào được gán loại (bước 2).",
        "bad_toff": u"'Dưới điểm phòng' phải là số mm, ví dụ 7.",
        "bad_std": u"Kiểm tra các loại phòng này (bước 1): hoàn thiện đã đánh dấu cần có kiểu và số:\n\n%s",
        "confirm": u"Tạo hoàn thiện cho %d bản vẽ?\n\nTìm trong bản vẽ mẫu mất %.1f giây, nên dự kiến khoảng %s. Có thể hủy trên thanh tiến trình: khi đó không có thay đổi nào.",
        "progress": u"Hoàn thiện phòng",
        "done": u"Đã xong %d bản vẽ: %d sàn, %d trần, %d len chân tường, %d hoàn thiện tường.",
        "errors": u"%d bản vẽ không làm gì hoặc có vấn đề: xem cửa sổ output.",
        "cancelled": u"Đã hủy: không có thay đổi nào.",
        "nothing": u"Không có thay đổi nào.\n\n%s",
        "undo": u"Ctrl+Z để xóa toàn bộ.",
        "bad_view": u"Hãy mở một mặt bằng sàn hoặc mặt bằng trần (bản vẽ đang mở là '%s').",
        "no_window": u"Không mở được cửa sổ; không có thay đổi nào.\n\n%s",
        "md_view": u"## %s", "md_notes": u"Ghi chú",
        "min": u"%.0f phút", "sec": u"%.0f giây",
    },
}

doc = revit.doc
uidoc = revit.uidoc
view = doc.ActiveView
config = script.get_config()          # remembers the choices between clicks
output = script.get_output()


def remembered(key, default):
    try:
        val = config.get_option(key, default)
        return default if val is None else val
    except Exception:
        return default


def remembered_json(key, default):
    try:
        return json.loads(remembered(key, u"") or u"") or default
    except Exception:
        return default


def set_json(key, val):
    # ensure_ascii=False: IronPython's json fails on Vietnamese text otherwise
    config.set_option(key, json.dumps(val, ensure_ascii=False))


def to_float(text):
    try:
        return float((u"%s" % (text or u"")).strip().replace(u",", u"."))
    except Exception:
        return None


def fmt_num(v):
    if v is None:
        return u""
    f = float(v)
    return str(int(f)) if f == int(f) else str(f)


def name_key(name):
    return core.nfc(name or u"").strip().lower()


def _model_key():
    import hashlib
    return hashlib.md5((doc.PathName or doc.Title).encode("utf-8")).hexdigest()[:12]


def load_prefix():
    return remembered("prefix_" + _model_key(), u"auto") or u"auto"


def save_prefix(val):
    config.set_option("prefix_" + _model_key(), val)


def load_split(v):
    try:
        data = json.loads(remembered("split_" + v.UniqueId, u"[]") or u"[]")
        return [tuple(float(x) for x in l) for l in data if len(l) == 4]
    except Exception:
        return []


def save_split(v, lines):
    try:
        config.set_option("split_" + v.UniqueId, json.dumps([list(l) for l in lines]))
        script.save_config()
    except Exception:
        pass


def fmt_time(sec):
    return T("min") % max(1.0, sec / 60.0) if sec >= 90 else T("sec") % max(1.0, sec)


LANG = remembered("lang", "en")
if LANG not in TXT:
    LANG = "en"


def T(key):
    return TXT[LANG][key]


_brushes = {}


def BRUSH(hexcode):
    if hexcode not in _brushes:
        _brushes[hexcode] = BrushConverter().ConvertFromString(hexcode)
    return _brushes[hexcode]


# one colour per room type (map + legend); pale = not ticked is not used here: colour = type
PALETTE = ("#8EC9E8", "#F4B183", "#A9D18E", "#FFD966", "#C9A0DC", "#F4A6A6", "#9DC3B5", "#BFBFBF",
           "#7FA7D9", "#E2C08D", "#B4D6A3", "#E8A3C9")
COLS = (28, 210, 140, 200, 170)         # room list columns (+ how); same as the header grid in ui.xaml
MAP_MIN_H, MAP_MAX_H = 200.0, 300.0


# ---------------------------------------------------------------------------
# room standards (kept per user, for every project) + memory
# ---------------------------------------------------------------------------
def load_standards():
    data = remembered_json("room_standards", [])
    out = []
    for s in data if isinstance(data, list) else []:
        if isinstance(s, dict) and s.get("name"):
            out.append(s)
    return out


def clean_std(s):
    """Only the known keys; empty items dropped."""
    out = {"name": core.nfc(s.get("name") or u"").strip(), "words": core.nfc(s.get("words") or u"")}
    for k in core.STD_ITEMS:
        it = s.get(k)
        if isinstance(it, dict) and it.get("type"):
            out[k] = dict(it)
    return out


class ViewState(object):
    """One view of step 2: its search, the room type of each room, ticks, typed names."""

    def __init__(self, info, element):
        self.info = info
        self.v = element
        self.scan = None
        self.error = None
        self.split = load_split(element) if element is not None else []
        self.assign = {}        # row key -> room type name
        self.how = {}           # row key -> 'position' | 'name' | 'memory' | 'saved' | None (by hand)
        self.rule = {}          # row key -> typed name for rules
        self.ticks = set()
        self.cb = None
        self.rb = None
        self.ui = None

    @property
    def mode(self):
        return self.scan["mode"] if self.scan else core.mode_of(self.v)

    def placed(self):
        """Room types as positions (survive a new search / other levels)."""
        out = []
        if not self.scan:
            return out
        for r in self.scan["rows"]:
            sn = self.assign.get(r["key"])
            if sn and r.get("polys"):
                out.append({"x": r["x"], "y": r["y"], "polys": r["polys"], "std": sn})
        return out


class Row(object):
    """One room line of step 2: tick, room, name for rules, current finish, room type."""

    def __init__(self, win, vs, r):
        self.win, self.vs, self.r = win, vs, r
        g = Grid()
        for w in COLS:
            cd = ColumnDefinition()
            cd.Width = GridLength(w)
            g.ColumnDefinitions.Add(cd)
        cd = ColumnDefinition()
        cd.Width = GridLength(1, GridUnitType.Star)
        g.ColumnDefinitions.Add(cd)
        self.cb = CheckBox()
        self.cb.IsChecked = r["key"] in vs.ticks
        self.cb.Click += self.tick_changed
        self.room = TextBlock()
        self.room.TextTrimming = TextTrimming.CharacterEllipsis
        if r.get("space"):
            self.room.FontWeight = FontWeights.Bold
        self.auto_text = core.auto_name(r, LANG)[0]
        self.rule = TextBox()
        self.rule.Width = 132
        self.rule.HorizontalAlignment = HorizontalAlignment.Left
        self.rule.Text = vs.rule.get(r["key"], self.auto_text)
        self.rule.TextChanged += self.rule_changed
        self.st = TextBlock()
        self.st.TextTrimming = TextTrimming.CharacterEllipsis
        self.type = ComboBox()
        self.type.Width = 162
        self.type.HorizontalAlignment = HorizontalAlignment.Left
        self.type.SelectionChanged += self.type_changed
        self.how = TextBlock()
        self.how.Foreground = Brushes.Gray
        self.how.FontSize = 11
        for c, i in ((self.cb, 0), (self.room, 1), (self.rule, 2), (self.st, 3), (self.type, 4), (self.how, 5)):
            Grid.SetColumn(c, i)
            g.Children.Add(c)
        g.Margin = Thickness(0, 1, 0, 1)
        self.ui = g
        self.fill_types()
        self.texts()

    def fill_types(self):
        win = self.win
        win.busy += 1
        try:
            self.type.ItemsSource = [T("no_type")] + win.std_names()
            sn = self.vs.assign.get(self.r["key"])
            names = win.std_names()
            self.type.SelectedIndex = names.index(sn) + 1 if sn in names else 0
        finally:
            win.busy -= 1

    def texts(self):
        r = self.r
        name = T("space_name") if r.get("space") else (r["name"] or u"-")
        self.room.Text = u"%s  %s  (%s m²)" % (r["number"] or u"-", name, r["area_m2"])
        self.room.ToolTip = self.room.Text
        kind = T("kind_" + self.vs.mode)
        if r["status"] == "none":
            self.st.Text = T("st_none") % kind
            self.st.Foreground = Brushes.Firebrick
        else:
            self.st.Text = (T("st_lab") if r["status"] == "labelled" else T("st_has")) % (r["finish_type"] or u"?")
            if r.get("finish_link"):                # the finish is in a linked model
                self.st.Text += u"  ↗ " + r["finish_link"]
            self.st.Foreground = Brushes.DimGray
        self.st.ToolTip = self.st.Text
        tip = T("rule_tip")
        if self.auto_text:
            tip += u"\n\nAuto: " + self.auto_text
        self.rule.ToolTip = tip
        how = self.vs.how.get(r["key"])
        self.how.Text = T("how_" + how) if how else u""
        self.fill_types()

    def std(self):
        return self.vs.assign.get(self.r["key"])

    def set_std(self, name, how=None):
        k = self.r["key"]
        if name:
            self.vs.assign[k] = name
        elif k in self.vs.assign:
            del self.vs.assign[k]
        self.vs.how[k] = how
        self.how.Text = T("how_" + how) if how else u""
        self.fill_types()

    def type_changed(self, sender, args):
        if self.win.busy:
            return
        i = self.type.SelectedIndex
        names = self.win.std_names()
        self.set_std(names[i - 1] if 0 < i <= len(names) else None, None)    # by hand
        self.win.refresh_map()
        self.win.update_status()

    def tick_changed(self, sender, args):
        if self.cb.IsChecked:
            self.vs.ticks.add(self.r["key"])
        else:
            self.vs.ticks.discard(self.r["key"])
        self.win.update_status()

    def rule_changed(self, sender, args):
        if self.win.busy:
            return
        self.vs.rule[self.r["key"]] = self.rule.Text

    def shown(self):
        return getattr(self, "match", True)

    def highlight(self, on):
        self.ui.Background = BRUSH("#FFF3B0") if on else Brushes.Transparent


class Wizard(forms.WPFWindow):
    def __init__(self, scan0, scan_sec):
        forms.WPFWindow.__init__(self, script.get_bundle_file("ui.xaml"))
        self.ready = False
        self.busy = 0
        self.done = None                    # jobs etc. when Create was pressed
        self.scan_sec = scan_sec
        wa = System.Windows.SystemParameters.WorkArea
        self.MaxHeight = max(520.0, wa.Height - 8)
        self.MaxWidth = max(900.0, wa.Width - 8)
        if self.Height > self.MaxHeight:
            self.Height = self.MaxHeight
        if self.Width > self.MaxWidth:
            self.Width = self.MaxWidth
        self.prefix_val = scan0.get("prefix") or u""
        self.prefix.Text = self.prefix_val
        self.names = remembered_json("rule_names_" + _model_key(), {})
        self.memory = remembered_json("std_by_room", {})
        # model lists
        self.load_types()
        self.wtypes = core.band_wall_types(doc)
        self.wnames = [core.nfc(core.type_name(t)) for t in self.wtypes]
        self.mdef = {"floor": core.model_defaults(doc, "floor"), "ceiling": core.model_defaults(doc, "ceiling")}
        # step 1
        self.stds = load_standards()
        self.std_items = []
        self.cur_std = None
        self._loading = False
        self.fill_std_list()
        # step 2: views (the reference view first)
        self.views = []
        self.vs = None
        self.rows = []
        self.shapes = []
        self._to = self._from = None
        self._drag = self._rubber = None
        self.map.PreviewMouseLeftButtonDown += self.map_down
        self.map.MouseMove += self.map_move
        self.map.PreviewMouseLeftButtonUp += self.map_up
        self.load_views(scan0)
        # step 3
        self.load_labels()
        self.lang.ItemsSource = [l[1] for l in LANGS]
        self.lang.SelectedIndex = [l[0] for l in LANGS].index(LANG)
        self.ready = True
        self.stages.SelectedIndex = 0 if not self.stds else 1
        self.apply_lang()
        self.show_view(self.views[0])

    # ======================================================================
    # step 1: room standards
    # ======================================================================
    def load_types(self):
        self.ftypes = [core.nfc(core.type_name(t)) for t in core.finish_types(doc, "floor", self.prefix_val)]
        self.ctypes = [core.nfc(core.type_name(t)) for t in core.finish_types(doc, "ceiling", self.prefix_val)]

    def std_names(self):
        return [s["name"] for s in self.stds]

    def std_label(self, s):
        flags = []
        for k, ch in (("floor", u"F"), ("ceiling", u"C"), ("skirt", u"S"), ("wall", u"W")):
            if s.get(k):
                flags.append(ch)
        return T("std_flags") % (s["name"], u" ".join(flags) or u"-")

    def fill_std_list(self, select=None):
        self._loading = True
        try:
            self.std_list.Items.Clear()
            self.std_items = []
            for s in self.stds:
                it = ListBoxItem()
                it.Content = self.std_label(s)
                self.std_list.Items.Add(it)
                self.std_items.append(it)
        finally:
            self._loading = False
        if self.stds:
            i = self.stds.index(select) if select in self.stds else 0
            self.std_list.SelectedIndex = i
        else:
            self.cur_std = None
            self.load_std(None)

    def std_selected(self, sender, args):
        if self._loading:
            return
        i = self.std_list.SelectedIndex
        self.cur_std = self.stds[i] if 0 <= i < len(self.stds) else None
        self.load_std(self.cur_std)

    def _combo(self, combo, names, labels, want):
        combo.ItemsSource = [T("pick")] + labels
        combo.SelectedIndex = names.index(want) + 1 if want in names else 0

    def load_std(self, s):
        self._loading = True
        try:
            self.std_edit.IsEnabled = s is not None
            s = s or {}
            self.s_name.Text = s.get("name") or u""
            self.s_words.Text = s.get("words") or u""
            f, c, k, w = s.get("floor") or {}, s.get("ceiling") or {}, s.get("skirt") or {}, s.get("wall") or {}
            self.f_on.IsChecked = bool(f)
            self._combo(self.f_type, self.ftypes, self.ftypes, f.get("type"))
            self.f_val.Text = fmt_num(f.get("offset_mm"))
            self.c_on.IsChecked = bool(c)
            self._combo(self.c_type, self.ctypes, self.ctypes, c.get("type"))
            self.c_val.Text = fmt_num(c.get("height_mm"))
            wl = [core.wall_type_label(t) for t in self.wtypes]
            self.k_on.IsChecked = bool(k)
            self._combo(self.k_type, self.wnames, wl, k.get("type"))
            self.k_h.Text = fmt_num(k.get("height_mm", core.BAND_DEFAULTS["height_mm"] if not k else None))
            self.k_off.Text = fmt_num(k.get("offset_mm", 0.0))
            self.w_on.IsChecked = bool(w)
            self._combo(self.w_type, self.wnames, wl, w.get("type"))
            self.w_h.Text = fmt_num(w.get("height_mm"))
            self.w_off.Text = fmt_num(w.get("offset_mm", 0.0))
            self.w_ceil.IsChecked = bool(w.get("to_ceiling", True))
            self.enable_items()
        finally:
            self._loading = False
        self.std_warn()

    def enable_items(self):
        for on, ctrls in ((self.f_on, (self.f_type, self.f_val)), (self.c_on, (self.c_type, self.c_val)),
                          (self.k_on, (self.k_type, self.k_h, self.k_off)),
                          (self.w_on, (self.w_type, self.w_h, self.w_off, self.w_ceil))):
            for c in ctrls:
                c.IsEnabled = bool(on.IsChecked)
        if self.w_on.IsChecked:
            self.w_h.IsEnabled = not (self.w_ceil.IsChecked and self.c_on.IsChecked)

    def _pick(self, combo, names):
        i = combo.SelectedIndex
        return names[i - 1] if 0 < i <= len(names) else None

    def std_type_changed(self, sender, args):
        """A floor / ceiling type chosen: empty value box = the value most used in the model."""
        if self._loading or self.cur_std is None:
            return
        if sender is self.f_type or getattr(sender, "Name", "") == "f_type":
            t = self._pick(self.f_type, self.ftypes)
            if t and not (self.f_val.Text or u"").strip():
                self.f_val.Text = fmt_num(self.mdef["floor"].get(t))
        else:
            t = self._pick(self.c_type, self.ctypes)
            if t and not (self.c_val.Text or u"").strip():
                self.c_val.Text = fmt_num(self.mdef["ceiling"].get(t))
        self.std_changed(sender, args)

    def std_changed(self, sender, args):
        """Editor -> the selected room type (kept even when incomplete; checked at Create)."""
        if self._loading or self.cur_std is None:
            return
        s = self.cur_std
        old = s.get("name")
        new = core.nfc(self.s_name.Text or u"").strip()
        if new and new != old and new not in self.std_names():
            s["name"] = new
            for vs in self.views:                     # rooms keep their (renamed) room type
                for k in list(vs.assign.keys()):
                    if vs.assign[k] == old:
                        vs.assign[k] = new
        s["words"] = self.s_words.Text or u""
        s.pop("floor", None)
        s.pop("ceiling", None)
        s.pop("skirt", None)
        s.pop("wall", None)
        if self.f_on.IsChecked:
            s["floor"] = {"type": self._pick(self.f_type, self.ftypes), "offset_mm": to_float(self.f_val.Text)}
        if self.c_on.IsChecked:
            s["ceiling"] = {"type": self._pick(self.c_type, self.ctypes), "height_mm": to_float(self.c_val.Text)}
        if self.k_on.IsChecked:
            s["skirt"] = {"type": self._pick(self.k_type, self.wnames), "height_mm": to_float(self.k_h.Text),
                          "base_mm": 0.0, "offset_mm": to_float(self.k_off.Text) or 0.0}
        if self.w_on.IsChecked:
            s["wall"] = {"type": self._pick(self.w_type, self.wnames), "height_mm": to_float(self.w_h.Text),
                         "to_ceiling": bool(self.w_ceil.IsChecked), "base_mm": 0.0,
                         "offset_mm": to_float(self.w_off.Text) or 0.0}
        i = self.stds.index(s)
        self.std_items[i].Content = self.std_label(s)
        self.enable_items()
        self.std_warn()

    def std_warn(self):
        s = self.cur_std
        msg = []
        if s is not None:
            if core.nfc(self.s_name.Text or u"").strip() != s.get("name"):
                msg.append(T("warn_dup"))
            miss = []
            for k, names in (("floor", self.ftypes), ("ceiling", self.ctypes), ("skirt", self.wnames), ("wall", self.wnames)):
                t = (s.get(k) or {}).get("type")
                if t and t not in names:
                    miss.append(t)
            if miss:
                msg.append(T("warn_missing") % u", ".join(miss))
        self.s_warn.Text = u"\n".join(msg)

    def _unique(self, name):
        names = self.std_names()
        if name not in names:
            return name
        i = 2
        while u"%s (%d)" % (name, i) in names:
            i += 1
        return u"%s (%d)" % (name, i)

    def std_add(self, sender, args):
        s = {"name": self._unique(T("new_std")), "words": u""}
        self.stds.append(s)
        self.fill_std_list(s)
        self.s_name.Focus()
        self.s_name.SelectAll()

    def std_dup(self, sender, args):
        if self.cur_std is None:
            return
        s = json.loads(json.dumps(self.cur_std))
        s["name"] = self._unique(self.cur_std["name"])
        self.stds.append(s)
        self.fill_std_list(s)

    def std_del(self, sender, args):
        s = self.cur_std
        if s is None or not forms.alert(T("del_confirm") % s["name"], title=TITLE, yes=True, no=True):
            return
        self.stds.remove(s)
        for vs in self.views:
            for k in [k for k, v in vs.assign.items() if v == s["name"]]:
                del vs.assign[k]
        self.fill_std_list()

    def std_from_rooms(self, sender, args):
        """One room type per name for rules of the reference view without one yet, with the
        finishes remembered by the earlier versions of the tool for that name."""
        vs = self.views[0]
        if not vs.scan:
            return
        have = set()
        for s in self.stds:
            for k in core.std_keys(s):
                have.add(k)
        old_floor = remembered_json("type_by_room_floor", {})
        old_ceil = remembered_json("type_by_room_ceiling", {})
        old_band = remembered_json("band_by_room", {})
        vals = remembered_json("last_vals_floor", {})
        cvals = remembered_json("last_vals_ceiling", {})
        added = []
        for r in vs.scan["rows"]:
            text = vs.rule.get(r["key"], core.auto_name(r, LANG)[0])
            k = core.rule_key(text)
            if not k or k in have:
                continue
            have.add(k)
            s = {"name": self._unique(core.rule_name(text)), "words": u""}
            ft = old_floor.get(k) or old_floor.get(name_key(r["name"]))
            if ft:
                s["floor"] = {"type": ft, "offset_mm": self.mdef["floor"].get(ft, vals.get(ft))}
            ct = old_ceil.get(k) or old_ceil.get(name_key(r["name"]))
            if ct:
                s["ceiling"] = {"type": ct, "height_mm": self.mdef["ceiling"].get(ct, cvals.get(ct))}
            if (old_band.get(k) or old_band.get(name_key(r["name"]))) and self.wnames:
                want = core.nfc(remembered("band_wall_type", u""))
                s["skirt"] = {"type": want if want in self.wnames else self.wnames[0],
                              "height_mm": to_float(remembered("band_height_mm", 100.0)) or 100.0,
                              "base_mm": 0.0, "offset_mm": to_float(remembered("band_offset_mm", 0.0)) or 0.0}
            self.stds.append(s)
            added.append(s)
        if not added:
            forms.alert(T("fromrooms_none"), title=TITLE)
            return
        self.fill_std_list(added[0])
        self.status.Text = T("fromrooms_done") % len(added)

    def std_import(self, sender, args):
        path = forms.pick_file(file_ext="json")
        if not path:
            return
        try:
            import io
            with io.open(path, "r", encoding="utf-8") as f:
                data = json.loads(f.read())
            n = 0
            for s in data if isinstance(data, list) else []:
                if isinstance(s, dict) and s.get("name"):
                    s = clean_std(s)
                    s["name"] = self._unique(s["name"])
                    self.stds.append(s)
                    n += 1
            self.fill_std_list()
            self.status.Text = T("imported") % n
        except Exception as e:
            forms.alert(u"%s" % e, title=TITLE)

    def std_export(self, sender, args):
        path = forms.save_file(file_ext="json", default_name="room standards")
        if not path:
            return
        try:
            import io
            with io.open(path, "w", encoding="utf-8") as f:
                f.write(json.dumps([clean_std(s) for s in self.stds], ensure_ascii=False, indent=1))
        except Exception as e:
            forms.alert(u"%s" % e, title=TITLE)

    def prefix_click(self, sender, args):
        val = (self.prefix.Text or u"").strip()
        self.prefix_val = val if val else core.auto_prefix(doc)
        self.prefix.Text = self.prefix_val
        save_prefix(self.prefix_val)
        self.load_types()
        self.load_std(self.cur_std)

    # ======================================================================
    # step 2: views and rooms
    # ======================================================================
    def load_views(self, scan0):
        mode = scan0["mode"]
        ref = ViewState({"id": core.iv(view.Id), "name": core.nfc(view.Name), "level": scan0["level"],
                         "level_id": scan0["level_id"]}, view)
        ref.scan = scan0
        self.views = [ref]
        try:
            for info in core.plan_views(doc, mode, core.iv(view.Id)):
                self.views.append(ViewState(info, doc.GetElement(core.eid(info["id"]))))
        except Exception:
            pass
        was = set(remembered_json("views_%s_%s" % (mode, _model_key()), []))
        self.vlist.Children.Clear()
        for i, vs in enumerate(self.views):
            g = StackPanel()
            g.Orientation = Orientation.Horizontal
            vs.cb = CheckBox()
            vs.cb.IsChecked = (i == 0) or vs.info["id"] in was
            vs.cb.Click += self.vtick
            vs.rb = RadioButton()
            vs.rb.GroupName = "shown"
            vs.rb.Content = u"%s | %s" % (vs.info["level"], vs.info["name"])
            vs.rb.ToolTip = vs.rb.Content
            vs.rb.Tag = i
            vs.rb.Margin = Thickness(4, 1, 0, 1)
            vs.rb.Checked += self.vshow
            if i == 0:
                vs.rb.FontWeight = FontWeights.Bold
            g.Children.Add(vs.cb)
            g.Children.Add(vs.rb)
            vs.ui = g
            self.vlist.Children.Add(g)
        self.restore_assign(ref)

    def included(self):
        return [vs for vs in self.views if vs.cb.IsChecked]

    def vtick(self, sender, args):
        self.views_text()

    def views_text(self):
        self.l_vcount.Text = T("l_vcount") % len(self.included())

    def vfilt_changed(self, sender, args):
        text = core._plain(self.vfilt.Text or u"")
        for i, vs in enumerate(self.views):
            ok = i == 0 or (not text) or text in core._plain(u"%s %s" % (vs.info["level"], vs.info["name"]))
            vs.ui.Visibility = VIS.Visible if ok else VIS.Collapsed

    def vall_click(self, sender, args):
        for vs in self.views:
            if vs.ui.Visibility == VIS.Visible:
                vs.cb.IsChecked = True
        self.views_text()

    def vnone_click(self, sender, args):
        for vs in self.views[1:]:
            vs.cb.IsChecked = False
        self.views_text()

    def vshow(self, sender, args):
        if self.busy or not self.ready:
            return
        self.show_view(self.views[sender.Tag])

    def ensure_scan(self, vs):
        """Search a view the first time it is shown (read-only), then fill its room types:
        the last run's types, else Auto."""
        if vs.scan is not None or vs.error is not None:
            return
        old = self.Cursor
        self.Cursor = System.Windows.Input.Cursors.Wait
        try:
            vs.scan = core.scan(doc, vs.v, LANG, self.prefix_val or u"auto", True,
                                core.DEFAULTS["min_space_m2"], vs.split)
        except Exception as e:
            vs.error = u"%s" % e
        finally:
            self.Cursor = old
        if vs.scan is not None:
            self.restore_assign(vs)

    def restore_assign(self, vs):
        """Room types given in the last run of this view (by position), else Auto."""
        saved = remembered_json("assign_" + vs.v.UniqueId, []) if vs.v is not None else []
        names = set(self.std_names())
        n = 0
        for r in vs.scan["rows"]:
            if not r.get("polys"):
                continue
            for it in saved:
                try:
                    if it[2] in names and core.covers_loops(r["polys"], float(it[0]), float(it[1])):
                        vs.assign[r["key"]] = it[2]
                        vs.how[r["key"]] = "saved"
                        n += 1
                        break
                except Exception:
                    continue
        if not n:
            self.auto_fill(vs, quiet=True)

    def names_now(self):
        """Names for rules typed so far (saved + this session's edits of every opened view)."""
        names = dict(self.names)
        for vs in self.views:
            if not vs.scan:
                continue
            lvl = u"s:%s" % vs.scan.get("level_id")
            for r in vs.scan["rows"]:
                t = vs.rule.get(r["key"])
                if t is None:
                    continue
                if not r.get("space"):
                    names[u"r:%s" % r["key"]] = t
                else:
                    names[lvl] = list(names.get(lvl) or []) + [[r["x"], r["y"], t]]
        return names

    def placed_all(self, but=None):
        out = []
        for vs in self.views:
            if vs is not but:
                out.extend(vs.placed())
        return out

    def auto_fill(self, vs, quiet=False):
        if not vs.scan or not self.stds:
            return
        got = core.auto_assign(vs.scan, self.stds, self.placed_all(vs), self.memory, self.names_now(), LANG)
        n = {"position": 0, "name": 0, "memory": 0}
        for r in vs.scan["rows"]:
            k = r["key"]
            if k in vs.assign or k not in got:
                continue
            vs.assign[k] = got[k][0]
            vs.how[k] = got[k][1]
            n[got[k][1]] += 1
        if not quiet:
            total = n["position"] + n["name"] + n["memory"]
            left = len([r for r in vs.scan["rows"] if r["key"] not in vs.assign])
            self.status.Text = T("auto_done") % (total, n["position"], n["name"], n["memory"], left)

    def show_view(self, vs):
        self.busy += 1
        try:
            vs.rb.IsChecked = True
        finally:
            self.busy -= 1
        self.ensure_scan(vs)
        self.vs = vs
        self.list.Children.Clear()
        self.map.Children.Clear()
        self.rows = []
        self.shapes = []
        if vs.scan is None:
            self.v_info.Text = u"%s: %s" % (vs.info["name"], T("v_err") % vs.error)
            return
        sc = vs.scan
        self.v_info.Text = T("v_info") % (vs.info["name"], sc["level"], T("mode_" + sc["mode"]))
        for r in sc["rows"]:
            row = Row(self, vs, r)
            self.rows.append(row)
            self.list.Children.Add(row.ui)
        self.build_map()
        self.draw_split()
        self.apply_filter()
        self.lines_text()
        self.update_status()

    def research(self):
        """Search the shown view again (split lines changed); room types / names kept by position."""
        vs = self.vs
        placed = vs.placed()
        typed = [(vs.scan["rows"][i], vs.rule[k]) for i, k in
                 [(i, r["key"]) for i, r in enumerate(vs.scan["rows"])] if k in vs.rule]
        old = self.Cursor
        self.Cursor = System.Windows.Input.Cursors.Wait
        try:
            vs.scan = core.scan(doc, vs.v, LANG, self.prefix_val or u"auto", True,
                                core.DEFAULTS["min_space_m2"], vs.split)
        finally:
            self.Cursor = old
        vs.assign, vs.how, vs.rule, vs.ticks = {}, {}, {}, set()
        for r in vs.scan["rows"]:
            if not r.get("polys"):
                continue
            for p in placed:
                if core.covers_loops(r["polys"], p["x"], p["y"]) or core.covers_loops(p["polys"], r["x"], r["y"]):
                    vs.assign[r["key"]] = p["std"]
                    break
            for (o, t) in typed:
                if core.covers_loops(r["polys"], o["x"], o["y"]):
                    vs.rule[r["key"]] = t
                    break
        save_split(vs.v, vs.split)
        self.show_view(vs)

    # ---- step 2 buttons ------------------------------------------------------
    def targets(self):
        """The ticked rows among those shown; none ticked = every row shown."""
        shown = [row for row in self.rows if row.shown()]
        ticked = [row for row in shown if row.cb.IsChecked]
        return ticked or shown

    def auto_click(self, sender, args):
        self.auto_fill(self.vs)
        for row in self.rows:
            row.texts()
        self.refresh_map()

    def clear_types_click(self, sender, args):
        for row in self.targets():
            row.set_std(None)
        self.refresh_map()
        self.update_status()

    def set_click(self, sender, args):
        i = self.set_type.SelectedIndex
        names = self.std_names()
        if not (0 <= i < len(names)):
            return
        for row in self.targets():
            row.set_std(names[i])
        self.refresh_map()
        self.update_status()

    def set_all(self, on):
        for row in self.rows:
            if row.shown():
                row.cb.IsChecked = on
                if on:
                    self.vs.ticks.add(row.r["key"])
                else:
                    self.vs.ticks.discard(row.r["key"])
        self.update_status()

    def all_click(self, sender, args):
        self.set_all(True)

    def none_click(self, sender, args):
        self.set_all(False)

    def sel_click(self, sender, args):
        sel = set(core.iv(i) for i in uidoc.Selection.GetElementIds())
        hit = [row for row in self.rows if row.r["id"] in sel or (row.r["finish_id"] and row.r["finish_id"] in sel)]
        if not hit:
            forms.alert(T("no_sel"), title=TITLE)
            return
        for row in self.rows:
            row.cb.IsChecked = row in hit
            if row in hit:
                self.vs.ticks.add(row.r["key"])
            else:
                self.vs.ticks.discard(row.r["key"])
        self.update_status()

    SHOW = ("all", "ticked", "notype", "typed", "space")

    def filter_changed(self, sender, args):
        if self.ready:
            self.apply_filter()

    def apply_filter(self):
        text = core._plain(self.filt.Text or u"")
        k = self.fshow.SelectedIndex
        show = self.SHOW[k] if 0 <= k < len(self.SHOW) else "all"
        n = 0
        for row in self.rows:
            r = row.r
            ok = (not text) or text in core._plain(u"%s %s %s %s" % (r["number"] or u"", r["name"] or u"",
                                                                       row.rule.Text or u"", row.std() or u""))
            if ok and show == "ticked":
                ok = bool(row.cb.IsChecked)
            elif ok and show == "notype":
                ok = row.std() is None
            elif ok and show == "typed":
                ok = row.std() is not None
            elif ok and show == "space":
                ok = bool(r.get("space"))
            row.match = ok
            row.ui.Visibility = VIS.Visible if ok else VIS.Collapsed
            n += 1 if ok else 0
        for row, poly in self.shapes:
            poly.Opacity = 1.0 if row.shown() else 0.3
        self.l_shown.Text = T("l_shown") % (n, len(self.rows))

    # ---- split lines (the shown view) ---------------------------------------------
    def lines_text(self):
        n = len(self.vs.split) if self.vs else 0
        self.l_lines.Text = T("l_lines") % n if n else u""
        for c in (self.draw, self.b_undo, self.b_clear, self.l_lines):
            c.ToolTip = T("lines_tip")

    def draw_split(self):
        from System.Windows.Shapes import Line as WLine
        if self._to is None or self.vs is None:
            return
        for i, (x1, y1, x2, y2) in enumerate(self.vs.split):
            p, q = self._to(x1, y1), self._to(x2, y2)
            ln = WLine()
            ln.X1, ln.Y1, ln.X2, ln.Y2 = p.X, p.Y, q.X, q.Y
            ln.Stroke = BRUSH("#E67E00")
            ln.StrokeThickness = 2.5
            ln.Tag = i
            ln.ToolTip = T("b_undo")
            ln.MouseRightButtonDown += self.line_right_click
            self.map.Children.Add(ln)

    def draw_click(self, sender, args):
        self.lines_text()

    def undo_click(self, sender, args):
        if self.vs and self.vs.split:
            self.vs.split.pop()
            self.research()

    def clear_click(self, sender, args):
        if self.vs and self.vs.split:
            self.vs.split = []
            self.research()

    def line_right_click(self, sender, args):
        i = sender.Tag
        if 0 <= i < len(self.vs.split):
            self.vs.split.pop(i)
            args.Handled = True
            self.research()

    def window_key(self, sender, args):
        from System.Windows.Input import Key, Keyboard, ModifierKeys
        if args.Key == Key.Z and (Keyboard.Modifiers & ModifierKeys.Control) and \
                not isinstance(Keyboard.FocusedElement, TextBox) and self.vs and self.vs.split:
            args.Handled = True
            self.undo_click(None, None)

    def map_down(self, sender, args):
        if not self.draw.IsChecked or self._from is None:
            return
        from System.Windows.Shapes import Line as WLine
        p = args.GetPosition(self.map)
        self._drag = p
        self._rubber = WLine()
        self._rubber.X1, self._rubber.Y1, self._rubber.X2, self._rubber.Y2 = p.X, p.Y, p.X, p.Y
        self._rubber.Stroke = BRUSH("#E67E00")
        self._rubber.StrokeThickness = 2.0
        # filled item by item: IronPython converting a list here was the likely cause of the
        # Revit crash on 2026-10-27 (.NET died compiling an expression for the conversion)
        dash = System.Windows.Media.DoubleCollection()
        dash.Add(4.0)
        dash.Add(2.0)
        self._rubber.StrokeDashArray = dash
        self._rubber.IsHitTestVisible = False
        self.map.Children.Add(self._rubber)
        self.map.CaptureMouse()
        args.Handled = True

    def _end_point(self, args):
        from System.Windows.Input import Keyboard, ModifierKeys
        p = args.GetPosition(self.map)
        if Keyboard.Modifiers & ModifierKeys.Shift:
            if abs(p.X - self._drag.X) >= abs(p.Y - self._drag.Y):
                p = Point(p.X, self._drag.Y)
            else:
                p = Point(self._drag.X, p.Y)
        return p

    def map_move(self, sender, args):
        if self._drag is None or self._rubber is None:
            return
        p = self._end_point(args)
        self._rubber.X2, self._rubber.Y2 = p.X, p.Y

    def map_up(self, sender, args):
        if self._drag is None:
            return
        p = self._end_point(args)
        a = self._drag
        self._drag = None
        self.map.ReleaseMouseCapture()
        if self._rubber is not None:
            self.map.Children.Remove(self._rubber)
            self._rubber = None
        args.Handled = True
        if ((p.X - a.X) ** 2 + (p.Y - a.Y) ** 2) ** 0.5 < 6:
            return
        x1, y1 = self._from(a)
        x2, y2 = self._from(p)
        self.vs.split.append((x1, y1, x2, y2))
        self.research()

    # ---- map -----------------------------------------------------------------------
    def std_colour(self, name):
        names = self.std_names()
        if name not in names:
            return "#FFFFFF"
        return PALETTE[names.index(name) % len(PALETTE)]

    def build_map(self):
        """Outlines of the shown view's rooms, fitted to its crop, coloured by room type."""
        self._to, self._from = None, None
        sc = self.vs.scan
        rows = [row for row in self.rows if row.r.get("outline")]
        shafts = [s for s in (sc.get("shaft_rows") or []) if s.get("outline")]
        if not rows and not shafts:
            return
        crop = sc.get("crop_poly")
        if crop:
            box = (min([p[0] for p in crop]), min([p[1] for p in crop]),
                   max([p[0] for p in crop]), max([p[1] for p in crop]))
        else:
            xs = [p[0] for row in rows for p in row.r["outline"]] + [p[0] for s in shafts for p in s["outline"]]
            ys = [p[1] for row in rows for p in row.r["outline"]] + [p[1] for s in shafts for p in s["outline"]]
            box = (min(xs), min(ys), max(xs), max(ys))
        x0, y0, x1, y1 = box
        W = max(400.0, self.map.ActualWidth or 820.0)
        pad = 6.0
        aspect = max(x1 - x0, 1e-6) / max(y1 - y0, 1e-6)
        H = min(MAP_MAX_H, max(MAP_MIN_H, (W - 2 * pad) / aspect + 2 * pad))
        self.map.Height = H
        s = min((W - 2 * pad) / max(x1 - x0, 1e-6), (H - 2 * pad) / max(y1 - y0, 1e-6))
        ox = pad + ((W - 2 * pad) - (x1 - x0) * s) / 2.0
        oy = pad + ((H - 2 * pad) - (y1 - y0) * s) / 2.0

        def to(x, y):
            return Point(ox + (x - x0) * s, oy + (y1 - y) * s)

        def back(p):
            return (x0 + (p.X - ox) / s, y1 - (p.Y - oy) / s)
        self._to, self._from = to, back
        self._frame = (to(x0, y1).X, to(x0, y1).Y, to(x1, y0).X, to(x1, y0).Y)
        self._labels = []
        self.clip_to_view(crop, to)
        self.draw_shafts(shafts, to)
        rows.sort(key=lambda row: -row.r["area_m2"])
        for row in rows:
            poly = Polygon()
            pc = PointCollection()
            for (x, y) in row.r["outline"]:
                pc.Add(to(x, y))
            poly.Points = pc
            poly.Stroke = BRUSH("#1F4E9E") if row.r.get("space") else BRUSH("#555555")
            poly.StrokeThickness = 1.4 if row.r.get("space") else 0.8
            poly.Tag = row
            poly.Cursor = System.Windows.Input.Cursors.Hand
            poly.MouseLeftButtonDown += self.map_click
            self.map.Children.Add(poly)
            tb = TextBlock()
            tb.Text = row.r["number"] or u"-"
            tb.FontSize = 10
            tb.FontWeight = FontWeights.Bold if row.r.get("space") else FontWeights.Normal
            tb.IsHitTestVisible = False
            self.place_label(tb, to(row.r["x"], row.r["y"]))
            self.shapes.append((row, poly))
        if crop:
            frame = Polygon()
            pc = PointCollection()
            for (x, y) in crop:
                pc.Add(to(x, y))
            frame.Points = pc
            frame.Stroke = BRUSH("#333333")
            frame.StrokeThickness = 1.5
            frame.IsHitTestVisible = False
            self.map.Children.Add(frame)
        for tb in self._labels:
            self.map.Children.Add(tb)
        self.refresh_map()

    def place_label(self, tb, p):
        fx0, fy0, fx1, fy1 = self._frame
        w = 6.5 * len(tb.Text)
        Canvas.SetLeft(tb, min(max(p.X - w / 2.0, fx0 + 2), fx1 - w - 2))
        Canvas.SetTop(tb, min(max(p.Y - 7, fy0 + 2), fy1 - 15))
        self._labels.append(tb)

    def clip_to_view(self, crop, to):
        """Only what lies inside the view boundary (built item by item: see the crash note)."""
        from System.Windows.Media import PathGeometry, PathFigure, PolyLineSegment
        if not crop:
            self.map.Clip = None
            return
        fig = PathFigure()
        fig.StartPoint = to(crop[0][0], crop[0][1])
        seg = PolyLineSegment()
        for (x, y) in crop[1:]:
            seg.Points.Add(to(x, y))
        fig.Segments.Add(seg)
        fig.IsClosed = True
        geo = PathGeometry()
        geo.Figures.Add(fig)
        self.map.Clip = geo

    def draw_shafts(self, shafts, to):
        from System.Windows.Shapes import Line as WLine
        for s in shafts:
            poly = Polygon()
            pc = PointCollection()
            for (x, y) in s["outline"]:
                pc.Add(to(x, y))
            poly.Points = pc
            poly.Fill = BRUSH("#F2F2F2")
            poly.Stroke = BRUSH("#8C8C8C")
            poly.StrokeThickness = 1.0
            poly.ToolTip = u"%s (%s m²): %s" % (s["number"], s["area_m2"], core.T(LANG, s["key"], *s["args"]))
            self.map.Children.Add(poly)
            xs = [p[0] for p in s["outline"]]
            ys = [p[1] for p in s["outline"]]
            for (ax, ay, bx, by) in ((min(xs), min(ys), max(xs), max(ys)), (min(xs), max(ys), max(xs), min(ys))):
                a, b = to(ax, ay), to(bx, by)
                ln = WLine()
                ln.X1, ln.Y1, ln.X2, ln.Y2 = a.X, a.Y, b.X, b.Y
                ln.Stroke = BRUSH("#8C8C8C")
                ln.StrokeThickness = 1.0
                ln.IsHitTestVisible = False
                self.map.Children.Add(ln)

    def refresh_map(self):
        used = []
        for row, poly in self.shapes:
            sn = row.std()
            poly.Fill = BRUSH(self.std_colour(sn))
            poly.ToolTip = u"%s\n%s" % (row.room.Text, sn or T("lg_none"))
            if sn and sn not in used:
                used.append(sn)
        # legend: the room types of this view + no type + shaft
        self.legend.Children.Clear()
        items = [(self.std_colour(sn), sn) for sn in used] + [("#FFFFFF", T("lg_none")), ("#F2F2F2", T("lg_shaft"))]
        for col, text in items:
            sp = StackPanel()
            sp.Orientation = Orientation.Horizontal
            sp.Margin = Thickness(0, 0, 14, 2)
            b = Border()
            b.Width = b.Height = 12
            b.Background = BRUSH(col)
            b.BorderBrush = BRUSH("#888888")
            b.BorderThickness = Thickness(1)
            b.Margin = Thickness(0, 0, 4, 0)
            tb = TextBlock()
            tb.Text = text
            tb.Foreground = BRUSH("#555555")
            sp.Children.Add(b)
            sp.Children.Add(tb)
            self.legend.Children.Add(sp)
        self.legend.ToolTip = T("map_tip")

    def map_click(self, sender, args):
        row = sender.Tag
        for other in self.rows:
            other.highlight(other is row)
        row.ui.BringIntoView()
        for r2, poly in self.shapes:
            poly.StrokeThickness = 3.0 if r2 is row else (1.4 if r2.r.get("space") else 0.8)
        if getattr(args, "ClickCount", 1) >= 2:
            row.cb.IsChecked = not row.cb.IsChecked
            row.tick_changed(None, None)

    def update_status(self):
        if not self.ready or self.vs is None or self.vs.scan is None:
            return
        n_typed = len([r for r in self.vs.scan["rows"] if r["key"] in self.vs.assign])
        self.status.Text = T("status2") % (self.vs.info["name"], len(self.rows), n_typed, len(self.vs.ticks))

    # ======================================================================
    # step 3: labels + create
    # ======================================================================
    def load_labels(self):
        self.tags = {}
        for mode, combo in (("floor", self.tag_floor), ("ceiling", self.tag_ceiling)):
            self.tags[mode] = core.tag_types(doc, mode)
            names = [core.full_type_name(t) for t in self.tags[mode]]
            combo.ItemsSource = names
            # per model (v1.7): P5 labels finishes with keynotes, G19 with floor / ceiling tags; first
            # time in a model = the type it already uses most (core.tag_types order)
            want = remembered("tag_%s_%s" % (mode, _model_key()), u"")
            combo.SelectedIndex = names.index(want) if want in names else (0 if names else -1)
        # walls (v1.7): skirting / wall finish labels; first item = none
        self.tags["wall"] = core.tag_types(doc, "wall")
        wnames = [core.full_type_name(t) for t in self.tags["wall"]]
        self.tag_wall.ItemsSource = [T("wall_none")] + wnames
        want = remembered("tag_wall_%s" % _model_key(), None)
        if want is None:
            self.tag_wall.SelectedIndex = 1 if wnames else 0
        else:
            self.tag_wall.SelectedIndex = (wnames.index(want) + 1) if want in wnames else 0
        self.lab_wallfin.IsChecked = bool(remembered("label_wallfin", True))
        self.lab_skirt.IsChecked = bool(remembered("label_skirt", False))
        self.lab_on.IsChecked = bool(remembered("label_on", True))
        self.lab_exist.IsChecked = bool(remembered("label_existing", True))
        self.leader.ItemsSource = T("leader_items")
        lm = core.leader_mode(remembered("leader_mode", core.DEFAULTS["leader"]))
        self.leader.SelectedIndex = list(core.LEADER_MODES).index(lm)
        self.toff.Text = fmt_num(remembered("tag_offset_mm", core.DEFAULTS["tag_offset_mm"]))
        self.lstyles = [s[0] for s in core.line_styles(doc)]
        self.lstyle.ItemsSource = self.lstyles
        want = remembered("band_line_style", u"") or core.default_line_style(self.lstyles)
        self.lstyle.SelectedIndex = self.lstyles.index(want) if want in self.lstyles else (0 if self.lstyles else -1)
        self.line_on.IsChecked = bool(remembered("band_line", False))
        self.label_changed(None, None)

    def label_changed(self, sender, args):
        on = bool(self.lab_on.IsChecked)
        for c in (self.tag_floor, self.tag_ceiling, self.leader, self.toff, self.lab_exist,
                  self.tag_wall, self.lab_wallfin, self.lab_skirt):
            c.IsEnabled = on
        self.lstyle.IsEnabled = bool(self.line_on.IsChecked)
        if self.ready:
            self.summary()

    def summary(self):
        self.sumlist.Children.Clear()
        for vs in self.included():
            tb = TextBlock()
            tb.TextWrapping = System.Windows.TextWrapping.Wrap
            tb.Margin = Thickness(0, 1, 0, 1)
            mode = vs.mode or "floor"
            if vs.scan is None:
                tb.Text = T("sum_unloaded") % (vs.info["name"], vs.info["level"])
                tb.Foreground = Brushes.DimGray
            else:
                p = core.plan_for(vs.scan, vs.assign, self.stds, False, False)   # no labels (separate tool)
                other = "ceiling" if mode == "floor" else "floor"
                tb.Text = T("sum_view") % (vs.info["name"], vs.info["level"], p["typed"], p[mode],
                                           T("kind_" + mode), p["skirt"], p["wall"]) + \
                    T("sum_other") % T("kind_" + other)
            self.sumlist.Children.Add(tb)

    # ======================================================================
    # navigation + language
    # ======================================================================
    def stage_changed(self, sender, args):
        # SelectionChanged bubbles up from the combo boxes inside: only the step tabs count
        if not self.ready or not isinstance(args.OriginalSource, System.Windows.Controls.TabControl):
            return
        self.stage_ui()

    def stage_ui(self):
        i = self.stages.SelectedIndex
        self.step_hint.Text = T(("hint_std", "hint_assign", "hint_label")[max(0, i)])
        self.b_back.Visibility = VIS.Visible if i > 0 else VIS.Collapsed
        self.b_next.Visibility = VIS.Visible if i < 2 else VIS.Collapsed
        self.b_create.Visibility = VIS.Visible if i == 2 else VIS.Collapsed
        if i == 1:
            self.set_type.ItemsSource = self.std_names()
            if self.std_names():
                self.set_type.SelectedIndex = 0
            if self.vs is not None:
                for vs in self.views:          # assignments to room types removed in step 1
                    for k in [k for k, v in vs.assign.items() if v not in self.std_names()]:
                        del vs.assign[k]
                if self.stds and self.vs.scan and not self.vs.assign:
                    self.auto_fill(self.vs, quiet=True)
                self.show_view(self.vs)
        elif i == 2:
            self.summary()
            self.status.Text = u""
        else:
            self.status.Text = u""

    def back_click(self, sender, args):
        self.stages.SelectedIndex = max(0, self.stages.SelectedIndex - 1)
        self.stage_ui()

    def next_click(self, sender, args):
        self.stages.SelectedIndex = min(2, self.stages.SelectedIndex + 1)
        self.stage_ui()

    def lang_changed(self, sender, args):
        global LANG
        if not self.ready or self.lang.SelectedIndex < 0:
            return
        LANG = LANGS[self.lang.SelectedIndex][0]
        self.apply_lang()

    def apply_lang(self):
        ref = self.views[0]
        self.info.Text = T("info") % (ref.info["name"], ref.info["level"])
        for key in ("t_std", "t_assign", "t_label"):
            getattr(self, key).Header = T(key)
        for key in ("l_footer", "l_prefix", "l_sname", "l_swords", "l_fval", "l_cval", "l_kh", "l_koff",
                    "l_wh", "l_woff", "s_help", "l_views", "l_set", "l_filter", "h_room", "h_rule", "h_status",
                    "h_type", "l_tag_floor", "l_tag_ceiling", "l_tag_wall", "l_leader", "l_toff", "l_place",
                    "l_summary"):
            getattr(self, key).Text = T(key)
        for key in ("b_back", "b_next", "b_create", "b_cancel", "b_prefix", "b_add", "b_dup", "b_del",
                    "b_fromrooms", "b_import", "b_export", "f_on", "c_on", "k_on", "w_on", "w_ceil",
                    "b_vall", "b_vnone", "b_auto", "b_clear_types", "b_set", "b_all", "b_none", "b_sel",
                    "draw", "b_undo", "b_clear", "lab_on", "lab_exist", "line_on", "lab_wallfin", "lab_skirt"):
            getattr(self, key).Content = T(key)
        if getattr(self, "tags", None) and "wall" in self.tags:
            cur = max(0, self.tag_wall.SelectedIndex)
            self.tag_wall.ItemsSource = [T("wall_none")] + [core.full_type_name(t) for t in self.tags["wall"]]
            self.tag_wall.SelectedIndex = cur
        if getattr(self, "leader", None) is not None and self.leader.ItemsSource is not None:
            cur = max(0, self.leader.SelectedIndex)
            self.leader.ItemsSource = T("leader_items")
            self.leader.SelectedIndex = cur
        self.b_fromrooms.ToolTip = T("fromrooms_tip")
        self.s_words.ToolTip = T("swords_tip")
        self.l_swords.ToolTip = T("swords_tip")
        for c in (self.k_off, self.l_koff, self.w_off, self.l_woff):
            c.ToolTip = T("off_tip")
        self.b_auto.ToolTip = T("auto_tip")
        self.b_clear_types.ToolTip = T("clear_tip")
        self.b_set.ToolTip = T("set_tip")
        self.h_rule.ToolTip = T("rule_tip")
        self.vfilt.ToolTip = T("vfilt_tip")
        self.busy += 1
        try:
            cur = self.fshow.SelectedIndex
            self.fshow.ItemsSource = T("show_items")
            self.fshow.SelectedIndex = max(0, cur)
        finally:
            self.busy -= 1
        for i, s in enumerate(self.stds):
            self.std_items[i].Content = self.std_label(s)
        self.load_std(self.cur_std)
        self.views_text()
        self.lines_text()
        for row in self.rows:
            row.auto_text = core.auto_name(row.r, LANG)[0]
            row.texts()
        if self.vs is not None:
            self.refresh_map()
        self.stage_ui()

    def cancel_click(self, sender, args):
        self.Close()

    # ---- Create --------------------------------------------------------------------
    def create_click(self, sender, args):
        if not self.stds:
            forms.alert(T("need_std"), title=TITLE)
            self.stages.SelectedIndex = 0
            return
        inc = self.included()
        if not inc:
            forms.alert(T("need_views"), title=TITLE)
            return
        if not [vs for vs in inc if vs.assign or vs.scan is None]:
            forms.alert(T("need_any"), title=TITLE)
            return
        bad = []
        for s in self.stds:
            for k in core.STD_ITEMS:
                it = s.get(k)
                if not it:
                    continue
                num = it.get("offset_mm") if k == "floor" else it.get("height_mm")
                if k == "wall" and it.get("to_ceiling") and (s.get("ceiling") or {}).get("height_mm"):
                    num = 0
                if not it.get("type") or num is None:
                    bad.append(u"%s: %s" % (s["name"], T({"floor": "f_on", "ceiling": "c_on", "skirt": "k_on", "wall": "w_on"}[k])))
        if bad:
            forms.alert(T("bad_std") % u"\n".join(bad[:15]), title=TITLE)
            self.stages.SelectedIndex = 0
            return
        toff = to_float(self.toff.Text)               # label setting, hidden since labels left the tool
        if toff is None or toff < 0:
            toff = core.DEFAULTS["tag_offset_mm"]
        est =self.scan_sec * len(inc) * 2.0          # search + both finish kinds; Cần xác nhận lại
        if not forms.alert(T("confirm") % (len(inc), self.scan_sec, fmt_time(est)), title=TITLE, yes=True, no=True):
            return
        tagname = {}
        for mode, combo in (("floor", self.tag_floor), ("ceiling", self.tag_ceiling)):
            i = combo.SelectedIndex
            tagname[mode] = core.full_type_name(self.tags[mode][i]) if 0 <= i < len(self.tags[mode]) else u""
        # 2026-11-03: this tool makes no labels any more (user: a separate label / dim tool)
        annot = {"label": False, "label_existing": False,
                 "tag_floor": tagname["floor"], "tag_ceiling": tagname["ceiling"],
                 "leader": core.LEADER_MODES[max(0, self.leader.SelectedIndex)], "tag_offset_mm": toff,
                 "tag_wall": (core.full_type_name(self.tags["wall"][self.tag_wall.SelectedIndex - 1])
                              if 0 < self.tag_wall.SelectedIndex <= len(self.tags["wall"]) else u""),
                 "lab_wallfin": bool(self.lab_wallfin.IsChecked), "lab_skirt": bool(self.lab_skirt.IsChecked),
                 "line": bool(self.line_on.IsChecked),
                 "line_style": self.lstyles[self.lstyle.SelectedIndex] if self.lstyle.SelectedIndex >= 0 else u"",
                 "prefix": self.prefix_val or u"auto"}
        jobs = []
        for vs in inc:
            jobs.append({"view_id": vs.info["id"], "scan": vs.scan, "split": vs.split,
                         "assign": dict(vs.assign) if vs.scan else None, "placed": vs.placed(),
                         "auto": vs.scan is None})
        ctx = {"placed": self.placed_all(), "memory": dict(self.memory), "names": self.names_now()}
        self.save_all(inc, annot)
        self.done = {"jobs": jobs, "annot": annot, "ctx": ctx, "stds": [clean_std(s) for s in self.stds]}
        self.Close()

    def save_all(self, inc, annot):
        """Remember: room types (all projects), names typed, room type per name, the room types
        of each view (next time), ticked views, step 3 settings."""
        set_json("room_standards", [clean_std(s) for s in self.stds])
        for vs in self.views:
            if not vs.scan:
                continue
            lvl = u"s:%s" % vs.scan.get("level_id")
            for r in vs.scan["rows"]:
                t = vs.rule.get(r["key"])
                auto = core.auto_name(r, LANG)[0]
                if t is not None:
                    t = t.strip()
                    if not r.get("space"):
                        if t and t != auto:
                            self.names[u"r:%s" % r["key"]] = t
                        else:
                            self.names.pop(u"r:%s" % r["key"], None)
                    elif r.get("polys"):
                        keep = [it for it in (self.names.get(lvl) or [])
                                if not core.covers_loops(r["polys"], float(it[0]), float(it[1]))]
                        if t and t != auto:
                            keep.append([r["x"], r["y"], t])
                        self.names[lvl] = keep
                sn = vs.assign.get(r["key"])
                k = core.rule_key(t if t is not None else auto)
                if sn and k:
                    self.memory[k] = sn
            set_json("assign_" + vs.v.UniqueId, [[p["x"], p["y"], p["std"]] for p in vs.placed()])
        set_json("rule_names_" + _model_key(), self.names)
        set_json("std_by_room", self.memory)
        set_json("views_%s_%s" % (self.views[0].mode, _model_key()),
                 [vs.info["id"] for vs in inc if vs is not self.views[0]])
        config.set_option("lang", LANG)
        config.set_option("tag_floor_%s" % _model_key(), annot["tag_floor"])
        config.set_option("tag_ceiling_%s" % _model_key(), annot["tag_ceiling"])
        config.set_option("tag_wall_%s" % _model_key(), annot["tag_wall"])
        config.set_option("label_wallfin", annot["lab_wallfin"])
        config.set_option("label_skirt", annot["lab_skirt"])
        config.set_option("leader_mode", annot["leader"])
        config.set_option("tag_offset_mm", annot["tag_offset_mm"])
        config.set_option("band_line", annot["line"])
        config.set_option("band_line_style", annot["line_style"])
        script.save_config()


def print_view(e):
    output.print_md(T("md_view") % e["view"])
    if e["error"]:
        output.print_md(u"- %s" % e["error"])
    first = True
    for rep in e["reports"]:
        for m in rep["made"]:
            output.print_md(u"- **%s**: %s" % (m["room"], u"; ".join(m["notes"])))
        for f in rep["failed"]:
            output.print_md(u"- ⚠ %s: %s" % (f["room"], f["reason"]))
        if first:                          # skipped rooms + notes of the view: once
            for s in rep["skipped"]:
                output.print_md(u"- %s: %s" % (s["room"], s["reason"]))
            for n in rep["notes"]:
                output.print_md(u"- %s" % n)
            first = False
    for n in e.get("notes") or []:
        output.print_md(u"- %s" % n)


# ---------------------------------------------------------------------------
# 1. search the active view (read-only) + window
# ---------------------------------------------------------------------------
if core.mode_of(view) is None:
    forms.alert(T("bad_view") % view.Name, title=TITLE, exitscript=True)
try:
    t0 = time.time()
    scan0 = core.scan(doc, view, LANG, load_prefix(), True, core.DEFAULTS["min_space_m2"], load_split(view))
    win = Wizard(scan0, time.time() - t0)
except Exception as err:
    forms.alert(T("no_window") % err, title=TITLE, exitscript=True)
win.ShowDialog()
if not win.done:
    script.exit()

# ---------------------------------------------------------------------------
# 2. run: one TransactionGroup for every view (one Ctrl+Z), progress bar with cancel
# ---------------------------------------------------------------------------
res, error = None, None
try:
    with forms.ProgressBar(title=T("progress"), cancellable=True) as pb:
        def _progress(i, n, name):
            if pb.cancelled:
                return False
            try:
                pb.title = u"%s  (%d / %d)  %s" % (T("progress"), i + 1, n, name)
            except Exception:
                pass
            pb.update_progress(i, n)
            return True
        res = core.run_standards(doc, uidoc, win.done["jobs"], win.done["stds"], win.done["annot"],
                                 win.done["ctx"], LANG, _progress)
except Exception as e:
    error = u"%s" % e
if error is not None:
    forms.alert(T("nothing") % error, title=TITLE, exitscript=True)
if res["cancelled"]:
    forms.alert(T("cancelled"), title=TITLE, exitscript=True)

tot = {"floor": 0, "ceiling": 0, "skirt": 0, "wall": 0, "label": 0}
n_views, bad = 0, 0
for e in res["views"]:
    print_view(e)
    c = e["counts"]
    for k in tot:
        tot[k] += c.get(k, 0)
    if [r for r in e["reports"] if r["count"]]:
        n_views += 1
    if e["error"] or e.get("notes") or not [r for r in e["reports"] if r["count"]]:
        bad += 1
lines = [T("done") % (n_views, tot["floor"], tot["ceiling"], tot["skirt"], tot["wall"])]
if bad:
    lines += [u"", T("errors") % bad]
if n_views:
    lines += [u"", T("undo")]
forms.alert(u"\n".join(lines), title=TITLE)
# no script.exit() after a successful run: pyRevit 7 treats SystemExit as a failed
# command and rolls the whole command back (seen with AutoDim, 2026-10-24).
