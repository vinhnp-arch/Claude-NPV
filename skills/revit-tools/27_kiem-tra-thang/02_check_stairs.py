# -*- coding: utf-8 -*-
"""
27 Kiểm tra thang · 02 Stair check against QCVN 06:2022/BXD + SĐ1:2023 (READ-ONLY, never changes the model)

Thresholds come ONLY from 26_thang-bo-tong-quan\06_qcvn06-thang.md (rule IDs Q..). Edition: the one the user
gave (QCVN 06:2022/BXD + SĐ1:2023, user 2026-11-27), open to later updates. Building facts the model does not hold come from a project inputs JSON
(asked once; null = `Cần xác nhận lại`, never guessed) -> rules that need them are reported "to confirm".
Added on the user's request (2026-11-27, "Add both"), not from QCVN 06: VP1 office clear width ≥ 1200 and Q05 steps
by QCXDVN 05:2008 Bảng 3.1 (public row; TMDV -> housing row). See OFFICE_DEFAULTS.
Q05H headroom (QCXDVN 05:2008 3.4.1.3 + Hình 3.2, user 2026-11-28): measured in Revit by 04_headroom.py (inputs
"headroom": true by default) and saved in the stairs JSON; offline runs reuse what the JSON holds.

Two ways to run:
1. pyRevit agent (engine CPython), run_query:
     script = 'exec(open(r"E:\\AI\\.claude\\skills\\revit-tools\\27_kiem-tra-thang\\02_check_stairs.py", encoding="utf-8").read(), globals())'
     inputs = {"project_file": r"...\\03_inputs.json",
               "out_dir": r"...\\27_kiem-tra-thang\\NN_<model>",   # optional: writes stairs JSON, check CSV, report.md
               "stairs_json": r"..."}                              # optional: use a saved lister JSON instead of reading Revit
   The lister (01_list_stairs.py) is exec'd as a library and run first.
2. Plain Python (no Revit), on a saved lister JSON:
     python 02_check_stairs.py <stairs.json> <inputs.json> [out_dir]

Each result row: stair | flight | rule | clause | model value | required | result (pass / fail / to confirm / n.a.) | note.
"""
import csv
import json
import math
import os
import time

HERE = r"E:\AI\.claude\skills\revit-tools\27_kiem-tra-thang"
VERSION = "v0.1 (2026-11-27, trained on FPT P5_A_Tong)"

PASS, FAIL, CONFIRM, NA = "pass", "fail", "to confirm", "n.a."
WARN = "warning"            # user 2026-11-28: headroom 2000–2029 mm
RESULTS = (PASS, FAIL, WARN, CONFIRM, NA)

# --- thresholds, all from 06_qcvn06-thang.md (clause - page) -------------------------------------
RULES = {
    "Q10": ("Cấp chịu lửa cửa buồng thang / Stair door fire rating", "3.2.11 – p52; Bảng 2 – p33"),
    "Q13": ("Kích thước cửa thoát nạn / Exit door size", "3.2.9 – p51"),
    "Q14": ("Cửa ra ngoài của buồng thang / Stair exit doors", "3.2.9 – p51"),
    "Q19": ("Chiều rộng bản thang / Flight width", "3.4.1 – p56"),
    "Q20": ("Chiều rộng thang – chung cư > 75 m / Width, F1.3 > 75 m", "A.3.1.8 – p116"),
    "Q23": ("Độ dốc thang / Stair slope", "3.4.2 – p56"),
    "Q24": ("Chiều rộng mặt bậc / Tread depth", "3.4.2 – p56"),
    "Q25": ("Chiều cao bậc / Riser height", "3.4.2 – p56"),
    "Q26": ("Bậc đồng đều / Uniform steps", "3.3.7 – p55–56"),
    "Q27": ("Thang cong, bậc rẻ quạt / Curved stairs", "3.3.7 – p55; 3.4.4 – p57"),
    "Q29": ("Chiều rộng chiếu thang / Landing width", "3.4.3 – p57"),
    "Q31": ("Chiếu nghỉ trung gian / Intermediate landing", "3.4.3 – p57"),
    "Q32": ("Giật cấp / Level changes (≥ 3 steps)", "3.3.7 – p55"),
    "Q33": ("Lan can tay vịn khi > 45 cm / Handrail over 45 cm", "3.3.7 – p55"),
    "Q37": ("Khe hở giữa các vế thang / Gap between flights", "6.12 – p97"),
    "Q48": ("Phạm vi dùng L1 và loại 3 / Where L1, kind 3 are allowed", "3.4.11 – p60"),
    "Q50": ("Buồng thang không nhiễm khói bắt buộc / Smoke-proof required", "3.4.13 – p60–61"),
    "Q53": ("Khoang đệm N3 / N3 lobby area", "3.4.9 – p59; 6.13 – p98"),
    # not QCVN 06: added on the user's request 2026-11-27 ("Add both")
    "VP1": ("Thông thủy vế thang ≥ 1200 (quy định văn phòng) / Office clear width", "Office rule (user 2026-11-27)"),
    "Q05": ("Bậc thang theo QCXDVN 05:2008 / Steps, QCVN 05", "QCXDVN 05:2008/BXD Bảng 3.1 – p11; 3.3.6 – p10"),
    "Q05H": ("Chiều cao thông thủy cầu thang / Headroom", "QCXDVN 05:2008/BXD 3.4.1.3 – p11; Hình 3.2 – p12"),
}
HEAD_MIN, HEAD_WARN = 2000.0, 2030.0        # Q05H (3.4.1.3 "ít nhất là 2m"); warning band: user 2026-11-28
RISER_MIN, RISER_MAX = 50.0, 220.0          # Q25
TREAD_MIN = 250.0                           # Q24 (220 / 120 only where an input marks the exception)
SLOPE_MAX = 1.0                             # Q23 1:1 = 45°
LANDING_STRAIGHT_MIN = 1000.0               # Q31
RAIL_RISE = 450.0                           # Q33
GAP_MIN = 75.0                              # Q37 (SĐ1)
DOOR_H_MIN = 1900.0                         # Q13
DOOR_W_SMALL, DOOR_W_BIG = 800.0, 1200.0    # Q13
FIRE_DOOR_EI = {"I": 60, "II": 60, "III": 30, "IV": 30, "V": 15}   # Q10
N3_LOBBY_MIN, N3_LOBBY_FF = 3.0, 6.0        # Q53 m²
HEIGHT_SMOKEPROOF = 28.0                    # Q50 / Q48 m
Q19 = {"F1.1_over15": 1200.0, "F1.1_upto15": 1000.0, "over200": 1200.0, "low15": 700.0, "other": 900.0}

# --- office rules + QCVN 05 (user 2026-11-27, "Add both"; QCVN 05 values read in the user's PDF
#     Desktop\for AI\TIêu chuẩn\QCVN-05-2008.pdf, Bảng 3.1 p11). Project inputs "office" may override. -----
OFFICE_DEFAULTS = {
    "clear_width_min_mm": 1200.0,            # every escape stair, measured handrail to handrail (user)
    "clear_width_exempt": ["TMDV", "SKT2"],  # user: "1. No" (stair use or office stair code)
    "handrail_deduction_mm": None,           # structure width -> clear width, both sides: [Chờ bổ sung] (RL-02 projection)
    "default_use": "public",                 # user: "most of the stairs we use are công trình công cộng"
    "floor_under_100m2": None,               # Bảng 3.1 note *: tread ≥ 250 allowed if one floor < 100 m²
}
USE_ROW = {"public": "public", "housing": "housing", "TMDV": "housing"}   # user: TMDV "Yes, use housing"
Q05_ROWS = {"public": (180.0, 280.0, "Bảng 3.1 row 1, công trình công cộng"),
            "housing": (190.0, 250.0, "Bảng 3.1 row 2, nhà ở")}
