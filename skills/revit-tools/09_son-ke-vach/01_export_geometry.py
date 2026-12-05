# -*- coding: utf-8 -*-
"""01_export_geometry.py - Revit -> the parking-arrows engine CSVs, for ONE basement level / plan view.

pyRevit agent: run_query (READ-ONLY on the model), engine=cpython, workspace = this folder.
Writes a new run folder 09_son-ke-vach\\NN_<model>_ham<N>\\ (or inputs.run_dir) with the same files the
AutoCAD exporters write (columns identical, model millimetres):
  centreline.csv  ax,ay,bx,by,id,source          (CLEXPORT)    aisle centreline, arcs as <=10 deg chords
  ramps.csv       ax,ay,bx,by,id,source          (CLEXPORT)    ramp outlines
  edges.csv       ax,ay,bx,by,layer,source       (EDGEEXPORT)  centreline + boundary pieces
  paths.csv       ax,ay,bx,by,bulge,layer,lt,id  (PATHEXPORT)  same, arcs kept exact as bulges
  columns.csv     x0,y0,x1,y1,layer              (COLEXPORT)   column / wall-column boxes
  crosswalks.csv  kind,x1,y1,x2,y2,cx,cy,span,bars,handle,layer (CWEXPORT)
  base.txt        bx,by                          (GRIDBASE)
  export.json     what was read, from where, counts, CHECK notes

inputs (all optional except level_no):
  level_no    basement number N (used for the run folder and the tag 'AV_SKV Ham N')
  view        plan view name or id; default = active view. Its level is the basement level.
  source      'auto' (default) | 'cad' | 'lines' | 'group'
                cad   = DWG linked/imported and visible in the view; layers as in the CAD skill
                lines = Revit detail lines in the view drawn with the AV.SKV styles (skv_common.STYLE_*)
                group = a Revit MODEL GROUP holding hand-made markings, like P5 'H3_SonVach' / 'H2_SonVach':
                        centreline = line-based families matching cl_families (P5: 'AV_Vach-Son_Net-Dut01', the
                                     dashed centre lines) + the model curves of nested groups (the 'SonVachTron'
                                     corner / junction stars)
                        boundary   = floors matching edge_floors (P5: '1- KeVach_2mm'): their sketch is the OUTLINE
                                     of the 200 mm stripes, so the band centre is rebuilt (skv_common.band_centres)
                        the group's own arrows / bumps are written to reference_arrows.csv / reference_bumps.csv
                        to compare the result with
                auto  = cad if a visible DWG has curves on cl_layer, else lines
  group       group id, or type name (wildcards ok); default 'H<level_no>_SonVach*' (norm, accents/spaces ignored).
              Several matches: the selected one wins, else it stops and lists them.
  cl_families 'AV_Vach-Son*'    edge_floors '*KeVach*'    band_mm = stripe width (default: detected from the
              sketch, the most common gap between parallel sides 50-300 mm; P5 = 100)   (group source)
  cl_layer    'A-Line'      edge_layer 'A-line2'      ramp_layers '*RAMP*,*DOC*'      cw_layers 'A-Paint,0'
              (full DWG layer name, wildcards ok, case-insensitive; layers of nested xrefs look like 'XR$0$A-Line')
  import_name wildcard on the import's name (e.g. 'giao thong*.dwg') when several DWGs are visible
  area        'x0,y0,x1,y1' mm - only geometry inside (several levels in one DWG); default = view crop if active
  col_layers  cad source only: also read columns from the DWG - closed outlines on these layers
              (COLEXPORT default '*S-WALL*,*COLUMN*,*COT*'); use when the Revit model has no columns yet
  revit_columns  true (default) = Revit columns + structural wall-columns, host and links; false = skip them
  use_links      true (default) = also columns / walls from loaded Revit links; false = host model only
                 (e.g. a link loaded from a drive Claude may not read)
  col_strip_mm   20 (default, any value > 0 = on) = a column (or wall-column) whose real footprint is not an upright
                 rectangle (rotated / round, 254HQV Ham 5 diagonal grid) is written as thin strips that follow its
                 outline, so paint stops at the real column face, not at its box (a 45 deg 800 column's box is
                 1131 mm: stripes stopped up to ~400 mm short). 0 = one box per column as before.
  bridge_edges   cad source: true (default) = a short open curve (< 6 m) on any other layer that joins the free ends
                 of two different boundary curves (each within 5 mm) is read as boundary (254HQV Ham 5: an arc on
                 layer 0 between two A-line2 lines); each one is listed as a CHECK note. false = off.
  strip_err_mm   12 (default) = how far a strip's box may stick out past the real outline (columns and slanted walls;
                 below the engine's 15 mm overlap tolerance). Strip width follows from it (5..250 mm).
  family_name    cad source: also reads a DWG imported INSIDE a Parking / Generic Model family placed in the
                 view (254HQV 'AV_3D_PK_DoXeHam<N>'); wildcard to pick the family, default = any that has cl_layer
  revit_walls    true (default) = ALSO every other wall (architectural / long, host and links) at the level, as
                 footprint boxes on layer 'WALL' / 'LINK:WALL' (slanted / curved walls as thin strips, strip_err_mm;
                 until 2026-11-20 250 mm slices, which stuck out ~125 mm past a 45 deg face).
                 The engine treats them like columns, so a stripe that would overlap a wall steps in to 5300
                 (user 2026-10-23: "the borderline is still overlap with the wall"). false = columns only.
  join_cl        cad / lines source: true (default) = join the drawn centreline first (skv_common.join_centreline):
                 ends < 60 mm apart welded exactly, loose ends < cl_snap_mm (1000) snapped, stems extended up to
                 cl_reach_mm (6500) to a crossing aisle, never through a boundary line. false = curves as drawn.
  lane_pairs     with join_cl: true (default) = an aisle drawn with one centreline PER LANE (two parallel lines
                 1.5-4 m apart, no boundary between them; 254HQV Ham 5 west, user: "two lanes, one aisle") gets ONE
                 centreline in the middle (skv_common.merge_lane_pairs); the lane corner arcs / merge bends are
                 dropped and the middle lines joined, with R1500 fillets for the paint. false = keep both lanes.
  base        'x,y' mm override; default = intersection of grids named X1 and Y1, else 0,0
  run_dir     write into this folder instead of a new numbered one
"""
import importlib, json, math, os
from pyrevit.api import DB
import skv_common as C
importlib.reload(C)

