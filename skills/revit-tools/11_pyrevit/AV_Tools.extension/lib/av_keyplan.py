# -*- coding: utf-8 -*-
"""
Keyplan  (2D keyplans in Legend views) - shared logic
=====================================================
Used by:
  - the pyRevit button  NPV_Tool > Views > Keyplan  (IronPython 2.7, later)
  - agent runs through  revit-tools/15_keyplan/01_keyplan.py  (CPython 3)
so keep it Python 2/3 compatible (no f-strings).

Each keyplan row reads ONE source and draws it as plain 2D lines in a Legend view:
  * source "model": a level of the open model or of a loaded link. Walls (thickened),
    floors and columns of that level are joined into one shape; its outer outline
    (plus big voids, when the level has floors) is kept.
  * source "dwg":   a .dwg file on disk. It is imported for a moment into a temporary
    drafting view (only the chosen layers), its lines are read, and the import is
    rolled back, so nothing of the DWG stays in the model. The lines of the outline
    layers (default A-WALL, A-COLUMN) are thickened and joined the same way.
Then: gaps closed (every piece is grown by `gap_mm`, joined, and shrunk back),
outline simplified (Douglas-Peucker, `tol_mm`), grid lines + names added, and
everything is drawn as detail lines / text notes in a NEW legend view (a copy of the
emptiest existing legend, since the API can't make a blank one).

MODIFIES THE MODEL only in run(..., preview_only=False): new legend views with detail
lines, circles and texts, inside one TransactionGroup "AV Keyplan" (one Ctrl+Z).
"update": True replaces the lines of an existing legend of that name (only elements
this tool drew, tagged with the AV_Keyplan extensible-storage schema; detail lines have no
Comments parameter). Anything else in that legend is kept.
Never touches other views or elements.

Geometry helpers work on (x, y) tuples in mm and can be tested without Revit.
"""
import math
import time

try:
    from pyrevit.api import DB
except ImportError:
    try:
        from pyrevit import DB
    except ImportError:          # offline geometry tests
        DB = None

FT = 304.8  # mm per internal foot
VERSION = "0.4"   # 0.4: source "view" (copy a set-up plan view as lines)
_V03 = "0.3"  # 0.2: the legend remembers where its drawing sits (set_origin / keyplan_info)
#                   0.3: grids on top of each other drawn once; mark_sheet (callout boxes on a sheet)
MARK = u"AV_KEYPLAN"

SCALES = [100, 150, 200, 250, 300, 400, 500, 600, 750, 1000, 1250, 1500, 2000, 2500, 5000]

DEFAULTS = {
    "lang": "en",
    "rows": [],                  # list of keyplan rows, see ROW_DEFAULTS
    "preview_only": False,       # True = read only, return outlines (no legend made)
    "gap_mm": 1000.0,            # gaps narrower than ~2 x this are closed (P5 T7: 600 left a corridor-end notch, 1500 bumpy)
    "tol_mm": 300.0,             # outline simplification tolerance
    "min_part_m2": 10.0,         # separate pieces smaller than this are dropped
    "voids": False,              # show inner voids (atriums); off: lift shafts read as voids on P5
    "min_void_m2": 20.0,         # inner voids smaller than this are filled
    "min_floor_m2": 1.0,         # floors smaller than this are ignored (model source)
    "scale": 0,                  # 1:scale; 0 = smallest of SCALES that fits fit_w/h_mm
    "fit_w_mm": 150.0,
    "fit_h_mm": 120.0,
    "outline_style": u"A-line1",               # like the existing KEY legends
    "grid_style": u"AV.Nét Trục Định Vị.W1",
    "bubble_style": u"A-line1",
    "text_type": u"AV_Text 2.5mm_Arial 0.8",   # R2: width 0.80
    "grids": True,
    "bubbles": "top_left",       # top_left | bottom_right | both | none
    "bubble_mm": 5.0,            # bubble diameter on paper
    "grid_ext_mm": 6.0,          # grid line beyond the outline, on paper
    "update": False,             # True = redraw an existing legend of the same name
    # detail layers (per row: apartments / cores / lobbies / detail_layers)
    "apt_style": u"A-line2",     # apartment outlines
    "core_style": u"A-line1",    # lift shafts (box + X) and stairs
    "lobby_style": u"A-line2",   # lobby outline when no fill is chosen
    "lobby_fill": u"",           # filled region type for lobbies; "" = outline only
    "detail_style": u"A-line2",  # DWG detail layers
    "column_style": u"A-Column", # columns
    "wall_style": u"A-Wall",     # inner walls (centre lines)
    "ramp_style": u"A-line2",    # ramps
    "overlay_style": u"AV.Nét Khuất.W1",  # outlines of other levels (dashed)
    "lift_cross": True,          # X inside each lift shaft
    "square": True,              # square up mostly-orthogonal outlines (jogs filled outward)
    "square_tol_mm": 1200.0,     # outline: jogs shallower than this vanish (user 2026-10-29: outline janky)
    "apt_square_tol_mm": 800.0,  # apartments: wall notches shallower than this vanish
    "lobby_reach_mm": 3000.0,    # lobby mode: common area within this distance of a lift / stair box
}

ROW_DEFAULTS = {
    "name": u"",                 # legend name, e.g. "KEYPLAN TẦNG HẦM" (Cần xác nhận lại)
    "source": "model",           # model | dwg
    # model source
    "link": "",                  # "" = host model; else (part of) the link instance / document name
    "level": "",                 # level name in that document
    # view source (v0.4): name of a plan view to copy as lines
    "view": "",
    # dwg source
    "dwg_path": "",
    "outline_layers": [u"A-WALL", u"A-COLUMN"],
    "grid_layers": [u"A-AXIS"],
    "dwg_unit": "mm",            # mm | m | cm | default (the DWG's own unit)
    "min_grid_m": 10.0,          # DWG axis lines shorter than this are not grids
    "grid_names": "auto",        # dwg: auto | model (match model grids) | none
    # more detail (model source)
    "apartments": False,         # outline of each apartment, from an area plan
    "area_plan": "",             # area plan name on that level ("" = the one with the most placed areas, fewest copies)
    "apt_label": "number",       # number (tail of the code, e.g. 03) | code (Comments) | name | none
    "cores": False,              # lift shafts (box + X) and stairs (outline of runs + landings)
    "lobbies": False,            # lift / stair lobbies = floor left after the apartments, pieces holding a lift or stair
    "ramps": False,              # ramp elements + sloped floors
    "walls": False,              # inner walls as centre lines (outline walls skipped)
    "columns": False,            # every column as a box
    "overlays": [],              # other levels whose outline (all files) is drawn dashed, e.g. building above
    "lobby_mode": "lobby",       # lobby (common area within lobby_reach_mm of a lift / stair) | common (all of it)
    # more detail (dwg source)
    "detail_layers": [],         # layers drawn as they are (e.g. apartment boundaries)
}

# ---------------------------------------------------------------------------
# Texts
# ---------------------------------------------------------------------------
TXT = {
    "en": {
        "no_rows": u"No keyplan to make: add at least one row.",
        "no_name": u"Row %d has no legend name.",
        "name_twice": u"The legend name '%s' is used by two rows.",
        "no_link": u"Row '%s': no loaded link matches '%s'.",
        "link_unloaded": u"Row '%s': link '%s' is not loaded; load it in Manage Links first.",
        "no_level": u"Row '%s': level '%s' not found in %s.",
        "no_dwg": u"Row '%s': DWG file not found: %s",
        "dwg_import": u"Row '%s': Revit could not import the DWG (%s).",
        "nothing": u"Row '%s': nothing to draw (no walls / floors / lines found).",
        "no_legend": u"The model has no legend view to copy. Make one empty legend (View > Legends > Legend), then run again.",
        "legend_dirty": u"Row '%s': the copied legend was not empty; its %d copied items were removed from the NEW legend only.",
        "exists": u"Row '%s': a legend with this name exists; made '%s' instead (tick 'update' to redraw it).",
        "updated": u"Row '%s': existing legend redrawn (%d old lines / texts replaced).",
        "union_fail": u"Row '%s': %d pieces could not be joined and were left out.",
        "no_voids": u"Row '%s': no floors on this level, so inner voids are not shown (rooms would look like voids).",
        "big_scale": u"Row '%s': the outline needs 1:%d to fit %d x %d mm.",
        "style_missing": u"Line style '%s' not found; used '%s'.",
        "text_missing": u"Text type '%s' not found; used '%s'.",
        "grid_names_auto": u"Row '%s': DWG texts can't be read through the API; grid names were numbered automatically (1, 2, 3 ... left to right / A, B, C ... bottom to top). Cần xác nhận lại.",
        "grid_names_model": u"Row '%s': %d of %d DWG grids were named after model grids.",
        "offset_fail": u"Row '%s': a loop could not be shrunk back; it is drawn %d mm too big.",
        "failed": u"Row '%s' failed: %s",
        "no_area_plan": u"Row '%s': no area plan with apartments on this level; apartments left out.",
        "apts_off": u"Row '%s': %d area(s) of '%s' lie away from the building (a copy drawn elsewhere?) and were left out.",
        "no_cores": u"Row '%s': no lift or stair found on this level.",
        "no_lobby": u"Row '%s': lobbies need the apartments and at least one lift or stair; none drawn.",
        "lobby_fail": u"Row '%s': the lobbies could not be worked out (%s).",
        "fill_missing": u"Filled region type '%s' not found; lobbies drawn as outlines.",
        "no_view": u"Row '%s': plan view '%s' not found.",
        "mk_not_saved": u"Revit did not keep the marks (transaction %s). See the notes for Revit's message.",
        "mk_gone": u"%d of %d mark items were removed again right after the run (by Revit or another add-in). Cần xác nhận lại.",
        "mk_no_sheet": u"Open a sheet first (the marks go on the sheet).",
        "mk_no_kp": u"Sheet %s has no keyplan legend made by this tool. Place one on the sheet first.",
        "mk_no_plan": u"Sheet %s has no plan or callout view with a crop box to mark.",
        "mk_old": u"Keyplan '%s' was made by an older version and doesn't know its position: redraw it once (tick 'update').",
        "mk_dwg": u"Keyplan '%s' was made from a DWG; its position can't be matched to the model, so it isn't marked.",
        "mk_nocrop": u"View '%s' has no crop box, so it has no area to mark.",
        "mk_guess": u"No keyplan on the sheet matches the level of '%s'; marked on '%s'. Cần xác nhận lại.",
        "grids_merged": u"Row '%s': %d grid(s) lying on top of another were drawn once: %s",
    },
    "vi": {
        "no_rows": u"Chưa có keyplan nào để tạo: thêm ít nhất một dòng.",
        "no_name": u"Dòng %d chưa có tên legend.",
        "name_twice": u"Tên legend '%s' bị dùng ở hai dòng.",
        "no_link": u"Dòng '%s': không có link nào đang mở khớp với '%s'.",
        "link_unloaded": u"Dòng '%s': link '%s' chưa được load; hãy load trong Manage Links trước.",
        "no_level": u"Dòng '%s': không tìm thấy tầng '%s' trong %s.",
        "no_dwg": u"Dòng '%s': không tìm thấy file DWG: %s",
        "dwg_import": u"Dòng '%s': Revit không import được DWG (%s).",
        "nothing": u"Dòng '%s': không có gì để vẽ (không có tường / sàn / nét).",
        "no_legend": u"Mô hình chưa có legend nào để sao chép. Hãy tạo một legend trống (View > Legends > Legend) rồi chạy lại.",
        "legend_dirty": u"Dòng '%s': legend sao chép không trống; đã xoá %d đối tượng sao chép trong legend MỚI.",
        "exists": u"Dòng '%s': đã có legend tên này; đã tạo '%s' (chọn 'cập nhật' để vẽ lại legend cũ).",
        "updated": u"Dòng '%s': đã vẽ lại legend có sẵn (thay %d nét / chữ cũ).",
        "union_fail": u"Dòng '%s': %d phần không ghép được nên bị bỏ qua.",
        "no_voids": u"Dòng '%s': tầng này không có sàn nên không hiện lỗ thông tầng (phòng sẽ trông như lỗ).",
        "big_scale": u"Dòng '%s': đường bao cần tỉ lệ 1:%d mới vừa %d x %d mm.",
        "style_missing": u"Không có kiểu nét '%s'; đã dùng '%s'.",
        "text_missing": u"Không có kiểu chữ '%s'; đã dùng '%s'.",
        "grid_names_auto": u"Dòng '%s': API không đọc được chữ trong DWG; tên trục được đánh tự động (1, 2, 3 ... trái sang phải / A, B, C ... dưới lên trên). Cần xác nhận lại.",
        "grid_names_model": u"Dòng '%s': %d / %d trục DWG được đặt tên theo trục trong mô hình.",
        "offset_fail": u"Dòng '%s': một vòng bao không thu lại được; vẽ to hơn %d mm.",
        "failed": u"Dòng '%s' lỗi: %s",
        "no_area_plan": u"Dòng '%s': tầng này không có mặt bằng diện tích căn hộ; bỏ qua căn hộ.",
        "apts_off": u"Dòng '%s': %d vùng của '%s' nằm ngoài công trình (bản sao vẽ chỗ khác?) nên bị bỏ qua.",
        "no_cores": u"Dòng '%s': không tìm thấy thang máy hay thang bộ ở tầng này.",
        "no_lobby": u"Dòng '%s': sảnh cần có căn hộ và ít nhất một thang máy / thang bộ; không vẽ sảnh.",
        "lobby_fail": u"Dòng '%s': không xác định được sảnh (%s).",
        "fill_missing": u"Không có kiểu filled region '%s'; sảnh vẽ bằng nét bao.",
        "no_view": u"Dòng '%s': không tìm thấy mặt bằng '%s'.",
        "mk_not_saved": u"Revit không giữ lại ký hiệu (transaction %s). Xem ghi chú để biết thông báo của Revit.",
        "mk_gone": u"%d / %d đối tượng đánh dấu bị xoá ngay sau khi chạy (do Revit hoặc add-in khác). Cần xác nhận lại.",
        "mk_no_sheet": u"Hãy mở một sheet trước (ký hiệu được vẽ trên sheet).",
        "mk_no_kp": u"Sheet %s chưa có legend keyplan do công cụ này tạo. Hãy đặt keyplan lên sheet trước.",
        "mk_no_plan": u"Sheet %s không có mặt bằng / callout nào có crop để đánh dấu.",
        "mk_old": u"Keyplan '%s' tạo bằng bản cũ nên chưa biết vị trí: vẽ lại một lần (chọn 'cập nhật').",
        "mk_dwg": u"Keyplan '%s' tạo từ DWG; không khớp được vị trí với mô hình nên không đánh dấu.",
        "mk_nocrop": u"View '%s' không có crop nên không có vùng để đánh dấu.",
        "mk_guess": u"Không có keyplan nào trên sheet cùng tầng với '%s'; đã đánh dấu trên '%s'. Cần xác nhận lại.",
        "grids_merged": u"Dòng '%s': %d trục nằm chồng lên trục khác chỉ vẽ một lần: %s",
    },
}


def T(lang, key, *args):
    table = TXT.get(lang) or TXT["en"]
    text = table.get(key) or TXT["en"][key]
    return text % args if args else text


