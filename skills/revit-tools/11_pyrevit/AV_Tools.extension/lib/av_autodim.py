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
  "interior"  per room ONE continuous chain per direction, 600 mm from the parallel wall:
              bounding core faces + walls crossed + door / window faces of the walls along
              the line; skipped when a chain already covers the room; short texts pulled
              aside (rules from the architect's CAN-04 corrections, ARV_DanTrangCanHo v2)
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
    "room_off_mm": 600.0,       # interior: line to the parallel wall (model mm, KTS CAN-04)
    "room_min_visible": 0.9,    # interior: share of the room's box inside the crop
    "stagger": True,            # interior: pull overlapping short number texts aside
    "stagger_outer": False,     # outer row 1 too, toward the plan (Auto annotate turns it on;
                                # off here so the AutoDim button keeps its tested behaviour)
    "steps": False,             # stepped rows on L-shaped crops (Auto annotate turns it on)
    "spaces": False,            # interior: spaces without a Room too (rolled-back room search; option)
    "outer_within_grids": False,  # outer rows: nothing past the outermost grids (Auto annotate: ceiling plans)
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
        return t.replace(u" chain ", u" chuỗi ").replace(u" chain", u" chuỗi")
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
    (u"^Interior: no placed room on this level\\.$", u"Dim trong lòng: tầng này không có phòng nào đã đặt."),
    (u"^Interior: (\\d+) short number text\\(s\\) pulled beside their chain\\.$",
     u"Dim trong lòng: đã kéo {0} chữ số đoạn ngắn ra cạnh chuỗi."),
    (u"^Outer rows: (\\d+) short number text\\(s\\) pulled toward the plan\\.$",
     u"Dim ngoài: đã kéo {0} chữ số đoạn ngắn vào phía mặt bằng."),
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
    # a family instance face is stored with or without a closing ':SURFACE' (P5 ACD.04.05: door
    # DS1 '...:INSTANCE:3260268:1387' stored bare, so a re-run made the top outer row twice)
    if s.endswith(u":SURFACE"):
        s = s[:-len(u":SURFACE")]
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

    def collector(self, view, floor=False):
        """Elements of this source near the view: the host's view collector, or the linked model
        pre-filtered by Revit to the view's crop box and cut height (P5 2026-11-04: walking every
        wall / door of the basement link and testing each one in Python took most of the run).
        floor=True: the whole floor height instead of the cut height (ceilings, lights and devices
        hang far above the cut plane; P5 LÕI THANG 2 TẦNG 1 - TRẦN 2026-11-05: lights at 4550 mm,
        cut plane 2200 mm, none found)."""
        if self.link is None:
            return host_in_view(self.doc, view)
        col = DB.FilteredElementCollector(self.doc)
        f = _near_filter(self, view, floor)
        return col.WherePasses(f) if f is not None else col


_VIEW_IDS = {}                # "_on" + view id -> (visible ids, visible set, owned set) at the run's start


def snapshot_on():
    """Start a run: views get their visible-element snapshot on first use (see host_in_view)."""
    _VIEW_IDS.clear()
    _VIEW_IDS["_on"] = True


def snapshot_off():
    _VIEW_IDS.clear()


def _snap(doc, view):
    """(visible ids, visible id set, owned id set) of the view, read once per run before anything
    is added to it. None outside a run (callers then read the view as before)."""
    if not _VIEW_IDS.get("_on"):
        return None
    key = view.Id.ToString()
    s = _VIEW_IDS.get(key)
    if s is None:
        ids = DB.FilteredElementCollector(doc, view.Id).WhereElementIsNotElementType().ToElementIds()
        vis = set(iv(i) for i in ids)
        own = set(iv(i) for i in DB.FilteredElementCollector(doc).OwnedByView(view.Id).ToElementIds())
        s = (ids, vis, own)
        _VIEW_IDS[key] = s
    return s


def host_in_view(doc, view):
    """Host elements visible in the view, as a collector. Inside a run the visible set is read ONCE
    per view, before anything is added: on a view Revit has never drawn (views made in the same
    dàn trang run) every later view collector recomputed the view's visibility, 3.5-7 s each
    (speed 2026-11-06). Adding dimensions / tags doesn't change which model elements are visible.
    Annotations made during the run are read with owned_by_view()."""
    s = _snap(doc, view)
    if s is None:
        return DB.FilteredElementCollector(doc, view.Id)
    if s[0].Count == 0:
        # an empty id list can't make a collector: a contradiction that yields nothing
        return DB.FilteredElementCollector(doc).WhereElementIsElementType().WhereElementIsNotElementType()
    return DB.FilteredElementCollector(doc, s[0])


def owned_by_view(doc, view, cls=None):
    """The view's own elements (dimensions, tags, text, detail lines) as a list, with the same
    result as a view collector: one that was there before the run counts only if it was visible
    then (P5 A-04.01 TRẦN holds a ceiling tag Revit can't show; the view collector never saw it);
    one made during the run counts. Inside a run this skips Revit's visibility pass."""
    s = _snap(doc, view)
    if s is None:
        col = DB.FilteredElementCollector(doc, view.Id)
        return list(col.OfClass(cls) if cls is not None else col.WhereElementIsNotElementType())
    col = DB.FilteredElementCollector(doc).OwnedByView(view.Id)
    col = col.OfClass(cls) if cls is not None else col.WhereElementIsNotElementType()
    vis, own = s[1], s[2]
    out = []
    for e in col:
        k = iv(e.Id)
        if k in own and k not in vis:
            continue                          # there before the run, but not shown
        out.append(e)
    return out


LINK_NEAR_BELOW_MM = 12000.0   # a link counts when it has a level from this far below the cut plane ...
LINK_NEAR_ABOVE_MM = 1500.0    # ... up to this far above it (walls start at a level and rise)


_LEVELS = {}


def _link_near(li, z):
    """True when the linked model has a level near the cut plane height z (host feet).
    P5 HẦM 3 (2026-11-04): 15 stacked copies of the L4-L18 link were scanned for walls and
    doors on every view, 27 s for one 1:75 view; none of them has a level near a basement."""
    try:
        ld = li.GetLinkDocument()
        oz = li.GetTotalTransform().Origin.Z
        lo, hi = z - LINK_NEAR_BELOW_MM / FT, z + LINK_NEAR_ABOVE_MM / FT
        lk = ld.PathName or ld.Title
        els = _LEVELS.get(lk)
        if els is None:
            els = [lv.Elevation for lv in DB.FilteredElementCollector(ld).OfClass(DB.Level)]
            _LEVELS[lk] = els
        for e0 in els:
            if lo <= e0 + oz <= hi:
                return True
        return not els                # no levels at all: keep (can't tell)
    except Exception:
        return True


_NEAR = {}


def _near_filter(src, view, floor=False):
    """BoundingBoxIntersectsFilter in the link's own coordinates: the crop box (+ 1 m) at the cut
    plane (+/- 0.5 m), or with floor=True over the view's floor height (FLOOR_BELOW_MM under the
    level up to FLOOR_ABOVE_MM over it). Cached per link instance, view and mode. None = no crop."""
    key = (src.link.Id.ToString(), view.Id.ToString(), bool(floor))
    if key in _NEAR:
        return _NEAR[key]
    f = None
    try:
        z = cut_z(view)
        zs = (z - 500.0 / FT, z + 500.0 / FT)
        if floor and view.GenLevel is not None:
            lz = view.GenLevel.Elevation
            zs = (lz - FLOOR_BELOW_MM / FT, lz + FLOOR_ABOVE_MM / FT)
        crop = crop_xy(view)
        inv = src.tr.Inverse
        m = 1000.0 / FT
        if crop:
            xs, ys = (crop[0] - m, crop[2] + m), (crop[1] - m, crop[3] + m)
        else:
            xs, ys = (-1e6, 1e6), (-1e6, 1e6)
        pts = []
        for x in xs:
            for y in ys:
                for zz in zs:
                    pts.append(inv.OfPoint(DB.XYZ(x, y, zz)))
        lo = DB.XYZ(min([q.X for q in pts]), min([q.Y for q in pts]), min([q.Z for q in pts]))
        hi = DB.XYZ(max([q.X for q in pts]), max([q.Y for q in pts]), max([q.Z for q in pts]))
        f = DB.BoundingBoxIntersectsFilter(DB.Outline(lo, hi))
    except Exception:
        f = None
    _NEAR[key] = f
    return f


def sources(doc, view, include_links):
    out = [Src(doc)]
    if not include_links:
        return out
    z = cut_z(view)
    for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        try:
            if li.GetLinkDocument() is None or li.IsHidden(view):
                continue
            if not _link_near(li, z):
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


class CropBox(tuple):
    """(x0, y0, x1, y1) model XY box of the crop; .poly = the crop outline (XYZ list) when the
    crop has an edited shape (P5 ACD.04.00, 2026-11-04: L-shaped callout border), else None."""
    poly = None


def crop_xy(view):
    """(min, max) XY box of the active crop region in model coordinates (a CropBox, with .poly
    for a shaped crop), or None."""
    try:
        if not view.CropBoxActive:
            return None
        bb = view.CropBox
        pts = [bb.Transform.OfPoint(DB.XYZ(x, y, 0)) for x in (bb.Min.X, bb.Max.X) for y in (bb.Min.Y, bb.Max.Y)]
        box = CropBox((min(p.X for p in pts), min(p.Y for p in pts), max(p.X for p in pts), max(p.Y for p in pts)))
        try:
            mgr = view.GetCropRegionShapeManager()
            if mgr.ShapeSet:
                loops = list(mgr.GetCropShape())
                if loops:
                    poly = []
                    for c in loops[0]:
                        for q in list(c.Tessellate())[:-1]:
                            poly.append(xy(q))
                    if len(poly) >= 3:
                        box.poly = poly
        except Exception:
            pass
        return box
    except Exception:
        return None


def _box_meets_poly(x0, y0, x1, y1, poly):
    """An XY box overlaps a polygon: a corner of one inside the other, or edges crossing."""
    corners = [DB.XYZ(x0, y0, 0), DB.XYZ(x1, y0, 0), DB.XYZ(x1, y1, 0), DB.XYZ(x0, y1, 0)]
    for c in corners:
        if _pip(c, poly):
            return True
    for p in poly:
        if x0 <= p.X <= x1 and y0 <= p.Y <= y1:
            return True
    for i in range(len(poly)):
        a, b = poly[i], poly[(i + 1) % len(poly)]
        for k in range(4):
            if seg_hits(a, b, corners[k], corners[(k + 1) % 4]):
                return True
    return False


def link_elem_in_view(src, el, z, crop):
    """A linked element counts as 'in the view' when it crosses the cut plane and the crop
    (a shaped crop by its outline, not its box: the view hides what lies outside it)."""
    bb = el.get_BoundingBox(None)
    if bb is None:
        return False
    pts = [src.tr.OfPoint(DB.XYZ(x, y, zz)) for x in (bb.Min.X, bb.Max.X)
           for y in (bb.Min.Y, bb.Max.Y) for zz in (bb.Min.Z, bb.Max.Z)]
    if not (min(p.Z for p in pts) - 0.01 <= z <= max(p.Z for p in pts) + 0.01):
        return False
    if crop:
        x0, x1 = min(p.X for p in pts), max(p.X for p in pts)
        y0, y1 = min(p.Y for p in pts), max(p.Y for p in pts)
        if x1 < crop[0] or x0 > crop[2]:
            return False
        if y1 < crop[1] or y0 > crop[3]:
            return False
        poly = getattr(crop, "poly", None)
        if poly and not _box_meets_poly(x0, y0, x1, y1, poly):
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
            # the run's snapshot, not a fresh view collector (a visibility pass each, speed 2026-11-07)
            grids = host_in_view(doc, view).OfClass(DB.Grid)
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
            walls = host_in_view(doc, view).OfClass(DB.Wall)      # run snapshot (speed 2026-11-07)
        else:
            walls = src.collector(view).OfClass(DB.Wall)
        for w in walls:
            try:
                # in-view test first, so the "ignored" count is about walls in this view only
                if src.link is not None and not link_elem_in_view(src, w, z, crop):
                    continue
                loc = w.Location
                if not isinstance(loc, DB.LocationCurve) or not isinstance(loc.Curve, DB.Line):
                    skipped += 1
                    continue
                if w.WallType.Kind != DB.WallKind.Basic:
                    skipped += 1
                    continue
                if is_finish_wall(w):
                    if finish_count is not None:
                        # the WallInfo itself (len() still counts them): light chains end on the
                        # lining face in ceiling plans (user, P5 ACD.04.11: lift lining WA_F1_10)
                        try:
                            fwi = WallInfo(doc, src, w)
                        except Exception:
                            fwi = None
                        finish_count.append(fwi if fwi is not None and fwi.ok else 1)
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
    # one measurement per door and run: the outer rows, room chains and door chains used to
    # measure the same doors again (170 throw-away dimensions, 14.5 s on P5 HẦM 1)
    ckey = (src.name, fi.Id.ToString(), anchor is None)
    if ckey in _OPEN_CACHE:
        return list(_OPEN_CACHE[ckey])
    res, own = _opening_items(b, view, src, fi, wall_width, anchor)
    _OPEN_CACHE[ckey] = list(res)
    if own:                                  # measured against its own frame: the anchor didn't matter
        _OPEN_CACHE[(src.name, fi.Id.ToString(), anchor is not None)] = list(res)
    return res


def premeasure_openings(b, doc, view, srcs, walls):
    """Measure every door / window in the view's walls up front in ONE rolled-back batch
    (speed 2026-11-06: one rollback per door was ~0.25 s, more on views made in the same run)."""
    by_key = dict((wall_key(w), w) for w in walls)
    st = b.begin_batch()
    try:
        for key, lst in collect_openings(doc, view, srcs, by_key).items():
            w = by_key.get(key)
            if w is None:
                continue
            for src, fi in lst:
                try:
                    opening_items(b, view, src, fi, w.wall.Width, None)
                except Exception:
                    continue
    finally:
        b.end_batch(st)


_OPEN_CACHE = {}


def _opening_items(b, view, src, fi, wall_width, anchor):
    """(items, own): own = measured against the door's own frame (the anchor passed in didn't count)."""
    try:
        h = src.vec(fi.HandOrientation)
    except Exception:
        return [], False
    fr = frame_items(b.doc, view, src, fi, wall_width)
    own = bool(fr)
    anc = fr[0] if fr else anchor
    planes = []
    batch = b.begin_batch() if (anc is not None and h is not None) else None
    try:
        _measure_planes(b, src, fi, anc, h, planes)
    finally:
        b.end_batch(batch)
    lr = [it for t, it in planes if t in ("Left", "Right")]
    base = fr if len(fr) == 2 else (lr if len(lr) == 2 else None)
    if base is None:
        return fr, own
    c = (base[0].pt + base[1].pt).Multiply(0.5)
    lim = max(abs(dot(it.pt - c, h)) for it in base) + 50.0 / FT
    cand = list(fr) + [it for t, it in planes if abs(dot(it.pt - c, h)) <= lim]
    cand.sort(key=lambda it: dot(it.pt - c, h))
    if abs(dot(cand[-1].pt - cand[0].pt, h)) < 0.3:
        return fr, own
    return [cand[0], cand[-1]], own


def _measure_planes(b, src, fi, anc, h, planes):
    """Left / Right / strong / named weak planes of a door, measured against `anc` along h."""
    if anc is not None and h is not None:
        for t in ("Left", "Right", "StrongReference", "WeakReference"):
            try:
                refs = fi.GetReferences(getattr(DB.FamilyInstanceReferenceType, t))
            except Exception:
                continue
            for r in refs:
                if t == "WeakReference":
                    # only named weak planes count (P5: "4" / "5"); the unnamed ones were most of
                    # the measuring time
                    try:
                        if not (fi.GetReferenceName(r) or u"").strip():
                            continue
                    except Exception:
                        continue
                rr = src.ref(r)
                pt = b.measure(anc, rr, h)
                if pt is not None:
                    it = Item(rr, pt, "opening %s %s" % (t, fi.Id.ToString()), 1, h)
                    it.risky = True
                    planes.append((t, it))


# ---------------------------------------------------------------------------
# Columns (structural + architectural): block the view and get their faces
# ---------------------------------------------------------------------------
COL_WALL_MIN_MM = 1500.0      # a column this long ...
COL_WALL_RATIO = 4.0          # ... and this many times longer than thick is a shear wall (vách)


class ColInfo(object):
    def __init__(self, src, el, poly):
        self.src, self.el, self.poly = src, el, poly
        self.dir = None                       # not a wall: no direction
        # shear wall modelled as a column (P5 '350x7850' along the ST01 stair): its long direction
        self.long_dir = None
        try:
            e1, e2 = poly[1] - poly[0], poly[3] - poly[0]
            lng, sht = (e1, e2) if e1.GetLength() >= e2.GetLength() else (e2, e1)
            if lng.GetLength() >= COL_WALL_MIN_MM / FT and lng.GetLength() >= COL_WALL_RATIO * sht.GetLength():
                self.long_dir = unit(lng)
        except Exception:
            pass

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
            col = src.collector(view)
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


_OPEN_LIST = {}


def collect_openings(doc, view, srcs, walls_by_key):
    """{wall key: [(src, FamilyInstance), ...]} for doors/windows hosted by the given walls.
    The door / window list is read once per view and run (it was read 7 times, 2.9 s)."""
    lkey = (view.Id.ToString(), tuple(s.name for s in srcs))
    allops = _OPEN_LIST.get(lkey)
    if allops is None:
        allops = []
        for src in srcs:
            for bic in (DB.BuiltInCategory.OST_Doors, DB.BuiltInCategory.OST_Windows):
                col = src.collector(view)
                for fi in list(col.OfCategory(bic).WhereElementIsNotElementType()):
                    try:
                        host = fi.Host
                    except Exception:
                        host = None
                    if host is None:
                        continue
                    allops.append(((src.name, host.Id.ToString()), src, fi))
        _OPEN_LIST[lkey] = allops
    out = {}
    for key, src, fi in allops:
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
            for d in owned_by_view(doc, view, DB.Dimension):
                try:
                    keys = frozenset(ref_key(sr(doc, d.References.get_Item(i))) for i in range(d.References.Size))
                    self.existing.append((keys, xy(d.Curve.Origin)))
                except Exception:
                    pass

    def is_existing(self, keys, line_pt, axis):
        """Same references already dimensioned on the same side of the model centre
        (the crop centre when the crop is on: a wall running far out of a callout pulled the
        wall centre outside it, so the left and right totals counted as one side; user, G19
        P. QUẠT THẢI 01 HẦM 1, 2026-11-13: both 5790 kept)."""
        n = perp(axis)
        c = getattr(self, "side_center", None) or self.center
        for k, p in self.existing:
            if k != keys:
                continue
            if c is None:
                return True
            if (dot(p - c, n) >= 0) == (dot(line_pt - c, n) >= 0):
                return True
        return False

    def P(self, p):
        return DB.XYZ(p.X, p.Y, self.z)

    def begin_batch(self):
        """Several measure() calls in ONE rolled-back (sub)transaction: one rollback per door
        instead of one per reference plane (speed 2026-11-06: the rollbacks were half the run)."""
        if getattr(self, "_batch", False):
            return None
        st = DB.SubTransaction(self.doc) if self.doc.IsModifiable else DB.Transaction(self.doc, "AutoDim measure")
        st.Start()
        self._batch = True
        return st

    def end_batch(self, st):
        if st is None:
            return
        self._batch = False
        st.RollBack()

    def measure(self, anchor, ref, axis):
        """Position point of `ref` along `axis`, measured with a throw-away dimension
        against `anchor` (an Item with a known point). None if Revit refuses."""
        if getattr(self, "_batch", False):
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
    own = not _VIEW_IDS.get("_on")          # Auto annotate's run_views may own the snapshot
    if own:
        snapshot_on()
    try:
        return _run(doc, uidoc, inputs)
    finally:
        if own:
            snapshot_off()


def _run(doc, uidoc, inputs=None):
    import time as _time
    run_t0 = _time.time()
    _NEAR.clear()                     # the crop may have changed since the last run
    _OPEN_CACHE.clear()
    _OPEN_LIST.clear()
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
        b.side_center = _crop_center(view)
        b.min_seg = max(DUP_TOL, float(cfg.get("min_seg_mm") or 0) / FT)
        clock = [run_t0]
        timing = report.setdefault("timing", {})

        def lap(name):
            now = _time.time()
            timing[name] = round(now - clock[0], 1)
            clock[0] = now
        lap("collect")
        if set(modes) & set(["exterior", "interior", "free_doors"]):
            premeasure_openings(b, doc, view, srcs, walls)    # one rollback for all doors
            lap("measure doors")
        col_cache = []                       # columns are read once per view (speed 2026-11-06)

        def columns():
            if not col_cache:
                col_cache.append(collect_columns(doc, view, srcs, crop, z))
            return col_cache[0]
        if "grids" in modes or "exterior" in modes:
            cols = columns() if "exterior" in modes else []
            _do_sides(b, view, cfg, modes, grids, walls, cols, srcs, off1, gap, warn)
            lap("outer rows")
        if "line" in modes or "selected" in modes:
            _do_line(b, doc, uidoc, view, cfg, modes, grids, walls, srcs, warn)
        if "rooms" in modes:
            _do_rooms(b, doc, uidoc, view, cfg, walls, warn, srcs)
        if "interior" in modes:
            _do_interior(b, doc, uidoc, view, cfg, walls, srcs, warn, lap)
        if "wall_openings" in modes or "free_doors" in modes:
            cols2 = columns()
            _do_openings(b, doc, view, cfg, modes, walls, cols2, grids, srcs, warn)
            lap("openings + doors")
        if "ceiling_edges" in modes or "lights" in modes:
            _do_ceiling(b, doc, view, cfg, modes, walls, srcs, warn, grids,
                        [f for f in fin if isinstance(f, WallInfo)])
            lap("ceiling edges + lights")
        if cfg.get("stagger") and cfg.get("stagger_outer") and b.center is not None:
            # outer row 1: crowded short numbers pulled toward the plan (ARV / KTS 2026-10-29)
            n_out = 0
            for c in b.created:
                if u" row 1" not in c["tag"]:
                    continue
                try:
                    d = doc.GetElement(eid(int(c["id"])))
                    a = unit(d.Curve.Direction)
                    n_out += stagger_texts(doc, view, d, a, dot(d.Curve.Origin, perp(a)), b.center)
                except Exception:
                    continue
            if n_out:
                warn.append("Outer rows: %d short number text(s) pulled toward the plan." % n_out)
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


def _crop_center(view):
    """Middle of the crop region (XY), None when the crop is off."""
    r_, u_ = unit(view.RightDirection), unit(view.UpDirection)
    cr, cu = crop_range(view, r_), crop_range(view, u_)
    if cr is None or cu is None:
        return None
    return r_.Multiply((cr[0] + cr[1]) / 2.0) + u_.Multiply((cu[0] + cu[1]) / 2.0)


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


def _touches(w, f):
    """Wall w, square to facade wall f, reaches f's body: lands on it from either side, meets
    its end or runs through it."""
    if not parallel(w.dir, perp(f.dir)):
        return False
    tol = 0.05
    t = dot(w.mid, f.dir)
    lo = min(dot(f.p0, f.dir), dot(f.p1, f.dir)) - f.width / 2.0 - tol
    hi = max(dot(f.p0, f.dir), dot(f.p1, f.dir)) + f.width / 2.0 + tol
    if not lo <= t <= hi:
        return False
    q = dot(f.mid, f.orient)
    w0, w1 = sorted([dot(w.p0, f.orient), dot(w.p1, f.orient)])
    reach = f.width / 2.0 + w.width / 2.0 + tol
    return w0 <= q + reach and w1 >= q - reach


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


def _facade_items(b, view, cfg, srcs, walls, fac, cols, kind, prof, a, warn, keep_cols=False):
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
            if w is f or parallel(w.dir, f.dir):
                continue
            if id(w) in seen and _lands_on(w, f):
                add(w)                                       # T-wall that is itself seen
            elif _touches(w, f) and first_at(prof, dot(w.mid, a)) in (f, w):
                # inner wall running up to (or through) the outer wall where that outer wall, or
                # the wall itself, is what this side sees (user, G19 P. QUẠT THẢI 01 HẦM 1,
                # 2026-11-13: the 200 brick walls behind the outer wall go in row 1; a wall
                # hidden behind a column or another wall does not)
                add(w)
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
    if wp and not keep_cols:              # (a shear-wall column row keeps its own faces)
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


def _step_edges(view, crop):
    """Inner edges of a shaped (L / stepped) crop: [(s, a, side name, (t0, t1), position along s)].
    An edge counts when it is square to a view side, lies inside the crop's box on that side and
    has the outside of the crop beyond it (user, P5 ACD.04.00: stepped outer rows on L borders)."""
    poly = getattr(crop, "poly", None) if crop else None
    if not poly:
        return []
    out = []
    for side in ("B", "T", "L", "R"):
        s, a = side_vectors(view, side)
        cb = crop_range(view, s)
        if cb is None:
            continue
        for i in range(len(poly)):
            p, q = poly[i], poly[(i + 1) % len(poly)]
            d = unit(q - p)
            if d is None or not parallel(d, a):
                continue
            pos = dot(p, s)
            if pos >= cb[1] - STEP_MIN_MM / FT:
                continue                              # on the box edge: a normal side row
            if (q - p).GetLength() < STEP_MIN_MM / FT:
                continue
            mid = (p + q).Multiply(0.5)
            if _pip(mid + s.Multiply(50.0 / FT), poly) or not _pip(mid - s.Multiply(50.0 / FT), poly):
                continue                              # the crop's outside must be beyond the edge
            t0, t1 = sorted([dot(p, a), dot(q, a)])
            out.append((s, a, "Step " + SIDES.get(side, side), (t0, t1), pos))
    return out


STEP_MIN_MM = 600.0           # crop steps / edges shorter than this get no row of their own


def _all_shown(b, a, items):
    """Every reference position of `items` already sits in ONE chain along `a` (step rows that
    would repeat a main row are skipped)."""
    pos = [dot(it.pt, a) for it in b.merge(items, a)]
    if len(pos) < 2:
        return True
    tol = ROOM_COVER_TOL_MM / FT
    for ma, _ms, marks in _dim_marks(b.doc, b.view):
        if not parallel(ma, a):
            continue
        sgn = 1.0 if dot(ma, a) > 0 else -1.0
        mm = [m * sgn for m in marks]
        ok = True
        for p in pos:
            hit = False
            for m in mm:
                if abs(m - p) <= tol:
                    hit = True
                    break
            if not hit:
                ok = False
                break
        if ok:
            return True
    return False


def _do_sides(b, view, cfg, modes, grids, walls, cols, srcs, off1, gap, warn):
    kind = cfg["wall_ref"]
    obst = obstacles(walls, cols)
    jobs = []
    for side in cfg["sides"]:
        s, a = side_vectors(view, side)
        nm = SIDES.get(side, side)
        rng, border = _ranges(view, walls, grids, s, a)
        cb = crop_range(view, s)
        jobs.append((s, a, nm, rng, border, cb[1] if cb is not None else None, True))
    if cfg.get("steps") and "exterior" in modes:
        for s, a, nm, rng, pos in _step_edges(view, crop_xy(view)):
            jobs.append((s, a, nm, rng, pos, pos, False))
    for s, a, nm, rng, border, ext_floor, sum_row in jobs:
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
        if ext_floor is not None:
            ext = max(ext, ext_floor)    # strings go outside the crop region (user's corrections)

        def line_at(k):
            return s.Multiply(ext + off1 + k * gap)

        if "exterior" in modes:
            vach = []
            if not fac and cfg.get("col_walls"):
                # no wall on this side, but a shear-wall column along it (P5 ST01 stair plans):
                # its faces, the walls running into it and the grids make the row
                for c in fcols:
                    if c.long_dir is not None and parallel(c.long_dir, a):
                        vach.append(c)
            if vach:
                items = _facade_items(b, view, cfg, srcs, walls, [], vach, kind, prof, a, warn, True)
            elif not fac:
                warn.append("%s: no straight wall parallel to this side is seen from the view edge "
                            "(angled or curved facades are not dimensioned yet)." % nm)
                items = []
            else:
                items = _facade_items(b, view, cfg, srcs, walls, fac, fcols, kind, prof, a, warn)
            if "grids" in modes:
                items.extend(g.item() for g in side_grids)
            items = [it for it in items if _in_range(it, a, rng)]
            items = [it for it in _square_subs(items, a, walls, view, lambda w, s=s: dot(w.mid, s))
                     if _in_range(it, a, rng)]
            items = _drop_nested_openings(items, a)
            if cfg.get("outer_within_grids") and "grids" in modes and len(side_grids) >= 2:
                gp = [dot(g.p0, a) for g in side_grids]
                glo, ghi = min(gp) - DUP_TOL, max(gp) + DUP_TOL
                items = [it for it in items if it.pt is None or glo <= dot(it.pt, a) <= ghi]
            # (step rows are made even when the main row shows the same points: the user kept
            # both on P5 ACD.04.00; _all_shown is kept for a later choice)
            if items:
                # a step row of one piece (a wall end, HẦM 1 run: '195') says nothing: 3 points minimum
                d = b.chain(items, a, line_at(0), "%s row 1 walls + openings%s" % (nm, " + grids" if "grids" in modes else ""),
                            2 if sum_row else 3)
                used = list(b.last_used)
                if d is not None and len(used) > 2 and sum_row:
                    b.chain([used[0], used[-1]], a, line_at(1), "%s row 2 sum" % nm)
        elif "grids" in modes:
            if len(side_grids) < 2:
                warn.append("%s: fewer than 2 grids across this side." % nm)
                continue
            b.chain([g.item() for g in side_grids], a, line_at(0), "%s row 1 grids" % nm)
            used = list(b.last_used)
            if cfg["grid_overall"] and len(used) > 2:
                b.chain([used[0], used[-1]], a, line_at(1), "%s row 2 grids sum" % nm)


def _square_subs(items, a, walls, view, pick=None):
    """Faces of a wall that is a fraction of a degree off square can't go in a string along `a`
    (Revit refuses them). Add, in their place, the square end face of a wall running along `a`
    whose end stands on that wall (user, G19 P.QUẠT THẢI 02 HẦM 1, 2026-11-13: the left / right
    rows start at the end of the brick wall on the off-square concrete wall: 6040 | 200, 6016 | 350).
    Only ONE such wall per off-square wall: the one with the highest pick(wall) (outer rows: the
    wall nearest that side; the ends of two walls sit 25 mm apart along an off-square wall).
    The off-square items stay in the list; Builder.chain drops and reports them."""
    off_labels = set()
    for it in items:
        if it.n is not None and abs(it.n.X * a.Y - it.n.Y * a.X) > EXACT_TOL and it.label.startswith("wall"):
            off_labels.add(it.label.rsplit(" ", 1)[0].replace(" core", ""))
    if not off_labels:
        return items
    out = list(items)
    for ow in walls:
        if ow.label() not in off_labels:
            continue
        best = None
        for w in walls:
            if w is ow or not parallel(w.dir, a) or not _lands_on(w, ow):
                continue
            for e in w.end_items(view):
                if e.n is None or abs(e.n.X * a.Y - e.n.Y * a.X) > EXACT_TOL:
                    continue
                if abs(dot(e.pt - ow.mid, ow.orient)) <= ow.width / 2.0 + 0.1:
                    sc = pick(w) if pick is not None else 0.0
                    if best is None or sc > best[0]:
                        best = (sc, e)            # the end standing on the off-square wall
        if best is not None:
            out.append(best[1])
    return out


def _drop_nested_openings(items, a):
    """An opening whose faces both lie inside another opening's width is left out: the door is
    dimensioned as one opening (user, P5 ACD.04.08 TRẦN: an 800 x 300 window over door DF01 1450
    split it into 325 | 800 | 325)."""
    spans = {}
    for it in items:
        if it.pt is None or not it.label.startswith(("opening", "frame")):
            continue
        key = it.label.split()[-1]
        t = dot(it.pt, a)
        lo, hi = spans.get(key, (t, t))
        spans[key] = (min(lo, t), max(hi, t))
    drop = set()
    for k, (lo, hi) in spans.items():
        for k2, (lo2, hi2) in spans.items():
            if k2 != k and (hi2 - lo2) > (hi - lo) and lo2 - DUP_TOL <= lo and hi <= hi2 + DUP_TOL:
                drop.add(k)
    if not drop:
        return items
    return [it for it in items if not (it.label.startswith(("opening", "frame")) and it.label.split()[-1] in drop)]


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


LINK_LEVEL_TOL_MM = 300.0       # a linked level counts as the view's level within this height


def _linked_rooms(view, srcs):
    """[(point in host coordinates, name, number)] of placed rooms of the linked sources on the
    view's level (by height; P4: the open model is only the site, every room is in a link)."""
    out = []
    if view.GenLevel is None:
        return out
    lz = view.GenLevel.ProjectElevation
    for src in srcs or []:
        if src.link is None:
            continue
        try:
            tr = src.link.GetTotalTransform()
        except Exception:
            continue
        ids = set()
        for lv in DB.FilteredElementCollector(src.doc).OfClass(DB.Level):
            try:
                if abs(lv.ProjectElevation + tr.Origin.Z - lz) * 304.8 <= LINK_LEVEL_TOL_MM:
                    ids.add(lv.Id.ToString())
            except Exception:
                continue
        if not ids:
            continue
        for r in DB.FilteredElementCollector(src.doc).OfCategory(DB.BuiltInCategory.OST_Rooms):
            try:
                if r.LevelId.ToString() not in ids or r.Area <= 0 or r.Location is None:
                    continue
                nm = r.get_Parameter(DB.BuiltInParameter.ROOM_NAME).AsString() or ""
                out.append((tr.OfPoint(r.Location.Point), nm, r.Number or ""))
            except Exception:
                continue
    return out


def _do_rooms(b, doc, uidoc, view, cfg, walls, warn, srcs=None):
    kind = cfg["wall_ref"]
    ids = cfg.get("room_ids")
    rooms = []
    linked = []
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
            # + the linked models' rooms (P4: the open model has rooms elsewhere, the floor's
            # rooms are in the floor link); one inside a room of the open model is left out
            for lp in _linked_rooms(view, srcs):
                p = lp[0]
                dup = False
                for r in rooms:
                    try:
                        if r.IsPointInRoom(DB.XYZ(p.X, p.Y, r.Location.Point.Z + 1.0)):
                            dup = True
                            break
                    except Exception:
                        continue
                if not dup:
                    linked.append(lp)
    places = []                           # (point, name, number) for every room to dimension
    for room in rooms:
        if room is None or room.Location is None:
            continue
        places.append((room.Location.Point, room.get_Parameter(DB.BuiltInParameter.ROOM_NAME).AsString() or "",
                       room.Number or ""))
    places.extend(linked)
    if not places:
        warn.append("Rooms: no room selected and no enclosed (placed, area > 0) room on this level.")
        return
    r_, u_ = unit(view.RightDirection), unit(view.UpDirection)
    cr, cu = crop_range(view, r_), crop_range(view, u_)
    for (rpt, name, num) in places:
        c = xy(rpt)
        if cr is not None and cu is not None and not ids:
            # crop region on: only rooms whose point lies inside it
            if not (cr[0] <= dot(c, r_) <= cr[1] and cu[0] <= dot(c, u_) <= cu[1]):
                continue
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


# ---------------------------------------------------------------------------
# Interior walls: one chain per room and direction (mode "interior", 2026-11-03)
# Rules ported from ARV_DanTrangCanHo v2 (make_room_dims, stagger_text), learnt from the
# architect's hand corrections on G19 CAN-04 (GHI-NHO, 2026-10-30):
#   - references = wall CORE faces (rough wall) + the door / window's own faces; no helper lines
#   - every room gets ONE continuous chain per direction (bounding wall to bounding wall,
#     through the doors / windows of the parallel walls near the line and any wall it crosses)
#   - the line sits ROOM_CHAIN_OFF_MM from the parallel wall, inside the room (small rooms
#     such as WCs: in the middle of the room), not on tags / text
#   - a direction already covered by a chain through the room that touches both bounding
#     faces (made by this run or by hand) is not done again
#   - number texts that overlap their neighbour are pulled to the other side of the line,
#     alternating left / right (Revit draws the leader when the dimension type allows it)
# ---------------------------------------------------------------------------
ROOM_CHAIN_OFF_MM = 600.0     # line to the parallel wall (KTS 2026-10-30)
ROOM_JAMB_NEAR_MM = 1200.0    # doors / windows whose wall lies this close to the line join the chain
ROOM_COVER_TOL_MM = 25.0      # an existing chain "touches" a bounding face within this
ROOM_MIN_CLEAR_MM = 500.0     # narrower than this between the bounding faces: wall gap, not a room
ROOM_MIN_RUN_MM = 300.0       # line must run at least this long inside the room
ROOM_FACE_TOL_MM = 200.0      # bounding wall face within this of the room edge (finish layers, plaster)
ROOM_MIN_VISIBLE = 0.9        # share of the room's box inside the crop to dimension it
ROOM_SAMPLE_MM = 50.0         # sampling step along the line
TEXT_DROP_MM = 5.0            # paper mm: pulled text sits this far on the other side of the line
TEXT_SHIFT_MM = 4.0           # paper mm: pulled text shifted along the line, alternating
TEXT_CHAR_MM = 1.35           # paper mm: width of one digit (2 mm text)
TEXT_GAP_MM = 0.6             # paper mm: two texts closer than this overlap
ANNOT_PAD_MM = 1.0            # paper mm: clearance kept from tags / text when choosing the line
ROOM_JOIN_MM = 1200.0         # side-by-side rooms whose chain lines are this close share ONE chain
SMALL_ROOM_M2 = 6.0           # "small" room (KT, P. rác, WC…): rows joined + chain outside, no doors
                              # (user, P5 HẦM 1; the 6 m² limit: Cần xác nhận lại)
ROOM_ROW_OFF_MM = 600.0       # a small-room row chain sits this far outside the rooms' edge


def _joinable(p, o, join):
    """Plan o continues plan p's chain: o starts at the wall p ends on (checked by the caller),
    small rooms always, others when their lines are close and p's line passes through o."""
    if p["small"] and o["small"]:
        return True
    return abs(o["s"] - p["s"]) <= join and o["q0"] < p["s"] < o["q1"]


def _poly_area(pts):
    s = 0.0
    for i in range(len(pts)):
        p, q = pts[i], pts[(i + 1) % len(pts)]
        s += p.X * q.Y - q.X * p.Y
    return s / 2.0


def _pip(p, poly):
    """Point in polygon (ray casting, any shape)."""
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        a, c = poly[i], poly[j]
        if (a.Y > p.Y) != (c.Y > p.Y):
            x = a.X + (p.Y - a.Y) * (c.X - a.X) / (c.Y - a.Y)
            if p.X < x:
                inside = not inside
        j = i
    return inside


ROOM_GAP_MM = 5.0             # a boundary loop with a jump bigger than this between segments is open


def _gap_corner(segs, i, j, pts_before, rest=()):
    """Corner that closes the jump from the end of segs[i] to the start of segs[j]: the walls on
    either side carried on until they meet, turning first or going on first, whichever gives the
    bigger room. None when the two pieces are parallel (joined straight)."""
    e, s = segs[i][-1], segs[j][0]
    d1 = unit(segs[i][-1] - segs[i][-2]) if len(segs[i]) > 1 else None
    d2 = unit(segs[j][1] - segs[j][0]) if len(segs[j]) > 1 else None
    if d1 is None or d2 is None or parallel(d1, d2):
        return None

    def meet(p, u, q, v):
        den = u.X * v.Y - u.Y * v.X
        if abs(den) < 1e-9:
            return None
        t = ((q.X - p.X) * v.Y - (q.Y - p.Y) * v.X) / den
        return DB.XYZ(p.X + u.X * t, p.Y + u.Y * t, 0)
    best = None
    for k in (meet(e, d2, s, d1), meet(e, d1, s, d2)):
        if k is None:
            continue
        ar = abs(_poly_area(pts_before + [k] + list(rest)))
        if best is None or ar > best[0]:
            best = (ar, k)
    return best[1] if best else None


def _room_poly(room, tr=None):
    """Outer boundary of a room (largest loop) as host XY points, arcs tessellated.
    Revit can return an OPEN loop when a bounding wall sits in a model it can't see (P5 HẦM 3
    room 1744 KT, linked: the right wall is missing, the loop jumps 2.5 m). The jump is closed
    along the walls' own directions (_gap_corner) instead of a straight cut across the room."""
    try:
        loops = room.GetBoundarySegments(DB.SpatialElementBoundaryOptions())
    except Exception:
        return None
    best = None
    gap = ROOM_GAP_MM / FT
    for loop in loops or []:
        segs = []
        for seg in loop:
            try:
                tess = list(seg.GetCurve().Tessellate())
            except Exception:
                continue
            segs.append([xy(tr.OfPoint(q) if tr is not None else q) for q in tess])
        pts = []
        for i in range(len(segs)):
            pts.extend(segs[i][:-1])
            j = (i + 1) % len(segs)
            if len(segs) > 1 and segs[i][-1].DistanceTo(segs[j][0]) > gap:
                pts.append(segs[i][-1])
                rest = []
                for sg in segs[i + 1:]:
                    rest.extend(sg[:-1])
                k = _gap_corner(segs, i, j, list(pts), rest)
                if k is not None:
                    pts.append(k)
        if len(pts) < 3:
            continue
        ar = abs(_poly_area(pts))
        if best is None or ar > best[0]:
            best = (ar, pts)
    return best[1] if best else None


def _room_polys(doc, view, srcs, cfg):
    """[(polygon, name, number)] of the rooms to dimension: room_ids, else the selected rooms,
    else every placed room on the view's level, host and visible links (a linked room whose
    point lies in a host room is left out)."""
    out = []
    ids = cfg.get("room_ids")
    host = []
    if ids:
        host = [doc.GetElement(eid(i)) for i in ids]
    else:
        uidoc_sel = cfg.get("_selection") or []
        for i in uidoc_sel:
            el = doc.GetElement(i)
            if isinstance(el, DB.SpatialElement) and el.Category and \
                    el.Category.Id == DB.ElementId(DB.BuiltInCategory.OST_Rooms):
                host.append(el)
        if not host and view.GenLevel is not None:
            lid = view.GenLevel.Id
            for r in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms):
                try:
                    if r.LevelId == lid and r.Area > 0:
                        host.append(r)
                except Exception:
                    pass
    for r in host:
        if r is None or r.Location is None:
            continue
        poly = _room_poly(r)
        if poly:
            out.append((poly, r.get_Parameter(DB.BuiltInParameter.ROOM_NAME).AsString() or "", r.Number or "", r))
    if ids or view.GenLevel is None:
        return out
    lz = view.GenLevel.ProjectElevation
    for src in srcs or []:
        if src.link is None:
            continue
        lv_ids = set()
        for lv in DB.FilteredElementCollector(src.doc).OfClass(DB.Level):
            try:
                if abs(lv.ProjectElevation + src.tr.Origin.Z - lz) * FT <= LINK_LEVEL_TOL_MM:
                    lv_ids.add(lv.Id.ToString())
            except Exception:
                continue
        if not lv_ids:
            continue
        for r in DB.FilteredElementCollector(src.doc).OfCategory(DB.BuiltInCategory.OST_Rooms):
            try:
                if r.LevelId.ToString() not in lv_ids or r.Area <= 0 or r.Location is None:
                    continue
                p = src.tr.OfPoint(r.Location.Point)
                dup = False
                for hr in host:
                    try:
                        if hr.IsPointInRoom(DB.XYZ(p.X, p.Y, hr.Location.Point.Z + 1.0)):
                            dup = True
                            break
                    except Exception:
                        continue
                if dup:
                    continue
                poly = _room_poly(r, src.tr)
                if poly:
                    nm = r.get_Parameter(DB.BuiltInParameter.ROOM_NAME).AsString() or ""
                    out.append((poly, nm, r.Number or "", None))
            except Exception:
                continue
    return out