I = inputs if isinstance(inputs, dict) else {}
LEVEL_NO = str(I.get("level_no", "")).strip()
if not LEVEL_NO:
    raise Exception("inputs.level_no (basement number) is required")
CL = I.get("cl_layer") or "A-Line"
ED = I.get("edge_layer") or "A-line2"
RAMPL = I.get("ramp_layers") or "*RAMP*,*DOC*"
CWL = I.get("cw_layers") or "A-Paint,0"
notes = []

# ---------------------------------------------------------------- view / level / area
def get_view():
    v = I.get("view")
    if not v:
        return doc.ActiveView
    try:
        e = doc.GetElement(DB.ElementId(int(v)))
        if e is not None:
            return e
    except Exception:
        pass
    for pv in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        if not pv.IsTemplate and (pv.Name == v or C.norm(pv.Name) == C.norm(v)):
            return pv
    raise Exception("view not found: %s" % v)

view = get_view()
if not isinstance(view, DB.ViewPlan) or view.GenLevel is None:
    raise Exception("view '%s' is not a floor plan with a level" % view.Name)
level = view.GenLevel
z_level = level.ProjectElevation * C.FT          # mm, internal origin

area = None
if I.get("area"):
    area = [float(s) for s in I["area"].split(",")]
elif view.CropBoxActive:
    bb = view.CropBox
    pts = []                     # plain loops: nested comprehensions lose their inner variable in this runtime
    for x_ in (bb.Min.X, bb.Max.X):
        for y_ in (bb.Min.Y, bb.Max.Y):
            pts.append(bb.Transform.OfPoint(DB.XYZ(x_, y_, 0)))
    area = [min(p.X for p in pts) * C.FT, min(p.Y for p in pts) * C.FT, max(p.X for p in pts) * C.FT, max(p.Y for p in pts) * C.FT]

def inside(x, y):
    return area is None or (area[0] <= x <= area[2] and area[1] <= y <= area[3])

# ---------------------------------------------------------------- curve collection
# each item: (layer, curve) ; layer = DWG layer name (cad) or canonical CL/ED/ramp/cw names (lines)
def cad_curves():
    out, used = [], []
    opt = DB.Options()
    opt.View = view
    for ci in DB.FilteredElementCollector(doc, view.Id).OfClass(DB.ImportInstance):
        name = ci.Category.Name if ci.Category else "?"
        if I.get("import_name") and not C.match_any(name, I["import_name"]):
            continue
        got = []
        def walk(geo):
            for o in geo:
                if isinstance(o, DB.GeometryInstance):
                    walk(o.GetInstanceGeometry())
                elif isinstance(o, DB.Curve) or isinstance(o, DB.PolyLine):
                    gs = doc.GetElement(o.GraphicsStyleId) if o.GraphicsStyleId and o.GraphicsStyleId.Value > 0 else None
                    lay = gs.GraphicsStyleCategory.Name if gs is not None else "0"
                    got.append((lay, o))
        ge = ci.get_Geometry(opt)
        if ge is not None:
            walk(ge)
        if any(C.match_any(l, CL) for l, _ in got):
            used.append({"import": name, "id": ci.Id.Value, "linked": ci.IsLinked, "curves": len(got)})
            out.extend(got)
    # DWG imported INSIDE a family (254HQV: the parking-layout family 'AV_3D_PK_DoXeHam<N>' holds the DWG; the
    # user put the centreline / boundary on A-Line / A-line2 there, 2026-11-19). The import keeps its layer
    # names as 'Imports in Families' subcategories, so it reads like a placed DWG. Input family_name narrows it.
    for cat in (DB.BuiltInCategory.OST_Parking, DB.BuiltInCategory.OST_GenericModel):
        for fi in DB.FilteredElementCollector(doc, view.Id).OfCategory(cat).OfClass(DB.FamilyInstance):
            fname = fi.Symbol.Family.Name
            if I.get("family_name") and not C.match_any(fname, I["family_name"]):
                continue
            got = []
            def walk2(geo):
                for o in geo:
                    if isinstance(o, DB.GeometryInstance):
                        walk2(o.GetInstanceGeometry())
                    elif isinstance(o, DB.Curve) or isinstance(o, DB.PolyLine):
                        gs = doc.GetElement(o.GraphicsStyleId) if o.GraphicsStyleId and o.GraphicsStyleId.Value > 0 else None
                        if gs is None or gs.GraphicsStyleCategory is None:
                            continue
                        par = gs.GraphicsStyleCategory.Parent
                        if par is None or par.Id.Value != int(DB.BuiltInCategory.OST_ImportObjectStyles):
                            continue                     # only the DWG inside the family, not its own lines
                        got.append((gs.GraphicsStyleCategory.Name, o))
            ge = fi.get_Geometry(opt)
            if ge is not None:
                walk2(ge)
            if any(C.match_any(l, CL) for l, _ in got):
                used.append({"family": fname, "id": fi.Id.Value, "curves": len(got)})
                out.extend(got)
    return out, used

def line_curves():
    out = []
    want = {C.norm(C.STYLE_CL): CL, C.norm(C.STYLE_EDGE): ED, C.norm(C.STYLE_RAMP): "SKV-RAMP", C.norm(C.STYLE_CW): "SKV-CW"}
    for ce in DB.FilteredElementCollector(doc, view.Id).OfClass(DB.CurveElement):
        if not ce.ViewSpecific or ce.OwnerViewId != view.Id:
            continue
        try:
            st = C.norm(ce.LineStyle.Name)
        except Exception:
            continue
        if st in want:
            out.append((want[st], ce.GeometryCurve))
    return out

group_info = {}
reference = {"arrows": [], "bumps": []}
paint_cl = []          # group source: centreline paint pieces (a, b, bulge), replacing the CL rows of paths.csv

