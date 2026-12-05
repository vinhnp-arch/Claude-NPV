# -*- coding: utf-8 -*-
"""
Dien tich can ho - finishing: shared parameters, area tags outside with a leader, colour scheme
+ legend, area schedule with STT, delete an apartment, area table, pick highlight
=============================================================================================
Ported from the colleague's tool Acvn.BDT R0.3.5 (lib/bdt_can.py + lib/bdt_ui.py, 14-18/11/2026)
into NPV_Tool with the user's OK (2026-11-19). Kept from Acvn.BDT on purpose:
  * the SAME shared parameters BDT_DienTich / BDT_GhiChu / BDT_STT with the SAME GUIDs, so a
    model done with either tool shows the same data in one schedule (user's choice);
  * the tag placement rules measured by the colleague on FPT P5 T7 (tag 8 mm on paper outside
    the apartment, leader 9 mm into it, square to the edge; never over another Area, tag,
    stair / lift / shaft; fewest walls under the tag);
  * the colour scheme (pastel colours by apartment Name or Number) and the colour legend;
  * the schedule form STT / ... / DIEN TICH / TONG CONG, sorted by level then code (CH2 < CH10).
Works in feet (Revit units) inside; the engine works in mm.

Python 2/3 compatible (pyRevit IronPython button + CPython agent runs): no f-strings, no
generator expressions inside sum / any / all. Every function that writes needs an open
Transaction (the engine and the buttons open them).
"""
import io
import math
import os
import re
import tempfile

try:
    from pyrevit.api import DB
except ImportError:
    try:
        from pyrevit import DB
    except ImportError:          # offline tests of the pure-Python parts
        DB = None

import av_keyplan as kp

FT = 304.8
FT2 = 0.09290304
MM = 1.0 / 304.8

# Acvn.BDT shared parameters (same GUIDs as BDT-SharedParams.txt of Acvn.BDT)
PARAMS = [
    ("BDT_DienTich", "area", "6f1b8a52-4c1e-4d7a-9b2e-2a0d5bd70a11", "Dien tich can ho do bang BDT Revit"),
    ("BDT_GhiChu", "text", "6f1b8a52-4c1e-4d7a-9b2e-2a0d5bd70a12", "Ghi chu BDT Revit"),
    ("BDT_STT", "int", "6f1b8a52-4c1e-4d7a-9b2e-2a0d5bd70a13", "So thu tu can trong bang thong ke Acvn.BDT"),
]
P_AREA, P_NOTE, P_STT = "BDT_DienTich", "BDT_GhiChu", "BDT_STT"

# pastel colours of Acvn.BDT
COLOURS = [(255, 205, 210), (200, 230, 201), (187, 222, 251), (255, 236, 179), (225, 190, 231),
           (178, 235, 242), (255, 204, 188), (220, 237, 200), (209, 196, 233), (255, 224, 178),
           (197, 202, 233), (240, 244, 195)]
TAG_FALLBACK = [u"M_Area Tag 2"]                       # the tag of DO DT TANG DH (P5)
TAG_AVOID = [u"THANG MAY", u"THANGMAY", u"ELEVATOR", u"LIFT"]   # families a tag must not sit on

eid = kp.eid
iv = kp.iv


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def plain(s):
    import unicodedata
    s = unicodedata.normalize("NFD", s or u"").replace(u"đ", u"d").replace(u"Đ", u"D")
    out = []
    for c in s:
        if unicodedata.category(c) != "Mn":
            out.append(c)
    return u"".join(out).upper()


def has_word(s, words):
    s = plain(s)
    for w in words:
        if plain(w) and plain(w) in s:
            return True
    return False


