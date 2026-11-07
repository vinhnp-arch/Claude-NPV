# -*- coding: utf-8 -*-
"""
Dàn trang tự động - four-step window (What -> Preset -> Room finishes -> Create)
===============================================================================
Sketch OK'd by the user 2026-11-06 (chat mockup): 1 kind / callout / levels / views, 2 preset + check
against the model (offer the templates of the user's own sheets of the same kind) + title block ticks
(all off until picked, user 2026-11-06) + author, 3 room finishes (numbered map, tick + type + height,
height capped at the storey), 4 summary + time estimate + Create. Built to references/03_tool-ui-direction.md:
step bar, chips, live panel on the right, one blue main button, EN | VI remembered, Arial, every WPF handler
wrapped (`safe`), no loop variable reuses a window part, no DoubleCollection([..]).

READ-ONLY window (scans use the tools' own rolled-back searches). After ShowDialog: .choice = "create" and
.plan (input of av_dan_trang_tu_dong.run_chain) | None. .remember = settings to keep. IronPython 2.7.
"""
from System.Windows import (Window, Thickness, WindowStartupLocation, ResizeMode, VerticalAlignment,
                            TextWrapping, FontWeights, CornerRadius, HorizontalAlignment)
from System.Windows.Controls import (TextBlock, StackPanel, Orientation, Button, TextBox, ScrollViewer,
                                     ScrollBarVisibility, DockPanel, Dock, Border, CheckBox, ComboBox,
                                     Canvas, WrapPanel)
from System.Windows.Shapes import Polygon, Rectangle
from System.Windows.Media import SolidColorBrush, Color, Brushes, FontFamily, PointCollection
from System.Windows.Input import Cursors
from System.Windows.Controls import TextChangedEventHandler
from System.Windows import Point

import av_dan_trang_tu_dong as DT

LAST_ERROR = []
MAP_W = 330.0
MAP_H = 230.0

TXT = {
    "en": {"title": u"Dàn trang tự động", "s1": u"1 What", "s2": u"2 Preset", "s3": u"3 Room finishes",
           "s4": u"4 Create", "kind": u"Kind", "lift": u"Thang máy", "stair": u"Thang bộ", "apt": u"Căn hộ",
           "which": u"Which", "new_co": u"+ New callout on a plan…", "parent": u"Plan", "find": u"Find cores",
           "found": u"Found", "on_sheets": u"already on %s", "levels": u"Levels from", "to": u"to",
           "views": u"Views", "preset": u"Preset", "no_preset": u"(no preset: tool defaults)",
           "check": u"Check against this model", "use_offer": u"Use the ones of my sheets %s",
           "offer_none": u"No sheet of this kind in the model to copy from.",
           "kp": u"Keyplan", "kp_keep": u"as the preset", "kp_none": u"no keyplan", "kp_new": u"make new: ",
           "kp_link": u"from", "host": u"(this model)", "numbers": u"First sheet number",
           "tb": u"Title block", "tb_ticks": u"Ticks (all off until you pick)", "author": u"Author / drawn by",
           "author_tip": u"Text parameter of the title block (or sheet) to fill on the new sheets; empty = left as is.",
           "jobs": u"Sheets", "rf": u"Build finishes (no labels)", "ceil": u"Ceilings", "floor": u"Floors",
           "scan": u"Find spaces", "scan_tip": u"Searches rooms + spaces without a Room on the existing callouts "
           u"(rolled back). About 30 s per level.", "type": u"type", "height": u"mm",
           "not_scanned": u"Not searched yet: click Find spaces.",
           "later": u"%s: no callout yet; its rooms are matched at Create by position (Cần xác nhận lại).",
           "rf_skip": u"Already-built finishes are skipped at Create.",
           "annot": u"Auto annotate (dims, tags, material legend)", "tidy": u"Sắp xếp trang (last)",
           "qa": u"QA check", "qa_tip": u"Runs under CPython only (06_qa-check): run it from Claude for now.",
           "est": u"About %d min of Revit work (first run's speeds, Cần xác nhận lại).",
           "undo": u"One Ctrl+Z per step (callout, keyplan, sheets, finishes, annotate, tidy).",
           "back": u"Back", "next": u"Next", "cancel": u"Cancel", "create": u"Create",
           "e_callout": u"Pick a callout (or a new one).", "e_levels": u"Pick the levels.",
           "e_views": u"Tick at least one view.", "e_bad": u"Fix the red items of the check first.",
           "e_jobs": u"%s", "e_num": u"Type the first sheet number.", "e_pick": u"Find the cores, then pick one.",
           "e_kpname": u"Type the new keyplan's name.", "e_h": u"Heights must be numbers (mm).",
           "error": u"Error: %s", "jobs_n": u"%d sheet(s) · %d view(s)", "busy": u"Working…",
           "sum_co": u"Callout: %s", "sum_new": u"New callout: %s on %s", "sum_kp": u"New keyplan: %s",
           "sum_rf": u"Finishes to build: %d", "names": u"Numbers and names", "too_big": u"Bigger than the callout: not this core's room (not ticked).", "iso": u"ISO numbers",
           "iso_tip": u"Numbers <stage>.<folder>.<next free> and the two filter parameters from the preset (company "
           u"naming). Off = your own numbers from the first one.", "code": u"Code in the name",
           "per_sheet": u"Levels per sheet", "auto": u"Auto", "more": u"… %d more · show", "cell_fit": u"levels per sheet: auto"},
    "vi": {"title": u"Dàn trang tự động", "s1": u"1 Cái gì", "s2": u"2 Preset", "s3": u"3 Hoàn thiện phòng",
           "s4": u"4 Tạo", "kind": u"Loại", "lift": u"Thang máy", "stair": u"Thang bộ", "apt": u"Căn hộ",
           "which": u"Cái nào", "new_co": u"+ Callout mới trên mặt bằng…", "parent": u"Mặt bằng",
           "find": u"Tìm lõi", "found": u"Tìm được", "on_sheets": u"đã có trên %s", "levels": u"Tầng từ",
           "to": u"đến", "views": u"View", "preset": u"Preset", "no_preset": u"(không có preset: mặc định)",
           "check": u"Kiểm tra với model này", "use_offer": u"Dùng theo sheet của tôi %s",
           "offer_none": u"Model chưa có sheet loại này để lấy theo.",
           "kp": u"Keyplan", "kp_keep": u"theo preset", "kp_none": u"không keyplan", "kp_new": u"tạo mới: ",
           "kp_link": u"từ", "host": u"(model này)", "numbers": u"Số sheet đầu tiên",
           "tb": u"Khung tên", "tb_ticks": u"Ô tick (tắt hết đến khi chọn)", "author": u"Người vẽ",
           "author_tip": u"Tham số chữ của khung tên (hoặc sheet) điền vào các sheet mới; trống = giữ nguyên.",
           "jobs": u"Sheet", "rf": u"Dựng hoàn thiện (không ghi chú)", "ceil": u"Trần", "floor": u"Sàn",
           "scan": u"Tìm phòng", "scan_tip": u"Tìm phòng + không gian chưa có Room trên các callout đã có "
           u"(hoàn tác ngay). Khoảng 30 s mỗi tầng.", "type": u"loại", "height": u"mm",
           "not_scanned": u"Chưa tìm: bấm Tìm phòng.",
           "later": u"%s: chưa có callout; phòng được khớp theo vị trí khi Tạo (Cần xác nhận lại).",
           "rf_skip": u"Hoàn thiện đã có sẽ được bỏ qua khi Tạo.",
           "annot": u"Auto annotate (kích thước, tag, chú thích vật liệu)", "tidy": u"Sắp xếp trang (cuối)",
           "qa": u"Kiểm tra QA", "qa_tip": u"Chỉ chạy được bằng CPython (06_qa-check): tạm chạy qua Claude.",
           "est": u"Khoảng %d phút Revit làm việc (tốc độ lần chạy đầu, Cần xác nhận lại).",
           "undo": u"Mỗi bước một lần Ctrl+Z (callout, keyplan, sheet, hoàn thiện, ghi chú, sắp xếp).",
           "back": u"Quay lại", "next": u"Tiếp", "cancel": u"Huỷ", "create": u"Tạo",
           "e_callout": u"Chọn một callout (hoặc callout mới).", "e_levels": u"Chọn tầng.",
           "e_views": u"Chọn ít nhất một view.", "e_bad": u"Sửa các mục đỏ của phần kiểm tra trước.",
           "e_jobs": u"%s", "e_num": u"Nhập số sheet đầu tiên.", "e_pick": u"Bấm Tìm lõi rồi chọn một.",
           "e_kpname": u"Nhập tên keyplan mới.", "e_h": u"Cao độ phải là số (mm).",
           "error": u"Lỗi: %s", "jobs_n": u"%d sheet · %d view", "busy": u"Đang xử lý…",
           "sum_co": u"Callout: %s", "sum_new": u"Callout mới: %s trên %s", "sum_kp": u"Keyplan mới: %s",
           "sum_rf": u"Hoàn thiện sẽ dựng: %d", "names": u"Số và tên sheet", "too_big": u"Lớn hơn callout: không phải phòng của lõi này (không chọn).", "iso": u"Số theo ISO",
           "iso_tip": u"Số <giai đoạn>.<thư mục>.<số trống kế> và hai tham số lọc theo preset (quy định công ty). "
           u"Tắt = số của bạn, bắt đầu từ số đầu tiên.", "code": u"Mã trong tên",
           "per_sheet": u"Số tầng mỗi sheet", "auto": u"Tự động", "more": u"… thêm %d · hiện", "cell_fit": u"số tầng mỗi sheet: tự động"},
}
CHECK_WORDS = {"titleblock": u"title block", "view_type": u"view type", "template": u"template",
               "template_scale": u"template scale", "keyplan": u"keyplan", "legend": u"legend"}