Q05_SMALL_FLOOR_TREAD = 250.0

# --- training settings (`Cần xác nhận lại` until the user confirms) -------------------------------
SAME_TOL_MM = 1.0           # Q26: values within this are "equal"
TOUCH_MM = 60.0             # run touches landing (plan)
TOUCH_Z_MM = 50.0           # ... and starts or ends at the landing height
LOBBY_WORDS = ("đệm",)      # P5: lobby rooms are "Khoang đệm" / "Phòng đệm"


# ================================================================== geometry helpers (plan, mm)
def _unit(a, b):
    if not a or not b:
        return None
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    if L < 1:
        return None
    return (dx / L, dy / L)


def _extent(pts, u):
    vals = []
    for p in pts:
        vals.append(p[0] * u[0] + p[1] * u[1])
    return max(vals) - min(vals), min(vals), max(vals)


def _pt_seg(px, py, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - a[0]) * dx + (py - a[1]) * dy) / L2))
    return math.hypot(px - (a[0] + t * dx), py - (a[1] + t * dy))


def _in_poly(px, py, pts):
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-9) + xi):
            inside = not inside
        j = i
    return inside


def poly_dist(A, B):
    if len(A) < 3 or len(B) < 3:
        return None
    for p in A:
        if _in_poly(p[0], p[1], B):
            return 0.0
    for p in B:
        if _in_poly(p[0], p[1], A):
            return 0.0
    best = None
    for P, Q in ((A, B), (B, A)):
        n = len(Q)
        for p in P:
            for i in range(n):
                d = _pt_seg(p[0], p[1], Q[i], Q[(i + 1) % n])
                if best is None or d < best:
                    best = d
    return best


def _is_rect(pts):
    """True for a 4-corner shape with right angles (sketched run drawn straight)."""
    if len(pts) != 4:
        return False
    for i in range(4):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % 4]
        u = (a[0] - b[0], a[1] - b[1])
        v = (c[0] - b[0], c[1] - b[1])
        lu, lv = math.hypot(*u), math.hypot(*v)
        if lu < 1 or lv < 1 or abs((u[0] * v[0] + u[1] * v[1]) / (lu * lv)) > 0.02:
            return False
    return True


# ================================================================== small helpers
def f0(v):
    return "–" if v is None else ("%d" % round(v))


def f1(v):
    return "–" if v is None else ("%.1f" % v).rstrip("0").rstrip(".")


def run_width(r):
    """(width mm, is_estimate). Sketched runs report 0: estimate = area ÷ path length (lister)."""
    if r.get("width_mm"):
        return r["width_mm"], False
    return r.get("width_est_mm"), True


def width_reliable(r):
    """Revit width, or an estimate from a rectangular sketched run. Estimates from odd shapes
    (winders, L-shapes) are not used for pass / fail (P5 ST03 HẦM 1 → TẦNG 1: '1529')."""
    w, est = run_width(r)
    return bool(w) and (not est or _is_rect(r.get("footprint") or []))


def fire_minutes(txt):
    """'EI60' -> 60, 'EIW30' -> 30, 'EI 70' -> 70; None if no number."""
    if not txt:
        return None
    num = ""
    for ch in txt:
        if ch.isdigit():
            num += ch
        elif num:
            break
    return int(num) if num else None


def levels_label(members):
    if not members:
        return ""
    if len(members) == 1:
        return "%s → %s" % (members[0]["base"], members[0]["top"])
    return "%s → %s … %s → %s (%d flights)" % (members[0]["base"], members[0]["top"],
                                              members[-1]["base"], members[-1]["top"], len(members))


