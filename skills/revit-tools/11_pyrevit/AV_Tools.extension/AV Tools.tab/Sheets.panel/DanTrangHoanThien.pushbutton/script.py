# -*- coding: utf-8 -*-
"""Dàn trang hoàn thiện: for one or many callouts, copies each callout 3 or 4 times (Tường xây, Lát sàn, Trần, Chi tiết) and lays the copies out on a new sheet per callout (chosen title block, optional crop border line pattern), with the sheet's Lọc Giai Đoạn Hồ Sơ, Lọc Thư Mục Sheet and STT. English / Tiếng Việt. Ctrl+Z undoes everything."""
import re

from pyrevit import revit, DB, forms, script
from System import Int64
from System.Windows import GridLength, Thickness, FontWeights, VerticalAlignment, SystemParameters
from System.Windows.Media import Brushes
from System.Windows.Controls import (Grid, ColumnDefinition, ComboBox, TextBox, TextBlock,
                                     Button, CheckBox, DockPanel, Dock, StackPanel, Orientation)

from av_dan_trang_preview import PreviewWindow
from av_dan_trang_draw import DrawWindow, read_plan

import av_dan_trang as core
from av_dan_trang_text import T, plural

TITLE = u"Dàn trang hoàn thiện"
P_GD, P_TM, P_STT = core.SHEET_PARAMS

# sheet table columns (px): callout, views, number, name, Lọc GĐ, Lọc TM, STT, sections / elevations,
# other levels, remove, up, down
COLS = [250, 70, 115, 185, 160, 165, 70, 76, 30, 30, 26, 26]
HEAD_KEYS = ["h_callout", "h_views", "h_number", "h_name", None, None, None, "h_extra", None, None, None, None]
MAX_VIEWS = 9           # view rows in section 1 (more rarely fits a sheet)


def natural_key(s):
    """'CĂN HỘ 10 Area' sorts after 'CĂN HỘ 2 Area' (numbers compared as numbers)."""
    out = []
    for part in re.split(r"(\d+)", s or u""):
        if part.isdigit():
            out.append((0, int(part), u""))
        elif part:
            out.append((1, 0, part.lower()))
    return out

doc = revit.doc
uidoc = revit.uidoc
output = script.get_output()
config = script.get_config()          # remembers the last choices between clicks


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def remembered(key, default):
    try:
        val = config.get_option(key, default)
        return default if val is None else val
    except Exception:
        return default


def make_grid():
    g = Grid()
    for w in COLS:
        cd = ColumnDefinition()
        cd.Width = GridLength(w)
        g.ColumnDefinitions.Add(cd)
    return g


def put(g, ctl, col):
    Grid.SetColumn(ctl, col)
    g.Children.Add(ctl)
    return ctl


def text_of(ctl):
    return (ctl.Text or u"").strip()


def combo_value(cb):
    """Value of an editable ComboBox: the picked item, else what was typed."""
    if cb.SelectedItem is not None:
        return (u"%s" % cb.SelectedItem).strip()
    return text_of(cb)


def editable_combo(values):
    cb = ComboBox()
    cb.IsEditable = True
    cb.ItemsSource = values
    return cb


def set_items_keep_index(cb, items):
    """Replace a ComboBox's items (e.g. after a language switch) and keep the picked row."""
    i = cb.SelectedIndex
    cb.ItemsSource = items
    cb.SelectedIndex = i


def bump(s, k):
    """'A.CD.2301', 2 -> 'A.CD.2303' (last group of digits, same width). None if no digits."""
    m = re.search(r"(\d+)(?!.*\d)", s)
    if not m:
        return None
    d = m.group(1)
    return s[:m.start(1)] + str(int(d) + k).zfill(len(d)) + s[m.end(1):]


def extra_count(ev):
    """Number of views a drawing-window result makes (1 per section, 1 per elevation direction)."""
    n = 0
    for it in (ev or {}).get("items") or []:
        n += 1 if it.get("kind") == "section" else len(it.get("dirs") or [])
    return n


def small_button(g, col, text):
    bt = put(g, Button(), col)
    bt.Content = text
    bt.Padding = Thickness(0)
    bt.Margin = Thickness(0, 2, 2, 2)
    bt.Height = 24
    return bt


# ---------------------------------------------------------------------------
# one view of section 1 (every sheet gets the first N of these)
# ---------------------------------------------------------------------------
KINDS = ["plan", "ceiling"]


class ViewRow(object):
    """#, plan type (floor / ceiling), name added after the callout name, view template, ✕."""

    def __init__(self, win, suffix=u"", kind="plan", template=u"", vtype=u""):
        self.win = win
        sp = StackPanel()
        sp.Orientation = Orientation.Horizontal
        self.panel = sp
        self.lb_no = TextBlock()
        self.lb_no.Width = 30
        self.lb_no.VerticalAlignment = VerticalAlignment.Center
        sp.Children.Add(self.lb_no)
        self.cb_kind = ComboBox()
        self.cb_kind.Width = 124
        self.cb_kind.Margin = Thickness(0, 2, 6, 2)
        sp.Children.Add(self.cb_kind)
        self.cb_vtype = ComboBox()
        self.cb_vtype.Width = 190
        sp.Children.Add(self.cb_vtype)
        self.tb_sfx = TextBox()
        self.tb_sfx.Width = 180
        self.tb_sfx.Text = suffix
        sp.Children.Add(self.tb_sfx)
        self.cb_tpl = ComboBox()
        self.cb_tpl.Width = 250
        sp.Children.Add(self.cb_tpl)
        self.bt_rm = Button()
        self.bt_rm.Content = u"✕"
        self.bt_rm.Width = 26
        self.bt_rm.Height = 24
        self.bt_rm.Padding = Thickness(0)
        self.bt_rm.Margin = Thickness(0, 2, 0, 2)
        sp.Children.Add(self.bt_rm)
        self._kind = kind if kind in KINDS else "plan"
        self.apply_language()
        self.cb_kind.SelectedIndex = KINDS.index(self._kind)
        items = win.tpl_items(self._kind)
        self.cb_tpl.ItemsSource = items
        self.cb_tpl.SelectedIndex = items.index(template) if template and template in items else 0
        items = win.vtype_items(self._kind)
        self.cb_vtype.ItemsSource = items
        self.cb_vtype.SelectedIndex = items.index(vtype) if vtype and vtype in items else 0
        self.cb_kind.SelectionChanged += self.kind_changed
        self.bt_rm.Click += lambda s, a: win.remove_vrow(self)

    def apply_language(self):
        L = self.win.lang
        i = self.cb_kind.SelectedIndex
        self.cb_kind.ItemsSource = [T(L, "type_plan"), T(L, "type_ceiling")]
        self.cb_kind.SelectedIndex = i if i >= 0 else KINDS.index(self._kind)
        set_items_keep_index(self.cb_tpl, self.win.tpl_items(self.kind()))
        set_items_keep_index(self.cb_vtype, self.win.vtype_items(self.kind()))
        self.bt_rm.ToolTip = T(L, "tip_rm_view")

    def kind(self):
        i = self.cb_kind.SelectedIndex
        return KINDS[i] if 0 <= i < len(KINDS) else self._kind

    def kind_changed(self, sender, args):
        """Floor plan <-> ceiling plan: offer that type's templates (keep the name if it exists)."""
        old, old_vt = self.template(), self.view_type()
        self._kind = self.kind()
        items = self.win.tpl_items(self._kind)
        self.cb_tpl.ItemsSource = items
        self.cb_tpl.SelectedIndex = items.index(old) if old and old in items else 0
        items = self.win.vtype_items(self._kind)
        self.cb_vtype.ItemsSource = items
        self.cb_vtype.SelectedIndex = items.index(old_vt) if old_vt and old_vt in items else 0
        self.win.refresh_status()

    def view_type(self):
        return self.cb_vtype.SelectedItem if self.cb_vtype.SelectedIndex > 0 else u""

    def suffix(self):
        return text_of(self.tb_sfx)

    def template(self):
        return self.cb_tpl.SelectedItem if self.cb_tpl.SelectedIndex > 0 else u""


