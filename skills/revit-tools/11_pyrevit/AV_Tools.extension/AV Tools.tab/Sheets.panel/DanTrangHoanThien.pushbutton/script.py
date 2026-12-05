# -*- coding: utf-8 -*-
"""Dàn trang hoàn thiện: for one or many callouts, copies each callout 3 or 4 times (Tường xây, Lát sàn, Trần, Chi tiết) and lays the copies out on a new sheet per callout (chosen title block, optional crop border line pattern), with the sheet's Lọc Giai Đoạn Hồ Sơ, Lọc Thư Mục Sheet and STT. English / Tiếng Việt. Ctrl+Z undoes everything."""
import re
import time

from pyrevit import revit, DB, forms, script
from System import Int64
from System.Windows import GridLength, Thickness, FontWeights, VerticalAlignment, SystemParameters, Visibility
from System.Windows.Media import Brushes
from System.Windows.Controls import (Grid, ColumnDefinition, ComboBox, TextBox, TextBlock,
                                     Button, CheckBox, DockPanel, Dock, StackPanel, Orientation)

from av_dan_trang_preview import PreviewWindow
from av_dan_trang_draw import DrawWindow, read_plan

import av_dan_trang as core
import av_naming as nm
from av_dan_trang_text import T, plural

TITLE = u"Dàn trang hoàn thiện"
P_GD, P_TM, P_STT = core.SHEET_PARAMS

