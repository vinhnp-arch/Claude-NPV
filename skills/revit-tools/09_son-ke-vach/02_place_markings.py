# -*- coding: utf-8 -*-
"""02_place_markings.py - place the son ke vach markings of ONE level from a run folder into the open Revit model.

pyRevit agent: run_modify, engine=cpython, workspace = this folder. MODIFIES THE MODEL -> always dry_run first.
Reads (run folder, made by 01_export_geometry.py + run-engine.ps1): export.json, base.txt, arrows.csv, bumps.csv,
paint.csv, crosswalks.csv. Writes placed.csv (one row per created element) into the run folder.

What it creates (Comments of every element = 'AV_SKV Ham N | <run folder name>'):
  - families AV_SKV_Mui ten / AV_SKV_Go giam toc + AV.SKV line styles, if the model has none (skv_families)
  - arrows   : AV_SKV_Mui ten, type = arrows.csv 'type' (S L R LR LS RS LRS), at the arrow centre, rotation rotDeg
  - bumps    : AV_SKV_Go giam toc, centre = CAD insert + R(rot)*(800,195), rotation rot
  - paint    : 2 mm floors at +2 mm (like P5 '1- KeVach_2mm'), one per paint piece
                 edge    -> AV_SKV_Vien 2mm        200 wide, solid
                 centre  -> AV_SKV_Tim 2mm         150 wide, dashes 1800/1800 restarting at every vertex
                 centre1 -> AV_SKV_Tim 1 chieu 2mm 150 wide, dashed (one-way, white in CAD)
  - crosswalk bars (crosswalks.csv 'array' rows): 100 x 1000 bars, one floor per crosswalk, AV_SKV_Vien 2mm
Materials AV_SKV_Son vien / tim / tim 1 chieu: colours are the CAD plot colours (8, 187/150/2, 7) - Can xac nhan lai.
Re-run guard: if the level already has elements tagged 'AV_SKV Ham N', nothing is placed (never deletes).

inputs:
  run_dir        (required) the run folder
  skip           optional list/comma text of: arrows, bumps, paint, crosswalks
  allow_existing true = place even if 'AV_SKV Ham N' elements already exist on the level (default false)
  group_name     model group holding everything placed (user 2026-10-23), default 'son ke vach B<N>';
                 "" = no group. Stops before placing if a model group type of that name already exists.
"""
import importlib, json, math, os
from pyrevit.api import DB
import skv_common as C
import skv_families as F
importlib.reload(C)
importlib.reload(F)

I = inputs if isinstance(inputs, dict) else {}
RUN = I["run_dir"]
exp = json.load(open(os.path.join(RUN, "export.json"), encoding="utf-8"))
N = str(exp["level_no"])
level = C.level_by_name(doc, exp["level"])
if level is None:
    raise Exception("level not found: %s" % exp["level"])
skip = I.get("skip") or []
if isinstance(skip, str):
    skip = [s.strip() for s in skip.split(",") if s.strip()]
TAGP = C.TAG % N
TAG = u"%s | %s" % (TAGP, os.path.basename(RUN.rstrip("\\/")))
Z = level.ProjectElevation                       # feet, internal origin
bx, by = [float(v) for v in open(os.path.join(RUN, "base.txt")).read().strip().split(",")]
checks = []

existing = C.tagged(doc, level, TAGP)
if existing and not I.get("allow_existing"):
    raise Exception("level %s already has %d elements tagged '%s' - nothing placed (delete or retag them yourself, "
                    "or pass allow_existing=true)" % (level.Name, len(existing), TAGP))

# model group for everything placed (user 2026-10-23: "group everything ... name the group son ke vach Bx")
GROUP_NAME = I.get("group_name", u"son ke vach B%s" % N)
if GROUP_NAME:
    for gt in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_IOSModelGroups).WhereElementIsElementType():
        if gt.Name == GROUP_NAME:
            raise Exception("a model group '%s' already exists (id %d) - nothing placed (pass another group_name)"
                            % (GROUP_NAME, gt.Id.Value))

# ---------------------------------------------------------------- families + line styles (own transactions)
fam = F.ensure_families(doc, app)
arrow_syms = F.symbols(doc, F.ARROW_FAMILY)
bump_syms = F.symbols(doc, F.BUMP_FAMILY)

def P(x_mm, y_mm):
    return DB.XYZ(x_mm * C.MM, y_mm * C.MM, Z)