# ---------------------------------------------------------------------------
# one row of the sheet table
# ---------------------------------------------------------------------------
class SheetRow(object):
    """One new sheet. Normal row: an existing callout (combo).
    Level row (copy_from + level given): a NEW callout with the same area as `copy_from`
    will be made on the chosen floor plan of `level` (combo of that level's plans)."""

    def __init__(self, win, callout=None, copy_from=None, level=None, plans=None, host=None):
        self.win = win
        self.auto_name = True           # sheet name follows the callout until the user types one
        self._setting = False
        self.copy_from = copy_from
        self.level = level
        self.plans = plans or []
        self.lab_level = None
        g = make_grid()
        g.Margin = Thickness(0, 1, 0, 1)
        self.grid = g

        if copy_from is None:
            self.cb_callout = put(g, ComboBox(), 0)
            self.cb_callout.ItemsSource = win.callout_labels()
            self.cb_host = None
        else:
            dp = DockPanel()
            self.lab_level = TextBlock()
            self.lab_level.Margin = Thickness(0, 0, 4, 0)
            self.lab_level.Foreground = Brushes.DarkMagenta
            DockPanel.SetDock(self.lab_level, Dock.Left)
            dp.Children.Add(self.lab_level)
            self.cb_host = ComboBox()
            self.cb_host.ItemsSource = [p.Name for p in self.plans]
            ids = [p.Id for p in self.plans]
            self.cb_host.SelectedIndex = ids.index(host.Id) if host is not None and host.Id in ids else 0
            dp.Children.Add(self.cb_host)
            put(g, dp, 0)
            self.cb_callout = None
        self.cb_views = put(g, ComboBox(), 1)
        self.cb_views.ItemsSource = win.count_items()
        self.cb_views.SelectedIndex = len(win.vrows) - 1          # all views by default
        self.tb_number = put(g, TextBox(), 2)
        self.tb_name = put(g, TextBox(), 3)
        self.cb_gd = put(g, editable_combo(win.gd_values), 4)
        self.cb_tm = put(g, editable_combo(win.tm_values), 5)
        self.tb_stt = put(g, TextBox(), 6)
        # sections / elevations: off by default; tick to switch on, then ✎ opens the drawing window
        self.extra = None               # result of the drawing window for this sheet
        sp_x = StackPanel()
        sp_x.Orientation = Orientation.Horizontal
        self.ck_extra = CheckBox()
        self.ck_extra.VerticalAlignment = VerticalAlignment.Center
        self.ck_extra.Margin = Thickness(4, 0, 4, 0)
        sp_x.Children.Add(self.ck_extra)
        self.bt_extra = Button()
        self.bt_extra.Content = u"✎"
        self.bt_extra.Width = 46
        self.bt_extra.Height = 24
        self.bt_extra.Padding = Thickness(0)
        self.bt_extra.Margin = Thickness(0, 2, 2, 2)
        self.bt_extra.IsEnabled = False
        sp_x.Children.Add(self.bt_extra)
        put(g, sp_x, 7)
        self.bt_lv = small_button(g, 8, u"⧉")
        self.bt_lv.IsEnabled = copy_from is None
        self.bt_rm = small_button(g, 9, u"✕")
        self.bt_up = small_button(g, 10, u"▲")
        self.bt_dn = small_button(g, 11, u"▼")
        self.ck_extra.Click += self.extra_ticked
        self.bt_extra.Click += lambda s, a: win.draw_extra_safe(self)

        self.bt_lv.Click += self.copy_levels
        self.bt_rm.Click += self.remove
        self.bt_up.Click += self.move_up
        self.bt_dn.Click += self.move_down
        self.cb_views.SelectionChanged += win.refresh_status
        self.tb_name.TextChanged += self.name_typed
        self.tb_number.TextChanged += win.refresh_status
        self.apply_language()

        if self.cb_callout is not None:
            self.cb_callout.SelectionChanged += self.callout_changed
            if callout is not None:
                ids = [v.Id for v in win.callouts]
                if callout.Id in ids:
                    self.cb_callout.SelectedIndex = ids.index(callout.Id)
        else:
            self.set_auto_name(level.Name)

    def extra_ticked(self, sender, args):
        try:
            self.bt_extra.IsEnabled = bool(self.ck_extra.IsChecked)
            if self.ck_extra.IsChecked and not (self.extra and self.extra.get("items")):
                self.win.draw_extra(self)          # first tick: open the drawing window right away
            self.show_extra()
            self.win.refresh_status()
        except Exception as e:
            self.win.extra_failed(self, e)

    def show_extra(self):
        n = len((self.extra or {}).get("items") or [])
        self.bt_extra.Content = u"✎ %d" % n if n else u"✎"

    def extra_views(self):
        """The drawing window's result for this sheet when switched on and something is drawn."""
        if self.ck_extra.IsChecked and self.extra and self.extra.get("items"):
            return self.extra
        return None

    def apply_language(self):
        lang = self.win.lang
        self.ck_extra.ToolTip = T(lang, "tip_extra")
        self.bt_extra.ToolTip = T(lang, "tip_extra")
        self.bt_lv.ToolTip = T(lang, "tip_levels")
        self.bt_rm.ToolTip = T(lang, "tip_remove")
        self.bt_up.ToolTip = T(lang, "tip_up")
        self.bt_dn.ToolTip = T(lang, "tip_down")
        if self.cb_callout is not None:
            set_items_keep_index(self.cb_callout, self.win.callout_labels())
        if self.lab_level is not None:
            self.lab_level.Text = T(lang, "level_on", self.level.Name)
            self.cb_host.ToolTip = T(lang, "tip_host", self.copy_from.Name, self.level.Name)

    def is_level_row(self):
        return self.copy_from is not None

    def callout(self):
        """Existing callout of a normal row (None for a level row or nothing picked)."""
        if self.cb_callout is None:
            return None
        i = self.cb_callout.SelectedIndex
        return self.win.callouts[i] if 0 <= i < len(self.win.callouts) else None

    def host(self):
        """Floor plan that will hold the new callout (level rows only)."""
        if self.cb_host is None:
            return None
        i = self.cb_host.SelectedIndex
        return self.plans[i] if 0 <= i < len(self.plans) else None

    def set_auto_name(self, level_name):
        if self.auto_name:
            self._setting = True
            self.tb_name.Text = (core.SHEET_NAME_PREFIX + u" " + level_name).strip()
            self._setting = False

    def callout_changed(self, sender, args):
        src = self.callout()
        if src is not None:
            self.set_auto_name(src.GenLevel.Name if src.GenLevel is not None else u"")
        self.win.refresh_status()

    def copy_levels(self, sender, args):
        self.win.copy_to_levels(self)

    def name_typed(self, sender, args):
        if not self._setting:
            self.auto_name = False

    def remove(self, sender, args):
        self.win.remove_row(self)

    def move_up(self, sender, args):
        self.win.move_row(self, -1)

    def move_down(self, sender, args):
        self.win.move_row(self, 1)

    def sort_key(self):
        """Callout name (numbers as numbers); a level row sorts right after its source callout,
        lowest level first; rows without a callout go last."""
        if self.copy_from is not None:
            return (0, natural_key(self.copy_from.Name), 1, self.level.Elevation)
        src = self.callout()
        if src is None:
            return (1, [], 0, 0.0)
        return (0, natural_key(src.Name), 0, 0.0)


