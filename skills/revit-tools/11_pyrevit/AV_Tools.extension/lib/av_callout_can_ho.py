# -*- coding: utf-8 -*-
"""
Callout can ho  (apartment callouts from a Rentable area plan) - shared logic
============================================================================
Used by:
  - the pyRevit button  AV Tools > Views > Callout căn hộ  (IronPython 2.7)
  - agent runs through  revit-tools/13_callout-can-ho/01_callout_can_ho.py  (CPython 3)
so keep it Python 2/3 compatible (no f-strings).

For every apartment (Area) of the chosen area plan:
  1. reads its rentable boundary (outer loop; inner loops such as shafts are ignored),
  2. simplifies it to fewer corners, ONLY EVER GROWING OUTWARD (steps, notches and
     edges shorter than the tolerance are removed; the whole apartment stays inside),
  3. optionally pushes it out by 0 / 50 / 100 / 150 / 200 mm,
  4. makes a callout on the chosen floor plan with that outline as its crop
     (falls back to the bounding rectangle when Revit rejects the shape),
  5. names it in the office format, e.g. "CĂN HỘ P5-04.01 ĐIỂN HÌNH TẦNG 4-18".

MODIFIES THE MODEL: adds callout views on the parent floor plan, inside one
TransactionGroup "AV Callout căn hộ" (one Ctrl+Z). Never edits or deletes existing
views or areas. Raises Exception with a plain message when an input is wrong;
nothing is changed in that case.

The geometry part (simplify_outline, offset_outline, ...) is pure Python on (x, y)
tuples in mm, so it can be tested without Revit.
"""
import math
import re

try:
    from pyrevit.api import DB
except ImportError:
    try:
        from pyrevit import DB
    except ImportError:          # offline geometry tests
        DB = None

FT = 304.8  # mm per internal foot
VERSION = "1.3"   # 1.3: area plans of linked models; linked walls count for "on the building"

OFFSET_CHOICES = [0, 50, 100, 150, 200]      # mm, user request 2026-10-24

DEFAULTS = {
    "lang": "en",                # "en" | "vi": language of notes and errors
    "area_plan_id": 0,           # area plan element id (button); wins over "area_plan"
    "area_plan": "",             # area plan name; "" = the active view if it is an area plan
    "parent_id": 0,              # parent floor plan id (button); wins over "parent"
    "parent": "",                # parent floor plan name; "" = suggested (default_parent)
    "area_ids": [],              # areas to do; [] = every placed area with a code in Comments
    "view_type": u"Floor Plan_Chi Tiet Can Ho",   # callout view type; falls back to the first floor plan type
    "scale": 65,                 # 1:scale (like the hand-made apartment views); 0 = keep the type's
    "template": "",              # view template name; "" = none
    "tol_mm": 600.0,             # edges shorter than this are simplified away (Cần xác nhận lại)
    "max_corners": 10,           # keep raising the tolerance until the outline has at most this many corners
    "max_tol_mm": 2000.0,        # ... but never beyond this tolerance
    "offset_mm": 0,              # one of OFFSET_CHOICES
    "name_prefix": u"CĂN HỘ",
    "names": {},                 # {area id: name} typed in the Callout window; "" / missing = office format
}

# ---------------------------------------------------------------------------
# Texts (EN / VI) for notes, report lines and errors
# ---------------------------------------------------------------------------
TXT = {
    "en": {
        "no_plan": u"No area plan chosen: open the area plan, or pass its name.",
        "plan_missing": u"Area plan '%s' was not found.",
        "not_area_plan": u"'%s' is not an area plan.",
        "no_parent": u"No floor plan on level %s to draw the callouts on.",
        "parent_missing": u"Floor plan '%s' was not found.",
        "parent_level": u"The floor plan '%s' is on another level (%s) than the area plan (%s).",
        "no_type": u"The model has no floor plan view type for callouts.",
        "type_fallback": u"View type '%s' not found; used '%s'.",
        "tpl_missing": u"View template '%s' not found; no template applied.",
        "bad_offset": u"Offset must be one of %s mm (got %s).",
        "owned": u"The floor plan '%s' is borrowed by %s; nothing was changed.",
        "none_chosen": u"No apartment to make: tick at least one placed area.",
        "sk_zero": u"not placed or not enclosed (0 m²)",
        "sk_noloop": u"no boundary",
        "sk_notfound": u"not in this area plan",
        "sk_off": u"away from the building (no walls inside it): probably a copy of the apartment drawn elsewhere in this area plan",
        "off_building": u"made although no walls are inside it (away from the building)",
        "rect_shape": u"Revit refused the simplified shape: rectangle used",
        "rect_contain": u"simplified outline did not cover the whole boundary: rectangle used",
        "rect_simple": u"simplified outline crossed itself: rectangle used",
        "rect_offset": u"offset outline crossed itself: rectangle used",
        "renamed": u"name '%s' was taken: named '%s'",
        "failed": u"could not be made: %s",
        "tol_raised": u"tolerance raised to %d mm to reach %d corners or fewer",
        "still_many": u"still %d corners (deep features kept so nothing is cut off)",
        "tpl_scale": u"scale comes from the template (1:%s)",
    },
    "vi": {
        "no_plan": u"Chưa chọn mặt bằng diện tích: hãy mở mặt bằng diện tích, hoặc nhập tên.",
        "plan_missing": u"Không tìm thấy mặt bằng diện tích '%s'.",
        "not_area_plan": u"'%s' không phải mặt bằng diện tích.",
        "no_parent": u"Tầng %s không có mặt bằng nào để vẽ callout.",
        "parent_missing": u"Không tìm thấy mặt bằng '%s'.",
        "parent_level": u"Mặt bằng '%s' ở tầng khác (%s) với mặt bằng diện tích (%s).",
        "no_type": u"Mô hình không có kiểu bản vẽ mặt bằng nào cho callout.",
        "type_fallback": u"Không có kiểu bản vẽ '%s'; đã dùng '%s'.",
        "tpl_missing": u"Không có view template '%s'; không gán template.",
        "bad_offset": u"Khoảng offset phải là một trong %s mm (đang là %s).",
        "owned": u"Mặt bằng '%s' đang do %s giữ; không có thay đổi nào.",
        "none_chosen": u"Không có căn hộ nào để tạo: hãy chọn ít nhất một vùng diện tích đã đặt.",
        "sk_zero": u"chưa đặt hoặc chưa khép kín (0 m²)",
        "sk_noloop": u"không có đường bao",
        "sk_notfound": u"không thuộc mặt bằng diện tích này",
        "sk_off": u"nằm ngoài công trình (không có tường bên trong): có thể là bản sao căn hộ vẽ ở chỗ khác trong mặt bằng diện tích này",
        "off_building": u"đã tạo dù không có tường bên trong (nằm ngoài công trình)",
        "rect_shape": u"Revit không nhận hình đã đơn giản: dùng hình chữ nhật",
        "rect_contain": u"hình đã đơn giản không bao hết đường bao: dùng hình chữ nhật",
        "rect_simple": u"hình đã đơn giản tự cắt nhau: dùng hình chữ nhật",
        "rect_offset": u"hình sau offset tự cắt nhau: dùng hình chữ nhật",
        "renamed": u"tên '%s' đã có: đặt tên '%s'",
        "failed": u"không tạo được: %s",
        "tol_raised": u"đã tăng dung sai lên %d mm để còn tối đa %d góc",
        "still_many": u"vẫn còn %d góc (giữ các phần lồi sâu để không cắt mất căn hộ)",
        "tpl_scale": u"tỷ lệ theo template (1:%s)",
    },
}