# sheet table columns (px): callout, views, number, name, Lọc GĐ, Lọc TM, STT, sections / elevations,
# other levels, remove, up, down
COLS = [250, 70, 115, 240, 160, 165, 70, 76, 30, 30, 26, 26]      # v2.9: code + name in column 3
HEAD_KEYS = ["h_callout", "h_views", "h_number", "h_code_name", None, None, None, "h_extra", None, None, None, None]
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
        self.code_auto = True           # v2.9: code follows the callout name until the user types one
        self._setting = False
        self.copy_from = copy_from
        self.level = level
        self.plans = plans or []
        self.group = None           # v2.10 "together": [(level, plans, host)] copied onto this sheet
        self.group_own = True       # … and the callout's own views are on it too
        self.lab_level = None
        g = make_grid()
        g.Margin = Thickness(0, 1, 0, 1)
        self.grid = g

        if copy_from is None:
            dp0 = DockPanel()                   # v2.10: "+ N levels" mark for a sheet with several levels
            self.lab_group = TextBlock()
            self.lab_group.Foreground = Brushes.DarkMagenta
            self.lab_group.Margin = Thickness(4, 0, 2, 0)
            self.lab_group.VerticalAlignment = VerticalAlignment.Center
            self.lab_group.Visibility = Visibility.Collapsed
            DockPanel.SetDock(self.lab_group, Dock.Right)
            dp0.Children.Add(self.lab_group)
            self.cb_callout = ComboBox()
            self.cb_callout.ItemsSource = win.callout_labels()
            dp0.Children.Add(self.cb_callout)
            put(g, dp0, 0)
            self.cb_host = None
        else:
            dp = DockPanel()
            self.lab_level = TextBlock()
            self.lab_level.Margin = Thickness(0, 0, 4, 0)
            self.lab_level.Foreground = Brushes.DarkMagenta
            DockPanel.SetDock(self.lab_level, Dock.Left)
            dp.Children.Add(self.lab_level)
            self.cb_host = ComboBox()
            # v2.7: the level's plans + "(new plan)" (made by the tool; see "Plan for callouts")
            self.cb_host.ItemsSource = [p.Name for p in self.plans] + [T(win.lang, "new_plan_item")]
            ids = [p.Id for p in self.plans]
            if host is not None and host.Id in ids:
                self.cb_host.SelectedIndex = ids.index(host.Id)
            else:
                self.cb_host.SelectedIndex = len(self.plans)       # (new plan)
            dp.Children.Add(self.cb_host)
            put(g, dp, 0)
            self.cb_callout = None
        self.cb_views = put(g, ComboBox(), 1)
        self.cb_views.ItemsSource = win.count_items()
        self.cb_views.SelectedIndex = len(win.vrows) - 1          # all views by default
        self.tb_number = put(g, TextBox(), 2)
        dp_nm = DockPanel()                         # v2.9: code (for the name pattern) + sheet name
        self.tb_code = TextBox()
        self.tb_code.Width = 52
        self.tb_code.Margin = Thickness(0, 0, 3, 0)
        DockPanel.SetDock(self.tb_code, Dock.Left)
        dp_nm.Children.Add(self.tb_code)
        self.tb_name = TextBox()
        dp_nm.Children.Add(self.tb_name)
        put(g, dp_nm, 3)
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
        self.tb_code.TextChanged += self.code_typed
        self.tb_number.TextChanged += win.refresh_status
        self.apply_language()

        if self.cb_callout is not None:
            self.cb_callout.SelectionChanged += self.callout_changed
            if callout is not None:
                ids = [v.Id for v in win.callouts]
                if callout.Id in ids:
                    self.cb_callout.SelectedIndex = ids.index(callout.Id)
        else:
            self.refresh_name()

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
        self.tb_code.ToolTip = T(lang, "nm_code_h")
        if self.cb_callout is not None:
            set_items_keep_index(self.cb_callout, self.win.callout_labels())
        if self.lab_level is not None:
            self.lab_level.Text = T(lang, "level_on", self.level.Name)
            self.cb_host.ToolTip = T(lang, "tip_host", self.copy_from.Name, self.level.Name)

    def is_level_row(self):
        return self.copy_from is not None

    def set_group(self, entries, own=True):
        """v2.10: this sheet also gets these levels [(level, plans, host)] ([] / None = one level again)."""
        self.group = list(entries) if entries else None
        self.group_own = own
        if self.group or not own:
            names = self.level_names()
            self.lab_group.Text = u"[%s]" % core.level_span_text(names)     # the levels on this sheet
            self.lab_group.ToolTip = T(self.win.lang, "grp_tip", u", ".join(names))
            self.lab_group.Visibility = Visibility.Visible
        else:
            self.lab_group.Visibility = Visibility.Collapsed
        self.bt_lv.IsEnabled = not self.group and own

    def level_names(self):
        """Levels on this sheet, low to high (v2.10: several for a "together" sheet; v2.12: a typical
        run of the height rule counts with its first and last level)."""
        src = self.callout()
        if self.level is not None:
            lv = [self.level]
        elif not self.group and self.group_own:
            lv = [src.GenLevel] if (src is not None and src.GenLevel is not None) else []
        else:
            lv = [e[0] for e in (self.group or [])]
            if self.group_own and src is not None and src.GenLevel is not None:
                lv.append(src.GenLevel)
        for l in list(lv):
            lv += list(self.win.h_span.get(l.Id.Value) or [])
        seen, out = set(), []
        for l in sorted(lv, key=lambda x: x.Elevation):
            if l.Name not in seen:
                seen.add(l.Name)
                out.append(l.Name)
        return out

    def group_job(self):
        """core.run "levels" for a "together" sheet (low to high), number of new callouts."""
        src = self.callout()
        if src is None:
            return [], 0
        own = src.GenLevel
        items = []
        if self.group_own:
            items.append((own.Elevation if own is not None else 0.0, {"callout_id": int(src.Id.Value)}))
        n_new = 0
        new_host = self.win.host_choice("floor") == "new"
        for lv, plans, host in (self.group or []):
            if own is not None and lv.Id == own.Id:
                continue
            if host is not None and not new_host:
                e = {"copy_from_id": int(src.Id.Value), "host_plan_id": int(host.Id.Value)}
            else:
                e = {"copy_from_id": int(src.Id.Value), "host_plan_id": 0, "level_id": int(lv.Id.Value)}
            items.append((lv.Elevation, e))
            n_new += 1
        items.sort(key=lambda x: x[0])
        return [e for _, e in items], n_new

    def callout(self):
        """Existing callout of a normal row (None for a level row or nothing picked)."""
        if self.cb_callout is None:
            return None
        i = self.cb_callout.SelectedIndex
        return self.win.callouts[i] if 0 <= i < len(self.win.callouts) else None

    def host(self):
        """Floor plan that will hold the new callout (level rows only); None = "(new plan)" or nothing."""
        if self.cb_host is None:
            return None
        i = self.cb_host.SelectedIndex
        return self.plans[i] if 0 <= i < len(self.plans) else None

    def new_plan(self):
        """v2.7: level row set to "(new plan)" (the host plan is made by the tool)."""
        return self.cb_host is not None and self.cb_host.SelectedIndex == len(self.plans)

    def source_name(self):
        """Name of the callout this sheet is about (a level row: the one it copies)."""
        src = self.copy_from if self.copy_from is not None else self.callout()
        return src.Name if src is not None else u""

    def level_name(self):
        if self.level is not None:
            return self.level.Name
        src = self.callout()
        return src.GenLevel.Name if (src is not None and src.GenLevel is not None) else u""

    def refresh_name(self):
        """v2.9: code from the callout name (until typed) and the sheet name (until typed): the name
        pattern when it is on, else the prefix + level name as before."""
        on = self.win.nm_on()
        self.tb_code.IsEnabled = on
        self._setting = True
        try:
            if self.code_auto:
                c = core.callout_code(self.source_name())
                if text_of(self.tb_code) != c:
                    self.tb_code.Text = c
            if self.auto_name:
                nm_ = self.win.auto_sheet_name(self)
                if (self.tb_name.Text or u"") != nm_:
                    self.tb_name.Text = nm_
        finally:
            self._setting = False

    def callout_changed(self, sender, args):
        self.code_auto = True           # v2.9: another callout -> its own code
        self.refresh_name()
        self.win.refresh_status()

    def code_typed(self, sender, args):
        if not self._setting:
            self.code_auto = False
            self.refresh_name()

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
        lowest level first; rows without a callout go last. v2.10: sheets of one callout split by
        levels keep their order (lowest level first)."""
        if self.copy_from is not None:
            return (0, natural_key(self.copy_from.Name), 1, self.level.Elevation)
        src = self.callout()
        if src is None:
            return (1, [], 0, 0.0)
        if self.group or not self.group_own:
            lv = [e[0].Elevation for e in (self.group or [])]
            if self.group_own and src.GenLevel is not None:
                lv.append(src.GenLevel.Elevation)
            return (0, natural_key(src.Name), 0, min(lv) if lv else 0.0)
        return (0, natural_key(src.Name), 0, src.GenLevel.Elevation if src.GenLevel is not None else 0.0)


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
        self.placed = core.placed_view_sheets(doc)     # v2.3: callouts that already have their sheet
        self.done_cache = {}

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
        # v2.7: host plans for new callouts (floor: level rows; ceiling: ceiling views)
        self._host_want = {"floor": remembered("host_floor", "existing"), "ceiling": remembered("host_ceiling", "existing")}
        # v2.9: sheet names by pattern + numbers left free after each sheet
        self.ck_nm.IsChecked = bool(remembered("nm_on", False))
        self.tb_nm_mid.Text = u"%s" % remembered("nm_mid", core.NAME_MID_DEFAULT)
        self.tb_nm_gap.Text = u"%s" % remembered("nm_gap", 0)
        self.tb_nm_type.Text = u"%s" % (remembered("nm_type", u"") or u"")      # v2.13
        self.tb_nm_type.TextChanged += self.nm_changed
        self.tb_nm_mid.TextChanged += self.nm_changed
        self.tb_nm_gap.TextChanged += self.nm_changed
        self.h_span, self.h_label = {}, {}     # v2.12 height rule: level id -> [first, last] / 'TẦNG 4-19'
        # v2.10: "Same levels for all…" mode + levels per sheet (0 = Auto)
        self._lv_mode0 = remembered("lv_mode", "each")
        try:
            self._lv_per0 = int(remembered("lv_per_sheet", 0) or 0)
        except Exception:
            self._lv_per0 = 0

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
        self.ck_trim.IsChecked = bool(remembered("trim_grids", False))      # 2026-11-17 grids cut past the border
        # 2026-11-17 (user): the location can be a keyplan legend (Keyplan tool) with a "you are here" mark
        # on each sheet, like the step-by-step window. Same remembered keys as that window (wz_*).
        self.keyplans = core.list_keyplans(doc)
        self.kp_names = []
        self.fill_types = core.list_fill_types(doc)
        self.line_styles = core.list_line_styles(doc)
        self.rb_loc_kp.IsChecked = remembered("wz_loc_kind", "plan") == "keyplan"
        self.rb_loc_plan.IsChecked = not self.rb_loc_kp.IsChecked
        self.fill_keyplans(remembered("wz_keyplan", u"") or u"")
        self.ck_kp_level.IsChecked = bool(remembered("kp_by_level", True))
        mk = remembered("wz_mark", "auto")
        rb = {"fill": self.rb_m_fill, "line": self.rb_m_line, "none": self.rb_m_none}.get(mk, self.rb_m_auto)
        rb.IsChecked = True
        self.rb_s_rect.IsChecked = remembered("wz_mark_shape", "outline") == "rect"
        self.rb_s_out.IsChecked = not self.rb_s_rect.IsChecked
        self.ck_mark_label.IsChecked = bool(remembered("wz_mark_label", True))
        for cb, names, key in ((self.cb_mfill, self.fill_types, "wz_mark_fill"),
                               (self.cb_mline, self.line_styles, "wz_mark_line")):
            cb.ItemsSource = names
            last = remembered(key, u"")
            cb.SelectedIndex = names.index(last) if last in names else (0 if names else -1)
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

        self.cb_lang.SelectedIndex = 1 if self.lang == "vi" else 0
        try:
            from System import Uri
            from System.Windows.Media.Imaging import BitmapImage
            self.img_icon.Source = BitmapImage(Uri(script.get_bundle_file("icon.png")))
        except Exception:
            pass
        self.back_wizard = False
        self.reload = False
        self.preset_names = []
        # v2.3 "Follow ISO settings" (same remembered keys as the step-by-step window)
        self._iso_busy = True
        self.iso_stages = [s[0] for s in nm.STAGES if nm.stage_usable(s[0])]
        self.cb_stage.ItemsSource = [u"%s  ·  %s" % (s[0], s[1]) for s in nm.STAGES if nm.stage_usable(s[0])]
        st = remembered("wz_stage", u"ACD") or u"ACD"
        self.cb_stage.SelectedIndex = self.iso_stages.index(st) if st in self.iso_stages else (0 if self.iso_stages else -1)
        self.fill_folders(remembered("wz_folder", u"") or u"")
        self.ck_iso.IsChecked = bool(remembered("wz_iso", False)) and bool(self.iso_stages)
        self.ck_iso.IsEnabled = bool(self.iso_stages)
        self._iso_busy = False
        self.ready = True
        self.apply_language()
        if not self.callouts:
            self.lb_status.Text = T(self.lang, "st_no_callouts")
            self.bt_create.IsEnabled = False
        # v2.6: callouts just made with "Make callouts…": one row (= one sheet) each, in the order made
        pend = []
        for i in PENDING_CALLOUTS:
            for v in self.callouts:
                if int(v.Id.Value) == int(i):
                    pend.append(v)
                    break
        del PENDING_CALLOUTS[:]
        if pend:
            # in name order (LÕI THANG 1, 2, 3 …); each sheet named after its own callout, since the
            # usual "prefix + level" would give every sheet the same name (Cần xác nhận lại).
            # v2.9: with the name pattern on, the pattern names them (code from the callout name).
            pend.sort(key=lambda v: natural_key(v.Name))
            for v in pend:
                row = self.add_row(v)
                if not self.nm_on():
                    row._setting = True
                    row.tb_name.Text = (core.SHEET_NAME_PREFIX + u" " + v.Name).strip()
                    row._setting = False
        else:
            self.add_row(guess if guess is not None else (self.callouts[0] if self.callouts else None))
        if not self.iso_folder():           # ISO: suggest a folder from the first row's callout
            self._iso_busy = True
            self.fill_folders(u"")
            self._iso_busy = False
            self.refresh_status()

    # --- v2.9 sheet names by pattern
    def nm_on(self):
        try:
            return bool(self.ck_nm.IsChecked)
        except Exception:
            return False

    def nm_gap(self):
        try:
            return max(0, int(text_of(self.tb_nm_gap) or u"0"))
        except ValueError:
            return 0

    def row_kinds(self, row):
        """Kinds of the views this row's sheet gets (the first N view rows of section 1)."""
        n = self.view_count(row)
        return [r.kind() for r in self.vrows[:n]]

    def auto_sheet_name(self, row):
        if self.nm_on():
            return core.pattern_sheet_name(text_of(self.tb_nm_mid), text_of(row.tb_code), self.row_kinds(row),
                                           row.level_names(), text_of(self.tb_nm_type))
        if not row.is_level_row() and (row.group or not row.group_own):      # v2.10: several levels
            return (core.SHEET_NAME_PREFIX + u" " + core.level_range_text(row.level_names())).strip()
        lab = self.h_label.get(row.level.Id.Value if row.level is not None else -1)     # v2.12 typical run
        if lab:
            return (core.SHEET_NAME_PREFIX + u" " + lab).strip()
        return (core.SHEET_NAME_PREFIX + u" " + row.level_name()).strip()

    def nm_changed(self, sender=None, args=None):
        if not self.ready:
            return
        self.tb_nm_mid.IsEnabled = self.nm_on()
        self.tb_nm_type.IsEnabled = self.nm_on()
        self.refresh_status()

    def show_nm_example(self):
        if not self.nm_on() or not self.rows:
            self.lb_nm_info.Text = T(self.lang, "nm_on_h") if not self.nm_on() else u""
            return
        r = self.rows[0]
        self.lb_nm_info.Text = T(self.lang, "nm_example", self.auto_sheet_name(r))

    # --- language-dependent lists
    def callout_labels(self):
        out = []
        for v, p in zip(self.callouts, self.callout_parents):
            lab = T(self.lang, "callout_on", v.Name, p)
            done = self.done_for(v)
            if done:
                lab += T(self.lang, "done_mark", u", ".join(done))
            out.append(lab)
        return out

    def done_for(self, v):
        """Sheet numbers that already hold this callout's views (v2.3): views named after the callout
        + one of the view names in section 1 (or VỊ TRÍ). Cached per callout and view names."""
        sfx = tuple(r.suffix() for r in getattr(self, "vrows", []))
        key = (v.Id.Value, sfx)
        if key not in self.done_cache:
            self.done_cache[key] = core.done_sheets(self.placed, v.Name, sfx)
        return self.done_cache[key]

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
        self.paint_kp()
        self.refresh_status()

    # --- 2026-11-17 (user): location = keyplan legend + "you are here" mark (as in the step-by-step window)
    def loc_kind(self):
        return "keyplan" if self.rb_loc_kp.IsChecked else "plan"

    def loc_keyplan_raw(self):
        k = self.cb_kp.SelectedIndex
        return self.kp_names[k] if 0 <= k < len(self.kp_names) else None

    def loc_keyplan(self):
        """Keyplan legend name when the location is a keyplan (the layout preview asks)."""
        if self.ck_loc.IsChecked and self.loc_kind() == "keyplan":
            return self.loc_keyplan_raw()
        return None

    def kp_info(self, name):
        for n, i in self.keyplans:
            if n == name:
                return i
        return None

    def fill_keyplans(self, keep):
        """Keyplans ready for a mark first, then the ones to redraw once in Keyplan."""
        items = sorted(self.keyplans, key=lambda x: (0 if x[1].get("ready") else 1, x[0]))
        self.kp_names = [n for n, i in items]
        labels = [n + (u"" if i.get("ready") else T(self.lang, "wz3_kp_redraw")) for n, i in items]
        self._kp_busy = True
        try:
            self.cb_kp.ItemsSource = labels
            self.cb_kp.SelectedIndex = self.kp_names.index(keep) if keep in self.kp_names else (0 if labels else -1)
        finally:
            self._kp_busy = False

    def mark_choice(self):
        for rb, v in ((self.rb_m_fill, "fill"), (self.rb_m_line, "line"), (self.rb_m_none, "none")):
            if rb.IsChecked:
                return v
        return "auto"

    def keyplan_for(self, level):
        """The keyplan of one sheet: with 'each sheet: its level's keyplan' ticked, a ready keyplan made for
        that level (by the Keyplan tool's level, else the level name inside the legend name); else the one
        picked."""
        pick = self.loc_keyplan_raw()
        if not self.ck_kp_level.IsChecked or level is None:
            return pick
        want = u" ".join((level.Name or u"").upper().split())
        by_name = None
        for n, i in self.keyplans:
            if not i.get("ready") or i.get("source") == "dwg":
                continue
            if u" ".join((i.get("level") or u"").upper().split()) == want:
                return n
            if by_name is None and re.search(u"(^|[^0-9A-Z])%s($|[^0-9A-Z])" % re.escape(want), n.upper(), re.UNICODE):
                by_name = n
        return by_name or pick

    def kp_state(self):
        """'' (fine / not used) or a warning about the picked keyplan."""
        L = self.lang
        if not (self.ck_loc.IsChecked and self.loc_kind() == "keyplan"):
            return u""
        if not self.kp_names:
            return T(L, "wz3_kp_none")
        if self.mark_choice() == "none":
            return u""
        i = self.kp_info(self.loc_keyplan_raw())
        if i is None or not i.get("ready"):
            return T(L, "wz3_kp_old")
        if i.get("source") == "dwg":
            return T(L, "wz3_kp_dwg")
        return u""

    def paint_kp(self):
        if not hasattr(self, "kp_names"):           # called before section 3 is set up
            return
        on = bool(self.ck_loc.IsChecked)
        kp = self.loc_kind() == "keyplan"
        self.sp_loc_kind.Visibility = Visibility.Visible if on else Visibility.Collapsed
        self.sp_kp.Visibility = Visibility.Visible if (on and kp) else Visibility.Collapsed
        for c in (self.cb_loc_tpl, self.lb_loc_tpl):          # a keyplan keeps its own look: no template
            c.IsEnabled = on and not kp
        msg = self.kp_state()
        self.lb_kp_state.Text = msg
        self.lb_kp_state.Visibility = Visibility.Visible if msg else Visibility.Collapsed

    def loc_kind_click(self, sender, args):
        self.paint_kp()
        self.refresh_status()

    def kp_changed(self, sender, args):
        if getattr(self, "_kp_busy", False) or not self.ready:
            return
        self.paint_kp()
        self.refresh_status()

    def make_kp_click(self, sender, args):
        """Opens the real Keyplan tool (its own undo step); the new keyplan is picked."""
        try:
            made = make_keyplan(self) or []
        except Exception as e:
            self.lb_kp_state.Text = u"%s" % e
            self.lb_kp_state.Visibility = Visibility.Visible
            return
        self.keyplans = core.list_keyplans(doc)
        self.fill_keyplans(made[0] if made else self.loc_keyplan_raw())
        self.paint_kp()
        if not self.lb_kp_state.Text:
            self.lb_kp_state.Text = T(self.lang, "wz3_kp_made", u", ".join(made)) if made else \
                T(self.lang, "wz3_kp_nothing")
            self.lb_kp_state.Visibility = Visibility.Visible
        self.refresh_status()

    def host_choice(self, which):
        """v2.7: 'existing' | 'new' for "floor" / "ceiling"."""
        cb = getattr(self, "cb_host_" + which, None)
        if cb is not None and cb.SelectedIndex in (0, 1):
            return "new" if cb.SelectedIndex == 1 else "existing"
        return "new" if (getattr(self, "_host_want", {}) or {}).get(which) == "new" else "existing"

    def margin_mm(self):
        """2026-11-11 annotation margin (mm on paper) from the applied preset / last run; None = off.
        Set in the step-by-step window ("More"); the table window and its preview use it as it is."""
        return core.margin_value(remembered("annot_margin_mm", None))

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
        self.lb_mode.Text = u"·  " + T(L, "wz_batch")
        self.bt_back_wizard.Content = T(L, "tb_back")
        self.ck_iso.Content = T(L, "wz2_iso")
        self.ck_iso.ToolTip = T(L, "wz2_iso_h")
        self.ck_nm.Content = T(L, "nm_on")              # v2.9
        self.ck_nm.ToolTip = T(L, "nm_on_h")
        self.lb_nm_mid.Text = T(L, "nm_mid")
        self.lb_nm_type.Text = T(L, "nm_type")             # v2.13
        self.tb_nm_type.ToolTip = T(L, "nm_type_h")
        self.lb_nm_gap.Text = T(L, "nm_gap")
        self.tb_nm_gap.ToolTip = T(L, "nm_gap_h")
        self.lb_nm_gap.ToolTip = T(L, "nm_gap_h")
        self.lb_stage.Text = T(L, "wz2_stage")
        self.lb_folder.Text = T(L, "wz2_folder")
        self.lb_preset.Text = T(L, "preset_label")
        self.bt_preset_save.Content = T(L, "preset_save")
        self.bt_preset_del.Content = T(L, "preset_del")
        self.fill_presets()
        self.gb_sec1.Text = T(L, "sec1")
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
        self.lb_host_floor.Text = T(L, "host_floor")
        self.lb_host_ceiling.Text = T(L, "host_ceiling")
        for which in ("floor", "ceiling"):
            cb = getattr(self, "cb_host_" + which)
            keep = self.host_choice(which)
            cb.ItemsSource = [T(L, "host_existing"), T(L, "host_new")]
            cb.SelectedIndex = 1 if keep == "new" else 0
            cb.ToolTip = T(L, "host_tip")
        set_items_keep_index(self.cb_vp, self.vp_items())
        self.gb_sec3.Text = T(L, "sec3")
        self.ck_loc.Content = T(L, "loc_on")
        self.lb_loc_tpl.Text = T(L, "loc_tpl")
        self.lb_loc_vt.Text = T(L, "loc_vt")
        set_items_keep_index(self.cb_loc_vt, self.loc_vt_items())
        self.lb_loc_txt.Text = T(L, "loc_txt")
        self.lb_legend.Text = T(L, "legend")
        self.lb_sched.Text = T(L, "schedule")
        self.lb_hint3.Text = T(L, "hint3")
        self.ck_trim.Content = T(L, "trim_grids")
        self.ck_trim.ToolTip = T(L, "trim_grids_h")
        # 2026-11-17: keyplan as the location
        self.rb_loc_plan.Content = T(L, "wz3_loc_plan")
        self.rb_loc_kp.Content = T(L, "wz3_loc_kp")
        self.lb_kp.Text = T(L, "wz3_keyplan")
        self.bt_make_kp.Content = T(L, "wz3_make_kp")
        self.ck_kp_level.Content = T(L, "tb3_kp_level")
        self.ck_kp_level.ToolTip = T(L, "tb3_kp_level_h")
        self.lb_mark.Text = T(L, "wz3_mark")
        self.rb_m_auto.Content = T(L, "tb3_m_auto")
        self.rb_m_fill.Content = T(L, "wz3_m_fill")
        self.rb_m_line.Content = T(L, "wz3_m_line")
        self.rb_m_none.Content = T(L, "wz3_m_none")
        self.lb_shape.Text = T(L, "wz3_shape")
        self.rb_s_out.Content = T(L, "wz3_s_out")
        self.rb_s_rect.Content = T(L, "wz3_s_rect")
        self.ck_mark_label.Content = T(L, "wz3_label")
        self.lb_mfill.Text = T(L, "wz3_mark_fill")
        self.lb_mline.Text = T(L, "wz3_mark_line")
        self.fill_keyplans(self.loc_keyplan_raw())
        self.paint_kp()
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
        self.gb_sec2.Text = T(L, "sec2")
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
        self.bt_fixup.Content = T(L, "btn_fixup")         # v2.8
        self.bt_fixup.ToolTip = T(L, "tip_fixup")
        self.bt_number.Content = T(L, "btn_number")
        self.bt_same_lv.Content = T(L, "btn_same_lv")          # v2.10
        self.bt_same_lv.ToolTip = T(L, "tip_same_lv")
        self.bt_same_lv_h.Content = T(L, "btn_same_lv_h")      # v2.12
        self.bt_same_lv_h.ToolTip = T(L, "wz_lv_height_h")
        self.lb_lv_mode.Text = T(L, "lv_mode_lb")
        self.lb_lv_per.Text = T(L, "lv_per_lb")
        i = self.cb_lv_mode.SelectedIndex
        self.cb_lv_mode.ItemsSource = [T(L, "lv_each"), T(L, "lv_together")]
        self.cb_lv_mode.SelectedIndex = i if i >= 0 else (1 if self._lv_mode0 == "together" else 0)
        i = self.cb_lv_per.SelectedIndex
        self.cb_lv_per.ItemsSource = [T(L, "lv_auto")] + [u"%d" % n for n in range(1, 13)]
        self.cb_lv_per.SelectedIndex = i if i >= 0 else max(0, min(12, self._lv_per0))
        for r in getattr(self, "rows", []):
            if not r.is_level_row() and (r.group or not r.group_own):
                r.set_group(r.group, r.group_own)
        self.bt_sort.Content = T(L, "btn_sort")
        self.lb_hint2.Text = T(L, "hint2")
        self.bt_cancel.Content = T(L, "btn_cancel")
        for row in self.rows:
            row.apply_language()
        self.refresh_status()

    def lang_changed(self, sender, args):
        new = "vi" if self.cb_lang.SelectedIndex == 1 else "en"
        if new != self.lang:
            self.lang = new
            self.apply_language()

    # --- v2.3 "Follow ISO settings" (company naming, lib/av_naming.py)
    def iso_stage(self):
        i = self.cb_stage.SelectedIndex
        return self.iso_stages[i] if 0 <= i < len(self.iso_stages) else u""

    def iso_folder(self):
        folders = nm.FOLDERS.get(self.iso_stage()) or []
        i = self.cb_folder.SelectedIndex
        return folders[i] if 0 <= i < len(folders) else u""

    def fill_folders(self, keep):
        """Folders of the picked stage; keep `keep`, else suggest one from the first row's callout name."""
        folders = nm.FOLDERS.get(self.iso_stage()) or []
        keep = nm.OLD_SPELLING.get(keep, keep)
        if keep not in folders:
            c = self.rows[0].callout() if self.rows else None
            keep = nm.suggest_folder(self.iso_stage(), c.Name if c is not None else u"")
        self.cb_folder.ItemsSource = folders
        self.cb_folder.SelectedIndex = folders.index(keep) if keep in folders else -1

    def iso_on(self):
        return bool(self.ck_iso.IsChecked) and bool(self.iso_stage())

    def iso_settings(self):
        return {"wz_iso": bool(self.ck_iso.IsChecked), "wz_stage": self.iso_stage(), "wz_folder": self.iso_folder()}

    def iso_changed(self, sender, args):
        if self._iso_busy or not self.ready:
            return
        if sender is self.cb_stage:
            self._iso_busy = True
            self.fill_folders(self.iso_folder())
            self._iso_busy = False
        self.refresh_status()

    def apply_iso(self):
        """With the switch on: every row's sheet number = the next free '<stage>.<folder NN>.<NN>' (in row
        order, locked), Lọc Giai Đoạn / Lọc Thư Mục the same for all sheets (locked), Number down off.
        Off: everything editable again (the numbers stay as they are)."""
        if self._iso_busy:
            return
        self._iso_busy = True
        try:
            on = self.iso_on()
            self.cb_stage.IsEnabled = on
            self.cb_folder.IsEnabled = on
            self.bt_number.IsEnabled = not on
            for ck, cs in ((self.ck_gd, self.cs_gd), (self.ck_tm, self.cs_tm)):
                ck.IsEnabled = not on
                cs.IsEnabled = not on
            folder = self.iso_folder()
            for row in self.rows:
                row.tb_number.IsReadOnly = on and bool(folder)
                row.tb_number.Background = Brushes.WhiteSmoke if (on and folder) else Brushes.White
            if not on:
                self.lb_iso_info.Text = u""
                return
            if not folder:
                self.lb_iso_info.Text = T(self.lang, "wz2_pick_folder")
                return
            st = nm.stage(self.iso_stage())
            taken = list(self.existing_numbers)
            nums = []
            gap = self.nm_gap()
            for row in self.rows:
                n = nm.next_sheet_number(taken, self.iso_stage(), folder)
                taken.append(n)
                nums.append(n)
                for k in range(1, gap + 1):         # v2.9: numbers left free for hand-made sheets
                    b = core.bump_number(n, k)
                    if b:
                        taken.append(b)
                if text_of(row.tb_number) != n:
                    row.tb_number.Text = n
            self.ck_gd.IsChecked = True
            self.ck_tm.IsChecked = True
            self.cs_gd.Text = st[2] if st else u""
            self.cs_tm.Text = folder
            self.apply_shared()
            self.lb_iso_info.Text = T(self.lang, "tb_iso_vals", nums[0] if nums else u"–",
                                      nums[-1] if nums else u"–", self.cs_gd.Text or u"–", folder)
        finally:
            self._iso_busy = False

    # --- v2.3 presets (named setups, shared with the step-by-step window)
    def settings_now(self):
        """The window's setup as remembered keys (what a preset keeps; no sheet-specific values)."""
        try:
            scale = int(text_of(self.tb_scale))
        except ValueError:
            scale = core.DEFAULTS["scale"]
        legends = self.side_values("legend")[0]
        scheds = self.side_values("sched")[0]
        try:
            count = int(self.cs_views.SelectedItem)
        except Exception:
            count = len(self.vrows)
        out = {"scale": scale, "count": count, "titleblock": self.cb_tb.SelectedItem or u"",
               "crop_pattern": self.crop_choice() or u"", "viewport_type": self.vp_choice(),
               "host_floor": self.host_choice("floor"), "host_ceiling": self.host_choice("ceiling"),
               "loc_on": bool(self.ck_loc.IsChecked),
               "loc_tpl": self.cb_loc_tpl.SelectedItem if self.cb_loc_tpl.SelectedIndex > 0 else u"",
               "loc_vt": self.cb_loc_vt.SelectedItem if self.cb_loc_vt.SelectedIndex > 0 else u"",
               "loc_txt": self.cb_loc_txt.SelectedItem or u"",
               "trim_grids": bool(self.ck_trim.IsChecked), "grid_trim_mm": remembered("grid_trim_mm", None),
               # 2026-11-17: keyplan as the location (keys shared with the step-by-step window)
               "wz_loc_kind": self.loc_kind(), "wz_keyplan": self.loc_keyplan_raw() or u"",
               "wz_mark": self.mark_choice(), "kp_by_level": bool(self.ck_kp_level.IsChecked),
               "wz_mark_shape": "rect" if self.rb_s_rect.IsChecked else "outline",
               "wz_mark_label": bool(self.ck_mark_label.IsChecked),
               "wz_mark_fill": self.cb_mfill.SelectedItem or u"", "wz_mark_line": self.cb_mline.SelectedItem or u"",
               "legends": legends, "schedules": scheds,
               "legend": legends[0] if legends else u"", "schedule": scheds[0] if scheds else u"",
               "layout": self.layout, "same_views": bool(self.ck_views.IsChecked),
               "same_gd": bool(self.ck_gd.IsChecked), "same_tm": bool(self.ck_tm.IsChecked),
               "val_gd": combo_value(self.cs_gd), "val_tm": combo_value(self.cs_tm),
               "view_rows": [[r.suffix(), r.template() or u"", r.kind(), r.view_type()] for r in self.vrows],
               "extra_settings": self.extra_settings,
               "nm_on": self.nm_on(), "nm_mid": text_of(self.tb_nm_mid), "nm_gap": self.nm_gap(),
               "nm_type": text_of(self.tb_nm_type),
               "lv_mode": self.lv_mode(), "lv_per_sheet": max(0, self.cb_lv_per.SelectedIndex)}
        out.update(self.iso_settings())
        return out

    def fill_presets(self):
        self.preset_names = PRESETS.names()
        self._preset_busy = True
        self.cb_preset.ItemsSource = [T(self.lang, "preset_none")] + self.preset_names
        cur = PRESETS.current()
        self.cb_preset.SelectedIndex = 1 + self.preset_names.index(cur) if cur in self.preset_names else 0
        self._preset_busy = False

    def preset_picked(self, sender, args):
        if getattr(self, "_preset_busy", False) or not self.ready:
            return
        i = self.cb_preset.SelectedIndex
        if 1 <= i <= len(self.preset_names) and PRESETS.apply(self.preset_names[i - 1]):
            self.reload = True
            self.Close()

    def preset_save_click(self, sender, args):
        L = self.lang
        name = forms.ask_for_string(default=u"", prompt=T(L, "preset_ask"), title=TITLE)
        name = (name or u"").strip()
        if not name:
            return
        PRESETS.save(name, self.settings_now())
        self.fill_presets()
        self.lb_status.Text = T(L, "preset_saved", name)

    def preset_del_click(self, sender, args):
        L = self.lang
        i = self.cb_preset.SelectedIndex
        if not (1 <= i <= len(self.preset_names)):
            self.lb_status.Text = T(L, "preset_pick_first")
            return
        name = self.preset_names[i - 1]
        if forms.alert(T(L, "preset_del_ask", name), title=TITLE, yes=True, no=True):
            PRESETS.delete(name)
            self.fill_presets()
            self.lb_status.Text = T(L, "preset_deleted", name)

    def back_wizard_click(self, sender, args):
        """'< Step by step': close this window and open the step-by-step window again."""
        self.back_wizard = True
        self.Close()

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
        # v2.7: every level is offered; one without a floor plan (or with "new" chosen) gets
        # "(new plan)": the host plan is made by the tool
        if not options:
            self.lb_status.Text = T(L, "st_no_levels")
            return
        new_host = self.host_choice("floor") == "new"
        labels, by_label = [], {}
        for lv, plans in options:
            host = None if (new_host or not plans) else core.default_host_plan(doc, src, plans)
            lab = T(L, "pick_label", lv.Name, host.Name) if host is not None else T(L, "pick_label_new", lv.Name)
            labels.append(lab)
            by_label[lab] = (lv, plans, host)
        title = T(L, "pick_title", src.Name)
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
        self.apply_iso()                # rows added / removed / moved: renumber when ISO is on
        for r in self.rows:             # v2.9: auto names follow views / pattern / code
            r.refresh_name()
        self.show_nm_example()
        L = self.lang
        nums = [text_of(r.tb_number) for r in self.rows]
        msgs = []
        for n in sorted(set(x for x in nums if x)):
            if nums.count(n) > 1:
                msgs.append(T(L, "st_dup", n))
            if n in self.existing_numbers:
                msgs.append(T(L, "st_exists", n))
        for i, r in enumerate(self.rows, 1):
            c = r.callout()
            if c is not None and self.done_for(c):
                msgs.append(T(L, "st_done_row", i, u", ".join(self.done_for(c))))
        self.lb_status.Text = u"  ".join(msgs)
        self.bt_create.Content = T(L, "btn_create", len(self.rows), plural(L, len(self.rows)))
        self.show_estimate()

    def planned_size(self):
        """(sheets, views, new callouts on other levels) for the rows as they are now."""
        views = 0
        n_new = 0
        for r in self.rows:
            n_lv = 1
            if not r.is_level_row() and (r.group or not r.group_own):       # v2.10
                n_lv = len(r.level_names()) or 1
                n_new += len(r.group or [])
            views += self.view_count(r) * n_lv + extra_count(r.extra_views())
        if self.ck_loc.IsChecked:
            views += len(self.rows)          # one location plan per sheet
        return len(self.rows), views, len([r for r in self.rows if r.is_level_row()]) + n_new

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

    def fixup_click(self, sender, args):
        """v2.8 "Fix existing sheets…": pick sheets this tool made, see what each misses (the view names
        of section 1), then add only those views into the free space (core.run, existing-sheet path)."""
        L = self.lang
        try:
            recipe = [[r.suffix(), r.template() or u"", r.kind(), r.view_type()] for r in self.vrows]
            recipe = [r for r in recipe if r[0]]
            if not recipe:
                self.lb_status.Text = T(L, "v_sfx")
                return
            cands = core.fixup_candidates(doc, [r[0] for r in recipe])
            if not cands:
                self.lb_status.Text = T(L, "fix_none_found")
                return
            labels, by_label = [], {}
            for sh in cands:
                lab = u"%s   %s" % (sh.SheetNumber, sh.Name)
                labels.append(lab)
                by_label[lab] = sh
            picked = forms.SelectFromList.show(labels, title=T(L, "fix_pick_title"), multiselect=True,
                                               button_name=T(L, "fix_pick_btn"), width=760, height=560)
            if not picked:
                return
            try:
                scale0 = int(text_of(self.tb_scale))
            except ValueError:
                scale0 = core.DEFAULTS["scale"]
            names = set(v.Name for v in DB.FilteredElementCollector(doc).OfClass(DB.View))
            jobs, lines, skipped = [], [], []
            sheets_hit = set()
            for lab in picked:
                sh = by_label[lab]
                for g in core.fixup_scan(doc, sh, recipe, names):
                    for e in g["elsewhere"]:
                        skipped.append(T(L, "fix_elsewhere", sh.SheetNumber, g["base"], e))
                    if not g["missing"]:
                        continue
                    if g["source_id"] is None:
                        skipped.append(T(L, "fix_no_src", sh.SheetNumber, g["base"]))
                        continue
                    jobs.append({"lang": L, "count": 0, "recipe": g["missing"], "scale": g["scale"] or scale0,
                                 "sheet_id": int(sh.Id.Value), "sheet_number": sh.SheetNumber,
                                 "callout_id": g["source_id"], "name_base": g["base"],
                                 "crop_pattern": self.crop_choice() or u"", "viewport_type": self.vp_choice(),
                                 "location": False, "legend": u"", "schedule": u"", "legends": [], "schedules": [],
                                 "host_floor": self.host_choice("floor"), "host_ceiling": self.host_choice("ceiling")})
                    sheets_hit.add(sh.SheetNumber)
                    lines.append(u"• %s  %s: + %s" % (sh.SheetNumber, g["base"], u", ".join([r[0] for r in g["missing"]])))
            # v2.9: with the name pattern on, offer to rename the picked sheets (old -> new shown first)
            renames = []
            if self.nm_on():
                kinds_of = dict((r[0], r[2]) for r in recipe)
                for lab in picked:
                    sh = by_label[lab]
                    kinds, levels, code = [], [], u""
                    for g in core.fixup_scan(doc, sh, recipe, names):
                        kinds += [kinds_of.get(s, "plan") for s in g["have"]] + [r[2] for r in g["missing"]]
                        levels += [x for x in g["levels"] if x not in levels]
                        code = code or core.callout_code(g["base"])
                    lv_el = dict((l.Name, l.Elevation) for l in DB.FilteredElementCollector(doc).OfClass(DB.Level))
                    levels.sort(key=lambda n: lv_el.get(n, 0.0))
                    new = core.pattern_sheet_name(text_of(self.tb_nm_mid), code, kinds, levels,
                                                  text_of(self.tb_nm_type))
                    if new and new != sh.Name:
                        renames.append((sh, new))
            ren_jobs = []
            if renames:
                lst = u"\n".join([u"• %s  %s\n   → %s" % (s.SheetNumber, s.Name, n) for s, n in renames[:12]])
                if len(renames) > 12:
                    lst += u"\n…"
                if forms.alert(T(L, "fix_rename_q", len(renames), lst), title=TITLE, yes=True, no=True):
                    for s, n in renames:
                        ren_jobs.append({"lang": L, "count": 0, "recipe": [], "rename_sheet": True,
                                         "sheet_id": int(s.Id.Value), "sheet_number": s.SheetNumber,
                                         "new_name": n})
            if not jobs and ren_jobs:           # only renaming
                self.jobs = ren_jobs
                self.fixup = True
                self.Close()
                return
            if not jobs:
                self.lb_status.Text = T(L, "fix_nothing", len(picked)) + (
                    (u"  " + skipped[0]) if skipped else u"")
                return
            body = u"\n".join(lines[:20]) + (u"\n…" if len(lines) > 20 else u"")
            if skipped:
                body += u"\n\n" + u"\n".join(skipped[:6]) + (u"\n…" if len(skipped) > 6 else u"")
            if not forms.alert(T(L, "fix_confirm", len(sheets_hit), body), title=TITLE, yes=True, no=True):
                return
            self.jobs = jobs + ren_jobs         # v2.9: renaming after the views are added
            self.fixup = True
            for k, v in self.settings_now().items():
                setattr(config, k, v)
            config.lang = L
            try:
                script.save_config()
            except Exception:
                pass
            self.Close()
        except Exception as e:
            self.lb_status.Text = u"%s" % e

    def add_active_click(self, sender, args):
        active = doc.ActiveView
        used = set(r.callout().Id.Value for r in self.rows if r.callout() is not None)
        kids = [v for v in self.callouts
                if active is not None and v.GetCalloutParentId() == active.Id and v.Id.Value not in used]
        if not kids:
            self.lb_status.Text = T(self.lang, "st_no_active", active.Name if active else u"?")
            return
        # callouts that already have their sheet are left out (pick them in a row to redo them)
        done = [v for v in kids if self.done_for(v)]
        kids = [v for v in kids if not self.done_for(v)]
        for v in kids:
            empty = [r for r in self.rows if not r.is_level_row() and r.callout() is None]
            if empty:
                ids = [c.Id for c in self.callouts]
                empty[0].cb_callout.SelectedIndex = ids.index(v.Id)
            else:
                self.add_row(v)
        if done:
            names = u", ".join(v.Name for v in done[:4]) + (u" …" if len(done) > 4 else u"")
            self.lb_status.Text = T(self.lang, "st_done_skipped", len(done), names)

    def lv_mode(self):
        return "together" if self.cb_lv_mode.SelectedIndex == 1 else "each"

    def same_levels_h_click(self, sender, args):
        """v2.12: as "Same levels for all…" with the levels of the height rule (no pick list)."""
        self.same_levels_click(sender, args, by_height=True)

    def same_levels_click(self, sender, args, by_height=False):
        """v2.10: pick levels once; every callout row gets them, one sheet per level (level rows, as ⧉)
        or all levels of a callout on one sheet (split by "levels per sheet")."""
        L = self.lang
        try:
            base_rows = [r for r in self.rows if not r.is_level_row() and r.callout() is not None
                         and not r.group and r.group_own]
            if not base_rows:
                self.lb_status.Text = T(L, "st_lv_none")
                return
            levels = sorted(DB.FilteredElementCollector(doc).OfClass(DB.Level), key=lambda l: l.Elevation)
            plans_of = {}
            labels, by_label = [], {}
            for lv in levels:
                plans_of[lv.Id.Value] = core.floor_plans_on_level(doc, lv)
                lab = T(L, "lv_pick_item" if plans_of[lv.Id.Value] else "lv_pick_noplan", lv.Name)
                labels.append(lab)
                by_label[lab] = lv
            self.h_span, self.h_label = {}, {}
            if by_height:
                chosen = None               # per callout below (its own level stands for its run)
            else:
                picked = forms.SelectFromList.show(labels, title=T(L, "lv_pick_title"), multiselect=True,
                                                   button_name=T(L, "lv_pick_btn"), width=640, height=560)
                if not picked:
                    return
                chosen = sorted([by_label[p] for p in picked], key=lambda l: l.Elevation)
            new_host = self.host_choice("floor") == "new"
            mode = self.lv_mode()
            per = self.cb_lv_per.SelectedIndex          # 0 = Auto
            loc_side = bool(self.ck_loc.IsChecked) or bool(self.side_values("legend")[0]) or \
                bool(self.side_values("sched")[0])
            try:
                scale = int(text_of(self.tb_scale))
            except ValueError:
                scale = core.DEFAULTS["scale"]
            for row in base_rows:
                src = row.callout()
                own = src.GenLevel
                if by_height:               # v2.12: one level per run of equal storey heights
                    chosen = []
                    why_, secs_, parts_ = {}, None, []
                    try:                    # 2026-11-16: runs also cut where the layout changes (read-only)
                        plan_, why_, secs_ = core.layout_plan(doc, src, levels, own)
                        for lv in levels:
                            if lv.Id.Value in why_:
                                parts_.append(u"%s (%s)" % (lv.Name, why_[lv.Id.Value]))
                    except Exception:
                        plan_ = core.height_plan(levels, own)
                        why_, secs_ = {}, None
                    try:                    # 2026-11-17 (user): one summary of the suggested levels
                        head_, _, rest_ = core.suggest_text(plan_, why_, secs_, len(levels), L).partition(u"\n")
                        output.print_md(u"**%s - %s**  \n%s" % (src.Name, head_, rest_))
                    except Exception:
                        pass
                    if parts_:
                        output.print_md(u"- %s: %s" % (src.Name, T(L, "wz_lv_layout_why", u"; ".join(parts_), secs_)))
                    for rep, span, lab in plan_:
                        chosen.append(rep)
                        if span:
                            self.h_span[rep.Id.Value] = span
                            self.h_label[rep.Id.Value] = lab
                others = [lv for lv in chosen if own is None or lv.Id != own.Id]
                entries = []
                for lv in others:
                    plans = plans_of.get(lv.Id.Value) or []
                    host = None if (new_host or not plans) else core.default_host_plan(doc, src, plans)
                    entries.append((lv, plans, host))
                at = self.rows.index(row) + 1
                if mode == "each":
                    for lv, plans, host in entries:
                        if [r for r in self.rows if r.is_level_row() and r.copy_from.Id == src.Id
                                and r.level.Id == lv.Id]:
                            continue
                        new = SheetRow(self, copy_from=src, level=lv, plans=plans, host=host)
                        self.rows.insert(at, new)
                        self.sp_rows.Children.Insert(at, new.grid)
                        at += 1
                    continue
                # together: own level + the others, low to high, cut into sheets of k levels
                allv = [(own.Elevation if own is not None else 0.0, None)] + [(e[0].Elevation, e) for e in entries]
                allv.sort(key=lambda x: x[0])
                k = per if per > 0 else core.levels_fit(src, self.view_count(row), scale, self.area, loc_side,
                                                        margin=self.margin_mm())     # 2026-11-11 margin
                chunks = [allv[i:i + k] for i in range(0, len(allv), k)]
                for ci, ch in enumerate(chunks):
                    ents = [e for _, e in ch if e is not None]
                    has_own = len(ents) < len(ch)
                    if ci == 0:
                        tgt = row
                    else:
                        tgt = SheetRow(self, src)
                        self.rows.insert(at, tgt)
                        self.sp_rows.Children.Insert(at, tgt.grid)
                        at += 1
                        tgt.cb_views.SelectedIndex = row.cb_views.SelectedIndex
                        tgt.tb_code.Text = row.tb_code.Text if not row.code_auto else tgt.tb_code.Text
                        tgt.code_auto = row.code_auto
                    tgt.set_group(ents, has_own)
            self.apply_shared()
            self.refresh_status()
            n_co = len(base_rows)
            self.lb_status.Text = T(L, "st_lv_done", len(self.rows), n_co)
        except Exception as e:
            import traceback
            output.print_md(u"```\n%s\n```" % traceback.format_exc())
            self.lb_status.Text = u"%s" % e

    def number_down_click(self, sender, args):
        first = self.rows[0]
        n1 = text_of(first.tb_number)
        if not n1 or bump(n1, 1) is None:
            self.lb_status.Text = T(self.lang, "st_number_first")
            return
        gap = self.nm_gap()             # v2.9: numbers left free after each sheet; used ones skipped
        rest = core.gap_numbers(bump(n1, 1 + gap), len(self.rows) - 1, gap, self.existing_numbers)
        for row, n in zip(self.rows[1:], rest):
            row.tb_number.Text = n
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
        kp_on = loc_on and self.loc_kind() == "keyplan"        # 2026-11-17: keyplan as the location
        if kp_on and not self.loc_keyplan_raw():
            problems.append(T(L, "v_kp"))
        kp_job = {"location_kind": "keyplan", "mark": self.mark_choice(),
                  "mark_shape": "rect" if self.rb_s_rect.IsChecked else "outline",
                  "mark_label": bool(self.ck_mark_label.IsChecked),
                  "mark_fill": self.cb_mfill.SelectedItem or u"", "mark_line": self.cb_mline.SelectedItem or u""}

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
                if host is None and not row.new_plan():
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
                   "legends": legends, "schedules": scheds, "layout": self.layout,
                   "host_floor": self.host_choice("floor"), "host_ceiling": self.host_choice("ceiling"),
                   "annot_margin_mm": self.margin_mm(),         # 2026-11-11 (preset value; None = off)
                   "trim_grids": bool(self.ck_trim.IsChecked),  # 2026-11-17 grids cut past the border
                   "grid_trim_mm": remembered("grid_trim_mm", None)}
            if kp_on:
                lvl = row.level if row.is_level_row() else (src.GenLevel if src is not None else None)
                job.update(kp_job)
                job["keyplan"] = self.keyplan_for(lvl) or u""
            if row.ck_extra.IsChecked:
                if row.extra_views() is None:
                    problems.append(T(L, "v_extra_empty", i))
                else:
                    job["extra_views"] = row.extra_views()
            if row.is_level_row():
                job["copy_from_id"] = int(row.copy_from.Id.Value)
                job["host_plan_id"] = int(host.Id.Value) if host is not None else 0
                if host is None and row.new_plan():
                    job["level_id"] = int(row.level.Id.Value)      # v2.7: host plan made by core.run
                job["level_labels"] = dict((u"%d" % int(k), v) for k, v in self.h_label.items())   # v2.12
            elif src is not None and (row.group or not row.group_own):    # v2.10: several levels
                job["levels"], _ = row.group_job()
                job["level_labels"] = dict((u"%d" % int(k), v) for k, v in self.h_label.items())
            else:
                job["callout_id"] = int(src.Id.Value) if src is not None else 0
            jobs.append(job)

        used = sfx[:max_n]
        if any(not s for s in used):
            problems.append(T(L, "v_sfx"))
        elif len(set(used)) != len(used):
            problems.append(T(L, "v_sfx_dup"))
        if self.iso_on() and not self.iso_folder():
            problems.insert(0, T(L, "wz2_pick_folder"))
        if problems:
            self.lb_status.Text = u"  ".join(problems[:6]) + (u"  …" if len(problems) > 6 else u"")
            return

        # v2.3: callouts that already have their sheet -> ask once before making them again
        done = []
        for row in self.rows:
            c = row.callout()
            if c is not None and self.done_for(c):
                done.append(u"• %s  (%s)" % (c.Name, u", ".join(self.done_for(c))))
        if done:
            lst = u"\n".join(done[:10]) + (u"\n…" if len(done) > 10 else u"")
            if not forms.alert(T(L, "done_confirm", lst), title=TITLE, yes=True, no=True):
                return

        recipe = [[sfx[i], tpl[i] or u"", kinds[i], self.vrows[i].view_type()] for i in range(len(self.vrows))]
        for job in jobs:
            job["recipe"] = recipe
            job["batch_numbers"] = nums         # v2.13.1: a sections sheet made by the run avoids these
        self.jobs = jobs

        # remember for next time (template / pattern values are stored language-neutral)
        for k, v in self.settings_now().items():
            setattr(config, k, v)
        config.lang = L
        config.last_callout = jobs[0].get("callout_id") or jobs[0].get("copy_from_id") or 0
        config.same_stt = bool(self.ck_stt.IsChecked)
        config.val_stt = text_of(self.cs_stt)
        try:
            script.save_config()
        except Exception:
            pass
        self.Close()


