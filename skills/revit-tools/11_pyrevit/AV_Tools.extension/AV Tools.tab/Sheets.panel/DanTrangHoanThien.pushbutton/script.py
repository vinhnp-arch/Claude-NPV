# -*- coding: utf-8 -*-
"""Dàn trang hoàn thiện: for one or many callouts, copies each callout 3 or 4 times (Tường xây, Lát sàn, Trần, Chi tiết) and lays the copies out on a new sheet per callout, with the sheet's Lọc Giai Đoạn Hồ Sơ, Lọc Thư Mục Sheet and STT. All in one window; Ctrl+Z undoes everything."""
import re

from pyrevit import revit, DB, forms, script
from System import Int64
from System.Windows import GridLength, Thickness, FontWeights, VerticalAlignment
from System.Windows.Media import Brushes
from System.Windows.Controls import (Grid, ColumnDefinition, ComboBox, TextBox, TextBlock,
                                     Button, CheckBox, DockPanel, Dock)

import av_dan_trang as core

TITLE = u"Dàn trang hoàn thiện"
NONE_TPL = u"(none - add later)"
P_GD, P_TM, P_STT = core.SHEET_PARAMS

# sheet table columns (px): callout, views, number, name, Lọc GĐ, Lọc TM, STT, other levels, remove
COLS = [250, 70, 115, 205, 160, 180, 70, 30, 30]
HEADS = [u"Callout", u"Views", u"Sheet number", u"Sheet name", P_GD, P_TM, P_STT, u"", u""]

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


def bump(s, k):
    """'A.CD.2301', 2 -> 'A.CD.2303' (last group of digits, same width). None if no digits."""
    m = re.search(r"(\d+)(?!.*\d)", s)
    if not m:
        return None
    d = m.group(1)
    return s[:m.start(1)] + str(int(d) + k).zfill(len(d)) + s[m.end(1):]


# ---------------------------------------------------------------------------
# one row of the sheet table
# ---------------------------------------------------------------------------
def small_button(g, col, text, tip):
    bt = put(g, Button(), col)
    bt.Content = text
    bt.ToolTip = tip
    bt.Padding = Thickness(0)
    bt.Margin = Thickness(0, 2, 2, 2)
    bt.Height = 24
    return bt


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
        g = make_grid()
        g.Margin = Thickness(0, 1, 0, 1)
        self.grid = g

        if copy_from is None:
            self.cb_callout = put(g, ComboBox(), 0)
            self.cb_callout.ItemsSource = win.callout_labels
            self.cb_host = None
        else:
            dp = DockPanel()
            lab = TextBlock()
            lab.Text = u"⊕ %s  on" % level.Name
            lab.Margin = Thickness(0, 0, 4, 0)
            lab.Foreground = Brushes.DarkMagenta
            DockPanel.SetDock(lab, Dock.Left)
            dp.Children.Add(lab)
            self.cb_host = ComboBox()
            self.cb_host.ItemsSource = [p.Name for p in self.plans]
            self.cb_host.ToolTip = (u"New callout, same area as '%s', made on this floor plan of %s"
                                    % (copy_from.Name, level.Name))
            ids = [p.Id for p in self.plans]
            self.cb_host.SelectedIndex = ids.index(host.Id) if host is not None and host.Id in ids else 0
            dp.Children.Add(self.cb_host)
            put(g, dp, 0)
            self.cb_callout = None
        self.cb_views = put(g, ComboBox(), 1)
        self.cb_views.ItemsSource = [u"3", u"4"]
        self.cb_views.SelectedIndex = 1
        self.tb_number = put(g, TextBox(), 2)
        self.tb_name = put(g, TextBox(), 3)
        self.cb_gd = put(g, editable_combo(win.gd_values), 4)
        self.cb_tm = put(g, editable_combo(win.tm_values), 5)
        self.tb_stt = put(g, TextBox(), 6)
        bt_lv = small_button(g, 7, u"⧉", u"Same callout on other levels: adds a row (and a sheet) per level")
        bt_lv.IsEnabled = copy_from is None
        bt = small_button(g, 8, u"✕", u"Remove this row")

        bt_lv.Click += self.copy_levels
        bt.Click += self.remove
        self.cb_views.SelectionChanged += win.refresh_status
        self.tb_name.TextChanged += self.name_typed
        self.tb_number.TextChanged += win.refresh_status

        if self.cb_callout is not None:
            self.cb_callout.SelectionChanged += self.callout_changed
            if callout is not None:
                ids = [v.Id for v in win.callouts]
                if callout.Id in ids:
                    self.cb_callout.SelectedIndex = ids.index(callout.Id)
        else:
            self.set_auto_name(level.Name)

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