# ---------------------------------------------------------------- floor types / materials
PAINT_TYPES = {  # kind -> (floor type, material, rgb, stripe width mm, dashed)
    "edge": (u"AV_SKV_Vien 2mm", u"AV_SKV_Son vien", (128, 128, 128), 200.0, False),
    "centre": (u"AV_SKV_Tim 2mm", u"AV_SKV_Son tim", (187, 150, 2), 150.0, True),
    "centre1": (u"AV_SKV_Tim 1 chieu 2mm", u"AV_SKV_Son tim 1 chieu", (255, 255, 255), 150.0, True),
}

def solid_fill_id():
    for fp in DB.FilteredElementCollector(doc).OfClass(DB.FillPatternElement):
        p = fp.GetFillPattern()
        if p.IsSolidFill and p.Target == DB.FillPatternTarget.Drafting:
            return fp.Id
    return DB.ElementId.InvalidElementId

def ensure_material(name, rgb):
    for m in DB.FilteredElementCollector(doc).OfClass(DB.Material):
        if m.Name == name:
            return m.Id
    mid = DB.Material.Create(doc, name)
    m = doc.GetElement(mid)
    c = DB.Color(rgb[0], rgb[1], rgb[2])
    m.Color = c
    m.SurfaceForegroundPatternId = solid_fill_id()
    m.SurfaceForegroundPatternColor = c
    return mid

def ensure_floor_type(name, mat_id):
    fts = list(DB.FilteredElementCollector(doc).OfClass(DB.FloorType))
    for ft in fts:
        if C.type_name(ft) == name:
            return ft.Id
    src = [ft for ft in fts if not ft.IsFoundationSlab and ft.GetCompoundStructure() is not None][0]
    ft = src.Duplicate(name)
    # keep the floor type's own structure settings (end caps etc.), replace its layers by one 2 mm paint layer
    cs = ft.GetCompoundStructure()
    from System.Collections.Generic import List
    lay = List[DB.CompoundStructureLayer]()
    lay.Add(DB.CompoundStructureLayer(2.0 * C.MM, DB.MaterialFunctionAssignment.Finish1, mat_id))
    cs.SetLayers(lay)
    cs.StructuralMaterialIndex = -1
    cs.VariableLayerIndex = -1
    ft.SetCompoundStructure(cs)
    return ft.Id

# ---------------------------------------------------------------- paint geometry (pure 2D, no Revit booleans)
# Every stripe is outlined in plain 2D: the chain is turned into points (arcs as chords of <= 5 deg, ~1.4 mm off at
# R1500), offset +-w/2 with mitred joins (like a wide LWPOLYLINE) and closed into ONE polygon. Closed chains
# (boundary around an island) give an outer + inner ring. Dashes are cut per segment (pattern restarts at every
# vertex) and dashes that meet at a vertex are chained first, so they give one clean outline, not touching loops.
ARC_STEP_DEG = 5.0

def sub_seg(a, b, bu, t0, t1):
    """part t0..t1 of a straight/bulged segment -> (a', b', bulge')"""
    p0, p1 = C.seg_point(a, b, bu, t0), C.seg_point(a, b, bu, t1)
    if abs(bu) < 1e-9:
        return (p0, p1, 0.0)
    sweep = 4.0 * math.atan(bu) * (t1 - t0)
    return (p0, p1, math.tan(sweep / 4.0))

def seg_points(a, b, bu):
    """segment -> points from a to b (b included), arcs as short chords"""
    if abs(bu) < 1e-9:
        return [a, b]
    sweep = abs(4.0 * math.degrees(math.atan(bu)))
    n = max(2, int(math.ceil(sweep / ARC_STEP_DEG)))
    return [C.seg_point(a, b, bu, float(i) / n) for i in range(n + 1)]

def chain_points(segs):
    pts = [segs[0][0]]
    for a, b, bu in segs:
        for p in seg_points(a, b, bu)[1:]:
            if math.hypot(p[0] - pts[-1][0], p[1] - pts[-1][1]) > 0.5:
                pts.append(p)
    return pts

def _unit_normal(p, q):
    L = math.hypot(q[0] - p[0], q[1] - p[1]) or 1.0
    return (-(q[1] - p[1]) / L, (q[0] - p[0]) / L)          # left normal

