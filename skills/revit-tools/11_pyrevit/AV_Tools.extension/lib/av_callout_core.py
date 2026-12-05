# -*- coding: utf-8 -*-
"""
Callout cores + stairs  (lõi thang / thang bộ callouts on a floor plan) - shared logic
=====================================================================================
Used by the pyRevit button NPV_Tool > Views > Callout (IronPython 2.7) next to the apartment
callouts (av_callout_can_ho.py), and by agent runs (CPython 3): keep it Python 2/3 (no f-strings).

Rules agreed with the user on 2026-10-31 (13_callout-can-ho/README.md, "Planned: stairs and lift
cores"), from the user's own callouts on HẦM 3 (FPT P5_A_B3-B1) and TẦNG 7 (FPT P5_A_L4-L18):
  * CORE (lõi thang): stairs + lifts close to each other (GROUP_MM) form a core. Its box is grown,
    on each side, out to the FIRST WALL LINE that runs along most of that side (corridor wall,
    apartment walls; walls of this model AND of loaded links, e.g. lift shafts that are only in
    the structural model), then the margin is added. A Phòng đệm beyond that wall line stays out.
  * STAIR (thang bộ) OUTSIDE a core: the stair + a Phòng đệm room next to it (within NEAR_MM),
    grown to their walls, + margin.
  * STAIR INSIDE a core (0.3, user 2026-11-03 on P5 "Stair shaft only"): the stair alone, grown to
    its own shaft walls (within SHAFT_REACH_MM; walls of links count, P5 has its shafts only there),
    never into a lift of the core; + margin. The core callout stays as it is.
  * One margin everywhere (user), default MARGIN_MM.
Names: editable; auto-names from a pattern with {n} {nn} {range} {level} (Cần xác nhận lại).

find_items() is READ-ONLY. run() MODIFIES THE MODEL: adds callout views on the parent plan in one
TransactionGroup "AV Callout lõi thang" (one Ctrl+Z); never edits or deletes anything.
"""
import re

try:
    from pyrevit.api import DB
except ImportError:
    try:
        from pyrevit import DB
    except ImportError:          # offline geometry tests
        DB = None

FT = 304.8
VERSION = "0.17"

GROUP_MM = 6000.0       # stairs / lifts closer than this are one core (P5: the east lifts sit 4.7-5.5 m away)
CORRIDOR_PAST_MM = 3000.0  # a corridor wall line runs at least this far past both groups ...
CORRIDOR_MIN_W_MM = 1000.0  # the two walls of a corridor stand this far apart ...
CORRIDOR_MAX_W_MM = 3500.0  # ... at most
HUG_MM = 400.0             # walls this close round a lift / stair are its shaft or enclosure
CORRIDOR_GAP_MM = 10000.0  # ... with openings up to this (P4: 3.6 m opposite the lift banks; 8.8 m where only the
                           # lifts' own shaft walls line the corridor, which are left out)
NEAR_MM = 3000.0        # a Phòng đệm this close to a stair outside a core belongs to it (HẦM 3 ST01: 2.3 m)
REACH_CORE_MM = 3000.0  # how far out a core looks for its wall line (6 m reached far walls: TẦNG 7 north)
ROOM_SHARE = 0.2        # a room with this share inside the core box joins the core (basement KT. Nước)
ROOM_MAX_M2 = 40.0      # ... if it is small (not a parking hall or an apartment room)
REACH_STAIR_MM = 3000.0 # how far out a stair (+ phòng đệm) looks for its enclosure (P4: walls up to 2 m out)
COVER_STAIR = 0.7       # a stair's enclosure wall runs along this share of the side (inner partitions don't)
STAIR_DOOR_MM = 1200.0  # doors at least this wide within STAIR_DOOR_NEAR_MM of a stair are its doors
STAIR_DOOR_NEAR_MM = 3000.0   # (P4: D2A_ST_OP_TB 1.42 m; apartment doors 0.8-1.0 m; Cần xác nhận lại)
LOBBY_MAX_M2 = 25.0     # a walled space behind a stair door up to this size is its lobby (corridor: bigger)
RAY_MM = 12000.0        # how far to look for the walls of such a space
JOIN_MM = 250.0         # stair room and lobby pieces join across a wall up to 2 x this thick
FILL_RECT = 0.8         # stair + lobbies filling this share of their box -> a plain rectangle, else a shape
COVER = 0.4             # a wall line must run along this share of the side (HẦM 3 south vestibule: 45 %)
ATTACH_MM = 1200.0      # basement: small walled spaces this close outside a core side are taken in
LINE_TOL_MM = 350.0     # walls within this distance count as one line (arch + finish + structure walls)
BEHIND_MM = 200.0       # a wall line may sit this far inside the members' edge
INSIDE_MM = 0.0         # walls lying on a member (stair, lift, linked shaft wall) are the core's own
SHAFT_MAX_MM = 8000.0   # linked (structural) walls shorter than this near a core count as its shafts
SHAFT_T_MM = 250.0      # ... at least this thick (concrete)
SHAFT_NEAR_MM = 4000.0  # ... and this close to the stairs + lifts (P4: all apartment walls are linked as well;
                        # HẦM 3: a shaft with no lift family sits 3.6 m from the lifts)
SHAFT_REACH_MM = 800.0  # 0.3: a stair inside a core looks this far out for its shaft walls (P5: 0.2-0.4 m)
LIFT_INTRUDE_MM = 400.0 # ... and a side may reach into a lift box at most this much (a shared wall)
SHAFT_DOOR_MM = 4000.0  # 0.4: a side with no shaft wall runs on to a stair door this far out (P5 ST02 T7: 3.5 m)
DEM_GAP_MM = 600.0      # 0.5: a đệm room this close to the stair room (across a wall) may be its đệm ...
DEM_DOOR_MM = 400.0     # ... if a wide door stands within this of both (on the wall between them)
DEM_LIFT_MM = 800.0     # ... and it is shared when a lift placed this close faces into it
STAIR_JOIN_MM = 1500.0  # 0.6: a stair belongs to a core only this close to one of its lifts (P5: 0.3 m)
CORE_ROOM_SHARE = 0.75  # 0.6: a room this much inside the core box is taken in whole (P5 HẦM 1 Sảnh thang: 83 %;
                        # TẦNG 1 'Khu vực gửi đồ ship' 51 % is not the core's)
CORE_ROOM_MAX_M2 = 150.0  # ... unless bigger than this (parking halls, apartments, corridors are)
CORE_DOOR_EDGE_MM = 400.0  # 0.6: a door this close to the core's edge is on its edge ...
CORE_DOOR_BOX_MM = 1000.0  # ... its plan box at most door width + this (else the family box is wrong)
CORE_FILL_RECT = 0.97   # 0.6: core pieces filling this share of their box -> plain rectangle, else a shape
CORE_RUN_MM = 1500.0    # 0.10: a core side with no wall line runs on to wide doors this far out (P5 T1: 0.24
                        # and 0.99 m; 3 m pulled the south cores of HẦM 1-3 / TẦNG 2 out by 2-5 m) ...
CORE_RUN_WALL_MM = 400.0  # ... past their swing, to the far face of a wall this close beyond (P5 T1: 0.02 m)
SHAFT_CLIP_MM = 350.0   # 0.11: concrete core walls count only this far past the lifts + stair (G19 HẦM 1;
                        # 0.13: 0.35 m = their own outer face, 9.8 / 21.75 m, was 0.4 m)
DEM_IN_SHARE = 0.2      # 0.13: a đệm is taken by its outline only with this share of it inside the core box
LOBBY_OUTLINE_MAX_M2 = 80.0  # 0.13: a lift lobby is taken by its outline only up to this real area (G19 HẦM 1
                        # Sảnh 76 m² yes; P5 TẦNG 3 Sảnh = apartment corridor 89-100 m² no; Cần xác nhận lại)
SWING_MARGIN_MM = 100.0 # 0.13: the margin past a door swing (user G19: 0.05-0.1 m; walls keep the full margin)
ROOM_RECT_FILL = 0.95   # 0.11: a room filling less of its box than this is taken by its real outline
BAY_DOOR_MM = 1500.0    # 0.12: a stair door this close outside the core opens into a space that is the core's
CORE_MAX_CORNERS = 12   # 0.12: a core crop keeps up to this many corners
CORE_STEP_MM = 1100.0   # 0.12: steps in a core crop smaller than this are pushed out straight (G19 Tầng 1: the
                        # user ran the top edge straight over a 1.0 m step to the stair bay; was 0.4 m)
STEPS_MAX_MM = 1500.0  # 0.12: a stair element lower than this is steps, not a stair (G19 Tầng 1: 0.45 m)
CUT_MIN_M2 = 2.0       # 0.10: a room of another use cutting into a core corner at least this much is notched out
CUT_TOL_MM = 600.0      # ... reaching both edges of that corner within this (0.12: G19 Tầng 1 WC 0.48 m)
CUT_INSET_MM = 100.0    # ... read inside the core box by this (slivers along its edge don't count)
MARGIN_MM = 300.0       # default margin past the walls (Cần xác nhận lại)
ROW_MM = 5000.0         # numbering: centres within this height are one row (read top to bottom, left to right)

DEFAULTS = {
    "lang": "en",
    "parent_id": 0,              # parent floor plan id; 0 = the active view
    "items": None,               # [{"kind", "box": [x0, y0, x1, y1] mm, "name"}]; None = find_items() all
    "kinds": ["core", "stair", "room"],
    "margin_mm": MARGIN_MM,
    "view_type": u"",            # callout view type name; "" = the parent plan's type
    "scale": 50,                 # 0 = keep
    "template": u"",
    "pattern_core": u"LÕI THANG {n} {range}",
    "pattern_stair": u"THANG BỘ ST{nn} {range}",
    "pattern_room": u"{room} {range}",      # 0.14: technical rooms ({room} = their names)
}

TXT = {
    "en": {
        "no_parent": u"Open a floor plan (or pass parent_id): the callouts are drawn on it.",
        "not_plan": u"'%s' is not a floor plan.",
        "no_level": u"The plan '%s' has no level.",
        "nothing": u"Nothing to make: no core or stair was found / ticked.",
        "no_wall_line": u"%s: no wall line on the %s side; that edge follows the stairs, lifts, shafts and rooms.",
        "renamed": u"'%s' was taken; named '%s'.",
        "failed": u"%s: not made (%s).",
        "type_fallback": u"View type '%s' not found; used '%s'.",
        "tpl_missing": u"Template '%s' not found; none used.",
        "in_core": u"%d stair(s) inside a core: callout of the stair shaft only.",
        "with_dem": u"with Phòng đệm",
        "room_bad": u"%s: skipped, its room box is %d m² (drawn wrong?).",
        "room_inside": u"%d technical room(s) inside a core callout skipped (tick 'Include rooms inside cores' to add them).",
    },
    "vi": {
        "no_parent": u"Hãy mở một mặt bằng (hoặc truyền parent_id): callout được vẽ trên đó.",
        "not_plan": u"'%s' không phải mặt bằng.",
        "no_level": u"Mặt bằng '%s' không có level.",
        "nothing": u"Không có gì để tạo: không tìm thấy / không chọn lõi hay thang bộ.",
        "no_wall_line": u"%s: không có dãy tường phía %s; cạnh đó theo thang bộ, thang máy, hộp kỹ thuật và phòng.",
        "renamed": u"'%s' đã có; đặt tên '%s'.",
        "failed": u"%s: không tạo được (%s).",
        "type_fallback": u"Không thấy kiểu view '%s'; dùng '%s'.",
        "tpl_missing": u"Không thấy template '%s'; không dùng template.",
        "in_core": u"%d thang bộ nằm trong lõi: callout chỉ lấy buồng thang.",
        "with_dem": u"kèm Phòng đệm",
        "room_bad": u"%s: bỏ qua, hộp phòng rộng %d m² (vẽ sai?).",
        "room_inside": u"%d phòng kỹ thuật nằm trong callout lõi: bỏ qua (chọn 'Gồm cả phòng trong lõi' để thêm).",
    },
}
SIDES = {"en": [u"west", u"south", u"east", u"north"], "vi": [u"trái", u"dưới", u"phải", u"trên"]}


def T(lang, key, *args):
    d = TXT.get(lang) or TXT["en"]
    s = d.get(key) or TXT["en"].get(key) or key
    return s % args if args else s


def fail(msg):
    raise Exception(msg)


# ---------------------------------------------------------------------------
# Geometry on boxes [x0, y0, x1, y1] (mm) and wall segments (ax, ay, bx, by, thickness), pure Python
# ---------------------------------------------------------------------------
def prep_walls(walls):
    """Walls as (ax, ay, bx, by, t, link, x0, y0, x1, y1, kind, at): box, kind 1 = vertical,
    2 = horizontal, 0 = slanted, `at` = x of a vertical / y of a horizontal wall. Computed once per
    floor (IronPython in Revit: recomputing them in every check took 13 s on P4 TẦNG 3)."""
    out = []
    for w in walls:
        if len(w) >= 12:
            out.append(w)
            continue
        ax, ay, bx, by, t = w[0], w[1], w[2], w[3], w[4]
        link = w[5] if len(w) > 5 else False
        if abs(ax - bx) < 50.0:
            kind, at = 1, (ax + bx) / 2.0
        elif abs(ay - by) < 50.0:
            kind, at = 2, (ay + by) / 2.0
        else:
            kind, at = 0, 0.0
        out.append((ax, ay, bx, by, t, link, min(ax, bx), min(ay, by), max(ax, bx), max(ay, by), kind, at))
    return out


def gap(a, b):
    """Distance between two boxes (0 when they touch / overlap)."""
    dx = max(0.0, max(a[0], b[0]) - min(a[2], b[2]))
    dy = max(0.0, max(a[1], b[1]) - min(a[3], b[3]))
    return (dx * dx + dy * dy) ** 0.5


def union(boxes):
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def _in_range(walls, kind, lo, hi):
    """Walls of one direction whose line coordinate lies in (lo, hi); `walls` = list or _wall_index()."""
    if isinstance(walls, dict):
        import bisect
        ws, keys = walls[kind]
        return ws[bisect.bisect_right(keys, lo):bisect.bisect_left(keys, hi)]
    want = 2 if kind == "H" else 1
    return [w for w in walls if w[10] == want and lo < w[11] < hi]


def corridor_between(a, b, walls, members=None):
    """True when a long wall line runs between boxes a and b, carrying on CORRIDOR_PAST_MM past both
    on each side (door gaps up to CORRIDOR_GAP_MM allowed): a corridor separates them (P4: lifts on
    both sides of the corridor are two cores, user 2026-10-31). Short walls inside a core don't count."""
    if not walls:
        return False
    if members and not isinstance(walls, dict):         # walls hugging a lift / stair are its shaft, not a corridor
        walls = [w for w in walls if not _within_one(((w[0], w[1]), (w[2], w[3])), members, HUG_MM)]
    if a[3] <= b[1] or b[3] <= a[1]:                    # one above the other: look for a horizontal line
        lo_c, hi_c = (a[3], b[1]) if a[3] <= b[1] else (b[3], a[1])
        need0, need1 = min(a[0], b[0]) - CORRIDOR_PAST_MM, max(a[2], b[2]) + CORRIDOR_PAST_MM
        segs = [(w[6], w[8], w[11]) for w in _in_range(walls, "H", lo_c - 50.0, hi_c + 50.0)]
    elif a[2] <= b[0] or b[2] <= a[0]:                  # side by side: a vertical line
        lo_c, hi_c = (a[2], b[0]) if a[2] <= b[0] else (b[2], a[0])
        need0, need1 = min(a[1], b[1]) - CORRIDOR_PAST_MM, max(a[3], b[3]) + CORRIDOR_PAST_MM
        segs = [(w[7], w[9], w[11]) for w in _in_range(walls, "V", lo_c - 50.0, hi_c + 50.0)]
    else:
        return False
    segs.sort(key=lambda t: t[2])
    lines = []                                          # coordinates of the long lines found
    i = 0
    while i < len(segs):                                # one line = walls within LINE_TOL_MM
        j = i
        while j < len(segs) and segs[j][2] - segs[i][2] <= LINE_TOL_MM:
            j += 1
        run = sorted([(t[0], t[1]) for t in segs[i:j]])
        at = sum([t[2] for t in segs[i:j]]) / float(j - i)
        i = j
        cur = None
        ok = False
        for s0, s1 in run:
            if cur is None or s0 > cur[1] + CORRIDOR_GAP_MM:
                if cur is not None and cur[0] <= need0 and cur[1] >= need1:
                    ok = True
                cur = [s0, s1]
            else:
                cur[1] = max(cur[1], s1)
        if cur is not None and cur[0] <= need0 and cur[1] >= need1:
            ok = True
        if ok:
            lines.append(at)
    # a corridor = TWO such lines side by side (one long wall alone, e.g. loose walls between two lifts,
    # is not a corridor)
    for x in range(len(lines)):
        for y in range(x + 1, len(lines)):
            if CORRIDOR_MIN_W_MM <= abs(lines[x] - lines[y]) <= CORRIDOR_MAX_W_MM:
                return True
    return False


def _wall_index(walls):
    """Horizontal / vertical walls sorted by their line coordinate, for quick range look-ups."""
    hs = sorted([w for w in walls if w[10] == 2], key=lambda w: w[11])
    vs = sorted([w for w in walls if w[10] == 1], key=lambda w: w[11])
    return {"H": (hs, [w[11] for w in hs]), "V": (vs, [w[11] for w in vs])}


def cluster(boxes, dist, walls=None):
    """Groups of box indexes closer than `dist` (chained), not across a corridor (corridor_between)."""
    if walls is not None and not isinstance(walls, dict):
        walls = _wall_index(walls)
    groups = []
    for i, b in enumerate(boxes):
        hit = []
        for grp in groups:                              # plain loops: any(<generator>) is an IronPython trap
            for j in grp:
                if gap(b, boxes[j]) < dist and not corridor_between(b, boxes[j], walls):
                    hit.append(grp)
                    break
        ng = [i]
        for g in hit:
            ng.extend(g)
            groups.remove(g)
        groups.append(ng)
    return groups


def wall_line(box, side, walls, reach, members=None, cover=None, own_ids=None, allow_link=False):
    """Outer face of the first wall line beyond `side` (0 W, 1 S, 2 E, 3 N) of `box` that runs
    along at least COVER of that side, within `reach`. None when there is none."""
    x0, y0, x1, y1 = box
    vertical = side in (0, 2)
    lo, hi = (y0, y1) if vertical else (x0, x1)
    span = max(1.0, hi - lo)
    edge = box[side]
    out_sign = -1.0 if side in (0, 1) else 1.0
    cand = []                                   # (distance out, line coordinate, from, to, thickness, own)
    for w in walls:
        ax, ay, bx, by, t = w[0], w[1], w[2], w[3], w[4]
        # lies wholly on a member = a wall of the core itself (shaft): it adds to a line's length but a
        # line of own walls only is not the boundary (TẦNG 7 north: the shaft wall sits in the line)
        if own_ids is not None:
            own = id(w) in own_ids
        else:
            own = bool(members) and _within_one(((ax, ay), (bx, by)), members, INSIDE_MM)
        if vertical and w[10] == 1:
            c, s0, s1 = w[11], w[7], w[9]
        elif not vertical and w[10] == 2:
            c, s0, s1 = w[11], w[6], w[8]
        else:
            continue
        d = (c - edge) * out_sign
        if d < -t / 2.0 - BEHIND_MM or d > reach:   # well behind the edge, or too far out (P4: the corridor
            continue                                 # wall sits 0.13 m inside the shaft walls' edge)
        a, b = max(s0, lo), min(s1, hi)
        if b <= a:
            continue
        cand.append((d, c, a, b, t, own))
    cand.sort()
    i = 0
    while i < len(cand):
        j = i
        while j < len(cand) and cand[j][0] - cand[i][0] <= LINE_TOL_MM:
            j += 1
        line = cand[i:j]                        # walls at about the same distance out = one line
        i = j
        segs = sorted([(w[2], w[3]) for w in line])
        cov, cur = 0.0, None                    # covered length (overlaps merged)
        for a, b in segs:
            if cur is None or a > cur[1]:
                if cur is not None:
                    cov += cur[1] - cur[0]
                cur = [a, b]
            else:
                cur[1] = max(cur[1], b)
        if cur is not None:
            cov += cur[1] - cur[0]
        if cov >= (COVER if cover is None else cover) * span and (allow_link or not all([w[5] for w in line])):
            far = max(w[1] + out_sign * w[4] / 2.0 for w in line) if out_sign > 0 else \
                min(w[1] + out_sign * w[4] / 2.0 for w in line)
            return far
    return None