def fail(msg):
    raise Exception(msg)


# ===========================================================================
# 1. Pure geometry (points (x, y) in mm)
# ===========================================================================
def signed_area(pts):
    s = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def _dist_point_seg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    if L2 < 1e-12:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2
    t = max(0.0, min(1.0, t))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def _rdp(pts, tol):
    """Douglas-Peucker on an open polyline (iterative)."""
    n = len(pts)
    if n < 3:
        return list(pts)
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        i, j = stack.pop()
        best, k = -1.0, -1
        for m in range(i + 1, j):
            d = _dist_point_seg(pts[m], pts[i], pts[j])
            if d > best:
                best, k = d, m
        if k > 0 and best > tol:
            keep[k] = True
            stack.append((i, k))
            stack.append((k, j))
    out = []
    for i in range(n):
        if keep[i]:
            out.append(pts[i])
    return out


def dedupe(pts, eps=1.0):
    out = []
    for p in pts:
        p = (float(p[0]), float(p[1]))
        if not out or abs(p[0] - out[-1][0]) > eps or abs(p[1] - out[-1][1]) > eps:
            out.append(p)
    while len(out) > 1 and abs(out[0][0] - out[-1][0]) <= eps and abs(out[0][1] - out[-1][1]) <= eps:
        out.pop()
    return out


def simplify_closed(pts, tol):
    """Douglas-Peucker for a closed loop: split at the point farthest from pts[0]."""
    pts = dedupe(pts)
    n = len(pts)
    if n < 4 or tol <= 0:
        return pts
    far, k = -1.0, 0
    for i in range(n):
        d = math.hypot(pts[i][0] - pts[0][0], pts[i][1] - pts[0][1])
        if d > far:
            far, k = d, i
    a = _rdp(pts[0:k + 1], tol)
    b = _rdp(pts[k:] + [pts[0]], tol)
    out = a[:-1] + b[:-1]
    out = dedupe(out)
    # drop points that are straight-through after simplification
    changed = True
    while changed and len(out) > 3:
        changed = False
        for i in range(len(out)):
            if _dist_point_seg(out[i], out[i - 1], out[(i + 1) % len(out)]) <= min(1.0, tol):
                out.pop(i)
                changed = True
                break
    return out


def _cross(u, v):
    return u[0] * v[1] - u[1] * v[0]


def offset_loop(pts, d, miter_limit=4.0):
    """Move every edge to its LEFT by d mm (material side when outer loops are CCW and
    holes CW, so d > 0 shrinks material). Corners = meeting point of the moved edges,
    capped at miter_limit * d (bevel beyond)."""
    n = len(pts)
    if n < 3 or not d:
        return list(pts)
    lines = []
    for i in range(n):
        p, q = pts[i], pts[(i + 1) % n]
        dx, dy = q[0] - p[0], q[1] - p[1]
        L = math.hypot(dx, dy)
        if L < 1e-9:
            continue
        nx, ny = -dy / L, dx / L          # left normal
        lines.append(((p[0] + nx * d, p[1] + ny * d), (dx, dy), (q[0] + nx * d, q[1] + ny * d), pts[(i + 1) % n]))
    out = []
    m = len(lines)
    for i in range(m):
        (p1, v1, e1, corner), (p2, v2, _e2, _c2) = lines[i], lines[(i + 1) % m]
        den = _cross(v1, v2)
        if abs(den) < 1e-9:
            out.append(e1)
            continue
        t = _cross((p2[0] - p1[0], p2[1] - p1[1]), v2) / den
        x = (p1[0] + v1[0] * t, p1[1] + v1[1] * t)
        if math.hypot(x[0] - corner[0], x[1] - corner[1]) > miter_limit * abs(d):
            out.append(e1)
            out.append(p2)
        else:
            out.append(x)
    return out


def _seg_cross(a, b, c, d, eps=1e-6):
    def orient(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return 0 if abs(v) <= eps else (1 if v > 0 else -1)
    o1, o2, o3, o4 = orient(a, b, c), orient(a, b, d), orient(c, d, a), orient(c, d, b)
    return o1 != o2 and o3 != o4 and o1 != 0 and o2 != 0 and o3 != 0 and o4 != 0


def is_simple(pts):
    n = len(pts)
    if n < 3 or abs(signed_area(pts)) < 1.0:
        return False
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        for j in range(i + 2, n):
            if (j + 1) % n == i:
                continue
            if _seg_cross(a, b, pts[j], pts[(j + 1) % n]):
                return False
    return True


def point_in(p, pts):
    inside = False
    x, y = p
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xc = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if xc > x:
                inside = not inside
    return inside


def classify_loops(loops, min_part_m2, min_void_m2, keep_voids):
    """loops: list of point lists (any orientation). Returns (outers CCW, holes CW)."""
    items = []
    for pts in loops:
        pts = dedupe(pts)
        if len(pts) < 3:
            continue
        items.append((abs(signed_area(pts)), pts))
    items.sort(key=lambda t: -t[0])
    outers, holes = [], []
    placed = []                     # (pts, depth)
    for area, pts in items:
        depth = 0
        probe = pts[0]
        for other, _d in placed:
            if point_in(probe, other):
                depth += 1
        placed.append((pts, depth))
        if depth % 2 == 0:
            if area >= min_part_m2 * 1e6:
                outers.append(pts if signed_area(pts) > 0 else list(reversed(pts)))
        elif keep_voids and area >= min_void_m2 * 1e6:
            holes.append(pts if signed_area(pts) < 0 else list(reversed(pts)))
    return outers, holes


def _light(pts, tol=50.0):
    """Small simplification that keeps the loop simple (fewer edges to erode)."""
    s = simplify_closed(pts, tol)
    if len(s) >= 3 and is_simple(s) and (signed_area(s) > 0) == (signed_area(pts) > 0):
        return s
    return pts


def _dominant_angle(pts):
    """Length-weighted main direction (0-90 deg) of a loop's edges."""
    bins = {}
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < 1.0:
            continue
        ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 90.0
        k = int(round(ang)) % 90
        bins[k] = bins.get(k, 0.0) + L
    if not bins:
        return 0.0, 0.0
    k = max(bins, key=lambda x: bins[x])
    tot = sum(bins.values())
    near = 0.0
    for kk, v in bins.items():
        d = abs(kk - k)
        if min(d, 90 - d) <= 3:
            near += v
    return float(k), near / tot


def _rot(pts, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return [(p[0] * c - p[1] * s, p[0] * s + p[1] * c) for p in pts]


def shave_bumps(pts, width, max_iter=300):
    """CCW axis-aligned loop: a bump (left turns at both ends of an edge shorter than width)
    is cut back flush with its shallower side. Thin stubs / fins go; the loop only shrinks."""
    import av_callout_can_ho as cch
    p = cch.clean(list(pts))
    for _ in range(max_iter):
        n = len(p)
        if n <= 4:
            break
        done = False
        order = sorted(range(n), key=lambda k: math.hypot(p[(k + 1) % n][0] - p[k][0], p[(k + 1) % n][1] - p[k][1]))
        for i in order:
            a, b, c, d = p[(i - 1) % n], p[i], p[(i + 1) % n], p[(i + 2) % n]
            e = (c[0] - b[0], c[1] - b[1])
            if math.hypot(e[0], e[1]) >= width:
                break
            ep = (b[0] - a[0], b[1] - a[1])
            en = (d[0] - c[0], d[1] - c[1])
            if _cross(ep, e) <= 0 or _cross(e, en) <= 0 or (ep[0] * en[0] + ep[1] * en[1]) >= 0:
                continue
            m = min(math.hypot(ep[0], ep[1]), math.hypot(en[0], en[1]))
            L = math.hypot(ep[0], ep[1])
            s = (-ep[0] / L * m, -ep[1] / L * m)          # back along the incoming side
            q = list(p)
            q[i] = (b[0] + s[0], b[1] + s[1])
            q[(i + 1) % n] = (c[0] + s[0], c[1] + s[1])
            q = cch.clean(q)
            if len(q) >= 4 and is_simple(q) and len(q) < n:
                p = q
                done = True
                break
        if not done:
            break
    return p


def squarify(pts, tol, min_square=0.85, bump_tol=None):
    """Square up a mostly-orthogonal loop (any rotation): jogs / notches shallower than tol
    are filled OUTWARD (the av_callout_can_ho simplifier), so outer walls stay where they
    are. Returns None when the loop is not mostly square (then Douglas-Peucker is used)."""
    try:
        import av_callout_can_ho as cch
    except Exception:
        return None
    if bump_tol is None:
        bump_tol = tol / 2.0
    ang, frac = _dominant_angle(pts)
    if frac < min_square:
        return None
    ccw = signed_area(pts) > 0
    p = _rot(pts if ccw else list(reversed(pts)), -ang)
    try:
        s, _info = cch.simplify_outline(p, tol=tol, max_corners=100000, max_tol=tol)
        # 2nd pass on the reversed loop: bumps become notches, so thin stubs / fins narrower
        # than half the tolerance are shaved off (inward)
        if bump_tol > 0 and len(s) > 4:
            b = shave_bumps(s, bump_tol)
            if len(b) >= 4 and is_simple(b) and signed_area(b) > 0.9 * signed_area(s):
                s = b
    except Exception:
        return None
    if len(s) < 4 or not is_simple(s):
        return None
    s = _rot(s, ang)
    return s if ccw else list(reversed(s))


def finish_loops(outers, holes, gap, tol, min_part_m2, min_void_m2, keep_voids, square_tol=0.0):
    """Shrink back by gap (solid erosion), then simplify. Returns (loops, n_failed)."""
    outers = [_light(p) for p in outers]
    holes = [_light(p) for p in holes]
    eroded, fails = erode(outers, holes, gap)
    o2, h2 = classify_loops(eroded, min_part_m2, min_void_m2, keep_voids)
    out = []
    for pts in o2 + h2:
        s = None
        if square_tol > 0 and signed_area(pts) > 0:      # outer loops only
            s = squarify(pts, square_tol)
        if s is None:
            s = simplify_closed(pts, tol)
        if len(s) >= 3:
            out.append(s)
    return out, fails


def clip_segment(a, b, box):
    """Liang-Barsky: part of segment ab inside box (x0, y0, x1, y1), or None."""
    x0, y0, x1, y1 = box
    dx, dy = b[0] - a[0], b[1] - a[1]
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, a[0] - x0), (dx, x1 - a[0]), (-dy, a[1] - y0), (dy, y1 - a[1])):
        if abs(p) < 1e-12:
            if q < 0:
                return None
            continue
        r = q / p
        if p < 0:
            if r > t1:
                return None
            t0 = max(t0, r)
        else:
            if r < t0:
                return None
            t1 = min(t1, r)
    return (a[0] + t0 * dx, a[1] + t0 * dy), (a[0] + t1 * dx, a[1] + t1 * dy)


def extend_line_to_box(a, b, box):
    """The infinite line through a, b cut by box (used to reach the keyplan edge)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    if L < 1e-9:
        return None
    big = (box[2] - box[0]) + (box[3] - box[1]) + L
    ux, uy = dx / L, dy / L
    p = (a[0] - ux * big, a[1] - uy * big)
    q = (b[0] + ux * big, b[1] + uy * big)
    return clip_segment(p, q, box)


def merge_axis_segments(segs, ang_tol=0.5, off_tol=50.0):
    """Join collinear DWG axis pieces into one line each: [(a, b)] -> [(a, b, length)]."""
    groups = []
    for a, b in segs:
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        if L < 1.0:
            continue
        ang = math.degrees(math.atan2(dy, dx)) % 180.0
        ux, uy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        off = -uy * a[0] + ux * a[1]                 # signed distance of the line from origin
        ta, tb = ux * a[0] + uy * a[1], ux * b[0] + uy * b[1]
        hit = None
        for g in groups:
            da = abs(g["ang"] - ang)
            da = min(da, 180.0 - da)
            if da <= ang_tol and abs(g["off"] - off) <= off_tol:
                hit = g
                break
        if hit is None:
            groups.append({"ang": ang, "off": off, "ux": ux, "uy": uy, "t0": min(ta, tb), "t1": max(ta, tb)})
        else:
            hit["t0"] = min(hit["t0"], ta, tb)
            hit["t1"] = max(hit["t1"], ta, tb)
    out = []
    for g in groups:
        nx, ny = -g["uy"], g["ux"]
        p = (nx * g["off"] + g["ux"] * g["t0"], ny * g["off"] + g["uy"] * g["t0"])
        q = (nx * g["off"] + g["ux"] * g["t1"], ny * g["off"] + g["uy"] * g["t1"])
        out.append((p, q, g["t1"] - g["t0"]))
    return out


def _alpha(i):
    s = u""
    i += 1
    while i > 0:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def auto_grid_names(lines):
    """Vertical-ish lines 1, 2, 3 ... left to right; others A, B, C ... bottom to top."""
    vert, hor = [], []
    for k, (a, b) in enumerate(lines):
        if abs(b[0] - a[0]) < abs(b[1] - a[1]):
            vert.append(((a[0] + b[0]) / 2.0, k))
        else:
            hor.append(((a[1] + b[1]) / 2.0, k))
    names = [u""] * len(lines)
    for i, (_x, k) in enumerate(sorted(vert)):
        names[k] = u"%d" % (i + 1)
    for i, (_y, k) in enumerate(sorted(hor)):
        names[k] = _alpha(i)
    return names


def pick_scale(w_mm, h_mm, fit_w, fit_h):
    for s in SCALES:
        if w_mm / s <= fit_w and h_mm / s <= fit_h:
            return s
    return SCALES[-1]


# ===========================================================================
# 2. Revit helpers
# ===========================================================================
def eid(x):
    try:
        from System import Int64
        return DB.ElementId(Int64(int(x)))
    except Exception:
        return DB.ElementId(int(x))


def iv(element_id):
    try:
        return int(element_id.Value)
    except Exception:
        return int(element_id.IntegerValue)


def ename(e):
    try:
        return e.Name
    except Exception:
        p = e.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
        return p.AsString() if p else u""


def _xy_mm(p):
    return (p.X * FT, p.Y * FT)


def _curve_pts(c, tf=None):
    """Curve -> list of (x, y) mm points (lines: ends; others: tessellated)."""
    if tf is not None:
        c = c.CreateTransformed(tf)
    if isinstance(c, DB.Line):
        return [_xy_mm(c.GetEndPoint(0)), _xy_mm(c.GetEndPoint(1))]
    pts = []
    for p in c.Tessellate():
        pts.append(_xy_mm(p))
    return pts


def sources(doc):
    """Host + link instances: [{'key', 'label', 'doc', 'tf', 'loaded'}]."""
    out = [{"key": "", "label": doc.Title, "short": doc.Title, "doc": doc, "tf": None, "loaded": True}]
    for li in DB.FilteredElementCollector(doc).OfClass(DB.RevitLinkInstance):
        ld = li.GetLinkDocument()
        n = ename(li)                       # "FPT P5_S_L4-18.rvt : 277 : location <Not Shared>"
        out.append({"key": n, "label": n, "short": n.split(u" : ")[0], "doc": ld,
                    "tf": li.GetTotalTransform() if ld else None, "loaded": ld is not None})
    return out


def levels_for(src_doc):
    """[(name, elevation mm, n_walls, n_floors)] low -> high."""
    counts = {}
    for bic, k in ((DB.BuiltInCategory.OST_Walls, 0), (DB.BuiltInCategory.OST_Floors, 1)):
        for e in DB.FilteredElementCollector(src_doc).OfCategory(bic).WhereElementIsNotElementType():
            try:
                lid = iv(e.LevelId)
            except Exception:
                continue
            c = counts.setdefault(lid, [0, 0])
            c[k] += 1
    out = []
    for l in DB.FilteredElementCollector(src_doc).OfClass(DB.Level):
        c = counts.get(iv(l.Id), [0, 0])
        out.append((l.Name, l.Elevation * FT, c[0], c[1]))
    out.sort(key=lambda t: t[1])
    return out


def _find_source(doc, row, lang):
    want = (row.get("link") or u"").strip()
    srcs = sources(doc)
    if not want:
        return srcs[0]
    for s in srcs[1:]:
        if want.lower() in s["label"].lower():
            if not s["loaded"]:
                fail(T(lang, "link_unloaded", row["name"], s["short"]))
            return s
    fail(T(lang, "no_link", row["name"], want))


def _find_level(src_doc, name):
    for l in DB.FilteredElementCollector(src_doc).OfClass(DB.Level):
        if l.Name == name:
            return l
    return None


ALL = u"*"          # row["link"] = ALL: this model + every loaded link, levels matched by height
LEVEL_MATCH_MM = 300.0


def _host_elev(src, lvl):
    """Level height in the open model's coordinates (mm): link levels move with their link
    (P5_A_L4-L18 is linked 15 times, stacked)."""
    z = lvl.ProjectElevation
    if src["tf"] is not None:
        z += src["tf"].Origin.Z
    return z * FT


def levels_all(doc):
    """Levels of this model + every loaded link merged by height: [(name, elev mm, walls,
    floors)] low -> high. Name = this model's level at that height, else the first found."""
    groups = []                      # [elev, name, walls, floors, from_host]
    for s in sources(doc):
        if not s["loaded"]:
            continue
        counts = {}
        for bic, k in ((DB.BuiltInCategory.OST_Walls, 0), (DB.BuiltInCategory.OST_Floors, 1)):
            for e in DB.FilteredElementCollector(s["doc"]).OfCategory(bic).WhereElementIsNotElementType():
                try:
                    c = counts.setdefault(iv(e.LevelId), [0, 0])
                    c[k] += 1
                except Exception:
                    pass
        for l in DB.FilteredElementCollector(s["doc"]).OfClass(DB.Level):
            z = _host_elev(s, l)
            c = counts.get(iv(l.Id), [0, 0])
            if s["key"] != u"" and c[0] == 0 and c[1] == 0:
                # an empty level of a link adds nothing; P5_A_L4-L18 is linked 15 times stacked
                # and would otherwise add phantom "TẦNG 1"s at -9.9 m, -6.6 m ...
                continue
            hit = None
            for g in groups:
                if abs(g[0] - z) <= LEVEL_MATCH_MM:
                    hit = g
                    break
            if hit is None:
                groups.append([z, l.Name, c[0], c[1], s["key"] == u""])
            else:
                hit[2] += c[0]
                hit[3] += c[1]
                if s["key"] == u"" and not hit[4]:
                    hit[1], hit[4] = l.Name, True
    groups.sort(key=lambda g: g[0])
    return [(g[1], g[0], g[2], g[3]) for g in groups]


