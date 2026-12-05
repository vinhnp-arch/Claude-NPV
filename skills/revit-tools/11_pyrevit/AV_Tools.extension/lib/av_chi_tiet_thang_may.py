# -*- coding: utf-8 -*-
"""Chi tiết thang máy: views around one placed lift door surround (av_tm_family), like sheet A.07.0C.

Per lift door: plan callout MẶT CẮT 1-1 (1:25), section MẶT CẮT 2-2 through the opening centre (1:25),
elevation from the lobby (1:25), and the detail callouts at the DWG scales:
  TM  (typical / fire lift): CHI TIẾT KHUÔN CỬA (elevation, 1:10), CHI TIẾT (head, 1:10), CHI TIẾT 1 (jamb, 1:10)
  TMR (garbage lift):        CHI TIẾT 1 (jamb, 1:5), CHI TIẾT 2 (head, 1:5)
Callout windows are the DWG viewport windows in family coordinates (22_chi-tiet-thang-may/02_sizes-from-dwg.md),
moved with the user's sizes. Views whose company template locks another scale get no template (scale + Fine set
here), the same rule as Dàn trang. v1 limits: walls parallel to the project axes only (callouts are axis-aligned).
Python 2/3. Everything inside the caller's transaction.
"""
try:
    from pyrevit.api import DB
except ImportError:
    try:
        from pyrevit import DB
    except ImportError:
        DB = None

MM = 1.0 / 304.8
VFT = {"plan": u"6.1 MatBangThangMay", "section": u"6.2 MatCatThangMay",
       "elevation": u"2.4.1 Mặt Đứng Chi Tiết Thang Máy", "detail": u"Detail"}

# titles as on A.07.0C
TITLES = {
    "TM": {"elev": u"CHI TIẾT MẶT ĐỨNG ĐIỂN HÌNH THANG MÁY", "plan": u"MẶT CẮT 1-1", "side": u"MẶT CẮT 2-2",
           "d_elev": u"CHI TIẾT KHUÔN CỬA THANG MÁY", "d_side": u"CHI TIẾT", "d_plan": u"CHI TIẾT 1"},
    "TMR": {"elev": u"CHI TIẾT MẶT ĐỨNG ĐIỂN HÌNH THANG MÁY RÁC", "plan": u"MẶT CẮT 1-1", "side": u"MẶT CẮT 2-2",
            "d_side": u"CHI TIẾT 2", "d_plan": u"CHI TIẾT 1"},
    # style 150TH, titles as on A-07.00 (CT05 "CHI TIẾT ỐP CỬA THANG MÁY": a view name can't hold ':')
    "150TH": {"elev": u"MẶT ĐỨNG CỬA THANG MÁY ĐIỂN HÌNH", "plan": u"MẶT BẰNG THANG MÁY ĐIỂN HÌNH",
              "side": u"MẶT CẮT 01", "d_plan": u"CHI TIẾT ỐP CỬA THANG MÁY"},
    "150TH_T1": {"elev": u"MẶT ĐỨNG CỬA THANG MÁY ĐIỂN HÌNH - TẦNG 1", "plan": u"MẶT BẰNG THANG MÁY TẦNG 1",
                 "side": u"MẶT CẮT 02", "d_elev": u"CHI TIẾT 07", "d_side": u"CHI TIẾT 08",
                 "d_plan": u"CHI TIẾT ỐP CỬA THANG MÁY"},
}
# main view scales per style (A.07.0C: all 1:25; A-07.00: plan 1:25, elevation + sections 1:20). A company template
# is kept only where its scale matches (6.1 / 6.2 are 1:25).
MAIN_SCALES = {"150TH": {"plan": 25, "side": 20, "elev": 20}, "150TH_T1": {"plan": 25, "side": 20, "elev": 20}}


def main_scale(lift, key):
    return MAIN_SCALES.get(lift, {}).get(key, MAIN_SCALE)