SPACE_MIN_M2 = 1.0            # temporary-room spaces smaller than this (wall gaps) are left out


def _view_phase(doc, view):
    try:
        p = view.get_Parameter(DB.BuiltInParameter.VIEW_PHASE)
        return doc.GetElement(p.AsElementId())
    except Exception:
        return None


def _temp_spaces(doc, view, known_polys, warn, srcs=None):
    """Spaces without a Room (passages, lobbies, shafts), as polygons. Inside a transaction that is
    ALWAYS rolled back: every link type made Room Bounding, then Revit fills each empty enclosed
    loop of the view's level with a temporary room (like Place Rooms Automatically; the same search
    as Hoàn thiện phòng). A space whose middle lies in a known room is left out.
    User, P5 ACD.04.00 (2026-11-04): spaces without a room get chains too."""
    level = view.GenLevel
    if level is None or doc.IsModifiable:
        return []
    out = []
    tx = DB.Transaction(doc, "TEMP AV spaces (rolled back)")
    g = _guard()
    if g is not None:
        fo = tx.GetFailureHandlingOptions()
        fo.SetFailuresPreprocessor(g())
        tx.SetFailureHandlingOptions(fo)
    tx.Start()
    try:
        # list first: changing a parameter while a collector is being walked stops the walk
        # ("iterator cannot proceed", P5 2026-11-04)
        # only the link types of links near this level (sources() already left out the far ones):
        # making all 37 P5 links room bounding took ~37 s per view (HẦM 1, 2026-11-04)
        near_types = None
        if srcs is not None:
            near_types = set()
            for sc in srcs:
                if sc.link is not None:
                    near_types.add(sc.link.GetTypeId().ToString())
        for lt in list(DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkType)):
            if near_types is not None and lt.Id.ToString() not in near_types:
                continue
            try:
                p = lt.get_Parameter(DB.BuiltInParameter.WALL_ATTR_ROOM_BOUNDING)
                if p is not None and not p.IsReadOnly and p.AsInteger() != 1:
                    p.Set(1)
            except Exception:
                continue
        doc.Regenerate()
        before = set()
        for r in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms):
            before.add(r.Id.ToString())
        # whole level, as Hoàn thiện phòng does (placing rooms only in the view's loops through the
        # plan topology found 0 spaces on HẦM 1 and saved no time: the cost is the regenerate after
        # making the links room bounding, not the room placing)
        try:
            doc.Create.NewRooms2(level, _view_phase(doc, view))
        except Exception as e:
            warn.append("Spaces: search failed (%s)." % (u"%s" % e).split("\n")[0][:80])
            return []
        doc.Regenerate()
        k = 0
        for r in list(DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms)):
            try:
                if r.Id.ToString() in before or r.Area * 0.092903 < SPACE_MIN_M2:
                    continue
                poly = _room_poly(r)          # plain points: they stay valid after the rollback
                if not poly:
                    continue
                c = r.Location.Point
                inside = False
                for kp in known_polys:
                    if _pip(xy(c), kp):
                        inside = True
                        break
                if inside:
                    continue
                k += 1
                out.append(poly)
            except Exception:
                continue
    finally:
        if tx.HasStarted() and not tx.HasEnded():
            tx.RollBack()
    return out