def matches_for(doc, row, lang):
    """[(source, level)] a model row reads. One source normally; with link = ALL every loaded
    source (this model included) whose level sits within LEVEL_MATCH_MM of the chosen level."""
    name = row.get("level") or u""
    if (row.get("link") or u"") != ALL:
        src = _find_source(doc, row, lang)
        lvl = _find_level(src["doc"], name)
        if lvl is None:
            fail(T(lang, "no_level", row["name"], name, src["label"]))
        return [(src, lvl)]
    srcs = [s for s in sources(doc) if s["loaded"]]
    ref = None
    for s in srcs:                       # this model first, then links
        l = _find_level(s["doc"], name)
        if l is not None:
            ref = _host_elev(s, l)
            break
    if ref is None:
        fail(T(lang, "no_level", row["name"], name, u"*"))
    out = []
    for s in srcs:
        best = None
        for l in DB.FilteredElementCollector(s["doc"]).OfClass(DB.Level):
            d = abs(_host_elev(s, l) - ref)
            if d <= LEVEL_MATCH_MM and (best is None or d < best[0]):
                best = (d, l)
        if best is not None:
            out.append((s, best[1]))
    return out


# ---------------------------------------------------------------------------
# Footprints -> prisms
# ---------------------------------------------------------------------------
def _loop_from_pts(pts_mm):
    from System.Collections.Generic import List  # noqa
    cl = DB.CurveLoop()
    n = len(pts_mm)
    for i in range(n):
        a, b = pts_mm[i], pts_mm[(i + 1) % n]
        cl.Append(DB.Line.CreateBound(DB.XYZ(a[0] / FT, a[1] / FT, 0), DB.XYZ(b[0] / FT, b[1] / FT, 0)))
    return cl


def _flat_curve(c, tf=None):
    if tf is not None:
        c = c.CreateTransformed(tf)
    a, b = c.GetEndPoint(0), c.GetEndPoint(1)
    a0, b0 = DB.XYZ(a.X, a.Y, 0), DB.XYZ(b.X, b.Y, 0)
    if a0.DistanceTo(b0) < 0.01:
        return None
    if isinstance(c, DB.Line):
        return DB.Line.CreateBound(a0, b0)
    if isinstance(c, DB.Arc):
        m = c.Evaluate(0.5, True)
        try:
            return DB.Arc.Create(a0, b0, DB.XYZ(m.X, m.Y, 0))
        except Exception:
            return DB.Line.CreateBound(a0, b0)
    return DB.Line.CreateBound(a0, b0)


def _prism(loops):
    from System.Collections.Generic import List
    lst = List[DB.CurveLoop]()
    for cl in loops:
        lst.Add(cl)
    return DB.GeometryCreationUtilities.CreateExtrusionGeometry(lst, DB.XYZ.BasisZ, 1.0)


def _band(curve, width_ft):
    cl = DB.CurveLoop.CreateViaThicken(curve, width_ft, DB.XYZ.BasisZ)
    return _prism([cl])


def _rect_prism(x0, y0, x1, y1):
    return _prism([_loop_from_pts([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])])


def model_prisms(src, level, opts):
    """Walls, floors and columns on one level of a (link) document -> prisms (host coords)."""
    d = src["doc"]
    tf = src["tf"]
    gap = opts["gap_mm"] / FT
    prisms = []
    stats = {"walls": 0, "floors": 0, "columns": 0, "skipped": 0}
    lid = level.Id
    cut = _cut_z(level)
    for w in DB.FilteredElementCollector(d).OfClass(DB.Wall):
        if not _wall_on(w, lid, cut):
            continue
        lc = w.Location
        if not isinstance(lc, DB.LocationCurve):
            continue
        try:
            c = _flat_curve(lc.Curve, tf)
            if c is None:
                continue
            width = max(w.Width, 0.0) + 2 * gap
            if isinstance(c, DB.Line):
                # stretch past both ends so the outer corner of an L-joint is filled
                stretch = c.Direction.Multiply(width / 2.0)
                c = DB.Line.CreateBound(c.GetEndPoint(0).Subtract(stretch), c.GetEndPoint(1).Add(stretch))
            prisms.append(_band(c, width))
            stats["walls"] += 1
        except Exception:
            stats["skipped"] += 1
    for f in DB.FilteredElementCollector(d).OfClass(DB.Floor):
        if f.LevelId != lid:
            continue
        p = f.get_Parameter(DB.BuiltInParameter.HOST_AREA_COMPUTED)
        if p is None or p.AsDouble() * 0.09290304 < opts["min_floor_m2"]:
            continue
        try:
            for ref in DB.HostObjectUtils.GetTopFaces(f):
                face = f.GetGeometryObjectFromReference(ref)
                for cl in face.GetEdgesAsCurveLoops():
                    pts = []
                    for c in cl:
                        cp = _curve_pts(c, tf)
                        pts.extend(cp[:-1])
                    pts = dedupe(pts)
                    if len(pts) < 3:
                        continue
                    if signed_area(pts) < 0:
                        pts = list(reversed(pts))
                    # grow by gap like the walls (closed outward offset = shrink by -gap)
                    g = offset_loop(pts, -opts["gap_mm"])
                    if not is_simple(g):
                        g = pts
                    prisms.append(_prism([_loop_from_pts(g)]))
                    break          # outer loop only: openings come back as voids if large
            stats["floors"] += 1
        except Exception:
            stats["skipped"] += 1
    for bic in (DB.BuiltInCategory.OST_StructuralColumns, DB.BuiltInCategory.OST_Columns):
        for c in DB.FilteredElementCollector(d).OfCategory(bic).WhereElementIsNotElementType():
            try:
                if c.LevelId != lid:
                    continue
                bb = c.get_BoundingBox(None)
                if bb is None:
                    continue
                pts = []
                for x in (bb.Min.X, bb.Max.X):
                    for y in (bb.Min.Y, bb.Max.Y):
                        p = DB.XYZ(x, y, 0)
                        if tf is not None:
                            p = tf.OfPoint(p)
                        pts.append(_xy_mm(p))
                x0, y0, x1, y1 = bbox(pts)
                g = opts["gap_mm"]
                prisms.append(_rect_prism(x0 - g, y0 - g, x1 + g, y1 + g))
                stats["columns"] += 1
            except Exception:
                stats["skipped"] += 1
    return prisms, stats


CUT_MM = 1200.0      # plan cut height above the level


def _cut_z(level):
    """Cut height (feet, the level's own file coordinates)."""
    try:
        return level.ProjectElevation + CUT_MM / FT
    except Exception:
        return None


def _wall_on(w, lid, cut):
    """v0.3 (G19 HẦM 1, 2026-11-13): a wall belongs to the level when it is based there OR crosses
    its cut height (basement retaining walls of the S file start at HẦM 2 and run up past HẦM 1)."""
    if w.LevelId == lid:
        return True
    if cut is None:
        return False
    try:
        bb = w.get_BoundingBox(None)
        return bb is not None and bb.Min.Z <= cut <= bb.Max.Z
    except Exception:
        return False


def model_grids(doc):
    """Grids of the host and every loaded link: [(name, (a, b) mm)] (lines only)."""
    out = []
    seen = set()
    for s in sources(doc):
        if not s["loaded"]:
            continue
        for g in DB.FilteredElementCollector(s["doc"]).OfClass(DB.Grid):
            try:
                c = g.Curve
                if not isinstance(c, DB.Line):
                    continue
                pts = _curve_pts(c, s["tf"])
                key = (g.Name, round(pts[0][0] / 50), round(pts[0][1] / 50))
                if g.Name in seen:
                    continue
                seen.add(g.Name)
                out.append((g.Name, (pts[0], pts[1])))
            except Exception:
                pass
    return out


# ---------------------------------------------------------------------------
# DWG reading (temporary import, rolled back)
# ---------------------------------------------------------------------------
def _drafting_type(doc):
    for t in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType):
        if t.ViewFamily == DB.ViewFamily.Drafting:
            return t
    return None


def _import_dwg(doc, view, path, layers, unit):
    o = DB.DWGImportOptions()
    o.ThisViewOnly = True
    o.Placement = DB.ImportPlacement.Origin
    o.OrientToView = True
    o.ColorMode = DB.ImportColorMode.BlackAndWhite
    u = {"mm": DB.ImportUnit.Millimeter, "cm": DB.ImportUnit.Centimeter,
         "m": DB.ImportUnit.Meter, "default": DB.ImportUnit.Default}.get(unit or "mm", DB.ImportUnit.Millimeter)
    o.Unit = u
    if layers:
        from System.Collections.Generic import List
        from System import String
        lst = List[String]()
        for n in layers:
            lst.Add(n)
        o.SetLayerSelection(lst)
    try:
        import clr
        ref = clr.Reference[DB.ElementId]()      # IronPython
        ok = doc.Import(path, o, view, ref)
        return ok, ref.Value
    except AttributeError:
        res = doc.Import(path, o, view, DB.ElementId.InvalidElementId)   # pythonnet: (bool, id)
        return res[0], res[1]


def _walk(geo, layer_of, out, depth=0):
    for g in geo:
        if isinstance(g, DB.GeometryInstance):
            if depth < 8:
                _walk(g.GetInstanceGeometry(), layer_of, out, depth + 1)
            continue
        lay = layer_of(g)
        if lay is None:
            continue
        if isinstance(g, DB.Curve):
            out.setdefault(lay, []).append(_curve_pts(g))
        elif isinstance(g, DB.PolyLine):
            pts = []
            for p in g.GetCoordinates():
                pts.append(_xy_mm(p))
            out.setdefault(lay, []).append(pts)


def read_dwg(doc, path, layers=None, unit="mm"):
    """Import `path` into a temporary drafting view, read its lines per layer, roll back.
    Returns {layer: [polyline points mm, ...]}. Must run OUTSIDE an open transaction
    (inside a TransactionGroup is fine). Nothing stays in the model."""
    import os
    if not os.path.isfile(path):
        raise IOError(path)
    vft = _drafting_type(doc)
    t = DB.Transaction(doc, "AV Keyplan - read DWG (rolled back)")
    t.Start()
    out = {}
    try:
        v = DB.ViewDrafting.Create(doc, vft.Id)
        ok, iid = _import_dwg(doc, v, path, layers, unit)
        if not ok or iid is None or iid == DB.ElementId.InvalidElementId:
            raise Exception("import returned no element")
        inst = doc.GetElement(iid)
        cache = {}

        def layer_of(g):
            sid = g.GraphicsStyleId
            if sid is None or sid == DB.ElementId.InvalidElementId:
                return None
            k = iv(sid)
            if k not in cache:
                gs = doc.GetElement(sid)
                try:
                    cache[k] = gs.GraphicsStyleCategory.Name
                except Exception:
                    cache[k] = None
            return cache[k]
        opt = DB.Options()
        opt.View = v
        _walk(inst.get_Geometry(opt), layer_of, out)
    finally:
        t.RollBack()
    return out


def dwg_layers(doc, path, unit="mm"):
    """Layer name -> number of lines (for the window). Rolled back like read_dwg."""
    data = read_dwg(doc, path, None, unit)
    res = {}
    for k, v in data.items():
        res[k] = len(v)
    return res


def dwg_prisms(polylines, gap_mm):
    prisms = []
    bad = 0
    w = 2 * gap_mm / FT
    for pts in polylines:
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            if math.hypot(b[0] - a[0], b[1] - a[1]) < 5.0:
                continue
            try:
                c = DB.Line.CreateBound(DB.XYZ(a[0] / FT, a[1] / FT, 0), DB.XYZ(b[0] / FT, b[1] / FT, 0))
                stretch = c.Direction.Multiply(w / 2.0)          # stretched like the wall bands
                c = DB.Line.CreateBound(c.GetEndPoint(0).Subtract(stretch), c.GetEndPoint(1).Add(stretch))
                prisms.append(_band(c, w))
            except Exception:
                bad += 1
    return prisms, bad