# detail windows in family coords relative to the sizes (mm): plan (X0, X1, Z0, Z1), side (Z0, Z1, Y0, Y1),
# elev (X0, X1, Y0, Y1). 'o' = opening_w / 2, 't' = wall_t, 'top', 'dt' = ffl + door_h
DETAILS = {
    "TM": {"d_side": (10, lambda s: (-s["wall_t"] - 115, 90, s["top"] - 590, s["top"] + 30)),
           "d_plan": (10, lambda s: (s["opening_w"] / 2.0 - 195, s["opening_w"] / 2.0 + 150, -s["wall_t"] - 110, 65)),
           "d_elev": (10, lambda s: (-s["opening_w"] / 2.0 - 50, s["opening_w"] / 2.0 + 50,
                                     s["ffl"] + s["door_h"] - 40, s["top"] + 90))},
    "TMR": {"d_side": (5, lambda s: (-s["wall_t"] - 90, 85, s["top"] - 375, s["top"] + 120)),
            "d_plan": (5, lambda s: (-s["opening_w"] / 2.0 - 45, -s["opening_w"] / 2.0 + 200, -s["wall_t"] - 65, 105))},
    # A-07.00: CT05 jamb in plan 1:5 (whole wall depth), CT07 perforated panel 1:10, CT08 head 1:10
    "150TH": {"d_plan": (5, lambda s: (s["opening_w"] / 2.0 - 200, s["opening_w"] / 2.0 + 80, -s["wall_t"] - 80, 110))},
    "150TH_T1": {"d_elev": (10, lambda s: (-s["opening_w"] / 2.0 - 50, s["opening_w"] / 2.0 + 50,
                                           s["ffl"] + s["door_h"] + 150, s["top"] + 50)),
                 "d_side": (10, lambda s: (-s["wall_t"] - 40, 150, s["ffl"] + s["door_h"] - 30, s["top"] + 60)),
                 "d_plan": (5, lambda s: (s["opening_w"] / 2.0 - 200, s["opening_w"] / 2.0 + 80,
                                          -s["wall_t"] - 80, 110))},
}
MAIN_SCALE = 25
ELEV_TOP_MM = 250     # elevation crop above the top line
SIDE_TOP_MM = 150     # section 2-2 extent above the top line (inside the elevation crop)


def _vfts(doc):
    out = {}
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType):
        out[v.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString()] = v
    return out


def _frame(inst, sizes):
    """Origin (top line, opening centre, on the face) + unit axes X (right), Y (up), Z (to the lobby), SFL z."""
    tr = inst.GetTransform()
    o = tr.Origin
    return {"O": o, "X": tr.BasisX, "Y": tr.BasisY, "Z": tr.BasisZ, "sfl": o.Z - sizes["top"] * MM}


def _pt(f, x=0.0, y_sfl=0.0, z=0.0):
    """Model point from family coords with Y measured from SFL (mm)."""
    o = f["O"]
    base = DB.XYZ(o.X, o.Y, f["sfl"])
    return base + f["X"].Multiply(x * MM) + f["Y"].Multiply(y_sfl * MM) + f["Z"].Multiply(z * MM)


def _unique(doc, name):
    names = set(v.Name for v in DB.FilteredElementCollector(doc).OfClass(DB.View))
    if name not in names:
        return name
    i = 2
    while "%s (%d)" % (name, i) in names:
        i += 1
    return "%s (%d)" % (name, i)