# ================================================================== the check
class Checker(object):
    def __init__(self, data, project):
        self.data = data
        self.p = project or {}
        self.rows = []
        self.notes = []
        self.S = {}
        for s in data["stairs"]:
            self.S[s["id"]] = s

    def add(self, stair, flight, rule, value, required, result, note="", sid=None):
        title, clause = RULES.get(rule, ("", ""))
        self.rows.append({"stair": stair, "flight": flight, "rule": rule, "topic": title, "clause": clause,
                          "model_value": value, "required": required, "result": result, "note": note,
                          "stair_id": sid})

    # ---------------------------------------------------------------- project facts
    def stair_input(self, name):
        st = (self.p.get("stairs") or {}).get(name)
        if st is None:
            return dict(self.p.get("unnamed_stairs") or {"escape": False})
        return st

    def door_escape(self, d):
        """Escape width of a door: (low, high, note). Double door: only the opening leaf counts (3.2.9).
        Leaf layout from project input door_types (P5 user: DF01 / DF02 two equal leaves)."""
        w = d.get("width_mm")
        if not w:
            return None, None, ""
        tname = (d.get("type") or "").split(":")[-1].strip()
        dt = (self.p.get("door_types") or {}).get(tname)
        if not dt or dt.get("leaves", 1) == 1:
            if dt:
                return w, w, "single leaf (input)"
            return w / 2.0, w, "leaf layout not known (single: %s, double: %s)" % (f0(w), f0(w / 2.0))
        leaf = w / dt["leaves"] if dt.get("equal") else None
        if dt.get("both_leaves_open") is True:
            return w, w, "double door, both leaves open (input)"
        if leaf is None:
            return None, w, "double door, unequal leaves: opening leaf size not given"
        if dt.get("both_leaves_open") is False:
            return leaf, leaf, "double door, opening leaf %s (input)" % f0(leaf)
        return leaf, w, ("double door, 2 equal leaves (user): one leaf %s, both %s – do both leaves open for "
                         "escape? (Cần xác nhận lại)" % (f0(leaf), f0(w)))

    def office(self):
        o = dict(OFFICE_DEFAULTS)
        o.update({k: v for k, v in (self.p.get("office") or {}).items() if not k.startswith("_")})
        return o

    def stair_use(self, si):
        """(use, given_by_input). Use = 'public' / 'housing' / 'TMDV'; not given -> office default."""
        if si.get("use"):
            return si["use"], True
        return self.office()["default_use"], False

    def height_range(self):
        h = self.p.get("pccc_height_m") or {}
        return h.get("min"), h.get("max")

    # ---------------------------------------------------------------- run
    def run(self):
        hmin, hmax = self.height_range()
        for sh in self.data.get("shafts", []):
            name = sh.get("office_name") or sh["name"]
            si = self.stair_input(name)
            by_id = []
            members = {}
            for m in sh["members"]:
                if m["stair_id"] not in members:
                    members[m["stair_id"]] = []
                    by_id.append(m["stair_id"])
                members[m["stair_id"]].append(m)
            if not si.get("escape"):
                self.add(name, levels_label(sh["members"]), "–", "%d flight(s)" % len(sh["members"]),
                         "–", NA, "Not an escape stair (user): listed only. " + (si.get("note") or ""))
                continue
            group = si.get("group") or self.p.get("group")
            for sid in by_id:
                s = self.S[sid]
                fl = levels_label(members[sid])
                self.check_steps(name, fl, s, si)
                self.check_widths(name, fl, s, si, group)
                self.check_landings(name, fl, s)
                self.check_gap(name, fl, s, si)
                self.check_rail(name, fl, s)
                self.check_doors(name, fl, s, si, group)
                self.check_headroom(name, fl, s)
            self.check_uniform(name, sh)
            self.check_enclosure(name, sh, si, hmin, hmax)
        self.model_notes()
        return self.rows

    # ---------------------------------------------------------------- Q23 Q24 Q25 Q27 Q32
    def check_steps(self, name, fl, s, si):
        sid = s["id"]
        riser = s["riser_mm"]
        tread = s["tread_mm"]
        # Q25
        res = PASS if RISER_MIN <= riser <= RISER_MAX else FAIL
        self.add(name, fl, "Q25", "%s mm (%d risers, height %s)" % (f1(riser), s["risers"], f0(s["height_mm"])),
                 "50–220 mm", res, sid=sid)
        # Q24 (sketched runs: tread estimated = path length / treads)
        treads = [tread]
        est = []
        for r in s["runs"]:
            te = r.get("tread_est_mm")
            if r["style"] != "Straight" and te and abs(te - tread) > 5:
                treads.append(te)
                est.append("sketched run %s ≈ %s mm" % (r["id"], f0(te)))
        tmin = min(treads)
        if si.get("kind") == 3:
            self.add(name, fl, "Q24", "%s mm" % f1(tread), "≥ 250 mm (not for outside stairs)", NA, "Kind 3 stair", sid=sid)
        else:
            res = PASS if tmin >= TREAD_MIN else FAIL
            note = "; ".join(est)
            if res == FAIL:
                note = (note + "; " if note else "") + "220 / 120 mm allowed only for the cases in 3.4.2 (input not given)"
            self.add(name, fl, "Q24", "%s mm" % f1(tmin), "≥ 250 mm", res, note, sid=sid)
        # QCVN 05 Bảng 3.1 (user 2026-11-27): public row unless the stair use says otherwise (TMDV -> housing)
        self.check_q05(name, fl, s, si, riser, tmin, est)
        # Q23 slope
        slope = riser / tread if tread else None
        if slope is not None:
            deg = math.degrees(math.atan(slope))
            self.add(name, fl, "Q23", "%.2f (%.1f°)" % (slope, deg), "≤ 1:1 (45°)",
                     PASS if slope <= SLOPE_MAX else FAIL, sid=sid)
        # Q32
        self.add(name, fl, "Q32", "%d risers" % s["risers"], "≥ 3 steps", PASS if s["risers"] >= 3 else FAIL, sid=sid)
        # Q27 run styles
        odd = []
        for r in s["runs"]:
            if r["style"] == "Straight":
                continue
            if r["style"] == "Sketched" and _is_rect(r["footprint"]):
                continue
            odd.append("%s run %s" % (r["style"], r["id"]))
        if odd:
            self.add(name, fl, "Q27", ", ".join(odd), "no curved / winder runs on escape routes unless 3.4.4",
                     CONFIRM, "Shape not straight: check 3.4.4 limits by hand (geometry at 270 mm not read)", sid=sid)
        else:
            self.add(name, fl, "Q27", "all runs straight", "no curved / winder runs", PASS,
                     "Sketched runs drawn as rectangles count as straight", sid=sid)

    # ---------------------------------------------------------------- QCVN 05 steps
    def check_q05(self, name, fl, s, si, riser, tmin, est):
        sid = s["id"]
        use, given = self.stair_use(si)
        row = USE_ROW.get(use)
        if row is None:
            self.add(name, fl, "Q05", "use '%s'" % use, "Bảng 3.1 row by stair use", CONFIRM,
                     "Stair use not known to the check (public / housing / TMDV)", sid=sid)
            return
        rmax, tread_min, rowtxt = Q05_ROWS[row]
        src = ("use %s (input)" % use) if given else ("use %s (default: most office stairs are public, user)" % use)
        # riser
        self.add(name, fl, "Q05", "riser %s mm" % f1(riser), "riser ≤ %s mm (%s)" % (f0(rmax), rowtxt),
                 PASS if riser <= rmax + 0.05 else FAIL, src, sid=sid)
        # tread = going nosing to nosing (Revit tread depth; nosing does not add, 3.3.6 / Hình 3.1)
        note = src + ". Tread = Revit tread depth (going, nosing not counted)"
        if est:
            note += "; " + "; ".join(est)
        if tmin >= tread_min - 0.05:
            res = PASS
        elif row == "public" and tmin >= Q05_SMALL_FLOOR_TREAD - 0.05:
            small = self.office()["floor_under_100m2"]
            if small is True:
                res = PASS
                note += "; ≥ 250 allowed: a floor < 100 m² (input)"
            elif small is False:
                res = FAIL
            else:
                res = CONFIRM
                note += "; ≥ 250 is allowed only if one floor of the building is < 100 m² (note * of Bảng 3.1): Cần xác nhận lại"
        else:
            res = FAIL
        self.add(name, fl, "Q05", "tread %s mm" % f1(tmin), "tread ≥ %s mm (%s)" % (f0(tread_min), rowtxt), res, note, sid=sid)

    # ---------------------------------------------------------------- office clear width 1200
    def check_office_width(self, name, fl, s, si, wmin, est):
        sid = s["id"]
        o = self.office()
        use, _ = self.stair_use(si)
        need = o["clear_width_min_mm"]
        if use in o["clear_width_exempt"] or name in o["clear_width_exempt"]:
            self.add(name, fl, "VP1", "use %s" % use, "≥ %s mm clear" % f0(need), NA,
                     "Office 1200 rule does not cover %s (user)" % (name if name in o["clear_width_exempt"] else use), sid=sid)
            return
        ded = o["handrail_deduction_mm"]
        note = "Clear width = between handrails (inner handrail = the 60 strip; wall side to the wall handrail where fitted; user)."
        if est:
            note += " Sketched run width estimated (area ÷ path length)."
        if ded is not None:
            clear = wmin - ded
            self.add(name, fl, "VP1", "clear ≈ %s mm (structure %s − handrails %s, input)" % (f0(clear), f0(wmin), f0(ded)),
                     "≥ %s mm clear" % f0(need), PASS if clear >= need - 0.5 else FAIL, note, sid=sid)
        elif wmin < need - 0.5:
            self.add(name, fl, "VP1", "structure width %s mm" % f0(wmin), "≥ %s mm clear" % f0(need), FAIL,
                     note + " The structure width is already below 1200, so the clear width is too.", sid=sid)
        else:
            self.add(name, fl, "VP1", "structure width %s mm (margin %s for handrails)" % (f0(wmin), f0(wmin - need)),
                     "≥ %s mm clear" % f0(need), CONFIRM,
                     note + " How far the handrails stand into the flight (RL-02 projection) is [Chờ bổ sung]: "
                            "with no margin, any handrail inside the flight width makes it < 1200.", sid=sid)

    # ---------------------------------------------------------------- Q19 Q20
    def check_widths(self, name, fl, s, si, group):
        sid = s["id"]
        ws = []
        est = False
        odd = []
        for r in s["runs"]:
            w, e = run_width(r)
            if not w:
                continue
            if width_reliable(r):
                ws.append(w)
                est = est or e
            else:
                odd.append("run %s ≈ %s (odd shape)" % (r["id"], f0(w)))
        if not ws:
            self.add(name, fl, "Q19", "; ".join(odd) or "no run width", "", CONFIRM,
                     "Run width not readable (sketched run of odd shape): measure by hand", sid=sid)
            self.add(name, fl, "VP1", "; ".join(odd) or "no run width", "≥ %s mm clear" % f0(self.office()["clear_width_min_mm"]),
                     CONFIRM, "Run width not readable (sketched run of odd shape): measure by hand", sid=sid)
            return
        wmin = min(ws)
        self.check_office_width(name, fl, s, si, wmin, est)
        cands = []
        why = []
        if group == "F1.1":
            o15 = si.get("people_over_15")
            if o15 is True:
                cands.append(Q19["F1.1_over15"])
            elif o15 is False:
                cands.append(Q19["F1.1_upto15"])
            else:
                cands += [Q19["F1.1_upto15"], Q19["F1.1_over15"]]
                why.append("people per floor on this stair > 15? (Cần xác nhận lại)")
        o200 = self.p.get("people_per_floor_over_200")
        if o200 is True:
            cands.append(Q19["over200"])
        elif o200 is False:
            cands.append(Q19["other"])
        else:
            cands += [Q19["other"], Q19["over200"]]
            why.append("> 200 people on any floor except floor 1? (Cần xác nhận lại)")
        lo, hi = max(min(cands), 0), max(cands)
        # the strictest applicable value is the max of what applies; unknowns give a range
        req = ("≥ %s mm" % f0(hi)) if lo == hi else ("≥ %s or %s mm" % (f0(lo), f0(hi)))
        if wmin >= hi:
            res = PASS
        elif wmin < lo:
            res = FAIL
        else:
            res = CONFIRM
        note = "Width = Revit run width (structure edge); measuring basis Cần xác nhận lại."
        if est:
            note += " Sketched run width estimated (area ÷ path length)."
        if odd:
            note += " Not judged: " + "; ".join(odd) + "."
        if res == CONFIRM:
            note += " Needs: " + "; ".join(why)
        self.add(name, fl, "Q19", "%s mm (runs: %s)" % (f0(wmin), ", ".join(f0(w) for w in ws)), req, res, note, sid=sid)
        # Q19, second part: not narrower than any exit door on it (door = its escape width, see door_escape)
        dlo = dhi = None
        dnote = ""
        for d in s["doors"]:
            if not d.get("stair_door"):
                continue
            lo_, hi_, nt = self.door_escape(d)
            if hi_ is None:
                continue
            if dhi is None or hi_ > dhi:
                dhi, dnote = hi_, nt
            if lo_ is not None and (dlo is None or lo_ > dlo):
                dlo = lo_
        if dhi is not None:
            if dlo is None:
                dlo = 0
            res = PASS if wmin >= dhi else (FAIL if wmin < dlo else CONFIRM)
            self.add(name, fl, "Q19", "flight %s vs door escape width %s" % (f0(wmin), f0(dhi) if dlo == dhi else "%s–%s" % (f0(dlo), f0(dhi))),
                     "flight ≥ widest exit door", res, "Nominal door widths; " + dnote, sid=sid)
        # Q20 only for F1.3 above 75 m
        hmin, hmax = self.height_range()
        if self.p.get("group") == "F1.3" and hmax is not None and hmax <= 75:
            pass   # reported once per stair in check_enclosure
        elif self.p.get("group") == "F1.3" and hmin is not None and hmin > 75:
            enc = si.get("enclosure")
            need = {"N1": 1200.0, "N3": 1200.0, "N2": 1050.0}.get(enc)
            if need is None:
                self.add(name, fl, "Q20", "%s mm" % f0(wmin), "N1, N3 ≥ 1200; N2 ≥ 1050", CONFIRM, "Enclosure kind unknown", sid=sid)
            else:
                self.add(name, fl, "Q20", "%s mm" % f0(wmin), "≥ %s mm" % f0(need), PASS if wmin >= need else FAIL, sid=sid)

    # ---------------------------------------------------------------- Q29 Q31
    def check_landings(self, name, fl, s):
        sid = s["id"]
        runs = []
        for r in s["runs"]:
            u = _unit(r.get("path_start"), r.get("path_end"))
            w, e = run_width(r)
            runs.append((r, u, w if width_reliable(r) else None))
            if w and not width_reliable(r):
                # still use it to find the touching run, but the result can't be pass / fail
                runs[-1] = (r, u, -w)
        for l in s["landings"]:
            lp = l["footprint"]
            adj = []
            lz = l.get("base_rel_mm")
            # landing may sit one riser below the run top (run ends without a riser, P5 ST07-ST09)
            ztol = TOUCH_Z_MM + (s.get("riser_mm") or 0)
            for r, u, w in runs:
                # same height too: P5 ST03 has a sketched flight stacked over a lower landing in plan
                if lz is not None and r.get("base_rel_mm") is not None and r.get("top_rel_mm") is not None:
                    if abs(r["base_rel_mm"] - lz) > ztol and abs(r["top_rel_mm"] - lz) > ztol:
                        continue
                d = poly_dist(lp, r["footprint"])
                if d is not None and d <= TOUCH_MM and u is not None and w:
                    adj.append((r, u, w))
            if not adj:
                self.add(name, fl, "Q29", "landing %s × %s" % (f0(l["length_mm"]), f0(l["width_mm"])), "≥ flight width",
                         CONFIRM, "No run found touching landing %s" % l["id"], sid=sid)
                continue
            straight = False
            if len(adj) == 2:
                u1, u2 = adj[0][1], adj[1][1]
                straight = (u1[0] * u2[0] + u1[1] * u2[1]) > 0.99
            if straight:
                u = adj[0][1]
                along = _extent(lp, u)[0]
                across = _extent(lp, (-u[1], u[0]))[0]
                wmax = max(abs(adj[0][2]), abs(adj[1][2]))
                unsure = adj[0][2] < 0 or adj[1][2] < 0
                res = PASS if across >= wmax - 0.5 else FAIL
                self.add(name, fl, "Q29", "landing width %s (across the run)" % f0(across), "≥ flight width %s" % f0(wmax),
                         CONFIRM if (unsure and res == FAIL) else res,
                         "Straight landing %s%s" % (l["id"], "; run width is an estimate (odd shape)" if unsure else ""), sid=sid)
                self.add(name, fl, "Q31", "landing length %s (along the run)" % f0(along), "≥ 1000 mm",
                         PASS if along >= LANDING_STRAIGHT_MIN - 0.5 else FAIL, "Landing %s between two straight runs" % l["id"], sid=sid)
            else:
                worst = None
                for r, u, w in adj:
                    depth = _extent(lp, u)[0]
                    if worst is None or depth - abs(w) < worst[0] - abs(worst[1]):
                        worst = (depth, w, r["id"])
                unsure = worst[1] < 0
                res = PASS if worst[0] >= abs(worst[1]) - 0.5 else FAIL
                self.add(name, fl, "Q29", "landing depth %s (in the walking direction of run %s)" % (f0(worst[0]), worst[2]),
                         "≥ flight width %s" % f0(abs(worst[1])), CONFIRM if (unsure and res == FAIL) else res,
                         "Turning landing %s (%s × %s)%s" % (l["id"], f0(l["length_mm"]), f0(l["width_mm"]),
                                                            "; run width is an estimate (odd shape)" if unsure else ""), sid=sid)
        # floor landings (chiếu tới) are part of the floor slab, not the stair: not checked
        if not s["landings"]:
            self.add(name, fl, "Q29", "no landing in the stair", "≥ flight width", NA,
                     "Floor landings belong to the slab and are not read", sid=sid)

    # ---------------------------------------------------------------- Q37
    def check_gap(self, name, fl, s, si):
        sid = s["id"]
        if si.get("kind") == 3:
            return
        best = None
        runs = s["runs"]
        for i in range(len(runs)):
            for j in range(i + 1, len(runs)):
                a, b = runs[i], runs[j]
                ua = _unit(a.get("path_start"), a.get("path_end"))
                ub = _unit(b.get("path_start"), b.get("path_end"))
                if ua is None or ub is None or (ua[0] * ub[0] + ua[1] * ub[1]) > -0.95:
                    continue
                ea = _extent(a["footprint"], ua)
                eb = _extent(b["footprint"], ua)
                if min(ea[2], eb[2]) - max(ea[1], eb[1]) <= 0:
                    continue            # not side by side
                d = poly_dist(a["footprint"], b["footprint"])
                if d is not None and (best is None or d < best[0]):
                    best = (d, a["id"], b["id"])
        if best is None:
            return
        res = PASS if best[0] >= GAP_MIN else FAIL
        note = "Between the flight edges (structure). Gap between the handrails not read yet."
        if res == FAIL:
            note += " Below 75 mm the code asks for a dry riser outlet on every floor instead (6.12)."
        self.add(name, fl, "Q37", "%s mm" % f0(best[0]), "≥ 75 mm", res, note, sid=sid)

    # ---------------------------------------------------------------- Q33
    def check_rail(self, name, fl, s):
        sid = s["id"]
        if (s["height_mm"] or 0) <= RAIL_RISE:
            self.add(name, fl, "Q33", "height %s" % f0(s["height_mm"]), "railing if rise > 450 mm", NA, sid=sid)
            return
        hosted = []
        for r in s["railings"]:
            t = "%s (%s)" % (r["type"].replace("Railing : ", ""), f0(r["top_rail_height_mm"]))
            if t not in hosted:
                hosted.append(t)
        if hosted:
            self.add(name, fl, "Q33", "railing: " + ", ".join(hosted), "railing if rise > 450 mm", PASS,
                     "Railing height not judged: QCVN 06 gives no value for inside stairs (Tài liệu không đề cập)", sid=sid)
        else:
            n = len(s.get("railings_nearby") or [])
            self.add(name, fl, "Q33", "no railing hosted on the stair", "railing if rise > 450 mm", FAIL if n == 0 else CONFIRM,
                     ("%d railing(s) stand nearby but are not hosted on this stair: check by eye" % n) if n else "", sid=sid)

    # ---------------------------------------------------------------- Q10 Q13 Q14 Q53
    def check_doors(self, name, fl, s, si, group):
        sid = s["id"]
        doors = []
        for d in s["doors"]:
            if d.get("stair_door"):
                doors.append(d)
        if not doors:
            self.add(name, fl, "Q13", "no fire-rated door found near the stair", "", CONFIRM,
                     "Stair door not found (rule: nearest fire-rated door on each level)", sid=sid)
            return
        wmin_run = None     # widest reliable run (Q14 compares the door with the flight width)
        for r in s["runs"]:
            w, e = run_width(r)
            if w and width_reliable(r):
                wmin_run = w if wmin_run is None else max(wmin_run, w)
        # one row per door type
        types = {}
        for d in doors:
            key = (d["type"], d["width_mm"], d["height_mm"], d["fire_rating"])
            types.setdefault(key, []).append(d)
        deg = self.p.get("fire_degree")
        for (tname, w, h, fr), ds in types.items():
            short = tname.split(":")[-1].strip() if tname else "?"
            where = ", ".join(sorted(set(d["level"] or "?" for d in ds)))
            lab = "%s %sx%s %s (%s)" % (short, f0(w), f0(h), fr or "–", where)
            # Q10
            mins = fire_minutes(fr)
            if deg in FIRE_DOOR_EI:
                need = FIRE_DOOR_EI[deg]
                self.add(name, fl, "Q10", lab, "EI %d (bậc %s)" % (need, deg), PASS if (mins or 0) >= need else FAIL, sid=sid)
            elif mins is not None and mins >= 60:
                self.add(name, fl, "Q10", lab, "EI 60 / 30 / 15 by bậc chịu lửa", PASS,
                         "Meets the highest value (EI 60) whatever the bậc chịu lửa", sid=sid)
            else:
                self.add(name, fl, "Q10", lab, "EI 60 / 30 / 15 by bậc chịu lửa", CONFIRM,
                         "Bậc chịu lửa not given (Cần xác nhận lại)", sid=sid)
            # Q13 height
            if h:
                self.add(name, fl, "Q13", "height %s" % f0(h), "clear height ≥ 1900 mm",
                         PASS if h >= DOOR_H_MIN else FAIL, "Nominal door height; frame deduction [Chờ bổ sung]", sid=sid)
            # Q13 width: only the opening leaf of a double door counts (3.2.9)
            elo, ehi, enote = self.door_escape(ds[0])
            if w and ehi:
                if elo is None:
                    elo = 0
                if group == "F1.1":
                    o15 = si.get("people_over_15")
                    reqs = [DOOR_W_BIG] if o15 is True else ([DOOR_W_SMALL] if o15 is False else [DOOR_W_SMALL, DOOR_W_BIG])
                else:
                    reqs = [DOOR_W_SMALL]    # F1.3 is excluded from the 1.2 m case
                lo, hi = min(reqs), max(reqs)
                res = PASS if elo >= hi else (FAIL if ehi < lo else CONFIRM)
                note = "Nominal widths; " + enote
                if lo != hi:
                    note += "; F1.1: > 15 people? (Cần xác nhận lại)"
                self.add(name, fl, "Q13", "escape width %s (door %s nominal)" % (f0(ehi) if elo == ehi else "%s–%s" % (f0(elo), f0(ehi)), f0(w)),
                         ("clear width ≥ %s mm" % f0(hi)) if lo == hi else ("clear width ≥ %s or %s mm" % (f0(lo), f0(hi))),
                         res, note, sid=sid)
            # Q14: door from the stair ≥ flight width (user 2026-11-27: also for TUM doors into technical rooms)
            if w and ehi and wmin_run:
                res = PASS if (elo or 0) >= wmin_run else (FAIL if ehi < wmin_run else CONFIRM)
                self.add(name, fl, "Q14", "door escape width %s vs flight %s" % (f0(ehi) if elo == ehi else "%s–%s" % (f0(elo), f0(ehi)), f0(wmin_run)),
                         "door ≥ flight width", res, "Nominal widths; " + enote, sid=sid)
        # Q53 lobby area (N3)
        if si.get("enclosure") == "N3":
            lobbies = {}
            for d in doors:
                for side in ("from", "to"):
                    rn = d.get(side + "_room")
                    if rn and any(wd in rn.lower() for wd in LOBBY_WORDS):
                        lobbies[d.get(side + "_room_id")] = (rn, d.get(side + "_room_m2"), d["level"])
            if not lobbies:
                other = set()
                for d in doors:
                    for side in ("from", "to"):
                        if d.get(side + "_room"):
                            other.add(d[side + "_room"])
                self.add(name, fl, "Q53", "no lobby room on the stair doors" + (" (rooms: %s)" % ", ".join(sorted(other)) if other else ""),
                         "N3 lobby ≥ 3.0 m² (≥ 6.0 m² if also firefighting-lift lobby)", CONFIRM,
                         "Lobby room not found next to the stair door (rooms named '…đệm' expected; Cần xác nhận lại)", sid=sid)
            for rid, (rn, a, lv) in lobbies.items():
                if a is None:
                    res, note = CONFIRM, "Room area not read"
                elif not a:
                    res, note = CONFIRM, "Room not placed / not enclosed (area 0)"
                elif a >= N3_LOBBY_FF:
                    res, note = PASS, ""
                elif a >= N3_LOBBY_MIN:
                    res, note = CONFIRM, "≥ 3.0 m² passes; 6.0 m² needed if it is also the firefighting-lift lobby (Cần xác nhận lại)"
                else:
                    res, note = FAIL, ""
                self.add(name, fl, "Q53", "%s %s m² (%s)" % (rn, f1(a), lv), "≥ 3.0 m² (≥ 6.0 m² with firefighting lift)", res, note, sid=sid)

    # ---------------------------------------------------------------- Q05H headroom (04_headroom.py, Revit runs only)
    def check_headroom(self, name, fl, s):
        H = self.data.get("headroom")
        if not H:
            return              # not measured in this run: one model note (model_notes)
        sid = s["id"]
        lvl = {}
        for p in s.get("placed") or []:
            lvl[p.get("link_instance")] = p.get("host_base_level") or "?"
        recs = [r for r in H["records"] if r["stair_id"] == sid and r["doc"] == s.get("source")]
        for part, kinds in (("over the flights (from the nosing line)", ("run",)),
                            ("over landings and floor landings", ("landing", "floor_bottom", "floor_top"))):
            rs = [r for r in recs if r["kind"] in kinds]
            if not rs:
                continue
            worst = None
            bad = {FAIL: [], WARN: []}
            errs = []
            for r in rs:
                c = r["clear_mm"]
                if r.get("errors"):
                    errs.append(r)
                if c is not None:
                    if c < HEAD_MIN:
                        bad[FAIL].append(lvl.get(r["link_instance"], "?"))
                    elif c < HEAD_WARN:
                        bad[WARN].append(lvl.get(r["link_instance"], "?"))
                    if worst is None or c < worst["clear_mm"]:
                        worst = r
            if worst is None:
                res = CONFIRM if errs else PASS
                val = "nothing within %s mm" % f0(H["settings"]["zone_h_mm"])
            else:
                c = worst["clear_mm"]
                res = FAIL if c < HEAD_MIN else (WARN if c < HEAD_WARN else PASS)
                b = worst["by"]
                where = {"run": "run %s nosing %s" % (worst["elem"], worst.get("step", "?")),
                         "landing": "landing %s" % worst["elem"],
                         "floor_bottom": "floor landing below run %s" % worst["elem"],
                         "floor_top": "floor landing above run %s" % worst["elem"]}[worst["kind"]]
                val = "lowest %s mm: %s (%s), under %s %s%s" % (
                    f0(c), where, lvl.get(worst["link_instance"], "?"), b["category"], b["id"],
                    (" " + b["type"]) if b.get("type") else "")
                if b.get("link_instance"):
                    val += " in link %s" % b["doc"]
            note = []
            for k_, lab in ((FAIL, "below 2000"), (WARN, "2000–2029")):
                if bad[k_]:
                    note.append("%s at %s" % (lab, ", ".join(sorted(set(bad[k_])))))
            if errs:
                note.append("%d zone(s) partly not read (geometry cut failed): check by hand" % len(errs))
                if res == PASS:
                    res = CONFIRM
            if any(r.get("curved") for r in rs):
                note.append("curved / winder run: nosing line taken straight (approximate)")
            note.append("Counts floors, beams, stairs, ceilings, roofs, walls; MEP not counted (user)")
            self.add(name, fl, "Q05H", val, "≥ 2000 mm %s (warning < 2030)" % part, res, "; ".join(note), sid=sid)

    # ---------------------------------------------------------------- Q26 per shaft
    def check_uniform(self, name, sh):
        rv = {}
        tv = {}
        for m in sh["members"]:
            s = self.S[m["stair_id"]]
            lab = "%s→%s" % (m["base"], m["top"])
            rv.setdefault(round(s["riser_mm"] / SAME_TOL_MM) * SAME_TOL_MM, []).append(lab)
            tv.setdefault(round(s["tread_mm"] / SAME_TOL_MM) * SAME_TOL_MM, []).append(lab)
            # inside one stair: run risers vs the stair
            for r in s["runs"]:
                rr = r.get("riser_mm")
                if rr and abs(rr - s["riser_mm"]) > SAME_TOL_MM:
                    self.add(name, lab, "Q26", "run %s riser %s vs stair %s" % (r["id"], f1(rr), f1(s["riser_mm"])),
                             "equal risers in one flight", FAIL, sid=s["id"])
        def summ(dct):
            parts = []
            for v in sorted(dct):
                labs = dct[v]
                parts.append("%s mm × %d flight(s)%s" % (f1(v), len(labs), (" (" + ", ".join(labs[:3]) + (" …" if len(labs) > 3 else "") + ")") if len(dct) > 1 else ""))
            return "; ".join(parts)
        if (self.p.get("q26_scope") or "enclosure") == "flight":
            # user 2026-11-27 (P5): read Q26 per storey flight; differences between storeys = info only
            self.add(name, levels_label(sh["members"]), "Q26", "risers: " + summ(rv), "same riser within each storey flight",
                     PASS if len(rv) == 1 else NA,
                     "" if len(rv) == 1 else "Info: risers differ between storeys (office reads Q26 per storey flight, user 2026-11-27)")
            self.add(name, levels_label(sh["members"]), "Q26", "treads: " + summ(tv), "same tread within each storey flight",
                     PASS if len(tv) == 1 else NA, "" if len(tv) == 1 else "Info: treads differ between storeys")
            return
        self.add(name, levels_label(sh["members"]), "Q26", "risers: " + summ(rv), "same riser in the whole enclosure",
                 PASS if len(rv) == 1 else FAIL,
                 "" if len(rv) == 1 else "Different storey heights give different risers; the code asks for one riser per flight AND per enclosure. Tolerance 1 mm (Cần xác nhận lại)")
        self.add(name, levels_label(sh["members"]), "Q26", "treads: " + summ(tv), "same tread in the whole enclosure",
                 PASS if len(tv) == 1 else FAIL)

    # ---------------------------------------------------------------- Q20 Q48 Q50 per shaft
    def check_enclosure(self, name, sh, si, hmin, hmax):
        lab = levels_label(sh["members"])
        enc = si.get("enclosure")
        if self.p.get("group") == "F1.3" and hmax is not None and hmax <= 75:
            self.add(name, lab, "Q20", "PCCC height ≤ 75 m (input)", "only F1.3 above 75 m", NA)
        if hmin is None:
            self.add(name, lab, "Q50", "PCCC height unknown", "smoke-proof (N) above 28 m", CONFIRM, "PCCC height not given")
            return
        if hmin > HEIGHT_SMOKEPROOF:
            if enc in ("N1",):
                self.add(name, lab, "Q50", "enclosure N1 (input)", "smoke-proof incl. N1 above 28 m", PASS)
            elif enc in ("N2", "N3"):
                self.add(name, lab, "Q50", "enclosure %s (input)" % enc, "smoke-proof incl. N1 above 28 m", CONFIRM,
                         "The building needs N1; N1 may be replaced by a stair entered via a lobby, both pressurised with "
                         "independent air supply from 2 independent power sources (2.4.3.3 / 3.4.13). Pressurisation is MEP: Cần xác nhận lại")
            elif enc in ("L1", "L2"):
                self.add(name, lab, "Q48", "enclosure %s (input)" % enc, "L1 only up to 28 m", FAIL)
            else:
                self.add(name, lab, "Q50", "enclosure kind not given", "smoke-proof (N) enclosures above 28 m", CONFIRM,
                         "Enclosure kind of this stair Cần xác nhận lại")

    # ---------------------------------------------------------------- model notes (not rule rows)
    def model_notes(self):
        for sh in self.data.get("shafts", []):
            for o in sh.get("height_overlaps") or []:
                self.notes.append("%s: two flights overlap in height (%s) – a link copy repeats a flight that another link also has. "
                                  "Duplicate in the model? Cần xác nhận lại." % (sh.get("office_name") or sh["name"], o))
        unl = []
        for l in self.data.get("links", []):
            if not l["loaded"]:
                unl.append(l["instance"])
        if unl:
            self.notes.append("Unloaded links not read: " + "; ".join(unl))
        H = self.data.get("headroom")
        if not H:
            self.notes.append("Headroom (Q05H) not measured in this run: it needs Revit (run 02 in Revit with headroom on).")
        else:
            seen = set()
            for r in H["records"]:
                for c in r.get("clashes") or []:
                    key = (c["doc"], c["id"])
                    if key in seen:
                        continue
                    seen.add(key)
                    if len(seen) <= 12:
                        self.notes.append("Element standing inside a stair's clear zone (not counted as headroom, check the model): "
                                          "%s %s%s, %s mm above the walking line, stair %s %s %s." % (
                                              c["category"], c["id"], (" in link " + c["doc"]) if c.get("link_instance") else "",
                                              f0(c["clear_mm"]), r["stair_id"], r["kind"], r["elem"]))
            if len(seen) > 12:
                self.notes.append("… and %d more elements standing inside clear zones." % (len(seen) - 12))
            for n in H.get("notes") or []:
                self.notes.append("Headroom: " + n)
        self.notes.append("Stair rooms are not modelled in this model (rooms around the cores leak, e.g. 'P. Ngủ', 'KT Điện'): "
                          "stair doors were picked as the nearest fire-rated door on each level of the stair.")