def T(lang, key, *args):
    table = TXT.get(lang) or TXT["en"]
    text = table.get(key) or TXT["en"][key]
    return text % args if args else text


def fail(msg):
    raise Exception(msg)


# ===========================================================================
# 1. Geometry (pure Python, points = (x, y) in mm)
# ===========================================================================
EPS = 1.0          # mm: points closer than this are the same point


def signed_area(pts):
    s = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def _same(p, q, eps=EPS):
    return abs(p[0] - q[0]) <= eps and abs(p[1] - q[1]) <= eps


def _dist_point_line(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    if L < 1e-9:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    return abs(dx * (p[1] - a[1]) - dy * (p[0] - a[0])) / L


def clean(pts, eps=EPS):
    """Drop repeated points, then points lying on the line of their neighbours
    (straight-through points and zero-width spikes)."""
    out = []
    for p in pts:
        p = (float(p[0]), float(p[1]))
        if not out or not _same(p, out[-1], eps):
            out.append(p)
    while len(out) > 1 and _same(out[0], out[-1], eps):
        out.pop()
    changed = True
    while changed and len(out) > 3:
        changed = False
        n = len(out)
        for i in range(n):
            if _dist_point_line(out[i], out[i - 1], out[(i + 1) % n]) <= eps:
                out.pop(i)
                changed = True
                break
    return out


def make_ccw(pts):
    return list(pts) if signed_area(pts) >= 0 else list(reversed(pts))


def orthogonalize(pts, eps=EPS):
    """Replace every slanted edge by two axis edges through the OUTER corner (pts CCW),
    so the outline only grows."""
    out = []
    n = len(pts)
    for i in range(n):
        p = pts[i]
        q = pts[(i + 1) % n]
        out.append(p)
        dx, dy = q[0] - p[0], q[1] - p[1]
        if abs(dx) > eps and abs(dy) > eps:
            c1 = (q[0], p[1])
            # right of p->q is outside for a CCW outline
            if dx * (c1[1] - p[1]) - dy * (c1[0] - p[0]) < 0:
                out.append(c1)
            else:
                out.append((p[0], q[1]))
    return out


def _seg_cross(a, b, c, d, eps=1e-6):
    """True when segments ab and cd intersect (touching counts)."""
    def orient(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return 0 if abs(v) <= eps else (1 if v > 0 else -1)

    def on_seg(p, q, r):
        return (min(p[0], r[0]) - eps <= q[0] <= max(p[0], r[0]) + eps and
                min(p[1], r[1]) - eps <= q[1] <= max(p[1], r[1]) + eps)

    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    if o1 != o2 and o3 != o4:
        return True
    if o1 == 0 and on_seg(a, c, b):
        return True
    if o2 == 0 and on_seg(a, d, b):
        return True
    if o3 == 0 and on_seg(c, a, d):
        return True
    if o4 == 0 and on_seg(c, b, d):
        return True
    return False


def is_simple(pts):
    """No two non-neighbouring edges touch, and the outline has an area."""
    n = len(pts)
    if n < 3 or abs(signed_area(pts)) < 1.0:
        return False
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        for j in range(i + 1, n):
            if j == i or (j + 1) % n == i or (i + 1) % n == j:
                continue
            if _seg_cross(a, b, pts[j], pts[(j + 1) % n]):
                return False
    return True


def point_inside_or_on(p, pts, eps=2.0):
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        if (_dist_point_line(p, a, b) <= eps and
                min(a[0], b[0]) - eps <= p[0] <= max(a[0], b[0]) + eps and
                min(a[1], b[1]) - eps <= p[1] <= max(a[1], b[1]) + eps):
            return True
    inside = False
    x, y = p
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xc = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if xc > x:
                inside = not inside
    return inside


def contains_all(outer, pts, eps=2.0):
    for p in pts:
        if not point_inside_or_on(p, outer, eps):
            return False
    return True


def _sub(p, q):
    return (p[0] - q[0], p[1] - q[1])


def _add(p, v):
    return (p[0] + v[0], p[1] + v[1])


def _cross(u, v):
    return u[0] * v[1] - u[1] * v[0]


def _dot(u, v):
    return u[0] * v[0] + u[1] * v[1]


def _length(v):
    return math.hypot(v[0], v[1])


def _try_remove_edge(pts, i):
    """Try to remove edge i (pts[i] -> pts[i+1]) by moving an outline part OUTWARD.
    Returns the new outline or None. pts must be CCW and cleaned."""
    n = len(pts)
    a, b, c, d = pts[(i - 1) % n], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
    e_prev, e, e_next = _sub(b, a), _sub(c, b), _sub(d, c)
    cands = []
    dot = _dot(e_prev, e_next)
    if dot > 1e-6:
        # Z-step: neighbours run the same way. Slide one neighbour onto the other's line.
        v = e
        pa = list(pts)
        pa[(i - 1) % n] = _add(a, v)
        pa[i] = _add(b, v)
        pb = list(pts)
        pb[(i + 1) % n] = _sub(c, v)
        pb[(i + 2) % n] = _sub(d, v)
        cands = [pa, pb]
    elif dot < -1e-6:
        # U-shape. Right turns at both ends (CCW) = the bottom of a notch: fill it by
        # moving this edge back out by the shallower side. Left turns = a bump: keep it.
        if _cross(e_prev, e) < 0 and _cross(e, e_next) < 0:
            m = min(_length(e_prev), _length(e_next))
            L = _length(e_prev)
            if L > 1e-9:
                s = (-e_prev[0] / L * m, -e_prev[1] / L * m)
                pc = list(pts)
                pc[i] = _add(b, s)
                pc[(i + 1) % n] = _add(c, s)
                cands = [pc]
    a0 = signed_area(pts)
    best = None
    for cand in cands:
        cand = clean(cand)
        if len(cand) < 4 or len(cand) >= n:
            continue
        a1 = signed_area(cand)
        if a1 < a0 - 1.0:            # would cut into the apartment
            continue
        if not is_simple(cand):
            continue
        if best is None or a1 < signed_area(best):
            best = cand
    return best


def _simplify_pass(pts, tol, max_iter=500):
    for _ in range(max_iter):
        n = len(pts)
        if n <= 4:
            return pts
        order = sorted(range(n), key=lambda k: _length(_sub(pts[(k + 1) % n], pts[k])))
        done = False
        for k in order:
            if _length(_sub(pts[(k + 1) % n], pts[k])) >= tol:
                break
            new = _try_remove_edge(pts, k)
            if new is not None:
                pts = new
                done = True
                break
        if not done:
            return pts
    return pts


def snap_axes(pts):
    """Make nearly horizontal / vertical edges exactly so (area boundaries carry sub-mm
    wobble; Revit then warns 'Line in Sketch is slightly off axis'). Each vertical edge gets
    the mean x of its ends, each horizontal edge the mean y; a corner takes x from its
    vertical edge and y from its horizontal edge. Corners between two edges of the same
    direction are left as they are."""
    n = len(pts)
    if n < 4:
        return list(pts)
    vert = []
    val = []
    for i in range(n):
        p, q = pts[i], pts[(i + 1) % n]
        v = abs(q[0] - p[0]) < abs(q[1] - p[1])
        vert.append(v)
        val.append((p[0] + q[0]) / 2.0 if v else (p[1] + q[1]) / 2.0)
    out = []
    for i in range(n):
        a, b = i - 1, i            # edge before / after corner i
        if vert[a] == vert[b]:
            out.append(pts[i])
        elif vert[a]:
            out.append((val[a], val[b]))
        else:
            out.append((val[b], val[a]))
    return out


def prepare_outline(pts):
    """Raw boundary points -> cleaned, CCW, axis-aligned outline (grown outward only)."""
    p = clean(pts)
    if len(p) < 3:
        return p
    p = make_ccw(p)
    p = clean(snap_axes(clean(orthogonalize(p))))
    return p


def simplify_outline(pts, tol=600.0, max_corners=10, max_tol=2000.0):
    """Fewer corners, only growing outward. Returns (outline, info) where info has
    corners_before, corners, tol_used."""
    p = prepare_outline(pts)
    info = {"corners_before": len(p), "corners": len(p), "tol_used": tol}
    if len(p) < 4:
        return p, info
    t = float(tol)
    while True:
        p = _simplify_pass(p, t)
        if len(p) <= max_corners or t >= max_tol:
            break
        t = min(float(max_tol), t * 1.5)
    p = clean(snap_axes(p))
    info["corners"] = len(p)
    info["tol_used"] = t
    return p, info


def offset_outline(pts, d):
    """Push every edge of a CCW outline out by d mm (corners = meeting point of the moved
    edges). d = 0 returns a copy."""
    if not d:
        return list(pts)
    n = len(pts)
    lines = []
    for i in range(n):
        p, q = pts[i], pts[(i + 1) % n]
        dx, dy = q[0] - p[0], q[1] - p[1]
        L = math.hypot(dx, dy)
        nx, ny = dy / L, -dx / L          # outward normal of a CCW outline
        lines.append(((p[0] + nx * d, p[1] + ny * d), (dx, dy)))
    out = []
    for i in range(n):
        (p1, v1), (p2, v2) = lines[i - 1], lines[i]
        den = _cross(v1, v2)
        if abs(den) < 1e-9:
            out.append(p2)
            continue
        t = _cross(_sub(p2, p1), v2) / den
        out.append((p1[0] + v1[0] * t, p1[1] + v1[1] * t))
    return out


def bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def rectangle(pts, d=0.0):
    x0, y0, x1, y1 = bbox(pts)
    return [(x0 - d, y0 - d), (x1 + d, y0 - d), (x1 + d, y1 + d), (x0 - d, y1 + d)]


def crop_outline(raw_pts, tol=600.0, max_corners=10, max_tol=2000.0, offset=0.0):
    """The callout boundary for one apartment: (outline mm, kind 'shape'|'rectangle',
    reason key or None, info)."""
    simp, info = simplify_outline(raw_pts, tol, max_corners, max_tol)
    base = clean(raw_pts)
    if len(simp) < 4 or not is_simple(simp):
        return rectangle(base, offset), "rectangle", "rect_simple", info
    if not contains_all(simp, base):
        return rectangle(base, offset), "rectangle", "rect_contain", info
    out = offset_outline(simp, offset)
    if not is_simple(out):
        return rectangle(base, offset), "rectangle", "rect_offset", info
    if len(out) == 4:
        return out, "rectangle", None, info
    return out, "shape", None, info


# ===========================================================================
# 2. Names (fixed office format, Cần xác nhận lại)
# ===========================================================================
_RANGE_CODE = re.compile(r"^\s*([A-Za-z0-9]+)\s*-\s*\(\s*(\d+)\s*-\s*(\d+)\s*\)\s*\.\s*([A-Za-z0-9]+)\s*$")


def callout_name(code, number, name, level_name, prefix=u"CĂN HỘ"):
    """'P5-(04-18).01' -> 'CĂN HỘ P5-04.01 ĐIỂN HÌNH TẦNG 4-18'
       'CH-04' on TẦNG 3 -> 'CĂN HỘ CH-04 TẦNG 3'
       no code           -> 'CĂN HỘ <number> <name> <level>'"""
    code = (code or u"").strip()
    m = _RANGE_CODE.match(code)
    if m:
        block, f1, f2, unit = m.groups()
        return u"%s %s-%s.%s ĐIỂN HÌNH TẦNG %d-%d" % (prefix, block, f1, unit, int(f1), int(f2))
    if code:
        return u"%s %s %s" % (prefix, code, level_name or u"")
    parts = [prefix] + [x for x in (number, name, level_name) if x]
    return u" ".join(parts)


def unique_name(name, taken):
    if name not in taken:
        return name
    k = 2
    while u"%s (%d)" % (name, k) in taken:
        k += 1
    return u"%s (%d)" % (name, k)


# ===========================================================================
# 3. Revit helpers (read-only)
# ===========================================================================
def eid(x):
    """ElementId from a plain int (works on IronPython and CPython)."""
    from System import Int64
    return DB.ElementId(Int64(int(x)))


def iv(element_id):
    try:
        return int(element_id.Value)
    except AttributeError:
        return int(element_id.IntegerValue)


def type_name(t):
    p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
    return p.AsString() if p is not None else u""


LINK_LEVEL_TOL_MM = 300.0     # a linked level counts as a level of the open model within this height


class LinkedAreaPlan(object):
    """An area plan of a linked model, shaped like a ViewPlan for this tool: Name, AreaScheme,
    ViewType, GenLevel (the OPEN model's level at the same height, so callouts go on its
    plans), plus li (link instance), Document (link document), tr (link -> host), key
    'link id:view id' (P4: the apartments' area plans may live in the floor links)."""
    IsTemplate = False

    def __init__(self, li, view, host_level):
        self.li = li
        self.view = view
        self.Id = view.Id
        self.Document = view.Document
        self.Name = view.Name
        self.AreaScheme = view.AreaScheme
        self.ViewType = view.ViewType
        self.GenLevel = host_level
        self.tr = li.GetTotalTransform()
        self.key = u"%d:%d" % (iv(li.Id), iv(view.Id))
        try:
            self.link_name = view.Document.Title
        except Exception:
            self.link_name = u"link"


def plan_key(v):
    """Id of an area plan as the windows keep it: int (open model) or 'link id:view id'."""
    return v.key if isinstance(v, LinkedAreaPlan) else iv(v.Id)


def _host_level_at(levels, z_ft):
    best, bd = None, None
    for lv in levels:
        d = abs(lv.ProjectElevation - z_ft)
        if d * FT <= LINK_LEVEL_TOL_MM and (bd is None or d < bd):
            best, bd = lv, d
    return best


def list_area_plans(doc):
    """Area plans (not templates) of the open model and of every loaded link (as
    LinkedAreaPlan, only when the open model has a level at the same height), sorted by
    scheme then name, open model first."""
    out = [v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan)
           if not v.IsTemplate and v.ViewType == DB.ViewType.AreaPlan]
    out.sort(key=lambda v: (v.AreaScheme.Name if v.AreaScheme else u"", v.Name))
    levels = list(DB.FilteredElementCollector(doc).OfClass(DB.Level))
    linked = []
    for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        try:
            ld = li.GetLinkDocument()
            dz = li.GetTotalTransform().Origin.Z
        except Exception:
            continue
        if ld is None:
            continue
        for v in DB.FilteredElementCollector(ld).OfClass(DB.ViewPlan):
            try:
                if v.IsTemplate or v.ViewType != DB.ViewType.AreaPlan or v.GenLevel is None:
                    continue
                hl = _host_level_at(levels, v.GenLevel.ProjectElevation + dz)
            except Exception:
                continue
            if hl is not None:
                linked.append(LinkedAreaPlan(li, v, hl))
    linked.sort(key=lambda v: (v.link_name, v.AreaScheme.Name if v.AreaScheme else u"", v.Name))
    return out + linked


def find_area_plan(doc, key):
    """Area plan (ViewPlan or LinkedAreaPlan) from plan_key(), or None."""
    if isinstance(key, (str, type(u""))) and u":" in key:
        for v in list_area_plans(doc):
            if isinstance(v, LinkedAreaPlan) and v.key == key:
                return v
        return None
    return doc.GetElement(eid(key))


def area_by_id(doc, area_id):
    """(Area, transform link -> host or None) from an area row id: int (open model) or
    'link id:area id'."""
    if isinstance(area_id, (str, type(u""))) and u":" in area_id:
        a, b = area_id.split(u":", 1)
        li = doc.GetElement(eid(a))
        ld = li.GetLinkDocument() if li is not None else None
        if ld is None:
            return None, None
        return ld.GetElement(eid(b)), li.GetTotalTransform()
    return doc.GetElement(eid(area_id)), None


def area_plan_label(v):
    sc = v.AreaScheme.Name if v.AreaScheme else u"?"
    if isinstance(v, LinkedAreaPlan):
        lv = v.GenLevel.Name if v.GenLevel is not None else u"?"
        return u"%s  [%s]  \u2197 %s  \u2192 %s" % (v.Name, sc, v.link_name, lv)
    return u"%s  [%s]" % (v.Name, sc)


def floor_plans_on_level(doc, level):
    """Floor plans (not callouts, not dependents, not templates) of a level, sorted by name."""
    out = []
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        if v.IsTemplate or v.IsCallout or v.ViewType != DB.ViewType.FloorPlan:
            continue
        if v.GenLevel is None or v.GenLevel.Id != level.Id:
            continue
        if v.GetPrimaryViewId() != DB.ElementId.InvalidElementId:
            continue
        out.append(v)
    out.sort(key=lambda v: v.Name)
    return out


def default_parent(doc, plans):
    """Best parent among `plans`: the one hosting most apartment callouts (view type name
    containing 'Can Ho'), else a name with 'ĐỊNH VỊ CĂN HỘ', else the first."""
    if not plans:
        return None
    ids = set(iv(p.Id) for p in plans)
    count = {}
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        if v.IsTemplate or not v.IsCallout:
            continue
        t = doc.GetElement(v.GetTypeId())
        if t is None or u"can ho" not in type_name(t).lower():
            continue
        try:
            pid = iv(v.GetCalloutParentId())
        except Exception:
            continue
        if pid in ids:
            count[pid] = count.get(pid, 0) + 1
    if count:
        best = max(count, key=lambda k: count[k])
        for p in plans:
            if iv(p.Id) == best:
                return p
    for p in plans:
        if u"ĐỊNH VỊ CĂN HỘ" in p.Name.upper():
            return p
    return plans[0]


def callout_view_types(doc):
    """View types a callout on a floor plan can use: floor plan and detail types, sorted."""
    out = [t for t in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType)
           if t.ViewFamily in (DB.ViewFamily.FloorPlan, DB.ViewFamily.Detail)]
    out.sort(key=lambda t: (0 if t.ViewFamily == DB.ViewFamily.FloorPlan else 1, type_name(t)))
    return out