# ---------------------------------------------------------------------------
# Show the window, then make every sheet (one undo step; all or nothing)
# ---------------------------------------------------------------------------
class PresetStore(object):
    """v2.3: named setups ("Căn hộ", "WC", "Sảnh thang" …) shared by both windows, kept in the
    pyRevit config ('presets' = {name: {remembered key: value}}). A preset holds the window's
    setup only (views, templates, scale, title block, side column, layout …), never the sheet
    number, callout or STT. Applying one writes its keys to the config; the window then reopens."""

    def all(self):
        try:
            return dict(remembered("presets", {}) or {})
        except Exception:
            return {}

    def names(self):
        return sorted(self.all().keys(), key=natural_key)

    def save(self, name, settings):
        p = self.all()
        p[name] = dict((k, v) for k, v in settings.items() if k in core.PRESET_KEYS)
        for k in core.CALLOUT_KEYS:             # v2.6: the Callout window's settings ride along
            v = remembered("co_" + k, None)
            if v is not None and ("co_" + k) not in p[name]:
                p[name]["co_" + k] = v
        config.presets = p
        config.preset_current = name
        self._store()

    def delete(self, name):
        p = self.all()
        p.pop(name, None)
        config.presets = p
        if self.current() == name:
            config.preset_current = u""
        self._store()

    def current(self):
        """Name of the preset applied / saved last (shown selected when a window opens)."""
        try:
            return remembered("preset_current", u"") or u""
        except Exception:
            return u""

    def apply(self, name):
        d = self.all().get(name)
        if not d:
            return False
        for k, v in d.items():
            if k in core.PRESET_KEYS:
                try:
                    setattr(config, k, v)
                except Exception:
                    pass
        config.preset_current = name
        self._store()
        return True

    def _store(self):
        try:
            script.save_config()
        except Exception:
            pass


