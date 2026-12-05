# -*- coding: utf-8 -*-
"""Chi tiết thang máy: annotation of the lift door views made by av_chi_tiet_thang_may.

- Dimensions: the DWG's chains (av_tm_family.DIM_CHAINS) on the family's named reference planes.
- Level marks SFL / FFL / CH: the template has no level-mark family, so a small symbol of detail lines + text
  (`Cần xác nhận lại`: swap for the office family when there is one). Values from the sizes.
- Numbered notes 1-9: boxed number + leader at the DWG's places (22_chi-tiet-thang-may/12_notes.json).
- Note list: text rows on the sheet beside each band (texts as in the DWG).
Everything inside the caller's transaction. Python 2/3.
"""
import io
import json
import os

try:
    from pyrevit.api import DB
except ImportError:
    try:
        from pyrevit import DB
    except ImportError:
        DB = None

import av_tm_family as tmf

MM = 1.0 / 304.8
NOTES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..",
                     "22_chi-tiet-thang-may", "12_notes.json")
DIM_TYPE = u"AV_Dim 2.2mm_Cut dim 4mm"
TEXT_TYPE = u"AV_Text 2.2mm_Arial"
BOX_TYPE = u"AV_TM_Text 2.2mm_Arial_Box"      # made from TEXT_TYPE with a border if missing
DIM_OFF_MM = (7.0, 13.0)                      # paper distance of chain level 1 / 2 from the drawing
AXES = {"elev": ("X", "Y"), "plan": ("X", "Z"), "side": ("Z", "Y")}


# Everything this module draws carries an extensible-storage entity (presence = mark, like AV_Keyplan), so a re-run
# replaces only the tool's own annotation and never anything drawn by hand.
SCHEMA_GUID = "4b7e2c90-6d1a-4f35-9e8b-2a5c7d1f0e93"
_schema_cache = []


def _schema():
    if _schema_cache and _schema_cache[0].IsValidObject:
        return _schema_cache[0]
    from System import Guid, String
    from Autodesk.Revit.DB.ExtensibleStorage import Schema, SchemaBuilder, AccessLevel
    g = Guid(SCHEMA_GUID)
    s = Schema.Lookup(g)
    if s is None:
        sb = SchemaBuilder(g)
        sb.SetReadAccessLevel(AccessLevel.Public)
        sb.SetWriteAccessLevel(AccessLevel.Public)
        sb.SetSchemaName("AV_TM_Annotation")
        sb.SetDocumentation("Annotation drawn by the NPV_Tool Chi tiet thang may tool")
        sb.AddSimpleField("tag", String)
        s = sb.Finish()
    del _schema_cache[:]
    _schema_cache.append(s)
    return s


def _mark(e):
    try:
        from Autodesk.Revit.DB.ExtensibleStorage import Entity
        e.SetEntity(Entity(_schema()))
    except Exception:
        pass
    return e


def is_marked(e):
    try:
        return e.GetEntity(_schema()).IsValid()
    except Exception:
        return False


def _remove_marked(doc, view_id):
    ids = []
    # by owner view, not by visibility: an item outside a crop that was tightened since (annotation crop reset
    # before the clear) is not "visible in view" and was left behind (duplicate "Ốp đá", 2026-11-16)
    for e in DB.FilteredElementCollector(doc).WherePasses(DB.ElementOwnerViewFilter(view_id)):
        if is_marked(e):
            ids.append(e.Id)
    for i in ids:
        try:
            doc.Delete(i)
        except Exception:
            pass
    return len(ids)


def clear_annotation(doc, views):
    """Remove only this tool's marked annotation from the views ({key: view}). Returns the count."""
    return sum(_remove_marked(doc, v.Id) for v in views.values())


def clear_sheet_legend(doc, sheet):
    """Remove only this tool's marked note-list texts from the sheet."""
    return _remove_marked(doc, sheet.Id)


def load_notes(path=None):
    with io.open(path or NOTES, "r", encoding="utf-8") as f:
        return json.load(f)