def _within_one(pts, boxes, pad):
    """All points inside the same box (a long wall merely crossing a shaft is NOT the shaft's:
    TẦNG 7 north core, 2026-10-31)."""
    for b in boxes:
        ok = True
        for p in pts:
            if not (b[0] - pad <= p[0] <= b[2] + pad and b[1] - pad <= p[1] <= b[3] + pad):
                ok = False
                break
        if ok:
            return True
    return False


def overlap_share(room, box):
    """Share of the room's box that lies inside `box` (0..1)."""
    w = min(room[2], box[2]) - max(room[0], box[0])
    h = min(room[3], box[3]) - max(room[1], box[1])
    if w <= 0 or h <= 0:
        return 0.0
    a = (room[2] - room[0]) * (room[3] - room[1])
    return (w * h) / a if a > 0 else 0.0


def grow(box, walls, reach, margin, members=None, cover=None, allow_link=False):
    """Box grown to its wall line on each side (see wall_line) + margin. Returns (box, sides without a line)."""
    out = list(box)
    missing = []
    # only walls near this box (IronPython: 3,900 linked walls x 4 sides x 8 items took 18 s on P4)
    r = reach + 500.0
    near = [w for w in walls if w[8] >= box[0] - r and w[6] <= box[2] + r and
            w[9] >= box[1] - r and w[7] <= box[3] + r]
    own_ids = set()                         # walls lying wholly on a member, worked out once (not per side)
    if members:
        for w in near:
            for m in members:
                if w[6] >= m[0] and w[8] <= m[2] and w[7] >= m[1] and w[9] <= m[3]:
                    own_ids.add(id(w))
                    break
    for side in range(4):
        f = wall_line(box, side, near, reach, members, cover, own_ids, allow_link)
        if f is None:
            missing.append(side)
        else:
            out[side] = f
    out[0] -= margin
    out[1] -= margin
    out[2] += margin
    out[3] += margin
    return out, missing


def _closed_at(walls, x, y, horizontal, tol=250.0):
    """A wall of the other direction passes (x, y): the space is closed at that end."""
    for w in walls:
        ax, ay, bx, by = w[0], w[1], w[2], w[3]
        if horizontal and abs(ay - by) < 50.0 and abs(ay - y) <= tol and min(ax, bx) - tol <= x <= max(ax, bx) + tol:
            return True
        if not horizontal and abs(ax - bx) < 50.0 and abs(ax - x) <= tol and min(ay, by) - tol <= y <= max(ay, by) + tol:
            return True
    return False


def take_attached(box, walls):
    """Basement: a small walled space attached to a core side (HẦM 3: the room under the south
    vestibule, user 2026-10-31) shows as walls running OUT from that side, at most ATTACH_MM long and
    CLOSED by a cross wall at their far end: the side moves out to that end. Walls that just carry
    on past the core, and loose pieces, don't count."""
    out = list(box)
    tol = 250.0
    for w in walls:
        ax, ay, bx, by = w[0], w[1], w[2], w[3]
        if abs(ax - bx) < 50.0 and box[0] < ax < box[2]:                  # vertical: south / north
            lo, hi = min(ay, by), max(ay, by)
            if abs(hi - box[1]) <= tol and lo < box[1] and box[1] - lo <= ATTACH_MM and _closed_at(walls, ax, lo, True):
                out[1] = min(out[1], lo)
            if abs(lo - box[3]) <= tol and hi > box[3] and hi - box[3] <= ATTACH_MM and _closed_at(walls, ax, hi, True):
                out[3] = max(out[3], hi)
        elif abs(ay - by) < 50.0 and box[1] < ay < box[3]:                # horizontal: west / east
            lo, hi = min(ax, bx), max(ax, bx)
            if abs(hi - box[0]) <= tol and lo < box[0] and box[0] - lo <= ATTACH_MM and _closed_at(walls, lo, ay, False):
                out[0] = min(out[0], lo)
            if abs(lo - box[2]) <= tol and hi > box[2] and hi - box[2] <= ATTACH_MM and _closed_at(walls, hi, ay, False):
                out[2] = max(out[2], hi)
    return out


def _strip(s):
    import unicodedata
    try:
        s = unicodedata.normalize("NFD", s)
    except Exception:
        pass
    s = u"".join(ch for ch in s if not unicodedata.combining(ch))
    return s.replace(u"đ", u"d").replace(u"Đ", u"D").upper()


def is_phong_dem(name):
    return u"PHONG DEM" in _strip(name or u"")


def is_dem(name):
    """0.5: any đệm room: 'Phòng đệm', 'P.đệm', 'P. Đệm', 'Khoang đệm' (P5 TẦNG 1 / 4)."""
    return re.search(u"(^|[^A-Z])DEM([^A-Z]|$)", _strip(name or u"")) is not None


def dem_shared(r, fronts):
    """0.5 (user 2026-11-03): a đệm is SHARED when a lift opens into it: a lift instance standing at
    the room (within DEM_LIFT_MM) whose facing points into it (P5 TẦNG 4: the fire lift
    AV_ThangMayPCCCCanHo faces south into the Khoang đệm under ST02). fronts = [(x, y, fx, fy)] mm."""
    for x, y, fx, fy in fronts or []:
        if gap(r, [x, y, x, y]) > DEM_LIFT_MM:
            continue
        # the spot just in front of the lift door lies in the room (an L-shaped đệm wrapping the lift:
        # P5 TẦNG 1 CC2 inside 'P. đệm', its box centre is behind the lift)
        qx, qy = x + fx * DEM_LIFT_MM, y + fy * DEM_LIFT_MM
        if r[0] - 100.0 <= qx <= r[2] + 100.0 and r[1] - 100.0 <= qy <= r[3] + 100.0:
            return True
    return False


def stair_item(b, rooms, walls, doors, margin):
    """A stair outside a core (user 2026-10-31, P5 HẦM 3 + P4 TẦNG 3): its enclosure (grown to walls
    running along most of each side, up to 3 m out) + a Phòng đệm room next to it + the walled
    lobbies behind its stair doors (wide doors near it; spaces up to LOBBY_MAX_M2, so not the
    corridor). A plain rectangle when they fill most of their box, else their outline (P4 ST02: L)."""
    dem = [r for n, r in rooms if is_dem(n) and gap(b, r) <= NEAR_MM]      # 0.5: any đệm name
    if dem:
        # 0.5: stair room and each đệm grown on their own, then joined (grown as one block, a đệm wall
        # covering < 70 % of the joint side let it run into the next apartment: P5 TẦNG 4 ST07)
        room, miss = grow(b, walls, REACH_STAIR_MM, 0.0, [b], COVER_STAIR)
        for r in dem:
            rg, _m = grow(r, walls, DEM_GAP_MM, 0.0, [r], COVER, allow_link=True)
            room = union([room, rg])
    else:
        room, miss = grow(union([b] + dem), walls, REACH_STAIR_MM, 0.0, [b] + dem, COVER_STAIR)
    rects = [room] + dem
    rr = RAY_MM
    near = [w for w in walls if w[8] >= room[0] - rr and w[6] <= room[2] + rr and
            w[9] >= room[1] - rr and w[7] <= room[3] + rr]
    lobbies = 0
    # 0.5 (user 2026-11-03): with a đệm ROOM found, the callout is the stair + that đệm out to its walls;
    # the space beyond the đệm's outer door is not taken (P5 TẦNG 4 ST01). The lobby search below is
    # for models without đệm rooms (P4).
    for d in ([] if dem else doors):
        if d[4] < STAIR_DOOR_MM or gap(b, [d[0], d[1], d[0], d[1]]) > STAIR_DOOR_NEAR_MM:
            continue
        for sgn in (1.0, -1.0):
            seed = (d[0] + sgn * d[2] * 400.0, d[1] + sgn * d[3] * 400.0)
            if _within_one((seed,), rects, 0.0):
                continue
            sp = space_at(seed, near)
            if sp is not None and (sp[2] - sp[0]) * (sp[3] - sp[1]) <= LOBBY_MAX_M2 * 1e6:
                rects.append(sp)
                lobbies += 1
    box = union(rects)
    area_box = (box[2] - box[0]) * (box[3] - box[1])
    # pieces sit a wall apart (room box at its wall face, lobby at the other face): join across a wall
    fat = [[r[0] - JOIN_MM, r[1] - JOIN_MM, r[2] + JOIN_MM, r[3] + JOIN_MM] for r in rects]
    outline = rect_union_outline(fat)
    if outline is None or area_box <= 0 or             abs(_poly_area(outline)) >= FILL_RECT * (box[2] - box[0] + 2 * JOIN_MM) * (box[3] - box[1] + 2 * JOIN_MM):
        outline = None
    else:
        outline = _offset_ortho(outline, margin - JOIN_MM)
        try:                                    # small steps (< 0.4 m) pushed out, as for apartments
            import av_callout_can_ho
            smooth, _info = av_callout_can_ho.simplify_outline(list(outline), tol=400.0, max_corners=8)
            if smooth and len(smooth) >= 4:
                outline = [tuple(q) for q in smooth]
        except Exception:
            pass
        xs, ys = [q[0] for q in outline], [q[1] for q in outline]
        if len(outline) <= 4:                   # smoothed into a rectangle
            outline = None
    box = [box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin]
    return {"kind": "stair", "box": box, "outline": outline, "members": 1, "missing": miss,
            "with_dem": bool(dem) or lobbies > 0}


def door_side(box, b, walls, doors):
    """0.4: {side: face} for the sides of `box` to move out to a stair door (user 2026-11-03, P5: the
    shaft runs on past the stair element to its door, 3.5 m on ST02 TẦNG 7): the nearest door at least
    STAIR_DOOR_MM wide, beyond that side by up to SHAFT_DOOR_MM, in line with the stair (its point within
    the stair's span + 0.5 m). The new face = the far face of the door's host wall (a wall of the same
    direction through the door point), else the door point + JOIN_MM."""
    out = {}
    for side in range(4):
        best = None
        for d in doors or []:
            if d[4] < STAIR_DOOR_MM:
                continue
            x, y = d[0], d[1]
            if side in (1, 3):
                if not (b[0] - 500.0 <= x <= b[2] + 500.0):
                    continue
                dist = (box[1] - y) if side == 1 else (y - box[3])
            else:
                if not (b[1] - 500.0 <= y <= b[3] + 500.0):
                    continue
                dist = (box[0] - x) if side == 0 else (x - box[2])
            if dist <= 0.0 or dist > SHAFT_DOOR_MM:
                continue
            if best is None or dist < best[0]:
                best = (dist, x, y)
        if best is None:
            continue
        _, x, y = best
        horiz = side in (1, 3)                  # door in a horizontal wall (south / north side)
        c = y if horiz else x
        face = None
        for w in walls:
            if horiz and w[10] == 2 and abs(w[11] - c) <= w[4] / 2.0 + 50.0 and w[6] - 50.0 <= x <= w[8] + 50.0:
                f = w[11] - w[4] / 2.0 if side == 1 else w[11] + w[4] / 2.0
            elif not horiz and w[10] == 1 and abs(w[11] - c) <= w[4] / 2.0 + 50.0 and w[7] - 50.0 <= y <= w[9] + 50.0:
                f = w[11] - w[4] / 2.0 if side == 0 else w[11] + w[4] / 2.0
            else:
                continue
            if face is None or (f < face if side in (0, 1) else f > face):
                face = f
        if face is None:
            face = c - JOIN_MM if side in (0, 1) else c + JOIN_MM
        out[side] = face
    return out


def core_door_runs(box, miss, walls, doors):
    """0.10 (user 2026-11-07, P5 TẦNG 1 core 1 corrected by hand): a core side with NO wall line (all
    walls of P5 are in links; an open lobby) runs on to the wide doors (>= STAIR_DOOR_MM) beyond it, up to
    CORE_RUN_MM out: past the door's swing, then to the far face of a wall line within CORE_RUN_WALL_MM
    past the swing (TẦNG 1: the stair door swings to 36.79 m, the vestibule wall's outer face is 36.56 m;
    the west door swings out to -30.30 m, no wall beyond). These sides END there: no margin past them
    (the user's crop). Two passes: a side moved out lets a door at its corner count for the next side.
    -> (box, moved sides)"""
    box = list(box)
    moved = []
    for _p in range(2):
        for side in miss:
            if side in moved:
                continue
            vertical = side in (0, 2)
            lo, hi = (box[1], box[3]) if vertical else (box[0], box[2])
            sgn = -1.0 if side in (0, 1) else 1.0
            far = None
            for d in doors or []:
                if d[4] < STAIR_DOOR_MM:
                    continue
                along, c = (d[1], d[0]) if vertical else (d[0], d[1])
                if not (lo - 500.0 <= along <= hi + 500.0):
                    continue
                dist = (c - box[side]) * sgn
                if dist <= 0.0 or dist > CORE_RUN_MM:
                    continue
                reach = c + sgn * JOIN_MM
                db = d[6] if len(d) > 6 else None
                if db is not None and (db[2] - db[0]) <= d[4] + CORE_DOOR_BOX_MM and \
                        (db[3] - db[1]) <= d[4] + CORE_DOOR_BOX_MM and (db[side] - reach) * sgn > 0:
                    reach = db[side]                # the swing
                if far is None or (reach - far) * sgn > 0:
                    far = reach
            if far is None:
                continue
            best = None                             # the wall line just past the swing
            for w in walls:
                if w[10] != (1 if vertical else 2):
                    continue
                s0, s1 = (w[7], w[9]) if vertical else (w[6], w[8])
                if s1 <= lo or s0 >= hi:
                    continue
                g = (w[11] - sgn * w[4] / 2.0 - far) * sgn      # its near face past the swing
                f = w[11] + sgn * w[4] / 2.0                    # its far face
                if g < -w[4] or g > CORE_RUN_WALL_MM or (f - far) * sgn <= 0:
                    continue
                if best is None or (f - best) * sgn < 0:
                    best = f
            box[side] = best if best is not None else far
            moved.append(side)
    return box, moved


def _clip_poly(pts, b):
    """Sutherland-Hodgman: the part of polygon pts inside box b."""
    out = list(pts)
    for k in range(4):
        if not out:
            break
        src, out = out, []

        def inside(p):
            return (p[0] >= b[0], p[1] >= b[1], p[0] <= b[2], p[1] <= b[3])[k]

        def cut(p, q):
            if k in (0, 2):
                t = (b[k] - p[0]) / (q[0] - p[0])
                return (b[k], p[1] + t * (q[1] - p[1]))
            t = (b[k] - p[1]) / (q[1] - p[1])
            return (p[0] + t * (q[0] - p[0]), b[k])
        for i in range(len(src)):
            p, q = src[i - 1], src[i]
            if inside(q):
                if not inside(p):
                    out.append(cut(p, q))
                out.append(q)
            elif inside(p):
                out.append(cut(p, q))
    return out


CIRCULATION = (u"SANH", u"HANH LANG", u"THANG", u"KY THUAT", u"KT", u"DEM", u"RAC", u"LOBBY", u"CORRIDOR", u"HALL")


def core_cuts(box, rooms, members):
    """0.10 (user 2026-11-07, P5 TẦNG 1 core 1): a room of ANOTHER use (not a lobby, corridor, stair,
    technical or đệm room; mostly outside the core) that cuts into a CORNER of the core's wall box is
    left out: the callout steps round it (TMDV 04 over the west stair: 2.75 x 2.5 m). Read on the
    room's real outline (TMDV 04 is an L whose box covers the lifts). Never cuts a stair / lift / shaft.
    -> [(x side 0 / 2, y side 1 / 3, inner x, inner y)]"""
    ib = [box[0] + CUT_INSET_MM, box[1] + CUT_INSET_MM, box[2] - CUT_INSET_MM, box[3] - CUT_INSET_MM]
    out = []
    for n, r in rooms or []:
        if r[2] <= ib[0] or r[0] >= ib[2] or r[3] <= ib[1] or r[1] >= ib[3]:
            continue
        if is_circulation(n) or not hasattr(r, "poly"):
            continue
        # 0.12 (G19 Tầng 1 core 2: the WC in the core's NE corner, wholly inside the core box): rooms of
        # another use count however much of them is inside (was: only rooms mostly outside)
        c = _clip_poly(r.poly() or [], ib)
        if len(c) < 3 or abs(_poly_area(c)) < CUT_MIN_M2 * 1e6:
            continue
        pb = union([[q[0], q[1], q[0], q[1]] for q in c])
        wx, ex = pb[0] - ib[0] <= CUT_TOL_MM, ib[2] - pb[2] <= CUT_TOL_MM
        sy, ny = pb[1] - ib[1] <= CUT_TOL_MM, ib[3] - pb[3] <= CUT_TOL_MM
        if wx == ex or sy == ny:
            continue                                # not at a corner (or a strip right across)
        # 0.12: the block AT the corner: the room's cells along the corner's y edge give the inner x, those
        # along its x edge the inner y (the G19 WC is an L: its 0.5 m leg is kept, as the user did)
        cells = _poly_cells(c)
        xe, ye = (pb[0] if wx else pb[2]), (pb[1] if sy else pb[3])
        row = [q for q in cells if (q[1] <= ye + CUT_TOL_MM if sy else q[3] >= ye - CUT_TOL_MM)]
        col = [q for q in cells if (q[0] <= xe + CUT_TOL_MM if wx else q[2] >= xe - CUT_TOL_MM)]
        if not row or not col:
            continue
        ix = max([q[2] for q in row]) if wx else min([q[0] for q in row])
        iy = max([q[3] for q in col]) if sy else min([q[1] for q in col])
        cr = [min(xe, ix), min(ye, iy), max(xe, ix), max(ye, iy)]
        ca = (cr[2] - cr[0]) * (cr[3] - cr[1])
        cov = 0.0
        for q in cells:
            w_ = min(q[2], cr[2]) - max(q[0], cr[0])
            h_ = min(q[3], cr[3]) - max(q[1], cr[1])
            if w_ > 0 and h_ > 0:
                cov += w_ * h_
        if ca < CUT_MIN_M2 * 1e6 or cov < 0.85 * ca:
            continue                                # not a plain block at the corner
        if [m for m in members if min(m[2], cr[2]) - max(m[0], cr[0]) > 100.0 and
                min(m[3], cr[3]) - max(m[1], cr[1]) > 100.0]:
            continue                                # never cuts a lift or a stair
        out.append((0 if wx else 2, 1 if sy else 3, ix, iy))
    return out


def is_circulation(name):
    """A lobby, corridor, stair, technical, đệm or rubbish room (CIRCULATION words)."""
    nm = _strip(name or u"")
    return bool([w for w in CIRCULATION if re.search(u"(^|[^A-Z])" + w + u"([^A-Z]|$)", nm)])