# ================================================================== report
NOT_CHECKED = [
    ("Q04, Q05, Q08", "fire resistance of enclosure walls and flights (wall / stair type ratings)"),
    ("Q09, Q15, Q17, Q18", "door closers, sequence closers, keyless opening, re-entry (hardware, not modelled)"),
    ("Q11, Q12", "door swing direction and door leaf over the landing (swing geometry not read yet)"),
    ("Q16", "roller / revolving / sliding doors on stair exits"),
    ("Q34", "railings on every open side of flights and landings (only 'any railing on the stair' is checked, Q33)"),
    ("Q38, Q39", "projections below 2.2 m and clear height over landings"),
    ("Q40–Q43", "things not allowed in the enclosure, lifts, chutes, exit to outside at ground floor"),
    ("Q44–Q47", "natural light / windows of the enclosure, smoke vents"),
    ("Q56–Q60", "basement lobbies, open stairs, hose outlets, roof exits"),
    ("Q62–Q64", "stair separation and travel distances"),
    ("Q02, Q06, Q07, Q46, Q51, Q54, Q61, Q65", "need people / specs / MEP, not the model"),
    ("QCVN 05 (not asked)", "2H + B 550–700, nursery riser ≤ 120 (3.4.1.1), landings and handrails (3.4.1.4 …)"),
]