def floor_plan_templates(doc):
    out = [v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan)
           if v.IsTemplate and v.ViewType == DB.ViewType.FloorPlan]
    out.sort(key=lambda v: v.Name)
    return out


def _param_str(el, bip):
    p = el.get_Parameter(bip)
    return (p.AsString() or u"") if p is not None else u""


MIN_WALLS = 3          # an apartment "is on the building" when at least this many walls cut it


def _wall_boxes(doc, z):
    """[(x0, y0, x1, y1)] host feet: plan boxes of every wall (open model + loaded links) that
    meets the height z+0.5..z+1.5 m. Read once per height and kept in _wall_cache (P4: 14 links
    x 54 apartments queried one by one took 22 s)."""
    key = ("boxes", round(z, 2))
    if key in _wall_cache:
        return _wall_cache[key]
    z0, z1 = z + 0.5 / 0.3048, z + 1.5 / 0.3048
    out = []
    srcs = [(doc, None)]
    for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        try:
            ld = li.GetLinkDocument()
            if ld is not None:
                srcs.append((ld, li.GetTotalTransform()))
        except Exception:
            continue
    for d, tr in srcs:
        if tr is None:
            lo, hi = DB.XYZ(-1e5, -1e5, z0), DB.XYZ(1e5, 1e5, z1)
        else:
            inv = tr.Inverse
            a, b = inv.OfPoint(DB.XYZ(0, 0, z0)), inv.OfPoint(DB.XYZ(0, 0, z1))
            lo = DB.XYZ(-1e5, -1e5, min(a.Z, b.Z))
            hi = DB.XYZ(1e5, 1e5, max(a.Z, b.Z))
        flt = DB.BoundingBoxIntersectsFilter(DB.Outline(lo, hi))
        for w in DB.FilteredElementCollector(d).OfCategory(DB.BuiltInCategory.OST_Walls) \
                .WhereElementIsNotElementType().WherePasses(flt):
            bb = w.get_BoundingBox(None)
            if bb is None:
                continue
            if tr is None:
                out.append((bb.Min.X, bb.Min.Y, bb.Max.X, bb.Max.Y))
            else:
                pa, pb = tr.OfPoint(bb.Min), tr.OfPoint(bb.Max)
                pc, pd = tr.OfPoint(DB.XYZ(bb.Min.X, bb.Max.Y, bb.Min.Z)), tr.OfPoint(DB.XYZ(bb.Max.X, bb.Min.Y, bb.Min.Z))
                xs = [pa.X, pb.X, pc.X, pd.X]
                ys = [pa.Y, pb.Y, pc.Y, pd.Y]
                out.append((min(xs), min(ys), max(xs), max(ys)))
    _wall_cache[key] = out
    return out


