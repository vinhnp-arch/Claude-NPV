# -*- coding: utf-8 -*-
"""Callout căn hộ: one callout per apartment from a Rentable area plan. The crop is the
apartment's rentable boundary, simplified to fewer corners (it only grows outward, so
nothing is cut off), plus an optional 0-200 mm offset. Callouts go on the floor plan you
pick and are named like 'CĂN HỘ P5-04.01 ĐIỂN HÌNH TẦNG 4-18'. One Ctrl+Z undoes the run.
English / Tiếng Việt (switch at the top of the window)."""
from pyrevit import revit, DB, forms, script
from System.Windows.Controls import CheckBox
from System.Windows.Media import Brushes

import av_callout_can_ho as core

TITLE = u"Callout căn hộ"
LANGS = [("en", u"English"), ("vi", u"Tiếng Việt")]
NONE_TPL = u"(none)"

TXT = {
    "en": {
        "info": u"Open: %s",
        "g_source": u"1. Apartments from",
        "l_plan": u"Area plan",
        "l_parent": u"Draw callouts on",
        "g_view": u"2. New callouts",
        "l_type": u"View type",
        "l_tpl": u"View template",
        "l_scale": u"Scale 1:",
        "tpl_none": u"(none)",
        "g_shape": u"3. Callout boundary = rentable boundary, simplified",
        "l_tol": u"Remove edges shorter than (mm)",
        "l_corners": u"Max corners",
        "l_offset": u"Offset (mm)",
        "l_shape_hint": u"Steps, notches and short edges are filled outward; the whole apartment always stays inside.",
        "g_list": u"4. Apartments",
        "b_all": u"All", "b_none": u"None", "b_sel": u"Selected in model",
        "row": u"%s   |   %s   |   %s m²   →   %s",
        "row_zero": u"%s   |   %s   |   not placed / not enclosed",
        "row_off": u"[away from the building, no walls]   %s",
        "status": u"%d of %d apartment(s) ticked.",
        "status_off": u"  %d apartment(s) are away from the building (no walls inside, e.g. a copy drawn elsewhere in this area plan): unticked.",
        "status_taken": u"  %d name(s) already exist and will get ' (2)': %s",
        "no_parent": u"No floor plan on this level.",
        "b_create": u"Create", "b_cancel": u"Cancel",
        "l_footer": u"Adds callouts on the chosen floor plan only. Ctrl+Z undoes them all.",
        "no_plans": u"This model has no area plan.",
        "need_parent": u"Choose a floor plan to draw the callouts on.",
        "need_rows": u"Tick at least one apartment.",
        "bad_num": u"Tolerance (mm), max corners and scale must be numbers, e.g. 600, 10 and 65.",
        "no_sel": u"No area of this plan is selected in the model.",
        "no_window": u"The window couldn't open; nothing was changed.\n\n%s",
        "nothing": u"Nothing was changed.\n\n%s",
        "done": u"%d callout(s) made on '%s' (%d with the simplified shape, %d rectangles).",
        "none": u"No callout was made (nothing changed).",
        "see_out": u"%d skipped, %d failed, %d note(s): see the output window.",
        "undo": u"Ctrl+Z removes them all.",
        "md_title": u"## Callout căn hộ: %s → %s",
        "md_made": u"- **%s**: %s, %d → %d corners%s",
        "md_skipped": u"### Skipped",
        "md_failed": u"### Not made",
        "md_notes": u"### Notes",
        "shape": u"simplified shape", "rectangle": u"rectangle",
    },
    "vi": {
        "info": u"Đang mở: %s",
        "g_source": u"1. Lấy căn hộ từ",
        "l_plan": u"Mặt bằng diện tích",
        "l_parent": u"Vẽ callout trên",
        "g_view": u"2. Callout mới",
        "l_type": u"Kiểu bản vẽ",
        "l_tpl": u"View template",
        "l_scale": u"Tỷ lệ 1:",
        "tpl_none": u"(không)",
        "g_shape": u"3. Đường bao callout = đường bao diện tích thuê, đã đơn giản",
        "l_tol": u"Bỏ cạnh ngắn hơn (mm)",
        "l_corners": u"Số góc tối đa",
        "l_offset": u"Offset (mm)",
        "l_shape_hint": u"Các bậc, hốc và cạnh ngắn được lấp ra phía ngoài; toàn bộ căn hộ luôn nằm bên trong.",
        "g_list": u"4. Căn hộ",
        "b_all": u"Tất cả", "b_none": u"Bỏ chọn", "b_sel": u"Đang chọn trong mô hình",
        "row": u"%s   |   %s   |   %s m²   →   %s",
        "row_zero": u"%s   |   %s   |   chưa đặt / chưa khép kín",
        "row_off": u"[ngoài công trình, không có tường]   %s",
        "status": u"Đã chọn %d / %d căn hộ.",
        "status_off": u"  %d căn hộ nằm ngoài công trình (không có tường bên trong, ví dụ bản sao vẽ ở chỗ khác trong mặt bằng diện tích này): không chọn.",
        "status_taken": u"  %d tên đã có và sẽ thêm ' (2)': %s",
        "no_parent": u"Tầng này không có mặt bằng nào.",
        "b_create": u"Tạo", "b_cancel": u"Hủy",
        "l_footer": u"Chỉ thêm callout vào mặt bằng đã chọn. Ctrl+Z để hoàn tác toàn bộ.",
        "no_plans": u"Mô hình không có mặt bằng diện tích nào.",
        "need_parent": u"Hãy chọn mặt bằng để vẽ callout.",
        "need_rows": u"Hãy chọn ít nhất một căn hộ.",
        "bad_num": u"Dung sai (mm), số góc tối đa và tỷ lệ phải là số, ví dụ 600, 10 và 65.",
        "no_sel": u"Không có vùng diện tích nào của mặt bằng này đang được chọn.",
        "no_window": u"Không mở được cửa sổ; không có thay đổi nào.\n\n%s",
        "nothing": u"Không có thay đổi nào.\n\n%s",
        "done": u"Đã tạo %d callout trên '%s' (%d theo hình đã đơn giản, %d hình chữ nhật).",
        "none": u"Không tạo callout nào (không có thay đổi).",
        "see_out": u"%d bị bỏ qua, %d lỗi, %d ghi chú: xem cửa sổ output.",
        "undo": u"Ctrl+Z để xóa toàn bộ.",
        "md_title": u"## Callout căn hộ: %s → %s",
        "md_made": u"- **%s**: %s, %d → %d góc%s",
        "md_skipped": u"### Bị bỏ qua",
        "md_failed": u"### Không tạo được",
        "md_notes": u"### Ghi chú",
        "shape": u"hình đã đơn giản", "rectangle": u"hình chữ nhật",
    },
}