def _visible_share(poly, view, r_, u_, n=12):
    """Share of the room's AREA inside the crop (n x n samples of its box that fall in the
    room); 1.0 without crop. Area, not box: a thin strip of outline past the crop (G19 stair
    hall CHUNG-13 on ACD.04.01) must not drop the whole room."""
    cr, cu = crop_range(view, r_), crop_range(view, u_)
    if cr is None or cu is None:
        return 1.0
    xs = [dot(p, r_) for p in poly]
    ys = [dot(p, u_) for p in poly]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    if x1 - x0 <= 0 or y1 - y0 <= 0:
        return 0.0
    inside = seen = 0
    for i in range(n):
        for j in range(n):
            x = x0 + (x1 - x0) * (i + 0.5) / n
            y = y0 + (y1 - y0) * (j + 0.5) / n
            p = r_.Multiply(x) + u_.Multiply(y)
            if _pip(p, poly):
                inside += 1
                if cr[0] <= x <= cr[1] and cu[0] <= y <= cu[1]:
                    seen += 1
    return float(seen) / inside if inside else 0.0


def _dim_marks(doc, view):
    """Chains already in the view: [(direction, line position across, [positions along])]."""
    out = []
    for d in owned_by_view(doc, view, DB.Dimension):
        try:
            c = d.Curve
            if not isinstance(c, DB.Line):
                continue
            a = unit(c.Direction)
            if a is None:
                continue
            n = perp(a)
            pos = []
            if d.Segments.Size:
                for sg in d.Segments:
                    m = dot(sg.Origin, a)
                    pos.extend([m - sg.Value / 2.0, m + sg.Value / 2.0])
            elif d.Value is not None:
                m = dot(d.Origin, a)
                pos.extend([m - d.Value / 2.0, m + d.Value / 2.0])
            if pos:
                out.append((a, dot(c.Origin, n), pos))
        except Exception:
            continue
    return out


