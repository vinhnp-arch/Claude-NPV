# -*- coding: utf-8 -*-
"""skv_common.py - shared helpers for son ke vach in Revit (pyRevit agent, CPython 3). Read-only helpers.

Same ideas as 08_room-finishes\\finishes_common.py (norm, write_csv, numbered run folders), re-written here
because that module is bound to the 08 folder (imports room_rules, writes its runs there).
Units: Revit stores feet; every CSV the parking-arrows engine reads/writes is in model millimetres.
"""
import io, os, re, csv, math, fnmatch, unicodedata
from pyrevit.api import DB

FT = 304.8                 # mm per foot
MM = 1.0 / FT              # feet per mm
HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = r"E:\AI\.claude\skills\parking-arrows\tools"     # rules engine, called read-only
TAG = u"AV_SKV Ham %s"                                      # Comments tag on every placed element

# Revit detail-line styles for the "lines" input path (created in the copy by 02_place_markings if missing).
# Naming follows the observed AV.<Name> line-style pattern (itself Can xac nhan lai in 04_graphics\README.md).
STYLE_CL = u"AV.SKV Tim Đường"          # aisle centreline   (CAD: A-Line)
STYLE_EDGE = u"AV.SKV Biên Đường"       # aisle boundary     (CAD: A-line2)
STYLE_RAMP = u"AV.SKV Đường Dốc"        # ramp outline       (CAD: *RAMP*,*DOC*)
STYLE_CW = u"AV.SKV Vạch Qua Đường"     # crosswalk axis, one line from one boundary to the other


# ---------------------------------------------------------------- text / files
def norm(text):
    """lower-case, no accents (đ -> d), no spaces/punctuation"""
    if not text:
        return ""
    text = text.replace(u"đ", "d").replace(u"Đ", "D")
    text = unicodedata.normalize("NFD", text)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]", "", text.lower())


def match_any(name, patterns):
    """case-insensitive wildcard match against 'A,B,*C*' (full layer name)"""
    if not name or not patterns:
        return False
    n = name.lower()
    return any(fnmatch.fnmatchcase(n, p.strip().lower()) for p in patterns.split(",") if p.strip())


def new_run_folder(doc, step, root=None):
    """next NN_<model>_<step> folder under root (default: this folder). Never reuses one."""
    root = root or HERE
    nums = [int(d[:2]) for d in os.listdir(root) if re.match(r"^\d\d_", d) and os.path.isdir(os.path.join(root, d))]
    nn = (max(nums) + 1) if nums else 1
    model = re.sub(r'[\\/:*?"<>|\s]+', "-", doc.Title or "model").strip("-")
    folder = os.path.join(root, "%02d_%s_%s" % (nn, model, step))
    os.makedirs(folder)
    return folder


def write_csv(path, rows, fields, bom=False):
    """engine CSVs: plain UTF-8, no BOM (PowerShell Import-Csv and the LISP-era format); reports: bom=True"""
    with io.open(path, "w", encoding="utf-8-sig" if bom else "utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(fields)
        for r in rows:
            w.writerow([r.get(k, "") if isinstance(r, dict) else r[i] for i, k in enumerate(fields)])


def read_csv(path):
    if not os.path.exists(path):
        return []
    with io.open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write_text(path, lines):
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(u"\n".join(lines) + u"\n")


# ---------------------------------------------------------------- Revit lookups
def level_by_name(doc, name):
    for l in DB.FilteredElementCollector(doc).OfClass(DB.Level):
        if l.Name == name or norm(l.Name) == norm(name):
            return l
    return None


def type_name(elem_type):
    p = elem_type.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
    return p.AsString() if p else elem_type.Name


def comments(elem):
    p = elem.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
    return (p.AsString() or "") if p else ""


def tagged(doc, level, tag_prefix):
    """elements on `level` whose Comments start with tag_prefix (re-run guard)"""
    out = []
    for cat in (DB.BuiltInCategory.OST_Parking, DB.BuiltInCategory.OST_Floors):
        for e in DB.FilteredElementCollector(doc).OfCategory(cat).WhereElementIsNotElementType():
            if e.LevelId == level.Id and comments(e).startswith(tag_prefix):
                out.append(e.Id.Value)
    return out


def ensure_line_styles(doc):
    """Create the AV.SKV detail-line styles under Lines if missing. MODIFIES: call inside an open transaction.
    Colours only help to tell them apart on screen (not a standard): centreline ochre, boundary green, ramp blue,
    crosswalk magenta. Returns the names created."""
    made = []
    lines = doc.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Lines)
    have = set(norm(c.Name) for c in lines.SubCategories)
    for name, rgb in ((STYLE_CL, (187, 150, 2)), (STYLE_EDGE, (0, 160, 0)), (STYLE_RAMP, (0, 0, 255)), (STYLE_CW, (200, 0, 200))):
        if norm(name) in have:
            continue
        sc = doc.Settings.Categories.NewSubcategory(lines, name)
        sc.LineColor = DB.Color(rgb[0], rgb[1], rgb[2])
        sc.SetLineWeight(1, DB.GraphicsStyleType.Projection)
        made.append(name)
    return made


