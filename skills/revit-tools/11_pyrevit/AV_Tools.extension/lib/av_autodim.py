# -*- coding: utf-8 -*-
"""
AutoDim - automatic dimensions in a plan view (shared logic)
============================================================
Used by:
  - the pyRevit button  AV Tools > Annotate > AutoDim  (IronPython 2.7)
  - agent runs through  revit-tools/12_autodim/01_autodim.py  (CPython 3)
so keep it Python 2/3 compatible (no f-strings).

MODIFIES THE MODEL: adds linear dimensions to the ACTIVE plan view only, all in one
transaction "AV AutoDim" (one Ctrl+Z). Never edits or deletes existing elements.

Modes (inputs["modes"], any combination):
  "grids"     (alone) grid chain + sum string on each chosen side
  "exterior"  per side: row 1 = the first walls seen from the view edge (their ends, the
              walls they run into, door/window frames) + grids if "grids" is on;
              row 2 = sum of row 1. Crop region respected; finish-only walls ignored;
              references closer than min_seg_mm merge.
  "line"      one chain along a picked line through every wall (and grid) it crosses
  "rooms"     per room one width + one depth dimension between its bounding walls
  "selected"  one chain along a picked line through the selected elements
Host model AND visible linked RVTs (option include_links).

Revit facts this relies on (probed on P5, Revit 2027, 2026-10-23):
  - wall layer references: "<wall stable rep>:-9999:<k>": k=0 wall centreline,
    k=2 core face on the exterior side, k=3 core face on the interior side, k=4 core centre
    (finish faces come from HostObjectUtils.GetSideFaces). Works for linked walls too.
  - linked grids: stable rep of Reference(grid).CreateLinkReference(link) + ":0:LINEAR".
  - NewDimension sorts the references along the line by itself.
"""
import math

try:
    from pyrevit.api import DB
except ImportError:
    from pyrevit import DB

FT = 304.8                      # mm per internal foot
PAR_TOL = math.sin(math.radians(0.5))   # "parallel" = within 0.5 degrees
DUP_TOL = 1.0 / FT              # references closer than 1 mm count as the same line
EXACT_TOL = 1.5e-4              # ~0.01 deg: what Revit still accepts as parallel for a dimension

DEFAULTS = {
    "modes": ["grids", "exterior"],
    "sides": ["B", "L"],        # B(ottom) T(op) L(eft) R(ight) of the view
    "offset_mm": 5.0,           # paper mm from the crop edge (or outer walls) to row 1 (user's corrections)
    "row_gap_mm": 5.0,          # paper mm between rows (user's corrections)
    "dim_type": "AV_Dim 2.2mm_Cut dim 4mm",
    "wall_ref": "core",         # core | finish | centre
    "include_links": True,
    "min_seg_mm": 20.0,         # references closer than this merge (no plaster / modelling-gap pieces)
    "openings": True,           # door / window frames in the facade row
    "grid_overall": True,       # overall string first-last grid
    "skip_existing": True,      # skip a string whose references are already dimensioned in the view
    "line_grids": True,         # line / selected modes: also dimension grids the line crosses
    "line_ft": None,            # [[x, y], [x, y]] picked line, internal feet (line + selected modes)
    "selected": None,           # [[element id, link instance id or 0], ...]; None = current selection
    "room_ids": None,           # rooms for "rooms"; None = selected rooms, else all rooms in the view
    "transaction": True,        # False = caller manages the transaction
    "view_id": 0,               # dimension this plan instead of the active view (run_views sets it)
    "use_selection": True,      # rooms / selected modes may read the current selection
                                # (run_views turns it off when the view is not the active one)
    "lang": "en",               # en | vi : language of the report (string names, notes)
}


# ---------------------------------------------------------------------------
# Vietnamese report (lang "vi"): string names and messages are built in English
# inside the tool, then translated here in one place. Revit's own messages
# (in brackets) stay in Revit's language.
# ---------------------------------------------------------------------------
_VI_SIDES = [(u"Bottom", u"Dưới"), (u"Top", u"Trên"), (u"Left", u"Trái"), (u"Right", u"Phải")]
_VI_TAG = [(u" row ", u" hàng "), (u"walls + openings + grids", u"tường + lỗ cửa + trục"),
           (u"walls + openings", u"tường + lỗ cửa"), (u"grids sum", u"tổng trục"),
           (u"sum", u"tổng"), (u"grids", u"trục")]


def tr_tag(tag, lang="vi"):
    """Translate a string name (e.g. 'Bottom row 2 sum' -> 'Dưới hàng 2 tổng')."""
    if lang != "vi" or not tag:
        return tag
    if tag == u"line":
        return u"đường chọn"
    if tag == u"selected":
        return u"đối tượng chọn"
    if tag.startswith(u"room "):
        t = u"phòng " + tag[5:]
        if t.endswith(u" width"):
            t = t[:-6] + u" rộng"
        elif t.endswith(u" depth"):
            t = t[:-6] + u" sâu"
        return t
    for en, vi in _VI_SIDES:
        if tag.startswith(en + u" ") or tag == en:
            tag = vi + tag[len(en):]
            break
    for en, vi in _VI_TAG:
        tag = tag.replace(en, vi)
    return tag


# (English regex, Vietnamese text); {0}, {1}... = groups; a group named 'tag' is a string name
_VI_MSG = [
    (u"^(?P<tag>.+): only (\\d+) reference\\(s\\)$", u"{0}: chỉ có {1} tham chiếu"),
    (u"^(?P<tag>.+): already dimensioned$", u"{0}: đã có kích thước"),
    (u"^(?P<tag>.+): Revit refused some column / opening references \\((.*)\\); made without them$",
     u"{0}: Revit từ chối một số tham chiếu cột / lỗ cửa ({1}); đã tạo chuỗi không có chúng"),
    (u"^(?P<tag>.+): Revit refused \\((.*)\\)$", u"{0}: Revit từ chối ({1})"),
    (u"^(?P<tag>.+): (\\d+) reference\\(s\\) not exactly square to the string left out \\((.*)\\)$",
     u"{0}: bỏ {1} tham chiếu không vuông góc chính xác với chuỗi ({2})"),
    (u"^(?P<tag>.+): no bounding wall on one side$", u"{0}: thiếu tường bao ở một phía"),
    (u"^(\\d+) curved / curtain / stacked walls ignored\\.$", u"Bỏ qua {0} tường cong / vách kính / tường xếp chồng."),
    (u"^(\\d+) finish-only walls \\(cladding / plaster, no structure layer\\) ignored\\.$",
     u"Bỏ qua {0} tường chỉ có lớp hoàn thiện (ốp / trát, không có lớp kết cấu)."),
    (u"^(?P<tag>.+): no straight wall parallel to this side is seen from the view edge "
     u"\\(angled or curved facades are not dimensioned yet\\)\\.$",
     u"{0}: không thấy tường thẳng song song với phía này từ mép bản vẽ "
     u"(mặt ngoài xiên / cong chưa được ghi kích thước)."),
    (u"^(?P<tag>.+): nothing to dimension\\.$", u"{0}: không có gì để ghi kích thước."),
    (u"^(?P<tag>.+): fewer than 2 grids across this side\\.$", u"{0}: ít hơn 2 trục ở phía này."),
    (u"^Dimension type '(.*)' not found, used '(.*)'\\.$", u"Không tìm thấy kiểu kích thước '{0}', đã dùng '{1}'."),
    (u"^Dimension type '(.*)' is not a company AV_ type\\.$", u"Kiểu kích thước '{0}' không phải kiểu AV_ của công ty."),
    (u"^Rooms: no room selected and no enclosed .*$",
     u"Phòng: không có phòng nào được chọn và không có phòng kín (đã đặt, diện tích > 0) ở tầng này."),
    (u"^Opening (\\S+): no frame faces or reference planes found, used Left / Right\\.$",
     u"Lỗ cửa {0}: không tìm thấy mặt khung hay mặt phẳng tham chiếu, đã dùng Left / Right."),
    (u"^Selected grid (.*) runs along the line, skipped\\.$", u"Trục {0} đã chọn chạy dọc theo đường, bỏ qua."),
    (u"^Selected wall (\\S+) runs along the line, skipped\\.$", u"Tường {0} đã chọn chạy dọc theo đường, bỏ qua."),
    (u"^Selected wall (\\S+) skipped \\(not straight\\)\\.$", u"Tường {0} đã chọn không thẳng, bỏ qua."),
    (u"^Selected (.*) (\\S+) has no reference across the line\\.$", u"{0} {1} đã chọn không có tham chiếu cắt ngang đường."),
    (u"^Selected element (\\S+) is not a grid, wall, column, door or window\\.$",
     u"Đối tượng {0} không phải trục, tường, cột, cửa đi hay cửa sổ."),
    (u"^(.+): no core reference, finish faces used$", u"{0}: không có tham chiếu mặt lõi, đã dùng mặt hoàn thiện"),
    (u"^(.+): no centre reference, finish faces used$", u"{0}: không có tham chiếu tim tường, đã dùng mặt hoàn thiện"),
    (u"^Open a plan view first\\.$", u"Hãy mở một mặt bằng trước."),
    (u"^AutoDim works in plan views only \\(active view is a (.*)\\)\\.$",
     u"AutoDim chỉ dùng cho mặt bằng (bản vẽ đang mở là {0})."),
    (u"^Choose at least one mode\\.$", u"Hãy chọn ít nhất một đối tượng cần ghi kích thước."),
    (u"^Pick the dimension line first \\(two points\\)\\.$", u"Hãy chọn đường kích thước trước (hai điểm)."),
    (u"^The two picked points are the same\\.$", u"Hai điểm đã chọn trùng nhau."),
    (u"^Select the elements to dimension first\\.$", u"Hãy chọn các đối tượng cần ghi kích thước trước."),
    (u"^No linear dimension type in the model\\.$", u"Mô hình không có kiểu kích thước thẳng nào."),
    (u"^(.+): not a plan view \\((.*)\\), skipped\\.$", u"{0}: không phải mặt bằng ({1}), bỏ qua."),
    (u"^View (\\S+) no longer exists\\.$", u"Bản vẽ {0} không còn tồn tại."),
    (u"^Choose at least one view\\.$", u"Hãy chọn ít nhất một bản vẽ."),
    (u"^Interior walls along a line and Selected elements work in the open view only\\.$",
     u"Tường trong theo đường và Đối tượng đang chọn chỉ dùng cho bản vẽ đang mở."),
    (u"^Stopped by you after (\\d+) of (\\d+) views\\.$", u"Bạn đã dừng sau {0} / {1} bản vẽ."),
]


