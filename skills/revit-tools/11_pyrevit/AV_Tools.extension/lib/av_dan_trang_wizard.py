# -*- coding: utf-8 -*-
"""
Dàn trang hoàn thiện - step-by-step window (v1.13)
=================================================
One sheet at a time, in five steps (Back / Next keep everything entered):
  1. Presentation: one level, or several levels on one sheet (or open the table window for batches)
  2. Callout and views: the callout, the finishing views to make, and (several levels) the levels
     with the callout each one uses: its own existing callout, or a new copy on one of its plans
  3. Sections / elevations (optional): the drawing window (av_dan_trang_draw)
  4. Sheet and layout: number, name, title block, scale, viewport type, crop border, sheet
     parameters, side column; the layout preview (av_dan_trang_preview)
  5. Check and create: a summary; Create closes the window with .job ready for core.run

Every step checks its own input before Next. Every event handler is wrapped (`safe`): an
error in a WPF handler of a window Revit is showing takes the whole of Revit down.

READ-ONLY: nothing in the model changes here; core.run makes the views and the sheet.
After ShowDialog: .choice = "create" (with .job and .remember) | "classic" | None (cancelled).
IronPython 2.7 (pyRevit button), WPF built in code.
"""
import re

from pyrevit.api import DB
from System.Windows import (Window, Thickness, WindowStartupLocation, ResizeMode, HorizontalAlignment,
                            VerticalAlignment, TextWrapping, FontWeights, SystemParameters, GridLength)
from System.Windows.Controls import (TextBlock, StackPanel, Orientation, Button, ComboBox, TextBox, CheckBox,
                                     RadioButton, ScrollViewer, ScrollBarVisibility, DockPanel, Dock, GroupBox,
                                     Grid, ColumnDefinition)
from System.Windows.Media import Brushes

import av_dan_trang as core
from av_dan_trang_text import T

P_GD, P_TM, P_STT = core.SHEET_PARAMS
N_STEPS = 5
STEP_KEYS = ["wz_s1", "wz_s2", "wz_s3", "wz_s4", "wz_s5"]
MAX_VIEW_ROWS = 6           # finishing view rows shown in step 2
LAST_ERROR = []             # tracebacks caught by `safe` (tests read them)


def safe(fn):
    """Wrap a WPF event handler: keep the traceback, show the error in the status line, never
    let it reach WPF (that closes Revit)."""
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


def natural_key(s):
    out = []
    for part in re.split(r"(\d+)", s or u""):
        if part.isdigit():
            out.append((0, int(part), u""))
        elif part:
            out.append((1, 0, part.lower()))
    return out


def text_of(ctl):
    return (ctl.Text or u"").strip()


def label(text, bold=False, gray=False, wrap=False, width=None):
    t = TextBlock()
    t.Text = text
    t.VerticalAlignment = VerticalAlignment.Center
    if bold:
        t.FontWeight = FontWeights.SemiBold
    if gray:
        t.Foreground = Brushes.Gray
    if wrap:
        t.TextWrapping = TextWrapping.Wrap
    if width:
        t.Width = width
    return t


def hrow(*ctls):
    p = StackPanel()
    p.Orientation = Orientation.Horizontal
    p.Margin = Thickness(0, 3, 0, 3)
    for c in ctls:
        if c is not None:
            if c.Margin == Thickness(0):
                c.Margin = Thickness(0, 0, 8, 0)
            p.Children.Add(c)
    return p


def combo(items, width, editable=False):
    cb = ComboBox()
    cb.Width = width
    cb.IsEditable = editable
    cb.ItemsSource = list(items)
    if len(cb.ItemsSource):
        cb.SelectedIndex = 0
    return cb


def textbox(text, width):
    tb = TextBox()
    tb.Text = text or u""
    tb.Width = width
    return tb


def button(text, handler, width=None):
    b = Button()
    b.Content = text
    b.Padding = Thickness(10, 2, 10, 2)
    if width:
        b.Width = width
    b.Click += handler
    return b


class _Row(object):
    """What the layout preview needs to know about 'the sheet' (it was written for the table rows)."""

    def __init__(self, wz):
        self.wz = wz
        self.copy_from = None
        self.level = None

    def is_level_row(self):
        return False

    def callout(self):
        return self.wz.base_callout()

    def host(self):
        return None

    def extra_views(self):
        return self.wz.extra_views()


class _VRow(object):
    def __init__(self, suffix, template):
        self._s, self._t = suffix, template

    def suffix(self):
        return self._s

    def template(self):
        return self._t

    def kind(self):
        return "plan"