# ---------------------------------------------------------------------------
# Union -> loops
# ---------------------------------------------------------------------------
def union_all(prisms):
    """Balanced-tree union. Returns (solids, n_failed)."""
    items = [p for p in prisms if p is not None]
    if not items:
        return [], 0
    fails = 0
    leftovers = []
    while len(items) > 1:
        nxt = []
        for i in range(0, len(items), 2):
            if i + 1 >= len(items):
                nxt.append(items[i])
                continue
            try:
                nxt.append(DB.BooleanOperationsUtils.ExecuteBooleanOperation(
                    items[i], items[i + 1], DB.BooleanOperationsType.Union))
            except Exception:
                nxt.append(items[i])
                leftovers.append(items[i + 1])
        items = nxt
    result = items[0]
    still = []
    for s in leftovers:
        try:
            result = DB.BooleanOperationsUtils.ExecuteBooleanOperation(result, s, DB.BooleanOperationsType.Union)
        except Exception:
            fails += 1
            still.append(s)
    return [result] + still, fails       # [joined, pieces that would not join ...]


def _octagon(c, r):
    pts = []
    R = r / math.cos(math.pi / 8)
    for i in range(8):
        a = math.pi / 8 + i * math.pi / 4
        pts.append((c[0] + R * math.cos(a), c[1] + R * math.sin(a)))
    return _prism([_loop_from_pts(pts)])


def erode(outers, holes, gap):
    """Shrink the material (outers CCW minus holes CW) by gap mm with solids: the region
    minus bands of width 2*gap along every edge and octagons at every corner. Works for
    any gap (a plain edge offset crosses itself once edges are shorter than ~2*gap).
    Returns (loops, n_failed)."""
    if gap <= 0:
        return outers + holes, 0
    out = []
    fails = 0
    for outer in outers:
        mine = [h for h in holes if point_in(h[0], outer)]
        done = None
        # Revit booleans sometimes fail on near-touching edges: retry slightly differently
        for tol, g in ((0.0, gap), (150.0, gap * 0.997), (300.0, gap * 1.003)):
            try:
                o = _light(outer, tol) if tol else outer
                hs = [_light(h, tol) if tol else h for h in mine]
                done = _erode_one(o, hs, g)
                break
            except Exception:
                continue
        if done is None:
            fails += 1
            out.append(outer)
            out.extend(mine)
        else:
            out.extend(done)
    return out, fails


def _erode_one(outer, mine, gap):
    from System.Collections.Generic import List
    w = 2 * gap / FT
    lst = List[DB.CurveLoop]()
    lst.Add(_loop_from_pts(outer))
    for h in mine:
        lst.Add(_loop_from_pts(h))
    region = DB.GeometryCreationUtilities.CreateExtrusionGeometry(lst, DB.XYZ.BasisZ, 1.0)
    cut = []
    for lp in [outer] + mine:
        n = len(lp)
        for i in range(n):
            a, b = lp[i], lp[(i + 1) % n]
            if math.hypot(b[0] - a[0], b[1] - a[1]) < 1.0:
                continue
            ln = DB.Line.CreateBound(DB.XYZ(a[0] / FT, a[1] / FT, 0), DB.XYZ(b[0] / FT, b[1] / FT, 0))
            cut.append(_band(ln, w))
            cut.append(_octagon(a, gap))
    cutters, _uf = union_all(cut)
    res = DB.BooleanOperationsUtils.ExecuteBooleanOperation(region, cutters[0], DB.BooleanOperationsType.Difference)
    for extra in cutters[1:]:              # bands that would not join: cut one by one
        try:
            res = DB.BooleanOperationsUtils.ExecuteBooleanOperation(res, extra, DB.BooleanOperationsType.Difference)
        except Exception:
            pass
    return solid_loops([res])


def solid_loops(solids):
    """Bottom faces (z = 0) of the joined prisms -> list of point loops (mm)."""
    loops = []
    for s in solids:
        for face in s.Faces:
            if not isinstance(face, DB.PlanarFace) or face.FaceNormal.Z > -0.9:
                continue
            for cl in face.GetEdgesAsCurveLoops():
                pts = []
                for c in cl:
                    cp = _curve_pts(c)
                    pts.extend(cp[:-1])
                loops.append(pts)
    return loops


# ===========================================================================
# 2b. More detail: apartments, lifts + stairs, lobbies (read only)
# ===========================================================================
def convex_hull(pts):
    p = sorted(set([(round(a[0], 1), round(a[1], 1)) for a in pts]))
    if len(p) < 3:
        return p

    def cr(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for q in p:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], q) <= 0:
            lo.pop()
        lo.append(q)
    for q in reversed(p):
        while len(up) >= 2 and cr(up[-2], up[-1], q) <= 0:
            up.pop()
        up.append(q)
    return lo[:-1] + up[:-1]


def centroid(pts):
    a = signed_area(pts)
    if abs(a) < 1e-6:
        x0, y0, x1, y1 = bbox(pts)
        return ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
    cx = cy = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        f = x1 * y2 - x2 * y1
        cx += (x1 + x2) * f
        cy += (y1 + y2) * f
    return (cx / (6 * a), cy / (6 * a))


def label_of(code, number, name, mode):
    """number: tail of the code ('P5-(04-18).03' -> '03'), else the area Number."""
    code = (code or u"").strip()
    if mode == "none":
        return u""
    if mode == "name":
        return name or u""
    if mode == "code":
        return code or number or u""
    if code and u"." in code:
        return code.rsplit(u".", 1)[1].strip()
    return number or code or u""


def area_plans_for(src_doc, level_name):
    """[(name, scheme, placed areas)] of the area plans on that level, best guess first
    (the plan with the fewest areas but at least one: copies drawn elsewhere add areas)."""
    out = []
    for v in DB.FilteredElementCollector(src_doc).OfClass(DB.ViewPlan):
        try:
            if v.IsTemplate or v.ViewType != DB.ViewType.AreaPlan or v.GenLevel is None:
                continue
            if v.GenLevel.Name != level_name:
                continue
            n = 0
            for a in DB.FilteredElementCollector(src_doc, v.Id).OfCategory(DB.BuiltInCategory.OST_Areas):
                if a.Area > 0:
                    n += 1
            if n:
                out.append((v.Name, v.AreaScheme.Name, n))
        except Exception:
            pass
    out.sort(key=lambda t: (t[2], t[0]))
    return out


def _param_s(e, bip):
    p = e.get_Parameter(bip)
    return (p.AsString() or u"") if p else u""


def apartments(src, level, row, outline_loops, lang, notes):
    """[(points mm, label, label point)] from the row's area plan; areas whose centre is
    outside the building outline are left out (P5 area plans hold a copy 96 m away)."""
    d, tf = src["doc"], src["tf"]
    plans = area_plans_for(d, level.Name)
    if not plans:
        notes.append(T(lang, "no_area_plan", row["name"]))
        return []
    want = row.get("area_plan") or u""
    name = want if want in [p[0] for p in plans] else plans[0][0]
    view = None
    for v in DB.FilteredElementCollector(d).OfClass(DB.ViewPlan):
        # a floor plan can carry the same name ("TẦNG 7"): area plans only
        if v.Name == name and not v.IsTemplate and v.ViewType == DB.ViewType.AreaPlan:
            view = v
    out = []
    off = 0
    opt = DB.SpatialElementBoundaryOptions()
    for a in DB.FilteredElementCollector(d, view.Id).OfCategory(DB.BuiltInCategory.OST_Areas):
        if a.Area <= 0:
            continue
        loops = a.GetBoundarySegments(opt)
        if not loops or loops.Count == 0:
            continue
        pts = []
        for seg in loops[0]:
            cp = _curve_pts(seg.GetCurve(), tf)
            pts.extend(cp[:-1])
        pts = dedupe(pts)
        if len(pts) < 3:
            continue
        c = centroid(pts)
        inside = False
        for lp in outline_loops:
            if point_in(c, lp):
                inside = True
                break
        if not inside:
            off += 1
            continue
        lab = label_of(_param_s(a, DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS),
                       _param_s(a, DB.BuiltInParameter.ROOM_NUMBER),
                       _param_s(a, DB.BuiltInParameter.ROOM_NAME), row.get("apt_label", "number"))
        lp = a.Location.Point if isinstance(a.Location, DB.LocationPoint) else None
        if lp is not None:
            if tf is not None:
                lp = tf.OfPoint(lp)
            lpt = _xy_mm(lp)
            if not point_in(lpt, pts):
                lpt = c
        else:
            lpt = c
        out.append((pts, lab, lpt))
    if off:
        notes.append(T(lang, "apts_off", row["name"], off, name))
    return out


def _norm_name(s):
    return _strip(s).replace(u" ", u"").replace(u"_", u"").replace(u"-", u"")


def _covers(bb, z_ft):
    return bb is not None and bb.Min.Z - 0.5 <= z_ft + 3.0 and bb.Max.Z >= z_ft + 1.0