def _setup(doc, v, name, title, scale, keep_template, notes):
    v.Name = _unique(doc, name)
    p = v.get_Parameter(DB.BuiltInParameter.VIEW_DESCRIPTION)
    if p and not p.IsReadOnly:
        p.Set(title)
    if v.ViewTemplateId != DB.ElementId.InvalidElementId:
        if keep_template:
            tpl = doc.GetElement(v.ViewTemplateId)
            if tpl is not None and tpl.Scale != scale:
                notes.append("%s: template %s is 1:%d, not 1:%d" % (v.Name, tpl.Name, tpl.Scale, scale))
            return
        v.ViewTemplateId = DB.ElementId.InvalidElementId
    try:
        if v.Scale != scale:
            v.Scale = scale
        v.DetailLevel = DB.ViewDetailLevel.Fine
    except Exception as e:
        notes.append("%s: scale / detail locked by its template (%s)" % (v.Name, e))


def _crop_to(v, pts, margin_mm=0.0):
    """Set the crop box of a section / elevation / detail view to cover model points (in the view's plane)."""
    cb = v.CropBox
    inv = cb.Transform.Inverse
    loc = [inv.OfPoint(p) for p in pts]
    xs = [p.X for p in loc]
    ys = [p.Y for p in loc]
    m = margin_mm * MM
    cb.Min = DB.XYZ(min(xs) - m, min(ys) - m, cb.Min.Z)
    cb.Max = DB.XYZ(max(xs) + m, max(ys) + m, cb.Max.Z)
    v.CropBox = cb
    v.CropBoxActive = True
    v.CropBoxVisible = False


def crop_main(views, f, sizes):
    """Crops of the three 1:25 views close to the DWG viewports (VP11 elevation ±760, VP10 section -580..+290,
    VP12 plan lobby side ~200), with room left for the dimensions and level marks. Inside a transaction."""
    ow, wt = sizes["opening_w"], sizes["wall_t"]
    sw = sizes.get("shaft_w", 2300.0)
    sd = sizes.get("shaft_d", sw)
    so = sizes.get("shaft_offset", 0.0)
    if "elev" in views:
        _crop_to(views["elev"], [_pt(f, -ow / 2.0 - CROP_ELEV_SIDE, -150, 0),
                                 _pt(f, ow / 2.0 + CROP_ELEV_SIDE, sizes["top"] + ELEV_TOP_MM, 0)])
    if "side" in views:
        _crop_to(views["side"], [_pt(f, 0, -100, -(wt + 280)), _pt(f, 0, sizes["top"] + SIDE_TOP_MM, 290)])
    if "plan" in views:
        _crop_to(views["plan"], [_pt(f, so - sw / 2.0 - wt - 150, 0, -(2 * wt + sd + 150)),
                                 _pt(f, so + sw / 2.0 + wt + 150, 0, 250)])


CROP_ELEV_SIDE = 250.0


def host_plan(doc, level_id):
    best = None
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        if v.IsTemplate or v.ViewType != DB.ViewType.FloorPlan or v.GenLevel is None:
            continue
        if v.GenLevel.Id != level_id:
            continue
        try:
            if v.GetCalloutParentId() != DB.ElementId.InvalidElementId:
                continue
        except Exception:
            pass
        if best is None or _iv(v.Id) < _iv(best.Id):
            best = v
    return best


def _iv(i):
    return i.Value if hasattr(i, "Value") else i.IntegerValue