def offset_points(pts, h, closed):
    """polyline -> offset polyline at distance h (left; negative = right), mitred joins, bevel past 150 deg"""
    n = len(pts)
    out = []
    for i in range(n):
        if not closed and i == 0:
            nn = _unit_normal(pts[0], pts[1]); out.append((pts[0][0] + nn[0] * h, pts[0][1] + nn[1] * h)); continue
        if not closed and i == n - 1:
            nn = _unit_normal(pts[-2], pts[-1]); out.append((pts[-1][0] + nn[0] * h, pts[-1][1] + nn[1] * h)); continue
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
        n1, n2 = _unit_normal(p0, p1), _unit_normal(p1, p2)
        d = 1.0 + n1[0] * n2[0] + n1[1] * n2[1]
        if d < 0.134:                                          # turn > 150 deg: bevel
            out.append((p1[0] + n1[0] * h, p1[1] + n1[1] * h)); out.append((p1[0] + n2[0] * h, p1[1] + n2[1] * h))
        else:
            out.append((p1[0] + (n1[0] + n2[0]) * h / d, p1[1] + (n1[1] + n2[1]) * h / d))
    return out

def poly_loop(pts):
    """closed polygon (mm points) -> CurveLoop; edges shorter than 1 mm are merged away"""
    clean = []
    for p in pts:
        if not clean or math.hypot(p[0] - clean[-1][0], p[1] - clean[-1][1]) >= 1.0:
            clean.append(p)
    while len(clean) > 3 and math.hypot(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1]) < 1.0:
        clean.pop()
    if len(clean) < 3:
        return None
    cl = DB.CurveLoop()
    for i in range(len(clean)):
        a, b = clean[i], clean[(i + 1) % len(clean)]
        cl.Append(DB.Line.CreateBound(P(*a), P(*b)))
    return cl

def chain_outline(segs, width, closed):
    """chain of segments -> list of CurveLoops for one floor (open: 1 loop, closed: outer + inner)"""
    pts = chain_points(segs)
    h = width / 2.0
    if closed:
        if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1.0:
            pts = pts[:-1]
        return [l for l in (poly_loop(offset_points(pts, h, True)), poly_loop(offset_points(pts, -h, True))) if l]
    if len(pts) < 2:
        return []
    l = poly_loop(offset_points(pts, h, False) + list(reversed(offset_points(pts, -h, False))))
    return [l] if l else []

def dash_chains(segs, dash=1800.0, gap=1800.0):
    """ROAD_1800_1800 with PLINEGEN off: the pattern restarts at every vertex; a segment shorter than one pattern
    (3600) is drawn continuous (AutoCAD behaviour). Dashes touching at a vertex are joined into one chain."""
    dashes = []
    for a, b, bu in segs:
        L = C.seg_length(a, b, bu)
        if L < dash + gap:
            dashes.append((a, b, bu)); continue
        s = 0.0
        while s < L - 1.0:
            e = min(s + dash, L)
            if e - s > 50.0:
                dashes.append(sub_seg(a, b, bu, s / L, e / L))
            s += dash + gap
    chains = []
    for d in dashes:
        if chains and math.hypot(chains[-1][-1][1][0] - d[0][0], chains[-1][-1][1][1] - d[0][1]) < 1.0:
            chains[-1].append(d)
        else:
            chains.append([d])
    return chains

def seg_tangent(a, b, bu, at_end):
    t0, t1 = (0.999, 1.0) if at_end else (0.0, 0.001)
    p, q = C.seg_point(a, b, bu, t0), C.seg_point(a, b, bu, t1)
    L = math.hypot(q[0] - p[0], q[1] - p[1]) or 1.0
    return ((q[0] - p[0]) / L, (q[1] - p[1]) / L)

def split_cusps(segs, max_turn_deg=120.0):
    """break a chain where the direction turns back by more than max_turn_deg - the 'star' of R1500 fillets at a
    crossroads meets in cusps, and a wide stripe through a cusp overlaps itself (fine in CAD, invalid in a floor)"""
    out = [[segs[0]]]
    lim = math.cos(math.radians(max_turn_deg))
    for prev, s in zip(segs, segs[1:]):
        t1 = seg_tangent(*prev, at_end=True); t2 = seg_tangent(*s, at_end=False)
        if t1[0] * t2[0] + t1[1] * t2[1] < lim:
            out.append([s])
        else:
            out[-1].append(s)
    return out