def _walls_in_box(doc, x0, y0, x1, y1, z):
    """Number of walls (open model + loaded links) whose box meets the plan box (host feet)
    at height z..z+1.5 m (P4: every wall is in a link)."""
    n = 0
    for (a0, b0, a1, b1) in _wall_boxes(doc, z):
        if a1 >= x0 and a0 <= x1 and b1 >= y0 and b0 <= y1:
            n += 1
    return n


def on_building(doc, area, tr=None):
    """True when walls of the model stand inside the area's box at its level.
    Some area plans hold a second copy of the apartments drawn away from the building
    (P5 'TẦNG 7 Comb …' / 'DO DT …': 24 copies 96 m north); a callout there shows nothing.
    None = can't tell (no walls at that height anywhere, open model or links).
    tr: link -> host transform for an area of a linked model."""
    if area.Level is None:
        return None
    raw, _z = area_outline_mm(area, tr)      # areas have no bounding box of their own
    if not raw:
        return None
    x0, y0, x1, y1 = bbox(raw)
    z = area.Level.ProjectElevation + (tr.Origin.Z if tr is not None else 0.0)
    key = ("any", round(z, 2))
    if key not in _wall_cache:
        _wall_cache[key] = _walls_in_box(doc, -1e5, -1e5, 1e5, 1e5, z) > 0
    if not _wall_cache[key]:
        return None
    return _walls_in_box(doc, x0 / FT, y0 / FT, x1 / FT, y1 / FT, z) >= MIN_WALLS