def make_views(doc, inst, lift, sizes, label, opts=None):
    """Create the views for one placed surround. Returns {key: view} + 'notes'. Inside a transaction."""
    opts = opts or {}
    notes = []
    f = _frame(inst, sizes)
    vf = _vfts(doc)
    t = TITLES[lift]
    level_id = inst.Host.LevelId if inst.Host is not None else inst.LevelId
    plan_parent = doc.GetElement(DB.ElementId(opts["plan_id"])) if opts.get("plan_id") else host_plan(doc, level_id)
    if plan_parent is None:
        raise ValueError("no floor plan for the lift's level")
    ow, wt = sizes["opening_w"], sizes["wall_t"]
    sw = sizes.get("shaft_w", 2300.0)
    sd = sizes.get("shaft_d", sw)
    so = sizes.get("shaft_offset", 0.0)        # shaft centre along X from the opening centre
    views = {}

    # --- plan callout MẶT CẮT 1-1 (whole shaft + 600 of lobby), template kept (1:25)
    xa, xb = so - sw / 2.0 - wt - 300, so + sw / 2.0 + wt + 300
    za, zb = -(2 * wt + sd + 300), 700
    p1, p2 = _pt(f, xa, 1200, za), _pt(f, xb, 1200, zb)
    c1 = DB.XYZ(min(p1.X, p2.X), min(p1.Y, p2.Y), p1.Z)
    c2 = DB.XYZ(max(p1.X, p2.X), max(p1.Y, p2.Y), p1.Z)
    pv = DB.ViewSection.CreateCallout(doc, plan_parent.Id, vf[VFT["plan"]].Id, c1, c2)
    sc = main_scale(lift, "plan")
    _setup(doc, pv, u"%s - %s" % (label, t["plan"]), t["plan"], sc, sc == MAIN_SCALE, notes)
    views["plan"] = pv

    # --- section MẶT CẮT 2-2 through the opening centre, looking along family X (lobby on the right)
    bb = DB.BoundingBoxXYZ()
    tf = DB.Transform.Identity
    tf.Origin = _pt(f, 0, 0, 0)
    tf.BasisX = f["Z"].Negate()
    tf.BasisY = DB.XYZ.BasisZ
    tf.BasisZ = f["X"]
    bb.Transform = tf
    # vertical extent inside the elevation crop (-150 .. top + 250): the section line drawn in the elevation
    # would otherwise run past the crop and stretch the elevation's viewport box on the sheet
    bb.Min = DB.XYZ(-700 * MM, -100 * MM, -50 * MM)
    bb.Max = DB.XYZ((wt + 500) * MM, (sizes["top"] + SIDE_TOP_MM) * MM, 400 * MM)
    sv = DB.ViewSection.CreateSection(doc, vf[VFT["section"]].Id, bb)
    sc = main_scale(lift, "side")
    _setup(doc, sv, u"%s - %s" % (label, t["side"]), t["side"], sc, sc == MAIN_SCALE, notes)
    views["side"] = sv

    # --- elevation from the lobby, 1:25 (template 2.4.1 is 1:50 -> no template)
    n = f["Z"]
    look = n.Negate()
    slot = None
    for i, d in ((0, DB.XYZ(-1, 0, 0)), (1, DB.XYZ(0, 1, 0)), (2, DB.XYZ(1, 0, 0)), (3, DB.XYZ(0, -1, 0))):
        if look.DotProduct(d) > 0.99:
            slot = i
    if slot is None:
        notes.append("elevation skipped: wall not parallel to the project axes (v1)")
    else:
        mk_pt = _pt(f, 0, 0, 500)          # inside the plan callout's crop (lobby side 700)
        sc = main_scale(lift, "elev")
        mk = DB.ElevationMarker.CreateElevationMarker(doc, vf[VFT["elevation"]].Id, mk_pt, sc)
        ev = mk.CreateElevation(doc, plan_parent.Id, slot)
        _setup(doc, ev, u"%s - %s" % (label, t["elev"]), t["elev"], sc, False, notes)
        try:
            ev.get_Parameter(DB.BuiltInParameter.VIEWER_BOUND_OFFSET_FAR).Set(1700 * MM)
        except Exception:
            pass
        _crop_to(ev, [_pt(f, -ow / 2.0 - 450, -150, 0), _pt(f, ow / 2.0 + 450, sizes["top"] + ELEV_TOP_MM, 0)])
        views["elev"] = ev

    # --- detail callouts
    for key, (scale, win) in DETAILS[lift].items():
        a0, a1, b0, b1 = win(sizes)
        if key == "d_plan":
            q1, q2 = _pt(f, a0, 1200, b0), _pt(f, a1, 1200, b1)
            c1 = DB.XYZ(min(q1.X, q2.X), min(q1.Y, q2.Y), q1.Z)
            c2 = DB.XYZ(max(q1.X, q2.X), max(q1.Y, q2.Y), q1.Z)
            dv = DB.ViewSection.CreateCallout(doc, pv.Id, vf[VFT["plan"]].Id, c1, c2)
        elif key == "d_side":
            q1, q2 = _pt(f, 0, b0, a0), _pt(f, 0, b1, a1)
            dv = DB.ViewSection.CreateCallout(doc, sv.Id, vf[VFT["detail"]].Id, q1, q2)
        else:
            if "elev" not in views:
                continue
            q1, q2 = _pt(f, a0, b0, 0), _pt(f, a1, b1, 0)
            dv = DB.ViewSection.CreateCallout(doc, views["elev"].Id, vf[VFT["detail"]].Id, q1, q2)
        _setup(doc, dv, u"%s - %s" % (label, t[key]), t[key], scale, False, notes)
        views[key] = dv
    crop_main(views, f, sizes)
    for v in views.values():
        hide = [DB.ElementId(i) for i in opts.get("hide_ids", [])]
        if hide:
            try:
                v.HideElements(_ids(hide))
            except Exception:
                pass
    views["notes"] = notes
    return views


