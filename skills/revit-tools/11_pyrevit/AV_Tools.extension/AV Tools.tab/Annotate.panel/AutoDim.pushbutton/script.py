# -*- coding: utf-8 -*-
"""AutoDim: adds dimension strings to plan views: grids, exterior walls with
door/window openings, interior walls along a picked line, room width/depth, or the
selected elements. Host model and linked models. One Ctrl+Z undoes the whole run.
Views: the open plan, the selected viewports on the open sheet (all of them if none is
selected), or sheets / plan views ticked in a list (line and selected modes: open plan only).
English / Tiếng Việt (switch at the top of the window)."""
from collections import OrderedDict

from pyrevit import revit, DB, UI, forms, script
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

import av_autodim as core

TITLE = u"AutoDim"
WALL_KEYS = ["core", "finish", "centre"]
MODES = ["grids", "exterior", "line", "rooms", "selected"]
FLAGS = ["include_links", "openings", "grid_overall", "line_grids", "skip_existing"]
LANGS = [("en", u"English"), ("vi", u"Tiếng Việt")]

# ---------------------------------------------------------------------------
# All texts the user sees, per language
# ---------------------------------------------------------------------------
TXT = {
    "en": {
        "view": u"Open: %s",
        "g_views": u"1. Views",
        "t_active": u"This view: %s (1:%s)",
        "t_active_no": u"This view (open a plan view to use this)",
        "t_sheet_sel": u"Selected viewports on sheet %s: %d plan view(s)",
        "t_sheet_all": u"All viewports on sheet %s (none selected): %d plan view(s)",
        "t_sheet_no": u"Selected viewports on a sheet (open the sheet and select the viewports first)",
        "t_list": u"Sheets and plan views from a list: %d view(s) chosen",
        "b_choose": u"Choose…",
        "list_title": u"AutoDim: tick sheets (all their plan views) and / or single plan views",
        "list_groups": u"Show",
        "grp_sheets": u"1. Sheets",
        "grp_views": u"2. Plan views",
        "list_sheet": u"%s - %s   (%d plan view(s))",
        "list_on": u"   [sheet %s]",
        "list_off": u"   [not on a sheet]",
        "list_ok": u"Use these views",
        "list_none": u"There is no plan view in this model.",
        "need_view": u"Choose at least one plan view.",
        "multi_status": u"%d plan view(s) will be dimensioned, each with its own scale and crop: %s",
        "only_active": u"Interior walls along a line and Selected elements work in 'This view' only. "
                       u"Rooms: every room on each view's level.",
        "big_batch": u"You chose %d views. This can take a while. Continue?",
        "progress": u"AutoDim: view {value} of {max_value}   (Cancel = undo everything)",
        "cancelled_batch": u"Cancelled: nothing was changed.",
        "done_multi": u"%d dimension string(s) added in %d view(s) (type %s).",
        "failed_n": u"%d view(s) could not be dimensioned: see the output window.",
        "md_failed": u"### Views not dimensioned",
        "md_view": u"## AutoDim: %s (%d string(s))",
        "g_modes": u"2. What to dimension",
        "t_grids": u"Grids: chain + sum on each chosen side",
        "t_exterior": u"Outer walls + openings: first walls seen from the view edge; row 1 detail (+ grids), row 2 sum",
        "t_line": u"Interior walls along a line: you pick 2 points, every wall crossed is dimensioned",
        "t_rooms": u"Rooms: width + depth (selected rooms, else every room on this level)",
        "t_selected": u"Selected elements: grids, walls, columns, doors, windows (you pick 2 points)",
        "t_pick_linked": u"also let me pick elements in linked models",
        "g_sides": u"3. Sides (grids and outer walls)",
        "s_B": u"Bottom", "s_T": u"Top", "s_L": u"Left", "s_R": u"Right",
        "g_settings": u"4. Settings",
        "l_dim_type": u"Dimension type",
        "l_wall_ref": u"Walls measured to",
        "wall_refs": [u"Core faces (structure)", u"Finish faces", u"Centreline"],
        "l_min_seg": u"Merge closer than (mm)",
        "l_min_seg_hint": u"no plaster or modelling-gap pieces (default 20)",
        "l_offset": u"Row 1 (paper mm)",
        "l_offset_mid": u"from the view edge    Between rows (mm)",
        "include_links": u"Include linked models",
        "openings": u"Door / window openings",
        "grid_overall": u"Grid sum (grids only)",
        "line_grids": u"Line also crosses grids",
        "skip_existing": u"Skip strings already dimensioned",
        "l_footer": u"Adds dimensions to the chosen views only. Ctrl+Z undoes them all.",
        "b_create": u"Create", "b_cancel": u"Cancel",
        "summary": u"Found %d grids and %d straight walls (%d in linked models); %d finish-only walls "
                   u"(cladding / plaster) are ignored. Walls not parallel to the view are skipped. "
                   u"With the crop region on, only what is inside it is dimensioned.",
        "summary_err": u"Couldn't count elements: %s",
        "need_mode": u"Tick at least one thing to dimension.",
        "need_side": u"Tick at least one side for grids / outer walls.",
        "bad_num": u"Row 1, row spacing (paper mm) and merge distance (mm) must be numbers, e.g. 5, 5 and 20.",
        "no_window": u"The window couldn't open; nothing was changed.\n\n%s",
        "pick_sel": u"AutoDim: select grids / walls / columns / doors / windows, then Finish",
        "pick_link": u"AutoDim: select elements in linked models, then Finish (Esc = none)",
        "pick_p1": u"AutoDim: first point of the dimension line",
        "pick_p2": u"AutoDim: second point of the dimension line",
        "cancelled": u"Cancelled.",
        "nothing": u"Nothing was changed.\n\n%s",
        "done": u"%d dimension string(s) added to '%s' (type %s).",
        "none": u"No dimension was added (nothing changed).",
        "see_out": u"%d skipped, %d note(s): see the output window.",
        "undo": u"Ctrl+Z removes them all.",
        "md_line": u"- **%s**: %d refs, %s mm",
        "md_skipped": u"### Skipped",
        "md_notes": u"### Notes",
    },
    "vi": {
        "view": u"Đang mở: %s",
        "g_views": u"1. Bản vẽ",
        "t_active": u"Bản vẽ đang mở: %s (1:%s)",
        "t_active_no": u"Bản vẽ đang mở (cần mở một mặt bằng để dùng mục này)",
        "t_sheet_sel": u"Các viewport đang chọn trên sheet %s: %d mặt bằng",
        "t_sheet_all": u"Mọi viewport trên sheet %s (chưa chọn viewport nào): %d mặt bằng",
        "t_sheet_no": u"Các viewport đang chọn trên một sheet (mở sheet và chọn viewport trước)",
        "t_list": u"Sheet và mặt bằng chọn từ danh sách: đã chọn %d bản vẽ",
        "b_choose": u"Chọn…",
        "list_title": u"AutoDim: đánh dấu sheet (mọi mặt bằng trên đó) và / hoặc từng mặt bằng",
        "list_groups": u"Hiển thị",
        "grp_sheets": u"1. Sheet",
        "grp_views": u"2. Mặt bằng",
        "list_sheet": u"%s - %s   (%d mặt bằng)",
        "list_on": u"   [sheet %s]",
        "list_off": u"   [chưa đặt lên sheet]",
        "list_ok": u"Dùng các bản vẽ này",
        "list_none": u"Mô hình không có mặt bằng nào.",
        "need_view": u"Hãy chọn ít nhất một mặt bằng.",
        "multi_status": u"Sẽ ghi kích thước %d mặt bằng, mỗi bản vẽ theo tỷ lệ và vùng cắt riêng: %s",
        "only_active": u"Tường trong theo đường và Đối tượng đang chọn chỉ dùng cho 'Bản vẽ đang mở'. "
                       u"Phòng: mọi phòng ở tầng của từng bản vẽ.",
        "big_batch": u"Bạn đã chọn %d bản vẽ. Việc này có thể mất một lúc. Tiếp tục?",
        "progress": u"AutoDim: bản vẽ {value} / {max_value}   (Cancel = hoàn tác toàn bộ)",
        "cancelled_batch": u"Đã hủy: không có thay đổi nào.",
        "done_multi": u"Đã thêm %d chuỗi kích thước vào %d bản vẽ (kiểu %s).",
        "failed_n": u"%d bản vẽ không ghi được kích thước: xem cửa sổ output.",
        "md_failed": u"### Bản vẽ không ghi được kích thước",
        "md_view": u"## AutoDim: %s (%d chuỗi)",
        "g_modes": u"2. Đối tượng ghi kích thước",
        "t_grids": u"Trục: chuỗi kích thước trục + tổng ở mỗi phía đã chọn",
        "t_exterior": u"Tường ngoài + lỗ cửa: tường nhìn thấy đầu tiên từ mép bản vẽ; hàng 1 chi tiết (+ trục), hàng 2 tổng",
        "t_line": u"Tường trong theo một đường: chọn 2 điểm, mọi tường cắt qua đều được ghi kích thước",
        "t_rooms": u"Phòng: chiều rộng + chiều sâu (phòng đang chọn, nếu không thì mọi phòng ở tầng này)",
        "t_selected": u"Đối tượng đang chọn: trục, tường, cột, cửa đi, cửa sổ (chọn 2 điểm)",
        "t_pick_linked": u"cho phép chọn thêm đối tượng trong file liên kết",
        "g_sides": u"3. Phía ghi kích thước (trục và tường ngoài)",
        "s_B": u"Dưới", "s_T": u"Trên", "s_L": u"Trái", "s_R": u"Phải",
        "g_settings": u"4. Thiết lập",
        "l_dim_type": u"Kiểu kích thước",
        "l_wall_ref": u"Đo tường tới",
        "wall_refs": [u"Mặt lõi (kết cấu)", u"Mặt hoàn thiện", u"Tim tường"],
        "l_min_seg": u"Gộp khi gần hơn (mm)",
        "l_min_seg_hint": u"bỏ các đoạn lớp trát / khe hở mô hình (mặc định 20)",
        "l_offset": u"Hàng 1 (mm giấy)",
        "l_offset_mid": u"cách mép bản vẽ    Khoảng cách hàng (mm)",
        "include_links": u"Gồm file liên kết",
        "openings": u"Lỗ cửa đi / cửa sổ",
        "grid_overall": u"Tổng trục (chỉ trục)",
        "line_grids": u"Đường chọn gồm cả trục",
        "skip_existing": u"Bỏ qua chuỗi đã có kích thước",
        "l_footer": u"Chỉ thêm kích thước vào các bản vẽ đã chọn. Ctrl+Z để hoàn tác toàn bộ.",
        "b_create": u"Tạo", "b_cancel": u"Hủy",
        "summary": u"Tìm thấy %d trục và %d tường thẳng (%d trong file liên kết); bỏ qua %d tường chỉ có "
                   u"lớp hoàn thiện (ốp / trát). Tường không song song với bản vẽ sẽ bị bỏ qua. "
                   u"Khi bật vùng cắt (crop), chỉ ghi kích thước phần bên trong.",
        "summary_err": u"Không đếm được đối tượng: %s",
        "need_mode": u"Hãy chọn ít nhất một đối tượng cần ghi kích thước.",
        "need_side": u"Hãy chọn ít nhất một phía cho trục / tường ngoài.",
        "bad_num": u"Hàng 1, khoảng cách hàng (mm giấy) và khoảng gộp (mm) phải là số, ví dụ 5, 5 và 20.",
        "no_window": u"Không mở được cửa sổ; không có thay đổi nào.\n\n%s",
        "pick_sel": u"AutoDim: chọn trục / tường / cột / cửa đi / cửa sổ, rồi bấm Finish",
        "pick_link": u"AutoDim: chọn đối tượng trong file liên kết, rồi bấm Finish (Esc = bỏ qua)",
        "pick_p1": u"AutoDim: điểm đầu của đường kích thước",
        "pick_p2": u"AutoDim: điểm cuối của đường kích thước",
        "cancelled": u"Đã hủy.",
        "nothing": u"Không có thay đổi nào.\n\n%s",
        "done": u"Đã thêm %d chuỗi kích thước vào '%s' (kiểu %s).",
        "none": u"Không thêm kích thước nào (không có thay đổi).",
        "see_out": u"%d bị bỏ qua, %d ghi chú: xem cửa sổ output.",
        "undo": u"Ctrl+Z để xóa toàn bộ.",
        "md_line": u"- **%s**: %d tham chiếu, %s mm",
        "md_skipped": u"### Bị bỏ qua",
        "md_notes": u"### Ghi chú",
    },
}