def _type_by_name(doc, cls, name):
    for t in DB.FilteredElementCollector(doc).OfClass(cls):
        p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
        if p and p.AsString() == name:
            return t
    return None


def text_types(doc, rep):
    base = _type_by_name(doc, DB.TextNoteType, TEXT_TYPE)
    if base is None:
        raise ValueError("text type %s not found" % TEXT_TYPE)
    box = _type_by_name(doc, DB.TextNoteType, BOX_TYPE)
    if box is None:
        box = base.Duplicate(BOX_TYPE)
        box.get_Parameter(DB.BuiltInParameter.TEXT_BOX_VISIBILITY).Set(1)
        rep.setdefault("new_types", []).append(BOX_TYPE)
    return base, box


def _pt(f, kind, u, v):
    """Model point of drawing coords (u, v) of `kind`, Y from SFL. Plan points at SFL height."""
    import av_chi_tiet_thang_may as ctm
    if kind == "elev":
        return ctm._pt(f, u, v, 0)
    if kind == "plan":
        return ctm._pt(f, u, 0, v)
    return ctm._pt(f, 0, v, u)


def _extents(drawings, kind, top, window=None):
    """(u0, u1, v0, v1) of the stretched lines of `kind` (Y from SFL), clipped to `window` (u0, u1, v0, v1)."""
    us, vs = [], []
    au, av = AXES[kind]
    for (a, b, c, d) in drawings[kind]:
        for (u, v) in ((a, b), (c, d)):
            if au == "Y":
                u += top
            if av == "Y":
                v += top
            if window and not (window[0] <= u <= window[1] and window[2] <= v <= window[3]):
                continue
            us.append(u)
            vs.append(v)
    if not us:
        return window
    return (min(us), max(us), min(vs), max(vs))


def _window(lift, key, sizes):
    import av_chi_tiet_thang_may as ctm
    d = ctm.DETAILS.get(lift, {}).get(key)
    if not d:
        return None
    a0, a1, b0, b1 = d[1](sizes)
    return (a0, a1, b0, b1)       # already in the drawing's (u, v) order: plan (X, Z), side (Z, Y), elev (X, Y)


def add_dims(doc, view, key, inst, lift, sizes, profile, drawings, f, rep):
    dt = _type_by_name(doc, DB.DimensionType, DIM_TYPE)
    kind = tmf.KIND_OF[key]
    au, av = AXES[kind]
    ext = _extents(drawings, kind, sizes["top"], _window(lift, key, sizes))
    scale = float(view.Scale)
    n = 0
    for ch in tmf.DIM_CHAINS.get(lift, []):
        vk, axis, pos, side, lvl = ch[:5]
        opt = ch[5] if len(ch) > 5 else {}     # {"edge": mm}: line at a fixed place from the opening edge
        if vk != key:
            continue
        refs = DB.ReferenceArray()
        vals = []
        for p in pos:
            r = inst.GetReferenceByName(tmf.plane_name(axis, p))
            if r is None:
                rep.setdefault("missing_refs", []).append(tmf.plane_name(axis, p))
                continue
            refs.Append(r)
            vals.append(tmf.map_value(profile, sizes, kind, axis, p))
        if refs.Size < 2:
            continue
        off = DIM_OFF_MM[min(lvl, 2) - 1] * scale
        if axis == au:              # chain along u: the line sits below / above (on v)
            c = ext[2] - off if side == "min" else ext[3] + off
            a, b = _pt(f, kind, min(vals), c), _pt(f, kind, max(vals), c)
        else:                       # chain along v: the line sits left / right (on u)
            c = ext[0] - off if side == "min" else ext[1] + off
            if "edge" in opt and au == "X":
                c = sizes["opening_w"] / 2.0 + opt["edge"]
            a, b = _pt(f, kind, c, min(vals)), _pt(f, kind, c, max(vals))
        try:
            dim = _mark(doc.Create.NewDimension(view, DB.Line.CreateBound(a, b), refs))
            if dt is not None:
                dim.DimensionType = dt
            n += 1
        except Exception as e:
            rep.setdefault("dim_errors", []).append("%s %s %s: %s" % (view.Name, axis, pos, e))
    return n