def core_bays(box, walls, doors, rooms=None, skip=None, trim=0.0, stairs=None):
    """0.12 (user 2026-11-12, G19 Tầng 1 cores 1 + 2): the space just outside a core side that its stair
    doors open into belongs to the core (G19: beside each stair, between the shaft and Trực PC / Ship,
    no room drawn, open to the stair, short partitions with two 1.35 m doors one after the other).
    From the side, go through the wide doors (>= STAIR_DOOR_MM) one after the other, each within
    BAY_DOOR_MM of the last face, past its swing, to the far face of a wall just beyond it (within
    CORE_RUN_WALL_MM). The piece = side -> last face, as high as those doors' swings and walls
    (G19 core 2: x 40.5-43.95 m, y 18.2-23.0 m, the user's L). Sides in `skip` (already run on by
    core_door_runs) are left. -> [rectangles]"""
    out = []
    for side in range(4):
        if skip and side in skip:
            continue
        vertical = side in (0, 2)
        lo, hi = (box[1], box[3]) if vertical else (box[0], box[2])
        sgn = -1.0 if side in (0, 1) else 1.0
        edge = box[side]
        face = edge
        a_lo = a_hi = None
        used = set()
        for _n in range(6):
            hit = None
            for k, d in enumerate(doors or []):
                if k in used or d[4] < STAIR_DOOR_MM:
                    continue
                along, c = (d[1], d[0]) if vertical else (d[0], d[1])
                if not (lo - 500.0 <= along <= hi + 500.0):
                    continue
                dist = (c - face) * sgn
                if dist <= 0.0 or dist > BAY_DOOR_MM:
                    continue
                if not used and not [s for s in stairs or [] if gap(s, [d[0], d[1], d[0], d[1]]) <= BAY_DOOR_MM]:
                    continue                    # 0.13 (P5): the first door must be a STAIR door (P5 TẦNG 4-20: a
                                                # 2.0 m door in front of the lifts is not)
                if hit is None or dist < hit[0]:
                    hit = (dist, k)
            if hit is None:
                break
            used.add(hit[1])
            d = doors[hit[1]]
            along, c = (d[1], d[0]) if vertical else (d[0], d[1])
            reach = c + sgn * JOIN_MM
            d0, d1 = along - d[4] / 2.0, along + d[4] / 2.0
            db = d[6] if len(d) > 6 else None
            if db is not None and (db[2] - db[0]) <= d[4] + CORE_DOOR_BOX_MM and \
                    (db[3] - db[1]) <= d[4] + CORE_DOOR_BOX_MM:
                if (db[side] - reach) * sgn > 0:
                    reach = db[side]                # the swing
                d0, d1 = (db[1], db[3]) if vertical else (db[0], db[2])
            # 0.13: the swing ends get SWING_MARGIN_MM, not the full margin (trim = margin - that)
            t0, t1 = (d0 + trim, d1 - trim) if d1 - d0 > 2 * trim else (along, along)
            a_lo = t0 if a_lo is None else min(a_lo, t0)
            a_hi = t1 if a_hi is None else max(a_hi, t1)
            best = None                             # the wall just past the swing, beside the door
            for w in walls:
                if w[10] != (1 if vertical else 2):
                    continue
                s0, s1 = (w[7], w[9]) if vertical else (w[6], w[8])
                if s1 <= d0 or s0 >= d1:
                    continue
                g = (w[11] - sgn * w[4] / 2.0 - reach) * sgn
                f = w[11] + sgn * w[4] / 2.0
                if g < -w[4] or g > CORE_RUN_WALL_MM or (f - reach) * sgn <= 0:
                    continue
                if best is None or (f - best[0]) * sgn < 0:
                    best = (f, s0, s1)
            if best is not None:
                face = best[0]
                a_lo, a_hi = min(a_lo, max(best[1], lo)), max(a_hi, min(best[2], hi))
            else:
                face = reach - sgn * trim
        if a_lo is not None and (face - edge) * sgn > 0:
            if vertical:
                out.append([min(edge, face), a_lo, max(edge, face), a_hi])
            else:
                out.append([a_lo, min(edge, face), a_hi, max(edge, face)])
    return out


def _cut_cells(box, cuts):
    """box minus its corner cuts, as rectangles."""
    if not cuts:
        return [list(box)]
    xs = sorted(set([box[0], box[2]] + [c[2] for c in cuts if box[0] < c[2] < box[2]]))
    ys = sorted(set([box[1], box[3]] + [c[3] for c in cuts if box[1] < c[3] < box[3]]))
    out = []
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            cx, cy = (xs[i] + xs[i + 1]) / 2.0, (ys[j] + ys[j + 1]) / 2.0
            gone = False
            for sx, sy, ix, iy in cuts:
                if (cx < ix if sx == 0 else cx > ix) and (cy < iy if sy == 1 else cy > iy):
                    gone = True
                    break
            if not gone:
                out.append([xs[i], ys[j], xs[i + 1], ys[j + 1]])
    return out


def is_lobby(name):
    """0.11: a lobby room: 'Sảnh', 'Sảnh thang', 'Lobby' (not 'Sảnh căn hộ', an apartment entrance)."""
    s = _strip(name or u"")
    return (re.search(u"(^|[^A-Z])(SANH|LOBBY)([^A-Z]|$)", s) is not None) and u"CAN HO" not in s


def _in_poly(p, poly):
    """Point in polygon (even-odd)."""
    x, y = p
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i - 1]
        x2, y2 = poly[i]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def lift_opens_into(poly, box, fronts):
    """0.11: a lift of this core (insertion point within 0.5 m of the core box) whose door faces into
    the room: the spot DEM_LIFT_MM in front of it lies inside the room's outline."""
    for x, y, fx, fy in fronts or []:
        if gap(box, [x, y, x, y]) > 500.0:
            continue
        if _in_poly((x + fx * DEM_LIFT_MM, y + fy * DEM_LIFT_MM), poly):
            return True
    return False


def _poly_cells(poly):
    """An (almost) orthogonal outline as rectangles: grid cells inside it, joined along each row."""
    xs = sorted(set([round(p[0]) for p in poly]))
    ys = sorted(set([round(p[1]) for p in poly]))
    out = []
    for j in range(len(ys) - 1):
        cy = (ys[j] + ys[j + 1]) / 2.0
        run = None
        for i in range(len(xs) - 1):
            if xs[i + 1] - xs[i] < 1.0:
                continue
            if _in_poly(((xs[i] + xs[i + 1]) / 2.0, cy), poly):
                if run is None:
                    run = [xs[i], ys[j], xs[i + 1], ys[j + 1]]
                else:
                    run[2] = xs[i + 1]
            elif run is not None:
                out.append(run)
                run = None
        if run is not None:
            out.append(run)
    return [c for c in out if c[2] - c[0] >= 50.0 and c[3] - c[1] >= 50.0]


def core_shape(box, rooms, walls, doors, margin, cuts=None, flush=None, fronts=None, extra=None):
    """0.6 (user 2026-11-07, P5 HẦM 1 core 1: "pic 2 is excellent"): the core callout follows the core:
      * a room with at least CORE_ROOM_SHARE of it inside the core box (the lift lobby 'Sảnh thang',
        up to CORE_ROOM_MAX_M2) is taken in WHOLE, grown to its own walls (HẦM 1: to its top door wall);
      * a door on the core's edge whose leaf swings OUT (its plan box reaches past the wall) takes its
        swing in (HẦM 1: KT. Điện / KT. Nước / P. đệm rác doors, 0.7 m out);
      * the pieces are joined into one outline (steps under 0.4 m pushed out); a plain rectangle when
        they fill CORE_FILL_RECT of their box ("pic 1 is acceptable"). Returns (box + margin, outline).
    0.10 (P5 TẦNG 1 core 1): cuts = corner notches (core_cuts); flush = sides that end at a wall face /
    door swing with no margin (core_door_runs): nothing reaches past them."""
    box = list(box)
    flush = flush or []
    for s in flush:                             # moved in by the margin, so the margin brings it back
        box[s] += margin if s in (0, 1) else -margin

    def clip(r):
        r = list(r)
        for s in flush:
            r[s] = max(r[s], box[s]) if s in (0, 1) else min(r[s], box[s])
        return r if r[2] > r[0] and r[3] > r[1] else None
    rects = _cut_cells(box, cuts)               # 0.12: the core box minus its notches, from the start (a door
    n_cells = len(rects)                        # push then runs only along the piece it is on: G19 Tầng 1 core 2)
    for r in extra or []:                       # 0.12: spaces behind the core's stair doors (core_bays)
        r = clip(r)
        if r is not None:
            rects.append(r)
    for n, r in rooms or []:
        a = (r[2] - r[0]) * (r[3] - r[1])
        if a <= 0:
            continue
        # 0.12 (G19 Tầng 1 core 2: the WC in the corner is notched out, core_cuts): only lobby / corridor /
        # technical / đệm rooms (or rooms without a name) are taken whole
        own = is_circulation(n) or not (n or u"").strip()
        whole = own and a <= CORE_ROOM_MAX_M2 * 1e6 and overlap_share(r, box) >= CORE_ROOM_SHARE
        poly = None
        if not whole and is_dem(n) and gap(r, box) <= DEM_GAP_MM and hasattr(r, "poly"):
            # 0.12 (G19 Tầng 1 core 1): a đệm room against the core is the core's, by its real outline
            # (P.Đệm: a 1.7 m strip 15 m long down the west side, to its end door)
            poly = r.poly()
            # 0.13 (P5: 'Đệm rác' 18 m long, a 44 m 'Phòng đệm' corridor only TOUCH the core): only a đệm
            # partly INSIDE the core (G19 P.Đệm: 38 %, the stair's đệm) is taken
            if poly and abs(_poly_area(poly)) <= CORE_ROOM_MAX_M2 * 1e6 and \
                    abs(_poly_area(_clip_poly(poly, box) or [(0, 0)])) >= DEM_IN_SHARE * abs(_poly_area(poly)):
                whole = True
        if not whole and is_lobby(n) and gap(r, box) <= 0.0 and hasattr(r, "poly"):
            # 0.11 (G19 HẦM 1 core 1): the lift lobby the lifts open into is the core's, whatever its box:
            # G19's Sảnh is a lobby + a 1.7 m corridor 25 m long (box 233 m², real area 76 m²)
            poly = r.poly()
            if poly and abs(_poly_area(poly)) <= LOBBY_OUTLINE_MAX_M2 * 1e6 and lift_opens_into(poly, box, fronts):
                whole = True
        if not whole:
            continue
        if poly is not None and is_dem(n):
            for c in _poly_cells(poly):
                c = clip(c)
                if c is not None:
                    rects.append(c)
            continue
        if poly is None and hasattr(r, "poly"):
            poly = r.poly()
        if poly and len(poly) > 4 and abs(_poly_area(poly)) < ROOM_RECT_FILL * a:
            # 0.11 (G19 HẦM 1 core 2): a room that is not a rectangle is taken by its REAL outline (its box
            # took the corner above the stair that is not Sảnh); cut into rectangles at its inner faces
            for c in _poly_cells(poly):
                c = clip(c)
                if c is not None:
                    rects.append(c)
            continue
        rg, _m = grow(r, walls, DEM_GAP_MM, 0.0, [r], COVER, allow_link=True)
        rg = clip(rg)
        if rg is not None:
            rects.append(rg)
    # doors swinging OUT of a piece push that whole side of the piece out by the swing depth
    # ("pic 2": the east edge runs straight past KT. Điện, KT. Nước, P. đệm rác and R1)
    base = [list(r) for r in rects]
    n_main = n_cells + len(extra or [])         # core box pieces + bays; the rest are room pieces
    push = {}                                   # (piece index, side) -> depth mm
    for d in doors or []:
        db = d[6] if len(d) > 6 else None
        if db is None or d[4] <= 0:
            continue
        if (db[2] - db[0]) > d[4] + CORE_DOOR_BOX_MM or (db[3] - db[1]) > d[4] + CORE_DOOR_BOX_MM:
            continue                            # a family box far bigger than the door (P5 smart lock: 13 m)
        in_cut = False                          # 0.12: a door of a notched-out room (the G19 WC's) is not the core's
        for sx, sy, ix, iy in cuts or []:
            if (d[0] > ix - CORE_DOOR_EDGE_MM if sx == 2 else d[0] < ix + CORE_DOOR_EDGE_MM) and \
                    (d[1] > iy - CORE_DOOR_EDGE_MM if sy == 3 else d[1] < iy + CORE_DOOR_EDGE_MM):
                in_cut = True
        if in_cut:
            continue
        corners = [(db[0], db[1]), (db[2], db[1]), (db[0], db[3]), (db[2], db[3])]
        if all([[r for r in base if r[0] - 1.0 <= q[0] <= r[2] + 1.0 and r[1] - 1.0 <= q[1] <= r[3] + 1.0]
                for q in corners]):
            continue                            # swings inside the core (0.11: across pieces too)
        for k, r in enumerate(base):
            if gap(r, [d[0], d[1], d[0], d[1]]) > CORE_DOOR_EDGE_MM:
                continue
            dist = [abs(d[0] - r[0]), abs(d[1] - r[1]), abs(d[0] - r[2]), abs(d[1] - r[3])]
            side = dist.index(min(dist))
            if dist[side] > CORE_DOOR_EDGE_MM:
                continue                        # inside the piece, not on its edge
            depth = [r[0] - db[0], r[1] - db[1], db[2] - r[2], db[3] - r[3]][side]
            # 0.13 (user G19 Tầng 1 / TẦNG 2: edges moved to 0.05-0.1 m past the swing): SWING_MARGIN_MM past
            # a door swing instead of the full margin
            depth -= max(0.0, margin - SWING_MARGIN_MM)
            # 0.12 (G19 HẦM 1 + Tầng 1 core 1): a Sảnh / đệm strip is pushed only by its wide end doors
            # (1.42 m); 0.95 m side doors swinging into the next room stay out, as the user drew
            narrow_side = k >= n_main and d[4] < STAIR_DOOR_MM
            if depth > 50.0 and not narrow_side and not (side in flush and abs(r[side] - box[side]) < 1.0):
                push[(k, side)] = max(push.get((k, side), 0.0), depth)
            break
    for (k, side), depth in push.items():
        r = list(base[k])
        if side == 0:
            r = [r[0] - depth, r[1], r[0], r[3]]
        elif side == 1:
            r = [r[0], r[1] - depth, r[2], r[1]]
        elif side == 2:
            r = [r[2], r[1], r[2] + depth, r[3]]
        else:
            r = [r[0], r[3], r[2], r[3] + depth]
        r = clip(r)
        if r is not None:
            rects.append(r)
    bx = union(rects)
    fat = [[r[0] - JOIN_MM, r[1] - JOIN_MM, r[2] + JOIN_MM, r[3] + JOIN_MM] for r in rects]
    outline = rect_union_outline(fat) if len(rects) > 1 else None
    full = (bx[2] - bx[0] + 2 * JOIN_MM) * (bx[3] - bx[1] + 2 * JOIN_MM)
    if outline is not None and full > 0 and (cuts or abs(_poly_area(outline)) < CORE_FILL_RECT * full):
        outline = _offset_ortho(outline, margin - JOIN_MM)
        try:
            import av_callout_can_ho
            # 0.12: up to CORE_MAX_CORNERS (G19 Tầng 1 core 2: stair bay + WC notch + door swings; with 8
            # the WC notch was smoothed away)
            smooth, _info = av_callout_can_ho.simplify_outline(list(outline), tol=CORE_STEP_MM, max_corners=CORE_MAX_CORNERS)
            if smooth and len(smooth) >= 4:
                outline = [tuple(q) for q in smooth]
        except Exception:
            pass
        if len(outline) <= 4:
            outline = None
    else:
        outline = None
    return [bx[0] - margin, bx[1] - margin, bx[2] + margin, bx[3] + margin], outline


def core_stair_item(b, lifts, walls, margin, doors=None, rooms=None, fronts=None):
    """0.3: a stair INSIDE a core (user 2026-11-03, P5 "Stair shaft only"): the stair grown to its own
    shaft walls (linked walls count), no lobby; a side that would reach into a lift of the core by
    more than LIFT_INTRUDE_MM stays at the stair's edge.
    0.4 (user "Yes, extend callout"): a side with no shaft wall found runs on to the stair's door.
    0.5 (user 2026-11-03, P5 TẦNG 1 / TẦNG 4): a đệm room joined to the stair room by a wide door is
    taken in, out to its outer wall faces, when it is the stair's OWN; a đệm SHARED with a lift (a
    lift opens into it, dem_shared) stays out. No đệm: the stair room alone."""
    box, miss = grow(b, walls, SHAFT_REACH_MM, 0.0, [b], COVER_STAIR, allow_link=True)
    moved = door_side(box, b, walls, doors)
    for side, face in moved.items():
        if side in miss:
            box[side] = face
            miss = [s for s in miss if s != side]
    with_dem, shared = False, False
    for n, r in rooms or []:
        if not is_dem(n) or gap(box, r) > DEM_GAP_MM:
            continue
        link = False                            # a wide door between the stair room and the đệm
        for d in doors or []:
            p = [d[0], d[1], d[0], d[1]]
            if d[4] >= STAIR_DOOR_MM and gap(box, p) <= DEM_DOOR_MM and gap(r, p) <= DEM_DOOR_MM:
                link = True
                break
        if not link:
            continue
        if dem_shared(r, fronts):
            shared = True
            continue
        rg, _m = grow(r, walls, DEM_GAP_MM, 0.0, [r], COVER, allow_link=True)
        box = union([box, rg])
        with_dem = True
    for l in lifts:
        if l[1] >= box[3] or l[3] <= box[1] or l[0] >= box[2] or l[2] <= box[0]:
            continue                                        # no overlap at all
        if l[1] < b[3] and l[3] > b[1]:                     # lift beside the stair (west / east)
            if box[2] - l[0] > LIFT_INTRUDE_MM and l[0] >= b[2] - 1.0:
                box[2] = b[2]
            if l[2] - box[0] > LIFT_INTRUDE_MM and l[2] <= b[0] + 1.0:
                box[0] = b[0]
        if l[0] < b[2] and l[2] > b[0]:                     # lift above / below the stair
            if box[3] - l[1] > LIFT_INTRUDE_MM and l[1] >= b[3] - 1.0:
                box[3] = b[3]
            if l[3] - box[1] > LIFT_INTRUDE_MM and l[3] <= b[1] + 1.0:
                box[1] = b[1]
    box = [box[0] - margin, box[1] - margin, box[2] + margin, box[3] + margin]
    return {"kind": "stair", "box": box, "outline": None, "members": 1, "missing": miss,
            "with_dem": with_dem, "dem_shared": shared, "in_core": True}


def space_at(p, walls, max_len=RAY_MM):
    """The walled rectangle around point p (mm): the nearest wall face in each of the 4 directions.
    None when a direction finds no wall (open space)."""
    found = [None, None, None, None]          # west, south, east, north faces
    for w in walls:
        ax, ay, bx, by, t = w[0], w[1], w[2], w[3], w[4]
        h = t / 2.0
        if w[10] == 1 and w[7] - h <= p[1] <= w[9] + h:                            # vertical wall
            x = w[11]
            if x < p[0] and p[0] - x <= max_len and (found[0] is None or x + h > found[0]):
                found[0] = x + h
            elif x > p[0] and x - p[0] <= max_len and (found[2] is None or x - h < found[2]):
                found[2] = x - h
        elif w[10] == 2 and w[6] - h <= p[0] <= w[8] + h:                          # horizontal wall
            y = w[11]
            if y < p[1] and p[1] - y <= max_len and (found[1] is None or y + h > found[1]):
                found[1] = y + h
            elif y > p[1] and y - p[1] <= max_len and (found[3] is None or y - h < found[3]):
                found[3] = y - h
    if None in found or found[2] <= found[0] or found[3] <= found[1]:
        return None
    return found


def _poly_area(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        a += pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1]
    return a / 2.0