SHEET_ORDER = ("elev", "plan", "side", "d_elev", "d_side", "d_plan")
ANNO_CROP_MM = 18.0      # room for dimensions / level marks outside the drawing (marks of other views are hidden)
# marks each view keeps (keys of the same lift door); everything else (grids, other views' marks) is hidden,
# because datums and view marks run past the crop and stretch the viewport box on the sheet
KEEP_MARKS = {"elev": ("side", "d_elev"), "plan": ("side", "d_plan"), "side": ("d_side",),
              "d_elev": (), "d_side": (), "d_plan": ()}
MARK_CATS = ("OST_Viewers", "OST_Elev", "OST_Callouts", "OST_Sections", "OST_Grids", "OST_Levels")


def key_of(lift, view_name):
    """make_views key of a view from its name '<label> - <title>' (None if not a tool view)."""
    title = view_name.split(" - ", 1)[-1]
    for k, t in TITLES[lift].items():
        if t == title:
            return k
    return None


def tidy_marks(doc, views):
    """views = {key: view} of ONE lift door. Hide grids / levels and every view mark not in KEEP_MARKS.
    Hiding only (nothing deleted). Inside a transaction. Returns the number hidden."""
    from System.Collections.Generic import List
    cats = set()
    for c in MARK_CATS:
        try:
            cats.add(int(getattr(DB.BuiltInCategory, c)))
        except Exception:
            pass
    names = dict((k, v.Name) for k, v in views.items())
    marks = []
    for e in DB.FilteredElementCollector(doc).WhereElementIsNotElementType():
        c = e.Category
        if c is None or _iv(c.Id) not in cats:
            continue
        p = e.get_Parameter(DB.BuiltInParameter.VIEW_NAME)
        marks.append((e, p.AsString() if p else None))
    n = 0
    for k, v in views.items():
        keep = set(names[x] for x in KEEP_MARKS.get(k, ()) if x in names)
        ids = List[DB.ElementId]()
        for e, vn in marks:
            if vn in keep:
                continue
            try:
                if e.CanBeHidden(v) and not e.IsHidden(v):
                    ids.Add(e.Id)
            except Exception:
                pass
        if ids.Count:
            try:
                v.HideElements(ids)
                n += ids.Count
            except Exception:
                pass
    return n


def _box_mm(vp):
    o = vp.GetBoxOutline()
    return (o.MinimumPoint.X / MM, o.MinimumPoint.Y / MM, o.MaximumPoint.X / MM, o.MaximumPoint.Y / MM)