# ---------------------------------------------------------------------------
# the window
# ---------------------------------------------------------------------------
class DanTrangWindow(forms.WPFWindow):
    """Section 1: the views every sheet gets (names, templates, scale).
    Section 2: one row per new sheet (callout, 3/4 views, number, name, Lọc GĐ, Lọc TM, STT),
    with a 'same for all' row. Sets self.jobs (list of core.run inputs) on Create."""

    def __init__(self):
        forms.WPFWindow.__init__(self, script.get_bundle_file("ui.xaml"))
        self.jobs = None
        self.rows = []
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
        self.callouts.sort(key=lambda v: (rank(v), v.Name))
        self.callout_labels = []
        for v in self.callouts:
            p = doc.GetElement(v.GetCalloutParentId())
            self.callout_labels.append(u"%s   (on %s)" % (v.Name, p.Name if p is not None else u"?"))

        # --- section 1: view names, templates, scale
        plan_t, ceil_t = [], []
        for t in DB.FilteredElementCollector(doc).OfClass(DB.View):
            if not t.IsTemplate:
                continue
            if t.ViewType == DB.ViewType.FloorPlan:
                plan_t.append(t.Name)
            elif t.ViewType == DB.ViewType.CeilingPlan:
                ceil_t.append(t.Name)
        plan_t = [NONE_TPL] + sorted(plan_t)
        ceil_t = [NONE_TPL] + sorted(ceil_t)
        self.tpl_boxes = [self.cb_tpl1, self.cb_tpl2, self.cb_tpl3, self.cb_tpl4]
        self.sfx_boxes = [self.tb_sfx1, self.tb_sfx2, self.tb_sfx3, self.tb_sfx4]
        for i, cb in enumerate(self.tpl_boxes):
            items = ceil_t if i == 2 else plan_t
            cb.ItemsSource = items
            last = remembered("tpl%d" % (i + 1), NONE_TPL)
            cb.SelectedIndex = items.index(last) if last in items else 0
        for i, tb in enumerate(self.sfx_boxes):
            tb.Text = remembered("sfx%d" % (i + 1), core.PRESET[i][0])
        self.tb_scale.Text = u"%s" % remembered("scale", core.DEFAULTS["scale"])

        # --- section 2: header, 'same for all' row, first sheet row
        self.gd_values = core.sheet_param_values(doc, P_GD)
        self.tm_values = core.sheet_param_values(doc, P_TM)
        self.build_head()
        self.build_shared()
        self.lb_info.Text = u""
        if not self.callouts:
            self.lb_status.Text = u"There are no callouts in this model."
            self.bt_create.IsEnabled = False
        self.add_row(guess if guess is not None else (self.callouts[0] if self.callouts else None))

    # --- building the table
    def build_head(self):
        g = make_grid()
        for i, h in enumerate(HEADS):
            tb = TextBlock()
            tb.Text = h
            tb.FontWeight = FontWeights.SemiBold
            put(g, tb, i)
        self.gd_head.Children.Add(g)

    def locked_cell(self, g, col, ctl, key, default):
        dp = DockPanel()
        ck = CheckBox()
        ck.ToolTip = u"Same for all sheets"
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
        lab = put(g, TextBlock(), 0)
        lab.Text = u"  All sheets  (tick = same for all) →"
        lab.FontWeight = FontWeights.SemiBold

        self.cs_views = ComboBox()
        self.cs_views.ItemsSource = [u"3", u"4"]
        self.cs_views.SelectedIndex = 0 if int(remembered("count", 4)) == 3 else 1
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
        src = row.callout()
        if src is None:
            self.lb_status.Text = u"Pick a callout in that row first, then click ⧉."
            return
        options = core.other_levels(doc, src)
        have = [(lv, plans) for lv, plans in options if plans]
        missing = [lv.Name for lv, plans in options if not plans]
        if not have:
            self.lb_status.Text = u"No other level has a floor plan to hold the callout."
            return
        labels, by_label = [], {}
        for lv, plans in have:
            host = core.default_host_plan(doc, src, plans)
            lab = u"%s      → new callout on plan: %s" % (lv.Name, host.Name)
            labels.append(lab)
            by_label[lab] = (lv, plans, host)
        title = u"Same callout on other levels: %s" % src.Name
        if missing:
            title += u"   (no floor plan, not listed: %d levels)" % len(missing)
        picked = forms.SelectFromList.show(labels, title=title, multiselect=True,
                                           button_name=u"Add a sheet for each", width=700, height=500)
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
            self.lb_status.Text = u"Already in the table, not added again: %s" % u", ".join(skipped)

    def remove_row(self, row):
        if len(self.rows) <= 1:
            self.lb_status.Text = u"Keep at least one sheet row."
            return
        self.sp_rows.Children.Remove(row.grid)
        self.rows.remove(row)
        self.refresh_status()

    def refresh_status(self, sender=None, args=None):
        nums = [text_of(r.tb_number) for r in self.rows]
        msgs = []
        for n in sorted(set(x for x in nums if x)):
            if nums.count(n) > 1:
                msgs.append(u"Sheet number %s is used in more than one row." % n)
            if n in self.existing_numbers:
                msgs.append(u"Sheet %s already exists." % n)
        self.lb_status.Text = u"  ".join(msgs)
        self.bt_create.Content = u"Create %d sheet%s" % (len(self.rows), u"" if len(self.rows) == 1 else u"s")
        self.show_estimate()

    def planned_size(self):
        """(sheets, views, new callouts on other levels) for the rows as they are now."""
        views = 0
        for r in self.rows:
            item = self.cs_views.SelectedItem if self.ck_views.IsChecked else r.cb_views.SelectedItem
            try:
                views += int(item)
            except Exception:
                views += 4
        return len(self.rows), views, len([r for r in self.rows if r.is_level_row()])

    def show_estimate(self):
        """Live size / time / memory line under the table; orange = long run, red = risky."""
        if not hasattr(self, "ck_views"):
            return
        n_sh, n_v, n_lv = self.planned_size()
        level, minutes, reasons = core.batch_risk(n_sh, n_v, n_lv)
        free = core.free_ram_gb()
        line = u"%d sheet%s, %d views, about %s.   Free memory: %s." % (
            n_sh, u"" if n_sh == 1 else u"s", n_v,
            (u"%d s" % max(1, round(minutes * 60))) if minutes < 1 else (u"%.0f min" % round(minutes)),
            (u"%.1f GB" % free) if free is not None else u"?")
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
            self.lb_status.Text = u"No (more) callouts on the active view '%s'." % (active.Name if active else u"?")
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
            self.lb_status.Text = u"Type a sheet number ending in digits in row 1 first (e.g. A.CD.2301)."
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

    def create_click(self, sender, args):
        self.apply_shared()
        problems = []

        # section 1
        sfx = [text_of(tb) for tb in self.sfx_boxes]
        tpl = [cb.SelectedItem for cb in self.tpl_boxes]
        try:
            scale = int(text_of(self.tb_scale))
            if scale <= 0:
                raise ValueError()
        except ValueError:
            problems.append(u"Scale must be a whole number, e.g. 50.")
            scale = 0

        # section 2
        nums = [text_of(r.tb_number) for r in self.rows]
        need4 = False
        jobs = []
        for i, row in enumerate(self.rows, 1):
            src = row.callout()
            host = row.host()
            num, name = nums[i - 1], text_of(row.tb_name)
            n = int(self.cs_views.SelectedItem if self.ck_views.IsChecked else row.cb_views.SelectedItem)
            need4 = need4 or n == 4
            if row.is_level_row():
                if host is None:
                    problems.append(u"Row %d: pick the floor plan for the new callout." % i)
            elif src is None:
                problems.append(u"Row %d: pick a callout." % i)
            if not num:
                problems.append(u"Row %d: type a sheet number." % i)
            elif nums.count(num) > 1:
                problems.append(u"Row %d: sheet number %s is in more than one row." % (i, num))
            elif num in self.existing_numbers:
                problems.append(u"Row %d: sheet %s already exists." % (i, num))
            if not name:
                problems.append(u"Row %d: type a sheet name." % i)
            params = {
                P_GD: combo_value(self.cs_gd) if self.ck_gd.IsChecked else combo_value(row.cb_gd),
                P_TM: combo_value(self.cs_tm) if self.ck_tm.IsChecked else combo_value(row.cb_tm),
                P_STT: text_of(self.cs_stt) if self.ck_stt.IsChecked else text_of(row.tb_stt),
            }
            job = {"count": n, "scale": scale, "sheet_number": num,
                   "sheet_name": name, "sheet_params": params}
            if row.is_level_row():
                job["copy_from_id"] = int(row.copy_from.Id.Value)
                job["host_plan_id"] = int(host.Id.Value) if host is not None else 0
            else:
                job["callout_id"] = int(src.Id.Value) if src is not None else 0
            jobs.append(job)

        used = sfx if need4 else sfx[:3]
        if any(not s for s in used):
            problems.append(u"Every view in section 1 needs a name.")
        elif len(set(used)) != len(used):
            problems.append(u"View names in section 1 must be different.")
        if problems:
            self.lb_status.Text = u"  ".join(problems[:6]) + (u"  …" if len(problems) > 6 else u"")
            return

        kinds = ["plan", "plan", "ceiling", "plan"]
        recipe = [[sfx[i], (u"" if tpl[i] in (None, NONE_TPL) else tpl[i]), kinds[i]] for i in range(4)]
        for job in jobs:
            job["recipe"] = recipe
        self.jobs = jobs

        # remember for next time
        config.scale = scale
        config.count = int(self.cs_views.SelectedItem)
        config.last_callout = jobs[0].get("callout_id") or jobs[0].get("copy_from_id") or 0
        config.same_views = bool(self.ck_views.IsChecked)
        config.same_gd = bool(self.ck_gd.IsChecked)
        config.same_tm = bool(self.ck_tm.IsChecked)
        config.same_stt = bool(self.ck_stt.IsChecked)
        config.val_gd = combo_value(self.cs_gd)
        config.val_tm = combo_value(self.cs_tm)
        config.val_stt = text_of(self.cs_stt)
        for i in range(4):
            setattr(config, "sfx%d" % (i + 1), sfx[i])
            setattr(config, "tpl%d" % (i + 1), tpl[i] or NONE_TPL)
        try:
            script.save_config()
        except Exception:
            pass
        self.Close()