def cores(src, level):
    """(lifts, stairs): lift shafts = plan box of lift families (name has THANGMAY / LIFT /
    ELEVATOR); stairs = convex hull of runs + landings. Both on (or passing) the level."""
    d, tf = src["doc"], src["tf"]
    z = level.ProjectElevation
    lifts, stairs = [], []

    def corners(bb):
        pts = []
        for x in (bb.Min.X, bb.Max.X):
            for y in (bb.Min.Y, bb.Max.Y):
                p = DB.XYZ(x, y, 0)
                if tf is not None:
                    p = tf.OfPoint(p)
                pts.append(_xy_mm(p))
        return pts
    for f in DB.FilteredElementCollector(d).OfClass(DB.FamilyInstance):
        try:
            n = _norm_name(f.Symbol.FamilyName)
            if not (u"THANGMAY" in n or u"LIFT" in n or u"ELEVATOR" in n):
                continue
            bb = f.get_BoundingBox(None)
            if f.LevelId != level.Id and not _covers(bb, z):
                continue
            x0, y0, x1, y1 = bbox(corners(bb))
            if (x1 - x0) < 500 or (y1 - y0) < 500:
                continue
            lifts.append([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
        except Exception:
            pass
    for s in DB.FilteredElementCollector(d).OfCategory(DB.BuiltInCategory.OST_Stairs).WhereElementIsNotElementType():
        try:
            if not isinstance(s, DB.Architecture.Stairs):
                continue
            bb = s.get_BoundingBox(None)
            base = s.get_Parameter(DB.BuiltInParameter.STAIRS_BASE_LEVEL_PARAM)
            on = base is not None and base.AsElementId() == level.Id
            if not on and not _covers(bb, z):
                continue
            pts = []
            ids = list(s.GetStairsRuns()) + list(s.GetStairsLandings())
            for i in ids:
                part = d.GetElement(i)
                try:
                    for c in part.GetFootprintBoundary():
                        pts.extend(_curve_pts(c, tf))
                except Exception:
                    pass
            if len(pts) < 3:
                pts = corners(bb)
            h = convex_hull(pts)
            if len(h) >= 3:
                stairs.append(h)
        except Exception:
            pass
    return lifts, stairs


def lobbies(outline_loops, apts, lifts, stairs, reach_mm=3000.0):
    """Floor left after the apartments (solids: outline - apartments grown by 50 mm, so
    hairline gaps between neighbours vanish); with reach_mm > 0 only the part within
    reach_mm of a lift / stair box; pieces >= 3 m2 that hold a lift or stair are kept."""
    from System.Collections.Generic import List
    outers = [lp for lp in outline_loops if signed_area(lp) > 0]
    if not outers or not apts:
        return []
    region = None
    for lp in outers:
        lst = List[DB.CurveLoop]()
        lst.Add(_loop_from_pts(lp))
        s = DB.GeometryCreationUtilities.CreateExtrusionGeometry(lst, DB.XYZ.BasisZ, 1.0)
        region = s if region is None else DB.BooleanOperationsUtils.ExecuteBooleanOperation(
            region, s, DB.BooleanOperationsType.Union)
    cut = []
    for pts, _l, _p in apts:
        p = make_ccw_pts(simplify_closed(pts, 20.0))
        g = offset_loop(p, -50.0)
        if not is_simple(g):
            g = p
        try:
            cut.append(_prism([_loop_from_pts(g)]))
        except Exception:
            pass
    cutters, _uf = union_all(cut)
    res = region
    for c in cutters:
        try:
            res = DB.BooleanOperationsUtils.ExecuteBooleanOperation(res, c, DB.BooleanOperationsType.Difference)
        except Exception:
            pass
    if reach_mm > 0:
        # lobby = common area within reach_mm of a lift or stair (boxes grown, joined, then
        # intersected: never spills into an apartment; corridors are cut off at the reach)
        near = []
        for b in lifts + stairs:
            x0, y0, x1, y1 = bbox(b)
            near.append(_rect_prism(x0 - reach_mm, y0 - reach_mm, x1 + reach_mm, y1 + reach_mm))
        zone, _f = union_all(near)
        parts = []
        for z in zone:
            try:
                parts.append(DB.BooleanOperationsUtils.ExecuteBooleanOperation(
                    res, z, DB.BooleanOperationsType.Intersect))
            except Exception:
                pass
        loops = solid_loops(parts)
    else:
        loops = solid_loops([res])
    o, h = classify_loops(loops, 3.0, 1.0, True)
    keys = []
    for b in lifts + stairs:
        keys.append(centroid(b))
    out = []
    for lp in o:
        hit = False
        for k in keys:
            if point_in(k, lp):
                hit = True
                break
        if hit:
            mine = [x for x in h if point_in(x[0], lp)]
            out.append((simplify_closed(lp, 50.0), [simplify_closed(x, 50.0) for x in mine]))
    return out


def make_ccw_pts(pts):
    return list(pts) if signed_area(pts) >= 0 else list(reversed(pts))


def columns_on(src, level):
    """Plan boxes of structural + architectural columns on (or passing) the level."""
    d, tf = src["doc"], src["tf"]
    z = level.ProjectElevation
    out = []
    for bic in (DB.BuiltInCategory.OST_StructuralColumns, DB.BuiltInCategory.OST_Columns):
        for c in DB.FilteredElementCollector(d).OfCategory(bic).WhereElementIsNotElementType():
            try:
                bb = c.get_BoundingBox(None)
                if c.LevelId != level.Id and not _covers(bb, z):
                    continue
                pts = []
                for x in (bb.Min.X, bb.Max.X):
                    for y in (bb.Min.Y, bb.Max.Y):
                        p = DB.XYZ(x, y, 0)
                        if tf is not None:
                            p = tf.OfPoint(p)
                        pts.append(_xy_mm(p))
                x0, y0, x1, y1 = bbox(pts)
                if 100 < x1 - x0 < 5000 and 100 < y1 - y0 < 5000:
                    out.append([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
            except Exception:
                pass
    return out


def ramps_on(src, level):
    """Ramp outlines: Ramp elements + sloped floors (top face not flat) on the level, each as
    the convex hull of its plan points."""
    d, tf = src["doc"], src["tf"]
    z = level.ProjectElevation
    out = []
    opt = DB.Options()
    for e in DB.FilteredElementCollector(d).OfCategory(DB.BuiltInCategory.OST_Ramps).WhereElementIsNotElementType():
        try:
            bb = e.get_BoundingBox(None)
            if e.LevelId != level.Id and not _covers(bb, z):
                continue
            pts = []
            for g in e.get_Geometry(opt):
                solids = [g] if isinstance(g, DB.Solid) else []
                if isinstance(g, DB.GeometryInstance):
                    solids = [x for x in g.GetInstanceGeometry() if isinstance(x, DB.Solid)]
                for s in solids:
                    for ed in s.Edges:
                        for p in ed.Tessellate():
                            if tf is not None:
                                p = tf.OfPoint(p)
                            pts.append(_xy_mm(p))
            h = convex_hull(pts)
            if len(h) >= 3 and abs(signed_area(h)) > 2e6:
                out.append(h)
        except Exception:
            pass
    for f in DB.FilteredElementCollector(d).OfClass(DB.Floor):
        try:
            # a ramp belongs to the level it rises TO (P5: HẦM 3 -> HẦM 2 ramp sits on HẦM 2),
            # so match by its low end: within 1.5 m of this level
            bb = f.get_BoundingBox(None)
            if bb is None or abs(bb.Min.Z - z) > 5.0:
                continue
            if bb.Max.Z - bb.Min.Z < 1.5:        # not rising: a flat slab or a WC floor with falls
                continue
            for ref in DB.HostObjectUtils.GetTopFaces(f):
                face = f.GetGeometryObjectFromReference(ref)
                if isinstance(face, DB.PlanarFace) and face.FaceNormal.Z > 0.999:
                    continue                      # flat
                n = face.ComputeNormal(DB.UV(0.5, 0.5))
                if n.Z > 0.999:
                    continue
                pts = []
                for cl in face.GetEdgesAsCurveLoops():
                    for c in cl:
                        pts.extend(_curve_pts(c, tf))
                h = convex_hull(pts)
                if len(h) >= 3 and abs(signed_area(h)) > 15e6:     # >= 15 m2: no WC floors with falls
                    out.append(h)
        except Exception:
            pass
    return out


def walls_on(src, level, min_width_mm=60.0):
    """Centre lines of the walls of the level: [(a, b)] mm segments (arcs as short pieces).
    Thin finish layers (< min_width_mm, e.g. P5 WA_F1_10) are left out."""
    d, tf = src["doc"], src["tf"]
    out = []
    cut = _cut_z(level)
    for w in DB.FilteredElementCollector(d).OfClass(DB.Wall):
        try:
            if not _wall_on(w, level.Id, cut) or w.Width * FT < min_width_mm:
                continue
            lc = w.Location
            if not isinstance(lc, DB.LocationCurve):
                continue
            pts = _curve_pts(lc.Curve, tf)
            for i in range(len(pts) - 1):
                if math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) > 50:
                    out.append((pts[i], pts[i + 1], w.Width * FT))
        except Exception:
            pass
    return out


def merge_walls(segs, outline_loops, ang_tol=0.5, off_tol=60.0):
    """Join collinear overlapping wall lines (the same wall in the A and S files, split walls);
    gaps (doors left as openings in the line) are kept. Lines lying on the outline are dropped."""
    groups = []
    for a, b, wd in segs:
        dx, dy = b[0] - a[0], b[1] - a[1]
        ang = math.degrees(math.atan2(dy, dx)) % 180.0
        ux, uy = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        off = -uy * a[0] + ux * a[1]
        t0, t1 = sorted([ux * a[0] + uy * a[1], ux * b[0] + uy * b[1]])
        hit = None
        for g in groups:
            da = abs(g["ang"] - ang)
            if min(da, 180.0 - da) <= ang_tol and abs(g["off"] - off) <= off_tol:
                hit = g
                break
        if hit is None:
            groups.append({"ang": ang, "off": off, "ux": ux, "uy": uy, "iv": [[t0, t1]], "w": wd})
        else:
            hit["iv"].append([t0, t1])
            hit["w"] = max(hit["w"], wd)
    out = []
    for g in groups:
        iv = sorted(g["iv"])
        merged = [iv[0]]
        for s, e in iv[1:]:
            if s <= merged[-1][1] + 20.0:
                merged[-1][1] = max(merged[-1][1], e)
            else:
                merged.append([s, e])
        nx, ny = -g["uy"], g["ux"]
        for s, e in merged:
            a = (nx * g["off"] + g["ux"] * s, ny * g["off"] + g["uy"] * s)
            b = (nx * g["off"] + g["ux"] * e, ny * g["off"] + g["uy"] * e)
            # on the outline? (middle point close to an outline edge)
            m = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
            near = False
            lim = g["w"] / 2.0 + 400.0
            for lp in outline_loops:
                n = len(lp)
                for i in range(n):
                    if _dist_point_seg(m, lp[i], lp[(i + 1) % n]) <= lim:
                        near = True
                        break
                if near:
                    break
            if not near and math.hypot(b[0] - a[0], b[1] - a[1]) > 200.0:
                out.append([a, b])
    return out


def _add_unique(lst, items, tol=500.0):
    """Append boxes / hulls not already in lst (same centre within tol, similar area): the
    same element often sits in both the architecture and the structure file."""
    for b in items:
        c = centroid(b)
        a = abs(signed_area(b))
        dup = False
        for o in lst:
            oc = centroid(o)
            if math.hypot(c[0] - oc[0], c[1] - oc[1]) < tol and abs(abs(signed_area(o)) - a) < 0.3 * max(a, 1.0):
                dup = True
                break
        if not dup:
            lst.append(b)


def overlay_outline(doc, level_name, opts, lang, cache):
    """Outline of another level from this model + every loaded link (for 'building above')."""
    key = u"%s|%s|%s" % (level_name, opts.get("gap_mm"), opts.get("square_tol_mm"))
    if key in cache:
        return cache[key]
    loops = []
    try:
        ms = matches_for(doc, {"name": level_name, "link": ALL, "level": level_name}, lang)
        prisms = []
        for s, l in ms:
            prisms.extend(model_prisms(s, l, opts)[0])
        if prisms:
            solids, _f = union_all(prisms)
            raw = solid_loops(solids[:1])
            o, h = classify_loops(raw, opts["min_part_m2"], opts["min_void_m2"], False)
            loops, _ff = finish_loops(o, h, opts["gap_mm"], opts["tol_mm"], opts["min_part_m2"],
                                      opts["min_void_m2"], False,
                                      opts["square_tol_mm"] if opts.get("square") else 0.0)
    except Exception:
        loops = []
    cache[key] = loops
    return loops


def details_many(matches, row, opts, outline_loops, lang, notes):
    """Details over every matched (source, level): apartments from the first source that has
    an area plan on that level; lifts + stairs from all of them."""
    det = {"apts": [], "lifts": [], "stairs": [], "lobbies": []}
    if row.get("apartments") or row.get("lobbies"):
        for src, level in matches:
            if area_plans_for(src["doc"], level.Name):
                det["apts"] = apartments(src, level, row, outline_loops, lang, notes)
                break
        else:
            notes.append(T(lang, "no_area_plan", row["name"]))
    if row.get("cores") or row.get("lobbies"):
        for src, level in matches:
            lf, sr = cores(src, level)
            _add_unique(det["lifts"], lf)
            _add_unique(det["stairs"], sr)
    det["columns"], det["ramps"], det["walls"] = [], [], []
    if row.get("walls"):
        segs = []
        for src, level in matches:
            segs.extend(walls_on(src, level))
        det["walls"] = merge_walls(segs, outline_loops)
    for src, level in matches:
        if row.get("columns"):
            _add_unique(det["columns"], columns_on(src, level), 200.0)
        if row.get("ramps"):
            _add_unique(det["ramps"], ramps_on(src, level), 1000.0)
    return _finish_details(det, row, opts, outline_loops, lang, notes)


def details_for(src, level, row, opts, outline_loops, lang, notes):
    return details_many([(src, level)], row, opts, outline_loops, lang, notes)


def _finish_details(det, row, opts, outline_loops, lang, notes):
    if row.get("cores") or row.get("lobbies"):
        if not det["lifts"] and not det["stairs"]:
            notes.append(T(lang, "no_cores", row["name"]))
    if row.get("lobbies"):
        if det["apts"] and (det["lifts"] or det["stairs"]):
            try:
                reach = float(opts.get("lobby_reach_mm", 3000.0)) if row.get("lobby_mode", "lobby") == "lobby" else 0.0
                det["lobbies"] = lobbies(outline_loops, det["apts"], det["lifts"], det["stairs"], reach)
            except Exception as e:
                notes.append(T(lang, "lobby_fail", row["name"], e))
        else:
            notes.append(T(lang, "no_lobby", row["name"]))
    if not row.get("apartments"):
        det["apts"] = []
    else:
        clean_apts = []
        for pts, lab, lpt in det["apts"]:
            s = squarify(pts, opts["apt_square_tol_mm"]) if opts.get("square") else None
            clean_apts.append((s if s is not None else simplify_closed(pts, min(opts["tol_mm"], 100.0)), lab, lpt))
        det["apts"] = clean_apts
    if not row.get("cores"):
        det["lifts"], det["stairs"] = [], []
    return det


# ---------------------------------------------------------------------------
# v0.4 (user 2026-11-13): source "view" = copy what a plan view the user has set up shows (VG, crop,
# links) as 2D lines. Revit's 2D CustomExporter hands back every drawn line (dashes already split),
# read only, no file. Fills / hatches are left out (user: no stair fills).
# ---------------------------------------------------------------------------
def plan_views(doc):
    """[(name, id int)] plan views (not templates) for the picker."""
    out = []
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        try:
            if not v.IsTemplate and v.ViewType in (DB.ViewType.FloorPlan, DB.ViewType.CeilingPlan,
                                                   DB.ViewType.EngineeringPlan, DB.ViewType.AreaPlan):
                out.append((v.Name, iv(v.Id)))
        except Exception:
            pass
    out.sort(key=lambda x: x[0])
    return out


def _view_by_name(doc, name):
    for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
        try:
            if not v.IsTemplate and v.Name == name:
                return v
        except Exception:
            pass
    return None


def view_lines(doc, view):
    """Every line `view` draws (model + links, no annotation, no fill patterns): [(a, b)] mm."""
    segs = []

    class _Ctx(DB.IExportContext2D):
        def Start(self): return True
        def Finish(self): pass
        def IsCanceled(self): return False
        def OnViewBegin(self, n): return DB.RenderNodeAction.Proceed
        def OnViewEnd(self, i): pass
        def OnElementBegin(self, i): return DB.RenderNodeAction.Proceed
        def OnElementEnd(self, i): pass
        def OnElementBegin2D(self, n): return DB.RenderNodeAction.Proceed
        def OnElementEnd2D(self, n): pass
        def OnInstanceBegin(self, n): return DB.RenderNodeAction.Proceed
        def OnInstanceEnd(self, n): pass
        def OnLinkBegin(self, n): return DB.RenderNodeAction.Proceed
        def OnLinkEnd(self, n): pass
        def OnLight(self, n): pass
        def OnRPC(self, n): pass
        def OnFaceBegin(self, n): return DB.RenderNodeAction.Proceed
        def OnFaceEnd(self, n): pass
        def OnMaterial(self, n): pass
        def OnPolymesh(self, n): pass
        def OnFaceEdge2D(self, n): return DB.RenderNodeAction.Proceed
        def OnFaceSilhouette2D(self, n): return DB.RenderNodeAction.Proceed
        def OnCurve(self, n): return DB.RenderNodeAction.Proceed
        def OnPolyline(self, n): return DB.RenderNodeAction.Proceed
        def OnText(self, n): pass

        def OnLineSegment(self, s):
            a, b = s.StartPoint, s.EndPoint
            segs.append(((a.X * FT, a.Y * FT), (b.X * FT, b.Y * FT)))

        def OnPolylineSegments(self, s):
            p = list(s.GetVertices())
            for i in range(len(p) - 1):
                segs.append(((p[i].X * FT, p[i].Y * FT), (p[i + 1].X * FT, p[i + 1].Y * FT)))

    ex = DB.CustomExporter(doc, _Ctx())
    ex.IncludeGeometricObjects = True
    ex.ShouldStopOnError = False
    ex.Export2DIncludingAnnotationObjects = False
    ex.Export2DGeometricObjectsIncludingPatternLines = False
    ex.Export(view)
    return segs


def merge_segments(segs, min_mm=20.0, ang_tol=0.3, off_tol=3.0, join_mm=1.0):
    """Drop duplicates and stubs, join collinear pieces that touch / overlap (dashes keep their gaps)."""
    groups = {}
    for a, b in segs:
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        if L < min_mm:
            continue
        ang = math.degrees(math.atan2(dy, dx)) % 180.0
        if ang > 180.0 - ang_tol:
            ang -= 180.0
        t = math.radians(ang)
        ux, uy = math.cos(t), math.sin(t)
        off = -a[0] * uy + a[1] * ux            # signed distance of the line from (0, 0)
        key = (int(round(ang / ang_tol)), int(round(off / off_tol)))
        s0, s1 = a[0] * ux + a[1] * uy, b[0] * ux + b[1] * uy
        groups.setdefault(key, []).append((min(s0, s1), max(s0, s1), ang, off))
    out = []
    for k, items in groups.items():
        items.sort()
        cur = list(items[0])
        for it in items[1:]:
            if it[0] <= cur[1] + join_mm:
                cur[1] = max(cur[1], it[1])
            else:
                out.append(cur)
                cur = list(it)
        out.append(cur)
    res = []
    for s0, s1, ang, off in out:
        if s1 - s0 < min_mm:
            continue
        t = math.radians(ang)
        ux, uy = math.cos(t), math.sin(t)
        px, py = -uy * off, ux * off
        res.append([(px + ux * s0, py + uy * s0), (px + ux * s1, py + uy * s1)])
    return res


def build_view_row(doc, row, opts, lang, grids_cache, t0):
    name = row["name"]
    notes = []
    v = _view_by_name(doc, row.get("view") or u"")
    if v is None:
        fail(T(lang, "no_view", name, row.get("view") or u"?"))
    raw = view_lines(doc, v)
    t1 = time.time()
    lines = merge_segments(raw)
    if not lines:
        fail(T(lang, "nothing", name))
    pts = [p for s in lines for p in s]
    box = bbox(pts)
    mg = grids_cache.get("model")
    if mg is None:
        mg = grids_cache["model"] = model_grids(doc)
    m = 1500.0
    fbox = (box[0] - m, box[1] - m, box[2] + m, box[3] + m)
    keep = [(g, ab) for g, ab in mg if extend_line_to_box(ab[0], ab[1], fbox) is not None]
    det = {"apts": [], "lifts": [], "stairs": [], "lobbies": [], "dwg": lines,
           "columns": [], "ramps": [], "walls": [], "overlays": []}
    info = {"name": name, "source": "view", "view": v.Name, "raw_lines": len(raw),
            "detail_lines": len(lines), "segments": len(lines), "grids": len(keep),
            "size_m": [round((box[2] - box[0]) / 1000.0, 1), round((box[3] - box[1]) / 1000.0, 1)],
            "read_s": round(t1 - t0, 2), "total_s": round(time.time() - t0, 2),
            "apartments": 0, "lifts": 0, "stairs": 0, "lobbies": 0}
    return {"loops": [], "grids": keep, "box": box, "info": info, "notes": notes, "detail": det}


# ===========================================================================
# 3. One keyplan: source -> loops + grids (read only)
# ===========================================================================
def build_row(doc, row, opts, lang, grids_cache):
    t0 = time.time()
    notes = []
    name = row["name"]
    info = {"name": name, "source": row["source"]}
    if row["source"] == "view":
        return build_view_row(doc, row, opts, lang, grids_cache, t0)
    if row["source"] == "dwg":
        path = row.get("dwg_path") or u""
        import os
        if not os.path.isfile(path):
            fail(T(lang, "no_dwg", name, path))
        layers = (list(row.get("outline_layers") or []) + list(row.get("grid_layers") or [])
                  + list(row.get("detail_layers") or []))
        try:
            data = read_dwg(doc, path, layers, row.get("dwg_unit", "mm"))
        except Exception as e:
            fail(T(lang, "dwg_import", name, e))
        t_read = time.time()
        polys = []
        for lay in row.get("outline_layers") or []:
            for k, v in data.items():
                if k.lower() == lay.lower():
                    polys.extend(v)
        prisms, bad = dwg_prisms(polys, opts["gap_mm"])
        info["dwg_lines"] = len(polys)
        info["read_s"] = round(t_read - t0, 2)
        keep_voids = False
        # grids from axis layers
        segs = []
        for lay in row.get("grid_layers") or []:
            for k, v in data.items():
                if k.lower() == lay.lower():
                    for pts in v:
                        for i in range(len(pts) - 1):
                            segs.append((pts[i], pts[i + 1]))
        merged = [m for m in merge_axis_segments(segs) if m[2] >= float(row.get("min_grid_m", 10.0)) * 1000.0]
        glines = [(m[0], m[1]) for m in merged]
        mode = row.get("grid_names", "auto")
        names = [u""] * len(glines)
        if mode == "model":
            mg = grids_cache.get("model")
            if mg is None:
                mg = grids_cache["model"] = model_grids(doc)
            hit = 0
            for k, (a, b) in enumerate(glines):
                for gname, (p, q) in mg:
                    if _same_line(a, b, p, q):
                        names[k] = gname
                        hit += 1
                        break
            notes.append(T(lang, "grid_names_model", name, hit, len(glines)))
            auto = auto_grid_names(glines)
            for k in range(len(names)):
                if not names[k]:
                    names[k] = auto[k]
        elif mode == "auto":
            names = auto_grid_names(glines)
            if glines:
                notes.append(T(lang, "grid_names_auto", name))
        grids = list(zip(names, glines))
        dwg_detail = []
        for lay in row.get("detail_layers") or []:
            for k, v in data.items():
                if k.lower() == lay.lower():
                    for pts in v:
                        if len(pts) >= 2:
                            dwg_detail.append(pts)
        src = lvl = None
    else:
        dwg_detail = []
        matches = matches_for(doc, row, lang)
        prisms, st = [], {"walls": 0, "floors": 0, "columns": 0, "skipped": 0}
        used = []
        for src, lvl in matches:
            p, s1 = model_prisms(src, lvl, opts)
            prisms.extend(p)
            for k in st:
                st[k] += s1[k]
            if p:
                used.append(src["short"])
        info.update(st)
        info["sources_used"] = used
        src, lvl = matches[0]
        keep_voids = bool(opts.get("voids")) and st["floors"] > 0
        if opts.get("voids") and not keep_voids:
            notes.append(T(lang, "no_voids", name))
        mg = grids_cache.get("model")
        if mg is None:
            mg = grids_cache["model"] = model_grids(doc)
        grids = [(gname, ab) for gname, ab in mg]
    info["pieces"] = len(prisms)
    if not prisms:
        fail(T(lang, "nothing", name))
    t1 = time.time()
    solids, ufail = union_all(prisms)
    if ufail:
        notes.append(T(lang, "union_fail", name, ufail))
    raw = solid_loops(solids[:1])          # pieces that would not join are left out (reported)
    t2 = time.time()
    outers, holes = classify_loops(raw, opts["min_part_m2"], opts["min_void_m2"], keep_voids)
    loops, ofail = finish_loops(outers, holes, opts["gap_mm"], opts["tol_mm"],
                                opts["min_part_m2"], opts["min_void_m2"], keep_voids,
                                opts["square_tol_mm"] if opts.get("square") else 0.0)
    if ofail:
        notes.append(T(lang, "offset_fail", name, int(opts["gap_mm"])))
    if not loops:
        fail(T(lang, "nothing", name))
    allpts = []
    for lp in loops:
        allpts.extend(lp)
    box = bbox(allpts)
    info.update({"raw_loops": len(raw), "outers": len(outers), "voids": len(holes),
                 "segments": sum([len(lp) for lp in loops]),
                 "size_m": [round((box[2] - box[0]) / 1000.0, 1), round((box[3] - box[1]) / 1000.0, 1)],
                 "union_s": round(t2 - t1, 2), "total_s": round(time.time() - t0, 2)})
    # grids crossing the outline box
    keep = []
    m = 1500.0                       # grids on / just outside the edge count too
    fbox = (box[0] - m, box[1] - m, box[2] + m, box[3] + m)
    for gname, (a, b) in grids:
        if extend_line_to_box(a, b, fbox) is not None:
            keep.append((gname, (a, b)))
    info["grids"] = len(keep)
    t3 = time.time()
    if src is not None:
        det = details_many(matches, row, opts, loops, lang, notes)
    else:
        det = {"apts": [], "lifts": [], "stairs": [], "lobbies": []}
    det["dwg"] = dwg_detail
    det.setdefault("columns", [])
    det.setdefault("ramps", [])
    det.setdefault("walls", [])
    det["overlays"] = []
    ocache = grids_cache.setdefault("__overlay__", {})
    for ln in row.get("overlays") or []:
        if ln and ln != row.get("level"):
            for lp in overlay_outline(doc, ln, opts, lang, ocache):
                det["overlays"].append(lp)
    info.update({"apartments": len(det["apts"]), "lifts": len(det["lifts"]), "stairs": len(det["stairs"]),
                 "lobbies": len(det["lobbies"]), "detail_lines": len(dwg_detail),
                 "columns_n": len(det["columns"]), "ramps": len(det["ramps"]), "walls_n": len(det["walls"]), "overlays": len(det["overlays"]),
                 "detail_s": round(time.time() - t3, 2), "total_s": round(time.time() - t0, 2)})
    return {"loops": loops, "grids": keep, "box": box, "info": info, "notes": notes, "detail": det}


def _same_line(a, b, p, q, ang_tol=1.0, off_tol=200.0):
    a1 = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180.0
    a2 = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) % 180.0
    da = abs(a1 - a2)
    if min(da, 180.0 - da) > ang_tol:
        return False
    L = math.hypot(q[0] - p[0], q[1] - p[1])
    if L < 1e-9:
        return False
    d = abs((q[0] - p[0]) * (a[1] - p[1]) - (q[1] - p[1]) * (a[0] - p[0])) / L
    return d <= off_tol


def thin_grids(grids, tol_mm):
    """v0.3 (user 2026-11-13): grids lying on top of each other (several link files each with their
    own grid, e.g. X24 / X13) -> one line. Parallel grids closer than tol_mm (= one bubble width on
    paper, so bubbles never overlap) are merged; the first one keeps its name (host grids come first).
    Returns (kept, [(dropped name, kept name)])."""
    keep, dropped = [], []
    for g in grids:
        a, b = g[1]
        hit = None
        for k in keep:
            if _same_line(a, b, k[1][0], k[1][1], ang_tol=1.0, off_tol=tol_mm):
                hit = k
                break
        if hit is None:
            keep.append(g)
        else:
            dropped.append((g[0], hit[0]))
    return keep, dropped


# ===========================================================================
# 4. Drawing in a legend
# ===========================================================================
def legends(doc):
    out = []
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        if v.ViewType == DB.ViewType.Legend and not v.IsTemplate:
            out.append(v)
    return out


def _owned(doc, view, only_marked=False):
    """Drawn items of a legend (lines, texts, regions, components ...). Elements without a
    category belong to the view itself (deleting one deletes the legend): never listed.
    only_marked: just the lines / texts this tool drew (tagged by _mark)."""
    ids = []
    for e in DB.FilteredElementCollector(doc, view.Id).WhereElementIsNotElementType():
        try:
            if e.Id == view.Id or e.Category is None or e.OwnerViewId != view.Id:
                continue
            if only_marked and not is_marked(e):
                continue
            ids.append(e.Id)
        except Exception:
            pass
    return ids


def new_legend(doc, name, lang, notes, rowname):
    """Copy the emptiest legend, clear what was copied into the NEW one, rename."""
    ls = legends(doc)
    if not ls:
        fail(T(lang, "no_legend"))
    best, bn = None, None
    for v in ls:
        n = DB.FilteredElementCollector(doc, v.Id).GetElementCount()
        if bn is None or n < bn:
            best, bn = v, n
    nid = best.Duplicate(DB.ViewDuplicateOption.Duplicate)
    nv = doc.GetElement(nid)
    junk = _owned(doc, nv)
    if junk:
        from System.Collections.Generic import List
        lst = List[DB.ElementId]()
        for i in junk:
            lst.Add(i)
        doc.Delete(lst)
        notes.append(T(lang, "legend_dirty", rowname, len(junk)))
    nv.Name = name
    return nv


def _line_style(doc, name, lang, notes):
    cat = doc.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Lines)
    first = None
    for sc in cat.SubCategories:
        gs = sc.GetGraphicsStyle(DB.GraphicsStyleType.Projection)
        if first is None and sc.Name == u"<Thin Lines>":
            first = gs
        if sc.Name == name:
            return gs
    if first is None:
        for sc in cat.SubCategories:
            first = sc.GetGraphicsStyle(DB.GraphicsStyleType.Projection)
            break
    notes.append(T(lang, "style_missing", name, first.Name if first else "?"))
    return first


def _text_type(doc, name, lang, notes):
    fallback = None
    for t in DB.FilteredElementCollector(doc).OfClass(DB.TextNoteType):
        n = ename(t)
        if n == name:
            return t
        if fallback is None and n.startswith(u"AV_") and u"0.8" in n:
            fallback = t
    if fallback is None:
        fallback = doc.GetElement(doc.GetDefaultElementTypeId(DB.ElementTypeGroup.TextNoteType))
    notes.append(T(lang, "text_missing", name, ename(fallback)))
    return fallback


# Detail lines have no Comments parameter, so the tool tags what it draws with an extensible-
# storage entity (no visible data; only this schema's presence matters).
SCHEMA_GUID = "8d2f6a51-3c7e-4b19-a0e4-5f1c9b7d2e64"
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
        sb.SetSchemaName("AV_Keyplan")
        sb.SetDocumentation("Items drawn by the NPV_Tool Keyplan button")
        sb.AddSimpleField("tag", String)
        s = sb.Finish()
    del _schema_cache[:]
    _schema_cache.append(s)
    return s


def _mark(e):
    try:
        from Autodesk.Revit.DB.ExtensibleStorage import Entity
        e.SetEntity(Entity(_schema()))
        return True
    except Exception:
        return False


def is_marked(e):
    try:
        return e.GetEntity(_schema()).IsValid()
    except Exception:
        return False


# v0.2 (2026-10-29): the legend VIEW itself carries the same entity, with "tag" = JSON
# {"origin": [x, y] model mm drawn at the legend's (0, 0), "source", "link", "level"}, so
# other tools (Dàn trang hoàn thiện) can put a "you are here" mark on a sheet over the legend.
def set_origin(view, shift, row, copy_of=u""):
    """copy_of: name of the keyplan this legend copies (Dàn trang's per-sheet copy with a filled
    mark); copies are left out of keyplan lists."""
    import json
    try:
        from System import String
        from Autodesk.Revit.DB.ExtensibleStorage import Entity
        ent = Entity(_schema())
        tag = json.dumps({"origin": [round(shift[0], 2), round(shift[1], 2)],
                          "source": row.get("source") or u"model", "link": row.get("link") or u"",
                          "level": row.get("level") or u"", "v": VERSION, "copy_of": copy_of or u""})
        ent.Set[String]("tag", tag)
        view.SetEntity(ent)
        return True
    except Exception:
        return False


def keyplan_info(doc, view):
    """READ-ONLY (never makes the schema). None = not drawn by this tool.
    {"ready": False} = a keyplan drawn before v0.2 (no saved position: redraw it once).
    {"ready": True, "origin": (x, y) mm, "source", "link", "level"}."""
    import json
    try:
        from System import Guid, String
        from Autodesk.Revit.DB.ExtensibleStorage import Schema
        s = Schema.Lookup(Guid(SCHEMA_GUID))
    except Exception:
        return None
    if s is None or view is None or view.ViewType != DB.ViewType.Legend:
        return None
    try:
        ent = view.GetEntity(s)
        if ent.IsValid():
            d = json.loads(ent.Get[String]("tag") or u"{}")
            o = d.get("origin")
            if o and len(o) == 2:
                return {"ready": True, "origin": (float(o[0]), float(o[1])),
                        "source": d.get("source") or u"model", "link": d.get("link") or u"",
                        "level": d.get("level") or u"", "copy_of": d.get("copy_of") or u""}
    except Exception:
        pass
    for e in DB.FilteredElementCollector(doc, view.Id).WhereElementIsNotElementType():
        try:
            if e.Id != view.Id and e.GetEntity(s).IsValid():
                return {"ready": False}
        except Exception:
            pass
    return None


def _xyz(p, shift):
    return DB.XYZ((p[0] - shift[0]) / FT, (p[1] - shift[1]) / FT, 0)


def draw(doc, view, built, opts, scale, styles, ttype):
    """Detail lines, grid lines, bubbles and names in `view`. Returns counts."""
    box = built["box"]
    shift = ((box[0] + box[2]) / 2.0, (box[1] + box[3]) / 2.0)
    n_lines = n_grid = n_text = 0
    n_merged = []
    for lp in built["loops"]:
        n = len(lp)
        for i in range(n):
            a, b = lp[i], lp[(i + 1) % n]
            if math.hypot(b[0] - a[0], b[1] - a[1]) < 2.0:
                continue
            dc = doc.Create.NewDetailCurve(view, DB.Line.CreateBound(_xyz(a, shift), _xyz(b, shift)))
            dc.LineStyle = styles["outline"]
            _mark(dc)
            n_lines += 1
    if opts.get("grids") and built["grids"]:
        ext = opts["grid_ext_mm"] * scale
        r = opts["bubble_mm"] / 2.0 * scale
        gbox = (box[0] - ext, box[1] - ext, box[2] + ext, box[3] + ext)
        topt = DB.TextNoteOptions(ttype.Id)
        topt.HorizontalAlignment = DB.HorizontalTextAlignment.Center
        topt.VerticalAlignment = DB.VerticalTextAlignment.Middle
        glist, n_merged = thin_grids(built["grids"], opts["bubble_mm"] * scale)
        for gname, (a, b) in glist:
            seg = extend_line_to_box(a, b, gbox)
            if seg is None:
                continue
            p, q = seg
            dc = doc.Create.NewDetailCurve(view, DB.Line.CreateBound(_xyz(p, shift), _xyz(q, shift)))
            dc.LineStyle = styles["grid"]
            _mark(dc)
            n_grid += 1
            mode = opts.get("bubbles", "top_left")
            if mode == "none" or not gname:
                continue
            # which end is top / left
            vert = abs(q[0] - p[0]) < abs(q[1] - p[1])
            if vert:
                first, second = (q, p) if q[1] > p[1] else (p, q)       # first = top
            else:
                first, second = (p, q) if p[0] < q[0] else (q, p)       # first = left
            ends = {"top_left": [first], "bottom_right": [second], "both": [first, second]}.get(mode, [first])
            for e, o in [(first, second), (second, first)]:
                if e not in ends:
                    continue
                L = math.hypot(e[0] - o[0], e[1] - o[1])
                ux, uy = (e[0] - o[0]) / L, (e[1] - o[1]) / L
                c = (e[0] + ux * r, e[1] + uy * r)
                arc = DB.Arc.Create(DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, _xyz(c, shift)),
                                    r / FT, 0.0, 2 * math.pi)
                bc = doc.Create.NewDetailCurve(view, arc)
                bc.LineStyle = styles["bubble"]
                _mark(bc)
                tn = DB.TextNote.Create(doc, view.Id, _xyz(c, shift), gname, topt)
                _mark(tn)
                n_text += 1
    cnt = draw_detail(doc, view, built, opts, styles, ttype, shift)
    cnt.update({"lines": n_lines, "grid_lines": n_grid, "bubbles": n_text,
                "grids_merged": [u"%s->%s" % (d, k) for d, k in n_merged]})
    return cnt