def poly_area(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return a / 2.0


def inside(pt, pts):
    x, y = pt
    c = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / float(y2 - y1) + x1:
            c = not c
    return c


def loops_ft(se):
    """Boundary loops of a room / area in feet [(x, y)], biggest first (outer)."""
    out = []
    try:
        for segs in se.GetBoundarySegments(DB.SpatialElementBoundaryOptions()) or []:
            pts = []
            for s in segs:
                tl = list(s.GetCurve().Tessellate())
                for q in tl[:-1]:
                    pts.append((q.X, q.Y))
            if len(pts) >= 3:
                out.append(pts)
    except Exception:
        return []
    out.sort(key=lambda l: -abs(poly_area(l)))
    return out


def in_region(pt, lps):
    """pt inside the outer loop and in no hole."""
    if not lps or not inside(pt, lps[0]):
        return False
    for h in lps[1:]:
        if inside(pt, h):
            return False
    return True


def natural_key(s):
    """CH2 before CH10."""
    out = []
    for x in re.split(r"(\d+)", s or u""):
        out.append((0, int(x), u"") if x.isdigit() else (1, 0, x.upper()))
    return out


def type_name(t):
    try:
        p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
        if p is not None and p.AsString():
            return p.AsString()
    except Exception:
        pass
    try:
        return DB.Element.Name.GetValue(t)
    except Exception:
        return u""


def comments(a):
    p = a.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
    return (p.AsString() or u"").strip() if p is not None else u""


def area_name(a):
    p = a.get_Parameter(DB.BuiltInParameter.ROOM_NAME)
    return (p.AsString() or u"") if p is not None else u""


def code_of(a):
    """Name in the table: Comments (apartment code, e.g. P5-(04-18).03), else Number + Name."""
    c = comments(a)
    if c:
        return c
    out = []
    for x in (a.Number or u"", area_name(a)):
        if x:
            out.append(x)
    return u" ".join(out)


# ---------------------------------------------------------------------------
# shared parameters (Acvn.BDT, same GUIDs)
# ---------------------------------------------------------------------------
def ensure_params(doc):
    """Binds BDT_DienTich (Area) / BDT_GhiChu (Text) / BDT_STT (Integer) to Areas when missing.
    Revit only reads shared parameters from a file: a small file in the Windows temp folder is
    used for a moment and the user's own shared parameter file is set back. Returns the names
    added."""
    from System import Guid
    have = set()
    it = doc.ParameterBindings.ForwardIterator()
    while it.MoveNext():
        try:
            have.add(it.Key.Name)
        except Exception:
            pass
    need = []
    for row in PARAMS:
        if row[0] not in have:
            need.append(row)
    if not need:
        return []
    app = doc.Application
    path = os.path.join(tempfile.gettempdir(), "AV_BDT-SharedParams.txt")
    if not os.path.exists(path):
        with io.open(path, "w", encoding="utf-8", newline=u"") as fh:
            fh.write(u"# This is a Revit shared parameter file.\r\n# Do not edit manually.\r\n"
                     u"*META\tVERSION\tMINVERSION\r\nMETA\t2\t1\r\n*GROUP\tID\tNAME\r\n"
                     u"*PARAM\tGUID\tNAME\tDATATYPE\tDATACATEGORY\tGROUP\tVISIBLE\tDESCRIPTION\tUSERMODIFIABLE"
                     u"\tHIDEWHENNOVALUE\r\n")
    old = app.SharedParametersFilename
    added = []
    try:
        app.SharedParametersFilename = path
        dfile = app.OpenSharedParameterFile()
        g = dfile.Groups.get_Item("BDT") or dfile.Groups.Create("BDT")
        cats = DB.CategorySet()
        cats.Insert(doc.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Areas))
        for name, kind, guid, desc in need:
            dn = g.Definitions.get_Item(name)
            if dn is None:
                spec = {"area": DB.SpecTypeId.Area, "text": DB.SpecTypeId.String.Text,
                        "int": DB.SpecTypeId.Int.Integer}[kind]
                op = DB.ExternalDefinitionCreationOptions(name, spec)
                op.GUID = Guid(guid)
                op.Description = desc
                dn = g.Definitions.Create(op)
            if doc.ParameterBindings.Insert(dn, DB.InstanceBinding(cats), DB.GroupTypeId.Data):
                added.append(name)
    finally:
        try:
            app.SharedParametersFilename = old or u""
        except Exception:
            pass
    return added


def set_values(a, note):
    """BDT_DienTich = the Area's own area; BDT_GhiChu = note."""
    p = a.LookupParameter(P_AREA)
    if p is not None and not p.IsReadOnly:
        p.Set(a.Area if a.Area > 0 else 0.0)
    q = a.LookupParameter(P_NOTE)
    if q is not None and not q.IsReadOnly and note is not None:
        q.Set(note)


# ---------------------------------------------------------------------------
# Areas of a scheme, table, STT
# ---------------------------------------------------------------------------
def scheme_areas(doc, scheme_id, level_id=None, placed=True):
    out = []
    for a in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Areas).WhereElementIsNotElementType():
        try:
            if a.AreaScheme.Id != scheme_id:
                continue
            if level_id is not None and a.LevelId != level_id:
                continue
            if placed and a.Area <= 0:
                continue
        except Exception:
            continue
        out.append(a)
    return out


def _elev(a):
    try:
        return a.Level.Elevation if a.Level is not None else 0.0
    except Exception:
        return 0.0


def in_table(doc, scheme_id, level_id=None):
    """Placed Areas of the scheme counted in the table (BDT_DienTich > 0 when the parameter
    exists), sorted by level, then code (natural order)."""
    out = []
    for a in scheme_areas(doc, scheme_id, level_id):
        p = a.LookupParameter(P_AREA)
        if p is not None and p.HasValue and p.AsDouble() <= 0:
            continue
        out.append(a)
    out.sort(key=lambda a: (_elev(a), natural_key(code_of(a)), iv(a.Id)))
    return out


def number_stt(doc, scheme_id):
    """BDT_STT = 1..n over the whole scheme; Areas out of the table get 0. Returns n."""
    rows = in_table(doc, scheme_id)
    ids = set()
    for i, a in enumerate(rows):
        p = a.LookupParameter(P_STT)
        if p is not None and not p.IsReadOnly and (not p.HasValue or p.AsInteger() != i + 1):
            p.Set(i + 1)
        ids.add(iv(a.Id))
    for a in scheme_areas(doc, scheme_id, None, placed=False):
        if iv(a.Id) in ids:
            continue
        try:
            if a.Area <= 0:          # "Not Placed": out of the schedule
                q = a.LookupParameter(P_AREA)
                if q is not None and not q.IsReadOnly and q.AsDouble() > 0:
                    q.Set(0.0)
            p = a.LookupParameter(P_STT)
            if p is not None and not p.IsReadOnly and p.HasValue and p.AsInteger() != 0:
                p.Set(0)
        except Exception:
            pass
    return len(rows)


