# -*- coding: utf-8 -*-
"""
Sap xep trang (tidy sheet) - shared engine, no UI
=================================================
Moves what is ALREADY on a sheet (viewports, legends, schedules) into a tidy cell layout inside the
title block's drawing area. Nothing is created except the dashed cell lines (tagged, so a re-run
replaces only its own). Scales are never changed.

Layout rules (from the user's sheet A-07.10, stair PCCC LT-03; Claude's reading, Cần xác nhận lại):
  1. side column by the title block: location plan / keyplan on top, tall legends under it
  2. cells come from straight cuts (guillotine): e.g. a tall plan gets a full-height column,
     the rest is cut into bands
  3. every cut is one dashed <Hidden> line; a leftover empty cell gets a diagonal
  4. plans in level order (reading order) where it costs little; fitting comes first
  5. a view is centred in its cell, title under it; titles of one band line up
  6. nothing leaves the frame (strict, user 2026-11-05)
The full, current rule list (A hard limits ... E speed) is in revit-tools/18_sap-xep-trang/README.md.

Frame used by the packer: (0, 0) = top-left of the usable area (drawing area minus margin),
x to the right, y DOWN, millimetres on paper.

Python 2 / 3 (button = IronPython 2.7: no f-strings, no all(<generator>)).
The packer part (pack, pack_sheet) does not need Revit and is tested offline.
"""
VERSION = "0.1"

OPTS = {
    "margin_mm": 10.0,       # clear space inside the drawing area (as Dàn trang)
    "gap_mm": 15.0,          # space between cells; the dashed line runs in its middle
    "title_mm": 12.0,        # title band under a view when the API gives no label outline
    "empty_min_mm": 40.0,    # spare height under a view that becomes an empty cell (Cần xác nhận lại)
    "order_weight": 0.02,    # cost of one pair of items out of level order (share of the area)
    "empty_weight": 0.03,    # cost of one empty cell (0.01 let a 2 x 3 sheet take 4 empty cells)
    "group_weight": 0.05,    # cost of one level whose views are not all in one band (Dàn trang rule)
    "keep": 24,              # shapes kept per run of items (speed cap)
    "tol_mm": 0.5,
    "reorder": False,        # try views out of level order (only as the last resort, see plan_sheet)
}
# user 2026-11-05 "auto-tighten": (margin, gap) tried in turn until the sheet fits
SPACING_STEPS = [(10.0, 15.0), (5.0, 10.0), (0.0, 6.0)]
MAX_ORDER_ITEMS = 10        # above this many items only the level order is tried (12 items: 1.8 s CPython)


# ---------------------------------------------------------------------------
# Shapes: a node is (kind, a, b, w, h); kind "L" = item (a = item index), "R" = a | b side by side,
# "S" = a over b (stacked). w / h = the natural (tightest) size in mm.
# ---------------------------------------------------------------------------
def _leaf(i, w, h):
    return ("L", i, None, float(w), float(h))


def _row(a, b, gap):
    return ("R", a, b, a[3] + gap + b[3], max(a[4], b[4]))


def _stack(a, b, gap):
    return ("S", a, b, max(a[3], b[3]), a[4] + gap + b[4])


def _prune(cand, keep, W, H, wo):
    """Non-dominated (w, h, pen) shapes, the `keep` best by area + order cost. Candidates are first cut
    to the best 6 x keep by that cost (a full dominance check on 15 items took 15 s, sheet A.CD.00.05)."""
    area = W * H
    cand.sort(key=lambda c: (c[0][3] * c[0][4]) / area + wo * c[1])
    cand = cand[:6 * keep]
    cand.sort(key=lambda c: (c[0][3], c[0][4], c[1]))
    out = []
    for c in cand:
        n, p = c
        dom = False
        for o in out:
            if o[0][3] <= n[3] + 1e-6 and o[0][4] <= n[4] + 1e-6 and o[1] <= p:
                dom = True
                break
        if not dom:
            out.append(c)
    area = W * H
    out.sort(key=lambda c: (c[0][3] * c[0][4]) / area + wo * c[1])
    return out[:keep]


def _units(items, W, gap):
    """Packing units: the views of one level (same item "group", next to each other) form one row
    when the row fits the width (Dàn trang rule: a level's views kept in one row); else single items.
    Leaves keep the item's index in `items`."""
    units, i = [], 0
    while i < len(items):
        g = items[i].get("group")
        j = i + 1
        if g is not None:
            while j < len(items) and items[j].get("group") == g:
                j += 1
        node = _leaf(i, items[i]["w"], items[i]["h"])
        for k in range(i + 1, j):
            node = _row(node, _leaf(k, items[k]["w"], items[k]["h"]), gap)
        if j - i > 1 and node[3] > W + 0.5:
            for k in range(i, j):
                units.append(_leaf(k, items[k]["w"], items[k]["h"]))
        else:
            units.append(node)
        i = j
    return units


def _leaf_ids(node):
    if node is None:
        return []
    if node[0] == "L":
        return [node[1]]
    return _leaf_ids(node[1]) + _leaf_ids(node[2])