PRESETS = PresetStore()


class _WizardJobs(object):
    """The step-by-step window's sheet(s), shaped like the table window's result. v2.4: several
    levels split into sheets -> one job per sheet (wz.jobs)."""

    def __init__(self, wz):
        self.jobs = list(getattr(wz, "jobs", None) or [wz.job])
        self.lang = wz.lang


PENDING_CALLOUTS = []      # v2.6: callouts made by "Make callouts…": the table window gets one row each


def make_callouts(owner, kinds=None):
    """v2.6, "Make callouts…" in step 2: opens the real Callout window (the Callout button's own
    remembered choices, pyRevit section 'Callout_config', with this button's preset values 'co_*' on
    top and the preset's kinds), makes the callouts as their OWN undo step (like the Callout button)
    and returns the ids of the callout views made ([] if cancelled)."""
    import os
    import av_callout_core as cco
    import av_callout_can_ho as capt
    from av_callout_wizard import CalloutWindow
    ccfg = script.get_config("Callout_config")

    def co_remembered(key, default):
        if key == "cw_kinds" and kinds:
            return list(kinds)
        if key in core.CALLOUT_KEYS:
            v = remembered("co_" + key, None)
            if v is not None:
                return v
        if key == "lang":
            return remembered("lang", default)
        try:
            val = ccfg.get_option(key, default)
            return default if val is None else val
        except Exception:
            return default
    icon = None
    try:
        here = os.path.dirname(script.get_bundle_file("icon.png"))
        p = os.path.normpath(os.path.join(here, "..", "..", "Views.panel", "Callout.pushbutton", "icon.png"))
        icon = p if os.path.isfile(p) else None
    except Exception:
        icon = None
    cw = CalloutWindow(doc, uidoc, co_remembered, icon)
    try:
        cw.Owner = owner
    except Exception:
        pass
    cw.ShowDialog()
    if cw.choice != "create" or not cw.job:
        return []
    for k, v in (cw.remember or {}).items():
        try:
            setattr(ccfg, k, v)                 # the Callout button remembers it too
            if k in core.CALLOUT_KEYS:
                setattr(config, "co_" + k, v)   # ... and this button, so a preset can keep it
        except Exception:
            pass
    try:
        script.save_config()
    except Exception:
        pass
    job = cw.job
    ids, notes = [], []
    tg = DB.TransactionGroup(doc, u"AV Callout")       # one Ctrl+Z, apart from the sheets
    tg.Start()
    try:
        if job.get("apartments"):
            ra = capt.run(doc, uidoc, job["apartments"])
            ids += [r["view_id"] for r in ra.get("made", [])]
            notes += [u"%s: %s" % (r.get("area"), r.get("reason")) for r in ra.get("failed", [])]
            notes += ra.get("notes", [])
        if job.get("items"):
            rc = cco.run(doc, uidoc, dict(job, apartments=None))
            ids += [r["view_id"] for r in rc.get("made", [])]
            notes += [u"%s" % f for f in rc.get("failed", [])]
            notes += rc.get("notes", [])
        if ids:
            tg.Assimilate()
        else:
            tg.RollBack()
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise
    if notes:
        output.print_md(u"## Callout")
        for n in notes:
            output.print_md(u"- %s" % n)
    return ids