def write_outputs(chk, out_dir, data, project, timing):
    if not os.path.isdir(out_dir):
        os.makedirs(out_dir)
    nums = []
    for f in os.listdir(out_dir):
        if len(f) > 3 and f[:2].isdigit() and f[2] == "_":
            nums.append(int(f[:2]))
    n = (max(nums) + 1) if nums else 1
    csv_name = "%02d_check.csv" % n
    with open(os.path.join(out_dir, csv_name), "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["stair", "flight", "rule", "topic", "clause", "model value", "required", "result", "note", "stair id"])
        for r in chk.rows:
            w.writerow([r["stair"], r["flight"], r["rule"], r["topic"], r["clause"], r["model_value"], r["required"],
                        r["result"], r["note"], r["stair_id"] or ""])
    rep = "report.md"
    if os.path.exists(os.path.join(out_dir, rep)):
        rep = "%02d_report.md" % (n + 1)
    with open(os.path.join(out_dir, rep), "w", encoding="utf-8") as fh:
        fh.write(report_md(chk, data, project, timing, csv_name))
    return csv_name, rep


def report_md(chk, data, project, timing, csv_name):
    L = []
    L.append("# Kiểm tra thang bộ theo QCVN 06 / Stair code check · %s" % (project.get("model") or data.get("host")))
    L.append("")
    L.append("Tool: `27_kiem-tra-thang` %s. **Read-only**: nothing in the model was changed. Date: %s." % (VERSION, time.strftime("%Y-%m-%d")))
    L.append("Rules and values: `26_thang-bo-tong-quan\\06_qcvn06-thang.md` (QCVN 06:2022/BXD + SĐ1:2023, the edition the user gave, 2026-11-27; open to later updates).")
    L.append("Also checked on the user's request: **VP1** office clear width ≥ 1200 mm, and **Q05** steps by QCXDVN 05:2008/BXD Bảng 3.1 "
             "(public stairs riser ≤ 180 / tread ≥ 280; TMDV = housing row riser ≤ 190 / tread ≥ 250). Whether the 2008 edition is still in force: `Cần xác nhận lại`.")
    L.append("")
    L.append("## Đầu vào / Project inputs used")
    hmin, hmax = (project.get("pccc_height_m") or {}).get("min"), (project.get("pccc_height_m") or {}).get("max")
    L.append("| Item | Value |")
    L.append("|---|---|")
    L.append("| Group | %s |" % (project.get("group") or "`Cần xác nhận lại`"))
    L.append("| PCCC height | %s |" % (("> %s m, ≤ %s m" % (hmin, hmax)) if hmin is not None else "`Cần xác nhận lại`"))
    L.append("| Bậc chịu lửa | %s |" % (project.get("fire_degree") or "`Cần xác nhận lại`"))
    L.append("| > 200 people on a floor | %s |" % ({True: "yes", False: "no"}.get(project.get("people_per_floor_over_200"), "`Cần xác nhận lại`")))
    off = dict(OFFICE_DEFAULTS)
    off.update({k: v for k, v in (project.get("office") or {}).items() if not k.startswith("_")})
    for k, v in sorted((project.get("stairs") or {}).items()):
        L.append("| %s | escape: %s; kind: %s; enclosure: %s%s; use: %s; %s |" % (
            k, "yes" if v.get("escape") else "no", v.get("kind") or "`Cần xác nhận lại`", v.get("enclosure") or "`Cần xác nhận lại`",
            ("; group " + v["group"]) if v.get("group") else "",
            v.get("use") or ("%s (default)" % off["default_use"]), v.get("note") or ""))
    L.append("| Office clear width (VP1) | ≥ %s mm between handrails; not for %s; handrail deduction: %s |" % (
        f0(off["clear_width_min_mm"]), ", ".join(off["clear_width_exempt"]),
        ("%s mm" % f0(off["handrail_deduction_mm"])) if off["handrail_deduction_mm"] is not None else "`[Chờ bổ sung]`"))
    L.append("| A floor < 100 m² (Q05 tread 250) | %s |" % ({True: "yes", False: "no"}.get(off["floor_under_100m2"], "`Cần xác nhận lại`")))
    L.append("| Unnamed stairs | %s |" % ((project.get("unnamed_stairs") or {}).get("note") or ""))
    for k, v in sorted((project.get("door_types") or {}).items()):
        if k.startswith("_"):
            continue
        L.append("| Door %s | %s %s%s; both leaves open for escape: %s |" % (
            k, v.get("leaves", 1), "leaves" if v.get("leaves", 1) > 1 else "leaf", ", equal" if v.get("equal") else "",
            {True: "yes", False: "no"}.get(v.get("both_leaves_open"), "`Cần xác nhận lại`")))
    L.append("| Q26 reading | %s |" % ("per storey flight (differences between storeys = info)" if project.get("q26_scope") == "flight"
                                     else "whole enclosure (as written)"))
    L.append("")
    # summary per stair
    L.append("## Tóm tắt / Summary per stair")
    L.append("| Stair | Pass | Fail | Warning | To confirm | n.a. |")
    L.append("|---|---|---|---|---|---|")
    order = []
    cnt = {}
    for r in chk.rows:
        if r["stair"] not in cnt:
            order.append(r["stair"])
            cnt[r["stair"]] = dict((k, 0) for k in RESULTS)
        cnt[r["stair"]][r["result"]] += 1
    named = [s for s in order if not s.startswith("X")]
    unnamed = [s for s in order if s.startswith("X")]
    for s in sorted(named):
        c = cnt[s]
        L.append("| %s | %d | %d | %d | %d | %d |" % (s, c[PASS], c[FAIL], c[WARN], c[CONFIRM], c[NA]))
    if unnamed:
        L.append("| %d unnamed stairs (X…) | – | – | – | – | listed only |" % len(unnamed))
    L.append("")
    # fails, warnings and to-confirm, grouped by rule
    for title, want in (("Không đạt / Fails", FAIL), ("Cảnh báo / Warnings", WARN), ("Cần xác nhận / To confirm", CONFIRM)):
        L.append("## " + title)
        groups = {}
        gorder = []
        for r in chk.rows:
            if r["result"] != want:
                continue
            key = (r["rule"], r["required"], r["note"])
            if key not in groups:
                groups[key] = []
                gorder.append(key)
            groups[key].append(r)
        if not gorder:
            L.append("None.")
        for key in sorted(gorder):
            rs = groups[key]
            L.append("- **%s %s** (%s), required %s." % (key[0], RULES.get(key[0], ("", ""))[0], RULES.get(key[0], ("", ""))[1], key[1]))
            shown = 0
            for r in rs:
                if shown >= 8:
                    L.append("  - … and %d more (see %s)" % (len(rs) - shown, csv_name))
                    break
                L.append("  - %s · %s: %s" % (r["stair"], r["flight"], r["model_value"]))
                shown += 1
            if key[2]:
                L.append("  - Note: %s" % key[2])
        L.append("")
    L.append("## Ghi chú mô hình / Model notes")
    for n in chk.notes:
        L.append("- " + n)
    L.append("")
    L.append("## Chưa kiểm tra / Not checked in this version")
    for ids, what in NOT_CHECKED:
        L.append("- %s: %s" % (ids, what))
    L.append("- Not in QCVN 06 (Tài liệu không đề cập): risers per flight, handrail height for inside stairs, general headroom.")
    L.append("")
    L.append("## Đầy đủ / Full table")
    L.append("All %d rows: `%s` (opens in Excel)." % (len(chk.rows), csv_name))
    L.append("")
    L.append("## Thời gian / Time")
    for k, v in timing.items():
        L.append("- %s: %s s" % (k, v))
    return "\n".join(L) + "\n"


def check(data, project):
    c = Checker(data, project)
    c.run()
    return c


# ================================================================== drivers
def _load_lister(hostdoc):
    ns = {"inputs": {"_as_lib": True}, "doc": hostdoc, "__name__": "lister"}
    path = os.path.join(HERE, "01_list_stairs.py")
    with open(path, encoding="utf-8") as fh:
        code = fh.read()
    exec(compile(code, path, "exec"), ns)
    return ns


def _summary(c):
    tot = dict((k, 0) for k in RESULTS)
    for r in c.rows:
        tot[r["result"]] += 1
    return tot


_inp = globals().get("inputs")
if isinstance(_inp, dict) and "doc" in globals() and not _inp.get("_as_lib"):
    # pyRevit agent run
    _t = {}
    _t0 = time.time()
    with open(_inp["project_file"], encoding="utf-8") as _fh:
        _project = json.load(_fh)
    if _inp.get("stairs_json"):
        with open(_inp["stairs_json"], encoding="utf-8") as _fh:
            _data = json.load(_fh)
        _t["read stairs JSON"] = round(time.time() - _t0, 2)
    else:
        _ns = _load_lister(doc)
        _data = _ns["collect"](doc)
        _t["read stairs from Revit (01 lister)"] = _data["time_s"]
    if _inp.get("headroom", True) and not _data.get("headroom"):
        # Q05H needs Revit geometry: 04_headroom.py (read-only), saved into the stairs JSON
        _hns = {"inputs": {"_as_lib": True}, "doc": doc, "__name__": "headroom"}
        _hp = os.path.join(HERE, "04_headroom.py")
        with open(_hp, encoding="utf-8") as _fh:
            exec(compile(_fh.read(), _hp, "exec"), _hns)
        _data["headroom"] = _hns["headroom"](doc)
        _t["headroom (04)"] = _data["headroom"]["time_s"]
    _t1 = time.time()
    _c = check(_data, _project)
    _t["rules"] = round(time.time() - _t1, 2)
    _files = None
    if _inp.get("out_dir"):
        _od = _inp["out_dir"]
        if not os.path.isdir(_od):
            os.makedirs(_od)
        if not _inp.get("stairs_json") or _inp.get("headroom", True):
            _nums = []
            for _f in os.listdir(_od):
                if len(_f) > 3 and _f[:2].isdigit() and _f[2] == "_":
                    _nums.append(int(_f[:2]))
            _sj = "%02d_stairs.json" % ((max(_nums) + 1) if _nums else 1)
            with open(os.path.join(_od, _sj), "w", encoding="utf-8") as _fh:
                json.dump(_data, _fh, ensure_ascii=False, indent=1)
        _files = write_outputs(_c, _od, _data, _project, _t)
    result = {"time": _t, "totals": _summary(_c), "files": _files, "notes": _c.notes,
              "rows": _c.rows if _inp.get("return_rows") else len(_c.rows)}
elif __name__ == "__main__":
    import sys
    _t0 = time.time()
    with open(sys.argv[1], encoding="utf-8") as _fh:
        _data = json.load(_fh)
    with open(sys.argv[2], encoding="utf-8") as _fh:
        _project = json.load(_fh)
    _c = check(_data, _project)
    _tm = {"rules (offline)": round(time.time() - _t0, 2)}
    print(json.dumps(_summary(_c)))
    if len(sys.argv) > 3:
        print(write_outputs(_c, sys.argv[3], _data, _project, _tm))
    else:
        for _r in _c.rows:
            if _r["result"] in (FAIL, CONFIRM):
                print("%-5s %-40s %-4s %-10s %s | %s | %s" % (_r["stair"], _r["flight"][:40], _r["rule"], _r["result"],
                                                             _r["model_value"], _r["required"], _r["note"][:90]))