_wall_cache = {}


def area_rows(doc, plan, prefix=u"CĂN HỘ"):
    """One dict per area visible in the area plan: id, number, name, code, level,
    area_m2, placed, on_building (True / False / None = unknown), callout name preview.
    Sorted: placed + on the building first, then by callout name."""
    rows = []
    _wall_cache.clear()
    linked = isinstance(plan, LinkedAreaPlan)
    src = plan.Document if linked else doc
    tr = plan.tr if linked else None
    col = (DB.FilteredElementCollector(src, plan.Id)
           .OfCategory(DB.BuiltInCategory.OST_Areas).WhereElementIsNotElementType())
    for a in col:
        code = _param_str(a, DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).strip()
        name = _param_str(a, DB.BuiltInParameter.ROOM_NAME)
        lvl = a.Level.Name if a.Level is not None else u""
        if linked and plan.GenLevel is not None:
            lvl = plan.GenLevel.Name          # a link placed on several floors: the floor it is on here
        m2 = a.Area * FT * FT / 1e6
        placed = a.Area > 1e-6
        rows.append({
            "id": (u"%d:%d" % (iv(plan.li.Id), iv(a.Id))) if linked else iv(a.Id),
            "number": a.Number or u"", "name": name, "code": code,
            "level": lvl, "area_m2": round(m2, 2), "placed": placed,
            "on_building": on_building(doc, a, tr) if placed else None,
            "callout": callout_name(code, a.Number, name, lvl, prefix),
        })
    rows.sort(key=lambda r: (not r["placed"], r["on_building"] is False, r["callout"]))
    return rows