def make_keyplan(owner):
    """v2.1, "Make keyplan…" in step 3: opens the real Keyplan window (with the Keyplan button's own
    remembered choices, pyRevit section 'Keyplan_config'), makes the keyplan as its OWN undo step, and
    returns the names of the legends made ([] if cancelled). Errors go back to the wizard's status line."""
    import os
    import av_keyplan as kpc
    from av_keyplan_wizard import KeyplanWindow
    kcfg = script.get_config("Keyplan_config")

    def kp_remembered(key, default):
        try:
            val = kcfg.get_option(key, default)
            return default if val is None else val
        except Exception:
            return default
    icon = None
    try:
        here = os.path.dirname(script.get_bundle_file("icon.png"))
        p = os.path.normpath(os.path.join(here, "..", "..", "Views.panel", "Keyplan.pushbutton", "icon.png"))
        icon = p if os.path.isfile(p) else None
    except Exception:
        icon = None
    kw = KeyplanWindow(doc, uidoc, kp_remembered, icon)
    try:
        kw.Owner = owner
    except Exception:
        pass
    kw.ShowDialog()
    if kw.choice != "create" or not kw.inputs:
        return []
    for k, v in kw.remember.items():
        try:
            setattr(kcfg, k, v)
        except Exception:
            pass
    try:
        script.save_config()
    except Exception:
        pass
    res = kpc.run(doc, uidoc, kw.inputs, cache=kw.cache)
    notes = res.get("notes") or []
    if notes:
        output.print_md(u"## Keyplan")
        for n in notes:
            output.print_md(u"- " + n)
    return [r.get("legend") for r in res.get("rows", []) if r.get("ok")]


