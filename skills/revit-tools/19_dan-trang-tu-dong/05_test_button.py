# -*- coding: utf-8 -*-
"""
Dan trang tu dong - 05 button harness + random actions  (READ-ONLY, IronPython agent run_query)
==============================================================================================
Drives the Dan trang tu dong window (lib/av_dan_trang_tu_dong_wizard.py) from code, never shown, as
references/03_tool-ui-direction.md D1 asks: a fixed scenario first (inputs "callout" name, levels, preset),
then `n` random actions. Every call is written (flushed) to `log` so a crash shows the last one. Asserts the
active view never changes. Scans / jobs are memoised so thousands of actions stay fast.
inputs: callout (name), from, to, n (default 2000), seed (1), log (path), scan (True = real scans in the
scenario), plan_out (path: the scenario's plan as JSON for the dry run of run_chain).
"""
import sys
import io
import json
import random
import traceback

LIB = r"E:\AI\.claude\skills\revit-tools\11_pyrevit\AV_Tools.extension\lib"
if LIB not in sys.path:
    sys.path.insert(0, LIB)
import clr
clr.AddReference("PresentationFramework")
clr.AddReference("PresentationCore")
clr.AddReference("WindowsBase")

for _m in ["av_dan_trang_tu_dong_wizard", "av_dan_trang_tu_dong"]:
    if _m in sys.modules:
        del sys.modules[_m]
import av_dan_trang_tu_dong as DT
import av_dan_trang_tu_dong_wizard as W

cfg = dict(inputs or {})                       # noqa: F821
LOG_PATH = cfg.get("log") or r"C:\Temp\dtd_harness.log"
from System.IO import File
from System.Text import Encoding
File.WriteAllText(LOG_PATH, u"", Encoding.UTF8)


def log(msg):
    File.AppendAllText(LOG_PATH, u"%s\n" % msg, Encoding.UTF8)    # on disk at once (a crash keeps it)


active0 = doc.ActiveView.Id                     # noqa: F821
mem = {"jobs": {}, "scan": {}}


def jobber(c):
    key = json.dumps(c, sort_keys=True, ensure_ascii=False)
    if key not in mem["jobs"]:
        mem["jobs"][key] = DT.build_jobs(doc, c)   # noqa: F821
    return mem["jobs"][key]


def scanner(view):
    k = DT.iv(view.Id)
    if k not in mem["scan"]:
        mem["scan"][k] = DT.scan_view(doc, view, "en")   # noqa: F821
    return mem["scan"][k]


store = {}


def remembered(k, d):
    return store.get(k, d)


res = {"checks": [], "errors": [], "actions": 0, "caught": 0}
setup = DT.read_setup(doc, "")                  # noqa: F821
setup = (setup[0], setup[1]["kind_of"])
log("setup read")
w = W.AutoWindow(doc, uidoc, remembered, setup=setup, scanner=scanner, jobber=jobber)  # noqa: F821
log("window built")


def check(name, ok, extra=u""):
    res["checks"].append([name, bool(ok), u"%s" % extra])


# ---- fixed scenario
try:
    w.kind = "lift"
    w._pick_default_callout()
    want = cfg.get("callout") or u""
    for c in w._callouts():
        if c["name"] == want:
            w.callout_id = c["id"]
    w._levels_for_callout()
    if cfg.get("from"):
        w.lv_from = cfg["from"]
    if cfg.get("to"):
        w.lv_to = cfg["to"]
    for name in (cfg.get("views") or []):          # scenario: the views the agent run used
        w.view_on[name] = True
    for name in list(w.view_on.keys()):
        if cfg.get("views") and name not in cfg["views"]:
            w.view_on[name] = False
    w._refresh()
    check("callout", w.callout_id, w._callout()["name"] if w._callout() else u"-")
    w.goto(2)
    check("step2", w.step == 2, w.status.Text)
    check("check rows", True, u"; ".join([u"%s %s %s" % r for r in w._check()]))
    if w.offer and w.offer.get("sheets") and [r for r in w._check() if r[0] == "bad"]:
        w.on_offer(None, None)
        check("offer used", w.offer_used, w.offer.get("titleblock"))
    if cfg.get("keyplan"):
        w.kp_mode = cfg["keyplan"]
    if cfg.get("iso") is not None:
        w.iso = bool(cfg["iso"])
    for k in ("first_number", "code", "gd", "tm", "per_sheet"):
        if cfg.get(k):
            setattr(w, k, cfg[k])
    w.jobs_res = None
    w._refresh()
    check("check rows after", not [r for r in w._check() if r[0] == "bad"],
          u"; ".join([u"%s %s %s" % r for r in w._check()]))
    jr = w._jobs()
    check("jobs", jr and jr.get("jobs"), json.dumps(jr.get("sheets") if jr else None, ensure_ascii=False))
    w.goto(3)
    check("step3", w.step == 3, w.status.Text)
    if cfg.get("scan", True):
        w.on_scan(None, None)
        n = 0
        for v in w.scans.values():
            n += len(v.get("rows") or [])
        check("scan rows", n, n)
    w.goto(4)
    check("step4", w.step == 4, w.status.Text)
    plan = w._make_plan()
    check("plan", plan.get("callout_id"), u"%d jobs, est %.0f s" % (len(plan["jobs"]), DT.estimate_s(plan)[0]))
    if cfg.get("plan_out"):
        with io.open(cfg["plan_out"], "w", encoding="utf-8") as f:
            p2 = dict(plan)
            p2.pop("jobs", None)
            f.write(json.dumps(p2, ensure_ascii=False, indent=1))