# ---------------------------------------------------------------------------
# Show the window, then make every sheet (one undo step; all or nothing)
# ---------------------------------------------------------------------------
try:
    win = DanTrangWindow()
except Exception as err:
    forms.alert(u"The window couldn't open; nothing was changed.\n\n%s" % err, title=TITLE, exitscript=True)
win.ShowDialog()
if not win.jobs:
    script.exit()

# --- size / memory check before anything changes (limits measured, see core.batch_risk)
n_sheets = len(win.jobs)
n_views = sum(j["count"] for j in win.jobs)
n_copies = len([j for j in win.jobs if j.get("copy_from_id")])
risk, minutes, reasons = core.batch_risk(n_sheets, n_views, n_copies)
if risk != "ok":
    head = (u"⚠ This batch may be too big for Revit." if risk == "high"
            else u"Heads-up before you start.")
    if not forms.alert(head + u"\n\n" + u"\n\n".join(reasons) + u"\n\nContinue anyway?",
                       title=TITLE, yes=True, no=True):
        script.exit()

results = []
error = None
tg = DB.TransactionGroup(doc, u"Dan trang hoan thien (%d sheets)" % n_sheets)
tg.Start()
try:
    with forms.ProgressBar(title=u"Dàn trang hoàn thiện: sheet {value} of {max_value}   (Cancel = undo everything)",
                           cancellable=True) as pb:
        for i, job in enumerate(win.jobs, 1):
            if pb.cancelled:
                raise Exception(u"Cancelled by you after %d of %d sheets." % (i - 1, n_sheets))
            free = core.free_ram_gb()
            if free is not None and free < core.MIN_FREE_GB_STOP:
                raise Exception(u"Stopped for safety after %d of %d sheets: free memory fell to %.1f GB. "
                                u"Close other programs or make fewer sheets." % (i - 1, n_sheets, free))
            try:
                results.append(core.run(doc, uidoc, job))
            except Exception as err:
                raise Exception(u"Row %d (sheet %s): %s" % (i, job["sheet_number"], err))
            pb.update_progress(i, n_sheets)
    tg.Assimilate()