def table_rows(doc, scheme_id, level_id=None):
    """[(stt, level name, code, name, m2)]."""
    out = []
    for i, a in enumerate(in_table(doc, scheme_id, level_id)):
        lv = u""
        try:
            lv = a.Level.Name if a.Level is not None else u""
        except Exception:
            pass
        out.append((i + 1, lv, code_of(a), area_name(a), a.Area * FT2))
    return out


# ---------------------------------------------------------------------------
# schedule
# ---------------------------------------------------------------------------
def _field(sd, doc, bip=None, name=None):
    for f in sd.GetSchedulableFields():
        try:
            if bip is not None and f.ParameterId == DB.ElementId(bip):
                return f
            if name is not None and f.GetName(doc) == name:
                return f
        except Exception:
            continue
    return None


def _build_schedule(doc, vs, digits=2):
    sd = vs.Definition
    sd.ClearSortGroupFields()
    sd.ClearFilters()
    sd.ClearFields()
    sd.IsItemized = True
    rows = [("stt", None, P_STT, u"STT"),
            ("level", DB.BuiltInParameter.ROOM_LEVEL_ID, None, u"TẦNG"),
            ("code", DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS, None, u"MÃ CĂN"),
            ("name", DB.BuiltInParameter.ROOM_NAME, None, u"TÊN"),
            ("area", DB.BuiltInParameter.ROOM_AREA, None, u"DIỆN TÍCH (m²)"),
            ("filter", None, P_AREA, None)]
    got = {}
    for key, bip, name, head in rows:
        f = _field(sd, doc, bip, name)
        if f is None:
            continue
        sf = sd.AddField(f)
        got[key] = sf
        if head:
            sf.ColumnHeading = head
    if "stt" in got:
        got["stt"].HorizontalAlignment = DB.ScheduleHorizontalAlignment.Center
    if "area" in got:
        sf = got["area"]
        sf.HorizontalAlignment = DB.ScheduleHorizontalAlignment.Right
        try:
            fo = DB.FormatOptions(DB.UnitTypeId.SquareMeters)
            fo.Accuracy = 10.0 ** (-int(digits))
            sf.SetFormatOptions(fo)
        except Exception:
            pass
        try:
            sf.DisplayType = DB.ScheduleFieldDisplayType.Totals
        except Exception:
            pass
    if "filter" in got:
        sf = got["filter"]
        sd.AddFilter(DB.ScheduleFilter(sf.FieldId, DB.ScheduleFilterType.GreaterThan, 0.0))
        sf.IsHidden = True
    if "stt" in got:
        sd.AddSortGroupField(DB.ScheduleSortGroupField(got["stt"].FieldId))
    sd.ShowGrandTotal = True
    sd.ShowGrandTotalTitle = True
    sd.ShowGrandTotalCount = False
    sd.GrandTotalTitle = u"TỔNG CỘNG"
    sd.ShowTitle = True
    sd.ShowHeaders = True


def ensure_schedule(doc, scheme_id, name, digits=2):
    """The area schedule of this scheme named `name`: made when missing, kept as is when it
    exists (the user may have changed column widths). Returns (view, made)."""
    names = set()
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewSchedule):
        names.add(v.Name)
        if v.IsTemplate or v.Name != name:
            continue
        try:
            if v.Definition.AreaSchemeId == scheme_id:
                return v, False
        except Exception:
            continue
    vs = DB.ViewSchedule.CreateSchedule(doc, DB.ElementId(DB.BuiltInCategory.OST_Areas), scheme_id)
    nm = name
    k = 2
    while nm in names:
        nm = u"%s - %d" % (name, k)
        k += 1
    vs.Name = nm
    _build_schedule(doc, vs, digits)
    return vs, True


# ---------------------------------------------------------------------------
# colour scheme + legend
# ---------------------------------------------------------------------------
def view_colour_scheme(doc, view):
    try:
        sid = view.GetColorFillSchemeId(DB.ElementId(DB.BuiltInCategory.OST_Areas))
    except Exception:
        return None
    if sid is None or sid == DB.ElementId.InvalidElementId:
        return None
    return doc.GetElement(sid)