def find_group():
    want = I.get("group") or ("H%s_SonVach*" % LEVEL_NO)
    try:
        g = doc.GetElement(DB.ElementId(int(want)))
        if isinstance(g, DB.Group):
            return g
    except Exception:
        pass
    pat = C.norm(want.replace("*", "")) if "*" not in want.strip("*") else None
    cands = []
    for g in DB.FilteredElementCollector(doc).OfClass(DB.Group):
        if g.Category is None or g.Category.Id != DB.ElementId(DB.BuiltInCategory.OST_IOSModelGroups):
            continue
        tn = C.type_name(doc.GetElement(g.GetTypeId()))
        ok = C.norm(tn).startswith(pat) if pat is not None else C.match_any(tn, want)
        if ok and "tron" not in C.norm(tn)[len(pat or ""):]:      # not the nested 'SonVachTron' star groups
            cands.append(g)
    if len(cands) == 1:
        return cands[0]
    sel = set(i.Value for i in uidoc.Selection.GetElementIds())
    chosen = [g for g in cands if g.Id.Value in sel]
    if len(chosen) == 1:
        notes.append("several groups match '%s': used the selected one" % want)
        return chosen[0]
    raise Exception("model group '%s': %d matches %s - pass inputs.group = the id"
                    % (want, len(cands), [(g.Id.Value, C.type_name(doc.GetElement(g.GetTypeId()))) for g in cands]))

def group_curves():
    """-> [(layer, curve)] : centreline curves on CL, band-centre boundary curves on ED (built as Revit curves)"""
    g = find_group()
    clf = I.get("cl_families") or "AV_Vach-Son*"
    edf = I.get("edge_floors") or "*KeVach*"
    band = float(I["band_mm"]) if I.get("band_mm") else None          # None = detect from the sketch
    out, outline = [], []
    cnt = {"cl_families": 0, "star_curves": 0, "floors": 0, "outline_curves": 0, "nested_groups": 0}
    def walk(grp, depth):
        for mid in grp.GetMemberIds():
            m = doc.GetElement(mid)
            if isinstance(m, DB.Group):
                cnt["nested_groups"] += 1
                walk(m, depth + 1)
            elif isinstance(m, DB.FamilyInstance):
                fam = m.Symbol.FamilyName
                loc = m.Location
                if isinstance(loc, DB.LocationCurve) and C.match_any(fam, clf):
                    out.append((CL, loc.Curve)); cnt["cl_families"] += 1
                elif isinstance(loc, DB.LocationPoint) and m.Category and m.Category.Id == DB.ElementId(DB.BuiltInCategory.OST_Parking):
                    p = C.xy(loc.Point)
                    row = {"x": round(p[0], 1), "y": round(p[1], 1), "family": fam, "type": m.Name,
                           "rot_deg": round(math.degrees(loc.Rotation), 2), "mirrored": int(m.Mirrored),
                           "hand_x": round(m.HandOrientation.X, 4), "hand_y": round(m.HandOrientation.Y, 4),
                           "facing_x": round(m.FacingOrientation.X, 4), "facing_y": round(m.FacingOrientation.Y, 4)}
                    reference["bumps" if "giam toc" in C.norm(fam) or "giamtoc" in C.norm(fam) else "arrows"].append(row)
            elif isinstance(m, DB.Floor):
                if not C.match_any(C.type_name(doc.GetElement(m.GetTypeId())), edf):
                    continue
                cnt["floors"] += 1
                sk = doc.GetElement(m.SketchId)
                for ca in sk.Profile:
                    for c in ca:
                        cnt["outline_curves"] += 1
                        if isinstance(c, DB.Arc):
                            cc, r, t0, t1 = C.arc_angles(c)
                            outline.append(("A", cc, r, t0, t1))
                        elif isinstance(c, DB.Line):
                            outline.append(("L", C.xy(c.GetEndPoint(0)), C.xy(c.GetEndPoint(1))))
            elif isinstance(m, DB.CurveElement) and depth > 0:
                if m.Category is not None and m.Category.Name.startswith("<"):    # <Sketch> members of a floor
                    continue
                cnt["star_curves"] += 1          # corner / junction paint 'stars': not used, the engine re-fillets
    walk(g, 0)
    Zf = level.ProjectElevation
    # join the centreline: straight pieces extended to meet at corners / junctions (skv_common.extend_lines)
    straight = [(C.xy(c.GetEndPoint(0)), C.xy(c.GetEndPoint(1))) for l, c in out if l == CL and isinstance(c, DB.Line)]
    others = [(l, c) for l, c in out if not (l == CL and isinstance(c, DB.Line))]
    joined, made = C.extend_lines(straight, reach=float(I.get("cl_reach_mm") or 6500))
    out = others + [(CL, DB.Line.CreateBound(DB.XYZ(a[0] * C.MM, a[1] * C.MM, Zf), DB.XYZ(b[0] * C.MM, b[1] * C.MM, Zf)))
                    for a, b in joined if math.hypot(b[0] - a[0], b[1] - a[1]) > 1.0]
    cnt["centreline_ends_extended"] = len(made)
    group_info["extensions"] = made
    # centreline PAINT (paths.csv): R1500 fillets / stars at every junction, as the CAD drawings have them
    paint_cl[:] = C.junction_fillets([(a, b) for a, b in joined if math.hypot(b[0] - a[0], b[1] - a[1]) > 1.0],
                                     R=float(I.get("cl_fillet_mm") or 1500))
    cnt["centreline_paint_pieces"] = len(paint_cl)
    nb = 0
    if band is None:
        band = C.detect_band([s for s in outline if s[0] == "L" and math.hypot(s[2][0] - s[1][0], s[2][1] - s[1][1]) > 20])
    cnt["band_mm"] = band
    for a, b, bu in C.band_centres(outline, band=band, tol=min(60.0, band * 0.3)):
        pa = DB.XYZ(a[0] * C.MM, a[1] * C.MM, Zf); pb = DB.XYZ(b[0] * C.MM, b[1] * C.MM, Zf)
        try:
            if abs(bu) < 1e-9:
                c = DB.Line.CreateBound(pa, pb)
            else:
                m_ = C.seg_point(a, b, bu, 0.5)
                c = DB.Arc.Create(pa, pb, DB.XYZ(m_[0] * C.MM, m_[1] * C.MM, Zf))
        except Exception:
            continue
        out.append((ED, c)); nb += 1
    cnt["boundary_pieces"] = nb
    group_info.update({"group_id": g.Id.Value, "group": C.type_name(doc.GetElement(g.GetTypeId())), "counts": cnt,
                       "reference_arrows": len(reference["arrows"]), "reference_bumps": len(reference["bumps"])})
    if not nb:
        notes.append("CHECK no boundary rebuilt from the group's stripe floors (edge_floors '%s', band %d mm)" % (edf, band))
    return out

