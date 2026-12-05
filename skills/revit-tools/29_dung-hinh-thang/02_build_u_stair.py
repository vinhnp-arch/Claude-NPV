# -*- coding: utf-8 -*-
"""
29 Dựng hình thang · 02 Build a U-shape storey stair (CHANGES THE MODEL – dry run first)

Builds ONE component stair between two levels: flight 1, a half landing, flight 2 coming back beside flight 1
(U-shape, office tower stair), and optionally its railings. Never deletes or edits existing elements, never
changes the active view, never saves. All new elements are made in one run = one undo step ("Agent: <title>").

Run through the pyRevit agent (engine CPython):
    script = 'exec(open(r"E:\\AI\\.claude\\skills\\revit-tools\\29_dung-hinh-thang\\02_build_u_stair.py", encoding="utf-8").read(), globals())'
    1. run_modify dry_run=true  -> report (nothing kept)
    2. user OK                  -> run_modify (Revit asks the user to approve: policy "ask")

inputs (mm, names exactly as in the model; read them with 01_read_setup.py):
    base_level, top_level        level names (required)
    base_offset_mm, top_offset_mm  default 0
    stair_type                   stair type name (required; never invented)
    railing_type                 railing type name, or null = no railings
    rule                         "public" (riser ≤ 180, tread ≥ 280) | "housing" (≤ 190 / ≥ 250, TMDV)   default "public"
                                 (QCXDVN 05:2008 Bảng 3.1; user 2026-11-27: most stairs public, TMDV = housing)
    tread_mm                     default = the rule's minimum (280 public / 250 housing); a real step, no nosing
    riser_count                  optional; default = fewest risers that keep riser ≤ rule maximum
    flight1_risers               optional; default = ceil(risers / 2)
    run_width_mm                 default 1260 (1200 clear + 60 handrail strip; Cần xác nhận lại)
    gap_mm                       default 130 (gap between the two flights' structure, CT2-3 1200 + 130 + 1200)
    landing_depth_mm             default = run_width_mm (QCVN 06 Q29: landing not narrower than the flight)
    origin_mm [x, y]             outer corner of the stair at the foot of flight 1, project internal coordinates (required)
    direction_deg                walking direction of flight 1, 0 = +X, 90 = +Y   default 90
    turn                         "left" | "right": side where flight 2 lies, seen walking up flight 1   default "right"
    railing_position             "Treads" | "Stringers"   default "Treads"
    tag                          text written to Comments of the new stair + railings   default "29_dung-hinh-thang"
    allow_overlap                default false: stop when model elements already sit inside the stair box

Gives `result` = {"ok", "plan", "built", "checks", "clashes", "warnings", "time_s"}.
"""
import math
import time

from pyrevit.api import DB

FT = 304.8
RULES = {"public": (180.0, 280.0), "housing": (190.0, 250.0)}   # QCXDVN 05:2008 Bảng 3.1 (max riser, min tread)
T0 = time.time()
inp = globals().get("inputs") or {}
WARN = []
res = {"ok": False, "plan": {}, "built": {}, "checks": [], "clashes": [], "warnings": WARN}


class Stop(Exception):
    pass


def _name(e):
    p = e.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
    if p is not None and p.HasValue:
        return p.AsString()
    return e.Name


def _find_level(name):
    for lv in DB.FilteredElementCollector(doc).OfClass(DB.Level):
        if lv.Name == name:
            return lv
    raise Stop("Level '%s' not found" % name)


def _find_type(cls, name, what):
    names = []
    for t in DB.FilteredElementCollector(doc).OfClass(cls):
        names.append(_name(t))
        if _name(t) == name:
            return t
    raise Stop("%s '%s' not found. In the model: %s" % (what, name, ", ".join(sorted(names))))


def _fp_class():
    """IFailuresPreprocessor that records warnings and lets Revit continue (errors still fail the run)."""
    def pre(self, fa):
        for f in fa.GetFailureMessages():
            sev = str(f.GetSeverity())
            try:
                txt = f.GetDescriptionText()
            except Exception:
                txt = "?"
            WARN.append("Revit %s: %s" % (sev, txt))
        return DB.FailureProcessingResult.Continue
    # unique .NET type name each run (pythonnet cannot define the same type twice in one session)
    return type("AV29FP", (DB.IFailuresPreprocessor,),
                {"__namespace__": "AV29_%d" % int(time.time() * 1000), "PreprocessFailures": pre})