def _poly(doc, view, pts, style, shift, closed=True):
    n = 0
    m = len(pts)
    for i in range(m if closed else m - 1):
        a, b = pts[i], pts[(i + 1) % m]
        if math.hypot(b[0] - a[0], b[1] - a[1]) < 2.0:
            continue
        dc = doc.Create.NewDetailCurve(view, DB.Line.CreateBound(_xyz(a, shift), _xyz(b, shift)))
        dc.LineStyle = style
        _mark(dc)
        n += 1
    return n


def draw_detail(doc, view, built, opts, styles, ttype, shift):
    """Lobbies (fill or outline) first, then apartments + labels, lifts (box + X), stairs,
    DWG detail layers."""
    det = built.get("detail") or {}
    c = {"apartments": 0, "apt_labels": 0, "lifts": 0, "stairs": 0, "lobbies": 0, "detail_lines": 0}
    fill = styles.get("fill")
    for outer, holes in det.get("lobbies", []):
        done = False
        if fill is not None:
            try:
                from System.Collections.Generic import List
                lst = List[DB.CurveLoop]()
                for lp in [outer] + list(holes):
                    cl = DB.CurveLoop()
                    n = len(lp)
                    for i in range(n):
                        a, b = lp[i], lp[(i + 1) % n]
                        if math.hypot(b[0] - a[0], b[1] - a[1]) >= 2.0:
                            cl.Append(DB.Line.CreateBound(_xyz(a, shift), _xyz(b, shift)))
                    lst.Add(cl)
                fr = DB.FilledRegion.Create(doc, fill.Id, view.Id, lst)
                _mark(fr)
                done = True
            except Exception:
                done = False
        if not done:
            _poly(doc, view, outer, styles["lobby"], shift)
            for h in holes:
                _poly(doc, view, h, styles["lobby"], shift)
        c["lobbies"] += 1
    if det.get("apts"):
        topt = DB.TextNoteOptions(ttype.Id)
        topt.HorizontalAlignment = DB.HorizontalTextAlignment.Center
        topt.VerticalAlignment = DB.VerticalTextAlignment.Middle
        for pts, lab, lpt in det["apts"]:
            _poly(doc, view, simplify_closed(pts, min(opts["tol_mm"], 100.0)), styles["apt"], shift)
            c["apartments"] += 1
            if lab:
                tn = DB.TextNote.Create(doc, view.Id, _xyz(lpt, shift), lab, topt)
                _mark(tn)
                c["apt_labels"] += 1
    for box in det.get("lifts", []):
        _poly(doc, view, box, styles["core"], shift)
        if opts.get("lift_cross"):
            _poly(doc, view, [box[0], box[2]], styles["core"], shift, closed=False)
            _poly(doc, view, [box[1], box[3]], styles["core"], shift, closed=False)
        c["lifts"] += 1
    for hull in det.get("stairs", []):
        _poly(doc, view, hull, styles["core"], shift)
        c["stairs"] += 1
    for pts in det.get("dwg", []):
        c["detail_lines"] += _poly(doc, view, pts, styles["detail"], shift, closed=False)
    c["columns"] = c["ramps"] = c["overlays"] = c["walls"] = 0
    for seg in det.get("walls", []):
        c["walls"] += _poly(doc, view, seg, styles["wall"], shift, closed=False)
    for box in det.get("columns", []):
        _poly(doc, view, box, styles["column"], shift)
        c["columns"] += 1
    for h in det.get("ramps", []):
        _poly(doc, view, h, styles["ramp"], shift)
        c["ramps"] += 1
    for lp in det.get("overlays", []):
        _poly(doc, view, lp, styles["overlay"], shift)
        c["overlays"] += 1
    return c