src = (I.get("source") or "auto").lower()
imports = []
curves = []
if src in ("auto", "cad"):
    curves, imports = cad_curves()
    if src == "auto":
        src = "cad" if curves else "lines"
if src == "lines":
    curves = line_curves()
    ramp_match = lambda l: l == "SKV-RAMP"
    cw_lines = [c for l, c in curves if l == "SKV-CW"]
elif src == "group":
    curves = group_curves()
    ramp_match = lambda l: False
    cw_lines = []
else:
    ramp_match = lambda l: C.match_any(l, RAMPL)
    cw_lines = []
is_cl = lambda l: (l == CL) if src in ("lines", "group") else C.match_any(l, CL)
is_ed = lambda l: (l == ED) if src in ("lines", "group") else C.match_any(l, ED)

def chord_pts(o):
    if isinstance(o, DB.PolyLine):
        return [C.xy(p) for p in o.GetCoordinates()]
    return C.chords(o)

# boundary bridges (cad source, input bridge_edges, default true). 254HQV Ham 5, 2026-11-20, user: "why dont you
# continue the line?": the short arc joining two inner-border lines was drawn on layer 0, so the border stopped
# ~1 m short at a bend. A short open curve on ANY other layer (not centreline / ramp) whose two ends each sit within
# BRIDGE_TOL mm of a FREE end of two different boundary curves is read as boundary too (listed in notes).
BRIDGE_TOL, BRIDGE_MAX = 5.0, 6000.0
bridged = []
if src == "cad" and str(I.get("bridge_edges", True)).lower() not in ("false", "0", "no"):
    _ends = []                                    # (point, edge curve index)
    for _k, (_l, _o) in enumerate(curves):
        if is_ed(_l) and not ramp_match(_l):
            _p = chord_pts(_o)
            if len(_p) >= 2 and math.hypot(_p[0][0] - _p[-1][0], _p[0][1] - _p[-1][1]) >= 1.0:
                _ends.append((_p[0], _k)); _ends.append((_p[-1], _k))
    _free = []
    for _i, (_p, _k) in enumerate(_ends):
        if not any(_j != _i and math.hypot(_p[0] - _q[0], _p[1] - _q[1]) <= BRIDGE_TOL for _j, (_q, _m) in enumerate(_ends)):
            _free.append((_p, _k))
    def _at_free(pt):
        for _p, _k in _free:
            if math.hypot(pt[0] - _p[0], pt[1] - _p[1]) <= BRIDGE_TOL:
                return _k
        return None
    for _n, (_l, _o) in enumerate(curves):
        if is_ed(_l) or is_cl(_l) or ramp_match(_l):
            continue
        _p = chord_pts(_o)
        if len(_p) < 2:
            continue
        _len = sum(math.hypot(_p[i + 1][0] - _p[i][0], _p[i + 1][1] - _p[i][1]) for i in range(len(_p) - 1))
        if _len > BRIDGE_MAX or math.hypot(_p[0][0] - _p[-1][0], _p[0][1] - _p[-1][1]) < 1.0:
            continue
        _ka, _kb = _at_free(_p[0]), _at_free(_p[-1])
        if _ka is not None and _kb is not None and _ka != _kb:
            curves[_n] = (ED, _o)
            bridged.append([_l, round(_len), [round(_p[0][0]), round(_p[0][1])], [round(_p[-1][0]), round(_p[-1][1])]])

def pieces(o):
    """curve/polyline -> [(a, b, bulge)] mm"""
    if isinstance(o, DB.PolyLine):
        pts = [C.xy(p) for p in o.GetCoordinates()]
        return [(pts[i], pts[i + 1], 0.0) for i in range(len(pts) - 1)]
    if isinstance(o, DB.Line):
        return [(C.xy(o.GetEndPoint(0)), C.xy(o.GetEndPoint(1)), 0.0)]
    if isinstance(o, DB.Arc) and o.IsBound:
        a, b, bu = C.bulge_of_arc(o)
        return [(a, b, bu)]
    pts = C.chords(o)
    return [(pts[i], pts[i + 1], 0.0) for i in range(len(pts) - 1)]

def mid_inside(pts):
    x = sum(p[0] for p in pts) / len(pts); y = sum(p[1] for p in pts) / len(pts)
    return inside(x, y)

R1 = lambda v: round(v, 1)
R2 = lambda v: round(v, 2)
cl_rows, ramp_rows, edge_rows, path_rows = [], [], [], []
# Small CLOSED objects on the aisle layers are symbols (drains, marks), not aisles: build-network drops them
# (MIN_OBJ_MM 3000), and the CAD tool never saw them because it reads only inside the traffic block (DWG block
# names are lost on import). Drop them here, plus any aisle-layer piece lying inside one (the X / diagonal of a
# drain symbol), so they are not painted. Ramp outlines are kept whatever their size.
def bbox(pts):
    xs_ = [p[0] for p in pts]; ys_ = [p[1] for p in pts]
    return (min(xs_), min(ys_), max(xs_), max(ys_))
sym_boxes = []
for lay, o in curves:
    if (is_cl(lay) or is_ed(lay)) and not ramp_match(lay):
        pts = chord_pts(o)
        if len(pts) >= 4 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1.0:
            bb = bbox(pts)
            lo, hi = sorted((bb[2] - bb[0], bb[3] - bb[1]))
            # < 3 m (build-network MIN_OBJ_MM), or narrow and short (CT5: a 3.1 x 1.25 m box on A-line2 outside the
            # traffic block) - nothing narrower than 2 m and shorter than 6 m can be an aisle or an island
            # or a closed outline on the CENTRELINE layer under 6 m (254HQV Ham 5: a 3.1 x 3.1 m square on A-Line) -
            # an aisle centreline loop around an island is far bigger
            if hi < 3000 or (lo < 2000 and hi < 6000) or (is_cl(lay) and hi < 6000):
                sym_boxes.append(bb)