def default_ticked(r):
    """Ticked by default: placed, has a code, not away from the building."""
    return r["placed"] and bool(r["code"]) and r["on_building"] is not False


def area_outline_mm(area, tr=None):
    """Outer boundary loop of an area as [(x, y)] in mm (largest loop; curves tessellated),
    plus its Z in feet. None if there is no boundary. tr: link -> host transform (an area
    of a linked model comes back in the open model's coordinates)."""
    loops = area.GetBoundarySegments(DB.SpatialElementBoundaryOptions())
    best, best_a, z = None, 0.0, 0.0
    if loops is None:
        return None, z
    for loop in loops:
        pts = []
        for seg in loop:
            c = seg.GetCurve()
            if isinstance(c, DB.Line):
                xyz = [c.GetEndPoint(0)]
            else:
                xyz = list(c.Tessellate())[:-1]
            for p in xyz:
                if tr is not None:
                    p = tr.OfPoint(p)
                pts.append((p.X * FT, p.Y * FT))
                z = p.Z
        if len(pts) >= 3:
            a = abs(signed_area(pts))
            if a > best_a:
                best, best_a = pts, a
    return best, z


def all_view_names(doc):
    return set(v.Name for v in DB.FilteredElementCollector(doc).OfClass(DB.View))


def owned_by_other(doc, element_id):
    if not doc.IsWorkshared:
        return None
    try:
        st = DB.WorksharingUtils.GetCheckoutStatus(doc, element_id)
        if st == DB.CheckoutStatus.OwnedByOtherUser:
            info = DB.WorksharingUtils.GetWorksharingTooltipInfo(doc, element_id)
            return info.Owner or u"another user"
    except Exception:
        return None
    return None