def rect_union_outline(rects):
    """Outline (CCW, mm) of the union of axis rectangles that touch / overlap; None if they make
    several pieces or holes."""
    xs = sorted(set([r[0] for r in rects] + [r[2] for r in rects]))
    ys = sorted(set([r[1] for r in rects] + [r[3] for r in rects]))
    if len(xs) < 2 or len(ys) < 2:
        return None

    def filled(i, j):
        if i < 0 or j < 0 or i >= len(xs) - 1 or j >= len(ys) - 1:
            return False
        cx, cy = (xs[i] + xs[i + 1]) / 2.0, (ys[j] + ys[j + 1]) / 2.0
        for r in rects:
            if r[0] <= cx <= r[2] and r[1] <= cy <= r[3]:
                return True
        return False
    edges = {}                                   # start -> end, filled cell on the left (CCW)
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            if not filled(i, j):
                continue
            if not filled(i, j - 1):
                edges[(xs[i], ys[j])] = (xs[i + 1], ys[j])
            if not filled(i + 1, j):
                edges[(xs[i + 1], ys[j])] = (xs[i + 1], ys[j + 1])
            if not filled(i, j + 1):
                edges[(xs[i + 1], ys[j + 1])] = (xs[i], ys[j + 1])
            if not filled(i - 1, j):
                edges[(xs[i], ys[j + 1])] = (xs[i], ys[j])
    if not edges:
        return None
    start = sorted(edges.keys())[0]
    loop, cur = [start], edges[start]
    while cur != start:
        if cur not in edges or len(loop) > len(edges):
            return None
        loop.append(cur)
        cur = edges[cur]
    if len(loop) != len(edges):
        return None                              # several pieces / holes
    out = []                                     # drop points on straight runs
    n = len(loop)
    for k in range(n):
        a, b, c = loop[k - 1], loop[k], loop[(k + 1) % n]
        if not ((a[0] == b[0] == c[0]) or (a[1] == b[1] == c[1])):
            out.append(b)
    return out


def _offset_ortho(pts, d):
    """Push every edge of a CCW axis-aligned outline out by d (mm)."""
    try:
        import av_callout_can_ho
        return [tuple(p) for p in av_callout_can_ho.offset_outline(list(pts), d)]
    except Exception:
        b = union([[p[0], p[1], p[0], p[1]] for p in pts])
        return [(b[0] - d, b[1] - d), (b[2] + d, b[1] - d), (b[2] + d, b[3] + d), (b[0] - d, b[3] + d)]


def plan_items(stairs, lifts, rooms, walls, margin=MARGIN_MM, basement=False, doors=None, fronts=None):
    """Pure-Python core of find_items. stairs / lifts: boxes; rooms: [(name, box)]; walls: segments.
    Returns (items, notes) with items = {"kind", "box", "members", "missing", "with_dem"}."""
    walls = prep_walls(walls)
    boxes = [("stair", b) for b in stairs] + [("lift", b) for b in lifts]
    items = []
    in_core = 0
    all_boxes = [b for _, b in boxes]
    # walls that can make a corridor: not hugging a lift / stair (their shafts), near the stairs + lifts;
    # filtered ONCE (IronPython: filtering per pair took 85 s on P4 TẦNG 3)
    if all_boxes:
        ub = union(all_boxes)
        r = GROUP_MM + CORRIDOR_PAST_MM + 1000.0
        area = [w for w in walls if w[8] >= ub[0] - r and w[6] <= ub[2] + r and
                w[9] >= ub[1] - r and w[7] <= ub[3] + r]
        hug = set()                             # walls lying wholly round a lift / stair (its shaft)
        h = HUG_MM
        for bx in all_boxes:
            x0, y0, x1, y1 = bx[0] - h, bx[1] - h, bx[2] + h, bx[3] + h
            for k in range(len(area)):
                w = area[k]
                if w[6] >= x0 and w[8] <= x1 and w[7] >= y0 and w[9] <= y1:
                    hug.add(k)
        free = [area[k] for k in range(len(area)) if k not in hug]
    else:
        free = []
    # 0.6 (user 2026-11-07, P4 TẦNG 1 ST02 / P5 TẦNG 1 core 2): lifts join each other within GROUP_MM
    # (not across a corridor), but a STAIR joins a core only when it stands against one of its lifts
    # (STAIR_JOIN_MM): the stair behind the WCs (ST05, 2.2 m from the rubbish lift) is not the core's,
    # and must not chain further lifts into it. Stairs near no lift group among themselves as before.
    n_st = len(stairs)
    lift_idx = list(range(n_st, len(boxes)))
    lgroups = [[lift_idx[i] for i in g] for g in cluster([boxes[i][1] for i in lift_idx], GROUP_MM, free)]
    loose = []
    for i in range(n_st):
        best = None
        for gi, g in enumerate(lgroups):
            dmin = min([gap(boxes[i][1], boxes[j][1]) for j in g])
            if dmin <= STAIR_JOIN_MM and (best is None or dmin < best[0]):
                best = (dmin, gi)
        if best is None:
            loose.append(i)
        else:
            lgroups[best[1]].append(i)
    sgroups = [[loose[i] for i in g] for g in cluster([boxes[i][1] for i in loose], GROUP_MM, free)] if loose else []
    groups = [sorted(g) for g in lgroups] + sgroups
    # shafts that are only in a linked (structural) model: thick, short linked walls near a core, each
    # given to the NEAREST core only (P4: the lifts across the corridor have their own shaft walls)
    core_ids = [k for k, g in enumerate(groups) if "lift" in [boxes[i][0] for i in g]]
    core_box = dict((k, union([boxes[i][1] for i in groups[k]])) for k in core_ids)
    shafts = dict((k, []) for k in core_ids)
    for w in walls:
        if len(w) > 5 and w[5] and w[4] >= SHAFT_T_MM and                 ((w[2] - w[0]) ** 2 + (w[3] - w[1]) ** 2) ** 0.5 <= SHAFT_MAX_MM:
            wb = [w[6] - w[4] / 2.0, w[7] - w[4] / 2.0, w[8] + w[4] / 2.0, w[9] + w[4] / 2.0]
            best = None
            for k in core_ids:
                dk = min([gap(boxes[i][1], wb) for i in groups[k]])
                if best is None or dk < best[0]:
                    best = (dk, k)
            if best is not None and gap(core_box[best[1]], wb) <= SHAFT_NEAR_MM:
                # 0.11 (user 2026-11-12, G19 HẦM 1 cores 1 + 2 corrected by hand): a concrete wall that runs
                # on PAST the lifts / stair (G19: the shaft walls carry on 2.5 m south round a space behind
                # the lifts, and 2.5 m north between the TMDV rooms) counts only alongside them: clipped to
                # the lifts + stair box grown by SHAFT_CLIP_MM. Walls wholly away from it count as before
                # (P5 HẦM 3: a shaft with no lift family 3.6 m from the lifts).
                cb = core_box[best[1]]
                band = [cb[0] - SHAFT_CLIP_MM, cb[1] - SHAFT_CLIP_MM, cb[2] + SHAFT_CLIP_MM, cb[3] + SHAFT_CLIP_MM]
                cl = [max(wb[0], band[0]), max(wb[1], band[1]), min(wb[2], band[2]), min(wb[3], band[3])]
                if cl[2] > cl[0] and cl[3] > cl[1]:
                    wb = cl
                shafts[best[1]].append(wb)
    for k, g in enumerate(groups):
        kinds = [boxes[i][0] for i in g]
        members = [boxes[i][1] for i in g]
        if "lift" in kinds:
            members = members + shafts[k]
            box, miss = grow(union(members), walls, REACH_CORE_MM, 0.0, members)
            # small rooms reaching into the core belong to it (basement: KT. Nước), then grow again
            # (basement only: on typical floors the core stops at its wall line, user 2026-10-31)
            extra = [r for n, r in rooms if basement and overlap_share(r, box) >= ROOM_SHARE and
                     (r[2] - r[0]) * (r[3] - r[1]) <= ROOM_MAX_M2 * 1e6]
            if extra:
                members = members + extra
                box, miss = grow(union(members + [box]), walls, REACH_CORE_MM, 0.0, members)
            if basement:
                box = take_attached(box, walls)
            # 0.10 (P5 TẦNG 1 core 1, user's corrected crop): corners taken by rooms of another use are
            # notched out (read on the wall box), then sides with no wall line run on through their doors
            cuts = core_cuts(box, rooms, [boxes[i][1] for i in g])   # 0.12: lifts + stairs (a WC's thick wall is no shaft to keep)
            wall_box = list(box)
            box, flush = core_door_runs(box, miss, walls, doors)
            for x in list(flush):               # never tighter than the plain margin would be
                if abs(box[x] - wall_box[x]) < margin:
                    box[x] = wall_box[x]
                    flush.remove(x)
            miss = [x for x in miss if x not in flush]
            bays = core_bays(box, walls, doors, rooms, flush, max(0.0, margin - SWING_MARGIN_MM),
                             [boxes[i][1] for i in g if boxes[i][0] == "stair"])
            box, outline = core_shape(box, rooms, walls, doors, margin, cuts, flush, fronts, bays)
            items.append({"kind": "core", "box": box, "outline": outline, "members": len(g), "missing": miss,
                          "with_dem": False})
            in_core += kinds.count("stair")
            g_lifts = [boxes[i][1] for i in g if boxes[i][0] == "lift"]
            for i in g:                         # 0.3: each stair of the core: its shaft only
                if boxes[i][0] == "stair":
                    items.append(core_stair_item(boxes[i][1], g_lifts, walls, margin, doors, rooms, fronts))
        else:
            for b in members:                   # stairs without lifts: one item each
                items.append(stair_item(b, rooms, walls, doors or [], margin))
    return items, in_core


# ---------------------------------------------------------------------------
# Technical rooms by name (0.14, user 2026-11-13 "Technical rooms" / "Yes, build it")
#   * a technical room = its name says KT / Kỹ thuật / quạt / bơm / MDF / IDF / tủ điện / máy phát /
#     trạm biến áp / gen (accents, dots, spaces and capitals ignored); 'WC KT' is a WC, not one;
#   * rooms sharing a wall (within TECH_JOIN_MM, chained) make ONE callout (KT.Điện + KT.Nước pair);
#   * shape = each room's real outline grown to its own walls, door swings outward taken in (0.1 m past
#     the swing), the margin past the walls; one outline (steps < 0.4 m pushed out);
#   * a room mostly inside a core callout is skipped (already drawn there) unless asked for;
#   * a room whose box is bigger than TECH_MAX_M2 is skipped with a note (drawn wrong: P5 'KT Điện' 3,599 m²).
# ---------------------------------------------------------------------------
TECH_RE = re.compile(u"(^|[^A-Z])(KT|KY THUAT|QUAT|BOM|MDF|IDF|TU DIEN|MAY PHAT|BIEN AP|GEN|HA THE|TRUNG THE|"
                     u"BON DAU|CHUA CHAY|KICH SONG|UPS|SERVER|MPD|PHAT DIEN|TANK DAU|CC KHI|MANG)([^A-Z]|$)")
# 0.16: + P5 'MPĐ' (máy phát điện), 'Tank dầu chính', 'CC Khí', 'Mạng'
TECH_FAMILIES = [                         # 0.16: what a technical room is for (first match wins)
    ("PUMP", re.compile(u"(^|[^A-Z])(BOM|LOC)([^A-Z]|$)")),
    ("FAN", re.compile(u"(^|[^A-Z])QUAT([^A-Z]|$)")),
    ("GEN", re.compile(u"(^|[^A-Z])(MAY PHAT|MPD|PHAT DIEN|BON DAU|TANK DAU)([^A-Z]|$)")),
    ("TEL", re.compile(u"(^|[^A-Z])(KICH SONG|MANG|MDF|IDF|SERVER)([^A-Z]|$)")),
    ("KT", re.compile(u"(^|[^A-Z])KT\\W*(DIEN|D|NUOC|N)([^A-Z]|$)")),   # the KT.Điện + KT.Nước riser pair
    ("ELEC", re.compile(u"(^|[^A-Z])(HA THE|TRUNG THE|TU DIEN|BIEN AP|UPS)([^A-Z]|$)")),
]
TECH_SLANT_LEN_MM = 2500.0    # 0.16: a room is 'slanted' with a wall this long ...
TECH_SLANT_DEG = 5.0          # ... this many degrees off square (P5 Kích sóng: 5.2 m at 12°); or its group is rotated
TECH_STACK_GAP_MM = 60.0      # 0.16: walls this close face to face are one wall build-up (finish + structure)
TECH_ALCOVE_MM = 2000.0       # 0.16: an unroomed strip this deep, opening off a room through a gap in its wall, is the room's
TECH_ALCOVE_GAP_MM = 500.0    # ... gap at least this wide (P5 HẦM 1 MPĐ: 0.6 m into a 1.4 m strip by P. Hạ thế)
TECH_SLANT_SHARE = 0.35       # 0.16: ... and slanted walls make at least this share of its outline
TECH_POLY_WALL_MM = 900.0    # 0.16: a slanted room's edge goes out to the far face of a parallel wall this close
TECH_FAMILY_JOIN_MM = 3000.0  # 0.16: rooms of the same function this far apart still make one callout (P5 Quạt thải 01 + 02)
TECH_ANGLE_MIN = 1.0          # 0.16: rooms drawn at least this many degrees off square are shaped in their own angle   # 0.14: + G19 Hạ thế, Trung thế,
                                                                            # Bồn dầu, Chữa cháy khí, P. Kích sóng
TECH_SHAFT_TOUCH_MM = 400.0  # 0.15: a shaft this close to a technical room's wall faces is taken in with it
TECH_SHAFT_MAX_M2 = 30.0     # ... if its loop is at most this big (G19 shafts 2.5-6 m²)
TECH_SHAFT_WALL_MM = 1000.0  # ... grown to its own walls this far out (G19: the outer wall 0.7 m past a shaft)
TECH_MECH_RE = re.compile(u"(^|[^A-Z])(QUAT|BOM|BON DAU|GEN|MAY PHAT|MPD|PHAT DIEN|TANK DAU)([^A-Z]|$)")   # ventilated rooms win a shared shaft
TECH_TRUC_RE = re.compile(u"(^|[^A-Z])BU KHI([^A-Z]|$)")   # 0.17: 'Trục bù khí' (make-up air shaft room) ...
TECH_TRUC_HOST_RE = re.compile(u"(^|[^A-Z])QUAT CAP([^A-Z]|$)")   # ... belongs to the supply-fan room next to it
TECH_TRUC_SPLIT = False       # 0.17: True = room, shafts and trục each their own piece; False = rule below
TECH_TRUC_STEP_MM = 1200.0    # 0.17: with a trục, steps up to this deep are squared off (G19 HẦM 1 Quạt cấp 02: 1.1 m)
TECH_TRUC_SHAFT_SHARE = 0.6  # 0.17: with a trục, a shaft along >= this share of the room's side joins the room block
TECH_SLIVER_MM = 300.0  # 0.15: room-outline pieces thinner than this (door openings) are dropped
TECH_SNAP_MM = 50.0   # room outlines snapped to this before shaping (G19: 15 mm jogs made 12-corner crops)
TECH_JOIN_MM = 600.0    # technical rooms this close (across a wall) make one callout
TECH_MAX_M2 = 300.0     # a technical room box bigger than this is drawn wrong: skipped with a note
TECH_WALL_MM = 450.0    # a room grows to its own walls this far out (wall thickness + slack)
TECH_IN_CORE = 0.5      # a room with this share inside a core callout is the core's (skipped by default)


def is_technical(name):
    """0.14: a technical room by its name (see above)."""
    s = _strip(name or u"").strip()
    if not s or re.match(u"W\\.?\\s*C([^A-Z]|$)", s):
        return False
    return TECH_RE.search(s) is not None


def room_key(name):
    """0.14: one key for the spellings of a name: 'KT.Điện' / 'KT Điện' / 'KT. Điện' / 'KT.Đ' -> 'KTDIEN',
    'Phòng quạt cấp' -> 'PQUATCAP'."""
    s = re.sub(u"[^A-Z0-9]", u"", _strip(name or u""))
    s = re.sub(u"^PHONG", u"P", s)
    return {u"KTD": u"KTDIEN", u"KTN": u"KTNUOC"}.get(s, s)


def tech_names(rooms):
    """0.14: {key: [shown name, count]} of the technical rooms in `rooms` ([(name, box)])."""
    out = {}
    for n, r in rooms or []:
        if is_technical(n):
            k = room_key(n)
            if k not in out:
                out[k] = [(n or u"").strip(), 0]
            out[k][1] += 1
    return out


def number_same_rooms(items):
    """0.14 (G19 TẦNG 2: three 'P. Quạt thải' got '(2)' / '(3)' from Revit): technical-room items with the
    same {room} name are numbered 01, 02 … in reading order (their {n})."""
    rs = [it for it in items if it.get("kind") == "room" and not it.get("room_numbered")]

    def key(it):                                # 'P. QUẠT THẢI' = 'P.QUẠT THẢI' (spaces / dots ignored)
        return u"".join([room_key(x) for x in (it.get("room") or u"").split(u" + ")])
    count = {}
    for it in rs:
        count[key(it)] = count.get(key(it), 0) + 1
    seen = {}
    for it in sorted(rs, key=lambda x: x.get("n", 0)):
        k = key(it)
        if count.get(k, 0) > 1:
            seen[k] = seen.get(k, 0) + 1
            it["room"] = u"%s %02d" % (it.get("room"), seen[k])
            it["room_numbered"] = True


def _pieces_shape(rects, doors, margin):
    """0.14: pieces (mm rectangles at the walls' outer faces) + the door swings that reach out of them
    (SWING_MARGIN_MM past the swing) -> (box + margin, outline or None)."""
    base = [list(r) for r in rects]
    rects = [list(r) for r in rects]
    trim = max(0.0, margin - SWING_MARGIN_MM)
    push = {}
    for d in doors or []:
        db = d[6] if len(d) > 6 else None
        if db is None or d[4] <= 0:
            continue
        if (db[2] - db[0]) > d[4] + CORE_DOOR_BOX_MM or (db[3] - db[1]) > d[4] + CORE_DOOR_BOX_MM:
            continue
        corners = [(db[0], db[1]), (db[2], db[1]), (db[0], db[3]), (db[2], db[3])]
        if all([[r for r in base if r[0] - 1.0 <= q[0] <= r[2] + 1.0 and r[1] - 1.0 <= q[1] <= r[3] + 1.0]
                for q in corners]):
            continue                            # swings inside
        for k, r in enumerate(base):
            if gap(r, [d[0], d[1], d[0], d[1]]) > CORE_DOOR_EDGE_MM:
                continue
            dist = [abs(d[0] - r[0]), abs(d[1] - r[1]), abs(d[0] - r[2]), abs(d[1] - r[3])]
            side = dist.index(min(dist))
            if dist[side] > CORE_DOOR_EDGE_MM:
                continue
            depth = [r[0] - db[0], r[1] - db[1], db[2] - r[2], db[3] - r[3]][side] - trim
            if depth > 50.0:
                push[(k, side)] = max(push.get((k, side), 0.0), depth)
            break
    for (k, side), depth in push.items():
        r = base[k]
        rects.append([[r[0] - depth, r[1], r[0], r[3]], [r[0], r[1] - depth, r[2], r[1]],
                      [r[2], r[1], r[2] + depth, r[3]], [r[0], r[3], r[2], r[3] + depth]][side])
    bx = union(rects)
    outline = None
    if len(rects) > 1:
        fat = [[r[0] - JOIN_MM, r[1] - JOIN_MM, r[2] + JOIN_MM, r[3] + JOIN_MM] for r in rects]
        outline = rect_union_outline(fat)
        full = (bx[2] - bx[0] + 2 * JOIN_MM) * (bx[3] - bx[1] + 2 * JOIN_MM)
        if outline is not None and full > 0 and abs(_poly_area(outline)) < CORE_FILL_RECT * full:
            outline = _offset_ortho(outline, margin - JOIN_MM)
            try:
                import av_callout_can_ho
                # 0.15 (user P5 TẦNG TUM KT pair: steps of 0.45-0.8 m kept round the rooms): rooms keep steps
                # from 0.4 m (cores push out up to 1.1 m); the 50 mm snap removes the 15 mm jogs
                smooth, _info = av_callout_can_ho.simplify_outline(list(outline), tol=400.0, max_corners=CORE_MAX_CORNERS)
                if smooth and len(smooth) >= 4:
                    outline = [tuple(q) for q in smooth]
            except Exception:
                pass
            if len(outline) <= 4:
                outline = None
        else:
            outline = None
    return [bx[0] - margin, bx[1] - margin, bx[2] + margin, bx[3] + margin], outline