def stripe_groups(segs, width, dashed, closed, what):
    """paint piece -> loop groups, one floor each. Normally ONE group (dash outlines never touch after chaining).
    A piece with cusps is split there and its parts alternate between TWO floors, so the parts meeting at a cusp
    are never in the same sketch."""
    parts = split_cusps(segs)
    cusped = len(parts) > 1
    chains = []
    for p in parts:
        chains += dash_chains(p) if dashed else [p]
    groups = [[], []]
    for k, ch in enumerate(chains):
        try:
            groups[k % 2 if cusped else 0] += chain_outline(ch, width, closed and not dashed and not cusped)
        except Exception as ex:
            checks.append("CHECK %s: a stripe outline failed (%s)" % (what, str(ex)[:60]))
    return [g for g in groups if g]

def is_closed(segs):
    return len(segs) > 2 and math.hypot(segs[0][0][0] - segs[-1][1][0], segs[0][0][1] - segs[-1][1][1]) < 1.0

def netlist(loops):
    from System.Collections.Generic import List
    out = List[DB.CurveLoop]()
    for l in loops:
        out.Add(l)
    return out

def pieces_from_csv():
    pcs, order = {}, []
    for r in C.read_csv(os.path.join(RUN, "paint.csv")):
        k = r["piece"]
        if k not in pcs:
            pcs[k] = {"kind": r["kind"], "v": []}; order.append(k)
        pcs[k]["v"].append((float(r["x"]), float(r["y"]), float(r["bulge"] or 0)))
    return [(k, pcs[k]) for k in order]

def segments(v):
    """vertices (x, y, bulge of the segment that STARTS here, LWPOLYLINE convention) -> [(a, b, bulge)]"""
    out = []
    for i in range(len(v) - 1):
        a, b = (v[i][0], v[i][1]), (v[i + 1][0], v[i + 1][1])
        if math.hypot(b[0] - a[0], b[1] - a[1]) > 1.0:
            out.append((a, b, v[i][2]))
    return out

def make_floor(loops, ftype_id, what):
    try:
        fl = DB.Floor.Create(doc, netlist(loops), ftype_id, level.Id)
    except Exception as ex:
        checks.append("CHECK floor not created (%s): %s" % (what, str(ex)[:120]))
        return None
    fl.get_Parameter(DB.BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM).Set(2.0 * C.MM)
    sp = fl.get_Parameter(DB.BuiltInParameter.FLOOR_PARAM_IS_STRUCTURAL)
    if sp and not sp.IsReadOnly:
        sp.Set(0)
    fl.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(TAG)
    return fl

# ---------------------------------------------------------------- warnings
# Floor sketches made from slightly slanted CAD geometry raise one harmless "Line in Sketch is slightly off axis"
# warning per line (hundreds per level). Only THAT warning is dismissed here and counted; every other warning or
# error is left for Revit / the agent to report.
# Paint floors also overlap each other on purpose (crosswalk bars over boundary stripes, centreline ends on a
# boundary) - "Highlighted floors overlap" is dismissed ONLY when every floor involved is one of ours (tag check).
OFF_AXIS = {"n": 0, "overlap": 0, "tagp": TAGP}
# pythonnet registers a .NET-derived class only once per Revit session: build it once, keep it in builtins,
# and hand each run's counters/tag over through builtins._AV_SKV_FP_STATE
import builtins
builtins._AV_SKV_FP_STATE = OFF_AXIS
if getattr(builtins, "_AV_SKV_FP_CLASS", None) is None:
    class _AVSKVFailureFilter(DB.IFailuresPreprocessor):
        __namespace__ = "AV_SKV_place"
        def PreprocessFailures(self, fa):
            import builtins as _b
            st = _b._AV_SKV_FP_STATE
            d = fa.GetDocument()
            for m in list(fa.GetFailureMessages()):
                if m.GetSeverity() != DB.FailureSeverity.Warning:
                    continue
                txt = m.GetDescriptionText() or ""
                if "off axis" in txt:
                    fa.DeleteWarning(m)
                    st["n"] += 1
                elif "floors overlap" in txt:
                    els = [d.GetElement(i) for i in m.GetFailingElementIds()]
                    els = [e for e in els if e is not None]
                    ok = True
                    for e in els:
                        p = e.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
                        if not (p and (p.AsString() or "").startswith(st["tagp"])):
                            ok = False
                    if els and ok:
                        fa.DeleteWarning(m)
                        st["overlap"] += 1
            return DB.FailureProcessingResult.Continue
    builtins._AV_SKV_FP_CLASS = _AVSKVFailureFilter