def tr(msg, lang="vi"):
    """Translate one report / error message (unchanged when no rule matches)."""
    if lang != "vi" or not msg:
        return msg
    import re
    for pat, vi in _VI_MSG:
        m = re.match(pat, msg)
        if m:
            g = list(m.groups())
            if "tag" in m.groupdict():
                g[0] = tr_tag(g[0], lang)
            return _tr_labels(vi.format(*g))
    return msg


def _tr_labels(s):
    """Element labels inside a message: 'wall 123 core' -> 'tường 123 lõi', 'column 5' -> 'cột 5'."""
    import re
    s = re.sub(u"\\bwall (\\d+)", u"tường \\1", s)
    s = re.sub(u"\\bcolumn (\\d+)", u"cột \\1", s)
    s = re.sub(u"(tường \\d+(?: \\([^)]*\\))?) core", u"\\1 lõi", s)
    s = re.sub(u"(tường \\d+(?: \\([^)]*\\))?) centre", u"\\1 tim", s)
    return s

SIDES = {"B": "Bottom", "T": "Top", "L": "Left", "R": "Right"}
PLAN_TYPES = ("FloorPlan", "CeilingPlan", "EngineeringPlan", "AreaPlan")


def fail(msg):
    raise Exception(msg)


# ---------------------------------------------------------------------------
# small 2D helpers (XY plane, internal feet)
# ---------------------------------------------------------------------------
def xy(p):
    return DB.XYZ(p.X, p.Y, 0)


def unit(v):
    v = xy(v)
    n = v.GetLength()
    return v.Divide(n) if n > 1e-9 else None


def dot(p, a):
    return p.X * a.X + p.Y * a.Y


def parallel(u, v):
    return abs(u.X * v.Y - u.Y * v.X) < PAR_TOL


def perp(v):
    return DB.XYZ(-v.Y, v.X, 0)


def seg_hits(p, q, a, b):
    """True if segment p-q crosses segment a-b (2D)."""
    def cr(o, s, t):
        return (s.X - o.X) * (t.Y - o.Y) - (s.Y - o.Y) * (t.X - o.X)
    d1, d2 = cr(a, b, p), cr(a, b, q)
    d3, d4 = cr(p, q, a), cr(p, q, b)
    return (d1 * d2 <= 0) and (d3 * d4 <= 0)


def eid(x):
    from System import Int64
    return DB.ElementId(Int64(int(x)))


def sr(doc, ref):
    try:
        return ref.ConvertToStableRepresentation(doc)
    except Exception:
        return None


_LINK_UID = None


def ref_key(s):
    """Comparable form of a stable reference ("already dimensioned?" check).
    Revit stores some references differently from how the tool builds them
    (probed on P5, 2026-10-24), so both sides are brought to one form:
      - into a linked model: stored '...:RVTLINK/<link type uid>:<id>...', built
        '...:RVTLINK:<id>...' -> the link type part is dropped;
      - a host element's own reference (e.g. a grid): stored '<uid>:0:SURFACE', built
        '<uid>' -> ':0:SURFACE' is added to a bare uid."""
    global _LINK_UID
    if s is None:
        return None
    if _LINK_UID is None:
        import re
        _LINK_UID = re.compile(u"RVTLINK/[0-9A-Fa-f-]+:")
    s = _LINK_UID.sub(u"RVTLINK:", s)
    if u":" not in s:
        s += u":0:SURFACE"
    return s


# ---------------------------------------------------------------------------
# Sources: the host model and each visible, loaded link
# ---------------------------------------------------------------------------
class Src(object):
    def __init__(self, doc, link=None):
        self.doc = doc
        self.link = link
        self.tr = link.GetTotalTransform() if link else DB.Transform.Identity
        self.name = link.Name.split(" : ")[0] if link else "host"

    def pt(self, p):
        return xy(self.tr.OfPoint(p))

    def vec(self, v):
        return unit(self.tr.OfVector(v))

    def ref(self, r):
        return r.CreateLinkReference(self.link) if self.link else r


def sources(doc, view, include_links):
    out = [Src(doc)]
    if not include_links:
        return out
    for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        try:
            if li.GetLinkDocument() is None or li.IsHidden(view):
                continue
        except Exception:
            continue
        out.append(Src(li.GetLinkDocument(), li))
    return out


def cut_z(view):
    """Absolute elevation of the view's cut plane (host coordinates)."""
    try:
        vr = view.GetViewRange()
        lvl = view.Document.GetElement(vr.GetLevelId(DB.PlanViewPlane.CutPlane))
        return lvl.Elevation + vr.GetOffset(DB.PlanViewPlane.CutPlane)
    except Exception:
        return view.GenLevel.Elevation + 4.0 if view.GenLevel else 0.0


def crop_xy(view):
    """(min, max) XY box of the active crop region in model coordinates, or None."""
    try:
        if not view.CropBoxActive:
            return None
        bb = view.CropBox
        pts = [bb.Transform.OfPoint(DB.XYZ(x, y, 0)) for x in (bb.Min.X, bb.Max.X) for y in (bb.Min.Y, bb.Max.Y)]
        return (min(p.X for p in pts), min(p.Y for p in pts), max(p.X for p in pts), max(p.Y for p in pts))
    except Exception:
        return None


def link_elem_in_view(src, el, z, crop):
    """A linked element counts as 'in the view' when it crosses the cut plane and the crop."""
    bb = el.get_BoundingBox(None)
    if bb is None:
        return False
    pts = [src.tr.OfPoint(DB.XYZ(x, y, zz)) for x in (bb.Min.X, bb.Max.X)
           for y in (bb.Min.Y, bb.Max.Y) for zz in (bb.Min.Z, bb.Max.Z)]
    if not (min(p.Z for p in pts) - 0.01 <= z <= max(p.Z for p in pts) + 0.01):
        return False
    if crop:
        if max(p.X for p in pts) < crop[0] or min(p.X for p in pts) > crop[2]:
            return False
        if max(p.Y for p in pts) < crop[1] or min(p.Y for p in pts) > crop[3]:
            return False
    return True


# ---------------------------------------------------------------------------
# Items: one dimension reference with its position
#   ref  = Reference usable in the HOST view
#   pt   = an XY point on the reference plane (None = position unknown yet)
#   prio = lower wins when two references sit on the same line
# ---------------------------------------------------------------------------
class Item(object):
    def __init__(self, ref, pt, label, prio=5, n=None):
        self.ref = ref
        self.n = n              # normal of the reference plane (host XY); None = unknown
        self.pt = pt
        self.label = label
        self.prio = prio
        self.risky = False      # family faces / reference planes: dropped on a retry
        self.column = False     # column face: dropped when beyond the outermost wall face


# ---------------------------------------------------------------------------
# Failure guard: each string is its own small transaction; if Revit reports an
# error for it ("references no longer parallel", "invalid reference"), that
# transaction rolls back quietly and the string is retried without risky refs.
# Warnings are swallowed and reported. The class is registered once per Revit
# session (pythonnet can't register a .NET-derived class twice), kept on `sys`.
# ---------------------------------------------------------------------------
def _guard():
    import sys
    cls = getattr(sys, "_av_autodim_guard", None)
    if cls is not None:
        return cls
    try:
        if sys.platform == "cli":
            class _Guard(DB.IFailuresPreprocessor):
                def PreprocessFailures(self, fa):
                    return _preprocess(fa)
        else:
            class _Guard(DB.IFailuresPreprocessor):
                __namespace__ = "AVAutoDimGuard"

                def PreprocessFailures(self, fa):
                    return _preprocess(fa)
        sys._av_autodim_guard = _Guard
        return _Guard
    except Exception:
        return None


def _sink():
    import sys
    s = getattr(sys, "_av_autodim_sink", None)
    if s is None:
        s = {"err": [], "warn": []}
        sys._av_autodim_sink = s
    return s


def _preprocess(fa):
    s = _sink()
    has_err = False
    for f in fa.GetFailureMessages():
        try:
            txt = f.GetDescriptionText()
        except Exception:
            txt = "?"
        if f.GetSeverity() == DB.FailureSeverity.Warning:
            s["warn"].append(txt)
            fa.DeleteWarning(f)
        else:
            s["err"].append(txt)
            has_err = True
    if has_err:
        return DB.FailureProcessingResult.ProceedWithRollBack
    return DB.FailureProcessingResult.Continue