def straighten_walls(walls):
    """0.15 (G19 basement outer wall: 70 m long, drifting 0.33 m): a wall within 1 % of straight is cut into
    pieces of at most 4 m, each straight enough to count as horizontal / vertical. Technical rooms only
    (used for cores it changed P5's stair grouping)."""
    out = []
    for w in walls or []:
        ax, ay, bx, by = w[0], w[1], w[2], w[3]
        dx, dy = abs(ax - bx), abs(ay - by)
        if dx >= 50.0 and dy >= 50.0 and (dy < 0.01 * dx or dx < 0.01 * dy):
            n = int((dx * dx + dy * dy) ** 0.5 / 4000.0) + 1
            for k in range(n):
                out.append((ax + (bx - ax) * k / float(n), ay + (by - ay) * k / float(n),
                            ax + (bx - ax) * (k + 1) / float(n), ay + (by - ay) * (k + 1) / float(n), w[4],
                            w[5] if len(w) > 5 else False))
        else:
            out.append(tuple(w[:6]))
    return out


def room_items(rooms, walls, doors, margin=MARGIN_MM, cores=None, skip=None, in_core=False, shafts=None):
    """0.14: callout items for the technical rooms. cores = core items of the level (in-core test);
    skip = room keys left out (unticked in the window); in_core = also rooms inside a core callout.
    -> (items, {"bad": [(name, m²)], "inside": n})."""
    walls = prep_walls(straighten_walls(walls))
    cand, info = [], {"bad": [], "inside": 0}
    for n, r in rooms or []:
        if not is_technical(n) or (skip and room_key(n) in skip):
            continue
        a = (r[2] - r[0]) * (r[3] - r[1])
        if a <= 0:
            continue
        if a > TECH_MAX_M2 * 1e6:
            info["bad"].append(((n or u"").strip(), a / 1e6))
            continue
        poly = r.poly() if hasattr(r, "poly") else None
        if poly is not None and len(poly) >= 3 and abs(_poly_area(poly)) < 0.5e6:
            continue                            # 0.16: a broken room outline (P5 'Tank dầu chính': 0 m²)
        if poly:
            sn = TECH_SNAP_MM
            poly = [(round(q[0] / sn) * sn, round(q[1] / sn) * sn) for q in poly]
            poly = [q for i, q in enumerate(poly) if q != poly[i - 1]]
        if not in_core and cores:
            mine = False
            for c in cores:
                cb = c["box"]
                if poly:
                    share = abs(_poly_area(_clip_poly(poly, cb) or [(0, 0)])) / max(1.0, abs(_poly_area(poly)))
                else:
                    share = overlap_share(r, cb)
                if share >= TECH_IN_CORE:
                    mine = True
                    break
            if mine:
                info["inside"] += 1
                continue
        cand.append(((n or u"").strip(), r, poly))
    # 0.16 (user 2026-11-13 on P5 MB CALLOUT HẦM 1: "pay attention to grouping to be more logical"): rooms are
    # grouped by FUNCTION (tech_groups), and a group whose rooms are drawn at an angle (P5 HẦM 1 west wing,
    # 12°) is shaped in its own angle and turned back, so its crop is diagonal like the room
    groups = []
    for g in tech_groups(cand):
        g = sorted(g, key=lambda j: (-cand[j][1][3], cand[j][1][0]))
        names = []
        for i in g:
            if cand[i][0] not in names:
                names.append(cand[i][0])
        polys = [cand[i][2] or _box_poly(cand[i][1]) for i in g]
        th = _dominant_angle(polys)
        f, finv = _rotator(-th), _rotator(th)
        gb = union([list(cand[i][1][:4]) for i in g])
        near = [w for w in walls if w[8] >= gb[0] - 6000 and w[6] <= gb[2] + 6000 and w[9] >= gb[1] - 6000 and w[7] <= gb[3] + 6000]
        if th:
            W = []
            for w in near:
                a, b = f((w[0], w[1])), f((w[2], w[3]))
                W.append((a[0], a[1], b[0], b[1], w[4], w[5]))
            W = prep_walls(straighten_walls(W))
            D = []
            for d in doors or []:
                p, fo = f((d[0], d[1])), _rotator(-th)((d[2], d[3]))
                db = d[6] if len(d) > 6 else None
                if db is not None:
                    cs = [f((x, y)) for x in (db[0], db[2]) for y in (db[1], db[3])]
                    db = union([[q[0], q[1], q[0], q[1]] for q in cs])
                D.append((p[0], p[1], fo[0], fo[1], d[4], None, db))
            S = []
            for sb in shafts or []:
                cs = [f((x, y)) for x in (sb[0], sb[2]) for y in (sb[1], sb[3])]
                S.append(union([[q[0], q[1], q[0], q[1]] for q in cs]))
        else:
            W, D, S = near, doors, list(shafts or [])
        rects = []
        broken = False
        for i, poly in zip(g, polys):
            rp = [f(q) for q in poly] if th else poly
            if th:
                sn = TECH_SNAP_MM
                rp = [(round(q[0] / sn) * sn, round(q[1] / sn) * sn) for q in rp]
                rp = [q for k, q in enumerate(rp) if q != rp[k - 1]]
            rb = union([[q[0], q[1], q[0], q[1]] for q in rp])
            if not th:                          # square groups: the room's own box, as in 0.15 (P5 Quạt cấp 02 H2/H3)
                rb = list(cand[i][1][:4])
            a = (rb[2] - rb[0]) * (rb[3] - rb[1])
            if abs(_poly_area(rp)) < 0.7 * a:
                broken = True                  # 0.16: a badly drawn room (P5 'CC Khí': a 4 m² triangle)
            cells = _poly_cells(rp) if len(rp) > 4 and abs(_poly_area(rp)) < ROOM_RECT_FILL * a else [rb]
            # 0.15 (G19 TẦNG 2 fan rooms: 0.23 m strips where the outline runs into the door openings made
            # 12-corner crops): pieces thinner than a wall AND short are dropped (P5 TUM: long thin kept)
            cells = [c for c in cells if min(c[2] - c[0], c[3] - c[1]) >= TECH_SLIVER_MM or
                     max(c[2] - c[0], c[3] - c[1]) > 1600.0] or cells
            for c in cells:
                gc, _m = grow(c, W, TECH_WALL_MM, 0.0, [c], 0.5, allow_link=True)
                rects.append(gc)
        groups.append({"g": g, "rects": rects, "names": names, "shafts": [], "th": th, "finv": finv,
                       "W": W, "D": D, "S": S, "mech": bool([x for x in names if TECH_MECH_RE.search(_strip(x))]),
                       "polys": polys, "near": near, "slanted": bool(th) or _slanted(polys), "broken": broken,
                       "f": f, "truc": [], "gb": gb})
    # 0.17 (user 2026-11-16, G19 HẦM 2 corrected: "quạt cấp room would need to contain trục bù khí next to it on
    # all basement"): a room named 'Trục bù khí' joins the nearest supply-fan group (P. Quạt cấp) up to
    # TECH_FAMILY_JOIN_MM away (G19 HẦM 2: 0.2 m and 2.4 m), grown to its own walls
    for n, r in rooms or []:
        if not TECH_TRUC_RE.search(_strip(n or u"")):
            continue
        rp0 = r.poly() if hasattr(r, "poly") else None
        rp0 = rp0 if rp0 and len(rp0) >= 3 else _box_poly(r)
        best = None
        for G in groups:
            if not [x for x in G["names"] if TECH_TRUC_HOST_RE.search(_strip(x))]:
                continue
            if gap(G["gb"], list(r[:4])) > TECH_FAMILY_JOIN_MM:
                continue
            d = min([poly_gap(rp0, pp) for pp in G["polys"]])
            if d <= TECH_FAMILY_JOIN_MM and (best is None or d < best[0]):
                best = (d, G)
        if best is None:
            continue
        G = best[1]
        q = [G["f"](v) for v in rp0] if G["th"] else rp0
        c = union([[v[0], v[1], v[0], v[1]] for v in q])
        gc, _m = grow(c, G["W"], TECH_WALL_MM, 0.0, [c], 0.5, allow_link=True)
        G["truc"].append(gc)
    # 0.15 (user 2026-11-13, G19 HẦM 1 corrected by hand: "some rooms need the shaft next to it"; "Yes, keep that"):
    # a shaft (a loop of a Shaft Opening, <= TECH_SHAFT_MAX_M2) touching a VENTILATED group (fan / pump / oil tank /
    # generator; within TECH_SHAFT_TOUCH_MM of its wall faces) is taken in, grown to its own walls (up to
    # TECH_SHAFT_WALL_MM: the outer basement wall 0.7 m past a G19 shaft). Electrical / KT rooms take none.
    for G in groups:
        if not G["mech"]:
            continue
        for sb in G["S"]:
            a = (sb[2] - sb[0]) * (sb[3] - sb[1])
            if a <= 0 or a > TECH_SHAFT_MAX_M2 * 1e6:
                continue
            if not [r for r in G["rects"] if gap(r, sb) <= TECH_SHAFT_TOUCH_MM]:
                continue
            if [r for r in G["rects"] if min(r[2], sb[2]) - max(r[0], sb[0]) > 100.0 and min(r[3], sb[3]) - max(r[1], sb[1]) > 100.0]:
                continue
            gs, _m = grow(list(sb), G["W"], TECH_SHAFT_WALL_MM, 0.0, [list(sb)], 0.5, allow_link=True)
            G["shafts"].append(gs)
            G.setdefault("shafts_raw", []).append(list(sb))
    items = []
    for G in groups:
        if G["slanted"] and not G["broken"]:
            # 0.16 (user P5 HẦM 1 west wing): rooms with slanted walls follow their real outline, each edge out to
            # its own wall + margin, merged into one outline (P5 Hạ thế + Trung thế: 6 corners, Kích sóng: 4)
            offs = [offset_room(pp, G["near"], doors, float(margin)) for pp in G["polys"]]
            for sh in G["shafts"]:
                cs = [G["finv"](q) for q in [(sh[0], sh[1]), (sh[2], sh[1]), (sh[2], sh[3]), (sh[0], sh[3])]]
                offs.append(offset_room(cs, [], [], float(margin)))
            outline = union_outline([o for o in offs if len(o) >= 3])
            box = union([[q[0], q[1], q[0], q[1]] for q in outline])
            items.append({"kind": "room", "box": box, "outline": outline, "members": len(G["g"]), "missing": [],
                          "with_dem": False, "room": u" + ".join(G["names"]).upper(), "angle": G["th"],
                          "keys": sorted(set([room_key(x) for x in G["names"]])), "shafts": len(G["shafts"])})
            continue
        if G["truc"]:
            # 0.17: the supply-fan room (+ its shafts) and its trục bù khí: an L / stepped crop like the user's
            # a shaft running along at least half the room's side joins the room block (G19 HẦM 2 Quạt cấp 01);
            # a shorter one stays its own piece, leaving a notch (Quạt cấp 02: 2.5 m shaft by a 5.7 m room)
            # (measured on the shaft and room as drawn, before growing to walls)
            rq = [G["f"](v) for pp in G["polys"] for v in pp] if G["th"] else [v for pp in G["polys"] for v in pp]
            rb = union([[v[0], v[1], v[0], v[1]] for v in rq])
            blk, own = list(G["rects"]), []
            for sh, raw in zip(G["shafts"], G.get("shafts_raw") or G["shafts"]):
                ox = min(raw[2], rb[2]) - max(raw[0], rb[0])
                oy = min(raw[3], rb[3]) - max(raw[1], rb[1])
                side = (rb[2] - rb[0]) if ox > oy else (rb[3] - rb[1])
                (blk if max(ox, oy) >= TECH_TRUC_SHAFT_SHARE * side else own).append(sh)
            pcs = (G["rects"] + G["shafts"]) if TECH_TRUC_SPLIT else [union(blk)] + own
            pcs = [list(p) for p in pcs + G["truc"]]
            # 0.17 (user 2026-11-16, G19 HẦM 1 Quạt cấp 02 squared off a 1.1 m step where the room stops short of
            # its trục): a piece side up to TECH_TRUC_STEP_MM inside the overall box goes out to it; deeper notches
            # stay (HẦM 2 shaft notch, 2.7 m)
            ub = union(pcs)
            for p in pcs:
                for k in range(4):
                    if 0.0 < abs(ub[k] - p[k]) <= TECH_TRUC_STEP_MM:
                        p[k] = ub[k]
            box, outline = _pieces_shape(pcs, G["D"], float(margin))
        elif G["shafts"] or (G["slanted"] and G["broken"]):
            # 0.15: a room taken with its shaft is one plain rectangle round both (user's G19 corrections: all 4);
            # 0.16: a slanted group with a badly drawn room is the rectangle round it in its own angle
            # (user: "the phát điện strip is a rectangle but diagonal")
            ub = _alcoves(union(G["rects"] + G["shafts"]), G["W"], _occupied(rooms, G, cand))
            box, _o = _pieces_shape([ub], G["D"], float(margin))   # door swings too
            outline = None
        else:
            box, outline = _pieces_shape(G["rects"], G["D"], float(margin))
        if G["th"]:                             # back to the model's frame: a diagonal crop
            pts = outline or [(box[0], box[1]), (box[2], box[1]), (box[2], box[3]), (box[0], box[3])]
            outline = [G["finv"](q) for q in pts]
            box = union([[q[0], q[1], q[0], q[1]] for q in outline])
        items.append({"kind": "room", "box": box, "outline": outline, "members": len(G["g"]), "missing": [],
                      "with_dem": False, "room": u" + ".join(G["names"]).upper(), "angle": G["th"],
                      "keys": sorted(set([room_key(x) for x in G["names"]])), "shafts": len(G["shafts"])})
    return items, info


def _occupied(rooms, G, cand):
    """0.16: a test 'does any other room cover (> 1 m²) this box of the group's frame?' for _alcoves."""
    own = set([id(cand[i][1]) for i in G["g"]])
    f = _rotator(-G["th"]) if G["th"] else None
    gb = union([list(cand[i][1][:4]) for i in G["g"]])
    near = []
    for n, r in rooms or []:
        if id(r) in own or r[2] < gb[0] - 4000 or r[0] > gb[2] + 4000 or r[3] < gb[1] - 4000 or r[1] > gb[3] + 4000:
            continue
        near.append(r)
    cache = {}

    def test(band):
        for r in near:
            if id(r) not in cache:
                p = r.poly() if hasattr(r, "poly") else None
                p = p or _box_poly(r)
                cache[id(r)] = [f(q) for q in p] if f else p
            c = _clip_poly(cache[id(r)], band)
            if c and abs(_poly_area(c)) > 1e6:
                return True
        return False
    return test


def _alcoves(box, W, occupied):
    """0.16 (user P5 HẦM 1, MPĐ): a side of the box whose wall has an opening (a gap >= TECH_ALCOVE_GAP_MM with no
    wall) onto an unroomed strip up to TECH_ALCOVE_MM deep, closed by a parallel wall, moves out to that wall's far
    face: the strip is part of the room. box/W in the group's frame (walls square)."""
    out = list(box)
    for side in range(4):
        hor = side in (1, 3)                    # 1 = bottom, 3 = top: horizontal walls
        kind = 2 if hor else 1
        lo, hi = (box[0], box[2]) if hor else (box[1], box[3])
        edge = box[side]
        sg = 1.0 if side in (2, 3) else -1.0
        span = lambda w: (w[6], w[8]) if hor else (w[7], w[9])
        nearw = [w for w in W if w[10] == kind and abs(w[11] - edge) <= 400.0 and
                 min(span(w)[1], hi) - max(span(w)[0], lo) > 300.0]
        if not nearw:
            continue
        ivs = sorted([(max(lo, span(w)[0]), min(hi, span(w)[1])) for w in nearw])
        a0, a1 = ivs[0][0], max([v[1] for v in ivs])
        holes, cur = [], ivs[0][1]
        for v in ivs[1:]:
            if v[0] - cur >= TECH_ALCOVE_GAP_MM:
                holes.append((cur, v[0]))
            cur = max(cur, v[1])
        if not holes:
            continue
        far = None
        for w in W:
            if w[10] != kind:
                continue
            d = (w[11] - edge) * sg
            if d < 300.0 or d > TECH_ALCOVE_MM:
                continue
            sp = span(w)
            if min(sp[1], a1) - max(sp[0], a0) < 0.7 * (a1 - a0):
                continue
            if far is None or d < far[0]:
                far = (d, w)
        if far is None:
            continue
        w = far[1]
        face = w[11] + sg * w[4] / 2.0
        band = [a0, min(edge, face), a1, max(edge, face)] if hor else [min(edge, face), a0, max(edge, face), a1]
        if occupied(band):
            continue
        out[side] = face
    return out


def _slanted(polys):
    """0.16: True when a room outline has a wall (>= 0.8 m) that is not square to the model (P5 HẦM 1 west wing)."""
    import math
    tot = sl = 0.0
    for p in polys:
        for k in range(len(p)):
            a, b = p[k - 1], p[k]
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            tot += L
            if L < TECH_SLANT_LEN_MM:
                continue
            ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 90.0
            if TECH_SLANT_DEG <= ang <= 90.0 - TECH_SLANT_DEG:
                sl += L                         # (short walls a little off square are drawing noise: P5 fan rooms)
    # one slanted side is not enough (user P5 HẦM 1: Quạt cấp 02 with its 4.8 m slanted side stays a rectangle;
    # Kích sóng + Mạng, two slanted sides = half its outline, follows them)
    return tot > 0 and sl >= TECH_SLANT_SHARE * tot


def _clean_poly(p, tol=150.0):
    """Counter-clockwise, short edges (< 0.3 m) and near-straight corners (within tol) removed."""
    if _poly_area(p) < 0:
        p = list(reversed(p))
    p = _dp_closed(p, tol)
    return p


def _dp_closed(p, tol):
    """Douglas-Peucker on a closed outline (keeps the two farthest-apart points as anchors)."""
    if len(p) <= 4:
        return list(p)
    n = len(p)
    i0 = 0
    j0 = max(range(n), key=lambda j: (p[j][0] - p[0][0]) ** 2 + (p[j][1] - p[0][1]) ** 2)

    def dp(pts):
        if len(pts) < 3:
            return list(pts)
        a, b = pts[0], pts[-1]
        best, bi = -1.0, 0
        for k in range(1, len(pts) - 1):
            dd = _seg_dist(pts[k], a, b)
            if dd > best:
                best, bi = dd, k
        if best <= tol:
            return [a, b]
        left = dp(pts[:bi + 1])
        return left[:-1] + dp(pts[bi:])
    first = dp(p[i0:j0 + 1])
    second = dp(p[j0:] + [p[0]])
    out = first[:-1] + second[:-1]
    return out if len(out) >= 3 else list(p)


def _line_x(p1, d1, p2, d2):
    """Intersection of two lines (point + direction); None when nearly parallel."""
    den = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(den) < 1e-6:
        return None
    t = ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / den
    return (p1[0] + t * d1[0], p1[1] + t * d1[1])