_OffAxisFilter = builtins._AV_SKV_FP_CLASS

# ---------------------------------------------------------------- place (one transaction)
placed = []
t = DB.Transaction(doc, u"AV_SKV Ham %s" % N)
fho = t.GetFailureHandlingOptions()
fho.SetFailuresPreprocessor(_OffAxisFilter())
t.SetFailureHandlingOptions(fho)
t.Start()
try:
    styles = C.ensure_line_styles(doc)
    ftypes = {k: ensure_floor_type(v[0], ensure_material(v[1], v[2])) for k, v in PAINT_TYPES.items()}
    for s in list(arrow_syms.values()) + list(bump_syms.values()):
        if not s.IsActive:
            s.Activate()
    doc.Regenerate()

    def instance(sym, x, y, rot_deg, kind, label):
        inst = doc.Create.NewFamilyInstance(P(x, y), sym, level, DB.Structure.StructuralType.NonStructural)
        off = inst.get_Parameter(DB.BuiltInParameter.INSTANCE_FREE_HOST_OFFSET_PARAM)
        if off and not off.IsReadOnly:
            off.Set(0.0)
        if abs(rot_deg) > 1e-6:
            axis = DB.Line.CreateBound(P(x, y), P(x, y) + DB.XYZ.BasisZ)
            DB.ElementTransformUtils.RotateElement(doc, inst.Id, axis, math.radians(rot_deg))
        inst.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set(TAG)
        placed.append({"id": inst.Id.Value, "kind": kind, "type": label, "x": round(x), "y": round(y), "info": round(rot_deg, 2)})

    if "arrows" not in skip:
        for r in C.read_csv(os.path.join(RUN, "arrows.csv")):
            typ = r["type"]
            if typ not in arrow_syms:
                checks.append("CHECK arrow type %s has no family type - skipped" % typ); continue
            instance(arrow_syms[typ], float(r["X_mm"]) + bx, float(r["Y_mm"]) + by, float(r["rotDeg"]), "arrow", typ)

    if "bumps" not in skip:
        for r in C.read_csv(os.path.join(RUN, "bumps.csv")):
            rot = float(r["rot"]); a = math.radians(rot)
            x = float(r["x"]) + 800.0 * math.cos(a) - 195.0 * math.sin(a)
            y = float(r["y"]) + 800.0 * math.sin(a) + 195.0 * math.cos(a)
            instance(bump_syms[F.BUMP_TYPE], x, y, rot, "bump", F.BUMP_TYPE)

    if "paint" not in skip:
        for key, pc in pieces_from_csv():
            kind = pc["kind"] if pc["kind"] in PAINT_TYPES else "edge"
            ftype, _, _, width, dashed = PAINT_TYPES[kind]
            segs = segments(pc["v"])
            if not segs:
                continue
            what = "paint piece %s (%s)" % (key, kind)
            groups = stripe_groups(segs, width, dashed, is_closed(segs), what)
            if not groups:
                checks.append("CHECK %s: no outline could be built" % what); continue
            for loops in groups:
                fl = make_floor(loops, ftypes[kind], what)
                if fl is not None:
                    placed.append({"id": fl.Id.Value, "kind": "paint-" + kind, "type": ftype, "x": round(segs[0][0][0]), "y": round(segs[0][0][1]), "info": len(loops)})
                    continue
                # fallback 1 (dash outlines of one piece overlap each other, e.g. where 4 fillets meet at a
                # crossroads): one floor per dash chain. fallback 2 (an outline crossed itself, e.g. a very short
                # segment in a sharp turn): that chain one floor per segment. Nothing is dropped.
                nfb = 0
                for ch in (dash_chains(segs) if dashed else [segs]):
                    lp = chain_outline(ch, width, is_closed(ch) and not dashed)
                    f2 = None
                    if lp:
                        n0 = len(checks)
                        f2 = make_floor(lp, ftypes[kind], "%s chain" % what)
                        if f2 is not None:
                            del checks[n0:]
                    if f2 is not None:
                        nfb += 1
                        placed.append({"id": f2.Id.Value, "kind": "paint-" + kind, "type": ftype, "x": round(ch[0][0][0]), "y": round(ch[0][0][1]), "info": len(lp)})
                        continue
                    for s in ch:
                        lp1 = chain_outline([s], width, False)
                        f3 = make_floor(lp1, ftypes[kind], "%s segment" % what) if lp1 else None
                        if f3 is not None:
                            nfb += 1
                            placed.append({"id": f3.Id.Value, "kind": "paint-" + kind, "type": ftype, "x": round(s[0][0]), "y": round(s[0][1]), "info": 1})
                if checks and checks[-1].startswith("CHECK floor not created (%s)" % what):
                    checks.pop()                              # the whole-piece attempt; replaced by the line below
                checks.append("CHECK %s: placed as %d floors (outlines overlap inside the piece)" % (what, nfb))

    if "crosswalks" not in skip:
        for r in C.read_csv(os.path.join(RUN, "crosswalks.csv")):
            if r.get("kind") != "array":
                continue
            p = (float(r["x1"]), float(r["y1"])); q = (float(r["x2"]), float(r["y2"])); n = int(float(r["bars"]))
            L = math.hypot(q[0] - p[0], q[1] - p[1])
            if n < 2 or L < 1:
                continue
            ux, uy = (q[0] - p[0]) / L, (q[1] - p[1]) / L          # across the aisle (bar spacing)
            dx, dy = -uy, ux                                       # driving direction (bar length)
            loops = []
            for i in range(n):
                cx = p[0] + (q[0] - p[0]) * i / (n - 1.0); cy = p[1] + (q[1] - p[1]) * i / (n - 1.0)
                c = DB.Line.CreateBound(P(cx - dx * 500, cy - dy * 500), P(cx + dx * 500, cy + dy * 500))
                loops.append(DB.CurveLoop.CreateViaThicken(c, 100.0 * C.MM, DB.XYZ.BasisZ))
            fl = make_floor(loops, ftypes["edge"], "crosswalk %s" % r.get("handle"))
            if fl is not None:
                placed.append({"id": fl.Id.Value, "kind": "crosswalk", "type": PAINT_TYPES["edge"][0], "x": round(float(r["cx"])), "y": round(float(r["cy"])), "info": n})

    # one model group with everything placed in this run, named GROUP_NAME
    group_info = None
    if GROUP_NAME and placed:
        from System.Collections.Generic import List
        gids = List[DB.ElementId]()
        for p in placed:
            gids.Add(DB.ElementId(p["id"]))
        grp = doc.Create.NewGroup(gids)
        grp.GroupType.Name = GROUP_NAME
        group_info = {"name": GROUP_NAME, "group_id": grp.Id.Value, "type_id": grp.GroupType.Id.Value,
                      "members": grp.GetMemberIds().Count}
    t.Commit()