def _wall_faces(wall, f, axis):
    """[(offset mm along family axis 'X' or 'Z' from the origin, Reference)] of a wall's two side faces."""
    out = []
    ax = f[axis]
    for side in (DB.ShellLayerType.Exterior, DB.ShellLayerType.Interior):
        try:
            for r in DB.HostObjectUtils.GetSideFaces(wall, side):
                fc = wall.GetGeometryObjectFromReference(r)
                if isinstance(fc, DB.PlanarFace):
                    out.append(((fc.Origin - f["O"]).DotProduct(ax) / MM, r))
        except Exception:
            pass
    return out


def add_wall_dims(doc, view, inst, lift, sizes, profile, f, rep):
    """Plan 1:25 chains of A-07.00 on the real walls (the shaft walls are model elements, not family lines):
    depth  = back wall | shaft | front wall (DWG 300 | 2200 | 400), on the left of the shaft (X min);
    across = side wall outer face | cladding frame -700 | +700 | other side wall (DWG 700 | 1400 | ...), lobby side.
    Walls of this model only (a linked shaft is skipped and reported). Returns the number of dimensions."""
    chain = [c for c in tmf.DIM_CHAINS.get(lift, []) if c[0] == "plan_walls"]
    if not chain:
        return 0
    dt = _type_by_name(doc, DB.DimensionType, DIM_TYPE)
    scale = float(view.Scale)
    host = inst.Host
    if not isinstance(host, DB.Wall):
        rep.setdefault("dim_errors", []).append("%s: host is not a wall of this model (linked?)" % view.Name)
        return 0
    zc = -(sizes["wall_t"] + sizes.get("shaft_d", sizes.get("shaft_w", 2300.0)) / 2.0)   # shaft middle
    zlev = f["sfl"] + 1.0
    par, perp = [], []
    for w in DB.FilteredElementCollector(doc).OfClass(DB.Wall):
        lc = w.Location
        if not isinstance(lc, DB.LocationCurve) or not isinstance(lc.Curve, DB.Line):
            continue
        bb = w.get_BoundingBox(None)
        if bb is None or not (bb.Min.Z - 0.01 <= zlev <= bb.Max.Z + 0.01):
            continue
        c = lc.Curve
        d = c.Direction
        a, b = c.GetEndPoint(0) - f["O"], c.GetEndPoint(1) - f["O"]
        xa, xb = a.DotProduct(f["X"]) / MM, b.DotProduct(f["X"]) / MM
        za, zb = a.DotProduct(f["Z"]) / MM, b.DotProduct(f["Z"]) / MM
        if abs(d.DotProduct(f["X"])) > 0.99 and min(xa, xb) < 0 < max(xa, xb) and -6000 < za < 1.0:
            par.append((za, w))                       # front (host) and back walls
        elif abs(d.DotProduct(f["Z"])) > 0.99 and min(za, zb) < zc < max(za, zb) and abs(xa) < 4000:
            perp.append((xa, w))                      # side walls of the shaft
    n = 0
    back = [p for p in par if p[1].Id != host.Id]
    if back:
        bw = min(back, key=lambda p: abs(p[0] - (2 * zc + sizes["wall_t"] / 2.0)))[1]
        faces = _wall_faces(host, f, "Z") + _wall_faces(bw, f, "Z")
        faces.sort(key=lambda t: t[0])
        refs = DB.ReferenceArray()
        for _, r in faces:
            refs.Append(r)
        xs = [p[0] for p in perp] or [-(sizes.get("shaft_w", 2300.0) / 2.0 + sizes["wall_t"])]
        xl = min(xs) - sizes["wall_t"] / 2.0 - DIM_OFF_MM[0] * scale
        try:
            dim = _mark(doc.Create.NewDimension(view, DB.Line.CreateBound(_pt(f, "plan", xl, faces[0][0]),
                                                                           _pt(f, "plan", xl, faces[-1][0])), refs))
            if dt is not None:
                dim.DimensionType = dt
            n += 1
        except Exception as e:
            rep.setdefault("dim_errors", []).append("%s depth chain: %s" % (view.Name, e))
    else:
        rep.setdefault("dim_errors", []).append("%s: no back wall found for the depth chain" % view.Name)
    left = [p for p in perp if p[0] < 0]
    right = [p for p in perp if p[0] > 0]
    if left and right:
        lw = max(left, key=lambda p: p[0])[1]
        rw = min(right, key=lambda p: p[0])[1]
        lf = min(_wall_faces(lw, f, "X"), key=lambda t: t[0])         # outer faces
        rf = max(_wall_faces(rw, f, "X"), key=lambda t: t[0])
        refs = DB.ReferenceArray()
        refs.Append(lf[1])
        for p in chain[0][2]:
            r = inst.GetReferenceByName(tmf.plane_name("X", p))
            if r is not None:
                refs.Append(r)
            else:
                rep.setdefault("missing_refs", []).append(tmf.plane_name("X", p))
        refs.Append(rf[1])
        zl = 60.0 + DIM_OFF_MM[0] * scale
        try:
            dim = _mark(doc.Create.NewDimension(view, DB.Line.CreateBound(_pt(f, "plan", lf[0], zl),
                                                                           _pt(f, "plan", rf[0], zl)), refs))
            if dt is not None:
                dim.DimensionType = dt
            n += 1
        except Exception as e:
            rep.setdefault("dim_errors", []).append("%s across chain: %s" % (view.Name, e))
    else:
        rep.setdefault("dim_errors", []).append("%s: side walls not found for the across chain" % view.Name)
    return n