def offset_room(poly, walls, doors, margin):
    """0.16: a room outline with each edge pushed out to the far face of its own wall (a wall parallel to the
    edge, within TECH_POLY_WALL_MM outside it), out past a door swing on it (SWING_MARGIN_MM), + the margin;
    works at any angle (P5 'Phòng kích sóng + Mạng': two walls square, two at 12°)."""
    import math
    p = _clean_poly(poly)
    n = len(p)
    if n < 3:
        return p
    trim = max(0.0, margin - SWING_MARGIN_MM)
    lines = []
    for k in range(n):
        a, b = p[k], p[(k + 1) % n]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < 1.0:
            lines.append(None)
            continue
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        nv = (u[1], -u[0])                      # outward for a counter-clockwise outline
        off = 0.0
        best = None
        hits = []
        for w in walls:
            wl = math.hypot(w[2] - w[0], w[3] - w[1])
            if wl < 300.0:
                continue
            wu = ((w[2] - w[0]) / wl, (w[3] - w[1]) / wl)
            if abs(wu[0] * u[0] + wu[1] * u[1]) < 0.995:
                continue
            t0 = (w[0] - a[0]) * u[0] + (w[1] - a[1]) * u[1]
            t1 = (w[2] - a[0]) * u[0] + (w[3] - a[1]) * u[1]
            if min(max(t0, t1), L) - max(min(t0, t1), 0.0) < min(500.0, 0.3 * L):
                continue
            mid = ((w[0] + w[2]) / 2.0, (w[1] + w[3]) / 2.0)
            dd = (mid[0] - a[0]) * nv[0] + (mid[1] - a[1]) * nv[1]
            if dd < -w[4] / 2.0 - 50.0 or dd > TECH_POLY_WALL_MM + 600.0:
                continue
            hits.append((dd - w[4] / 2.0, dd + w[4] / 2.0))
        # the nearest wall within reach, then on through walls built against it (P5 HẦM 1: a 20 mm finish on
        # the 600 mm retaining wall; the user's crop clears the retaining wall)
        hits.sort()
        if hits and hits[0][0] <= TECH_POLY_WALL_MM - 100.0:
            reach = hits[0][1]
            for h in hits[1:]:
                if h[0] <= reach + TECH_STACK_GAP_MM:
                    reach = max(reach, h[1])
            off = max(0.0, reach)
        for d in doors or []:
            db = d[6] if len(d) > 6 else None
            if db is None or d[4] <= 0 or _seg_dist((d[0], d[1]), a, b) > 400.0:
                continue
            if (db[2] - db[0]) > d[4] + CORE_DOOR_BOX_MM or (db[3] - db[1]) > d[4] + CORE_DOOR_BOX_MM:
                continue
            depth = max([(x - a[0]) * nv[0] + (y - a[1]) * nv[1] for x in (db[0], db[2]) for y in (db[1], db[3])])
            off = max(off, depth - trim)
        o = off + margin
        lines.append(((a[0] + nv[0] * o, a[1] + nv[1] * o), u))
    out = []
    for k in range(n):
        l1, l2 = lines[k - 1], lines[k]
        if l1 is None or l2 is None:
            continue
        q = _line_x(l1[0], l1[1], l2[0], l2[1])
        out.append(q if q is not None else l2[0])
    return out


def union_outline(polys, cell=50.0):
    """0.16: one outline round several outlines that touch / overlap (any angles): filled on a 50 mm grid
    row by row, traced, then straightened (Douglas-Peucker 120 mm). The largest piece if they don't touch."""
    if len(polys) == 1:
        return polys[0]
    bb = union([[q[0], q[1], q[0], q[1]] for p in polys for q in p])
    x0, y0 = bb[0] - cell, bb[1] - cell
    nx = int((bb[2] - x0) / cell) + 2
    ny = int((bb[3] - y0) / cell) + 2
    filled = set()
    for j in range(ny):
        y = y0 + (j + 0.5) * cell
        for p in polys:
            xs = []
            for k in range(len(p)):
                a, b = p[k - 1], p[k]
                if (a[1] > y) != (b[1] > y):
                    xs.append(a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1]))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                i0 = int((xs[k] - x0) / cell + 0.5)
                i1 = int((xs[k + 1] - x0) / cell - 0.5)
                for i in range(max(0, i0), min(nx, i1 + 1)):
                    filled.add((i, j))
    edges = {}
    for (i, j) in filled:
        if (i, j - 1) not in filled:
            edges[(i, j)] = (i + 1, j)
        if (i + 1, j) not in filled:
            edges[(i + 1, j)] = (i + 1, j + 1)
        if (i, j + 1) not in filled:
            edges[(i + 1, j + 1)] = (i, j + 1)
        if (i - 1, j) not in filled:
            edges[(i, j + 1)] = (i, j)
    loops = []
    seen = set()
    for st in sorted(edges):
        if st in seen:
            continue
        lp, cur = [st], edges[st]
        seen.add(st)
        while cur != st and cur in edges and cur not in seen:
            seen.add(cur)
            lp.append(cur)
            cur = edges[cur]
        loops.append(lp)
    if not loops:
        return polys[0]
    lp = max(loops, key=lambda L: abs(_poly_area(L)))
    pts = [(x0 + i * cell, y0 + j * cell) for i, j in lp]
    return _dp_closed(pts if _poly_area(pts) > 0 else list(reversed(pts)), 120.0)


def _box_poly(r):
    return [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])]


def _rotator(deg):
    """A function turning (x, y) by `deg` degrees about the origin (identity for 0)."""
    import math
    if not deg:
        return lambda p: (p[0], p[1])
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return lambda p: (p[0] * c - p[1] * s, p[0] * s + p[1] * c)


def _dominant_angle(polys):
    """0.16: the angle (degrees, -45..45) the rooms' walls are drawn at, weighted by edge length; 0 when they
    are square to the model (within TECH_ANGLE_MIN) or mixed. P5 HẦM 1 west wing: -12°."""
    import math
    acc = {}
    for p in polys:
        for k in range(len(p)):
            a, b = p[k - 1], p[k]
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            if L < 500.0:
                continue
            ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 90.0
            if ang > 45.0:
                ang -= 90.0
            key = int(round(ang))
            acc[key] = acc.get(key, 0.0) + L
    if not acc:
        return 0.0
    key = max(acc, key=lambda k: acc[k])
    if abs(key) < TECH_ANGLE_MIN:
        return 0.0
    num = den = 0.0                             # the length-weighted mean angle of that bucket (±1°)
    for p in polys:
        for k in range(len(p)):
            a, b = p[k - 1], p[k]
            L = math.hypot(b[0] - a[0], b[1] - a[1])
            if L < 500.0:
                continue
            ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 90.0
            if ang > 45.0:
                ang -= 90.0
            if abs(ang - key) <= 1.0:
                num += ang * L
                den += L
    return num / den if den else float(key)


def tech_family(name):
    """0.16: what a technical room is for: PUMP, FAN, GEN (generator + its oil), TEL, ELEC, WATER; None = a
    room that serves its neighbour (gas fire suppression 'CC khí', a plain 'KT' / 'Kỹ thuật')."""
    s = _strip(name or u"")
    for fam, rx in TECH_FAMILIES:
        if rx.search(s):
            return fam
    return None


def _seg_dist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    qx, qy = a[0] + t * dx, a[1] + t * dy
    return ((p[0] - qx) ** 2 + (p[1] - qy) ** 2) ** 0.5


def poly_gap(p, q):
    """0.16: the distance between two room outlines (0 when they touch or overlap)."""
    for a in p:
        if _in_poly(a, q):
            return 0.0
    for a in q:
        if _in_poly(a, p):
            return 0.0
    best = None
    for P, Q in ((p, q), (q, p)):
        for v in P:
            for k in range(len(Q)):
                dd = _seg_dist(v, Q[k - 1], Q[k])
                if best is None or dd < best:
                    best = dd
    return best if best is not None else 1e12


def tech_groups(cand):
    """0.16 (user, P5 HẦM 1): technical rooms grouped by FUNCTION. Rooms of the same function join when they
    touch (within TECH_JOIN_MM) or stand up to TECH_FAMILY_JOIN_MM apart (P5: Quạt thải 01 + 02, 1.5 m);
    rooms of different functions never join (P5: Kích sóng + Mạng apart from Hạ thế + Trung thế; P. Kỹ thuật
    (planned pump room) apart from the fan room it touches). A room with no function of its own (CC khí,
    plain KT) joins the group it stands against (P5: CC khí with the generator room). -> [[indexes]]"""
    n = len(cand)
    parent = list(range(n))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    fam = [tech_family(c[0]) for c in cand]
    P = [c[2] or _box_poly(c[1]) for c in cand]
    B = [list(c[1][:4]) for c in cand]
    gp = {}

    def pg(i, j):
        k = (min(i, j), max(i, j))
        if k not in gp:
            gp[k] = 1e12 if gap(B[i], B[j]) > TECH_FAMILY_JOIN_MM else poly_gap(P[i], P[j])
        return gp[k]
    for i in range(n):
        for j in range(i + 1, n):
            if fam[i] and fam[i] == fam[j] and pg(i, j) <= TECH_FAMILY_JOIN_MM:
                parent[root(j)] = root(i)
    for i in range(n):                          # rooms with no function: to the nearest group they touch
        if fam[i]:
            continue
        best = None
        for j in range(n):
            if j != i and fam[j] and pg(i, j) <= TECH_FAMILY_JOIN_MM and (best is None or pg(i, j) < best[0]):
                best = (pg(i, j), j)
        if best is not None:
            parent[root(i)] = root(best[1])
    for i in range(n):                          # ... else with each other when they touch
        for j in range(i + 1, n):
            if not fam[i] and not fam[j] and root(i) == i and pg(i, j) <= TECH_JOIN_MM:
                parent[root(j)] = root(i)
    out = {}
    for i in range(n):
        out.setdefault(root(i), []).append(i)
    return list(out.values())


def number_items(items):
    """{n} per kind in reading order (user 2026-10-31): top to bottom, then left to right. Items whose
    box centres are within ROW_MM in height make one row, numbered left to right."""
    for kind in ("core", "stair", "room"):
        ks = [it for it in items if it["kind"] == kind]
        ks.sort(key=lambda it: -(it["box"][1] + it["box"][3]) / 2.0)     # top first
        rows, top = [], None
        for it in ks:
            cy = (it["box"][1] + it["box"][3]) / 2.0
            if top is None or top - cy > ROW_MM:
                rows.append([])
                top = cy
            rows[-1].append(it)
        n = 0
        for row in rows:
            row.sort(key=lambda it: (it["box"][0] + it["box"][2]) / 2.0)  # left to right
            for it in row:
                n += 1
                it["n"] = n


def range_of(parent_name, level_name):
    """'TẦNG 4-18' from a plan name like 'Mặt bằng tầng 4-18 Copy 3', else the level name
    without 'MẶT BẰNG '."""
    m = re.search(u"(?i)t[ầa]ng\\s*(\\d+\\s*-\\s*\\d+)", parent_name or u"")
    if m:
        return u"TẦNG " + re.sub(u"\\s+", u"", m.group(1))
    lv = (level_name or u"").strip()
    up = lv.upper()
    if up.startswith(u"MẶT BẰNG "):
        lv = lv[len(u"MẶT BẰNG "):]
    return lv.strip(u" .").upper()


def auto_name(pattern, n, rng, level_name, room=u""):
    s = pattern or u""
    s = s.replace(u"{room}", room or u"")                   # 0.14: technical rooms' names
    s = s.replace(u"{nn}", u"%02d" % n).replace(u"{n}", u"%d" % n)
    s = s.replace(u"{range}", rng or u"").replace(u"{level}", level_name or u"")
    return u" ".join(s.split())


# ---------------------------------------------------------------------------
# Revit reading (READ-ONLY)
# ---------------------------------------------------------------------------
def eid(x):
    from System import Int64
    return DB.ElementId(Int64(int(x)))


def iv(element_id):
    try:
        return int(element_id.Value)
    except AttributeError:
        return int(element_id.IntegerValue)


def type_name(t):
    """The type's name. 0.9: read from SYMBOL_NAME_PARAM first: through pyrevit.api's DB,
    Element.Name.GetValue gave '' for every view type (2026-11-07), so the view-type boxes were blank."""
    try:
        p = t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
        if p is not None and p.AsString():
            return p.AsString()
    except Exception:
        pass
    try:
        n = DB.Element.Name.GetValue(t)
        if n:
            return n
    except Exception:
        pass
    return getattr(t, "Name", u"") or u""


class RoomBox(list):
    """0.10: a room's box [x0, y0, x1, y1] (mm) that also gives its outline (mm, this model's
    coordinates) on first use: poly(). Only rooms touching a core need it (reading every outline of
    every level would cost more than the rest)."""

    def __init__(self, box, elem=None, tf=None, poly=None):
        list.__init__(self, box)
        self.elem, self.tf, self._poly = elem, tf, poly

    def poly(self):
        if self._poly is None and self.elem is not None:
            pts = []
            try:
                segs = self.elem.GetBoundarySegments(DB.SpatialElementBoundaryOptions())
                if segs is not None and segs.Count > 0:
                    for seg in segs[0]:
                        q = seg.GetCurve().GetEndPoint(0)
                        if self.tf is not None:
                            q = self.tf.OfPoint(q)
                        pts.append((q.X * FT, q.Y * FT))
            except Exception:
                pts = []
            self._poly = pts
        return self._poly or None


def _lift_family(name):
    import av_keyplan as kp
    n = kp._norm_name(name)
    return u"THANGMAY" in n or u"LIFT" in n or u"ELEVATOR" in n


def _covers_z(zr, z_ft):
    """av_keyplan._covers on a stored (min z, max z) pair."""
    return zr is not None and zr[0] - 0.5 <= z_ft + 3.0 and zr[1] >= z_ft + 1.0


def model_cache(doc, cache=None):
    """0.10 (user 2026-11-07 "optimize time"): what the callouts read from this model and its loaded
    links, read ONCE and reused for every level (was: 9 models read 4 times per level, 8.8 s a level
    on P5). Each part is read on first use. Kept in cache["_model"] (the window's cache) when given."""
    if cache is not None and "_model" in cache:
        return cache["_model"]
    import av_keyplan as kp
    srcs = []
    for s in kp.sources(doc):
        d, tf = s.get("doc"), s.get("tf")
        if d is None or not s.get("loaded", True):
            continue
        srcs.append({"doc": d, "tf": tf, "short": s.get("short"), "levels": None, "rooms": None,
                     "doors": None, "lifts": None, "stairs": None})
    m = {"srcs": srcs}
    if cache is not None:
        cache["_model"] = m
    return m


def _all_walls(m):
    """[(ax, ay, bx, by, thickness mm, linked, z low ft, z high ft)] of every straight wall of this model
    and of every loaded link, in this model's coordinates, read once (many levels)."""
    if m.get("walls") is not None:
        return m["walls"]
    out = []
    for s in m["srcs"]:
        tf = s["tf"]
        for w in DB.FilteredElementCollector(s["doc"]).OfClass(DB.Wall):
            lc = w.Location
            if not isinstance(lc, DB.LocationCurve):
                continue
            c = lc.Curve
            if not isinstance(c, DB.Line):
                continue
            bb = w.get_BoundingBox(None)
            if bb is None:
                continue
            a, b = c.GetEndPoint(0), c.GetEndPoint(1)
            lo, hi = bb.Min.Z, bb.Max.Z
            if tf is not None:
                a, b = tf.OfPoint(a), tf.OfPoint(b)
                lo, hi = tf.OfPoint(bb.Min).Z, tf.OfPoint(bb.Max).Z
            out.append((a.X * FT, a.Y * FT, b.X * FT, b.Y * FT, w.Width * FT, tf is not None, lo, hi))
    m["walls"] = out
    return out


def read_walls(doc, level, box_ft=None, cache=None):
    """Wall location lines (mm) standing at `level` (from its elevation up 2.4 m): this model and
    every loaded link (transformed). box_ft = [x0, y0, x1, y1] feet to keep only walls nearby.
    0.10: Revit itself keeps only the walls whose box meets that height band and area (a
    BoundingBoxIntersectsFilter in each model's own coordinates): reading every wall of 9 models in
    Python took 4 s a level on P5. The checks below are the same as before, so the result is too."""
    z0 = level.ProjectElevation           # internal height, like the link transforms (P4 links)
    out = []
    m = model_cache(doc, cache)
    if cache is not None and cache.get("_many"):
        # many levels: every wall read once (4 s on P5) beats the filter per level (0.9 s x 26 levels)
        bm = [v * FT for v in box_ft] if box_ft is not None else None
        for w in _all_walls(m):
            if w[7] < z0 + 0.5 or w[6] > z0 + 8.0:
                continue
            if bm is not None and (max(w[0], w[2]) < bm[0] or min(w[0], w[2]) > bm[2] or
                                   max(w[1], w[3]) < bm[1] or min(w[1], w[3]) > bm[3]):
                continue
            out.append(w[:6])
        return out
    for s in m["srcs"]:
        tf = s["tf"]
        col = DB.FilteredElementCollector(s["doc"]).OfClass(DB.Wall)
        try:
            x0, y0, x1, y1 = box_ft if box_ft is not None else (-1e5, -1e5, 1e5, 1e5)
            cs = [DB.XYZ(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0 + 0.5, z0 + 8.0)]
            if tf is not None:
                if s.get("inv") is None:
                    s["inv"] = tf.Inverse
                cs = [s["inv"].OfPoint(q) for q in cs]
            pad = 1.0                            # 0.3 m slack: the filter only narrows, the checks decide
            ol = DB.Outline(DB.XYZ(min(q.X for q in cs) - pad, min(q.Y for q in cs) - pad, min(q.Z for q in cs) - pad),
                            DB.XYZ(max(q.X for q in cs) + pad, max(q.Y for q in cs) + pad, max(q.Z for q in cs) + pad))
            col = col.WherePasses(DB.BoundingBoxIntersectsFilter(ol))
        except Exception:
            col = DB.FilteredElementCollector(s["doc"]).OfClass(DB.Wall)
        for w in col:
            lc = w.Location
            if not isinstance(lc, DB.LocationCurve):
                continue
            c = lc.Curve
            if not isinstance(c, DB.Line):
                continue
            bb = w.get_BoundingBox(None)
            if bb is None:
                continue
            lo, hi = bb.Min.Z, bb.Max.Z
            if tf is not None:
                lo, hi = tf.OfPoint(bb.Min).Z, tf.OfPoint(bb.Max).Z
            if hi < z0 + 0.5 or lo > z0 + 8.0:
                continue
            a, b = c.GetEndPoint(0), c.GetEndPoint(1)
            if tf is not None:
                a, b = tf.OfPoint(a), tf.OfPoint(b)
            if box_ft is not None:
                if max(a.X, b.X) < box_ft[0] or min(a.X, b.X) > box_ft[2] or \
                        max(a.Y, b.Y) < box_ft[1] or min(a.Y, b.Y) > box_ft[3]:
                    continue
            out.append((a.X * FT, a.Y * FT, b.X * FT, b.Y * FT, w.Width * FT, tf is not None))
    return out


def source_levels(doc, level, cache=None):
    """[(source, level in that document)] for this model and every loaded link whose level stands at
    the same height (within 0.3 m) as `level`. P4 (2026-10-31): stairs, lifts and rooms are all in the
    linked apartment models, none in the open one. source = {"doc", "tf", "short", ...}."""
    z = level.ProjectElevation
    out = []
    for s in model_cache(doc, cache)["srcs"]:
        tf = s["tf"]
        if tf is None:
            out.append((s, level))
            continue
        if s["levels"] is None:
            s["levels"] = [(tf.OfPoint(DB.XYZ(0, 0, lv.ProjectElevation)).Z, lv)
                           for lv in DB.FilteredElementCollector(s["doc"]).OfClass(DB.Level)]
        best = None
        for ze, lv in s["levels"]:
            if abs(ze - z) < 1.0 and (best is None or abs(ze - z) < best[0]):
                best = (abs(ze - z), lv)
        if best is not None:
            out.append((s, best[1]))
    return out


def _by_level(s, key, bic):
    """{level id: [elements]} of one category in one source, collected once (level ids only: cheap);
    the elements of a level are read when that level is asked for."""
    k = key + "_raw"
    if s.get(k) is None:
        out = {}
        for e in DB.FilteredElementCollector(s["doc"]).OfCategory(bic).WhereElementIsNotElementType():
            try:
                out.setdefault(iv(e.LevelId), []).append(e)
            except Exception:
                pass
        s[k] = out
    return s[k]