# ---------------------------------------------------------------- geometry (mm, 2D)
def xy(p):
    """XYZ (feet) -> (x, y) mm"""
    return (p.X * FT, p.Y * FT)


def bulge_of_arc(arc):
    """Revit Arc -> (a, b, bulge) in mm, bulge = tan(sweep/4), + = counter-clockwise a -> b (LISP PATHEXPORT)"""
    a, b = arc.GetEndPoint(0), arc.GetEndPoint(1)
    sweep = arc.GetEndParameter(1) - arc.GetEndParameter(0)
    bu = math.tan(abs(sweep) / 4.0)
    if arc.Normal.Z < 0:
        bu = -bu
    return xy(a), xy(b), bu


def chords(curve, max_deg=10.0):
    """any curve -> list of (x, y) mm points; arcs split into chords of at most max_deg (LISP CLEXPORT ~10 deg)"""
    if isinstance(curve, DB.Line):
        return [xy(curve.GetEndPoint(0)), xy(curve.GetEndPoint(1))]
    if isinstance(curve, DB.Arc):
        if not curve.IsBound:
            n = 36
            c, r = curve.Center, curve.Radius
            return [(c.X * FT + r * FT * math.cos(2 * math.pi * i / n), c.Y * FT + r * FT * math.sin(2 * math.pi * i / n)) for i in range(n + 1)]
        p0, p1 = curve.GetEndParameter(0), curve.GetEndParameter(1)
        n = max(1, int(math.ceil(abs(math.degrees(p1 - p0)) / max_deg - 1e-9)))
        return [xy(curve.Evaluate(p0 + (p1 - p0) * i / n, False)) for i in range(n + 1)]
    try:
        return [xy(p) for p in curve.Tessellate()]
    except Exception:
        return []


def arc_from_bulge(a, b, bulge):
    """(a, b) mm + bulge -> (centre, radius, start angle, end angle) with the arc running CCW from start to end"""
    th = 4.0 * math.atan(abs(bulge))
    d = math.hypot(b[0] - a[0], b[1] - a[1])
    r = d / (2.0 * math.sin(th / 2.0))
    mx, my = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
    ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
    s = 1.0 if bulge > 0 else -1.0
    h = r * math.cos(th / 2.0)
    cx, cy = mx - s * uy * h, my + s * ux * h
    return (cx, cy), r


def seg_point(a, b, bulge, t):
    """point at fraction t (0..1) along a straight or bulged segment (mm)"""
    if abs(bulge) < 1e-9:
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    (cx, cy), r = arc_from_bulge(a, b, bulge)
    a0 = math.atan2(a[1] - cy, a[0] - cx)
    th = 4.0 * math.atan(bulge)               # signed sweep
    ang = a0 + th * t
    return (cx + r * math.cos(ang), cy + r * math.sin(ang))


def seg_length(a, b, bulge):
    d = math.hypot(b[0] - a[0], b[1] - a[1])
    if abs(bulge) < 1e-9:
        return d
    th = 4.0 * math.atan(abs(bulge))
    return th * d / (2.0 * math.sin(th / 2.0))