def in_symbol(pts):
    bb = bbox(pts)
    return any(bb[0] >= s[0] - 50 and bb[1] >= s[1] - 50 and bb[2] <= s[2] + 50 and bb[3] <= s[3] + 50 for s in sym_boxes)
oid = 0
n_symbols = 0
# join the drawn centreline (cad / lines source, input join_cl, default true): skv_common.join_centreline welds ends
# that nearly touch, snaps ends < 1 m apart and extends stems that stop short of a crossing aisle. Without it the
# engine's recentre step pulls apart pieces that were 8-60 mm apart (254HQV Ham 5, 2026-11-19: 10 nodes found).
JOIN = src in ("cad", "lines") and str(I.get("join_cl", True)).lower() not in ("false", "0", "no")
cl_chains = []          # [(oid, [(a, b, bulge)])] collected when JOIN, written after the loop
for lay, o in curves:
    pts = chord_pts(o)
    if len(pts) < 2 or not mid_inside(pts):
        continue
    oid += 1
    cl, ed, rp = is_cl(lay), is_ed(lay), ramp_match(lay)
    if not (cl or ed or rp):
        continue
    if (cl or ed) and not rp and in_symbol(pts):
        n_symbols += 1
        continue
    out_lay = CL if cl else (ED if ed else lay)
    if JOIN and cl and not rp:
        pcs = [(a, b, bu) for a, b, bu in pieces(o) if math.hypot(b[0] - a[0], b[1] - a[1]) >= 1.0]
        if pcs:
            cl_chains.append((oid, pcs))
        continue
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        if math.hypot(b[0] - a[0], b[1] - a[1]) < 1.0:
            continue
        row = [R1(a[0]), R1(a[1]), R1(b[0]), R1(b[1])]
        if cl:
            cl_rows.append(row + [oid, "revit-" + src])
        if rp:
            ramp_rows.append(row + [oid, "revit-" + src])
        if cl or ed:
            edge_rows.append(row + [out_lay, "revit-" + src])
    if (cl and not paint_cl) or ed:
        for a, b, bu in pieces(o):
            if math.hypot(b[0] - a[0], b[1] - a[1]) < 1.0:
                continue
            path_rows.append([R2(a[0]), R2(a[1]), R2(b[0]), R2(b[1]), round(bu, 8), out_lay, "BYLAYER", oid])
for a, b, bu in paint_cl:                     # group source: filleted centreline paint (junction_fillets)
    oid += 1
    path_rows.append([R2(a[0]), R2(a[1]), R2(b[0]), R2(b[1]), round(bu, 8), CL, "BYLAYER", oid])
join_info = None
if cl_chains:
    bars = []
    for r in edge_rows:
        if r[4] == ED:
            bars.append(((r[0], r[1]), (r[2], r[3])))
    joined, rep = C.join_centreline([pc for _, pc in cl_chains], bars,
                                    snap=float(I.get("cl_snap_mm") or 1000), reach=float(I.get("cl_reach_mm") or 6500))
    ids = [k for k, _ in cl_chains]
    lane_rep, mid_paint = None, []
    if str(I.get("lane_pairs", True)).lower() not in ("false", "0", "no"):
        # two-lane aisles drawn with one centreline per lane -> one centreline in the middle (user 2026-11-19)
        merged, mids, lane_rep = C.merge_lane_pairs(joined, bars)
        if mids:
            mid_set = set(mids)
            joined = [pcs for pcs in merged if not (len(pcs) == 1 and (pcs[0][0], pcs[0][1]) in mid_set)]
            ids = list(range(oid + 1, oid + 1 + len(joined)))
            oid += len(joined)
            # the midlines: straight for the network, R1500 fillets for the paint (as the drawn corners had arcs)
            for a, b in mids:
                oid += 1
                joined.append([(a, b, 0.0)]); ids.append(-oid)          # negative id = paint comes from mid_paint
            mid_paint = C.junction_fillets(mids, R=float(I.get("cl_fillet_mm") or 1500))
    for k, pcs in zip(ids, joined):
        mid = k < 0
        k = abs(k)
        for a, b, bu in pcs:
            if math.hypot(b[0] - a[0], b[1] - a[1]) < 1.0:
                continue
            if abs(bu) < 1e-9:
                pts = [a, b]
            else:                                  # arcs as <= 10 degree chords (CLEXPORT)
                n = max(1, int(math.ceil(math.degrees(4.0 * math.atan(abs(bu))) / 10.0 - 1e-9)))
                pts = [C.seg_point(a, b, bu, s / float(n)) for s in range(n + 1)]
                pts[0], pts[-1] = a, b
            for s in range(len(pts) - 1):
                p, q = pts[s], pts[s + 1]
                cl_rows.append([R1(p[0]), R1(p[1]), R1(q[0]), R1(q[1]), k, "revit-" + src])
                edge_rows.append([R1(p[0]), R1(p[1]), R1(q[0]), R1(q[1]), CL, "revit-" + src])
            if not mid:
                path_rows.append([R2(a[0]), R2(a[1]), R2(b[0]), R2(b[1]), round(bu, 8), CL, "BYLAYER", k])
    for a, b, bu in mid_paint:
        oid += 1
        path_rows.append([R2(a[0]), R2(a[1]), R2(b[0]), R2(b[1]), round(bu, 8), CL, "BYLAYER", oid])
    join_info = {"objects": len(cl_chains), "welded": rep["welded"], "snapped": rep["snapped"],
                 "extended": rep["extended"], "loose_ends": rep["loose"], "lane_pairs": lane_rep}
    if lane_rep and lane_rep["pairs"]:
        for tt in lane_rep.get("turns", []):
            notes.append("CHECK two-lane turn: the lanes' throat paired too (middle line at %d,%d, lanes %d mm apart) - "
                         "the middle line follows the turn and meets the crossing aisle square on" % tuple(tt))
        notes.append("two-lane aisles: %d pairs of lane centrelines (%s mm apart) replaced by one centreline in the "
                     "middle; %d lane corner / merge pieces dropped; %d middle-line ends joined"
                     % (len(lane_rep["pairs"]), "/".join(sorted(set(str(p[2]) for p in lane_rep["pairs"]))),
                        lane_rep["dropped"], len(lane_rep["joined"])))
    notes.append("centreline joined: %d ends welded (< 60 mm), %d snapped (< 1 m), %d extended to a crossing aisle; "
                 "%d loose ends left (aisle ends / ramps - check them)"
                 % (rep["welded"], len(rep["snapped"]), len(rep["extended"]), len(rep["loose"])))