# ---------------------------------------------------------------------------
# the window
# ---------------------------------------------------------------------------
class DanTrangWindow(forms.WPFWindow):
    """Section 1: the views every sheet gets (names, templates, scale, crop border pattern).
    Section 2: title block + one row per new sheet (callout, 3/4 views, number, name, Lọc GĐ,
    Lọc TM, STT), with a 'same for all' row. EN / VI switch. Sets self.jobs on Create."""

    def __init__(self):
        forms.WPFWindow.__init__(self, script.get_bundle_file("ui.xaml"))
        # never taller / wider than the screen: the bottom bar stays visible, the rest scrolls
        wa = SystemParameters.WorkArea
        self.MaxHeight = wa.Height
        if self.Width > wa.Width:
            self.Width = wa.Width
        self.jobs = None
        self.rows = []
        self.ready = False
        self.lang = remembered("lang", "en")
        if self.lang not in ("en", "vi"):
            self.lang = "en"
        # sheet numbers read once (the model can't change while this window is open)
        self.existing_numbers = set(s.SheetNumber for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet))

        # --- callouts: selected / open one first, then last used, then those on the active view
        guess = core.callout_from_context(doc, uidoc)
        active = doc.ActiveView
        try:
            last_id = int(remembered("last_callout", 0))
        except Exception:
            last_id = 0

        def rank(v):
            if guess is not None and v.Id == guess.Id:
                return 0
            if last_id and int(v.Id.Value) == last_id:
                return 1
            if active is not None and v.GetCalloutParentId() == active.Id:
                return 2
            return 3

        self.callouts = core.list_callouts(doc)
        self.callouts.sort(key=lambda v: (rank(v), natural_key(v.Name)))
        self.callout_parents = []
        for v in self.callouts:
            p = doc.GetElement(v.GetCalloutParentId())
            self.callout_parents.append(p.Name if p is not None else u"?")

        # --- section 1: view names, templates, scale, crop border pattern
        self.plan_t, self.ceil_t = [], []
        for t in DB.FilteredElementCollector(doc).OfClass(DB.View):
            if not t.IsTemplate:
                continue
            if t.ViewType == DB.ViewType.FloorPlan:
                self.plan_t.append(t.Name)
            elif t.ViewType == DB.ViewType.CeilingPlan:
                self.ceil_t.append(t.Name)
        self.plan_t.sort()
        self.ceil_t.sort()
        # view rows: last saved list [[name, template, kind, view type], ...], else the v1.5 keys sfx1-4 /
        # tpl1-4 (row 3 = ceiling), else the preset
        self.vrows = []
        saved_rows = remembered("view_rows", None)
        if not saved_rows:
            saved_rows = []
            for i, (sfx0, _, kind0) in enumerate(core.PRESET):
                saved_rows.append([remembered("sfx%d" % (i + 1), sfx0), remembered("tpl%d" % (i + 1), u""), kind0])
        for r in saved_rows:
            r = list(r) + [u"", u"", u"", u""]
            # saved as [name, template, kind, view type] (recipe order); v1.7 saved [name, template, kind]
            self.add_vrow(r[0], r[2] or "plan", r[1] or u"", r[3] or u"")
        self.tb_scale.Text = u"%s" % remembered("scale", core.DEFAULTS["scale"])

        self.patterns = core.list_line_patterns(doc)
        self.cb_crop.ItemsSource = self.crop_items()
        last_pat = remembered("crop_pattern", u"")
        if last_pat == core.SOLID:
            self.cb_crop.SelectedIndex = 1
        elif last_pat and last_pat in self.patterns:
            self.cb_crop.SelectedIndex = 2 + self.patterns.index(last_pat)
        else:
            self.cb_crop.SelectedIndex = 0

        # viewport type for every placed view (item 0 = Revit's default type)
        self.vp_types = core.list_viewport_types(doc)
        self.cb_vp.ItemsSource = self.vp_items()
        last_vp = remembered("viewport_type", core.DEFAULTS["viewport_type"])
        self.cb_vp.SelectedIndex = 1 + self.vp_types.index(last_vp) if last_vp in self.vp_types else 0

        # --- section 3: side column (location plan, legend, schedule), same on every sheet
        self.legends = core.list_legends(doc)
        self.schedules = core.list_schedules(doc)
        self.text_types = core.list_text_types(doc)
        self.ck_loc.IsChecked = bool(remembered("loc_on", False))
        self.cb_loc_tpl.ItemsSource = self.loc_tpl_items()
        last = remembered("loc_tpl", u"")
        self.cb_loc_tpl.SelectedIndex = 1 + self.plan_t.index(last) if last in self.plan_t else 0
        items = self.loc_vt_items()
        self.cb_loc_vt.ItemsSource = items
        last = remembered("loc_vt", u"")
        self.cb_loc_vt.SelectedIndex = items.index(last) if last and last in items else 0
        self.cb_loc_txt.ItemsSource = self.text_types
        dflt = doc.GetElement(doc.GetDefaultElementTypeId(DB.ElementTypeGroup.TextNoteType))
        last = remembered("loc_txt", core.type_name(dflt) if dflt is not None else u"")
        if last in self.text_types:
            self.cb_loc_txt.SelectedIndex = self.text_types.index(last)
        elif self.text_types:
            self.cb_loc_txt.SelectedIndex = 0
        # legends / schedules: the first one in the fixed combo, more in extra rows (+)
        self.extra = {"legend": [], "sched": []}      # [(row panel, combo)]
        saved_lg = list(remembered("legends", []) or []) or [remembered("legend", u"")]
        saved_sc = list(remembered("schedules", []) or []) or [remembered("schedule", u"")]
        self.cb_legend.ItemsSource = self.side_items(self.legends)
        self.select_name(self.cb_legend, self.legends, saved_lg[0] if saved_lg else u"")
        for n in saved_lg[1:]:
            self.add_extra("legend", n)
        self.cb_sched.ItemsSource = self.side_items(self.schedules)
        self.select_name(self.cb_sched, self.schedules, saved_sc[0] if saved_sc else u"")
        for n in saved_sc[1:]:
            self.add_extra("sched", n)
        self.layout = remembered("layout", None) or None     # saved in the preview window
        self.loc_changed()
        # sections / elevations: last settings of the drawing window, plan drawings per callout
        self.extra_settings = remembered("extra_settings", None) or {}
        self.plan_cache = {}

        # --- section 2: title block, header, 'same for all' row, first sheet row
        self.titleblocks = core.list_titleblocks(doc)
        self.area = None
        self.gd_values = core.sheet_param_values(doc, P_GD)
        self.tm_values = core.sheet_param_values(doc, P_TM)
        self.build_head()
        self.build_shared()
        self.lb_info.Text = u""

        labels = [lab for lab, _ in self.titleblocks]
        last_tb = remembered("titleblock", u"")
        pick = 0
        if last_tb in labels:
            pick = labels.index(last_tb)
        else:
            for i, lab in enumerate(labels):
                if core.DEFAULTS["titleblock"] in lab:
                    pick = i
                    break
        self.cb_tb.ItemsSource = labels
        if labels:
            self.cb_tb.SelectedIndex = pick     # reads its drawing area (tb_changed)

        if self.lang == "vi":
            self.rb_vi.IsChecked = True
        else:
            self.rb_en.IsChecked = True
        self.ready = True
        self.apply_language()
        if not self.callouts:
            self.lb_status.Text = T(self.lang, "st_no_callouts")
            self.bt_create.IsEnabled = False
        self.add_row(guess if guess is not None else (self.callouts[0] if self.callouts else None))

    # --- language-dependent lists
    def callout_labels(self):
        return [T(self.lang, "callout_on", v.Name, p) for v, p in zip(self.callouts, self.callout_parents)]

    def tpl_items(self, kind):
        return [T(self.lang, "none_tpl")] + (self.ceil_t if kind == "ceiling" else self.plan_t)

    def vtype_items(self, kind):
        if not hasattr(self, "vtypes"):
            self.vtypes = {"plan": core.list_view_family_types(doc, "plan"),
                           "ceiling": core.list_view_family_types(doc, "ceiling")}
        return [T(self.lang, "same_vtype")] + self.vtypes["ceiling" if kind == "ceiling" else "plan"]

    # --- section 1 view rows
    def add_vrow(self, suffix=u"", kind="plan", template=u"", vtype=u""):
        if len(self.vrows) >= MAX_VIEWS:
            self.lb_status.Text = T(self.lang, "st_max_views", MAX_VIEWS)
            return None
        r = ViewRow(self, suffix, kind, template, vtype)
        self.vrows.append(r)
        self.sp_vrows.Children.Add(r.panel)
        self.vrows_changed()
        return r

    def remove_vrow(self, r):
        if len(self.vrows) <= 1:
            self.lb_status.Text = T(self.lang, "st_keep_one_view")
            return
        self.sp_vrows.Children.Remove(r.panel)
        self.vrows.remove(r)
        self.vrows_changed()

    def add_view_click(self, sender, args):
        r = self.add_vrow(u"", "plan", u"")
        if r is not None:
            # a new view row: every sheet gets it unless you lower 'Views' (default = all)
            for c in [self.cs_views] + [row.cb_views for row in self.rows] if hasattr(self, "cs_views") else []:
                c.SelectedIndex = len(self.vrows) - 1

    def view_count(self, row):
        """How many views this sheet row gets (the purple 'same for all' value when ticked)."""
        item = self.cs_views.SelectedItem if self.ck_views.IsChecked else row.cb_views.SelectedItem
        try:
            return max(1, min(int(item), len(self.vrows)))
        except Exception:
            return len(self.vrows)

    def count_items(self):
        return [u"%d" % (i + 1) for i in range(len(self.vrows))]

    def vrows_changed(self):
        """Renumber the view rows and give the 'Views' boxes 1 … N (picks kept, clamped)."""
        for i, r in enumerate(self.vrows, 1):
            r.lb_no.Text = u"%d" % i
        n = len(self.vrows)
        boxes = []
        if hasattr(self, "cs_views"):
            boxes.append(self.cs_views)
        boxes += [row.cb_views for row in self.rows]
        for c in boxes:
            i = c.SelectedIndex
            c.ItemsSource = self.count_items()
            c.SelectedIndex = min(i, n - 1) if i >= 0 else n - 1
        self.refresh_status()

    def crop_items(self):
        return [T(self.lang, "no_change"), T(self.lang, "solid")] + self.patterns

    def vp_items(self):
        return [T(self.lang, "vp_default")] + self.vp_types

    def loc_vt_items(self):
        return [T(self.lang, "same_plan_vtype")] + self.vtype_items("plan")[1:]

    def loc_tpl_items(self):
        return [T(self.lang, "none_loc_tpl")] + self.plan_t

    def side_items(self, names):
        return [T(self.lang, "none_item")] + names

    def side_choice(self, cb, names):
        """'' (none) or a name from `names`; None if the typed text matches nothing."""
        i = cb.SelectedIndex
        if i == 0:
            return u""
        if 1 <= i <= len(names):
            return names[i - 1]
        typed = text_of(cb)
        if not typed or typed == T(self.lang, "none_item"):
            return u""
        return typed if typed in names else None

    def select_name(self, cb, names, name):
        cb.SelectedIndex = 1 + names.index(name) if name in names else 0

    def add_extra(self, kind, name=u""):
        """One more legend / schedule row: combo + ✕."""
        names = self.legends if kind == "legend" else self.schedules
        sp = StackPanel()
        sp.Orientation = Orientation.Horizontal
        cb = ComboBox()
        cb.Width = 330
        cb.IsEditable = True
        cb.IsTextSearchEnabled = True
        cb.ItemsSource = self.side_items(names)
        self.select_name(cb, names, name)
        sp.Children.Add(cb)
        bt = Button()
        bt.Content = u"✕"
        bt.Width = 26
        bt.Padding = Thickness(0)
        bt.ToolTip = T(self.lang, "tip_remove_item")
        sp.Children.Add(bt)
        entry = (sp, cb)
        bt.Click += lambda s, a: self.remove_extra(kind, entry)
        self.extra[kind].append(entry)
        (self.sp_legends if kind == "legend" else self.sp_scheds).Children.Add(sp)
        self.refresh_status()
        return cb

    def remove_extra(self, kind, entry):
        (self.sp_legends if kind == "legend" else self.sp_scheds).Children.Remove(entry[0])
        self.extra[kind].remove(entry)
        self.refresh_status()

    def add_legend_click(self, sender, args):
        self.add_extra("legend")

    def add_sched_click(self, sender, args):
        self.add_extra("sched")

    def side_values(self, kind):
        """(chosen names in order, names typed that don't exist). Keeps empty rows out."""
        names = self.legends if kind == "legend" else self.schedules
        first = self.cb_legend if kind == "legend" else self.cb_sched
        out, bad = [], []
        for cb in [first] + [c for _, c in self.extra[kind]]:
            v = self.side_choice(cb, names)
            if v is None:
                bad.append(text_of(cb))
            elif v and v not in out:         # the same one twice is placed once
                out.append(v)
        return out, bad

    def draw_extra_safe(self, row):
        try:
            self.draw_extra(row)
        except Exception as e:
            self.extra_failed(row, e)

    def extra_failed(self, row, e):
        """An error in the sections / elevations part: never let it reach WPF (that crashes
        Revit); switch the option off for this row and show the error with its details."""
        import traceback
        try:
            row.ck_extra.IsChecked = bool(row.extra and row.extra.get("items"))
            row.bt_extra.IsEnabled = bool(row.ck_extra.IsChecked)
        except Exception:
            pass
        detail = traceback.format_exc()
        try:
            output.print_md(u"### %s\n```\n%s\n```" % (TITLE, detail))
        except Exception:
            pass
        forms.alert(u"%s\n\n%s" % (T(self.lang, "extra_err"), e), title=TITLE)

    def draw_extra(self, row):
        """✎ on a row: draw sections / elevations on that row's callout (a level row draws on the
        callout it copies: same area, its own level is used for the heights)."""
        src = row.callout() if not row.is_level_row() else row.copy_from
        if src is None:
            self.lb_status.Text = T(self.lang, "st_extra_callout")
            if not (row.extra and row.extra.get("items")):
                row.ck_extra.IsChecked = False
                row.bt_extra.IsEnabled = False
            return
        key = int(src.Id.Value)
        if key not in self.plan_cache:
            self.plan_cache[key] = read_plan(doc, src)
        dw = DrawWindow(doc, src, self.lang, row.extra, self.extra_settings, self.plan_cache[key])
        try:
            dw.Owner = self             # keeps it on top of this window (fails only if this one isn't shown)
        except Exception:
            pass
        dw.ShowDialog()
        if dw.result is not None:
            row.extra = dw.result
            self.extra_settings = dw.settings
        if not (row.extra and row.extra.get("items")):
            row.ck_extra.IsChecked = False
            row.bt_extra.IsEnabled = False
        row.show_extra()
        self.refresh_status()

    def preview_click(self, sender, args):
        pv = PreviewWindow(self, doc)
        pv.Owner = self
        pv.ShowDialog()
        if pv.saved:
            self.layout = pv.result
        self.show_layout_state()

    def show_layout_state(self):
        if not self.ready:
            return
        self.lb_layout.Text = T(self.lang, "lay_saved" if self.layout else "lay_auto")

    def loc_changed(self, sender=None, args=None):
        on = bool(self.ck_loc.IsChecked)
        for c in (self.cb_loc_tpl, self.cb_loc_txt, self.lb_loc_tpl, self.lb_loc_txt, self.cb_loc_vt, self.lb_loc_vt):
            c.IsEnabled = on
        self.refresh_status()

    def vp_choice(self):
        """'' (Revit's default type) or a viewport type name."""
        i = self.cb_vp.SelectedIndex
        return self.vp_types[i - 1] if 1 <= i <= len(self.vp_types) else u""

    def apply_language(self):
        """Set every text of the window in the current language."""
        if not self.ready:
            return
        L = self.lang
        self.lb_lang.Text = T(L, "lang_label")
        self.gb_sec1.Header = T(L, "sec1")
        self.lb_c_type.Text = T(L, "col_type")
        self.lb_c_vtype.Text = T(L, "col_vtype")
        self.lb_c_name.Text = T(L, "col_name")
        self.lb_c_tpl.Text = T(L, "col_tpl")
        for r in self.vrows:
            r.apply_language()
        self.bt_add_view.Content = T(L, "btn_add_view")
        self.lb_views_hint.Text = T(L, "views_hint")
        self.lb_scale.Text = T(L, "scale")
        self.lb_scale_hint.Text = T(L, "scale_hint")
        self.lb_crop.Text = T(L, "crop_border")
        typed = None if self.cb_crop.SelectedIndex >= 0 else text_of(self.cb_crop)
        set_items_keep_index(self.cb_crop, self.crop_items())
        if typed:
            self.cb_crop.Text = typed
        self.lb_vp.Text = T(L, "vp_type")
        set_items_keep_index(self.cb_vp, self.vp_items())
        self.gb_sec3.Header = T(L, "sec3")
        self.ck_loc.Content = T(L, "loc_on")
        self.lb_loc_tpl.Text = T(L, "loc_tpl")
        self.lb_loc_vt.Text = T(L, "loc_vt")
        set_items_keep_index(self.cb_loc_vt, self.loc_vt_items())
        self.lb_loc_txt.Text = T(L, "loc_txt")
        self.lb_legend.Text = T(L, "legend")
        self.lb_sched.Text = T(L, "schedule")
        self.lb_hint3.Text = T(L, "hint3")
        set_items_keep_index(self.cb_loc_tpl, self.loc_tpl_items())
        combos = [(self.cb_legend, self.legends), (self.cb_sched, self.schedules)]
        combos += [(c, self.legends) for _, c in self.extra["legend"]]
        combos += [(c, self.schedules) for _, c in self.extra["sched"]]
        for cb, names in combos:
            typed = None if cb.SelectedIndex >= 0 else text_of(cb)
            set_items_keep_index(cb, self.side_items(names))
            if typed:
                cb.Text = typed
        for kind in ("legend", "sched"):
            for sp, _ in self.extra[kind]:
                sp.Children[1].ToolTip = T(L, "tip_remove_item")
        self.bt_add_legend.ToolTip = T(L, "tip_add_legend")
        self.bt_add_sched.ToolTip = T(L, "tip_add_sched")
        self.bt_preview.Content = T(L, "btn_preview")
        self.show_layout_state()
        self.gb_sec2.Header = T(L, "sec2")
        self.lb_tb.Text = T(L, "titleblock")
        self.show_area()
        for tb, key in zip(self.head_cells, HEAD_KEYS):
            if key:
                tb.Text = T(L, key)
        self.lab_shared.Text = T(L, "all_sheets")
        for ck in (self.ck_views, self.ck_gd, self.ck_tm, self.ck_stt):
            ck.ToolTip = T(L, "same_tip")
        self.bt_add.Content = T(L, "btn_add")
        self.bt_add_active.Content = T(L, "btn_add_active")
        self.bt_number.Content = T(L, "btn_number")
        self.bt_sort.Content = T(L, "btn_sort")
        self.lb_hint2.Text = T(L, "hint2")
        self.bt_cancel.Content = T(L, "btn_cancel")
        for row in self.rows:
            row.apply_language()
        self.refresh_status()

    def lang_changed(self, sender, args):
        new = "vi" if self.rb_vi.IsChecked else "en"
        if new != self.lang:
            self.lang = new
            self.apply_language()

    # --- title block
    def selected_titleblock(self):
        i = self.cb_tb.SelectedIndex
        return self.titleblocks[i][1] if 0 <= i < len(self.titleblocks) else None

    def tb_changed(self, sender, args):
        tb = self.selected_titleblock()
        self.area = core.titleblock_area(doc, tb) if tb is not None else None
        self.show_area()

    def show_area(self):
        if not self.ready:
            return
        a = self.area or core.DEFAULT_AREA
        w, h = a[2] - a[0], a[3] - a[1]
        if self.area:
            self.lb_area.Text = T(self.lang, "area_auto", w, h)
            self.lb_area.Foreground = Brushes.Gray
        else:
            self.lb_area.Text = T(self.lang, "area_default", w, h)
            self.lb_area.Foreground = Brushes.DarkOrange

    # --- building the table
    def build_head(self):
        g = make_grid()
        self.head_cells = []
        for i, key in enumerate(HEAD_KEYS):
            tb = TextBlock()
            tb.Text = key and T(self.lang, key) or (core.SHEET_PARAMS[i - 4] if 4 <= i <= 6 else u"")
            tb.FontWeight = FontWeights.SemiBold
            put(g, tb, i)
            self.head_cells.append(tb)
        self.gd_head.Children.Add(g)

    def locked_cell(self, g, col, ctl, key, default):
        dp = DockPanel()
        ck = CheckBox()
        ck.VerticalAlignment = VerticalAlignment.Center
        ck.Margin = Thickness(2, 0, 4, 0)
        DockPanel.SetDock(ck, Dock.Left)
        dp.Children.Add(ck)
        dp.Children.Add(ctl)
        put(g, dp, col)
        ck.IsChecked = bool(remembered(key, default))
        ck.Checked += self.apply_shared
        ck.Unchecked += self.apply_shared
        return ck

    def build_shared(self):
        g = make_grid()
        g.Margin = Thickness(0, 3, 0, 3)
        self.lab_shared = put(g, TextBlock(), 0)
        self.lab_shared.FontWeight = FontWeights.SemiBold

        self.cs_views = ComboBox()
        self.cs_views.ItemsSource = self.count_items()
        try:
            last_n = int(remembered("count", len(self.vrows)))
        except Exception:
            last_n = len(self.vrows)
        self.cs_views.SelectedIndex = max(0, min(last_n, len(self.vrows)) - 1)
        self.ck_views = self.locked_cell(g, 1, self.cs_views, "same_views", True)

        self.cs_gd = editable_combo(self.gd_values)
        self.cs_gd.Text = remembered("val_gd", u"")
        self.ck_gd = self.locked_cell(g, 4, self.cs_gd, "same_gd", True)

        self.cs_tm = editable_combo(self.tm_values)
        self.cs_tm.Text = remembered("val_tm", u"")
        self.ck_tm = self.locked_cell(g, 5, self.cs_tm, "same_tm", True)

        self.cs_stt = TextBox()
        self.cs_stt.Text = remembered("val_stt", u"")
        self.ck_stt = self.locked_cell(g, 6, self.cs_stt, "same_stt", False)

        self.cs_views.SelectionChanged += self.apply_shared
        for cb in (self.cs_gd, self.cs_tm):
            cb.SelectionChanged += self.apply_shared
            cb.LostFocus += self.apply_shared
        self.cs_stt.LostFocus += self.apply_shared
        self.gd_shared.Children.Add(g)

    def apply_shared(self, sender=None, args=None):
        """Copy the 'same for all' values into every row and lock those columns."""
        for row in self.rows:
            for ck, ctl, setter in (
                (self.ck_views, row.cb_views, lambda c: setattr(c, "SelectedIndex", self.cs_views.SelectedIndex)),
                (self.ck_gd, row.cb_gd, lambda c: setattr(c, "Text", combo_value(self.cs_gd))),
                (self.ck_tm, row.cb_tm, lambda c: setattr(c, "Text", combo_value(self.cs_tm))),
                (self.ck_stt, row.tb_stt, lambda c: setattr(c, "Text", text_of(self.cs_stt))),
            ):
                same = bool(ck.IsChecked)
                ctl.IsEnabled = not same
                if same:
                    setter(ctl)
        self.show_estimate()

    def add_row(self, callout=None):
        row = SheetRow(self, callout)
        self.rows.append(row)
        self.sp_rows.Children.Add(row.grid)
        self.apply_shared()
        self.refresh_status()
        return row

    def copy_to_levels(self, row):
        """⧉ on a row: pick other levels; each gets a row = new callout (same area) + its own sheet."""
        L = self.lang
        src = row.callout()
        if src is None:
            self.lb_status.Text = T(L, "st_pick_first")
            return
        options = core.other_levels(doc, src)
        have = [(lv, plans) for lv, plans in options if plans]
        missing = [lv.Name for lv, plans in options if not plans]
        if not have:
            self.lb_status.Text = T(L, "st_no_levels")
            return
        labels, by_label = [], {}
        for lv, plans in have:
            host = core.default_host_plan(doc, src, plans)
            lab = T(L, "pick_label", lv.Name, host.Name)
            labels.append(lab)
            by_label[lab] = (lv, plans, host)
        title = T(L, "pick_title", src.Name)
        if missing:
            title += T(L, "pick_missing", len(missing))
        picked = forms.SelectFromList.show(labels, title=title, multiselect=True,
                                           button_name=T(L, "pick_button"), width=700, height=500)
        if not picked:
            return
        at = self.rows.index(row) + 1
        skipped = []
        for lab in picked:
            lv, plans, host = by_label[lab]
            dup = [r for r in self.rows if r.is_level_row() and r.copy_from.Id == src.Id and r.level.Id == lv.Id]
            if dup:
                skipped.append(lv.Name)
                continue
            new = SheetRow(self, copy_from=src, level=lv, plans=plans, host=host)
            self.rows.insert(at, new)
            self.sp_rows.Children.Insert(at, new.grid)
            at += 1
        self.apply_shared()
        self.refresh_status()
        if skipped:
            self.lb_status.Text = T(L, "st_already", u", ".join(skipped))

    def remove_row(self, row):
        if len(self.rows) <= 1:
            self.lb_status.Text = T(self.lang, "st_keep_one")
            return
        self.sp_rows.Children.Remove(row.grid)
        self.rows.remove(row)
        self.refresh_status()

    def move_row(self, row, step):
        """▲ / ▼: move a row one place up or down (its sheet number moves with it)."""
        i = self.rows.index(row)
        j = i + step
        if j < 0 or j >= len(self.rows):
            return
        self.rows.pop(i)
        self.rows.insert(j, row)
        self.sp_rows.Children.Remove(row.grid)
        self.sp_rows.Children.Insert(j, row.grid)
        self.refresh_status()

    def sort_click(self, sender, args):
        """Sort the rows by callout name, numbers as numbers (1, 2 … 10)."""
        self.rows.sort(key=lambda r: r.sort_key())
        self.sp_rows.Children.Clear()
        for r in self.rows:
            self.sp_rows.Children.Add(r.grid)
        self.refresh_status()

    def refresh_status(self, sender=None, args=None):
        if not self.ready:
            return
        L = self.lang
        nums = [text_of(r.tb_number) for r in self.rows]
        msgs = []
        for n in sorted(set(x for x in nums if x)):
            if nums.count(n) > 1:
                msgs.append(T(L, "st_dup", n))
            if n in self.existing_numbers:
                msgs.append(T(L, "st_exists", n))
        self.lb_status.Text = u"  ".join(msgs)
        self.bt_create.Content = T(L, "btn_create", len(self.rows), plural(L, len(self.rows)))
        self.show_estimate()

    def planned_size(self):
        """(sheets, views, new callouts on other levels) for the rows as they are now."""
        views = 0
        for r in self.rows:
            views += self.view_count(r) + extra_count(r.extra_views())
        if self.ck_loc.IsChecked:
            views += len(self.rows)          # one location plan per sheet
        return len(self.rows), views, len([r for r in self.rows if r.is_level_row()])

    def show_estimate(self):
        """Live size / time / memory line under the table; orange = long run, red = risky."""
        if not self.ready or not hasattr(self, "ck_views"):
            return
        L = self.lang
        n_sh, n_v, n_lv = self.planned_size()
        n_x = 0
        for r in self.rows:
            n_x += extra_count(r.extra_views())
        level, minutes, reasons = core.batch_risk(n_sh, n_v, n_lv, L, n_sh if self.ck_loc.IsChecked else 0, n_x)
        free = core.free_ram_gb()
        dur = T(L, "sec", max(1, int(round(minutes * 60)))) if minutes < 1 else T(L, "min", int(round(minutes)))
        line = T(L, "est", n_sh, plural(L, n_sh), n_v, dur, (u"%.1f GB" % free) if free is not None else u"?")
        if reasons:
            line += u"   ⚠ " + u"  ".join(reasons)
        self.lb_info.Text = line
        self.lb_info.Foreground = {"ok": Brushes.Gray, "warn": Brushes.DarkOrange, "high": Brushes.Firebrick}[level]

    # --- buttons (names match the XAML)
    def add_click(self, sender, args):
        self.add_row(None)

    def add_active_click(self, sender, args):
        active = doc.ActiveView
        used = set(r.callout().Id.Value for r in self.rows if r.callout() is not None)
        kids = [v for v in self.callouts
                if active is not None and v.GetCalloutParentId() == active.Id and v.Id.Value not in used]
        if not kids:
            self.lb_status.Text = T(self.lang, "st_no_active", active.Name if active else u"?")
            return
        for v in kids:
            empty = [r for r in self.rows if not r.is_level_row() and r.callout() is None]
            if empty:
                ids = [c.Id for c in self.callouts]
                empty[0].cb_callout.SelectedIndex = ids.index(v.Id)
            else:
                self.add_row(v)

    def number_down_click(self, sender, args):
        first = self.rows[0]
        n1 = text_of(first.tb_number)
        if not n1 or bump(n1, 1) is None:
            self.lb_status.Text = T(self.lang, "st_number_first")
            return
        for i, row in enumerate(self.rows[1:], 1):
            row.tb_number.Text = bump(n1, i)
        s1 = text_of(first.tb_stt)
        if not self.ck_stt.IsChecked and s1 and bump(s1, 1) is not None:
            for i, row in enumerate(self.rows[1:], 1):
                row.tb_stt.Text = bump(s1, i)
        self.refresh_status()

    def cancel_click(self, sender, args):
        self.Close()

    def crop_choice(self):
        """'' (no change), core.SOLID, or a line pattern name; None if the typed name doesn't exist."""
        i = self.cb_crop.SelectedIndex
        if i == 0:
            return u""
        if i == 1:
            return core.SOLID
        if i >= 2:
            return self.patterns[i - 2]
        typed = text_of(self.cb_crop)
        if not typed or typed == T(self.lang, "no_change"):
            return u""
        if typed == T(self.lang, "solid"):
            return core.SOLID
        return typed if typed in self.patterns else None

    def create_click(self, sender, args):
        L = self.lang
        self.apply_shared()
        problems = []

        # section 1
        sfx = [r.suffix() for r in self.vrows]
        tpl = [r.template() for r in self.vrows]
        kinds = [r.kind() for r in self.vrows]
        try:
            scale = int(text_of(self.tb_scale))
            if scale <= 0:
                raise ValueError()
        except ValueError:
            problems.append(T(L, "v_scale"))
            scale = 0
        crop = self.crop_choice()
        if crop is None:
            problems.append(T(L, "v_pattern", text_of(self.cb_crop)))
        tb = self.selected_titleblock()
        if tb is None:
            problems.append(T(L, "v_tb"))
        vp_type = self.vp_choice()
        loc_on = bool(self.ck_loc.IsChecked)
        loc_tpl = self.cb_loc_tpl.SelectedItem if self.cb_loc_tpl.SelectedIndex > 0 else u""
        loc_vt = self.cb_loc_vt.SelectedItem if self.cb_loc_vt.SelectedIndex > 0 else u""
        loc_txt = self.cb_loc_txt.SelectedItem or u""
        legends, bad = self.side_values("legend")
        for b in bad:
            problems.append(T(L, "v_legend", b))
        scheds, bad = self.side_values("sched")
        for b in bad:
            problems.append(T(L, "v_sched", b))

        # section 2
        nums = [text_of(r.tb_number) for r in self.rows]
        max_n = 1           # most views any sheet uses: those view rows must be filled in
        jobs = []
        for i, row in enumerate(self.rows, 1):
            src = row.callout()
            host = row.host()
            num, name = nums[i - 1], text_of(row.tb_name)
            n = self.view_count(row)
            max_n = max(max_n, n)
            if row.is_level_row():
                if host is None:
                    problems.append(T(L, "v_host", i))
            elif src is None:
                problems.append(T(L, "v_callout", i))
            if not num:
                problems.append(T(L, "v_number", i))
            elif nums.count(num) > 1:
                problems.append(T(L, "v_number_dup", i, num))
            elif num in self.existing_numbers:
                problems.append(T(L, "v_number_exists", i, num))
            if not name:
                problems.append(T(L, "v_name", i))
            params = {
                P_GD: combo_value(self.cs_gd) if self.ck_gd.IsChecked else combo_value(row.cb_gd),
                P_TM: combo_value(self.cs_tm) if self.ck_tm.IsChecked else combo_value(row.cb_tm),
                P_STT: text_of(self.cs_stt) if self.ck_stt.IsChecked else text_of(row.tb_stt),
            }
            job = {"lang": L, "count": n, "scale": scale, "sheet_number": num,
                   "sheet_name": name, "sheet_params": params, "crop_pattern": crop or u"",
                   "titleblock_id": int(tb.Id.Value) if tb is not None else 0,
                   "area_mm": self.area, "viewport_type": vp_type,
                   "location": loc_on, "location_template": loc_tpl, "location_text_type": loc_txt,
                   "location_view_type": loc_vt,
                   "legends": legends, "schedules": scheds, "layout": self.layout}
            if row.ck_extra.IsChecked:
                if row.extra_views() is None:
                    problems.append(T(L, "v_extra_empty", i))
                else:
                    job["extra_views"] = row.extra_views()
            if row.is_level_row():
                job["copy_from_id"] = int(row.copy_from.Id.Value)
                job["host_plan_id"] = int(host.Id.Value) if host is not None else 0
            else:
                job["callout_id"] = int(src.Id.Value) if src is not None else 0
            jobs.append(job)

        used = sfx[:max_n]
        if any(not s for s in used):
            problems.append(T(L, "v_sfx"))
        elif len(set(used)) != len(used):
            problems.append(T(L, "v_sfx_dup"))
        if problems:
            self.lb_status.Text = u"  ".join(problems[:6]) + (u"  …" if len(problems) > 6 else u"")
            return

        recipe = [[sfx[i], tpl[i] or u"", kinds[i], self.vrows[i].view_type()] for i in range(len(self.vrows))]
        for job in jobs:
            job["recipe"] = recipe
        self.jobs = jobs

        # remember for next time (template / pattern values are stored language-neutral)
        config.lang = L
        config.scale = scale
        config.count = int(self.cs_views.SelectedItem)
        config.last_callout = jobs[0].get("callout_id") or jobs[0].get("copy_from_id") or 0
        config.titleblock = self.cb_tb.SelectedItem or u""
        config.crop_pattern = crop or u""
        config.viewport_type = vp_type
        config.loc_on = loc_on
        config.loc_tpl = loc_tpl
        config.loc_vt = loc_vt
        config.loc_txt = loc_txt
        config.legends = legends
        config.schedules = scheds
        config.legend = legends[0] if legends else u""
        config.schedule = scheds[0] if scheds else u""
        config.layout = self.layout
        config.same_views = bool(self.ck_views.IsChecked)
        config.same_gd = bool(self.ck_gd.IsChecked)
        config.same_tm = bool(self.ck_tm.IsChecked)
        config.same_stt = bool(self.ck_stt.IsChecked)
        config.val_gd = combo_value(self.cs_gd)
        config.val_tm = combo_value(self.cs_tm)
        config.val_stt = text_of(self.cs_stt)
        config.view_rows = recipe
        config.extra_settings = self.extra_settings
        try:
            script.save_config()
        except Exception:
            pass
        self.Close()