except Exception:
    if t.HasStarted() and not t.HasEnded():
        t.RollBack()
    raise

C.write_csv(os.path.join(RUN, "placed.csv"), placed, ["id", "kind", "type", "x", "y", "info"], bom=True)

# optional: top faces of everything placed (mm) -> placed_geometry.json for 04_plot_check.py. Works in a dry run
# too (read before the agent rolls back), so the result can be looked at before anything is kept in the model.
if I.get("dump_geometry"):
    def _faces(geo):
        polys = []
        for g in geo:
            if isinstance(g, DB.GeometryInstance):
                polys += _faces(g.GetInstanceGeometry())
            elif isinstance(g, DB.Solid) and g.Volume > 0:
                for f in g.Faces:
                    if isinstance(f, DB.PlanarFace) and f.FaceNormal.Z > 0.99:
                        for cl in f.GetEdgesAsCurveLoops():
                            pts = []
                            for c in cl:
                                for p in list(c.Tessellate())[:-1]:
                                    pts.append((round(p.X * C.FT, 1), round(p.Y * C.FT, 1)))
                            polys.append(pts)
        return polys
    _opt = DB.Options()
    _geo = [{"kind": p["kind"], "type": p["type"], "polys": _faces(doc.GetElement(DB.ElementId(p["id"])).get_Geometry(_opt))} for p in placed]
    with open(os.path.join(RUN, "placed_geometry.json"), "w") as _f:
        json.dump(_geo, _f)
from collections import Counter
result = {"level": level.Name, "tag": TAG, "group": group_info, "families": fam, "line_styles_created": styles,
          "placed": dict(Counter(p["kind"] for p in placed)), "checks": checks[:40], "n_checks": len(checks),
          "warnings_dismissed": {"off_axis": OFF_AXIS["n"], "own_paint_overlap": OFF_AXIS["overlap"]},
          "first_ids": [p["id"] for p in placed[:5]]}