def ensure_colours(doc, view, name, by="name"):
    """The view gets the colour scheme `name` of its area scheme (copy of one of that area
    scheme's colour schemes, filled by apartment Name or Number with pastel colours). A view
    that already has a colour scheme keeps it. Returns a note or None."""
    if view_colour_scheme(doc, view) is not None:
        return None
    cat = DB.ElementId(DB.BuiltInCategory.OST_Areas)
    asid = view.AreaScheme.Id
    mine = []
    for c in DB.FilteredElementCollector(doc).OfClass(DB.ColorFillScheme):
        try:
            if c.CategoryId == cat and c.AreaSchemeId == asid:
                mine.append(c)
        except Exception:
            pass
    s = None
    for c in mine:
        if c.Name == name:
            s = c
    made = False
    if s is None:
        if not mine:
            return u"no colour scheme of this area scheme to copy: set one in the view's Color Scheme"
        s = doc.GetElement(mine[0].Duplicate(name))
        bip = DB.BuiltInParameter.ROOM_NUMBER if by == "number" else DB.BuiltInParameter.ROOM_NAME
        if s.ParameterDefinition != DB.ElementId(bip):
            s.ParameterDefinition = DB.ElementId(bip)
        try:
            s.Title = name
        except Exception:
            pass
        made = True
    try:
        view.SetColorFillSchemeId(cat, s.Id)
    except Exception as e:
        return u"colour scheme not set (a view template locks it?): %s" % (u"%s" % e)[:80]
    if made:
        try:
            doc.Regenerate()
            for i, e in enumerate(list(s.GetEntries())):
                rgb = COLOURS[i % len(COLOURS)]
                e.Color = DB.Color(rgb[0], rgb[1], rgb[2])
                try:
                    s.UpdateEntry(e)
                except Exception:
                    pass
        except Exception:
            pass
    return None


def ensure_legend(doc, view):
    """A colour fill legend right of the plan when the view has a colour scheme and no legend."""
    if view_colour_scheme(doc, view) is None:
        return None
    cat = DB.ElementId(DB.BuiltInCategory.OST_Areas)
    for lg in DB.FilteredElementCollector(doc, view.Id).OfClass(DB.ColorFillLegend):
        try:
            if lg.CategoryId == cat:
                return None
        except Exception:
            return None
    xs, ys = [], []
    for a in scheme_areas(doc, view.AreaScheme.Id, view.GenLevel.Id):
        bb = a.get_BoundingBox(view)
        if bb is None:
            continue
        xs += [bb.Min.X, bb.Max.X]
        ys += [bb.Min.Y, bb.Max.Y]
    if not xs:
        return None
    sc = float(view.Scale or 100)
    zs = [view.Origin.Z, view.GenLevel.ProjectElevation, 0.0]
    if view.SketchPlane is not None:
        zs.insert(0, view.SketchPlane.GetPlane().Origin.Z)
    err = u""
    for z in zs:                              # the point must lie on the view plane
        try:
            DB.ColorFillLegend.Create(doc, view.Id, cat, DB.XYZ(max(xs) + 30.0 * MM * sc, max(ys), z))
            return None
        except Exception as e:
            err = (u"%s" % e)[:60]
    return u"colour legend not placed (%s)" % err


# ---------------------------------------------------------------------------
# area tags outside the apartment, with a leader (Acvn.BDT ViTriTag)
# ---------------------------------------------------------------------------
def tag_type(doc, views, wanted=u""):
    """AreaTagType: `wanted` by name -> the type most used in `views` (the hand plan first)
    -> M_Area Tag 2 -> the first one. None when the model has no area tag type."""
    types = {}
    for t in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_AreaTags).WhereElementIsElementType():
        types[type_name(t)] = t
    if not types:
        return None
    if wanted and wanted in types:
        return types[wanted]
    for v in views:
        if v is None:
            continue
        cnt = {}
        for t in DB.FilteredElementCollector(doc, v.Id).OfCategory(DB.BuiltInCategory.OST_AreaTags) \
                .WhereElementIsNotElementType():
            k = iv(t.GetTypeId())
            cnt[k] = cnt.get(k, 0) + 1
        if cnt:
            best = max(cnt.items(), key=lambda x: x[1])[0]
            for t in types.values():
                if iv(t.Id) == best:
                    return t
    for n in TAG_FALLBACK:
        if n in types:
            return types[n]
    return list(types.values())[0]


def tags_in_view(doc, view):
    """{area id: [AreaTag]} in the view."""
    out = {}
    for t in DB.FilteredElementCollector(doc, view.Id).OfCategory(DB.BuiltInCategory.OST_AreaTags) \
            .WhereElementIsNotElementType():
        try:
            if t.Area is not None:
                out.setdefault(iv(t.Area.Id), []).append(t)
        except Exception:
            pass
    return out


def _seg_hits_box(x0, y0, x1, y1, a):
    """Segment (x0, y0)-(x1, y1) meets the box a = (xmin, ymin, xmax, ymax) (Liang-Barsky)."""
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, x0 - a[0]), (dx, a[2] - x0), (-dy, y0 - a[1]), (dy, a[3] - y0)):
        if abs(p) < 1e-12:
            if q < 0:
                return False
            continue
        r = q / p
        if p < 0:
            if r > t1:
                return False
            t0 = max(t0, r)
        else:
            if r < t0:
                return False
            t1 = min(t1, r)
    return t0 <= t1


def _link_wall_segments(doc, level):
    """(x0, y0, x1, y1, half width) of the walls of loaded links crossing level + 1 m (feet)."""
    out = []
    z = level.ProjectElevation + 1000.0 * MM
    for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        try:
            ld = li.GetLinkDocument()
            if ld is None:
                continue
            T = li.GetTotalTransform()
            zl = T.Inverse.OfPoint(DB.XYZ(0, 0, z)).Z
            ws = list(DB.FilteredElementCollector(ld).OfClass(DB.Wall).WhereElementIsNotElementType())
        except Exception:
            continue
        for w in ws:
            try:
                bb = w.get_BoundingBox(None)
                if bb is None or not (bb.Min.Z <= zl <= bb.Max.Z):
                    continue
                c = w.Location.Curve
                a, b = T.OfPoint(c.GetEndPoint(0)), T.OfPoint(c.GetEndPoint(1))
                out.append((a.X, a.Y, b.X, b.Y, w.Width / 2.0))
            except Exception:
                pass
    return out