class WizardWindow(Window):

    def __init__(self, doc, uidoc, remembered):
        self.doc, self.uidoc, self.remembered = doc, uidoc, remembered
        self.choice = None
        self.job = None
        self.remember = {}
        self.step = 1
        self.left_step1 = False
        self.ready = False
        self.lang = remembered("lang", "en")
        if self.lang not in ("en", "vi"):
            self.lang = "en"
        self.load_model()
        self.extra = None                   # drawing window result
        self.extra_settings = remembered("extra_settings", None) or {}
        self.plan_cache = {}
        self.layout = None                  # preview result (None = automatic)
        self.layout_sig = None              # what the layout was arranged for
        self.level_rows = []                # step 2 (several levels): [dict]
        self.levels_for = None              # callout id the level list was built for
        self.rows = [_Row(self)]            # for the layout preview

        self.Title = T(self.lang, "wz_title")
        self.ResizeMode = ResizeMode.CanResize
        self.WindowStartupLocation = WindowStartupLocation.CenterScreen
        wa = SystemParameters.WorkArea
        self.Width = min(900.0, wa.Width - 40)
        self.Height = min(720.0, wa.Height - 40)
        self.build()
        self.ready = True
        self.show_step()

    # ------------------------------------------------------------------ model data (read once)
    def load_model(self):
        doc, rem = self.doc, self.remembered
        guess = core.callout_from_context(doc, self.uidoc)
        try:
            last_id = int(rem("last_callout", 0))
        except Exception:
            last_id = 0
        active = doc.ActiveView

        def rank(v):
            if guess is not None and v.Id == guess.Id:
                return 0
            if last_id and int(v.Id.Value) == last_id:
                return 1
            if active is not None and v.GetCalloutParentId() == active.Id:
                return 2
            return 3

        self.callouts = [v for v in core.list_callouts(doc)
                         if v.ViewType in (DB.ViewType.FloorPlan, DB.ViewType.CeilingPlan)]
        self.callouts.sort(key=lambda v: (rank(v), natural_key(v.Name)))
        self.parent_names = {}
        for v in self.callouts:
            p = doc.GetElement(v.GetCalloutParentId())
            self.parent_names[v.Id.Value] = p.Name if p is not None else u"?"
        self.plan_t, self.ceil_t = [], []
        for t in DB.FilteredElementCollector(doc).OfClass(DB.View):
            if t.IsTemplate:
                if t.ViewType == DB.ViewType.FloorPlan:
                    self.plan_t.append(t.Name)
                elif t.ViewType == DB.ViewType.CeilingPlan:
                    self.ceil_t.append(t.Name)
        self.plan_t.sort()
        self.ceil_t.sort()
        self.levels = [lv for lv in core.levels_by_height(doc)]
        self.plans_by_level = {}
        for lv in self.levels:
            self.plans_by_level[lv.Id.Value] = core.floor_plans_on_level(doc, lv)
        self.titleblocks = core.list_titleblocks(doc)
        self.vp_types = core.list_viewport_types(doc)
        self.patterns = core.list_line_patterns(doc)
        self.legends = core.list_legends(doc)
        self.schedules = core.list_schedules(doc)
        self.param_vals = {}
        for p in (P_GD, P_TM):
            try:
                self.param_vals[p] = core.sheet_param_values(doc, p)
            except Exception:
                self.param_vals[p] = []
        self.existing_numbers = set(s.SheetNumber for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet))
        saved = rem("view_rows", None) or [list(r) for r in core.PRESET]
        ticks = rem("wz_ticks", None)
        self.saved_rows = []
        for i, r in enumerate(saved[:MAX_VIEW_ROWS]):
            r = list(r) + [u"", u"", u"", u""]
            on = bool(ticks[i]) if (ticks and i < len(ticks)) else True
            self.saved_rows.append((on, r[0] or u"", r[1] or u"", r[2] or "plan", r[3] or u""))
        while len(self.saved_rows) < MAX_VIEW_ROWS:
            self.saved_rows.append((False, u"", u"", "plan", u""))

    # ------------------------------------------------------------------ frame
    def build(self):
        L = self.lang
        root = DockPanel()
        root.Margin = Thickness(14)

        top = DockPanel()
        top.Margin = Thickness(0, 0, 0, 8)
        DockPanel.SetDock(top, Dock.Top)
        lang_p = hrow(label(T(L, "lang_label")))
        self.cb_lang = combo([u"English", u"Tiếng Việt"], 110)
        self.cb_lang.SelectedIndex = 1 if L == "vi" else 0
        self.cb_lang.SelectionChanged += self.lang_changed
        lang_p.Children.Add(self.cb_lang)
        DockPanel.SetDock(lang_p, Dock.Right)
        top.Children.Add(lang_p)
        self.lb_step = label(u"", bold=True)
        self.lb_step.FontSize = 15
        top.Children.Add(self.lb_step)
        root.Children.Add(top)

        bottom = DockPanel()
        bottom.Margin = Thickness(0, 8, 0, 0)
        DockPanel.SetDock(bottom, Dock.Bottom)
        bts = StackPanel()
        bts.Orientation = Orientation.Horizontal
        DockPanel.SetDock(bts, Dock.Right)
        self.bt_back = button(T(L, "wz_back"), self.back_click, 100)
        self.bt_next = button(T(L, "wz_next"), self.next_click, 100)
        self.bt_create = button(T(L, "wz_create"), self.create_click, 120)
        self.bt_cancel = button(T(L, "wz_cancel"), self.cancel_click, 90)
        for b in (self.bt_back, self.bt_next, self.bt_create, self.bt_cancel):
            b.Margin = Thickness(8, 0, 0, 0)
            bts.Children.Add(b)
        bottom.Children.Add(bts)
        self.lb_status = label(u"", wrap=True)
        bottom.Children.Add(self.lb_status)
        root.Children.Add(bottom)

        self.sv = ScrollViewer()
        self.sv.VerticalScrollBarVisibility = ScrollBarVisibility.Auto
        root.Children.Add(self.sv)
        self.Content = root

        self.panels = [self.build_step1(), self.build_step2(), self.build_step3(), self.build_step4(),
                       self.build_step5()]

    def status(self, text, bad=False):
        self.lb_status.Text = text or u""
        self.lb_status.Foreground = Brushes.Firebrick if bad else Brushes.Gray

    def show_step(self):
        L = self.lang
        self.lb_step.Text = T(L, "wz_step", self.step, N_STEPS, T(L, STEP_KEYS[self.step - 1]))
        self.sv.Content = self.panels[self.step - 1]
        self.sv.ScrollToTop()
        self.bt_back.IsEnabled = self.step > 1
        self.bt_next.IsEnabled = self.step < N_STEPS
        self.bt_create.IsEnabled = self.step == N_STEPS
        self.cb_lang.IsEnabled = self.step == 1 and not self.left_step1
        if self.step == 1 and self.left_step1:
            self.status(T(L, "wz_lang_locked"))
        else:
            self.status(u"")
        if self.step == 2:
            self.show_mode_parts()
        if self.step == 3:
            self.show_extra()
        if self.step == 4:
            self.show_layout_state()
        if self.step == 5:
            self.fill_summary()

    # ------------------------------------------------------------------ step 1
    def build_step1(self):
        L = self.lang
        p = StackPanel()
        self.rb_one = RadioButton()
        self.rb_one.Content = label(T(L, "wz_one"), bold=True)
        self.rb_multi = RadioButton()
        self.rb_multi.Content = label(T(L, "wz_multi"), bold=True)
        mode = self.remembered("wz_mode", "one")
        (self.rb_multi if mode == "multi" else self.rb_one).IsChecked = True
        for rb, dkey in ((self.rb_one, "wz_one_d"), (self.rb_multi, "wz_multi_d")):
            rb.Margin = Thickness(0, 8, 0, 0)
            p.Children.Add(rb)
            d = label(T(L, dkey), gray=True, wrap=True)
            d.Margin = Thickness(22, 2, 0, 6)
            p.Children.Add(d)
        b = button(T(L, "wz_classic"), self.classic_click)
        b.HorizontalAlignment = HorizontalAlignment.Left
        b.Margin = Thickness(0, 24, 0, 2)
        p.Children.Add(b)
        d = label(T(L, "wz_classic_d"), gray=True, wrap=True)
        p.Children.Add(d)
        return p

    def multi(self):
        return bool(self.rb_multi.IsChecked)

    # ------------------------------------------------------------------ step 2
    def build_step2(self):
        L = self.lang
        p = StackPanel()
        self.tb_filter = textbox(u"", 220)
        self.tb_filter.TextChanged += self.filter_changed
        p.Children.Add(hrow(label(T(L, "wz_filter"), width=70), self.tb_filter))
        self.cb_callout = combo([], 640)
        self.cb_callout.SelectionChanged += self.callout_changed
        p.Children.Add(hrow(label(T(L, "wz_callout"), width=70), self.cb_callout))
        self.shown_callouts = []
        self.fill_callouts()

        p.Children.Add(self.group_title(T(L, "wz_views")))
        g = Grid()
        for w in (30, 200, 130, 330):
            cd = ColumnDefinition()
            cd.Width = GridLength(w)
            g.ColumnDefinitions.Add(cd)
        self.vrow_ui = []
        for i, (on, sfx, tpl, kind, vtype) in enumerate(self.saved_rows):
            ck = CheckBox()
            ck.IsChecked = on
            ck.VerticalAlignment = VerticalAlignment.Center
            tb = textbox(sfx, 185)
            cb_kind = combo([T(L, "type_plan"), T(L, "type_ceiling")], 120)
            cb_kind.SelectedIndex = 1 if kind == "ceiling" else 0
            cb_tpl = combo([], 320)
            ui = {"ck": ck, "sfx": tb, "kind": cb_kind, "tpl": cb_tpl, "vtype": vtype}
            self.fill_tpl(ui, tpl)
            cb_kind.SelectionChanged += self.make_kind_handler(ui)
            from System.Windows.Controls import RowDefinition
            g.RowDefinitions.Add(RowDefinition())
            for col, c in enumerate((ck, tb, cb_kind, cb_tpl)):
                c.Margin = Thickness(0, 2, 0, 2)
                Grid.SetRow(c, i)
                Grid.SetColumn(c, col)
                g.Children.Add(c)
            self.vrow_ui.append(ui)
        p.Children.Add(g)

        self.levels_box = StackPanel()
        self.levels_box.Children.Add(self.group_title(T(L, "wz_levels")))
        self.levels_list = StackPanel()
        self.levels_box.Children.Add(self.levels_list)
        p.Children.Add(self.levels_box)
        return p

    def group_title(self, text):
        t = label(text, bold=True)
        t.Margin = Thickness(0, 14, 0, 4)
        return t

    def make_kind_handler(self, ui):
        def h(sender, args):
            self.kind_changed(ui)
        return h

    @safe
    def kind_changed(self, ui):
        self.fill_tpl(ui, None)

    def fill_tpl(self, ui, keep):
        kind = "ceiling" if ui["kind"].SelectedIndex == 1 else "plan"
        names = self.ceil_t if kind == "ceiling" else self.plan_t
        ui["tpl_names"] = names
        ui["tpl"].ItemsSource = [T(self.lang, "none_tpl")] + names
        ui["tpl"].SelectedIndex = 1 + names.index(keep) if (keep and keep in names) else 0

    def fill_callouts(self):
        f = text_of(self.tb_filter).lower()
        keep = self.base_callout_raw()
        self.shown_callouts = [v for v in self.callouts if not f or f in v.Name.lower()
                               or f in self.parent_names[v.Id.Value].lower()]
        self.cb_callout.ItemsSource = [T(self.lang, "callout_on", v.Name, self.parent_names[v.Id.Value])
                                       for v in self.shown_callouts]
        idx = 0
        if keep is not None:
            for i, v in enumerate(self.shown_callouts):
                if v.Id == keep.Id:
                    idx = i
        self.cb_callout.SelectedIndex = idx if self.shown_callouts else -1

    def base_callout_raw(self):
        """The callout picked in step 2 (None if none)."""
        try:
            i = self.cb_callout.SelectedIndex
            return self.shown_callouts[i] if 0 <= i < len(self.shown_callouts) else None
        except Exception:
            return None

    def base_callout(self):
        """The callout the sheet starts from: in 'several levels' the lowest ticked level's own callout
        if it has one, else the picked callout (a new copy has the same crop)."""
        co = self.base_callout_raw()
        if co is None or not self.multi():
            return co
        for lr in self.ticked_levels():
            i = lr["cb"].SelectedIndex
            src = lr["choices"][i] if 0 <= i < len(lr["choices"]) else None
            if src is not None and src[0] in ("own", "existing"):
                return src[1]
            break
        return co

    @safe
    def filter_changed(self, sender, args):
        self.fill_callouts()

    @safe
    def callout_changed(self, sender, args):
        if self.ready and self.step == 2:
            self.show_mode_parts()

    def show_mode_parts(self):
        from System.Windows import Visibility
        self.levels_box.Visibility = Visibility.Visible if self.multi() else Visibility.Collapsed
        if self.multi():
            co = self.base_callout_raw()
            if co is not None and self.levels_for != co.Id.Value:
                self.build_levels(co)
        if not self.shown_callouts:
            self.status(T(self.lang, "wz_callout_none"), True)

    def build_levels(self, co):
        """One line per level: tick + the callout that level uses."""
        L, doc = self.lang, self.doc
        self.levels_list.Children.Clear()
        self.level_rows = []
        self.levels_for = co.Id.Value
        own = co.GenLevel.Id.Value if co.GenLevel is not None else None
        by_level = {}
        for v in self.callouts:
            if v.ViewType == co.ViewType and v.GenLevel is not None and v.Id != co.Id:
                by_level.setdefault(v.GenLevel.Id.Value, []).append(v)
        for lv in self.levels:
            ck = CheckBox()
            ck.Content = lv.Name
            ck.Width = 190
            ck.VerticalAlignment = VerticalAlignment.Center
            choices = []        # ("own" | "existing", callout) or ("copy", host plan)
            if lv.Id.Value == own:
                choices.append(("own", co))
                ck.IsChecked = True
                ck.IsEnabled = False
            else:
                want = core.callout_name_for_level(co, lv)
                ex = sorted(by_level.get(lv.Id.Value, []), key=lambda v: (v.Name != want, natural_key(v.Name)))
                for v in ex:
                    choices.append(("existing", v))
                plans = self.plans_by_level.get(lv.Id.Value) or []
                # location plans made by this tool ('… - VỊ TRÍ') are not good hosts: offer them last
                loc_end = u" - %s" % core.DEFAULTS["location_suffix"]
                plans = ([pl for pl in plans if not pl.Name.endswith(loc_end)] +
                         [pl for pl in plans if pl.Name.endswith(loc_end)])
                usable = [pl for pl in plans if not pl.Name.endswith(loc_end)] or plans
                best = core.default_host_plan(doc, co, usable) if usable else None
                ordered = ([best] if best is not None else []) + [pl for pl in plans if best is None or pl.Id != best.Id]
                for pl in ordered:
                    choices.append(("copy", pl))
            labels = []
            for kind, el in choices:
                if kind == "own":
                    labels.append(T(L, "wz_own"))
                elif kind == "existing":
                    labels.append(T(L, "wz_existing", el.Name))
                else:
                    labels.append(T(L, "wz_newcopy", el.Name))
            cb = combo(labels or [T(L, "wz_no_plan")], 560)
            if not choices:
                cb.IsEnabled = False
                ck.Foreground = Brushes.Gray
            else:
                # an existing callout named like this callout on that level wins, else a new copy
                pick = 0
                for i, (kind, el) in enumerate(choices):
                    if kind == "existing" and el.Name == core.callout_name_for_level(co, lv):
                        pick = i
                        break
                else:
                    for i, (kind, el) in enumerate(choices):
                        if kind == "copy":
                            pick = i
                            break
                cb.SelectedIndex = pick
            self.levels_list.Children.Add(hrow(ck, cb))
            self.level_rows.append({"level": lv, "ck": ck, "cb": cb, "choices": choices})

    def ticked_levels(self):
        return [lr for lr in self.level_rows if lr["ck"].IsChecked]

    def recipe(self):
        """Ticked view rows: [[suffix, template, kind, view type]]."""
        out = []
        for ui in self.vrow_ui:
            if not ui["ck"].IsChecked:
                continue
            kind = "ceiling" if ui["kind"].SelectedIndex == 1 else "plan"
            i = ui["tpl"].SelectedIndex
            tpl = ui["tpl_names"][i - 1] if i >= 1 else u""
            out.append([text_of(ui["sfx"]), tpl, kind, ui["vtype"]])
        return out

    def check_step2(self):
        L = self.lang
        if self.base_callout_raw() is None:
            return T(L, "wz_v_callout")
        rec = self.recipe()
        names = [r[0] for r in rec]
        if not rec or u"" in names or len(set(names)) != len(names):
            return T(L, "wz_v_views")
        if self.multi():
            co = self.base_callout_raw()
            if self.levels_for != co.Id.Value:
                self.build_levels(co)
            t = self.ticked_levels()
            if len(t) < 2:
                return T(L, "wz_v_levels")
            for lr in t:
                if not lr["choices"] or lr["cb"].SelectedIndex < 0:
                    return T(L, "wz_v_level_src", lr["level"].Name)
        return None

    def levels_job(self):
        """core.run 'levels' (low to high) and the number of new callouts."""
        out, n_new = [], 0
        co = self.base_callout_raw()
        for lr in self.ticked_levels():
            i = lr["cb"].SelectedIndex
            if not (0 <= i < len(lr["choices"])):
                continue                    # no plan on that level (step 2 refuses it before Next)
            kind, el = lr["choices"][i]
            if kind == "copy":
                out.append({"copy_from_id": int(co.Id.Value), "host_plan_id": int(el.Id.Value)})
                n_new += 1
            else:
                out.append({"callout_id": int(el.Id.Value)})
        return out, n_new

    # ------------------------------------------------------------------ step 3
    def build_step3(self):
        L = self.lang
        p = StackPanel()
        self.ck_extra = CheckBox()
        self.ck_extra.Content = label(T(L, "wz_extra_on"), bold=True)
        self.ck_extra.Checked += self.extra_ticked
        self.ck_extra.Unchecked += self.extra_ticked
        p.Children.Add(self.ck_extra)
        self.bt_draw = button(T(L, "wz_draw"), self.draw_click, 120)
        self.bt_draw.HorizontalAlignment = HorizontalAlignment.Left
        self.bt_draw.Margin = Thickness(22, 8, 0, 4)
        p.Children.Add(self.bt_draw)
        self.lb_extra = label(u"", wrap=True)
        self.lb_extra.Margin = Thickness(22, 4, 0, 4)
        p.Children.Add(self.lb_extra)
        self.lb_extra_hint = label(u"", gray=True, wrap=True)
        self.lb_extra_hint.Margin = Thickness(22, 4, 0, 4)
        p.Children.Add(self.lb_extra_hint)
        return p

    def extra_views(self):
        if self.ck_extra.IsChecked and self.extra and self.extra.get("items"):
            return self.extra
        return None

    def extra_count(self):
        ev = self.extra_views()
        n = 0
        for it in (ev or {}).get("items") or []:
            n += len(it.get("dirs") or []) if it.get("kind") == "elevation" else 1
        return n

    def show_extra(self):
        L = self.lang
        on = bool(self.ck_extra.IsChecked)
        self.bt_draw.IsEnabled = on
        items = (self.extra or {}).get("items") or []
        if not items:
            self.lb_extra.Text = T(L, "wz_extra_none")
        else:
            ns = len([i for i in items if i.get("kind") == "section"])
            ne = 0
            for i in items:
                if i.get("kind") == "elevation":
                    ne += len(i.get("dirs") or [])
            self.lb_extra.Text = T(L, "dw_counts", ns, ne)
        self.lb_extra.Foreground = Brushes.Black if on else Brushes.Gray
        self.lb_extra_hint.Text = T(L, "wz_extra_multi") if self.multi() else T(L, "wz_skip")

    @safe
    def extra_ticked(self, sender, args):
        self.show_extra()

    @safe
    def draw_click(self, sender, args):
        from av_dan_trang_draw import DrawWindow, read_plan
        src = self.base_callout()
        if src is None:
            self.status(T(self.lang, "wz_v_callout"), True)
            return
        key = int(src.Id.Value)
        if key not in self.plan_cache:
            self.plan_cache[key] = read_plan(self.doc, src)
        dw = DrawWindow(self.doc, src, self.lang, self.extra, self.extra_settings, self.plan_cache[key])
        try:
            dw.Owner = self
        except Exception:
            pass
        dw.ShowDialog()
        if dw.result is not None:
            self.extra = dw.result
            self.extra_settings = dw.settings
        self.show_extra()

    def check_step3(self):
        if self.ck_extra.IsChecked and not ((self.extra or {}).get("items")):
            return T(self.lang, "wz_v_extra")
        return None

    # ------------------------------------------------------------------ step 4
    def build_step4(self):
        L, rem = self.lang, self.remembered
        p = StackPanel()
        W = 150
        self.tb_number = textbox(u"", 160)
        p.Children.Add(hrow(label(T(L, "wz_number"), width=W), self.tb_number))
        self.tb_name = textbox(u"", 520)
        p.Children.Add(hrow(label(T(L, "wz_name"), width=W), self.tb_name))
        self.cb_tb = combo([lab for lab, _ in self.titleblocks], 420)
        last_tb = rem("titleblock", u"")
        labels = [lab for lab, _ in self.titleblocks]
        if last_tb in labels:
            self.cb_tb.SelectedIndex = labels.index(last_tb)
        else:
            for i, lab in enumerate(labels):
                if core.DEFAULTS["titleblock"] in lab:
                    self.cb_tb.SelectedIndex = i
                    break
        self.cb_tb.SelectionChanged += self.tb_changed
        self.lb_area = label(u"", gray=True)
        p.Children.Add(hrow(label(T(L, "wz_tb"), width=W), self.cb_tb, self.lb_area))
        self.tb_scale = textbox(u"%s" % rem("scale", core.DEFAULTS["scale"]), 60)
        p.Children.Add(hrow(label(T(L, "scale"), width=W), self.tb_scale))
        self.cb_vp = combo([T(L, "vp_default")] + self.vp_types, 300)
        last_vp = rem("viewport_type", core.DEFAULTS["viewport_type"])
        if last_vp in self.vp_types:
            self.cb_vp.SelectedIndex = 1 + self.vp_types.index(last_vp)
        p.Children.Add(hrow(label(T(L, "vp_type"), width=W), self.cb_vp))
        self.cb_crop = combo([T(L, "no_change"), T(L, "solid")] + self.patterns, 300)
        last_pat = rem("crop_pattern", u"")
        if last_pat == core.SOLID:
            self.cb_crop.SelectedIndex = 1
        elif last_pat in self.patterns:
            self.cb_crop.SelectedIndex = 2 + self.patterns.index(last_pat)
        p.Children.Add(hrow(label(T(L, "crop_border"), width=W), self.cb_crop))
        self.cb_gd = combo(self.param_vals.get(P_GD) or [], 300, editable=True)
        self.cb_gd.Text = rem("val_gd", u"") or u""
        p.Children.Add(hrow(label(P_GD, width=W), self.cb_gd))
        self.cb_tm = combo(self.param_vals.get(P_TM) or [], 300, editable=True)
        self.cb_tm.Text = rem("val_tm", u"") or u""
        p.Children.Add(hrow(label(P_TM, width=W), self.cb_tm))
        self.tb_stt = textbox(u"", 80)
        p.Children.Add(hrow(label(P_STT, width=W), self.tb_stt))

        p.Children.Add(self.group_title(T(L, "sec3")))
        self.ck_loc = CheckBox()
        self.ck_loc.Content = T(L, "loc_on")
        self.ck_loc.IsChecked = bool(rem("loc_on", False))
        self.ck_loc.Width = W
        self.cb_loc_tpl = combo([T(L, "none_loc_tpl")] + self.plan_t, 360)
        last = rem("loc_tpl", u"")
        if last in self.plan_t:
            self.cb_loc_tpl.SelectedIndex = 1 + self.plan_t.index(last)
        p.Children.Add(hrow(self.ck_loc, label(T(L, "loc_tpl")), self.cb_loc_tpl))
        self.cb_legend = combo([T(L, "none_item")] + self.legends, 360)
        last = rem("legend", u"")
        if last in self.legends:
            self.cb_legend.SelectedIndex = 1 + self.legends.index(last)
        p.Children.Add(hrow(label(T(L, "legend"), width=W), self.cb_legend))
        self.cb_sched = combo([T(L, "none_item")] + self.schedules, 360)
        last = rem("schedule", u"")
        if last in self.schedules:
            self.cb_sched.SelectedIndex = 1 + self.schedules.index(last)
        p.Children.Add(hrow(label(T(L, "schedule"), width=W), self.cb_sched))

        b = button(T(L, "wz_preview"), self.preview_click)
        b.HorizontalAlignment = HorizontalAlignment.Left
        b.Margin = Thickness(0, 14, 0, 4)
        p.Children.Add(b)
        self.lb_layout = label(u"", gray=True, wrap=True)
        p.Children.Add(self.lb_layout)
        self.area = None
        self.tb_changed(None, None)
        return p

    def selected_titleblock(self):
        i = self.cb_tb.SelectedIndex
        return self.titleblocks[i][1] if 0 <= i < len(self.titleblocks) else None

    @safe
    def tb_changed(self, sender, args):
        tb = self.selected_titleblock()
        self.area = core.titleblock_area(self.doc, tb) if tb is not None else None
        a = self.area or core.DEFAULT_AREA
        self.lb_area.Text = T(self.lang, "area_auto" if self.area else "area_default", a[2] - a[0], a[3] - a[1])

    def scale(self):
        try:
            s = int(text_of(self.tb_scale))
            return s if s > 0 else None
        except ValueError:
            return None

    def crop_choice(self):
        i = self.cb_crop.SelectedIndex
        if i <= 0:
            return u""
        if i == 1:
            return core.SOLID
        return self.patterns[i - 2]

    def vp_choice(self):
        i = self.cb_vp.SelectedIndex
        return self.vp_types[i - 1] if i >= 1 else u""

    def side_values(self, kind):
        """For the layout preview: ([names], [bad names])."""
        cb, names = (self.cb_legend, self.legends) if kind == "legend" else (self.cb_sched, self.schedules)
        i = cb.SelectedIndex
        return ([names[i - 1]] if i >= 1 else []), []

    def view_count(self, row):
        return len(self.recipe())

    @property
    def vrows(self):
        return [_VRow(r[0], r[1]) for r in self.recipe()]

    def preview_views(self, main_scale, tpls):
        """[(layout key, label, scale)] of every view, in the order core.run makes them."""
        rec = self.recipe()
        n = len(rec)
        if self.multi():
            names = [lr["level"].Name for lr in self.ticked_levels()]
        else:
            co = self.base_callout_raw()
            names = [co.GenLevel.Name if (co is not None and co.GenLevel is not None) else u""]
        out = []
        for li, lname in enumerate(names):
            for ri, r in enumerate(rec):
                s = main_scale
                if r[1] and r[1] in tpls:
                    try:
                        s = tpls[r[1]].Scale or main_scale
                    except Exception:
                        pass
                lab = (u"%s · %s" % (lname, r[0])) if self.multi() else r[0]
                if r[2] == "ceiling":
                    lab += T(self.lang, "pv_ceiling")
                out.append((li * n + ri, lab, s))
        return out

    def signature(self):
        """What a saved layout depends on (views, levels, sections / elevations)."""
        lv = [lr["level"].Name for lr in self.ticked_levels()] if self.multi() else []
        return repr((self.multi(), self.recipe(), lv, self.extra_count(),
                     self.cb_legend.SelectedIndex, self.cb_sched.SelectedIndex, bool(self.ck_loc.IsChecked)))

    @safe
    def preview_click(self, sender, args):
        from av_dan_trang_preview import PreviewWindow
        bad = self.check_step2() or (T(self.lang, "v_scale") if self.scale() is None else None)
        if bad:
            self.status(bad, True)
            return
        pv = PreviewWindow(self, self.doc)
        try:
            pv.Owner = self
        except Exception:
            pass
        pv.ShowDialog()
        if pv.saved:
            self.layout = pv.result
            self.layout_sig = self.signature() if pv.result else None
        self.show_layout_state()

    def show_layout_state(self):
        if self.layout and self.layout_sig != self.signature():
            self.layout = None
            self.layout_sig = None
            self.status(T(self.lang, "wz_layout_reset"))
        self.lb_layout.Text = T(self.lang, "lay_saved" if self.layout else "lay_auto")

    def check_step4(self):
        L = self.lang
        num = text_of(self.tb_number)
        if not num:
            return T(L, "wz_v_number")
        if num in self.existing_numbers:
            return T(L, "wz_v_number_exists", num)
        if not text_of(self.tb_name):
            return T(L, "wz_v_name")
        if self.selected_titleblock() is None:
            return T(L, "v_tb")
        if self.scale() is None:
            return T(L, "v_scale")
        return None

    # ------------------------------------------------------------------ step 5
    def build_step5(self):
        p = StackPanel()
        self.sum_box = StackPanel()
        p.Children.Add(self.sum_box)
        return p

    def fill_summary(self):
        L = self.lang
        self.show_layout_state()
        self.sum_box.Children.Clear()
        co = self.base_callout_raw()
        rec = self.recipe()
        lines = [T(L, "wz_sum_mode", T(L, "wz_multi" if self.multi() else "wz_one")),
                 T(L, "wz_sum_callout", co.Name if co is not None else u"?")]
        n_levels = 1
        if self.multi():
            t = self.ticked_levels()
            n_levels = len(t)
            lines.append(T(L, "wz_sum_levels", u", ".join(lr["level"].Name for lr in t)))
            lines.append(T(L, "wz_sum_copies", self.levels_job()[1]))
        lines.append(T(L, "wz_sum_views", n_levels * len(rec), u", ".join(r[0] for r in rec)))
        lines.append(T(L, "wz_sum_extra", self.extra_count()))
        tb = self.cb_tb.SelectedItem or u"?"
        lines.append(T(L, "wz_sum_sheet", text_of(self.tb_number), text_of(self.tb_name), tb, text_of(self.tb_scale)))
        side = []
        if self.ck_loc.IsChecked:
            side.append(T(L, "loc_on"))
        side += self.side_values("legend")[0] + self.side_values("sched")[0]
        lines.append(T(L, "wz_sum_side", u", ".join(side) if side else T(L, "none_item")))
        lines.append(T(L, "lay_saved" if self.layout else "lay_auto"))
        for s in lines:
            t = label(s, wrap=True)
            t.Margin = Thickness(0, 3, 0, 3)
            self.sum_box.Children.Add(t)
        # fit check: the layout preview's measuring, without showing it (sizes are approximate:
        # grid bubbles and tags are only known when Revit draws the views)
        t = label(u"", wrap=True)
        t.Margin = Thickness(0, 8, 0, 3)
        try:
            from av_dan_trang_preview import PreviewWindow
            pv = PreviewWindow(self, self.doc)
            pv.check()
            fits = pv.lb_status.Foreground != Brushes.Firebrick
            t.Text = T(L, "wz_sum_fit", pv.lb_status.Text)
            t.Foreground = Brushes.SeaGreen if fits else Brushes.Firebrick
            if not fits:
                t.Text += u"  " + T(L, "wz_sum_fit_fix")
        except Exception as e:
            t.Text = T(L, "wz_sum_fit", u"?  (%s)" % e)
            t.Foreground = Brushes.DarkOrange
        self.sum_box.Children.Add(t)
        t = label(T(L, "wz_sum_undo"), gray=True, wrap=True)
        t.Margin = Thickness(0, 12, 0, 0)
        self.sum_box.Children.Add(t)

    # ------------------------------------------------------------------ navigation
    def check(self, step):
        return {2: self.check_step2, 3: self.check_step3, 4: self.check_step4}.get(step, lambda: None)()

    @safe
    def next_click(self, sender, args):
        bad = self.check(self.step)
        if bad:
            self.status(bad, True)
            return
        if self.step == 1:
            self.left_step1 = True
        if self.step == 2 and not text_of(self.tb_name):
            co = self.base_callout_raw()
            self.tb_name.Text = co.Name if co is not None else u""
        self.step = min(N_STEPS, self.step + 1)
        self.show_step()

    @safe
    def back_click(self, sender, args):
        self.step = max(1, self.step - 1)
        self.show_step()

    @safe
    def classic_click(self, sender, args):
        self.choice = "classic"
        self.Close()

    @safe
    def cancel_click(self, sender, args):
        self.choice = None
        self.Close()

    @safe
    def lang_changed(self, sender, args):
        if not self.ready or self.left_step1:
            return
        self.lang = "vi" if self.cb_lang.SelectedIndex == 1 else "en"
        multi = self.multi()
        self.ready = False
        self.Title = T(self.lang, "wz_title")
        self.build()
        (self.rb_multi if multi else self.rb_one).IsChecked = True
        self.ready = True
        self.show_step()

    @safe
    def create_click(self, sender, args):
        for st in (2, 3, 4):
            bad = self.check(st)
            if bad:
                self.step = st
                self.show_step()
                self.status(bad, True)
                return
        self.show_layout_state()
        self.job = self.build_job()
        self.choice = "create"
        self.Close()

    def build_job(self):
        L = self.lang
        tb = self.selected_titleblock()
        legends = self.side_values("legend")[0]
        scheds = self.side_values("sched")[0]
        loc_i = self.cb_loc_tpl.SelectedIndex
        loc_tpl = self.plan_t[loc_i - 1] if loc_i >= 1 else u""
        params = {P_GD: text_of(self.cb_gd), P_TM: text_of(self.cb_tm), P_STT: text_of(self.tb_stt)}
        rec = self.recipe()
        job = {"lang": L, "count": 0, "recipe": rec, "scale": self.scale(),
               "sheet_number": text_of(self.tb_number), "sheet_name": text_of(self.tb_name),
               "sheet_params": params, "crop_pattern": self.crop_choice(),
               "titleblock_id": int(tb.Id.Value), "area_mm": self.area, "viewport_type": self.vp_choice(),
               "location": bool(self.ck_loc.IsChecked), "location_template": loc_tpl,
               "legends": legends, "schedules": scheds, "layout": self.layout}
        co = self.base_callout_raw()
        n_new = 0
        if self.multi():
            job["levels"], n_new = self.levels_job()
        else:
            job["callout_id"] = int(co.Id.Value)
        ev = self.extra_views()
        if ev:
            job["extra_views"] = ev
        # for the size check and the closing message
        self.n_views = len(rec) * (len(job.get("levels") or [1])) + (1 if job["location"] else 0) + self.extra_count()
        self.n_new = n_new
        # remembered for next time (the table window reads the same keys)
        rows = []
        ticks = []
        for ui in self.vrow_ui:
            s = text_of(ui["sfx"])
            if not s:
                continue
            kind = "ceiling" if ui["kind"].SelectedIndex == 1 else "plan"
            i = ui["tpl"].SelectedIndex
            rows.append([s, ui["tpl_names"][i - 1] if i >= 1 else u"", kind, ui["vtype"]])
            ticks.append(bool(ui["ck"].IsChecked))
        self.remember = {"lang": L, "wz_mode": "multi" if self.multi() else "one", "scale": self.scale(),
                         "last_callout": int(co.Id.Value), "titleblock": self.cb_tb.SelectedItem or u"",
                         "crop_pattern": self.crop_choice(), "viewport_type": self.vp_choice(),
                         "loc_on": bool(self.ck_loc.IsChecked), "loc_tpl": loc_tpl,
                         "legend": legends[0] if legends else u"", "schedule": scheds[0] if scheds else u"",
                         "val_gd": params[P_GD], "val_tm": params[P_TM],
                         "view_rows": rows, "wz_ticks": ticks, "extra_settings": self.extra_settings}
        return job