# ---------------------------------------------------------------------------
# Grids
# ---------------------------------------------------------------------------
class GridInfo(object):
    def __init__(self, src, grid, ref, p0, p1):
        self.src, self.grid, self.ref = src, grid, ref
        self.p0, self.p1 = p0, p1
        self.dir = unit(p1 - p0)
        self.name = grid.Name

    def item(self):
        return Item(self.ref, self.p0, "grid " + self.name, 0 if self.src.link is None else 1, perp(self.dir))


def collect_grids(doc, view, srcs, crop):
    out = []
    for src in srcs:
        if src.link is None:
            grids = DB.FilteredElementCollector(doc, view.Id).OfClass(DB.Grid)
        else:
            grids = DB.FilteredElementCollector(src.doc).OfClass(DB.Grid)
        for g in grids:
            c = g.Curve
            if not isinstance(c, DB.Line):
                continue
            p0, p1 = src.pt(c.GetEndPoint(0)), src.pt(c.GetEndPoint(1))
            if src.link is None:
                ref = DB.Reference(g)
            else:
                if crop and not seg_in_box(p0, p1, crop):
                    continue
                try:
                    s = sr(doc, DB.Reference(g).CreateLinkReference(src.link)) + ":0:LINEAR"
                    ref = DB.Reference.ParseFromStableRepresentation(doc, s)
                except Exception:
                    continue
            out.append(GridInfo(src, g, ref, p0, p1))
    # one grid per name: the host wins, else the source that brings the most grids
    # (P5: the two structure links both have an "X7", 1.2 m apart)
    count = {}
    for gi in out:
        count[gi.src.name] = count.get(gi.src.name, 0) + 1

    def rank(gi):
        return (0 if gi.src.link is None else 1, -count[gi.src.name])
    out.sort(key=rank)
    keep, names = [], set()
    for gi in out:
        if gi.name in names:
            continue
        dup = False
        for k in keep:          # and never two grids on the same line
            if parallel(k.dir, gi.dir) and abs(dot(gi.p0 - k.p0, perp(k.dir))) < DUP_TOL:
                dup = True
                break
        if not dup:
            keep.append(gi)
            names.add(gi.name)
    return keep


def seg_in_box(p, q, box):
    if min(p.X, q.X) > box[2] or max(p.X, q.X) < box[0]:
        return False
    if min(p.Y, q.Y) > box[3] or max(p.Y, q.Y) < box[1]:
        return False
    return True


# ---------------------------------------------------------------------------
# Walls
# ---------------------------------------------------------------------------
class WallInfo(object):
    """Straight wall in host XY coordinates with its reference planes."""

    def __init__(self, doc, src, wall):
        self.doc, self.src, self.wall = doc, src, wall
        c = wall.Location.Curve
        self.p0, self.p1 = src.pt(c.GetEndPoint(0)), src.pt(c.GetEndPoint(1))
        self.dir = unit(self.p1 - self.p0)
        self.orient = src.vec(wall.Orientation)          # points to the exterior side
        self.width = wall.Width
        self.mid = (self.p0 + self.p1).Multiply(0.5)
        self.ok = self.dir is not None and self.orient is not None
        self.ext_ref = self.int_ref = None
        self.ext_pt = None
        self.layers = None
        try:
            er = DB.HostObjectUtils.GetSideFaces(wall, DB.ShellLayerType.Exterior)
            ir = DB.HostObjectUtils.GetSideFaces(wall, DB.ShellLayerType.Interior)
            if er.Count and ir.Count:
                face = wall.GetGeometryObjectFromReference(er[0])
                fo = src.pt(face.Origin)
                # point on the exterior finish plane, level with the wall middle
                self.ext_pt = self.mid + self.orient.Multiply(dot(fo - self.mid, self.orient))
                self.ext_ref, self.int_ref = src.ref(er[0]), src.ref(ir[0])
        except Exception:
            pass
        if self.ext_pt is None:
            self.ext_pt = self.mid + self.orient.Multiply(self.width / 2.0)
        try:
            cs = wall.WallType.GetCompoundStructure()
            if cs and cs.LayerCount:
                ws = [cs.GetLayerWidth(i) for i in range(cs.LayerCount)]
                f, l = cs.GetFirstCoreLayerIndex(), cs.GetLastCoreLayerIndex()
                if 0 <= f <= l < len(ws):
                    self.layers = (sum(ws[:f]), sum(ws[:l + 1]))   # depth of core ext / int face
        except Exception:
            pass
        self._base = None

    def label(self):
        return "wall %s%s" % (self.wall.Id.Value if hasattr(self.wall.Id, "Value") else self.wall.Id.IntegerValue,
                              "" if self.src.link is None else " (" + self.src.name + ")")

    def plane_pt(self, depth):
        """Point on the plane `depth` feet inside the exterior finish face."""
        return self.ext_pt - self.orient.Multiply(depth)

    def _layer_ref(self, k):
        if self._base is None:
            self._base = sr(self.doc, self.src.ref(DB.Reference(self.wall)))
        return DB.Reference.ParseFromStableRepresentation(self.doc, "%s:-9999:%d" % (self._base, k))

    def items(self, kind, warn=None):
        """Reference items for the planes along this wall: core | finish | centre."""
        lab = self.label()
        try:
            if kind == "core" and self.layers:
                return [Item(self._layer_ref(2), self.plane_pt(self.layers[0]), lab + " core ext", 2, self.orient),
                        Item(self._layer_ref(3), self.plane_pt(self.layers[1]), lab + " core int", 2, self.orient)]
            if kind == "centre":
                return [Item(self._layer_ref(0), self.plane_pt(self.width / 2.0), lab + " centre", 2, self.orient)]
        except Exception:
            pass
        if kind != "finish" and warn is not None:
            warn.append("%s: no %s reference, finish faces used" % (lab, kind))
        out = []
        if self.ext_ref is not None:
            out.append(Item(self.ext_ref, self.plane_pt(0), lab + " ext", 3, self.orient))
        if self.int_ref is not None:
            out.append(Item(self.int_ref, self.plane_pt(self.width), lab + " int", 3, self.orient))
        return out

    def face_toward(self, kind, point):
        """The one item of `kind` whose plane is nearest to `point` (rooms mode)."""
        its = self.items(kind)
        if not its:
            return None
        its.sort(key=lambda it: abs(dot(point - it.pt, self.orient)))
        return its[0]

    def end_items(self, view):
        """Exposed end faces of the wall (faces whose normal runs along the wall)."""
        out = []
        opt = DB.Options()
        opt.ComputeReferences = True
        if self.src.link is None:
            opt.View = view
        try:
            geo = self.wall.get_Geometry(opt)
        except Exception:
            return out
        for g in geo:
            if not isinstance(g, DB.Solid):
                continue
            for f in g.Faces:
                if not isinstance(f, DB.PlanarFace) or f.Reference is None:
                    continue
                if abs(f.FaceNormal.Z) > 0.1:
                    continue
                n = self.src.vec(f.FaceNormal)
                if n is None:
                    continue
                if abs(dot(n, self.dir)) > 1 - 1e-6:
                    out.append(Item(self.src.ref(f.Reference), self.src.pt(f.Origin), self.label() + " end", 4, n))
        return out

    def corners(self):
        d = self.orient.Multiply(self.width / 2.0)
        return [self.p0 + d, self.p0 - d, self.p1 + d, self.p1 - d]


SOLID_LAYERS = ("Structure", "Substrate", "Insulation", "StructuralDeck")


def is_finish_wall(wall):
    """True for walls made only of finish / membrane layers (e.g. WA_F1_10 granite
    cladding, WA_M20 plaster): they are never dimensioned and never block the view."""
    try:
        cs = wall.WallType.GetCompoundStructure()
        if cs is None or cs.LayerCount == 0:
            return False
        for i in range(cs.LayerCount):
            if str(cs.GetLayerFunction(i)) in SOLID_LAYERS:
                return False
        return True
    except Exception:
        return False


def collect_walls(doc, view, srcs, crop, z, finish_count=None):
    out, skipped = [], 0
    for src in srcs:
        if src.link is None:
            walls = DB.FilteredElementCollector(doc, view.Id).OfClass(DB.Wall)
        else:
            walls = DB.FilteredElementCollector(src.doc).OfClass(DB.Wall)
        for w in walls:
            try:
                loc = w.Location
                if not isinstance(loc, DB.LocationCurve) or not isinstance(loc.Curve, DB.Line):
                    skipped += 1
                    continue
                if w.WallType.Kind != DB.WallKind.Basic:
                    skipped += 1
                    continue
                if src.link is not None and not link_elem_in_view(src, w, z, crop):
                    continue
                if is_finish_wall(w):
                    if finish_count is not None:
                        finish_count.append(1)
                    continue
                wi = WallInfo(doc, src, w)
                if wi.ok:
                    out.append(wi)
            except Exception:
                skipped += 1
    return out, skipped