class TagPlacer(object):
    """Finds a spot for a tag OUTSIDE its apartment: the tag box over no Area of the scheme +
    level, over no other tag; fewest walls under it; over no stair / lift / shaft. Tries the top,
    bottom, right and left edges, a few spots along each (Acvn.BDT ViTriTag)."""

    def __init__(self, doc, view, gap_mm=8.0, into_mm=9.0, avoid=None):
        self.doc = doc
        self.view = view
        sc = float(view.Scale or 100)
        self.gap = gap_mm * MM * sc
        self.into = into_mm * MM * sc
        self.areas = []
        for a in scheme_areas(doc, view.AreaScheme.Id, view.GenLevel.Id):
            d = loops_ft(a)
            if d:
                self.areas.append(d)
        self.rooms = []
        lid = view.GenLevel.Id
        for r in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms).WhereElementIsNotElementType():
            try:
                if r.LevelId == lid and r.Area > 0:
                    d = loops_ft(r)
                    if d:
                        self.rooms.append(d)
            except Exception:
                pass
        self.walls = []
        for w in DB.FilteredElementCollector(doc, view.Id).OfClass(DB.Wall):
            try:
                ps = list(w.Location.Curve.Tessellate())
                hw = w.Width / 2.0
            except Exception:
                continue
            for i in range(len(ps) - 1):
                self.walls.append((ps[i].X, ps[i].Y, ps[i + 1].X, ps[i + 1].Y, hw))
        try:
            self.walls.extend(_link_wall_segments(doc, view.GenLevel))
        except Exception:
            pass
        self.no_go = []
        for bic in (DB.BuiltInCategory.OST_Stairs, DB.BuiltInCategory.OST_SpecialityEquipment,
                    DB.BuiltInCategory.OST_ShaftOpening, DB.BuiltInCategory.OST_MechanicalEquipment):
            for e in DB.FilteredElementCollector(doc, view.Id).OfCategory(bic).WhereElementIsNotElementType():
                bb = e.get_BoundingBox(view)
                if bb is not None:
                    self.no_go.append((bb.Min.X, bb.Min.Y, bb.Max.X, bb.Max.Y))
        words = avoid if avoid is not None else TAG_AVOID
        for e in DB.FilteredElementCollector(doc, view.Id).OfClass(DB.FamilyInstance):
            try:
                if not has_word(e.Symbol.FamilyName + u" " + type_name(e.Symbol), words):
                    continue
                bb = e.get_BoundingBox(view)
                if bb is not None:
                    self.no_go.append((bb.Min.X, bb.Min.Y, bb.Max.X, bb.Max.Y))
            except Exception:
                pass
        self.boxes = []
        for t in DB.FilteredElementCollector(doc, view.Id).OfCategory(DB.BuiltInCategory.OST_AreaTags) \
                .WhereElementIsNotElementType():
            k = self.box(t)
            if k:
                self.boxes.append(k)

    def box(self, t):
        bb = t.get_BoundingBox(self.view)
        if bb is None:
            return None
        return (bb.Min.X, bb.Min.Y, bb.Max.X, bb.Max.Y)

    def _probe(self, k):
        x0, y0, x1, y1 = k
        out = []
        for i in range(5):
            for j in range(3):
                out.append((x0 + (x1 - x0) * i / 4.0, y0 + (y1 - y0) * j / 2.0))
        return out

    def _over(self, k, regions):
        ps = self._probe(k)
        for d in regions:
            for p in ps:
                if in_region(p, d):
                    return True
        return False

    def _n_walls(self, k):
        n = 0
        for x0, y0, x1, y1, hw in self.walls:
            a = (k[0] - hw, k[1] - hw, k[2] + hw, k[3] + hw)
            if max(x0, x1) < a[0] or min(x0, x1) > a[2] or max(y0, y1) < a[1] or min(y0, y1) > a[3]:
                continue
            if _seg_hits_box(x0, y0, x1, y1, a):
                n += 1
        return n

    def _on_no_go(self, k):
        for q in self.no_go:
            if k[0] < q[2] and q[0] < k[2] and k[1] < q[3] and q[1] < k[3]:
                return True
        return False

    def _on_tag(self, k):
        m = 0.3 * self.gap
        for q in self.boxes:
            if k[0] - m < q[2] and q[0] - m < k[2] and k[1] - m < q[3] and q[1] - m < k[3]:
                return True
        return False

    def choose(self, lps, w, h, count_only=False):
        """lps: the apartment's loops (outer first). w, h: tag box size. Returns (box centre C,
        leader end E, edge normal n) or None; count_only: number of clean spots."""
        xs = [p[0] for p in lps[0]]
        ys = [p[1] for p in lps[0]]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        step = 100 * MM
        cands = []
        for n in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            for t in (0.5, 0.35, 0.65, 0.2, 0.8):
                if n[1] != 0:
                    u = x0 + (x1 - x0) * t
                    edge = y1 if n[1] > 0 else y0
                    deep = y1 - y0
                else:
                    u = y0 + (y1 - y0) * t
                    edge = x1 if n[0] > 0 else x0
                    deep = x1 - x0
                sgn = n[1] if n[1] else n[0]
                s = 0.0
                s_in = None
                while s < deep / 2.0:
                    v = edge - s * sgn
                    p = (u, v) if n[1] else (v, u)
                    if in_region(p, lps):
                        s_in = s
                        break
                    s += step
                if s_in is None:
                    continue
                s_end = s_in + self.into
                v = edge - s_end * sgn
                if not in_region((u, v) if n[1] else (v, u), lps):
                    s_end = s_in + 0.5 * self.into
                    v = edge - s_end * sgn
                    if not in_region((u, v) if n[1] else (v, u), lps):
                        continue
                E = (u, v) if n[1] else (v, u)
                vm = edge - s_in * sgn
                M = (u, vm) if n[1] else (vm, u)
                if n[1]:
                    Cc = (M[0], M[1] + n[1] * (self.gap + h / 2.0))
                else:
                    Cc = (M[0] + n[0] * (self.gap + w / 2.0), M[1])
                k = (Cc[0] - w / 2.0, Cc[1] - h / 2.0, Cc[0] + w / 2.0, Cc[1] + h / 2.0)
                if self._over(k, self.areas) or (not count_only and self._on_tag(k)):
                    continue
                mid = ((M[0] + Cc[0]) / 2.0, (M[1] + Cc[1]) / 2.0)
                bad = False
                for d in self.areas:
                    if in_region(mid, d):
                        bad = True
                        break
                if bad:
                    continue
                rank = 2 * self._n_walls(k) + (1 if self._over(k, self.rooms) else 0)
                if self._on_no_go(k):
                    rank += 100
                cands.append((rank, len(cands), Cc, E, n, k))
        if count_only:
            c = 0
            for x in cands:
                if x[0] == 0:
                    c += 1
            return c
        if not cands:
            return None
        cands.sort(key=lambda x: (x[0], x[1]))
        rank, _i, Cc, E, n, k = cands[0]
        self.boxes.append(k)
        return Cc, E, n