doc = revit.doc
uidoc = revit.uidoc
view = doc.ActiveView
config = script.get_config()          # remembers the last choices between clicks
output = script.get_output()

# What the button can work on: the open plan, the viewports of the open sheet
# (the selected ones, else all of them), or views ticked in a list.
ACTIVE_PLAN = core.is_plan(view)
SHEET = view if isinstance(view, DB.ViewSheet) else None
if SHEET is not None:
    SHEET_IDS, SHEET_NOTES, SHEET_SEL = core.views_on_sheet(doc, SHEET, list(uidoc.Selection.GetElementIds()))
else:
    SHEET_IDS, SHEET_NOTES, SHEET_SEL = [], [], False
DOC_KEY = doc.PathName or doc.Title   # the remembered list belongs to this model only
BIG_BATCH = 20                        # ask before more views than this


def remembered(key, default):
    try:
        val = config.get_option(key, default)
        return default if val is None else val
    except Exception:
        return default


def to_float(text, default):
    try:
        return float((text or u"").replace(u",", u"."))
    except Exception:
        return default


LANG = remembered("lang", "en")
if LANG not in TXT:
    LANG = "en"


def T(key):
    return TXT[LANG][key]


class AutoDimWindow(forms.WPFWindow):
    def __init__(self):
        forms.WPFWindow.__init__(self, script.get_bundle_file("ui.xaml"))
        self.inputs = None
        self._ready = False
        self._counts = None
        self.vmode = "active"
        self.view_ids = []
        d = core.DEFAULTS
        # views: remembered list (same model only, plans that still exist)
        self.list_ids = []
        if remembered("list_doc", u"") == DOC_KEY:
            for n in remembered("list_ids", []) or []:
                try:
                    if core.is_plan(doc.GetElement(core.eid(n))):
                        self.list_ids.append(int(n))
                except Exception:
                    pass
        self.r_active.IsEnabled = ACTIVE_PLAN
        self.r_sheet.IsEnabled = bool(SHEET_IDS)
        if ACTIVE_PLAN:
            self.r_active.IsChecked = True
        elif SHEET_IDS:
            self.r_sheet.IsChecked = True
        else:
            self.r_list.IsChecked = True
        # modes, sides, flags
        modes = remembered("modes", list(d["modes"]))
        for m in MODES:
            getattr(self, "m_" + m).IsChecked = m in modes
        sides = remembered("sides", list(d["sides"]))
        for s in "BTLR":
            getattr(self, "s_" + s).IsChecked = s in sides
        for f in FLAGS:
            getattr(self, f).IsChecked = bool(remembered(f, d[f]))
        self.pick_linked.IsChecked = bool(remembered("pick_linked", False))
        # dimension types: AV_ first
        names = core.linear_dim_type_names(doc)
        names.sort(key=lambda n: (0 if n.startswith("AV_") else 1, n))
        self.dim_type.ItemsSource = names
        want = remembered("dim_type", d["dim_type"])
        self.dim_type.SelectedItem = want if want in names else (names[0] if names else None)
        wr = remembered("wall_ref", d["wall_ref"])
        self._wall_index = WALL_KEYS.index(wr) if wr in WALL_KEYS else 0
        self.min_seg_mm.Text = str(remembered("min_seg_mm", d["min_seg_mm"]))
        if remembered("cfg_version", 1) < 3:
            # v3 defaults come from the user's corrections (5 / 5 mm outside the crop):
            # don't keep offsets remembered from earlier versions (10 / 7)
            self.offset_mm.Text = str(d["offset_mm"])
            self.row_gap_mm.Text = str(d["row_gap_mm"])
        else:
            self.offset_mm.Text = str(remembered("offset_mm", d["offset_mm"]))
            self.row_gap_mm.Text = str(remembered("row_gap_mm", d["row_gap_mm"]))
        if ACTIVE_PLAN:
            self.count_elements()
        # language list last, then label everything
        self.lang.ItemsSource = [l[1] for l in LANGS]
        self.lang.SelectedIndex = [l[0] for l in LANGS].index(LANG)
        self._ready = True
        self.apply_lang()

    def count_elements(self):
        """Cheap count of what the tool can see (shown under the settings)."""
        try:
            srcs = core.sources(doc, view, True)
            crop = core.crop_xy(view)
            grids = core.collect_grids(doc, view, srcs, crop)
            fin = []
            walls, _ = core.collect_walls(doc, view, srcs, crop, core.cut_z(view), fin)
            n_link = len([w for w in walls if w.src.link is not None])
            self._counts = (len(grids), len(walls), n_link, len(fin))
        except Exception as e:
            self._counts = e

    def apply_lang(self):
        """Put every text of the window in the chosen language."""
        for key in ("g_views", "g_modes", "g_sides", "g_settings"):
            getattr(self, key).Header = T(key)
        for key in ("t_grids", "t_exterior", "t_line", "t_rooms", "t_selected", "t_pick_linked",
                    "l_dim_type", "l_wall_ref", "l_min_seg", "l_min_seg_hint", "l_offset",
                    "l_offset_mid", "l_footer"):
            getattr(self, key).Text = T(key)
        for key in ("s_B", "s_T", "s_L", "s_R", "b_create", "b_cancel", "b_choose") + tuple(FLAGS):
            getattr(self, key).Content = T(key)
        idx = self.wall_ref.SelectedIndex if self.wall_ref.SelectedIndex >= 0 else self._wall_index
        self.wall_ref.ItemsSource = T("wall_refs")
        self.wall_ref.SelectedIndex = idx
        self.view_info.Text = T("view") % view.Name
        self.update_views()

    # ---- views ------------------------------------------------------------
    def view_mode(self):
        if self.r_active.IsChecked:
            return "active"
        if self.r_sheet.IsChecked:
            return "sheet"
        return "list"

    def chosen_ids(self):
        mode = self.view_mode()
        if mode == "active":
            return [core.iv(view.Id)] if ACTIVE_PLAN else []
        if mode == "sheet":
            return list(SHEET_IDS)
        return list(self.list_ids)

    def update_views(self):
        """Labels of the three view choices, which modes are allowed, and the summary line."""
        if ACTIVE_PLAN:
            self.t_active.Text = T("t_active") % (view.Name, view.Scale)
        else:
            self.t_active.Text = T("t_active_no")
        if SHEET_IDS:
            key = "t_sheet_sel" if SHEET_SEL else "t_sheet_all"
            self.t_sheet.Text = T(key) % (SHEET.SheetNumber, len(SHEET_IDS))
        else:
            self.t_sheet.Text = T("t_sheet_no")
        self.t_list.Text = T("t_list") % len(self.list_ids)
        # line / selected need clicks in the open view: only with "This view"
        single = self.view_mode() == "active"
        for box in (self.m_line, self.m_selected, self.pick_linked):
            box.IsEnabled = single
        if single:
            if isinstance(self._counts, tuple):
                self.status.Text = T("summary") % self._counts
            elif self._counts is None:
                self.status.Text = u""
            else:
                self.status.Text = T("summary_err") % self._counts
        else:
            ids = self.chosen_ids()
            names = []
            for n in ids[:6]:
                v = doc.GetElement(core.eid(n))
                names.append(v.Name if v is not None else str(n))
            if len(ids) > 6:
                names.append(u"…")
            self.status.Text = T("multi_status") % (len(ids), u", ".join(names)) + u"\n" + T("only_active")

    def views_changed(self, sender, args):
        if self._ready:
            self.update_views()

    def choose_click(self, sender, args):
        """List of sheets (each = all its plan views) and single plan views to tick."""
        sheets, views = core.view_choices(doc)
        if not views:
            forms.alert(T("list_none"), title=TITLE)
            return
        chosen = set(self.list_ids)
        covered = set()
        by_label = {}

        def label(text):
            while text in by_label:          # never two rows with the same text
                text += u" "
            return text

        sh_items, v_items = [], []
        for num, name, ids in sheets:
            lab = label(T("list_sheet") % (num, name, len(ids)))
            by_label[lab] = ids
            on = bool(ids) and all(i in chosen for i in ids)
            if on:
                covered.update(ids)
            sh_items.append(forms.TemplateListItem(lab, checked=on))
        for vid, text, num in views:
            lab = label(text + (T("list_on") % num if num else T("list_off")))
            by_label[lab] = [vid]
            v_items.append(forms.TemplateListItem(lab, checked=(vid in chosen and vid not in covered)))
        ctx = OrderedDict()
        if sh_items:
            ctx[T("grp_sheets")] = sh_items
        ctx[T("grp_views")] = v_items
        picked = forms.SelectFromList.show(ctx, title=T("list_title"), multiselect=True,
                                           button_name=T("list_ok"), group_selector_title=T("list_groups"),
                                           sort_groups="unsorted", width=720, height=560)
        if picked is None:
            return
        ids = []
        for lab in picked:
            for i in by_label.get(u"%s" % lab, []):
                if i not in ids:
                    ids.append(i)
        self.list_ids = ids
        self.r_list.IsChecked = True
        self.update_views()

    def lang_changed(self, sender, args):
        global LANG
        if not self._ready or self.lang.SelectedIndex < 0:
            return
        LANG = LANGS[self.lang.SelectedIndex][0]
        self.apply_lang()

    def cancel_click(self, sender, args):
        self.Close()

    def create_click(self, sender, args):
        vmode = self.view_mode()
        ids = self.chosen_ids()
        if not ids:
            forms.alert(T("need_view"), title=TITLE)
            return
        ticked = [m for m in MODES if getattr(self, "m_" + m).IsChecked]
        if vmode == "active":
            modes = ticked
        else:
            modes = [m for m in ticked if m not in ("line", "selected")]
        if not modes:
            forms.alert(T("need_mode"), title=TITLE)
            return
        sides = [s for s in "BTLR" if getattr(self, "s_" + s).IsChecked]
        if ("grids" in modes or "exterior" in modes) and not sides:
            forms.alert(T("need_side"), title=TITLE)
            return
        off = to_float(self.offset_mm.Text, -1)
        gap = to_float(self.row_gap_mm.Text, -1)
        mseg = to_float(self.min_seg_mm.Text, -1)
        if off < 0 or gap <= 0 or mseg < 0:
            forms.alert(T("bad_num"), title=TITLE)
            return
        inp = {"modes": modes, "sides": sides, "offset_mm": off, "row_gap_mm": gap,
               "min_seg_mm": mseg,
               "dim_type": u"%s" % self.dim_type.SelectedItem,
               "wall_ref": WALL_KEYS[max(0, self.wall_ref.SelectedIndex)],
               "lang": LANG}
        for f in FLAGS:
            inp[f] = bool(getattr(self, f).IsChecked)
        self.pick_links = bool(self.pick_linked.IsChecked)
        if len(ids) > BIG_BATCH and not forms.alert(T("big_batch") % len(ids), title=TITLE, yes=True, no=True):
            return
        # remember for next time
        for k, v in inp.items():
            config.set_option(k, v)
        config.set_option("modes", ticked)       # keep line / selected ticks for "This view"
        config.set_option("pick_linked", self.pick_links)
        config.set_option("list_ids", list(self.list_ids))
        config.set_option("list_doc", DOC_KEY)
        config.set_option("cfg_version", 3)
        script.save_config()
        self.inputs = inp
        self.vmode = vmode
        self.view_ids = ids
        self.Close()