def _level_texts(texts, sizes):
    out, is_ch = [], False
    for t in texts:
        if t.startswith("FFL"):
            out.append(u"FFL (A) +%.3f" % (sizes["ffl"] / 1000.0))
        elif t.startswith("CH"):
            out.append(u"CH (A) +%.3f" % (sizes.get("ch", 2650.0) / 1000.0))
            is_ch = True
        else:
            out.append(t)
    return out, is_ch


LEVEL_OUT_MM = 19.0      # level mark: paper distance outside the drawing (beyond the dimension chains at 7 / 13)


def add_levels(doc, view, key, lift, sizes, profile, notes, f, base_type, rep, drawings):
    """Level marks of the DWG for this view (same texts, same side), placed just outside the drawing:
    triangle on a line running towards the drawing + texts above. Height = the real level (CH from 'ch')."""
    kind = tmf.KIND_OF[key]
    if kind == "plan":
        return 0
    items = notes.get(lift, {}).get("levels", {}).get(key, [])
    scale = float(view.Scale)
    ext = _extents(drawings, kind, sizes["top"], _window(lift, key, sizes))
    n = 0
    for it in items:
        texts, is_ch = _level_texts(it["texts"], sizes)
        y = sizes.get("ch", 2650.0) if is_ch else 0.0
        right = it["u"] > 0          # DWG side of the drawing
        if right:
            u = ext[1] + LEVEL_OUT_MM * scale
            l0, l1 = ext[1] + 2.0 * scale, u + 1.5 * scale
        else:
            u = ext[0] - LEVEL_OUT_MM * scale
            l0, l1 = u - 1.5 * scale, ext[0] - 2.0 * scale
        tri = 2.0 * scale
        pts = [(u, y), (u - tri / 2.0, y + tri), (u + tri / 2.0, y + tri), (u, y)]
        for i in range(3):
            a, b = pts[i], pts[i + 1]
            _mark(doc.Create.NewDetailCurve(view, DB.Line.CreateBound(_pt(f, kind, a[0], a[1]), _pt(f, kind, b[0], b[1]))))
        _mark(doc.Create.NewDetailCurve(view, DB.Line.CreateBound(_pt(f, kind, l0, y), _pt(f, kind, l1, y))))
        # texts above the line on the far side of the triangle (as the DWG), clear of the dimension chains
        o = DB.TextNoteOptions(base_type.Id)
        if right:
            o.HorizontalAlignment = DB.HorizontalTextAlignment.Left
            tx = u + 1.5 * scale
        else:
            o.HorizontalAlignment = DB.HorizontalTextAlignment.Right
            tx = u - 1.5 * scale
        _mark(DB.TextNote.Create(doc, view.Id, _pt(f, kind, tx, y + (1.0 + 3.0 * len(texts)) * scale),
                                 u"\r".join(texts), o))
        _widen_anno_crop(view, "right" if right else "left", LEVEL_OUT_MM + LEVEL_TEXT_MM)
        n += 1
    return n