# ---------------------------------------------------------------------------
# Show the window, then make every sheet (one undo step; all or nothing)
# ---------------------------------------------------------------------------
class _WizardJobs(object):
    """The step-by-step window's one sheet, shaped like the table window's result."""

    def __init__(self, wz):
        self.jobs = [wz.job]
        self.lang = wz.lang


def show_wizard():
    """v1.13: the step-by-step window first. Returns the table window, the wizard's job holder,
    or None (cancelled)."""
    from av_dan_trang_wizard import WizardWindow
    try:
        wz = WizardWindow(doc, uidoc, remembered)
    except Exception as err:
        import traceback
        output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
        forms.alert(u"%s\n\n%s" % (T(remembered("lang", "en"), "win_fail"), err), title=TITLE, exitscript=True)
    wz.ShowDialog()
    if wz.choice == "create" and wz.job:
        for k, v in wz.remember.items():
            try:
                setattr(config, k, v)
            except Exception:
                pass
        try:
            script.save_config()
        except Exception:
            pass
        return _WizardJobs(wz)
    if wz.choice != "classic":
        return None
    try:
        tw = DanTrangWindow()
    except Exception as err:
        forms.alert(u"%s\n\n%s" % (T(remembered("lang", "en"), "win_fail"), err), title=TITLE, exitscript=True)
    tw.ShowDialog()
    return tw