if n_symbols:
    notes.append("%d aisle-layer pieces skipped as symbols (small closed outlines < 3 m and what lies inside them)" % n_symbols)
if not cl_rows:
    notes.append("CHECK no centreline found (source=%s, layer/style %s)" % (src, CL if src == "cad" else C.STYLE_CL))
for _b in bridged:
    notes.append("CHECK boundary bridge: %d mm piece on layer '%s' joins two %s ends at %s / %s - painted as boundary"
                 % (_b[1], _b[0], ED, _b[2], _b[3]))

# ---------------------------------------------------------------- crosswalks
cw_rows = []
if src == "lines":
    for k, ln in enumerate(cw_lines):
        p, q = C.xy(ln.GetEndPoint(0)), C.xy(ln.GetEndPoint(1))
        L = math.hypot(q[0] - p[0], q[1] - p[1])
        if L < 1000:
            continue
        n = int(math.floor(L / 250.0)) + 1               # CROSSWALK: 100 paint / 150 gap, centred between the picks
        ux, uy = (q[0] - p[0]) / L, (q[1] - p[1]) / L
        mx, my = (p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0
        h = (n - 1) * 125.0
        a = (mx - ux * h, my - uy * h); b = (mx + ux * h, my + uy * h)
        if inside(mx, my):
            cw_rows.append(["array", R1(a[0]), R1(a[1]), R1(b[0]), R1(b[1]), R1(mx), R1(my), R1(2 * h), n, "line%d" % k, C.STYLE_CW])
elif src == "cad":
    # DWG blocks are flattened on import (block names are lost): find crosswalks from the geometry instead -
    # >= 5 parallel bars 900-1100 long on cw_layers, centres in a row across the bars at ~250 spacing.
    bars = []
    for lay, o in curves:
        if not C.match_any(lay.split("$")[-1], CWL) and not C.match_any(lay, CWL):
            continue
        for a, b, bu in pieces(o):
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            if abs(bu) < 1e-6 and 900 <= L <= 1100:
                bars.append(((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0, (b[0] - a[0]) / L, (b[1] - a[1]) / L, lay))
    used = [False] * len(bars)
    for i in range(len(bars)):
        if used[i]:
            continue
        grp = [i]; used[i] = True
        changed = True
        while changed:
            changed = False
            for j in range(len(bars)):
                if used[j]:
                    continue
                bj = bars[j]
                for k in grp:
                    bk = bars[k]
                    if abs(bj[2] * bk[3] - bj[3] * bk[2]) < 0.03 and math.hypot(bj[0] - bk[0], bj[1] - bk[1]) < 320:
                        grp.append(j); used[j] = True; changed = True
                        break
        if len(grp) < 5:
            continue
        pts = [(bars[k][0], bars[k][1]) for k in grp]
        best = (0, None, None)
        for a in pts:
            for b in pts:
                d = math.hypot(b[0] - a[0], b[1] - a[1])
                if d > best[0]:
                    best = (d, a, b)
        d, a, b = best
        mx, my = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
        if inside(mx, my):
            cw_rows.append(["array", R1(a[0]), R1(a[1]), R1(b[0]), R1(b[1]), R1(mx), R1(my), R1(d), len(grp), "geo%d" % len(cw_rows), bars[grp[0]][4]])
    if not cw_rows:
        notes.append("no crosswalks found in the DWG geometry (looked for >=5 parallel 1 m bars on %s)" % CWL)

# ---------------------------------------------------------------- columns (host + linked), wall-columns
col_rows = []
z0, z1 = z_level + 100.0, z_level + 1500.0
def add_box(e, tf, lay):
    bb = e.get_BoundingBox(None)
    if bb is None:
        return
    pts = []
    for x_ in (bb.Min.X, bb.Max.X):
        for y_ in (bb.Min.Y, bb.Max.Y):
            for z_ in (bb.Min.Z, bb.Max.Z):
                pts.append(tf.OfPoint(DB.XYZ(x_, y_, z_)))
    xs = [p.X * C.FT for p in pts]; ys = [p.Y * C.FT for p in pts]; zs = [p.Z * C.FT for p in pts]
    if max(zs) < z0 or min(zs) > z1:
        return
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    if min(w, h) < 100 or min(w, h) >= 3000 or max(w, h) >= 10000:     # COLEXPORT: short < 3 m, long < 10 m
        return
    cx, cy = (max(xs) + min(xs)) / 2.0, (max(ys) + min(ys)) / 2.0
    if not inside(cx, cy):
        return False
    if COL_STRIP > 0 and _col_strips(e, tf, w * h, lay):
        return True
    col_rows.append([int(round(min(xs))), int(round(min(ys))), int(round(max(xs))), int(round(max(ys))), lay])
    return True


COL_STRIP = float(I.get("col_strip_mm", 20.0) or 0.0)
col_stats = {"slanted_columns": 0, "strips": 0}


def _col_strips(e, tf, box_area, lay):
    """rotated / round footprint -> x-strips COL_STRIP wide that follow the outline (True if written)"""
    # a column cut by slabs has one bottom face per piece (same outline repeated): keep each outline once
    polys, seen_ = [], set()
    for pts in _footprints(e, tf):
        xs_ = [p[0] for p in pts]; ys_ = [p[1] for p in pts]
        key = (int(round(min(xs_) / 5)), int(round(min(ys_) / 5)), int(round(max(xs_) / 5)), int(round(max(ys_) / 5)))
        if key in seen_:
            continue
        seen_.add(key)
        a = 0.0
        for i in range(len(pts)):
            a += pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
        bba = (max(xs_) - min(xs_)) * (max(ys_) - min(ys_))
        polys.append((pts, bba > 0 and abs(a) / 2.0 < 0.95 * bba))
    if not any(s for _, s in polys):
        return False                                    # upright rectangles: the box is exact
    col_stats["slanted_columns"] += 1
    for pts, slanted in polys:
        if not slanted:
            xs_ = [p[0] for p in pts]; ys_ = [p[1] for p in pts]
            col_rows.append([int(round(min(xs_))), int(round(min(ys_))), int(round(max(xs_))), int(round(max(ys_))), lay])
            continue
        for bx in _strip_boxes(pts):
            col_rows.append(bx + [lay])
            col_stats["strips"] += 1
    return True


STRIP_ERR = float(I.get("strip_err_mm", 12.0) or 12.0)


def _strip_boxes(pts, err=None):
    """boxes of thin strips that follow a slanted / round outline. Strips run across x (or y, whichever is longer per
    strip), each as wide as lets its box stick out past the real outline by at most err mm (default 12, below the
    engine's 15 mm overlap tolerance): width = err / max |sin| (x-strips) or |cos| (y-strips) of the outline's edges
    (edges >= 100 mm), capped 5..250 mm. 254HQV Ham 5, 2026-11-20: the CAD border lies ON the face of the slanted
    retaining walls; 250 mm slices along the wall stuck out ~125 mm and cut 10 m stretches of border away."""
    err = STRIP_ERR if err is None else err
    smax = cmax = 0.0
    n = len(pts)
    for i in range(n):
        dx = pts[(i + 1) % n][0] - pts[i][0]; dy = pts[(i + 1) % n][1] - pts[i][1]
        L = math.hypot(dx, dy)
        if L < 100.0:
            continue
        smax = max(smax, abs(dy) / L); cmax = max(cmax, abs(dx) / L)
    wx = 250.0 if smax < 1e-6 else min(250.0, max(5.0, err / smax))     # x-strips: error = width * |sin|
    wy = 250.0 if cmax < 1e-6 else min(250.0, max(5.0, err / cmax))     # y-strips: error = width * |cos|
    ux, uy, s = (1.0, 0.0, wx) if wx >= wy else (0.0, 1.0, wy)
    out = []
    ss = [p[0] * ux + p[1] * uy for p in pts]
    k = min(ss)
    while k < max(ss) - 0.5:
        part = _clip_half(_clip_half(pts, ux, uy, k, 1.0), ux, uy, k + s, -1.0)
        if len(part) >= 3:
            px = [p[0] for p in part]; py = [p[1] for p in part]
            if max(px) - min(px) >= 1.0 and max(py) - min(py) >= 1.0:
                out.append([int(round(min(px))), int(round(min(py))), int(round(max(px))), int(round(max(py)))])
        k += s
    return out

# walls -> footprint boxes. Footprint = the wall solid's bottom face(s) (joins and real thickness included, whatever
# the location line). An axis-aligned footprint is written as its own box; a slanted / curved one is cut into
# slices of WALL_SLICE mm along its longest edge and each slice's box is written (a box of the whole slanted wall
# would block half the aisle).
WALL_SLICE = 250.0
_gopt = DB.Options()
wall_stats = {"walls": 0, "boxes": 0, "no_footprint": 0}

def _clip_half(poly, ux, uy, k, sgn):
    """keep the part of poly where sgn*(p.u - k) >= 0"""
    out = []
    n = len(poly)
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        vp = sgn * (p[0] * ux + p[1] * uy - k); vq = sgn * (q[0] * ux + q[1] * uy - k)
        if vp >= 0:
            out.append(p)
        if (vp >= 0) != (vq >= 0):
            f = vp / (vp - vq)
            out.append((p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f))
    return out

def _footprints(e, tf):
    polys = []
    geo = e.get_Geometry(_gopt)
    if geo is None:
        return polys
    stack = list(geo)
    while stack:
        o = stack.pop()
        if isinstance(o, DB.GeometryInstance):
            stack += list(o.GetInstanceGeometry())
            continue
        if not isinstance(o, DB.Solid) or o.Volume <= 1e-9:
            continue
        for f in o.Faces:
            if not isinstance(f, DB.PlanarFace) or tf.OfVector(f.FaceNormal).Z > -0.99:
                continue
            for cl in f.GetEdgesAsCurveLoops():
                pts = []
                for c in cl:
                    for p in list(c.Tessellate())[:-1]:
                        q = tf.OfPoint(p)
                        pts.append((q.X * C.FT, q.Y * C.FT))
                if len(pts) >= 3:
                    polys.append(pts)
    return polys

def add_wall(e, tf, lay):
    bb = e.get_BoundingBox(None)
    if bb is None:
        return
    zs = []
    for z_ in (bb.Min.Z, bb.Max.Z):
        zs.append(tf.OfPoint(DB.XYZ(bb.Min.X, bb.Min.Y, z_)).Z * C.FT)
    if max(zs) < z0 or min(zs) > z1:
        return
    polys = _footprints(e, tf)
    if not polys:
        wall_stats["no_footprint"] += 1
        return
    wall_stats["walls"] += 1
    seen_ = set()
    for pts in polys:
        key = tuple(int(round(v / 5)) for p in pts[:4] for v in p)     # same outline repeated (wall cut by slabs)
        if key in seen_:
            continue
        seen_.add(key)
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        area = 0.0
        for i in range(len(pts)):
            area += pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1]
        area = abs(area) / 2.0
        bbox_area = (max(xs) - min(xs)) * (max(ys) - min(ys))
        if bbox_area <= 0:
            continue
        if area >= 0.95 * bbox_area:
            boxes = [[int(round(min(xs))), int(round(min(ys))), int(round(max(xs))), int(round(max(ys)))]]  # upright: exact
        else:
            boxes = _strip_boxes(pts)                     # slanted / curved: thin strips that follow the faces
        for b in boxes:
            if inside((b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0):
                col_rows.append(b + [lay])
                wall_stats["boxes"] += 1

def scan(d, tf, tag):
    for cat, lay in ((DB.BuiltInCategory.OST_StructuralColumns, "S-COLS"), (DB.BuiltInCategory.OST_Columns, "A-COLS"),
                     (DB.BuiltInCategory.OST_Walls, "WALL-COL")):
        for e in DB.FilteredElementCollector(d).OfCategory(cat).WhereElementIsNotElementType():
            if lay == "WALL-COL":
                # wall-columns = short STRUCTURAL walls only (COLEXPORT reads *S-WALL*), not architectural partitions
                sp = e.get_Parameter(DB.BuiltInParameter.WALL_STRUCTURAL_SIGNIFICANT)
                is_col = sp is not None and sp.AsInteger() == 1 and add_box(e, tf, tag + lay)
                if not is_col and I.get("revit_walls", True):
                    add_wall(e, tf, tag + "WALL")              # every other wall: footprint boxes
                continue
            add_box(e, tf, tag + lay)

links = []
if I.get("revit_columns", True):
    scan(doc, DB.Transform.Identity, "")
    for li in (DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance) if I.get("use_links", True) else []):
        ld = li.GetLinkDocument()
        if ld is None:
            continue
        n0 = len(col_rows)
        scan(ld, li.GetTotalTransform(), "LINK:")
        links.append({"link": ld.Title, "boxes": len(col_rows) - n0})
# DWG columns (cad source only): closed outlines on col_layers, same size filter as COLEXPORT
if src == "cad" and I.get("col_layers"):
    n0 = len(col_rows)
    for lay, o in curves:
        if not C.match_any(lay, I["col_layers"]):
            continue
        pts = chord_pts(o)
        if len(pts) < 4 or math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) > 1.0:
            continue                                   # closed outlines only
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        if min(w, h) < 100 or min(w, h) >= 3000 or max(w, h) >= 10000:
            continue
        if inside((max(xs) + min(xs)) / 2.0, (max(ys) + min(ys)) / 2.0):
            col_rows.append([int(round(min(xs))), int(round(min(ys))), int(round(max(xs))), int(round(max(ys))), lay])
    links.append({"dwg_columns": len(col_rows) - n0, "layers": I["col_layers"]})