LEVEL_TEXT_MM = 22.0     # paper room for the level text beyond the mark


def _widen_anno_crop(view, side, mm):
    """Annotation crop of one side at least `mm` paper (marks of other views are hidden, so it costs nothing)."""
    try:
        m = view.GetCropRegionShapeManager()
        if not m.CanHaveAnnotationCrop:
            return
        v = mm * MM
        if side == "left" and m.LeftAnnotationCropOffset < v:
            m.LeftAnnotationCropOffset = v
        elif side == "right" and m.RightAnnotationCropOffset < v:
            m.RightAnnotationCropOffset = v
    except Exception:
        pass


def _fit_anno(view, pt, w_mm, h_mm):
    """Widen the view's annotation crop so a text whose top-left is at model point `pt` (w x h paper mm) shows."""
    try:
        m = view.GetCropRegionShapeManager()
        if not m.CanHaveAnnotationCrop:
            return
        cb = view.CropBox
        loc = cb.Transform.Inverse.OfPoint(pt)
        k = 1.0 / (MM * float(view.Scale))          # model feet -> paper mm
        need = {"right": (loc.X - cb.Max.X) * k + w_mm + 3.0, "left": (cb.Min.X - loc.X) * k + 3.0,
                "top": (loc.Y - cb.Max.Y) * k + 3.0, "bottom": (cb.Min.Y - loc.Y) * k + h_mm + 3.0}
        for side, mm in need.items():
            v = mm * MM
            if side == "right" and m.RightAnnotationCropOffset < v:
                m.RightAnnotationCropOffset = v
            elif side == "left" and m.LeftAnnotationCropOffset < v:
                m.LeftAnnotationCropOffset = v
            elif side == "top" and m.TopAnnotationCropOffset < v:
                m.TopAnnotationCropOffset = v
            elif side == "bottom" and m.BottomAnnotationCropOffset < v:
                m.BottomAnnotationCropOffset = v
    except Exception:
        pass


def _text_note(doc, view, kind, it, profile, sizes, f, base_type, rep):
    """A-07.00 style: the DWG's text (top-left at 'at') with one leader per tip; annotation crop widened to fit."""
    au, av = AXES[kind]
    if "at_edge" in it:          # placed from the opening edge, unstretched (CT05 layout from the user's detail)
        u = sizes["opening_w"] / 2.0 + it["at_edge"][0]
        v = it["at_edge"][1]
    else:
        u = tmf.map_value(profile, sizes, kind, au, it["at"][0])
        v = tmf.map_value(profile, sizes, kind, av, it["at"][1])
    pt = _pt(f, kind, u, v)
    o = DB.TextNoteOptions(base_type.Id)
    o.HorizontalAlignment = DB.HorizontalTextAlignment.Left
    text = it["text"]
    if it.get("size_key") and sizes.get(it["size_key"]):     # "Thép hộp 30x60x1mm" follows the box input
        import re
        w, d = tmf.box_size(sizes[it["size_key"]])
        text = re.sub(r"\d+x\d+(?=x\d)", "%gx%g" % (w, d), text, count=1)
    if it.get("width_mm"):
        tn = _mark(DB.TextNote.Create(doc, view.Id, pt, it["width_mm"] * MM, text, o))
    else:
        tn = _mark(DB.TextNote.Create(doc, view.Id, pt, text, o))
    for tip in it.get("tips", []):
        tu = tmf.map_value(profile, sizes, kind, au, tip[0])
        tv = tmf.map_value(profile, sizes, kind, av, tip[1])
        side = DB.TextNoteLeaderTypes.TNLT_STRAIGHT_R if tu > u else DB.TextNoteLeaderTypes.TNLT_STRAIGHT_L
        try:
            ld = tn.AddLeader(side)
            ld.End = _pt(f, kind, tu, tv)
        except Exception as e:
            rep.setdefault("leader_errors", []).append("%s %s: %s" % (view.Name, it["text"][:20], e))
    w = it.get("width_mm") or TEXT_W_MM * len(it["text"])
    _fit_anno(view, pt, w, 4.0 if not it.get("width_mm") else 8.0)
    return tn