def _covered(marks, a, s_lo, s_hi, cl, cr, tol):
    """A chain along `a`, inside the room band [s_lo, s_hi], touching both faces cl / cr."""
    for ma, ms, pos in marks:
        if not parallel(ma, a):
            continue
        sgn = 1.0 if dot(ma, a) > 0 else -1.0
        n = perp(a)
        s = ms * (1.0 if dot(perp(ma), n) > 0 else -1.0)
        if not (s_lo - tol <= s <= s_hi + tol):
            continue
        pp = [p * sgn for p in pos]
        hit_l = hit_r = False
        for p in pp:
            if abs(p - cl) <= tol:
                hit_l = True
            if abs(p - cr) <= tol:
                hit_r = True
        if hit_l and hit_r:
            return True
    return False


DOOR_ANCHOR_MAX_MM = 4000.0   # a door is located from the nearest wall / column / grid within this
DOOR_BORDER_MM = 1500.0       # border this close past the first wall: the door chain carries on to it
DOOR_LINE_MIN_MM = 600.0      # door location chain: at least this far from the wall face ...
DOOR_LINE_SWING_MM = 150.0    # ... and this far past the door swing
OPEN_LINE_PAPER_MM = 6.0      # wall openings chain: paper mm from the wall face (user, P5 HẦM 1: ~6 mm)


def _free_line(a, n, cands, t0, t1, half, boxes, walls):
    """First line position (along n) of `cands` that crosses no tag / text and runs in no wall."""
    for s in cands:
        bad = False
        for bx in boxes:
            if _line_hits_box(a, n, s, t0, t1, half, bx):
                bad = True
                break
        if not bad:
            for w in walls:
                if not parallel(w.dir, a):
                    continue
                wt = [dot(w.p0, a), dot(w.p1, a)]
                if max(wt) < t0 or min(wt) > t1:
                    continue
                if abs(dot(w.mid, n) - s) < w.width / 2.0 + 50.0 / FT:
                    bad = True
                    break
        if not bad:
            return s
    return cands[0] if cands else None