def _src_rooms(s, lid):
    """[(name, RoomBox)] of the rooms of one source on its level `lid`, read once per level."""
    if s["rooms"] is None:
        s["rooms"] = {}
    if lid not in s["rooms"]:
        tf, out = s["tf"], []
        for rm in _by_level(s, "rooms", DB.BuiltInCategory.OST_Rooms).get(lid, []):
            try:
                if rm.Area <= 0:
                    continue
                bb = rm.get_BoundingBox(None)
                if bb is None:
                    continue
                pts = [DB.XYZ(x, y, 0) for x in (bb.Min.X, bb.Max.X) for y in (bb.Min.Y, bb.Max.Y)]
                if tf is not None:
                    pts = [tf.OfPoint(q) for q in pts]
                p = rm.get_Parameter(DB.BuiltInParameter.ROOM_NAME)
                box = [min(q.X for q in pts) * FT, min(q.Y for q in pts) * FT,
                       max(q.X for q in pts) * FT, max(q.Y for q in pts) * FT]
                out.append((p.AsString() if p is not None else u"", RoomBox(box, rm, tf)))
            except Exception:
                pass
        s["rooms"][lid] = out
    return s["rooms"][lid]


def read_rooms(doc, level, cache=None):
    """[(name, box mm)] of the rooms on `level`, in this model and in loaded links (moved into place).
    0.10: each box is a RoomBox (its outline via .poly())."""
    out = []
    for s, lv in source_levels(doc, level, cache):
        out.extend(_src_rooms(s, iv(lv.Id)))
    return out


def _src_lifts(s):
    """[(level id, (z min, z max) ft in the source, box mm, (x, y, facing x, facing y) mm)] of the lift
    family instances of one source (family name has THANGMAY / LIFT / ELEVATOR), read once: the
    families are looked up by TYPE first and only their instances fetched (reading every family
    instance of every link took 11.8 s on P4 TẦNG 3)."""
    if s["lifts"] is None:
        import av_keyplan as kp
        d, tf, out = s["doc"], s["tf"], []
        for sym in DB.FilteredElementCollector(d).OfClass(DB.FamilySymbol):
            try:
                if not _lift_family(sym.FamilyName):
                    continue
                for f in DB.FilteredElementCollector(d).WherePasses(DB.FamilyInstanceFilter(d, sym.Id)):
                    try:
                        bb = f.get_BoundingBox(None)
                        if bb is None:
                            continue
                        pts = []
                        for x in (bb.Min.X, bb.Max.X):
                            for y in (bb.Min.Y, bb.Max.Y):
                                q = DB.XYZ(x, y, 0)
                                if tf is not None:
                                    q = tf.OfPoint(q)
                                pts.append(kp._xy_mm(q))
                        front = None
                        try:
                            p, fo = f.Location.Point, f.FacingOrientation
                            if tf is not None:
                                p, fo = tf.OfPoint(p), tf.OfVector(fo)
                            front = (p.X * FT, p.Y * FT, fo.X, fo.Y)
                        except Exception:
                            pass
                        out.append((iv(f.LevelId), (bb.Min.Z, bb.Max.Z), kp.bbox(pts), front))
                    except Exception:
                        pass
            except Exception:
                pass
        s["lifts"] = out
    return s["lifts"]


def _src_stairs(s):
    """[(stair, base level id, (z min, z max) ft in the source)] of the stairs of one source, listed once;
    their outlines are read on demand (_stair_hull)."""
    if s["stairs"] is None:
        out = []
        for st in DB.FilteredElementCollector(s["doc"]).OfCategory(DB.BuiltInCategory.OST_Stairs).WhereElementIsNotElementType():
            try:
                if not isinstance(st, DB.Architecture.Stairs):
                    continue
                bb = st.get_BoundingBox(None)
                if bb is None:
                    continue
                try:
                    if st.Height * FT < STEPS_MAX_MM:
                        continue                # 0.12: steps, not a stair (G19 Tầng 1 entrance steps, 0.45 m)
                except Exception:
                    pass
                base = st.get_Parameter(DB.BuiltInParameter.STAIRS_BASE_LEVEL_PARAM)
                out.append((st, iv(base.AsElementId()) if base is not None else None, (bb.Min.Z, bb.Max.Z)))
            except Exception:
                pass
        s["stairs"] = out
        s["hulls"] = {}
    return s["stairs"]


def _stair_hull(s, st):
    """The convex hull (mm) of a stair's runs + landings (as av_keyplan.cores), read once."""
    k = iv(st.Id)
    if k not in s["hulls"]:
        import av_keyplan as kp
        d, tf, pts = s["doc"], s["tf"], []
        try:
            for i in list(st.GetStairsRuns()) + list(st.GetStairsLandings()):
                try:
                    for c in d.GetElement(i).GetFootprintBoundary():
                        pts.extend(kp._curve_pts(c, tf))
                except Exception:
                    pass
            if len(pts) < 3:
                bb = st.get_BoundingBox(None)
                for x in (bb.Min.X, bb.Max.X):
                    for y in (bb.Min.Y, bb.Max.Y):
                        q = DB.XYZ(x, y, 0)
                        if tf is not None:
                            q = tf.OfPoint(q)
                        pts.append(kp._xy_mm(q))
            h = kp.convex_hull(pts)
        except Exception:
            h = []
        s["hulls"][k] = h if len(h) >= 3 else None
    return s["hulls"][k]


def _cores_fast(src, level):
    """(lifts, stairs) as av_keyplan.cores() finds them (same name rule, level / height checks and
    shapes) on `level` of one source, from the source's lists read once (_src_lifts / _src_stairs)."""
    z, lid = level.ProjectElevation, iv(level.Id)
    lifts, stairs = [], []
    for flv, zr, b, _f in _src_lifts(src):
        if flv != lid and not _covers_z(zr, z):
            continue
        x0, y0, x1, y1 = b
        if (x1 - x0) < 500 or (y1 - y0) < 500:
            continue
        lifts.append([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    for st, base, zr in _src_stairs(src):
        if base != lid and not _covers_z(zr, z):
            continue
        h = _stair_hull(src, st)
        if h is not None:
            stairs.append(h)
    return lifts, stairs


def lift_fronts(doc, level, cache=None):
    """0.5: [(x, y, facing x, facing y)] (mm) of the lift family instances on `level` (same name rule
    as _cores_fast), in this model and loaded links, moved into place. P5: the lift's insertion point
    sits on its door side and FacingOrientation points out through the door."""
    out = []
    for s, lv in source_levels(doc, level, cache):
        z, lid = lv.ProjectElevation, iv(lv.Id)
        for flv, zr, _b, front in _src_lifts(s):
            if front is not None and (flv == lid or _covers_z(zr, z)):
                out.append(front)
    return out


def stairs_and_lifts(doc, level, cache=None):
    """Boxes (mm) of the stairs and lifts on `level`, found as the Keyplan tool does, in this model and
    in every loaded link (same box twice = one)."""
    import av_keyplan
    stairs, lifts, seen = [], [], set()
    for s, lv in source_levels(doc, level, cache):
        li, st = _cores_fast(s, lv)
        for group, dest in ((st, stairs), (li, lifts)):
            for p in group:
                b = [round(v) for v in av_keyplan.bbox(p)]
                key = tuple(b)
                if key not in seen:
                    seen.add(key)
                    dest.append(list(b))
    return stairs, lifts


def _src_shafts(s):
    """0.15: [((z low, z high) ft, [loop boxes mm])] of the Shaft Openings of one source, in this model's
    coordinates, read once. One Shaft Opening may hold many loops (G19: 13 shafts in one opening)."""
    if s.get("shafts") is None:
        tf, out = s["tf"], []
        for e in DB.FilteredElementCollector(s["doc"]).OfCategory(DB.BuiltInCategory.OST_ShaftOpening).WhereElementIsNotElementType():
            try:
                bb = e.get_BoundingBox(None)
                if bb is None:
                    continue
                p0, p1 = bb.Min, bb.Max
                if tf is not None:
                    p0, p1 = tf.OfPoint(p0), tf.OfPoint(p1)
                segs = []
                for c in e.BoundaryCurves:
                    a, b = c.GetEndPoint(0), c.GetEndPoint(1)
                    if tf is not None:
                        a, b = tf.OfPoint(a), tf.OfPoint(b)
                    segs.append([(a.X * FT, a.Y * FT), (b.X * FT, b.Y * FT)])
                boxes = []
                while segs:                     # chain the curves into loops
                    lp = [segs.pop(0)]
                    moved = True
                    while moved:
                        moved = False
                        for i, sg in enumerate(segs):
                            end = lp[-1][1]
                            if abs(sg[0][0] - end[0]) < 5.0 and abs(sg[0][1] - end[1]) < 5.0:
                                lp.append(segs.pop(i))
                                moved = True
                                break
                            if abs(sg[1][0] - end[0]) < 5.0 and abs(sg[1][1] - end[1]) < 5.0:
                                lp.append([sg[1], sg[0]])
                                segs.pop(i)
                                moved = True
                                break
                    pts = [q for sg in lp for q in sg]
                    boxes.append(union([[q[0], q[1], q[0], q[1]] for q in pts]))
                out.append(((min(p0.Z, p1.Z), max(p0.Z, p1.Z)), boxes))
            except Exception:
                pass
        s["shafts"] = out
    return s["shafts"]


def read_shafts(doc, level, cache=None):
    """0.15: boxes (mm) of the shaft loops standing at `level` (this model + loaded links)."""
    z0 = level.ProjectElevation
    out = []
    for s in model_cache(doc, cache)["srcs"]:
        for zr, boxes in _src_shafts(s):
            if zr[1] < z0 + 0.5 or zr[0] > z0 + 8.0:
                continue
            for b in boxes:
                if [1 for o in out if max([abs(o[k] - b[k]) for k in range(4)]) < 50.0]:
                    continue                    # the same shaft in the architecture and structure models
                out.append(b)
    return out


def _src_doors(s, lid):
    """[(x, y, facing x, facing y, width mm, None, plan box mm)] of the doors of one source on its level
    `lid`, read once per level."""
    if s["doors"] is None:
        s["doors"] = {}
    if lid not in s["doors"]:
        tf, out = s["tf"], []
        for e in _by_level(s, "doors", DB.BuiltInCategory.OST_Doors).get(lid, []):
            try:
                if e.Location is None:
                    continue
                p, fo = e.Location.Point, e.FacingOrientation
                if tf is not None:
                    p, fo = tf.OfPoint(p), tf.OfVector(fo)
                wp = e.Symbol.get_Parameter(DB.BuiltInParameter.DOOR_WIDTH) or \
                    e.get_Parameter(DB.BuiltInParameter.DOOR_WIDTH)
                # 0.6: [6] = the door's plan box in mm (frame + leaf swung open: shows which side it
                # opens to; P5 KT doors reach 0.7 m outside the core wall)
                bb = e.get_BoundingBox(None)
                dbox = None
                if bb is not None:
                    cs = [DB.XYZ(x, y, 0) for x in (bb.Min.X, bb.Max.X) for y in (bb.Min.Y, bb.Max.Y)]
                    if tf is not None:
                        cs = [tf.OfPoint(q) for q in cs]
                    dbox = [min(q.X for q in cs) * FT, min(q.Y for q in cs) * FT,
                            max(q.X for q in cs) * FT, max(q.Y for q in cs) * FT]
                out.append((p.X * FT, p.Y * FT, fo.X, fo.Y, wp.AsDouble() * FT if wp is not None else 0.0, None, dbox))
            except Exception:
                pass
        s["doors"][lid] = out
    return s["doors"][lid]


def read_doors(doc, level, box_ft=None, cache=None):
    """[(x, y, facing x, facing y, width mm, None, plan box mm)] of the doors on `level`, in this model
    and loaded links (moved into place). box_ft = [x0, y0, x1, y1] feet to keep only doors nearby."""
    out = []
    bm = [v * FT for v in box_ft] if box_ft is not None else None
    for s, lv in source_levels(doc, level, cache):
        for d in _src_doors(s, iv(lv.Id)):
            if bm is None or (bm[0] <= d[0] <= bm[2] and bm[1] <= d[1] <= bm[3]):
                out.append(d)
    return out


def resolve_parent(doc, uidoc, cfg, lang):
    v = doc.GetElement(eid(cfg["parent_id"])) if cfg.get("parent_id") else \
        (uidoc.ActiveView if uidoc is not None else None)
    if v is None:
        fail(T(lang, "no_parent"))
    if getattr(v, "ViewType", None) != DB.ViewType.FloorPlan:
        fail(T(lang, "not_plan", v.Name))
    if v.GenLevel is None:
        fail(T(lang, "no_level", v.Name))
    return v


def is_basement(level):
    """Basement rules (rooms in the core join it) below ±0.00 (P5: HẦM 1-3 at -4.6 .. -11.2 m)."""
    return level.Elevation < -1.0


def find_items(doc, parent, margin=MARGIN_MM, lang="en", patterns=None, cache=None, rooms=None):
    """READ-ONLY. Cores and stairs (outside cores) on the parent plan's level, with their boxes and
    auto-names: (items, notes). items: {"kind", "box", "n", "name", "with_dem", "missing"}.
    0.10: cache = the window's dict, so a second look (other margin, other kinds) reads nothing again."""
    level = parent.GenLevel
    data = read_level(doc, level, {} if cache is None else cache)
    stairs, lifts = data["stairs"], data["lifts"]
    notes = []
    items, in_core = [], 0
    if stairs or lifts:
        items, in_core = plan_items(stairs, lifts, data["rooms"], data["walls"], float(margin), is_basement(level),
                                    data["doors"], data["fronts"])
    if rooms is not None:                       # 0.14: technical rooms ({"skip": keys, "in_core": bool})
        ri, info = room_items(data["rooms"], data["twalls"], data["tdoors"], float(margin),
                              [it for it in items if it["kind"] == "core"], rooms.get("skip"), rooms.get("in_core"),
                              shafts=data.get("shafts"))
        items += ri
        notes += [T(lang, "room_bad", n, a) for n, a in info["bad"]]
        if info["inside"]:
            notes.append(T(lang, "room_inside", info["inside"]))
    if not items:
        return [], notes
    number_items(items)
    number_same_rooms(items)
    pats = dict((k, DEFAULTS[k]) for k in ("pattern_core", "pattern_stair", "pattern_room"))
    pats.update(patterns or {})
    rng = range_of(parent.Name, level.Name)
    for it in items:
        it["name"] = auto_name(pats["pattern_" + it["kind"]], it["n"], rng, level.Name, it.get("room"))
        if it["missing"]:                      # one line per item, the sides listed together
            notes.append(T(lang, "no_wall_line", it["name"],
                           u", ".join(SIDES.get(lang, SIDES["en"])[s] for s in it["missing"])))
    if in_core:
        notes.append(T(lang, "in_core", in_core))
    return items, notes


# ---------------------------------------------------------------------------
# Many levels (0.7, user 2026-11-07): one callout per GROUP of levels (READ-ONLY here)
#   stairs: the height rule (same storey height below AND above, levels next to each other);
#   lift cores: a new group where the layout changes (walls, doors / windows, lifts / stairs, room
#   outlines and the callout box, each within LAYOUT_TOL_MM; furniture, names, heights ignored).
# ---------------------------------------------------------------------------
LAYOUT_TOL_MM = 50.0    # two levels' core layouts match when every item is within this
TRACK_SHARE = 0.5       # the same core / stair on two levels: boxes overlap by this share of the smaller
DUP_SHARE = 0.8         # two stairs on one level overlapping this much are one (P5 TẦNG 18-19 links)


def _overlap(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    m = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return w * h / m if m > 0 else 0.0


def levels_low_high(doc):
    return sorted(DB.FilteredElementCollector(doc).OfClass(DB.Level), key=lambda l: l.ProjectElevation)


def height_groups(levels):
    """Levels (low to high) cut into runs with the same storey height below AND above (to the mm),
    as Dàn trang's height rule (av_dan_trang.height_groups). -> {level id: run index}."""
    lv = sorted(levels, key=lambda l: l.ProjectElevation)
    out, sig, g = {}, None, -1
    for i, l in enumerate(lv):
        below = int(round((l.ProjectElevation - lv[i - 1].ProjectElevation) * FT)) if i > 0 else None
        above = int(round((lv[i + 1].ProjectElevation - l.ProjectElevation) * FT)) if i < len(lv) - 1 else None
        if (below, above) != sig:
            g += 1
        sig = (below, above)
        out[iv(l.Id)] = g
    return out


def group_label(names):
    """['TẦNG 4', …, 'TẦNG 17'] -> 'TẦNG 4-17'; two -> 'TẦNG 20 + TẦNG 19'; one -> its name."""
    if not names:
        return u""
    a, b = names[0], names[-1]
    if len(names) == 1 or a == b:
        return a
    if len(names) == 2:
        return u"%s + %s" % (b, a)
    ma = re.match(u"^(.*?)(\\d+\\w*)\\s*$", a, re.UNICODE)
    mb = re.match(u"^(.*?)(\\d+\\w*)\\s*$", b, re.UNICODE)
    if ma and mb and ma.group(1) == mb.group(1):
        return u"%s%s-%s" % (ma.group(1), ma.group(2), mb.group(2))
    return u"%s-%s" % (a, b)


def plan_pattern(v):
    """0.8: the plan's name with its level's name replaced by '{level}' ('MẶT BẰNG HẦM 1_TKCS' ->
    'MẶT BẰNG {level}_TKCS'); None when the name doesn't hold the level's name."""
    n, lv = v.Name, (v.GenLevel.Name if v.GenLevel is not None else u"")
    if not lv:
        return None
    i = n.upper().find(lv.upper())
    if i < 0:
        return None
    return n[:i] + u"{level}" + n[i + len(lv):]


def _main_plans(doc):
    return [v for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan)
            if not v.IsTemplate and not v.IsCallout and v.ViewType == DB.ViewType.FloorPlan and v.GenLevel is not None]


def plan_sets(doc):
    """0.8 (user 2026-11-07 "add that option for control"): the sets of floor plans that exist level by
    level, found by name: [(pattern, number of levels)] most levels first ('{level}' = plans named
    like their level)."""
    seen = {}
    for v in _main_plans(doc):
        p = plan_pattern(v)
        if p is not None:
            seen.setdefault(p, set()).add(iv(v.GenLevel.Id))
    out = [(p, len(ids)) for p, ids in seen.items() if len(ids) >= 2]
    out.sort(key=lambda t: (-t[1], t[0]))
    return out


def level_plans(doc, like=None, pattern=None):
    """{level id: the level's main floor plan}: not a callout, not a template. 0.8: with `pattern`
    (plan_sets), the plan of that set first; then the plan named like the level, then the same view
    type as `like`, then the shortest name."""
    best = {}
    t_like = like.GetTypeId() if like is not None else None
    for v in _main_plans(doc):
        k = iv(v.GenLevel.Id)
        if pattern and plan_pattern(v) == pattern:
            key = (-1, 0, 0, v.Name)
            if k not in best or key < best[k][0]:
                best[k] = (key, v)
            continue
        # the plan named like its level first (P5: 'HẦM 3', not 'mbdvh3'), then like `like`'s type
        key = (0 if v.Name.strip().upper() == v.GenLevel.Name.strip().upper() else 1,
               0 if (t_like is not None and v.GetTypeId() == t_like) else 1, len(v.Name), v.Name)
        if k not in best or key < best[k][0]:
            best[k] = (key, v)
    return dict((k, kv[1]) for k, kv in best.items())


def _level_above_if_lowest_basement(doc, level):
    """0.17: the next level up when `level` is the lowest basement (a level named HẦM / TẦNG HẦM / B<n>), else None."""
    lv = [l for l in DB.FilteredElementCollector(doc).OfClass(DB.Level)]
    bas = [l for l in lv if re.match(u"(TANG )?HAM|B\d", _strip(l.Name))]
    if not bas or iv(min(bas, key=lambda l: l.ProjectElevation).Id) != iv(level.Id):
        return None
    above = [l for l in lv if l.ProjectElevation > level.ProjectElevation + 0.5]
    return min(above, key=lambda l: l.ProjectElevation) if above else None


def read_level(doc, level, cache=None):
    """Everything plan_items needs for one level, read once (cache: {level id: data})."""
    k = iv(level.Id)
    if cache is None:
        cache = {}
    if k in cache:
        return cache[k]
    stairs, lifts = stairs_and_lifts(doc, level, cache)
    rooms = read_rooms(doc, level, cache)
    # 0.14: walls / doors are also read round the technical rooms (levels with no stair or lift: plant rooms)
    tech = [list(r[:4]) for n, r in rooms if is_technical(n) and 0 < (r[2] - r[0]) * (r[3] - r[1]) <= TECH_MAX_M2 * 1e6]
    data = {"stairs": stairs, "lifts": lifts, "rooms": rooms, "walls": [], "doors": [], "fronts": [],
            "twalls": [], "tdoors": [], "shafts": []}
    pad = (REACH_CORE_MM + 2000.0) / FT
    dp = RAY_MM / FT
    if stairs or lifts:
        allb = union(stairs + lifts)
        box_ft = [allb[0] / FT - pad, allb[1] / FT - pad, allb[2] / FT + pad, allb[3] / FT + pad]
        data["walls"] = prep_walls(read_walls(doc, level, box_ft, cache))
        # 0.12: doors from further out (G19 Tầng 1: the door at the end of core 1's P.Đệm strip is 9 m past
        # the stair; reading doors is cheap)
        data["doors"] = read_doors(doc, level, [box_ft[0] - dp, box_ft[1] - dp, box_ft[2] + dp, box_ft[3] + dp], cache)
        data["fronts"] = lift_fronts(doc, level, cache)    # 0.5: which way each lift opens (shared đệm test)
    if tech:
        # 0.15: technical rooms read their OWN walls / doors (in v0.14 the cores' area grew to take them in and
        # 11 P5 stairs on TẦNG 3 / 19 changed), + the shafts standing at the level
        tb = union(tech)
        tf_ = [tb[0] / FT - pad, tb[1] / FT - pad, tb[2] / FT + pad, tb[3] / FT + pad]
        data["twalls"] = prep_walls(read_walls(doc, level, tf_, cache))
        data["tdoors"] = read_doors(doc, level, tf_, cache)
        data["shafts"] = read_shafts(doc, level, cache)
        # 0.17 (user 2026-11-16, G19 HẦM 2: "on the lowest basement level, you'd need to contain the room next to
        # it too, similar to the shaft on higher level"): the shafts start one level up, so the lowest basement
        # also takes the shafts of the level above (the space under them)
        up = _level_above_if_lowest_basement(doc, level)
        if up is not None:
            for b in read_shafts(doc, up, cache):
                if not [1 for o in data["shafts"] if max([abs(o[k] - b[k]) for k in range(4)]) < 50.0]:
                    data["shafts"].append(b)
    if cache is not None:
        cache[k] = data
    return data


def layout_sig(box, data):
    """What a core looks like inside `box` (mm): walls, doors / windows, lifts + stairs, rooms."""
    import av_keyplan as kp
    sig = {"w": [], "d": [], "l": [], "r": []}
    for w in data.get("walls") or []:
        s = kp.clip_segment((w[0], w[1]), (w[2], w[3]), box)
        if s is None:
            continue
        a, b = sorted([tuple(s[0]), tuple(s[1])])
        if abs(a[0] - b[0]) + abs(a[1] - b[1]) < 100.0:
            continue
        sig["w"].append((a[0], a[1], b[0], b[1], w[4]))
    for d in data.get("doors") or []:
        if box[0] <= d[0] <= box[2] and box[1] <= d[1] <= box[3]:
            sig["d"].append((d[0], d[1], d[4]))
    for b in (data.get("lifts") or []) + (data.get("stairs") or []):
        c = [max(b[0], box[0]), max(b[1], box[1]), min(b[2], box[2]), min(b[3], box[3])]
        if c[2] > c[0] and c[3] > c[1]:
            sig["l"].append(tuple(c))
    for n, r in data.get("rooms") or []:
        c = [max(r[0], box[0]), max(r[1], box[1]), min(r[2], box[2]), min(r[3], box[3])]
        if c[2] > c[0] and c[3] > c[1] and (c[2] - c[0]) * (c[3] - c[1]) > 0.5e6:
            sig["r"].append(tuple(c))
    return sig


def _sig_match(xs, ys, n):
    if len(xs) != len(ys):
        return False
    used = set()
    for x in xs:
        hit = None
        for j, y in enumerate(ys):
            if j in used:
                continue
            if all([abs(x[k] - y[k]) <= LAYOUT_TOL_MM for k in range(n)]) and (len(x) < 5 or abs(x[4] - y[4]) <= 10.0):
                hit = j
                break
        if hit is None:
            return False
        used.add(hit)
    return True


def layout_diff(a, b):
    """[] when the two layouts match, else what differs (e.g. ['walls 34/32', 'doors 7/6'])."""
    out = []
    for k, n, word in (("b", 4, "box"), ("w", 4, "walls"), ("d", 3, "doors"), ("l", 4, "lifts/stairs"), ("r", 4, "rooms")):
        if not _sig_match(a.get(k) or [], b.get(k) or [], n):
            out.append(u"%s %d/%d" % (word, len(a.get(k) or []), len(b.get(k) or [])))
    return out


def find_items_levels(doc, levels, plans, margin=MARGIN_MM, lang="en", patterns=None, kinds=None,
                      cache=None, progress=None, rooms=None):
    """READ-ONLY. Cores and stairs over many levels, one item per group of levels (see above).
    levels: Level elements; plans: {level id: floor plan} (level_plans). Items as find_items plus
    "parent_id" (the plan of the group's lowest level), "levels" (names), "range" (group label),
    "level_name" (lowest level), "why" (what changed from the group below; cores). -> (items, notes)."""
    kinds = kinds or ["core", "stair"]
    if cache is None:
        cache = {}                              # 0.10: the models are read once for all the levels
    if len(levels) > 2:
        cache["_many"] = True                   # walls: read every wall once (read_walls)
    lv = [l for l in sorted(levels, key=lambda l: l.ProjectElevation) if iv(l.Id) in plans]
    hg = height_groups(levels_low_high(doc))
    tracks = {"core": [], "stair": [], "room": []}
    notes = []
    want_rooms = rooms is not None and "room" in kinds
    rkey = (tuple(sorted((rooms or {}).get("skip") or [])), bool((rooms or {}).get("in_core")))
    for i, l in enumerate(lv):
        if progress is not None:
            try:
                progress(i, len(lv), l.Name)
            except Exception:
                pass
        data = read_level(doc, l, cache)
        items = []
        if data["stairs"] or data["lifts"]:
            ck = ("items", iv(l.Id), float(margin))     # 0.10: worked out once per level and margin
            if ck not in cache:
                cache[ck] = plan_items(data["stairs"], data["lifts"], data["rooms"], data["walls"], float(margin),
                                       is_basement(l), data["doors"], data["fronts"])[0]
            items = [dict(it) for it in cache[ck]]
        if want_rooms:                              # 0.14: technical rooms
            rk = ("rooms", iv(l.Id), float(margin), rkey)
            if rk not in cache:
                ri, info = room_items(data["rooms"], data["twalls"], data["tdoors"], float(margin),
                                      [it for it in items if it["kind"] == "core"], rooms.get("skip"), rooms.get("in_core"),
                                      shafts=data.get("shafts"))
                cache[rk] = (ri, info)
            ri, info = cache[rk]
            items += [dict(it) for it in ri]
            notes += [u"%s: %s" % (l.Name, T(lang, "room_bad", n, a)) for n, a in info["bad"]]
            if info["inside"]:
                notes.append(u"%s: %s" % (l.Name, T(lang, "room_inside", info["inside"])))
        if not items:
            continue
        kept = []
        for it in items:                       # one stair element per place (overlapping links: P5 TẦNG 18-19)
            if it["kind"] == "stair" and any([k["kind"] == "stair" and _overlap(k["box"], it["box"]) >= DUP_SHARE
                                              for k in kept]):
                continue
            kept.append(it)
        for it in kept:
            tr = None
            for t in tracks[it["kind"]]:
                if _overlap(t["box"], it["box"]) >= TRACK_SHARE and (not t["levels"] or t["levels"][-1][0] is not l):
                    tr = t
                    break
            if tr is None:
                tr = {"box": it["box"], "levels": []}
                tracks[it["kind"]].append(tr)
            fr = [tr["box"][0] - 1000.0, tr["box"][1] - 1000.0, tr["box"][2] + 1000.0, tr["box"][3] + 1000.0]
            sig = layout_sig(fr, data) if it["kind"] in ("core", "room") else None
            if sig is not None:
                sig["b"] = [tuple(it["box"])]
            tr["levels"].append((l, it, sig, i))
    pats = dict((k, DEFAULTS[k]) for k in ("pattern_core", "pattern_stair", "pattern_room"))
    pats.update(patterns or {})
    out = []
    for kind in ("core", "stair", "room"):
        if kind not in kinds:
            continue
        reps = []
        for t in tracks[kind]:
            groups = []
            prev = None
            for l, it, sig, i in t["levels"]:
                why = None
                if prev is not None:
                    nxt = i - prev[3] == 1
                    if kind in ("core", "room"):
                        why = layout_diff(prev[2], sig) if nxt else [u"level gap"]
                    else:
                        why = [] if (nxt and hg.get(iv(l.Id)) == hg.get(iv(prev[0].Id))) else [u"height"]
                if prev is None or why:
                    groups.append({"levels": [l], "it": it, "why": why or []})
                else:
                    groups[-1]["levels"].append(l)
                prev = (l, it, sig, i)
            t["groups"] = groups
            reps.append({"kind": kind, "box": t["box"], "track": t})
        # stairs / cores running through 3+ levels are numbered first (P5: the two main stairs were
        # ST03 / ST13 among one-level steps on TẦNG 3, 19, TUM), then the rest, each in reading order
        main = [r for r in reps if len(r["track"]["levels"]) >= 3]
        rest = [r for r in reps if len(r["track"]["levels"]) < 3]
        number_items(main)
        number_items(rest)
        top = max([r["n"] for r in main] or [0])
        for r in rest:
            r["n"] += top
        for r in reps:
            for g in r["track"]["groups"]:
                it = dict(g["it"])
                names = [l.Name for l in g["levels"]]
                rng = group_label(names)
                it.update({"n": r["n"], "parent_id": iv(plans[iv(g["levels"][0].Id)].Id), "levels": names,
                           "level_id": iv(g["levels"][0].Id),
                           "range": rng, "level_name": names[0], "why": g["why"]})
                it["name"] = auto_name(pats["pattern_" + kind], r["n"], rng, names[0], it.get("room"))
                out.append(it)
    by_rng = {}                                 # 0.14: same-name rooms in one group of levels: 01, 02 …
    for it in out:
        if it["kind"] == "room":
            by_rng.setdefault(it.get("range"), []).append(it)
    for grp in by_rng.values():
        number_same_rooms(grp)
        for it in grp:
            it["name"] = auto_name(pats["pattern_room"], it["n"], it.get("range"), it.get("level_name"), it.get("room"))
    return out, notes


# ---------------------------------------------------------------------------
# Making the callouts (MODIFIES THE MODEL)
# ---------------------------------------------------------------------------
def view_types(doc):
    out = [t for t in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType)
           if t.ViewFamily in (DB.ViewFamily.FloorPlan, DB.ViewFamily.Detail)]
    out.sort(key=lambda t: (0 if t.ViewFamily == DB.ViewFamily.FloorPlan else 1, type_name(t)))
    return out


def set_plan_name(pattern, level_name):
    return clean_name(pattern.replace(u"{level}", level_name or u""))


def clean_name(name):
    out = u"".join(u"-" if ch in u"\\:{}[]|;<>?`~" else ch for ch in (name or u""))
    return u" ".join(out.split()) or u"-"


def make_set_plans(doc, level_ids, new_set, taken, lang="en"):
    """0.9 (user 2026-11-07 "option to create a brand new set"): one floor plan per level of a NEW set:
    name = pattern with {level} (e.g. 'MB CALLOUT {level}'), view type and template as chosen. A floor
    plan of that exact name already on that level is reused (a second run adds nothing). Runs inside
    the caller's TransactionGroup. -> ({level id: plan}, [names made], [notes])."""
    vft = None
    for t in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType):
        if t.ViewFamily == DB.ViewFamily.FloorPlan and type_name(t) == (new_set.get("view_type") or u""):
            vft = t
    if vft is None:                              # the first floor plan type
        for t in view_types(doc):
            if t.ViewFamily == DB.ViewFamily.FloorPlan:
                vft = t
                break
    tpl = None
    if new_set.get("template"):
        for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
            if v.IsTemplate and v.Name == new_set["template"]:
                tpl = v
    existing = {}
    for v in _main_plans(doc):
        existing[(iv(v.GenLevel.Id), v.Name)] = v
    out, made, notes = {}, [], []
    for lid in level_ids:
        lv = doc.GetElement(eid(lid))
        if lv is None:
            continue
        want = set_plan_name(new_set["pattern"], lv.Name)
        if (lid, want) in existing:
            out[lid] = existing[(lid, want)]
            continue
        name, k = want, 2
        while name in taken:
            name = u"%s (%d)" % (want, k)
            k += 1
        t = DB.Transaction(doc, u"Plan %s" % name)
        t.Start()
        try:
            v = DB.ViewPlan.Create(doc, vft.Id, lv.Id)
            v.Name = name
            if tpl is not None:
                try:
                    v.ViewTemplateId = tpl.Id
                except Exception:
                    notes.append(T(lang, "tpl_missing", new_set["template"]))
            t.Commit()
            taken.add(name)
            out[lid] = v
            made.append(name)
        except Exception as e:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
            notes.append(T(lang, "failed", want, u"%s" % e))
    return out, made, notes