# finish layers drawn as hatch in the plan details (a model family's hatch can't show in a project plan):
# style -> [(filled region type, Z from, Z to)] on the lobby face beside the jamb (DWG 150TH plan block: stone 20 on
# 30 mortar, ending 2 mm from the steel box; user's CT05 2026-11-16)
FINISH_HATCH = {"150TH": [(u"AV_Hatch vua", 0.0, 30.0), (u"AV_Hatch Da Tu Nhien", 30.0, 50.0)],
                "150TH_T1": [(u"AV_Hatch vua", 0.0, 30.0), (u"AV_Hatch Da Tu Nhien", 30.0, 50.0)]}


def add_finish_hatch(doc, view, key, lift, sizes, f, rep):
    """Mortar + stone hatch on the lobby wall face in the plan detail (d_plan), from the box to the crop edge."""
    if key != "d_plan" or lift not in FINISH_HATCH:
        return 0
    win = _window(lift, key, sizes)
    x0, x1 = sizes["opening_w"] / 2.0 + 2.0, win[1]
    n = 0
    for tname, z0, z1 in FINISH_HATCH[lift]:
        ft = _type_by_name(doc, DB.FilledRegionType, tname)
        if ft is None:
            rep.setdefault("missing_types", []).append(tname)
            continue
        pts = [_pt(f, "plan", x0, z0), _pt(f, "plan", x1, z0), _pt(f, "plan", x1, z1), _pt(f, "plan", x0, z1)]
        loop = DB.CurveLoop()
        for i in range(4):
            loop.Append(DB.Line.CreateBound(pts[i], pts[(i + 1) % 4]))
        try:
            from System.Collections.Generic import List
            loops = List[DB.CurveLoop]()
            loops.Add(loop)
            _mark(DB.FilledRegion.Create(doc, ft.Id, view.Id, loops))
            n += 1
        except Exception as e:
            rep.setdefault("hatch_errors", []).append("%s %s: %s" % (view.Name, tname, e))
    return n


TEXT_W_MM = 1.25        # paper width per character of the 2.2 mm Arial text (width 0.8), for the crop fit


def add_notes(doc, view, key, lift, sizes, profile, notes, f, box_type, rep, base_type=None):
    kind = tmf.KIND_OF[key]
    au, av = AXES[kind]
    n = 0
    for it in notes.get(lift, {}).get("notes", {}).get(key, []):
        if "text" in it:            # A-07.00: text + leaders
            _text_note(doc, view, kind, it, profile, sizes, f, base_type, rep)
            n += 1
            continue
        u = tmf.map_value(profile, sizes, kind, au, it["at"][0])
        v = tmf.map_value(profile, sizes, kind, av, it["at"][1])
        opts = DB.TextNoteOptions(box_type.Id)
        opts.HorizontalAlignment = DB.HorizontalTextAlignment.Center
        opts.VerticalAlignment = DB.VerticalTextAlignment.Middle
        tn = _mark(DB.TextNote.Create(doc, view.Id, _pt(f, kind, u, v), str(it["n"]), opts))
        if it.get("tip"):
            tu = tmf.map_value(profile, sizes, kind, au, it["tip"][0])
            tv = tmf.map_value(profile, sizes, kind, av, it["tip"][1])
            side = DB.TextNoteLeaderTypes.TNLT_STRAIGHT_R if tu > u else DB.TextNoteLeaderTypes.TNLT_STRAIGHT_L
            try:
                ld = tn.AddLeader(side)
                ld.End = _pt(f, kind, tu, tv)
            except Exception as e:
                rep.setdefault("leader_errors", []).append("%s n%s: %s" % (view.Name, it["n"], e))
        n += 1
    return n