def tag_size(doc, view, area, ttype):
    """(w, h) of a tag box of this type: a temporary tag is placed, measured and deleted."""
    lp = area.Location.Point if area.Location else None
    if lp is None:
        return None
    try:
        t = doc.Create.NewAreaTag(view, area, DB.UV(lp.X, lp.Y))
        if ttype is not None and t.GetTypeId() != ttype.Id:
            t.ChangeTypeId(ttype.Id)
        t.HasLeader = False
        doc.Regenerate()
        bb = t.get_BoundingBox(view)
        doc.Delete(t.Id)
    except Exception:
        return None
    if bb is None:
        return None
    return bb.Max.X - bb.Min.X, bb.Max.Y - bb.Min.Y


def place_tag(doc, view, area, ttype, placer, warn):
    """Area tag of this Area: outside with a straight leader when `placer` finds a spot, else at
    the Area's point. Returns the tag or None. API notes (Acvn.BDT): a new tag's TagHeadPosition
    reads (0, 0) until the leader is on, and setting LeaderEnd always fails -> the tag is made AT
    the leader end, the leader switched on, then the head moved out."""
    lp = area.Location.Point if area.Location else None
    if lp is None:
        return None
    try:
        t = doc.Create.NewAreaTag(view, area, DB.UV(lp.X, lp.Y))
    except Exception:
        return None
    if t is None:
        return None
    try:
        if ttype is not None and t.GetTypeId() != ttype.Id:
            t.ChangeTypeId(ttype.Id)
        t.HasLeader = False
        doc.Regenerate()
    except Exception:
        pass
    if placer is None:
        return t
    lps = loops_ft(area)
    k0 = placer.box(t) if lps else None
    if k0 is None:
        return t
    w, h = k0[2] - k0[0], k0[3] - k0[1]
    h0 = t.Location.Point
    off = (h0.X - (k0[0] + k0[2]) / 2.0, h0.Y - (k0[1] + k0[3]) / 2.0)
    r = placer.choose(lps, w, h)
    if r is None:
        warn(u"no free spot outside: tag left in the middle")
        return t
    Cc, E, n = r
    try:
        t2 = doc.Create.NewAreaTag(view, area, DB.UV(E[0], E[1]))
    except Exception as e:
        warn(u"tag not placed at the leader end (%s)" % (u"%s" % e)[:40])
        return t
    doc.Delete(t.Id)
    t = t2
    try:
        if ttype is not None and t.GetTypeId() != ttype.Id:
            t.ChangeTypeId(ttype.Id)
        t.HasLeader = True
        doc.Regenerate()
        z = t.LeaderEnd.Z
        t.TagHeadPosition = DB.XYZ(Cc[0] + off[0], Cc[1] + off[1], z)
        doc.Regenerate()
        if n[1]:
            t.LeaderElbow = DB.XYZ(E[0], (E[1] + Cc[1] - n[1] * h / 2.0) / 2.0, z)
        else:
            t.LeaderElbow = DB.XYZ((E[0] + Cc[0] - n[0] * w / 2.0) / 2.0, E[1], z)
        doc.Regenerate()
    except Exception as e:
        warn(u"leader not set (%s)" % (u"%s" % e)[:50])
    return t