# ---------------------------------------------------------------------------
# Doors / windows
# ---------------------------------------------------------------------------
def fam_faces(view, src, fi, axis, keep=None):
    """Planar faces of a family instance whose normal runs along `axis` (host XY):
    [(point on the face, host reference), ...]. Faces come from the symbol geometry;
    the reference is rebuilt as '<instance uid>:0:INSTANCE:<symbol ref>' (what a
    hand-made dimension uses). keep(q1, q2) can reject a face by its two bbox corners."""
    opt = DB.Options()
    opt.ComputeReferences = True
    if src.link is None:
        opt.View = view
    else:
        opt.DetailLevel = DB.ViewDetailLevel.Fine
    found = []

    def walk(geo, tr, in_symbol=False):
        if geo is None:
            return
        for g in geo:
            if isinstance(g, DB.GeometryInstance):
                walk(g.GetSymbolGeometry(), tr.Multiply(g.Transform), True)
            elif isinstance(g, DB.Solid) and g.Faces.Size:
                for f in g.Faces:
                    if not isinstance(f, DB.PlanarFace) or f.Reference is None:
                        continue
                    n = src.vec(tr.OfVector(f.FaceNormal))
                    if n is None or abs(dot(n, axis)) < 1 - 1e-8:      # exactly along the axis
                        continue
                    if keep is not None:
                        bb = f.GetBoundingBox()
                        if not keep(src.pt(tr.OfPoint(f.Evaluate(bb.Min))), src.pt(tr.OfPoint(f.Evaluate(bb.Max)))):
                            continue
                    found.append((src.pt(tr.OfPoint(f.Origin)), f.Reference, in_symbol))
    try:
        walk(fi.get_Geometry(opt), DB.Transform.Identity)
    except Exception:
        return []
    out = []
    for p, ref, in_symbol in found:
        try:
            if in_symbol:
                # face of the family symbol -> instance reference (as a hand-made dimension)
                s = ref.ConvertToStableRepresentation(src.doc)
                if ":INSTANCE:" not in s:
                    s = "%s:0:INSTANCE:%s" % (fi.UniqueId, s)
                ref = DB.Reference.ParseFromStableRepresentation(src.doc, s)
            # else: the element's own geometry (e.g. cut structural columns): use as is
            out.append((p, src.ref(ref)))
        except Exception:
            pass
    return out


def frame_items(doc, view, src, fi, wall_width):
    """The two outer faces of a door / window FRAME inside the wall thickness
    (e.g. 1450 for DF01_1450X2200, while the Width parameter is 1420).
    Returns [] when no frame faces are found (caller falls back)."""
    try:
        h = src.vec(fi.HandOrientation)
        c = src.pt(fi.Location.Point)
        host = fi.Host
        o = src.vec(host.Orientation)
        hc = src.pt(host.Location.Curve.Evaluate(0.5, True))
    except Exception:
        return []
    if h is None or o is None:
        return []
    half = wall_width / 2.0 + 0.004          # wall half thickness + ~1 mm

    def inside_wall(q1, q2):                 # faces sticking out of the wall: architrave, handle...
        return abs(dot(q1 - hc, o)) <= half and abs(dot(q2 - hc, o)) <= half
    found = fam_faces(view, src, fi, h, inside_wall)
    if len(found) < 2:
        return []
    found.sort(key=lambda x: dot(x[0] - c, h))
    lo, hi = found[0], found[-1]
    if abs(dot(hi[0] - lo[0], h)) < 0.3:                      # < ~90 mm: not a real frame
        return []
    lab = "frame %s" % fi.Id.ToString()
    return [Item(lo[1], lo[0], lab, 1, h), Item(hi[1], hi[0], lab, 1, h)]


def opening_items(b, view, src, fi, wall_width, anchor):
    """The masonry opening of a door / window = the outermost of
       - its frame faces inside the wall (DF01 family: 1450), and
       - its Left / Right / named reference planes (D2AG / D1 families: planes "4"/"5"
         = 1600 / 980, outside the frame faces),
    limited to the frame / Left-Right half width + 50 mm. Plane positions are measured
    with throw-away dimensions. [] if nothing usable."""
    try:
        h = src.vec(fi.HandOrientation)
    except Exception:
        return []
    fr = frame_items(b.doc, view, src, fi, wall_width)
    anc = fr[0] if fr else anchor
    planes = []
    if anc is not None and h is not None:
        for t in ("Left", "Right", "StrongReference", "WeakReference"):
            try:
                refs = fi.GetReferences(getattr(DB.FamilyInstanceReferenceType, t))
            except Exception:
                continue
            for r in refs:
                rr = src.ref(r)
                pt = b.measure(anc, rr, h)
                if pt is not None:
                    it = Item(rr, pt, "opening %s %s" % (t, fi.Id.ToString()), 1, h)
                    it.risky = True
                    planes.append((t, it))
    lr = [it for t, it in planes if t in ("Left", "Right")]
    base = fr if len(fr) == 2 else (lr if len(lr) == 2 else None)
    if base is None:
        return fr
    c = (base[0].pt + base[1].pt).Multiply(0.5)
    lim = max(abs(dot(it.pt - c, h)) for it in base) + 50.0 / FT
    cand = list(fr) + [it for t, it in planes if abs(dot(it.pt - c, h)) <= lim]
    cand.sort(key=lambda it: dot(it.pt - c, h))
    if abs(dot(cand[-1].pt - cand[0].pt, h)) < 0.3:
        return fr
    return [cand[0], cand[-1]]


# ---------------------------------------------------------------------------
# Columns (structural + architectural): block the view and get their faces
# ---------------------------------------------------------------------------
class ColInfo(object):
    def __init__(self, src, el, poly):
        self.src, self.el, self.poly = src, el, poly
        self.dir = None                       # not a wall: no direction

    def label(self):
        return "column %s%s" % (self.el.Id.ToString(), "" if self.src.link is None else " (" + self.src.name + ")")

    def items(self, view, axis):
        """Outermost two faces across `axis` (prio 2, like wall core faces)."""
        f = fam_faces(view, self.src, self.el, axis)
        if not f:
            return []
        f.sort(key=lambda x: dot(x[0], axis))
        out = [Item(f[0][1], f[0][0], self.label(), 2.5, axis)]
        if abs(dot(f[-1][0] - f[0][0], axis)) > DUP_TOL:
            out.append(Item(f[-1][1], f[-1][0], self.label(), 2.5, axis))
        for it in out:
            it.risky = True          # dropped on a retry if Revit refuses the string
            it.column = True         # dropped when beyond the outermost wall face
        return out


def collect_columns(doc, view, srcs, crop, z):
    out = []
    for src in srcs:
        for bic in (DB.BuiltInCategory.OST_StructuralColumns, DB.BuiltInCategory.OST_Columns):
            if src.link is None:
                col = DB.FilteredElementCollector(doc, view.Id)
            else:
                col = DB.FilteredElementCollector(src.doc)
            for el in col.OfCategory(bic).WhereElementIsNotElementType():
                try:
                    if src.link is not None and not link_elem_in_view(src, el, z, crop):
                        continue
                    bb = el.get_BoundingBox(None)
                    if bb is None:
                        continue
                    pts = [src.pt(DB.XYZ(x, y, bb.Min.Z)) for x, y in
                           ((bb.Min.X, bb.Min.Y), (bb.Max.X, bb.Min.Y), (bb.Max.X, bb.Max.Y), (bb.Min.X, bb.Max.Y))]
                    out.append(ColInfo(src, el, pts))
                except Exception:
                    pass
    return out


def opening_refs(src, fi):
    """Left / Right references of a door or window (falls back to the centre)."""
    refs = []
    for t in ("Left", "Right"):
        try:
            for r in fi.GetReferences(getattr(DB.FamilyInstanceReferenceType, t)):
                refs.append(src.ref(r))
        except Exception:
            pass
    if len(refs) < 2:
        try:
            for r in fi.GetReferences(DB.FamilyInstanceReferenceType.CenterLeftRight):
                refs.append(src.ref(r))
        except Exception:
            pass
    return refs


def collect_openings(doc, view, srcs, walls_by_key):
    """{wall key: [(src, FamilyInstance), ...]} for doors/windows hosted by the given walls."""
    out = {}
    for src in srcs:
        for bic in (DB.BuiltInCategory.OST_Doors, DB.BuiltInCategory.OST_Windows):
            if src.link is None:
                col = DB.FilteredElementCollector(doc, view.Id)
            else:
                col = DB.FilteredElementCollector(src.doc)
            for fi in col.OfCategory(bic).WhereElementIsNotElementType():
                try:
                    host = fi.Host
                except Exception:
                    host = None
                if host is None:
                    continue
                key = (src.name, host.Id.ToString())
                if key in walls_by_key:
                    out.setdefault(key, []).append((src, fi))
    return out


def wall_key(wi):
    return (wi.src.name, wi.wall.Id.ToString())