def legend_height(notes, lift):
    """Paper height (mm) add_legend will use for this lift's note list."""
    h = 0.0
    for t in notes.get(lift, {}).get("legend", {}).values():
        h += LEG_ROW_MM if len(t) < 45 else LEG_ROW2_MM
    return h


LEG_ROW_MM = 5.5         # one-line row of the note list (2.2 mm text)
LEG_ROW2_MM = 8.5        # two-line row


def legend_spot(sheet_rects, band, need_w, need_h, gap=4.0):
    """Top-left (x, y) mm for a note list of need_w x need_h inside band [L, B, R, T], avoiding the occupied
    rectangles (viewport boxes + titles). Uses Dàn trang's biggest-free-rectangle search. None if nothing fits."""
    import av_dan_trang as adt
    L, B, R, T = band
    occ = list(sheet_rects)
    for _ in range(6):
        r = adt.free_rect_mm(L, B, R, T, occ, gap)
        if r is None:
            return None
        if r[2] - r[0] >= need_w and r[3] - r[1] >= need_h:
            return (r[0] + gap, r[3] - gap)
        occ.append(r)          # too small: block it and look for the next biggest
    return None


def add_legend(doc, sheet, lift, notes, x_mm, y_mm, base_type, box_type, width_mm=85.0):
    """Note list on the sheet: boxed number + text per row, top-left at (x_mm, y_mm). Returns the height used."""
    leg = notes.get(lift, {}).get("legend", {})
    y = y_mm
    for n in sorted(leg, key=lambda s: int(s)):
        o = DB.TextNoteOptions(box_type.Id)
        o.HorizontalAlignment = DB.HorizontalTextAlignment.Center
        _mark(DB.TextNote.Create(doc, sheet.Id, DB.XYZ((x_mm + 2.0) * MM, y * MM, 0), n, o))
        _mark(DB.TextNote.Create(doc, sheet.Id, DB.XYZ((x_mm + 6.0) * MM, y * MM, 0), width_mm * MM - 6.0 * MM,
                                 leg[n], base_type.Id))
        y -= LEG_ROW_MM if len(leg[n]) < 45 else LEG_ROW2_MM
    return y_mm - y


def annotate_door(doc, inst, lift, views, sizes, rep, notes=None, profiles=None):
    """views = {key: view} of one placed surround. Adds dims, level marks and notes. Returns counts."""
    import av_chi_tiet_thang_may as ctm
    profiles = profiles or tmf.load_profiles()
    notes = notes or load_notes()
    profile = profiles[lift]
    drawings = tmf.stretched(profile, sizes)
    f = ctm._frame(inst, sizes)
    base, box = text_types(doc, rep)
    c = {"dims": 0, "levels": 0, "notes": 0}
    for key, v in views.items():
        c["dims"] += add_dims(doc, v, key, inst, lift, sizes, profile, drawings, f, rep)
        if key == "plan":
            c["dims"] += add_wall_dims(doc, v, inst, lift, sizes, profile, f, rep)
        c["hatch"] = c.get("hatch", 0) + add_finish_hatch(doc, v, key, lift, sizes, f, rep)
        c["levels"] += add_levels(doc, v, key, lift, sizes, profile, notes, f, base, rep, drawings)
        c["notes"] += add_notes(doc, v, key, lift, sizes, profile, notes, f, box, rep, base)
    return c