def make_sheet(doc, bands, tb_type_id, area, number, name, gap=12.0):
    """One sheet like A.07.0C. bands = [[(key, view), ...], ...] top to bottom (one band per lift door,
    keys from make_views).
    area = drawing area [L, B, R, T] mm (av_dan_trang.titleblock_area). Main views left to right, detail views
    stacked in columns on the right of each band. Inside a transaction. Returns (sheet, report)."""
    sh = DB.ViewSheet.Create(doc, tb_type_id)
    sh.SheetNumber = number
    sh.Name = name
    L, B, R, T = area
    rep = {"overflow": [], "placed": 0, "hidden_marks": 0}
    placed = []
    for bi, views in enumerate(bands):
        prepare_views(doc, views, rep)
        doc.Regenerate()
        vps = []
        for key, v in views:
            vp = DB.Viewport.Create(doc, sh.Id, v.Id, DB.XYZ((L + R) / 2.0 * MM, (T + B) / 2.0 * MM, 0))
            vps.append((key, vp))
        placed.append(vps)
        rep["placed"] += len(vps)
    doc.Regenerate()
    arrange(placed, area, rep, gap)
    return sh, rep


def prepare_views(doc, views, rep):
    """Annotation crop on (small offsets) + tidy_marks, for the views of one lift door [(key, view)]."""
    rep["hidden_marks"] = rep.get("hidden_marks", 0) + tidy_marks(doc, dict(views))
    for key, v in views:
        try:
            v.CropBoxActive = True
            p = v.get_Parameter(DB.BuiltInParameter.VIEWER_ANNOTATION_CROP_ACTIVE)
            if p and not p.IsReadOnly:
                p.Set(1)
            m = v.GetCropRegionShapeManager()
            if m.CanHaveAnnotationCrop:
                off = ANNO_CROP_MM * MM
                m.LeftAnnotationCropOffset = off
                m.RightAnnotationCropOffset = off
                m.TopAnnotationCropOffset = off
                m.BottomAnnotationCropOffset = off
        except Exception as e:
            rep.setdefault("anno_crop", []).append("%s: %s" % (v.Name, e))