def _anchors(view, kind, a, line_q, half_w, t_lo, t_hi, walls, cols, grids, skip, crop_test=None,
             touch=False):
    """References on each side of a door [t_lo, t_hi] along a, on the dimension line (position
    line_q along perp(a)). Rule from the user (P5 HẦM 1, 2026-11-04):
      - door in a single wall inside the border: stop at the core face of the next wall (or the
        column face), e.g. DF01 1200 | 1450 | 100;
      - door in a wall run that reaches the callout border: carry on through the walls up to the
        border, e.g. 505 | 1000 | 400 | 300 | 635 (the border lay ~1.2 m past the first wall).
    Returns (left items, right items)."""
    n = perp(a)
    reach = DOOR_ANCHOR_MAX_MM / FT
    cands = []                                    # (t, Item, "wall" | "col" | "touch")
    for w in walls:
        if w is skip or not parallel(w.dir, n):
            continue
        qs = [dot(w.p0, n), dot(w.p1, n)]
        wk = "wall"
        if not (min(qs) - w.width / 2.0 - half_w <= line_q <= max(qs) + w.width / 2.0 + half_w):
            wk = "touch"
            # touch: a wall meeting the host wall counts even when it stops short of the line
            # (user, P5 HẦM 1 opening: 400 | 300 = the concrete wall ending at the opening's wall)
            if not touch or skip is None:
                continue
            hq = dot(skip.mid, n)
            hts = [dot(skip.p0, a), dot(skip.p1, a)]
            m = dot(w.mid, a)
            reach_h = skip.width / 2.0 + 50.0 / FT
            if not (min(qs) - reach_h <= hq <= max(qs) + reach_h and
                    min(hts) - w.width <= m <= max(hts) + w.width):
                continue
        for it in w.items(kind):
            if it.pt is not None:
                cands.append((dot(it.pt, a), it, wk))
    for c in cols:
        qs = [dot(p, n) for p in c.poly]
        if min(qs) - half_w <= line_q <= max(qs) + half_w:
            for it in c.items(view, a):
                if it.pt is not None:
                    cands.append((dot(it.pt, a), it, "col"))

    def inside(t):
        if crop_test is None:
            return True
        return crop_test(a.Multiply(t) + n.Multiply(line_q))

    def side(sign, t0):
        own = [(abs(t - t0), t, it, k) for (t, it, k) in cands
               if (t - t0) * sign > 1.0 / FT and abs(t - t0) <= reach and inside(t)]
        own.sort(key=lambda x: x[0])
        # walls that only touch the host wall are passed through (their faces kept) up to the
        # first wall / column that really crosses the line; alone they locate nothing
        pre = []
        while own and own[0][3] == "touch":
            pre.append(own.pop(0)[2])
        if not own:
            return []
        d0, t1, it1, k1 = own[0]
        if k1 != "wall":
            return pre + [it1]                    # a column: its face, then stop
        # where does the crop border lie past this first wall?
        border = None
        step = 50.0 / FT
        t = t1
        while abs(t - t1) <= DOOR_BORDER_MM / FT:
            t += sign * step
            if not inside(t):
                border = t
                break
        if border is None:
            return pre + [it1]                    # single wall inside the border: stop at its core face
        return pre + [x[2] for x in own if (x[1] - border) * sign < 0]   # carry on up to the border
    return side(-1.0, t_lo), side(1.0, t_hi)


def _opening_faces(src, op, a):
    """Jamb faces of a wall Opening element (rectangular wall opening) square to `a`. P5 probe
    2026-11-04: the wall's own cut faces have no Reference; the Opening's solid faces do (a hand
    dimension through the P5 lift openings points at the Opening elements)."""
    out = []
    o = DB.Options()
    o.ComputeReferences = True
    o.IncludeNonVisibleObjects = True
    try:
        geo = op.get_Geometry(o)
    except Exception:
        return out
    for g in geo or []:
        if not isinstance(g, DB.Solid):
            continue
        for f in g.Faces:
            if not isinstance(f, DB.PlanarFace) or f.Reference is None:
                continue
            nv = src.vec(f.FaceNormal)
            if nv is None or abs(dot(nv, a)) < 1 - 1e-6:
                continue
            try:
                out.append(Item(src.ref(f.Reference), src.pt(f.Origin), "opening " + op.Id.ToString(), 1, nv))
            except Exception:
                continue
    return out


def _do_openings(b, doc, view, cfg, modes, walls, cols, grids, srcs, warn):
    """User, P5 ACD.04.00 (2026-11-04):
    - "wall_openings": openings in concrete (core) walls, e.g. lift door openings: one chain along
      the wall from the grid through every opening (the wall's own end / jamb faces);
    - "free_doors": a door or window that no chain locates yet gets a chain along its wall from
      the nearest wall / column / grid on each side, past the door swing."""
    kind = cfg["wall_ref"]
    scale = view.Scale or 50
    half = (2.0 + ANNOT_PAD_MM) * scale / FT
    tol = ROOM_COVER_TOL_MM / FT
    boxes = _annot_boxes(doc, view)
    marks = _dim_marks(doc, view)
    inputs_touch = cfg.get("open_touch", True) is not False   # walls meeting an opening's wall count
    z = cut_z(view)
    crop = crop_xy(view)
    by_key = dict((wall_key(w), w) for w in walls)

    def in_crop(p):
        if crop is None:
            return True
        if not (crop[0] <= p.X <= crop[2] and crop[1] <= p.Y <= crop[3]):
            return False
        poly = getattr(crop, "poly", None)
        return _pip(p, poly) if poly else True

    def locate(wi, op, reach_p, reach_n, tag):
        """Door-style location chain for an opening `op` (its jamb items) in wall wi: from the
        nearest wall / column on each side (carrying on to a near border), on whichever side of
        the wall meets more of them. reach_p / reach_n = how far the door swing reaches across."""
        a = wi.dir
        n = perp(a)
        t_lo = min([dot(it.pt, a) for it in op])
        t_hi = max([dot(it.pt, a) for it in op])
        if _covered_any(marks, a, t_lo, t_hi, tol):
            return                                # already located by some chain
        q = dot(wi.mid, n)
        face = wi.width / 2.0
        dp = max(face + DOOR_LINE_MIN_MM / FT, reach_p + DOOR_LINE_SWING_MM / FT)
        dn = max(face + DOOR_LINE_MIN_MM / FT, reach_n + DOOR_LINE_SWING_MM / FT)
        order = [q + dp, q - dn] if reach_p >= reach_n else [q - dn, q + dp]
        is_opening = reach_p <= 0.0 and reach_n <= 0.0
        if is_opening:
            # no swing: toward the middle of the callout first (its border, not b.center: grids
            # and walls running past the crop pulled that 1.2 m below the P5 HẦM 1 opening)
            mid = b.center
            if crop is not None:
                mid = DB.XYZ((crop[0] + crop[2]) / 2.0, (crop[1] + crop[3]) / 2.0, 0)
            if mid is not None and dot(mid, n) < q:
                order = [q - dn, q + dp]
        # both sides of the wall are tried; the line that meets more walls / columns wins
        # (user, P5 HẦM 1: the opening's chain runs on the P. rác side, toward the lobby;
        # DF01 keeps the side with its column). Ties: past the swing first (doors), toward the
        # middle of the plan (openings, as the lift openings chain).
        best = None
        for cand in order:
            sc = _free_line(a, n, [cand], t_lo, t_hi, half, boxes, walls)
            lf_, rt_ = _anchors(view, kind, a, sc, 0.0, t_lo, t_hi, walls, cols, grids, wi, in_crop,
                                touch=inputs_touch and is_opening)
            score = (1 if lf_ else 0) + (1 if rt_ else 0) + 0.01 * (len(lf_) + len(rt_))
            if best is None or score > best[0] + 1e-9:
                best = (score, sc, lf_, rt_)
        s, left, right = best[1], best[2], best[3]
        items = list(op) + left + right
        if len(items) < 3:
            b.skipped.append("%s: nothing to locate it from" % tag)
            return
        d = b.chain(items, a, a.Multiply((t_lo + t_hi) / 2.0) + n.Multiply(s), tag)
        if d is not None:
            marks.append((a, s, [dot(it.pt, a) for it in b.last_used if it.pt is not None]))

    if "wall_openings" in modes:
        hosts = {}
        for src in srcs:
            for bic in (DB.BuiltInCategory.OST_SWallRectOpening, DB.BuiltInCategory.OST_ArcWallRectOpening):
                try:
                    col = src.collector(view)
                    els = list(col.OfCategory(bic).WhereElementIsNotElementType())
                except Exception:
                    continue
                for op in els:
                    try:
                        host = op.Host
                        if host is None:
                            continue
                        wi = by_key.get((src.name, host.Id.ToString()))
                        if wi is not None:
                            hosts.setdefault(wall_key(wi), (wi, []))[1].append((src, op))
                    except Exception:
                        continue
        for key, (wi, ops) in hosts.items():
            a = wi.dir
            n = perp(a)
            if len(ops) == 1:
                # an opening alone in its wall is located like a door (user, P5 HẦM 1: opening
                # 3299095 in a 2.1 m concrete wall, 505 | 1000 | 400 | 300 | 635 from the masonry
                # wall on the P. rác side to the border, not 700 | 1000 | 400 between the wall ends)
                op = [it for it in _opening_faces(ops[0][0], ops[0][1], a) if it.pt is not None]
                if len(op) >= 2:
                    locate(wi, op, 0.0, 0.0, "opening %s location" % ops[0][1].Id.ToString())
                    continue
            its = wi.end_items(view)                  # wall ends (cut faces of openings carry no reference)
            for src, op in ops:
                its.extend(_opening_faces(src, op, a))   # jambs = faces of the Opening element itself
            ts = [dot(w0, a) for w0 in (wi.p0, wi.p1)]
            for g in grids:
                if parallel(g.dir, n) and min(ts) - 1.0 <= dot(g.p0, a) <= max(ts) + 1.0:
                    its.append(g.item())
            if len(its) < 3:
                continue
            pos = [dot(it.pt, a) for it in its if it.pt is not None]
            inner = [p for p in pos if min(ts) + 0.1 < p < max(ts) - 0.1]
            done = True
            for p in inner:
                hit = False
                for ma, _ms, mk in marks:
                    if parallel(ma, a):
                        sg = 1.0 if dot(ma, a) > 0 else -1.0
                        for m in mk:
                            if abs(m * sg - p) <= tol:
                                hit = True
                                break
                    if hit:
                        break
                if not hit:
                    done = False
                    break
            tag = "wall %s openings" % wi.wall.Id.ToString()
            if done and inner:
                b.skipped.append("%s: already dimensioned" % tag)
                continue
            q = dot(wi.mid, n)
            d_off = wi.width / 2.0 + OPEN_LINE_PAPER_MM * scale / FT
            # the side toward the middle of the plan first (P5: the lift lobby, not the shafts)
            order = [q - d_off, q + d_off]
            if b.center is not None and dot(b.center, n) > q:
                order = [q + d_off, q - d_off]
            s = _free_line(a, n, order, min(pos), max(pos), half, boxes, walls)
            d = b.chain(its, a, a.Multiply((min(pos) + max(pos)) / 2.0) + n.Multiply(s), tag)
            if d is not None:
                marks.append((a, s, [dot(it.pt, a) for it in b.last_used if it.pt is not None]))
    if "free_doors" in modes:
        for src in srcs:
            for bic in (DB.BuiltInCategory.OST_Doors, DB.BuiltInCategory.OST_Windows):
                col = src.collector(view)
                for fi in list(col.OfCategory(bic).WhereElementIsNotElementType()):
                    try:
                        if src.link is not None and not link_elem_in_view(src, fi, z, crop):
                            continue
                        host = fi.Host
                        wi = by_key.get((src.name, host.Id.ToString())) if host is not None else None
                    except Exception:
                        continue
                    if wi is None:
                        continue
                    a = wi.dir
                    n = perp(a)
                    op = opening_items(b, view, src, fi, wi.width, None)
                    op = [it for it in op if it.pt is not None]
                    if len(op) < 2:
                        continue
                    q = dot(wi.mid, n)
                    # line past the swing: on the side the door's box reaches furthest
                    reach_p = reach_n = 0.0
                    try:
                        bb = fi.get_BoundingBox(None)
                        for x in (bb.Min.X, bb.Max.X):
                            for y in (bb.Min.Y, bb.Max.Y):
                                v = dot(src.pt(DB.XYZ(x, y, bb.Min.Z)), n) - q
                                reach_p = max(reach_p, v)
                                reach_n = max(reach_n, -v)
                    except Exception:
                        pass
                    locate(wi, op, reach_p, reach_n, "door %s location" % fi.Id.ToString())