def tag_areas(doc, view, areas, ttype, outside=True, gap_mm=8.0, into_mm=9.0, warn_of=None):
    """Tags every Area of `areas` that has no tag in the view yet (tags already there are kept:
    the user may have moved them). Apartments with fewest clean spots go first. Returns n."""
    tagged = tags_in_view(doc, view)
    todo = []
    for a in areas:
        if a.Area > 0 and iv(a.Id) not in tagged:
            todo.append(a)
    if not todo or ttype is None:
        return 0
    placer = None
    if outside:
        placer = TagPlacer(doc, view, gap_mm, into_mm)
        wh = tag_size(doc, view, todo[0], ttype)
        if wh is not None and len(todo) > 1:
            order = []
            for i, a in enumerate(todo):
                lps = loops_ft(a)
                order.append((placer.choose(lps, wh[0], wh[1], True) if lps else 99, i, a))
            order.sort(key=lambda x: (x[0], x[1]))
            todo = [x[2] for x in order]
    n = 0
    for a in todo:
        warn = warn_of(a) if warn_of is not None else (lambda s: None)
        if place_tag(doc, view, a, ttype, placer, warn) is not None:
            n += 1
    return n


# ---------------------------------------------------------------------------
# find / delete an apartment
# ---------------------------------------------------------------------------
CAT_LINES = None


def _line_cat():
    return iv(DB.ElementId(DB.BuiltInCategory.OST_AreaSchemeLines))


def lines_of(doc, area):
    """Ids of the area boundary lines around this Area."""
    ids = set()
    cat = _line_cat()
    try:
        for lp in area.GetBoundarySegments(DB.SpatialElementBoundaryOptions()):
            for s in lp:
                e = doc.GetElement(s.ElementId)
                if e is not None and e.Category is not None and iv(e.Category.Id) == cat:
                    ids.add(iv(s.ElementId))
    except Exception:
        pass
    return ids


def lines_in_view(doc, view):
    out = []
    for e in DB.FilteredElementCollector(doc, view.Id).OfCategory(DB.BuiltInCategory.OST_AreaSchemeLines) \
            .WhereElementIsNotElementType():
        out.append(e)
    return out


def area_at(areas, pt):
    """The Area of the list holding the point (x, y) feet, else None."""
    for a in areas:
        if a.Area <= 0:
            continue
        lps = loops_ft(a)
        if lps and in_region(pt, lps):
            return a
    return None


def delete_apartments(doc, view, areas):
    """Deletes the Areas (their tags go with them) and the boundary lines around them that bound
    no other Area, plus loose lines lying inside them. Returns (lines, areas) deleted."""
    from System.Collections.Generic import List
    others = set()
    gone = set(iv(a.Id) for a in areas)
    for a in scheme_areas(doc, view.AreaScheme.Id, view.GenLevel.Id):
        if iv(a.Id) not in gone:
            others |= lines_of(doc, a)
    kill = set()
    regions = []
    for a in areas:
        kill |= lines_of(doc, a)
        lps = loops_ft(a)
        if lps:
            regions.append(lps)
    for e in lines_in_view(doc, view):         # bits left inside (short pieces Revit doesn't use)
        try:
            c = e.GeometryCurve
            m = c.Evaluate(0.5, True)
        except Exception:
            continue
        for lps in regions:
            if in_region((m.X, m.Y), lps):
                kill.add(iv(e.Id))
                break
    kill -= others
    n_l = len(kill)
    ids = List[DB.ElementId]()
    for i in kill:
        ids.Add(eid(i))
    for a in areas:
        ids.Add(a.Id)
    if ids.Count:
        doc.Delete(ids)
    return n_l, len(areas)


# ---------------------------------------------------------------------------
# pick highlight (Acvn.BDT ToSang): orange filled regions inside a TransactionGroup that is
# rolled back at the end -> the model is unchanged and no Undo step is left
# ---------------------------------------------------------------------------
_NO_WARN = []


def _no_warnings():
    """A failures preprocessor that drops warnings (temporary regions over walls ...). Made on
    first use: a .NET interface subclass at import time breaks CPython (pythonnet) reloads."""
    if _NO_WARN:
        return _NO_WARN[0]()

    class _NoWarnings(DB.IFailuresPreprocessor):
        __namespace__ = "AVTools.DienTich"

        def PreprocessFailures(self, fa):
            try:
                for f in fa.GetFailureMessages():
                    if f.GetSeverity() == DB.FailureSeverity.Warning:
                        fa.DeleteWarning(f)
            except Exception:
                pass
            return DB.FailureProcessingResult.Continue
    _NO_WARN.append(_NoWarnings)
    return _NoWarnings()