def arrange(bands_vps, area, rep, gap=12.0, reserve_right=0.0, strip_used=None, mains_top=False):
    """Lay out viewports: one horizontal band per lift door (top to bottom), main views (elev, plan, side)
    left to right, detail views stacked in columns on the right. bands_vps = [[(key, viewport)], ...].
    reserve_right: paper width kept free on the right of every band (the note list). rep['bands'] =
    [[left, bottom, right, top] of each band] in sheet mm."""
    L, B, R, T = area
    R = R - reserve_right
    band_h = (T - B) / float(max(1, len(bands_vps)))
    rep["bands"] = [[L, T - (i + 1) * band_h, R, T - i * band_h] for i in range(len(bands_vps))]
    for bi, vps in enumerate(bands_vps):
        top = T - bi * band_h
        bot = top - band_h
        vps = sorted(vps, key=lambda kv: SHEET_ORDER.index(kv[0]) if kv[0] in SHEET_ORDER else 99)
        mains = [(k, vp) for k, vp in vps if k in ("elev", "plan", "side")]
        dets = [(k, vp) for k, vp in vps if k not in ("elev", "plan", "side")]
        for k, vp in vps:
            b = _box_mm(vp)
            rep.setdefault("boxes", []).append("%d %s %.0fx%.0f" % (bi + 1, k, b[2] - b[0], b[3] - b[1]))
        # 1. columns: each main view is a column; detail views are stacked top-down into columns
        cols = []                              # [width, [(vp, box w, box h)], is_main]
        for k, vp in mains:
            b = _box_mm(vp)
            cols.append([_foot_w(vp, b), [(vp, b[2] - b[0], b[3] - b[1])], True])
        cur, used = None, 0.0
        for k, vp in dets:
            b = _box_mm(vp)
            w, h = b[2] - b[0], b[3] - b[1]
            if cur is None or used + h + TITLE_BAND_MM > (top - bot) - gap:
                cur = [0.0, [], False]
                cols.append(cur)
                used = 0.0
            cur[0] = max(cur[0], _foot_w(vp, b))
            cur[1].append((vp, w, h))
            used += h + TITLE_BAND_MM + STACK_GAP_MM
        # 1b. a detail column that doesn't fit goes into the reserved strip on the right, under the note list
        strip = []
        while reserve_right > 0 and len(cols) > 1 and not cols[-1][2] and \
                sum(c[0] for c in cols) + gap * (len(cols) + 1) > (R - L) + 0.5:
            strip.insert(0, cols.pop())
        sy = top - (strip_used[bi] if strip_used and bi < len(strip_used) else 0.0) - gap
        for wcol, items, is_main in strip:
            for vp, w, h in items:
                if sy - h < bot + TITLE_BAND_MM or w > reserve_right - 5.0:
                    rep["overflow"].append("band %d: %s does not fit the strip" % (bi + 1, vp.Id))
                c = vp.GetBoxCenter()
                vp.SetBoxCenter(DB.XYZ((R + 5.0 + w / 2.0) * MM, (sy - h / 2.0) * MM, c.Z))
                sy -= h + TITLE_BAND_MM + STACK_GAP_MM
        # 2. spread the spare width evenly between the columns (justify), never below `gap`
        total = sum(c[0] for c in cols)
        spare = (R - L) - total
        g = max(gap, spare / float(len(cols) + 1)) if cols else gap
        if total + g * (len(cols) + 1) > (R - L) + 0.5:
            rep["overflow"].append("band %d is %.0f mm too wide" % (bi + 1, total + g * (len(cols) + 1) - (R - L)))
        x = L + g
        cy = (bot + top) / 2.0 + TITLE_BAND_MM / 2.0     # titles sit under the boxes
        for wcol, items, is_main in cols:
            if is_main:
                vp, w, h = items[0]
                c = vp.GetBoxCenter()
                yc = (top - gap - h / 2.0) if mains_top else cy      # top-aligned: free room under the views
                vp.SetBoxCenter(DB.XYZ((x + w / 2.0) * MM, yc * MM, c.Z))
            else:
                hh = sum(it[2] for it in items) + (TITLE_BAND_MM + STACK_GAP_MM) * (len(items) - 1)
                y = cy + hh / 2.0
                for vp, w, h in items:
                    c = vp.GetBoxCenter()
                    vp.SetBoxCenter(DB.XYZ((x + w / 2.0) * MM, (y - h / 2.0) * MM, c.Z))
                    y -= h + TITLE_BAND_MM + STACK_GAP_MM
            x += wcol + g
        for k, vp in vps:
            std_title(vp)


TITLE_BAND_MM = 8.0      # room under a view for its title
STACK_GAP_MM = 4.0       # between stacked detail views (title band included above)


def _foot_w(vp, box):
    """Width of a viewport with its standard title (title at x + 3 mm)."""
    try:
        o = vp.GetLabelOutline()
        lw = (o.MaximumPoint.X - o.MinimumPoint.X) / MM
    except Exception:
        lw = 0.0
    return max(box[2] - box[0], 3.0 + lw)


def std_title(vp):
    """Title bottom-left under the view: Sắp xếp trang's standard place, LabelOffset (3, -(h + 1)) mm
    with h = title height (av_sap_xep_trang, user rule 2026-11-05)."""
    try:
        o = vp.GetLabelOutline()
        h = (o.MaximumPoint.Y - o.MinimumPoint.Y) / MM
        if h > 0.5:
            vp.LabelOffset = DB.XYZ(3.0 * MM, -(h + 1.0) * MM, 0)
    except Exception:
        pass



def _ids(lst):
    from System.Collections.Generic import List
    col = List[DB.ElementId]()
    for i in lst:
        col.Add(i)
    return col