def _shapes(units, W, H, gap, opts):
    """memo[(i, j)] = shapes of units[i:j] in this order: [(node, order penalty)]."""
    n = len(units)
    tol = opts["tol_mm"]
    keep = int(opts["keep"])
    if n > 12:
        keep = max(6, keep // 3)            # big sheets: fewer shapes per run (speed)
    elif n > 8:
        keep = max(8, keep // 2)
    wo = float(opts["order_weight"])
    memo = {}
    for i in range(n):
        memo[(i, i + 1)] = [(units[i], 0)]
    for length in range(2, n + 1):
        for i in range(0, n - length + 1):
            j = i + length
            cand = []
            for k in range(i + 1, j):
                for a, pa in memo[(i, k)]:
                    for b, pb in memo[(k, j)]:
                        p = pa + pb
                        r = _row(a, b, gap)
                        if r[3] <= W + tol and r[4] <= H + tol:
                            cand.append((r, p))
                        s = _stack(a, b, gap)
                        if s[3] <= W + tol and s[4] <= H + tol:
                            cand.append((s, p))
            memo[(i, j)] = _prune(cand, keep, W, H, wo)
    return memo


def _inversions(order):
    """Pairs out of level order in an item order (list of original indices)."""
    c = 0
    for i in range(len(order)):
        for j in range(i + 1, len(order)):
            if order[i] > order[j]:
                c += 1
    return c


def _orders(units):
    """Unit orders to try: level order, then each small unit moved to every other place
    (A-07.10: the small pit plan fills the space under the big basement plan)."""
    n = len(units)
    base = list(range(n))
    out = [base]
    if n < 3 or n > MAX_ORDER_ITEMS:          # big sheets: level order only (speed)
        return out
    areas = sorted([u[3] * u[4] for u in units])
    med = areas[n // 2]
    for i in range(n):
        if units[i][3] * units[i][4] > 0.5 * med:
            continue
        for pos in range(n):
            if pos == i:
                continue
            o = [x for x in base if x != i]
            o.insert(pos, i)
            out.append(o)
    return out


def _flat(node, kind):
    if node[0] == kind:
        return _flat(node[1], kind) + _flat(node[2], kind)
    return [node]


def _count_leaves(node):
    if node[0] == "L":
        return 1
    return _count_leaves(node[1]) + _count_leaves(node[2])


def _expand(node, x0, y0, x1, y1, gap, out):
    """Give `node` the region [x0, x1] x [y0, y1]; spare space is shared in proportion to the natural
    sizes. Appends leaves (item index, cell, band id) and cut lines to `out`."""
    if node[0] == "L":
        out["leaves"].append([node[1], x0, y0, x1, y1, None, node[3], node[4]])
        return
    kind = node[0]
    kids = _flat(node, kind)
    if kind == "R":
        avail = (x1 - x0) - gap * (len(kids) - 1)
        tot = 0.0
        for k in kids:
            tot += k[3]
        x = x0
        band = len(out["bands"])
        out["bands"].append(None)
        for i, k in enumerate(kids):
            w = k[3] + (avail - tot) * (k[3] / tot if tot > 0 else 1.0 / len(kids))
            n0 = len(out["leaves"])
            _expand(k, x, y0, x + w, y1, gap, out)
            if k[0] == "L":
                out["leaves"][n0][5] = band
            x += w
            if i < len(kids) - 1:
                out["lines"].append(("v", x + gap / 2.0, y0, y1))
                x += gap
    else:
        avail = (y1 - y0) - gap * (len(kids) - 1)
        tot = 0.0
        for k in kids:
            tot += k[4]
        y = y0
        for i, k in enumerate(kids):
            h = k[4] + (avail - tot) * (k[4] / tot if tot > 0 else 1.0 / len(kids))
            _expand(k, x0, y, x1, y + h, gap, out)
            y += h
            if i < len(kids) - 1:
                out["lines"].append(("h", y + gap / 2.0, x0, x1))
                y += gap


def _place(out, gap, empty_min, top_idx=None):
    """Item boxes inside their cells (rule 5) and empty cells (rule 3). Returns (boxes, cells, extra
    lines); boxes = {item index: [x0, y0, x1, y1]}."""
    boxes, cells, lines = {}, [], []
    # Spare height shared out by _expand is padding (the band's tallest view is centred). Only a view
    # much lower than the tallest of its band gets an empty cell under it; the other views of a band
    # share one title line (bottoms aligned). A view alone or in a stack is simply centred.
    band_max = {}
    for lf in out["leaves"]:
        band, h = lf[5], lf[7]
        if band is not None:
            band_max[band] = max(band_max.get(band, 0.0), h)
    for lf in out["leaves"]:
        i, x0, y0, x1, y1, band, w, h = lf
        cx = (x0 + x1) / 2.0
        ch = y1 - y0
        if i == top_idx:
            # the location plan sits at the top of its (top-right) cell (ACD.04.04, A-07.10)
            boxes[i] = [cx - w / 2.0, y0, cx + w / 2.0, y0 + h]
            cells.append((i, x0, y0, x1, y1))
            continue
        if band is None:
            top = y0 + (ch - h) / 2.0
            boxes[i] = [cx - w / 2.0, top, cx + w / 2.0, top + h]
            cells.append((i, x0, y0, x1, y1))
            continue
        pad = max(0.0, (ch - band_max[band]) / 2.0)
        if band_max[band] - h >= empty_min and (y1 - pad) - (y0 + pad + h) >= gap + 10.0:
            # top aligned with the band's tallest view, an empty cell under it (closed with a diagonal)
            top = y0 + pad
            boxes[i] = [cx - w / 2.0, top, cx + w / 2.0, top + h]
            cut = top + h + gap / 2.0
            cells.append((i, x0, y0, x1, cut - gap / 2.0))
            cells.append((None, x0, cut + gap / 2.0, x1, y1))
            lines.append(("h", cut, x0, x1))
            lines.append(("d", x0, cut, x1, y1))
        else:
            bot = y1 - pad
            boxes[i] = [cx - w / 2.0, bot - h, cx + w / 2.0, bot]
            cells.append((i, x0, y0, x1, y1))
    return boxes, cells, lines


def _segments(lines, W, H, gap, mg, tol=0.5):
    """Cut lines -> segments (x1, y1, x2, y2). An end on the edge of the usable area runs on by the
    margin to the drawing frame; an inner end runs on by half a gap to meet the cut it ends on."""
    def ext(v, lo, hi):
        if v <= lo + tol:
            return lo - mg
        if v >= hi - tol:
            return hi + mg
        return None

    segs = []
    for ln in lines:
        if ln[0] == "v":
            x, a, b = ln[1], ln[2], ln[3]
            a2 = ext(a, 0.0, H)
            b2 = ext(b, 0.0, H)
            segs.append((x, a - gap / 2.0 if a2 is None else a2, x, b + gap / 2.0 if b2 is None else b2))
        elif ln[0] == "h":
            y, a, b = ln[1], ln[2], ln[3]
            a2 = ext(a, 0.0, W)
            b2 = ext(b, 0.0, W)
            segs.append((a - gap / 2.0 if a2 is None else a2, y, b + gap / 2.0 if b2 is None else b2, y))
        else:                                   # diagonal of an empty cell, corner to corner of its lines
            x0, y0, x1, y1 = ln[1], ln[2], ln[3], ln[4]
            gx0 = ext(x0, 0.0, W)
            gx1 = ext(x1, 0.0, W)
            gy1 = ext(y1, 0.0, H)
            segs.append((x0 - gap / 2.0 if gx0 is None else gx0, y0,
                         x1 + gap / 2.0 if gx1 is None else gx1, y1 + gap / 2.0 if gy1 is None else gy1))
    return segs


def _split_groups(leaves, items):
    """Levels (item "group") with 2+ views that are not all in the same band."""
    where = {}
    for lf in leaves:
        i, band = lf[0], lf[5]
        if i >= len(items):
            continue                    # the location plan leaf
        g = items[i].get("group")
        if g is None:
            continue
        where.setdefault(g, []).append(band)
    n = 0
    for g, bands in where.items():
        if len(bands) < 2:
            continue
        b0 = bands[0]
        same = b0 is not None
        for b in bands[1:]:
            if b != b0:
                same = False
                break
        if not same:
            n += 1
    return n


def _root_candidates(memo, n, tr, gap, W, H, tol):
    """Whole-layout shapes. With `tr` (location plan leaf) it must sit in the top-right cell:
    a | (tr over b)  or  (a | tr) over b, a = items[:k], b = items[k:]."""
    out = []
    if tr is None:
        for nd, p in memo.get((0, n), []):
            out.append((nd, p))
        return out
    for k in range(0, n + 1):
        A = memo.get((0, k), []) if k > 0 else [(None, 0)]
        B = memo.get((k, n), []) if k < n else [(None, 0)]
        if k == 0 and n > 0:
            continue                    # the location plan needs views on its left (top-RIGHT cell)
        for a, pa in A:
            for b, pb in B:
                right = tr if b is None else _stack(tr, b, gap)
                r1 = right if a is None else _row(a, right, gap)
                top = tr if a is None else _row(a, tr, gap)
                r2 = top if b is None else _stack(top, b, gap)
                for r in (r1, r2):
                    if r[3] <= W + tol and r[4] <= H + tol:
                        out.append((r, pa + pb))
    return out


def _no_fit(W, H):
    """Quick "doesn't fit" answer (no layout). Only used while plan_sheet is still trying."""
    return {"fits": False, "boxes": {}, "cells": [], "segs": [], "need": (W + 1.0, H + 1.0),
            "score": 10.0, "order": []}


def pack(items, W, H, gap, opts=None, tr=None, mg=None):
    """Guillotine cell layout of `items` ([{"key", "w", "h"}] in LEVEL order; w / h = footprint incl.
    title) in a W x H area. `tr` = {"key", "w", "h"} for the top-right cell (location plan) or None.
    Returns {"fits", "boxes": {key: [x0, y0, x1, y1]}, "cells": [(key or None, x0, y0, x1, y1)],
    "segs": [(x1, y1, x2, y2)], "need": (w, h), "score", "order"}. When nothing fits: fits False and
    the most compact layout found ("need" says how big it is)."""
    o = dict(OPTS)
    o.update(opts or {})
    tol = o["tol_mm"]
    mg = o["margin_mm"] if mg is None else mg
    n = len(items)
    if n == 0 and tr is None:
        return {"fits": True, "boxes": {}, "cells": [(None, 0.0, 0.0, W, H)], "segs": [], "need": (0.0, 0.0),
                "score": 0.0, "order": []}
    best = None
    # 2026-11-07 speed: a try that can't fit is told so at once (an item bigger than the area, or more item
    # area than sheet area), and the "most compact layout" fallback (the costly unlimited-size search) runs
    # only when asked: plan_sheet asks once, for the final report of a sheet that doesn't fit
    if not o.get("fallback", True):
        tot = 0.0
        for it in list(items) + ([tr] if tr else []):
            tot += it["w"] * it["h"]
            if it["w"] > W + tol or it["h"] > H + tol:
                return _no_fit(W, H)
        if tot > W * H + tol:
            return _no_fit(W, H)
    trn = _leaf(n, tr["w"], tr["h"]) if tr else None
    # a level's views as one row is a preference, not a lock (P5 ACD.04.02: the two plans side by side were
    # 693 of 694 mm wide, so they became one row and left no room for the keyplan): also try them apart;
    # the group penalty in the score still prefers the row
    unit_sets = [_units(items, W, gap)]
    singles = [_leaf(i, items[i]["w"], items[i]["h"]) for i in range(n)]
    if len(unit_sets[0]) != n:
        unit_sets.append(singles)
    tries = []
    for units in unit_sets:
        nu = len(units)
        # user 2026-11-05: "level order is the norm, only move if it's last resort" -> other orders only
        # when asked (plan_sheet asks after every spacing step failed in level order)
        for order in (_orders(units) if o.get("reorder") else [list(range(nu))]):
            tries.append((units, order))
    for units, order in tries:
        nu = len(units)
        us = [units[i] for i in order]
        inv = _inversions(order)
        memo = _shapes(us, W, H, gap, o)
        roots = _root_candidates(memo, nu, trn, gap, W, H, tol)
        fits = True
        if not roots:                   # nothing fits: take the most compact layout, unlimited size
            if not o.get("fallback", True):
                continue
            fits = False
            memo = _shapes(us, 1e9, 1e9, gap, o)
            roots = _root_candidates(memo, nu, trn, gap, 1e9, 1e9, tol)
        for nd, p in roots:
            u = max(nd[3] / W, nd[4] / H)
            out = {"leaves": [], "lines": [], "bands": []}
            _expand(nd, 0.0, 0.0, max(W, nd[3]), max(H, nd[4]), gap, out)
            boxes, cells, xl = _place(out, gap, o["empty_min_mm"], n if tr else None)
            empties = 0
            for c in cells:
                if c[0] is None:
                    empties += 1
            split = _split_groups(out["leaves"], items)
            score = ((0.0 if fits else 10.0) + u + o["order_weight"] * (p + inv) + o["empty_weight"] * empties
                     + o["group_weight"] * split)
            if best is None or score < best[0] - 1e-9:
                order_ids = []
                for ui in order:
                    order_ids += _leaf_ids(units[ui])
                best = (score, fits, nd, out, boxes, cells, xl, order_ids)
    if best is None:
        return _no_fit(W, H)
    score, fits, nd, out, boxes, cells, xl, order = best
    keys = [it["key"] for it in items] + ([tr["key"]] if tr else [])
    res_boxes = {}
    for i, b in boxes.items():
        res_boxes[keys[i]] = b
    res_cells = []
    for c in cells:
        res_cells.append((keys[c[0]] if c[0] is not None else None, c[1], c[2], c[3], c[4]))
    segs = _segments(out["lines"] + xl, max(W, nd[3]), max(H, nd[4]), gap, mg)
    return {"fits": fits, "boxes": res_boxes, "cells": res_cells, "segs": segs, "need": (nd[3], nd[4]),
            "score": score, "order": [items[i]["key"] for i in order]}


def pack_sheet(views, side, W, H, gap, opts=None):
    """Whole sheet: `views` = [{"key", "w", "h"}] in level order (plans, sections, block legends,
    schedules); `side` = {"loc": item or None, "tall": [items]} (tall legends). Tall legends go in a
    column at the right (by the title block) with the location plan on top of it, or - when that
    fits better - a column only as wide as the legends and the location plan in the top-right cell
    (same two tries as Dàn trang 2.13). Returns pack()'s result + "col" info, in the same frame."""
    o = dict(OPTS)
    o.update(opts or {})
    mg = o["margin_mm"]
    loc = side.get("loc")
    tall = list(side.get("tall") or [])
    variants = []
    if side.get("column_only"):
        # user 2026-11-05 (ACD.04.02 before / after): drawings in the main area, every side item (location
        # plan, legends, schedules) in ONE column by the title block, location plan on top
        col_items = ([loc] if loc else []) + tall
        variants.append(("column", col_items, None) if col_items else ("none", [], None))
    elif tall:
        variants.append(("wide", ([loc] if loc else []) + tall, None))
        if loc:
            variants.append(("narrow", tall, loc))
    else:
        variants.append(("none", [], loc))
    best = None
    for name, col, tr in variants:
        col_w = 0.0
        for it in col:
            col_w = max(col_w, it["w"])
        Wv = W - (col_w + gap if col else 0.0)
        res = pack(views, Wv, H, gap, o, tr, mg)
        col_h = 0.0
        for i, it in enumerate(col):
            col_h += it["h"] + (gap if i else 0.0)
        fits = res["fits"] and col_h <= H + o["tol_mm"]
        res["fits"] = fits
        if col:                                 # the whole sheet's need, side column included
            res["need"] = (res["need"][0] + col_w + gap, max(res["need"][1], col_h))
        res["variant"] = name
        if col:
            # column: items top-down, centred across; the last one takes the rest of the height
            y = 0.0
            xc0, xc1 = Wv + gap, W
            res["segs"].append((Wv + gap / 2.0, -mg, Wv + gap / 2.0, H + mg))
            for i, it in enumerate(col):
                cx = (xc0 + xc1) / 2.0
                res["boxes"][it["key"]] = [cx - it["w"] / 2.0, y, cx + it["w"] / 2.0, y + it["h"]]
                last = i == len(col) - 1
                y1 = H if last else y + it["h"]
                res["cells"].append((it["key"], xc0, y, xc1, y1))
                if not last:
                    yl = y + it["h"] + gap / 2.0
                    res["segs"].append((Wv + gap / 2.0, yl, W + mg, yl))
                y = y1 + gap
        res["col_x"] = Wv if col else None
        score = (0.0 if fits else 10.0) + res["score"]
        if best is None or score < best[0]:
            best = (score, res)
    return best[1]


def overlaps(boxes, tol=1.0):
    """Pairs of keys whose boxes overlap by more than `tol` mm."""
    ks = list(boxes.keys())
    hits = []
    for i in range(len(ks)):
        for j in range(i + 1, len(ks)):
            p, q = boxes[ks[i]], boxes[ks[j]]
            if min(p[2], q[2]) - max(p[0], q[0]) > tol and min(p[3], q[3]) - max(p[1], q[1]) > tol:
                hits.append((ks[i], ks[j]))
    return hits


# ===========================================================================
# Revit part (needs Revit). Lazy imports, so the packer above stays testable offline.
# ===========================================================================
FT = 304.8                   # mm per internal foot
SCHEMA_GUID = "83113d46-1122-4462-8b54-85ed3502edeb"   # AV_SheetLayout: tags the cell lines this tool draws
FAR_TITLE_MM = 50.0          # a title further than this from its view is put back under it (user 2026-11-05;
                             # P5: far ones 150-190 mm, normal plan titles up to 22 mm under the view)
TITLE_FIX_X_MM = 3.0         # put-back title: LabelOffset (3, -(title height + 1)) mm, as the P5 plan titles
PLAN_TYPES = ("FloorPlan", "CeilingPlan", "AreaPlan", "EngineeringPlan")
SECTION_TYPES = ("Section", "Elevation", "Detail")


def _DB():
    try:
        from pyrevit.api import DB
    except ImportError:
        from pyrevit import DB
    return DB


def _core():
    import av_dan_trang
    return av_dan_trang


_schema_cache = []


def _schema():
    if _schema_cache and _schema_cache[0].IsValidObject:
        return _schema_cache[0]
    from System import Guid
    from Autodesk.Revit.DB.ExtensibleStorage import Schema, SchemaBuilder, AccessLevel
    g = Guid(SCHEMA_GUID)
    s = Schema.Lookup(g)
    if s is None:
        sb = SchemaBuilder(g)
        sb.SetReadAccessLevel(AccessLevel.Public)
        sb.SetWriteAccessLevel(AccessLevel.Public)
        sb.SetSchemaName("AV_SheetLayout")
        sb.AddSimpleField("v", type(u""))
        s = sb.Finish()
    del _schema_cache[:]
    _schema_cache.append(s)
    return s


def _tag(e):
    try:
        from Autodesk.Revit.DB.ExtensibleStorage import Entity
        ent = Entity(_schema())
        ent.Set[type(u"")]("v", VERSION)
        e.SetEntity(ent)
        return True
    except Exception:
        try:                                    # pythonnet: generic Set needs the .NET String type
            from System import String
            from Autodesk.Revit.DB.ExtensibleStorage import Entity
            ent = Entity(_schema())
            ent.Set[String]("v", VERSION)
            e.SetEntity(ent)
            return True
        except Exception:
            return False


def _is_tagged(e):
    try:
        from System import Guid
        from Autodesk.Revit.DB.ExtensibleStorage import Schema
        s = Schema.Lookup(Guid(SCHEMA_GUID))
        if s is None:
            return False
        return e.GetEntity(s).IsValid()
    except Exception:
        return False


def _mm_box(ol):
    return [ol.MinimumPoint.X * FT, ol.MinimumPoint.Y * FT, ol.MaximumPoint.X * FT, ol.MaximumPoint.Y * FT]


def _union(a, b):
    return [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]


def _view_kind(doc, v):
    core = _core()
    vt = str(v.ViewType)
    if vt == "Legend":
        if core.keyplan_info(doc, v) is not None or core.is_location_name(v.Name):
            return "loc"
        return "legend"
    if core.is_location_name(v.Name):
        return "loc"
    if vt in PLAN_TYPES:
        return "plan"
    if vt in SECTION_TYPES:
        return "section"
    if vt == "DraftingView":
        return "drafting"
    if vt == "ThreeD":
        return "3d"
    return "other"


class SheetContents(object):
    """Everything owned by one sheet, from ONE sheet-scoped collector, sorted by kind.
    Timing (P5_A_Tong, 2026-11-05): the first thing that touches a sheet Revit has not drawn yet in this
    session pays for drawing its views (11-38 s on whole-building elevations with links); after that a
    sheet-scoped collector is fast (0.01 s). Doc-wide collectors grouped by owner cost 14 s on this model,
    ElementOwnerViewFilter ~0.9 s per sheet, so read_sheet calls this AFTER the viewports."""

    def __init__(self, doc, sheet):
        DB = _DB()
        self.tb, self.sched, self.curves, self.counts = None, [], [], {}
        self.texts = []          # text notes (2026-11-06: a keyplan mark's label rides with its keyplan)
        tb_cat = int(DB.BuiltInCategory.OST_TitleBlocks)
        kinds = [(DB.TextNote, "text"), (DB.RevisionCloud, "cloud")]
        if hasattr(DB, "ImageInstance"):
            kinds.append((DB.ImageInstance, "image"))
        for e in DB.FilteredElementCollector(doc, sheet.Id).WhereElementIsNotElementType():
            try:
                if e.OwnerViewId != sheet.Id:
                    continue
                if isinstance(e, DB.ScheduleSheetInstance):
                    self.sched.append(e)
                    continue
                if isinstance(e, DB.CurveElement):
                    self.curves.append(e)
                    continue
                cat = e.Category
                if cat is not None and int(cat.Id.Value) == tb_cat:
                    if self.tb is None:
                        self.tb = e
                    continue
                for cls, name in kinds:
                    if isinstance(e, cls):
                        self.counts[name] = self.counts.get(name, 0) + 1
                        if name == "text":
                            self.texts.append(e)
                        break
            except Exception:
                pass


def _sheet_titleblock(doc, contents):
    """(title block TYPE, (x, y) mm of its origin) as av_dan_trang.sheet_titleblock."""
    tb = contents.tb
    if tb is None:
        return None, (0.0, 0.0)
    p = tb.Location.Point if tb.Location is not None else None
    return doc.GetElement(tb.GetTypeId()), ((p.X * FT, p.Y * FT) if p is not None else (0.0, 0.0))


def read_sheet(doc, sheet, opts=None):
    """READ-ONLY. Everything the layout needs from `sheet` (mm, sheet coordinates). Must run OUTSIDE a
    transaction (the drawing area is read by opening the title block family).
    {"id", "number", "name", "area": [L, B, R, T] or None, "skip": reason or None,
     "items": [{"key", "id", "name", "kind", "level", "elev", "scale", "pinned", "foot", "box"}],
     "own_lines": [ids], "old_lines": [ids], "others": {"text": n, ...}, "t": {part: seconds}}"""
    DB = _DB()
    core = _core()
    o = dict(OPTS)
    o.update(opts or {})
    th = float(o["title_mm"])
    import time
    t1 = time.time()
    info = {"id": int(sheet.Id.Value), "number": sheet.SheetNumber, "name": sheet.Name, "area": None,
            "skip": None, "items": [], "own_lines": [], "old_lines": [], "others": {}, "notes": [], "t": {}}
    # viewports first: on a sheet Revit has not drawn yet this is where it draws the views
    for vid in sheet.GetAllViewports():
        vp = doc.GetElement(vid)
        v = doc.GetElement(vp.ViewId) if vp is not None else None
        if v is None:
            continue
        box = _mm_box(vp.GetBoxOutline())
        foot = None
        fix = None
        as_is = None
        std = None
        tuck = None
        try:
            lab = _mm_box(vp.GetLabelOutline())
            if lab[2] - lab[0] > 1.0 and lab[3] - lab[1] > 0.5:
                as_is = _union(box, lab)
                # standard title place (user 2026-11-05 "yes, every title"): bottom-left under the view.
                # LabelOffset (3, -(h + 1)) mm puts the title's box at x + 3, ~4.5 mm under the view
                # (offset.y ~ label min - box min + 3.5 mm, measured on P5).
                lw0, lh0 = lab[2] - lab[0], lab[3] - lab[1]
                std_foot = [box[0], box[1] - lh0 - 5.0, max(box[2], box[0] + TITLE_FIX_X_MM + lw0), box[3]]
                at_std = abs(lab[0] - (box[0] + TITLE_FIX_X_MM)) < 1.0 and abs(lab[3] - (box[1] - 4.5)) < 1.0
                std = (None if at_std else (TITLE_FIX_X_MM, -(lh0 + 1.0)), as_is if at_std else std_foot)
                # "tucked" place (user 2026-11-05, ACD.04.00: "the name can be moved closer to the drawing"):
                # in the empty bottom-left corner of the viewport outline, beside the bottom grid bubbles,
                # ending 3 mm before the crop line, so it costs no height (it may stick out to the left).
                # Bubbles sit in line with the grids, inside the crop's x / y range, never in that corner.
                try:
                    if v.CropBoxActive and str(v.ViewType) in PLAN_TYPES + SECTION_TYPES:
                        cb = v.CropBox
                        cw = (cb.Max.X - cb.Min.X) * FT / float(v.Scale)
                        ch = (cb.Max.Y - cb.Min.Y) * FT / float(v.Scale)
                        ml = ((box[2] - box[0]) - cw) / 2.0
                        mb = ((box[3] - box[1]) - ch) / 2.0
                        if mb >= lh0 + 4.0 and ml >= 8.0:
                            ox = ml - 3.0 - lw0
                            lab_new = [box[0] + ox, box[1] + 2.0, box[0] + ox + lw0, box[1] + 2.0 + lh0]
                            # LabelOffset.y ~ label min - box min + 4 mm (measured): label min = box min + 2
                            tuck = ((ox, 6.0), _union(box, lab_new))
                except Exception:
                    tuck = None
                gx = max(0.0, lab[0] - box[2], box[0] - lab[2])
                gy = max(0.0, lab[1] - box[3], box[1] - lab[3])
                if max(gx, gy) > FAR_TITLE_MM:
                    # title far from its view (P5 ACD.04.01: 150-190 mm, view parked off the sheet):
                    # user 2026-11-05 "bring it back, title under it" -> offset as the P5 plan titles
                    lw, lh = lab[2] - lab[0], lab[3] - lab[1]
                    fix = (TITLE_FIX_X_MM, -(lh + 1.0))
                    foot = [box[0], box[1] - lh - 5.0, max(box[2], box[0] + TITLE_FIX_X_MM + lw), box[3]]
                else:
                    foot = _union(box, lab)
        except Exception:
            foot = None
        if foot is None:                       # no title shown / not readable: keep the usual title band
            foot = [box[0], box[1] - th, box[2], box[3]]
        lvl, elev = None, None
        try:
            if v.GenLevel is not None:
                lvl, elev = v.GenLevel.Name, v.GenLevel.Elevation * FT
        except Exception:
            pass
        sc = None
        try:
            sc = int(v.Scale)
        except Exception:
            pass
        info["items"].append({"key": "vp:%d" % vp.Id.Value, "id": int(vp.Id.Value), "name": v.Name,
                              "kind": _view_kind(doc, v), "level": lvl, "elev": elev, "scale": sc,
                              "pinned": bool(vp.Pinned), "foot": foot, "box": box, "fix_title": fix,
                              "foot_as_is": as_is or foot, "std": std, "tuck": tuck})
    t2 = time.time()
    info["t"]["viewports"] = round(t2 - t1, 2)
    contents = SheetContents(doc, sheet)
    tb_type, org = _sheet_titleblock(doc, contents)
    if tb_type is None:
        info["skip"] = "no_titleblock"
    else:
        a = core.titleblock_area(doc, tb_type)
        if a is None:
            info["skip"] = "no_area"
        else:
            info["area"] = [a[0] + org[0], a[1] + org[1], a[2] + org[0], a[3] + org[1]]
            info["titleblock"] = core.type_name(tb_type)
            # 2026-11-10 (overflow): a new sheet gets the same title block; short views park beside the paper
            info["tb_type_id"] = int(tb_type.Id.Value)
            info["tb_origin"] = [org[0], org[1]]
            try:
                bb = contents.tb.get_BoundingBox(sheet)
                info["paper"] = [bb.Min.X * FT, bb.Min.Y * FT, bb.Max.X * FT, bb.Max.Y * FT]
            except Exception:
                info["paper"] = list(info["area"])
    for si in contents.sched:
        try:
            if si.IsTitleblockRevisionSchedule:
                continue
            b = si.get_BoundingBox(sheet)
            bb = [b.Min.X * FT, b.Min.Y * FT, b.Max.X * FT, b.Max.Y * FT]
            info["items"].append({"key": "sc:%d" % si.Id.Value, "id": int(si.Id.Value), "name": si.Name,
                                  "kind": "schedule", "level": None, "elev": None, "scale": None,
                                  "pinned": bool(si.Pinned), "foot": bb, "box": bb})
        except Exception:
            pass
    hidden = core.CELL_LINE_STYLE
    for ce in contents.curves:
        try:
            if _is_tagged(ce):
                info["own_lines"].append(int(ce.Id.Value))
                continue
            ls = ce.LineStyle
            if ls is not None and ls.Name == hidden and isinstance(ce.GeometryCurve, DB.Line):
                info["old_lines"].append(int(ce.Id.Value))
        except Exception:
            pass
    # 2026-11-06 (P5 A-04.01-03): Dàn trang draws the keyplan's "you are here" mark (line style) and its
    # label straight on the SHEET over the keyplan legend. Moving only the viewport left the mark behind.
    # Lines / texts whose centre lies on a keyplan or legend viewport now ride with it ("riders").
    skip = set(info["own_lines"]) | set(info["old_lines"])
    loose = []
    for e in list(contents.curves) + list(contents.texts):
        try:
            if int(e.Id.Value) in skip:
                continue
            b = e.get_BoundingBox(sheet)
            if b is None:
                continue
            loose.append((int(e.Id.Value), (b.Min.X + b.Max.X) * FT / 2.0, (b.Min.Y + b.Max.Y) * FT / 2.0))
        except Exception:
            pass
    for it in info["items"]:
        if it.get("kind") not in ("loc", "legend"):
            continue
        bx = it["box"]
        it["riders"] = [i for i, cx, cy in loose if bx[0] <= cx <= bx[2] and bx[1] <= cy <= bx[3]]
    info["others"] = dict(contents.counts)
    info["t"]["rest"] = round(time.time() - t2, 2)
    return info


def _sort_key(it):
    """Level order (lowest first); inside one level the order the user has now on the sheet
    (top first, then left; ACD.04.04: TƯỜNG XÂY above TRẦN), not the name."""
    f = it["foot"]
    return (0 if it["elev"] is not None else 1, round(it["elev"], 0) if it["elev"] is not None else 0.0,
            -round(f[3] / 20.0), f[0])


def plan_sheet(info, opts=None):
    """Pure Python on read_sheet()'s result: where every item goes. Spacing: the given margin / gap
    (opts "fixed_spacing" True) or auto-tighten through SPACING_STEPS; views out of level order only
    when no spacing fits in level order (user 2026-11-05). Returns
    {"fits", "variant", "moves": [{"key", "id", "name", "kind", "dx", "dy", "before", "after"}],
     "segs": [(x1, y1, x2, y2) mm on the sheet], "fixed": [names], "need": (w, h), "region": [L, B, R, T],
     "spacing": (margin, gap), "reordered": bool}."""
    o = dict(OPTS)
    o.update(opts or {})
    if o.get("fixed_spacing"):
        steps = [(float(o["margin_mm"]), float(o["gap_mm"]))]
    else:
        steps = list(SPACING_STEPS)
    # order of tries: titles under the views -> titles tucked beside the bubbles (user 2026-11-05) ->
    # views out of level order (last resort); each through every spacing step
    modes = ["std", "tuck"] if o.get("std_titles", True) else ["std"]
    tries = []
    for reo in (False, True):
        for mode in modes:
            for m, g in steps:
                tries.append((m, g, reo, mode))
    # 2026-11-07 speed: tries that give the same packing (e.g. "tuck" when no title can be tucked, or
    # reorder with < 3 views) are computed once (cache); tries skip the costly "most compact" search
    cache = {}
    for m, g, reo, mode in tries:
        o2 = dict(o)
        o2["margin_mm"], o2["gap_mm"], o2["reorder"], o2["title_mode"] = m, g, reo, mode
        o2["fallback"], o2["_cache"] = False, cache
        res = _plan_once(info, o2)
        res["spacing"], res["reordered"], res["title_mode"] = (m, g), reo, mode
        if res.get("skip"):
            return res
        if res["fits"]:
            return res
    if o.get("fit_only"):
        # 2026-11-10: the overflow search only needs "fits or not"; the shortfall report is skipped
        return res
    # nothing fits: report the tightest level-order try with the smallest shortfall (std or tucked titles)
    m, g = steps[-1]
    best = None
    for mode in modes:
        o2 = dict(o)
        o2["margin_mm"], o2["gap_mm"], o2["reorder"], o2["title_mode"] = m, g, False, mode
        o2["fallback"], o2["_cache"] = True, cache
        res = _plan_once(info, o2)
        res["spacing"], res["reordered"], res["title_mode"] = (m, g), False, mode
        sh = short_of(res) or [0, 0]
        if best is None or sh[0] + sh[1] < best[0]:
            best = (sh[0] + sh[1], res)
    return best[1]


def _plan_once(info, o):
    mg, gap = float(o["margin_mm"]), float(o["gap_mm"])
    out = {"fits": False, "variant": None, "moves": [], "segs": [], "fixed": [], "need": (0, 0), "region": None}
    if info.get("skip") or info.get("area") is None:
        out["skip"] = info.get("skip") or "no_area"
        return out
    L, B, R, T_ = info["area"]
    L, B, R, T_ = L + mg, B + mg, R - mg, T_ - mg
    items = []
    for it in info["items"]:
        if o.get("std_titles", True) and it.get("std"):
            # every title to its standard place under the view (it was 17-40 mm under on P5 ACD.04.xx), but
            # a title already tucked inside its view's outline stays (ACD.04.02: beside the grid bubbles,
            # moving it under the view cost 16 mm and broke the side column)
            sf, cur = it["std"][1], it.get("foot_as_is") or it["foot"]
            far = it.get("fix_title") is not None
            if not far and (cur[3] - cur[1]) <= (sf[3] - sf[1]) + 0.5 and (cur[2] - cur[0]) <= (sf[2] - sf[0]) + 0.5:
                it = dict(it)
                it["fix_title"], it["foot"] = None, cur
            else:
                it = dict(it)
                it["fix_title"], it["foot"] = it["std"][0], sf
            if o.get("title_mode") == "tuck" and it.get("tuck") and \
                    (it["tuck"][1][3] - it["tuck"][1][1]) < (it["foot"][3] - it["foot"][1]) - 0.5:
                # sheet doesn't fit with titles under the views: title beside the bottom bubbles instead
                it["fix_title"], it["foot"] = it["tuck"][0], it["tuck"][1]
            items.append(it)
            continue
        if it.get("fix_title") and not o.get("fix_titles", True):
            # "far titles back" switched off: the item keeps its title where it is (box + far title)
            it = dict(it)
            it["foot"], it["fix_title"] = it.get("foot_as_is") or it["foot"], None
        items.append(it)
    movable = [it for it in items if not it["pinned"]]
    fixed = [it for it in items if it["pinned"]]
    line_mg = mg
    if fixed:
        # pinned items stay where they are: lay the others out in the biggest free rectangle
        fr = _core().free_rect_mm(L, B, R, T_, [it["foot"] for it in fixed], gap)
        out["fixed"] = [it["name"] for it in fixed]
        if fr is None:
            out["skip"] = "no_free_space"
            return out
        L, B, R, T_ = fr
        line_mg = 0.0
    W, H = R - L, T_ - B
    out["region"] = [L, B, R, T_]

    def size(it):
        f = it["foot"]
        return {"key": it["key"], "w": f[2] - f[0], "h": f[3] - f[1], "group": it.get("level")}

    loc, tall, views = None, [], []
    plans = sorted([it for it in movable if it["kind"] == "plan"], key=_sort_key)
    secs = sorted([it for it in movable if it["kind"] in ("section", "drafting", "3d", "other")], key=lambda i: i["name"])
    for it in movable:
        if it["kind"] == "loc" and loc is None:
            loc = size(it)
    rest = []
    for it in movable:
        if it["kind"] == "loc" and loc is not None and it["key"] == loc["key"]:
            continue
        if it["kind"] in ("legend", "loc"):
            s = size(it)
            if _core().classify_legend(s["w"], s["h"], H) == "tall":
                s["group"] = None
                tall.append(s)
            else:
                s["group"] = None
                rest.append(s)
        elif it["kind"] == "schedule":
            s = size(it)
            s["group"] = None
            rest.append(s)
    for it in plans:
        views.append(size(it))
    for it in secs:
        s = size(it)
        s["group"] = None
        views.append(s)
    o2 = dict(o)
    o2["margin_mm"] = line_mg
    o2.pop("_cache", None)
    cache = o.get("_cache")
    ck = None
    if cache is not None:
        sig = []
        for it in items:
            f = it["foot"]
            sig.append((it["key"], round(f[0], 2), round(f[1], 2), round(f[2], 2), round(f[3], 2),
                        tuple(it.get("fix_title") or ())))
        # level order is the only order with < 3 items: reorder gives the same packing
        reo = bool(o.get("reorder")) and len(views) + len(rest) >= 3
        ck = (tuple(sig), mg, gap, reo, bool(o.get("fallback", True)), bool(o.get("side_column", True)))
        if ck in cache:
            return dict(cache[ck])
    res = None
    if o.get("side_column", True) and (loc is not None or tall or rest):
        # first choice: drawings in the main area, all side items in one column (user 2026-11-05)
        res = pack_sheet(views, {"loc": loc, "tall": tall + rest, "column_only": True}, W, H, gap, o2)
        if not res["fits"]:
            res = None
    if res is None:                         # column too tall / too wide: side items may take cells
        res = pack_sheet(views + rest, {"loc": loc, "tall": tall}, W, H, gap, o2)
    out["fits"] = res["fits"]
    out["variant"] = res["variant"]
    out["need"] = res["need"]
    by_key = {}
    for it in movable:
        by_key[it["key"]] = it
    for key, b in res["boxes"].items():
        it = by_key[key]
        f = it["foot"]
        tx0, ty1 = L + b[0], T_ - b[1]
        after = [tx0, ty1 - (b[3] - b[1]), tx0 + (b[2] - b[0]), ty1]
        dx, dy = after[0] - f[0], after[1] - f[1]
        out["moves"].append({"key": key, "id": it["id"], "name": it["name"], "kind": it["kind"],
                             "dx": dx, "dy": dy, "before": f, "after": after, "fix_title": it.get("fix_title")})
    for s in res["segs"]:
        out["segs"].append((L + s[0], T_ - s[1], L + s[2], T_ - s[3]))
    out["cells"] = [(c[0], L + c[1], T_ - c[4], L + c[3], T_ - c[2]) for c in res["cells"]]
    if ck is not None:
        cache[ck] = dict(out)
    return out


def _r(v):
    return int(round(v))


def _natural(s):
    """Sort key that puts ACD.04.2 before ACD.04.10."""
    import re
    out = []
    for part in re.split(r"(\d+)", s or u""):
        out.append((0, int(part), u"") if part.isdigit() else (1, 0, part.lower()))
    return out


def make_opts(inp):
    """Layout options from run() / window inputs: margin_mm, gap_mm (both given = fixed spacing, else
    auto-tighten), title_mm, empty_min_mm, fix_titles (True)."""
    opts = dict(OPTS)
    for k in ("margin_mm", "gap_mm", "title_mm", "empty_min_mm"):
        if inp.get(k) is not None:
            opts[k] = float(inp[k])
    if inp.get("margin_mm") is not None or inp.get("gap_mm") is not None:
        opts["fixed_spacing"] = True            # spacing given: use it as is (no auto-tighten)
    opts["fix_titles"] = bool(inp.get("fix_titles", True))
    opts["std_titles"] = bool(inp.get("std_titles", True))
    opts["side_column"] = bool(inp.get("side_column", True))
    return opts


def short_of(pl):
    """[width, height] mm missing at the tried spacing, None when the sheet fits (user: "just report it")."""
    if pl.get("fits") or not pl.get("region"):
        return None
    reg = pl["region"]
    return [max(0, _r(pl["need"][0] - (reg[2] - reg[0]))), max(0, _r(pl["need"][1] - (reg[3] - reg[1])))]


# ===========================================================================
# Overflow (user 2026-11-10): a sheet that doesn't fit gets a SUGGESTION instead of only "N mm short":
# which drawing(s) to take off so the rest fits, and where they go (the next sheet of the set if it has room,
# else a new sheet with the same title block / parameters, numbered after the source). Nothing is moved
# unless the user picks, per sheet: "move" (move the views off and arrange both sheets) | "anyway" (arrange
# what fits, park the short views beside the paper, list them) | "skip" / "report" (today's behaviour).
# ===========================================================================
OVERFLOW_CHOICES = ("report", "skip", "move", "anyway")
DRAWING_KINDS = ("plan", "section", "drafting", "3d", "other")   # side items (keyplan, legends, schedules) stay
PARK_GAP_MM = 20.0           # parked views: a column this far right of the paper, 10 mm apart
MAX_SPLIT_TRIES = 40


def _drawings_in_order(info):
    """Movable drawings in the packer's order: plans by level (lowest first), then the rest by name."""
    items = [it for it in info["items"] if not it.get("pinned") and it.get("kind") in DRAWING_KINDS]
    plans = sorted([it for it in items if it["kind"] == "plan"], key=_sort_key)
    rest = sorted([it for it in items if it["kind"] != "plan"], key=lambda i: i["name"])
    return plans + rest


def _without(info, keys):
    d = dict(info)
    d["items"] = [it for it in info["items"] if it["key"] not in keys]
    return d


def _area_of(it):
    f = it["foot"]
    return (f[2] - f[0]) * (f[3] - f[1])


def split_views(info, opts=None):
    """PURE. The fewest drawings to take off `info` so the rest fits. Tries, in order: the last drawing in
    level order, any other single drawing (biggest first), then the last 2, 3, ... (the higher levels go on
    to the next sheet, as a set reads). Side items never move off. Returns {"move": [keys], "keep": plan of
    the rest} or None (nothing fits even with all but one drawing taken off)."""
    o = dict(OPTS)
    o.update(opts or {})
    o["fit_only"] = True
    dr = _drawings_in_order(info)
    n = len(dr)
    cands = []
    for k in range(1, n):
        cands.append([it["key"] for it in dr[n - k:]])
        if k == 1:
            for it in sorted(dr[:-1], key=lambda i: -_area_of(i)):
                cands.append([it["key"]])
    for keys in cands[:MAX_SPLIT_TRIES]:
        pl = plan_sheet(_without(info, set(keys)), o)
        if pl.get("skip"):
            return None
        if pl["fits"]:
            return {"move": keys, "keep": pl}
    return None


def _bump(number, k):
    import re
    m = re.search(r"(\d+)(?!.*\d)", number or u"")
    if not m:
        return None
    d = m.group(1)
    return number[:m.start(1)] + str(int(d) + k).zfill(len(d)) + number[m.end(1):]


def new_sheet_number(number, taken):
    """PURE. Number for a new sheet after `number`: the next one in the series when it is free (the last sheet
    of a set), else the source number + A, B, ... (P5 already uses A.CD.00.07A, A.CD.02.06A / B)."""
    taken = set(taken or ())
    if number and number[-1:].isalpha():
        base, start = number[:-1], number[-1].upper()
        letters = [c for c in u"ABCDEFGHJKLMNPQRSTUVWXYZ" if c > start]
    else:
        nxt = _bump(number, 1)
        if nxt and nxt not in taken:
            return nxt
        base, letters = number, list(u"ABCDEFGHJKLMNPQRSTUVWXYZ")
    for c in letters:
        if base + c not in taken:
            return base + c
    return None


def plan_target(src_info, moved, opts=None, next_info=None, taken=()):
    """PURE. Where the moved drawings go: `next_info` (the next sheet of the set, read by the caller) when they
    fit there together with what is on it (both arranged), else a new sheet with the source's title block,
    numbered by new_sheet_number. {"kind": "existing" | "new", "id", "number", "name", "info", "plan", "fits"}."""
    o = dict(OPTS)
    o.update(opts or {})
    if next_info and not next_info.get("skip") and next_info.get("area") and not next_info.get("error"):
        ti = dict(next_info)
        ti["items"] = list(next_info["items"]) + list(moved)
        pl = plan_sheet(ti, dict(o, fit_only=True))
        if pl["fits"] and not pl.get("skip"):
            return {"kind": "existing", "id": next_info["id"], "number": next_info["number"],
                    "name": next_info["name"], "info": ti, "plan": pl, "fits": True}
    a = src_info["area"]
    org = src_info.get("tb_origin") or [0.0, 0.0]
    # a new sheet has its title block at the origin: plan in that frame, shifted on apply if Revit puts it elsewhere
    ni = {"id": None, "number": new_sheet_number(src_info["number"], taken), "name": src_info["name"],
          "area": [a[0] - org[0], a[1] - org[1], a[2] - org[0], a[3] - org[1]], "skip": None,
          "items": list(moved), "own_lines": [], "old_lines": [], "others": {}, "notes": [], "t": {}}
    pl = plan_sheet(ni, o)
    return {"kind": "new", "id": None, "number": ni["number"], "name": ni["name"], "info": ni, "plan": pl,
            "fits": bool(pl["fits"]) and ni["number"] is not None}


def park_moves(info, keys):
    """PURE. "Arrange anyway": the short views go in a column just right of the paper (off the sheet, never on
    the title block or in the frame), titles as they are. [{"key", "id", "name", "kind", "dx", "dy",
    "before", "after"}]."""
    pp = info.get("paper") or info.get("area") or [0.0, 0.0, 0.0, 0.0]
    x0, y = pp[2] + PARK_GAP_MM, pp[3]
    out = []
    for it in info["items"]:
        if it["key"] not in keys:
            continue
        f = it.get("foot_as_is") or it["foot"]
        w, h = f[2] - f[0], f[3] - f[1]
        after = [x0, y - h, x0 + w, y]
        out.append({"key": it["key"], "id": it["id"], "name": it["name"], "kind": it["kind"],
                    "dx": after[0] - f[0], "dy": after[1] - f[1], "before": f, "after": after, "fix_title": None})
        y -= h + 10.0
    return out


def overflow_suggestion(info, opts=None, next_info=None, taken=()):
    """PURE. Suggestion for a sheet that doesn't fit. {"ok", "reason", "move": [keys], "move_names",
    "keep": plan of the rest, "target": plan_target result, "park": park_moves result}. ok False with
    reason "no_split" when no set of drawings can be taken off to make the rest fit."""
    sp = split_views(info, opts)
    if sp is None:
        return {"ok": False, "reason": "no_split", "move": [], "move_names": [], "keep": None, "target": None,
                "park": []}
    keys = set(sp["move"])
    moved = [it for it in info["items"] if it["key"] in keys]
    tg = plan_target(info, moved, opts, next_info, taken)
    return {"ok": True, "reason": None, "move": list(sp["move"]), "move_names": [it["name"] for it in moved],
            "keep": sp["keep"], "target": tg, "park": park_moves(info, keys)}


def suggestion_text(sg):
    """One plain line for reports: 'move A, B -> ACD.05.04 (has room)' / '-> new sheet ACD.05.03A'."""
    if not sg or not sg.get("ok"):
        return u"no set of views can be taken off to make the rest fit"
    tg = sg["target"]
    where = (u"%s (has room)" % tg["number"]) if tg["kind"] == "existing" else \
        (u"new sheet %s" % tg["number"]) + (u"" if tg["fits"] else u" (still too big there)")
    return u"move %s -> %s" % (u", ".join(sg["move_names"]), where)


def sheet_number_index(doc):
    """READ-ONLY, cheap: {sheet number: sheet id} of every sheet (empty ones too: a free next sheet counts)."""
    DB = _DB()
    out = {}
    for x in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
        out[x.SheetNumber] = int(x.Id.Value)
    return out


def _next_sheet_id(info, by_num):
    nxt = _bump(info.get("number"), 1)
    return by_num.get(nxt) if nxt else None


def preview_sheet(doc, sheet, inp=None):
    """READ-ONLY, for the window: (info, plan, short_mm) of one sheet with the window's options. Reading a
    sheet Revit has not drawn yet in this session takes 10-40 s (Revit draws its views)."""
    opts = make_opts(inp or {})
    info = read_sheet(doc, sheet, opts)
    pl = plan_sheet(info, opts)
    return info, pl, short_of(pl)


def _apply_plan(doc, sheet, info, pl, lines_on, remove_old, gs, skip_keys=(), offset=(0.0, 0.0)):
    """Inside a transaction: titles put back, items moved (riders with them), own (and old) lines replaced by
    the plan's lines (+ `offset` mm: a new sheet whose title block Revit didn't put at the origin).
    Moves of `skip_keys` (views coming from another sheet) are left to the caller. -> (moved, titles, gone, drawn)."""
    DB = _DB()
    core = _core()
    moved, titles = 0, 0
    riders = {}
    for it in info["items"]:
        if it.get("riders"):
            riders[it["key"]] = it["riders"]
    for m in pl["moves"]:
        if m["key"] in skip_keys:
            continue
        if m.get("fix_title"):                  # title far from its view: back under it first
            vp = doc.GetElement(core.eid(m["id"]))
            vp.LabelOffset = DB.XYZ(m["fix_title"][0] / FT, m["fix_title"][1] / FT, 0)
            titles += 1
        if abs(m["dx"]) < 0.05 and abs(m["dy"]) < 0.05:
            continue
        DB.ElementTransformUtils.MoveElement(doc, core.eid(m["id"]), DB.XYZ(m["dx"] / FT, m["dy"] / FT, 0))
        moved += 1
        for rid in riders.get(m["key"], []):   # keyplan mark + label move with the keyplan
            DB.ElementTransformUtils.MoveElement(doc, core.eid(rid), DB.XYZ(m["dx"] / FT, m["dy"] / FT, 0))
    gone = 0
    for i in list(info.get("own_lines") or []) + (list(info.get("old_lines") or []) if remove_old else []):
        try:
            doc.Delete(core.eid(i))
            gone += 1
        except Exception:
            pass
    drawn = 0
    if lines_on:
        for x1, y1, x2, y2 in pl["segs"]:
            p1 = DB.XYZ((x1 + offset[0]) / FT, (y1 + offset[1]) / FT, 0)
            p2 = DB.XYZ((x2 + offset[0]) / FT, (y2 + offset[1]) / FT, 0)
            if p1.DistanceTo(p2) < 0.01:
                continue
            dc = doc.Create.NewDetailCurve(sheet, DB.Line.CreateBound(p1, p2))
            if gs is not None:
                dc.LineStyle = gs
            _tag(dc)
            drawn += 1
    return moved, titles, gone, drawn


def _copy_params(src, dst, skip_bips):
    """Writable instance parameter values src -> dst (text, whole numbers, numbers); element-id ones and
    `skip_bips` (built-in ids) are left. -> number copied."""
    DB = _DB()
    n = 0
    if src is None or dst is None:
        return 0
    for p in src.Parameters:
        try:
            if p.IsReadOnly or not p.HasValue or p.StorageType == DB.StorageType.ElementId:
                continue
            d = p.Definition
            bip = getattr(d, "BuiltInParameter", None)
            if bip is not None and int(bip) in skip_bips:
                continue
            q = dst.get_Parameter(d)
            if q is None or q.IsReadOnly:
                continue
            st = p.StorageType
            if st == DB.StorageType.String:
                q.Set(p.AsString() or u"")
            elif st == DB.StorageType.Integer:
                q.Set(p.AsInteger())
            elif st == DB.StorageType.Double:
                q.Set(p.AsDouble())
            else:
                continue
            n += 1
        except Exception:
            pass
    return n


def _make_sheet(doc, src_sheet, info, number):
    """Inside a transaction: a new sheet with the source's title block type, the source's name, sheet and
    title block parameters copied, number `number`. -> (sheet, title block origin mm, params copied)."""
    DB = _DB()
    core = _core()
    sh = DB.ViewSheet.Create(doc, core.eid(info["tb_type_id"]))
    sh.SheetNumber = number
    sh.Name = src_sheet.Name
    skip = set([int(DB.BuiltInParameter.SHEET_NUMBER), int(DB.BuiltInParameter.SHEET_NAME)])
    n = _copy_params(src_sheet, sh, skip)
    doc.Regenerate()
    new_tb = SheetContents(doc, sh).tb
    n += _copy_params(SheetContents(doc, src_sheet).tb, new_tb, skip)
    org = (0.0, 0.0)
    if new_tb is not None and new_tb.Location is not None:
        p = new_tb.Location.Point
        org = (p.X * FT, p.Y * FT)
    return sh, org, n


def _replace_viewport(doc, vp_id, sheet, center_mm, fix_title):
    """Inside a transaction: a viewport can't change sheet in Revit, so the old placement is removed and the
    SAME view placed on `sheet` (the view itself is untouched): same viewport type, same title offset (or the
    standard one), same detail number when free, its box centred on `center_mm`. -> new viewport."""
    DB = _DB()
    core = _core()
    vp = doc.GetElement(core.eid(vp_id))
    vid, tid, lab = vp.ViewId, vp.GetTypeId(), vp.LabelOffset
    det = None
    try:
        det = vp.get_Parameter(DB.BuiltInParameter.VIEWPORT_DETAIL_NUMBER).AsString()
    except Exception:
        det = None
    doc.Delete(vp.Id)                           # the placement only, never the view
    c = DB.XYZ(center_mm[0] / FT, center_mm[1] / FT, 0)
    nv = DB.Viewport.Create(doc, sheet.Id, vid, c)
    try:
        if tid != nv.GetTypeId():
            nv.ChangeTypeId(tid)
    except Exception:
        pass
    nv.LabelOffset = DB.XYZ(fix_title[0] / FT, fix_title[1] / FT, 0) if fix_title else lab
    if det:
        try:
            nv.get_Parameter(DB.BuiltInParameter.VIEWPORT_DETAIL_NUMBER).Set(det)
        except Exception:
            pass
    doc.Regenerate()
    ol = nv.GetBoxOutline()                     # put the box outline's centre exactly on the planned centre
    cx = (ol.MinimumPoint.X + ol.MaximumPoint.X) / 2.0
    cy = (ol.MinimumPoint.Y + ol.MaximumPoint.Y) / 2.0
    d = DB.XYZ(c.X - cx, c.Y - cy, 0)
    if d.GetLength() > 1e-6:
        DB.ElementTransformUtils.MoveElement(doc, nv.Id, d)
    return nv


def _apply_move(doc, s, info, sg, lines_on, remove_old, gs):
    """Inside the source sheet's transaction: the suggested views go to the target sheet (existing: arranged
    together with what is on it; new: made first), placed where the target plan puts them."""
    core = _core()
    tgt = sg["target"]
    keys = set(sg["move"])
    if tgt["kind"] == "new":
        tsheet, off, n_par = _make_sheet(doc, s, info, tgt["number"])
    else:
        tsheet, off, n_par = doc.GetElement(core.eid(tgt["id"])), (0.0, 0.0), 0
    tm, tt, tg_, td = _apply_plan(doc, tsheet, tgt["info"], tgt["plan"], lines_on, remove_old, gs,
                                  skip_keys=keys, offset=off)
    by_key = dict((it["key"], it) for it in info["items"])
    placed = []
    for m in tgt["plan"]["moves"]:
        if m["key"] not in keys:
            continue
        b = by_key[m["key"]]["box"]
        c = ((b[0] + b[2]) / 2.0 + m["dx"] + off[0], (b[1] + b[3]) / 2.0 + m["dy"] + off[1])
        _replace_viewport(doc, m["id"], tsheet, c, m.get("fix_title"))
        placed.append(m["name"])
    return {"moved_off": placed, "to": tsheet.SheetNumber, "to_id": int(tsheet.Id.Value),
            "new_sheet": tgt["kind"] == "new", "params_copied": n_par, "target_moved": tm,
            "target_lines": td}


def run(doc, uidoc, inputs=None):
    """Agent / button entry. inputs: sheet_ids | sheet_numbers (default: the active sheet),
    preview_only (default True: read-only), cell_lines (True), remove_old_lines (False; remove_old_lines_ids
    [sheet ids] = only on those sheets), fix_titles (True),
    apply_anyway (False), margin_mm, gap_mm, empty_min_mm, progress (callable(k, n, name) -> False stops). MODIFIES THE MODEL only when preview_only
    is False: one TransactionGroup "AV Sap xep trang", one transaction per sheet (one Ctrl+Z).
    2026-11-10 sheets that don't fit (all off by default = today's behaviour): suggest (False: add the
    suggestion to the report), overflow ("report" | "skip" | "move" | "anyway") for every short sheet,
    overflow_by_sheet ({sheet id: choice}, wins). "move" = take the suggested views off and arrange both
    sheets (next sheet of the set if it has room, else a new sheet); "anyway" = arrange what fits, park the
    rest right of the paper. Views and sheets are never deleted (a moved view's old viewport is replaced)."""
    import time
    DB = _DB()
    core = _core()
    t0 = time.time()
    inp = dict(inputs or {})
    opts = make_opts(inp)
    preview = inp.get("preview_only", True)
    lines_on = inp.get("cell_lines", True)
    remove_old = inp.get("remove_old_lines", False)
    # 2026-11-13 review (no-delete rule): "remove_old_lines_ids" = [sheet ids] limits the removal of UNTAGGED
    # <Hidden> lines to those sheets (Dàn trang tự động: only the sheets its own run created). Other sheets,
    # and an existing sheet that receives moved views, keep every untagged line.
    remove_ids = set()
    for x in inp.get("remove_old_lines_ids") or []:
        try:
            remove_ids.add(int(x))
        except Exception:
            pass
    anyway = inp.get("apply_anyway", False)
    sheets = []
    for x in inp.get("sheet_ids") or []:
        s = doc.GetElement(core.eid(x))
        if isinstance(s, DB.ViewSheet):
            sheets.append(s)
    nums = inp.get("sheet_numbers") or []
    if nums:
        by_num = {}
        for s in DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet):
            by_num[s.SheetNumber] = s
        for n in nums:
            if n in by_num:
                sheets.append(by_num[n])
    if not sheets and not inp.get("sheet_ids") and not nums:
        av = doc.ActiveView
        if isinstance(av, DB.ViewSheet):
            sheets.append(av)
    if not sheets:
        raise Exception("No sheet: open a sheet or pass sheet_ids / sheet_numbers.")
    reports, plans = [], []
    # 2026-11-07 speed: the window passes what it has already read ("infos": {sheet id: read_sheet result});
    # the model can't change while the window is open, so those sheets are not read again
    known = inp.get("infos") or {}
    # 2026-11-10 overflow: "overflow" = report (default, as before) | skip | move | anyway for every sheet that
    # doesn't fit; "overflow_by_sheet" = {sheet id: choice} (the window's per-sheet pick) wins over it;
    # "suggest" True = only add the suggestion to the report (read-only)
    overflow = inp.get("overflow") or "report"
    by_sheet = {}
    for k, v in (inp.get("overflow_by_sheet") or {}).items():
        try:
            by_sheet[int(k)] = v
        except Exception:
            pass
    want_sg = bool(inp.get("suggest")) or overflow in ("move", "anyway") or bool(by_sheet)
    by_num, taken = None, set()
    cache = dict(known)
    sgs, handled, used_targets = {}, {}, set()
    t_sg = 0.0

    def read_id(sid):
        inf = cache.get(sid)
        if not inf or inf.get("error") or inf.get("id") != sid:
            inf = read_sheet(doc, doc.GetElement(core.eid(sid)), opts)
            cache[sid] = inf
        return inf

    for s in sheets:
        sid0 = int(s.Id.Value)
        info = read_id(sid0)
        pl = plan_sheet(info, opts)
        plans.append((s, info, pl))
        choice = by_sheet.get(sid0, overflow)
        sg = None
        if want_sg and not pl["fits"] and not pl.get("skip"):
            t_a = time.time()
            if by_num is None:
                by_num = sheet_number_index(doc)
                taken = set(by_num.keys())
            nid = _next_sheet_id(info, by_num)
            nxt = None
            if nid is not None and nid not in used_targets and nid != sid0:
                try:
                    nxt = read_id(nid)          # the next sheet of the set: 15-30 s if Revit hasn't drawn it yet
                except Exception:
                    nxt = None
            sg = overflow_suggestion(info, opts, nxt, taken)
            sgs[sid0] = sg
            if sg["ok"]:
                tgt = sg["target"]
                if tgt["kind"] == "new" and tgt["number"]:
                    taken.add(tgt["number"])
                elif tgt["kind"] == "existing" and choice == "move":
                    used_targets.add(tgt["id"])
                    handled[tgt["id"]] = info["number"]     # that sheet is arranged with this one
            t_sg += time.time() - t_a
        reports.append({
            "overflow": choice if not pl["fits"] and not pl.get("skip") else None,
            "suggestion": None if sg is None else {
                "ok": sg["ok"], "text": suggestion_text(sg), "move": sg["move_names"],
                "target": None if not sg["ok"] else {"kind": sg["target"]["kind"], "number": sg["target"]["number"],
                                                    "fits": sg["target"]["fits"]},
                "park": [m["name"] for m in sg["park"]]},
            "sheet": u"%s  %s" % (info["number"], info["name"]), "sheet_id": sid0,
            "skip": pl.get("skip"), "fits": pl["fits"],
            "variant": pl["variant"], "need_mm": [_r(pl["need"][0]), _r(pl["need"][1])],
            "spacing_mm": list(pl.get("spacing") or []), "reordered": pl.get("reordered", False),
            # user 2026-11-05 "just report it": a sheet that doesn't fit is left alone; say by how much
            "short_mm": short_of(pl), "title_mode": pl.get("title_mode"),
            "read_s": info.get("t", {}),
            "region_mm": [_r(v) for v in pl["region"]] if pl.get("region") else None,
            "items": [{"name": it["name"], "kind": it["kind"], "level": it["level"], "pinned": it["pinned"],
                       "foot_mm": [_r(v) for v in it["foot"]]} for it in info["items"]],
            "moves": [{"name": m["name"], "kind": m["kind"], "dx": _r(m["dx"]), "dy": _r(m["dy"]),
                       "after_mm": [_r(v) for v in m["after"]]} for m in pl["moves"]],
            "cells": [[c[0] and c[0].split(":")[0] or None] + [_r(v) for v in c[1:]] for c in pl.get("cells", [])],
            "n_segs": len(pl["segs"]), "own_lines": len(info["own_lines"]), "old_lines": len(info["old_lines"]),
            "others_not_moved": info["others"], "fixed": pl["fixed"],
            "titles_far": [it["name"] for it in info["items"] if it.get("fix_title")]})
    result = {"version": VERSION, "preview_only": bool(preview), "sheets": reports,
              "timing_s": {"read_plan": round(time.time() - t0, 2)}}
    if want_sg:
        result["timing_s"]["suggest"] = round(t_sg, 2)
    if preview:
        return result
    # ---------------- apply (modifies the model) ----------------
    t1 = time.time()
    gs = core.line_style_gs(doc, core.CELL_LINE_STYLE) if lines_on else None
    progress = inp.get("progress")
    tg = DB.TransactionGroup(doc, "AV Sap xep trang")
    tg.Start()
    done = []
    try:
        for k_, (s, info, pl) in enumerate(plans):
            if progress is not None and progress(k_, len(plans), info["number"]) is False:
                tg.RollBack()                       # Cancel: everything undone
                result["stopped"] = True
                result["applied"] = []
                return result
            if pl.get("skip"):
                continue
            sid0 = int(s.Id.Value)
            if sid0 in handled:
                # this sheet receives views from a short sheet and is arranged in that sheet's transaction
                done.append({"sheet": info["number"], "applied": False, "why": "arranged_with",
                             "source": handled[sid0]})
                continue
            choice = by_sheet.get(sid0, overflow)
            sg = sgs.get(sid0)
            mode = "plain"
            if not pl["fits"]:
                if choice == "move" and sg and sg["ok"] and sg["target"]["fits"]:
                    mode = "move"
                elif choice == "anyway" and sg and sg["ok"]:
                    mode = "anyway"
                elif not anyway:
                    why = "does_not_fit"
                    if choice == "move" and sg and sg["ok"]:
                        why = "target_does_not_fit"         # the moved views don't fit a new sheet either
                    elif choice in ("move", "anyway") and sg and not sg["ok"]:
                        why = "no_split"
                    done.append({"sheet": info["number"], "applied": False, "why": why,
                                 "suggestion": suggestion_text(sg) if sg else None})
                    continue
            ids = [m["id"] for m in pl["moves"]]
            if mode in ("move", "anyway"):
                ids = [m["id"] for m in sg["keep"]["moves"]] + [m["id"] for m in sg["park"]]
                if mode == "move":
                    ids += [m["id"] for m in sg["target"]["plan"]["moves"]]
            owned = []
            for i in ids:
                w = core.owned_by_other(doc, core.eid(i))
                if w:
                    owned.append(u"%s (%s)" % (i, w))
            if owned:
                done.append({"sheet": info["number"], "applied": False, "why": "owned", "by": owned})
                continue
            label = info["number"]
            if mode == "move":
                label = u"%s -> %s" % (info["number"], sg["target"]["number"])
            t = DB.Transaction(doc, "AV Sap xep trang %s" % label)
            t.Start()
            try:
                ro = bool(remove_old) or sid0 in remove_ids            # this sheet's untagged lines
                if mode == "plain":
                    moved, titles, gone, drawn = _apply_plan(doc, s, info, pl, lines_on, ro, gs)
                    rec = {}
                else:
                    moved, titles, gone, drawn = _apply_plan(doc, s, info, sg["keep"], lines_on, ro, gs)
                    if mode == "anyway":
                        # short views parked in a column right of the paper (user 2026-11-10), titles as they are
                        for m in sg["park"]:
                            DB.ElementTransformUtils.MoveElement(doc, core.eid(m["id"]),
                                                                 DB.XYZ(m["dx"] / FT, m["dy"] / FT, 0))
                        rec = {"overflow": "anyway", "parked": [m["name"] for m in sg["park"]]}
                    else:
                        # the target sheet has its own flag (an existing next sheet may hold the user's lines)
                        rt = bool(remove_old) or (sg["target"].get("id") in remove_ids)
                        rec = _apply_move(doc, s, info, sg, lines_on, rt, gs)
                        rec["overflow"] = "move"
                t.Commit()
                d = {"sheet": info["number"], "applied": True, "moved": moved, "titles_fixed": titles,
                     "lines_drawn": drawn, "lines_removed": gone, "style_found": gs is not None or not lines_on}
                d.update(rec)
                done.append(d)
            except Exception:
                if t.HasStarted() and not t.HasEnded():
                    t.RollBack()
                raise
        tg.Assimilate()
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise
    result["applied"] = done
    result["timing_s"]["apply"] = round(time.time() - t1, 2)
    return result