_swallower_cls = []


def _warning_swallower(collected):
    """Collect Revit warnings instead of pop-ups (IronPython only; on CPython .NET
    interface classes can only be registered once per Revit session)."""
    import sys
    if sys.platform != "cli":
        return None
    if not _swallower_cls:
        class _Swallow(DB.IFailuresPreprocessor):
            def __init__(self, sink):
                self.sink = sink

            def PreprocessFailures(self, fa):
                for f in fa.GetFailureMessages():
                    if f.GetSeverity() == DB.FailureSeverity.Warning:
                        try:
                            self.sink.append(f.GetDescriptionText())
                        except Exception:
                            pass
                        fa.DeleteWarning(f)
                return DB.FailureProcessingResult.Continue
        _swallower_cls.append(_Swallow)
    return _swallower_cls[0](collected)


def _curve_loop(pts_mm, z):
    loop = DB.CurveLoop()
    n = len(pts_mm)
    for i in range(n):
        p, q = pts_mm[i], pts_mm[(i + 1) % n]
        loop.Append(DB.Line.CreateBound(DB.XYZ(p[0] / FT, p[1] / FT, z), DB.XYZ(q[0] / FT, q[1] / FT, z)))
    return loop


# ===========================================================================
# 4. Resolve inputs
# ===========================================================================
def _view_by_name(doc, name, pred):
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        if not v.IsTemplate and v.Name == name and pred(v):
            return v
    return None


def resolve_area_plan(doc, uidoc, cfg, lang):
    if cfg.get("area_plan_id"):
        v = find_area_plan(doc, cfg["area_plan_id"])     # int, or 'link id:view id' (v1.3)
    elif cfg.get("area_plan"):
        v = _view_by_name(doc, cfg["area_plan"], lambda x: x.ViewType == DB.ViewType.AreaPlan)
        if v is None:
            fail(T(lang, "plan_missing", cfg["area_plan"]))
    else:
        v = uidoc.ActiveView if uidoc is not None else None
        if v is None or getattr(v, "ViewType", None) != DB.ViewType.AreaPlan:
            fail(T(lang, "no_plan"))
    if v is None:
        fail(T(lang, "no_plan"))
    if v.ViewType != DB.ViewType.AreaPlan:
        fail(T(lang, "not_area_plan", v.Name))
    return v


def resolve_parent(doc, plan, cfg, lang):
    level = plan.GenLevel
    if cfg.get("parent_id"):
        v = doc.GetElement(eid(cfg["parent_id"]))
        if v is None:
            fail(T(lang, "parent_missing", cfg["parent_id"]))
    elif cfg.get("parent"):
        v = _view_by_name(doc, cfg["parent"], lambda x: x.ViewType == DB.ViewType.FloorPlan)
        if v is None:
            fail(T(lang, "parent_missing", cfg["parent"]))
    else:
        v = default_parent(doc, floor_plans_on_level(doc, level))
        if v is None:
            fail(T(lang, "no_parent", level.Name))
    if v.GenLevel is None or v.GenLevel.Id != level.Id:
        fail(T(lang, "parent_level", v.Name, v.GenLevel.Name if v.GenLevel else u"?", level.Name))
    return v


def resolve_view_type(doc, cfg, lang, notes):
    types = callout_view_types(doc)
    if not types:
        fail(T(lang, "no_type"))
    want = cfg.get("view_type") or u""
    for t in types:
        if type_name(t) == want:
            return t
    if want:
        notes.append(T(lang, "type_fallback", want, type_name(types[0])))
    return types[0]


def resolve_template(doc, cfg, lang, notes):
    want = cfg.get("template") or u""
    if not want:
        return None
    for v in floor_plan_templates(doc):
        if v.Name == want:
            return v
    notes.append(T(lang, "tpl_missing", want))
    return None


# ===========================================================================
# 5. Main entry
# ===========================================================================
def _row_id(x):
    """Area id as area_rows() gives it: int, or 'link id:area id' text."""
    if isinstance(x, (str, type(u""))) and u":" in x:
        return x
    return int(x)


def plan_rows(doc, plan, cfg):
    """Which areas to make: (rows to make, rows skipped with reason key)."""
    rows = area_rows(doc, plan, cfg.get("name_prefix") or DEFAULTS["name_prefix"])
    by_id = dict((r["id"], r) for r in rows)
    want = [_row_id(x) for x in (cfg.get("area_ids") or [])]
    todo, skipped = [], []
    if want:
        for i in want:
            r = by_id.get(i)
            if r is None:
                skipped.append(({"id": i, "callout": str(i)}, "sk_notfound"))
            elif not r["placed"]:
                skipped.append((r, "sk_zero"))
            else:
                todo.append(r)
    else:
        for r in rows:
            if not r["placed"]:
                skipped.append((r, "sk_zero"))
            elif r["on_building"] is False and r["code"]:
                skipped.append((r, "sk_off"))
            elif default_ticked(r):
                todo.append(r)
    return todo, skipped