def _brush(r, g, b):
    return SolidColorBrush(Color.FromRgb(r, g, b))


BLUE = _brush(30, 110, 210)
GREY = _brush(120, 120, 120)
LINE = _brush(205, 210, 218)
LIGHT = _brush(235, 240, 247)
ORANGE = _brush(214, 120, 20)
RED = _brush(200, 40, 40)
GREEN = _brush(40, 140, 70)
ARIAL = FontFamily("Arial")
STATUS_BRUSH = {"ok": GREEN, "warn": ORANGE, "bad": RED}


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
    wrapped.__name__ = getattr(fn, "__name__", "handler")
    return wrapped


class AutoWindow(Window):
    def __init__(self, doc, uidoc, remembered, setup=None, scanner=None, jobber=None):
        self.doc = doc
        self.uidoc = uidoc
        self.rem = remembered
        self.lang = remembered("lang", "en") if remembered("lang", "en") in TXT else "en"
        self.choice = None
        self.plan = None
        self.remember = {}
        self.step = 1
        self.done = set()
        self._building = False
        self.scanner = scanner or (lambda view: DT.scan_view(self.doc, view, self.lang))
        self.jobber = jobber or (lambda cfg: DT.build_jobs(self.doc, cfg))
        # --- model setup (19_/01_read_setup)
        if setup is None:
            res, ns = DT.read_setup(doc, "")
            setup = (res, ns["kind_of"])
        self.setup, self.kind_of = setup
        self.levels = self.setup.get("levels") or []
        self.presets, cur = DT.presets()
        self.preset_names = sorted(self.presets.keys())
        want = remembered("preset", u"") or cur
        self.preset = want if want in self.presets else (self.preset_names[0] if self.preset_names else u"")
        self.kind = remembered("kind", "lift") if remembered("kind", "lift") in DT.KIND_KEYS else "lift"
        self.callout_id = 0
        self.new_mode = False
        self.parent_id = 0
        self.items = []
        self.item_idx = -1
        self.lv_from = u""
        self.lv_to = u""
        self.view_on = {}
        self.offer = None
        self._offers = {}
        self.offer_used = False
        self.kp_mode = "keep"          # keep | none | new | <existing keyplan name>
        self.kp_name = u""
        self.kp_link = u""
        self.first_number = u""
        self.tb_ticks = set()          # user 2026-11-06: all off until picked
        self.author_param = remembered("author_param", u"")
        self.author_value = remembered("author_value", u"")
        self.jobs_res = None
        self.jobs_key = None
        self.rf_on = True
        self.rf_mode = "ceiling"
        self.scans = {}                # level id -> scan result (or {"error"})
        self.picks = {}                # (mode, level id, row key) -> {"on", "type", "height"}
        self.map_level = 0
        self.annot_on = True
        self.tidy_on = True
        self.show_all = False
        self._apply_preset()
        self._pick_default_callout()
        self.Width = 1040
        self.Height = 700
        self.MinWidth = 860
        self.MinHeight = 560
        self.ResizeMode = ResizeMode.CanResize
        self.WindowStartupLocation = WindowStartupLocation.CenterScreen
        self.FontFamily = ARIAL
        self.FontSize = 12
        self._build()
        self._refresh()

    # ------------------------------------------------------------------ texts / data
    def t(self, key):
        return TXT[self.lang].get(key, key)

    def _p(self):
        return self.presets.get(self.preset) or {}

    def _recipe(self):
        rows = DT.recipe_rows(self._p(), all_rows=True)
        if self.offer_used and self.offer:
            rows = DT.apply_offer(rows, self.offer)
        return rows

    def _apply_preset(self):
        p = self._p()
        self.view_on = {}
        for r in DT.recipe_rows(p):
            self.view_on[r[0]] = True
        self.iso = bool(p.get("wz_iso"))
        self.per_sheet = u"%s" % (p.get("lv_per_sheet") or "auto")
        self.code = None                # None = from the callout's name (callout_code)
        self.gd = p.get("val_gd") or u""
        self.tm = p.get("val_tm") or u""
        self.offer_used = False
        self.kp_mode = "keep"
        self.jobs_res = None

    def _callouts(self):
        out = []
        for c in self.setup.get("callouts") or []:
            if c.get("kind") == self.kind and c.get("view_type") == "plan":
                out.append(c)
        return out

    def _pick_default_callout(self):
        cs = self._callouts()
        self.callout_id = cs[0]["id"] if cs else 0
        self.new_mode = False
        self._levels_for_callout()

    def _callout(self):
        for c in self.setup.get("callouts") or []:
            if c["id"] == self.callout_id:
                return c
        return None

    def _levels_for_callout(self):
        c = self._callout()
        if c is not None and c.get("level"):
            self.lv_from = self.lv_to = c["level"]
        elif self.new_mode and self.parent_id:
            v = self.doc.GetElement(DT.eid(self.parent_id))
            if v is not None and v.GenLevel is not None:
                self.lv_from = self.lv_to = v.GenLevel.Name
        self.jobs_res = None
        self.scans = {}

    def _level_by_name(self, name):
        for l in self.levels:
            if l["name"] == name:
                return l
        return None

    def _keyplans(self):
        """Keyplan legend names (read once: keyplan_info reads every legend)."""
        if not hasattr(self, "_kp_cache"):
            import av_dan_trang as core
            self._kp_cache = [n for n, i in core.list_keyplans(self.doc)]
        return self._kp_cache

    def _check(self):
        p = self._p()
        key = (self.preset, self.offer_used, repr(self._recipe()), repr(sorted(self.view_on.items())))
        if getattr(self, "_check_key", None) != key:
            self._check_rows = DT.check_preset(self.doc, dict(p, **self._tb_override()),
                                               [r for r in self._recipe() if self.view_on.get(r[0])],
                                               p.get("scale"), keyplans=self._keyplans())
            self._check_key = key
        rows = self._check_rows
        out = []
        for st, what, detail in rows:
            if what == "keyplan" and self.kp_mode != "keep":
                continue
            out.append((st, what, detail))
        return out

    def _tb_override(self):
        if self.offer_used and self.offer and self.offer.get("titleblock"):
            return {"titleblock": self.offer["titleblock"]}
        return {}

    def _tb_label(self):
        import av_dan_trang as core
        return self._tb_override().get("titleblock") or self._p().get("titleblock") or \
            core.DEFAULTS["titleblock"]

    def _tb_full_label(self):
        import av_dan_trang as core
        t = core.find_titleblock(self.doc, {"titleblock": self._tb_label()})
        return core.titleblock_label(t) if t is not None else u""

    def _overrides(self):
        o = {}
        o.update(self._tb_override())
        if self.offer_used and self.offer:
            o["recipe"] = [r for r in self._recipe() if self.view_on.get(r[0])]
        if self.kp_mode == "none":
            o["location"] = False
        elif self.kp_mode == "new" and self.kp_name:
            o["keyplan"] = self.kp_name
        elif self.kp_mode not in ("keep", "none", "new"):
            o["keyplan"] = self.kp_mode
        return o

    def _views(self):
        return [r[0] for r in self._recipe() if self.view_on.get(r[0])]

    def _job_cfg(self):
        import av_dan_trang as core
        cfg = {"callout_id": self.callout_id, "preset": self.preset, "levels": [self.lv_from, self.lv_to],
               "per_sheet": self.per_sheet, "views": self._views(), "overrides": self._overrides(),
               "iso": self.iso}
        if self.first_number and not self.iso:
            cfg["first_number"] = self.first_number
        if self.code:
            cfg["code"] = self.code
        if not self.iso:
            sp = {}
            if self.gd:
                sp[core.SHEET_PARAMS[0]] = self.gd
            if self.tm:
                sp[core.SHEET_PARAMS[1]] = self.tm
            cfg["sheet_params"] = sp
        return cfg

    def _code_default(self):
        import av_dan_trang as core
        c = self._callout()
        return core.callout_code(c["name"]) if c else u""

    def _jobs(self, force=False):
        """19_/03_build_jobs for the current choices (cached on the inputs). None without a callout."""
        if self.new_mode or not self.callout_id:
            return None
        key = repr(sorted(self._job_cfg().items()))
        if force or self.jobs_res is None or key != self.jobs_key:
            try:
                self.jobs_res = self.jobber(self._job_cfg())
            except Exception as err:
                self.jobs_res = {"jobs": [], "ask": [u"%s" % err], "sheets": [], "notes": []}
            self.jobs_key = key
        return self.jobs_res

    def _job_levels(self):
        """[(level id, level name, callout id or 0)] of the planned sheets."""
        out = []
        jr = self.jobs_res or {}
        for j in jr.get("jobs") or []:
            for e in j.get("levels") or []:
                cid = e.get("callout_id") or 0
                lid = 0
                if cid:
                    v = self.doc.GetElement(DT.eid(cid))
                    if v is not None and v.GenLevel is not None:
                        lid = DT.iv(v.GenLevel.Id)
                elif e.get("level_id"):
                    lid = int(e["level_id"])
                elif e.get("host_plan_id"):
                    hp = self.doc.GetElement(DT.eid(e["host_plan_id"]))
                    if hp is not None and hp.GenLevel is not None:
                        lid = DT.iv(hp.GenLevel.Id)
                name = u""
                for l in self.levels:
                    if l["id"] == lid:
                        name = l["name"]
                out.append((lid, name, cid))
        return out

    def _rf_modes(self):
        out = []
        for s in self._views():
            k = DT.plan_kind_of_text(s)
            if k == "tran" and self.kind != "stair":
                out.append("ceiling")
            if k == "lat_san":
                out.append("floor")
        return out

    def _choices(self, mode):
        key = "_ch_" + mode
        if not hasattr(self, key):
            setattr(self, key, DT.finish_choices(self.doc, mode))
        return getattr(self, key)

    def _default_h(self, mode, lid, tname):
        names, best, mdef = self._choices(mode)
        lv = self.doc.GetElement(DT.eid(lid)) if lid else None
        h = DT.default_height(self.doc, lv, mode, tname, mdef)
        return u"" if h is None else u"%d" % int(round(h))

    def _too_big(self, lid, row):
        """A space larger than the callout's crop (e.g. the open basement around the core, P5 S08 4231 m2,
        dry run 2026-11-06) is not this core's room: never ticked by default."""
        sc = self.scans.get(lid) or {}
        crop = sc.get("crop")
        if not crop:
            return False
        crop_m2 = abs((crop[2] - crop[0]) * (crop[3] - crop[1])) * (DT.FT / 1000.0) ** 2
        return (row.get("area_m2") or 0) > crop_m2

    def _pick(self, mode, lid, row):
        key = (mode, lid, row["key"])
        if key not in self.picks:
            names, best, mdef = self._choices(mode)
            on = row.get("status") == "none" if mode == "floor" else True
            if self._too_big(lid, row):
                on = False
            self.picks[key] = {"on": on, "type": best, "height": self._default_h(mode, lid, best)}
        return self.picks[key]

    # ------------------------------------------------------------------ parts
    def _status(self, text, brush=None):
        self.status.Text = text
        self.status.Foreground = brush or GREY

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

    def _chip(self, text, on, handler, tip=None, enabled=True):
        chip = Border()
        chip.CornerRadius = CornerRadius(12)
        chip.Padding = Thickness(12, 4, 12, 4)
        chip.Margin = Thickness(0, 0, 6, 6)
        chip.BorderThickness = Thickness(1)
        chip.BorderBrush = BLUE if on else LINE
        chip.Background = BLUE if on else Brushes.White
        label = TextBlock()
        label.Text = text
        label.Foreground = Brushes.White if on else (Brushes.Black if enabled else GREY)
        chip.Child = label
        if tip:
            chip.ToolTip = tip
        if enabled and handler is not None:
            chip.Cursor = Cursors.Hand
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

    def _combo(self, labels, index, handler, width=260):
        cb = ComboBox()
        cb.Width = width
        cb.Margin = Thickness(0, 0, 8, 6)
        cb.HorizontalAlignment = HorizontalAlignment.Left
        for lab in labels:
            cb.Items.Add(lab)
        if 0 <= index < len(labels):
            cb.SelectedIndex = index
        cb.SelectionChanged += handler
        return cb

    def _edit_combo(self, values, text, handler, width=260):
        cb = ComboBox()
        cb.IsEditable = True
        cb.Width = width
        cb.Margin = Thickness(0, 0, 8, 6)
        for v in values:
            cb.Items.Add(v)
        cb.Text = text or u""
        cb.AddHandler(TextBox.TextChangedEvent, TextChangedEventHandler(handler))
        cb.SelectionChanged += handler
        return cb

    def _row(self, *kids):
        sp = StackPanel()
        sp.Orientation = Orientation.Horizontal
        sp.Margin = Thickness(0, 0, 0, 4)
        for k in kids:
            sp.Children.Add(k)
        return sp

    def _label(self, text, width=110):
        tb = self._text(text, GREY, wrap=False, margin=Thickness(0, 3, 6, 0))
        tb.Width = width
        return tb

    def _section(self, text):
        return self._text(text, bold=True, size=13, margin=Thickness(0, 10, 0, 6))

    # ------------------------------------------------------------------ frame
    def _build(self):
        self.Title = self.t("title")
        root = DockPanel()
        head = DockPanel()
        head.Margin = Thickness(14, 10, 14, 6)
        self.lang_panel = StackPanel()
        self.lang_panel.Orientation = Orientation.Horizontal
        DockPanel.SetDock(self.lang_panel, Dock.Right)
        head.Children.Add(self.lang_panel)
        self.title_tb = self._text(u"", bold=True, size=16, wrap=False)
        DockPanel.SetDock(self.title_tb, Dock.Top)
        head.Children.Add(self.title_tb)
        self.bar = StackPanel()
        self.bar.Orientation = Orientation.Horizontal
        head.Children.Add(self.bar)
        DockPanel.SetDock(head, Dock.Top)
        root.Children.Add(head)
        foot = DockPanel()
        foot.Margin = Thickness(14, 6, 14, 10)
        self.btns = StackPanel()
        self.btns.Orientation = Orientation.Horizontal
        DockPanel.SetDock(self.btns, Dock.Right)
        foot.Children.Add(self.btns)
        self.status = self._text(u"", GREY, wrap=True)
        self.status.VerticalAlignment = VerticalAlignment.Center
        foot.Children.Add(self.status)
        DockPanel.SetDock(foot, Dock.Bottom)
        root.Children.Add(foot)
        side = Border()
        side.Width = 360
        side.Background = LIGHT
        side.Padding = Thickness(12)
        side.Margin = Thickness(0, 0, 14, 0)
        sv2 = ScrollViewer()
        sv2.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        self.live = StackPanel()
        sv2.Content = self.live
        side.Child = sv2
        DockPanel.SetDock(side, Dock.Right)
        root.Children.Add(side)
        sv = ScrollViewer()
        sv.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        sv.Margin = Thickness(14, 0, 10, 0)
        self.body = StackPanel()
        sv.Content = self.body
        root.Children.Add(sv)
        self.Content = root

    def _refresh(self):
        self._building = True
        try:
            self.Title = self.t("title")
            self.title_tb.Text = self.t("title")
            self.lang_panel.Children.Clear()
            for code in ("en", "vi"):
                self.lang_panel.Children.Add(self._chip(code.upper(), self.lang == code, self._lang_handler(code)))
            self.bar.Children.Clear()
            for no in (1, 2, 3, 4):
                txt = self.t("s%d" % no)
                if no in self.done and no != self.step:
                    txt = u"✓ " + txt
                self.bar.Children.Add(self._chip(txt, no == self.step, self._goto_handler(no)))
            self.body.Children.Clear()
            [self._page1, self._page2, self._page3, self._page4][self.step - 1]()
            self._live()
            self.btns.Children.Clear()
            self.btns.Children.Add(self._button(self.t("cancel"), self.on_cancel))
            if self.step > 1:
                self.btns.Children.Add(self._button(self.t("back"), self.on_back))
            if self.step < 4:
                self.btns.Children.Add(self._button(self.t("next"), self.on_next, main=True))
            else:
                self.btns.Children.Add(self._button(self.t("create"), self.on_create, main=True))
        finally:
            self._building = False

    # ------------------------------------------------------------------ pages
    def _page1(self):
        b = self.body
        b.Children.Add(self._section(self.t("kind")))
        wp = WrapPanel()
        for k in DT.KIND_KEYS:
            wp.Children.Add(self._chip(self.t(k), self.kind == k, self._kind_handler(k)))
        b.Children.Add(wp)
        b.Children.Add(self._section(self.t("which")))
        cs = self._callouts()
        labels = []
        idx = -1
        for i in range(len(cs)):
            c = cs[i]
            lab = c["name"]
            if c.get("on_sheets"):
                lab += u"   (" + self.t("on_sheets") % u", ".join(c["on_sheets"][:3]) + u")"
            labels.append(lab)
            if c["id"] == self.callout_id and not self.new_mode:
                idx = i
        if self.kind != "apt":
            labels.append(self.t("new_co"))
            if self.new_mode:
                idx = len(labels) - 1
        self.cb_callout = self._combo(labels, idx, self.on_callout, 480)
        b.Children.Add(self.cb_callout)
        if self.new_mode:
            plans = self._floor_plans()
            pidx = -1
            for i in range(len(plans)):
                if plans[i][0] == self.parent_id:
                    pidx = i
            self.cb_parent = self._combo([p[1] for p in plans], pidx, self.on_parent, 360)
            b.Children.Add(self._row(self._label(self.t("parent")), self.cb_parent,
                                     self._button(self.t("find"), self.on_find)))
            if self.items:
                self.cb_item = self._combo([u"%s  (%s)" % (it.get("name") or u"?", it.get("kind")) for it in
                                            self.items], self.item_idx, self.on_item, 360)
                b.Children.Add(self._row(self._label(self.t("found")), self.cb_item))
        names = [l["name"] for l in self.levels]
        fi = names.index(self.lv_from) if self.lv_from in names else -1
        ti = names.index(self.lv_to) if self.lv_to in names else -1
        self.cb_from = self._combo(names, fi, self.on_from, 150)
        self.cb_to = self._combo(names, ti, self.on_to, 150)
        b.Children.Add(self._section(self.t("levels")))
        b.Children.Add(self._row(self.cb_from, self._label(self.t("to"), 30), self.cb_to))
        b.Children.Add(self._section(self.t("views")))
        wp2 = WrapPanel()
        for r in DT.recipe_rows(self._p(), all_rows=True):
            wp2.Children.Add(self._chip(r[0], bool(self.view_on.get(r[0])), self._view_handler(r[0])))
        b.Children.Add(wp2)

    def _floor_plans(self):
        from pyrevit import DB
        out = []
        for v in DB.FilteredElementCollector(self.doc).OfClass(DB.ViewPlan):
            if v.IsTemplate or v.IsCallout or v.ViewType != DB.ViewType.FloorPlan or v.GenLevel is None:
                continue
            out.append((DT.iv(v.Id), u"%s  [%s]" % (v.Name, v.GenLevel.Name), v.GenLevel.ProjectElevation))
        out.sort(key=lambda x: (x[2], x[1]))
        return out

    def _page2(self):
        b = self.body
        b.Children.Add(self._section(self.t("preset")))
        labels = list(self.preset_names) or [self.t("no_preset")]
        idx = self.preset_names.index(self.preset) if self.preset in self.preset_names else 0
        self.cb_preset = self._combo(labels, idx, self.on_preset, 360)
        b.Children.Add(self.cb_preset)
        b.Children.Add(self._section(self.t("check")))
        rows = self._check()
        for st, what, detail in rows:
            mark = {"ok": u"✓", "warn": u"!", "bad": u"✕"}[st]
            b.Children.Add(self._text(u"%s  %s: %s" % (mark, CHECK_WORDS.get(what, what), detail),
                                      STATUS_BRUSH[st], wrap=True, margin=Thickness(0, 0, 0, 2)))
        if self.offer is None:
            if self.kind not in self._offers:      # reads every sheet: once per kind
                self._offers[self.kind] = DT.offer_from_sheets(self.doc, self.kind, self.kind_of) or {}
            self.offer = self._offers[self.kind]
        if self.offer.get("sheets"):
            sh = self.offer["sheets"]
            label = u"%s–%s" % (sh[0], sh[-1]) if len(sh) > 1 else sh[0]
            b.Children.Add(self._chip(self.t("use_offer") % label, self.offer_used, self.on_offer,
                                      tip=u"%s\n%s" % (self.offer.get("titleblock"), u"\n".join(
                                          [u"%s: %s / %s" % (k, v[0], v[1]) for k, v in
                                           self.offer.get("rows", {}).items() if v]))))
        elif [r for r in rows if r[0] != "ok"]:
            b.Children.Add(self._text(self.t("offer_none"), ORANGE))
        # keyplan
        p = self._p()
        if p.get("loc_on") and p.get("wz_loc_kind") == "keyplan":
            import av_dan_trang as core
            b.Children.Add(self._section(self.t("kp")))
            kps = self._keyplans()
            opts = [self.t("kp_keep") + u" (%s)" % (p.get("wz_keyplan") or u"-"), self.t("kp_none")] + kps + \
                [self.t("kp_new")]
            keys = ["keep", "none"] + kps + ["new"]
            idx = keys.index(self.kp_mode) if self.kp_mode in keys else 0
            self._kp_keys = keys
            self.cb_kp = self._combo(opts, idx, self.on_kp, 360)
            b.Children.Add(self.cb_kp)
            if self.kp_mode == "new":
                self.tx_kp = TextBox()
                self.tx_kp.Width = 220
                self.tx_kp.Text = self.kp_name
                self.tx_kp.TextChanged += self.on_kp_name
                links = [u""] + self._links()
                li = links.index(self.kp_link) if self.kp_link in links else 0
                self._link_keys = links
                self.cb_link = self._combo([self.t("host")] + links[1:], li, self.on_kp_link, 220)
                b.Children.Add(self._row(self.tx_kp, self._label(self.t("kp_link"), 30), self.cb_link))
        # numbers and names (03_build_jobs: ISO numbers, or own numbers from the first one)
        import av_dan_trang as core
        b.Children.Add(self._section(self.t("names")))
        wp = WrapPanel()
        wp.Children.Add(self._chip(self.t("iso"), self.iso, self.on_iso, tip=self.t("iso_tip")))
        b.Children.Add(wp)
        if not self.iso:
            self.tx_num = TextBox()
            self.tx_num.Width = 160
            self.tx_num.Text = self.first_number
            self.tx_num.TextChanged += self.on_num
            b.Children.Add(self._row(self._label(self.t("numbers"), 140), self.tx_num))
            self.cb_gd = self._edit_combo(core.sheet_param_values(self.doc, core.SHEET_PARAMS[0]), self.gd,
                                          self.on_gd)
            self.cb_tm = self._edit_combo(core.sheet_param_values(self.doc, core.SHEET_PARAMS[1]), self.tm,
                                          self.on_tm)
            b.Children.Add(self._row(self._label(core.SHEET_PARAMS[0], 140), self.cb_gd))
            b.Children.Add(self._row(self._label(core.SHEET_PARAMS[1], 140), self.cb_tm))
        self.tx_code = TextBox()
        self.tx_code.Width = 100
        self.tx_code.Text = self.code if self.code is not None else self._code_default()
        self.tx_code.TextChanged += self.on_code
        b.Children.Add(self._row(self._label(self.t("code"), 140), self.tx_code))
        wp = WrapPanel()
        wp.Children.Add(self._label(self.t("per_sheet"), 140))
        for val in ("auto", "1", "2", "3"):
            wp.Children.Add(self._chip(self.t("auto") if val == "auto" else val, self.per_sheet == val,
                                       self._per_handler(val)))
        b.Children.Add(wp)
        # title block
        b.Children.Add(self._section(self.t("tb") + u"  ·  " + self._tb_label()))
        yes, txt = DT.titleblock_params(self.doc, self._tb_full_label())
        self._tb_yes = yes
        if yes:
            b.Children.Add(self._text(self.t("tb_ticks"), GREY))
            wp = WrapPanel()
            for name in yes:
                wp.Children.Add(self._chip(name, name in self.tb_ticks, self._tb_handler(name)))
            b.Children.Add(wp)
        self._tb_txt = [u""] + txt
        ai = self._tb_txt.index(self.author_param) if self.author_param in self._tb_txt else 0
        self.cb_author = self._combo([u"-"] + txt, ai, self.on_author_param, 200)
        self.cb_author.ToolTip = self.t("author_tip")
        self.tx_author = TextBox()
        self.tx_author.Width = 200
        self.tx_author.Text = self.author_value
        self.tx_author.TextChanged += self.on_author_value
        b.Children.Add(self._row(self._label(self.t("author"), 120), self.cb_author, self.tx_author))

    def _links(self):
        from pyrevit import DB
        out = []
        for li in DB.FilteredElementCollector(self.doc).OfClass(DB.RevitLinkInstance):
            try:
                ld = li.GetLinkDocument()
                if ld is not None and ld.Title not in out:
                    out.append(ld.Title)
            except Exception:
                continue
        out.sort()
        return out

    def _page3(self):
        b = self.body
        modes = self._rf_modes()
        b.Children.Add(self._chip(self.t("rf"), self.rf_on and bool(modes), self.on_rf_toggle,
                                  enabled=bool(modes)))
        if not modes or not self.rf_on:
            return
        if self.rf_mode not in modes:
            self.rf_mode = modes[0]
        wp = WrapPanel()
        for md in modes:
            wp.Children.Add(self._chip(self.t("ceil" if md == "ceiling" else "floor"), self.rf_mode == md,
                                       self._mode_handler(md)))
        b.Children.Add(wp)
        btn = self._button(self.t("scan"), self.on_scan)
        btn.ToolTip = self.t("scan_tip")
        btn.HorizontalAlignment = HorizontalAlignment.Left
        btn.Margin = Thickness(0, 0, 0, 6)
        b.Children.Add(btn)
        b.Children.Add(self._text(self.t("rf_skip"), GREY))
        lvls = self._job_levels()
        names, best, mdef = self._choices(self.rf_mode)
        shown = 0
        for lid, lname, cid in lvls:
            if not cid:
                b.Children.Add(self._text(self.t("later") % lname, ORANGE))
                continue
            sc = self.scans.get(lid)
            b.Children.Add(self._section(lname))
            if sc is None:
                b.Children.Add(self._text(self.t("not_scanned"), GREY))
                continue
            if sc.get("error"):
                b.Children.Add(self._text(sc["error"], RED))
                continue
            for k in range(len(sc["rows"])):
                r = sc["rows"][k]
                if shown >= 60 and not self.show_all:
                    break
                shown += 1
                pk = self._pick(self.rf_mode, lid, r)
                cbx = CheckBox()
                cbx.IsChecked = bool(pk["on"])
                cbx.Margin = Thickness(0, 3, 6, 0)
                cbx.Click += self._pick_handler(self.rf_mode, lid, r["key"])
                lab = self._text(u"%d  %s %s  %.1f m²" % (k + 1, r.get("number") or u"", r.get("name") or u"",
                                                         r.get("area_m2") or 0), wrap=False,
                                 margin=Thickness(0, 3, 6, 0))
                lab.Width = 210
                if r.get("status") != "none":
                    lab.Foreground = GREY
                if self._too_big(lid, r):
                    lab.Foreground = ORANGE
                    lab.ToolTip = self.t("too_big")
                ti = names.index(pk["type"]) if pk["type"] in names else -1
                cbt = self._combo(names, ti, self._type_handler(self.rf_mode, lid, r["key"]), 170)
                tx = TextBox()
                tx.Width = 60
                tx.Text = pk["height"]
                tx.TextChanged += self._h_handler(self.rf_mode, lid, r["key"])
                b.Children.Add(self._row(cbx, lab, cbt, tx, self._text(self.t("height"), GREY, wrap=False)))
            if lid == self.map_level or not self.map_level:
                self.map_level = lid

    def _page4(self):
        b = self.body
        plan = self._make_plan()
        b.Children.Add(self._section(self.t("s4")))
        if self.new_mode and self.items and self.item_idx >= 0:
            it = self.items[self.item_idx]
            b.Children.Add(self._text(self.t("sum_new") % (it.get("name"), self._parent_name())))
        else:
            c = self._callout()
            b.Children.Add(self._text(self.t("sum_co") % (c["name"] if c else u"-")))
        if plan.get("keyplan_new"):
            b.Children.Add(self._text(self.t("sum_kp") % plan["keyplan_new"]["name"]))
        jr = self.jobs_res or {}
        for s in jr.get("sheets") or []:
            b.Children.Add(self._text(u"■ %s  %s  (%d)" % (s["number"], s["name"], s["views"]), BLUE))
            for d in s.get("levels") or []:
                b.Children.Add(self._text(u"     " + d, GREY, margin=Thickness(0, 0, 0, 1)))
        n_rf = 0
        for v in (plan.get("rf_picks") or {}).values():
            n_rf += len(v)
        if plan.get("rf_on"):
            b.Children.Add(self._text(self.t("sum_rf") % n_rf))
        wp = WrapPanel()
        wp.Margin = Thickness(0, 10, 0, 0)
        wp.Children.Add(self._chip(self.t("annot"), self.annot_on, self.on_annot))
        wp.Children.Add(self._chip(self.t("tidy"), self.tidy_on, self.on_tidy))
        wp.Children.Add(self._chip(self.t("qa"), False, None, tip=self.t("qa_tip"), enabled=False))
        b.Children.Add(wp)
        s, nv = DT.estimate_s(plan)
        b.Children.Add(self._text(self.t("est") % max(1, int(round(s / 60.0))), bold=True))
        b.Children.Add(self._text(self.t("undo"), GREY))
        for n in jr.get("notes") or []:
            b.Children.Add(self._text(u"· " + n, GREY))

    def _parent_name(self):
        v = self.doc.GetElement(DT.eid(self.parent_id)) if self.parent_id else None
        return v.Name if v is not None else u"-"

    # ------------------------------------------------------------------ live panel
    def _live(self):
        lv = self.live
        lv.Children.Clear()
        c = self._callout()
        head = self.items[self.item_idx].get("name") if (self.new_mode and 0 <= self.item_idx < len(self.items)) \
            else (c["name"] if c else u"-")
        lv.Children.Add(self._text(head or u"-", bold=True))
        lv.Children.Add(self._text(u"%s → %s  ·  %s" % (self.lv_from or u"-", self.lv_to or u"-",
                                                        u" + ".join(self._views()) or u"-"), GREY))
        jr = self._jobs() if self.step >= 2 else self.jobs_res
        if jr is not None:
            nv = 0
            for s in jr.get("sheets") or []:
                nv += s.get("views", 0)
                row = StackPanel()
                row.Orientation = Orientation.Horizontal
                row.Margin = Thickness(0, 2, 0, 2)
                box = Rectangle()
                box.Width = 34
                box.Height = 24
                box.Stroke = BLUE
                box.StrokeThickness = 1.5
                box.Fill = Brushes.White
                box.Margin = Thickness(0, 0, 8, 0)
                row.Children.Add(box)
                row.Children.Add(self._text(u"%s\n%s" % (s["number"], s["name"]), size=11,
                                            margin=Thickness(0, 0, 0, 0)))
                lv.Children.Add(row)
            lv.Children.Add(self._text(self.t("jobs_n") % (len(jr.get("sheets") or []), nv), bold=True))
            for a in jr.get("ask") or []:
                lv.Children.Add(self._text(u"✕ " + a, RED))
        if self.step >= 2 and hasattr(self, "_check_rows"):
            bars = WrapPanel()
            for st, what, detail in self._check_rows:
                bar = Rectangle()
                bar.Width = 22
                bar.Height = 6
                bar.Margin = Thickness(0, 4, 3, 0)
                bar.Fill = STATUS_BRUSH[st]
                bar.ToolTip = u"%s: %s" % (CHECK_WORDS.get(what, what), detail)
                bars.Children.Add(bar)
            lv.Children.Add(bars)
        if self.step == 3:
            self._map(lv)
        if self.step == 4 or jr is not None:
            s, nv = DT.estimate_s(self._make_plan(light=True))
            lv.Children.Add(self._text(u"≈ %d min" % max(1, int(round(s / 60.0))), BLUE, bold=True,
                                       margin=Thickness(0, 8, 0, 0)))

    def _map(self, panel):
        """Numbered map of the spaces of one scanned level (red = no finish yet, blue = ticked)."""
        sc = self.scans.get(self.map_level)
        if not sc or sc.get("error") or not sc.get("rows"):
            return
        rows = sc["rows"]
        xs, ys = [], []
        for r in rows:
            for pt in r.get("outline") or []:
                xs.append(pt[0])
                ys.append(pt[1])
        if not xs:
            return
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        k = min(MAP_W / max(x1 - x0, 1e-6), MAP_H / max(y1 - y0, 1e-6)) * 0.95
        cv = Canvas()
        cv.Width = MAP_W
        cv.Height = MAP_H
        cv.Background = Brushes.White
        cv.Margin = Thickness(0, 8, 0, 0)
        for i in range(len(rows)):
            r = rows[i]
            pts = PointCollection()
            for pt in r.get("outline") or []:
                pts.Add(Point((pt[0] - x0) * k + 4, MAP_H - ((pt[1] - y0) * k + 4)))
            poly = Polygon()
            poly.Points = pts
            pk = self.picks.get((self.rf_mode, self.map_level, r["key"]))
            poly.Stroke = BLUE if (pk and pk["on"]) else (RED if r.get("status") == "none" else GREY)
            poly.StrokeThickness = 1.2
            poly.ToolTip = u"%d  %s %s" % (i + 1, r.get("number") or u"", r.get("name") or u"")
            cv.Children.Add(poly)
            num = TextBlock()
            num.Text = u"%d" % (i + 1)
            num.FontSize = 10
            Canvas.SetLeft(num, (r["x"] - x0) * k + 1)
            Canvas.SetTop(num, MAP_H - ((r["y"] - y0) * k + 10))
            cv.Children.Add(num)
        panel.Children.Add(cv)

    # ------------------------------------------------------------------ plan
    def _make_plan(self, light=False):
        jr = self.jobs_res or {}
        plan = {"lang": self.lang, "kind": self.kind, "preset": self.preset, "levels": [self.lv_from, self.lv_to],
                "views": self._views(), "per_sheet": "auto", "overrides": self._overrides(),
                "jobs": jr.get("jobs") or [], "annot_on": self.annot_on, "tidy_on": self.tidy_on,
                "rf_on": self.rf_on and bool(self._rf_modes())}
        jc = self._job_cfg()
        for k in ("iso", "first_number", "code", "sheet_params", "per_sheet"):
            if k in jc:
                plan[k] = jc[k]
        if self.new_mode:
            plan["n_sheets_guess"] = 1
            if 0 <= self.item_idx < len(self.items):
                plan["new_callout"] = {"parent_id": self.parent_id, "item": self.items[self.item_idx]}
        else:
            plan["callout_id"] = self.callout_id
        if self.kp_mode == "new" and self.kp_name:
            plan["keyplan_new"] = {"name": self.kp_name, "link": self.kp_link, "level": self.lv_from}
        if light:
            return plan
        plan["tb_yes"] = list(getattr(self, "_tb_yes", []) or [])
        plan["tb_ticks"] = sorted(self.tb_ticks)
        plan["tb_texts"] = {self.author_param: self.author_value} if self.author_param and self.author_value else {}
        picks = {}
        later = False
        for lid, lname, cid in self._job_levels():
            if not cid:
                later = True
        for (mode, lid, key), pk in self.picks.items():
            if not pk["on"] or not pk["type"]:
                continue
            sc = self.scans.get(lid) or {}
            for r in sc.get("rows") or []:
                if r["key"] == key:
                    h = None
                    try:
                        h = float((pk["height"] or u"").replace(u",", u".")) if pk["height"] else None
                    except ValueError:
                        h = None
                    picks.setdefault(mode, []).append({"x": r["x"], "y": r["y"], "type": pk["type"], "height": h,
                                                       "area_m2": r.get("area_m2") or 0,
                                                       "level_id": lid, "any_level": later})
        plan["rf_picks"] = picks
        return plan

    # ------------------------------------------------------------------ checks per step
    def _check_step(self, no):
        if no == 1:
            if self.new_mode:
                if not (0 <= self.item_idx < len(self.items)):
                    return self.t("e_pick")
            elif not self.callout_id:
                return self.t("e_callout")
            if not self.lv_from or not self.lv_to:
                return self.t("e_levels")
            if not self._views():
                return self.t("e_views")
        if no == 2:
            for st, what, detail in self._check():
                if st == "bad":
                    return self.t("e_bad")
            if self.kp_mode == "new" and not self.kp_name.strip():
                return self.t("e_kpname")
            jr = self._jobs()
            if jr is not None and jr.get("ask"):
                for a in jr["ask"]:
                    if u"first_number" in a and not self.first_number:
                        return self.t("e_num")
                return self.t("e_jobs") % u"; ".join(jr["ask"])
        if no == 3:
            for (mode, lid, key), pk in self.picks.items():
                if pk["on"] and pk["height"]:
                    try:
                        float(pk["height"].replace(u",", u"."))
                    except ValueError:
                        return self.t("e_h")
        return None

    # ------------------------------------------------------------------ handlers
    def _lang_handler(self, code):
        @safe
        def h(s, e):
            self.lang = code
            self._refresh()
        return h

    def _goto_handler(self, no):
        @safe
        def h(s, e):
            self.goto(no)
        return h

    def goto(self, no):
        no = max(1, min(4, int(no)))
        if no > self.step:
            for k in range(self.step, no):
                msg = self._check_step(k)
                if msg:
                    self.step = k
                    self._refresh()
                    self._status(msg, RED)
                    return
                self.done.add(k)
        self.step = no
        self._refresh()
        self._status(u"")

    @safe
    def on_next(self, s, e):
        self.goto(self.step + 1)

    @safe
    def on_back(self, s, e):
        if self.step > 1:
            self.goto(self.step - 1)

    @safe
    def on_cancel(self, s, e):
        self.choice = None
        self.Close()

    @safe
    def on_create(self, s, e):
        for k in (1, 2, 3):                 # Create re-checks every step
            msg = self._check_step(k)
            if msg:
                self.step = k
                self._refresh()
                self._status(msg, RED)
                return
        self.plan = self._make_plan()
        self.choice = "create"
        self.remember = {"lang": self.lang, "kind": self.kind, "preset": self.preset,
                         "author_param": self.author_param, "author_value": self.author_value}
        self.Close()

    def _kind_handler(self, k):
        @safe
        def h(s, e):
            self.kind = k
            self.offer = None
            self.offer_used = False
            self.items = []
            self.item_idx = -1
            self._pick_default_callout()
            self._refresh()
        return h

    @safe
    def on_callout(self, s, e):
        if self._building:
            return
        cs = self._callouts()
        i = self.cb_callout.SelectedIndex
        if 0 <= i < len(cs):
            self.callout_id = cs[i]["id"]
            self.new_mode = False
        elif i == len(cs) and self.kind != "apt":
            self.new_mode = True
            self.callout_id = 0
        self._levels_for_callout()
        self._refresh()

    @safe
    def on_parent(self, s, e):
        if self._building:
            return
        plans = self._floor_plans()
        i = self.cb_parent.SelectedIndex
        if 0 <= i < len(plans):
            self.parent_id = plans[i][0]
            self.items = []
            self.item_idx = -1
            self._levels_for_callout()
        self._refresh()

    @safe
    def on_find(self, s, e):
        if not self.parent_id:
            self._status(self.t("e_pick"), RED)
            return
        import av_callout_core as CC
        parent = self.doc.GetElement(DT.eid(self.parent_id))
        d = CC.DEFAULTS
        items, notes = CC.find_items(self.doc, parent, float(d.get("margin_mm") or 0), self.lang,
                                     {"pattern_core": d["pattern_core"], "pattern_stair": d["pattern_stair"]})
        want = "stair" if self.kind == "stair" else "core"
        self.items = [it for it in items if it.get("kind") == want]
        self.item_idx = 0 if self.items else -1
        self._refresh()
        self._status(u"; ".join(notes) if notes else u"%d" % len(self.items))

    @safe
    def on_item(self, s, e):
        if self._building:
            return
        self.item_idx = self.cb_item.SelectedIndex
        self._refresh()

    @safe
    def on_from(self, s, e):
        if self._building:
            return
        i = self.cb_from.SelectedIndex
        if 0 <= i < len(self.levels):
            self.lv_from = self.levels[i]["name"]
            self.jobs_res = None
        self._refresh()

    @safe
    def on_to(self, s, e):
        if self._building:
            return
        i = self.cb_to.SelectedIndex
        if 0 <= i < len(self.levels):
            self.lv_to = self.levels[i]["name"]
            self.jobs_res = None
        self._refresh()

    def _view_handler(self, name):
        @safe
        def h(s, e):
            self.view_on[name] = not self.view_on.get(name)
            self.jobs_res = None
            self._refresh()
        return h

    @safe
    def on_preset(self, s, e):
        if self._building:
            return
        i = self.cb_preset.SelectedIndex
        if 0 <= i < len(self.preset_names):
            self.preset = self.preset_names[i]
            self._apply_preset()
        self._refresh()

    @safe
    def on_offer(self, s, e):
        self.offer_used = not self.offer_used
        self.jobs_res = None
        self._refresh()

    @safe
    def on_kp(self, s, e):
        if self._building:
            return
        i = self.cb_kp.SelectedIndex
        if 0 <= i < len(self._kp_keys):
            self.kp_mode = self._kp_keys[i]
            self.jobs_res = None
        self._refresh()

    @safe
    def on_kp_name(self, s, e):
        self.kp_name = self.tx_kp.Text or u""

    @safe
    def on_kp_link(self, s, e):
        if self._building:
            return
        i = self.cb_link.SelectedIndex
        if 0 <= i < len(self._link_keys):
            self.kp_link = self._link_keys[i]

    @safe
    def on_num(self, s, e):
        self.first_number = (self.tx_num.Text or u"").strip()
        self.jobs_res = None

    @safe
    def on_iso(self, s, e):
        self.iso = not self.iso
        self.jobs_res = None
        self._refresh()

    @safe
    def on_gd(self, s, e):
        if self._building:
            return
        self.gd = (self.cb_gd.Text or u"").strip()
        self.jobs_res = None

    @safe
    def on_tm(self, s, e):
        if self._building:
            return
        self.tm = (self.cb_tm.Text or u"").strip()
        self.jobs_res = None

    @safe
    def on_code(self, s, e):
        self.code = (self.tx_code.Text or u"").strip()
        self.jobs_res = None

    def _per_handler(self, val):
        @safe
        def h(s, e):
            self.per_sheet = val
            self.jobs_res = None
            self._refresh()
        return h

    def _tb_handler(self, name):
        @safe
        def h(s, e):
            if name in self.tb_ticks:
                self.tb_ticks.discard(name)
            else:
                self.tb_ticks.add(name)
            self._refresh()
        return h

    @safe
    def on_author_param(self, s, e):
        if self._building:
            return
        i = self.cb_author.SelectedIndex
        if 0 <= i < len(self._tb_txt):
            self.author_param = self._tb_txt[i]

    @safe
    def on_author_value(self, s, e):
        self.author_value = self.tx_author.Text or u""

    @safe
    def on_rf_toggle(self, s, e):
        self.rf_on = not self.rf_on
        self._refresh()

    def _mode_handler(self, md):
        @safe
        def h(s, e):
            self.rf_mode = md
            self._refresh()
        return h

    @safe
    def on_scan(self, s, e):
        self._status(self.t("busy"))
        n = 0
        for lid, lname, cid in self._job_levels():
            if not cid or lid in self.scans:
                continue
            view = self.doc.GetElement(DT.eid(cid))
            try:
                self.scans[lid] = self.scanner(view)
            except Exception as err:
                self.scans[lid] = {"error": u"%s" % err, "rows": []}
            if not self.map_level:
                self.map_level = lid
            n += 1
        self._refresh()
        self._status(u"%d" % n)

    def _pick_handler(self, mode, lid, key):
        @safe
        def h(s, e):
            pk = self.picks.get((mode, lid, key))
            if pk is not None:
                pk["on"] = bool(s.IsChecked)
            self.map_level = lid
            self._live()
        return h

    def _type_handler(self, mode, lid, key):
        @safe
        def h(s, e):
            if self._building:
                return
            names = self._choices(mode)[0]
            i = s.SelectedIndex
            pk = self.picks.get((mode, lid, key))
            if pk is not None and 0 <= i < len(names):
                pk["type"] = names[i]
                pk["height"] = self._default_h(mode, lid, names[i])
                self._refresh()
        return h

    def _h_handler(self, mode, lid, key):
        @safe
        def h(s, e):
            pk = self.picks.get((mode, lid, key))
            if pk is not None:
                pk["height"] = s.Text or u""
        return h

    @safe
    def on_annot(self, s, e):
        self.annot_on = not self.annot_on
        self._refresh()

    @safe
    def on_tidy(self, s, e):
        self.tidy_on = not self.tidy_on
        self._refresh()