def filled_region_type(doc, name):
    for t in DB.FilteredElementCollector(doc).OfClass(DB.FilledRegionType):
        if ename(t) == name:
            return t
    return None


def filled_region_type_names(doc):
    out = []
    for t in DB.FilteredElementCollector(doc).OfClass(DB.FilledRegionType):
        out.append(ename(t))
    out.sort()
    return out


# ===========================================================================
# 5. Helpers for the window (read only)
# ===========================================================================
ROLES = [("basement", u"KEYPLAN TẦNG HẦM"), ("ground", u"KEYPLAN TẦNG 1"), ("typical", u"KEYPLAN TẦNG CĂN HỘ")]


def _strip(s):
    import unicodedata
    s = unicodedata.normalize("NFD", s or u"")
    out = u""
    for c in s:
        if unicodedata.category(c) != "Mn":
            out += c
    return out.upper().replace(u"Đ", u"D")


def guess_rows(doc):
    """Suggested 3 rows (basement / ground / apartment): for each role the first source (this
    model, then loaded links) that has walls on a fitting level. Missing roles get an empty level."""
    found = {}
    # all files first (federated models such as P5_A_Tong hold nothing themselves)
    cands = [{"key": ALL, "levels": levels_all(doc)}]
    for s in sources(doc):
        if s["loaded"]:
            cands.append({"key": s["key"], "levels": None, "doc": s["doc"]})
    for s in cands:
        lv = s["levels"] if s["levels"] is not None else levels_for(s["doc"])
        lv = [l for l in lv if l[2] > 0]
        if not lv:
            continue
        below = [l for l in lv if l[1] < -500 or u"HAM" in _strip(l[0])]
        near = [l for l in lv if abs(l[1]) <= 1500 and l not in below]
        above = [l for l in lv if l[1] > 1500 and l not in below]
        if below and "basement" not in found:
            best = sorted(below, key=lambda l: (-l[2], l[1]))[0]
            found["basement"] = (s["key"], best[0])
        if near and "ground" not in found:
            found["ground"] = (s["key"], sorted(near, key=lambda l: -l[2])[0][0])
        if above and "typical" not in found:
            found["typical"] = (s["key"], sorted(above, key=lambda l: -l[2])[0][0])
    rows = []
    for role, name in ROLES:
        link, level = found.get(role, (u"", u""))
        r = dict(ROW_DEFAULTS)
        r.update({"name": name, "role": role, "link": link, "level": level, "on": bool(level)})
        if role == "basement" and "ground" in found:
            # basement alone is one big slab: show the building above (dashed) and the cores
            r.update({"overlays": [found["ground"][1]], "cores": True})
        rows.append(r)
    return rows


def line_style_names(doc):
    cat = doc.Settings.Categories.get_Item(DB.BuiltInCategory.OST_Lines)
    out = []
    for sc in cat.SubCategories:
        out.append(sc.Name)
    out.sort()
    return out


def text_type_names(doc):
    out = []
    for t in DB.FilteredElementCollector(doc).OfClass(DB.TextNoteType):
        out.append(ename(t))
    out.sort()
    return out


def row_signature(row, o):
    """What a row's outline depends on (window cache key)."""
    keys = ["source", "view", "link", "level", "dwg_path", "dwg_unit", "min_grid_m", "grid_names",
            "apartments", "area_plan", "apt_label", "cores", "lobbies", "lobby_mode", "ramps", "columns", "walls"]
    parts = [u"%s" % row.get(k) for k in keys]
    parts.append(u",".join(row.get("outline_layers") or []))
    parts.append(u",".join(row.get("grid_layers") or []))
    parts.append(u",".join(row.get("detail_layers") or []))
    parts.append(u",".join(row.get("overlays") or []))
    for k in ("gap_mm", "tol_mm", "min_part_m2", "min_void_m2", "voids", "min_floor_m2", "lobby_reach_mm",
              "square", "square_tol_mm", "apt_square_tol_mm"):
        parts.append(u"%s" % o.get(k))
    if row.get("source") == "dwg":
        try:
            import os
            parts.append(u"%s" % os.path.getmtime(row.get("dwg_path") or u""))
        except Exception:
            pass
    return u"|".join(parts)


def fit_scale(built, o):
    box = built["box"]
    w, h = box[2] - box[0], box[3] - box[1]
    if o["scale"]:
        return o["scale"], True
    s = pick_scale(w + 2 * o["grid_ext_mm"] * 1000, h + 2 * o["grid_ext_mm"] * 1000, o["fit_w_mm"], o["fit_h_mm"])
    fits = w / s <= o["fit_w_mm"] and h / s <= o["fit_h_mm"]
    return s, fits


def preview_row(doc, row, inputs, lang="en", cache=None):
    """Outline + grids of ONE row (read only; a DWG import is rolled back). Uses / fills cache."""
    o = _opts(inputs)
    r = dict(ROW_DEFAULTS)
    r.update(row)
    sig = row_signature(r, o)
    if cache is not None and sig in cache:
        return cache[sig]
    gc = {} if cache is None else cache.setdefault("__grids__", {})
    b = build_row(doc, r, o, lang, gc)
    if cache is not None:
        cache[sig] = b
    return b


# ===========================================================================
# 6. Run
# ===========================================================================
def _opts(inputs):
    o = dict(DEFAULTS)
    for k, v in (inputs or {}).items():
        o[k] = v
    rows = []
    for r in o.get("rows") or []:
        if not r.get("on", True):          # unticked rows in the window
            continue
        rr = dict(ROW_DEFAULTS)
        rr.update(r)
        rows.append(rr)
    o["rows"] = rows
    for k in ("gap_mm", "tol_mm", "min_part_m2", "min_void_m2", "min_floor_m2",
              "fit_w_mm", "fit_h_mm", "bubble_mm", "grid_ext_mm", "lobby_reach_mm",
              "square_tol_mm", "apt_square_tol_mm"):
        o[k] = float(o[k])
    o["scale"] = int(o.get("scale") or 0)
    return o


def _unique(doc, name):
    taken = set()
    for v in DB.FilteredElementCollector(doc).OfClass(DB.View):
        try:
            taken.add(v.Name)
        except Exception:
            pass
    if name not in taken:
        return name, None
    k = 2
    while u"%s (%d)" % (name, k) in taken:
        k += 1
    return u"%s (%d)" % (name, k), name


def _legend_by_name(doc, name):
    for v in legends(doc):
        if v.Name == name:
            return v
    return None


def run(doc, uidoc=None, inputs=None, cache=None):
    """cache: the window's preview cache (row_signature -> built); rows already previewed with
    the same settings are not read again."""
    o = _opts(inputs)
    lang = o.get("lang", "en")
    rows = o["rows"]
    if not rows:
        fail(T(lang, "no_rows"))
    seen = set()
    for i, r in enumerate(rows):
        if not (r.get("name") or u"").strip():
            fail(T(lang, "no_name", i + 1))
        if r["name"] in seen:
            fail(T(lang, "name_twice", r["name"]))
        seen.add(r["name"])
    t0 = time.time()
    notes = []
    out_rows = []
    grids_cache = {} if cache is None else cache.setdefault("__grids__", {})
    built = []
    # 1. read every source (read only; DWG imports are rolled back here)
    for r in rows:
        try:
            sig = row_signature(r, o)
            b = cache.get(sig) if cache is not None else None
            if b is None:
                b = build_row(doc, r, o, lang, grids_cache)
                if cache is not None:
                    cache[sig] = b
        except Exception as e:
            msg = u"%s" % e
            # our own messages already start with the row name
            notes.append(msg if (u"'%s'" % r["name"]) in msg else T(lang, "failed", r["name"], e))
            out_rows.append({"name": r["name"], "ok": False, "error": msg})
            continue
        s, fits = fit_scale(b, o)
        if not o["scale"] and not fits:
            notes.append(T(lang, "big_scale", r["name"], s, int(o["fit_w_mm"]), int(o["fit_h_mm"])))
        b = dict(b)
        b["scale"] = s
        b["row"] = r
        notes.extend(b["notes"])
        built.append(b)
    if o.get("preview_only"):
        res_rows = []
        for b in built:
            d = dict(b["info"])
            d["scale"] = b["scale"]
            d["loops"] = [[(round(p[0]), round(p[1])) for p in lp] for lp in b["loops"]]
            d["grid_lines"] = [[g[0], [round(g[1][0][0]), round(g[1][0][1])], [round(g[1][1][0]), round(g[1][1][1])]] for g in b["grids"]]
            det = b.get("detail") or {}
            rnd = lambda lp: [(round(p[0]), round(p[1])) for p in lp]   # noqa: E731
            d["detail"] = {"apts": [[rnd(a[0]), a[1], [round(a[2][0]), round(a[2][1])]] for a in det.get("apts", [])],
                           "lifts": [rnd(x) for x in det.get("lifts", [])],
                           "stairs": [rnd(x) for x in det.get("stairs", [])],
                           "lobbies": [[rnd(o), [rnd(h) for h in hs]] for o, hs in det.get("lobbies", [])],
                           "dwg": [rnd(x) for x in det.get("dwg", [])],
                           "columns": [rnd(x) for x in det.get("columns", [])],
                           "ramps": [rnd(x) for x in det.get("ramps", [])],
                           "walls": [rnd(x) for x in det.get("walls", [])],
                           "overlays": [rnd(x) for x in det.get("overlays", [])]}
            res_rows.append(d)
        return {"version": VERSION, "preview": True, "rows": res_rows + [r for r in out_rows],
                "notes": notes, "seconds": round(time.time() - t0, 2)}
    if not built:
        return {"version": VERSION, "rows": out_rows, "notes": notes, "made": 0}
    # 2. draw
    tg = DB.TransactionGroup(doc, "AV Keyplan")
    tg.Start()
    made = 0
    try:
        t = DB.Transaction(doc, "AV Keyplan - draw")
        t.Start()
        styles = {"outline": _line_style(doc, o["outline_style"], lang, notes),
                  "grid": _line_style(doc, o["grid_style"], lang, notes),
                  "bubble": _line_style(doc, o["bubble_style"], lang, notes)}
        need = {"apt": False, "core": False, "lobby": False, "detail": False}
        for b in built:
            dt = b.get("detail") or {}
            need["apt"] = need["apt"] or bool(dt.get("apts"))
            need["core"] = need["core"] or bool(dt.get("lifts") or dt.get("stairs"))
            need["lobby"] = need["lobby"] or bool(dt.get("lobbies"))
            need["detail"] = need["detail"] or bool(dt.get("dwg"))
            need["column"] = need.get("column") or bool(dt.get("columns"))
            need["wall"] = need.get("wall") or bool(dt.get("walls"))
            need["ramp"] = need.get("ramp") or bool(dt.get("ramps"))
            need["overlay"] = need.get("overlay") or bool(dt.get("overlays"))
        for key in ("apt", "core", "lobby", "detail", "column", "ramp", "overlay", "wall"):     # look up (and report) only what is used
            styles[key] = _line_style(doc, o[key + "_style"], lang, notes) if need[key] else styles["outline"]
        styles["fill"] = None
        if need["lobby"] and o.get("lobby_fill"):
            styles["fill"] = filled_region_type(doc, o["lobby_fill"])
            if styles["fill"] is None:
                notes.append(T(lang, "fill_missing", o["lobby_fill"]))
        ttype = _text_type(doc, o["text_type"], lang, notes)
        for b in built:
            r = b["row"]
            st = DB.SubTransaction(doc)
            st.Start()
            try:
                view = None
                if o.get("update"):
                    view = _legend_by_name(doc, r["name"])
                    if view is not None:
                        old = _owned(doc, view, only_marked=True)
                        if old:
                            from System.Collections.Generic import List
                            lst = List[DB.ElementId]()
                            for i in old:
                                lst.Add(i)
                            doc.Delete(lst)
                        notes.append(T(lang, "updated", r["name"], len(old)))
                if view is None:
                    nm, clash = _unique(doc, r["name"])
                    if clash:
                        notes.append(T(lang, "exists", r["name"], nm))
                    view = new_legend(doc, nm, lang, notes, r["name"])
                view.Scale = b["scale"]
                cnt = draw(doc, view, b, o, b["scale"], styles, ttype)
                if cnt.get("grids_merged"):
                    notes.append(T(lang, "grids_merged", r["name"], len(cnt["grids_merged"]),
                                   u", ".join(cnt["grids_merged"])))
                bx = b["box"]
                set_origin(view, ((bx[0] + bx[2]) / 2.0, (bx[1] + bx[3]) / 2.0), r)
                st.Commit()
                made += 1
                d = dict(b["info"])
                d.update(cnt)
                d.update({"ok": True, "legend": view.Name, "legend_id": iv(view.Id), "scale": b["scale"]})
                out_rows.append(d)
            except Exception as e:
                st.RollBack()
                notes.append(T(lang, "failed", r["name"], e))
                out_rows.append({"name": r["name"], "ok": False, "error": u"%s" % e})
        t.Commit()
        tg.Assimilate()
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise
    return {"version": VERSION, "rows": out_rows, "notes": notes, "made": made,
            "seconds": round(time.time() - t0, 2)}