def run(doc, uidoc, inputs=None):
    """Make the callouts. inputs: see DEFAULTS. Returns a report dict:
    {"area_plan", "parent", "view_type", "made": [...], "skipped": [...], "failed": [...],
     "notes": [...], "count"}."""
    cfg = dict(DEFAULTS)
    cfg.update(inputs or {})
    lang = cfg.get("lang") or "en"
    try:
        off = int(round(float(cfg.get("offset_mm") or 0)))
    except Exception:
        off = -1
    if off not in OFFSET_CHOICES:
        fail(T(lang, "bad_offset", u", ".join(str(x) for x in OFFSET_CHOICES), cfg.get("offset_mm")))

    notes = []
    plan = resolve_area_plan(doc, uidoc, cfg, lang)
    parent = resolve_parent(doc, plan, cfg, lang)
    vtype = resolve_view_type(doc, cfg, lang, notes)
    tpl = resolve_template(doc, cfg, lang, notes)
    who = owned_by_other(doc, parent.Id)
    if who:
        fail(T(lang, "owned", parent.Name, who))

    todo, skipped = plan_rows(doc, plan, cfg)
    if not todo:
        fail(T(lang, "none_chosen"))

    report = {"area_plan": area_plan_label(plan), "parent": parent.Name, "view_type": type_name(vtype),
              "offset_mm": off, "made": [], "failed": [], "notes": notes,
              "skipped": [{"area": r.get("callout"), "id": r.get("id"), "reason": T(lang, k)} for r, k in skipped],
              "count": 0, "version": VERSION}
    taken = all_view_names(doc)
    scale = int(cfg.get("scale") or 0)
    warnings = []

    tg = DB.TransactionGroup(doc, u"AV Callout căn hộ")
    tg.Start()
    try:
        for r in todo:
            area, atr = area_by_id(doc, r["id"])
            raw, z = area_outline_mm(area, atr) if area is not None else (None, 0.0)
            if not raw:
                report["skipped"].append({"area": r["callout"], "id": r["id"], "reason": T(lang, "sk_noloop")})
                continue
            outline, kind, why, info = crop_outline(raw, float(cfg["tol_mm"]), int(cfg["max_corners"]),
                                                    float(cfg["max_tol_mm"]), float(off))
            row_notes = []
            if r.get("on_building") is False:
                row_notes.append(T(lang, "off_building"))
            if why:
                row_notes.append(T(lang, why))
            if info["tol_used"] > float(cfg["tol_mm"]) + 0.5:
                row_notes.append(T(lang, "tol_raised", int(round(info["tol_used"])), int(cfg["max_corners"])))
            if info["corners"] > int(cfg["max_corners"]):
                row_notes.append(T(lang, "still_many", info["corners"]))
            want = (cfg.get("names") or {}).get(r["id"]) or (cfg.get("names") or {}).get(str(r["id"])) or r["callout"]
            name = unique_name(want, taken)      # names: {area id: name typed in the window} (v1.2)
            if name != want:
                row_notes.append(T(lang, "renamed", want, name))

            t = DB.Transaction(doc, u"Callout %s" % name)
            sw = _warning_swallower(warnings)
            if sw is not None:
                opts = t.GetFailureHandlingOptions()
                opts.SetFailuresPreprocessor(sw)
                t.SetFailureHandlingOptions(opts)
            t.Start()
            try:
                x0, y0, x1, y1 = bbox(outline)
                v = DB.ViewSection.CreateCallout(doc, parent.Id, vtype.Id,
                                                 DB.XYZ(x0 / FT, y0 / FT, z), DB.XYZ(x1 / FT, y1 / FT, z))
                v.Name = name
                if tpl is not None:
                    v.ViewTemplateId = tpl.Id
                if scale > 0:
                    p = v.get_Parameter(DB.BuiltInParameter.VIEW_SCALE_PULLDOWN_METRIC)
                    if p is not None and not p.IsReadOnly:
                        v.Scale = scale
                    elif tpl is not None:
                        row_notes.append(T(lang, "tpl_scale", v.Scale))
                v.CropBoxActive = True
                v.CropBoxVisible = True
                if kind == "shape":
                    mgr = v.GetCropRegionShapeManager()
                    loop = _curve_loop(outline, z)
                    ok = False
                    try:
                        ok = mgr.IsCropRegionShapeValid(loop)
                        if ok:
                            mgr.SetCropShape(loop)
                    except Exception:
                        ok = False
                    if not ok:
                        kind = "rectangle"
                        row_notes.append(T(lang, "rect_shape"))
                t.Commit()
                taken.add(name)
                report["made"].append({
                    "view": name, "view_id": iv(v.Id), "area_id": r["id"], "code": r["code"],
                    "crop": kind, "corners_raw": info["corners_before"],
                    "corners": len(outline), "tol_mm": int(round(info["tol_used"])),
                    "bbox_mm": [int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))],
                    "notes": row_notes})
            except Exception as e:
                if t.HasStarted() and not t.HasEnded():
                    t.RollBack()
                report["failed"].append({"area": r["callout"], "id": r["id"], "reason": T(lang, "failed", u"%s" % e)})
        report["count"] = len(report["made"])
        if report["count"]:
            tg.Assimilate()
        else:
            tg.RollBack()
    finally:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
    if warnings:
        report["notes"].extend(sorted(set(warnings)))
    return report