# duplicates (same box from a column and its wall stub, or host + link)
seen, cols = set(), []
for r in col_rows:
    k = (r[0], r[1], r[2], r[3])          # exact: thin strips (< 20 mm) must not merge
    if k not in seen:
        seen.add(k); cols.append(r)

# ---------------------------------------------------------------- base point
base = (0.0, 0.0)
if I.get("base"):
    base = tuple(float(s) for s in I["base"].split(","))
else:
    gx = gy = None
    for g in DB.FilteredElementCollector(doc).OfClass(DB.Grid):
        if C.norm(g.Name) == "x1":
            gx = g
        elif C.norm(g.Name) == "y1":
            gy = g
    if gx is not None and gy is not None:
        # 2D intersection of the two grid lines (as unbounded lines), in mm
        (p1, p2), (q1, q2) = [(C.xy(g.Curve.GetEndPoint(0)), C.xy(g.Curve.GetEndPoint(1))) for g in (gx, gy)]
        d1 = (p2[0] - p1[0], p2[1] - p1[1]); d2 = (q2[0] - q1[0], q2[1] - q1[1])
        den = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(den) > 1e-6:
            t = ((q1[0] - p1[0]) * d2[1] - (q1[1] - p1[1]) * d2[0]) / den
            base = (p1[0] + d1[0] * t, p1[1] + d1[1] * t)
        else:
            notes.append("grids X1 and Y1 are parallel: base point 0,0")
    else:
        notes.append("no grids X1/Y1: base point 0,0 (only an offset for the arrow table)")