def show_wizard():
    """The step-by-step window first; "Multi sheet" opens the table window, whose
    '< Step by step' link comes back here. Returns the table window, the wizard's job holder,
    or None (cancelled)."""
    start = "wizard"
    step = 1
    for _ in range(30):                 # back and forth between the two windows / preset reloads
        res = _show_wizard_once(start, step)
        if isinstance(res, tuple):      # ("again", "wizard" | "table"[, step to open on])
            start = res[1]
            step = res[2] if len(res) > 2 else 1
            continue
        return res
    return None


def _open_table():
    try:
        tw = DanTrangWindow()
    except Exception as err:
        forms.alert(u"%s\n\n%s" % (T(remembered("lang", "en"), "win_fail"), err), title=TITLE, exitscript=True)
    tw.ShowDialog()
    if getattr(tw, "reload", False):            # a preset was applied: reopen with it
        return ("again", "table")
    if getattr(tw, "back_wizard", False):       # '< Step by step': open on "Single sheet"
        try:
            config.wz_batch = False
            script.save_config()
        except Exception:
            pass
        return ("again", "wizard")
    return tw


def _show_wizard_once(start="wizard", step=1):
    if start == "table":
        return _open_table()
    from av_dan_trang_wizard import WizardWindow
    try:
        try:
            icon = script.get_bundle_file("icon.png")
        except Exception:
            icon = None
        wz = WizardWindow(doc, uidoc, remembered, icon, make_keyplan, PRESETS, step, make_callouts)
    except Exception as err:
        import traceback
        output.print_md(u"### %s\n```\n%s\n```" % (TITLE, traceback.format_exc()))
        forms.alert(u"%s\n\n%s" % (T(remembered("lang", "en"), "win_fail"), err), title=TITLE, exitscript=True)
    wz.ShowDialog()
    if wz.choice == "reload":                   # a preset was applied: reopen with it
        # v2.5: a Simple button also asks for a few keys to be kept (Simple mode, not the table)
        # and for the window to open straight on step 2
        for k, v in (wz.remember or {}).items():
            try:
                setattr(config, k, v)
            except Exception:
                pass
        try:
            script.save_config()
        except Exception:
            pass
        return ("again", "wizard", int(getattr(wz, "reload_step", 1) or 1))
    if wz.choice == "batch":                    # v2.6: several callouts made -> one sheet each
        for k, v in (wz.remember or {}).items():
            try:
                setattr(config, k, v)
            except Exception:
                pass
        try:
            script.save_config()
        except Exception:
            pass
        PENDING_CALLOUTS[:] = list(getattr(wz, "pending_callouts", None) or [])
        return _open_table()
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
    for k, v in (wz.remember or {}).items():    # remember "Multi sheet" for next time
        try:
            setattr(config, k, v)
        except Exception:
            pass
    try:
        script.save_config()
    except Exception:
        pass
    return _open_table()