class Highlighter(object):
    COLOUR = (255, 140, 0)

    def __init__(self, doc, view):
        self.doc = doc
        self.view = view
        self.z = view.GenLevel.Elevation if view.GenLevel is not None else 0.0
        self.regions = {}
        self.ftype = None
        self.group = DB.TransactionGroup(doc, "AV highlight (temporary)")
        self.group.Start()

    def _tx(self, fn):
        t = DB.Transaction(self.doc, "AV highlight")
        fho = t.GetFailureHandlingOptions()
        fho.SetClearAfterRollback(True)
        try:
            fho.SetFailuresPreprocessor(_no_warnings())
        except Exception:
            pass
        t.SetFailureHandlingOptions(fho)
        t.Start()
        try:
            r = fn()
            t.Commit()
            return r
        except Exception:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
            return None

    def _type(self):
        if self.ftype is not None:
            return self.ftype
        base = DB.FilteredElementCollector(self.doc).OfClass(DB.FilledRegionType).FirstElement()
        k = base.Duplicate(u"AV highlight (temporary)")
        for fp in DB.FilteredElementCollector(self.doc).OfClass(DB.FillPatternElement):
            try:
                pt = fp.GetFillPattern()
                if pt.IsSolidFill and pt.Target == DB.FillPatternTarget.Drafting:
                    k.ForegroundPatternId = fp.Id
                    break
            except Exception:
                pass
        k.ForegroundPatternColor = DB.Color(self.COLOUR[0], self.COLOUR[1], self.COLOUR[2])
        try:
            k.BackgroundPatternId = DB.ElementId.InvalidElementId
        except Exception:
            pass
        k.IsMasking = False
        self.ftype = k
        return k

    def on(self, key, loops_mm):
        def fn():
            from System.Collections.Generic import List
            ls = List[DB.CurveLoop]()
            for lp in loops_mm:
                pts = kp.dedupe(lp, 2.0)
                if len(pts) < 3 or abs(kp.signed_area(pts)) < 50000.0:
                    continue
                cl = DB.CurveLoop()
                n = len(pts)
                for i in range(n):
                    a, b = pts[i], pts[(i + 1) % n]
                    cl.Append(DB.Line.CreateBound(DB.XYZ(a[0] / FT, a[1] / FT, self.z),
                                                  DB.XYZ(b[0] / FT, b[1] / FT, self.z)))
                ls.Add(cl)
            if not ls.Count:
                return None
            fr = DB.FilledRegion.Create(self.doc, self._type().Id, self.view.Id, ls)
            try:
                ogs = DB.OverrideGraphicSettings()
                ogs.SetSurfaceTransparency(40)
                self.view.SetElementOverrides(fr.Id, ogs)
            except Exception:
                pass
            self.regions[key] = fr.Id
            return fr.Id
        r = self._tx(fn)
        self._refresh()
        return r

    def off(self, key):
        i = self.regions.pop(key, None)
        if i is not None:
            self._tx(lambda: self.doc.Delete(i))
            self._refresh()

    def _refresh(self):
        try:
            self.doc.Regenerate()
        except Exception:
            pass

    def done(self):
        try:
            if self.group.HasStarted() and not self.group.HasEnded():
                self.group.RollBack()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# all finishing in one call (engine run / update)
# ---------------------------------------------------------------------------
def finish(doc, view, areas, o, notes, src_view=None, note_of=None):
    """After the Areas are drawn (inside a Transaction): BDT_ values, tags, colours + legend,
    STT, schedule. Each part is guarded: a failure becomes a note, the Areas stay.
    Returns {"params", "tags", "schedule", "colours"}."""
    out = {"params": [], "tags": 0, "schedule": u"", "colours": False}
    if o.get("bdt_params", True):
        try:
            out["params"] = ensure_params(doc)
            doc.Regenerate()
            for a in areas:
                set_values(a, note_of(a) if note_of is not None else None)
        except Exception as e:
            notes.append(u"BDT_ parameters: %s" % e)
    if o.get("area_tags", True):
        try:
            tt = tag_type(doc, [view, src_view], o.get("tag_type") or u"")
            if tt is None:
                notes.append(u"no area tag type in the model: no tags")
            else:
                def warn_of(a):
                    lbl = code_of(a)
                    return lambda s: notes.append(u"%s: %s" % (lbl, s))
                out["tags"] = tag_areas(doc, view, areas, tt, bool(o.get("tag_outside", True)),
                                        float(o.get("tag_gap_mm", 8.0)), float(o.get("tag_into_mm", 9.0)), warn_of)
        except Exception as e:
            notes.append(u"area tags: %s" % e)
    if o.get("colours", True):
        try:
            s = ensure_colours(doc, view, o.get("colour_scheme") or u"AV_DT THONG THUY", o.get("colour_by") or "name")
            if s:
                notes.append(s)
            else:
                out["colours"] = True
                if o.get("legend", True):
                    doc.Regenerate()
                    s = ensure_legend(doc, view)
                    if s:
                        notes.append(s)
        except Exception as e:
            notes.append(u"colours: %s" % e)
    try:
        if o.get("bdt_params", True):
            number_stt(doc, view.AreaScheme.Id)
        if o.get("schedule", True):
            vs, made = ensure_schedule(doc, view.AreaScheme.Id, o.get("schedule_name") or u"BẢNG THỐNG KÊ DIỆN TÍCH")
            out["schedule"] = vs.Name
    except Exception as e:
        notes.append(u"schedule: %s" % e)
    return out