# ===========================================================================
# 7. Mark the callouts of a sheet on its keyplan (v0.3, user 2026-11-13)
# ===========================================================================
# Run with a sheet open: every plan / callout viewport on the sheet gets a thick red box over the
# keyplan legend placed on the same sheet, plus its name on a leader. The mark is drawn ON THE SHEET
# (one keyplan legend sits on many sheets), tagged, and replaced on a re-run.
MARK_DEFAULTS = {
    "lang": "en",
    "mark_line": u"",            # line style name; "" = red override
    "mark_weight": 8,            # pen weight of the override (thick)
    "mark_rgb": (255, 0, 0),
    "mark_label": True,          # name on a leader
    "text_type": u"",            # "" = keyplan text type, else the default
    "label_gap_mm": 8.0,         # text this far from the box (paper)
    "dry_run": False,            # True = only report what would be marked
}
PLAN_TYPES = ("FloorPlan", "CeilingPlan", "AreaPlan", "EngineeringPlan")


def _norm_lvl(s):
    return u" ".join((s or u"").upper().split())


def _view_title(v):
    """Room name for the label: title on sheet if set, else the view name; the Dàn trang suffix
    ('… - TƯỜNG, SÀN (2)' / '… - TRẦN') and a copy number '(2)' are cut off."""
    import re
    t = None
    try:
        p = v.get_Parameter(DB.BuiltInParameter.VIEW_DESCRIPTION)
        t = p.AsString() if p is not None else None
    except Exception:
        t = None
    t = (t or u"").strip() or v.Name
    t = t.split(u" - ")[0]
    return re.sub(u"\\s*\\(\\d+\\)\\s*$", u"", t).strip() or v.Name


def sheet_targets(doc, sheet, lang="en"):
    """READ-ONLY: (keyplans [(viewport, legend, info)], plans [(viewport, view)], notes)."""
    kps, plans, notes = [], [], []
    for vid in sheet.GetAllViewports():
        vp = doc.GetElement(vid)
        v = doc.GetElement(vp.ViewId) if vp is not None else None
        if v is None:
            continue
        if v.ViewType == DB.ViewType.Legend:
            info = keyplan_info(doc, v)
            if info is None:
                continue
            if not info.get("ready"):
                notes.append(T(lang, "mk_old", v.Name))
            elif info.get("source") == "dwg":
                notes.append(T(lang, "mk_dwg", v.Name))
            else:
                kps.append((vp, v, info))
        elif str(v.ViewType) in PLAN_TYPES:
            if v.CropBoxActive:
                plans.append((vp, v))
            else:
                notes.append(T(lang, "mk_nocrop", v.Name))
    return kps, plans, notes


def _pick_keyplan(kps, view):
    if len(kps) == 1:
        return kps[0], True
    lv = _norm_lvl(view.GenLevel.Name) if view.GenLevel is not None else u""
    for k in kps:
        if lv and _norm_lvl(k[2].get("level")) == lv:
            return k, True
    return kps[0], False


def mark_sheet(doc, sheet, inputs=None, own_tx=True):
    """Thick box + leader label on `sheet` over its keyplan for each plan/callout viewport.
    Modifies the model (one transaction) unless dry_run. Old marks of this tool on the sheet are
    replaced. Returns {"marked": [...], "removed": n, "notes": [...]}."""
    import av_dan_trang as dt
    o = dict(MARK_DEFAULTS)
    o.update(inputs or {})
    lang = o.get("lang", "en")
    if sheet is None or not isinstance(sheet, DB.ViewSheet):
        fail(T(lang, "mk_no_sheet"))
    kps, plans, notes = sheet_targets(doc, sheet, lang)
    if not kps:
        fail(T(lang, "mk_no_kp", sheet.SheetNumber))
    if not plans:
        fail(T(lang, "mk_no_plan", sheet.SheetNumber))
    k_mm = 1.0 / FT                                   # paper mm -> sheet feet
    jobs = []
    for vp, v in plans:
        (kvp, kv, info), sure = _pick_keyplan(kps, v)
        if not sure:
            notes.append(T(lang, "mk_guess", v.Name, kv.Name))
        c = kvp.GetBoxCenter()
        f = dt.keyplan_to_sheet(kv, info, c.X * FT, c.Y * FT)
        pts = [f(p) for p in dt.callout_outline_ft(v, rect=True)]
        xs, ys = [p.X for p in pts], [p.Y for p in pts]
        box = (min(xs), min(ys), max(xs), max(ys))
        kb = kvp.GetBoxOutline()
        # floor + ceiling plan of the same room -> one box (within 1 mm on paper)
        if [j for j in jobs if max([abs(j["box"][i] - box[i]) for i in range(4)]) * FT < 1.0]:
            continue
        jobs.append({"view": v, "legend": kv, "box": box,
                     "kp_c": ((kb.MinimumPoint.X + kb.MaximumPoint.X) / 2.0,
                              (kb.MinimumPoint.Y + kb.MaximumPoint.Y) / 2.0),
                     "label": _view_title(v) if o.get("mark_label") else u""})
    old = [e.Id for e in DB.FilteredElementCollector(doc, sheet.Id).WhereElementIsNotElementType()
           if e.OwnerViewId == sheet.Id and is_marked(e)]
    report = [{"view": j["view"].Name, "keyplan": j["legend"].Name, "label": j["label"],
               "box_mm": [round(x * FT, 1) for x in j["box"]]} for j in jobs]
    if o.get("dry_run"):
        return {"marked": report, "removed": len(old), "notes": notes, "dry_run": True}
    if not own_tx:
        made = _draw_marks(doc, sheet, jobs, old, o, notes, lang, dt)
        return {"marked": report, "removed": len(old), "notes": notes, "ids": made}
    t = DB.Transaction(doc, "AV Keyplan - mark sheet")
    _start_logged(t, notes)
    try:
        made = _draw_marks(doc, sheet, jobs, old, o, notes, lang, dt)
        _commit_checked(t, lang)
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    _check_kept(doc, made, lang, notes)
    return {"marked": report, "removed": len(old), "notes": notes, "ids": made}


def _make_preproc(notes):
    """Failure preprocessor: warnings go to the notes and are dismissed (so Revit can't drop the
    change on a warning dialog); errors go to the notes and are left to Revit."""
    class _P(DB.IFailuresPreprocessor):
        def PreprocessFailures(self, fa):
            for f in fa.GetFailureMessages():
                try:
                    sev = f.GetSeverity()
                    notes.append(u"Revit: %s" % f.GetDescriptionText())
                    if sev == DB.FailureSeverity.Warning:
                        fa.DeleteWarning(f)
                except Exception:
                    pass
            return DB.FailureProcessingResult.Continue
    return _P()


def _start_logged(t, notes):
    t.Start()
    try:
        fo = t.GetFailureHandlingOptions()
        fo.SetFailuresPreprocessor(_make_preproc(notes))
        fo.SetClearAfterRollback(True)
        t.SetFailureHandlingOptions(fo)
    except Exception:
        pass


def _commit_checked(t, lang):
    st = t.Commit()
    if st != DB.TransactionStatus.Committed:
        fail(T(lang, "mk_not_saved", u"%s" % st))


def _check_kept(doc, ids, lang, notes):
    """v0.4 (user 2026-11-13: marks 'disappear right after'): count what is still there."""
    gone = 0
    for i in ids:
        try:
            e = doc.GetElement(i)
            if e is None or not e.IsValidObject:
                gone += 1
        except Exception:
            gone += 1
    if gone:
        notes.append(T(lang, "mk_gone", gone, len(ids)))


def mark_sheets(doc, sheets, inputs=None):
    """Many sheets in one transaction (one Ctrl+Z); a sheet that can't be marked is reported and
    skipped. Returns {"sheets": [{"number", "name", "marked", "removed", "error"}], "notes"}."""
    o = dict(MARK_DEFAULTS)
    o.update(inputs or {})
    lang = o.get("lang", "en")
    out, notes, made = [], [], []
    t = DB.Transaction(doc, "AV Keyplan - mark sheets")
    _start_logged(t, notes)
    try:
        for sh in sheets:
            st = DB.SubTransaction(doc)
            st.Start()
            try:
                r = mark_sheet(doc, sh, dict(o, dry_run=False), own_tx=False)
                st.Commit()
                made.extend(r.get("ids") or [])
                out.append({"number": sh.SheetNumber, "name": sh.Name, "marked": len(r["marked"]),
                            "removed": r["removed"], "error": u""})
                notes.extend([u"%s: %s" % (sh.SheetNumber, n) for n in r["notes"]])
            except Exception as e:
                st.RollBack()
                out.append({"number": sh.SheetNumber, "name": sh.Name, "marked": 0, "removed": 0,
                            "error": u"%s" % e})
        _commit_checked(t, lang)
    except Exception:
        if t.HasStarted() and not t.HasEnded():
            t.RollBack()
        raise
    _check_kept(doc, made, lang, notes)
    return {"sheets": out, "notes": notes}


def _draw_marks(doc, sheet, jobs, old, o, notes, lang, dt):
    """Boxes + labels on `sheet` (inside an open transaction). Returns the new element ids."""
    made = []
    k_mm = 1.0 / FT                                   # paper mm -> sheet feet
    if True:
        if old:
            from System.Collections.Generic import List
            lst = List[DB.ElementId]()
            for i in old:
                lst.Add(i)
            doc.Delete(lst)
        style = dt.line_style_by_name(doc, o["mark_line"]) if o.get("mark_line") else None
        if o.get("mark_line") and style is None:
            notes.append(T(lang, "style_missing", o["mark_line"], u"red override"))
        ogs = DB.OverrideGraphicSettings()
        col = DB.Color(*[int(x) for x in o["mark_rgb"]])
        ogs.SetProjectionLineColor(col)
        if style is None:
            ogs.SetProjectionLineWeight(int(o["mark_weight"]))
        ogs_t = DB.OverrideGraphicSettings()
        ogs_t.SetProjectionLineColor(col)
        ttype = None
        if o.get("text_type"):
            ttype = _text_type(doc, o["text_type"], lang, notes)
        if ttype is None:
            ttype = _text_type(doc, DEFAULTS["text_type"], lang, [])
        if ttype is None:
            ttype = doc.GetElement(doc.GetDefaultElementTypeId(DB.ElementTypeGroup.TextNoteType))
        gap = float(o["label_gap_mm"]) * k_mm
        for j in jobs:
            x0, y0, x1, y1 = j["box"]
            cs = [DB.XYZ(x0, y0, 0), DB.XYZ(x1, y0, 0), DB.XYZ(x1, y1, 0), DB.XYZ(x0, y1, 0)]
            for i in range(4):
                dc = doc.Create.NewDetailCurve(sheet, DB.Line.CreateBound(cs[i], cs[(i + 1) % 4]))
                if style is not None:
                    dc.LineStyle = style
                sheet.SetElementOverrides(dc.Id, ogs)
                _mark(dc)
                made.append(dc.Id)
            if j["label"]:
                # label away from the keyplan's middle, so it lands outside the drawing
                mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
                sx = 1.0 if mx >= j["kp_c"][0] else -1.0
                sy = 1.0 if my >= j["kp_c"][1] else -1.0
                attach = DB.XYZ(x1 if sx > 0 else x0, y1 if sy > 0 else y0, 0)
                pos = DB.XYZ(attach.X + sx * gap, attach.Y + sy * gap, 0)
                topt = DB.TextNoteOptions(ttype.Id)
                topt.HorizontalAlignment = (DB.HorizontalTextAlignment.Left if sx > 0
                                            else DB.HorizontalTextAlignment.Right)
                tn = DB.TextNote.Create(doc, sheet.Id, pos, j["label"], topt)
                ld = tn.AddLeader(DB.TextNoteLeaderTypes.TNLT_STRAIGHT_L if sx > 0
                                  else DB.TextNoteLeaderTypes.TNLT_STRAIGHT_R)
                ld.End = attach
                sheet.SetElementOverrides(tn.Id, ogs_t)
                _mark(tn)
                made.append(tn.Id)
    return made