except Exception as err:
    error = err
finally:
    # whatever happened (error, Cancel, even an unexpected stop), never leave a half-made batch
    if tg.HasStarted() and not tg.HasEnded():
        tg.RollBack()
if error is not None or not results:
    forms.alert(u"Nothing was changed.\n\n%s" % (error if error is not None else u"No sheet was made."),
                title=TITLE, exitscript=True)

for res in results:
    output.print_md(u"## %s: sheet %s" % (TITLE, res["sheet"]))
    output.print_md(u"| View | Template | Scale |\n|---|---|---|")
    for row in res["views_created"]:
        output.print_md(u"| %s | %s | %s |" % (row["view"], row["template"], row["scale"]))
    if res["notes"]:
        output.print_md(u"**Notes**")
        for note in res["notes"]:
            output.print_md(u"- %s" % note)

try:
    uidoc.ActiveView = doc.GetElement(DB.ElementId(Int64(results[0]["sheet_id"])))
except Exception:
    pass

# warnings worth seeing right away (the output window is easy to miss)
IMPORTANT = (u"Skipped", u"don't fit", u"not found", u"couldn't", u"read-only", u"comes from template",
             u"doesn't fit", u"can't be placed", u"Revit warning")
attention = []
for res in results:
    for note in res["notes"]:
        if any(k in note for k in IMPORTANT):
            attention.append(u"• %s: %s" % (res["sheet"].split(u"  ")[0], note))

msg = (u"Made %d sheet%s with %d views.\nDetails are in the pyRevit output window. Ctrl+Z undoes it all."
       % (len(results), u"" if len(results) == 1 else u"s", sum(len(r["views_created"]) for r in results)))
if attention:
    msg += u"\n\nPlease check:\n" + u"\n".join(attention[:8])
    if len(attention) > 8:
        msg += u"\n… and %d more in the output window." % (len(attention) - 8)
forms.alert(msg, title=TITLE)