except Exception:
    res["errors"].append(traceback.format_exc())
log("scenario done")
if cfg.get("plan_out"):
    with io.open(cfg["plan_out"] + u".checks.json", "w", encoding="utf-8") as f:
        f.write(u"%s" % json.dumps(res, ensure_ascii=False, indent=1))

# ---- random actions
rnd = random.Random(int(cfg.get("seed") or 1))


def pick_combo(name):
    cb = getattr(w, name, None)
    if cb is None or cb.Items.Count == 0:
        return
    n = cb.Items.Count
    if name == "cb_callout" and n > 4:        # each new callout builds its jobs: a few + "new callout"
        cb.SelectedIndex = rnd.choice([0, 1, n - 2, n - 1])
        return
    cb.SelectedIndex = rnd.randrange(n)


def click_chip_in(panel):
    """Click a random chip / checkbox found in the body (walks the visual tree of StackPanels)."""
    from System.Windows.Controls import Border, Panel, CheckBox, TextBox
    found = []

    def walk(el):
        if isinstance(el, Border) and el.Cursor is not None:
            found.append(el)
        if isinstance(el, (CheckBox, TextBox)):
            found.append(el)
        if isinstance(el, Panel):
            for c in el.Children:
                walk(c)
        elif isinstance(el, Border) and el.Child is not None:
            walk(el.Child)
    walk(panel)
    if not found:
        return
    el = rnd.choice(found)
    from System.Windows.Controls import CheckBox as CB, TextBox as TB
    from System.Windows.Input import MouseButtonEventArgs, Mouse, MouseButton
    from System.Windows import UIElement
    if isinstance(el, CB):
        el.IsChecked = not el.IsChecked
        from System.Windows import RoutedEventArgs
        from System.Windows.Controls.Primitives import ButtonBase
        el.RaiseEvent(RoutedEventArgs(ButtonBase.ClickEvent))
    elif isinstance(el, TB):
        el.Text = rnd.choice([u"2500", u"", u"abc", u"A-04.01", u"3000,5"])
    else:
        args = MouseButtonEventArgs(Mouse.PrimaryDevice, 0, MouseButton.Left)
        args.RoutedEvent = UIElement.MouseLeftButtonUpEvent
        el.RaiseEvent(args)


ACTIONS = [
    ("next", lambda: w.on_next(None, None)),
    ("back", lambda: w.on_back(None, None)),
    ("goto", lambda: w.goto(rnd.randint(1, 4))),
    ("callout", lambda: pick_combo("cb_callout")),
    ("from", lambda: pick_combo("cb_from")),
    ("to", lambda: pick_combo("cb_to")),
    ("preset", lambda: pick_combo("cb_preset")),
    ("kp", lambda: pick_combo("cb_kp")),
    ("author", lambda: pick_combo("cb_author")),
    ("chip", lambda: click_chip_in(w.body)),
    ("chip", lambda: click_chip_in(w.body)),
    ("bar", lambda: click_chip_in(w.bar)),
    ("lang", lambda: click_chip_in(w.lang_panel)),
    ("create", lambda: w.on_create(None, None)),
]
n = int(cfg.get("n") if cfg.get("n") is not None else 2000)
for k in range(n):
    name, fn = rnd.choice(ACTIONS)
    log(u"%d %s step=%d" % (k, name, w.step))
    try:
        fn()
    except Exception:
        res["errors"].append(u"%d %s: %s" % (k, name, traceback.format_exc()))
    res["actions"] += 1
    if doc.ActiveView.Id != active0:            # noqa: F821
        res["errors"].append(u"active view changed at %d" % k)
        break
    if len(res["errors"]) > 20:
        break
res["caught"] = len(W.LAST_ERROR)
res["caught_first"] = W.LAST_ERROR[:3]
res["final_step"] = w.step
log("done")
result = res