doc = revit.doc
uidoc = revit.uidoc
view = doc.ActiveView
config = script.get_config()          # remembers the last choices between clicks
output = script.get_output()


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


class CalloutWindow(forms.WPFWindow):
    def __init__(self):
        forms.WPFWindow.__init__(self, script.get_bundle_file("ui.xaml"))
        self.inputs = None
        self._ready = False
        d = core.DEFAULTS
        self.plans = core.list_area_plans(doc)
        if not self.plans:
            raise Exception(T("no_plans"))
        self.parents = []
        self.rows = []
        self.boxes = []
        self.taken = core.all_view_names(doc)
        # area plan: the open one, else the last one used, else the first Rentable plan
        self.plan.ItemsSource = [core.area_plan_label(v) for v in self.plans]
        ids = [core.plan_key(v) for v in self.plans]       # linked plans: 'link id:view id' (v1.3)
        if core.iv(view.Id) in ids:
            idx = ids.index(core.iv(view.Id))
        elif remembered("area_plan_id", 0) in ids:
            idx = ids.index(remembered("area_plan_id", 0))
        else:
            rent = [i for i, v in enumerate(self.plans) if v.AreaScheme and v.AreaScheme.Name == "Rentable"]
            idx = rent[0] if rent else 0
        # view types and templates
        self.vtypes = core.callout_view_types(doc)
        names = [core.type_name(t) for t in self.vtypes]
        self.vtype.ItemsSource = names
        want = remembered("view_type", d["view_type"])
        self.vtype.SelectedIndex = names.index(want) if want in names else 0
        self.tpls = core.floor_plan_templates(doc)
        self._tpl_want = remembered("template", u"")
        self.scale.Text = str(remembered("scale", d["scale"]))
        self.tol.Text = str(int(remembered("tol_mm", d["tol_mm"])))
        self.corners.Text = str(int(remembered("max_corners", d["max_corners"])))
        self.offset.ItemsSource = [str(x) for x in core.OFFSET_CHOICES]
        off = int(remembered("offset_mm", d["offset_mm"]))
        self.offset.SelectedIndex = core.OFFSET_CHOICES.index(off) if off in core.OFFSET_CHOICES else 0
        self.plan.SelectedIndex = idx
        self.load_plan()
        self.lang.ItemsSource = [l[1] for l in LANGS]
        self.lang.SelectedIndex = [l[0] for l in LANGS].index(LANG)
        self._ready = True
        self.apply_lang()

    # ---- texts ------------------------------------------------------------
    def apply_lang(self):
        for key in ("g_source", "g_view", "g_shape", "g_list"):
            getattr(self, key).Header = T(key)
        for key in ("l_plan", "l_parent", "l_type", "l_tpl", "l_scale", "l_tol", "l_corners",
                    "l_offset", "l_shape_hint", "l_footer"):
            getattr(self, key).Text = T(key)
        for key in ("b_all", "b_none", "b_sel", "b_create", "b_cancel"):
            getattr(self, key).Content = T(key)
        self.info.Text = T("info") % view.Name
        # template list (first item = none, in the chosen language)
        cur = self.template_name()
        self.tpl.ItemsSource = [T("tpl_none")] + [v.Name for v in self.tpls]
        names = [v.Name for v in self.tpls]
        self.tpl.SelectedIndex = names.index(cur) + 1 if cur in names else 0
        self.fill_rows()

    def template_name(self):
        i = self.tpl.SelectedIndex
        if not self._ready or i < 0:
            return self._tpl_want
        return self.tpls[i - 1].Name if i > 0 else u""

    # ---- area plan / parent / rows ------------------------------------------
    def current_plan(self):
        return self.plans[max(0, self.plan.SelectedIndex)]

    def load_plan(self):
        p = self.current_plan()
        self.parents = core.floor_plans_on_level(doc, p.GenLevel)
        self.parent.ItemsSource = [v.Name for v in self.parents]
        if self.parents:
            best = core.default_parent(doc, self.parents)
            pid = remembered("parent_id", 0)
            ids = [core.iv(v.Id) for v in self.parents]
            self.parent.SelectedIndex = ids.index(pid) if pid in ids else self.parents.index(best)
        self.rows = core.area_rows(doc, p, core.DEFAULTS["name_prefix"])
        self._ticked = set(r["id"] for r in self.rows if core.default_ticked(r))
        if self._ready:
            self.fill_rows()

    def fill_rows(self):
        self.list.Children.Clear()
        self.boxes = []
        for r in self.rows:
            cb = CheckBox()
            if r["placed"]:
                cb.Content = T("row") % (r["code"] or u"-", r["name"] or u"-", r["area_m2"], r["callout"])
                cb.IsChecked = r["id"] in self._ticked
                if r["on_building"] is False:
                    cb.Content = T("row_off") % cb.Content
                    cb.Foreground = Brushes.Gray
                elif r["callout"] in self.taken:
                    cb.Foreground = Brushes.DarkOrange
            else:
                cb.Content = T("row_zero") % (r["code"] or u"-", r["name"] or u"-")
                cb.IsChecked = False
                cb.IsEnabled = False
                cb.Foreground = Brushes.Gray
            cb.Tag = r["id"]
            cb.Click += self.row_clicked
            self.list.Children.Add(cb)
            self.boxes.append(cb)
        self.update_status()

    def ticked_ids(self):
        return [int(cb.Tag) for cb in self.boxes if cb.IsChecked and cb.IsEnabled]

    def update_status(self):
        ids = set(self.ticked_ids())
        placed = [r for r in self.rows if r["placed"]]
        txt = T("status") % (len(ids), len(placed))
        n_off = len([r for r in placed if r["on_building"] is False])
        if n_off:
            txt += T("status_off") % n_off
        if not self.parents:
            txt = T("no_parent") + u"  " + txt
        taken = [r["callout"] for r in placed if r["id"] in ids and r["callout"] in self.taken]
        if taken:
            txt += u"\n" + T("status_taken") % (len(taken), u", ".join(taken[:4]) + (u"…" if len(taken) > 4 else u""))
        self.status.Text = txt

    # ---- events -----------------------------------------------------------
    def plan_changed(self, sender, args):
        if self._ready:
            self.load_plan()

    def row_clicked(self, sender, args):
        self._ticked = set(self.ticked_ids())
        self.update_status()

    def set_all(self, on):
        for cb in self.boxes:
            if cb.IsEnabled:
                cb.IsChecked = on
        self._ticked = set(self.ticked_ids())
        self.update_status()

    def all_click(self, sender, args):
        self.set_all(True)

    def none_click(self, sender, args):
        self.set_all(False)

    def sel_click(self, sender, args):
        sel = set(core.iv(i) for i in uidoc.Selection.GetElementIds())
        hit = [cb for cb in self.boxes if cb.IsEnabled and int(cb.Tag) in sel]
        if not hit:
            forms.alert(T("no_sel"), title=TITLE)
            return
        for cb in self.boxes:
            if cb.IsEnabled:
                cb.IsChecked = int(cb.Tag) in sel
        self._ticked = set(self.ticked_ids())
        self.update_status()

    def lang_changed(self, sender, args):
        global LANG
        if not self._ready or self.lang.SelectedIndex < 0:
            return
        LANG = LANGS[self.lang.SelectedIndex][0]
        self.apply_lang()

    def cancel_click(self, sender, args):
        self.Close()

    def create_click(self, sender, args):
        if not self.parents or self.parent.SelectedIndex < 0:
            forms.alert(T("need_parent"), title=TITLE)
            return
        ids = self.ticked_ids()
        if not ids:
            forms.alert(T("need_rows"), title=TITLE)
            return
        tol = to_float(self.tol.Text, -1)
        corners = to_float(self.corners.Text, -1)
        scale = to_float(self.scale.Text, -1)
        if tol < 0 or corners < 4 or scale < 1:
            forms.alert(T("bad_num"), title=TITLE)
            return
        plan = self.current_plan()
        parent = self.parents[self.parent.SelectedIndex]
        inp = {"lang": LANG,
               "area_plan_id": core.plan_key(plan),
               "parent_id": core.iv(parent.Id),
               "area_ids": ids,
               "view_type": core.type_name(self.vtypes[max(0, self.vtype.SelectedIndex)]),
               "template": self.template_name(),
               "scale": int(scale),
               "tol_mm": tol,
               "max_corners": int(corners),
               "offset_mm": core.OFFSET_CHOICES[max(0, self.offset.SelectedIndex)]}
        for k in ("lang", "area_plan_id", "parent_id", "view_type", "template", "scale", "tol_mm",
                  "max_corners", "offset_mm"):
            config.set_option(k, inp[k])
        script.save_config()
        self.inputs = inp
        self.Close()