# ---------------------------------------------------------------------------
# Dimension builder
# ---------------------------------------------------------------------------
class Builder(object):
    def __init__(self, doc, view, dim_type, skip_existing):
        self.doc, self.view, self.dt = doc, view, dim_type
        self.z = view.GenLevel.Elevation if view.GenLevel else 0.0
        self.created, self.skipped = [], []
        self.center = None          # model centre (XY); set by run()
        self.min_seg = DUP_TOL      # merge distance (feet); set by run()
        self.last_used = []
        self.per_tx = False         # True: each string in its own guarded transaction
        self.warn = None            # list for swallowed Revit warnings
        self.existing = []          # (reference keys, a point on the dimension line)
        if skip_existing:
            for d in DB.FilteredElementCollector(doc, view.Id).OfClass(DB.Dimension):
                try:
                    keys = frozenset(ref_key(sr(doc, d.References.get_Item(i))) for i in range(d.References.Size))
                    self.existing.append((keys, xy(d.Curve.Origin)))
                except Exception:
                    pass

    def is_existing(self, keys, line_pt, axis):
        """Same references already dimensioned on the same side of the model centre."""
        n = perp(axis)
        for k, p in self.existing:
            if k != keys:
                continue
            if self.center is None:
                return True
            if (dot(p - self.center, n) >= 0) == (dot(line_pt - self.center, n) >= 0):
                return True
        return False

    def P(self, p):
        return DB.XYZ(p.X, p.Y, self.z)

    def measure(self, anchor, ref, axis):
        """Position point of `ref` along `axis`, measured with a throw-away dimension
        against `anchor` (an Item with a known point). None if Revit refuses."""
        if self.doc.IsModifiable:
            st = DB.SubTransaction(self.doc)
        else:
            st = DB.Transaction(self.doc, "AutoDim measure")
        st.Start()
        try:
            a = self.P(anchor.pt)
            ra = DB.ReferenceArray()
            ra.Append(anchor.ref)
            ra.Append(ref)
            d = self.doc.Create.NewDimension(self.view, DB.Line.CreateBound(a - axis.Multiply(500), a + axis.Multiply(500)), ra, self.dt)
            pos = 2 * dot(d.Origin, axis) - dot(anchor.pt, axis)
            return anchor.pt + axis.Multiply(pos - dot(anchor.pt, axis))
        except Exception:
            return None
        finally:
            st.RollBack()

    def merge(self, items, axis):
        """Known items sorted along `axis`; references closer than min_seg merge into
        one (the lower prio wins: grid 0, frame 1, core face 2, wall end 3, finish 3)."""
        known = [it for it in items if it.pt is not None]
        known.sort(key=lambda it: dot(it.pt, axis))
        uniq = []
        for it in known:
            if uniq and abs(dot(it.pt, axis) - dot(uniq[-1].pt, axis)) < self.min_seg:
                if it.prio < uniq[-1].prio:
                    uniq[-1] = it
                continue
            uniq.append(it)
        return uniq

    def _make(self, refs, a, b, tag):
        """NewDimension, in its own guarded transaction when per_tx is on.
        Returns (Dimension or None, error text)."""
        ra = DB.ReferenceArray()
        for r in refs:
            ra.Append(r)
        if not self.per_tx:
            try:
                d = self.doc.Create.NewDimension(self.view, DB.Line.CreateBound(a, b), ra, self.dt)
                return d, None if d is not None else "no dimension"
            except Exception as e:
                return None, str(e).split("\n")[0][:80]
        t = DB.Transaction(self.doc, "AutoDim: " + tag)
        g = _guard()
        sink = _sink()
        del sink["err"][:]
        if g is not None:
            fo = t.GetFailureHandlingOptions()
            fo.SetFailuresPreprocessor(g())
            fo.SetClearAfterRollback(True)
            t.SetFailureHandlingOptions(fo)
        t.Start()
        try:
            d = self.doc.Create.NewDimension(self.view, DB.Line.CreateBound(a, b), ra, self.dt)
        except Exception as e:
            t.RollBack()
            return None, str(e).split("\n")[0][:80]
        if d is None:
            t.RollBack()
            return None, "no dimension"
        st = t.Commit()
        if self.warn is not None and sink["warn"]:
            self.warn.extend(sink["warn"])
            del sink["warn"][:]
        if st != DB.TransactionStatus.Committed or not d.IsValidObject:
            return None, "; ".join(sink["err"])[:120] or str(st)
        return d, None

    def chain(self, items, axis, line_pt, tag, min_refs=2):
        """Create one dimension string through `items` (measured along `axis`),
        with its line passing through `line_pt`. Returns the Dimension or None.
        The items actually used are kept in self.last_used (for sum strings)."""
        self.last_used = []
        # Revit only accepts references that are EXACTLY parallel: drop planes whose
        # normal is off the string direction (walls a fraction of a degree off square)
        ok, off = [], []
        for it in items:
            if it.n is not None and abs(it.n.X * axis.Y - it.n.Y * axis.X) > EXACT_TOL:
                off.append(it)
            else:
                ok.append(it)
        if off:
            names = sorted(set(it.label.rsplit(" ", 1)[0] if it.label.endswith((" ext", " int", " end")) else it.label
                               for it in off))
            self.skipped.append("%s: %d reference(s) not exactly square to the string left out (%s)"
                                % (tag, len(off), ", ".join(names[:5]) + (" ..." if len(names) > 5 else "")))
        items = ok
        uniq = self.merge(items, axis)
        self.last_used = uniq
        refs = [it.ref for it in uniq] + [it.ref for it in items if it.pt is None]
        if len(refs) < min_refs:
            self.skipped.append("%s: only %d reference(s)" % (tag, len(refs)))
            return None
        keys = frozenset(ref_key(sr(self.doc, r)) for r in refs)
        if self.is_existing(keys, line_pt, axis):
            self.skipped.append("%s: already dimensioned" % tag)
            return None
        ps = [dot(it.pt, axis) for it in uniq] or [dot(line_pt, axis)]
        o = line_pt - axis.Multiply(dot(line_pt, axis))
        a = self.P(o + axis.Multiply(min(ps) - 1.0))
        b = self.P(o + axis.Multiply(max(ps) + 1.0))
        d, err = self._make(refs, a, b, tag)
        if d is None and any(it.risky for it in items):
            # retry without column faces / opening reference planes
            safe = [it for it in items if not it.risky]
            uniq = self.merge(safe, axis)
            self.last_used = uniq
            refs = [it.ref for it in uniq] + [it.ref for it in safe if it.pt is None]
            if len(refs) >= min_refs:
                d, err2 = self._make(refs, a, b, tag)
                if d is not None:
                    self.skipped.append("%s: Revit refused some column / opening references (%s); "
                                        "made without them" % (tag, err))
                    keys = frozenset(ref_key(sr(self.doc, r)) for r in refs)
        if d is None:
            self.skipped.append("%s: Revit refused (%s)" % (tag, err))
            self.last_used = []
            return None
        self.existing.append((keys, xy(line_pt)))
        try:
            if d.Segments.Size:
                vals = [int(round(sg.Value * FT)) for sg in d.Segments]
            else:
                vals = [int(round(d.Value * FT))]
        except Exception:
            vals = []
        self.created.append({"tag": tag, "refs": len(refs), "id": d.Id.ToString(), "mm": vals})
        return d


# ---------------------------------------------------------------------------
# Side geometry
# ---------------------------------------------------------------------------
def side_vectors(view, side):
    """(outward normal s, chain axis a) for a view side."""
    r, u = unit(view.RightDirection), unit(view.UpDirection)
    if side == "B":
        return u.Negate(), r
    if side == "T":
        return u, r
    if side == "L":
        return r.Negate(), u
    return r, u


def crop_range(view, v):
    """(min, max) of the active crop region along vector v, or None."""
    try:
        if not view.CropBoxActive:
            return None
        bb = view.CropBox
        vals = [dot(bb.Transform.OfPoint(DB.XYZ(x, y, 0)), v)
                for x in (bb.Min.X, bb.Max.X) for y in (bb.Min.Y, bb.Max.Y)]
        return (min(vals), max(vals))
    except Exception:
        return None


def wall_poly(w):
    """Wall footprint (4 corners) from its location line, stretched by half its
    thickness at both ends so corner joins have no gap."""
    e = w.dir.Multiply(w.width / 2.0)
    d = w.orient.Multiply(w.width / 2.0)
    return [w.p0 - e + d, w.p1 + e + d, w.p1 + e - d, w.p0 - e - d]


def _hit(poly, a, s, t):
    """Highest position along s where the line {position along a = t} meets the polygon."""
    best = None
    n = len(poly)
    for i in range(n):
        p, q = poly[i], poly[(i + 1) % n]
        ta, tb = dot(p, a), dot(q, a)
        if abs(tb - ta) < 1e-9:
            if abs(ta - t) < 1e-9:
                v = max(dot(p, s), dot(q, s))
            else:
                continue
        elif (ta - t) * (tb - t) <= 0:
            u = (t - ta) / (tb - ta)
            v = dot(p, s) + u * (dot(q, s) - dot(p, s))
        else:
            continue
        if best is None or v > best:
            best = v
    return best


PROFILE_STEP = 50.0 / FT     # scan every 50 mm along the side
MIN_SEEN = 3                 # a wall must be seen over >= 3 steps (150 mm) to count


def obstacles(walls, cols):
    """[(element info, footprint polygon)] for the profile scan: walls and columns."""
    return [(w, wall_poly(w)) for w in walls] + [(c, c.poly) for c in cols]