def _shown_in_one(marks, a, positions, tol):
    """Every position (along a) sits on a mark of ONE existing chain along a."""
    if len(positions) < 2:
        return False
    for ma, _ms, mk in marks:
        if not parallel(ma, a):
            continue
        sg = 1.0 if dot(ma, a) > 0 else -1.0
        mm = [m * sg for m in mk]
        ok = True
        for p in positions:
            hit = False
            for m in mm:
                if abs(m - p) <= tol:
                    hit = True
                    break
            if not hit:
                ok = False
                break
        if ok:
            return True
    return False


# ---------------------------------------------------------------------------
# Ceiling plans (MẶT BẰNG TRẦN, user 2026-11-04): ceiling edges and lights
# ---------------------------------------------------------------------------
CEIL_EDGE_AT_WALL_MM = 60.0   # a ceiling edge this close to a wall face is "at the wall": not dimensioned
LIGHT_ROW_TOL_MM = 150.0      # lights this close across the line form one row
CEIL_LIGHT_CATS = ("OST_LightingFixtures", "OST_LightingDevices", "OST_DuctTerminal",
                   "OST_FireAlarmDevices", "OST_Sprinklers", "OST_CommunicationDevices", "OST_DataDevices",
                   "OST_SecurityDevices")
# Mechanical Equipment counts as a ceiling device only when it is small (P5: the ceiling speaker
# AV-LoaAmTran, 150 mm); fan coils / AHUs stay out. Size limit `Cần xác nhận lại`.
CEIL_SMALL_EQUIP_CATS = ("OST_MechanicalEquipment",)
CEIL_SMALL_EQUIP_MM = 600.0
# rows of devices this close across (model mm) make one band = one chain per direction (user, P5
# ACD.04.05: the lobby's light columns and the sprinkler / detector / speaker column 1100 mm apart
# were redrawn as ONE vertical chain; a sprinkler 400 mm off a light row joined that row).
# 1200 mm `Cần xác nhận lại`.
LIGHT_BAND_MM = 1200.0
LIGHT_SAME_MM = 60.0          # two devices this close along the chain count as one position
LIGHT_LINE_GAP_PAPER_MM = 2.5  # the chain line runs this far clear of the light symbols (user, P5
                               # ACD.04.08: both light chains moved off the lights, 5-7.5 mm on paper,
                               # toward the inside of the light group)
LIGHT_HALF_MAX_MM = 150.0     # half size of a light symbol at most (the P5 TẦNG 4 family box is 3 x 3 m;
                              # 300 -> 150 after P5 ACD.04.11: the user's lines run 350-385 mm off the
                              # light centres at 1:75)
LIGHT_GRID_REACH_MM = 3000.0  # no wall at a chain end: end on a grid this close instead (user, P5
                              # ACD.04.08: 1300 | 2400 | 2400 | 1205 from the grid), `Cần xác nhận lại`
LIGHT_GAP_MM = 4000.0         # devices on one line farther apart than this are separate chains (the
                              # old rows ran 1500 | 4840 through the KT rooms), `Cần xác nhận lại`


FLOOR_BELOW_MM = 300.0        # an element belongs to the view's floor from this far below its level ...
FLOOR_ABOVE_MM = 6000.0       # ... up to this far above it


def on_floor(view, z):
    """True when height z (host feet) belongs to the view's floor (lights / devices hang under the
    ceiling of this floor; stacked link copies bring the other floors' ones too, P5 TẦNG 4)."""
    lv = view.GenLevel
    if lv is None:
        return True
    return lv.Elevation - FLOOR_BELOW_MM / FT <= z <= lv.Elevation + FLOOR_ABOVE_MM / FT


def _in_crop_fn(view):
    crop = crop_xy(view)

    def inside(p):
        if crop is None:
            return True
        if not (crop[0] <= p.X <= crop[2] and crop[1] <= p.Y <= crop[3]):
            return False
        poly = getattr(crop, "poly", None)
        return _pip(p, poly) if poly else True
    return inside


def _ceiling_side_faces(src, el):
    """Vertical planar faces (with a Reference) of a ceiling: [(host point, host normal, Reference)]."""
    out = []
    o = DB.Options()
    o.ComputeReferences = True
    try:
        geo = el.get_Geometry(o)
    except Exception:
        return out
    for g in geo or []:
        if not isinstance(g, DB.Solid):
            continue
        for f in g.Faces:
            if not isinstance(f, DB.PlanarFace) or f.Reference is None:
                continue
            if abs(f.FaceNormal.Z) > 0.1:
                continue
            nv = src.vec(f.FaceNormal)
            if nv is None:
                continue
            try:
                bb = f.GetBoundingBox()
                mid = f.Evaluate((bb.Min + bb.Max).Multiply(0.5))
            except Exception:
                mid = f.Origin
            out.append((src.pt(mid), nv, src.ref(f.Reference)))
    return out


def _wall_between(wl, a, n, t0, t1, q0, q1):
    """A wall (square to `a`) stands between two devices at (t0, q0) and (t1, q1) along a / across:
    the light chain is split there (user, P5 ACD.04.11: the WC light was chained through the WC
    wall into the corridor row; redrawn as 370 | 2000 | 385 in the corridor and 1065 | 1065 in the WC)."""
    lo_t, hi_t = min(t0, t1), max(t0, t1)
    lo_q, hi_q = min(q0, q1), max(q0, q1)
    for w in wl:
        if not parallel(w.dir, n):
            continue
        tw = dot(w.mid, a)
        if not (lo_t + w.width / 2.0 < tw < hi_t - w.width / 2.0):
            continue
        qs = [dot(w.p0, n), dot(w.p1, n)]
        if min(qs) - w.width / 2.0 <= hi_q and lo_q <= max(qs) + w.width / 2.0:
            return True
    return False


def _lone_shown(p, shown_pts, a, n, wl, same):
    """A lone device at p is already shown: some device of an earlier lights chain sits at the same
    position along a, with no wall between the two (walls along a, between them across)."""
    t, q = dot(p, a), dot(p, n)
    for s in shown_pts:
        if abs(dot(s, a) - t) > same:
            continue
        if not _wall_between(wl, n, a, q, dot(s, n), t, t):
            return True
    return False


def _same_chain(marks, a, ps, tol):
    """Some chain along a has exactly these positions (same count, each one matched)."""
    for ma, _ms, pos in marks:
        if not parallel(ma, a) or len(pos) != len(ps):
            continue
        sgn = 1.0 if dot(ma, a) > 0 else -1.0
        ok = True
        for p in ps:
            hit = False
            for x in pos:
                if abs(x * sgn - p) <= tol:
                    hit = True
                    break
            if not hit:
                ok = False
                break
        if ok:
            return True
    return False


def _free_room(sign, q_edge, t0, t1, a, n, wl, others, crop):
    """Free distance across the chain (along n, on the `sign` side of q_edge) over the stretch
    t0..t1: up to the next wall face, device or the crop edge (capped at 5 m)."""
    best = 5000.0 / FT
    for w in wl:
        if not parallel(w.dir, a):
            continue
        ts = [dot(w.p0, a), dot(w.p1, a)]
        if max(ts) < t0 or min(ts) > t1:
            continue
        d = (dot(w.mid, n) - q_edge) * sign - w.width / 2.0
        if d > 0 and d < best:
            best = d
    for p in others:
        t = dot(p, a)
        if t < t0 - LIGHT_SAME_MM / FT or t > t1 + LIGHT_SAME_MM / FT:
            continue
        d = (dot(p, n) - q_edge) * sign
        if d > LIGHT_SAME_MM / FT and d < best:
            best = d
    if crop is not None:
        cs = [dot(DB.XYZ(x, y, 0), n) for x in (crop[0], crop[2]) for y in (crop[1], crop[3])]
        d = ((max(cs) if sign > 0 else min(cs)) - q_edge) * sign
        if 0 < d < best:
            best = d
    return best


def _do_ceiling(b, doc, view, cfg, modes, walls, srcs, warn, grids=None, fin_walls=None):
    """ceiling_edges: every ceiling edge that is not against a wall gets a chain from the nearest wall
    face across it (bulkheads, steps). lights: lights / devices in rows; one chain per row (along the
    row) from wall to wall through the light centres; rows that repeat a chain already made are
    skipped. Rules: user 2026-11-04 (items picked), details `Cần xác nhận lại` after the first test."""
    kind = cfg["wall_ref"]
    inside = _in_crop_fn(view)
    r_, u_ = unit(view.RightDirection), unit(view.UpDirection)
    tol = ROOM_COVER_TOL_MM / FT
    marks = _dim_marks(doc, view)
    scale = view.Scale or 50
    half = (2.0 + ANNOT_PAD_MM) * scale / FT
    boxes = _annot_boxes(doc, view)
    if "ceiling_edges" in modes:
        at_wall = CEIL_EDGE_AT_WALL_MM / FT
        for src in srcs:
            try:
                ceils = list(src.collector(view, True).OfCategory(DB.BuiltInCategory.OST_Ceilings)
                             .WhereElementIsNotElementType())
            except Exception:
                continue
            for el in ceils:
                for p, nv, ref in _ceiling_side_faces(src, el):
                    if not inside(p):
                        continue
                    a = None
                    for ax in (r_, u_):
                        if abs(abs(dot(nv, ax)) - 1.0) < 1e-6:
                            a = ax
                    if a is None:
                        continue
                    t = dot(p, a)
                    n = perp(a)
                    # against a wall? (a wall parallel to the edge whose body or face is at it)
                    near_wall = None
                    best_d = None
                    for w in walls:
                        if not parallel(w.dir, n):
                            continue
                        wt = [dot(w.p0, n), dot(w.p1, n)]
                        if not (min(wt) - 0.5 <= dot(p, n) <= max(wt) + 0.5):
                            continue
                        d = abs(dot(w.mid, a) - t) - w.width / 2.0
                        if best_d is None or d < best_d:
                            best_d, near_wall = d, w
                    if best_d is not None and best_d <= at_wall:
                        continue
                    if near_wall is None:
                        continue
                    edge = Item(ref, p, "ceiling edge %s" % el.Id.ToString(), 2, nv)
                    wf = near_wall.face_toward(kind, p)
                    if wf is None:
                        continue
                    if _covered_any(marks, a, min(t, dot(wf.pt, a)), max(t, dot(wf.pt, a)), tol):
                        continue
                    tag = "ceiling %s edge" % el.Id.ToString()
                    d = b.chain([wf, edge], a, p, tag)
                    if d is not None:
                        marks.append((a, dot(p, n), [dot(it.pt, a) for it in b.last_used if it.pt is not None]))
    if "lights" in modes:
        lights = []                                   # (src, FamilyInstance, host point)
        lwalls = list(walls) + list(fin_walls or [])  # chain ends / splits: lining walls too
        is_rcp = view.ViewType == DB.ViewType.CeilingPlan
        cz = cut_z(view)
        for src in srcs:
            for nm in CEIL_LIGHT_CATS + CEIL_SMALL_EQUIP_CATS:
                try:
                    bic = getattr(DB.BuiltInCategory, nm)
                    els = list(src.collector(view, True).OfCategory(bic).WhereElementIsNotElementType())
                except Exception:
                    continue
                for fi in els:
                    try:
                        p3 = src.tr.OfPoint(fi.Location.Point)
                    except Exception:
                        continue
                    if not on_floor(view, p3.Z):
                        continue                  # a light of the floor above / below (stacked links)
                    if is_rcp and p3.Z < cz - 1.0 / FT:
                        continue                  # below the cut plane: not shown in a ceiling plan
                                                  # (user, P5 ACD.04.11: a sprinkler modelled at 0 mm
                                                  # taken out of both chains)
                    if nm in CEIL_SMALL_EQUIP_CATS:
                        try:
                            bb = fi.get_BoundingBox(None)
                            if max(bb.Max.X - bb.Min.X, bb.Max.Y - bb.Min.Y) * FT > CEIL_SMALL_EQUIP_MM:
                                continue
                        except Exception:
                            continue
                    p = xy(p3)
                    if inside(p):
                        lights.append((src, fi, p))
        if not lights:
            return
        row_tol = LIGHT_ROW_TOL_MM / FT
        band_tol = LIGHT_BAND_MM / FT
        same = LIGHT_SAME_MM / FT
        for a in (r_, u_):
            n = perp(a)
            rows = []
            for lt in sorted(lights, key=lambda x: dot(x[2], n)):
                q = dot(lt[2], n)
                if rows and abs(q - rows[-1][0]) <= row_tol:
                    rows[-1][1].append(lt)
                else:
                    rows.append([q, [lt]])
            # Bands (user, P5 ACD.04.05): devices close together make ONE chain per direction. A device
            # joins a band on its own line when within LIGHT_GAP_MM of it, or from another line up to
            # LIGHT_BAND_MM across when it lies inside the band's stretch; bands that touch are merged
            # (the lobby's light columns and the sprinkler / detector / speaker column 1100 mm apart
            # became one vertical chain; a bedroom light 1 m off, but 4 m to the side, stays apart).
            gap = LIGHT_GAP_MM / FT
            bands = []                                # {"m": [devices], "lo", "hi", "qlo", "qhi"}

            def fits(bd, q, t):
                if q < bd["qlo"] - band_tol or q > bd["qhi"] + band_tol:
                    return False
                if bd["qlo"] - row_tol <= q <= bd["qhi"] + row_tol and                         min(abs(t - dot(x[2], a)) for x in bd["m"]) <= gap:
                    return True
                return bd["lo"] - row_tol <= t <= bd["hi"] + row_tol

            for m in sorted(lights, key=lambda x: dot(x[2], n)):
                q, t = dot(m[2], n), dot(m[2], a)
                hit = None
                for bd in bands:
                    if fits(bd, q, t):
                        hit = bd
                        break
                if hit is None:
                    hit = {"m": [], "lo": t, "hi": t, "qlo": q, "qhi": q}
                    bands.append(hit)
                hit["m"].append(m)
                hit["lo"], hit["hi"] = min(hit["lo"], t), max(hit["hi"], t)
                hit["qlo"], hit["qhi"] = min(hit["qlo"], q), max(hit["qhi"], q)
            merged = True
            while merged:
                merged = False
                for i in range(len(bands)):
                    for j in range(i + 1, len(bands)):
                        A, B = bands[i], bands[j]
                        if B["qlo"] - A["qhi"] <= band_tol and A["qlo"] - B["qhi"] <= band_tol and                                 A["lo"] - row_tol <= B["hi"] and B["lo"] - row_tol <= A["hi"]:
                            A["m"] += B["m"]
                            A["lo"], A["hi"] = min(A["lo"], B["lo"]), max(A["hi"], B["hi"])
                            A["qlo"], A["qhi"] = min(A["qlo"], B["qlo"]), max(A["qhi"], B["qhi"])
                            del bands[j]
                            merged = True
                            break
                    if merged:
                        break

            def rows_of(ms):
                out = []
                for m in sorted(ms, key=lambda x: dot(x[2], n)):
                    q = dot(m[2], n)
                    if out and abs(q - out[-1][0]) <= row_tol:
                        out[-1][1].append(m)
                    else:
                        out.append([q, [m]])
                return out

            def n_pos(bd):
                ps = []
                for m in bd["m"]:
                    t = dot(m[2], a)
                    if not any(abs(t - x) <= same for x in ps):
                        ps.append(t)
                return len(ps)

            done_sets = []
            shown = []                                # positions along a already in a lights chain
            shown_pts = []                            # the devices of those chains (host XY)
            # fullest bands first, so a lone sprinkler / detector is seen as "already shown"
            for bd in sorted(bands, key=lambda x: (-n_pos(x), x["qlo"])):
                rws = sorted(rows_of(bd["m"]), key=lambda r: -len(r[1]))
                q = rws[0][0]                         # the chain runs on the band's fullest row
                main = set(id(m) for m in rws[0][1])
                members = [m for r in rws for m in r[1]]
                items = []
                ts = []
                for mm in members:
                    src, fi, p = mm
                    ref = None
                    for kind_ref, ori in (("CenterLeftRight", "HandOrientation"),
                                          ("CenterFrontBack", "FacingOrientation")):
                        try:
                            ov = src.vec(getattr(fi, ori))
                            if ov is None or abs(abs(dot(ov, a)) - 1.0) > 1e-4:
                                continue
                            refs = list(fi.GetReferences(getattr(DB.FamilyInstanceReferenceType, kind_ref)))
                            if refs:
                                ref = src.ref(refs[0])
                                break
                        except Exception:
                            continue
                    if ref is None:
                        continue
                    t = dot(p, a)
                    if any(abs(t - t0) <= same for t0 in ts):
                        continue                      # same position as a device already in the band
                    if id(mm) not in main and any(abs(t - t0) <= same for t0 in shown):
                        continue                      # a side device already shown in another chain
                    it = Item(ref, p, "light %s" % fi.Id.ToString(), 1, a)
                    it.risky = True
                    items.append((it, mm))
                    ts.append(t)
                if not items:
                    continue
                key = sorted([round(t * FT / 50.0) for t in ts])
                if key in done_sets:
                    continue                          # same positions as a row already chained
                # a lone device whose position is already in another lights chain: shown elsewhere
                # (user, P5 ACD.04.05: 1500|1300, 1500|4840 and 3030|770 deleted)
                # ... unless a wall stands between it and that chain's device: another room (user, P5
                # ACD.04.11: the WC light got 1005 | 1150 although the corridor column has its height)
                if len(ts) == 1 and _lone_shown(items[0][1][2], shown_pts, a, n, lwalls, same):
                    continue
                done_sets.append(key)
                shown.extend(ts)
                shown_pts.extend([x[1][2] for x in items])
                # light chains end on the FINISH face (plaster / lining) whatever the wall setting: the
                # ceiling meets that face (user, P5 ACD.04.11: 385 / 1065 / 1005 to the plaster, 370 to
                # the lift lining, where the core faces gave 400 / 1080 / 1020). Confirmed by the user
                # 2026-11-05: "for light string, finish the dim at nearest finish face" (all strings)
                _light_chains(b, view, "finish", a, n, q, main, items, lwalls, grids, inside, marks, tol, lights,
                              scale, len(done_sets))