win = show_wizard()
if win is None or not win.jobs:
    script.exit()
LANG = win.lang

# --- size / memory check before anything changes (limits measured, see core.batch_risk)
n_sheets = len(win.jobs)
n_views = sum((j["count"] or len(j.get("recipe") or [])) * max(1, len(j.get("levels") or []))
              + (1 if j.get("location") else 0) + extra_count(j.get("extra_views")) for j in win.jobs)
n_copies = len([j for j in win.jobs if j.get("copy_from_id")])
n_copies += sum(len([x for x in (j.get("levels") or []) if x.get("copy_from_id")]) for j in win.jobs)
n_locs = len([j for j in win.jobs if j.get("location")])
n_extra = sum(extra_count(j.get("extra_views")) for j in win.jobs)
risk, minutes, reasons = core.batch_risk(n_sheets, n_views, n_copies, LANG, n_locs, n_extra)
if risk != "ok":
    head = T(LANG, "risk_high") if risk == "high" else T(LANG, "risk_warn")
    if not forms.alert(head + u"\n\n" + u"\n\n".join(reasons) + u"\n\n" + T(LANG, "continue"),
                       title=TITLE, yes=True, no=True):
        script.exit()

results = []
error = None
batch_cache = {}        # lookups shared by all sheets of this run (templates, types, legends, …)
tg = DB.TransactionGroup(doc, u"Dan trang hoan thien (%d sheets)" % n_sheets)
tg.Start()
try:
    with forms.ProgressBar(title=T(LANG, "progress"), cancellable=True) as pb:
        for i, job in enumerate(win.jobs, 1):
            if pb.cancelled:
                raise Exception(T(LANG, "cancelled", i - 1, n_sheets))
            free = core.free_ram_gb()
            if free is not None and free < core.MIN_FREE_GB_STOP:
                raise Exception(T(LANG, "mem_stop", i - 1, n_sheets, free))
            try:
                results.append(core.run(doc, uidoc, job, batch_cache))
            except Exception as err:
                raise Exception(T(LANG, "row_err", i, job["sheet_number"], err))
            pb.update_progress(i, n_sheets)
    tg.Assimilate()