def run(doc, uidoc, inputs=None):
    """Make the callouts. inputs: see DEFAULTS. Returns {"made": [...], "failed": [...], "notes": [...]}.
    0.9: "new_set": {"pattern", "view_type", "template"} -> each item goes on its level's plan of that
    new set (made when missing, see make_set_plans; items need "level_id")."""
    cfg = dict(DEFAULTS)
    cfg.update(inputs or {})
    lang = cfg.get("lang") or "en"
    items = cfg.get("items")
    if items and all([it.get("parent_id") for it in items]) and not cfg.get("parent_id"):
        cfg["parent_id"] = items[0]["parent_id"]     # 0.7: many levels, each item on its own plan
    parent = resolve_parent(doc, uidoc, cfg, lang)
    notes = []
    if items is None:
        items, notes = find_items(doc, parent, float(cfg.get("margin_mm") or 0), lang,
                                  {"pattern_core": cfg["pattern_core"], "pattern_stair": cfg["pattern_stair"]})
    items = [it for it in items if it.get("kind") in (cfg.get("kinds") or ["core", "stair"])]
    if not items:
        fail(T(lang, "nothing"))
    vtype = None
    if cfg.get("view_type"):
        for t in view_types(doc):
            if type_name(t) == cfg["view_type"]:
                vtype = t
        if vtype is None:
            notes.append(T(lang, "type_fallback", cfg["view_type"], type_name(doc.GetElement(parent.GetTypeId()))))
    vt_id = vtype.Id if vtype is not None else parent.GetTypeId()
    tpl = None
    if cfg.get("template"):
        for v in DB.FilteredElementCollector(doc).OfClass(DB.ViewPlan):
            if v.IsTemplate and v.Name == cfg["template"]:
                tpl = v
        if tpl is None:
            notes.append(T(lang, "tpl_missing", cfg["template"]))
    scale = int(cfg.get("scale") or 0)
    z = parent.GenLevel.Elevation
    taken = set(v.Name for v in DB.FilteredElementCollector(doc).OfClass(DB.View))
    rep = {"parent": parent.Name, "made": [], "failed": [], "notes": notes, "version": VERSION}
    tg = DB.TransactionGroup(doc, u"AV Callout lõi thang")
    tg.Start()
    try:
        plan_cache = {}
        ns = cfg.get("new_set")
        if ns and ns.get("pattern"):
            lids = []
            for it in items:
                if it.get("level_id") and it["level_id"] not in lids:
                    lids.append(it["level_id"])
            set_plans, plans_made, set_notes = make_set_plans(doc, lids, ns, taken, lang)
            rep["plans_made"] = plans_made
            notes.extend(set_notes)
            for it in items:
                v = set_plans.get(it.get("level_id"))
                if v is not None:
                    it["parent_id"] = iv(v.Id)
                    plan_cache[iv(v.Id)] = v
        for it in items:
            # 0.7: an item may carry its own plan (many levels); else the run's plan
            par = parent
            if it.get("parent_id") and it["parent_id"] != iv(parent.Id):
                par = plan_cache.get(it["parent_id"])
                if par is None:
                    par = doc.GetElement(eid(it["parent_id"]))
                    plan_cache[it["parent_id"]] = par
                if par is None or getattr(par, "ViewType", None) != DB.ViewType.FloorPlan or par.GenLevel is None:
                    rep["failed"].append(T(lang, "failed", it.get("name") or u"?", u"plan %s" % it["parent_id"]))
                    continue
            z = par.GenLevel.Elevation
            vt_use = vt_id if vtype is not None else par.GetTypeId()
            want = (it.get("name") or u"").strip() or auto_name(cfg["pattern_" + it["kind"]], it.get("n", 1),
                                                                range_of(par.Name, par.GenLevel.Name),
                                                                par.GenLevel.Name)
            name, k = want, 2
            while name in taken:
                name = u"%s (%d)" % (want, k)
                k += 1
            if name != want:
                notes.append(T(lang, "renamed", want, name))
            b = it["box"]
            t = DB.Transaction(doc, u"Callout %s" % name)
            t.Start()
            try:
                v = DB.ViewSection.CreateCallout(doc, par.Id, vt_use, DB.XYZ(b[0] / FT, b[1] / FT, z),
                                                 DB.XYZ(b[2] / FT, b[3] / FT, z))
                v.Name = name
                if tpl is not None:
                    v.ViewTemplateId = tpl.Id
                if scale > 0:
                    try:
                        v.Scale = scale
                    except Exception:
                        pass
                shaped = False
                pts = it.get("outline")
                if pts and len(pts) >= 4:            # e.g. a stair + its lobby in an L (P4 ST02)
                    try:
                        loop = DB.CurveLoop()
                        for i in range(len(pts)):
                            p0, p1 = pts[i], pts[(i + 1) % len(pts)]
                            loop.Append(DB.Line.CreateBound(DB.XYZ(p0[0] / FT, p0[1] / FT, z),
                                                            DB.XYZ(p1[0] / FT, p1[1] / FT, z)))
                        mgr = v.GetCropRegionShapeManager()
                        if mgr.IsCropRegionShapeValid(loop):
                            mgr.SetCropShape(loop)
                            shaped = True
                    except Exception:
                        shaped = False
                t.Commit()
                taken.add(name)
                rep["made"].append({"view": name, "view_id": iv(v.Id), "kind": it["kind"], "plan": par.Name,
                                    "box_mm": [int(round(x)) for x in b], "scale": v.Scale, "shaped": shaped})
            except Exception as e:
                if t.HasStarted() and not t.HasEnded():
                    t.RollBack()
                rep["failed"].append(T(lang, "failed", want, u"%s" % e))
        if rep["made"]:
            tg.Assimilate()
        else:
            tg.RollBack()
    finally:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
    return rep