def _light_chains(b, view, kind, a, n, q, main, items, lwalls, grids, inside, marks, tol, lights, scale,
                  n_done):
    """Chains for one band of lights: [(Item, (src, fi, point))] split where a wall stands between
    two neighbouring devices, each piece anchored on its own walls (own function: IronPython 2.7
    failed with "Sequence contains no elements" when this lived inside _do_ceiling's loop)."""
    # split the band where a wall stands between two neighbouring devices: each room's
    # lights get their own chain between that room's walls (user, P5 ACD.04.11)
    items.sort(key=lambda x: dot(x[0].pt, a))
    groups = [[items[0]]]
    for k in range(1, len(items)):
        pa, pb = items[k - 1][1][2], items[k][1][2]
        if _wall_between(lwalls, a, n, dot(pa, a), dot(pb, a), dot(pa, n), dot(pb, n)):
            groups.append([])
        groups[-1].append(items[k])
    crop_c = crop_xy(view)
    for gi, grp in enumerate(groups):
        g_items = [x[0] for x in grp]
        g_mem = [x[1] for x in grp]
        g_ids = set([id(m) for m in g_mem])
        g_ts = [dot(it.pt, a) for it in g_items]
        g_q = q if [m for m in g_mem if id(m) in main] else dot(g_mem[0][2], n)
        left, right = _anchors(view, kind, a, g_q, 0.0, min(g_ts), max(g_ts), lwalls, [], [], None,
                               inside)
        # no wall at an end: the nearest grid across the chain, past the last device
        for side_items, sign, t_end in ((left, -1.0, min(g_ts)), (right, 1.0, max(g_ts))):
            if side_items or not grids:
                continue
            best_g = None
            for g in grids:
                if not parallel(g.dir, n):
                    continue
                tg = dot(g.p0, a)
                dg = (tg - t_end) * sign
                if 1.0 / FT < dg <= LIGHT_GRID_REACH_MM / FT and inside(a.Multiply(tg) + n.Multiply(g_q)):
                    if best_g is None or dg < best_g[0]:
                        best_g = (dg, g)
            if best_g is not None:
                side_items.append(best_g[1].item())
        chain_items = list(g_items) + left[:1] + right[:1]
        if len(chain_items) < 3:
            continue
        ps = [dot(it.pt, a) for it in chain_items]
        # only an exact repeat is skipped: a second row whose lights all appear in the first row is
        # still dimensioned (user, P5 ACD.04.11: 370 | 2000 | 385 under 400 | 1000 | 1000 | 400)
        if _same_chain(marks, a, sorted(set([round(x, 4) for x in ps])), tol):
            continue
        # the line runs clear of the light symbols, outside the group's devices, on the
        # side with more free room up to the next wall / device (user, P5 ACD.04.11: the
        # column chain moved from between the two light columns to beside them, the row
        # chain to the open side toward the next row). Rule `Cần xác nhận lại`.
        half_l = 0.0
        for src_m, fi_m, p_m in g_mem:
            try:
                bb = fi_m.get_BoundingBox(None)
                ext = min(abs(dot(src_m.vec(bb.Max - bb.Min) or (bb.Max - bb.Min), n)),
                          2.0 * LIGHT_HALF_MAX_MM / FT)
                half_l = max(half_l, ext / 2.0)
            except Exception:
                continue
        qs_g = [dot(m[2], n) for m in g_mem]
        q_lo, q_hi = min(qs_g), max(qs_g)
        t_lo, t_hi = min(g_ts), max(g_ts)
        others = [m[2] for m in lights if id(m) not in g_ids]
        room_p = _free_room(1.0, q_hi, t_lo, t_hi, a, n, lwalls, others, crop_c)
        room_m = _free_room(-1.0, q_lo, t_lo, t_hi, a, n, lwalls, others, crop_c)
        off = half_l + LIGHT_LINE_GAP_PAPER_MM * scale / FT
        if abs(room_p - room_m) < 1.0 / FT and crop_c is not None:
            mid_c = dot(DB.XYZ((crop_c[0] + crop_c[2]) / 2.0, (crop_c[1] + crop_c[3]) / 2.0, 0), n)
            plus = mid_c > (q_lo + q_hi) / 2.0
        else:
            plus = room_p > room_m
        q_line = q_hi + off if plus else q_lo - off
        tag = "lights row %d%s" % (n_done, "" if len(groups) == 1 else "abcdefgh"[gi % 8])
        d = b.chain(chain_items, a, a.Multiply((min(ps) + max(ps)) / 2.0) + n.Multiply(q_line), tag)
        if d is not None:
            marks.append((a, q_line, [dot(it.pt, a) for it in b.last_used if it.pt is not None]))


def _covered_any(marks, a, cl, cr, tol):
    """Some chain along `a`, anywhere in the view (an outer row too), has marks at both cl and cr:
    the size is already shown (user, P5 ACD.04.00: no repeats of the outer rows)."""
    for ma, _ms, pos in marks:
        if not parallel(ma, a):
            continue
        sgn = 1.0 if dot(ma, a) > 0 else -1.0
        hit_l = hit_r = False
        for p in pos:
            q = p * sgn
            if abs(q - cl) <= tol:
                hit_l = True
            if abs(q - cr) <= tol:
                hit_r = True
        if hit_l and hit_r:
            return True
    return False


def _annot_boxes(doc, view):
    """Model-XY boxes of tags, room tags and text notes in the view (lines avoid them)."""
    out = []
    for cls in (DB.IndependentTag, DB.TextNote, DB.SpatialElementTag):
        try:
            col = owned_by_view(doc, view, cls)
        except Exception:
            continue
        for e in col:
            try:
                bb = e.get_BoundingBox(view)
                if bb is not None:
                    out.append((bb.Min.X, bb.Min.Y, bb.Max.X, bb.Max.Y))
            except Exception:
                continue
    return out


def _line_hits_box(a, n, s, t0, t1, half, box):
    """Band (along a from t0 to t1, s +/- half across) overlaps an XY box."""
    cs = [DB.XYZ(box[0], box[1], 0), DB.XYZ(box[2], box[1], 0), DB.XYZ(box[0], box[3], 0), DB.XYZ(box[2], box[3], 0)]
    ta = [dot(p, a) for p in cs]
    tn = [dot(p, n) for p in cs]
    return max(ta) > t0 and min(ta) < t1 and max(tn) > s - half and min(tn) < s + half


def _in_tx(doc, name, fn):
    """Run fn() inside a transaction when the document is not already modifiable."""
    if doc.IsModifiable:
        return fn()
    t = DB.Transaction(doc, name)
    t.Start()
    try:
        r = fn()
        t.Commit()
        return r
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        return None


def stagger_texts(doc, view, dim, a, s, toward=None):
    """Pull number texts that overlap the text before them to the other side of the line,
    alternating along it (ARV stagger_text, KTS 2026-10-29). toward: a point (XY) the pulled
    texts go toward (outer rows: the plan, as in ARV); None = the side opposite their text.
    Returns the number moved."""
    scale = view.Scale or 50
    moved = [0]

    def go():
        doc.Regenerate()
        if dim.NumberOfSegments < 2:
            return 0
        segs = [sg for sg in dim.Segments]
        lens = [sg.Value * FT for sg in segs]
        cen, acc = [], 0.0
        for v in lens:
            cen.append((acc + v / 2.0) / scale)
            acc += v
        wid = [len(str(int(round(v)))) * TEXT_CHAR_MM for v in lens]
        pull, last = [], None
        for i in range(len(lens)):
            if last is not None and cen[i] - cen[last] < (wid[i] + wid[last]) / 2.0 + TEXT_GAP_MM:
                pull.append(i)
            else:
                last = i
        n = perp(a)
        drop = TEXT_DROP_MM * scale / FT
        shift = TEXT_SHIFT_MM * scale / FT
        for k, i in enumerate(pull):
            sg = segs[i]
            tp = sg.TextPosition
            if tp is None:
                continue
            if toward is not None:
                go_side = 1.0 if dot(toward, n) - s >= 0 else -1.0
            else:
                go_side = -1.0 if dot(tp, n) - s >= 0 else 1.0
            along = dot(tp, a) + (-shift if k % 2 == 0 else shift)
            p = a.Multiply(along) + n.Multiply(s + go_side * drop)
            try:
                sg.TextPosition = DB.XYZ(p.X, p.Y, tp.Z)
                moved[0] += 1
            except Exception:
                pass
        return moved[0]
    try:
        _in_tx(doc, "AutoDim texts", go)
    except Exception:
        pass
    return moved[0]