def _set_comments(el, text):
    p = el.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
    if p is not None and not p.IsReadOnly:
        p.Set(text)


def _boxz(el):
    b = el.get_BoundingBox(None)
    return [round(b.Min.Z * FT), round(b.Max.Z * FT)] if b is not None else None


def _check(name, value, required, ok, note=""):
    res["checks"].append({"check": name, "value": value, "required": required,
                          "result": "pass" if ok else "fail", "note": note})


try:
    if doc.IsWorkshared:
        raise Stop("Model is workshared: use a detached copy (the tool never syncs or relinquishes).")

    # ---------- 1. inputs ----------
    base = _find_level(inp["base_level"])
    top = _find_level(inp["top_level"])
    boff = float(inp.get("base_offset_mm") or 0.0)
    toff = float(inp.get("top_offset_mm") or 0.0)
    stype = _find_type(DB.Architecture.StairsType, inp["stair_type"], "Stair type")
    rtype = None
    if inp.get("railing_type"):
        rtype = _find_type(DB.Architecture.RailingType, inp["railing_type"], "Railing type")
    rule = inp.get("rule") or "public"
    if rule not in RULES:
        raise Stop("rule must be 'public' or 'housing'")
    rmax, tmin = RULES[rule]
    T = float(inp.get("tread_mm") or tmin)
    W = float(inp.get("run_width_mm") or 1260.0)
    G = float(inp.get("gap_mm") if inp.get("gap_mm") is not None else 130.0)
    D = float(inp.get("landing_depth_mm") or W)
    if "origin_mm" not in inp:
        raise Stop("origin_mm [x, y] is required (outer corner at the foot of flight 1)")
    ox, oy = float(inp["origin_mm"][0]), float(inp["origin_mm"][1])
    ang = math.radians(float(inp.get("direction_deg") if inp.get("direction_deg") is not None else 90.0))
    turn = (inp.get("turn") or "right").lower()
    tag = inp.get("tag") or "29_dung-hinh-thang"

    # ---------- 2. step arithmetic (riser count from the storey height) ----------
    H = (top.Elevation - base.Elevation) * FT + toff - boff
    if H <= 0:
        raise Stop("Top must be above base (height %.1f mm)" % H)
    n = int(inp.get("riser_count") or math.ceil(H / rmax - 1e-6))
    R = H / n
    # flights: 2 = U-shape (default); 4, 6 … = switchback laps in the same plan (flights stacked over each other)
    nf = int(inp.get("flights") or 2)
    if inp.get("flight_risers"):
        fr = [int(k) for k in inp["flight_risers"]]
    elif nf == 2 and inp.get("flight1_risers"):
        fr = [int(inp["flight1_risers"]), n - int(inp["flight1_risers"])]
    else:
        kf = int(math.ceil(n / float(nf)))
        fr = [kf] * (nf - 1) + [n - kf * (nf - 1)]
    nf = len(fr)
    Lf = [(k - 1) * T for k in fr]
    Lfull = max(Lf)
    if T < tmin:
        raise Stop("Tread %.0f < %.0f (%s rule)" % (T, tmin, rule))
    if R > rmax + 1e-6:
        raise Stop("Riser %.2f > %.0f with %d risers (%s rule): use more risers" % (R, rmax, n, rule))
    if nf < 2:
        raise Stop("At least 2 flights")
    if sum(fr) != n:
        raise Stop("flight_risers %s add up to %d, not %d" % (fr, sum(fr), n))
    if min(fr) < 3:
        raise Stop("Each flight needs at least 3 risers (QCVN 06 Q32): %s" % fr)
    for i in range(nf - 1):
        if abs(Lf[i] - Lfull) > 1e-6:
            raise Stop("Only the last flight may be shorter (flights meet both landings): %s" % fr)
    # type limits must allow the stair, or Revit refuses it
    if stype.MaxRiserHeight * FT + 1e-6 < R:
        raise Stop("Stair type max riser %.0f < %.2f" % (stype.MaxRiserHeight * FT, R))
    if stype.MinTreadDepth * FT - 1e-6 > T:
        raise Stop("Stair type min tread %.0f > %.0f" % (stype.MinTreadDepth * FT, T))
    if stype.MinRunWidth * FT - 1e-6 > W:
        raise Stop("Stair type min run width %.0f > %.0f" % (stype.MinRunWidth * FT, W))

    # ---------- 3. plan geometry (u = along flight 1, v = across toward flight 2) ----------
    ux, uy = math.cos(ang), math.sin(ang)
    if turn == "left":
        vx, vy = -uy, ux
    else:
        vx, vy = uy, -ux

    def P(u, v, z=0.0):
        """plan point in feet from local mm; z in feet"""
        return DB.XYZ((ox + u * ux + v * vx) / FT, (oy + u * uy + v * vy) / FT, z)

    total_w = 2 * W + G
    u0 = D if nf >= 3 else 0.0      # 3+ flights: a second landing at the start end (u 0 … D)
    uN = u0 + Lfull                 # far landing starts here
    total_l = uN + D

    def flight_span(i):
        """(u start, u end, v centre) of flight i"""
        L = Lf[i]
        if i % 2 == 0:
            if i == 0:
                return uN - L, uN, W / 2       # from the floor up to the far landing
            return u0, u0 + L, W / 2           # from the near landing
        return uN, uN - L, W + G + W / 2       # coming back from the far landing

    def landing_span(i):
        """landing after flight i: far end after even flights, near end after odd ones"""
        return (uN, uN + D) if i % 2 == 0 else (u0 - D, u0)

    land_t = 0.0
    try:
        land_t = doc.GetElement(stype.LandingType).Thickness * FT
    except Exception:
        WARN.append("Landing thickness of the type not read: headroom estimate without it")
    corners = [P(0, 0), P(total_l, 0), P(total_l, total_w), P(0, total_w)]
    res["plan"] = {
        "storey": "%s → %s" % (base.Name, top.Name), "height_mm": round(H, 1),
        "risers": n, "riser_mm": round(R, 2), "tread_mm": T, "rule": rule,
        "flights": "%s risers (%s treads)" % (" + ".join(str(k) for k in fr), " + ".join(str(k - 1) for k in fr)),
        "flight_lengths_mm": [round(x) for x in Lf], "run_width_mm": W, "gap_mm": G,
        "landings": nf - 1, "landing_mm": [round(D), round(total_w)], "footprint_mm": [round(total_l), round(total_w)],
        "corners_mm": [[round(c.X * FT), round(c.Y * FT)] for c in corners],
        "stair_type": _name(stype), "railing_type": _name(rtype) if rtype else None, "tag": tag,
        "2R+T_mm": round(2 * R + T, 1)}

    # ---------- 4. guards: re-run and things already in the way (never delete) ----------
    zb = base.Elevation + boff / FT
    zt = top.Elevation + toff / FT
    xs = [c.X for c in corners]
    ys = [c.Y for c in corners]
    outline = DB.Outline(DB.XYZ(min(xs), min(ys), zb + 50 / FT), DB.XYZ(max(xs), max(ys), zt - 50 / FT))
    bbf = DB.BoundingBoxIntersectsFilter(outline)
    # a stair below that arrives at this base level (stacked storey stair) is not a clash: its railings and
    # its own box reach up past the floor (learnt TEST PROJECT 2026-11-27, stair Tầng 2 → 3 on Tầng 1 → 2)
    below = set()
    below_stairs = []
    for s in DB.FilteredElementCollector(doc).OfClass(DB.Architecture.Stairs):
        sb = s.get_BoundingBox(None)
        if sb is None or sb.Max.X < min(xs) or sb.Min.X > max(xs) or sb.Max.Y < min(ys) or sb.Min.Y > max(ys):
            continue    # only stairs under this stair's plan box
        if abs(s.TopElevation - zb) * FT < 1.0:
            below_stairs.append(s.Id.Value)
            for did in s.GetDependentElements(None):
                below.add(did.Value)
            below.add(s.Id.Value)
    if below_stairs:
        # railings hosted on the stair below (or its runs / landings) + their top rails, handrails, extension lines
        for ra in DB.FilteredElementCollector(doc).OfClass(DB.Architecture.Railing):
            if ra.HostId.Value in below or ra.HostId.Value in below_stairs:
                for did in ra.GetDependentElements(None):
                    below.add(did.Value)
                below.add(ra.Id.Value)
    res["stacked_on"] = below_stairs
    for e in DB.FilteredElementCollector(doc).WherePasses(bbf).WhereElementIsNotElementType():
        cat = e.Category
        if cat is None or cat.CategoryType != DB.CategoryType.Model or e.ViewSpecific:
            continue
        if cat.Id.Value in (int(DB.BuiltInCategory.OST_Levels), int(DB.BuiltInCategory.OST_Grids),
                            int(DB.BuiltInCategory.OST_Cameras)):
            continue
        if e.Id.Value in below:
            continue
        if isinstance(e, DB.Architecture.Railing) and e.HostId.Value in below:
            continue
        cm = e.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        res["clashes"].append({"id": e.Id.Value, "category": cat.Name, "name": e.Name,
                               "comments": cm.AsString() if cm is not None and cm.HasValue else None})
    if res["clashes"] and not inp.get("allow_overlap"):
        raise Stop("%d model elements already inside the stair box (re-run or wrong spot?). Nothing built. "
                   "Move origin_mm, or set allow_overlap after checking them." % len(res["clashes"]))

    # ---------- 5. build: stair + runs + landing in one StairsEditScope ----------
    FP = _fp_class()
    scope = DB.StairsEditScope(doc, "AV 29 stair")
    sid = scope.Start(base.Id, top.Id)
    t = DB.Transaction(doc, "AV 29 stair runs")
    t.Start()
    st = doc.GetElement(sid)
    if st.GetTypeId() != stype.Id:
        st.ChangeTypeId(stype.Id)
    if boff:
        st.get_Parameter(DB.BuiltInParameter.STAIRS_BASE_OFFSET).Set(boff / FT)
    if toff:
        st.get_Parameter(DB.BuiltInParameter.STAIRS_TOP_OFFSET).Set(toff / FT)
    st.DesiredRisersNumber = n
    st.ActualTreadDepth = T / FT
    # Run path lines sit at the MODEL height (absolute z): a line at z = 0 fails when the base level is not at 0
    # ("not a valid location path", TEST PROJECT Tầng 2, 2026-11-27). Run / landing BaseElevation and TopElevation
    # read back relative to the stair base.
    z_rel = 0.0                     # relative to the stair base
    for i in range(nf):
        ua, ub, vm = flight_span(i)
        za = zb + z_rel             # absolute height of this flight's foot
        run = DB.Architecture.StairsRun.CreateStraightRun(
            doc, sid, DB.Line.CreateBound(P(ua, vm, za), P(ub, vm, za)), DB.Architecture.StairsRunJustification.Center)
        run.ActualRunWidth = W / FT
        z_rel = run.TopElevation
        if i < nf - 1:
            la, lb = landing_span(i)
            za = zb + z_rel
            loop = DB.CurveLoop()
            lc = [P(la, 0, za), P(lb, 0, za), P(lb, total_w, za), P(la, total_w, za)]
            for j in range(4):
                loop.Append(DB.Line.CreateBound(lc[j], lc[(j + 1) % 4]))
            DB.Architecture.StairsLanding.CreateSketchedLanding(doc, sid, loop, z_rel)
    t.Commit()
    scope.Commit(FP())

    # ---------- 6. railings + tag (second transaction; the agent keeps the whole run as one undo) ----------
    t2 = DB.Transaction(doc, "AV 29 railings + tag")
    t2.Start()
    rail_ids = []
    st = doc.GetElement(sid)
    # Revit adds railings by itself when the stair edit scope commits (learnt on TEST PROJECT 2026-11-27,
    # Railing.Create then refuses: "already has associated railings"). Adopt those: they are new elements of
    # this run, so setting their type is not "editing existing elements".
    auto = list(st.GetAssociatedRailings())
    if auto:
        for rid in auto:
            rail_ids.append(rid)
            ra = doc.GetElement(rid)
            if rtype is not None and ra.GetTypeId() != rtype.Id:
                ra.ChangeTypeId(rtype.Id)
        if rtype is None:
            WARN.append("Revit added %d railings automatically although railing_type is empty (kept, not deleted)." % len(auto))
    elif rtype is not None:
        pos = getattr(DB.Architecture.RailingPlacementPosition, inp.get("railing_position") or "Treads")
        for rid in DB.Architecture.Railing.Create(doc, sid, rtype.Id, pos):
            rail_ids.append(rid)
    res["railings_auto"] = len(auto)
    _set_comments(st, tag)
    for rid in rail_ids:
        _set_comments(doc.GetElement(rid), tag)
    t2.Commit()

    # ---------- 7. read back + checks ----------
    st = doc.GetElement(sid)
    runs = []
    for rid in st.GetStairsRuns():
        r = doc.GetElement(rid)
        runs.append({"id": rid.Value, "risers": r.ActualRisersNumber, "treads": r.ActualTreadsNumber,
                     "width_mm": round(r.ActualRunWidth * FT, 1),
                     "base_mm": round(r.BaseElevation * FT, 1), "top_mm": round(r.TopElevation * FT, 1)})
    lands = []
    for lid in st.GetStairsLandings():
        la = doc.GetElement(lid)
        lands.append({"id": lid.Value, "base_mm": round(la.BaseElevation * FT, 1), "box_z_mm": _boxz(la),
                      "thickness_mm": round(la.Thickness * FT, 1)})
    rails = []
    for rid in rail_ids:
        ra = doc.GetElement(rid)
        rt = doc.GetElement(ra.GetTypeId())
        length = 0.0
        for c in ra.GetPath():
            length += c.Length
        rails.append({"id": rid.Value, "type": _name(rt), "top_rail_mm": round(rt.TopRailHeight * FT, 1),
                      "path_length_mm": round(length * FT)})
    res["built"] = {"stair_id": sid.Value, "type": _name(doc.GetElement(st.GetTypeId())),
                    "risers": st.ActualRisersNumber, "riser_mm": round(st.ActualRiserHeight * FT, 2),
                    "tread_mm": round(st.ActualTreadDepth * FT, 1), "height_mm": round(st.Height * FT, 1),
                    "base_elev_mm": round(st.BaseElevation * FT, 1), "top_elev_mm": round(st.TopElevation * FT, 1),
                    "box_z_mm": _boxz(st),
                    "runs": runs, "landings": lands, "railings": rails,
                    "new_element_count": 1 + len(runs) + len(lands) + len(rails)}
    _check("risers", st.ActualRisersNumber, n, st.ActualRisersNumber == n)
    _check("riser height (%s ≤ %.0f)" % (rule, rmax), round(st.ActualRiserHeight * FT, 2), "≤ %.0f" % rmax,
           st.ActualRiserHeight * FT <= rmax + 1e-6)
    _check("tread (%s ≥ %.0f)" % (rule, tmin), round(st.ActualTreadDepth * FT, 1), "≥ %.0f" % tmin,
           st.ActualTreadDepth * FT >= tmin - 1e-6)
    _check("stair top = top level + offset", round(st.TopElevation * FT, 1), round(zt * FT, 1),
           abs(st.TopElevation - zt) * FT < 1.0)
    _check("runs + landings", "%d + %d" % (len(runs), len(lands)), "%d + %d" % (nf, nf - 1),
           len(runs) == nf and len(lands) == nf - 1)
    rs = sorted(runs, key=lambda r: r["base_mm"])
    got = [r["risers"] for r in rs]
    _check("flight risers", " + ".join(str(k) for k in got), " + ".join(str(k) for k in fr), got == fr)
    _check("run widths", " / ".join(str(r["width_mm"]) for r in rs), W, all(abs(r["width_mm"] - W) < 1 for r in rs))
    if nf >= 3:
        # flights / landings stacked in plan: vertical gap minus the landing thickness (approx., waist not modelled)
        gaps = []
        for i in range(nf - 2):
            gaps.append((fr[i] + fr[i + 1]) * R)
        head = min(gaps) - land_t
        _check("headroom ≈ (QCXDVN 05 3.4.1.3)", round(head), "≥ 2000", head >= 2000,
               "stacked gap %d − landing %d; approximate (flight waist not subtracted)" % (round(min(gaps)), round(land_t)))
    _check("2R + T (QCXDVN 05 3.4.1.1)", round(2 * R + T, 1), "550–700", 550 <= 2 * R + T <= 700)
    if rtype is not None:
        _check("railings made", len(rails), "≥ 1", len(rails) >= 1)
    res["ok"] = all(c["result"] == "pass" for c in res["checks"])
except Stop as ex:
    res["error"] = str(ex)
except Exception as ex:
    import traceback
    res["error"] = "%s: %s" % (type(ex).__name__, ex)
    res["trace"] = traceback.format_exc()[-1500:]
finally:
    # never leave a transaction / edit scope open: roll back whatever did not finish
    for _name_t in ("t2", "t"):
        _t = globals().get(_name_t)
        try:
            if _t is not None and _t.GetStatus() == DB.TransactionStatus.Started:
                _t.RollBack()
        except Exception:
            pass
    _s = globals().get("scope")
    try:
        if _s is not None and _s.IsActive():
            _s.Cancel()
    except Exception:
        pass

res["time_s"] = round(time.time() - T0, 2)
result = res