# ---------------------------------------------------------------- write
run = I.get("run_dir") or C.new_run_folder(doc, "ham" + LEVEL_NO)
if not os.path.isdir(run):
    os.makedirs(run)
C.write_csv(os.path.join(run, "centreline.csv"), cl_rows, ["ax", "ay", "bx", "by", "id", "source"])
if ramp_rows:
    C.write_csv(os.path.join(run, "ramps.csv"), ramp_rows, ["ax", "ay", "bx", "by", "id", "source"])
C.write_csv(os.path.join(run, "edges.csv"), edge_rows, ["ax", "ay", "bx", "by", "layer", "source"])
C.write_csv(os.path.join(run, "paths.csv"), path_rows, ["ax", "ay", "bx", "by", "bulge", "layer", "lt", "id"])
C.write_csv(os.path.join(run, "columns.csv"), cols, ["x0", "y0", "x1", "y1", "layer"])
C.write_csv(os.path.join(run, "crosswalks.csv"), cw_rows, ["kind", "x1", "y1", "x2", "y2", "cx", "cy", "span", "bars", "handle", "layer"])
C.write_text(os.path.join(run, "base.txt"), ["%.1f,%.1f" % base])
REF_F = ["x", "y", "family", "type", "rot_deg", "mirrored", "hand_x", "hand_y", "facing_x", "facing_y"]
if reference["arrows"]:
    C.write_csv(os.path.join(run, "reference_arrows.csv"), reference["arrows"], REF_F)
if reference["bumps"]:
    C.write_csv(os.path.join(run, "reference_bumps.csv"), reference["bumps"], REF_F)
summary = {
    "model": doc.Title, "view": view.Name, "view_id": view.Id.Value, "level": level.Name, "level_no": LEVEL_NO,
    "level_elev_mm": round(z_level, 1), "source": src, "imports": imports, "cl_layer": CL, "edge_layer": ED,
    "area": area, "base": base,
    "counts": {"centreline": len(cl_rows), "ramps": len(ramp_rows), "edges": len(edge_rows), "paths": len(path_rows),
               "columns": len(cols), "crosswalks": len(cw_rows)},
    "walls": wall_stats,
    "column_strips": col_stats,
    "links": links, "group": group_info, "join": join_info, "notes": notes, "run_dir": run,
}
with open(os.path.join(run, "export.json"), "w", encoding="utf-8") as f:
    json.dump(summary, f, ensure_ascii=False, indent=1)
result = summary