def _do_interior(b, doc, uidoc, view, cfg, walls, srcs, warn, lap=None):
    kind = cfg["wall_ref"]
    if cfg.get("use_selection", True) and uidoc is not None:
        try:
            cfg["_selection"] = list(uidoc.Selection.GetElementIds())
        except Exception:
            cfg["_selection"] = []
    rooms = _room_polys(doc, view, srcs, cfg)
    if lap:
        lap("rooms")
    if cfg.get("spaces") and not cfg.get("room_ids"):
        k = 0
        for poly in _temp_spaces(doc, view, [r[0] for r in rooms], warn, srcs):
            k += 1
            rooms.append((poly, "space", "S%02d" % k, None))
        warn.append("Spaces without a room found on the level: %d." % k)
        if lap:
            lap("spaces search")
    if not rooms:
        warn.append("Interior: no placed room on this level.")
        return
    r_, u_ = unit(view.RightDirection), unit(view.UpDirection)
    scale = view.Scale or 50
    off = float(cfg.get("room_off_mm") or ROOM_CHAIN_OFF_MM) / FT
    near = ROOM_JAMB_NEAR_MM / FT
    tol = ROOM_COVER_TOL_MM / FT
    face_tol = ROOM_FACE_TOL_MM / FT
    step = ROOM_SAMPLE_MM / FT
    half = (2.0 + ANNOT_PAD_MM) * scale / FT
    by_key = dict((wall_key(w), w) for w in walls)
    openings = collect_openings(doc, view, srcs, by_key)
    marks = _dim_marks(doc, view)
    boxes = _annot_boxes(doc, view)
    min_vis = float(cfg.get("room_min_visible") or ROOM_MIN_VISIBLE)
    n_moved = 0
    plans = []
    for poly, name, num, _room in rooms:
        if not cfg.get("room_ids") and _visible_share(poly, view, r_, u_) < min_vis:
            continue
        for a, lab in ((r_, "width"), (u_, "depth")):
            n = perp(a)
            tag = "room %s %s chain %s" % (num, name, lab)
            qs = [dot(p, n) for p in poly]
            q0, q1 = min(qs), max(qs)
            ts = [dot(p, a) for p in poly]
            a0, a1 = min(ts), max(ts)
            if q1 - q0 < 2.0 * off:
                cands = [(q0 + q1) / 2.0]
            else:
                cands = [q0 + off, q1 - off, (q0 + q1) / 2.0]
            plan = None
            first = None
            for s in cands:
                # longest run of the line inside the room
                run, best = [], None
                t = a0 + step / 2.0
                while t <= a1:
                    if _pip(a.Multiply(t) + n.Multiply(s), poly):
                        run.append(t)
                    elif run:
                        if best is None or run[-1] - run[0] > best[1] - best[0]:
                            best = (run[0], run[-1])
                        run = []
                    t += step
                if run and (best is None or run[-1] - run[0] > best[1] - best[0]):
                    best = (run[0], run[-1])
                if best is None or best[1] - best[0] < ROOM_MIN_RUN_MM / FT:
                    continue
                pin = (best[0] + best[1]) / 2.0
                # the line must not run inside a wall parallel to it
                in_wall = False
                for w in walls:
                    if not parallel(w.dir, a):
                        continue
                    wt = [dot(w.p0, a), dot(w.p1, a)]
                    if max(wt) < best[0] or min(wt) > best[1]:
                        continue
                    if abs(dot(w.mid, n) - s) < w.width / 2.0 + 100.0 / FT:
                        in_wall = True
                        break
                if in_wall:
                    continue
                # bounding walls = nearest walls across the line on each side of the room middle
                neg, pos = None, None
                lp = a.Multiply(best[0] - 2.0) + n.Multiply(s)
                lq = a.Multiply(best[1] + 2.0) + n.Multiply(s)
                crossing = []
                for w in walls:
                    if not parallel(w.dir, n):
                        continue
                    if not seg_hits(lp, lq, w.p0, w.p1):
                        continue
                    crossing.append(w)
                    d = dot(w.mid, a) - pin
                    if d < 0 and (neg is None or d > neg[0]):
                        neg = (d, w)
                    if d > 0 and (pos is None or d < pos[0]):
                        pos = (d, w)
                if neg is None or pos is None:
                    continue
                pt_in = a.Multiply(pin) + n.Multiply(s)
                lf, rf = neg[1].face_toward(kind, pt_in), pos[1].face_toward(kind, pt_in)
                if lf is None or rf is None:
                    continue
                cl, cr = dot(lf.pt, a), dot(rf.pt, a)
                if cr - cl < ROOM_MIN_CLEAR_MM / FT:
                    continue
                # the room edge must lie on (or in) the bounding wall: a separation line or a column
                # is not a wall. Walls of a link that does not bound rooms (G19 stair hall on
                # ACD.04.01: structure walls) stand INSIDE the room edge, so test the wall body.
                n_out = dot(neg[1].mid, a) - neg[1].width / 2.0
                p_out = dot(pos[1].mid, a) + pos[1].width / 2.0
                if n_out > best[0] + face_tol or p_out < best[1] - face_tol:
                    continue
                if cl < best[0] - face_tol or cr > best[1] + face_tol:
                    continue                      # wall beyond the room edge: not this room's
                cand = (s, pin, lf, rf, cl, cr, crossing, neg[1], pos[1])
                if first is None:
                    first = cand
                clash = False
                for bx in boxes:
                    if _line_hits_box(a, n, s, cl, cr, half, bx):
                        clash = True
                        break
                if not clash:
                    plan = cand
                    break
            if plan is None:
                plan = first
            if plan is None:
                b.skipped.append("%s: no bounding wall on one side" % tag)
                continue
            s, pin, lf, rf, cl, cr, crossing, nw, pw = plan
            # wall thickness at both ends: 180 | clear | 180 (user, P5 ACD.04.00)
            items = list(nw.items(kind)) + list(pw.items(kind))
            for w in crossing:
                m = dot(w.mid, a)
                if cl + 1.0 / FT < m < cr - 1.0 / FT:
                    items.extend(w.items(kind))
            # small rooms (KT, P. rác, WC…): no door positions in their chain (user, P5 HẦM 1)
            small = abs(_poly_area(poly)) * 0.092903 <= SMALL_ROOM_M2
            for w in (walls if not small else []):
                if not parallel(w.dir, a):
                    continue
                if abs(dot(w.mid, n) - s) > near:
                    continue
                for src, fi in openings.get(wall_key(w), []):
                    try:
                        c = dot(src.pt(fi.Location.Point), a)
                    except Exception:
                        continue
                    if not (cl < c < cr):
                        continue
                    its = opening_items(b, view, src, fi, w.width, lf)
                    if not its:
                        warn.append("Opening %s: no frame faces or reference planes found, used Left / Right."
                                    % fi.Id.ToString())
                        its = [Item(r, None, "opening " + fi.Id.ToString(), 1) for r in opening_refs(src, fi)]
                    items.extend(its)
            lo = cl - nw.width - 1.0 / FT
            hi = cr + pw.width + 1.0 / FT
            items = [it for it in items if it.pt is None or lo <= dot(it.pt, a) <= hi]
            # off-square bounding wall: its faces can't be used, the end of the wall standing on it
            # is (same as the outer rows); the repeat test then looks at what can really be drawn
            sub = _square_subs(items, a, walls, view, lambda w, n=n, s0=s: -abs(dot(w.mid, n) - s0))
            if len(sub) > len(items):
                items = [it for it in sub if it.pt is None or lo <= dot(it.pt, a) <= hi]
                items = [it for it in items if not (it.n is not None and it.label.startswith("wall")
                                                    and abs(it.n.X * a.Y - it.n.Y * a.X) > EXACT_TOL)]
            # no repeats (user, P5 ACD.04.00): skipped only when EVERY point of this chain, doors
            # included, already sits in one chain (KT. Nước depth on the right row: skipped;
            # Phòng đệm depth with its door: made)
            if _shown_in_one(marks, a, [dot(it.pt, a) for it in b.merge(items, a)], tol):
                b.skipped.append("%s: already dimensioned" % tag)
                continue
            # a small room whose walls are already dimensioned elsewhere stays out of its row
            # (user, P5 HẦM 1: KT. Điện left out of the KT / P. rác row)
            if small and _covered_any(marks, a, cl, cr, tol):
                b.skipped.append("%s: already dimensioned" % tag)
                continue
            plans.append({"a": a, "n": n, "s": s, "pin": pin, "cl": cl, "cr": cr, "nw": nw, "pw": pw,
                          "q0": q0, "q1": q1, "items": items, "tag": tag, "num": num, "lab": lab,
                          "small": small})
    # side-by-side rooms sharing a wall, lines close together: ONE chain through both
    # (KTS CAN-04 "1 chuỗi liên tục"; user P5 ACD.04.00 1825 | 180 | 3955 | 180).
    # Rooms are linked by the wall they share (not by sort order: other rooms of the view sat in
    # between on HẦM 1). A row of SMALL rooms (user, P5 HẦM 1: KT / P. rác column) is joined
    # whatever its lines, and its chain goes OUTSIDE the row, along the rooms' side wall.
    join = ROOM_JOIN_MM / FT
    merged = []
    for a in (r_, u_):
        ps = [p for p in plans if p["a"] is a]
        ps.sort(key=lambda p: p["cl"])
        used = set()
        for p in ps:
            if id(p) in used:
                continue
            # start only at the first room of a row: no other plan leads into p
            first = True
            for o in ps:
                if o is not p and id(o) not in used and o["pw"] is p["nw"] and _joinable(o, p, join):
                    first = False
                    break
            if not first:
                continue
            cur = dict(p)
            cur["items"] = list(p["items"])
            cur["nums"] = [p["num"]]
            cur["rows"] = [p]
            used.add(id(p))
            last = p
            while True:
                nxt = None
                for o in ps:
                    if id(o) not in used and o["nw"] is last["pw"] and _joinable(last, o, join):
                        nxt = o
                        break
                if nxt is None:
                    break
                used.add(id(nxt))
                cur["items"].extend(nxt["items"])
                cur["nums"].append(nxt["num"])
                cur["rows"].append(nxt)
                cur["cr"] = nxt["cr"]
                last = nxt
            if len(cur["rows"]) > 1 and cur["small"]:
                # outside the row: ROOM_ROW_OFF_MM past the rooms' common edge, the side toward
                # the middle of the plan first (HẦM 1: the lobby side; the user's line ~585 mm out)
                n = cur["n"]
                rq0 = max([r["q0"] for r in cur["rows"]])
                rq1 = min([r["q1"] for r in cur["rows"]])
                off_out = ROOM_ROW_OFF_MM / FT
                order = [rq0 - off_out, rq1 + off_out]
                if b.center is not None and dot(b.center, n) > (rq0 + rq1) / 2.0:
                    order = [rq1 + off_out, rq0 - off_out]
                ts = [dot(it.pt, a) for it in cur["items"] if it.pt is not None]
                if ts:
                    cur["s"] = _free_line(a, n, order, min(ts), max(ts), half, boxes, walls)
                    cur["pin"] = (min(ts) + max(ts)) / 2.0
            merged.append(cur)
    # rooms not reached (a closed loop of plans): add them alone
    reached = set()
    for m in merged:
        for r in m["rows"]:
            reached.add(id(r))
    for p in plans:
        if id(p) not in reached:
            q = dict(p)
            q["items"] = list(p["items"])
            q["nums"] = [p["num"]]
            q["rows"] = [p]
            merged.append(q)
    for p in merged:
        a, n, s = p["a"], p["n"], p["s"]
        tag = p["tag"] if len(p["nums"]) == 1 else "room %s chain %s" % (" + ".join(p["nums"]), p["lab"])
        d = b.chain(p["items"], a, a.Multiply(p["pin"]) + n.Multiply(s), tag)
        if d is None:
            continue
        pos = [dot(it.pt, a) for it in b.last_used if it.pt is not None]
        marks.append((a, s, pos))
        if cfg.get("stagger", True):
            n_moved += stagger_texts(doc, view, d, a, s)
    if lap:
        lap("interior chains")
    if n_moved:
        warn.append("Interior: %d short number text(s) pulled beside their chain." % n_moved)