def profile(obst, s, a, rng, border):
    """Look in from the view edge (side normal s) every 50 mm along the side:
    [(t, (element, position along s) or None), ...], the first wall / column met
    at each point. obst = obstacles(walls, columns)."""
    polys = []
    for w, pl in obst:
        ta = [dot(p, a) for p in pl]
        polys.append((w, pl, min(ta), max(ta)))
    out = []
    t = rng[0] + PROFILE_STEP / 2.0
    while t < rng[1]:
        best = None
        for w, pl, lo, hi in polys:
            if t < lo or t > hi:
                continue
            v = _hit(pl, a, s, t)
            if v is None:
                continue
            if border is not None and v > border:
                v = border
            if best is None or v > best[1] + DUP_TOL:
                best = (w, v)
            elif abs(v - best[1]) <= DUP_TOL and _along(w, a) and not _along(best[0], a):
                best = (w, v)        # tie: the wall running along the side wins
        out.append((t, best))
        t += PROFILE_STEP
    return out


def facade_from_profile(prof, a):
    """Facade elements = walls parallel to the side, and columns, that are first seen
    over >= MIN_SEEN steps. Returns (walls, columns, outermost position) or ([], [], None)."""
    seen, top = {}, {}
    for t, h in prof:
        if h is None:
            continue
        w, v = h
        if w.dir is not None and not parallel(w.dir, a):
            continue
        seen[id(w)] = (w, seen.get(id(w), (w, 0))[1] + 1)
        top[id(w)] = max(top.get(id(w), v), v)
    els = [w for k, (w, n) in seen.items() if n >= MIN_SEEN]
    fac = [w for w in els if w.dir is not None]
    cols = [w for w in els if w.dir is None]
    if not els:
        return [], [], None
    return fac, cols, max(top[id(w)] for w in els)


def _along(w, a):
    """Wall parallel to the side, or a column (both face the side)."""
    return w.dir is None or parallel(w.dir, a)


def seen_ids(prof):
    """ids of every element (any direction) first seen over >= MIN_SEEN steps."""
    n = {}
    for t, h in prof:
        if h is not None:
            n[id(h[0])] = n.get(id(h[0]), 0) + 1
    return set(k for k, c in n.items() if c >= MIN_SEEN)


def first_hit(prof, t):
    """(element, position) first seen at position t along the side (nearest scan step)."""
    best, bd = None, None
    for tt, h in prof:
        d = abs(tt - t)
        if bd is None or d < bd:
            best, bd = h, d
    return best


def first_at(prof, t):
    """The element first seen at position t along the side (nearest scan step)."""
    h = first_hit(prof, t)
    return h[0] if h else None


# ---------------------------------------------------------------------------
# Main entry
# ---------------------------------------------------------------------------
def find_dim_type(doc, name):
    first = None
    for t in DB.FilteredElementCollector(doc).OfClass(DB.DimensionType):
        try:
            if t.StyleType != DB.DimensionStyleType.Linear:
                continue
            n = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString()
        except Exception:
            continue
        if not n:
            continue
        if first is None:
            first = t
        if n == name:
            return t, n
    if first is None:
        fail("No linear dimension type in the model.")
    return first, first.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString()


def linear_dim_type_names(doc):
    out = []
    for t in DB.FilteredElementCollector(doc).OfClass(DB.DimensionType):
        try:
            if t.StyleType == DB.DimensionStyleType.Linear:
                n = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString()
                if n and n.strip() and n not in out:
                    out.append(n)
        except Exception:
            pass
    return sorted(out)


def check_view(view):
    if view is None or view.IsTemplate:
        fail("Open a plan view first.")
    if str(view.ViewType) not in PLAN_TYPES:
        fail("AutoDim works in plan views only (active view is a %s)." % view.ViewType)


def run(doc, uidoc, inputs=None):
    """Add the dimensions. Returns a report dict (see the README)."""
    cfg = dict(DEFAULTS)
    cfg.update(inputs or {})
    view = doc.GetElement(eid(cfg["view_id"])) if cfg.get("view_id") else doc.ActiveView
    check_view(view)
    modes = list(cfg["modes"] or [])
    if not modes:
        fail("Choose at least one mode.")
    warn = []
    scale = view.Scale or 100
    off1 = cfg["offset_mm"] * scale / FT
    gap = cfg["row_gap_mm"] * scale / FT
    dt, dt_name = find_dim_type(doc, cfg["dim_type"])
    if dt_name != cfg["dim_type"]:
        warn.append("Dimension type '%s' not found, used '%s'." % (cfg["dim_type"], dt_name))
    if not dt_name.startswith("AV_"):
        warn.append("Dimension type '%s' is not a company AV_ type." % dt_name)

    z = cut_z(view)
    crop = crop_xy(view)
    srcs = sources(doc, view, cfg["include_links"])
    grids = collect_grids(doc, view, srcs, crop)
    fin = []
    walls, n_curved = collect_walls(doc, view, srcs, crop, z, fin)
    if n_curved:
        warn.append("%d curved / curtain / stacked walls ignored." % n_curved)
    if fin:
        warn.append("%d finish-only walls (cladding / plaster, no structure layer) ignored." % len(fin))

    report = {"view": view.Name, "scale": scale, "dim_type": dt_name,
              "links": [s.name for s in srcs if s.link is not None],
              "grids": len(grids), "walls": len(walls), "modes": modes,
              "created": [], "skipped": [], "warnings": warn}

    # one undo step: a TransactionGroup with one small guarded transaction per string
    t = None
    if cfg["transaction"]:
        t = DB.TransactionGroup(doc, "AV AutoDim")
        t.Start()
    try:
        b = Builder(doc, view, dt, cfg["skip_existing"])
        b.per_tx = t is not None
        b.warn = warn
        b.center = _center(walls, grids)
        b.min_seg = max(DUP_TOL, float(cfg.get("min_seg_mm") or 0) / FT)
        if "grids" in modes or "exterior" in modes:
            cols = collect_columns(doc, view, srcs, crop, z) if "exterior" in modes else []
            _do_sides(b, view, cfg, modes, grids, walls, cols, srcs, off1, gap, warn)
        if "line" in modes or "selected" in modes:
            _do_line(b, doc, uidoc, view, cfg, modes, grids, walls, srcs, warn)
        if "rooms" in modes:
            _do_rooms(b, doc, uidoc, view, cfg, walls, warn)
        if t is not None:
            if b.created:
                t.Assimilate()
            else:
                t.RollBack()
    except Exception:
        if t is not None and t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    report["created"] = b.created
    report["skipped"] = b.skipped
    report["count"] = len(b.created)
    lang = cfg.get("lang") or "en"
    if lang == "vi":
        for c in report["created"]:
            c["tag"] = tr_tag(c["tag"], lang)
        report["skipped"] = [tr(m, lang) for m in report["skipped"]]
        report["warnings"] = [tr(m, lang) for m in report["warnings"]]
    return report


# ---------------------------------------------------------------------------
# Several views in one run (selected viewports on a sheet, or views picked from a list)
# ---------------------------------------------------------------------------
def iv(element_id):
    """Plain int from an ElementId (Revit 2024+ .Value, older .IntegerValue)."""
    try:
        return int(element_id.Value)
    except Exception:
        return int(element_id.IntegerValue)


def is_plan(view):
    return view is not None and not view.IsTemplate and str(view.ViewType) in PLAN_TYPES


def _type_name(doc, view):
    try:
        return doc.GetElement(view.GetTypeId()).Name
    except Exception:
        return str(view.ViewType)


def views_on_sheet(doc, sheet, selected_ids=None):
    """Plan views on a sheet: the selected viewports, else every viewport on it.
    Returns (view ids, notes about other views skipped, True if the selection was used)."""
    vps = []
    for i in selected_ids or []:
        el = doc.GetElement(i)
        if isinstance(el, DB.Viewport) and el.SheetId == sheet.Id:
            vps.append(el)
    used = bool(vps)
    if not vps:
        vps = [doc.GetElement(i) for i in sheet.GetAllViewports()]
    ids, notes = [], []
    for vp in vps:
        v = doc.GetElement(vp.ViewId) if vp is not None else None
        if v is None:
            continue
        if is_plan(v):
            if iv(v.Id) not in ids:
                ids.append(iv(v.Id))
        else:
            notes.append("%s: not a plan view (%s), skipped." % (v.Name, v.ViewType))
    return ids, notes, used


def view_choices(doc):
    """What the button's list shows (read-only).
    Returns (sheets, views):
      sheets = [(sheet number, sheet name, [plan view ids on it])], only sheets with plan views
      views  = [(view id, "type: name", sheet number or "")], every plan view (no templates)."""
    placed, sheets = {}, {}
    for vp in DB.FilteredElementCollector(doc).OfClass(DB.Viewport):
        v = doc.GetElement(vp.ViewId)
        sh = doc.GetElement(vp.SheetId)
        if sh is None or not is_plan(v):
            continue
        placed[iv(v.Id)] = sh.SheetNumber
        sheets.setdefault(iv(sh.Id), [sh.SheetNumber, sh.Name, []])[2].append(iv(v.Id))
    views = []
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        if is_plan(v):
            views.append((iv(v.Id), u"%s: %s" % (_type_name(doc, v), v.Name), placed.get(iv(v.Id), u"")))
    views.sort(key=lambda x: x[1])
    sh_list = sorted([tuple(s) for s in sheets.values()], key=lambda s: s[0])
    return sh_list, views