win = show_wizard()
if win is None or not win.jobs:
    script.exit()
LANG = win.lang

# --- size / memory check before anything changes (limits measured, see core.batch_risk)
def _job_extras(j):
    """Section / elevation views one job makes (v2.4: once per level when made per level)."""
    n = extra_count(j.get("extra_views"))
    if j.get("extra_per_level"):
        n *= max(1, len(j.get("levels") or []))
    return n


n_sheets = 0
n_views = 0
n_copies = 0
n_extra = 0
for j in win.jobs:                      # plain loop (no generators inside sum() - IronPython)
    n_sheets += 2 if j.get("extra_sheet") else 1
    n_views += (j["count"] or len(j.get("recipe") or [])) * max(1, len(j.get("levels") or [])) \
        + (1 if j.get("location") else 0) + _job_extras(j)
    n_copies += 1 if j.get("copy_from_id") else 0
    n_copies += len([x for x in (j.get("levels") or []) if x.get("copy_from_id")])
    n_extra += _job_extras(j)
n_locs = len([j for j in win.jobs if j.get("location")])
risk, minutes, reasons = core.batch_risk(n_sheets, n_views, n_copies, LANG, n_locs, n_extra)
if risk != "ok":
    head = T(LANG, "risk_high") if risk == "high" else T(LANG, "risk_warn")
    if not forms.alert(head + u"\n\n" + u"\n\n".join(reasons) + u"\n\n" + T(LANG, "continue"),
                       title=TITLE, yes=True, no=True):
        script.exit()