except Exception as err:
    error = err
finally:
    # whatever happened (error, Cancel, even an unexpected stop), never leave a half-made batch
    if tg.HasStarted() and not tg.HasEnded():
        tg.RollBack()
if error is not None or not results:
    forms.alert(u"%s\n\n%s" % (T(LANG, "nothing"), error if error is not None else T(LANG, "no_sheet")),
                title=TITLE, exitscript=True)

for res in results:
    output.print_md(u"## %s: sheet %s" % (TITLE, res["sheet"]))
    output.print_md(T(LANG, "md_head"))
    for row in res["views_created"]:
        output.print_md(u"| %s | %s | %s |" % (row["view"], row["template"], row["scale"]))
    if res["notes"]:
        output.print_md(T(LANG, "md_notes"))
        for note in res["notes"]:
            output.print_md(u"- %s" % note)

try:
    uidoc.ActiveView = doc.GetElement(DB.ElementId(Int64(results[0]["sheet_id"])))
except Exception:
    pass

# warnings worth seeing right away (the output window is easy to miss)
attention = []
for res in results:
    for note in res["important"]:
        attention.append(u"• %s: %s" % (res["sheet"].split(u"  ")[0], note))

n_made = len(results)
msg = T(LANG, "done", n_made, plural(LANG, n_made), sum(len(r["views_created"]) for r in results))
if attention:
    msg += u"\n\n" + T(LANG, "check") + u"\n" + u"\n".join(attention[:8])
    if len(attention) > 8:
        msg += u"\n" + T(LANG, "more", len(attention) - 8)
forms.alert(msg, title=TITLE)