def run_views(doc, uidoc, inputs, view_ids, progress=None):
    """Run AutoDim on several plan views one after the other; they don't need to be open.
    Each view gets the same settings (offsets stay in paper mm, so each view's own scale
    and crop are used). Line / selected modes need picks in the open view, so a batch
    refuses them. Each view is its own small undo group (run()); wrap the call in a
    TransactionGroup for one Ctrl+Z. A view that fails is reported and the others go on.
    progress(i, n, view name) returning False stops before view i.
    Returns {"reports": [run() report per view], "failed": ["view: message"],
             "count": strings added in all views, "views": views done, "stopped": msg or None}"""
    cfg_in = dict(inputs or {})
    lang = cfg_in.get("lang") or "en"
    ids = []
    for i in view_ids or []:
        n = int(i)
        if n not in ids:
            ids.append(n)
    if not ids:
        fail("Choose at least one view.")
    active = doc.ActiveView
    act_id = iv(active.Id) if active is not None else 0
    modes = cfg_in.get("modes") or DEFAULTS["modes"]
    if ("line" in modes or "selected" in modes) and (len(ids) > 1 or ids[0] != act_id):
        fail("Interior walls along a line and Selected elements work in the open view only.")
    out = {"reports": [], "failed": [], "count": 0, "views": 0, "stopped": None}
    for k, n in enumerate(ids):
        v = doc.GetElement(eid(n))
        name = v.Name if v is not None else str(n)
        if progress is not None and progress(k, len(ids), name) is False:
            out["stopped"] = tr("Stopped by you after %d of %d views." % (k, len(ids)), lang)
            break
        if v is None:
            out["failed"].append(tr("View %d no longer exists." % n, lang))
            continue
        if not is_plan(v):
            out["failed"].append(tr("%s: not a plan view (%s), skipped." % (name, v.ViewType), lang))
            continue
        cfg = dict(cfg_in)
        cfg["view_id"] = n
        cfg["use_selection"] = bool(cfg_in.get("use_selection", True)) and n == act_id
        try:
            rep = run(doc, uidoc, cfg)
        except Exception as e:
            out["failed"].append(u"%s: %s" % (name, tr(u"%s" % e, lang)))
            continue
        out["reports"].append(rep)
        out["count"] += rep["count"]
        out["views"] += 1
    return out


def _swallower(sink):
    try:
        from av_dan_trang import _warning_swallower
        return _warning_swallower(sink)
    except Exception:
        return None


def _center(walls, grids):
    pts = []
    for w in walls:
        pts.extend([w.p0, w.p1])
    if not pts:
        for g in grids:
            pts.extend([g.p0, g.p1])
    if not pts:
        return None
    return DB.XYZ((min(p.X for p in pts) + max(p.X for p in pts)) / 2.0,
                  (min(p.Y for p in pts) + max(p.Y for p in pts)) / 2.0, 0)


def _ranges(view, walls, grids, s, a):
    """(range along a, border along s) of the area to dimension: the crop region when
    it is on (callouts!), else the walls (and grids) with a 300 mm margin."""
    cr = crop_range(view, a)
    cb = crop_range(view, s)
    if cr is not None and cb is not None:
        return cr, cb[1]
    va, vs = [], []
    for w in walls:
        for c in w.corners():
            va.append(dot(c, a))
            vs.append(dot(c, s))
    for g in grids:
        if parallel(g.dir, perp(a)):
            va.append(dot(g.p0, a))
    if not va:
        return None, None
    return (min(va) - 1.0, max(va) + 1.0), (max(vs) + 1.0 if vs else None)


def _in_range(it, a, rng):
    if it.pt is None:
        return True
    p = dot(it.pt, a)
    return rng[0] - DUP_TOL <= p <= rng[1] + DUP_TOL


def _at_end(w, f, e):
    """Wall w contains end e of facade wall f (corner / butt joint)."""
    tol = 0.05
    lo = min(dot(w.p0, w.dir), dot(w.p1, w.dir)) - f.width / 2.0 - tol
    hi = max(dot(w.p0, w.dir), dot(w.p1, w.dir)) + f.width / 2.0 + tol
    return abs(dot(e - w.mid, w.orient)) <= w.width / 2.0 + f.width / 2.0 + tol and lo <= dot(e, w.dir) <= hi


def _lands_on(w, f):
    """One end of wall w lands on facade wall f anywhere along it (T-junction)."""
    tol = 0.05
    lo = min(dot(f.p0, f.dir), dot(f.p1, f.dir)) - f.width / 2.0 - tol
    hi = max(dot(f.p0, f.dir), dot(f.p1, f.dir)) + f.width / 2.0 + tol
    for e in (w.p0, w.p1):
        if abs(dot(e - f.mid, f.orient)) <= f.width / 2.0 + tol and lo <= dot(e, f.dir) <= hi:
            return True
    return False


def _in_poly(p, poly, tol):
    """Point inside a convex footprint (grown by tol)."""
    n = len(poly)
    ds = []
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        e = unit(b - a)
        if e is not None:
            ds.append((p.X - a.X) * e.Y - (p.Y - a.Y) * e.X)   # signed distance to the edge line
    return all(d >= -tol for d in ds) or all(d <= tol for d in ds)


def _snap_out(it, walls, a, kind, dist, sign):
    """The outermost core face (chosen kind) of any wall across the row that lies
    beyond `it` (direction sign along a) by at most `dist`; None if there is none."""
    best, bd = None, None
    for w in walls:
        if not parallel(w.dir, perp(a)):
            continue
        for c in w.items(kind):
            d = (dot(c.pt, a) - dot(it.pt, a)) * sign
            if DUP_TOL < d <= dist and (bd is None or d > bd):
                best, bd = c, d
    return best


def _facade_items(b, view, cfg, srcs, walls, fac, cols, kind, prof, a, warn):
    """Row 1 references for one side (rules from the user's corrections, 2026-10-23):
       - each outer wall's own end faces,
       - core faces (or chosen kind) of every wall that meets an outer wall
         (at its ends or as a T anywhere along it),
       - faces of the columns seen from this side,
       - door / window openings in the outer walls, only where that wall is the one
         seen from this side (no peeking through gaps), measured to the masonry opening."""
    items = []
    used = set()
    seen = seen_ids(prof)
    fpos = {}                                # outermost seen position of each element
    for t, h in prof:
        if h is not None:
            fpos[id(h[0])] = max(fpos.get(id(h[0]), h[1]), h[1])

    def add(w):
        if id(w) not in used:
            used.add(id(w))
            items.extend(w.items(kind, warn))

    for f in fac:
        for e, other in ((f.p0, f.p1), (f.p1, f.p0)):
            # is this end visible from the edge? (look 25 mm inside the end)
            inward = unit(other - e)
            t_end = dot(e + inward.Multiply(25.0 / FT), a) if inward is not None else dot(e, a)
            hit = first_hit(prof, t_end)
            if hit is None or (hit[0] is not f and abs(hit[1] - fpos.get(id(f), -1e9)) > DUP_TOL):
                continue                     # hidden behind something (flush continuation is OK)
            for it in f.end_items(view):     # the wall's own end face (exposed ends only)
                if abs(dot(it.pt - e, a)) <= f.width + 0.05:
                    items.append(it)
            for w in walls:
                if w is not f and not parallel(w.dir, f.dir) and _at_end(w, f, e):
                    add(w)                                   # corner / butt at a visible end
        for w in walls:
            if w is not f and id(w) in seen and not parallel(w.dir, f.dir) and _lands_on(w, f):
                add(w)                                       # T-wall that is itself seen
    for c in cols:
        items.extend(c.items(view, a))
        for w in walls:
            if parallel(w.dir, a):
                continue
            for e in (w.p0, w.p1):
                if _in_poly(e, c.poly, w.width / 2.0 + 0.05) and first_at(prof, dot(e, a)) is c:
                    add(w)                                   # wall running into a seen column
                    break
    if cfg["openings"]:
        keys = dict((wall_key(w), w) for w in fac)
        ops = collect_openings(b.doc, view, srcs, keys)
        anchor = None
        for it in items:
            if it.pt is not None:
                anchor = it
                break
        for key, lst in ops.items():
            host = keys[key]
            for src, fi in lst:
                try:
                    t = dot(src.pt(fi.Location.Point), a)
                except Exception:
                    continue
                if first_at(prof, t) is not host:
                    continue                                 # that wall isn't seen here
                op = opening_items(b, view, src, fi, host.wall.Width, anchor)
                if op:
                    items.extend(op)
                    continue
                warn.append("Opening %s: no frame faces or reference planes found, used Left / Right." % fi.Id.ToString())
                for r in opening_refs(src, fi):
                    pt = b.measure(anchor, r, host.dir) if anchor else None
                    items.append(Item(r, pt, "opening %s" % fi.Id.ToString(), 1))
    # column faces beyond the outermost wall face are not dimensioned (user's corrections)
    wp = [dot(it.pt, a) for it in items if it.pt is not None and it.label.startswith("wall")]
    if wp:
        lo, hi = min(wp) - DUP_TOL, max(wp) + DUP_TOL
        items = [it for it in items if not (it.column and it.pt is not None and not lo <= dot(it.pt, a) <= hi)]
    # the first / last reference moves out to a structure line (core face of any wall
    # across the row) lying within the merge distance OUTSIDE it (P5: the bottom row
    # starts on the C350 line, 15 mm outside the masonry wall)
    known = [it for it in items if it.pt is not None]
    if known:
        lo_it = min(known, key=lambda i: dot(i.pt, a))
        hi_it = max(known, key=lambda i: dot(i.pt, a))
        for ext_it, sign in ((lo_it, -1), (hi_it, 1)):
            s_it = _snap_out(ext_it, walls, a, kind, b.min_seg, sign)
            if s_it is not None:
                items = [s_it if it is ext_it else it for it in items]
    return items