def print_report(rep):
    output.print_md(T("md_title") % (rep["area_plan"], rep["parent"]))
    for m in rep["made"]:
        extra = (u" (" + u"; ".join(m["notes"]) + u")") if m["notes"] else u""
        output.print_md(T("md_made") % (m["view"], T(m["crop"]), m["corners_raw"], m["corners"], extra))
    if rep["skipped"]:
        output.print_md(T("md_skipped"))
        for s in rep["skipped"]:
            output.print_md(u"- %s: %s" % (s["area"], s["reason"]))
    if rep["failed"]:
        output.print_md(T("md_failed"))
        for f in rep["failed"]:
            output.print_md(u"- %s: %s" % (f["area"], f["reason"]))
    if rep["notes"]:
        output.print_md(T("md_notes"))
        for n in rep["notes"]:
            output.print_md(u"- %s" % n)


# ---------------------------------------------------------------------------
# 1. window
# ---------------------------------------------------------------------------
try:
    win = CalloutWindow()
except Exception as err:
    forms.alert(T("no_window") % err, title=TITLE, exitscript=True)
win.ShowDialog()
if not win.inputs:
    script.exit()

# ---------------------------------------------------------------------------
# 2. run (the shared module makes everything in one TransactionGroup = one Ctrl+Z)
# ---------------------------------------------------------------------------
report, error = None, None
try:
    report = core.run(doc, uidoc, win.inputs)
except Exception as e:
    error = u"%s" % e
if error is not None:
    forms.alert(T("nothing") % error, title=TITLE, exitscript=True)

n = report["count"]
n_shape = len([m for m in report["made"] if m["crop"] == "shape"])
lines = [T("done") % (n, report["parent"], n_shape, n - n_shape) if n else T("none")]
n_notes = len(report["notes"]) + len([m for m in report["made"] if m["notes"]])
if report["skipped"] or report["failed"] or n_notes:
    lines += [u"", T("see_out") % (len(report["skipped"]), len(report["failed"]), n_notes)]
print_report(report)
if n:
    lines += [u"", T("undo")]
forms.alert(u"\n".join(lines), title=TITLE)
# no script.exit() after a successful run: pyRevit 7 treats SystemExit as a failed
# command and rolls the whole command back (seen with AutoDim, 2026-10-24).