def print_report(rep, title):
    """One view's strings, skipped items and notes in the output window."""
    output.print_md(title)
    for c in rep["created"]:
        output.print_md(T("md_line") % (c["tag"], c["refs"], u" | ".join(str(v) for v in c["mm"])))
    if rep["skipped"]:
        output.print_md(T("md_skipped"))
        for s in rep["skipped"]:
            output.print_md(u"- %s" % s)
    if rep["warnings"]:
        output.print_md(T("md_notes"))
        for w in rep["warnings"]:
            output.print_md(u"- %s" % w)


def run_batch(view_ids, extra_notes):
    """Selected viewports / list: every view one after the other, one Ctrl+Z for all.
    A view that fails is reported and the others go on; Cancel undoes everything."""
    tg = DB.TransactionGroup(doc, "AV AutoDim (%d views)" % len(view_ids))
    tg.Start()
    res, error = None, None
    try:
        with forms.ProgressBar(title=T("progress"), cancellable=True) as pb:
            def progress(i, n, name):
                if pb.cancelled:
                    return False
                pb.update_progress(i + 1, n)
                return True
            res = core.run_views(doc, uidoc, inputs, view_ids, progress)
        if res["stopped"] or not res["count"]:
            tg.RollBack()
        else:
            tg.Assimilate()
    except Exception as e:
        error = core.tr(u"%s" % e, LANG)
    finally:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
    if error is not None:
        forms.alert(T("nothing") % error, title=TITLE, exitscript=True)
    if res["stopped"]:
        forms.alert(T("cancelled_batch"), title=TITLE, exitscript=True)

    failed = list(extra_notes) + res["failed"]
    total = res["count"]
    for rep in res["reports"]:
        print_report(rep, T("md_view") % (rep["view"], rep["count"]))
    if failed:
        output.print_md(T("md_failed"))
        for f in failed:
            output.print_md(u"- %s" % f)
    n_done = len([r for r in res["reports"] if r["count"]])
    dt = res["reports"][0]["dim_type"] if res["reports"] else inputs["dim_type"]
    lines = [T("done_multi") % (total, n_done, dt) if total else T("none")]
    if failed:
        lines += [u"", T("failed_n") % len(failed)]
    n_sk = sum(len(r["skipped"]) for r in res["reports"])
    n_w = sum(len(r["warnings"]) for r in res["reports"])
    if n_sk or n_w:
        lines += [u"", T("see_out") % (n_sk, n_w)]
    if total:
        lines += [u"", T("undo")]
    forms.alert(u"\n".join(lines), title=TITLE)
    # no script.exit() here: pyRevit 7 treats SystemExit as a failed command and
    # rolls the whole command back (the dimensions vanished after the message, 2026-10-24).
    # A successful run must simply end.