def _do_sides(b, view, cfg, modes, grids, walls, cols, srcs, off1, gap, warn):
    kind = cfg["wall_ref"]
    obst = obstacles(walls, cols)
    for side in cfg["sides"]:
        s, a = side_vectors(view, side)
        nm = SIDES.get(side, side)
        rng, border = _ranges(view, walls, grids, s, a)
        if rng is None:
            warn.append("%s: nothing to dimension." % nm)
            continue
        side_grids = [g for g in grids if parallel(g.dir, perp(a)) and rng[0] <= dot(g.p0, a) <= rng[1]]
        prof = profile(obst, s, a, rng, border)
        fac, fcols, ext = facade_from_profile(prof, a)
        if ext is None:
            hits = [h[1] for t, h in prof if h is not None]
            ext = max(hits) if hits else border
        if ext is None:
            warn.append("%s: nothing to dimension." % nm)
            continue
        cb = crop_range(view, s)
        if cb is not None:
            ext = max(ext, cb[1])        # strings go outside the crop region (user's corrections)

        def line_at(k):
            return s.Multiply(ext + off1 + k * gap)

        if "exterior" in modes:
            if not fac:
                warn.append("%s: no straight wall parallel to this side is seen from the view edge "
                            "(angled or curved facades are not dimensioned yet)." % nm)
                items = []
            else:
                items = _facade_items(b, view, cfg, srcs, walls, fac, fcols, kind, prof, a, warn)
            if "grids" in modes:
                items.extend(g.item() for g in side_grids)
            items = [it for it in items if _in_range(it, a, rng)]
            if items:
                d = b.chain(items, a, line_at(0), "%s row 1 walls + openings%s" % (nm, " + grids" if "grids" in modes else ""))
                used = list(b.last_used)
                if d is not None and len(used) > 2:
                    b.chain([used[0], used[-1]], a, line_at(1), "%s row 2 sum" % nm)
        elif "grids" in modes:
            if len(side_grids) < 2:
                warn.append("%s: fewer than 2 grids across this side." % nm)
                continue
            b.chain([g.item() for g in side_grids], a, line_at(0), "%s row 1 grids" % nm)
            used = list(b.last_used)
            if cfg["grid_overall"] and len(used) > 2:
                b.chain([used[0], used[-1]], a, line_at(1), "%s row 2 grids sum" % nm)


def _line_input(cfg):
    lf = cfg.get("line_ft")
    if not lf or len(lf) != 2:
        fail("Pick the dimension line first (two points).")
    p, q = DB.XYZ(lf[0][0], lf[0][1], 0), DB.XYZ(lf[1][0], lf[1][1], 0)
    a = unit(q - p)
    if a is None:
        fail("The two picked points are the same.")
    return p, q, a


def _do_line(b, doc, uidoc, view, cfg, modes, grids, walls, srcs, warn):
    p, q, a = _line_input(cfg)
    kind = cfg["wall_ref"]
    n = perp(a)
    if "line" in modes:
        items = []
        for w in walls:
            if parallel(w.dir, n) and seg_hits(p, q, w.p0 - w.dir.Multiply(w.width / 2), w.p1 + w.dir.Multiply(w.width / 2)):
                items.extend(w.items(kind, warn))
        if cfg["line_grids"]:
            for g in grids:
                if parallel(g.dir, n) and seg_hits(p, q, g.p0, g.p1):
                    items.append(g.item())
        b.chain(items, a, p, "line")
    if "selected" in modes:
        items = selected_items(doc, uidoc, cfg, a, n, kind, walls, grids, warn, b)
        b.chain(items, a, p, "selected")


def selected_items(doc, uidoc, cfg, a, n, kind, walls, grids, warn, b):
    sel = cfg.get("selected")
    pairs = []
    if sel is None:
        for i in uidoc.Selection.GetElementIds():
            pairs.append((i, None))
    else:
        for row in sel:
            li = doc.GetElement(eid(row[1])) if row[1] else None
            pairs.append((eid(row[0]), li))
    if not pairs:
        fail("Select the elements to dimension first.")
    host = Src(doc)
    items, fam_refs = [], []
    for el_id, li in pairs:
        src = Src(li.GetLinkDocument(), li) if li else host
        el = src.doc.GetElement(el_id)
        if el is None:
            continue
        if isinstance(el, DB.Grid):
            for g in grids:
                if g.grid.Id == el.Id and g.src.name == src.name:
                    if parallel(g.dir, n):
                        items.append(g.item())
                    else:
                        warn.append("Selected grid %s runs along the line, skipped." % el.Name)
                    break
            else:
                if src.link is None and parallel(unit(el.Curve.Direction), n):
                    items.append(Item(DB.Reference(el), xy(el.Curve.Origin), "grid " + el.Name, 0,
                                      perp(unit(el.Curve.Direction))))
        elif isinstance(el, DB.Wall):
            try:
                wi = WallInfo(doc, src, el)
            except Exception:
                wi = None
            if wi is None or not wi.ok:
                warn.append("Selected wall %s skipped (not straight)." % el.Id.ToString())
            elif parallel(wi.dir, n):
                items.extend(wi.items(kind, warn))
            else:
                warn.append("Selected wall %s runs along the line, skipped." % el.Id.ToString())
        elif isinstance(el, DB.FamilyInstance):
            h, f = src.vec(el.HandOrientation), src.vec(el.FacingOrientation)
            cat = el.Category.Id.ToString() if el.Category else ""
            is_open = cat in (DB.ElementId(DB.BuiltInCategory.OST_Doors).ToString(),
                              DB.ElementId(DB.BuiltInCategory.OST_Windows).ToString())
            rt = None
            if h is not None and parallel(h, a):
                rt = ["Left", "Right"] if is_open else ["CenterLeftRight"]
            elif f is not None and parallel(f, a) and not is_open:
                rt = ["CenterFrontBack"]
            if rt is None:
                warn.append("Selected %s %s has no reference across the line." % (el.Category.Name if el.Category else "element", el.Id.ToString()))
                continue
            if is_open:
                try:
                    fr = frame_items(doc, b.view, src, el, el.Host.Width)
                except Exception:
                    fr = []
                if fr:
                    items.extend(fr)
                    continue
            for t in rt:
                for r in el.GetReferences(getattr(DB.FamilyInstanceReferenceType, t)):
                    fam_refs.append((src.ref(r), "%s %s" % (t, el.Id.ToString())))
        else:
            warn.append("Selected element %s is not a grid, wall, column, door or window." % el.Id.ToString())
    anchor = None
    for it in items:
        if it.pt is not None:
            anchor = it
            break
    for r, lab in fam_refs:
        pt = b.measure(anchor, r, a) if anchor else None
        items.append(Item(r, pt, lab, 3))
    return items


def _do_rooms(b, doc, uidoc, view, cfg, walls, warn):
    kind = cfg["wall_ref"]
    ids = cfg.get("room_ids")
    rooms = []
    if ids:
        rooms = [doc.GetElement(eid(i)) for i in ids]
    else:
        sel_ids = []
        if cfg.get("use_selection", True) and uidoc is not None:
            sel_ids = list(uidoc.Selection.GetElementIds())
        for i in sel_ids:
            el = doc.GetElement(i)
            if isinstance(el, DB.SpatialElement) and el.Category and el.Category.Id == DB.ElementId(DB.BuiltInCategory.OST_Rooms):
                rooms.append(el)
        if not rooms and view.GenLevel is not None:
            # all placed rooms on the view's level (rooms may be hidden in the view itself)
            lid = view.GenLevel.Id
            for r in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms):
                try:
                    if r.LevelId == lid and r.Area > 0:
                        rooms.append(r)
                except Exception:
                    pass
    if not rooms:
        warn.append("Rooms: no room selected and no enclosed (placed, area > 0) room on this level.")
        return
    r_, u_ = unit(view.RightDirection), unit(view.UpDirection)
    cr, cu = crop_range(view, r_), crop_range(view, u_)
    for room in rooms:
        if room is None or room.Location is None:
            continue
        c = xy(room.Location.Point)
        if cr is not None and cu is not None and not ids:
            # crop region on: only rooms whose point lies inside it
            if not (cr[0] <= dot(c, r_) <= cr[1] and cu[0] <= dot(c, u_) <= cu[1]):
                continue
        name = room.get_Parameter(DB.BuiltInParameter.ROOM_NAME).AsString() or ""
        num = room.Number or ""
        for a, lab in ((r_, "width"), (u_, "depth")):
            n = perp(a)
            p, q = c - a.Multiply(1e3), c + a.Multiply(1e3)
            neg, pos = None, None
            for w in walls:
                if not parallel(w.dir, n):
                    continue
                if not seg_hits(p, q, w.p0, w.p1):
                    continue
                d = dot(w.mid - c, a)
                if d < 0 and (neg is None or d > neg[0]):
                    neg = (d, w)
                if d > 0 and (pos is None or d < pos[0]):
                    pos = (d, w)
            tag = "room %s %s %s" % (num, name, lab)
            if neg is None or pos is None:
                b.skipped.append("%s: no bounding wall on one side" % tag)
                continue
            items = [neg[1].face_toward(kind, c), pos[1].face_toward(kind, c)]
            items = [it for it in items if it is not None]
            b.chain(items, a, c, tag)