results = []
error = None
batch_cache = {}        # lookups shared by all sheets of this run (templates, types, legends, …)
job_secs = []           # v2.7: seconds each sheet took (time report at the end)


def fmt_dur(sec, lang):
    """45 s / 3 min 12 s (Vietnamese: 45 giây / 3 phút 12 giây)."""
    sec = int(round(sec))
    m, s = sec // 60, sec % 60
    if lang == "vi":
        return (u"%d phút %d giây" % (m, s)) if m else (u"%d giây" % s)
    return (u"%d min %d s" % (m, s)) if m else (u"%d s" % s)


t_start = time.time()
tg = DB.TransactionGroup(doc, u"Dan trang hoan thien (%d sheets)" % n_sheets)
tg.Start()
try:
    n_jobs = len(win.jobs)              # v2.4: a job may also make a sections sheet (counted in n_sheets)
    with forms.ProgressBar(title=T(LANG, "progress"), cancellable=True) as pb:
        for i, job in enumerate(win.jobs, 1):
            if pb.cancelled:
                raise Exception(T(LANG, "cancelled", i - 1, n_jobs))
            free = core.free_ram_gb()
            if free is not None and free < core.MIN_FREE_GB_STOP:
                raise Exception(T(LANG, "mem_stop", i - 1, n_jobs, free))
            try:
                t_job = time.time()
                if job.get("rename_sheet"):     # v2.9 "Fix existing sheets…": rename to the pattern
                    results.append(core.rename_sheet(doc, job["sheet_id"], job["new_name"], LANG))
                else:
                    results.append(core.run(doc, uidoc, job, batch_cache))
                job_secs.append(time.time() - t_job)
            except Exception as err:
                raise Exception(T(LANG, "row_err", i, job["sheet_number"], err))
            pb.update_progress(i, n_jobs)
    tg.Assimilate()
except Exception as err:
    error = err
finally:
    # whatever happened (error, Cancel, even an unexpected stop), never leave a half-made batch
    if tg.HasStarted() and not tg.HasEnded():
        tg.RollBack()
t_total = time.time() - t_start
if error is not None or not results:
    forms.alert(u"%s\n\n%s\n\n%s" % (T(LANG, "nothing"), error if error is not None else T(LANG, "no_sheet"),
                                      T(LANG, "time_stopped", fmt_dur(t_total, LANG))),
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

# v2.7: how long it actually took (the estimate was shown before the run when it was long)
n_views_made = sum(len(r["views_created"]) for r in results)
per_sheet = t_total / max(1, len(results))
slow_i = job_secs.index(max(job_secs)) if job_secs else 0
est_txt = fmt_dur(minutes * 60.0, LANG)
output.print_md(T(LANG, "md_time", fmt_dur(t_total, LANG), fmt_dur(per_sheet, LANG),
                  results[slow_i]["sheet"].split(u"  ")[0] if results else u"-",
                  fmt_dur(job_secs[slow_i], LANG) if job_secs else u"-", est_txt, len(results), n_views_made))
time_line = T(LANG, "time_line", fmt_dur(t_total, LANG), fmt_dur(per_sheet, LANG), est_txt)

try:
    uidoc.ActiveView = doc.GetElement(DB.ElementId(Int64(results[0]["sheet_id"])))
except Exception:
    pass

# warnings worth seeing right away (the output window is easy to miss)
attention = []
for res in results:
    for note in res["important"]:
        attention.append(u"• %s: %s" % (res["sheet"].split(u"  ")[0], note))

n_made = len(results) + len([r for r in results if r.get("extra_sheet")])     # v2.4: + sections sheets
n_existing = len([r for r in results if r.get("existing_sheet")])
if n_made == 1 and results[0].get("existing_sheet") and not results[0].get("renamed"):
    msg = T(LANG, "done_existing", len(results[0]["views_created"]), results[0]["sheet"])
elif n_existing == len(results):        # v2.8 "Fix existing sheets…": only views added
    added = [r for r in results if not r.get("renamed")]
    n_ren = len(results) - len(added)
    msg = T(LANG, "done_fixup", sum(len(r["views_created"]) for r in added),
            len(set([r["sheet_id"] for r in added]))) if added else u""
    if n_ren:                           # v2.9
        msg = (msg + u"\n" if msg else u"") + T(LANG, "done_renamed", n_ren)
else:
    msg = T(LANG, "done", n_made, plural(LANG, n_made), sum(len(r["views_created"]) for r in results))
msg += u"\n" + time_line
if attention:
    msg += u"\n\n" + T(LANG, "check") + u"\n" + u"\n".join(attention[:8])
    if len(attention) > 8:
        msg += u"\n" + T(LANG, "more", len(attention) - 8)
forms.alert(msg, title=TITLE)