# ---------------------------------------------------------------------------
# 1. window (the open view may be a plan, a sheet or anything else: the list always works)
# ---------------------------------------------------------------------------
try:
    win = AutoDimWindow()
except Exception as err:
    forms.alert(T("no_window") % err, title=TITLE, exitscript=True)
win.ShowDialog()
if not win.inputs:
    script.exit()
inputs = win.inputs
modes = inputs["modes"]

def run_active():
    """This view: picks (line / selected modes) and the run, all in one undo step."""
    tg = DB.TransactionGroup(doc, "AV AutoDim")
    tg.Start()
    report, error = None, None
    try:
        if "selected" in modes:
            sel = [[int(i.Value), 0] for i in uidoc.Selection.GetElementIds()]
            if not sel:
                refs = uidoc.Selection.PickObjects(ObjectType.Element, T("pick_sel"))
                sel = [[int(r.ElementId.Value), 0] for r in refs]
            if win.pick_links:
                try:
                    lrefs = uidoc.Selection.PickObjects(ObjectType.LinkedElement, T("pick_link"))
                    sel += [[int(r.LinkedElementId.Value), int(r.ElementId.Value)] for r in lrefs]
                except OperationCanceledException:
                    pass
            inputs["selected"] = sel
        if "line" in modes or "selected" in modes:
            if view.SketchPlane is None and view.GenLevel is not None:
                t = DB.Transaction(doc, "AutoDim work plane")
                t.Start()
                view.SketchPlane = DB.SketchPlane.Create(doc, view.GenLevel.Id)
                t.Commit()
            p1 = uidoc.Selection.PickPoint(T("pick_p1"))
            p2 = uidoc.Selection.PickPoint(T("pick_p2"))
            inputs["line_ft"] = [[p1.X, p1.Y], [p2.X, p2.Y]]
        report = core.run(doc, uidoc, inputs)
        if report["count"]:
            tg.Assimilate()
        else:
            tg.RollBack()
    except OperationCanceledException:
        error = T("cancelled")
    except Exception as e:
        error = core.tr(u"%s" % e, LANG)
    finally:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()

    if error is not None:
        forms.alert(T("nothing") % error, title=TITLE)
        return

    # report (no script.exit() after a successful run: see run_batch)
    n = report["count"]
    head = T("done") % (n, report["view"], report["dim_type"]) if n else T("none")
    lines = [head]
    if report["skipped"] or report["warnings"]:
        lines.append(u"")
        lines.append(T("see_out") % (len(report["skipped"]), len(report["warnings"])))
        print_report(report, u"## AutoDim: %s" % report["view"])
    if n:
        lines.append(u"")
        lines.append(T("undo"))
    forms.alert(u"\n".join(lines), title=TITLE)


# ---------------------------------------------------------------------------
# 2. run: several views (sheet / list) or the open view
# ---------------------------------------------------------------------------
if win.vmode != "active":
    notes = [core.tr(n, LANG) for n in SHEET_NOTES] if win.vmode == "sheet" else []
    run_batch(win.view_ids, notes)
else:
    run_active()
